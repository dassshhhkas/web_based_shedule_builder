"""Ручная доводка доски: проверка, размещение и перенос занятий (Backend 4, неделя 2)."""

from __future__ import annotations

import json
from io import BytesIO
from contextlib import contextmanager
from typing import Any

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.db import Base, get_db
from backend.app.main import app
from backend.app.models import Run, Semester

DAYS = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота"]
SLOT_TIMES = ["09:00-10:35", "10:50-12:25", "13:10-14:45", "15:00-16:35", "16:50-18:25", "18:40-20:15"]
ALL_WEEKS = list(range(1, 17))


def _time_slots() -> list[dict[str, Any]]:
    return [
        {"id": day_index * 6 + slot, "day": day, "slot_index": slot, "time": SLOT_TIMES[slot - 1]}
        for day_index, day in enumerate(DAYS)
        for slot in range(1, 7)
    ]


def _lesson(
    instance_id: str,
    *,
    teacher_ids: list[str],
    group_ids: list[str],
    room_id: str | None,
    day: str = "Понедельник",
    slot_index: int = 1,
    duration_slots: int = 1,
    weeks: list[int] | None = None,
    venue_type: str = "room",
    needs_physical_room: bool = True,
) -> dict[str, Any]:
    weeks = list(ALL_WEEKS if weeks is None else weeks)
    slot_end = slot_index + duration_slots - 1
    return {
        "instance_id": instance_id,
        "course_id": f"course-{instance_id}",
        "course_name": f"Курс {instance_id}",
        "teacher_ids": list(teacher_ids),
        "teacher_id": teacher_ids[0] if teacher_ids else None,
        "group_ids": list(group_ids),
        "room_id": room_id,
        "day": day,
        "slot_index": slot_index,
        "slot_index_start": slot_index,
        "slot_index_end": slot_end,
        "duration_slots": duration_slots,
        "timeslots_ids": [],
        "weeks": weeks,
        "week_pattern": {"type": "all"},
        "venue_type": venue_type,
        "needs_physical_room": needs_physical_room,
    }


def _source(
    *,
    duration_slots: int = 1,
    week_pattern: str = "all",
    teacher_ids: tuple[str, ...] = ("T9",),
    group_ids: tuple[str, ...] = ("G9",),
    venue_type: str = "room",
    needs_physical_room: bool = True,
) -> dict[str, Any]:
    return {
        "config": {"semester_weeks": 16},
        "time_slots": _time_slots(),
        "rooms": [{"id": "R1", "capacity": 30}, {"id": "R2", "capacity": 30}, {"id": "R3", "capacity": 30}],
        "groups": [{"id": group_id, "size": 20} for group_id in group_ids],
        "courses": [
            {
                "id": "c9",
                "discipline": "Химия",
                "lesson_type": "практика",
                "teacher_ids": list(teacher_ids),
                "group_ids": list(group_ids),
                "duration_slots": duration_slots,
                "week_pattern": week_pattern,
                "venue_type": venue_type,
                "needs_physical_room": needs_physical_room,
                "instances": [
                    {
                        "id": "c9_i1",
                        "course_id": "c9",
                        "name": "Химия (практика)",
                        "lesson_type": "практика",
                        "lesson_kind": "single",
                        "teacher_ids": list(teacher_ids),
                        "group_ids": list(group_ids),
                        "students_needed": 20,
                        "subgroup_index": 1,
                        "subgroup_count": 1,
                        "requirements": [],
                        "venue_type": venue_type,
                        "needs_physical_room": needs_physical_room,
                        "duration_slots": duration_slots,
                        "week_pattern": week_pattern,
                    }
                ],
            }
        ],
    }


def _unplaced_item(*, teacher_ids: tuple[str, ...] = ("T9",), group_ids: tuple[str, ...] = ("G9",)) -> dict[str, Any]:
    return {
        "code": "UNPLACEABLE_INSTANCE_DROPPED",
        "message": "Не удалось поставить занятие",
        "course_id": "c9",
        "entity_ids": ["c9_i1"],
        "name": "Химия (практика)",
        "group_ids": list(group_ids),
        "students_needed": 20,
        "requirements": [],
        "cause_code": "NO_FEASIBLE_SLOT_OR_ROOM",
    }


def _result(schedule: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "status": "SUCCESS_WITH_WARNINGS",
        "errors": [],
        "schedule": list(schedule or []),
        "warnings": [],
        "warning_groups": {"unplaced": [], "soft": [], "other": []},
        "unplaced": [],
        "reserved_events": [],
        "meta": {},
    }


