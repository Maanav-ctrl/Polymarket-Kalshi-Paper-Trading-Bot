"""Central configuration for the arbitrage bot."""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
KALSHI_SNAPSHOT = DATA_DIR / "kalshi_markets.json"
POLYMARKET_SNAPSHOT = DATA_DIR / "polymarket_markets.json"
RESULTS_PATH = BASE_DIR / "results.json"

# --- embeddings (local, offline, no API key) ---
EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

# --- candidate matching ---
SIM_THRESHOLD = 0.75   # min cosine similarity to shortlist a cross-venue pair
TOP_K = 2              # max Kalshi candidates considered per Polymarket market

# --- simulated trading ---
FEE = 0.01             # assumed per-trade fee + slippage (1%)
STAKE = 100.0          # notional $ deployed per detected arbitrage
MAX_PLAUSIBLE_EDGE = 0.05  # reject "arbs" above this as misclassification/stale data
                           # (truly equivalent markets are priced close, so a large
                           #  cross-venue edge means they are not the same event)

# --- LLM logical-arb judge (OpenAI) ---
# gpt-4o-mini is too weak here -- it flips equivalent<->complementary. gpt-4o
# handles the logic reliably and is still cheap at a few hundred calls.
OPENAI_MODEL = "gpt-4o"
OPENAI_API_KEY_ENV = "OPENAI_API_KEY"
LLM_CALL_DELAY = 0.5   # seconds between calls (raise if you hit rate limits)
