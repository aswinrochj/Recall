"""Sentence embeddings with all-MiniLM-L6-v2 (384 numbers per question).

The model maps sentences with similar meaning to nearby vectors. We L2-normalise them, so
cosine similarity is just a dot product. The model is small (about 90 MB) and runs on CPU.
"""

from collections.abc import Callable
from functools import lru_cache

import numpy as np

from app.ml.text import normalise

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

Embedder = Callable[[list[str]], np.ndarray]


@lru_cache(maxsize=1)
def _model():
    from sentence_transformers import SentenceTransformer  # heavy import, only when needed

    return SentenceTransformer(MODEL_NAME, device="cpu")


def embed_texts(texts: list[str], strip_boilerplate: bool = True) -> np.ndarray:
    if not texts:
        return np.zeros((0, 384), dtype=np.float32)
    cleaned = [normalise(t, strip_boilerplate) or t.lower() for t in texts]
    vectors = _model().encode(
        cleaned, batch_size=64, normalize_embeddings=True, show_progress_bar=False
    )
    return np.asarray(vectors, dtype=np.float32)
