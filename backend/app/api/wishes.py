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


def _entry_key(teacher: str, discipline: str, lesson_type: str) -> tuple[str, str, str]:
    return (
        (teacher or "").strip().casefold(),
        (discipline or "").strip().casefold(),
        (lesson_type or "").strip().casefold(),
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

    existing = db.scalars(select(WishEntry).where(WishEntry.semester_id == semester_id)).all()
    by_key = {
        _entry_key(row.teacher, row.discipline, row.lesson_type): row for row in existing
    }
    imported_keys: set[tuple[str, str, str]] = set()
    for item in entries:
        key = _entry_key(item["teacher"], item["discipline"], item["lesson_type"])
        row = by_key.get(key)
        if row is None:
            row = WishEntry(
                semester_id=semester_id,
                teacher=item["teacher"],
                discipline=item["discipline"],
                lesson_type=item["lesson_type"],
            )
            db.add(row)
            by_key[key] = row
        row.groups_json = json.dumps(item.get("groups") or [], ensure_ascii=False)
        row.fixed_room = item.get("fixed_room")
        row.room_campus = item.get("room_campus")
        row.room_type = item.get("room_type")
        capacity = item.get("capacity")
        try:
            row.capacity = int(capacity) if capacity not in (None, "") else None
        except (TypeError, ValueError):
            row.capacity = None
        row.equipment_json = json.dumps(item.get("equipment") or [], ensure_ascii=False)
        row.grid_json = json.dumps(item.get("grid") or {}, ensure_ascii=False)
        row.branch = item.get("branch") or row.branch or "Сокол"
        row.cannot_reason = item.get("cannot_reason") or ""
        row.notes = item.get("notes") or ""
        row.source = "import"
        imported_keys.add(key)
    db.commit()

    rows = db.scalars(select(WishEntry).where(WishEntry.semester_id == semester_id)).all()
    out = [
        _to_out(row)
        for row in rows
        if _entry_key(row.teacher, row.discipline, row.lesson_type) in imported_keys
    ]
    out.sort(key=lambda entry: (entry.teacher.casefold(), entry.discipline.casefold(), entry.lesson_type))
    return WishListOut(items=out, total=len(out))


@router.get("/export.xlsx")
def export_wishes_excel(semester_id: str = Query(..., description="Semester ID")) -> None:
    # Owned by Backend 2 (week 2).
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 2): export wishes.")
