"""LLM judgment on whether two markets are logically equivalent/complementary.

This is a *required* step. Embedding similarity only shortlists candidates; only
the LLM decides whether two contracts resolve on the same underlying event. There
is intentionally no heuristic fallback: guessing equivalence from similarity alone
would surface false arbitrages, which is exactly what we must not do.
"""
import os
import re
import json
import time
from datetime import date

from google import genai
from google.genai import errors as genai_errors

from config import GEMINI_MODEL, GEMINI_API_KEY_ENV

PROMPT = """You audit two prediction-market contracts from different venues to \
determine the logical relationship between their YES outcomes.

For context, today's date is {today}. Resolve relative time references using it --
e.g. "the next US presidential election" means the November 2028 election, since
the 2024 election has already happened.

Contract A (Polymarket): "{q_poly}"
Contract B (Kalshi):     "{q_kalshi}"

Classify the relationship between "A resolves YES" and "B resolves YES":
- "equivalent": they resolve YES in exactly the same real-world cases (same event,
  same entities, same dates/thresholds).
- "complementary": A resolves YES in exactly the cases where B resolves NO (one is
  the logical negation of the other).
- "unrelated": anything else -- merely similar topics, or differing dates,
  thresholds, entities, or resolution criteria.

Be strict. Only say equivalent/complementary when the resolution conditions match
exactly. Different years, numeric thresholds, or named people => unrelated.

Respond with ONLY a JSON object, no markdown:
{{"relation": "equivalent|complementary|unrelated", "confidence": 0.0-1.0, "reasoning": "one short sentence"}}"""


class GeminiUnavailable(RuntimeError):
    """Raised when no API key is configured for the required LLM step."""


_client = None


def _get_client() -> genai.Client:
    global _client
    key = os.environ.get(GEMINI_API_KEY_ENV)
    if not key:
        raise GeminiUnavailable(
            f"{GEMINI_API_KEY_ENV} is not set.\n"
            "The logical-arbitrage check requires an LLM judgment and will not "
            "fall back to a heuristic (semantic similarity is not logical "
            "equivalence -- a fallback would invent false arbs).\n"
            "Get a free key at https://aistudio.google.com/apikey and put it in a "
            ".env file as GEMINI_API_KEY=..."
        )
    if _client is None:
        _client = genai.Client(api_key=key)
    return _client


def require_key() -> None:
    """Fail fast (before any expensive work) if the LLM key is missing."""
    _get_client()


def _generate(prompt: str, max_retries: int = 5) -> str:
    """Call Gemini, backing off on rate-limit (429 / RESOURCE_EXHAUSTED)."""
    client = _get_client()
    for attempt in range(max_retries):
        try:
            resp = client.models.generate_content(model=GEMINI_MODEL, contents=prompt)
            return (resp.text or "").strip()
        except genai_errors.APIError as exc:
            transient = getattr(exc, "code", None) == 429 or "RESOURCE_EXHAUSTED" in str(exc)
            if transient and attempt < max_retries - 1:
                time.sleep(8 * (attempt + 1))
                continue
            raise
    return ""


def classify(q_poly: str, q_kalshi: str) -> dict:
    """Return {"relation", "confidence", "reasoning"} for a candidate pair."""
    text = _generate(PROMPT.format(today=date.today().isoformat(),
                                   q_poly=q_poly, q_kalshi=q_kalshi))

    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return {"relation": "unrelated", "confidence": 0.0,
                "reasoning": "could not parse LLM response"}
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return {"relation": "unrelated", "confidence": 0.0,
                "reasoning": "invalid JSON from LLM"}

    relation = str(data.get("relation", "unrelated")).lower()
    if relation not in ("equivalent", "complementary", "unrelated"):
        relation = "unrelated"
    return {
        "relation": relation,
        "confidence": float(data.get("confidence", 0.0) or 0.0),
        "reasoning": str(data.get("reasoning", "")).strip(),
    }
