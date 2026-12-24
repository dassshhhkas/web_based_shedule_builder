"""Импорт весенних анкет в SQLite с сохранением формата парсера."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Semester, WishEntry


def entry_key(teacher: str, discipline: str, lesson_type: str) -> tuple[str, str, str]:
    return (
        (teacher or "").strip().casefold(),
        (discipline or "").strip().casefold(),
        (lesson_type or "").strip().casefold(),
    )


def _capacity(value: Any) -> int | None:
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def import_wish_entries(
    db: Session,
    semester_id: str,
    entries: list[dict[str, Any]],
) -> list[WishEntry]:
    existing = db.scalars(select(WishEntry).where(WishEntry.semester_id == semester_id)).all()
    by_key = {entry_key(row.teacher, row.discipline, row.lesson_type): row for row in existing}
    imported: list[WishEntry] = []
    for item in entries:
        teacher = str(item.get("teacher") or "").strip()
        discipline = str(item.get("discipline") or "").strip()
        lesson_type = str(item.get("lesson_type") or "").strip()
        if not teacher or not discipline or not lesson_type:
            continue
        key = entry_key(teacher, discipline, lesson_type)
        row = by_key.get(key)
        if row is None:
            row = WishEntry(
                semester_id=semester_id,
                teacher=teacher,
                discipline=discipline,
                lesson_type=lesson_type,
            )
            db.add(row)
            by_key[key] = row
        row.groups_json = json.dumps(item.get("groups") or [], ensure_ascii=False)
        row.fixed_room = item.get("fixed_room")
        row.room_campus = item.get("room_campus")
        row.room_type = item.get("room_type")
        row.capacity = _capacity(item.get("capacity"))
        row.equipment_json = json.dumps(item.get("equipment") or [], ensure_ascii=False)
        row.grid_json = json.dumps(item.get("grid") or {}, ensure_ascii=False)
        row.branch = item.get("branch") or row.branch or "Сокол"
        row.cannot_reason = item.get("cannot_reason") or ""
        row.notes = item.get("notes") or ""
        row.source = "import"
        imported.append(row)
    db.commit()
    for row in imported:
        db.refresh(row)
    imported.sort(key=lambda entry: (entry.teacher.casefold(), entry.discipline.casefold(), entry.lesson_type))
    return imported


def load_spring_entries(path: Path | None = None) -> list[dict[str, Any]]:
    from app.wishes_store import SPRING_XLSX_PATH, _load_spring_entries

    return _load_spring_entries(path or SPRING_XLSX_PATH)


def bootstrap_spring_wishes(db: Session) -> int:
    """Fill an empty active semester with the seed spring workbook."""
    from app.wishes_store import SPRING_XLSX_PATH

    if not SPRING_XLSX_PATH.exists():
        return 0
    semester = db.scalar(select(Semester).where(Semester.is_active.is_(True), Semester.is_archived.is_(False)))
    if semester is None:
        semester = db.scalar(select(Semester).order_by(Semester.created_at.asc()))
    if semester is None:
        return 0
    existing = db.scalar(
        select(func.count()).select_from(WishEntry).where(WishEntry.semester_id == semester.id)
    ) or 0
    if existing:
        return 0
    entries = load_spring_entries(SPRING_XLSX_PATH)
    imported = import_wish_entries(db, semester.id, entries)
    return len(imported)
