"""The migrated database matches the models and enforces the rules we rely on."""

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import Base
from app.models import (
    EMBEDDING_DIM,
    Paper,
    Question,
    Season,
    Subject,
    session_index,
)


def test_migrations_match_models(engine: Engine) -> None:
    """If someone edits a model without a migration (or the reverse), this fails."""
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        diff = compare_metadata(ctx, Base.metadata)
    assert diff == []


def test_pgvector_extension_installed(db: Session) -> None:
    assert db.scalar(text("SELECT extname FROM pg_extension WHERE extname = 'vector'"))


def _subject_and_paper(db: Session) -> tuple[Subject, Paper]:
    subject = Subject(code="EC3401", name="Networks and Security", regulation=2021, semester=4)
    db.add(subject)
    db.flush()
    paper = Paper(
        subject_id=subject.id,
        exam_year=2024,
        exam_season=Season.nov_dec,
        original_filename="p.pdf",
        file_path="x/p.pdf",
        file_sha256="a" * 64,
        content_type="application/pdf",
    )
    db.add(paper)
    db.flush()
    return subject, paper


def test_full_text_search_vector_is_generated(db: Session) -> None:
    subject, paper = _subject_and_paper(db)
    db.add_all(
        [
            Question(
                paper_id=paper.id,
                subject_id=subject.id,
                part="B",
                label="11(a)",
                marks=13,
                text="Explain the different types of firewalls with neat diagrams.",
            ),
            Question(
                paper_id=paper.id,
                subject_id=subject.id,
                part="A",
                label="1",
                marks=2,
                text="Define the OSI reference model.",
            ),
        ]
    )
    db.flush()
    # 'firewall' matches 'firewalls' thanks to English stemming.
    hits = db.scalars(
        select(Question.label).where(
            Question.search_vector.op("@@")(text("plainto_tsquery('english', 'firewall')"))
        )
    ).all()
    assert hits == ["11(a)"]


def test_embedding_column_stores_vectors(db: Session) -> None:
    subject, paper = _subject_and_paper(db)
    q = Question(
        paper_id=paper.id,
        subject_id=subject.id,
        part="A",
        label="2",
        marks=2,
        text="t",
        embedding=[0.1] * EMBEDDING_DIM,
    )
    db.add(q)
    db.flush()
    db.refresh(q)
    assert len(q.embedding) == EMBEDDING_DIM


@pytest.mark.parametrize(("field", "value"), [("part", "D"), ("marks", 0), ("marks", 99)])
def test_question_check_constraints(db: Session, field: str, value: object) -> None:
    subject, paper = _subject_and_paper(db)
    data = {"part": "A", "marks": 2, field: value}
    db.add(Question(paper_id=paper.id, subject_id=subject.id, label="1", text="t", **data))
    with pytest.raises(IntegrityError):
        db.flush()


def test_paper_rejects_unknown_status(db: Session) -> None:
    _, paper = _subject_and_paper(db)
    paper.status = "lost"
    with pytest.raises(IntegrityError):
        db.flush()


def test_same_file_cannot_be_uploaded_twice(db: Session) -> None:
    subject, paper = _subject_and_paper(db)
    db.add(
        Paper(
            subject_id=subject.id,
            exam_year=2023,
            exam_season=Season.apr_may,
            original_filename="copy.pdf",
            file_path="y",
            file_sha256=paper.file_sha256,
            content_type="application/pdf",
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()


def test_session_index_orders_exams_in_time() -> None:
    order = [
        session_index(2023, Season.apr_may),
        session_index(2023, Season.nov_dec),
        session_index(2024, Season.apr_may),
    ]
    assert order == sorted(order) and len(set(order)) == 3
