"""Training table: one row per (subject, topic, exam session T).

target = 1 if the topic was asked in exam T, else 0.
Every feature is computed ONLY from exams before T (no data leakage). The loop below makes
that structural: for each T we first cut the history to `session < T`, then compute features
from that cut alone. tests/test_features.py checks it by changing the future and making sure
past rows do not move.

A topic gets a row at T only if it was asked at least once before T. A topic seen for the
first time at T could not have been in our list before that exam, so predicting it would
need knowledge of the future. (Those "new" topics still count as misses in Recall@10.)
"""

import numpy as np
import pandas as pd

FEATURES = [
    "n_prior_sessions",  # how many earlier exams we have for this subject
    "times_asked",  # how many of them asked this topic
    "ask_rate",  # times_asked / n_prior_sessions
    "sessions_since_last",  # 1 = asked in the previous exam
    "avg_gap",  # average exams between appearances (n+1 if asked only once)
    "asked_last_1",  # asked in the last exam (0/1)
    "asked_last_2",  # times asked in the last 2 exams
    "asked_last_3",  # times asked in the last 3 exams
    "typical_marks",  # median marks when it was asked
    "unit_marks_share",  # share of all earlier marks that went to this topic's unit
    "n_questions",  # number of earlier questions (variants) in this topic
    "trend",  # ask rate in the recent half minus the older half
    "recency_rate",  # ask rate where recent exams count more (weight 0.7 per exam back)
]
RECENCY_DECAY = 0.7
ID_COLUMNS = ["subject_id", "topic_id", "unit", "session"]


def _unit_of_topic(appearances: pd.DataFrame) -> dict[int, float]:
    """The unit a topic belongs to (most common unit among its questions; syllabus fact)."""
    out: dict[int, float] = {}
    for topic_id, units in appearances.dropna(subset=["unit"]).groupby("topic_id")["unit"]:
        out[int(topic_id)] = float(units.mode().iloc[0])
    return out


def topic_rows_at(
    subject_id: int,
    target_session: int,
    prior_sessions: list[int],
    prior: pd.DataFrame,
    topic_unit: dict[int, float],
) -> list[dict]:
    """Features for every known topic, computed from `prior` (exams before target) only."""
    n = len(prior_sessions)
    position = {s: i for i, s in enumerate(prior_sessions)}
    total_marks = float(prior["marks"].sum()) or 1.0
    unit_marks = prior.dropna(subset=["unit"]).groupby("unit")["marks"].sum()
    rows = []
    for topic_id, tp in prior.groupby("topic_id"):
        asked = sorted(position[s] for s in tp["session"].unique())
        times = len(asked)
        gaps = np.diff(asked)
        recent_half = [p for p in asked if p >= n / 2]
        older_half = [p for p in asked if p < n / 2]
        half = max(n / 2, 1)
        unit = topic_unit.get(int(topic_id), np.nan)
        weights = RECENCY_DECAY ** np.arange(n - 1, -1, -1)  # oldest exam -> smallest weight
        recency = float(weights[asked].sum() / weights.sum())
        rows.append(
            {
                "subject_id": subject_id,
                "topic_id": int(topic_id),
                "unit": unit,
                "session": target_session,
                "n_prior_sessions": n,
                "times_asked": times,
                "ask_rate": times / n,
                "sessions_since_last": n - asked[-1],
                "avg_gap": float(gaps.mean()) if len(gaps) else float(n + 1),
                "asked_last_1": int(asked[-1] == n - 1),
                "asked_last_2": sum(p >= n - 2 for p in asked),
                "asked_last_3": sum(p >= n - 3 for p in asked),
                "typical_marks": float(tp["marks"].median()),
                "unit_marks_share": (
                    float(unit_marks.get(unit, 0.0)) / total_marks if not np.isnan(unit) else 0.0
                ),
                "n_questions": len(tp),
                "trend": (len(recent_half) - len(older_half)) / half if n >= 2 else 0.0,
                "recency_rate": recency,
            }
        )
    return rows


def build_training_table(appearances: pd.DataFrame, sessions: pd.DataFrame) -> pd.DataFrame:
    """Rows for every exam session that has at least one earlier exam, with targets."""
    rows = []
    for subject_id, subject_sessions in sessions.groupby("subject_id"):
        order = sorted(subject_sessions["session"].unique())
        app = appearances[appearances["subject_id"] == subject_id]
        topic_unit = _unit_of_topic(app)
        for i, target in enumerate(order[1:], start=1):
            prior = app[app["session"] < target]  # <- the leakage guard
            asked_now = set(app.loc[app["session"] == target, "topic_id"])
            for row in topic_rows_at(int(subject_id), int(target), order[:i], prior, topic_unit):
                row["target"] = int(row["topic_id"] in asked_now)
                rows.append(row)
    return pd.DataFrame(rows, columns=ID_COLUMNS + FEATURES + ["target"])


def build_next_exam_rows(
    appearances: pd.DataFrame, sessions: pd.DataFrame, subject_id: int
) -> pd.DataFrame:
    """Feature rows for the exam after the latest one we have (no target: it hasn't happened)."""
    order = sorted(sessions.loc[sessions["subject_id"] == subject_id, "session"].unique())
    if not order:
        return pd.DataFrame(columns=ID_COLUMNS + FEATURES)
    app = appearances[appearances["subject_id"] == subject_id]
    rows = topic_rows_at(subject_id, int(order[-1]) + 1, order, app, _unit_of_topic(app))
    return pd.DataFrame(rows, columns=ID_COLUMNS + FEATURES)


def asked_by_session(appearances: pd.DataFrame, subject_id: int) -> dict[int, set[int]]:
    """Topics actually asked in each exam (used for Recall@10, including brand-new topics)."""
    app = appearances[appearances["subject_id"] == subject_id]
    return {int(s): set(g["topic_id"]) for s, g in app.groupby("session")}
