from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.db import Base, get_db
from backend.app.main import app
from backend.app.models import Run, Semester


@pytest.fixture
def api_client(tmp_path, monkeypatch):
    db_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(db_engine)
    test_sessions = sessionmaker(bind=db_engine, autoflush=False, autocommit=False)
    with test_sessions() as db:
        db.add(Semester(id="semester-1", name="Test semester", is_active=True))
        db.commit()

    def override_db():
        db = test_sessions()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    monkeypatch.setattr("backend.app.worker.SessionLocal", test_sessions)
    monkeypatch.setattr("backend.app.api.runs.settings.storage_dir", tmp_path / "storage")
    with TestClient(app) as client:
        yield client, test_sessions
    app.dependency_overrides.clear()
    Base.metadata.drop_all(db_engine)
    db_engine.dispose()


class InlineQueue:
    async def enqueue_job(self, _name: str, run_id: str):
        from backend.app.worker import run_schedule_job

        await run_schedule_job({}, run_id)

    async def aclose(self):
        return None


def _make_fake_pipeline(
    *,
    status: str = "SUCCESS",
    lessons: int = 2,
    warnings: int = 0,
    unplaced: int = 0,
    errors: int = 0,
    solve_time_sec: float = 0.25,
    message: str | None = None,
):
    def fake_pipeline(**kwargs):
        run_dir = kwargs["run_dir"]
        (run_dir / "data.json").write_text("{}", encoding="utf-8")
        result_payload = {
            "status": status,
            "schedule": [],
            "errors": [],
            "warnings": [],
            "unplaced": [{"instance_id": f"unplaced-{index}"} for index in range(unplaced)],
        }
        if errors:
            failure_message = message or "Нет решения"
            result_payload["errors"] = [{"code": "SOLVER_ERROR", "message": failure_message}]
            result_payload["message"] = failure_message
        result_path = run_dir / "result.json"
        result_path.write_text(json.dumps(result_payload, ensure_ascii=False), encoding="utf-8")
        schedule_path = run_dir / kwargs["schedule_relpath"]
        schedule_path.parent.mkdir(parents=True, exist_ok=True)
        schedule_path.write_bytes(b"xlsx")
        return {
            "meta": {
                "status": status,
                "lessons": lessons,
                "warnings": warnings,
                "unplaced": unplaced,
                "errors": errors,
                "solve_time_sec": solve_time_sec,
            },
            "result": result_payload,
            "data_path": run_dir / "data.json",
            "result_path": result_path,
            "schedule_path": schedule_path,
        }

    return fake_pipeline


def _upload_files():
    return {
        "courses_file": ("courses.xlsx", b"courses"),
        "rooms_file": ("rooms.xlsx", b"rooms"),
        "wishes_file": ("wishes.xlsx", b"wishes"),
    }


def test_create_run_worker_artifacts_and_downloads(api_client, monkeypatch):
    client, sessions = api_client

    async def fake_pool(_redis_settings):
        return InlineQueue()

    monkeypatch.setattr("backend.app.api.runs.create_pool", fake_pool)
    monkeypatch.setattr(
        "backend.app.worker.run_pipeline",
        _make_fake_pipeline(status="SUCCESS", lessons=2, warnings=1),
    )
    response = client.post(
        "/api/runs",
        data={"semester_id": "semester-1", "strategy": "two_phase", "schedule_path": "exports/custom.xlsx"},
        files={
            "courses_file": ("courses.xlsx", b"courses"),
            "rooms_file": ("rooms.xlsx", b"rooms"),
            "wishes_file": ("wishes.xlsx", b"wishes"),
        },
    )
    assert response.status_code == 201, response.text
    run_id = response.json()["run_id"]
    with sessions() as db:
        run = db.get(Run, run_id)
        assert run is not None
        assert run.status == "done"
        assert run.is_partial is False
        assert run.lessons_count == 2
        assert run.schedule_xlsx_path
        assert run.schedule_xlsx_path.endswith("custom.xlsx")
        run_dir = Path(run.run_dir)
    assert (run_dir / "success").is_file()
    assert client.get(f"/api/runs/{run_id}/status").json()["status"] == "done"
    assert client.get(f"/api/runs/{run_id}/artifacts/result.json").status_code == 200
    assert client.get(f"/api/runs/{run_id}/artifacts/schedule.xlsx").content == b"xlsx"
    assert client.get("/api/runs?semester_id=semester-1").json()["total"] == 1


