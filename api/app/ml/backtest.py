"""Walk-forward backtest: pretend each past exam is the "next" exam and check our ranking.

For every exam session T (in calendar order):
    train on every training-table row from sessions BEFORE T (all subjects pooled),
    rank the known topics for exam T, then compare with what exam T really asked.

Metrics per exam (k = 10):
    Precision@10 — of our top 10 topics, how many were really asked
    Recall@10    — of the topics really asked, how many were in our top 10
                   (topics asked for the first time count as misses: we could not know them)
    Hit rate     — share of the exam's marks that were on our top 10 topics
                   ("if you studied our top 10, this much of the paper was on them")
Pooled over all predictions of a model: ROC-AUC (ranking quality, 0.5 = random) and Brier
score (mean squared error of the probabilities, lower is better, honest probabilities matter).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.metrics import brier_score_loss, roc_auc_score

from app.ml import scorers
from app.ml.dataset import season_of

K = 10
MIN_TRAIN_SESSIONS = 2  # need at least two earlier exams in the training rows
MIN_EVAL_EXAMS = 4  # fewer evaluated exams than this = too little evidence for topic level
SIMPLICITY = ["frequency", "recency", "logreg", "lightgbm"]  # tie -> prefer the simpler one


def _tiebreak(subject_id: int, session: int, n: int) -> np.ndarray:
    """Same random tie-break for every scorer, so ties never favour one of them."""
    return np.random.default_rng(subject_id * 100_003 + session).random(n)


def rank_topics(topic_ids: np.ndarray, scores: np.ndarray, tiebreak: np.ndarray) -> list[int]:
    order = np.lexsort((tiebreak, -scores))  # highest score first
    return [int(topic_ids[i]) for i in order]


def exam_metrics(
    ranked: list[int], asked: set[int], marks_by_topic: dict[int, float], k: int = K
) -> dict:
    top = ranked[:k]
    hits = len(set(top) & asked)
    total_marks = sum(marks_by_topic.values())
    return {
        "precision": hits / len(top) if top else 0.0,
        "recall": hits / len(asked) if asked else float("nan"),
        "hit_rate": (
            sum(marks_by_topic.get(t, 0.0) for t in top) / total_marks if total_marks else 0.0
        ),
    }


@dataclass
class BacktestResult:
    per_exam: pd.DataFrame  # one row per (model, subject, exam)
    scored: pd.DataFrame  # one row per (model, subject, exam, topic): prob + target

    @property
    def n_exams(self) -> int:
        return self.per_exam[["subject_id", "session"]].drop_duplicates().shape[0]


def walk_forward(
    table: pd.DataFrame,
    appearances: pd.DataFrame,
    names: list[str] | None = None,
    min_train_sessions: int = MIN_TRAIN_SESSIONS,
) -> BacktestResult:
    names = names or [cls.name for cls in scorers.ALL_SCORERS]
    exam_rows, scored_rows = [], []
    for target in sorted(table["session"].unique()):
        train = table[table["session"] < target]  # <- strictly earlier exams only
        if train["session"].nunique() < min_train_sessions or train["target"].nunique() < 2:
            continue
        test = table[table["session"] == target]
        fitted = {name: scorers.make(name).fit(train) for name in names}
        for subject_id, rows in test.groupby("subject_id"):
            exam = appearances[
                (appearances["subject_id"] == subject_id) & (appearances["session"] == target)
            ]
            asked = set(int(t) for t in exam["topic_id"])
            marks_by_topic = exam.groupby("topic_id")["marks"].sum().astype(float).to_dict()
            topic_ids = rows["topic_id"].to_numpy()
            tiebreak = _tiebreak(int(subject_id), int(target), len(rows))
            for name, scorer in fitted.items():
                probs = scorer.predict(rows)
                ranked = rank_topics(topic_ids, probs, tiebreak)
                exam_rows.append(
                    {
                        "model": name,
                        "subject_id": int(subject_id),
                        "session": int(target),
                        "n_candidates": len(rows),
                        "n_asked": len(asked),
                        "n_train_rows": len(train),
                        **exam_metrics(ranked, asked, marks_by_topic),
                    }
                )
                scored_rows.append(
                    pd.DataFrame(
                        {
                            "model": name,
                            "subject_id": int(subject_id),
                            "session": int(target),
                            "topic_id": topic_ids,
                            "prob": probs,
                            "target": rows["target"].to_numpy(),
                        }
                    )
                )
    per_exam = pd.DataFrame(
        exam_rows,
        columns=[
            "model",
            "subject_id",
            "session",
            "n_candidates",
            "n_asked",
            "n_train_rows",
            "precision",
            "recall",
            "hit_rate",
        ],
    )
    scored = (
        pd.concat(scored_rows, ignore_index=True)
        if scored_rows
        else pd.DataFrame(columns=["model", "subject_id", "session", "topic_id", "prob", "target"])
    )
    return BacktestResult(per_exam=per_exam, scored=scored)


def _pooled(scored: pd.DataFrame) -> dict:
    y = scored["target"].to_numpy(dtype=int)
    p = scored["prob"].to_numpy(dtype=float)
    both = len(np.unique(y)) == 2
    return {
        "roc_auc": float(roc_auc_score(y, p)) if both else None,
        "brier": float(brier_score_loss(y, p)) if len(y) else None,
    }


def _clean(value: float) -> float | None:
    return None if value is None or np.isnan(value) else round(float(value), 4)


def _summary_block(per_exam: pd.DataFrame, scored: pd.DataFrame) -> dict:
    pooled = _pooled(scored)
    return {
        "precision_at_10": _clean(per_exam["precision"].mean()),
        "recall_at_10": _clean(per_exam["recall"].mean()),
        "hit_rate": _clean(per_exam["hit_rate"].mean()),
        "roc_auc": _clean(pooled["roc_auc"]),
        "brier": _clean(pooled["brier"]),
        "n_exams": int(len(per_exam)),
    }


def summarise(result: BacktestResult) -> dict:
    """Overall, per-subject and per-exam numbers for every scorer (JSON-friendly)."""
    pe, sc = result.per_exam, result.scored
    overall = {
        model: _summary_block(pe[pe["model"] == model], sc[sc["model"] == model])
        for model in pe["model"].unique()
    }
    per_subject: dict[str, dict] = {}
    for subject_id in sorted(pe["subject_id"].unique()):
        pe_s, sc_s = pe[pe["subject_id"] == subject_id], sc[sc["subject_id"] == subject_id]
        per_subject[str(subject_id)] = {
            model: _summary_block(pe_s[pe_s["model"] == model], sc_s[sc_s["model"] == model])
            for model in pe_s["model"].unique()
        }
    per_exam = []
    for row in pe.sort_values(["session", "subject_id", "model"]).itertuples():
        year, season = season_of(row.session)
        per_exam.append(
            {
                "model": row.model,
                "subject_id": int(row.subject_id),
                "year": year,
                "season": season,
                "precision_at_10": _clean(row.precision),
                "recall_at_10": _clean(row.recall),
                "hit_rate": _clean(row.hit_rate),
                "n_candidates": int(row.n_candidates),
                "n_asked": int(row.n_asked),
            }
        )
    return {
        "k": K,
        "n_exams": result.n_exams,
        "overall": overall,
        "per_subject": per_subject,
        "per_exam": per_exam,
    }


def choose(summary: dict) -> dict:
    """Pick what to serve: the best non-random scorer by Precision@10 (simpler wins ties).

    If no learned model beats the baselines, we serve the baseline — that is the honest result.
    Topic-level predictions are flagged unreliable when there is too little backtest evidence
    or nothing beats random order; the app then leads with the unit view.
    """
    overall = summary.get("overall", {})
    candidates = [m for m in SIMPLICITY if m in overall]
    if not candidates:
        return {
            "chosen": "frequency",
            "topic_level_reliable": False,
            "reason": "Not enough past exams to test any method yet.",
        }

    def key(m: str) -> tuple:
        return (-(overall[m]["precision_at_10"] or 0.0), SIMPLICITY.index(m))

    chosen = sorted(candidates, key=key)[0]
    chosen_p = overall[chosen]["precision_at_10"] or 0.0
    random_p = (overall.get("random") or {}).get("precision_at_10") or 0.0
    n_exams = summary.get("n_exams", 0)
    if n_exams < MIN_EVAL_EXAMS:
        reliable, reason = (
            False,
            f"Only {n_exams} past exam(s) could be tested (need {MIN_EVAL_EXAMS}).",
        )
    elif chosen_p <= random_p:
        reliable, reason = False, "No method ranked topics better than random order."
    else:
        reliable = True
        reason = (
            f"{scorers.BY_NAME[chosen].label} had the best Precision@10 over {n_exams} past exams."
        )
    return {"chosen": chosen, "topic_level_reliable": reliable, "reason": reason}
