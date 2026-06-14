# Polymarket–Kalshi Logical Arbitrage Bot

A small, paper-only bot that scans two prediction-market venues — **Polymarket**
and **Kalshi** — for *logical arbitrage*: pairs of contracts that resolve on the
same (or exactly opposite) real-world event but are priced inconsistently enough
that a hedged position locks in risk-free profit.

It is deliberately minimal and **simulates trades only — it never places an
order.** The goal is a clean, end-to-end demonstration of the idea.

## How it works

```
  ┌────────────┐   ┌───────────┐   ┌────────────┐   ┌──────────────┐   ┌────────────┐
  │ 1. Grab    │──▶│ 2. Embed  │──▶│ 3. Shortlist│──▶│ 4. LLM check │──▶│ 5. Simulate│
  │   markets  │   │ questions │   │ by cosine   │   │ logical      │   │ the hedged │
  │ (2 venues) │   │ (local)   │   │ similarity  │   │ equivalence  │   │ trade      │
  └────────────┘   └───────────┘   └────────────┘   └──────────────┘   └────────────┘
```

1. **Grab markets** — normalise markets from each venue to a common schema
   (`question`, `yes_price`, `no_price`).
2. **Vectorise** — embed every market question locally with
   `all-MiniLM-L6-v2` via [fastembed](https://github.com/qdrant/fastembed)
   (ONNX, no API key, runs offline).
3. **Shortlist** — cosine similarity proposes candidate cross-venue pairs. This
   only *narrows the search*; similarity is **not** treated as equivalence.
4. **LLM logical-arb check** — each candidate pair is sent to **Google Gemini**,
   which classifies the relationship as `equivalent`, `complementary`, or
   `unrelated`. This step is **required** — see "Why the LLM is mandatory" below.
5. **Simulate** — for confirmed equivalent/complementary pairs, compute the
   hedged two-leg trade. A hedge redeems for exactly \$1, so if the two legs cost
   less than \$1 (after a fee assumption) the gap is locked-in profit. Sizing and
   simulated PnL are logged to `results.json`.

## Why the LLM is mandatory (no heuristic fallback)

Two market questions can be *semantically very similar* yet resolve on different
events. For example, "Taylor Swift & Travis Kelce marry in **New York**" and
"…wedding occurs in **Rhode Island**" embed at ~0.88 cosine similarity but are
mutually exclusive — trading them as equivalent would book a phantom arbitrage.
Embedding similarity therefore only *shortlists*; the actual equivalence decision
is made by the LLM. If `GEMINI_API_KEY` is missing the program **exits with an
error rather than guessing** — quietly falling back to a similarity threshold
would manufacture false arbs, which defeats the point.

## Data & the Polymarket geo-block (read this)

- **Kalshi data is live and real.** `fetch.py` pulls open markets from Kalshi's
  public API (no auth needed) and the committed `data/kalshi_markets.json` is a
  real snapshot.
- **Polymarket is geo-restricted.** Its Gamma API times out / refuses
  connections from some regions (including Australia, where this was built).
  `fetch.py` contains the correct, working Polymarket fetch code (it runs from an
  unrestricted IP/VPN), but the committed `data/polymarket_markets.json` is a
  **representative point-in-time snapshot** of the same real markets so the demo
  is reproducible offline. See `data/_build_data.py` for exactly how it was
  constructed. Pipeline logic is identical on live data.

## Setup

```bash
pip install -r requirements.txt

cp .env.example .env          # then add your key
# Free Gemini key: https://aistudio.google.com/apikey
```

## Run

```bash
python run.py        # full pipeline on the committed snapshots
python fetch.py      # refresh snapshots from live APIs (Kalshi live; Polymarket needs an unrestricted IP)
```

## Example output

```
Loaded 8 Polymarket + 28 Kalshi markets.
Shortlisted 19 candidate pair(s) at cosine >= 0.55.
Assumed fee/slippage per trade: 1%
------------------------------------------------------------------------------
Polymarket : Will Gavin Newsom win the 2028 US presidential election?  (YES 0.11 / NO 0.90)
Kalshi     : Who will win the next presidential election? - Gavin Newsom  (YES 0.14 / NO 0.87)
Similarity : 0.847
LLM verdict: EQUIVALENT (conf 0.95) -- both resolve YES iff Newsom wins the next presidential election.
  >> ARBITRAGE: buy YES @Polymarket (0.11) + buy NO @Kalshi (0.87)
     cost 0.98 (+fee -> 0.9898) | edge 0.0102 | sim profit $1.03 on $100 (1.03%)
------------------------------------------------------------------------------
Polymarket : Will the United States acquire Greenland during Trump's term?  (YES 0.16 / NO 0.85)
Kalshi     : Will there be no U.S. acquisition of Greenland during Trump's term? - $0 / No Acquisition  (YES 0.81 / NO 0.21)
Similarity : 0.877
LLM verdict: COMPLEMENTARY (conf 0.93) -- Kalshi YES ("no acquisition") is the negation of Polymarket YES ("acquire").
  >> ARBITRAGE: buy YES @Polymarket (0.16) + buy YES @Kalshi (0.81)
     cost 0.97 (+fee -> 0.9797) | edge 0.0203 | sim profit $2.07 on $100 (2.07%)
------------------------------------------------------------------------------
Polymarket : Will US GDP growth in 2026 be above 3%?  (YES 0.28 / NO 0.73)
Kalshi     : GDP growth in 2030? - 2.6% to 3.0%  (YES 0.12 / NO 0.88)
Similarity : 0.845
LLM verdict: UNRELATED (conf 0.97) -- different years and thresholds, so not the same event.
  -- skipped (not the same event)
------------------------------------------------------------------------------
```

*(Exact prices/edges depend on the snapshot; numbers above are illustrative.)*

## Project layout

| File | Role |
|------|------|
| `fetch.py` | pull live markets → snapshots (`grab markets`) |
| `normalize.py` | common `Market` schema |
| `embed.py` | local embeddings + cosine similarity (`vectorise`) |
| `match.py` | shortlist candidate cross-venue pairs (`check similarity`) |
| `arb_check.py` | Gemini logical-equivalence judgment (required) |
| `simulate.py` | hedged-trade no-arbitrage math + simulated PnL |
| `run.py` | orchestrates the whole pipeline |
| `config.py` | thresholds, fee assumption, model names |

## Limitations & next steps

- Uses top-of-book prices only; a real bot would model order-book depth, the full
  fee schedule, settlement timing, and resolution-criteria edge cases.
- Logical arbs in liquid markets are small and short-lived; this detects them, it
  does not race anyone to capture them.
- Natural extensions: live order-book data, latency/execution modelling,
  position-level risk limits, and backtesting against historical snapshots.

## Disclaimer

Educational project. Paper-trading only; it places no orders and is not financial
advice.
