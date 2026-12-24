from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Semester
from ..schemas import SemesterCreate, SemesterListOut, SemesterOut, SemesterUpdate

router = APIRouter(prefix="/semesters", tags=["semesters"])


def _get_semester(db: Session, semester_id: str) -> Semester:
    semester = db.get(Semester, semester_id)
    if not semester:
        raise HTTPException(status_code=404, detail="Semester not found")
    return semester


def _clear_other_active(db: Session, active_id: str) -> None:
    rows = db.scalars(select(Semester).where(Semester.is_active.is_(True), Semester.id != active_id)).all()
    for row in rows:
        row.is_active = False


@router.get("", response_model=SemesterListOut)
def list_semesters(db: Session = Depends(get_db)) -> SemesterListOut:
    items = db.scalars(select(Semester).order_by(Semester.is_archived.asc(), Semester.created_at.desc())).all()
    return SemesterListOut(items=[SemesterOut.model_validate(item) for item in items])


@router.post("", response_model=SemesterOut, status_code=201)
def create_semester(payload: SemesterCreate, db: Session = Depends(get_db)) -> SemesterOut:
    existing = db.scalar(select(Semester).where(Semester.name == payload.name))
    if existing:
        raise HTTPException(status_code=409, detail="Semester with this name already exists")

    has_any = db.scalar(select(Semester.id).limit(1)) is not None
    make_active = payload.make_active or not has_any
    semester = Semester(name=payload.name.strip(), is_active=make_active, is_archived=False)
    db.add(semester)
    db.flush()
    if semester.is_active:
        _clear_other_active(db, semester.id)
    db.commit()
    db.refresh(semester)
    return SemesterOut.model_validate(semester)


@router.get("/active", response_model=SemesterOut)
def get_active_semester(db: Session = Depends(get_db)) -> SemesterOut:
    semester = db.scalar(
        select(Semester)
        .where(Semester.is_active.is_(True), Semester.is_archived.is_(False))
        .order_by(Semester.created_at.desc())
    )
    if not semester:
        # Fallback: latest non-archived semester.
        semester = db.scalar(
            select(Semester).where(Semester.is_archived.is_(False)).order_by(Semester.created_at.desc())
        )
    if not semester:
        raise HTTPException(status_code=404, detail="No active semester")
    return SemesterOut.model_validate(semester)


@router.get("/{semester_id}", response_model=SemesterOut)
def get_semester(semester_id: str, db: Session = Depends(get_db)) -> SemesterOut:
    return SemesterOut.model_validate(_get_semester(db, semester_id))


@router.patch("/{semester_id}", response_model=SemesterOut)
def update_semester(
    semester_id: str, payload: SemesterUpdate, db: Session = Depends(get_db)
) -> SemesterOut:
    semester = _get_semester(db, semester_id)

    if payload.name is not None:
        name = payload.name.strip()
        if not name:
            raise HTTPException(status_code=400, detail="Semester name cannot be empty")
        conflict = db.scalar(
            select(Semester).where(Semester.name == name, Semester.id != semester_id)
        )
        if conflict:
            raise HTTPException(status_code=409, detail="Semester with this name already exists")
        semester.name = name

    if payload.is_archived is not None:
        semester.is_archived = payload.is_archived
        if semester.is_archived:
            semester.is_active = False

    if payload.is_active is not None:
        semester.is_active = payload.is_active
        if semester.is_active:
            semester.is_archived = False
            _clear_other_active(db, semester.id)

    db.commit()
    db.refresh(semester)

    # Ensure there is always an active non-archived semester when possible.
    active = db.scalar(select(Semester).where(Semester.is_active.is_(True)))
    if not active:
        fallback = db.scalar(
            select(Semester).where(Semester.is_archived.is_(False)).order_by(Semester.created_at.desc())
        )
        if fallback:
            fallback.is_active = True
            db.commit()
            db.refresh(semester)

    return SemesterOut.model_validate(semester)


@router.post("/{semester_id}/activate", response_model=SemesterOut)
def activate_semester(semester_id: str, db: Session = Depends(get_db)) -> SemesterOut:
    semester = _get_semester(db, semester_id)
    if semester.is_archived:
        raise HTTPException(status_code=400, detail="Archived semester cannot be activated")
    semester.is_active = True
    _clear_other_active(db, semester.id)
    db.commit()
    db.refresh(semester)
    return SemesterOut.model_validate(semester)
