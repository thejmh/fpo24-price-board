# fpo24-price-board

`fpo24.blogspot.com`의 "가격추적" 페이지에 iframe으로 넣는 공개 가격 보드입니다.

- 공개 주소: https://thejmh.github.io/fpo24-price-board/
- 데이터 원본: 비공개 저장소 `thejmh/CUPANG_PRICE_FLOW`의 `data/snapshots/YYYY-MM-DD.json` (매일 09:00 루틴이 푸시)
- 정적 사이트라 서버 코드는 없고, `index.html`이 `data/board.json`을 fetch해서 그립니다.

## 구조

```
index.html                     보드 페이지 (iframe 안에서 로드)
assets/style.css               스타일 (흰/연회색, 1px 테두리, tabular-nums)
assets/app.js                  검색·분류 탭·스파크라인·행 펼침(가격 기록)
data/board.json                스크립트가 생성하는 공개 데이터 (직접 수정하지 않음)
data/short_links.json          발급된 쿠팡 파트너스 단축 링크 목록 (product_id 기준)
data/custom_items.json         블로그 댓글로 추적 요청받은 상품 목록
scripts/export_public_board.py 스냅샷 -> board.json 변환 스크립트
```

## 매일 09:00 루틴에서 갱신하기

스냅샷을 `CUPANG_PRICE_FLOW`에 푸시한 뒤 아래 한 줄을 실행합니다.

```bash
python3 work/fpo24-price-board/scripts/export_public_board.py \
  --flow-dir work/CUPANG_PRICE_FLOW-repo \
  --board-dir work/fpo24-price-board --push
```

- `--push`를 주면 `data/board.json`이 바뀐 경우에만 `data: update price board (YYYY-MM-DD)` 커밋으로 푸시합니다. (`main`과 GitHub Pages가 서빙하는 `gh-pages` 브랜치에 같은 커밋을 함께 푸시) GitHub Pages 반영까지 보통 1분 내외
- GitHub Pages 설정: Settings → Pages → Deploy from a branch → `gh-pages` / `/ (root)` (저장소에 `gh-pages` 브랜치를 만들면 자동으로 켜져 `build_type: legacy`, 소스 `gh-pages /`로 서빙된다. 소스를 `main`으로 바꾸면 스크립트의 `HEAD:gh-pages` 푸시는 그대로 남아 있어도 해가 없다)
- 새 상품의 단축 링크가 발급되면 `data/short_links.json`의 `links`에 추가합니다. 등록된 상품은 `보러가기`가 제휴 단축 링크로 나가고, 나머지는 쿠팡 상품 URL로 나갑니다.
- 블로그 댓글로 추적 요청이 들어온 상품은 `data/custom_items.json`의 `items`에 `{"product_id": "..."}`를 넣어 두면 최신 스냅샷에 있을 때 보드 맨 위에 "요청" 표시로 고정됩니다.

## 수동 미리보기

```bash
cd work/fpo24-price-board && python3 -m http.server 8000
# http://localhost:8000/
```
