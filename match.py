"""Shortlist cross-venue market pairs by embedding similarity.

This step only *narrows the search* to plausible matches. It deliberately does
NOT decide whether two markets are logically equivalent -- semantic similarity is
not the same as identical resolution conditions. That judgment is left to the LLM
in arb_check.py.
"""
from normalize import Market
from embed import embed, cosine_matrix
from config import SIM_THRESHOLD, TOP_K


def candidate_pairs(
    poly_markets: list[Market],
    kalshi_markets: list[Market],
    threshold: float = SIM_THRESHOLD,
    top_k: int = TOP_K,
) -> list[tuple[Market, Market, float]]:
    """Return (polymarket, kalshi, similarity) triples above the threshold,
    keeping at most top_k Kalshi candidates per Polymarket market."""
    pv = embed([m.question for m in poly_markets])
    kv = embed([m.question for m in kalshi_markets])
    sims = cosine_matrix(pv, kv)

    pairs = []
    for i, pm in enumerate(poly_markets):
        best_j = sims[i].argsort()[::-1][:top_k]
        for j in best_j:
            score = float(sims[i, j])
            if score >= threshold:
                pairs.append((pm, kalshi_markets[j], score))

    pairs.sort(key=lambda t: t[2], reverse=True)
    return pairs
