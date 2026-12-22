"""Group similar questions into topics.

Agglomerative clustering, average linkage, cosine distance, with a distance threshold
(no fixed number of topics). Every question starts alone; the two closest groups are merged
again and again until the closest pair is farther apart than the threshold.

Why not HDBSCAN: it labels some questions as "noise" (no topic), but every question in a
paper should belong to some topic, and one threshold is easier to tune and explain.
The threshold is chosen with evidence by app.ml.eval_clustering on hand-labelled pairs.
"""

import numpy as np
from sklearn.cluster import AgglomerativeClustering

DEFAULT_THRESHOLD = 0.35  # cosine distance; replaced by the value chosen in the evaluation


def cluster(embeddings: np.ndarray, threshold: float = DEFAULT_THRESHOLD) -> np.ndarray:
    """Cluster id for every row. Ids are 0..k-1, ordered by first appearance."""
    n = len(embeddings)
    if n == 0:
        return np.zeros(0, dtype=int)
    if n == 1:
        return np.zeros(1, dtype=int)
    model = AgglomerativeClustering(
        n_clusters=None, metric="cosine", linkage="average", distance_threshold=threshold
    )
    raw = model.fit_predict(embeddings)
    # Renumber by first appearance so results are stable and easy to read.
    order: dict[int, int] = {}
    return np.array([order.setdefault(int(c), len(order)) for c in raw])


def medoid_index(embeddings: np.ndarray) -> int:
    """Row closest to the group's centre: its text becomes the topic's label."""
    centre = embeddings.mean(axis=0)
    norm = np.linalg.norm(centre)
    if norm > 0:
        centre = centre / norm
    return int(np.argmax(embeddings @ centre))


def make_label(text: str, max_len: int = 90) -> str:
    text = " ".join(text.split())
    return text if len(text) <= max_len else text[: max_len - 1].rsplit(" ", 1)[0] + "…"
