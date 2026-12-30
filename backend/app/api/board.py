from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from .. import storage
from ..db import get_db
from ..models import Run
from ..models_files import StoredFile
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


def _load_board_state(run: Run) -> dict[str, Any]:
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
    return {
        "result": result,
        "source_data": source_data,
        "schedule": schedule,
        "time_slots": time_slots,
        "lessons": lessons,
        "unplaced": unplaced,
        "meta": meta,
    }


def _board_data(run: Run) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    state = _load_board_state(run)
    return state["result"], state["lessons"], state["unplaced"], state["meta"]


def _find_scheduled(state: dict[str, Any], instance_id: str) -> dict[str, Any] | None:
    for lesson in state["schedule"]:
        if str(lesson.get("instance_id") or "") == instance_id:
            return lesson
    return None


def _find_reserved(state: dict[str, Any], instance_id: str) -> dict[str, Any] | None:
    scheduled_ids = {str(row.get("instance_id") or "") for row in state["schedule"]}
    for lesson in state["lessons"]:
        if str(lesson.get("instance_id") or "") == instance_id and instance_id not in scheduled_ids:
            return lesson
    return None


def _find_unplaced(state: dict[str, Any], instance_id: str) -> dict[str, Any] | None:
    for item in state["unplaced"]:
        if str(item.get("instance_id") or "") == instance_id:
            return item
    return None


def _normalize_room_id(room_id: str | None) -> str | None:
    if room_id is None:
        return None
    value = str(room_id).strip()
    return value or None


def _resolve_day(raw_day: str, state: dict[str, Any]) -> str | None:
    """Match a request day case-insensitively and keep the day spelling used by the run."""
    from app.schedule_board import DAYS

    wanted = str(raw_day or "").strip().casefold()
    if not wanted:
        return None
    known_days: list[str] = []
    for slot in state["time_slots"]:
        known_days.append(str(slot.get("day") or "").strip())
    for lesson in state["lessons"]:
        known_days.append(str(lesson.get("day") or "").strip())
    known_days.extend(DAYS)
    for day in known_days:
        if day and day.casefold() == wanted:
            return day
    return None


def _allowed_slot_indexes(state: dict[str, Any]) -> dict[str, set[int]]:
    """Slots available for placement, keyed by case-folded day name."""
    from app.schedule_board import DEFAULT_SLOT_INDEXES, DAYS

    explicit_slots = list((state["source_data"] or {}).get("time_slots") or [])
    allowed: dict[str, set[int]] = {}
    if explicit_slots:
        for slot in state["time_slots"]:
            day = str(slot.get("day") or "").strip()
            try:
                slot_index = int(slot.get("slot_index") or 0)
            except (TypeError, ValueError):
                continue
            if day and slot_index > 0:
                allowed.setdefault(day.casefold(), set()).add(slot_index)
        return allowed

    # Without source time_slots the board infers only occupied pairs from the result.
    # That is enough for rendering, but manual placement must also allow empty pairs.
    max_slot_index = max(DEFAULT_SLOT_INDEXES)
    observed_days = set(DAYS)
    for slot in state["time_slots"]:
        observed_days.add(str(slot.get("day") or "").strip())
        try:
            max_slot_index = max(max_slot_index, int(slot.get("slot_index") or 0))
        except (TypeError, ValueError):
            continue
    for lesson in state["lessons"]:
        observed_days.add(str(lesson.get("day") or "").strip())
    for day in observed_days:
        if day:
            allowed[day.casefold()] = set(range(1, max_slot_index + 1))
    return allowed


def _ensure_slot_range(state: dict[str, Any], candidate: dict[str, Any]) -> None:
    from app.schedule_board import slot_range

    day = str(candidate.get("day") or "")
    start, end = slot_range(candidate)
    allowed = _allowed_slot_indexes(state).get(day.casefold(), set())
    if start < 1 or end < start or any(index not in allowed for index in range(start, end + 1)):
        raise HTTPException(
            status_code=422,
            detail=f"Slot range {start}-{end} is not available for day '{day}'.",
        )


