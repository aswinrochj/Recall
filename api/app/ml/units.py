"""Unit level: what share of the next exam's marks each syllabus unit is expected to get.

This is coarser than topics but much more stable with little data, so it is the fallback when
topic-level evidence is thin. Methods (all use only earlier exams):
    uniform          every unit gets the same share (the baseline to beat)
    last_exam        shares from the previous exam
    average          mean share over all earlier exams
    recency_weighted average where each step back weighs 0.7 of the next (recent counts more)
Evaluated walk-forward with MAE: mean absolute error in share points per unit.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.ml.dataset import season_of

DECAY = 0.7
METHODS = ["uniform", "last_exam", "average", "recency_weighted"]


def shares_by_session(appearances: pd.DataFrame, subject_id: int) -> pd.DataFrame:
    """Rows = exam sessions, columns = unit numbers, values = share of that exam's marks."""
    app = appearances[(appearances["subject_id"] == subject_id) & appearances["unit"].notna()]
    if app.empty:
        return pd.DataFrame()
    marks = app.pivot_table(
        index="session", columns="unit", values="marks", aggfunc="sum", fill_value=0.0
    ).astype(float)
    return marks.div(marks.sum(axis=1), axis=0).sort_index()


def predict_shares(history: pd.DataFrame, method: str) -> pd.Series:
    """Expected shares for the exam after `history` (rows in time order)."""
    units = history.columns
    if method == "uniform" or history.empty:
        return pd.Series(1 / len(units), index=units) if len(units) else pd.Series(dtype=float)
    if method == "last_exam":
        return history.iloc[-1]
    if method == "average":
        return history.mean()
    if method == "recency_weighted":
        weights = DECAY ** np.arange(len(history) - 1, -1, -1)
        return (history.mul(weights, axis=0).sum()) / weights.sum()
    raise ValueError(f"unknown method {method}")


def unit_backtest(appearances: pd.DataFrame, sessions: pd.DataFrame) -> dict:
    """MAE per method, overall and per exam, for every exam that has an earlier exam."""
    rows = []
    for subject_id in sorted(sessions["subject_id"].unique()):
        shares = shares_by_session(appearances, int(subject_id))
        for i in range(1, len(shares)):
            history, actual = shares.iloc[:i], shares.iloc[i]
            year, season = season_of(int(shares.index[i]))
            for method in METHODS:
                predicted = predict_shares(history, method)
                rows.append(
                    {
                        "method": method,
                        "subject_id": int(subject_id),
                        "year": year,
                        "season": season,
                        "mae": float((predicted - actual).abs().mean()),
                    }
                )
    df = pd.DataFrame(rows, columns=["method", "subject_id", "year", "season", "mae"])
    overall = {
        m: {"mae": round(float(g["mae"].mean()), 4), "n_exams": int(len(g))}
        for m, g in df.groupby("method")
    }
    return {
        "overall": overall,
        "per_exam": df.round({"mae": 4}).to_dict("records"),
        "chosen": choose_method(overall),
    }


def choose_method(overall: dict) -> str:
    """Lowest MAE wins; ties and 'no evidence yet' go to recency_weighted."""
    if not overall:
        return "recency_weighted"
    return min(
        overall,
        key=lambda m: (overall[m]["mae"], 0 if m == "recency_weighted" else METHODS.index(m) + 1),
    )


def next_exam_shares(appearances: pd.DataFrame, subject_id: int, method: str) -> dict[int, float]:
    shares = shares_by_session(appearances, subject_id)
    if shares.empty:
        return {}
    return {int(u): float(v) for u, v in predict_shares(shares, method).items()}
