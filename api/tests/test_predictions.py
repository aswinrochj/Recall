"""SHAP explanations, the recompute job and the prediction API (synthetic data: code checks)."""

from contextlib import nullcontext

import numpy as np
import pandas as pd
import pytest
import shap
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.jobs import recompute_subject, retrain_all
from app.main import app
from app.ml import scorers
from app.ml.explain import contributions, explain, reason_text
from app.ml.features import FEATURES, build_training_table
from app.ml.predict import chance_label
from app.models import ModelRun, Prediction, Subject, Topic
from app.queue import get_enqueue_retrain, get_job_status
from tests import synthetic
from tests.conftest import login
from tests.fake_embed import fake_embed


@pytest.fixture(scope="module")
def table() -> pd.DataFrame:
    return build_training_table(*synthetic.history())


# ---- SHAP -----------------------------------------------------------------------------------


def test_linear_contributions_equal_shap_linear_explainer(table) -> None:
    model = scorers.LogisticModel().fit(table)
    rows = table.head(20)
    ours = contributions(model, rows)
    clf = model.estimator.named_steps["clf"]
    scaled = model.estimator.named_steps["scale"].transform(rows[FEATURES].astype(float))
    background = shap.maskers.Independent(np.zeros((1, len(FEATURES))))  # = training mean
    theirs = shap.LinearExplainer(clf, background).shap_values(scaled)
    assert np.allclose(ours, theirs, atol=1e-8)


def test_tree_shap_adds_up_to_the_model_output(table) -> None:
    model = scorers.LightGBMModel().fit(table)
    rows = table.head(20)
    values = contributions(model, rows)
    base = shap.TreeExplainer(model.estimator).expected_value
    base = np.ravel(base)[-1]  # one value (or one per class) depending on shap version
    raw = model.estimator.predict(rows[FEATURES].astype(float), raw_score=True)
    assert np.allclose(values.sum(axis=1) + base, raw, atol=1e-5)


def test_reason_sentences_use_real_values() -> None:
    row = pd.Series(
        {
            "n_prior_sessions": 8,
            "times_asked": 5,
            "sessions_since_last": 3,
            "asked_last_3": 0,
            "trend": 0.0,
            "avg_gap": 2.0,
            "typical_marks": 13.0,
            "unit_marks_share": 0.31,
            "unit": 4.0,
            "n_questions": 1,
        }
    )
    assert reason_text("history", row, 0.2) == "Asked in 5 of the last 8 exams"
    assert reason_text("last", row, 0.2) == "Not asked in the last 2 exams"
    assert reason_text("gap", row, 0.2) == "Comes back about every 2 exams"
    assert reason_text("marks", row, 0.2) == "Usually a 13-mark question"
    assert reason_text("unit", row, 0.2) == "High-weight unit: Unit 4 gets 31% of marks"
    assert reason_text("variants", row, 0.2) is None  # one version: nothing worth saying
    row["sessions_since_last"] = 1
    assert reason_text("last", row, 0.2) == "Asked in the last exam"


def test_explain_gives_up_to_three_strongest_reasons(table) -> None:
    rows = table.head(10)
    for model in (scorers.LightGBMModel().fit(table), scorers.FrequencyBaseline().fit(table)):
        out = explain(model, rows)
        assert len(out) == len(rows)
        for reasons in out:
            assert 1 <= len(reasons) <= 3
            assert all(r["direction"] in {"up", "down", "neutral"} and r["text"] for r in reasons)
            weights = [abs(r["weight"]) for r in reasons]
            assert weights == sorted(weights, reverse=True)


# ---- job + API ------------------------------------------------------------------------------


@pytest.fixture
def predicted(db: Session, tmp_path) -> tuple[Subject, Subject]:
    ec = synthetic.seed_db(db, "EC3401", n_exams=8, manual=True)
    cs = synthetic.seed_db(db, "CS3491", n_exams=8, seed=1, manual=True)
    db.commit()
    out = recompute_subject(
        ec.id,
        session_factory=lambda: nullcontext(db),
        embed=fake_embed,
        artifact_dir=tmp_path / "models",
        report_dir=tmp_path / "reports",
    )
    assert out["model_version"] and out["manual_topics_kept"] == len(synthetic.KINDS)
    return ec, cs


def test_job_writes_topic_and_unit_predictions(db: Session, predicted) -> None:
    ec, _ = predicted
    preds = db.scalars(select(Prediction).where(Prediction.subject_id == ec.id)).all()
    topic_preds = [p for p in preds if p.level == "topic"]
    unit_preds = [p for p in preds if p.level == "unit"]
    known = db.scalars(select(Topic.id).where(Topic.subject_id == ec.id)).all()
    asked_topics = {p.topic_id for p in topic_preds}
    assert asked_topics <= set(known) and len(asked_topics) >= 12
    assert all(0 <= p.probability <= 1 and p.reasons for p in topic_preds)
    # latest synthetic exam = Nov/Dec 2021 -> next exam = Apr/May 2022
    assert {(p.target_year, p.target_season) for p in preds} == {(2022, "apr_may")}
    assert sum(p.expected_share for p in unit_preds) == pytest.approx(1.0, abs=1e-3)


