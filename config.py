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

# --- LLM logical-arb judge (OpenAI) ---
OPENAI_MODEL = "gpt-4o-mini"
OPENAI_API_KEY_ENV = "OPENAI_API_KEY"
LLM_CALL_DELAY = 0.5   # seconds between calls (raise if you hit rate limits)
