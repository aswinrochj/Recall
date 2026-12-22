"""Train, evaluate and save one model version.

    python -m app.ml.train            # uses every reviewed paper in the database

Steps: load reviewed questions -> training table -> walk-forward backtest of all baselines and
models -> pick what to serve -> fit it on ALL rows -> save a versioned file -> record a
ModelRun (the new active one) -> write the evaluation report.
"""

from __future__ import annotations

import argparse
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import joblib
import pandas as pd
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.ml import dataset, scorers
from app.ml.backtest import choose, summarise, walk_forward
from app.ml.features import FEATURES, build_training_table
from app.ml.report import write_report
from app.ml.units import unit_backtest
from app.models import ModelRun, Subject

log = logging.getLogger(__name__)


@dataclass
class Trained:
    run: ModelRun
    scorer: scorers.Scorer
    appearances: pd.DataFrame
    sessions: pd.DataFrame


def data_stats(appearances: pd.DataFrame, sessions: pd.DataFrame, table: pd.DataFrame) -> dict:
    return {
        "n_subjects": int(sessions["subject_id"].nunique()),
        "n_sessions": int(len(sessions)),
        "n_questions": int(len(appearances)),
        "n_topics": int(appearances["topic_id"].nunique()),
        "n_rows": int(len(table)),
        "positive_rate": round(float(table["target"].mean()), 4) if len(table) else None,
    }


def train(db: Session, artifact_dir: Path | None = None, report_dir: Path | None = None) -> Trained:
    settings = get_settings()
    artifact_dir = artifact_dir or Path(settings.artifact_dir)
    report_dir = report_dir or Path(settings.report_dir)

    appearances, sessions = dataset.load(db)
    table = build_training_table(appearances, sessions)
    result = walk_forward(table, appearances)
    summary = summarise(result)
    decision = choose(summary)
    units = unit_backtest(appearances, sessions)

    scorer = scorers.make(decision["chosen"]).fit(table)
    now = datetime.now(UTC)
    version = f"{now:%Y%m%d-%H%M%S}-{decision['chosen']}-{uuid.uuid4().hex[:6]}"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    artifact = artifact_dir / f"model-{version}.joblib"
    joblib.dump({"version": version, "features": FEATURES, "scorer": scorer}, artifact)

    codes = {
        str(s.id): s.code for s in db.scalars(select(Subject)) if s.id in set(sessions.subject_id)
    }
    metrics = {
        "version": version,
        "created_at": now.isoformat(timespec="seconds"),
        "data": data_stats(appearances, sessions, table),
        "summary": summary,
        "decision": decision,
        "units": units,
        "features": FEATURES,
        "subject_codes": codes,
    }
    db.execute(update(ModelRun).values(is_active=False))
    run = ModelRun(
        version=version,
        model_type=decision["chosen"],
        metrics=metrics,
        artifact_path=str(artifact),
        is_active=True,
    )
    db.add(run)
    db.flush()
    write_report(metrics, report_dir)
    log.info("model_trained", extra={"version": version, **decision})
    return Trained(run=run, scorer=scorer, appearances=appearances, sessions=sessions)


def load_scorer(run: ModelRun) -> scorers.Scorer:
    return joblib.load(run.artifact_path)["scorer"]


def main() -> None:
    from app.db import SessionLocal

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--report-dir", type=Path, default=None)
    args = parser.parse_args()
    with SessionLocal() as db:
        trained = train(db, report_dir=args.report_dir)
        db.commit()
    d = trained.run.metrics["decision"]
    print(f"Model {trained.run.version}: serving {d['chosen']}. {d['reason']}")
    print(f"Report: {args.report_dir or get_settings().report_dir}/evaluation.md")


if __name__ == "__main__":
    main()
