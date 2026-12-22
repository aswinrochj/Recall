"""Upload past papers, follow OCR status, and review the extracted questions.

Who can do what:
  - any signed-in student: upload; see, review and approve their own papers
  - admin: everything, on every paper
Questions only count for predictions after a human approves them (status "done").
"""

import hashlib
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import ocr, storage
from app.auth import AdminUser, CurrentUser
from app.config import Settings, get_settings
from app.db import get_db
from app.models import Paper, PaperStatus, Question, Role, Season, Subject, Unit, User
from app.observability import UPLOAD_LIMIT
from app.queue import Enqueue, get_enqueue_paper, get_enqueue_recompute

router = APIRouter(prefix="/papers", tags=["papers"])
DB = Annotated[Session, Depends(get_db)]

# Checked from the first bytes of the file ("magic numbers"), not the name or browser type.
SIGNATURES = {
    b"%PDF-": ("pdf", "application/pdf"),
    b"\xff\xd8\xff": ("jpg", "image/jpeg"),
    b"\x89PNG\r\n\x1a\n": ("png", "image/png"),
}


def sniff(data: bytes) -> tuple[str, str] | None:
    for magic, kind in SIGNATURES.items():
        if data.startswith(magic):
            return kind
    return None


# ---------- Schemas ----------


class PageOut(BaseModel):
    page_number: int
    image_url: str
    ocr_confidence: float | None


class QuestionOut(BaseModel):
    id: int
    part: str
    label: str
    marks: int
    unit_id: int | None
    text: str
    ocr_confidence: float | None
    needs_check: bool


class PaperOut(BaseModel):
    id: int
    subject_id: int
    subject_code: str
    exam_year: int
    exam_season: str
    status: str
    attempts: int
    error: str | None
    page_count: int | None
    ocr_seconds: float | None
    original_filename: str
    created_at: datetime


class PaperDetail(PaperOut):
    pages: list[PageOut]
    questions: list[QuestionOut]


class QuestionIn(BaseModel):
    part: str = Field(pattern="^[ABC]$")
    label: str = Field(min_length=1, max_length=20)
    marks: int = Field(ge=1, le=20)
    unit_id: int | None = None
    text: str = Field(min_length=3, max_length=4000)


# ---------- Helpers ----------


def _out(paper: Paper) -> PaperOut:
    return PaperOut(
        id=paper.id,
        subject_id=paper.subject_id,
        subject_code=paper.subject.code,
        exam_year=paper.exam_year,
        exam_season=paper.exam_season,
        status=paper.status,
        attempts=paper.attempts,
        error=paper.error,
        page_count=paper.page_count,
        ocr_seconds=paper.ocr_seconds,
        original_filename=paper.original_filename,
        created_at=paper.created_at,
    )


def _detail(paper: Paper) -> PaperDetail:
    return PaperDetail(
        **_out(paper).model_dump(),
        pages=[
            PageOut(
                page_number=p.page_number,
                image_url=f"/papers/{paper.id}/pages/{p.page_number}/image",
                ocr_confidence=p.ocr_confidence,
            )
            for p in paper.pages
        ],
        questions=[QuestionOut.model_validate(q, from_attributes=True) for q in paper.questions],
    )


def _get_paper_for(db: Session, paper_id: int, user: User) -> Paper:
    paper = db.get(Paper, paper_id)
    # 404 (not 403) for other people's papers, so ids can't be probed.
    if paper is None or (user.role != Role.admin and paper.uploaded_by != user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Paper not found")
    return paper


async def _read_limited(upload: UploadFile, limit: int) -> bytes:
    data = await upload.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"{upload.filename} is larger than the limit")
    return data


# ---------- Routes ----------


