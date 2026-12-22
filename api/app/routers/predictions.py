"""Prediction API: what the subject page, dashboard, topic page and model page show.

Predictions are precomputed by the background job (app.ml.predict.refresh_all), so these
reads are fast database queries. Every response carries the "Likely, not guaranteed" note.
"""

from __future__ import annotations

from typing import Annotated

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import CurrentUser
from app.db import get_db
from app.ml import dataset, scorers
from app.ml.predict import chance_label
from app.models import ModelRun, Paper, PaperStatus, Prediction, Question, Subject, Topic, Unit

router = APIRouter(tags=["predictions"])
DB = Annotated[Session, Depends(get_db)]
NOTE = "Likely, not guaranteed"


class ExamRef(BaseModel):
    year: int
    season: str


class HistoryDot(ExamRef):
    asked: bool
    marks: int = 0


class Reason(BaseModel):
    text: str
    direction: str = "neutral"
    group: str = ""


class TopicPrediction(BaseModel):
    topic_id: int
    label: str
    probability: float
    chance: str
    unit_number: int | None
    unit_name: str | None
    typical_marks: int | None
    asked_count: int
    exams_count: int
    last_asked: ExamRef | None
    history: list[HistoryDot]
    reasons: list[Reason]


class UnitShare(ExamRef):
    share: float


class UnitPrediction(BaseModel):
    unit_id: int
    number: int
    name: str
    expected_share: float | None
    history: list[UnitShare]


class ModelInfo(BaseModel):
    version: str
    method: str
    method_label: str
    topic_level_reliable: bool
    reason: str
    trained_at: str


class SubjectPredictions(BaseModel):
    subject_id: int
    code: str
    name: str
    target: ExamRef | None
    model: ModelInfo | None
    note: str = NOTE
    exams: list[ExamRef]
    topics: list[TopicPrediction]
    units: list[UnitPrediction]


class TopPrediction(BaseModel):
    subject_id: int
    code: str
    topic_id: int
    label: str
    probability: float
    chance: str
    reliable: bool  # False: too few past exams to test topic odds; show them as rough


class RelatedTopic(BaseModel):
    topic_id: int
    label: str
    probability: float | None


class TopicInsight(BaseModel):
    topic_id: int
    subject_id: int
    label: str
    target: ExamRef | None
    probability: float | None
    chance: str | None
    reasons: list[Reason]
    history: list[HistoryDot]
    related: list[RelatedTopic]
    note: str = NOTE


def _ref(session: int) -> ExamRef:
    year, season = dataset.season_of(int(session))
    return ExamRef(year=year, season=season)


def _active_run(db: Session) -> ModelRun | None:
    return db.scalar(select(ModelRun).where(ModelRun.is_active))


def _model_info(run: ModelRun | None) -> ModelInfo | None:
    if run is None:
        return None
    decision = run.metrics.get("decision", {})
    cls = scorers.BY_NAME.get(run.model_type)
    return ModelInfo(
        version=run.version,
        method=run.model_type,
        method_label=cls.label if cls else run.model_type,
        topic_level_reliable=bool(decision.get("topic_level_reliable")),
        reason=decision.get("reason", ""),
        trained_at=run.metrics.get("created_at", ""),
    )


def _history(app: pd.DataFrame, exams: list[int], topic_id: int) -> list[HistoryDot]:
    marks = app[app["topic_id"] == topic_id].groupby("session")["marks"].max()
    return [
        HistoryDot(**_ref(s).model_dump(), asked=s in marks.index, marks=int(marks.get(s, 0)))
        for s in exams
    ]


def _subject_or_404(db: Session, subject_id: int) -> Subject:
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Subject not found")
    return subject


