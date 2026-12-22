"""Choose the clustering threshold with evidence, using hand-labelled question pairs.

Input CSV (one row per pair, labelled by a person):
    subject_code,text_a,text_b,same_topic
    EC3401,"Explain the RSA algorithm.","Encrypt M = 8 using RSA with p = 11...",1

For each setting (threshold x boilerplate stripping) we cluster all labelled questions of each
subject and check every pair: "same cluster?" vs the human label.
  precision = of pairs we put together, how many truly belong together
  recall    = of pairs that truly belong together, how many we put together
  F1        = balance of the two
The best F1 wins (ties -> higher precision, because merging different topics hurts the
predictions more than splitting one topic into two).

Run (inside the api container):
    python -m app.ml.eval_clustering --pairs /data/ml/labelled_pairs.csv --out /data/ml/reports
"""

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from app.ml.clustering import cluster
from app.ml.embeddings import embed_texts

MIN_PAIRS = 20
RECOMMENDED_PAIRS = 100
DEFAULT_GRID = [round(x, 2) for x in np.arange(0.15, 0.66, 0.05)]


@dataclass
class Pair:
    subject: str
    a: str
    b: str
    same: bool


@dataclass
class Score:
    threshold: float
    strip_boilerplate: bool
    precision: float
    recall: float
    f1: float
    tp: int
    fp: int
    fn: int
    tn: int


def load_pairs(path: Path) -> list[Pair]:
    pairs = []
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            label = (row.get("same_topic") or "").strip()
            if label not in ("0", "1"):
                continue  # unlabelled rows are skipped
            pairs.append(
                Pair(row["subject_code"].strip(), row["text_a"], row["text_b"], label == "1")
            )
    return pairs


def prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1


def score_setting(pairs: list[Pair], threshold: float, strip: bool, embed=embed_texts) -> Score:
    tp = fp = fn = tn = 0
    for subject in sorted({p.subject for p in pairs}):
        subject_pairs = [p for p in pairs if p.subject == subject]
        texts = sorted({t for p in subject_pairs for t in (p.a, p.b)})
        index = {t: i for i, t in enumerate(texts)}
        labels = cluster(embed(texts, strip_boilerplate=strip), threshold)
        for p in subject_pairs:
            predicted = labels[index[p.a]] == labels[index[p.b]]
            if predicted and p.same:
                tp += 1
            elif predicted:
                fp += 1
            elif p.same:
                fn += 1
            else:
                tn += 1
    precision, recall, f1 = prf(tp, fp, fn)
    return Score(
        threshold, strip, round(precision, 3), round(recall, 3), round(f1, 3), tp, fp, fn, tn
    )


def evaluate(pairs: list[Pair], grid: list[float], embed=embed_texts) -> list[Score]:
    return [score_setting(pairs, t, s, embed) for s in (True, False) for t in grid]


def best(scores: list[Score]) -> Score:
    return max(scores, key=lambda s: (s.f1, s.precision))


def write_report(pairs: list[Pair], scores: list[Score], out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    winner = best(scores)
    positives = sum(p.same for p in pairs)
    lines = [
        "# Topic clustering evaluation",
        "",
        f"Labelled pairs: **{len(pairs)}** ({positives} same-topic, {len(pairs) - positives} "
        "different-topic), subjects: " + ", ".join(sorted({p.subject for p in pairs})),
        "",
    ]
    if len(pairs) < RECOMMENDED_PAIRS:
        lines += [
            f"> Warning: fewer than {RECOMMENDED_PAIRS} pairs. Treat these numbers as rough.",
            "",
        ]
    lines += [
        f"**Chosen:** threshold `{winner.threshold}`, boilerplate stripping "
        f"`{'on' if winner.strip_boilerplate else 'off'}` -> precision {winner.precision}, "
        f"recall {winner.recall}, F1 {winner.f1}",
        "",
        "| strip boilerplate | threshold | precision | recall | F1 | TP | FP | FN | TN |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for s in scores:
        mark = " **(chosen)**" if s == winner else ""
        lines.append(
            f"| {'on' if s.strip_boilerplate else 'off'} | {s.threshold}{mark} | {s.precision} "
            f"| {s.recall} | {s.f1} | {s.tp} | {s.fp} | {s.fn} | {s.tn} |"
        )
    report = out_dir / "clustering_eval.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out_dir / "clustering_eval.json").write_text(
        json.dumps({"chosen": asdict(winner), "scores": [asdict(s) for s in scores]}, indent=2),
        encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--pairs", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("reports"))
    args = parser.parse_args()
    pairs = load_pairs(args.pairs)
    if len(pairs) < MIN_PAIRS:
        raise SystemExit(f"Need at least {MIN_PAIRS} labelled pairs, found {len(pairs)}.")
    scores = evaluate(pairs, DEFAULT_GRID)
    report = write_report(pairs, scores, args.out)
    w = best(scores)
    print(f"Best: threshold={w.threshold} strip={w.strip_boilerplate} F1={w.f1}. Report: {report}")


if __name__ == "__main__":
    main()