def _scheduled_candidate(
    state: dict[str, Any],
    lesson: dict[str, Any],
    *,
    day: str,
    slot_index: int,
    room_id: str | None,
) -> dict[str, Any]:
    from app.schedule_board import move_lesson as move_schedule_lesson

    instance_id = str(lesson.get("instance_id") or "")
    updated = move_schedule_lesson(
        state["schedule"],
        instance_id,
        day=day,
        slot_index=slot_index,
        room_id=room_id,
        time_slots=state["time_slots"],
    )
    moved = next(
        (row for row in updated if str(row.get("instance_id") or "") == instance_id),
        None,
    )
    if moved is None:  # pragma: no cover - guarded by the lookup above
        raise HTTPException(status_code=404, detail=f"Lesson not found: {instance_id}")
    return moved


def _unplaced_candidate(
    state: dict[str, Any],
    item: dict[str, Any],
    *,
    day: str,
    slot_index: int,
    room_id: str | None,
) -> dict[str, Any]:
    from app.schedule_board import build_lesson_from_unplaced

    return build_lesson_from_unplaced(
        item,
        day=day,
        slot_index=slot_index,
        room_id=room_id or "",
        source_data=state["source_data"],
        time_slots=state["time_slots"],
    )


def _requires_physical_room(lesson: dict[str, Any]) -> bool:
    venue = str(lesson.get("venue_type") or "").strip().casefold()
    if venue in {"online", "sport", "external"}:
        return False
    return lesson.get("needs_physical_room") is not False


def _conflicts_for(state: dict[str, Any], candidate: dict[str, Any]) -> list[dict[str, Any]]:
    from app.schedule_board import conflict_map

    mapping = conflict_map(state["lessons"], only=[candidate])
    return [
        {"instance_id": instance_id, "reasons": reasons}
        for instance_id, reasons in mapping.items()
    ]


