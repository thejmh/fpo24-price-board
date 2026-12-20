#!/usr/bin/env python3
"""CUPANG_PRICE_FLOW 스냅샷 -> fpo24 공개 가격 보드(data/board.json) 변환 스크립트.

매일 09:00 루틴에서 스냅샷을 CUPANG_PRICE_FLOW에 푸시한 뒤 실행한다.

    python3 work/fpo24-price-board/scripts/export_public_board.py \
        --flow-dir work/CUPANG_PRICE_FLOW-repo \
        --board-dir work/fpo24-price-board --push

입력
  <flow-dir>/data/snapshots/YYYY-MM-DD.json   일별 가격 스냅샷 (필수)
  <flow-dir>/data/short_links.json            발급된 쿠팡 파트너스 단축 링크 목록 (선택)
  <flow-dir>/data/custom_items.json           블로그 댓글로 요청받은 상품 목록 (선택)
  (short_links.json / custom_items.json 은 <board-dir>/data/ 아래에 있어도 읽는다.)

출력
  <board-dir>/data/board.json                 공개 보드가 fetch()로 읽는 유일한 데이터 파일

표준 라이브러리만 사용한다.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

KST = dt.timezone(dt.timedelta(hours=9))
SNAPSHOT_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.json$")
ITEM_ID_RE = re.compile(r"[?&]itemId=(\d+)")

# 공개 보드의 분류 탭에 대응하는 스냅샷 category 매핑
CATEGORY_LABELS = {
    "생활용품": "생활용품",
    "가전디지털": "가전",
    "가전": "가전",
    "식품": "식품",
    "뷰티": "뷰티",
    "골드박스": "골드박스",
    "베스트": "베스트",
}
TAB_CATEGORIES = ["생활용품", "가전", "식품", "뷰티"]


def norm_name(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def parse_iso_kst(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    try:
        v = value.strip()
        if v.endswith("Z"):
            v = v[:-1] + "+00:00"
        d = dt.datetime.fromisoformat(v)
        if d.tzinfo is None:
            d = d.replace(tzinfo=KST)
        return d.astimezone(KST)
    except Exception:
        return None


def load_snapshots(snap_dir: Path) -> dict[str, dict]:
    snaps: dict[str, dict] = {}
    if not snap_dir.is_dir():
        raise SystemExit(f"snapshot 폴더가 없습니다: {snap_dir}")
    for p in sorted(snap_dir.iterdir()):
        m = SNAPSHOT_RE.match(p.name)
        if not m:
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"[warn] {p.name} 파싱 실패, 건너뜀: {e}", file=sys.stderr)
            continue
        date = m.group(1)
        items = {}
        for it in data.get("items") or []:
            pid = str(it.get("product_id") or "").strip()
            if not pid or it.get("price") in (None, ""):
                continue
            try:
                price = int(it.get("price"))
            except Exception:
                continue
            it = dict(it)
            it["price"] = price
            items[pid] = it
        snaps[date] = {
            "date": date,
            "collected_at": data.get("collected_at"),
            "items": items,
        }
    if not snaps:
        raise SystemExit(f"읽을 수 있는 스냅샷이 없습니다: {snap_dir}")
    return snaps


def load_optional_json(*candidates: Path) -> dict | None:
    for c in candidates:
        if c.is_file():
            try:
                return json.loads(c.read_text(encoding="utf-8"))
            except Exception as e:
                print(f"[warn] {c} 읽기 실패: {e}", file=sys.stderr)
    return None


def normalize_short_links(raw: dict | None) -> list[dict]:
    if not raw:
        return []
    entries = raw.get("links") if isinstance(raw, dict) and "links" in raw else raw
    out: list[dict] = []
    if isinstance(entries, dict):
        for k, v in entries.items():
            if isinstance(v, str):
                out.append({"product_id": str(k), "url": v})
            elif isinstance(v, dict):
                e = dict(v)
                e.setdefault("product_id", str(k))
                out.append(e)
    elif isinstance(entries, list):
        out = [dict(e) for e in entries if isinstance(e, dict)]
    return [e for e in out if e.get("url")]


def normalize_custom_items(raw: dict | None) -> dict[str, dict]:
    if not raw:
        return {}
    items = raw.get("items") if isinstance(raw, dict) else raw
    out: dict[str, dict] = {}
    for e in items or []:
        if isinstance(e, str):
            out[str(e)] = {}
        elif isinstance(e, dict) and (e.get("product_id") or e.get("id")):
            out[str(e.get("product_id") or e.get("id"))] = e
    return out


def match_link(item: dict, links: list[dict]) -> dict | None:
    pid = str(item.get("product_id") or "")
    item_id = None
    m = ITEM_ID_RE.search(item.get("url") or "")
    if m:
        item_id = m.group(1)
    nm = norm_name(item.get("name") or "")
    for link in links:
        if str(link.get("product_id") or "") == pid and pid:
            return link
    for link in links:
        lid = str(link.get("item_id") or "")
        if lid and item_id and lid == item_id:
            return link
    for link in links:
        if link.get("name") and norm_name(link["name"]) == nm:
            return link
    return None


def build_board(flow_dir: Path, board_dir: Path) -> dict:
    snaps = load_snapshots(flow_dir / "data" / "snapshots")
    dates = sorted(snaps.keys())
    latest_date = dates[-1]
    previous_date = dates[-2] if len(dates) >= 2 else None

    short_links = normalize_short_links(
        load_optional_json(
            flow_dir / "data" / "short_links.json",
            board_dir / "data" / "short_links.json",
        )
    )
    custom_items = normalize_custom_items(
        load_optional_json(
            flow_dir / "data" / "custom_items.json",
            board_dir / "data" / "custom_items.json",
        )
    )

    latest = snaps[latest_date]
    prev = snaps[previous_date] if previous_date else None
    prev_items = prev["items"] if prev else {}

    items = []
    for pid, it in latest["items"].items():
        price = it["price"]
        history = []
        for d in dates:
            s = snaps[d]["items"].get(pid)
            if s is not None:
                history.append({"date": d, "price": s["price"]})

        prev_price = None
        change = None
        change_rate = None
        change_label = "new"
        if prev is not None:
            p = prev_items.get(pid)
            if p is not None:
                prev_price = p["price"]
                change = price - prev_price
                if prev_price:
                    change_rate = round(change / prev_price * 100, 1)
                change_label = "drop" if change < 0 else ("rise" if change > 0 else "same")

        prices = [h["price"] for h in history]
        lowest = min(prices) if prices else price
        highest = max(prices) if prices else price

        raw_cat = (it.get("category") or "").strip()
        category_label = CATEGORY_LABELS.get(raw_cat, raw_cat or "기타")
        tab = category_label if category_label in TAB_CATEGORIES else ""

        link = match_link(it, short_links)
        product_url = it.get("url") or ""
        if link:
            url = link["url"]
            affiliate = True
        else:
            url = product_url
            affiliate = False

        custom = custom_items.get(pid)

        items.append(
            {
                "id": pid,
                "name": (it.get("name") or "").strip(),
                "category": raw_cat,
                "category_label": category_label,
                "tab": tab,
                "price": price,
                "original_price": it.get("original_price"),
                "discount_rate": it.get("discount_rate"),
                "url": url,
                "product_url": product_url,
                "affiliate": affiliate,
                "prev_price": prev_price,
                "change": change,
                "change_rate": change_rate,
                "change_label": change_label,
                "history": history,
                "lowest_price": lowest,
                "highest_price": highest,
                "is_lowest": len(history) > 1 and price <= lowest,
                "selected": bool(it.get("selected")),
                "requested": bool(custom),
                "note": custom.get("note") if custom else (it.get("note") or ""),
            }
        )

    # 댓글 요청 상품을 맨 위로, 나머지는 스냅샷 수집 순서 유지
    items.sort(key=lambda x: (0 if x["requested"] else 1))

    collected = parse_iso_kst(latest.get("collected_at"))
    if collected:
        latest_label = collected.strftime("%Y-%m-%d %H:%M")
    else:
        latest_label = f"{latest_date} 09:00"

    counts = {
        "total": len(items),
        "drop": sum(1 for x in items if x["change_label"] == "drop"),
        "rise": sum(1 for x in items if x["change_label"] == "rise"),
        "same": sum(1 for x in items if x["change_label"] == "same"),
        "new": sum(1 for x in items if x["change_label"] == "new"),
        "affiliate": sum(1 for x in items if x["affiliate"]),
    }

    return {
        "generated_at": dt.datetime.now(KST).strftime("%Y-%m-%dT%H:%M:%S+09:00"),
        "latest_date": latest_date,
        "latest_collected_at": latest.get("collected_at"),
        "latest_label": latest_label,
        "previous_date": previous_date,
        "dates": dates,
        "counts": counts,
        "items": items,
    }


def write_board(board: dict, out_path: Path) -> bool:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(board, ensure_ascii=False, separators=(",", ":"))
    if out_path.is_file() and out_path.read_text(encoding="utf-8") == text:
        return False
    out_path.write_text(text, encoding="utf-8")
    return True


def git_push(board_dir: Path, out_rel: str, board: dict) -> None:
    def run(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(args, cwd=str(board_dir), text=True, capture_output=True)

    status = run("git", "status", "--porcelain", out_rel)
    if status.returncode != 0:
        raise SystemExit(f"git status 실패: {status.stderr.strip()}")
    if not status.stdout.strip():
        print("board.json 변경 없음 — 커밋 생략")
        return
    for args in (
        ("git", "add", out_rel),
        ("git", "commit", "-m", f"data: update price board ({board['latest_date']})"),
        ("git", "pull", "--rebase", "--autostash", "origin", "HEAD"),
        ("git", "push", "origin", "HEAD"),
        # GitHub Pages는 gh-pages 브랜드를 서빙한다(main과 같은 커밋 유지)
        ("git", "push", "origin", "HEAD:gh-pages"),
    ):
        r = run(*args)
        if r.returncode != 0:
            raise SystemExit(f"{' '.join(args)} 실패:\n{r.stdout}\n{r.stderr}")
    print("board.json 커밋·푸시 완료")


def main() -> None:
    here = Path(__file__).resolve()
    default_board = here.parent.parent
    root = default_board.parent.parent  # /workspace
    ap = argparse.ArgumentParser(description="CUPANG_PRICE_FLOW 스냅샷을 공개 가격 보드 JSON으로 변환")
    ap.add_argument(
        "--flow-dir",
        default=None,
        help="CUPANG_PRICE_FLOW 체크아웃 경로 (기본: work/CUPANG_PRICE_FLOW-repo 또는 work/CUPANG_PRICE_FLOW 자동 탐지)",
    )
    ap.add_argument("--board-dir", default=str(default_board), help="공개 보드 저장소 경로 (기본: 스크립트 상위 폴더)")
    ap.add_argument("--out", default=None, help="출력 파일 경로 (기본: <board-dir>/data/board.json)")
    ap.add_argument("--push", action="store_true", help="board.json 변경 시 board-dir 저장소에 커밋·푸시")
    args = ap.parse_args()

    board_dir = Path(args.board_dir).resolve()
    if args.flow_dir:
        flow_dir = Path(args.flow_dir).resolve()
    else:
        candidates = [
            root / "work" / "CUPANG_PRICE_FLOW-repo",
            root / "work" / "CUPANG_PRICE_FLOW",
            board_dir.parent / "CUPANG_PRICE_FLOW-repo",
            board_dir.parent / "CUPANG_PRICE_FLOW",
        ]
        flow_dir = next((c for c in candidates if (c / "data" / "snapshots").is_dir()), None)
        if flow_dir is None:
            raise SystemExit("CUPANG_PRICE_FLOW 경로를 찾지 못했습니다. --flow-dir 로 지정하세요.")

    out_path = Path(args.out).resolve() if args.out else board_dir / "data" / "board.json"
    board = build_board(flow_dir, board_dir)
    changed = write_board(board, out_path)
    c = board["counts"]
    print(
        f"board.json {'갱신' if changed else '변동 없음'}: 기준 {board['latest_label']} · "
        f"총 {c['total']}개 · 하락 {c['drop']} · 상승 {c['rise']} · 동일 {c['same']} · 신규 {c['new']} · 제휴링크 {c['affiliate']} · "
        f"기록일 {', '.join(board['dates'])}"
    )
    if args.push:
        out_rel = os.path.relpath(out_path, board_dir)
        git_push(board_dir, out_rel, board)


if __name__ == "__main__":
    main()
