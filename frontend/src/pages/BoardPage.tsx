import { useEffect, useMemo, useState } from "react";
import { getBoardMock } from "../board/api";
import {
  EMPTY_FILTERS,
  causeLabel,
  displayGroups,
  lessonMatchesFilters,
  unplacedMatchesFilters,
  visibleDays,
  visibleGroups,
} from "../board/model";
import { ScheduleGrid } from "../board/ScheduleGrid";
import { AppShell } from "../components/AppShell";
import type { BoardFilters, BoardViewModel } from "../types";

export function BoardPage() {
  const [board, setBoard] = useState<BoardViewModel | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [filters, setFilters] = useState<BoardFilters>({ ...EMPTY_FILTERS });

  useEffect(() => {
    let mounted = true;
    getBoardMock()
      .then(({ data }) => {
        if (!mounted) return;
        setBoard(data);
      })
      .catch((reason: unknown) => {
        if (mounted) setError(reason instanceof Error ? reason.message : "Не удалось загрузить тестовую сетку.");
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => { mounted = false; };
  }, []);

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

  function updateFilter<K extends keyof BoardFilters>(key: K, value: BoardFilters[K]) {
    setFilters((current) => ({ ...current, [key]: value }));
  }

  return (
    <AppShell page="board" crumb="Сетка расписания">
      <section className="page-heading">
        <div>
          <div className="eyebrow">РАСПИСАНИЕ · МАКЕТ СЕТКИ</div>
          <h1>Сетка и непоставленные занятия</h1>
          <p>Группы в столбцах, дни и пары в строках, аудитория рядом с занятием — как в институтском файле.</p>
        </div>
      </section>

      <div className="demo-banner">
        <span className="banner-icon">i</span>
        <span>
          <strong>Тестовые данные.</strong> Показан срез реального result.json: занятия из schedule, закреплённая физкультура из reserved_events и непоставленные из unplaced. API доски пока не подключён.
        </span>
      </div>

      {loading && <div className="notice info" role="status"><span className="notice-symbol">i</span>Загружаем тестовый результат…</div>}
      {error && <div className="notice error" role="alert"><span className="notice-symbol">!</span>{error}</div>}

      {board && (
        <>
          <section className="board-filters" aria-label="Фильтры сетки">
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
                {board.filters.rooms.map((room) => <option key={room} value={room}>{room}</option>)}
              </select>
            </label>
            <label>
              День
              <select value={filters.day} onChange={(event) => updateFilter("day", event.target.value)}>
                <option value="">Вся неделя</option>
                {board.filters.days.map((day) => <option key={day} value={day}>{day}</option>)}
              </select>
            </label>
            <button type="button" className="ghost-button" onClick={() => setFilters({ ...EMPTY_FILTERS })}>
              Сбросить
            </button>
          </section>

          <div className="board-stats">
            <span><strong>{visibleLessons.length}</strong> занятий в сетке</span>
            <span><strong>{visibleUnplaced.length}</strong> непоставленных</span>
            <span>прогон {board.run_id}</span>
            <span>{board.status}</span>
          </div>

          <div className="board-layout">
            <section className="board-grid-card" aria-label="Сетка расписания">
              <div className="board-grid-scroll">
                <ScheduleGrid
                  lessons={visibleLessons}
                  sizeSource={board.lessons}
                  groups={groups}
                  days={days}
                />
              </div>
            </section>

            <aside className="unplaced-panel" aria-label="Непоставленные занятия">
              <div className="unplaced-heading">
                <h2>Непоставленные</h2>
                <span>{visibleUnplaced.length}</span>
              </div>
              <p>Эти занятия есть в результате солвера, но не попали в сетку.</p>
              {visibleUnplaced.length === 0 && <div className="unplaced-empty">Для выбранных фильтров непоставленных занятий нет.</div>}
              <ul>
                {visibleUnplaced.map((item) => (
                  <li key={item.entity_ids[0] || `${item.course_id}-${item.name}`}>
                    <strong>{item.name}</strong>
                    <span>{displayGroups(item.group_ids, 3)}</span>
                    <small>{causeLabel(item.cause_code)} · {item.students_needed ?? "—"} студ.</small>
                    <em>{item.entity_ids[0]}</em>
                  </li>
                ))}
              </ul>
            </aside>
          </div>
        </>
      )}

      <footer className="page-footer"><span>Конструктор расписания ИЕНИМ</span><span>Макет сетки · неделя 1</span></footer>
    </AppShell>
  );
}
