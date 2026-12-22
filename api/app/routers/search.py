"""Full-text search over reviewed questions (PostgreSQL tsvector + GIN index).

`websearch_to_tsquery` understands what people type: words, "quoted phrases", -excluded words,
and English stemming ("routing" matches "route"). Results are grouped by topic.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import CurrentUser
from app.db import get_db
from app.models import Paper, PaperStatus, Question, Subject, Topic, Unit
from app.observability import SEARCH_LIMIT

router = APIRouter(tags=["search"])
DB = Annotated[Session, Depends(get_db)]


class SearchQuestion(BaseModel):
    id: int
    text: str
    part: str
    label: str
    marks: int
    unit_number: int | None
    exam_year: int
    exam_season: str


class SearchGroup(BaseModel):
    topic_id: int | None
    topic_label: str | None
    subject_id: int
    subject_code: str
    questions: list[SearchQuestion]


class SearchResult(BaseModel):
    query: str
    total: int
    groups: list[SearchGroup]


@router.get("/search", response_model=SearchResult, dependencies=[Depends(SEARCH_LIMIT)])
def search(
    db: DB,
    _user: CurrentUser,
    q: Annotated[str, Query(min_length=2, max_length=200)],
    subject_id: int | None = None,
    marks: Annotated[int | None, Query(ge=1, le=20)] = None,
    unit: Annotated[int | None, Query(ge=1, le=10)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 60,
) -> SearchResult:
    tsq = func.websearch_to_tsquery("english", q)
    rank = func.ts_rank_cd(Question.search_vector, tsq)
    stmt = (
        select(
            Question,
            Paper.exam_year,
            Paper.exam_season,
            Subject.code,
            Topic.label,
            Unit.number,
            rank.label("rank"),
        )
        .join(Paper, Paper.id == Question.paper_id)
        .join(Subject, Subject.id == Question.subject_id)
        .outerjoin(Topic, Topic.id == Question.topic_id)
        .outerjoin(Unit, Unit.id == Question.unit_id)
        .where(Question.search_vector.op("@@")(tsq), Paper.status == PaperStatus.done)
    )
    if subject_id is not None:
        stmt = stmt.where(Question.subject_id == subject_id)
    if marks is not None:
        stmt = stmt.where(Question.marks == marks)
    if unit is not None:
        stmt = stmt.where(Unit.number == unit)
    rows = db.execute(
        stmt.order_by(rank.desc(), Paper.exam_year.desc(), Question.id).limit(limit)
    ).all()

    groups: dict[tuple, SearchGroup] = {}  # insertion order = best rank first
    for question, year, season, code, label, unit_number, _rank in rows:
        key = (question.subject_id, question.topic_id or -question.id)
        group = groups.setdefault(
            key,
            SearchGroup(
                topic_id=question.topic_id,
                topic_label=label,
                subject_id=question.subject_id,
                subject_code=code,
                questions=[],
            ),
        )
        group.questions.append(
            SearchQuestion(
                id=question.id,
                text=question.text,
                part=question.part,
                label=question.label,
                marks=question.marks,
                unit_number=unit_number,
                exam_year=year,
                exam_season=season,
            )
        )
    return SearchResult(query=q, total=len(rows), groups=list(groups.values()))
