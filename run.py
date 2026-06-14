"""End-to-end pipeline: load -> embed -> match -> LLM check -> simulate -> report.

Usage:
    python run.py

Requires a free GEMINI_API_KEY in a .env file (see .env.example).
"""
import json
import sys
import time

from dotenv import load_dotenv

from config import (KALSHI_SNAPSHOT, POLYMARKET_SNAPSHOT, RESULTS_PATH,
                    SIM_THRESHOLD, FEE, LLM_CALL_DELAY)
from normalize import load_markets
from match import candidate_pairs
from arb_check import classify, require_key, GeminiUnavailable
from simulate import find_arb


def main() -> int:
    load_dotenv()

    # Fail fast if the required LLM key is missing -- before embedding/matching.
    try:
        require_key()
    except GeminiUnavailable as exc:
        print(f"ERROR: {exc}")
        return 1

    poly = load_markets(POLYMARKET_SNAPSHOT)
    kalshi = load_markets(KALSHI_SNAPSHOT)
    print(f"Loaded {len(poly)} Polymarket + {len(kalshi)} Kalshi markets.")

    pairs = candidate_pairs(poly, kalshi)
    print(f"Shortlisted {len(pairs)} candidate pair(s) at cosine >= {SIM_THRESHOLD}.")
    print(f"Assumed fee/slippage per trade: {FEE:.0%}\n")
    print("=" * 78)

    results = []
    arb_count = 0
    for pm, km, sim in pairs:
        try:
            verdict = classify(pm.question, km.question)
        except Exception as exc:  # one bad API call must not abort the whole run
            verdict = {"relation": "error", "confidence": 0.0,
                       "reasoning": f"{type(exc).__name__}: {exc}"[:160]}
        relation = verdict["relation"]
        arb = find_arb(pm, km, relation) if relation in ("equivalent", "complementary") else None

        print(f"Polymarket : {pm.question}  (YES {pm.yes_price:.2f} / NO {pm.no_price:.2f})")
        print(f"Kalshi     : {km.question}  (YES {km.yes_price:.2f} / NO {km.no_price:.2f})")
        print(f"Similarity : {sim:.3f}")
        print(f"LLM verdict: {relation.upper()} (conf {verdict['confidence']:.2f}) -- {verdict['reasoning']}")
        if arb:
            arb_count += 1
            print(f"  >> ARBITRAGE: {arb['leg1']} ({arb['price1']}) + {arb['leg2']} ({arb['price2']})")
            print(f"     cost {arb['combined_cost']} (+fee -> {arb['cost_with_fee']}) | "
                  f"edge {arb['edge']:.4f} | sim profit ${arb['sim_profit']} on ${arb['stake']:.0f} "
                  f"({arb['sim_return_pct']}%)")
        elif relation in ("equivalent", "complementary"):
            print("  -- no profitable arbitrage")
        elif relation == "error":
            print(f"  -- error, skipped: {verdict['reasoning']}")
        else:
            print("  -- skipped (not the same event)")
        print("-" * 78)

        results.append({
            "polymarket": {"question": pm.question, "yes": pm.yes_price, "no": pm.no_price, "url": pm.url},
            "kalshi": {"question": km.question, "yes": km.yes_price, "no": km.no_price, "url": km.url},
            "similarity": round(sim, 3),
            "llm": verdict,
            "arbitrage": arb,
        })
        time.sleep(LLM_CALL_DELAY)  # respect the Gemini free-tier rate limit

    with open(RESULTS_PATH, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print(f"\nDone. {arb_count} arbitrage(s) found across {len(pairs)} candidate pair(s).")
    print(f"Full results written to {RESULTS_PATH.name}.")
    print("\nPaper-trading only -- no real orders are ever placed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
