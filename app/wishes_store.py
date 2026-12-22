"""Постоянное хранилище заполненных анкет преподавателей."""

from __future__ import annotations

import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from openpyxl import load_workbook

from app.wishes_catalog import (
    DEFAULT_CAMPUS,
    DAYS,
    ROOT,
    SLOT_ALLOWED,
    SLOT_BLOCKED,
    SLOT_DISCOURAGED,
    normalize_campus,
    normalize_room_type,
    normalize_room_campus,
    pairs_for_campus,
    soften_unjustified_blocks,
    split_groups,
)
from app.wishes_export import (
    ANKETA_EQUIPMENT_COLUMNS,
    empty_grid,
    export_wishes_xlsx,
    normalize_slot_status,
)

STORE_PATH = ROOT / "runs" / "teacher_wishes_store.json"
CURRENT_XLSX_PATH = ROOT / "runs" / "teacher_wishes_current.xlsx"
DRAFT_STORE_PATH = ROOT / "runs" / "teacher_wishes_drafts.json"
SPRING_XLSX_PATH = ROOT / "seed-data" / "semester-2026-27" / "wishes" / "teacher-wishes-spring.xlsx"
SPRING_IMPORT_MARKER_PATH = ROOT / "runs" / "teacher_wishes_spring_imported.json"


def entry_key(teacher: str, discipline: str, lesson_type: str) -> str:
    return "|".join(
        [
            (teacher or "").strip().casefold(),
            (discipline or "").strip().casefold(),
            (lesson_type or "").strip().casefold(),
        ]
    )


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _normalize_grid(
    raw: dict[str, Any] | None,
    branch: str = DEFAULT_CAMPUS,
    *,
    pairs: list[int] | None = None,
) -> dict[str, dict[int, str]]:
    pair_numbers = list(pairs) if pairs is not None else pairs_for_campus(branch)
    grid = empty_grid(pairs=pair_numbers)
    if not raw:
        return grid
    for day in DAYS:
        source = raw.get(day) or {}
        for pair in grid[day]:
            value = source.get(str(pair), source.get(pair, SLOT_ALLOWED))
            text = str(value or "—").strip().casefold()
            if text in {SLOT_BLOCKED, "нельзя", "✕", "x", "х", "🔴"}:
                grid[day][pair] = SLOT_BLOCKED
            elif text in {SLOT_DISCOURAGED, "желательно", "хочу", "✓", "🟡"}:
                grid[day][pair] = SLOT_DISCOURAGED
            else:
                grid[day][pair] = SLOT_ALLOWED
    return grid


def normalize_entry(raw: dict[str, Any]) -> dict[str, Any]:
    teacher = str(raw.get("teacher") or "").strip()
    discipline = str(raw.get("discipline") or "").strip()
    lesson_type = str(raw.get("lesson_type") or "").strip()
    groups = raw.get("groups") or []
    if isinstance(groups, str):
        groups = [part.strip() for part in groups.split(",") if part.strip()]
    equipment = list(raw.get("equipment") or [])
    branch = normalize_campus(raw.get("branch") or raw.get("campus") or DEFAULT_CAMPUS)
    cannot_reason = str(
        raw.get("cannot_reason") or raw.get("blocked_reason") or ""
    ).strip()
    grid = _normalize_grid(raw.get("grid"), branch)
    grid = soften_unjustified_blocks(grid, cannot_reason)
    return {
        "id": str(raw.get("id") or uuid4()),
        "teacher": teacher,
        "discipline": discipline,
        "lesson_type": lesson_type,
        "groups": list(groups),
        "fixed_room": raw.get("fixed_room") or None,
        "room_campus": normalize_room_campus(
            raw.get("room_campus") or raw.get("campus_room")
        ),
        "room_type": normalize_room_type(raw.get("room_type")),
        "capacity": raw.get("capacity"),
        "equipment": equipment,
        "grid": grid,
        "branch": branch,
        "campus": branch,
        "cannot_reason": cannot_reason,
        "blocked_reason": cannot_reason,
        "notes": str(raw.get("notes") or "").strip(),
        "updated_at": str(raw.get("updated_at") or _now()),
    }


def _read_entries_file(target: Path) -> list[dict[str, Any]]:
    if not target.exists():
        return []
    data = json.loads(target.read_text(encoding="utf-8"))
    raw_entries = data.get("entries") if isinstance(data, dict) else data
    return [normalize_entry(item) for item in (raw_entries or [])]


