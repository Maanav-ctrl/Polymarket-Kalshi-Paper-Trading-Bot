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
4. **LLM logical-arb check** — each candidate pair is sent to an **LLM**
   (OpenAI `gpt-4o-mini`), which classifies the relationship as `equivalent`, `complementary`, or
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
is made by the LLM. If `OPENAI_API_KEY` is missing the program **exits with an
error rather than guessing** — quietly falling back to a similarity threshold
would manufacture false arbs, which defeats the point.

## Data (both venues are real, live-captured)

- **Kalshi** — pulled live from its public API (no auth required). See
  `data/kalshi_markets.json`.
- **Polymarket** — its Gamma API geo-blocks some regions; from Australia (where
  this was built) it is fully unreachable — the connection *times out* regardless
  of SSL settings, so it is a network-level block, not a certificate issue. The
  snapshot was therefore captured **live through a VPN** with a non-blocked exit,
  with TLS verification left **on** (no insecure bypass). See
  `data/polymarket_markets.json`.

Both snapshots hold the venues' **real prices at capture time** and are
topic-filtered to politics / economics / crypto so they overlap on the same
events (e.g. the 2028 US presidential election, which both list per-candidate).
`fetch.py` is the script that captured them and refreshes from the live APIs.

## Setup

```bash
pip install -r requirements.txt

cp .env.example .env          # then add your key
# OpenAI API key: https://platform.openai.com/api-keys
```

## Run

```bash
python run.py        # full pipeline on the committed snapshots
python fetch.py      # refresh snapshots from live APIs (Kalshi live; Polymarket needs an unrestricted IP)
```

> The LLM step uses OpenAI `gpt-4o-mini` — a full demo run is only ~8 calls
> (fractions of a cent). The code backs off on rate limits and skips a pair
> rather than crashing if a call fails. Tune scan size/cost with
> `--threshold`, `--top-k`, and `--max-pairs` (see `python run.py --help`).

## Example output

```
Loaded 78 Polymarket + 40 Kalshi markets.
Shortlisted 7 candidate pair(s) at cosine >= 0.75.
Assumed fee/slippage per trade: 1%
------------------------------------------------------------------------------
Polymarket : Will Jon Ossoff win the 2028 US Presidential Election?  (YES 0.04 / NO 0.96)
Kalshi     : Who will win the next presidential election? - Jon Ossoff  (YES 0.06 / NO 0.94)
Similarity : 0.799
LLM verdict: EQUIVALENT (conf 1.00) -- both contracts ask if Jon Ossoff wins the 2028 US Presidential Election, so their YES outcomes are logically identical.
  >> ARBITRAGE: buy YES @Polymarket (0.043) + buy NO @Kalshi (0.94)
     cost 0.983 (+fee -> 0.9933) | edge 0.0067 | sim profit $0.67 on $100 (0.67%)
------------------------------------------------------------------------------
Polymarket : Will Glenn Youngkin win the 2028 US Presidential Election?  (YES 0.01 / NO 0.99)
Kalshi     : Who will win the next presidential election? - Glenn Youngkin  (YES 0.01 / NO 1.00)
Similarity : 0.809
LLM verdict: EQUIVALENT (conf 1.00) -- same candidate, same election ("next" resolves to 2028 given today's date).
  -- no profitable arbitrage
------------------------------------------------------------------------------
Polymarket : Will Gavin Newsom win the 2028 Democratic presidential nomination?  (YES 0.23 / NO 0.77)
Kalshi     : Who will win the next presidential election? - Gavin Newsom  (YES 0.14 / NO 0.87)
Similarity : 0.821
LLM verdict: UNRELATED (conf 1.00) -- winning the party nomination is not the same event as winning the presidency.
  -- skipped (not the same event)
------------------------------------------------------------------------------
```

Real captured prices; the small Ossoff edge is an actual cross-venue mispricing,
while equivalent-but-aligned markets (Youngkin) yield nothing and look-alikes
(nomination vs. presidency) are correctly rejected. Exact prices and the LLM's
wording will vary from run to run.

## Project layout

| File | Role |
|------|------|
| `fetch.py` | pull live markets → snapshots (`grab markets`) |
| `normalize.py` | common `Market` schema |
| `embed.py` | local embeddings + cosine similarity (`vectorise`) |
| `match.py` | shortlist candidate cross-venue pairs (`check similarity`) |
| `arb_check.py` | LLM (OpenAI) logical-equivalence judgment (required) |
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
