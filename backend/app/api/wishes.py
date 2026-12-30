from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Semester, WishEntry, utc_now
from ..schemas import WishEntryCreate, WishEntryOut, WishEntryUpdate, WishListOut
from ..wishes_import import entry_key, import_wish_entries

router = APIRouter(prefix="/wishes", tags=["wishes"])

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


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


def _raw_from_entry(entry: WishEntry) -> dict:
    return {
        "teacher": entry.teacher,
        "discipline": entry.discipline,
        "lesson_type": entry.lesson_type,
        "groups": _json_load(entry.groups_json, []),
        "fixed_room": entry.fixed_room,
        "room_campus": entry.room_campus,
        "room_type": entry.room_type,
        "capacity": entry.capacity,
        "equipment": _json_load(entry.equipment_json, []),
        "grid": _json_load(entry.grid_json, {}),
        "branch": entry.branch,
        "cannot_reason": entry.cannot_reason or "",
        "notes": entry.notes or "",
    }


def _normalize_payload(payload: WishEntryCreate | WishEntryUpdate) -> dict:
    from app.wishes_catalog import normalize_lesson_type
    from app.wishes_store import normalize_entry

    raw = payload.model_dump()
    raw["teacher"] = str(raw.get("teacher") or "").strip()
    raw["discipline"] = str(raw.get("discipline") or "").strip()
    raw["lesson_type"] = normalize_lesson_type(raw.get("lesson_type")) or ""

    missing = [
        field
        for field in ("teacher", "discipline", "lesson_type")
        if not raw.get(field)
    ]
    if missing:
        raise HTTPException(
            status_code=422,
            detail=f"Required fields are empty: {', '.join(missing)}",
        )

    capacity = raw.get("capacity")
    if capacity is not None and int(capacity) < 0:
        raise HTTPException(status_code=422, detail="capacity must be non-negative")

    groups: list[str] = []
    seen_groups: set[str] = set()
    for item in raw.get("groups") or []:
        group = str(item).strip()
        if group and group.casefold() not in seen_groups:
            seen_groups.add(group.casefold())
            groups.append(group)
    raw["groups"] = groups

    equipment: list[str] = []
    seen_equipment: set[str] = set()
    for item in raw.get("equipment") or []:
        value = str(item).strip()
        if value and value.casefold() not in seen_equipment:
            seen_equipment.add(value.casefold())
            equipment.append(value)
    raw["equipment"] = equipment

    fixed_room = raw.get("fixed_room")
    if isinstance(fixed_room, str):
        fixed_room = fixed_room.strip()
    raw["fixed_room"] = fixed_room or None

    return normalize_entry(raw)


def _apply_entry(entry: WishEntry, clean: dict) -> None:
    entry.teacher = clean["teacher"]
    entry.discipline = clean["discipline"]
    entry.lesson_type = clean["lesson_type"]
    entry.groups_json = json.dumps(clean["groups"], ensure_ascii=False)
    entry.fixed_room = clean.get("fixed_room")
    entry.room_campus = clean.get("room_campus")
    entry.room_type = clean.get("room_type")
    entry.capacity = clean.get("capacity")
    entry.equipment_json = json.dumps(clean["equipment"], ensure_ascii=False)
    entry.grid_json = json.dumps(clean["grid"], ensure_ascii=False)
    entry.branch = clean.get("branch") or "Тургенева"
    entry.cannot_reason = clean.get("cannot_reason") or ""
    entry.notes = clean.get("notes") or ""
    entry.source = "website"


def _ensure_unique(
    db: Session,
    semester_id: str,
    clean: dict,
    *,
    exclude_id: str | None = None,
) -> None:
    key = entry_key(clean["teacher"], clean["discipline"], clean["lesson_type"])
    rows = db.scalars(select(WishEntry).where(WishEntry.semester_id == semester_id)).all()
    for row in rows:
        if exclude_id and row.id == exclude_id:
            continue
        if entry_key(row.teacher, row.discipline, row.lesson_type) == key:
            raise HTTPException(
                status_code=409,
                detail="Wish entry for this teacher, discipline and lesson type already exists",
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


@router.get(
    "/export.xlsx", response_class=Response,
    responses={200: {"content": {XLSX_MEDIA_TYPE: {"schema": {"type": "string", "format": "binary"}}}}},
)
def export_wishes_excel(
    semester_id: str = Query(..., description="Semester ID"),
    db: Session = Depends(get_db),
) -> Response:
    if db.get(Semester, semester_id) is None:
        raise HTTPException(status_code=404, detail="Semester not found")

    return Response(
        content=semester_wishes_xlsx(db, semester_id),
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": 'attachment; filename="teacher-wishes.xlsx"'},
    )


def semester_wishes_xlsx(db: Session, semester_id: str, *, require_entries: bool = False) -> bytes:
    from app.wishes_export import export_wishes_xlsx
    from app.wishes_store import normalize_entry

    rows = db.scalars(
        select(WishEntry)
        .where(WishEntry.semester_id == semester_id)
        .order_by(WishEntry.teacher, WishEntry.discipline, WishEntry.lesson_type)
    ).all()
    entries = [normalize_entry(_raw_from_entry(row)) for row in rows]
    if require_entries and not entries:
        raise HTTPException(422, "В выбранном семестре нет анкет. Заполните анкету или загрузите Excel.")
    return export_wishes_xlsx(entries)


@router.get("/{wish_id}", response_model=WishEntryOut)
def get_wish(wish_id: str, db: Session = Depends(get_db)) -> WishEntryOut:
    entry = db.get(WishEntry, wish_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Wish entry not found")
    return _to_out(entry)


@router.post("", response_model=WishEntryOut, status_code=201)
def create_wish(payload: WishEntryCreate, db: Session = Depends(get_db)) -> WishEntryOut:
    if db.get(Semester, payload.semester_id) is None:
        raise HTTPException(status_code=404, detail="Semester not found")

    clean = _normalize_payload(payload)
    _ensure_unique(db, payload.semester_id, clean)

    entry = WishEntry(semester_id=payload.semester_id)
    _apply_entry(entry, clean)
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return _to_out(entry)


@router.put("/{wish_id}", response_model=WishEntryOut)
def update_wish(
    wish_id: str,
    payload: WishEntryUpdate,
    db: Session = Depends(get_db),
) -> WishEntryOut:
    entry = db.get(WishEntry, wish_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Wish entry not found")

    if payload.semester_id and payload.semester_id != entry.semester_id:
        if db.get(Semester, payload.semester_id) is None:
            raise HTTPException(status_code=404, detail="Semester not found")
        raise HTTPException(status_code=400, detail="Cannot change semester of a wish entry")

    clean = _normalize_payload(payload)
    _ensure_unique(db, entry.semester_id, clean, exclude_id=entry.id)
    _apply_entry(entry, clean)
    entry.updated_at = utc_now()
    db.commit()
    db.refresh(entry)
    return _to_out(entry)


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
