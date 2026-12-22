"""Background jobs run by the RQ worker.

process_paper: file -> page images -> pre-process -> OCR -> split into questions.
Status: queued -> processing -> needs_review (success) or failed (after MAX_ATTEMPTS).
The job is idempotent: a retry deletes the pages/questions of the earlier attempt first.
"""

import logging
import time
from collections.abc import Callable
from io import BytesIO

from sqlalchemy.orm import Session

from app import ocr, storage
from app.db import SessionLocal
from app.models import Paper, PaperPage, PaperStatus, Question
from app.queue import MAX_ATTEMPTS
from app.splitter import Line, split_questions

log = logging.getLogger("recall.jobs")

OcrFn = Callable[[object], list[Line]]


class NoQuestionsFound(RuntimeError):
    pass


def _page_images(paper: Paper) -> list:
    images = []
    for path in paper.file_path.split("|"):
        data = storage.read(path)
        if path.endswith(".pdf"):
            images.extend(ocr.pdf_to_images(data))
        else:
            images.append(ocr.load_image(data))
    return images


def _run_ocr(db: Session, paper: Paper, read_lines: OcrFn) -> int:
    paper.pages.clear()
    paper.questions.clear()
    db.flush()

    all_lines: list[Line] = []
    images = _page_images(paper)
    for number, image in enumerate(images, start=1):
        prepared = ocr.preprocess(image)
        buffer = BytesIO()
        prepared.view.save(buffer, format="JPEG", quality=85)
        image_path = storage.save(
            f"{storage.paper_dir(paper.id)}/page-{number}.jpg", buffer.getvalue()
        )
        lines = read_lines(prepared.ocr)
        all_lines.extend(lines)
        mean_conf = sum(ln.confidence for ln in lines) / len(lines) if lines else None
        paper.pages.append(
            PaperPage(
                page_number=number,
                image_path=image_path,
                ocr_text="\n".join(ln.text for ln in lines),
                ocr_confidence=mean_conf,
            )
        )

    extracted = split_questions(all_lines)
    if not extracted:
        raise NoQuestionsFound("No questions found. The scan may be unreadable or not a paper.")

    unit_ids = {u.number: u.id for u in paper.subject.units}
    for q in extracted:
        paper.questions.append(
            Question(
                subject_id=paper.subject_id,
                part=q.part,
                label=q.label,
                marks=q.marks,
                text=q.text,
                unit_id=unit_ids.get(q.unit_guess) if q.unit_guess else None,
                ocr_confidence=q.confidence,
                needs_check=q.needs_check,
            )
        )
    paper.page_count = len(images)
    return len(extracted)


def process_paper(
    paper_id: int,
    session_factory: Callable[[], Session] = SessionLocal,
    read_lines: OcrFn = ocr.ocr_lines,
) -> str:
    with session_factory() as db:
        paper = db.get(Paper, paper_id)
        if paper is None or paper.status in (PaperStatus.needs_review, PaperStatus.done):
            return "skipped"
        paper.status = PaperStatus.processing
        paper.attempts += 1
        paper.error = None
        db.commit()

        started = time.perf_counter()
        try:
            count = _run_ocr(db, paper, read_lines)
        except Exception as exc:
            db.rollback()
            paper = db.get(Paper, paper_id)
            paper.error = str(exc)[:500] or exc.__class__.__name__
            final = paper.attempts >= MAX_ATTEMPTS or isinstance(
                exc, NoQuestionsFound | ocr.UnreadableFileError
            )
            paper.status = PaperStatus.failed if final else PaperStatus.queued
            db.commit()
            log.warning(
                "ocr_failed",
                extra={"paper_id": paper_id, "attempt": paper.attempts, "final": final},
            )
            if final:
                return "failed"
            raise  # RQ schedules the next attempt

        paper.status = PaperStatus.needs_review
        paper.ocr_seconds = round(time.perf_counter() - started, 2)
        db.commit()
        log.info(
            "ocr_done",
            extra={"paper_id": paper_id, "questions": count, "seconds": paper.ocr_seconds},
        )
        return "needs_review"


def recompute_subject(
    subject_id: int,
    session_factory: Callable[[], Session] = SessionLocal,
    embed=None,
    **train_kwargs,
) -> dict:
    """After new reviewed papers: re-cluster the subject's topics, then retrain the (pooled)
    model and rewrite predictions for every subject."""
    from app.config import get_settings
    from app.ml.predict import refresh_all
    from app.ml.topics import recluster_subject

    with session_factory() as db:
        kwargs = {"embed": embed} if embed is not None else {}
        result = recluster_subject(
            db, subject_id, threshold=get_settings().topic_threshold, **kwargs
        )
        db.commit()
        log.info("recluster_done", extra={"subject_id": subject_id, **result.__dict__})
        trained = refresh_all(db, **train_kwargs)
    decision = trained.run.metrics["decision"]
    return {**result.__dict__, "model_version": trained.run.version, **decision}


def retrain_all(session_factory: Callable[[], Session] = SessionLocal, **train_kwargs) -> dict:
    """Admin "Retrain now": backtest every method on all reviewed papers, keep the best one,
    and rewrite predictions for every subject. Topics are left as they are."""
    from app.ml.predict import refresh_all
    from app.ml.scorers import BY_NAME

    with session_factory() as db:
        trained = refresh_all(db, **train_kwargs)
    decision = trained.run.metrics["decision"]
    return {
        "model_version": trained.run.version,
        "method_label": BY_NAME[decision["chosen"]].label,
        **decision,
    }