def _warnings_for(result: dict[str, Any], instance_id: str) -> list[dict[str, Any]]:
    """Return unresolved run warnings linked to a lesson, without its "unplaced" warning."""
    from app.schedule_board import index_warnings_by_entity

    def fingerprint(item: dict[str, Any]) -> str:
        return json.dumps(item, ensure_ascii=False, sort_keys=True, default=str)

    unplaced_items = list(result.get("unplaced") or [])
    unplaced_items.extend((result.get("warning_groups") or {}).get("unplaced") or [])
    unplaced_fingerprints = {fingerprint(item) for item in unplaced_items}
    warnings: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in index_warnings_by_entity(result).get(str(instance_id), []):
        key = fingerprint(item)
        if (
            key in unplaced_fingerprints
            or key in seen
            or str(item.get("code") or "") == "UNPLACEABLE_INSTANCE_DROPPED"
        ):
            continue
        seen.add(key)
        warnings.append(item)
    return warnings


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
    options = filter_options(lessons)
    options["groups"] = sorted(set(options["groups"]) | {
        str(group) for item in unplaced for group in item.get("group_ids") or [] if group
    })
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
    available_rooms: list[str] = []
    seen_rooms: set[str] = set()
    for room in (_load_source_data(run).get("rooms") or []):
        room_id = str(room.get("id") or room.get("name") or "").strip()
        if room_id and room_id not in seen_rooms:
            seen_rooms.add(room_id)
            available_rooms.append(room_id)
    if not available_rooms:
        available_rooms = list(filter_options(lessons).get("rooms") or [])
    return BoardGridOut(
        run_id=run.id,
        semester_id=run.semester_id,
        filters=BoardFiltersOut(**options),
        lessons=filtered_lessons,
        unplaced=unplaced,
        conflicts=conflicts,
        available_rooms=available_rooms,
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
def check_placement(
    run_id: str,
    payload: ConflictCheckRequest,
    db: Session = Depends(get_db),
) -> ConflictCheckResponse:
    """Check a tentative placement or move without changing the run result."""
    run = _get_run(db, run_id)
    state = _load_board_state(run)
    instance_id = payload.instance_id
    day = _resolve_day(payload.day, state)
    if day is None:
        raise HTTPException(status_code=422, detail=f"Unknown day: {payload.day}")
    room_id = _normalize_room_id(payload.room_id)

    lesson = _find_scheduled(state, instance_id)
    if lesson is not None:
        candidate = _scheduled_candidate(
            state,
            lesson,
            day=day,
            slot_index=payload.slot_index,
            room_id=room_id,
        )
    elif _find_reserved(state, instance_id) is not None:
        raise HTTPException(
            status_code=409,
            detail=f"Lesson is preassigned and cannot be moved: {instance_id}",
        )
    else:
        item = _find_unplaced(state, instance_id)
        if item is None:
            raise HTTPException(status_code=404, detail=f"Lesson not found: {instance_id}")
        candidate = _unplaced_candidate(
            state,
            item,
            day=day,
            slot_index=payload.slot_index,
            room_id=room_id,
        )

    _ensure_slot_range(state, candidate)
    conflicts = _conflicts_for(state, candidate)
    return ConflictCheckResponse(
        ok=not conflicts,
        conflicts=conflicts,
        warnings=_warnings_for(state["result"], instance_id),
    )


def _publish_placement(db: Session, run: Run, result: dict, source: dict) -> None:
    """Publish both artifacts together by switching the run's paths in one transaction."""
    from app.schedule_board import persist_edited_result

    if run.status != "done" or not run.run_dir:
        raise HTTPException(409, "Размещение доступно только для завершённого прогона.")
    directory = Path(tempfile.mkdtemp(prefix="edit-", dir=run.run_dir))
    try:
        result_path = directory / "result.json"
        schedule_path = directory / Path(run.schedule_xlsx_path or "schedule.xlsx").name
        persist_edited_result(
            result=result, result_path=result_path, schedule_path=schedule_path, source_data=source,
        )
        remaining = len(result.get("unplaced") or (result.get("warning_groups") or {}).get("unplaced") or [])
        # Reject stale edits if another request published a revision during export.
        changed = db.execute(
            update(Run)
            .where(Run.id == run.id, Run.result_json_path == run.result_json_path)
            .values(
                result_json_path=str(result_path), schedule_xlsx_path=str(schedule_path),
                lessons_count=len(result["schedule"]), warnings_count=len(result.get("warnings") or []),
                unplaced_count=remaining, is_partial=bool(remaining),
            )
        )
        if changed.rowcount != 1:
            raise HTTPException(409, "Расписание изменилось. Обновите сетку и повторите проверку.")
        for kind, path in ((storage.KIND_RESULT_JSON, result_path), (storage.KIND_SCHEDULE_XLSX, schedule_path)):
            db.execute(delete(StoredFile).where(StoredFile.run_id == run.id, StoredFile.kind == kind))
            storage.record_file(
                db, semester_id=run.semester_id, run_id=run.id, kind=kind, stored_path=path, commit=False,
            )
        db.commit()
    except Exception as exc:
        db.rollback()
        shutil.rmtree(directory, ignore_errors=True)
        if isinstance(exc, OSError):
            raise HTTPException(500, "Ошибка записи файлов. Предыдущее расписание сохранено.") from exc
        raise


@router.post("/{run_id}/place", response_model=PlacementResponse)
def place_lesson(
    run_id: str,
    payload: PlacementRequest,
    save: bool = False,
    db: Session = Depends(get_db),
) -> PlacementResponse:
    """Preview placement by default. With save=true publish the validated JSON and Excel."""
    run = _get_run(db, run_id)
    state = _load_board_state(run)
    instance_id = payload.instance_id
    if _find_scheduled(state, instance_id) is not None:
        raise HTTPException(status_code=409, detail=f"Lesson is already in the schedule: {instance_id}")
    if _find_reserved(state, instance_id) is not None:
        raise HTTPException(
            status_code=409,
            detail=f"Lesson is preassigned and cannot be placed again: {instance_id}",
        )
    item = _find_unplaced(state, instance_id)
    if item is None:
        raise HTTPException(status_code=404, detail=f"Unplaced lesson not found: {instance_id}")
    day = _resolve_day(payload.day, state)
    if day is None:
        raise HTTPException(status_code=422, detail=f"Unknown day: {payload.day}")
    room_id = _normalize_room_id(payload.room_id)
    warnings = _warnings_for(state["result"], instance_id)
    candidate = _unplaced_candidate(
        state,
        item,
        day=day,
        slot_index=payload.slot_index,
        room_id=room_id,
    )
    _ensure_slot_range(state, candidate)
    if _requires_physical_room(candidate) and not room_id:
        return PlacementResponse(
            ok=False,
            message="Не выбрана аудитория",
            warnings=warnings,
        )
    conflicts = _conflicts_for(state, candidate)
    if conflicts:
        return PlacementResponse(
            ok=False,
            message="Занятие не размещено: есть конфликты",
            conflicts=conflicts,
            warnings=warnings,
        )

    from app.schedule_board import place_unplaced

    updated = place_unplaced(
        state["result"],
        item,
        day=day,
        slot_index=payload.slot_index,
        room_id=room_id or "",
        source_data=state["source_data"],
        time_slots=state["time_slots"],
    )
    if save:
        _publish_placement(db, run, updated, state["source_data"])
    placed = next(
        (
            row
            for row in reversed(updated.get("schedule") or [])
            if str(row.get("instance_id") or "") == instance_id
        ),
        candidate,
    )
    return PlacementResponse(
        ok=True,
        message="Занятие размещено",
        warnings=warnings,
        lesson=placed,
    )


@router.post("/{run_id}/move", response_model=PlacementResponse)
def move_lesson(
    run_id: str,
    payload: PlacementRequest,
    db: Session = Depends(get_db),
) -> PlacementResponse:
    """Validate a move to another slot and/or room without persisting it yet."""
    run = _get_run(db, run_id)
    state = _load_board_state(run)
    instance_id = payload.instance_id
    lesson = _find_scheduled(state, instance_id)
    if lesson is None:
        if _find_reserved(state, instance_id) is not None:
            raise HTTPException(
                status_code=409,
                detail=f"Lesson is preassigned and cannot be moved: {instance_id}",
            )
        if _find_unplaced(state, instance_id) is not None:
            raise HTTPException(
                status_code=409,
                detail=f"Lesson is not in the schedule; use /place first: {instance_id}",
            )
        raise HTTPException(status_code=404, detail=f"Scheduled lesson not found: {instance_id}")
    day = _resolve_day(payload.day, state)
    if day is None:
        raise HTTPException(status_code=422, detail=f"Unknown day: {payload.day}")
    room_id = _normalize_room_id(payload.room_id)
    candidate = _scheduled_candidate(
        state,
        lesson,
        day=day,
        slot_index=payload.slot_index,
        room_id=room_id,
    )
    _ensure_slot_range(state, candidate)
    warnings = _warnings_for(state["result"], instance_id)
    conflicts = _conflicts_for(state, candidate)
    if conflicts:
        return PlacementResponse(
            ok=False,
            message="Занятие не перенесено: есть конфликты",
            conflicts=conflicts,
            warnings=warnings,
        )
    return PlacementResponse(
        ok=True,
        message="Занятие перенесено",
        warnings=warnings,
        lesson=candidate,
    )


@router.post("/{run_id}/export")
def export_board(run_id: str) -> dict:
    # Owned by Backend 4 (week 3).
    raise HTTPException(status_code=501, detail="Not implemented yet (Backend 4): export board.")