def _add_unplaced(result: dict[str, Any], item: dict[str, Any], *, soft: list[dict[str, Any]] | None = None) -> None:
    result["unplaced"].append(item)
    result["warning_groups"]["unplaced"].append(dict(item))
    result["warnings"].append(dict(item))
    for warning in soft or []:
        result["warnings"].append(dict(warning))
        result["warning_groups"]["soft"].append(dict(warning))


@contextmanager
def _api(tmp_path, monkeypatch, result: dict[str, Any], source: dict[str, Any] | None):
    result_path = tmp_path / "result.json"
    result_path.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    data_path = None
    if source is not None:
        data_path = tmp_path / "data.json"
        data_path.write_text(json.dumps(source, ensure_ascii=False), encoding="utf-8")

    db_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(db_engine)
    sessions = sessionmaker(bind=db_engine, autoflush=False, autocommit=False)
    with sessions() as db:
        db.add(Semester(id="semester-1", name="Test semester", is_active=True))
        db.add(
            Run(
                id="run-1",
                semester_id="semester-1",
                status="done",
                run_dir=str(tmp_path),
                data_json_path=str(data_path) if data_path else None,
                result_json_path=str(result_path),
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
            yield client, result_path
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(db_engine)
        db_engine.dispose()


def test_check_reports_group_teacher_and_room_conflicts(tmp_path, monkeypatch):
    scheduled = [
        _lesson("l1", teacher_ids=["T1"], group_ids=["G1"], room_id="R1", slot_index=1),
        _lesson("l2", teacher_ids=["T2"], group_ids=["G2"], room_id="R1", slot_index=2),
    ]
    result = _result(scheduled)
    _add_unplaced(result, _unplaced_item(teacher_ids=("T1",), group_ids=("G1",)))
    with _api(tmp_path, monkeypatch, result, _source(teacher_ids=("T1",), group_ids=("G1",))) as (client, _):
        response = client.post(
            "/api/board/run-1/check",
            json={"instance_id": "c9_i1", "day": "Понедельник", "slot_index": 1, "room_id": "R1"},
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["ok"] is False
        reasons = payload["conflicts"][0]["reasons"]
        assert payload["conflicts"][0]["instance_id"] == "c9_i1"
        assert any(reason.startswith("группа: G1") for reason in reasons)
        assert any(reason.startswith("преподаватель: T1") for reason in reasons)
        assert any(reason.startswith("аудитория: R1") for reason in reasons)

        room_only = client.post(
            "/api/board/run-1/check",
            json={"instance_id": "c9_i1", "day": "понедельник", "slot_index": 2, "room_id": "R1"},
        ).json()
        assert room_only["ok"] is False
        assert any("аудитория: R1" in reason for reason in room_only["conflicts"][0]["reasons"])
        assert not any("преподаватель:" in reason for reason in room_only["conflicts"][0]["reasons"])

        free = client.post(
            "/api/board/run-1/check",
            json={"instance_id": "c9_i1", "day": "Вторник", "slot_index": 1, "room_id": "R2"},
        )
        assert free.status_code == 200, free.text
        assert free.json()["ok"] is True
        assert free.json()["conflicts"] == []


def test_check_respects_weeks_and_duration(tmp_path, monkeypatch):
    scheduled = [
        _lesson("odd", teacher_ids=["T1"], group_ids=["G1"], room_id="R1", slot_index=1, weeks=list(range(1, 17, 2))),
        _lesson("even", teacher_ids=["T2"], group_ids=["G2"], room_id="R2", slot_index=2, weeks=list(range(2, 17, 2))),
        _lesson("short", teacher_ids=["T3"], group_ids=["G3"], room_id="R1", slot_index=2),
    ]
    result = _result(scheduled)
    _add_unplaced(result, _unplaced_item(teacher_ids=("T1",), group_ids=("G1",)))
    with _api(tmp_path, monkeypatch, result, _source(week_pattern="even", teacher_ids=("T1",), group_ids=("G1",))) as (client, _):
        # Чётные недели кандидата не пересекаются с нечётным занятием по преподавателю/группе.
        disjoint = client.post(
            "/api/board/run-1/check",
            json={"instance_id": "c9_i1", "day": "Понедельник", "slot_index": 1, "room_id": "R3"},
        )
        assert disjoint.status_code == 200, disjoint.text
        assert disjoint.json()["ok"] is True

        # Но с чётным занятием в той же аудитории недели пересекаются.
        overlap = client.post(
            "/api/board/run-1/check",
            json={"instance_id": "c9_i1", "day": "Понедельник", "slot_index": 2, "room_id": "R2"},
        ).json()
        assert overlap["ok"] is False
        assert any("аудитория: R2" in reason for reason in overlap["conflicts"][0]["reasons"])

    result = _result(scheduled)
    _add_unplaced(result, _unplaced_item())
    with _api(tmp_path, monkeypatch, result, _source(duration_slots=2)) as (client, _):
        # Двухслотовое занятие на 1-2 паре задевает короткое занятие на 2 паре.
        duration_conflict = client.post(
            "/api/board/run-1/check",
            json={"instance_id": "c9_i1", "day": "Понедельник", "slot_index": 1, "room_id": "R1"},
        ).json()
        assert duration_conflict["ok"] is False
        assert any("аудитория: R1" in reason for reason in duration_conflict["conflicts"][0]["reasons"])

        free_block = client.post(
            "/api/board/run-1/check",
            json={"instance_id": "c9_i1", "day": "Понедельник", "slot_index": 3, "room_id": "R1"},
        ).json()
        assert free_block["ok"] is True

        too_long = client.post(
            "/api/board/run-1/check",
            json={"instance_id": "c9_i1", "day": "Понедельник", "slot_index": 6, "room_id": "R1"},
        )
        assert too_long.status_code == 422


def test_place_returns_candidate_and_keeps_result_untouched(tmp_path, monkeypatch):
    result = _result([_lesson("l1", teacher_ids=["T1"], group_ids=["G1"], room_id="R1", slot_index=1)])
    soft_warning = {
        "code": "UNMANAGED_TIME_WISH",
        "message": "Неформализованное пожелание",
        "entity_ids": ["c9_i1"],
        "course_id": "c9",
    }
    _add_unplaced(result, _unplaced_item(), soft=[soft_warning])
    with _api(tmp_path, monkeypatch, result, _source()) as (client, result_path):
        before = result_path.read_bytes()
        response = client.post(
            "/api/board/run-1/place",
            json={"instance_id": "c9_i1", "day": "Вторник", "slot_index": 2, "room_id": "R2"},
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["ok"] is True
        lesson = payload["lesson"]
        assert lesson["instance_id"] == "c9_i1"
        assert lesson["day"] == "Вторник"
        assert lesson["slot_index"] == 2
        assert lesson["room_id"] == "R2"
        assert lesson["duration_slots"] == 1
        assert payload["conflicts"] == []
        assert payload["warnings"] == [soft_warning]
        assert result_path.read_bytes() == before

        board = client.get("/api/board/run-1").json()
        assert "c9_i1" not in {row["instance_id"] for row in board["lessons"]}
        assert board["unplaced"][0]["instance_id"] == "c9_i1"


def test_place_returns_conflicts_and_requires_room(tmp_path, monkeypatch):
    result = _result([_lesson("l1", teacher_ids=["T1"], group_ids=["G1"], room_id="R1", slot_index=1)])
    _add_unplaced(result, _unplaced_item(teacher_ids=("T1",), group_ids=("G1",)))
    with _api(tmp_path, monkeypatch, result, _source(teacher_ids=("T1",), group_ids=("G1",))) as (client, result_path):
        before = result_path.read_bytes()
        conflict = client.post(
            "/api/board/run-1/place",
            json={"instance_id": "c9_i1", "day": "Понедельник", "slot_index": 1, "room_id": "R1"},
        )
        assert conflict.status_code == 200, conflict.text
        payload = conflict.json()
        assert payload["ok"] is False
        assert payload["lesson"] is None
        assert payload["conflicts"]
        assert result_path.read_bytes() == before

        no_room = client.post(
            "/api/board/run-1/place",
            json={"instance_id": "c9_i1", "day": "Понедельник", "slot_index": 3},
        )
        assert no_room.status_code == 200, no_room.text
        assert no_room.json()["ok"] is False
        assert no_room.json()["message"] == "Не выбрана аудитория"

        already = client.post(
            "/api/board/run-1/place",
            json={"instance_id": "l1", "day": "Вторник", "slot_index": 1, "room_id": "R2"},
        )
        assert already.status_code == 409

        board = client.get("/api/board/run-1").json()
        assert board["unplaced"][0]["instance_id"] == "c9_i1"
        assert result_path.read_bytes() == before


def test_move_and_room_change_are_validated_without_persisting(tmp_path, monkeypatch):
    scheduled = [
        _lesson("a", teacher_ids=["T1"], group_ids=["G1"], room_id="R1", day="Понедельник", slot_index=1),
        _lesson("b", teacher_ids=["T2"], group_ids=["G2"], room_id="R1", day="Понедельник", slot_index=2),
        _lesson("c", teacher_ids=["T1"], group_ids=["G3"], room_id="R3", day="Вторник", slot_index=1),
    ]
    with _api(tmp_path, monkeypatch, _result(scheduled), _source()) as (client, result_path):
        before = result_path.read_bytes()
        moved = client.post(
            "/api/board/run-1/move",
            json={"instance_id": "a", "day": "Вторник", "slot_index": 3, "room_id": "R2"},
        )
        assert moved.status_code == 200, moved.text
        payload = moved.json()
        assert payload["ok"] is True
        assert payload["lesson"]["instance_id"] == "a"
        assert payload["lesson"]["day"] == "Вторник"
        assert payload["lesson"]["slot_index"] == 3
        assert payload["lesson"]["room_id"] == "R2"

        room_changed = client.post(
            "/api/board/run-1/move",
            json={"instance_id": "a", "day": "Понедельник", "slot_index": 1, "room_id": "R2"},
        ).json()
        assert room_changed["ok"] is True
        assert room_changed["lesson"]["room_id"] == "R2"

        same_room = client.post(
            "/api/board/run-1/move",
            json={"instance_id": "a", "day": "Понедельник", "slot_index": 2, "room_id": "R1"},
        ).json()
        assert same_room["ok"] is False
        assert any("аудитория: R1" in reason for reason in same_room["conflicts"][0]["reasons"])

        same_teacher = client.post(
            "/api/board/run-1/move",
            json={"instance_id": "a", "day": "Вторник", "slot_index": 1, "room_id": "R2"},
        ).json()
        assert same_teacher["ok"] is False
        assert any("преподаватель: T1" in reason for reason in same_teacher["conflicts"][0]["reasons"])

        missing = client.post(
            "/api/board/run-1/move",
            json={"instance_id": "missing", "day": "Вторник", "slot_index": 2},
        )
        assert missing.status_code == 404
        assert result_path.read_bytes() == before


def test_preassigned_pe_is_a_conflict_source_and_cannot_be_moved(tmp_path, monkeypatch):
    result = _result()
    result["reserved_events"] = [
        {
            "course_id": "pe1",
            "course_name": "Физкультура",
            "teacher_ids": [],
            "group_ids": ["G1"],
            "timeslots_ids": [1],
            "weeks": list(ALL_WEEKS),
            "duration_slots": 1,
            "venue_type": "sport",
            "room_id": "Спортзал",
            "is_preassigned": True,
        },
        {
            "course_id": "pe2",
            "course_name": "Физкультура",
            "teacher_ids": [],
            "group_ids": ["G2"],
            "timeslots_ids": [1],
            "weeks": list(ALL_WEEKS),
            "duration_slots": 1,
            "venue_type": "sport",
            "room_id": "Спортзал",
            "is_preassigned": True,
        },
    ]
    _add_unplaced(result, _unplaced_item(teacher_ids=("T9",), group_ids=("G1",)))
    with _api(tmp_path, monkeypatch, result, _source(teacher_ids=("T9",), group_ids=("G1",))) as (client, _):
        board = client.get("/api/board/run-1").json()
        reserved_ids = {row["instance_id"] for row in board["lessons"]}
        assert reserved_ids == {"reserved:pe1:1:0", "reserved:pe2:1:1"}
        # Физкультура — виртуальная площадка: две группы в одном «Спортзале» не конфликтуют по аудитории.
        assert board["conflicts"] == []

        blocked = client.post(
            "/api/board/run-1/check",
            json={"instance_id": "c9_i1", "day": "Понедельник", "slot_index": 1, "room_id": "R2"},
        ).json()
        assert blocked["ok"] is False
        assert any("группа: G1" in reason for reason in blocked["conflicts"][0]["reasons"])

        other_day = client.post(
            "/api/board/run-1/check",
            json={"instance_id": "c9_i1", "day": "Понедельник", "slot_index": 2, "room_id": "R2"},
        ).json()
        assert other_day["ok"] is True

        moved = client.post(
            "/api/board/run-1/move",
            json={"instance_id": "reserved:pe1:1:0", "day": "Понедельник", "slot_index": 2},
        )
        assert moved.status_code == 409


def test_unknown_run_lesson_and_invalid_day_are_rejected(tmp_path, monkeypatch):
    result = _result([_lesson("l1", teacher_ids=["T1"], group_ids=["G1"], room_id="R1")])
    with _api(tmp_path, monkeypatch, result, _source()) as (client, _):
        payload = {"instance_id": "c9_i1", "day": "Понедельник", "slot_index": 2, "room_id": "R2"}
        assert client.post("/api/board/missing/check", json=payload).status_code == 404
        assert client.post("/api/board/run-1/check", json=payload).status_code == 404
        bad_day = {**payload, "day": "Воскресенье"}
        assert client.post("/api/board/run-1/check", json=bad_day).status_code == 422


def test_confirm_placement_for_group_without_lessons(tmp_path, monkeypatch):
    result = _result()
    soft = {"code": "SOFT", "entity_ids": ["c9_i1"], "message": "Сохранить предупреждение"}
    _add_unplaced(result, _unplaced_item(), soft=[soft])
    with _api(tmp_path, monkeypatch, result, _source()) as (client, original):
        url = "/api/board/run-1"
        assert client.get(url).json()["filters"]["groups"] == ["G9"]
        target = {"instance_id": "c9_i1", "day": "Вторник", "slot_index": 2, "room_id": "R2"}
        assert client.post(url + "/check", json=target).json()["ok"]
        assert client.post(url + "/place?save=true", json=target).json()["ok"]
        board = client.get(url).json()
        assert board["unplaced"] == []
        assert board["lessons"][0]["instance_id"] == "c9_i1"
        assert client.post(url + "/place?save=true", json=target).status_code == 409
        run = client.get("/api/runs/run-1/status").json()
        assert run["lessons_count"] == 1 and run["unplaced_count"] == 0 and not run["is_partial"]
        artifacts = "/api/runs/run-1/artifacts/"
        saved = client.get(artifacts + "result.json").json()
        assert saved["warnings"] == [soft]
        assert saved["schedule"][0]["room_id"] == "R2"
        book = load_workbook(BytesIO(client.get(artifacts + "schedule.xlsx").content), read_only=True)
        assert any("Химия" in str(row) and "R2" in row for row in book["Расписание"].values)
        book.close()
        assert json.loads(original.read_text()) == result
        files = client.get("/api/semesters/semester-1/files").json()["items"]
        assert {file["kind"] for file in files} == {"schedule_xlsx", "result_json"}


def test_repeated_lesson_preserves_teacher_and_fractional_duration(tmp_path, monkeypatch):
    result = _result([_lesson("other", teacher_ids=["T9"], group_ids=["G1"], room_id="R1", slot_index=2)])
    source = _source()
    source["courses"][0]["instances"][0].update(lessons_per_week=2, duration_slots=1.5)
    item = _unplaced_item()
    item["entity_ids"] = ["c9_c9_i1_L1"]
    _add_unplaced(result, item)
    with _api(tmp_path, monkeypatch, result, source) as (client, path):
        before = path.read_bytes()
        response = client.post("/api/board/run-1/place?save=true", json={
            "instance_id": "c9_c9_i1_L1", "day": "Понедельник", "slot_index": 1, "room_id": "R2",
        })
        assert response.status_code == 200
        assert not response.json()["ok"]
        assert "преподаватель: T9" in response.json()["conflicts"][0]["reasons"]
        assert path.read_bytes() == before
        assert not list(tmp_path.glob("edit-*"))


def test_failed_excel_export_keeps_previous_revision(tmp_path, monkeypatch):
    result = _result()
    _add_unplaced(result, _unplaced_item())

    def unavailable(*args, **kwargs):
        raise OSError("no space")

    monkeypatch.setattr("app.schedule_board.export_result", unavailable)
    with _api(tmp_path, monkeypatch, result, _source()) as (client, path):
        response = client.post("/api/board/run-1/place?save=true", json={
            "instance_id": "c9_i1", "day": "Вторник", "slot_index": 2, "room_id": "R2",
        })
        assert response.status_code == 500
        assert json.loads(path.read_text()) == result
        assert not list(tmp_path.glob("edit-*"))
        board = client.get("/api/board/run-1").json()
        assert board["unplaced"][0]["instance_id"] == "c9_i1"
        assert not board["lessons"]
