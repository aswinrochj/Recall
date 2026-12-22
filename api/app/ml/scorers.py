"""Everything that can rank topics: three baselines and two learned models.

Each scorer has the same two methods:
    fit(train)      -> learn from training-table rows (baselines learn little or nothing)
    predict(rows)   -> probability that each topic is asked in that exam (0..1)

Baselines come first on purpose: a model is only worth using if it beats them.

Class imbalance: most known topics are NOT asked in a given exam, so the models train with
"balanced" class weights (each class counts equally). That pushes every probability up, which
would make "72% chance" lie. We undo the shift afterwards with a prior correction:
    corrected logit = balanced logit + log(base_rate / (1 - base_rate))
The ranking does not change; the probabilities become honest again (checked with Brier score).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.ml.features import FEATURES

EPS = 1e-6


def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, EPS, 1 - EPS)
    return np.log(p / (1 - p))


def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 1 / (1 + np.exp(-z))


def prior_correct(p_balanced: np.ndarray, base_rate: float) -> np.ndarray:
    """Turn a probability from a class-balanced model back into a real-world probability.

    A balanced model behaves as if half the rows were positive (prior 0.5, logit 0).
    Shifting the logit by the true prior's logit restores the real base rate.
    """
    return _sigmoid(_logit(p_balanced) + _logit(np.array(base_rate)))


class Scorer:
    name = "scorer"
    label = "Scorer"
    is_model = False  # True for learned models (they get SHAP explanations)

    def fit(self, train: pd.DataFrame) -> Scorer:
        self.base_rate = float(train["target"].mean()) if len(train) else 0.5
        return self

    def predict(self, rows: pd.DataFrame) -> np.ndarray:
        raise NotImplementedError


class RandomBaseline(Scorer):
    """Random order. Probability = how often any known topic gets asked (the base rate)."""

    name = "random"
    label = "Random order"

    def __init__(self, seed: int = 0):
        self.seed = seed

    def predict(self, rows: pd.DataFrame) -> np.ndarray:
        rng = np.random.default_rng(self.seed + len(rows))
        # The tiny jitter only decides the order; it does not change Brier in any real way.
        return np.full(len(rows), self.base_rate) + rng.uniform(0, 1e-9, len(rows))


PRIOR_EXAMS = 2  # smoothing strength: as if we had seen 2 extra exams at the base rate


def shrink(rate: np.ndarray, n_exams: np.ndarray, base_rate: float) -> np.ndarray:
    """Pull a rate from few exams toward the base rate ("asked 1 of 1" is not a 100% chance).

    (rate * n + PRIOR_EXAMS * base) / (n + PRIOR_EXAMS). Inside one exam every topic has the
    same n, so the ranking does not change; only the % becomes honest.
    """
    return (rate * n_exams + PRIOR_EXAMS * base_rate) / (n_exams + PRIOR_EXAMS)


class FrequencyBaseline(Scorer):
    """'Asked most often so far' — share of earlier exams that asked the topic (smoothed)."""

    name = "frequency"
    label = "Most asked so far"

    def predict(self, rows: pd.DataFrame) -> np.ndarray:
        n = rows["n_prior_sessions"].to_numpy(dtype=float)
        return shrink(rows["ask_rate"].to_numpy(dtype=float), n, self.base_rate)


class RecencyBaseline(Scorer):
    """Frequency where recent exams count more (each step back weighs 0.7 of the next)."""

    name = "recency"
    label = "Most asked recently"

    def predict(self, rows: pd.DataFrame) -> np.ndarray:
        n = rows["n_prior_sessions"].to_numpy(dtype=float)
        return shrink(rows["recency_rate"].to_numpy(dtype=float), n, self.base_rate)


class _LearnedModel(Scorer):
    is_model = True

    def _make(self, n_rows: int):  # pragma: no cover - overridden
        raise NotImplementedError

    def fit(self, train: pd.DataFrame) -> Scorer:
        super().fit(train)
        y = train["target"].to_numpy(dtype=int)
        self.single_class = len(np.unique(y)) < 2
        if not self.single_class:
            self.estimator = self._make(len(train))
            self.estimator.fit(train[FEATURES].astype(float), y)
        return self

    def predict_balanced(self, rows: pd.DataFrame) -> np.ndarray:
        return self.estimator.predict_proba(rows[FEATURES].astype(float))[:, 1]

    def predict(self, rows: pd.DataFrame) -> np.ndarray:
        if self.single_class:  # nothing to learn from: fall back to the base rate
            return np.full(len(rows), self.base_rate)
        return prior_correct(self.predict_balanced(rows), self.base_rate)


class LogisticModel(_LearnedModel):
    """Logistic regression on standardised features: simple, explainable, hard to overfit."""

    name = "logreg"
    label = "Logistic regression"

    def _make(self, n_rows: int):
        return Pipeline(
            [
                ("scale", StandardScaler()),
                ("clf", LogisticRegression(C=1.0, class_weight="balanced", max_iter=2000)),
            ]
        )


class LightGBMModel(_LearnedModel):
    """Gradient-boosted trees, kept small (shallow trees, few leaves) because data is small."""

    name = "lightgbm"
    label = "LightGBM"

    def _make(self, n_rows: int):
        return LGBMClassifier(
            n_estimators=150,
            learning_rate=0.05,
            num_leaves=7,
            max_depth=3,
            min_child_samples=max(3, min(20, n_rows // 20)),
            subsample=0.8,
            subsample_freq=1,
            colsample_bytree=0.8,
            reg_lambda=1.0,
            class_weight="balanced",
            random_state=0,
            verbose=-1,
        )


BASELINES = [RandomBaseline, FrequencyBaseline, RecencyBaseline]
MODELS = [LogisticModel, LightGBMModel]
ALL_SCORERS = BASELINES + MODELS
BY_NAME = {cls.name: cls for cls in ALL_SCORERS}


def make(name: str) -> Scorer:
    return BY_NAME[name]()
