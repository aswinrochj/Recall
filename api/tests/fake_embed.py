"""A tiny deterministic stand-in for the sentence model: bag of words -> fixed random vectors.

Texts sharing content words end up close together, which is all the clustering logic needs.
"""

import hashlib

import numpy as np

from app.ml.text import normalise


def _word_vector(word: str, dim: int = 384) -> np.ndarray:
    seed = int(hashlib.sha256(word.encode()).hexdigest()[:8], 16)
    return np.random.default_rng(seed).standard_normal(dim)


def fake_embed(texts: list[str], strip_boilerplate: bool = True) -> np.ndarray:
    rows = []
    for text in texts:
        words = normalise(text, strip_boilerplate).split() or ["empty"]
        v = np.sum([_word_vector(w) for w in words], axis=0)
        rows.append(v / np.linalg.norm(v))
    return np.asarray(rows, dtype=np.float32)
