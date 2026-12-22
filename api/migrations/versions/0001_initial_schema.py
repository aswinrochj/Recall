"""Initial schema: users, subjects, units, papers, pages, topics, questions, reports,
model runs, predictions. Enables the pgvector extension.

Revision ID: 0001
Revises:
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SEASONS = "'apr_may', 'nov_dec'"


def _created_at() -> sa.Column:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
    )


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True)),
        _created_at(),
        sa.CheckConstraint("role IN ('student', 'admin')", name="ck_users_role"),
    )

    op.create_table(
        "subjects",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("regulation", sa.SmallInteger(), nullable=False),
        sa.Column("semester", sa.SmallInteger(), nullable=False),
        _created_at(),
        sa.UniqueConstraint("code", "regulation", name="uq_subjects_code_regulation"),
    )

    op.create_table(
        "units",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "subject_id",
            sa.Integer(),
            sa.ForeignKey("subjects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("number", sa.SmallInteger(), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.UniqueConstraint("subject_id", "number", name="uq_units_subject_number"),
        sa.CheckConstraint("number BETWEEN 1 AND 10", name="ck_units_number"),
    )

    op.create_table(
        "papers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id"), nullable=False),
        sa.Column("exam_year", sa.SmallInteger(), nullable=False),
        sa.Column("exam_season", sa.String(10), nullable=False),
        sa.Column("uploaded_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("file_path", sa.String(500), nullable=False),
        sa.Column("file_sha256", sa.String(64), nullable=False, unique=True),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("page_count", sa.SmallInteger()),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("attempts", sa.SmallInteger(), nullable=False),
        sa.Column("error", sa.Text()),
        sa.Column("ocr_seconds", sa.Float()),
        _created_at(),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "status IN ('queued', 'processing', 'needs_review', 'done', 'failed')",
            name="ck_papers_status",
        ),
        sa.CheckConstraint(f"exam_season IN ({SEASONS})", name="ck_papers_season"),
        sa.CheckConstraint("exam_year BETWEEN 2000 AND 2100", name="ck_papers_year"),
    )
    op.create_index(
        "ix_papers_subject_session", "papers", ["subject_id", "exam_year", "exam_season"]
    )
    op.create_index("ix_papers_status", "papers", ["status"])

    op.create_table(
        "paper_pages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "paper_id", sa.Integer(), sa.ForeignKey("papers.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("page_number", sa.SmallInteger(), nullable=False),
        sa.Column("image_path", sa.String(500), nullable=False),
        sa.Column("ocr_text", sa.Text()),
        sa.Column("ocr_confidence", sa.Float()),
        sa.UniqueConstraint("paper_id", "page_number", name="uq_pages_paper_number"),
    )

    op.create_table(
        "topics",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "subject_id",
            sa.Integer(),
            sa.ForeignKey("subjects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("label", sa.String(300), nullable=False),
        sa.Column("is_manual", sa.Boolean(), nullable=False),
        _created_at(),
    )
    op.create_index("ix_topics_subject_id", "topics", ["subject_id"])

    op.create_table(
        "questions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "paper_id", sa.Integer(), sa.ForeignKey("papers.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id"), nullable=False),
        sa.Column("part", sa.String(1), nullable=False),
        sa.Column("label", sa.String(20), nullable=False),
        sa.Column("marks", sa.SmallInteger(), nullable=False),
        sa.Column("unit_id", sa.Integer(), sa.ForeignKey("units.id", ondelete="SET NULL")),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("ocr_confidence", sa.Float()),
        sa.Column("needs_check", sa.Boolean(), nullable=False),
        sa.Column("topic_id", sa.Integer(), sa.ForeignKey("topics.id", ondelete="SET NULL")),
        sa.Column("embedding", Vector(384)),
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed("to_tsvector('english', coalesce(text, ''))", persisted=True),
        ),
        _created_at(),
        sa.CheckConstraint("part IN ('A', 'B', 'C')", name="ck_questions_part"),
        sa.CheckConstraint("marks BETWEEN 1 AND 20", name="ck_questions_marks"),
    )
    op.create_index("ix_questions_search", "questions", ["search_vector"], postgresql_using="gin")
    op.create_index("ix_questions_subject", "questions", ["subject_id"])
    op.create_index("ix_questions_topic", "questions", ["topic_id"])

    op.create_table(
        "reports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reporter_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("question_id", sa.Integer(), sa.ForeignKey("questions.id", ondelete="CASCADE")),
        sa.Column("paper_id", sa.Integer(), sa.ForeignKey("papers.id", ondelete="CASCADE")),
        sa.Column("reason", sa.String(1000), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("resolved_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        _created_at(),
        sa.CheckConstraint("status IN ('open', 'resolved', 'dismissed')", name="ck_reports_status"),
        sa.CheckConstraint(
            "question_id IS NOT NULL OR paper_id IS NOT NULL", name="ck_reports_target"
        ),
    )

    op.create_table(
        "model_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("version", sa.String(100), nullable=False, unique=True),
        sa.Column("model_type", sa.String(50), nullable=False),
        sa.Column("metrics", postgresql.JSONB(), nullable=False),
        sa.Column("artifact_path", sa.String(500)),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        _created_at(),
    )

    op.create_table(
        "predictions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "subject_id",
            sa.Integer(),
            sa.ForeignKey("subjects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("level", sa.String(10), nullable=False),
        sa.Column("topic_id", sa.Integer(), sa.ForeignKey("topics.id", ondelete="CASCADE")),
        sa.Column("unit_id", sa.Integer(), sa.ForeignKey("units.id", ondelete="CASCADE")),
        sa.Column("target_year", sa.SmallInteger(), nullable=False),
        sa.Column("target_season", sa.String(10), nullable=False),
        sa.Column("probability", sa.Float()),
        sa.Column("expected_share", sa.Float()),
        sa.Column("reasons", postgresql.JSONB(), nullable=False),
        sa.Column("model_version", sa.String(100), nullable=False),
        _created_at(),
        sa.CheckConstraint("level IN ('topic', 'unit')", name="ck_predictions_level"),
        sa.CheckConstraint(f"target_season IN ({SEASONS})", name="ck_predictions_season"),
        sa.CheckConstraint(
            "(level = 'topic' AND topic_id IS NOT NULL) "
            "OR (level = 'unit' AND unit_id IS NOT NULL)",
            name="ck_predictions_target",
        ),
    )
    op.create_index(
        "ix_predictions_subject_version", "predictions", ["subject_id", "model_version"]
    )


def downgrade() -> None:
    for table in (
        "predictions",
        "model_runs",
        "reports",
        "questions",
        "topics",
        "paper_pages",
        "papers",
        "units",
        "subjects",
        "users",
    ):
        op.drop_table(table)
    # The vector extension is left installed: other databases objects may use it.