@router.get("/subjects/{subject_id}/predictions", response_model=SubjectPredictions)
def subject_predictions(subject_id: int, db: DB, _user: CurrentUser) -> SubjectPredictions:
    subject = _subject_or_404(db, subject_id)
    app, sessions = dataset.load(db, [subject_id])
    exams = sorted(int(s) for s in sessions["session"])
    units = {u.id: u for u in subject.units}
    unit_by_number = {u.number: u for u in subject.units}
    preds = db.scalars(
        select(Prediction)
        .where(Prediction.subject_id == subject_id)
        .order_by(Prediction.probability.desc().nulls_last(), Prediction.id)
    ).all()
    labels = dict(
        db.execute(select(Topic.id, Topic.label).where(Topic.subject_id == subject_id)).all()
    )
    topic_units = (
        app.dropna(subset=["unit"]).groupby("topic_id")["unit"].agg(lambda u: u.mode().iloc[0])
    )
    topics = []
    for p in (p for p in preds if p.level == "topic" and p.topic_id in labels):
        tp = app[app["topic_id"] == p.topic_id]
        number = int(topic_units[p.topic_id]) if p.topic_id in topic_units.index else None
        asked = sorted(tp["session"].unique())
        topics.append(
            TopicPrediction(
                topic_id=p.topic_id,
                label=labels[p.topic_id],
                probability=p.probability,
                chance=chance_label(p.probability),
                unit_number=number,
                unit_name=unit_by_number[number].name if number in unit_by_number else None,
                typical_marks=int(tp["marks"].median()) if len(tp) else None,
                asked_count=len(asked),
                exams_count=len(exams),
                last_asked=_ref(asked[-1]) if asked else None,
                history=_history(app, exams, p.topic_id),
                reasons=[
                    Reason(**{k: r.get(k, "") for k in ("text", "direction", "group")})
                    for r in p.reasons
                ],
            )
        )
    shares_hist: dict[int, list[UnitShare]] = {}
    known = app.dropna(subset=["unit"])
    totals = known.groupby("session")["marks"].sum()
    for number, g in known.groupby("unit"):
        by_session = g.groupby("session")["marks"].sum()
        shares_hist[int(number)] = [
            UnitShare(
                **_ref(s).model_dump(), share=round(float(by_session.get(s, 0) / totals[s]), 4)
            )
            for s in exams
            if s in totals.index
        ]
    expected = {p.unit_id: p.expected_share for p in preds if p.level == "unit"}
    unit_rows = [
        UnitPrediction(
            unit_id=u.id,
            number=u.number,
            name=u.name,
            expected_share=expected.get(u.id),
            history=shares_hist.get(u.number, []),
        )
        for u in sorted(units.values(), key=lambda u: u.number)
    ]
    target = ExamRef(year=preds[0].target_year, season=preds[0].target_season) if preds else None
    return SubjectPredictions(
        subject_id=subject.id,
        code=subject.code,
        name=subject.name,
        target=target,
        model=_model_info(_active_run(db)) if preds else None,
        exams=[_ref(s) for s in exams],
        topics=topics,
        units=unit_rows,
    )


@router.get("/predictions/top", response_model=list[TopPrediction])
def top_predictions(
    db: DB, _user: CurrentUser, limit: Annotated[int, Query(ge=1, le=50)] = 5
) -> list[TopPrediction]:
    """Highest-chance topics across all subjects (dashboard: "Top predicted topics")."""
    rows = db.execute(
        select(Prediction, Subject.code, Topic.label)
        .join(Subject, Subject.id == Prediction.subject_id)
        .join(Topic, Topic.id == Prediction.topic_id)
        .where(Prediction.level == "topic")
        .order_by(Prediction.probability.desc(), Prediction.id)
        .limit(limit)
    ).all()
    info = _model_info(_active_run(db))
    reliable = bool(info and info.topic_level_reliable)
    return [
        TopPrediction(
            subject_id=p.subject_id,
            code=code,
            topic_id=p.topic_id,
            label=label,
            probability=p.probability,
            chance=chance_label(p.probability),
            reliable=reliable,
        )
        for p, code, label in rows
    ]


