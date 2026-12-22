"""Rebuild a subject's topics from its approved questions.

- Only questions from approved papers (status "done") are used: humans checked the OCR.
- Embeddings are computed once and stored in questions.embedding (pgvector).
- Topics an admin created, renamed, merged or split (is_manual) are kept with their questions;
  everything else is re-clustered from scratch.
"""

from dataclasses import dataclass

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ml.clustering import DEFAULT_THRESHOLD, cluster, make_label, medoid_index
from app.ml.embeddings import Embedder, embed_texts
from app.models import Paper, PaperStatus, Question, Topic


@dataclass
class ReclusterResult:
    questions: int
    embedded: int
    topics_created: int
    manual_topics_kept: int


def approved_questions(db: Session, subject_id: int) -> list[Question]:
    return list(
        db.scalars(
            select(Question)
            .join(Paper, Paper.id == Question.paper_id)
            .where(Question.subject_id == subject_id, Paper.status == PaperStatus.done)
            .order_by(Question.id)
        )
    )


def ensure_embeddings(db: Session, questions: list[Question], embed: Embedder) -> int:
    missing = [q for q in questions if q.embedding is None]
    if missing:
        vectors = embed([q.text for q in missing])
        for q, v in zip(missing, vectors, strict=True):
            q.embedding = v
        db.flush()
    return len(missing)


def recluster_subject(
    db: Session,
    subject_id: int,
    threshold: float = DEFAULT_THRESHOLD,
    embed: Embedder = embed_texts,
) -> ReclusterResult:
    questions = approved_questions(db, subject_id)
    embedded = ensure_embeddings(db, questions, embed)

    manual_ids = set(
        db.scalars(select(Topic.id).where(Topic.subject_id == subject_id, Topic.is_manual))
    )
    free = [q for q in questions if q.topic_id not in manual_ids]

    # Drop old automatic topics (questions are re-assigned below).
    for q in free:
        q.topic_id = None
    db.flush()
    for topic in db.scalars(
        select(Topic).where(Topic.subject_id == subject_id, Topic.is_manual.is_(False))
    ):
        db.delete(topic)
    db.flush()

    created = 0
    if free:
        vectors = np.vstack([np.asarray(q.embedding, dtype=np.float32) for q in free])
        labels = cluster(vectors, threshold)
        for cluster_id in range(labels.max() + 1):
            members = [q for q, c in zip(free, labels, strict=True) if c == cluster_id]
            member_vectors = vectors[labels == cluster_id]
            label_question = members[medoid_index(member_vectors)]
            topic = Topic(subject_id=subject_id, label=make_label(label_question.text))
            db.add(topic)
            db.flush()
            for q in members:
                q.topic_id = topic.id
            created += 1
    db.commit()
    return ReclusterResult(
        questions=len(questions),
        embedded=embedded,
        topics_created=created,
        manual_topics_kept=len(manual_ids),
    )