@router.post(
    "",
    response_model=PaperOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(UPLOAD_LIMIT)],
)
async def upload_paper(
    db: DB,
    user: CurrentUser,
    settings: Annotated[Settings, Depends(get_settings)],
    enqueue: Annotated[Enqueue, Depends(get_enqueue_paper)],
    subject_id: Annotated[int, Form()],
    exam_year: Annotated[int, Form(ge=2000, le=2100)],
    exam_season: Annotated[Season, Form()],
    rights_confirmed: Annotated[bool, Form()],
    files: Annotated[list[UploadFile], File()],
) -> PaperOut:
    if not rights_confirmed:
        raise HTTPException(422, "Please confirm you can share this paper")
    if db.get(Subject, subject_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Subject not found")
    if not 1 <= len(files) <= settings.max_pages:
        raise HTTPException(422, f"Upload one PDF or 1-{settings.max_pages} photos")

    limit = settings.max_upload_mb * 1024 * 1024
    blobs: list[tuple[bytes, str, str]] = []  # (data, extension, content type)
    for upload in files:
        data = await _read_limited(upload, limit)
        kind = sniff(data)
        if kind is None:
            raise HTTPException(
                status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Only PDF, JPG or PNG files are accepted"
            )
        blobs.append((data, *kind))

    is_pdf = [ext == "pdf" for _, ext, _ in blobs]
    if any(is_pdf) and len(blobs) > 1:
        raise HTTPException(422, "Upload a single PDF, or photos only")
    try:
        pages = ocr.count_pdf_pages(blobs[0][0]) if is_pdf[0] else len(blobs)
    except ocr.UnreadableFileError as exc:
        raise HTTPException(422, str(exc)) from exc
    if pages > settings.max_pages:
        raise HTTPException(422, f"Papers can have at most {settings.max_pages} pages")

    digest = hashlib.sha256(b"".join(d for d, _, _ in blobs)).hexdigest()
    if db.scalar(select(Paper.id).where(Paper.file_sha256 == digest)):
        raise HTTPException(status.HTTP_409_CONFLICT, "This paper has already been uploaded")

    paper = Paper(
        subject_id=subject_id,
        exam_year=exam_year,
        exam_season=exam_season,
        uploaded_by=user.id,
        original_filename=(files[0].filename or "upload")[:255],
        file_path="pending",
        file_sha256=digest,
        content_type=blobs[0][2],
        page_count=pages,
    )
    db.add(paper)
    try:
        db.flush()
    except IntegrityError as exc:  # two identical uploads at the same moment
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Already uploaded") from exc
    paths = [
        storage.save(f"{storage.paper_dir(paper.id)}/original-{i}.{ext}", data)
        for i, (data, ext, _) in enumerate(blobs, start=1)
    ]
    paper.file_path = "|".join(paths)
    db.commit()
    enqueue(paper.id)
    return _out(paper)


@router.get("", response_model=list[PaperOut])
def list_papers(db: DB, user: CurrentUser, status_filter: str | None = None) -> list[PaperOut]:
    """Students see their own uploads; admins see all (optionally filtered by status)."""
    query = select(Paper).order_by(Paper.created_at.desc()).limit(200)
    if user.role != Role.admin:
        query = query.where(Paper.uploaded_by == user.id)
    if status_filter:
        query = query.where(Paper.status == status_filter)
    return [_out(p) for p in db.scalars(query).all()]


@router.get("/{paper_id}", response_model=PaperDetail)
def get_paper(paper_id: int, db: DB, user: CurrentUser) -> PaperDetail:
    return _detail(_get_paper_for(db, paper_id, user))


@router.get("/{paper_id}/pages/{page_number}/image")
def page_image(paper_id: int, page_number: int, db: DB, user: CurrentUser) -> Response:
    paper = _get_paper_for(db, paper_id, user)
    page = next((p for p in paper.pages if p.page_number == page_number), None)
    if page is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Page not found")
    try:
        data = storage.read(page.image_path)
    except FileNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Page image not found") from exc
    # Private: only the uploader and admins may see it, so browsers must not share-cache it.
    return Response(
        data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"}
    )


@router.put("/{paper_id}/questions", response_model=PaperDetail)
def save_review(paper_id: int, body: list[QuestionIn], db: DB, user: CurrentUser) -> PaperDetail:
    """Save the reviewer's edited list of questions (replaces the OCR draft)."""
    paper = _get_paper_for(db, paper_id, user)
    if paper.status != PaperStatus.needs_review:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Only papers waiting for review can be edited"
        )
    unit_ids = set(db.scalars(select(Unit.id).where(Unit.subject_id == paper.subject_id)))
    labels = [q.label for q in body]
    if len(labels) != len(set(labels)):
        raise HTTPException(422, "Each question label must be unique")
    for q in body:
        if q.unit_id is not None and q.unit_id not in unit_ids:
            raise HTTPException(422, f"Question {q.label}: unit does not belong to this subject")
    paper.questions.clear()
    db.flush()
    for q in body:
        paper.questions.append(
            Question(
                subject_id=paper.subject_id,
                part=q.part,
                label=q.label,
                marks=q.marks,
                unit_id=q.unit_id,
                text=q.text.strip(),
                needs_check=False,
            )
        )
    db.commit()
    db.refresh(paper)
    return _detail(paper)


@router.post("/{paper_id}/approve", response_model=PaperOut)
def approve(
    paper_id: int,
    db: DB,
    user: CurrentUser,
    recompute: Annotated[Enqueue, Depends(get_enqueue_recompute)],
) -> PaperOut:
    paper = _get_paper_for(db, paper_id, user)
    if paper.status != PaperStatus.needs_review:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Only papers waiting for review can be approved"
        )
    if not paper.questions:
        raise HTTPException(422, "A paper needs at least one question")
    for q in paper.questions:
        q.needs_check = False
    paper.status = PaperStatus.done
    paper.reviewed_at = datetime.now(UTC)
    db.commit()
    recompute(paper.subject_id)  # new data -> new topics, model and predictions
    return _out(paper)


@router.post("/{paper_id}/retry", response_model=PaperOut)
def retry(
    paper_id: int,
    db: DB,
    user: CurrentUser,
    enqueue: Annotated[Enqueue, Depends(get_enqueue_paper)],
) -> PaperOut:
    paper = _get_paper_for(db, paper_id, user)
    if paper.status != PaperStatus.failed:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only failed papers can be retried")
    paper.status = PaperStatus.queued
    paper.attempts = 0
    paper.error = None
    db.commit()
    enqueue(paper.id)
    return _out(paper)


@router.delete("/{paper_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_paper(
    paper_id: int,
    db: DB,
    _admin: AdminUser,
    recompute: Annotated[Enqueue, Depends(get_enqueue_recompute)],
) -> None:
    paper = db.get(Paper, paper_id)
    if paper is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Paper not found")
    was_used, subject_id = paper.status == PaperStatus.done, paper.subject_id
    db.delete(paper)
    db.commit()
    storage.delete_prefix(storage.paper_dir(paper_id))
    if was_used:  # its questions fed the model: regroup topics and retrain without them
        recompute(subject_id)
