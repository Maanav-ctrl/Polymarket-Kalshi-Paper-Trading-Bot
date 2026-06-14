"""LLM judgment on whether two markets are logically equivalent/complementary.

This is a *required* step. Embedding similarity only shortlists candidates; only
the LLM decides whether two contracts resolve on the same underlying event. There
is intentionally no heuristic fallback: guessing equivalence from similarity alone
would surface false arbitrages, which is exactly what we must not do.
"""
import os
import re
import json

import google.generativeai as genai

from config import GEMINI_MODEL, GEMINI_API_KEY_ENV

PROMPT = """You audit two prediction-market contracts from different venues to \
determine the logical relationship between their YES outcomes.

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


_configured = False


def require_key() -> None:
    """Fail fast (before any expensive work) if the LLM key is missing."""
    global _configured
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
    if not _configured:
        genai.configure(api_key=key)
        _configured = True


def classify(q_poly: str, q_kalshi: str) -> dict:
    """Return {"relation", "confidence", "reasoning"} for a candidate pair."""
    require_key()
    model = genai.GenerativeModel(GEMINI_MODEL)
    resp = model.generate_content(PROMPT.format(q_poly=q_poly, q_kalshi=q_kalshi))

    text = (resp.text or "").strip()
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
