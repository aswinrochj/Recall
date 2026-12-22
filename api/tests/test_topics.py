"""Re-clustering a subject's approved questions, and the admin topic tools."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ml.topics import recluster_subject
from app.models import Paper, PaperStatus, Question, Season, Subject, Topic
from tests.conftest import login
from tests.fake_embed import fake_embed

TEXTS = {
    2022: ["Explain the RSA algorithm.", "Explain types of firewall."],
    2023: ["RSA algorithm key generation.", "Firewall types and limitations."],
    2024: ["Explain RSA algorithm encryption.", "Explain TCP congestion control."],
}


def make_paper(db: Session, subject: Subject, year: int, texts: list[str], status: str) -> Paper:
    paper = Paper(
        subject_id=subject.id,
        exam_year=year,
        exam_season=Season.nov_dec,
        original_filename="p.pdf",
        file_path="x",
        file_sha256=f"{year}{status}".ljust(64, "0"),
        content_type="application/pdf",
        status=status,
    )
    paper.questions = [
        Question(subject_id=subject.id, part="B", label=f"{11 + i}(a)", marks=13, text=t)
        for i, t in enumerate(texts)
    ]
    db.add(paper)
    db.flush()
    return paper


@pytest.fixture
def subject(db: Session) -> Subject:
    s = Subject(code="EC3401", name="Networks and Security", regulation=2021, semester=4)
    db.add(s)
    db.flush()
    for year, texts in TEXTS.items():
        make_paper(db, s, year, texts, PaperStatus.done)
    make_paper(db, s, 2025, ["Explain quantum routing."], PaperStatus.needs_review)
    db.commit()
    return s


def _topics(db: Session, subject: Subject) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for topic in db.scalars(select(Topic).where(Topic.subject_id == subject.id)):
        out[topic.label] = sorted(
            db.scalars(select(Question.text).where(Question.topic_id == topic.id))
        )
    return out


def test_recluster_groups_only_approved_questions(db: Session, subject: Subject) -> None:
    result = recluster_subject(db, subject.id, threshold=0.6, embed=fake_embed)
    assert result.questions == 6 and result.embedded == 6
    groups = sorted(sorted(v) for v in _topics(db, subject).values())
    assert sorted(len(g) for g in groups) == [1, 2, 3]
    assert all("quantum" not in t for g in groups for t in g)  # unreviewed paper ignored


def test_recluster_is_repeatable_and_reuses_embeddings(db: Session, subject: Subject) -> None:
    recluster_subject(db, subject.id, threshold=0.6, embed=fake_embed)
    first = sorted(sorted(v) for v in _topics(db, subject).values())
    again = recluster_subject(db, subject.id, threshold=0.6, embed=fake_embed)
    assert again.embedded == 0
    assert sorted(sorted(v) for v in _topics(db, subject).values()) == first


def test_manual_topics_survive_reclustering(db: Session, subject: Subject) -> None:
    recluster_subject(db, subject.id, threshold=0.6, embed=fake_embed)
    tcp = db.scalar(select(Question).where(Question.text.like("%TCP%")))
    manual = Topic(subject_id=subject.id, label="TCP congestion control", is_manual=True)
    db.add(manual)
    db.flush()
    tcp.topic_id = manual.id
    db.commit()
    result = recluster_subject(db, subject.id, threshold=0.6, embed=fake_embed)
    assert result.manual_topics_kept == 1
    assert _topics(db, subject)["TCP congestion control"] == ["Explain TCP congestion control."]


def test_topic_api_read_and_admin_tools(client: TestClient, db: Session, subject: Subject):
    recluster_subject(db, subject.id, threshold=0.6, embed=fake_embed)
    login(client, "student@college.edu")
    topics = client.get(f"/subjects/{subject.id}/topics").json()
    assert [t["question_count"] for t in topics] == [3, 2, 1]
    detail = client.get(f"/topics/{topics[0]['id']}").json()
    assert [q["exam_year"] for q in detail["questions"]] == [2024, 2023, 2022]
    assert client.patch(f"/topics/{topics[0]['id']}", json={"label": "RSA"}).status_code == 403

    login(client, "admin@college.edu")
    res = client.patch(f"/topics/{topics[0]['id']}", json={"label": "RSA algorithm"})
    assert res.json()["is_manual"] is True and res.json()["label"] == "RSA algorithm"

    merged = client.post(
        "/topics/merge", json={"topic_ids": [topics[1]["id"], topics[2]["id"]], "label": "Mixed"}
    ).json()
    assert merged["question_count"] == 3

    q_ids = [q["id"] for q in client.get(f"/topics/{merged['id']}").json()["questions"]][:1]
    split = client.post(
        f"/topics/{merged['id']}/split", json={"question_ids": q_ids, "label": "Firewall limits"}
    )
    assert split.status_code == 200 and split.json()["question_count"] == 1


def test_split_rejects_questions_from_other_topics(client, db: Session, subject: Subject):
    recluster_subject(db, subject.id, threshold=0.6, embed=fake_embed)
    login(client, "admin@college.edu")
    a, b = client.get(f"/subjects/{subject.id}/topics").json()[:2]
    foreign = client.get(f"/topics/{b['id']}").json()["questions"][0]["id"]
    res = client.post(
        f"/topics/{a['id']}/split", json={"question_ids": [foreign], "label": "Firewall limits"}
    )
    assert res.status_code == 422