def _entry_from_spring_row(row: tuple[Any, ...], columns: dict[str, int]) -> dict[str, Any] | None:
    def value(name: str, default: Any = None) -> Any:
        index = columns.get(name)
        return row[index] if index is not None and index < len(row) else default

    teacher = str(value("ФИО") or "").strip()
    discipline = str(value("Дисциплина") or "").strip()
    lesson_type = str(value("Тип занятия") or "").strip()
    if not teacher or not discipline or not lesson_type:
        return None

    equipment = [
        code
        for code, column in ANKETA_EQUIPMENT_COLUMNS.items()
        if str(value(column) or "").strip().casefold() in {"да", "yes", "1", "true", "✓"}
    ]
    return {
        "teacher": teacher,
        "discipline": discipline,
        "lesson_type": lesson_type,
        "groups": split_groups(value("Группы")),
        "fixed_room": value("Закреплённая аудитория"),
        "room_campus": value("Филиал аудитории"),
        "room_type": value("Вид аудитории"),
        "capacity": value("Мин. вместимость"),
        "equipment": equipment,
        "grid": empty_grid(),
        "branch": DEFAULT_CAMPUS,
        "notes": "",
        "cannot_reason": "",
    }


def _load_spring_entries(path: Path = SPRING_XLSX_PATH) -> list[dict[str, Any]]:
    if not path.exists():
        return []

    workbook = load_workbook(path, data_only=True, read_only=True)
    if "Анкета" not in workbook.sheetnames:
        workbook.close()
        raise ValueError(f"В файле {path.name} нет листа «Анкета».")

    entries: dict[str, dict[str, Any]] = {}
    sheet = workbook["Анкета"]
    rows = sheet.iter_rows(values_only=True)
    headers = next(rows, ())
    columns = {str(name).strip(): index for index, name in enumerate(headers) if name}
    for row in rows:
        entry = _entry_from_spring_row(row, columns)
        if entry:
            entries[entry_key(entry["teacher"], entry["discipline"], entry["lesson_type"])] = entry

    if "Заметки" in workbook.sheetnames:
        rows = workbook["Заметки"].iter_rows(values_only=True)
        note_headers = next(rows, ())
        note_columns = {str(name).strip(): index for index, name in enumerate(note_headers) if name}
        for row in rows:
            temp = _entry_from_spring_row(row, note_columns)
            teacher = str(row[note_columns["ФИО"]] or "").strip() if "ФИО" in note_columns else ""
            discipline = str(row[note_columns["Дисциплина"]] or "").strip() if "Дисциплина" in note_columns else ""
            lesson_type = str(row[note_columns["Тип занятия"]] or "").strip() if "Тип занятия" in note_columns else ""
            key = entry_key(teacher, discipline, lesson_type)
            entry = entries.get(key) or temp
            if not entry:
                continue
            note_index = note_columns.get("Текст для составителя (программа НЕ читает)")
            reason_index = note_columns.get("Причина запрета времени (проверить вручную)")
            branch_index = note_columns.get("Филиал")
            entry["notes"] = str(row[note_index] or "").strip() if note_index is not None and note_index < len(row) else ""
            entry["cannot_reason"] = str(row[reason_index] or "").strip() if reason_index is not None and reason_index < len(row) else ""
            if branch_index is not None and branch_index < len(row) and row[branch_index]:
                entry["branch"] = normalize_campus(row[branch_index])
            entries[key] = entry

    if "Сетка" in workbook.sheetnames:
        rows = workbook["Сетка"].iter_rows(values_only=True)
        grid_headers = next(rows, ())
        grid_columns = {str(name).strip(): index for index, name in enumerate(grid_headers) if name}
        for row in rows:
            def grid_value(name: str, default: Any = None) -> Any:
                index = grid_columns.get(name)
                return row[index] if index is not None and index < len(row) else default

            teacher = str(grid_value("ФИО") or "").strip()
            discipline = str(grid_value("Дисциплина") or "").strip()
            lesson_type = str(grid_value("Тип занятия") or "").strip()
            if not teacher or not discipline or not lesson_type:
                continue
            key = entry_key(teacher, discipline, lesson_type)
            entry = entries.get(key)
            if not entry:
                entry = {
                    "teacher": teacher,
                    "discipline": discipline,
                    "lesson_type": lesson_type,
                    "groups": split_groups(grid_value("Группы")),
                    "grid": empty_grid(),
                    "branch": DEFAULT_CAMPUS,
                    "notes": "",
                    "cannot_reason": "",
                }
                entries[key] = entry
            branch = grid_value("Филиал")
            if branch:
                entry["branch"] = normalize_campus(branch)
                pair_numbers = pairs_for_campus(entry["branch"])
                entry["grid"] = _normalize_grid(entry.get("grid"), entry["branch"], pairs=pair_numbers)
            day = str(grid_value("День") or "").strip().casefold()
            try:
                pair = int(grid_value("Пара"))
            except (TypeError, ValueError):
                continue
            if day in DAYS and pair in entry["grid"].get(day, {}):
                entry["grid"][day][pair] = normalize_slot_status(grid_value("Статус"))

    workbook.close()
    return [normalize_entry(item) for item in entries.values()]


