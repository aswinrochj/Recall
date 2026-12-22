"""Train from the website: an admin "Retrain now" button, its job status, and the report.

Training normally happens by itself after every approved paper (see papers.approve). These
routes let an admin start it on demand and let anyone signed in download the latest report.
"""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import AdminUser, CurrentUser
from app.db import get_db
from app.ml.report import render_markdown
from app.models import ModelRun
from app.queue import get_enqueue_retrain, get_job_status

router = APIRouter(tags=["training"])
DB = Annotated[Session, Depends(get_db)]


@router.post("/admin/retrain", status_code=status.HTTP_202_ACCEPTED)
def retrain(
    _admin: AdminUser, enqueue: Annotated[Callable[[], str], Depends(get_enqueue_retrain)]
) -> dict:
    """Queue a full retrain (backtest every method, keep the best, rewrite predictions)."""
    return {"job_id": enqueue(), "status": "queued"}


@router.get("/admin/jobs/{job_id}")
def job(
    _admin: AdminUser,
    lookup: Annotated[Callable[[str], dict], Depends(get_job_status)],
    job_id: Annotated[str, Path(pattern=r"^[A-Za-z0-9-]{1,64}$")],
) -> dict:
    return lookup(job_id)


@router.get("/model/report")
def report(db: DB, _user: CurrentUser) -> Response:
    """The active model's evaluation report as Markdown. Rebuilt from the numbers stored with
    the model run, so it works even where the API can't see the worker's files (Render)."""
    run = db.scalar(select(ModelRun).where(ModelRun.is_active))
    if run is None:
        raise HTTPException(404, "No model has been trained yet")
    return Response(
        render_markdown(run.metrics),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="evaluation-{run.version}.md"'},
    )
