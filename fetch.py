"""Refresh market snapshots from the live venue APIs.

    python fetch.py

Kalshi's public market data needs no auth and is reachable from most regions.
Polymarket's Gamma API is geo-restricted (e.g. it times out / refuses connections
from Australia). The Polymarket code below is correct and runs from an
unrestricted IP or VPN; when the venue is unreachable the committed
data/polymarket_markets.json snapshot is preserved so the demo stays reproducible.
"""
import json
import unicodedata

import requests

from config import KALSHI_SNAPSHOT, POLYMARKET_SNAPSHOT

KALSHI_EVENTS = "https://api.elections.kalshi.com/trade-api/v2/events"
POLY_MARKETS = "https://gamma-api.polymarket.com/markets"

_SMART = {"’": "'", "‘": "'", "“": '"', "”": '"',
          "–": "-", "—": "-", "…": "..."}


def _clean(text: str) -> str:
    for k, v in _SMART.items():
        text = text.replace(k, v)
    return unicodedata.normalize("NFKC", text).strip()


def fetch_kalshi(max_keep: int = 28) -> list[dict]:
    """Pull open, non-sports binary markets with live prices, top by 24h volume."""
    r = requests.get(
        KALSHI_EVENTS,
        params={"limit": 200, "status": "open", "with_nested_markets": "true"},
        timeout=30,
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
            rows.append({
                "venue": "kalshi",
                "market_id": m["ticker"],
                "question": _clean(f"{m['title']} - {m['yes_sub_title']}"),
                "yes_price": round(ya, 3),
                "no_price": round(na, 3),
                "vol24": float(m.get("volume_24h_fp") or 0),
                "url": "https://kalshi.com/markets/" + m["ticker"].split("-")[0],
            })
    rows.sort(key=lambda d: d["vol24"], reverse=True)
    for d in rows:
        d.pop("vol24", None)
    return rows[:max_keep]


def fetch_polymarket(limit: int = 200) -> list[dict]:
    """Pull active binary Yes/No markets from Polymarket's Gamma API."""
    r = requests.get(
        POLY_MARKETS,
        params={"closed": "false", "active": "true", "limit": limit,
                "order": "volume24hr", "ascending": "false"},
        timeout=30,
    )
    r.raise_for_status()
    rows = []
    for m in r.json():
        outcomes, prices = m.get("outcomes"), m.get("outcomePrices")
        if isinstance(outcomes, str):
            outcomes = json.loads(outcomes)
        if isinstance(prices, str):
            prices = json.loads(prices)
        if not outcomes or not prices or len(prices) < 2:
            continue
        lower = [str(o).lower() for o in outcomes]
        if "yes" not in lower or "no" not in lower:
            continue
        rows.append({
            "venue": "polymarket",
            "market_id": m.get("slug") or str(m.get("id")),
            "question": _clean(m.get("question", "")),
            "yes_price": round(float(prices[lower.index("yes")]), 3),
            "no_price": round(float(prices[lower.index("no")]), 3),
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
              "geo-blocked; keeping committed snapshot.")
        return
    if poly:
        with open(POLYMARKET_SNAPSHOT, "w", encoding="utf-8") as f:
            json.dump(poly, f, indent=2, ensure_ascii=True)
        print(f"polymarket: wrote {len(poly)} markets to {POLYMARKET_SNAPSHOT.name}")
    else:
        print("polymarket: no binary markets returned; keeping committed snapshot.")


if __name__ == "__main__":
    main()
