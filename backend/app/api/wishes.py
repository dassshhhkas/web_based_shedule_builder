from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Semester, WishEntry
from ..schemas import WishEntryCreate, WishEntryOut, WishEntryUpdate, WishListOut
from ..wishes_import import import_wish_entries

router = APIRouter(prefix="/wishes", tags=["wishes"])


def _json_load(value: str | None, default):
    if not value:
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def _to_out(entry: WishEntry) -> WishEntryOut:
    return WishEntryOut(
        id=entry.id,
        semester_id=entry.semester_id,
        teacher=entry.teacher,
        discipline=entry.discipline,
        lesson_type=entry.lesson_type,
        groups=_json_load(entry.groups_json, []),
        fixed_room=entry.fixed_room,
        room_campus=entry.room_campus,
        room_type=entry.room_type,
        capacity=entry.capacity,
        equipment=_json_load(entry.equipment_json, []),
        grid=_json_load(entry.grid_json, {}),
        branch=entry.branch,
        cannot_reason=entry.cannot_reason or "",
        notes=entry.notes or "",
        source=entry.source,
        created_at=entry.created_at,
        updated_at=entry.updated_at,
    )


@router.get("", response_model=WishListOut)
def list_wishes(
    semester_id: str = Query(..., description="Semester ID"),
    teacher: str | None = Query(None, description="Filter by teacher name"),
    discipline: str | None = Query(None, description="Filter by discipline"),
    db: Session = Depends(get_db),
) -> WishListOut:
    if db.get(Semester, semester_id) is None:
        raise HTTPException(status_code=404, detail="Semester not found")
    query = select(WishEntry).where(WishEntry.semester_id == semester_id)
    if teacher is not None:
        query = query.where(WishEntry.teacher == teacher)
    if discipline is not None:
        query = query.where(WishEntry.discipline == discipline)
    rows = db.scalars(
        query.order_by(WishEntry.teacher, WishEntry.discipline, WishEntry.lesson_type)
    ).all()
    return WishListOut(items=[_to_out(row) for row in rows], total=len(rows))


@router.get("/{wish_id}", response_model=WishEntryOut)
def get_wish(wish_id: str, db: Session = Depends(get_db)) -> WishEntryOut:
    entry = db.get(WishEntry, wish_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Wish entry not found")
    return _to_out(entry)


@router.post("", response_model=WishEntryOut, status_code=201)
def create_wish(payload: WishEntryCreate) -> WishEntryOut:
    # Owned by Backend 2 (week 2).
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 2): create wish.")


@router.put("/{wish_id}", response_model=WishEntryOut)
def update_wish(wish_id: str, payload: WishEntryUpdate) -> WishEntryOut:
    # Owned by Backend 2 (week 2).
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 2): update wish.")


@router.post("/import", response_model=WishListOut)
async def import_wishes_excel(
    semester_id: str = Query(..., description="Semester ID"),
    file: UploadFile = File(..., description="Spring wishes Excel file"),
    db: Session = Depends(get_db),
) -> WishListOut:
    if db.get(Semester, semester_id) is None:
        raise HTTPException(status_code=404, detail="Semester not found")

    payload = await file.read()
    if not payload:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    from app.wishes_store import _load_spring_entries

    fd, temp_name = tempfile.mkstemp(suffix=".xlsx")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
        try:
            entries = _load_spring_entries(Path(temp_name))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid wishes Excel: {exc}") from exc
    finally:
        try:
            os.unlink(temp_name)
        except OSError:
            pass

    imported = import_wish_entries(db, semester_id, entries)
    return WishListOut(items=[_to_out(row) for row in imported], total=len(imported))


@router.get("/export.xlsx")
def export_wishes_excel(semester_id: str = Query(..., description="Semester ID")) -> None:
    # Owned by Backend 2 (week 2).
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 2): export wishes.")
