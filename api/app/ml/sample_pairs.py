"""Make a CSV of question pairs for a person to label (same topic: 1, different: 0).

Half the pairs are each question's nearest neighbour (hard cases near the decision boundary),
half are random pairs (mostly easy "different" cases), so the labels cover both kinds.

Run: python -m app.ml.sample_pairs --subject EC3401 --n 100 --out /data/ml/pairs_to_label.csv
Then open the CSV, fill the same_topic column with 1 or 0, and run app.ml.eval_clustering.
"""

import argparse
import csv
import random
from pathlib import Path

import numpy as np
from sqlalchemy import select

from app.db import SessionLocal
from app.ml.embeddings import embed_texts
from app.ml.topics import approved_questions
from app.models import Subject


def pick_pairs(vectors: np.ndarray, n: int, seed: int = 7) -> list[tuple[int, int]]:
    rng = random.Random(seed)
    count = len(vectors)
    sims = vectors @ vectors.T
    np.fill_diagonal(sims, -1.0)
    chosen: set[tuple[int, int]] = set()
    order = list(range(count))
    rng.shuffle(order)
    for i in order:  # nearest neighbours
        if len(chosen) >= n // 2:
            break
        j = int(np.argmax(sims[i]))
        chosen.add((min(i, j), max(i, j)))
    attempts = 0
    while len(chosen) < n and attempts < n * 20:  # random pairs
        i, j = rng.sample(range(count), 2)
        chosen.add((min(i, j), max(i, j)))
        attempts += 1
    return sorted(chosen)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--subject", required=True, help="subject code, e.g. EC3401")
    parser.add_argument("--n", type=int, default=100)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    with SessionLocal() as db:
        subject = db.scalar(select(Subject).where(Subject.code == args.subject.upper()))
        if subject is None:
            raise SystemExit(f"Unknown subject {args.subject}")
        texts = sorted({q.text for q in approved_questions(db, subject.id)})
    if len(texts) < 10:
        raise SystemExit(f"Only {len(texts)} approved questions; upload and review more papers.")
    pairs = pick_pairs(embed_texts(texts), args.n)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["subject_code", "text_a", "text_b", "same_topic"])
        for i, j in pairs:
            writer.writerow([subject.code, texts[i], texts[j], ""])
    print(f"Wrote {len(pairs)} pairs to {args.out}. Fill same_topic with 1 or 0.")


if __name__ == "__main__":
    main()
