"""API чтения сетки, непоставленных занятий и единых идентификаторов."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.db import Base, get_db
from backend.app.main import app
from backend.app.models import Run, Semester
from exporter import export_result


def test_board_keeps_json_instance_ids_and_export_stays_readable(tmp_path, monkeypatch, sample_result_with_warnings):
    db_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(db_engine)
    sessions = sessionmaker(bind=db_engine, autoflush=False, autocommit=False)
    result_path = tmp_path / "result.json"
    result_path.write_text(json.dumps(sample_result_with_warnings, ensure_ascii=False), encoding="utf-8")
    schedule_path = tmp_path / "schedule.xlsx"
    export_result(
        sample_result_with_warnings,
        schedule_path,
        {
            "groups": [{"id": "G1", "size": 25}, {"id": "G2", "size": 25}],
            "time_slots": [{"id": 1, "day": "Понедельник", "slot_index": 1, "time": "08:30-10:00"}],
            "courses": [
                {"id": "c2", "discipline": "Иностранный язык", "lesson_type": "практика"},
                {"id": "c4", "discipline": "Русский язык", "lesson_type": "лекция"},
            ],
            "config": {"semester_weeks": 16},
        },
    )

    with sessions() as db:
        db.add(Semester(id="semester-1", name="Test semester", is_active=True))
        db.add(
            Run(
                id="run-1",
                semester_id="semester-1",
                status="done",
                run_dir=str(tmp_path),
                result_json_path=str(result_path),
                schedule_xlsx_path=str(schedule_path),
            )
        )
        db.commit()

    def override_db():
        db = sessions()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    monkeypatch.setattr("backend.app.main.SessionLocal", sessions)
    try:
        with TestClient(app) as client:
            board = client.get("/api/board/run-1")
            assert board.status_code == 200, board.text
            payload = board.json()
            lesson_ids = {item["instance_id"] for item in payload["lessons"]}
            assert "c2_i1" in lesson_ids
            unplaced = payload["unplaced"]
            assert unplaced
            assert unplaced[0]["instance_id"] == "c4_i1"
            assert unplaced[0]["entity_ids"][0] == "c4_i1"
            assert "c4_i1" not in lesson_ids
            conflict_ids = {item["instance_id"] for item in payload["conflicts"]}
            assert conflict_ids <= lesson_ids

            listed = client.get("/api/board/run-1/unplaced")
            assert listed.status_code == 200
            assert listed.json()["unplaced"][0]["instance_id"] == "c4_i1"

        workbook = load_workbook(schedule_path)
        unplaced_sheet = workbook["Непоставленные"]
        headers = [cell.value for cell in unplaced_sheet[1]]
        assert headers == ["Занятие", "Группы", "Студентов", "Почему не встало", "Что проверить"]
        assert "Русский язык" in str(unplaced_sheet["A2"].value)
        json_ids = {
            sample_result_with_warnings["schedule"][0]["instance_id"],
            sample_result_with_warnings["warnings"][0]["entity_ids"][0],
        }
        assert json_ids == {"c2_i1", "c4_i1"}
    finally:
        app.dependency_overrides.clear()
        db_engine.dispose()
