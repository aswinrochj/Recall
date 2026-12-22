"""Upload checks, permissions, the OCR job, review and approval."""

from contextlib import nullcontext

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.jobs import process_paper
from app.main import app
from app.models import Paper, PaperStatus, Subject, Unit
from app.queue import MAX_ATTEMPTS, get_enqueue_paper
from app.splitter import Line
from tests.conftest import login
from tests.helpers import PAPER_TEXT, pdf_bytes, png_bytes, text_page


@pytest.fixture
def queued(client: TestClient) -> list[int]:
    calls: list[int] = []
    app.dependency_overrides[get_enqueue_paper] = lambda: calls.append
    yield calls
    app.dependency_overrides.pop(get_enqueue_paper, None)


@pytest.fixture
def subject(db: Session) -> Subject:
    s = Subject(code="EC3401", name="Networks and Security", regulation=2021, semester=4)
    s.units = [Unit(number=n, name=f"Unit {n}") for n in range(1, 6)]
    db.add(s)
    db.commit()
    return s


def _upload(client: TestClient, subject_id: int, files: list, **form) -> object:
    data = {
        "subject_id": str(subject_id),
        "exam_year": "2024",
        "exam_season": "nov_dec",
        "rights_confirmed": "true",
    }
    data.update(form)
    return client.post("/papers", data=data, files=[("files", f) for f in files])


def fake_ocr(_image) -> list[Line]:
    return [Line(t, 92.0) for t in PAPER_TEXT]


def run_job(db: Session, paper_id: int, read_lines=fake_ocr) -> str:
    return process_paper(paper_id, session_factory=lambda: nullcontext(db), read_lines=read_lines)


# ---------- Upload checks ----------


def test_upload_requires_sign_in(client: TestClient, subject: Subject) -> None:
    res = _upload(client, subject.id, [("p.pdf", pdf_bytes(), "application/pdf")])
    assert res.status_code == 401


def test_upload_pdf_is_queued(client: TestClient, subject: Subject, queued: list[int]) -> None:
    login(client, "s@college.edu")
    res = _upload(client, subject.id, [("p.pdf", pdf_bytes(pages=2), "application/pdf")])
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["status"] == "queued" and body["page_count"] == 2
    assert queued == [body["id"]]


def test_fake_extension_is_rejected(client: TestClient, subject: Subject, queued) -> None:
    login(client, "s@college.edu")
    res = _upload(client, subject.id, [("virus.pdf", b"MZ\x90\x00 not a pdf", "application/pdf")])
    assert res.status_code == 415
    assert queued == []


def test_too_large_file_is_rejected(client: TestClient, subject: Subject, queued, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "max_upload_mb", 0)
    login(client, "s@college.edu")
    res = _upload(client, subject.id, [("p.pdf", pdf_bytes(), "application/pdf")])
    assert res.status_code == 413


def test_too_many_pages_rejected(client: TestClient, subject: Subject, queued) -> None:
    login(client, "s@college.edu")
    res = _upload(client, subject.id, [("p.pdf", pdf_bytes(pages=11), "application/pdf")])
    assert res.status_code == 422


def test_rights_must_be_confirmed(client: TestClient, subject: Subject, queued) -> None:
    login(client, "s@college.edu")
    res = _upload(
        client, subject.id, [("p.png", png_bytes(), "image/png")], rights_confirmed="false"
    )
    assert res.status_code == 422


def test_pdf_and_photos_cannot_be_mixed(client: TestClient, subject: Subject, queued) -> None:
    login(client, "s@college.edu")
    files = [("p.pdf", pdf_bytes(), "application/pdf"), ("a.png", png_bytes(), "image/png")]
    assert _upload(client, subject.id, files).status_code == 422


def test_duplicate_upload_is_409(client: TestClient, subject: Subject, queued) -> None:
    login(client, "s@college.edu")
    pdf = pdf_bytes()
    assert _upload(client, subject.id, [("p.pdf", pdf, "application/pdf")]).status_code == 201
    assert _upload(client, subject.id, [("q.pdf", pdf, "application/pdf")]).status_code == 409


# ---------- OCR job ----------


def test_job_extracts_questions_and_waits_for_review(
    client: TestClient, db: Session, subject: Subject, queued
) -> None:
    login(client, "s@college.edu")
    paper_id = _upload(client, subject.id, [("a.png", png_bytes(), "image/png")]).json()["id"]
    assert run_job(db, paper_id) == "needs_review"

    detail = client.get(f"/papers/{paper_id}").json()
    assert detail["status"] == "needs_review" and detail["attempts"] == 1
    assert [q["label"] for q in detail["questions"]] == ["1", "2", "11(a)", "11(b)"]
    unit_numbers = {u.id: u.number for u in subject.units}
    assert [unit_numbers[q["unit_id"]] for q in detail["questions"]] == [1, 1, 1, 1]
    assert detail["ocr_seconds"] is not None
    img = client.get(detail["pages"][0]["image_url"])
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"


def test_job_retries_then_fails(client: TestClient, db: Session, subject: Subject, queued):
    login(client, "s@college.edu")
    paper_id = _upload(client, subject.id, [("a.png", png_bytes(), "image/png")]).json()["id"]

    def broken(_image):
        raise RuntimeError("tesseract crashed")

    for _ in range(1, MAX_ATTEMPTS):
        with pytest.raises(RuntimeError):
            run_job(db, paper_id, broken)  # re-raised so RQ schedules a retry
        assert db.get(Paper, paper_id).status == PaperStatus.queued
    assert run_job(db, paper_id, broken) == "failed"
    paper = db.get(Paper, paper_id)
    assert paper.status == PaperStatus.failed and paper.attempts == MAX_ATTEMPTS
    assert "tesseract crashed" in paper.error


