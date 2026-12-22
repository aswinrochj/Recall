"""Create the two sample subjects used in the designs, if they don't exist yet.

Run: python -m app.seed
Unit titles follow the Anna University R2021 syllabus as best known. An admin should check them
against the official syllabus and fix them in Admin -> Syllabus units.
"""

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Subject, Unit

SUBJECTS = [
    {
        "code": "EC3401",
        "name": "Networks and Security",
        "regulation": 2021,
        "semester": 4,
        "units": [
            "Network Models and Data Link Layer",
            "Network Layer",
            "Transport and Application Layers",
            "Network Security",
            "Hardware Security",
        ],
    },
    {
        "code": "CS3491",
        "name": "Artificial Intelligence and Machine Learning",
        "regulation": 2021,
        "semester": 4,
        "units": [
            "Problem Solving",
            "Probabilistic Reasoning",
            "Supervised Learning",
            "Ensemble Techniques and Unsupervised Learning",
            "Neural Networks",
        ],
    },
]


def seed() -> list[str]:
    created = []
    with SessionLocal() as db:
        for item in SUBJECTS:
            exists = db.scalar(
                select(Subject).where(
                    Subject.code == item["code"], Subject.regulation == item["regulation"]
                )
            )
            if exists:
                continue
            subject = Subject(
                code=item["code"],
                name=item["name"],
                regulation=item["regulation"],
                semester=item["semester"],
            )
            subject.units = [Unit(number=i, name=n) for i, n in enumerate(item["units"], 1)]
            db.add(subject)
            created.append(item["code"])
        db.commit()
    return created


if __name__ == "__main__":
    made = seed()
    print(f"Created: {', '.join(made)}" if made else "Subjects already exist, nothing to do.")
