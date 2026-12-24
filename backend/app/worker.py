from __future__ import annotations

import asyncio
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from arq.connections import RedisSettings

from app.pipeline import run_pipeline

from .config import settings
from .db import SessionLocal
from .models import Run


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _update_run(run_id: str, **values: Any) -> bool:
    with SessionLocal() as db:
        run = db.get(Run, run_id)
        if run is None:
            return False
        for key, value in values.items():
            setattr(run, key, value)
        db.commit()
        return True


def _status_callback(run_id: str, message: str) -> None:
    _update_run(run_id, progress_message=message)


async def run_schedule_job(ctx: dict[str, Any], run_id: str) -> None:
    del ctx
    with SessionLocal() as db:
        run = db.get(Run, run_id)
        if run is None:
            return
        if not run.run_dir:
            run.status = "failed"
            run.error_message = "Run directory is missing"
            run.finished_at = _utc_now()
            db.commit()
            return
        run_dir = Path(run.run_dir).resolve()
        runs_root = (settings.storage_dir / "runs").resolve()
        if runs_root not in run_dir.parents:
            run.status = "failed"
            run.error_message = "Run directory is outside the configured storage directory"
            run.finished_at = _utc_now()
            db.commit()
            return
        run.status = "running"
        run.started_at = _utc_now()
        run.error_message = None
        run.progress_message = "Starting schedule calculation"
        db.commit()
        options = {
            "strategy": run.strategy,
            "max_time": run.max_time_sec,
            "parse_room_occupancy": run.parse_room_occupancy,
            "courses_name": run.courses_name or "courses.xlsx",
            "rooms_name": run.rooms_name or "rooms.xlsx",
            "desires_name": run.desires_name or "wishes.xlsx",
            "schedule_relpath": str(
                Path(run.schedule_xlsx_path or run_dir / "schedule.xlsx").resolve().relative_to(run_dir)
            ),
        }

    inputs_dir = run_dir / "inputs"
    try:
        courses = (inputs_dir / "courses.xlsx").read_bytes()
        rooms = (inputs_dir / "rooms.xlsx").read_bytes()
        wishes = (inputs_dir / "wishes.xlsx").read_bytes()
        pe_path = inputs_dir / "physical-education.xlsx"
        result = await asyncio.to_thread(
            run_pipeline,
            courses_bytes=courses,
            rooms_bytes=rooms,
            desires_bytes=wishes,
            pe_bytes=pe_path.read_bytes() if pe_path.is_file() else None,
            courses_name=options["courses_name"],
            rooms_name=options["rooms_name"],
            desires_name=options["desires_name"],
            max_time=options["max_time"],
            strategy=options["strategy"],
            parse_room_occupancy=options["parse_room_occupancy"],
            schedule_relpath=options["schedule_relpath"],
            run_dir=run_dir,
            on_status=lambda message: _status_callback(run_id, message),
        )
        meta = result["meta"]
        result_path = Path(result["result_path"]).resolve()
        schedule_path = Path(result["schedule_path"]).resolve()
        data_path = Path(result["data_path"]).resolve()
        if not all(path.is_file() and run_dir in path.parents for path in (result_path, schedule_path, data_path)):
            raise RuntimeError("Pipeline did not produce all expected artifacts inside the run directory")
        (run_dir / "success").write_text("", encoding="utf-8")
        _update_run(
            run_id,
            status="done",
            progress_message="Schedule calculation completed",
            lessons_count=int(meta.get("lessons") or 0),
            warnings_count=int(meta.get("warnings") or 0),
            unplaced_count=int(meta.get("unplaced") or 0),
            errors_count=int(meta.get("errors") or 0),
            solve_time_sec=meta.get("solve_time_sec"),
            data_json_path=str(data_path),
            result_json_path=str(result_path),
            schedule_xlsx_path=str(schedule_path),
            finished_at=_utc_now(),
        )
    except Exception as exc:
        shutil.rmtree(run_dir, ignore_errors=True)
        _update_run(
            run_id,
            status="failed",
            error_message=str(exc),
            progress_message="Schedule calculation failed",
            finished_at=_utc_now(),
        )
        return


class WorkerSettings:
    functions = [run_schedule_job]
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    max_tries = 1
    # Full institute Excel parse plus a 15-minute solve exceeds ARQ's 300s default.
    job_timeout = 3600
    max_jobs = 1

