"""API каталога, чтения анкет и импорта весеннего Excel."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.db import Base, get_db
from backend.app.main import app
from backend.app.models import Semester, WishEntry
from backend.app.wishes_import import bootstrap_spring_wishes, import_wish_entries, load_spring_entries


SPRING_XLSX = Path("seed-data/semester-2026-27/wishes/teacher-wishes-spring.xlsx")


def _client(tmp_path, monkeypatch):
    db_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(db_engine)
    sessions = sessionmaker(bind=db_engine, autoflush=False, autocommit=False)
    with sessions() as db:
        db.add(Semester(id="semester-1", name="Test semester", is_active=True))
        db.commit()

    def override_db():
        db = sessions()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    monkeypatch.setattr("backend.app.main.SessionLocal", sessions)
    monkeypatch.setattr("backend.app.db.SessionLocal", sessions)
    return TestClient(app), sessions, db_engine


def test_catalog_and_spring_import_make_questionnaires_readable(tmp_path, monkeypatch):
    client, sessions, db_engine = _client(tmp_path, monkeypatch)
    try:
        with client:
            catalog = client.get("/api/catalog", params={"semester_id": "semester-1"})
            assert catalog.status_code == 200, catalog.text
            payload = catalog.json()
            assert payload["teachers"]
            assert "лекция" in payload["lesson_types"]

            empty = client.get("/api/wishes", params={"semester_id": "semester-1"})
            assert empty.status_code == 200
            # Startup bootstrap fills the active semester from the seed workbook.
            assert empty.json()["total"] > 0

            listed = empty.json()["items"]
            sample = listed[0]
            fetched = client.get(f"/api/wishes/{sample['id']}")
            assert fetched.status_code == 200
            body = fetched.json()
            assert body["teacher"] == sample["teacher"]
            assert body["discipline"] == sample["discipline"]
            assert body["lesson_type"] == sample["lesson_type"]
            assert body["source"] == "import"
            assert isinstance(body["grid"], dict)

            catalog_after = client.get("/api/catalog", params={"semester_id": "semester-1"}).json()
            teachers = {item["teacher"]: item["disciplines"] for item in catalog_after["teachers"]}
            assert sample["teacher"] in teachers
            assert teachers[sample["teacher"]] == sorted(
                {
                    item["discipline"]
                    for item in listed
                    if item["teacher"] == sample["teacher"] and item["discipline"]
                },
                key=str.casefold,
            )
    finally:
        app.dependency_overrides.clear()
        db_engine.dispose()


def test_import_keeps_parser_identity_fields(tmp_path, monkeypatch):
    client, sessions, db_engine = _client(tmp_path, monkeypatch)
    try:
        entries = load_spring_entries(SPRING_XLSX)
        assert entries
        sample = entries[0]
        assert sample["teacher"]
        assert sample["discipline"]
        assert sample["lesson_type"]
        assert "grid" in sample

        with sessions() as db:
            db.query(WishEntry).delete()
            db.commit()
            imported = import_wish_entries(db, "semester-1", entries[:3])
            assert len(imported) == 3
            stored = db.scalar(select(WishEntry).where(WishEntry.teacher == sample["teacher"]))
            assert stored is not None
            assert stored.discipline == sample["discipline"]
            assert stored.lesson_type == sample["lesson_type"]
            assert stored.source == "import"
    finally:
        app.dependency_overrides.clear()
        db_engine.dispose()


def test_bootstrap_skips_semester_that_already_has_wishes(tmp_path, monkeypatch):
    client, sessions, db_engine = _client(tmp_path, monkeypatch)
    try:
        with client:
            with sessions() as db:
                imported = bootstrap_spring_wishes(db)
                first = db.scalar(select(func.count()).select_from(WishEntry)) or 0
                assert imported > 0 or first > 0
                assert first > 0
                again = bootstrap_spring_wishes(db)
                assert again == 0
                second = db.scalar(select(func.count()).select_from(WishEntry)) or 0
                assert second == first
    finally:
        app.dependency_overrides.clear()
        db_engine.dispose()
