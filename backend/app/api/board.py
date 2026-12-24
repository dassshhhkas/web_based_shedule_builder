from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Run
from ..schemas import (
    BoardFiltersOut,
    BoardGridOut,
    ConflictCheckRequest,
    ConflictCheckResponse,
    PlacementRequest,
    PlacementResponse,
)

router = APIRouter(prefix="/board", tags=["board"])


def _get_run(db: Session, run_id: str) -> Run:
    run = db.get(Run, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


def _load_result(run: Run) -> dict[str, Any]:
    path_text = run.result_json_path
    if not path_text and run.run_dir:
        candidate = Path(run.run_dir) / "result.json"
        if candidate.is_file():
            path_text = str(candidate)
    if not path_text:
        raise HTTPException(status_code=404, detail="Run result not found")
    path = Path(path_text)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Run result not found")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=422, detail=f"Unable to read run result: {exc}") from exc


def _load_source_data(run: Run) -> dict[str, Any]:
    from app.schedule_board import load_source_data

    path_text = run.data_json_path
    if not path_text and run.run_dir:
        candidate = Path(run.run_dir) / "data.json"
        if candidate.is_file():
            path_text = str(candidate)
    return load_source_data(path_text) if path_text else {}


def _reserved_lessons(
    result: dict[str, Any],
    time_slots: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    from app.schedule_board import DAYS, apply_slot_fields

    slots_by_id: dict[int, dict[str, Any]] = {}
    for slot in time_slots or []:
        try:
            slots_by_id[int(slot.get("id"))] = slot
        except (TypeError, ValueError):
            continue

    lessons: list[dict[str, Any]] = []
    for index, event in enumerate(result.get("reserved_events") or []):
        slot_ids: list[int] = []
        for raw_id in event.get("timeslots_ids") or []:
            try:
                slot_ids.append(int(raw_id))
            except (TypeError, ValueError):
                continue
        if not slot_ids:
            continue
        first_slot_id = slot_ids[0]
        slot = slots_by_id.get(first_slot_id)
        if slot is not None:
            day = str(slot.get("day") or "")
            try:
                slot_index = int(slot.get("slot_index") or 0)
            except (TypeError, ValueError):
                slot_index = 0
        else:
            day_index = (first_slot_id - 1) // 6
            slot_index = ((first_slot_id - 1) % 6) + 1
            day = DAYS[day_index] if 0 <= day_index < len(DAYS) else ""
        if not day or slot_index <= 0:
            continue

        duration = max(1, int(event.get("duration_slots") or 1))
        course_id = event.get("course_id")
        lesson = dict(event)
        lesson.update(
            {
                "instance_id": f"reserved:{course_id}:{first_slot_id}:{index}",
                "course_name": event.get("course_name")
                or event.get("discipline")
                or course_id
                or "Занятие",
                "teacher_id": (event.get("teacher_ids") or [None])[0],
                "teacher_ids": list(event.get("teacher_ids") or []),
                "group_ids": list(event.get("group_ids") or []),
                "weeks": list(event.get("weeks") or []),
                "week_pattern": {"type": "all"},
                "duration_slots": duration,
                "room_id": event.get("room_id") or "Спортзал",
                "venue_type": event.get("venue_type") or "sport",
                "needs_physical_room": False,
                "requirements": list(event.get("requirements") or []),
                "is_preassigned": True,
            }
        )
        lesson = apply_slot_fields(
            lesson,
            day=day,
            slot_index=slot_index,
            time_slots=time_slots,
        )
        lesson["timeslots_ids"] = slot_ids
        lessons.append(lesson)
    return lessons


def _with_unplaced_id(item: dict[str, Any]) -> dict[str, Any]:
    payload = dict(item)
    entity_ids = [str(eid) for eid in (payload.get("entity_ids") or []) if eid]
    instance_id = str(payload.get("instance_id") or (entity_ids[0] if entity_ids else "") or "")
    if instance_id:
        payload["instance_id"] = instance_id
        if instance_id not in entity_ids:
            payload["entity_ids"] = [instance_id, *entity_ids]
    return payload


def _board_data(run: Run) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    from app.schedule_board import resolve_time_slots

    result = _load_result(run)
    source_data = _load_source_data(run)
    schedule = list(result.get("schedule") or [])
    time_slots = resolve_time_slots(source_data, schedule)
    lessons = schedule + _reserved_lessons(result, time_slots)
    unplaced = [
        _with_unplaced_id(item)
        for item in (
            result.get("unplaced")
            or (result.get("warning_groups") or {}).get("unplaced")
            or []
        )
    ]
    meta = dict(result.get("meta") or {})
    meta.setdefault("status", result.get("status"))
    meta.setdefault("lessons_count", len(lessons))
    meta.setdefault("unplaced_instances", len(unplaced))
    return result, lessons, unplaced, meta


@router.get("/{run_id}", response_model=BoardGridOut)
def get_board(
    run_id: str,
    group_id: str | None = Query(None),
    teacher_id: str | None = Query(None),
    room_id: str | None = Query(None),
    day: str | None = Query(None),
    db: Session = Depends(get_db),
) -> BoardGridOut:
    from app.schedule_board import conflict_map, filter_options, filter_schedule

    run = _get_run(db, run_id)
    _, lessons, unplaced, meta = _board_data(run)
    if group_id:
        unplaced = [
            item
            for item in unplaced
            if group_id in {str(group) for group in (item.get("group_ids") or [])}
        ]
    filtered_lessons = filter_schedule(
        lessons,
        group_id=group_id,
        teacher_id=teacher_id,
        room_id=room_id,
        day=day,
    )
    conflicts = [
        {"instance_id": instance_id, "reasons": reasons}
        for instance_id, reasons in conflict_map(
            lessons,
            only=filtered_lessons,
        ).items()
    ]
    return BoardGridOut(
        run_id=run.id,
        semester_id=run.semester_id,
        filters=BoardFiltersOut(**filter_options(lessons)),
        lessons=filtered_lessons,
        unplaced=unplaced,
        conflicts=conflicts,
        meta=meta,
    )


@router.get("/{run_id}/unplaced")
def get_unplaced(run_id: str, db: Session = Depends(get_db)) -> dict:
    run = _get_run(db, run_id)
    result, _, unplaced, _ = _board_data(run)
    return {
        "run_id": run.id,
        "semester_id": run.semester_id,
        "status": result.get("status"),
        "unplaced": unplaced,
        "total": len(unplaced),
    }


@router.post("/{run_id}/check", response_model=ConflictCheckResponse)
def check_placement(run_id: str, payload: ConflictCheckRequest) -> ConflictCheckResponse:
    # Owned by Backend 4 (week 2).
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 4): check placement.")


@router.post("/{run_id}/place", response_model=PlacementResponse)
def place_lesson(run_id: str, payload: PlacementRequest) -> PlacementResponse:
    # Owned by Backend 4 (week 2).
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 4): place lesson.")


@router.post("/{run_id}/move", response_model=PlacementResponse)
def move_lesson(run_id: str, payload: PlacementRequest) -> PlacementResponse:
    # Owned by Backend 4 (week 2).
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 4): move lesson.")


@router.post("/{run_id}/export")
def export_board(run_id: str) -> dict:
    # Owned by Backend 4 (week 3).
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 4): export board.")
