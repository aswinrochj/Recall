"""Write next-exam predictions to the database (what the prediction API serves).

refresh_all(db): retrain + re-evaluate (app.ml.train), then for every subject store
    - topic level: chance each known topic is asked in the next exam, with reasons
    - unit level:  expected share of the next exam's marks per unit
Old predictions for a subject are replaced in the same transaction, so readers never see a mix.
"""

from __future__ import annotations

import logging

import pandas as pd
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.ml import scorers
from app.ml.dataset import season_of
from app.ml.explain import explain
from app.ml.features import build_next_exam_rows
from app.ml.train import Trained, train
from app.ml.units import next_exam_shares
from app.models import ModelRun, Prediction, Subject, Unit

log = logging.getLogger(__name__)

HIGH, MEDIUM = 0.65, 0.40  # chance labels (product choice, shown next to every %)


def chance_label(p: float) -> str:
    return "high" if p >= HIGH else "medium" if p >= MEDIUM else "low"


def predict_subject(
    db: Session,
    subject_id: int,
    run: ModelRun,
    scorer: scorers.Scorer,
    appearances: pd.DataFrame,
    sessions: pd.DataFrame,
) -> int:
    db.execute(delete(Prediction).where(Prediction.subject_id == subject_id))
    rows = build_next_exam_rows(appearances, sessions, subject_id)
    if rows.empty:
        return 0
    year, season = season_of(int(rows["session"].iloc[0]))
    probs = scorer.predict(rows)
    reasons = explain(scorer, rows)
    for (_, row), p, why in zip(rows.iterrows(), probs, reasons, strict=True):
        db.add(
            Prediction(
                subject_id=subject_id,
                level="topic",
                topic_id=int(row["topic_id"]),
                target_year=year,
                target_season=season,
                probability=round(float(p), 4),
                reasons=why,
                model_version=run.version,
            )
        )
    unit_ids = {
        u.number: u.id for u in db.scalars(select(Unit).where(Unit.subject_id == subject_id))
    }
    method = run.metrics.get("units", {}).get("chosen", "recency_weighted")
    for number, share in next_exam_shares(appearances, subject_id, method).items():
        if number in unit_ids:
            db.add(
                Prediction(
                    subject_id=subject_id,
                    level="unit",
                    unit_id=unit_ids[number],
                    target_year=year,
                    target_season=season,
                    expected_share=round(share, 4),
                    reasons=[{"text": f"Method: {method.replace('_', ' ')}", "group": "method"}],
                    model_version=run.version,
                )
            )
    return len(rows)


def refresh_all(db: Session, **train_kwargs) -> Trained:
    """Retrain on all reviewed data and rewrite predictions for every subject."""
    trained = train(db, **train_kwargs)
    for subject_id in db.scalars(select(Subject.id)):
        n = predict_subject(
            db, subject_id, trained.run, trained.scorer, trained.appearances, trained.sessions
        )
        log.info("predictions_written", extra={"subject_id": subject_id, "topics": n})
    db.commit()
    return trained