def _related(db: Session, topic: Topic, k: int = 3) -> list[tuple[int, float]]:
    """Topics whose questions mean the most similar things (cosine of mean embeddings)."""
    rows = db.execute(
        select(Question.topic_id, Question.embedding)
        .join(Paper, Paper.id == Question.paper_id)
        .where(
            Question.subject_id == topic.subject_id,
            Question.topic_id.is_not(None),
            Question.embedding.is_not(None),
            Paper.status == PaperStatus.done,
        )
    ).all()
    vectors: dict[int, list[np.ndarray]] = {}
    for topic_id, emb in rows:
        vectors.setdefault(topic_id, []).append(np.asarray(emb, dtype=float))
    if topic.id not in vectors:
        return []
    centroids = {t: np.mean(v, axis=0) for t, v in vectors.items()}
    centroids = {t: c / (np.linalg.norm(c) or 1.0) for t, c in centroids.items()}
    me = centroids.pop(topic.id)
    sims = sorted(((float(me @ c), t) for t, c in centroids.items()), reverse=True)
    return [(t, s) for s, t in sims[:k]]


@router.get("/topics/{topic_id}/prediction", response_model=TopicInsight)
def topic_prediction(topic_id: int, db: DB, _user: CurrentUser) -> TopicInsight:
    topic = db.get(Topic, topic_id)
    if topic is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Topic not found")
    app, sessions = dataset.load(db, [topic.subject_id])
    exams = sorted(int(s) for s in sessions["session"])
    pred = db.scalar(
        select(Prediction).where(Prediction.level == "topic", Prediction.topic_id == topic_id)
    )
    related_ids = _related(db, topic)
    probs = dict(
        db.execute(
            select(Prediction.topic_id, Prediction.probability).where(
                Prediction.topic_id.in_([t for t, _ in related_ids])
            )
        ).all()
    )
    labels = dict(
        db.execute(
            select(Topic.id, Topic.label).where(Topic.id.in_([t for t, _ in related_ids]))
        ).all()
    )
    return TopicInsight(
        topic_id=topic.id,
        subject_id=topic.subject_id,
        label=topic.label,
        target=ExamRef(year=pred.target_year, season=pred.target_season) if pred else None,
        probability=pred.probability if pred else None,
        chance=chance_label(pred.probability) if pred else None,
        reasons=[
            Reason(**{k: r.get(k, "") for k in ("text", "direction", "group")})
            for r in (pred.reasons if pred else [])
        ],
        history=_history(app, exams, topic.id),
        related=[
            RelatedTopic(topic_id=t, label=labels[t], probability=probs.get(t))
            for t, _ in related_ids
            if t in labels
        ],
    )


@router.get("/model/performance")
def model_performance(db: DB, _user: CurrentUser) -> dict:
    """The active model's real backtest numbers (empty until a model has been trained)."""
    run = _active_run(db)
    if run is None:
        return {"model": None, "note": NOTE}
    m = run.metrics
    return {
        "model": _model_info(run).model_dump(),
        "data": m.get("data", {}),
        "k": m.get("summary", {}).get("k", 10),
        "n_exams": m.get("summary", {}).get("n_exams", 0),
        "overall": m.get("summary", {}).get("overall", {}),
        "per_subject": m.get("summary", {}).get("per_subject", {}),
        "per_exam": m.get("summary", {}).get("per_exam", []),
        "units": m.get("units", {}),
        "subject_codes": m.get("subject_codes", {}),
        "labels": {cls.name: cls.label for cls in scorers.ALL_SCORERS},
        "note": NOTE,
    }


@router.get("/stats")
def public_stats(db: DB) -> dict:
    """Landing page strip. Public, and only counts + the real backtest hit rate (or null)."""
    papers = db.scalar(select(func.count()).where(Paper.status == PaperStatus.done))
    questions = db.scalar(
        select(func.count(Question.id))
        .join(Paper, Paper.id == Question.paper_id)
        .where(Paper.status == PaperStatus.done)
    )
    run = _active_run(db)
    hit_rate = None
    if run is not None:
        overall = run.metrics.get("summary", {}).get("overall", {})
        hit_rate = (overall.get(run.model_type) or {}).get("hit_rate")
    subjects = db.scalar(select(func.count(Subject.id)))
    units = db.scalar(select(func.count(Unit.id)))
    return {
        "papers": papers or 0,
        "questions": questions or 0,
        "subjects": subjects or 0,
        "units": units or 0,
        "backtest_hit_rate": hit_rate,
    }
