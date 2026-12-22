"""Subjects and their syllabus units. Everyone signed in can read; admins can edit."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.auth import AdminUser, CurrentUser
from app.db import get_db
from app.models import Paper, PaperStatus, Subject, Unit

router = APIRouter(prefix="/subjects", tags=["subjects"])
DB = Annotated[Session, Depends(get_db)]


class UnitIn(BaseModel):
    number: int = Field(ge=1, le=10)
    name: str = Field(min_length=1, max_length=200)


class UnitOut(UnitIn):
    id: int


class SubjectIn(BaseModel):
    code: str = Field(min_length=3, max_length=20)
    name: str = Field(min_length=1, max_length=200)
    regulation: int = Field(ge=2000, le=2100)
    semester: int = Field(ge=1, le=10)
    units: list[UnitIn] = []

    @field_validator("code")
    @classmethod
    def upper_code(cls, v: str) -> str:
        return v.strip().upper()


class SubjectOut(BaseModel):
    id: int
    code: str
    name: str
    regulation: int
    semester: int
    units: list[UnitOut]
    papers_done: int = 0


def _unique_numbers(units: list[UnitIn]) -> None:
    numbers = [u.number for u in units]
    if len(numbers) != len(set(numbers)):
        raise HTTPException(422, "Unit numbers must be unique")


def _to_out(subject: Subject, papers_done: int = 0) -> SubjectOut:
    return SubjectOut(
        id=subject.id,
        code=subject.code,
        name=subject.name,
        regulation=subject.regulation,
        semester=subject.semester,
        units=[UnitOut(id=u.id, number=u.number, name=u.name) for u in subject.units],
        papers_done=papers_done,
    )


@router.get("", response_model=list[SubjectOut])
def list_subjects(db: DB, _user: CurrentUser) -> list[SubjectOut]:
    counts = dict(
        db.execute(
            select(Paper.subject_id, func.count())
            .where(Paper.status == PaperStatus.done)
            .group_by(Paper.subject_id)
        ).all()
    )
    subjects = db.scalars(
        select(Subject).options(selectinload(Subject.units)).order_by(Subject.code)
    ).all()
    return [_to_out(s, counts.get(s.id, 0)) for s in subjects]


@router.get("/{subject_id}", response_model=SubjectOut)
def get_subject(subject_id: int, db: DB, _user: CurrentUser) -> SubjectOut:
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Subject not found")
    done = db.scalar(
        select(func.count())
        .select_from(Paper)
        .where(Paper.subject_id == subject_id, Paper.status == PaperStatus.done)
    )
    return _to_out(subject, done or 0)


@router.post("", response_model=SubjectOut, status_code=status.HTTP_201_CREATED)
def create_subject(body: SubjectIn, db: DB, _admin: AdminUser) -> SubjectOut:
    _unique_numbers(body.units)
    subject = Subject(
        code=body.code, name=body.name, regulation=body.regulation, semester=body.semester
    )
    subject.units = [Unit(number=u.number, name=u.name) for u in body.units]
    db.add(subject)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This subject code already exists for that regulation"
        ) from exc
    db.refresh(subject)
    return _to_out(subject)


@router.put("/{subject_id}/units", response_model=SubjectOut)
def replace_units(subject_id: int, units: list[UnitIn], db: DB, _admin: AdminUser) -> SubjectOut:
    """Syllabus editor: keeps existing unit rows (so question links survive) and renames them."""
    _unique_numbers(units)
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Subject not found")
    existing = {u.number: u for u in subject.units}
    wanted = {u.number: u for u in units}
    for number, unit in existing.items():
        if number not in wanted:
            # delete-orphan removes the row; its questions keep their text, unit becomes NULL.
            subject.units.remove(unit)
    for number, unit_in in wanted.items():
        if number in existing:
            existing[number].name = unit_in.name
        else:
            subject.units.append(Unit(number=number, name=unit_in.name))
    db.commit()
    db.refresh(subject)
    return _to_out(subject)
