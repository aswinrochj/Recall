"""Load reviewed exam data from the database into two small tables (pandas DataFrames).

sessions:    one row per (subject, exam session) that has an approved paper
appearances: one row per approved question that has a topic:
             subject_id, topic_id, unit, session, marks, question_id

`session` is session_index(year, season): an integer that orders exams in time.
"""

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Paper, PaperStatus, Question, Unit, session_index

SESSION_COLUMNS = ["subject_id", "session"]
APPEARANCE_COLUMNS = ["subject_id", "topic_id", "unit", "session", "marks", "question_id"]


def season_of(session: int) -> tuple[int, str]:
    return session // 2, ("nov_dec" if session % 2 else "apr_may")


def load(db: Session, subject_ids: list[int] | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    papers = select(Paper.subject_id, Paper.exam_year, Paper.exam_season).where(
        Paper.status == PaperStatus.done
    )
    questions = (
        select(
            Question.subject_id,
            Question.topic_id,
            Unit.number,
            Paper.exam_year,
            Paper.exam_season,
            Question.marks,
            Question.id,
        )
        .join(Paper, Paper.id == Question.paper_id)
        .outerjoin(Unit, Unit.id == Question.unit_id)
        .where(Paper.status == PaperStatus.done, Question.topic_id.is_not(None))
    )
    if subject_ids is not None:
        papers = papers.where(Paper.subject_id.in_(subject_ids))
        questions = questions.where(Question.subject_id.in_(subject_ids))

    sessions = pd.DataFrame(
        sorted({(s, session_index(y, season)) for s, y, season in db.execute(papers)}),
        columns=SESSION_COLUMNS,
    )
    appearances = pd.DataFrame(
        [
            (s, t, u, session_index(y, season), m, qid)
            for s, t, u, y, season, m, qid in db.execute(questions)
        ],
        columns=APPEARANCE_COLUMNS,
    )
    return appearances, sessions
