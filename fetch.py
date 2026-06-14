"""Refresh both market snapshots from the live venue APIs.

    python fetch.py

Both venues are pulled live with real prices and TLS verification ON (no insecure
bypass). Markets are topic-filtered to politics / economics / crypto so the two
snapshots overlap on the same real-world events.

Kalshi's public API needs no auth and is reachable from most regions. Polymarket's
Gamma API is geo-blocked in some places (e.g. it times out entirely from
Australia); run this through a VPN with a non-blocked exit to refresh it. If
Polymarket is unreachable the committed snapshot is preserved so the demo still
runs.
"""
import json
import unicodedata

import requests

from config import KALSHI_SNAPSHOT, POLYMARKET_SNAPSHOT

KALSHI_EVENTS = "https://api.elections.kalshi.com/trade-api/v2/events"
POLY_MARKETS = "https://gamma-api.polymarket.com/markets"
UA = {"User-Agent": "Mozilla/5.0"}

# topic filter so the venues overlap on the same events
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


def fetch_kalshi(max_keep: int = 40) -> list[dict]:
    """Open, non-sports binary markets with live prices, topic-filtered."""
    r = requests.get(
        KALSHI_EVENTS,
        params={"limit": 200, "status": "open", "with_nested_markets": "true"},
        timeout=30, headers=UA,
    )
    r.raise_for_status()
    rows = []
    for ev in r.json().get("events", []):
        if ev.get("category") in ("Sports", "Sports & Recreation"):
            continue
        for m in ev.get("markets", []):
            try:
                ya = float(m.get("yes_ask_dollars") or 0)
                na = float(m.get("no_ask_dollars") or 0)
            except (TypeError, ValueError):
                continue
            if not (0 < ya < 1) or not m.get("title") or not m.get("yes_sub_title"):
                continue
            question = _clean(f"{m['title']} - {m['yes_sub_title']}")
            if not _relevant(question):
                continue
            rows.append({
                "venue": "kalshi", "market_id": m["ticker"], "question": question,
                "yes_price": round(ya, 4), "no_price": round(na, 4),
                "_vol": float(m.get("volume_24h_fp") or 0),
                "url": "https://kalshi.com/markets/" + m["ticker"].split("-")[0],
            })
    rows.sort(key=lambda d: d["_vol"], reverse=True)
    for d in rows:
        d.pop("_vol", None)
    return rows[:max_keep]


def fetch_polymarket(max_scan: int = 2000) -> list[dict]:
    """Active binary Yes/No markets with live prices, topic-filtered."""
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
            if not question or question in seen or not _relevant(question):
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
    kalshi = fetch_kalshi()
    with open(KALSHI_SNAPSHOT, "w", encoding="utf-8") as f:
        json.dump(kalshi, f, indent=2, ensure_ascii=True)
    print(f"kalshi: wrote {len(kalshi)} markets to {KALSHI_SNAPSHOT.name}")

    try:
        poly = fetch_polymarket()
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
