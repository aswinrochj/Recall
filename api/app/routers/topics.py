"""Topics: read for everyone signed in; rename / merge / split / re-cluster for admins.

Any admin edit marks the topic as manual, so automatic re-clustering never undoes it.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import AdminUser, CurrentUser
from app.db import get_db
from app.models import Paper, PaperStatus, Question, Subject, Topic
from app.queue import Enqueue, get_enqueue_recompute

router = APIRouter(tags=["topics"])
DB = Annotated[Session, Depends(get_db)]


class TopicOut(BaseModel):
    id: int
    subject_id: int
    label: str
    is_manual: bool
    question_count: int


class TopicQuestion(BaseModel):
    id: int
    text: str
    part: str
    label: str
    marks: int
    unit_id: int | None
    exam_year: int
    exam_season: str


class TopicDetail(TopicOut):
    questions: list[TopicQuestion]


class RenameIn(BaseModel):
    label: str = Field(min_length=2, max_length=300)


class MergeIn(BaseModel):
    topic_ids: list[int] = Field(min_length=2)
    label: str | None = Field(default=None, max_length=300)


class SplitIn(BaseModel):
    question_ids: list[int] = Field(min_length=1)
    label: str = Field(min_length=2, max_length=300)


def _approved_count(db: Session, topic_ids: list[int]) -> dict[int, int]:
    rows = db.execute(
        select(Question.topic_id, func.count())
        .join(Paper, Paper.id == Question.paper_id)
        .where(Question.topic_id.in_(topic_ids), Paper.status == PaperStatus.done)
        .group_by(Question.topic_id)
    ).all()
    return dict(rows)


def _topic_or_404(db: Session, topic_id: int) -> Topic:
    topic = db.get(Topic, topic_id)
    if topic is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Topic not found")
    return topic


def _out(topic: Topic, count: int) -> TopicOut:
    return TopicOut(
        id=topic.id,
        subject_id=topic.subject_id,
        label=topic.label,
        is_manual=topic.is_manual,
        question_count=count,
    )


@router.get("/subjects/{subject_id}/topics", response_model=list[TopicOut])
def list_topics(subject_id: int, db: DB, _user: CurrentUser) -> list[TopicOut]:
    topics = list(db.scalars(select(Topic).where(Topic.subject_id == subject_id)))
    counts = _approved_count(db, [t.id for t in topics])
    out = [_out(t, counts.get(t.id, 0)) for t in topics]
    return sorted(out, key=lambda t: (-t.question_count, t.label))


@router.get("/topics/{topic_id}", response_model=TopicDetail)
def get_topic(topic_id: int, db: DB, _user: CurrentUser) -> TopicDetail:
    topic = _topic_or_404(db, topic_id)
    rows = db.execute(
        select(Question, Paper.exam_year, Paper.exam_season)
        .join(Paper, Paper.id == Question.paper_id)
        .where(Question.topic_id == topic_id, Paper.status == PaperStatus.done)
        .order_by(Paper.exam_year.desc(), Paper.exam_season.desc(), Question.id)
    ).all()
    questions = [
        TopicQuestion(
            id=q.id,
            text=q.text,
            part=q.part,
            label=q.label,
            marks=q.marks,
            unit_id=q.unit_id,
            exam_year=year,
            exam_season=season,
        )
        for q, year, season in rows
    ]
    return TopicDetail(**_out(topic, len(questions)).model_dump(), questions=questions)


@router.patch("/topics/{topic_id}", response_model=TopicOut)
def rename_topic(topic_id: int, body: RenameIn, db: DB, _admin: AdminUser) -> TopicOut:
    topic = _topic_or_404(db, topic_id)
    topic.label = body.label.strip()
    topic.is_manual = True
    db.commit()
    return _out(topic, _approved_count(db, [topic.id]).get(topic.id, 0))


@router.post("/topics/merge", response_model=TopicOut)
def merge_topics(body: MergeIn, db: DB, _admin: AdminUser) -> TopicOut:
    topics = [_topic_or_404(db, tid) for tid in dict.fromkeys(body.topic_ids)]
    if len({t.subject_id for t in topics}) != 1:
        raise HTTPException(422, "Topics must belong to the same subject")
    keep, others = topics[0], topics[1:]
    for q in db.scalars(select(Question).where(Question.topic_id.in_([t.id for t in others]))):
        q.topic_id = keep.id
    db.flush()
    for t in others:
        db.delete(t)
    keep.is_manual = True
    if body.label:
        keep.label = body.label.strip()
    db.commit()
    return _out(keep, _approved_count(db, [keep.id]).get(keep.id, 0))


@router.post("/topics/{topic_id}/split", response_model=TopicOut)
def split_topic(topic_id: int, body: SplitIn, db: DB, _admin: AdminUser) -> TopicOut:
    topic = _topic_or_404(db, topic_id)
    questions = list(db.scalars(select(Question).where(Question.id.in_(body.question_ids))))
    if len(questions) != len(set(body.question_ids)) or any(
        q.topic_id != topic.id for q in questions
    ):
        raise HTTPException(422, "All questions must currently belong to this topic")
    new = Topic(subject_id=topic.subject_id, label=body.label.strip(), is_manual=True)
    db.add(new)
    db.flush()
    for q in questions:
        q.topic_id = new.id
    topic.is_manual = True
    db.commit()
    return _out(new, _approved_count(db, [new.id]).get(new.id, 0))


@router.post("/subjects/{subject_id}/recluster", status_code=status.HTTP_202_ACCEPTED)
def request_recluster(
    subject_id: int,
    db: DB,
    _admin: AdminUser,
    enqueue: Annotated[Enqueue, Depends(get_enqueue_recompute)],
) -> dict:
    if db.get(Subject, subject_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Subject not found")
    enqueue(subject_id)
    return {"status": "queued"}