def test_partial_run_is_done_and_keeps_unplaced_artifacts(api_client, monkeypatch):
    client, sessions = api_client

    async def fake_pool(_redis_settings):
        return InlineQueue()

    monkeypatch.setattr("backend.app.api.runs.create_pool", fake_pool)
    monkeypatch.setattr(
        "backend.app.worker.run_pipeline",
        _make_fake_pipeline(status="SUCCESS_WITH_WARNINGS", lessons=3, warnings=5, unplaced=2),
    )
    response = client.post(
        "/api/runs",
        data={"semester_id": "semester-1"},
        files=_upload_files(),
    )
    assert response.status_code == 201, response.text
    run_id = response.json()["run_id"]

    with sessions() as db:
        run = db.get(Run, run_id)
        assert run is not None
        assert run.status == "done"
        assert run.is_partial is True
        assert run.unplaced_count == 2
        assert run.error_message is None
        assert (Path(run.run_dir) / "success").is_file()

    status_payload = client.get(f"/api/runs/{run_id}/status").json()
    assert status_payload["status"] == "done"
    assert status_payload["is_partial"] is True
    assert status_payload["unplaced_count"] == 2
    result_response = client.get(f"/api/runs/{run_id}/artifacts/result.json")
    assert result_response.status_code == 200
    assert len(result_response.json()["unplaced"]) == 2
    assert client.get(f"/api/runs/{run_id}/artifacts/schedule.xlsx").status_code == 200


def test_soft_warnings_without_unplaced_are_not_partial(api_client, monkeypatch):
    client, sessions = api_client

    async def fake_pool(_redis_settings):
        return InlineQueue()

    monkeypatch.setattr("backend.app.api.runs.create_pool", fake_pool)
    monkeypatch.setattr(
        "backend.app.worker.run_pipeline",
        _make_fake_pipeline(status="SUCCESS_WITH_WARNINGS", lessons=2, warnings=3, unplaced=0),
    )
    response = client.post(
        "/api/runs",
        data={"semester_id": "semester-1"},
        files=_upload_files(),
    )
    assert response.status_code == 201, response.text
    run_id = response.json()["run_id"]

    with sessions() as db:
        run = db.get(Run, run_id)
        assert run is not None
        assert run.status == "done"
        assert run.is_partial is False
        assert run.unplaced_count == 0
        assert run.warnings_count == 3
        assert run.error_message is None


@pytest.mark.parametrize("solver_status", ["ERROR", "NO_SOLUTION"])
def test_solver_error_marks_run_failed_and_removes_artifacts(
    api_client, monkeypatch, solver_status
):
    client, sessions = api_client

    async def fake_pool(_redis_settings):
        return InlineQueue()

    monkeypatch.setattr("backend.app.api.runs.create_pool", fake_pool)
    monkeypatch.setattr(
        "backend.app.worker.run_pipeline",
        _make_fake_pipeline(
            status=solver_status,
            lessons=0,
            warnings=2,
            errors=1,
            message="Нет подходящего решения",
        ),
    )
    response = client.post(
        "/api/runs",
        data={"semester_id": "semester-1"},
        files=_upload_files(),
    )
    assert response.status_code == 201, response.text
    run_id = response.json()["run_id"]

    with sessions() as db:
        run = db.get(Run, run_id)
        assert run is not None
        assert run.status == "failed"
        assert run.error_message == "Нет подходящего решения"
        assert run.errors_count == 1
        assert run.is_partial is False
        assert run.finished_at is not None
        assert run.data_json_path is None
        assert run.result_json_path is None
        assert run.schedule_xlsx_path is None
        assert not Path(run.run_dir).exists()

    assert client.get("/api/semesters/semester-1/files").json()["total"] == 0
    assert client.get(f"/api/runs/{run_id}/status").json()["status"] == "failed"
    assert client.get(f"/api/runs/{run_id}/artifacts/result.json").status_code == 404
    assert client.get(f"/api/runs/{run_id}/artifacts/schedule.xlsx").status_code == 404


