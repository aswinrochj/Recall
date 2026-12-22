"""Baselines, models, walk-forward backtest, unit level and the evaluation report.

All data here is synthetic (tests/synthetic.py): these are checks of the code, not results.
"""

import json

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ml import backtest, scorers, units
from app.ml.backtest import choose, exam_metrics, summarise, walk_forward
from app.ml.features import build_training_table
from app.ml.report import render_markdown
from app.ml.train import load_scorer, train
from app.models import ModelRun
from tests import synthetic


@pytest.fixture(scope="module")
def data():
    appearances, sessions = synthetic.history()
    return appearances, sessions, build_training_table(appearances, sessions)


# ---- metrics --------------------------------------------------------------------------------


def test_exam_metrics_by_hand() -> None:
    ranked = [1, 2, 3, 4]
    asked = {2, 4, 9}  # 9 = brand-new topic we could not rank
    marks = {2: 13.0, 4: 2.0, 9: 15.0}
    m = exam_metrics(ranked, asked, marks, k=3)  # top 3 = 1, 2, 3 -> one hit
    assert m["precision"] == pytest.approx(1 / 3)
    assert m["recall"] == pytest.approx(1 / 3)  # new topic counts as a miss
    assert m["hit_rate"] == pytest.approx(13 / 30)


def test_prior_correction_restores_base_rate_and_keeps_order() -> None:
    p = np.array([0.2, 0.5, 0.9])
    corrected = scorers.prior_correct(p, base_rate=0.25)
    assert corrected[1] == pytest.approx(0.25)  # balanced "coin flip" -> real base rate
    assert list(np.argsort(corrected)) == list(np.argsort(p))


def test_ties_are_broken_the_same_way_for_everyone() -> None:
    ids, scores = np.array([10, 11, 12]), np.zeros(3)
    tb = backtest._tiebreak(1, 4040, 3)
    assert backtest.rank_topics(ids, scores, tb) == backtest.rank_topics(ids, scores, tb)


# ---- walk-forward ---------------------------------------------------------------------------


def test_training_never_sees_the_exam_being_predicted(data, monkeypatch) -> None:
    appearances, _, table = data
    seen: list[tuple[int, int]] = []
    real_make = scorers.make

    def spy(name):
        scorer = real_make(name)
        real_fit = scorer.fit

        def fit(train):
            seen.append(int(train["session"].max()))
            return real_fit(train)

        scorer.fit = fit
        return scorer

    monkeypatch.setattr(scorers, "make", spy)
    result = walk_forward(table, appearances, names=["frequency"])
    tested = sorted(result.per_exam["session"].unique())
    assert len(seen) == len(tested)
    assert all(max_train < test for max_train, test in zip(seen, tested, strict=True))


def test_backtest_skips_exams_without_enough_history(data) -> None:
    appearances, sessions, table = data
    result = walk_forward(table, appearances, names=["frequency"])
    first_two = sorted(sessions["session"].unique())[:2]
    # session 1 has no rows (no history); session 2 trains on 1 exam only -> skipped
    assert not set(first_two) & set(result.per_exam["session"])
    assert result.n_exams == 2 * (10 - 3)  # 2 subjects x (10 exams - first 3)


def test_models_learn_a_pattern_the_baselines_cannot(data) -> None:
    """Alternating topics are invisible to plain frequency; a model using 'asked last exam'
    should rank them better. This is a code check on synthetic data, not a result."""
    appearances, _, table = data
    summary = summarise(walk_forward(table, appearances))
    o = summary["overall"]
    assert o["random"]["roc_auc"] == pytest.approx(0.5, abs=0.1)
    for model in ("logreg", "lightgbm"):
        assert o[model]["precision_at_10"] > o["frequency"]["precision_at_10"]
        assert o[model]["roc_auc"] > o["frequency"]["roc_auc"] + 0.1
        assert o[model]["brier"] < o["random"]["brier"]
    json.dumps(summary)  # JSON-safe (goes into ModelRun.metrics)


def test_baseline_rates_are_smoothed_toward_the_base_rate() -> None:
    rows = pd.DataFrame({"n_prior_sessions": [1, 8], "ask_rate": [1.0, 1.0]})
    train_rows = pd.DataFrame({"target": [1, 0, 0, 0]})  # base rate 0.25
    p = scorers.FrequencyBaseline().fit(train_rows).predict(rows)
    assert p[0] == pytest.approx((1 * 1 + 2 * 0.25) / 3)  # 1 of 1 exams -> 50%, not 100%
    assert p[1] == pytest.approx((8 + 0.5) / 10)  # more evidence -> closer to the raw rate


