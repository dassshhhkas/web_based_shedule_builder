from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class APIModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Semesters ---

class SemesterCreate(APIModel):
    name: str = Field(min_length=1, max_length=255)
    make_active: bool = True


class SemesterUpdate(APIModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    is_active: bool | None = None
    is_archived: bool | None = None


class SemesterOut(APIModel):
    id: str
    name: str
    is_active: bool
    is_archived: bool
    created_at: datetime
    updated_at: datetime


class SemesterListOut(APIModel):
    items: list[SemesterOut]


# --- Wishes / catalog ---

class WishEntryBase(APIModel):
    teacher: str = ""
    discipline: str = ""
    lesson_type: str = ""
    groups: list[str] = Field(default_factory=list)
    fixed_room: str | None = None
    room_campus: str | None = None
    room_type: str | None = None
    capacity: int | None = None
    equipment: list[str] = Field(default_factory=list)
    grid: dict[str, dict[str, str]] = Field(default_factory=dict)
    branch: str = "Сокол"
    cannot_reason: str = ""
    notes: str = ""


class WishEntryCreate(WishEntryBase):
    semester_id: str


class WishEntryUpdate(WishEntryBase):
    semester_id: str | None = None


class WishEntryOut(WishEntryBase):
    id: str
    semester_id: str
    source: str
    created_at: datetime
    updated_at: datetime


class WishListOut(APIModel):
    items: list[WishEntryOut]
    total: int


class CatalogTeacherOut(APIModel):
    teacher: str
    disciplines: list[str] = Field(default_factory=list)


class CatalogOut(APIModel):
    semester_id: str
    teachers: list[CatalogTeacherOut] = Field(default_factory=list)
    lesson_types: list[str] = Field(default_factory=list)
    room_types: list[str] = Field(default_factory=list)
    equipment_options: list[str] = Field(default_factory=list)


# --- Runs ---

RunStatus = Literal["queued", "running", "done", "failed"]


class RunCreateOut(APIModel):
    run_id: str
    semester_id: str
    status: RunStatus


class RunOut(APIModel):
    id: str
    semester_id: str
    status: RunStatus
    strategy: str
    max_time_sec: float
    parse_room_occupancy: bool
    courses_name: str | None = None
    rooms_name: str | None = None
    desires_name: str | None = None
    pe_name: str | None = None
    run_dir: str | None = None
    data_json_path: str | None = None
    result_json_path: str | None = None
    schedule_xlsx_path: str | None = None
    progress_message: str | None = None
    error_message: str | None = None
    lessons_count: int | None = None
    warnings_count: int | None = None
    unplaced_count: int | None = None
    errors_count: int | None = None
    solve_time_sec: float | None = None
    is_partial: bool = False
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None


class RunListOut(APIModel):
    items: list[RunOut]
    total: int


# --- Board / manual edits ---

class BoardFiltersOut(APIModel):
    groups: list[str] = Field(default_factory=list)
    teachers: list[str] = Field(default_factory=list)
    rooms: list[str] = Field(default_factory=list)
    days: list[str] = Field(default_factory=list)


class BoardLessonOut(APIModel):
    # Flexible payload: mirrors solver/export lesson shape.
    instance_id: str | None = None
    course_id: str | None = None
    discipline: str | None = None
    lesson_type: str | None = None
    group_ids: list[str] = Field(default_factory=list)
    teacher_ids: list[str] = Field(default_factory=list)
    room_id: str | None = None
    day: str | None = None
    slot_index: int | None = None
    slot_index_start: int | None = None
    slot_index_end: int | None = None
    duration_slots: int | None = None
    weeks: list[int] = Field(default_factory=list)
    time: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)


class BoardGridOut(APIModel):
    run_id: str
    semester_id: str
    filters: BoardFiltersOut
    lessons: list[dict[str, Any]] = Field(default_factory=list)
    unplaced: list[dict[str, Any]] = Field(default_factory=list)
    conflicts: list[dict[str, Any]] = Field(default_factory=list)
    available_rooms: list[str] = Field(default_factory=list)
    meta: dict[str, Any] = Field(default_factory=dict)


class PlacementRequest(APIModel):
    instance_id: str = Field(min_length=1)
    day: str = Field(min_length=1)
    slot_index: int = Field(ge=1)
    room_id: str | None = None


class PlacementResponse(APIModel):
    ok: bool
    message: str = ""
    conflicts: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[dict[str, Any]] = Field(default_factory=list)
    lesson: dict[str, Any] | None = None


class ConflictCheckRequest(APIModel):
    instance_id: str = Field(min_length=1)
    day: str = Field(min_length=1)
    slot_index: int = Field(ge=1)
    room_id: str | None = None


class ConflictCheckResponse(APIModel):
    ok: bool
    conflicts: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[dict[str, Any]] = Field(default_factory=list)


# --- Common ---

class ErrorOut(APIModel):
    detail: str


class HealthOut(APIModel):
    status: str
    service: str
    version: str