def test_worker_reports_running_status_and_progress(api_client, monkeypatch, tmp_path):
    _, sessions = api_client
    from backend.app.worker import run_schedule_job

    with sessions() as db:
        run_dir = tmp_path / "storage" / "runs" / "run-progress"
        (run_dir / "inputs").mkdir(parents=True)
        (run_dir / "inputs" / "courses.xlsx").write_bytes(b"courses")
        (run_dir / "inputs" / "rooms.xlsx").write_bytes(b"rooms")
        (run_dir / "inputs" / "wishes.xlsx").write_bytes(b"wishes")
        db.add(Run(id="run-progress", semester_id="semester-1", run_dir=str(run_dir)))
        db.commit()

    base_pipeline = _make_fake_pipeline(status="SUCCESS")
    observed = []

    def fake_pipeline(**kwargs):
        for message in ("Парсинг Excel…", "Экспорт Excel…"):
            kwargs["on_status"](message)
            with sessions() as db:
                run = db.get(Run, "run-progress")
                observed.append((run.status, run.progress_message, run.started_at))
        return base_pipeline(**kwargs)

    monkeypatch.setattr("backend.app.worker.run_pipeline", fake_pipeline)
    import asyncio

    asyncio.run(run_schedule_job({}, "run-progress"))

    assert [(status, message) for status, message, _ in observed] == [
        ("running", "Парсинг Excel…"),
        ("running", "Экспорт Excel…"),
    ]
    assert all(started_at is not None for _, _, started_at in observed)
    with sessions() as db:
        run = db.get(Run, "run-progress")
        assert run.status == "done"
        assert run.progress_message == "Schedule calculation completed"
        assert run.is_partial is False


def test_create_run_rejects_unknown_semester(api_client):
    client, _ = api_client
    response = client.post(
        "/api/runs",
        data={"semester_id": "missing"},
        files={
            "courses_file": ("courses.xlsx", b"courses"),
            "rooms_file": ("rooms.xlsx", b"rooms"),
            "wishes_file": ("wishes.xlsx", b"wishes"),
        },
    )
    assert response.status_code == 404


def test_unknown_run_endpoints_return_404(api_client):
    client, _ = api_client
    assert client.get("/api/runs/missing").status_code == 404
    assert client.get("/api/runs/missing/status").status_code == 404
    assert client.get("/api/runs/missing/artifacts/result.json").status_code == 404


def test_create_run_rejects_schedule_path_outside_run_directory(api_client):
    client, _ = api_client
    response = client.post(
        "/api/runs",
        data={"semester_id": "semester-1", "schedule_path": "../outside.xlsx"},
        files={
            "courses_file": ("courses.xlsx", b"courses"),
            "rooms_file": ("rooms.xlsx", b"rooms"),
            "wishes_file": ("wishes.xlsx", b"wishes"),
        },
    )
    assert response.status_code == 400


def test_enqueue_failure_marks_run_failed_and_removes_directory(api_client, monkeypatch):
    client, sessions = api_client

    class FailedQueue:
        async def enqueue_job(self, *_args):
            raise ConnectionError("redis unavailable")

        async def aclose(self):
            return None

    async def failed_pool(_redis_settings):
        return FailedQueue()

    monkeypatch.setattr("backend.app.api.runs.create_pool", failed_pool)
    response = client.post(
        "/api/runs",
        data={"semester_id": "semester-1"},
        files={
            "courses_file": ("courses.xlsx", b"courses"),
            "rooms_file": ("rooms.xlsx", b"rooms"),
            "wishes_file": ("wishes.xlsx", b"wishes"),
        },
    )
    assert response.status_code == 503
    assert client.get("/api/semesters/semester-1/files").json()["total"] == 0
    with sessions() as db:
        run = db.scalar(select(Run).order_by(Run.created_at.desc()))
        assert run is not None
        assert run.status == "failed"
        assert "redis unavailable" in run.error_message
        assert not Path(run.run_dir).exists()


