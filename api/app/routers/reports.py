"""Reports: anyone signed in can flag a wrong question or paper; admins resolve or dismiss."""

from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import AdminUser, CurrentUser
from app.db import get_db
from app.models import Paper, Question, Report, ReportStatus, User
from app.observability import REPORT_LIMIT

router = APIRouter(tags=["reports"])
DB = Annotated[Session, Depends(get_db)]


class ReportIn(BaseModel):
    question_id: int | None = None
    paper_id: int | None = None
    reason: str = Field(min_length=5, max_length=1000)

    @model_validator(mode="after")
    def one_target(self) -> "ReportIn":
        if (self.question_id is None) == (self.paper_id is None):
            raise ValueError("Report exactly one question or one paper")
        return self


class ReportOut(BaseModel):
    id: int
    question_id: int | None
    paper_id: int | None
    reason: str
    status: str
    created_at: datetime
    reporter_email: str | None = None
    question_text: str | None = None


class ReportUpdate(BaseModel):
    status: Literal["open", "resolved", "dismissed"]


def _out(db: Session, r: Report) -> ReportOut:
    reporter = db.get(User, r.reporter_id) if r.reporter_id else None
    question = db.get(Question, r.question_id) if r.question_id else None
    return ReportOut(
        id=r.id,
        question_id=r.question_id,
        paper_id=r.paper_id,
        reason=r.reason,
        status=r.status,
        created_at=r.created_at,
        reporter_email=reporter.email if reporter else None,
        question_text=question.text if question else None,
    )


@router.post(
    "/reports",
    response_model=ReportOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(REPORT_LIMIT)],
)
def create_report(body: ReportIn, db: DB, user: CurrentUser) -> ReportOut:
    if body.question_id is not None and db.get(Question, body.question_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Question not found")
    if body.paper_id is not None and db.get(Paper, body.paper_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Paper not found")
    report = Report(
        reporter_id=user.id,
        question_id=body.question_id,
        paper_id=body.paper_id,
        reason=body.reason.strip(),
    )
    db.add(report)
    db.commit()
    return _out(db, report)


@router.get("/admin/reports", response_model=list[ReportOut])
def list_reports(
    db: DB, _admin: AdminUser, status_filter: str | None = ReportStatus.open
) -> list[ReportOut]:
    stmt = select(Report).order_by(Report.created_at.desc(), Report.id.desc())
    if status_filter:
        stmt = stmt.where(Report.status == status_filter)
    return [_out(db, r) for r in db.scalars(stmt)]


@router.patch("/admin/reports/{report_id}", response_model=ReportOut)
def update_report(report_id: int, body: ReportUpdate, db: DB, admin: AdminUser) -> ReportOut:
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report not found")
    report.status = body.status
    closed = body.status != ReportStatus.open
    report.resolved_by = admin.id if closed else None
    report.resolved_at = datetime.now(UTC) if closed else None
    db.commit()
    return _out(db, report)
