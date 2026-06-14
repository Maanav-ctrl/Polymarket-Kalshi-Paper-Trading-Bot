"""Turn a confirmed logical relationship into a paper (simulated) trade.

A hedged cross-venue pair pays exactly $1 at resolution. If the combined cost of
the two legs (plus fees) is below $1, the difference is locked-in, risk-free
profit. Nothing here places real orders -- it only computes what the trade would
have been.
"""
from normalize import Market
from config import FEE, STAKE, MAX_PLAUSIBLE_EDGE


def find_arb(poly: Market, kalshi: Market, relation: str) -> dict | None:
    """Return the best simulated arbitrage for a pair, or None if not profitable.

    equivalent:    Polymarket-YES resolves with Kalshi-YES (same event).
                   Hedge YES on one venue with NO on the other.
    complementary: Polymarket-YES resolves with Kalshi-NO (negated event).
                   Hedge YES with YES, or NO with NO.
    """
    if relation == "equivalent":
        legs = [
            ("buy YES @Polymarket", poly.yes_price, "buy NO @Kalshi", kalshi.no_price),
            ("buy YES @Kalshi", kalshi.yes_price, "buy NO @Polymarket", poly.no_price),
        ]
    elif relation == "complementary":
        legs = [
            ("buy YES @Polymarket", poly.yes_price, "buy YES @Kalshi", kalshi.yes_price),
            ("buy NO @Polymarket", poly.no_price, "buy NO @Kalshi", kalshi.no_price),
        ]
    else:
        return None

    best = None
    for desc1, p1, desc2, p2 in legs:
        cost = p1 + p2
        cost_with_fee = cost * (1 + FEE)
        edge = 1.0 - cost_with_fee  # hedged pair always redeems for $1
        if best is None or edge > best["edge"]:
            best = {
                "leg1": desc1, "price1": round(p1, 3),
                "leg2": desc2, "price2": round(p2, 3),
                "combined_cost": round(cost, 3),
                "cost_with_fee": round(cost_with_fee, 4),
                "edge": round(edge, 4),
            }

    if best and best["edge"] > 0:
        # A genuine risk-free cross-venue edge is small. A large one almost always
        # means the LLM mislabeled the relationship (e.g. equivalent markets called
        # complementary, so two cheap YES legs look like a "hedge") or the prices
        # are stale. Flag those rather than reporting fake profit.
        best["plausible"] = best["edge"] <= MAX_PLAUSIBLE_EDGE
        contracts = STAKE / best["cost_with_fee"]
        best["stake"] = STAKE
        best["sim_profit"] = round(contracts * best["edge"], 2)
        best["sim_return_pct"] = round(100 * best["edge"] / best["cost_with_fee"], 2)
        return best
    return None
