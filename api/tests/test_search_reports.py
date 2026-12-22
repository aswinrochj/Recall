"""Full-text search, reports/moderation and the public auth config."""

from sqlalchemy.orm import Session

from app.models import PaperStatus, Subject
from tests.conftest import login
from tests.test_topics import make_paper


def _subject(db: Session) -> Subject:
    s = Subject(code="EC3401", name="Networks and Security", regulation=2021, semester=4)
    db.add(s)
    db.flush()
    make_paper(db, s, 2023, ["Explain the RSA algorithm.", "Explain routing protocols."], "done")
    make_paper(db, s, 2024, ["Describe distance vector routing."], PaperStatus.done)
    make_paper(db, s, 2025, ["Explain route poisoning."], PaperStatus.needs_review)
    db.commit()
    return s


def test_search_uses_stemming_and_only_reviewed_papers(client, db: Session) -> None:
    s = _subject(db)
    assert client.get("/search?q=routing").status_code == 401
    login(client, "priya@college.edu")
    body = client.get("/search", params={"q": "route"}).json()
    texts = [q["text"] for g in body["groups"] for q in g["questions"]]
    assert sorted(texts) == ["Describe distance vector routing.", "Explain routing protocols."]
    assert body["total"] == 2  # "route poisoning" is in an unreviewed paper
    assert all(g["subject_code"] == "EC3401" for g in body["groups"])

    body = client.get("/search", params={"q": "routing -vector", "subject_id": s.id}).json()
    assert [q["text"] for g in body["groups"] for q in g["questions"]] == [
        "Explain routing protocols."
    ]
    assert client.get("/search", params={"q": "rsa", "marks": 2}).json()["total"] == 0
    assert client.get("/search", params={"q": "r"}).status_code == 422


def test_reports_flow(client, db: Session) -> None:
    _subject(db)
    login(client, "priya@college.edu")
    q = client.get("/search", params={"q": "RSA"}).json()["groups"][0]["questions"][0]
    question_id = q["id"]
    bad = client.post("/reports", json={"reason": "Wrong text here"})
    assert bad.status_code == 422  # needs exactly one target
    res = client.post("/reports", json={"question_id": question_id, "reason": "OCR typo in RSA"})
    assert res.status_code == 201 and res.json()["status"] == "open"
    missing = client.post("/reports", json={"question_id": 999999, "reason": "nope!"})
    assert missing.status_code == 404
    assert client.get("/admin/reports").status_code == 403

    login(client, "admin@college.edu")
    open_reports = client.get("/admin/reports").json()
    assert len(open_reports) == 1 and open_reports[0]["reporter_email"] == "priya@college.edu"
    assert open_reports[0]["question_text"] == "Explain the RSA algorithm."
    rid = open_reports[0]["id"]
    assert client.patch(f"/admin/reports/{rid}", json={"status": "resolved"}).json()["status"] == (
        "resolved"
    )
    assert client.get("/admin/reports").json() == []
    assert len(client.get("/admin/reports", params={"status_filter": "resolved"}).json()) == 1


def test_auth_config_is_public(client) -> None:
    body = client.get("/auth/config").json()
    assert body == {
        "google_enabled": False,
        "dev_login_enabled": True,
        "email_domain": "college.edu",
    }