def sync_spring_entries() -> list[dict[str, Any]]:
    """Merge the latest spring workbook with saved website answers.

    Website answers take precedence for matching teacher/course/lesson rows;
    rows newly added to the source workbook are imported into the site store.
    """
    if STORE_PATH != ROOT / "runs" / "teacher_wishes_store.json":
        return _read_entries_file(STORE_PATH)
    if not SPRING_XLSX_PATH.exists():
        return _read_entries_file(STORE_PATH)

    spring_entries = _load_spring_entries()
    existing_entries = _read_entries_file(STORE_PATH)
    merged = {
        entry_key(item["teacher"], item["discipline"], item["lesson_type"]): item
        for item in spring_entries
    }
    # Анкеты, уже заполненные на сайте, актуальнее стартового файла.
    for item in existing_entries:
        merged[entry_key(item["teacher"], item["discipline"], item["lesson_type"])] = item

    save_entries(list(merged.values()))
    SPRING_IMPORT_MARKER_PATH.parent.mkdir(parents=True, exist_ok=True)
    SPRING_IMPORT_MARKER_PATH.write_text(
        json.dumps(
            {
                "source": str(SPRING_XLSX_PATH.relative_to(ROOT)),
                "imported_entries": len(spring_entries),
                "merged_entries": len(merged),
                "synced_at": _now(),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return load_entries(path=STORE_PATH)


def _bootstrap_spring_entries() -> None:
    if SPRING_IMPORT_MARKER_PATH.exists():
        return
    sync_spring_entries()


def load_entries(path: Path | None = None) -> list[dict[str, Any]]:
    if path is None:
        _bootstrap_spring_entries()
    target = path or STORE_PATH
    entries = _read_entries_file(target)
    entries.sort(
        key=lambda item: (
            item["teacher"].casefold(),
            item["discipline"].casefold(),
            item["lesson_type"],
        )
    )
    return entries


def load_drafts(path: Path | None = None) -> list[dict[str, Any]]:
    target = path or DRAFT_STORE_PATH
    if not target.exists():
        return []
    data = json.loads(target.read_text(encoding="utf-8"))
    entries = data.get("entries") if isinstance(data, dict) else data
    normalized = []
    for raw in entries or []:
        item = dict(raw)
        if item.get("time_saved"):
            branch = normalize_campus(item.get("branch") or item.get("campus") or DEFAULT_CAMPUS)
            reason = str(item.get("cannot_reason") or item.get("blocked_reason") or "").strip()
            item["grid"] = soften_unjustified_blocks(
                _normalize_grid(item.get("grid"), branch), reason
            )
            item["cannot_reason"] = reason
            item["blocked_reason"] = reason
        normalized.append(item)
    return normalized


def save_drafts(entries: list[dict[str, Any]], path: Path | None = None) -> Path:
    target = path or DRAFT_STORE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps({"version": 1, "entries": entries}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return target


def find_draft(
    drafts: list[dict[str, Any]], *, teacher: str, discipline: str, lesson_type: str
) -> dict[str, Any] | None:
    key = entry_key(teacher, discipline, lesson_type)
    for item in drafts:
        if entry_key(item["teacher"], item["discipline"], item["lesson_type"]) == key:
            return item
    return None


def upsert_draft_section(
    drafts: list[dict[str, Any]],
    *,
    teacher: str,
    discipline: str,
    lesson_type: str,
    groups: list[str],
    section: str,
    values: dict[str, Any],
) -> list[dict[str, Any]]:
    key = entry_key(teacher, discipline, lesson_type)
    result = [dict(item) for item in drafts]
    current = next(
        (
            item for item in result
            if entry_key(item["teacher"], item["discipline"], item["lesson_type"]) == key
        ),
        None,
    )
    if current is None:
        current = {
            "teacher": teacher,
            "discipline": discipline,
            "lesson_type": lesson_type,
            "groups": list(groups),
        }
        result.append(current)
    elif groups:
        current["groups"] = list(dict.fromkeys([*(current.get("groups") or []), *groups]))
    if section == "room":
        current["room"] = dict(values)
        current["room_saved"] = True
    elif section == "time":
        branch = normalize_campus(
            values.get("branch") or values.get("campus") or current.get("branch") or current.get("campus")
        )
        reason = str(
            values.get("cannot_reason") or values.get("blocked_reason") or ""
        ).strip()
        current["grid"] = soften_unjustified_blocks(
            values.get("grid") or empty_grid(), reason
        )
        current["branch"] = branch
        current["campus"] = branch
        current["cannot_reason"] = reason
        current["blocked_reason"] = reason
        current["notes"] = values.get("notes") or current.get("notes") or ""
        current["time_saved"] = True
    else:
        raise ValueError(f"Unknown draft section: {section}")
    return result


def delete_drafts_for_teacher(drafts: list[dict[str, Any]], teacher: str) -> list[dict[str, Any]]:
    folded = (teacher or "").strip().casefold()
    return [item for item in drafts if item.get("teacher", "").strip().casefold() != folded]


def save_entries(entries: list[dict[str, Any]], path: Path | None = None) -> Path:
    target = path or STORE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    clean = [normalize_entry(item) for item in entries]
    clean.sort(
        key=lambda item: (
            item["teacher"].casefold(),
            item["discipline"].casefold(),
            item["lesson_type"],
        )
    )
    payload = {"version": 1, "updated_at": _now(), "entries": clean}
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    refresh_current_xlsx(clean)
    return target


def find_entry(
    entries: list[dict[str, Any]],
    *,
    teacher: str,
    discipline: str,
    lesson_type: str,
) -> dict[str, Any] | None:
    key = entry_key(teacher, discipline, lesson_type)
    for item in entries:
        if entry_key(item["teacher"], item["discipline"], item["lesson_type"]) == key:
            return item
    return None


def upsert_entry(
    entries: list[dict[str, Any]],
    entry: dict[str, Any],
) -> list[dict[str, Any]]:
    clean = normalize_entry(entry)
    clean["updated_at"] = _now()
    key = entry_key(clean["teacher"], clean["discipline"], clean["lesson_type"])
    result: list[dict[str, Any]] = []
    replaced = False
    for item in entries:
        item_key = entry_key(item["teacher"], item["discipline"], item["lesson_type"])
        if item_key == key:
            clean["id"] = item.get("id") or clean["id"]
            result.append(clean)
            replaced = True
        else:
            result.append(normalize_entry(item))
    if not replaced:
        result.append(clean)
    return result


def delete_entry(
    entries: list[dict[str, Any]],
    *,
    teacher: str,
    discipline: str,
    lesson_type: str,
) -> list[dict[str, Any]]:
    key = entry_key(teacher, discipline, lesson_type)
    return [
        item
        for item in entries
        if entry_key(item["teacher"], item["discipline"], item["lesson_type"]) != key
    ]


def refresh_current_xlsx(
    entries: list[dict[str, Any]] | None = None,
    path: Path | None = None,
) -> Path:
    target = path or CURRENT_XLSX_PATH
    items = entries if entries is not None else load_entries()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(export_wishes_xlsx(items))
    return target


def get_current_xlsx_bytes() -> bytes | None:
    entries = load_entries()
    if not entries:
        if CURRENT_XLSX_PATH.exists():
            return CURRENT_XLSX_PATH.read_bytes()
        return None
    path = refresh_current_xlsx(entries)
    return path.read_bytes()


def entries_summary(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for item in entries:
        rows.append(
            {
                "ФИО": item["teacher"],
                "Дисциплина": item["discipline"],
                "Тип": item["lesson_type"],
                "Группы": ", ".join(item.get("groups") or []),
                "Аудитория": item.get("fixed_room") or "",
                "Филиал": item.get("branch") or item.get("campus") or DEFAULT_CAMPUS,
                "Нельзя": sum(
                    1
                    for day in (item.get("grid") or {}).values()
                    for value in day.values()
                    if value == SLOT_BLOCKED
                ),
                "Нежелательно": sum(
                    1
                    for day in (item.get("grid") or {}).values()
                    for value in day.values()
                    if value == SLOT_DISCOURAGED
                ),
                "Причина запрета": item.get("cannot_reason") or item.get("blocked_reason") or "",
                "Обновлено": item.get("updated_at") or "",
                "Заметка": item.get("notes") or "",
            }
        )
    return rows


def clone_entry(entry: dict[str, Any]) -> dict[str, Any]:
    return deepcopy(normalize_entry(entry))

