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

import openai
from openai import OpenAI

from config import OPENAI_MODEL, OPENAI_API_KEY_ENV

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
Time windows must match exactly: different or merely overlapping windows (e.g.
"in 2026" vs "before 2029", or "by June" vs "by December") => unrelated, because
the event could resolve in one window but not the other.

Respond with ONLY a JSON object, no markdown:
{{"relation": "equivalent|complementary|unrelated", "confidence": 0.0-1.0, "reasoning": "one short sentence"}}"""

# transient errors worth retrying with backoff
_RETRY = (openai.RateLimitError, openai.APIConnectionError, openai.InternalServerError)


class LLMUnavailable(RuntimeError):
    """Raised when no API key is configured for the required LLM step."""


_client = None


def _get_client() -> OpenAI:
    global _client
    key = os.environ.get(OPENAI_API_KEY_ENV)
    if not key:
        raise LLMUnavailable(
            f"{OPENAI_API_KEY_ENV} is not set.\n"
            "The logical-arbitrage check requires an LLM judgment and will not "
            "fall back to a heuristic (semantic similarity is not logical "
            "equivalence -- a fallback would invent false arbs).\n"
            "Create a key at https://platform.openai.com/api-keys and put it in a "
            ".env file as OPENAI_API_KEY=..."
        )
    if _client is None:
        _client = OpenAI(api_key=key)
    return _client


def require_key() -> None:
    """Fail fast (before any expensive work) if the LLM key is missing."""
    _get_client()


def _generate(prompt: str, max_retries: int = 5) -> str:
    """Call the model, backing off on transient errors (rate limit / 5xx)."""
    client = _get_client()
    for attempt in range(max_retries):
        try:
            resp = client.chat.completions.create(
                model=OPENAI_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0,
                response_format={"type": "json_object"},
            )
            return (resp.choices[0].message.content or "").strip()
        except _RETRY:
            if attempt < max_retries - 1:
                time.sleep(5 * (attempt + 1))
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
