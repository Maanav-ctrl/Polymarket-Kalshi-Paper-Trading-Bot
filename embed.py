"""Local sentence embeddings + cosine similarity (no API key required).

Uses fastembed (ONNX runtime) so there is no heavy PyTorch dependency. The model
is downloaded once on first run and cached locally.
"""
import numpy as np
from fastembed import TextEmbedding

from config import EMBED_MODEL

_model = None


def _get_model():
    global _model
    if _model is None:
        _model = TextEmbedding(model_name=EMBED_MODEL)
    return _model


def embed(texts) -> np.ndarray:
    """Return an L2-normalized embedding matrix (rows = texts)."""
    vecs = np.asarray(list(_get_model().embed(list(texts))), dtype=np.float32)
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return vecs / norms


def cosine_matrix(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Cosine similarity between every row of a and every row of b.

    Inputs are assumed L2-normalized, so cosine reduces to a dot product.
    """
    return a @ b.T
