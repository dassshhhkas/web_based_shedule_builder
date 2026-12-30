from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import storage
from ..db import get_db
from ..models import Semester
from ..schemas import SemesterCreate, SemesterListOut, SemesterOut, SemesterUpdate
from ..schemas_files import StoredFileListOut, StoredFileOut

# Ensure StoredFile metadata table is registered on Base.metadata when the
# semesters router is imported (no changes to main.py/models.py required).
from .. import models_files  # noqa: F401

router = APIRouter(prefix="/semesters", tags=["semesters"])


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, (storage.SemesterNotFoundError, storage.RunNotFoundError)):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, storage.SemesterConflictError):
        return HTTPException(status_code=409, detail=str(exc))
    return HTTPException(status_code=400, detail=str(exc))


def _get_semester(db: Session, semester_id: str) -> Semester:
    try:
        return storage.get_semester(db, semester_id)
    except storage.SemesterStorageError as exc:
        raise _http_error(exc) from exc


@router.get("", response_model=SemesterListOut)
def list_semesters(
    include_archived: bool = Query(
        True, description="Include archived semesters in the list"
    ),
    db: Session = Depends(get_db),
) -> SemesterListOut:
    stmt = select(Semester).order_by(
        Semester.is_archived.asc(), Semester.created_at.desc(), Semester.id.desc()
    )
    if not include_archived:
        stmt = stmt.where(Semester.is_archived.is_(False))
    items = db.scalars(stmt).all()
    return SemesterListOut(items=[SemesterOut.model_validate(item) for item in items])


@router.post("", response_model=SemesterOut, status_code=201)
def create_semester(payload: SemesterCreate, db: Session = Depends(get_db)) -> SemesterOut:
    try:
        semester = storage.create_semester(
            db, name=payload.name, make_active=payload.make_active
        )
    except storage.SemesterStorageError as exc:
        raise _http_error(exc) from exc
    return SemesterOut.model_validate(semester)


@router.get("/active", response_model=SemesterOut)
def get_active_semester(db: Session = Depends(get_db)) -> SemesterOut:
    semester = storage.get_or_ensure_active_semester(db)
    if semester is None:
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

    if payload.is_archived is True and payload.is_active is True:
        raise HTTPException(
            status_code=400, detail="Archived semester cannot be active"
        )
    if (
        semester.is_archived
        and payload.is_active is True
        and payload.is_archived is not False
    ):
        raise HTTPException(
            status_code=400, detail="Archived semester cannot be activated"
        )

    if payload.name is not None:
        clean_name = payload.name.strip()
        if not clean_name:
            raise HTTPException(status_code=400, detail="Semester name cannot be empty")
        conflict = db.scalar(
            select(Semester).where(Semester.name == clean_name, Semester.id != semester_id)
        )
        if conflict:
            raise HTTPException(
                status_code=409, detail="Semester with this name already exists"
            )
        semester.name = clean_name

    try:
        if payload.is_archived is True:
            semester, _ = storage.archive_semester(
                db, semester_id, promote_fallback=True, commit=False
            )
        elif payload.is_archived is False:
            semester.is_archived = False
            db.flush()

        if payload.is_archived is not True:
            if payload.is_active is True:
                semester = storage.set_active_semester(
                    db, semester_id, commit=False
                )
            elif payload.is_active is False and semester.is_active:
                semester.is_active = False
                db.flush()
                storage.get_or_ensure_active_semester(db, commit=False)

        db.commit()
        db.refresh(semester)
    except storage.SemesterStorageError as exc:
        db.rollback()
        raise _http_error(exc) from exc

    return SemesterOut.model_validate(semester)


@router.post("/{semester_id}/activate", response_model=SemesterOut)
def activate_semester(semester_id: str, db: Session = Depends(get_db)) -> SemesterOut:
    try:
        semester = storage.set_active_semester(db, semester_id)
    except storage.SemesterStorageError as exc:
        db.rollback()
        raise _http_error(exc) from exc
    return SemesterOut.model_validate(semester)


@router.post("/{semester_id}/archive", response_model=SemesterOut)
def archive_semester(semester_id: str, db: Session = Depends(get_db)) -> SemesterOut:
    """Archive semester non-destructively.

    Never deletes wishes, runs, file metadata or files on disk. If the semester
    was active, the newest remaining non-archived semester becomes active.
    """
    try:
        semester, _ = storage.archive_semester(db, semester_id)
    except storage.SemesterStorageError as exc:
        db.rollback()
        raise _http_error(exc) from exc
    return SemesterOut.model_validate(semester)


@router.get("/{semester_id}/files", response_model=StoredFileListOut)
def list_semester_files(
    semester_id: str,
    run_id: str | None = Query(None, description="Filter by run ID"),
    kind: str | None = Query(
        None,
        description="Filter by kind (courses, rooms, wishes, pe, result_json, schedule_xlsx, ...)",
    ),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> StoredFileListOut:
    """Return stored file metadata for this semester (never touches files on disk).

    Works for archived semesters too (metadata reading is non-destructive).
    """
    _get_semester(db, semester_id)
    items, total = storage.list_files(
        db,
        semester_id,
        run_id=run_id,
        kind=kind,
        limit=limit,
        offset=offset,
    )
    return StoredFileListOut(
        items=[StoredFileOut.model_validate(item) for item in items],
        total=total,
    )
