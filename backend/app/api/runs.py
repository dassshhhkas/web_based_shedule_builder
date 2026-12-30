from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from uuid import uuid4

from arq import create_pool
from arq.connections import RedisSettings
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.responses import FileResponse

from .. import storage
from ..config import settings
from ..db import get_db
from ..models import Run, Semester
from ..schemas import RunCreateOut, RunListOut, RunOut
from .wishes import XLSX_MEDIA_TYPE, semester_wishes_xlsx

router = APIRouter(prefix="/runs", tags=["runs"])


@router.post("", response_model=RunCreateOut, status_code=201)
async def create_run(
    semester_id: str = Form(...),
    courses_file: UploadFile = File(..., description="courses.xlsx"),
    rooms_file: UploadFile = File(..., description="rooms.xlsx"),
    wishes_file: UploadFile | None = File(None, description="Teacher wishes Excel"),
    use_semester_wishes: bool = Form(False),
    pe_file: UploadFile | None = File(None, description="physical-education.xlsx (optional)"),
    strategy: str = Form("two_phase"),
    max_time_sec: float = Form(900.0),
    parse_room_occupancy: bool = Form(False),
    schedule_path: str = Form("schedule.xlsx"),
    db: Session = Depends(get_db),
) -> RunCreateOut:
    semester = db.get(Semester, semester_id)
    if semester is None:
        raise HTTPException(status_code=404, detail="Semester not found")

    relative_schedule_path = PurePosixPath(schedule_path.replace("\\", "/"))
    if (
        relative_schedule_path.is_absolute()
        or not relative_schedule_path.parts
        or any(part in {"", ".", ".."} for part in relative_schedule_path.parts)
    ):
        raise HTTPException(status_code=400, detail="schedule_path must stay inside the run directory")

    if use_semester_wishes == (wishes_file is not None):
        raise HTTPException(422, "Выберите один источник анкет — Excel или анкеты семестра.")
    snapshot = None
    if use_semester_wishes:
        snapshot = await run_in_threadpool(semester_wishes_xlsx, db, semester_id, require_entries=True)
    run_id = uuid4().hex
    run_dir = settings.storage_dir / "runs" / run_id
    inputs_dir = run_dir / "inputs"
    run = Run(
        id=run_id,
        semester_id=semester_id,
        status="queued",
        strategy=strategy,
        max_time_sec=max_time_sec,
        parse_room_occupancy=parse_room_occupancy,
        courses_name=courses_file.filename or "courses.xlsx",
        rooms_name=rooms_file.filename or "rooms.xlsx",
        desires_name=(wishes_file.filename or "wishes.xlsx") if wishes_file else "semester-wishes.xlsx",
        pe_name=(pe_file.filename if pe_file else None),
        run_dir=str(run_dir),
        schedule_xlsx_path=str(run_dir.joinpath(*relative_schedule_path.parts)),
    )

    try:
        inputs_dir.mkdir(parents=True, exist_ok=False)
        db.add(run)
        db.flush()
        for upload, kind, filename, original in (
            (courses_file, storage.KIND_COURSES, "courses.xlsx", run.courses_name),
            (rooms_file, storage.KIND_ROOMS, "rooms.xlsx", run.rooms_name),
            (wishes_file, storage.KIND_WISHES, "wishes.xlsx", run.desires_name),
            (pe_file, storage.KIND_PE, "physical-education.xlsx", run.pe_name),
        ):
            path = inputs_dir / filename
            if upload is not None:
                await run_in_threadpool(path.write_bytes, await upload.read())
            elif kind == storage.KIND_WISHES and snapshot is not None:
                await run_in_threadpool(path.write_bytes, snapshot)
            else:
                continue
            storage.record_file(
                db, semester_id=semester_id, run_id=run_id, kind=kind, stored_path=path,
                original_name=original, content_type=upload.content_type if upload else XLSX_MEDIA_TYPE,
                commit=False,
            )
        db.commit()
        pool = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        try:
            await pool.enqueue_job("run_schedule_job", run_id)
        finally:
            try:
                await pool.aclose()
            except Exception:
                # The job is already queued; a connection-close error must not
                # turn the accepted run into a failed run.
                pass
    except Exception as exc:
        db.rollback()
        shutil.rmtree(run_dir, ignore_errors=True)
        storage.clear_run_files(db, run_id)
        existing = db.get(Run, run_id)
        if existing is None:
            run.status = "failed"
            run.error_message = f"Unable to enqueue run: {exc}"
            run.finished_at = datetime.now(timezone.utc)
            db.add(run)
        else:
            existing.status = "failed"
            existing.error_message = f"Unable to enqueue run: {exc}"
            existing.finished_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(status_code=503, detail="Unable to enqueue schedule run") from exc

    return RunCreateOut(run_id=run.id, semester_id=run.semester_id, status=run.status)


@router.get("", response_model=RunListOut)
def list_runs(
    semester_id: str = Query(..., description="Semester ID"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> RunListOut:
    query = select(Run).where(Run.semester_id == semester_id).order_by(Run.created_at.desc())
    items = db.scalars(query.offset(offset).limit(limit)).all()
    total = db.scalar(select(func.count()).select_from(Run).where(Run.semester_id == semester_id)) or 0
    return RunListOut(items=[RunOut.model_validate(item) for item in items], total=total)


def _get_run(db: Session, run_id: str) -> Run:
    run = db.get(Run, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


@router.get("/{run_id}", response_model=RunOut)
def get_run(run_id: str, db: Session = Depends(get_db)) -> RunOut:
    return RunOut.model_validate(_get_run(db, run_id))


@router.get("/{run_id}/status", response_model=RunOut)
def get_run_status(run_id: str, db: Session = Depends(get_db)) -> RunOut:
    return RunOut.model_validate(_get_run(db, run_id))


def _artifact(db: Session, run_id: str, attribute: str, filename: str) -> FileResponse:
    run = _get_run(db, run_id)
    path_text = getattr(run, attribute)
    if not path_text:
        raise HTTPException(status_code=404, detail="Artifact not found")
    path = Path(path_text).resolve()
    run_dir = Path(run.run_dir or "").resolve()
    if run_dir not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="Artifact not found")
    return FileResponse(path, filename=path.name if attribute == "schedule_xlsx_path" else filename)


@router.get("/{run_id}/artifacts/result.json")
def download_result_json(run_id: str, db: Session = Depends(get_db)) -> FileResponse:
    return _artifact(db, run_id, "result_json_path", "result.json")


@router.get("/{run_id}/artifacts/schedule.xlsx")
def download_schedule_xlsx(run_id: str, db: Session = Depends(get_db)) -> FileResponse:
    return _artifact(db, run_id, "schedule_xlsx_path", "schedule.xlsx")
