"""End-to-end pipeline: load -> embed -> match -> LLM check -> simulate -> report.

Usage:
    python run.py                          # uses config defaults
    python run.py --threshold 0.82 --max-pairs 300   # tune a large scan

Requires an OPENAI_API_KEY in a .env file (see .env.example).
"""
import argparse
import json
import sys
import time

from dotenv import load_dotenv

from config import (KALSHI_SNAPSHOT, POLYMARKET_SNAPSHOT, RESULTS_PATH,
                    SIM_THRESHOLD, TOP_K, FEE, LLM_CALL_DELAY)
from normalize import load_markets
from match import candidate_pairs
from arb_check import classify, require_key, LLMUnavailable
from simulate import find_arb


def main() -> int:
    ap = argparse.ArgumentParser(description="Polymarket-Kalshi logical arbitrage scan.")
    ap.add_argument("--threshold", type=float, default=SIM_THRESHOLD,
                    help=f"min cosine similarity to shortlist a pair (default {SIM_THRESHOLD})")
    ap.add_argument("--top-k", type=int, default=TOP_K,
                    help=f"max Kalshi candidates per Polymarket market (default {TOP_K})")
    ap.add_argument("--max-pairs", type=int, default=0,
                    help="cap the number of LLM calls (0 = no cap)")
    ap.add_argument("--delay", type=float, default=LLM_CALL_DELAY,
                    help=f"seconds between LLM calls (default {LLM_CALL_DELAY}; lower on paid tier)")
    args = ap.parse_args()

    load_dotenv()

    # Fail fast if the required LLM key is missing -- before embedding/matching.
    try:
        require_key()
    except LLMUnavailable as exc:
        print(f"ERROR: {exc}")
        return 1

    poly = load_markets(POLYMARKET_SNAPSHOT)
    kalshi = load_markets(KALSHI_SNAPSHOT)
    print(f"Loaded {len(poly)} Polymarket + {len(kalshi)} Kalshi markets.")

    pairs = candidate_pairs(poly, kalshi, threshold=args.threshold, top_k=args.top_k)
    if args.max_pairs and len(pairs) > args.max_pairs:
        pairs = pairs[:args.max_pairs]  # highest-similarity pairs first
    print(f"Shortlisted {len(pairs)} candidate pair(s) at cosine >= {args.threshold}.")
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
        if arb and arb["plausible"]:
            arb_count += 1
            print(f"  >> ARBITRAGE: {arb['leg1']} ({arb['price1']}) + {arb['leg2']} ({arb['price2']})")
            print(f"     cost {arb['combined_cost']} (+fee -> {arb['cost_with_fee']}) | "
                  f"edge {arb['edge']:.4f} | sim profit ${arb['sim_profit']} on ${arb['stake']:.0f} "
                  f"({arb['sim_return_pct']}%)")
        elif arb and not arb["plausible"]:
            print(f"  -- REJECTED: implausible edge {arb['edge']:.1%} "
                  "(likely LLM misclassification or stale prices, not a real arb)")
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
        time.sleep(args.delay)  # respect the Gemini rate limit (lower on paid tier)

    with open(RESULTS_PATH, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    # --- aggregate stats (the headline numbers) ---
    equivalent = sum(1 for r in results if r["llm"]["relation"] == "equivalent")
    complementary = sum(1 for r in results if r["llm"]["relation"] == "complementary")
    arbs = [r["arbitrage"] for r in results if r["arbitrage"] and r["arbitrage"].get("plausible")]
    rejected = sum(1 for r in results if r["arbitrage"] and not r["arbitrage"].get("plausible"))
    total_profit = sum(a["sim_profit"] for a in arbs)
    avg_edge = (sum(a["edge"] for a in arbs) / len(arbs)) if arbs else 0.0

    print("\n" + "=" * 78)
    print("SUMMARY")
    print(f"  Markets scanned        : {len(poly) + len(kalshi)} "
          f"({len(poly)} Polymarket + {len(kalshi)} Kalshi)")
    print(f"  Candidate pairs (LLM)  : {len(pairs)}")
    print(f"  Confirmed cross-listings: {equivalent} equivalent + {complementary} complementary")
    print(f"  Arbitrages found       : {len(arbs)}")
    print(f"  Rejected (implausible) : {rejected}")
    print(f"  Avg edge / arb         : {avg_edge:.2%}")
    print(f"  Total simulated profit : ${total_profit:.2f} (at ${int(arbs[0]['stake']) if arbs else 100}/arb)")
    print(f"\nFull results written to {RESULTS_PATH.name}.")
    print("Paper-trading only -- no real orders are ever placed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
