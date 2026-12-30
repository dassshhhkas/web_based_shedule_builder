from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from backend.app import storage
from backend.app.api import semesters
from backend.app.db import Base, get_db
from backend.app.models import Run, Semester, WishEntry
from backend.app.models_files import StoredFile


@pytest.fixture()
def db_factory(tmp_path: Path):
    db_path = tmp_path / "b1_week2.sqlite3"
    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _record):  # type: ignore[no-untyped-def]
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    yield factory, tmp_path
    engine.dispose()


@pytest.fixture()
def client(db_factory):
    factory, tmp_path = db_factory

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app = FastAPI()
    app.include_router(semesters.router, prefix="/api")
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        test_client.storage_tmp = tmp_path  # type: ignore[attr-defined]
        yield test_client


def test_semester_list_create_and_switch_active(client: TestClient):
    r_a = client.post("/api/semesters", json={"name": "Осень 2026", "make_active": True})
    assert r_a.status_code == 201
    sem_a = r_a.json()
    assert sem_a["is_active"] is True

    r_b = client.post(
        "/api/semesters", json={"name": "Весна 2027", "make_active": False}
    )
    assert r_b.status_code == 201
    sem_b = r_b.json()
    assert sem_b["is_active"] is False

    active = client.get("/api/semesters/active").json()
    assert active["id"] == sem_a["id"]
    assert active["is_active"] is True

    r_switch = client.post(f"/api/semesters/{sem_b['id']}/activate")
    assert r_switch.status_code == 200
    assert r_switch.json()["is_active"] is True

    items = client.get("/api/semesters").json()["items"]
    active_ids = [s["id"] for s in items if s["is_active"]]
    assert active_ids == [sem_b["id"]]

    # Duplicates and empty-after-strip names are rejected.
    assert client.post("/api/semesters", json={"name": "Осень 2026"}).status_code == 409
    assert client.post("/api/semesters", json={"name": "   "}).status_code == 400
    assert client.patch(f"/api/semesters/{sem_a['id']}", json={"name": "  "}).status_code == 400


def test_archive_is_non_destructive_and_preserves_files(
    client: TestClient, db_factory
):
    factory, _ = db_factory
    storage_tmp = client.storage_tmp  # type: ignore[attr-defined]

    sem_a = client.post(
        "/api/semesters", json={"name": "Семестр A", "make_active": True}
    ).json()
    sem_b = client.post(
        "/api/semesters", json={"name": "Семестр B", "make_active": False}
    ).json()

    # Prepare run artifacts on disk + wishes in DB for semester A.
    run = None
    run_dir: Path | None = None
    with factory() as db:
        db.add(
            WishEntry(
                semester_id=sem_a["id"],
                teacher="Иванов И.И.",
                discipline="Математика",
                lesson_type="лекция",
            )
        )
        run = storage.create_run_metadata(
            db,
            semester_id=sem_a["id"],
            courses_name="courses.xlsx",
            rooms_name="rooms.xlsx",
            desires_name="wishes.xlsx",
        )
        run_dir = storage.semester_run_dir(
            sem_a["id"], run.id, base_dir=storage_tmp
        )
        inputs = run_dir / "inputs"
        inputs.mkdir(parents=True, exist_ok=True)
        for fname in ("courses.xlsx", "rooms.xlsx", "wishes.xlsx", "physical-education.xlsx"):
            (inputs / fname).write_bytes(b"dummy-" + fname.encode("ascii"))
        (run_dir / "result.json").write_text('{"schedule": []}', encoding="utf-8")
        (run_dir / "schedule.xlsx").write_bytes(b"xlsx-bytes")
        (run_dir / "data.json").write_text("{}", encoding="utf-8")

        output = {
            "meta": {
                "status": "FEASIBLE",
                "lessons": 10,
                "warnings": 2,
                "unplaced": 3,
                "errors": 0,
                "solve_time_sec": 1.5,
            },
            "run_dir": run_dir,
            "result_path": run_dir / "result.json",
            "schedule_path": run_dir / "schedule.xlsx",
            "data_path": run_dir / "data.json",
        }
        run = storage.apply_pipeline_result(db, run, output)
        assert run.status == "done"
        assert run.is_partial is True
        assert run.unplaced_count == 3
        assert run.semester_id == sem_a["id"]

        before = storage.count_semester_children(db, sem_a["id"])
        assert before["wishes"] == 1
        assert before["runs"] == 1
        assert before["files"] >= 6

    result_file = run_dir / "result.json"
    input_file = run_dir / "inputs" / "courses.xlsx"
    assert result_file.is_file() and input_file.is_file()

    # Archive active semester A -> B becomes active, nothing is deleted.
    r_arch = client.post(f"/api/semesters/{sem_a['id']}/archive")
    assert r_arch.status_code == 200
    archived = r_arch.json()
    assert archived["is_archived"] is True
    assert archived["is_active"] is False

    active = client.get("/api/semesters/active").json()
    assert active["id"] == sem_b["id"]
    assert active["is_active"] is True

    with factory() as db:
        after = storage.count_semester_children(db, sem_a["id"])
        assert after == before

    assert result_file.is_file() and input_file.is_file()

    # Archived semester data is still readable via API and helpers.
    assert client.get(f"/api/semesters/{sem_a['id']}").status_code == 200
    files_resp = client.get(f"/api/semesters/{sem_a['id']}/files")
    assert files_resp.status_code == 200
    body = files_resp.json()
    assert body["total"] >= 6
    assert all(item["semester_id"] == sem_a["id"] for item in body["items"])

    all_items = client.get("/api/semesters").json()["items"]
    assert any(s["id"] == sem_a["id"] for s in all_items)
    non_arch = client.get("/api/semesters", params={"include_archived": False}).json()["items"]
    assert [s["id"] for s in non_arch] == [sem_b["id"]]

    # Archived semester cannot be reactivated directly.
    assert client.post(f"/api/semesters/{sem_a['id']}/activate").status_code == 400
    assert client.patch(f"/api/semesters/{sem_a['id']}", json={"is_active": True}).status_code == 400
    assert (
        client.patch(
            f"/api/semesters/{sem_a['id']}",
            json={"is_active": True, "is_archived": True},
        ).status_code
        == 400
    )

    # Archive remaining semester too -> no active semester (no crash, 404 on /active).
    assert client.post(f"/api/semesters/{sem_b['id']}/archive").status_code == 200
    assert client.get("/api/semesters/active").status_code == 404

    # Archiving again is idempotent and does not delete anything.
    assert client.post(f"/api/semesters/{sem_a['id']}/archive").status_code == 200
    assert result_file.is_file()