def test_worker_failure_marks_failed_and_removes_directory(api_client, monkeypatch, tmp_path):
    _, sessions = api_client
    from backend.app.worker import run_schedule_job

    with sessions() as db:
        run_dir = tmp_path / "storage" / "runs" / "run-failure"
        (run_dir / "inputs").mkdir(parents=True)
        (run_dir / "inputs" / "courses.xlsx").write_bytes(b"courses")
        (run_dir / "inputs" / "rooms.xlsx").write_bytes(b"rooms")
        (run_dir / "inputs" / "wishes.xlsx").write_bytes(b"wishes")
        run = Run(
            id="run-failure",
            semester_id="semester-1",
            run_dir=str(run_dir),
            data_json_path=str(run_dir / "data.json"),
            result_json_path=str(run_dir / "result.json"),
            schedule_xlsx_path=str(run_dir / "schedule.xlsx"),
        )
        db.add(run)
        db.commit()

    monkeypatch.setattr("backend.app.worker.run_pipeline", lambda **_kwargs: (_ for _ in ()).throw(ValueError("bad input")))
    import asyncio

    asyncio.run(run_schedule_job({}, "run-failure"))
    with sessions() as db:
        run = db.get(Run, "run-failure")
        assert run.status == "failed"
        assert run.error_message == "bad input"
        assert run.is_partial is False
        assert run.data_json_path is None
        assert run.result_json_path is None
        assert run.schedule_xlsx_path is None
        assert not run_dir.exists()


def test_semester_snapshot_and_run_file_registry(api_client, monkeypatch):
    from openpyxl import load_workbook

    client, sessions = api_client

    async def pool(_settings):
        return InlineQueue()

    monkeypatch.setattr("backend.app.api.runs.create_pool", pool)
    monkeypatch.setattr("backend.app.worker.run_pipeline", _make_fake_pipeline())
    data = {"semester_id": "semester-1", "use_semester_wishes": "true"}
    files = _upload_files()
    assert client.post("/api/runs", data=data, files=files).status_code == 422
    del files["wishes_file"]
    assert client.post("/api/runs", data=data, files=files).status_code == 422
    with sessions() as db:
        db.add(Semester(id="other", name="Other semester"))
        db.commit()
    for semester, teacher in (("other", "Другой А.А."), ("semester-1", "Тестов Б.Б.")):
        response = client.post("/api/wishes", json={
            "semester_id": semester, "teacher": teacher, "discipline": "Физика",
            "lesson_type": "лекция", "notes": "Проверка экспорта",
        })
        assert response.status_code == 201, response.text
    response = client.post("/api/runs", data=data, files=files)
    assert response.status_code == 201, response.text
    run_id = response.json()["run_id"]
    rows = client.get("/api/semesters/semester-1/files", params={"run_id": run_id}).json()["items"]
    by_kind = {item["kind"]: item for item in rows}
    assert len(rows) == 6
    assert set(by_kind) == {"courses", "rooms", "wishes", "data_json", "result_json", "schedule_xlsx"}
    for row in rows:
        assert row["size_bytes"] == Path(row["stored_path"]).stat().st_size
    book = load_workbook(by_kind["wishes"]["stored_path"], read_only=True)
    assert [r[0] for r in book["Анкета"].iter_rows(min_row=2, values_only=True)] == ["Тестов Б.Б."]
    book.close()
    assert client.get("/api/semesters/other/files").json()["total"] == 0
