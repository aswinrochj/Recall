"""Made-up exam histories with a KNOWN pattern, for testing the ML code only.

Numbers produced from this data are test checks, never results: real metrics come only from
running app.ml.train on reviewed real papers.

Pattern per subject: "core" topics are asked almost every exam, "alternating" topics are
asked every second exam, "rare" topics now and then.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.ml.dataset import APPEARANCE_COLUMNS, SESSION_COLUMNS
from app.models import Paper, PaperStatus, Question, Season, Subject, Topic, Unit, session_index

KINDS = ["core"] * 4 + ["alternating"] * 8 + ["rare"] * 12


def asked(kind: str, topic: int, exam_no: int, rng: np.random.Generator) -> bool:
    if kind == "core":
        return rng.random() < 0.9
    if kind == "alternating":
        return exam_no % 2 == topic % 2
    return rng.random() < 0.1


def history(
    n_subjects: int = 2, n_exams: int = 10, seed: int = 0
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(appearances, sessions) DataFrames shaped like app.ml.dataset.load() returns."""
    rng = np.random.default_rng(seed)
    apps, sess = [], []
    qid = 0
    for subject_id in range(1, n_subjects + 1):
        for exam_no in range(n_exams):
            session = session_index(2016 + exam_no // 2, ("apr_may", "nov_dec")[exam_no % 2])
            sess.append((subject_id, session))
            for t, kind in enumerate(KINDS):
                if asked(kind, t, exam_no, rng):
                    qid += 1
                    topic_id = subject_id * 1000 + t
                    marks = 2 if kind == "rare" else 13
                    apps.append((subject_id, topic_id, float(t % 5 + 1), session, marks, qid))
    return (
        pd.DataFrame(apps, columns=APPEARANCE_COLUMNS),
        pd.DataFrame(sess, columns=SESSION_COLUMNS),
    )


def seed_db(
    db: Session, code: str = "EC3401", n_exams: int = 8, seed: int = 0, manual: bool = False
) -> Subject:
    """Store a synthetic history as approved papers with topics and units in the database.
    manual=True marks the topics as admin-made, so re-clustering keeps them."""
    rng = np.random.default_rng(seed)
    subject = Subject(code=code, name=f"{code} synthetic", regulation=2021, semester=4)
    subject.units = [Unit(number=n, name=f"Unit {n}") for n in range(1, 6)]
    db.add(subject)
    db.flush()
    units = {u.number: u for u in subject.units}
    topics = [
        Topic(subject_id=subject.id, label=f"{code} topic {t} ({kind})", is_manual=manual)
        for t, kind in enumerate(KINDS)
    ]
    db.add_all(topics)
    db.flush()
    for exam_no in range(n_exams):
        year, season = 2018 + exam_no // 2, (Season.apr_may, Season.nov_dec)[exam_no % 2]
        paper = Paper(
            subject_id=subject.id,
            exam_year=year,
            exam_season=season,
            original_filename="synthetic.pdf",
            file_path="synthetic",
            file_sha256=f"{code}{exam_no}".ljust(64, "0"),
            content_type="application/pdf",
            status=PaperStatus.done,
        )
        questions = []
        for t, kind in enumerate(KINDS):
            if asked(kind, t, exam_no, rng):
                rare = kind == "rare"
                questions.append(
                    Question(
                        subject_id=subject.id,
                        part="A" if rare else "B",
                        label=str(len(questions) + 1),
                        marks=2 if rare else 13,
                        unit_id=units[t % 5 + 1].id,
                        topic_id=topics[t].id,
                        text=f"Synthetic question about {topics[t].label} in {year}.",
                    )
                )
        paper.questions = questions
        db.add(paper)
    db.flush()
    return subject
