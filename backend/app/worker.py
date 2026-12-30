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

SUCCESS_STATUSES = {"SUCCESS", "SUCCESS_WITH_WARNINGS"}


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


def _solver_failure_message(result_payload: dict[str, Any], solver_status: str) -> str:
    message = result_payload.get("message")
    if isinstance(message, str) and message.strip():
        return message.strip()
    for error in result_payload.get("errors") or []:
        if isinstance(error, dict):
            text = error.get("message")
            if isinstance(text, str) and text.strip():
                return text.strip()
    return f"Schedule calculation failed: {solver_status or 'unknown status'}"


def _fail_run(run_id: str, run_dir: Path, error_message: str, **counters: Any) -> None:
    shutil.rmtree(run_dir, ignore_errors=True)
    _update_run(
        run_id,
        status="failed",
        error_message=error_message,
        progress_message="Schedule calculation failed",
        is_partial=False,
        data_json_path=None,
        result_json_path=None,
        schedule_xlsx_path=None,
        finished_at=_utc_now(),
        **counters,
    )


def _prepare_run(run_id: str) -> tuple[Path, dict[str, Any]] | None:
    with SessionLocal() as db:
        run = db.get(Run, run_id)
        if run is None:
            return None
        if not run.run_dir:
            run.status = "failed"
            run.error_message = "Run directory is missing"
            run.finished_at = _utc_now()
            db.commit()
            return None
        run_dir = Path(run.run_dir).resolve()
        runs_root = (settings.storage_dir / "runs").resolve()
        if runs_root not in run_dir.parents:
            run.status = "failed"
            run.error_message = "Run directory is outside the configured storage directory"
            run.finished_at = _utc_now()
            db.commit()
            return None
        run.status = "running"
        run.started_at = _utc_now()
        run.error_message = None
        run.progress_message = "Starting schedule calculation"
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
        db.commit()
        return run_dir, options


def _pipeline_inputs(run_dir: Path) -> dict[str, Any]:
    inputs_dir = run_dir / "inputs"
    pe_path = inputs_dir / "physical-education.xlsx"
    return {
        "courses_bytes": (inputs_dir / "courses.xlsx").read_bytes(),
        "rooms_bytes": (inputs_dir / "rooms.xlsx").read_bytes(),
        "desires_bytes": (inputs_dir / "wishes.xlsx").read_bytes(),
        "pe_bytes": pe_path.read_bytes() if pe_path.is_file() else None,
    }


def _validate_artifacts(run_dir: Path, result: dict[str, Any]) -> tuple[Path, Path, Path]:
    result_path = Path(result["result_path"]).resolve()
    schedule_path = Path(result["schedule_path"]).resolve()
    data_path = Path(result["data_path"]).resolve()
    if not all(path.is_file() and run_dir in path.parents for path in (result_path, schedule_path, data_path)):
        raise RuntimeError("Pipeline did not produce all expected artifacts inside the run directory")
    return result_path, schedule_path, data_path


def _finish_run(run_id: str, run_dir: Path, result: dict[str, Any]) -> None:
    meta = result["meta"]
    result_payload = result.get("result") or {}
    solver_status = str(meta.get("status") or result_payload.get("status") or "")
    if solver_status not in SUCCESS_STATUSES:
        _fail_run(
            run_id,
            run_dir,
            _solver_failure_message(result_payload, solver_status),
            lessons_count=int(meta.get("lessons") or 0),
            warnings_count=int(meta.get("warnings") or 0),
            unplaced_count=int(meta.get("unplaced") or 0),
            errors_count=int(meta.get("errors") or len(result_payload.get("errors") or []) or 1),
            solve_time_sec=meta.get("solve_time_sec"),
        )
        return

    result_path, schedule_path, data_path = _validate_artifacts(run_dir, result)
    unplaced_count = int(meta.get("unplaced") or 0)
    (run_dir / "success").write_text("", encoding="utf-8")
    _update_run(
        run_id,
        status="done",
        progress_message="Schedule calculation completed",
        error_message=None,
        lessons_count=int(meta.get("lessons") or 0),
        warnings_count=int(meta.get("warnings") or 0),
        unplaced_count=unplaced_count,
        errors_count=int(meta.get("errors") or 0),
        solve_time_sec=meta.get("solve_time_sec"),
        is_partial=unplaced_count > 0,
        data_json_path=str(data_path),
        result_json_path=str(result_path),
        schedule_xlsx_path=str(schedule_path),
        finished_at=_utc_now(),
    )


async def run_schedule_job(ctx: dict[str, Any], run_id: str) -> None:
    del ctx
    prepared = _prepare_run(run_id)
    if prepared is None:
        return
    run_dir, options = prepared
    try:
        result = await asyncio.to_thread(
            run_pipeline,
            **_pipeline_inputs(run_dir),
            **options,
            run_dir=run_dir,
            on_status=lambda message: _update_run(run_id, progress_message=message),
        )
        _finish_run(run_id, run_dir, result)
    except Exception as exc:
        _fail_run(run_id, run_dir, str(exc))


class WorkerSettings:
    functions = [run_schedule_job]
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    max_tries = 1
    job_timeout = 3600
    max_jobs = 1