def test_prediction_api(client, db: Session, predicted) -> None:
    ec, _ = predicted
    assert client.get(f"/subjects/{ec.id}/predictions").status_code == 401
    login(client, "priya@college.edu")

    body = client.get(f"/subjects/{ec.id}/predictions").json()
    assert body["note"] == "Likely, not guaranteed"
    assert body["target"] == {"year": 2022, "season": "apr_may"}
    assert body["model"]["method"] in scorers.BY_NAME
    probs = [t["probability"] for t in body["topics"]]
    assert probs == sorted(probs, reverse=True)
    top = body["topics"][0]
    assert len(top["history"]) == len(body["exams"]) == 8
    assert top["asked_count"] == sum(d["asked"] for d in top["history"])
    assert all(t["chance"] == chance_label(t["probability"]) for t in body["topics"])
    assert top["reasons"] and top["unit_name"]
    assert [u["number"] for u in body["units"]] == [1, 2, 3, 4, 5]
    assert all(len(u["history"]) == 8 for u in body["units"])

    best = client.get("/predictions/top?limit=3").json()
    assert len(best) == 3 and best[0]["probability"] >= best[-1]["probability"]
    # the dashboard shows the same reliability verdict as the subject page
    assert {t["reliable"] for t in best} == {body["model"]["topic_level_reliable"]}

    insight = client.get(f"/topics/{top['topic_id']}/prediction").json()
    assert insight["probability"] == top["probability"]
    assert len(insight["related"]) == 3 and insight["note"] == "Likely, not guaranteed"

    perf = client.get("/model/performance").json()
    assert set(perf["overall"]) == {"random", "frequency", "recency", "logreg", "lightgbm"}
    assert perf["model"]["version"] == body["model"]["version"]


def test_public_stats_and_empty_states(client, db: Session) -> None:
    empty = Subject(code="MA3401", name="Maths", regulation=2021, semester=4)
    db.add(empty)
    db.commit()
    stats = client.get("/stats").json()  # public: no login
    assert stats["backtest_hit_rate"] is None and stats["papers"] == 0
    login(client, "priya@college.edu")
    body = client.get(f"/subjects/{empty.id}/predictions").json()
    assert body["topics"] == [] and body["model"] is None and body["target"] is None
    assert client.get("/model/performance").json()["model"] is None
    assert client.get("/subjects/999999/predictions").status_code == 404


def test_recluster_endpoint_is_admin_only_and_enqueues(client, db, recompute_calls) -> None:
    subject = Subject(code="EC3401", name="Networks", regulation=2021, semester=4)
    db.add(subject)
    db.commit()
    login(client, "priya@college.edu")
    assert client.post(f"/subjects/{subject.id}/recluster").status_code == 403
    login(client, "admin@college.edu")
    assert client.post(f"/subjects/{subject.id}/recluster").status_code == 202
    assert recompute_calls == [subject.id]


# ---- train from the website ----------------------------------------------------------------


def test_retrain_job_trains_and_rewrites_predictions(db: Session, tmp_path) -> None:
    ec = synthetic.seed_db(db, "EC3401", n_exams=8, manual=True)
    db.commit()
    out = retrain_all(
        session_factory=lambda: nullcontext(db),
        artifact_dir=tmp_path / "models",
        report_dir=tmp_path / "reports",
    )
    run = db.scalar(select(ModelRun).where(ModelRun.is_active))
    assert run is not None and out["model_version"] == run.version
    assert out["chosen"] == run.metrics["decision"]["chosen"]
    assert out["method_label"] == scorers.BY_NAME[out["chosen"]].label
    assert db.scalars(select(Prediction).where(Prediction.subject_id == ec.id)).first()


@pytest.fixture
def retrain_calls():
    calls: list[str] = []

    def enqueue() -> str:
        calls.append("job-1")
        return "job-1"

    app.dependency_overrides[get_enqueue_retrain] = lambda: enqueue
    app.dependency_overrides[get_job_status] = lambda: (
        lambda job_id: {"status": "finished" if job_id == "job-1" else "unknown"}
    )
    yield calls
    app.dependency_overrides.pop(get_enqueue_retrain, None)
    app.dependency_overrides.pop(get_job_status, None)


def test_retrain_endpoint_is_admin_only_and_reports_status(client, retrain_calls) -> None:
    assert client.post("/admin/retrain").status_code == 401
    login(client, "priya@college.edu")
    assert client.post("/admin/retrain").status_code == 403
    assert client.get("/admin/jobs/job-1").status_code == 403
    login(client, "admin@college.edu")
    res = client.post("/admin/retrain")
    assert res.status_code == 202 and res.json() == {"job_id": "job-1", "status": "queued"}
    assert retrain_calls == ["job-1"]
    assert client.get("/admin/jobs/job-1").json() == {"status": "finished"}
    assert client.get("/admin/jobs/other").json() == {"status": "unknown"}
    assert client.get("/admin/jobs/bad%20id!").status_code == 422


def test_report_download(client, db: Session, tmp_path) -> None:
    login(client, "priya@college.edu")
    assert client.get("/model/report").status_code == 404  # nothing trained yet
    synthetic.seed_db(db, "EC3401", n_exams=8, manual=True)
    db.commit()
    out = retrain_all(
        session_factory=lambda: nullcontext(db),
        artifact_dir=tmp_path / "models",
        report_dir=tmp_path / "reports",
    )
    res = client.get("/model/report")
    assert res.status_code == 200 and res.headers["content-type"].startswith("text/markdown")
    assert f"evaluation-{out['model_version']}.md" in res.headers["content-disposition"]
    assert out["model_version"] in res.text and "Likely, not guaranteed" in res.text