def test_single_class_training_falls_back_to_base_rate() -> None:
    train_rows = pd.DataFrame({f: [1.0, 2.0] for f in scorers.FEATURES} | {"target": [0, 0]})
    model = scorers.LightGBMModel().fit(train_rows)
    assert list(model.predict(train_rows)) == [0.0, 0.0]


# ---- choosing what to serve -----------------------------------------------------------------


def _summary(n_exams: int, **precisions: float) -> dict:
    return {
        "n_exams": n_exams,
        "overall": {m: {"precision_at_10": p} for m, p in precisions.items()},
    }


def test_choose_prefers_simpler_on_ties_and_flags_thin_data() -> None:
    d = choose(_summary(10, random=0.3, frequency=0.6, logreg=0.6, lightgbm=0.5))
    assert d["chosen"] == "frequency" and d["topic_level_reliable"]
    d = choose(_summary(10, random=0.3, frequency=0.5, lightgbm=0.7))
    assert d["chosen"] == "lightgbm"
    d = choose(_summary(2, random=0.3, frequency=0.5, lightgbm=0.7))
    assert not d["topic_level_reliable"] and "Only 2" in d["reason"]
    d = choose(_summary(10, random=0.5, frequency=0.4, logreg=0.5))
    assert not d["topic_level_reliable"]
    assert choose({"n_exams": 0, "overall": {}})["chosen"] == "frequency"


# ---- unit level -----------------------------------------------------------------------------


def test_unit_share_methods_by_hand() -> None:
    history = pd.DataFrame({1: [0.6, 0.2], 2: [0.4, 0.8]}, index=[4040, 4041])
    assert units.predict_shares(history, "uniform").tolist() == [0.5, 0.5]
    assert units.predict_shares(history, "last_exam").tolist() == [0.2, 0.8]
    assert units.predict_shares(history, "average").tolist() == pytest.approx([0.4, 0.6])
    # weights 0.7 (older) and 1.0 (newer)
    rw = units.predict_shares(history, "recency_weighted")
    assert rw[1] == pytest.approx((0.7 * 0.6 + 0.2) / 1.7)
    assert rw.sum() == pytest.approx(1.0)


def test_unit_backtest_mae(data) -> None:
    appearances, sessions, _ = data
    result = units.unit_backtest(appearances, sessions)
    assert set(result["overall"]) == set(units.METHODS)
    assert result["overall"]["uniform"]["n_exams"] == 2 * 9
    assert result["chosen"] in units.METHODS
    shares = units.next_exam_shares(appearances, 1, "average")
    assert sum(shares.values()) == pytest.approx(1.0)


# ---- end to end with the database -----------------------------------------------------------


def test_train_saves_versioned_model_run_and_report(db: Session, tmp_path) -> None:
    synthetic.seed_db(db, "EC3401", n_exams=8)
    synthetic.seed_db(db, "CS3491", n_exams=8, seed=1)
    first = train(db, artifact_dir=tmp_path / "models", report_dir=tmp_path / "reports")
    second = train(db, artifact_dir=tmp_path / "models", report_dir=tmp_path / "reports")

    active = db.scalars(select(ModelRun).where(ModelRun.is_active)).all()
    assert [r.version for r in active] == [second.run.version] != [first.run.version]
    m = second.run.metrics
    assert m["data"]["n_subjects"] == 2 and m["data"]["n_sessions"] == 16
    assert set(m["summary"]["overall"]) == {"random", "frequency", "recency", "logreg", "lightgbm"}
    assert m["decision"]["chosen"] == second.run.model_type
    assert sorted(m["subject_codes"].values()) == ["CS3491", "EC3401"]

    scorer = load_scorer(second.run)  # the saved file loads and predicts
    rows = build_training_table(second.appearances, second.sessions).head(5)
    assert np.all((scorer.predict(rows) >= 0) & (scorer.predict(rows) <= 1))

    report = (tmp_path / "reports" / "evaluation.md").read_text()
    assert "Precision@10" in report and "Likely, not guaranteed" in report
    assert "xychart-beta" in report
    assert json.loads((tmp_path / "reports" / "evaluation.json").read_text())["version"]


def test_report_warns_when_topic_level_is_unreliable() -> None:
    metrics = {
        "version": "v",
        "created_at": "now",
        "data": {
            "n_subjects": 1,
            "n_sessions": 2,
            "n_questions": 5,
            "n_topics": 3,
            "n_rows": 3,
            "positive_rate": 0.5,
        },
        "summary": {"overall": {}, "per_subject": {}, "per_exam": []},
        "decision": choose({"n_exams": 0, "overall": {}}),
        "units": {"overall": {}, "chosen": "recency_weighted"},
    }
    md = render_markdown(metrics)
    assert "not reliable yet" in md and "Not enough past exams" in md
