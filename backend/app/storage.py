"""Backend 1 storage helpers for semesters, file metadata and run metadata.

These functions are the shared DB/storage layer used by:
- semesters API (this track),
- wishes/catalog (Backend 2) via ``resolve_semester`` for strict semester scoping,
- runs/worker (Backend 3) via ``create_run_metadata``, ``update_run_metadata``,
  ``record_file``, ``semester_run_dir`` and ``apply_pipeline_result``.

Design rules (Week 2 goal: "данные разных семестров не смешиваются" and
"архивирование без удаления прогонов и файлов"):
- Every read/list helper filters by ``semester_id``.
- Links between runs and files are validated to belong to the same semester.
- Archiving only flips semester flags; it NEVER deletes DB rows or files on disk.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import settings
from .models import Run, Semester, WishEntry, new_id, utc_now
from .models_files import StoredFile

RUN_STATUSES = frozenset({"queued", "running", "done", "failed"})

# Metadata kinds for input files and run artifacts.
KIND_COURSES = "courses"
KIND_ROOMS = "rooms"
KIND_WISHES = "wishes"
KIND_PE = "pe"
KIND_DATA_JSON = "data_json"
KIND_RESULT_JSON = "result_json"
KIND_SCHEDULE_XLSX = "schedule_xlsx"
KIND_OTHER = "other"

_SAFE_PATH_SEGMENT_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

# Fields on Run that callers are allowed to update after creation.
# Note: id and semester_id are intentionally excluded so a run can never be
# moved between semesters accidentally.
_RUN_UPDATABLE_FIELDS = frozenset(
    {
        "status",
        "progress_message",
        "error_message",
        "lessons_count",
        "warnings_count",
        "unplaced_count",
        "errors_count",
        "solve_time_sec",
        "is_partial",
        "strategy",
        "max_time_sec",
        "parse_room_occupancy",
        "run_dir",
        "data_json_path",
        "result_json_path",
        "schedule_xlsx_path",
        "courses_name",
        "rooms_name",
        "desires_name",
        "pe_name",
    }
)


class SemesterStorageError(Exception):
    """Base error for storage/semester operations."""


class SemesterNotFoundError(SemesterStorageError, LookupError):
    pass


class RunNotFoundError(SemesterStorageError, LookupError):
    pass


class SemesterArchivedError(SemesterStorageError, ValueError):
    pass


class SemesterValidationError(SemesterStorageError, ValueError):
    pass


class SemesterConflictError(SemesterStorageError, ValueError):
    pass


# ---------------------------------------------------------------------------
# Path helpers (disk storage separated by semester and run)
# ---------------------------------------------------------------------------

def safe_path_segment(value: str) -> str:
    text = str(value or "").strip()
    if not _SAFE_PATH_SEGMENT_RE.match(text):
        raise SemesterValidationError(f"Unsafe path segment: {value!r}")
    return text


def _basename(name: str | Path) -> str:
    text = str(name or "").replace("\\", "/").rstrip("/")
    base = text.split("/")[-1] if text else ""
    return base or "file"


def semester_storage_dir(semester_id: str, base_dir: Path | str | None = None) -> Path:
    base = Path(base_dir) if base_dir is not None else Path(settings.storage_dir)
    path = base / "semesters" / safe_path_segment(semester_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def semester_uploads_dir(semester_id: str, base_dir: Path | str | None = None) -> Path:
    path = semester_storage_dir(semester_id, base_dir) / "uploads"
    path.mkdir(parents=True, exist_ok=True)
    return path


def semester_run_dir(
    semester_id: str, run_id: str, base_dir: Path | str | None = None
) -> Path:
    """Semester-isolated directory (``.../semesters/<semester_id>/runs/<run_id>``).

    NOTE: B3's current ``worker.py`` checks that ``run_dir`` is directly inside
    ``settings.storage_dir / "runs"``. For runs executed by that worker use
    ``default_run_dir(run_id)`` (or update the check in ``worker.py`` first).
    """
    path = (
        semester_storage_dir(semester_id, base_dir)
        / "runs"
        / safe_path_segment(run_id)
    )
    path.mkdir(parents=True, exist_ok=True)
    return path


def default_run_dir(run_id: str, base_dir: Path | str | None = None) -> Path:
    """Run directory compatible with B3's current ``runs.py`` and ``worker.py``.

    Returns ``<storage_dir>/runs/<run_id>`` (safe against path traversal). Runs
    are still separated by ``semester_id`` in DB metadata; archiving never
    deletes these directories.
    """
    base = Path(base_dir) if base_dir is not None else Path(settings.storage_dir)
    path = base / "runs" / safe_path_segment(run_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def file_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# Semesters
# ---------------------------------------------------------------------------

def get_semester(db: Session, semester_id: str) -> Semester:
    semester = db.get(Semester, semester_id)
    if not semester:
        raise SemesterNotFoundError("Semester not found")
    return semester


def get_active_semester(db: Session) -> Semester | None:
    return db.scalar(
        select(Semester)
        .where(Semester.is_active.is_(True), Semester.is_archived.is_(False))
        .order_by(Semester.created_at.desc(), Semester.id.desc())
    )


def _newest_non_archived_semester(db: Session, *, exclude_id: str | None = None) -> Semester | None:
    stmt = select(Semester).where(Semester.is_archived.is_(False))
    if exclude_id is not None:
        stmt = stmt.where(Semester.id != exclude_id)
    return db.scalar(stmt.order_by(Semester.created_at.desc(), Semester.id.desc()).limit(1))


def _clear_other_active(db: Session, semester_id: str) -> None:
    rows = db.scalars(
        select(Semester).where(Semester.is_active.is_(True), Semester.id != semester_id)
    ).all()
    for row in rows:
        row.is_active = False
    db.flush()


def get_or_ensure_active_semester(db: Session, *, commit: bool = True) -> Semester | None:
    """Return active semester, promoting newest non-archived one if none is flagged."""
    active = get_active_semester(db)
    if active is not None:
        return active
    fallback = _newest_non_archived_semester(db)
    if fallback is None:
        return None
    return set_active_semester(db, fallback.id, commit=commit)


def resolve_semester(
    db: Session,
    semester_id: str | None = None,
    *,
    allow_archived: bool = False,
) -> Semester:
    """Resolve ``semester_id`` (or active semester when omitted/``"active"``).

    Use in B2/B3 handlers so queries never fall back to another semester's data
    silently. Archived semesters are rejected unless ``allow_archived=True``.
    """
    if semester_id is None or semester_id.strip() in {"", "active"}:
        semester = get_or_ensure_active_semester(db)
        if semester is None:
            raise SemesterNotFoundError("No active semester")
    else:
        semester = get_semester(db, semester_id.strip())

    if semester.is_archived and not allow_archived:
        raise SemesterArchivedError("Semester is archived")
    return semester


def create_semester(
    db: Session,
    *,
    name: str,
    make_active: bool = True,
    commit: bool = True,
) -> Semester:
    clean_name = (name or "").strip()
    if not clean_name:
        raise SemesterValidationError("Semester name cannot be empty")
    if len(clean_name) > 255:
        raise SemesterValidationError("Semester name is too long (max 255)")

    existing = db.scalar(select(Semester).where(Semester.name == clean_name))
    if existing:
        raise SemesterConflictError("Semester with this name already exists")

    has_non_archived = (
        db.scalar(select(Semester.id).where(Semester.is_archived.is_(False)).limit(1))
        is not None
    )
    semester = Semester(
        name=clean_name,
        is_active=False,
        is_archived=False,
    )
    db.add(semester)
    db.flush()

    should_activate = make_active or not has_non_archived
    if should_activate:
        _clear_other_active(db, semester.id)
        semester.is_active = True
        db.flush()

    if commit:
        db.commit()
        db.refresh(semester)
    return semester


def set_active_semester(
    db: Session, semester_id: str, *, commit: bool = True
) -> Semester:
    semester = get_semester(db, semester_id)
    if semester.is_archived:
        raise SemesterArchivedError("Archived semester cannot be activated")

    _clear_other_active(db, semester.id)
    semester.is_active = True
    db.flush()

    if commit:
        db.commit()
        db.refresh(semester)
    return semester


def archive_semester(
    db: Session,
    semester_id: str,
    *,
    promote_fallback: bool = True,
    commit: bool = True,
) -> tuple[Semester, Semester | None]:
    """Archive a semester WITHOUT deleting wishes, runs, metadata or files.

    Returns ``(archived_semester, active_semester_after)``.
    If the archived semester was active and ``promote_fallback=True``, the newest
    remaining non-archived semester becomes active (or None if all are archived).
    """
    semester = get_semester(db, semester_id)
    was_active = semester.is_active and not semester.is_archived

    semester.is_archived = True
    semester.is_active = False
    db.flush()

    fallback: Semester | None = None
    if was_active and promote_fallback:
        fallback = _newest_non_archived_semester(db, exclude_id=semester.id)
        if fallback is not None:
            _clear_other_active(db, fallback.id)
            fallback.is_active = True
            db.flush()
    else:
        fallback = get_active_semester(db)

    if commit:
        db.commit()
        db.refresh(semester)
        if fallback is not None:
            db.refresh(fallback)
    return semester, fallback


# ---------------------------------------------------------------------------
# File metadata
# ---------------------------------------------------------------------------

def record_file(
    db: Session,
    *,
    semester_id: str,
    kind: str,
    stored_path: str | Path,
    original_name: str | None = None,
    run_id: str | None = None,
    size_bytes: int | None = None,
    sha256: str | None = None,
    content_type: str | None = None,
    compute_hash: bool = False,
    commit: bool = True,
) -> StoredFile:
    clean_kind = (kind or "").strip()
    if not clean_kind or len(clean_kind) > 50:
        raise SemesterValidationError("Invalid file kind")

    semester = get_semester(db, semester_id)
    if run_id is not None:
        run = db.get(Run, run_id)
        if run is None:
            raise RunNotFoundError("Run not found for file metadata")
        if run.semester_id != semester.id:
            raise SemesterValidationError(
                "Cannot attach a file to a run from another semester"
            )

    path = Path(stored_path)
    if size_bytes is None and path.is_file():
        size_bytes = path.stat().st_size
    if sha256 is None and compute_hash and path.is_file():
        sha256 = file_sha256(path)

    item = StoredFile(
        semester_id=semester.id,
        run_id=run_id,
        kind=clean_kind,
        original_name=_basename(original_name) if original_name else _basename(path),
        stored_path=str(path),
        size_bytes=size_bytes,
        sha256=sha256,
        content_type=content_type,
    )
    db.add(item)
    db.flush()

    if commit:
        db.commit()
        db.refresh(item)
    return item


def list_files(
    db: Session,
    semester_id: str,
    *,
    run_id: str | None = None,
    kind: str | None = None,
    limit: int | None = None,
    offset: int = 0,
) -> tuple[list[StoredFile], int]:
    """List file metadata strictly belonging to ``semester_id``."""
    filters = [StoredFile.semester_id == semester_id]
    if run_id is not None:
        filters.append(StoredFile.run_id == run_id)
    if kind is not None:
        filters.append(StoredFile.kind == kind)

    total = db.scalar(select(func.count(StoredFile.id)).where(*filters)) or 0
    stmt = (
        select(StoredFile)
        .where(*filters)
        .order_by(StoredFile.created_at.desc(), StoredFile.id.desc())
    )
    if offset:
        stmt = stmt.offset(offset)
    if limit is not None:
        stmt = stmt.limit(limit)
    items = list(db.scalars(stmt).all())
    return items, total


def list_run_files(
    db: Session, run_id: str, *, semester_id: str | None = None
) -> list[StoredFile]:
    filters = [StoredFile.run_id == run_id]
    if semester_id is not None:
        filters.append(StoredFile.semester_id == semester_id)
    stmt = (
        select(StoredFile)
        .where(*filters)
        .order_by(StoredFile.created_at.asc(), StoredFile.id.asc())
    )
    return list(db.scalars(stmt).all())


# ---------------------------------------------------------------------------
# Run metadata (shared with Backend 3)
# ---------------------------------------------------------------------------

def create_run_metadata(
    db: Session,
    *,
    semester_id: str | None = None,
    strategy: str = "two_phase",
    max_time_sec: float = 900.0,
    parse_room_occupancy: bool = False,
    run_id: str | None = None,
    courses_name: str | None = None,
    rooms_name: str | None = None,
    desires_name: str | None = None,
    pe_name: str | None = None,
    run_dir: str | None = None,
    allow_archived: bool = False,
    commit: bool = True,
) -> Run:
    """Create a queued Run record scoped to a semester.

    If ``semester_id`` is omitted, uses the active semester. New runs cannot be
    created on archived semesters unless ``allow_archived=True``.
    """
    semester = resolve_semester(db, semester_id, allow_archived=allow_archived)
    run = Run(
        id=run_id or new_id(),
        semester_id=semester.id,
        status="queued",
        strategy=strategy,
        max_time_sec=float(max_time_sec),
        parse_room_occupancy=bool(parse_room_occupancy),
        courses_name=_basename(courses_name) if courses_name else None,
        rooms_name=_basename(rooms_name) if rooms_name else None,
        desires_name=_basename(desires_name) if desires_name else None,
        pe_name=_basename(pe_name) if pe_name else None,
        run_dir=run_dir,
    )
    db.add(run)
    db.flush()
    if commit:
        db.commit()
        db.refresh(run)
    return run


def get_run_metadata(
    db: Session, run_id: str, *, semester_id: str | None = None
) -> Run:
    """Fetch run metadata; optionally enforce it belongs to ``semester_id``."""
    run = db.get(Run, run_id)
    if run is None:
        raise RunNotFoundError("Run not found")
    if semester_id is not None and run.semester_id != semester_id:
        # Treat cross-semester lookup as not found to avoid data leakage.
        raise RunNotFoundError("Run not found in the specified semester")
    return run


def update_run_metadata(
    db: Session, run_id: str, *, commit: bool = True, **fields: Any
) -> Run:
    """Update run metadata/progress fields without ever changing semester_id."""
    run = get_run_metadata(db, run_id)

    for key, value in fields.items():
        if key not in _RUN_UPDATABLE_FIELDS:
            raise SemesterValidationError(f"Run field '{key}' cannot be updated")

    if "status" in fields and fields["status"] is not None:
        new_status = str(fields["status"])
        if new_status not in RUN_STATUSES:
            raise SemesterValidationError(f"Invalid run status: {new_status}")
        run.status = new_status
        if new_status == "running" and run.started_at is None:
            run.started_at = utc_now()
        if new_status in {"done", "failed"} and run.finished_at is None:
            run.finished_at = utc_now()

    for key, value in fields.items():
        if key == "status":
            continue
        setattr(run, key, value)

    db.flush()
    if commit:
        db.commit()
        db.refresh(run)
    return run


def list_runs_metadata(
    db: Session,
    semester_id: str,
    *,
    status: str | None = None,
    limit: int | None = 50,
    offset: int = 0,
) -> tuple[list[Run], int]:
    """List run metadata strictly belonging to ``semester_id`` (newest first)."""
    filters = [Run.semester_id == semester_id]
    if status is not None:
        filters.append(Run.status == status)

    total = db.scalar(select(func.count(Run.id)).where(*filters)) or 0
    stmt = (
        select(Run)
        .where(*filters)
        .order_by(Run.created_at.desc(), Run.id.desc())
    )
    if offset:
        stmt = stmt.offset(offset)
    if limit is not None:
        stmt = stmt.limit(limit)
    return list(db.scalars(stmt).all()), total


def _record_file_once(
    db: Session,
    *,
    run: Run,
    kind: str,
    path: Path,
    original_name: str | None = None,
) -> StoredFile | None:
    if not path.exists() or not path.is_file():
        return None
    existing = db.scalar(
        select(StoredFile).where(
            StoredFile.semester_id == run.semester_id,
            StoredFile.run_id == run.id,
            StoredFile.kind == kind,
            StoredFile.stored_path == str(path),
        )
    )
    if existing is not None:
        return existing
    return record_file(
        db,
        semester_id=run.semester_id,
        run_id=run.id,
        kind=kind,
        stored_path=path,
        original_name=original_name or path.name,
        commit=False,
    )


def apply_pipeline_result(
    db: Session,
    run: Run,
    output: dict[str, Any],
    *,
    commit: bool = True,
) -> Run:
    """Persist ``app.pipeline.run_pipeline`` output into Run + StoredFile metadata.

    ``run.semester_id`` is never overwritten. Input and output files are recorded
    under the run's semester so file metadata never crosses semester boundaries.
    """
    meta = output.get("meta") or {}
    paths = meta.get("paths") or {}

    run_dir_raw = output.get("run_dir") or paths.get("run_dir") or run.run_dir
    schedule_path_raw = output.get("schedule_path") or paths.get("schedule_xlsx")
    result_path_raw = output.get("result_path") or paths.get("result_json")
    data_path_raw = output.get("data_path") or paths.get("data_json")

    unplaced = int(meta.get("unplaced") or 0)
    run.status = "done"
    run.finished_at = run.finished_at or utc_now()
    run.progress_message = (
        f"Готово: {meta['status']}" if meta.get("status") else "Готово"
    )
    run.error_message = None
    run.lessons_count = meta.get("lessons")
    run.warnings_count = meta.get("warnings")
    run.unplaced_count = unplaced
    run.errors_count = meta.get("errors")
    run.solve_time_sec = meta.get("solve_time_sec")
    run.is_partial = unplaced > 0

    if run_dir_raw is not None:
        run.run_dir = str(run_dir_raw)
    if schedule_path_raw is not None:
        run.schedule_xlsx_path = str(schedule_path_raw)
    if result_path_raw is not None:
        run.result_json_path = str(result_path_raw)
    if data_path_raw is not None:
        run.data_json_path = str(data_path_raw)

    if run.run_dir:
        inputs_dir = Path(run.run_dir) / "inputs"
        # B3 saves inputs under canonical names (courses.xlsx, ...), while
        # pipeline also writes them under original filenames. Support both.
        for kind, original_name, canonical_name in (
            (KIND_COURSES, run.courses_name, "courses.xlsx"),
            (KIND_ROOMS, run.rooms_name, "rooms.xlsx"),
            (KIND_WISHES, run.desires_name, "wishes.xlsx"),
            (KIND_PE, run.pe_name, "physical-education.xlsx"),
        ):
            candidates = []
            if original_name:
                candidates.append(inputs_dir / original_name)
            if not original_name or original_name != canonical_name:
                candidates.append(inputs_dir / canonical_name)
            for candidate in candidates:
                if candidate.is_file():
                    _record_file_once(
                        db,
                        run=run,
                        kind=kind,
                        path=candidate,
                        original_name=original_name or candidate.name,
                    )

    for kind, raw_path in (
        (KIND_DATA_JSON, data_path_raw),
        (KIND_RESULT_JSON, result_path_raw),
        (KIND_SCHEDULE_XLSX, schedule_path_raw),
    ):
        if raw_path:
            _record_file_once(db, run=run, kind=kind, path=Path(str(raw_path)))

    db.flush()
    if commit:
        db.commit()
        db.refresh(run)
    return run


def count_semester_children(db: Session, semester_id: str) -> dict[str, int]:
    """Small diagnostic helper (useful for verifying archive preserves data)."""
    wishes = db.scalar(
        select(func.count(WishEntry.id)).where(WishEntry.semester_id == semester_id)
    ) or 0
    runs = db.scalar(
        select(func.count(Run.id)).where(Run.semester_id == semester_id)
    ) or 0
    files = db.scalar(
        select(func.count(StoredFile.id)).where(StoredFile.semester_id == semester_id)
    ) or 0
    return {"wishes": int(wishes), "runs": int(runs), "files": int(files)}
