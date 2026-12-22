"""Basic metrics for admins: OCR time and failures, queue size, API latency, active model."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import AdminUser
from app.db import get_db
from app.models import ModelRun, Paper, PaperStatus
from app.observability import COUNTS, latency_summary

router = APIRouter(tags=["metrics"])
DB = Annotated[Session, Depends(get_db)]


def queue_size() -> int | None:
    try:
        from app.queue import get_queue

        return get_queue().count
    except Exception:  # Redis down: report "unknown" instead of failing the page
        return None


def get_queue_size() -> int | None:
    return queue_size()


@router.get("/metrics")
def metrics(
    db: DB,
    _admin: AdminUser,
    queued_jobs: Annotated[int | None, Depends(get_queue_size)],
) -> dict:
    by_status = dict(db.execute(select(Paper.status, func.count()).group_by(Paper.status)).all())
    ocr = db.execute(
        select(
            func.count(Paper.ocr_seconds),
            func.avg(Paper.ocr_seconds),
            func.percentile_cont(0.95).within_group(Paper.ocr_seconds),
        ).where(Paper.ocr_seconds.is_not(None))
    ).one()
    run = db.scalar(select(ModelRun).where(ModelRun.is_active))
    return {
        "papers_by_status": {s.value: by_status.get(s.value, 0) for s in PaperStatus},
        "ocr": {
            "timed_papers": ocr[0],
            "avg_seconds": round(float(ocr[1]), 2) if ocr[1] is not None else None,
            "p95_seconds": round(float(ocr[2]), 2) if ocr[2] is not None else None,
            "failed": by_status.get(PaperStatus.failed.value, 0),
        },
        "queue": {"jobs_waiting": queued_jobs},
        "api": {**latency_summary(), **COUNTS, "note": "since this API process started"},
        "model": {"version": run.version, "method": run.model_type} if run else None,
    }
