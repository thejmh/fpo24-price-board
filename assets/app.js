(function () {
  'use strict';

  var TABS = ['전체', '하락 품목', '생활용품', '가전', '식품', '뷰티'];
  var state = { data: null, tab: '전체', query: '', open: {} };

  var $ = function (id) { return document.getElementById(id); };
  var listEl = $('list');
  var tabsEl = $('tabs');
  var summaryEl = $('summary');
  var searchEl = $('search');
  var emptyEl = $('empty');
  var loadingEl = $('loading');
  var errorEl = $('error');
  var updatedEl = $('updated-at');
  var lastHeight = 0;

  // Blogger 페이지 iframe 안에 들어갔을 때 부모가 높이를 맞출 수 있게 알려준다
  function postHeight() {
    if (window.parent === window) return;
    var mainEl = document.querySelector('main.wrap');
    if (!mainEl) return;
    // main 안 마지막 요소(푸터)의 아래쪽 + 푸터 margin-bottom(30px) 보정 → iframe 안에 스크롤바가 생기지 않음
    var footEl = mainEl.querySelector('.foot');
    var bottom = footEl ? footEl.getBoundingClientRect().bottom : mainEl.getBoundingClientRect().bottom + 30;
    var h = Math.ceil(bottom) + 32;
    if (h === lastHeight) return;
    lastHeight = h;
    try {
      window.parent.postMessage({ type: 'fpo24-price-board-height', height: h }, '*');
    } catch (e) {}
  }

  window.addEventListener('resize', function () { setTimeout(postHeight, 50); });

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function won(n) {
    if (n == null || isNaN(n)) return '–';
    return Math.round(n).toLocaleString('ko-KR') + '원';
  }

  function signedWon(n) {
    var r = Math.round(n);
    return (r > 0 ? '+' : '-') + Math.abs(r).toLocaleString('ko-KR') + '원';
  }

  function signedRate(rate) {
    if (rate == null || isNaN(rate)) return '';
    var r = Number(rate).toFixed(1);
    return (rate > 0 ? '+' : '') + r + '%';
  }

  function changeText(item) {
    if (item.change_label === 'new' || item.change == null) return '신규';
    if (item.change === 0) return '변동 없음';
    var rate = item.change_rate == null ? '' : ' (' + signedRate(item.change_rate) + ')';
    return signedWon(item.change) + rate;
  }

  function changeClass(item) {
    if (item.change_label === 'drop') return 'change-drop';
    if (item.change_label === 'rise') return 'change-rise';
    if (item.change_label === 'same') return 'change-same';
    return 'change-new';
  }

  // 최근 추이 미니 스파크라인 (최신 기록까지)
  function sparkline(item) {
    var h = item.history || [];
    if (h.length < 2) return '<span class="spark-none" aria-label="추이 기록 없음">–</span>';
    var w = 56, ht = 20, pad = 3;
    var prices = h.map(function (p) { return p.price; });
    var min = Math.min.apply(null, prices), max = Math.max.apply(null, prices);
    var n = h.length;
    var pts = prices.map(function (p, i) {
      var x = pad + (w - pad * 2) * (i / (n - 1));
      var y = (max === min) ? ht / 2 : pad + (ht - pad * 2) * (1 - (p - min) / (max - min));
      return [x, y];
    });
    var d = pts.map(function (pt, i) {
      return (i === 0 ? 'M' : 'L') + pt[0].toFixed(1) + ' ' + pt[1].toFixed(1);
    }).join(' ');
    var cls = item.change_label === 'drop' ? ' is-down' : (item.change_label === 'rise' ? ' is-rise' : '');
    var last = pts[pts.length - 1];
    return '<svg class="spark-line' + cls + '" width="' + w + '" height="' + ht + '" viewBox="0 0 ' + w + ' ' + ht + '" role="img" aria-label="최근 ' + n + '회 기록 추이">' +
      '<path d="' + d + '" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>' +
      '<circle cx="' + last[0].toFixed(1) + '" cy="' + last[1].toFixed(1) + '" r="1.8" fill="currentColor"/>' +
      '</svg>';
  }

  function detailHtml(item) {
    var h = item.history || [];
    var rows = h.map(function (point, i) {
      var prev = i > 0 ? h[i - 1].price : null;
      var delta = '';
      if (prev != null) {
        var diff = point.price - prev;
        if (diff === 0) {
          delta = '<span class="change-same">변동 없음</span>';
        } else {
          var rate = prev ? (diff / prev * 100) : null;
          var cls = diff < 0 ? 'change-drop' : 'change-rise';
          delta = '<span class="' + cls + '">' + signedWon(diff) + (rate == null ? '' : ' (' + signedRate(rate) + ')') + '</span>';
        }
      }
      return '<div class="h-row">' +
        '<span class="h-date">' + esc(point.date) + '</span>' +
        '<span class="h-price">' + won(point.price) + '</span>' +
        '<span class="h-delta">' + delta + '</span>' +
        '</div>';
    }).join('');

    var info = [];
    if (item.original_price != null && item.original_price > item.price) {
      info.push('<div class="info-row"><span class="k">정가</span><span>' + won(item.original_price) + '</span></div>');
    } else if (item.original_price != null) {
      info.push('<div class="info-row"><span class="k">정가</span><span>' + won(item.original_price) + '</span></div>');
    }
    if (item.discount_rate != null) {
      info.push('<div class="info-row"><span class="k">할인율</span><span>' + esc(Number(item.discount_rate).toFixed(0)) + '%</span></div>');
    }
    info.push('<div class="info-row"><span class="k">분류</span><span>' + esc(item.category_label || item.category || '–') + '</span></div>');
    info.push('<div class="info-row"><span class="k">기록된 최저가</span><span>' + won(item.lowest_price) + '</span></div>');
    info.push('<div class="info-row"><span class="k">기록 일수</span><span>' + h.length + '회</span></div>');

    var note = item.note ? '<p class="detail-note">' + esc(item.note) + '</p>' : '';

    return '<div class="detail-grid">' +
      '<div><h3>가격 기록</h3>' + rows + '</div>' +
      '<div><h3>상품 정보</h3>' + info.join('') + note + '</div>' +
      '</div>';
  }

  function itemHtml(item) {
    var isOpen = !!state.open[item.id];
    var rel = item.affiliate ? 'sponsored nofollow noopener' : 'noopener nofollow';
    var badge = item.requested ? '<span class="badge">요청</span>' : '';
    var row = '<div class="row" data-id="' + esc(item.id) + '" tabindex="0" role="button" aria-expanded="' + (isOpen ? 'true' : 'false') + '" aria-label="' + esc(item.name) + ' 가격 기록 ' + (isOpen ? '접기' : '보기') + '">' +
      '<div class="cell-name">' + esc(item.name) + badge + '</div>' +
      '<div class="cell-cat">' + esc(item.category_label || item.category || '') + '</div>' +
      '<div class="cell-price">' + won(item.price) + '</div>' +
      '<div class="cell-change ' + changeClass(item) + '">' + changeText(item) + '</div>' +
      '<div class="cell-spark">' + sparkline(item) + '</div>' +
      '<div class="cell-link"><a class="go" href="' + esc(item.url) + '" target="_blank" rel="' + rel + '" aria-label="' + esc(item.name) + ' 쿠팡에서 보기">보러가기</a></div>' +
      '</div>';
    var detail = '<div class="detail" data-detail="' + esc(item.id) + '"' + (isOpen ? '' : ' hidden') + '>' + (isOpen ? detailHtml(item) : '') + '</div>';
    return row + detail;
  }

  function filteredItems() {
    var items = (state.data && state.data.items) || [];
    if (state.tab === '하락 품목') {
      items = items.filter(function (i) { return i.change_label === 'drop'; })
        .sort(function (a, b) { return (a.change_rate || 0) - (b.change_rate || 0); });
    } else if (state.tab !== '전체') {
      items = items.filter(function (i) { return i.tab === state.tab; });
    }
    var q = state.query.trim().toLowerCase();
    if (q) {
      var terms = q.split(/\s+/);
      items = items.filter(function (i) {
        var name = (i.name || '').toLowerCase();
        return terms.every(function (t) { return name.indexOf(t) !== -1; });
      });
    }
    return items;
  }

  function tabCount(tab) {
    var items = (state.data && state.data.items) || [];
    if (tab === '전체') return items.length;
    if (tab === '하락 품목') return items.filter(function (i) { return i.change_label === 'drop'; }).length;
    return items.filter(function (i) { return i.tab === tab; }).length;
  }

  function renderTabs() {
    tabsEl.innerHTML = TABS.map(function (t) {
      var sel = state.tab === t;
      return '<button class="tab" type="button" role="tab" data-tab="' + esc(t) + '" aria-selected="' + (sel ? 'true' : 'false') + '">' +
        esc(t) + '<span class="tab-count">' + tabCount(t) + '</span></button>';
    }).join('');
  }

  function renderSummary(shown) {
    var d = state.data;
    var q = state.query.trim();
    var parts = [];
    if (q) {
      parts.push('"' + q + '" 검색 결과 ' + shown + '개');
    } else if (state.tab === '전체') {
      parts.push('전체 ' + d.counts.total + '개');
      parts.push('하락 ' + d.counts.drop + '개');
      if (d.counts.rise) parts.push('상승 ' + d.counts.rise + '개');
      parts.push('신규 ' + d.counts.new + '개');
    } else {
      parts.push(state.tab + ' ' + shown + '개');
    }
    if (d.previous_date && !q && state.tab !== '하락 품목') {
      parts.push('직전 확인일 ' + d.previous_date);
    }
    summaryEl.textContent = d.latest_label + ' 기준 · ' + parts.join(' · ');
  }

  function render() {
    if (!state.data) return;
    renderTabs();
    var items = filteredItems();
    renderSummary(items.length);
    listEl.innerHTML = items.map(itemHtml).join('');
    emptyEl.hidden = items.length !== 0;
    requestAnimationFrame(postHeight);
    setTimeout(postHeight, 250);
  }

  function toggleRow(row) {
    var id = row.getAttribute('data-id');
    var detail = listEl.querySelector('.detail[data-detail="' + (window.CSS && CSS.escape ? CSS.escape(id) : id) + '"]');
    if (!detail) return;
    var willOpen = detail.hidden;
    if (willOpen) {
      // 상세 내용은 펼칠 때 생성
      var item = null;
      var all = (state.data && state.data.items) || [];
      for (var i = 0; i < all.length; i++) { if (String(all[i].id) === String(id)) { item = all[i]; break; } }
      if (!item) return;
      detail.innerHTML = detailHtml(item);
      detail.hidden = false;
    } else {
      detail.hidden = true;
      detail.innerHTML = '';
    }
    state.open[id] = willOpen;
    row.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
    requestAnimationFrame(postHeight);
    setTimeout(postHeight, 50);
  }

  tabsEl.addEventListener('click', function (e) {
    var btn = e.target.closest ? e.target.closest('.tab') : null;
    if (!btn) return;
    state.tab = btn.getAttribute('data-tab');
    render();
  });

  var searchTimer = null;
  searchEl.addEventListener('input', function () {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(function () {
      state.query = searchEl.value || '';
      render();
    }, 120);
  });

  listEl.addEventListener('click', function (e) {
    if (e.target.closest && e.target.closest('a')) return;
    var row = e.target.closest ? e.target.closest('.row') : null;
    if (row) toggleRow(row);
  });

  listEl.addEventListener('keydown', function (e) {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    var row = e.target.closest ? e.target.closest('.row') : null;
    if (!row || e.target !== row) return;
    e.preventDefault();
    toggleRow(row);
  });

  fetch('data/board.json', { cache: 'no-cache' })
    .then(function (res) {
      if (!res.ok) throw new Error('HTTP ' + res.status);
      return res.json();
    })
    .then(function (data) {
      state.data = data;
      loadingEl.hidden = true;
      updatedEl.textContent = data.latest_label || data.latest_date || '–';
      render();
    })
    .catch(function (err) {
      loadingEl.hidden = true;
      errorEl.hidden = false;
      if (window.console && console.error) console.error('board load failed', err);
    });
})();
