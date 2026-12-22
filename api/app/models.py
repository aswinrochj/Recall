"""Database tables (SQLAlchemy 2.0 ORM).

The schema covers the whole app so later phases rarely need new migrations:
users -> subjects/units -> papers/pages -> questions -> topics -> predictions.
Enum-like columns are plain strings guarded by CHECK constraints (easier to migrate than
native Postgres enums).
"""

from datetime import datetime
from enum import StrEnum

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    Float,
    ForeignKey,
    Index,
    LargeBinary,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

EMBEDDING_DIM = 384  # all-MiniLM-L6-v2


class Role(StrEnum):
    student = "student"
    admin = "admin"


class Season(StrEnum):
    """Anna University exam sessions."""

    apr_may = "apr_may"
    nov_dec = "nov_dec"


class PaperStatus(StrEnum):
    queued = "queued"
    processing = "processing"
    needs_review = "needs_review"
    done = "done"
    failed = "failed"


class ReportStatus(StrEnum):
    open = "open"
    resolved = "resolved"
    dismissed = "dismissed"


def _check_in(column: str, enum: type[StrEnum]) -> str:
    values = ", ".join(f"'{m.value}'" for m in enum)
    return f"{column} IN ({values})"


def session_index(year: int, season: str) -> int:
    """Orders exam sessions in time: 2023 Apr/May < 2023 Nov/Dec < 2024 Apr/May."""
    return year * 2 + (1 if season == Season.nov_dec else 0)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint(_check_in("role", Role), name="ck_users_role"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    role: Mapped[str] = mapped_column(String(20), default=Role.student, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Subject(TimestampMixin, Base):
    __tablename__ = "subjects"
    __table_args__ = (UniqueConstraint("code", "regulation", name="uq_subjects_code_regulation"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    regulation: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    semester: Mapped[int] = mapped_column(SmallInteger, nullable=False)

    units: Mapped[list["Unit"]] = relationship(
        back_populates="subject", order_by="Unit.number", cascade="all, delete-orphan"
    )


class Unit(Base):
    __tablename__ = "units"
    __table_args__ = (
        UniqueConstraint("subject_id", "number", name="uq_units_subject_number"),
        CheckConstraint("number BETWEEN 1 AND 10", name="ck_units_number"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False
    )
    number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)

    subject: Mapped[Subject] = relationship(back_populates="units")


class Paper(TimestampMixin, Base):
    __tablename__ = "papers"
    __table_args__ = (
        CheckConstraint(_check_in("status", PaperStatus), name="ck_papers_status"),
        CheckConstraint(_check_in("exam_season", Season), name="ck_papers_season"),
        CheckConstraint("exam_year BETWEEN 2000 AND 2100", name="ck_papers_year"),
        Index("ix_papers_subject_session", "subject_id", "exam_year", "exam_season"),
        Index("ix_papers_status", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"), nullable=False)
    exam_year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    exam_season: Mapped[str] = mapped_column(String(10), nullable=False)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    page_count: Mapped[int | None] = mapped_column(SmallInteger)
    status: Mapped[str] = mapped_column(String(20), default=PaperStatus.queued, nullable=False)
    attempts: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    ocr_seconds: Mapped[float | None] = mapped_column(Float)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    subject: Mapped[Subject] = relationship()
    pages: Mapped[list["PaperPage"]] = relationship(
        back_populates="paper", order_by="PaperPage.page_number", cascade="all, delete-orphan"
    )
    questions: Mapped[list["Question"]] = relationship(
        back_populates="paper", order_by="Question.id", cascade="all, delete-orphan"
    )


class PaperPage(Base):
    __tablename__ = "paper_pages"
    __table_args__ = (UniqueConstraint("paper_id", "page_number", name="uq_pages_paper_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    paper_id: Mapped[int] = mapped_column(
        ForeignKey("papers.id", ondelete="CASCADE"), nullable=False
    )
    page_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    image_path: Mapped[str] = mapped_column(String(500), nullable=False)
    ocr_text: Mapped[str | None] = mapped_column(Text)
    ocr_confidence: Mapped[float | None] = mapped_column(Float)

    paper: Mapped[Paper] = relationship(back_populates="pages")


class Topic(TimestampMixin, Base):
    __tablename__ = "topics"

    id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    label: Mapped[str] = mapped_column(String(300), nullable=False)
    # True when an admin created/renamed/merged it, so re-clustering keeps it.
    is_manual: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Question(TimestampMixin, Base):
    __tablename__ = "questions"
    __table_args__ = (
        CheckConstraint("part IN ('A', 'B', 'C')", name="ck_questions_part"),
        CheckConstraint("marks BETWEEN 1 AND 20", name="ck_questions_marks"),
        Index("ix_questions_search", "search_vector", postgresql_using="gin"),
        Index("ix_questions_subject", "subject_id"),
        Index("ix_questions_topic", "topic_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    paper_id: Mapped[int] = mapped_column(
        ForeignKey("papers.id", ondelete="CASCADE"), nullable=False
    )
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"), nullable=False)
    part: Mapped[str] = mapped_column(String(1), nullable=False)
    label: Mapped[str] = mapped_column(String(20), nullable=False)  # "1", "11(a)", "16(b)"
    marks: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    unit_id: Mapped[int | None] = mapped_column(ForeignKey("units.id", ondelete="SET NULL"))
    text: Mapped[str] = mapped_column(Text, nullable=False)
    ocr_confidence: Mapped[float | None] = mapped_column(Float)
    needs_check: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    topic_id: Mapped[int | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"))
    embedding = mapped_column(Vector(EMBEDDING_DIM), nullable=True)
    # Kept up to date by Postgres itself; used for full-text search (GIN index above).
    search_vector = mapped_column(
        TSVECTOR, Computed("to_tsvector('english', coalesce(text, ''))", persisted=True)
    )

    paper: Mapped[Paper] = relationship(back_populates="questions")
    unit: Mapped[Unit | None] = relationship()
    topic: Mapped[Topic | None] = relationship()


class Report(TimestampMixin, Base):
    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint(_check_in("status", ReportStatus), name="ck_reports_status"),
        CheckConstraint(
            "question_id IS NOT NULL OR paper_id IS NOT NULL", name="ck_reports_target"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    reporter_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    question_id: Mapped[int | None] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"))
    paper_id: Mapped[int | None] = mapped_column(ForeignKey("papers.id", ondelete="CASCADE"))
    reason: Mapped[str] = mapped_column(String(1000), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=ReportStatus.open, nullable=False)
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ModelRun(TimestampMixin, Base):
    """One trained + evaluated model version. Metrics come only from real backtests."""

    __tablename__ = "model_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    model_type: Mapped[str] = mapped_column(String(50), nullable=False)
    metrics: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    artifact_path: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Prediction(TimestampMixin, Base):
    """Predicted chance (topic level) or expected marks share (unit level) for the next exam."""

    __tablename__ = "predictions"
    __table_args__ = (
        CheckConstraint("level IN ('topic', 'unit')", name="ck_predictions_level"),
        CheckConstraint(_check_in("target_season", Season), name="ck_predictions_season"),
        CheckConstraint(
            "(level = 'topic' AND topic_id IS NOT NULL) "
            "OR (level = 'unit' AND unit_id IS NOT NULL)",
            name="ck_predictions_target",
        ),
        Index("ix_predictions_subject_version", "subject_id", "model_version"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False
    )
    level: Mapped[str] = mapped_column(String(10), nullable=False)
    topic_id: Mapped[int | None] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"))
    unit_id: Mapped[int | None] = mapped_column(ForeignKey("units.id", ondelete="CASCADE"))
    target_year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    target_season: Mapped[str] = mapped_column(String(10), nullable=False)
    probability: Mapped[float | None] = mapped_column(Float)
    expected_share: Mapped[float | None] = mapped_column(Float)
    reasons: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    model_version: Mapped[str] = mapped_column(String(100), nullable=False)


__all__ = [
    "Base",
    "EMBEDDING_DIM",
    "ModelRun",
    "Paper",
    "PaperPage",
    "PaperStatus",
    "Prediction",
    "Question",
    "Report",
    "ReportStatus",
    "Role",
    "Season",
    "Subject",
    "Topic",
    "Unit",
    "User",
    "session_index",
]


class StoredFile(TimestampMixin, Base):
    """File bytes kept in Postgres (STORAGE_BACKEND=database). Used when the API and the
    worker run as separate services that cannot share a disk (e.g. on Render)."""

    __tablename__ = "stored_files"

    path: Mapped[str] = mapped_column(String(500), primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
