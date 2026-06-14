# -*- coding: utf-8 -*-
"""One-off helper: clean the live Kalshi snapshot encoding and write a
representative Polymarket snapshot. Not part of the runtime pipeline."""
import json, os, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))

def fix_mojibake(s):
    # Invoke-RestMethod/Out-File mangled UTF-8 smart punctuation (e.g. "Kelceâ€™s").
    try:
        s2 = s.encode("latin-1").decode("utf-8")
        if s2.count("�") == 0:
            s = s2
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    # ASCII-fold smart quotes/dashes so the committed data is clean & portable.
    repl = {"’": "'", "‘": "'", "“": '"', "”": '"',
            "–": "-", "—": "-", "…": "..."}
    for k, v in repl.items():
        s = s.replace(k, v)
    return unicodedata.normalize("NFKC", s).strip()

# --- clean the real, live-captured Kalshi snapshot in place ---
kpath = os.path.join(HERE, "kalshi_markets.json")
with open(kpath, encoding="utf-8-sig") as f:
    kalshi = json.load(f)
for m in kalshi:
    m["question"] = fix_mojibake(m["question"])
with open(kpath, "w", encoding="utf-8") as f:
    json.dump(kalshi, f, indent=2, ensure_ascii=True)
print("cleaned kalshi_markets.json:", len(kalshi), "markets")

# --- representative Polymarket snapshot (geo-blocked from AU; see README) ---
# Prices are point-in-time representative values for the SAME real-world events
# that exist on Polymarket. Designed to exercise every branch of the pipeline:
#   * one genuine EQUIVALENT cross-venue arb (Newsom),
#   * one COMPLEMENTARY framing (Greenland: "acquire" vs "no acquisition"),
#   * one SIMILAR-BUT-UNRELATED pair the LLM should reject (GDP year/threshold),
#   * several matched markets with no profitable edge.
poly = [
    {"venue": "polymarket", "market_id": "newsom-2028",
     "question": "Will Gavin Newsom win the 2028 US presidential election?",
     "yes_price": 0.11, "no_price": 0.90,
     "url": "https://polymarket.com/event/2028-presidential-election"},
    {"venue": "polymarket", "market_id": "ossoff-2028",
     "question": "Will Jon Ossoff win the 2028 US presidential election?",
     "yes_price": 0.07, "no_price": 0.94,
     "url": "https://polymarket.com/event/2028-presidential-election"},
    {"venue": "polymarket", "market_id": "tucker-2028",
     "question": "Will Tucker Carlson win the 2028 US presidential election?",
     "yes_price": 0.03, "no_price": 0.98,
     "url": "https://polymarket.com/event/2028-presidential-election"},
    {"venue": "polymarket", "market_id": "greenland-acquire",
     "question": "Will the United States acquire Greenland during Trump's term?",
     "yes_price": 0.16, "no_price": 0.85,
     "url": "https://polymarket.com/event/us-acquire-greenland"},
    {"venue": "polymarket", "market_id": "ag-blanche",
     "question": "Will Todd Blanche be Trump's next Attorney General?",
     "yes_price": 0.62, "no_price": 0.40,
     "url": "https://polymarket.com/event/trump-next-attorney-general"},
    {"venue": "polymarket", "market_id": "tswift-wedding-ny",
     "question": "Will Taylor Swift and Travis Kelce get married in New York?",
     "yes_price": 0.66, "no_price": 0.35,
     "url": "https://polymarket.com/event/taylor-swift-wedding-location"},
    {"venue": "polymarket", "market_id": "gdp-2026-above-3",
     "question": "Will US GDP growth in 2026 be above 3%?",
     "yes_price": 0.28, "no_price": 0.73,
     "url": "https://polymarket.com/event/us-gdp-growth-2026"},
    {"venue": "polymarket", "market_id": "elon-mars-2099",
     "question": "Will Elon Musk travel to Mars before 2099?",
     "yes_price": 0.15, "no_price": 0.86,
     "url": "https://polymarket.com/event/elon-musk-mars"},
]
ppath = os.path.join(HERE, "polymarket_markets.json")
with open(ppath, "w", encoding="utf-8") as f:
    json.dump(poly, f, indent=2, ensure_ascii=True)
print("wrote polymarket_markets.json:", len(poly), "markets")
