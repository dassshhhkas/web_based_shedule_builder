from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from .schemas import RunStatus


class StoredFileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    semester_id: str
    run_id: str | None = None
    kind: str
    original_name: str
    stored_path: str
    size_bytes: int | None = None
    sha256: str | None = None
    content_type: str | None = None
    created_at: datetime


class StoredFileListOut(BaseModel):
    items: list[StoredFileOut]
    total: int


class RunMetadataOut(BaseModel):
    """Read-only run metadata contract backed by the Run model.

    Optional fields have defaults so validation stays compatible even if
    Backend 3 extends/alters auxiliary columns on Run.
    """

    model_config = ConfigDict(from_attributes=True)

    id: str
    semester_id: str
    status: RunStatus

    strategy: str = "two_phase"
    max_time_sec: float = 900.0
    parse_room_occupancy: bool = False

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


class RunMetadataListOut(BaseModel):
    items: list[RunMetadataOut]
    total: int
