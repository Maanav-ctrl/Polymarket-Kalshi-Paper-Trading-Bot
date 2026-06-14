"""Common market schema shared by both venues."""
import json
from dataclasses import dataclass


@dataclass
class Market:
    venue: str          # "polymarket" | "kalshi"
    market_id: str
    question: str       # natural-language resolution question
    yes_price: float    # cost to buy YES, as a probability in [0, 1]
    no_price: float     # cost to buy NO, as a probability in [0, 1]
    url: str = ""


def load_markets(path) -> list[Market]:
    """Load a venue snapshot JSON file into a list of Market objects."""
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    markets = []
    for r in raw:
        markets.append(
            Market(
                venue=r["venue"],
                market_id=str(r["market_id"]),
                question=r["question"].strip(),
                yes_price=float(r["yes_price"]),
                no_price=float(r["no_price"]),
                url=r.get("url", ""),
            )
        )
    return markets