def test_unreadable_scan_fails_without_retrying(client, db, subject, queued) -> None:
    login(client, "s@college.edu")
    paper_id = _upload(client, subject.id, [("a.png", png_bytes(), "image/png")]).json()["id"]
    assert run_job(db, paper_id, lambda _img: [Line("noise", 20.0)]) == "failed"
    assert "No questions found" in db.get(Paper, paper_id).error


def test_failed_paper_can_be_retried(client, db, subject, queued) -> None:
    login(client, "s@college.edu")
    paper_id = _upload(client, subject.id, [("a.png", png_bytes(), "image/png")]).json()["id"]
    run_job(db, paper_id, lambda _img: [])
    res = client.post(f"/papers/{paper_id}/retry")
    assert res.status_code == 200 and res.json()["status"] == "queued"
    assert queued == [paper_id, paper_id]
    assert run_job(db, paper_id) == "needs_review"


# ---------- Review ----------


def test_review_edit_and_approve(client, db, subject, queued, recompute_calls) -> None:
    login(client, "s@college.edu")
    paper_id = _upload(client, subject.id, [("a.png", png_bytes(), "image/png")]).json()["id"]
    run_job(db, paper_id)
    unit4 = next(u.id for u in subject.units if u.number == 4)
    edited = [
        {"part": "A", "label": "1", "marks": 2, "unit_id": None, "text": "Define a network."},
        {
            "part": "A",
            "label": "7",
            "marks": 2,
            "unit_id": unit4,
            "text": "Why is RSA considered secure?",
        },
    ]
    res = client.put(f"/papers/{paper_id}/questions", json=edited)
    assert res.status_code == 200, res.text
    assert [q["label"] for q in res.json()["questions"]] == ["1", "7"]

    res = client.post(f"/papers/{paper_id}/approve")
    assert res.status_code == 200 and res.json()["status"] == "done"
    assert recompute_calls == [subject.id]  # approval triggers new topics + predictions
    # Approved papers are locked against further review edits.
    assert client.put(f"/papers/{paper_id}/questions", json=edited).status_code == 409


def test_review_rejects_unit_from_another_subject(client, db, subject, queued) -> None:
    other = Subject(code="CS3491", name="AI and ML", regulation=2021, semester=4)
    other.units = [Unit(number=1, name="Problem Solving")]
    db.add(other)
    db.commit()
    login(client, "s@college.edu")
    paper_id = _upload(client, subject.id, [("a.png", png_bytes(), "image/png")]).json()["id"]
    run_job(db, paper_id)
    bad = [{"part": "A", "label": "1", "marks": 2, "unit_id": other.units[0].id, "text": "abc"}]
    assert client.put(f"/papers/{paper_id}/questions", json=bad).status_code == 422


def test_students_only_see_their_own_papers(client, db, subject, queued) -> None:
    login(client, "owner@college.edu")
    paper_id = _upload(client, subject.id, [("a.png", png_bytes(), "image/png")]).json()["id"]
    login(client, "other@college.edu")
    assert client.get(f"/papers/{paper_id}").status_code == 404
    assert client.get("/papers").json() == []
    login(client, "admin@college.edu")
    assert client.get(f"/papers/{paper_id}").status_code == 200
    assert len(client.get("/papers").json()) == 1


def test_only_admin_can_delete(client, db, subject, queued) -> None:
    login(client, "owner@college.edu")
    paper_id = _upload(client, subject.id, [("a.png", png_bytes(), "image/png")]).json()["id"]
    assert client.delete(f"/papers/{paper_id}").status_code == 403
    login(client, "admin@college.edu")
    assert client.delete(f"/papers/{paper_id}").status_code == 204
    assert client.delete(f"/papers/{paper_id}").status_code == 404


def test_deleting_an_approved_paper_retrains(client, db, subject, queued, recompute_calls) -> None:
    from app.models import Paper, PaperStatus

    login(client, "admin@college.edu")
    paper_id = _upload(client, subject.id, [("a.png", png_bytes(), "image/png")]).json()["id"]
    assert client.delete(f"/papers/{paper_id}").status_code == 204
    assert recompute_calls == []  # never approved: nothing to retrain
    other = png_bytes(text_page(angle=1.0))  # different bytes: not a duplicate upload
    paper_id = _upload(client, subject.id, [("b.png", other, "image/png")]).json()["id"]
    db.get(Paper, paper_id).status = PaperStatus.done
    db.commit()
    assert client.delete(f"/papers/{paper_id}").status_code == 204
    assert recompute_calls == [subject.id]


def test_database_storage_backend_round_trip(db, monkeypatch) -> None:
    """STORAGE_BACKEND=database keeps file bytes in Postgres (no shared disk needed)."""
    from contextlib import nullcontext

    from app import storage
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "storage_backend", "database")
    monkeypatch.setattr(storage, "open_session", lambda: nullcontext(db))
    storage.save("papers/7/page-1.jpg", b"jpeg-bytes")
    storage.save("papers/7/page-1.jpg", b"new-bytes")  # overwrite is fine
    assert storage.read("papers/7/page-1.jpg") == b"new-bytes"
    storage.delete_prefix("papers/7")
    with pytest.raises(FileNotFoundError):
        storage.read("papers/7/page-1.jpg")
    with pytest.raises(ValueError):
        storage.save("../etc/passwd", b"x")