def test_semesters_do_not_mix_data(client: TestClient, db_factory):
    factory, _ = db_factory
    sem_a = client.post("/api/semesters", json={"name": "A"}).json()
    sem_b = client.post("/api/semesters", json={"name": "B"}).json()

    with factory() as db:
        run_a = storage.create_run_metadata(db, semester_id=sem_a["id"])
        run_b = storage.create_run_metadata(db, semester_id=sem_b["id"])

        # Explicit semester scoping.
        runs_a, total_a = storage.list_runs_metadata(db, sem_a["id"])
        assert total_a == 1 and [r.id for r in runs_a] == [run_a.id]
        runs_b, total_b = storage.list_runs_metadata(db, sem_b["id"])
        assert total_b == 1 and [r.id for r in runs_b] == [run_b.id]

        # Cross-semester lookup is rejected as not found.
        with pytest.raises(storage.RunNotFoundError):
            storage.get_run_metadata(db, run_b.id, semester_id=sem_a["id"])

        # Cannot move a run to another semester via metadata update.
        with pytest.raises(storage.SemesterValidationError):
            storage.update_run_metadata(db, run_a.id, semester_id=sem_b["id"])
        db.rollback()

        # Cannot attach a file from semester B's run to semester A metadata.
        with pytest.raises(storage.SemesterValidationError):
            storage.record_file(
                db,
                semester_id=sem_a["id"],
                run_id=run_b.id,
                kind="courses",
                stored_path="somewhere/courses.xlsx",
            )
        db.rollback()

        f_a = storage.record_file(
            db, semester_id=sem_a["id"], kind="courses", stored_path="a/courses.xlsx"
        )
        f_b = storage.record_file(
            db, semester_id=sem_b["id"], kind="courses", stored_path="b/courses.xlsx"
        )
        db.commit()
        assert f_a.semester_id == sem_a["id"] and f_b.semester_id == sem_b["id"]

        listed_a, total_la = storage.list_files(db, sem_a["id"])
        assert total_la == 1 and [f.id for f in listed_a] == [f_a.id]

        # Status updates work and never change semester_id.
        updated = storage.update_run_metadata(
            db, run_a.id, status="running", progress_message="запуск"
        )
        assert updated.status == "running" and updated.started_at is not None
        assert updated.semester_id == sem_a["id"]

        # API endpoint also returns strictly per-semester files.
        api_files_a = client.get(f"/api/semesters/{sem_a['id']}/files").json()["items"]
        assert [f["id"] for f in api_files_a] == [f_a.id]

        # resolve_semester defaults to active, but never silently swaps IDs.
        active_sem = storage.resolve_semester(db, None)
        active_from_api = client.get("/api/semesters/active").json()["id"]
        assert active_sem.id == active_from_api == sem_b["id"]
        assert storage.resolve_semester(db, sem_b["id"]).id == sem_b["id"]
        assert storage.resolve_semester(db, sem_a["id"]).id == sem_a["id"]


def test_semester_run_dir_isolated_and_safe_paths(tmp_path: Path):
    d_a = storage.semester_run_dir("semA", "run1", base_dir=tmp_path)
    d_b = storage.semester_run_dir("semB", "run1", base_dir=tmp_path)
    assert d_a != d_b
    assert "semA" in d_a.parts and "semB" in d_b.parts

    with pytest.raises(storage.SemesterValidationError):
        storage.semester_storage_dir("../escape", base_dir=tmp_path)


def test_main_app_registers_stored_files_table():
    # Ensures zero changes to main.py are needed for table creation on startup.
    from backend.app.main import app
    from backend.app.db import Base

    assert "stored_files" in Base.metadata.tables
    schema = app.openapi()
    assert "/api/semesters/{semester_id}/archive" in schema["paths"]
    assert "/api/semesters/{semester_id}/files" in schema["paths"]
