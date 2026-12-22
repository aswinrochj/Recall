"""Explanations: which facts pushed a topic's chance up or down, in student language.

1. SHAP values say how much each feature moved this topic's score away from the average topic.
   - LightGBM: shap.TreeExplainer (exact for tree models).
   - Logistic regression: for a linear model on standardised features, SHAP is exactly
     coefficient x standardised value (tests check this against shap.LinearExplainer).
   - Baselines have no learned weights, so their reasons follow the one feature they use.
2. Related features are added up into a few reason groups (e.g. everything about "recent
   exams" together), so a student sees 2-3 clear reasons instead of 13 numbers.
3. Each group becomes a short sentence built from the topic's real feature values.
"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
import shap

from app.ml import scorers
from app.ml.features import FEATURES

GROUPS: dict[str, list[str]] = {
    "history": ["n_prior_sessions", "times_asked", "ask_rate"],
    "last": ["sessions_since_last", "asked_last_1"],
    "recent": ["asked_last_2", "asked_last_3", "recency_rate", "trend"],
    "gap": ["avg_gap"],
    "marks": ["typical_marks"],
    "unit": ["unit_marks_share"],
    "variants": ["n_questions"],
}
# Baselines: the order of reasons that matches what the rule looks at.
BASELINE_GROUPS = {
    "random": ["history", "last"],
    "frequency": ["history", "last", "gap"],
    "recency": ["recent", "history", "last"],
}
MAX_REASONS = 3


def _times(n: int) -> str:
    return "once" if n == 1 else "twice" if n == 2 else f"{n} times"


def _exams(n: int) -> str:
    return "exam" if n == 1 else f"{n} exams"


def reason_text(group: str, row: pd.Series, unit_share_avg: float) -> str | None:
    """A plain sentence for one reason group, from this topic's own numbers."""
    n, times = int(row["n_prior_sessions"]), int(row["times_asked"])
    if group == "history":
        if n == 1:
            return "Asked in the only exam so far"
        return f"Asked in {times} of the last {n} exams"
    if group == "last":
        k = int(row["sessions_since_last"])
        return "Asked in the last exam" if k == 1 else f"Not asked in the last {_exams(k - 1)}"
    if group == "recent":
        last3 = int(row["asked_last_3"])
        if row["trend"] > 0:
            return "Asked more often lately"
        if row["trend"] < 0:
            return "Asked less often lately"
        return f"Asked {_times(last3)} in the last 3 exams" if last3 else "Quiet in recent exams"
    if group == "gap":
        if times < 2:
            return None  # "asked once" is already said by the history reason
        gap = float(row["avg_gap"])
        # Gaps are counted in exams, not years: some subjects have one paper a year.
        if gap <= 1.2:
            return "Comes up almost every exam"
        return f"Comes back about every {round(gap)} exams"
    if group == "marks":
        return f"Usually a {round(float(row['typical_marks']))}-mark question"
    if group == "unit":
        share = float(row["unit_marks_share"])
        weight = "High-weight" if share >= unit_share_avg * 1.2 else "Lower-weight"
        if np.isnan(row["unit"]):
            return f"{weight} unit ({share:.0%} of marks)"
        return f"{weight} unit: Unit {int(row['unit'])} gets {share:.0%} of marks"
    if group == "variants":
        q = int(row["n_questions"])
        return f"{q} versions of this question so far" if q > 1 else None
    return None


def contributions(scorer: scorers.Scorer, rows: pd.DataFrame) -> np.ndarray | None:
    """SHAP values, shape (n_rows, n_features), or None for baselines/untrained models."""
    if not scorer.is_model or getattr(scorer, "single_class", True) or rows.empty:
        return None
    X = rows[FEATURES].astype(float)
    est = scorer.estimator
    if isinstance(scorer, scorers.LogisticModel):
        scaled = est.named_steps["scale"].transform(X)
        return scaled * est.named_steps["clf"].coef_[0]
    with warnings.catch_warnings():  # shap warns that its LightGBM output format changed
        warnings.simplefilter("ignore", UserWarning)
        values = shap.TreeExplainer(est).shap_values(X)
    if isinstance(values, list):  # older shap: one array per class
        values = values[1]
    values = np.asarray(values)
    return values[:, :, 1] if values.ndim == 3 else values


def explain(scorer: scorers.Scorer, rows: pd.DataFrame) -> list[list[dict]]:
    """For every row: up to 3 reasons, strongest first, each {text, direction, group}."""
    if rows.empty:
        return []
    shap_values = contributions(scorer, rows)
    n_units = max(rows["unit"].nunique(), 1)
    unit_share_avg = 1 / n_units
    out = []
    for i, (_, row) in enumerate(rows.iterrows()):
        if shap_values is None:
            order = [(g, 0.0) for g in BASELINE_GROUPS.get(scorer.name, ["history", "last"])]
        else:
            totals = {
                g: float(sum(shap_values[i, FEATURES.index(f)] for f in feats))
                for g, feats in GROUPS.items()
            }
            order = sorted(totals.items(), key=lambda kv: -abs(kv[1]))
        reasons = []
        for group, value in order:
            text = reason_text(group, row, unit_share_avg)
            if text is None or (shap_values is not None and abs(value) < 1e-6):
                continue
            direction = "up" if value > 0 else "down" if value < 0 else "neutral"
            reasons.append(
                {"text": text, "direction": direction, "group": group, "weight": round(value, 4)}
            )
            if len(reasons) == MAX_REASONS:
                break
        out.append(reasons)
    return out
