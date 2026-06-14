"""Refresh both market snapshots from the live venue APIs.

    python fetch.py          # small, topic-filtered demo snapshot (reproducible)
    python fetch.py --all     # full live universe of both venues (large scan)

Both venues are pulled live with real prices and TLS verification ON (no insecure
bypass). Kalshi's public API needs no auth and is reachable from most regions.
Polymarket's Gamma API is geo-blocked in some places (it times out entirely from
Australia); run this through a VPN with a non-blocked exit to refresh it. If
Polymarket is unreachable the committed snapshot is preserved.
"""
import argparse
import json
import unicodedata

import requests

from config import KALSHI_SNAPSHOT, POLYMARKET_SNAPSHOT

KALSHI_EVENTS = "https://api.elections.kalshi.com/trade-api/v2/events"
POLY_MARKETS = "https://gamma-api.polymarket.com/markets"
UA = {"User-Agent": "Mozilla/5.0"}

# topic filter (demo mode) so the two venues overlap on the same events
KEYWORDS = ("president", "presidential", "nominee", "nomination", "election",
            "greenland", "attorney general", "director of national", "fed ",
            "interest rate", "rate cut", "gdp", "shutdown", "bitcoin",
            "ethereum", "recession", "trump", "mars")

_SMART = {"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "…": "..."}


def _clean(text: str) -> str:
    for k, v in _SMART.items():
        text = text.replace(k, v)
    return unicodedata.normalize("NFKC", text.replace("�", "")).strip()


def _relevant(question: str) -> bool:
    q = question.lower()
    return any(k in q for k in KEYWORDS)


def fetch_kalshi(topic_filter: bool = True, max_keep: int | None = 40) -> list[dict]:
    """Open, non-sports binary markets with live prices (paginated)."""
    rows, cursor = [], ""
    while True:
        params = {"limit": 200, "status": "open", "with_nested_markets": "true"}
        if cursor:
            params["cursor"] = cursor
        r = requests.get(KALSHI_EVENTS, params=params, timeout=30, headers=UA)
        r.raise_for_status()
        payload = r.json()
        for ev in payload.get("events", []):
            if ev.get("category") in ("Sports", "Sports & Recreation"):
                continue
            for m in ev.get("markets", []):
                # skip Kalshi's auto-generated multi-leg parlay combos (KXMVE...):
                # they are not single-event binary contracts we can arbitrage
                if str(m.get("ticker", "")).startswith("KXMVE"):
                    continue
                try:
                    ya = float(m.get("yes_ask_dollars") or 0)
                    na = float(m.get("no_ask_dollars") or 0)
                except (TypeError, ValueError):
                    continue
                if not (0 < ya < 1) or not m.get("title") or not m.get("yes_sub_title"):
                    continue
                question = _clean(f"{m['title']} - {m['yes_sub_title']}")
                if topic_filter and not _relevant(question):
                    continue
                rows.append({
                    "venue": "kalshi", "market_id": m["ticker"], "question": question,
                    "yes_price": round(ya, 4), "no_price": round(na, 4),
                    "_vol": float(m.get("volume_24h_fp") or 0),
                    "url": "https://kalshi.com/markets/" + m["ticker"].split("-")[0],
                })
        cursor = payload.get("cursor")
        if not cursor:
            break
    rows.sort(key=lambda d: d["_vol"], reverse=True)
    for d in rows:
        d.pop("_vol", None)
    return rows if max_keep is None else rows[:max_keep]


def fetch_polymarket(topic_filter: bool = True, max_scan: int = 6000) -> list[dict]:
    """Active binary Yes/No markets with live prices (paginated)."""
    rows, seen = [], set()
    for offset in range(0, max_scan, 500):
        r = requests.get(
            POLY_MARKETS,
            params={"closed": "false", "active": "true", "limit": 500,
                    "offset": offset, "order": "volume24hr", "ascending": "false"},
            timeout=30, headers=UA,
        )
        r.raise_for_status()
        data = r.json()
        if not data:
            break
        for m in data:
            question = _clean(m.get("question") or "")
            if not question or question in seen:
                continue
            if topic_filter and not _relevant(question):
                continue
            outs, prices = m.get("outcomes"), m.get("outcomePrices")
            if isinstance(outs, str):
                outs = json.loads(outs)
            if isinstance(prices, str):
                prices = json.loads(prices)
            if not outs or not prices or len(prices) < 2:
                continue
            lower = [str(o).lower() for o in outs]
            if "yes" not in lower or "no" not in lower:
                continue
            yes = round(float(prices[lower.index("yes")]), 4)
            no = round(float(prices[lower.index("no")]), 4)
            if not (0 < yes < 1):
                continue
            seen.add(question)
            rows.append({
                "venue": "polymarket",
                "market_id": m.get("slug") or str(m.get("id")),
                "question": question, "yes_price": yes, "no_price": no,
                "url": "https://polymarket.com/market/" + (m.get("slug") or ""),
            })
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description="Refresh market snapshots.")
    ap.add_argument("--all", action="store_true",
                    help="scan the full live universe (no topic filter, no cap)")
    args = ap.parse_args()
    topic_filter = not args.all

    kalshi = fetch_kalshi(topic_filter=topic_filter,
                          max_keep=None if args.all else 40)
    with open(KALSHI_SNAPSHOT, "w", encoding="utf-8") as f:
        json.dump(kalshi, f, indent=2, ensure_ascii=True)
    print(f"kalshi: wrote {len(kalshi)} markets to {KALSHI_SNAPSHOT.name}")

    try:
        poly = fetch_polymarket(topic_filter=topic_filter)
    except requests.RequestException as exc:
        print(f"polymarket: unreachable ({exc.__class__.__name__}) -- likely "
              "geo-blocked; keeping committed snapshot (try a VPN).")
        return
    if poly:
        with open(POLYMARKET_SNAPSHOT, "w", encoding="utf-8") as f:
            json.dump(poly, f, indent=2, ensure_ascii=True)
        print(f"polymarket: wrote {len(poly)} markets to {POLYMARKET_SNAPSHOT.name}")
    else:
        print("polymarket: no matching markets returned; keeping committed snapshot.")


if __name__ == "__main__":
    main()
