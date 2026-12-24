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


def test_create_run_worker_artifacts_and_downloads(api_client, monkeypatch):
    client, sessions = api_client

    async def fake_pool(_redis_settings):
        return InlineQueue()

    def fake_pipeline(**kwargs):
        run_dir = kwargs["run_dir"]
        (run_dir / "data.json").write_text("{}", encoding="utf-8")
        result_path = run_dir / "result.json"
        result_path.write_text(json.dumps({"schedule": []}), encoding="utf-8")
        schedule_path = run_dir / kwargs["schedule_relpath"]
        schedule_path.parent.mkdir(parents=True, exist_ok=True)
        schedule_path.write_bytes(b"xlsx")
        return {
            "meta": {"lessons": 2, "warnings": 1, "unplaced": 0, "errors": 0, "solve_time_sec": 0.25},
            "data_path": run_dir / "data.json",
            "result_path": result_path,
            "schedule_path": schedule_path,
        }

    monkeypatch.setattr("backend.app.api.runs.create_pool", fake_pool)
    monkeypatch.setattr("backend.app.worker.run_pipeline", fake_pipeline)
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
        assert run.lessons_count == 2
        assert run.schedule_xlsx_path
        assert run.schedule_xlsx_path.endswith("custom.xlsx")
        run_dir = Path(run.run_dir)
    assert (run_dir / "success").is_file()
    assert client.get(f"/api/runs/{run_id}/status").json()["status"] == "done"
    assert client.get(f"/api/runs/{run_id}/artifacts/result.json").status_code == 200
    assert client.get(f"/api/runs/{run_id}/artifacts/schedule.xlsx").content == b"xlsx"
    assert client.get("/api/runs?semester_id=semester-1").json()["total"] == 1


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
        run = Run(id="run-failure", semester_id="semester-1", run_dir=str(run_dir))
        db.add(run)
        db.commit()

    monkeypatch.setattr("backend.app.worker.run_pipeline", lambda **_kwargs: (_ for _ in ()).throw(ValueError("bad input")))
    import asyncio

    asyncio.run(run_schedule_job({}, "run-failure"))
    with sessions() as db:
        run = db.get(Run, "run-failure")
        assert run.status == "failed"
        assert run.error_message == "bad input"
        assert not run_dir.exists()
