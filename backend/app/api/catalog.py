from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Semester, WishEntry
from ..schemas import CatalogOut, CatalogTeacherOut

router = APIRouter(prefix="/catalog", tags=["catalog"])


@router.get("", response_model=CatalogOut)
def get_catalog(
    semester_id: str = Query(..., description="Semester ID"),
    db: Session = Depends(get_db),
) -> CatalogOut:
    if db.get(Semester, semester_id) is None:
        raise HTTPException(status_code=404, detail="Semester not found")

    from app.wishes_catalog import EQUIPMENT, LESSON_TYPES, ROOM_TYPES, load_catalog

    catalog = load_catalog()
    by_teacher: dict[str, set[str]] = {}
    for item in catalog.get("teachers") or []:
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        disciplines = by_teacher.setdefault(name, set())
        for assignment in item.get("assignments") or []:
            discipline = str(assignment.get("discipline") or "").strip()
            if discipline:
                disciplines.add(discipline)

    rows = db.scalars(select(WishEntry).where(WishEntry.semester_id == semester_id)).all()
    wish_disciplines: dict[str, set[str]] = {}
    for row in rows:
        if not row.teacher:
            continue
        by_teacher.setdefault(row.teacher, set())
        if row.discipline:
            wish_disciplines.setdefault(row.teacher, set()).add(row.discipline)

    teachers = [
        CatalogTeacherOut(
            teacher=name,
            # Imported questionnaires keep the parser identity (often a course code).
            # Prefer those values so the page can open the matching questionnaire.
            disciplines=sorted(wish_disciplines.get(name) or disciplines, key=str.casefold),
        )
        for name, disciplines in sorted(by_teacher.items(), key=lambda item: item[0].casefold())
    ]
    equipment = catalog.get("equipment") or EQUIPMENT
    return CatalogOut(
        semester_id=semester_id,
        teachers=teachers,
        lesson_types=list(catalog.get("lesson_types") or LESSON_TYPES),
        room_types=list(catalog.get("room_types") or ROOM_TYPES),
        equipment_options=[
            str(item.get("label") or item.get("code") or "")
            for item in equipment
            if isinstance(item, dict)
        ],
    )
