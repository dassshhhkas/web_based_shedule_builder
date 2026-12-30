import { useEffect, useMemo, useState } from "react";
import { getActiveSemester, getSemesters, listRuns, USE_MOCK_API } from "../api";
import { requestPlacement, getBoard, unplacedInstanceId } from "../board/api";
import {
  EMPTY_FILTERS,
  SLOT_TIMES,
  causeLabel,
  conflictText,
  displayGroups,
  displayRoom,
  lessonMatchesFilters,
  unplacedMatchesFilters,
  visibleDays,
  visibleGroups,
  warningText,
} from "../board/model";
import { ScheduleGrid } from "../board/ScheduleGrid";
import { AppShell } from "../components/AppShell";
import type {
  BoardCheckResponse,
  BoardFilters,
  BoardSlotSelection,
  BoardViewModel,
  ScheduleRun,
  UnplacedLesson,
} from "../types";

function runIdFromHash(): string {
  return new URLSearchParams(window.location.hash.split("?")[1] || "").get("id") || "";
}

function boardHash(runId: string): string {
  return runId ? `#board?id=${encodeURIComponent(runId)}` : "#board";
}

export function BoardPage() {
  const [runs, setRuns] = useState<ScheduleRun[]>([]);
  const [runId, setRunId] = useState(runIdFromHash);
  const [board, setBoard] = useState<BoardViewModel | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [filters, setFilters] = useState<BoardFilters>({ ...EMPTY_FILTERS });
  const [selectedUnplaced, setSelectedUnplaced] = useState<UnplacedLesson | null>(null);
  const [selectedSlot, setSelectedSlot] = useState<BoardSlotSelection | null>(null);
  const [roomId, setRoomId] = useState("");
  const [placing, setPlacing] = useState(false);
  const [placementNotice, setPlacementNotice] = useState("");
  const [checking, setChecking] = useState(false);
  const [checkError, setCheckError] = useState("");
  const [checkResult, setCheckResult] = useState<BoardCheckResponse | null>(null);

  useEffect(() => {
    const sync = () => setRunId(runIdFromHash());
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);

  useEffect(() => {
    if (USE_MOCK_API) return;
    let mounted = true;
    Promise.all([getSemesters(), getActiveSemester().catch(() => null)])
      .then(async ([{ data }, active]) => {
        const available = data.filter((semester) => !semester.is_archived);
        const semester = available.find((item) => item.id === active?.id)
          ?? available.find((item) => item.is_active)
          ?? available[0];
        if (!semester) return;
        const listed = await listRuns(semester.id);
        if (!mounted) return;
        const done = listed.items.filter((run) => run.status === "done");
        setRuns(done);
        if (!runIdFromHash() && done[0]) {
          window.location.hash = boardHash(done[0].id);
        } else if (!runIdFromHash() && done.length === 0) {
          setLoading(false);
          setError("Нет завершённого прогона. Сначала соберите расписание.");
        }
      })
      .catch((reason: unknown) => {
        if (mounted) {
          setLoading(false);
          setError(reason instanceof Error ? reason.message : "Не удалось загрузить список прогонов.");
        }
      });
    return () => { mounted = false; };
  }, []);

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    setError("");
    setBoard(null);
    setPlacementNotice("");
    setSelectedUnplaced(null);
    setSelectedSlot(null);
    setRoomId("");
    setCheckResult(null);
    setCheckError("");
    setFilters({ ...EMPTY_FILTERS });

    if (!USE_MOCK_API && !runId) {
      setLoading(true);
      return;
    }

    const load = USE_MOCK_API ? getBoard("mock") : getBoard(runId);

    load
      .then(({ data }) => {
        if (!mounted) return;
        setBoard(data);
        const initialGroup = data.unplaced.find(item => item.group_ids.length)?.group_ids[0] ?? data.filters.groups[0];
        if (initialGroup) {
          setFilters((current) => ({ ...current, group_id: initialGroup }));
        }
      })
      .catch((reason: unknown) => {
        if (mounted) setError(reason instanceof Error ? reason.message : "Не удалось загрузить сетку.");
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => { mounted = false; };
  }, [runId]);

  const visibleLessons = useMemo(
    () => (board?.lessons ?? []).filter((lesson) => lessonMatchesFilters(lesson, filters)),
    [board, filters],
  );
  const visibleUnplaced = useMemo(
    () => (board?.unplaced ?? []).filter((item) => unplacedMatchesFilters(item, filters)),
    [board, filters],
  );
  const days = visibleDays(filters);
  const groups = visibleGroups(filters, board?.filters.groups ?? []);
  const rooms = board?.available_rooms?.length ? board.available_rooms : (board?.filters.rooms ?? []);
  const selectedInstanceId = selectedUnplaced ? unplacedInstanceId(selectedUnplaced) : "";

  const target = useMemo(() => selectedInstanceId && selectedSlot && roomId ? {
    instance_id: selectedInstanceId,
    day: selectedSlot.day,
    slot_index: selectedSlot.slot,
    room_id: roomId,
  } : null, [selectedInstanceId, selectedSlot, roomId]);

  useEffect(() => {
    setCheckResult(null);
    if (!board || USE_MOCK_API || !target) {
      setChecking(false);
      return;
    }
    let mounted = true;
    setCheckError("");
    setChecking(true);
    requestPlacement(board.run_id, target, "check")
      .then((result) => {
        if (mounted) setCheckResult(result);
      })
      .catch((reason: unknown) => {
        if (!mounted) return;
        setCheckResult(null);
        setCheckError(reason instanceof Error ? reason.message : "Не удалось проверить выбранное место.");
      })
      .finally(() => {
        if (mounted) setChecking(false);
      });
    return () => { mounted = false; };
  }, [board, target]);

  async function confirmPlacement() {
    if (!board || !target || !checkResult?.ok || checking || placing) return;
    setPlacing(true);
    setCheckError("");
    try {
      const result = await requestPlacement(board.run_id, target, "place");
      if (!result.ok) {
        setCheckResult(result);
        return;
      }
      setSelectedUnplaced(null);
      setSelectedSlot(null);
      setRoomId("");
      setPlacementNotice("Занятие размещено. Расписание и файлы обновлены.");
      setFilters({ ...EMPTY_FILTERS, group_id: selectedSlot?.group_id || "" });
      try {
        const { data } = await getBoard(board.run_id);
        setBoard(data);
        setRuns(current => current.map(run => run.id === data.run_id
          ? { ...run, lessons_count: data.lessons.filter(item => !item.is_preassigned).length }
          : run));
      } catch {
        setBoard(null);
        setError("Занятие сохранено. Обновите страницу для загрузки новой сетки.");
      }
    } catch (reason) {
      setCheckError(reason instanceof Error ? reason.message : "Не удалось разместить занятие.");
    } finally {
      setPlacing(false);
    }
  }

  function updateFilter<K extends keyof BoardFilters>(key: K, value: BoardFilters[K]) {
    setSelectedSlot(null);
    setCheckError("");
    if (key === "group_id") setSelectedUnplaced(null);
    setFilters((current) => ({ ...current, [key]: value }));
  }

  function selectUnplaced(item: UnplacedLesson) {
    setPlacementNotice("");
    setSelectedSlot(null);
    setSelectedUnplaced(item);
    setCheckResult(null);
    setCheckError("");
    if (item.group_ids[0] && !filters.group_id) {
      setFilters((current) => ({ ...current, group_id: item.group_ids[0] }));
    }
  }

  function selectSlot(selection: BoardSlotSelection) {
    if (selectedUnplaced?.group_ids.length && !selectedUnplaced.group_ids.includes(selection.group_id)) {
      setSelectedSlot(null);
      setCheckError("Выберите ячейку группы этого занятия.");
      return;
    }
    setSelectedSlot(selection);
    setCheckResult(null);
    setCheckError("");
  }

  return (
    <AppShell page="board" crumb="Сетка расписания">
      <section className="page-heading">
        <div>
          <div className="eyebrow">РАСПИСАНИЕ · РУЧНАЯ ПРОВЕРКА</div>
          <h1>Сетка и непоставленные занятия</h1>
          <p>Выберите непоставленное занятие, клетку в сетке и аудиторию — система проверит конфликты.</p>
        </div>
      </section>

      {USE_MOCK_API && (
        <div className="demo-banner">
          <span className="banner-icon">i</span>
          <span>
            <strong>Демо-режим.</strong> Сетка показана из тестовых данных. Проверка места работает после подключения API.
          </span>
        </div>
      )}

      {!USE_MOCK_API && runs.length > 0 && (
        <section className="board-run-picker">
          <label>
            Прогон
            <select
              disabled={placing}
              value={runId}
              onChange={(event) => { window.location.hash = boardHash(event.target.value); }}
            >
              {runs.map((run) => (
                <option key={run.id} value={run.id}>
                  {new Date(run.created_at).toLocaleString("ru-RU")} · занятий {run.lessons_count ?? "—"}
                </option>
              ))}
            </select>
          </label>
        </section>
      )}

      {loading && <div className="notice info" role="status"><span className="notice-symbol">i</span>Загружаем сетку…</div>}
      {error && <div className="notice error" role="alert"><span className="notice-symbol">!</span>{error}</div>}

      {board && (
        <>
          {placementNotice && <div className="notice success" role="status">{placementNotice}</div>}
          <section className="board-filters" inert={placing} aria-label="Фильтры сетки">
            <label>
              Группа
              <select value={filters.group_id} onChange={(event) => updateFilter("group_id", event.target.value)}>
                <option value="">Все группы</option>
                {board.filters.groups.map((group) => <option key={group} value={group}>{group}</option>)}
              </select>
            </label>
            <label>
              Преподаватель
              <select value={filters.teacher_id} onChange={(event) => updateFilter("teacher_id", event.target.value)}>
                <option value="">Все преподаватели</option>
                {board.filters.teachers.map((teacher) => <option key={teacher} value={teacher}>{teacher.startsWith("UNKNOWN:") ? `без преподавателя · ${teacher}` : teacher}</option>)}
              </select>
            </label>
            <label>
              Аудитория
              <select value={filters.room_id} onChange={(event) => updateFilter("room_id", event.target.value)}>
                <option value="">Все аудитории</option>
                {[...new Set(board.filters.rooms.map((room) => displayRoom(room)))].map((room) => <option key={room} value={room}>{room}</option>)}
              </select>
            </label>
            <label>
              День
              <select value={filters.day} onChange={(event) => updateFilter("day", event.target.value)}>
                <option value="">Вся неделя</option>
                {board.filters.days.map((day) => <option key={day} value={day}>{day}</option>)}
              </select>
            </label>
            <button
              type="button"
              className="ghost-button"
              onClick={() => {
                setSelectedSlot(null);
                setSelectedUnplaced(null);
                setCheckError("");
                setFilters({ ...EMPTY_FILTERS, group_id: board.filters.groups[0] || "" });
              }}
            >
              Сбросить
            </button>
          </section>

          <div className="board-stats">
            <span><strong>{visibleLessons.length}</strong> занятий в сетке</span>
            <span><strong>{visibleUnplaced.length}</strong> непоставленных</span>
            <span>прогон {board.run_id}</span>
            <span>{board.status}</span>
          </div>

          <section className="placement-panel" inert={placing} aria-label="Проверка места для непоставленного занятия">
            <div>
              <strong>Непоставленное занятие</strong>
              <p>{selectedUnplaced ? selectedUnplaced.name : "Выберите занятие в списке справа."}</p>
            </div>
            <div>
              <strong>Целевой слот</strong>
              <p>
                {selectedSlot
                  ? `${selectedSlot.day}, ${SLOT_TIMES[selectedSlot.slot] || `пара ${selectedSlot.slot}`} · ${selectedSlot.group_id}`
                  : "Нажмите клетку в сетке."}
              </p>
            </div>
            <label>
              Аудитория
              <select value={roomId} onChange={(event) => { setRoomId(event.target.value); setCheckResult(null); setCheckError(""); }}>
                <option value="">Выберите аудиторию</option>
                {rooms.map((room) => <option key={room} value={room}>{displayRoom(room)}</option>)}
              </select>
            </label>
          </section>

          {checking && <div className="notice info" role="status"><span className="notice-symbol">i</span>Проверяем выбранное место…</div>}
          {checkError && <div className="notice error" role="alert"><span className="notice-symbol">!</span>{checkError}</div>}
          {checkResult && (
            <div className={`notice ${checkResult.ok ? "success" : "error"}`} role="status">
              <span className="notice-symbol">{checkResult.ok ? "✓" : "!"}</span>
              <div className="check-result">
                <strong>{checkResult.ok ? "Конфликтов нет: место подходит." : "Есть конфликты: место не подходит."}</strong>
                {checkResult.conflicts.length > 0 && (
                  <ul>
                    {checkResult.conflicts.map((conflict) => (
                      <li key={`${conflict.instance_id}-${conflict.reasons.join("|")}`}>{conflictText(conflict)}</li>
                    ))}
                  </ul>
                )}
                {checkResult.warnings.length > 0 && (
                  <ul>
                    {checkResult.warnings.map((warning, index) => (
                      <li key={`${warning.code || "warning"}-${index}`}>{warningText(warning)}</li>
                    ))}
                  </ul>
                )}
              </div>
              {checkResult.ok && <button type="button" className="primary-button"
                disabled={checking || placing || !target} onClick={confirmPlacement}>
                {placing ? "Сохраняем…" : "Разместить занятие"}
              </button>}
            </div>
          )}

          <div className="board-layout" inert={placing}>
            <section className="board-grid-card" aria-label="Сетка расписания">
              <div className="board-grid-scroll">
                <ScheduleGrid
                  lessons={visibleLessons}
                  sizeSource={board.lessons}
                  groups={groups}
                  days={days}
                  selectedSlot={selectedSlot}
                  highlightGroups={selectedUnplaced?.group_ids ?? []}
                  onSelectSlot={selectSlot}
                />
              </div>
            </section>

            <aside className="unplaced-panel" aria-label="Непоставленные занятия">
              <div className="unplaced-heading">
                <h2>Непоставленные</h2>
                <span>{visibleUnplaced.length}</span>
              </div>
              <p>Выберите занятие, затем клетку в сетке и аудиторию.</p>
              {visibleUnplaced.length === 0 && <div className="unplaced-empty">Для выбранных фильтров непоставленных занятий нет.</div>}
              <ul>
                {visibleUnplaced.map((item) => {
                  const id = unplacedInstanceId(item);
                  const active = selectedInstanceId === id;
                  return (
                    <li key={id || `${item.course_id}-${item.name}`}>
                      <button
                        type="button"
                        className={`unplaced-item ${active ? "active" : ""}`}
                        onClick={() => selectUnplaced(item)}
                      >
                        <strong>{item.name}</strong>
                        <span>{displayGroups(item.group_ids, 3)}</span>
                        <small>{causeLabel(item.cause_code)} · {item.students_needed ?? "—"} студ.</small>
                        <em>{id}</em>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </aside>
          </div>
        </>
      )}

      <footer className="page-footer"><span>Конструктор расписания ИЕНИМ</span><span>Сетка · проверка места</span></footer>
    </AppShell>
  );
}
