import { useEffect, useMemo, useState } from "react";
import { USE_MOCK_API } from "../api";
import { AppShell } from "../components/AppShell";
import { WishForm } from "../teachers/WishForm";
import { loadTeacherWorkspace, saveWish, type WishDraft } from "../teachers/api";
import {
  buildDirectory,
  disciplinesFor,
  displayLessonType,
  entryKey,
  findWish,
  lessonTypesFor,
  parseSelectionFromHash,
  pickSelection,
  selectionToHash,
  wishesForTeacher,
  type TeacherSelection,
  type TeacherWorkspace,
} from "../teachers/model";

type Notice = { kind: "success" | "error"; text: string } | null;

export function TeachersPage() {
  const [workspace, setWorkspace] = useState<TeacherWorkspace | null>(null);
  const [selection, setSelection] = useState<TeacherSelection | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [reloadKey, setReloadKey] = useState(0);
  const [draft, setDraft] = useState<WishDraft | null>(null);
  const [notice, setNotice] = useState<Notice>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    setLoadError("");
    setNotice(null);
    setWorkspace(null);
    setSelection(null);

    loadTeacherWorkspace()
      .then((loaded) => {
        if (!mounted) return;
        setWorkspace(loaded);
        const directory = buildDirectory(loaded.catalog, loaded.wishes);
        const preferred = parseSelectionFromHash(window.location.hash);
        setSelection(pickSelection(directory, loaded.catalog, loaded.wishes, preferred));
      })
      .catch((error: unknown) => {
        if (!mounted) return;
        setLoadError(
          error instanceof Error ? error.message : "Не удалось загрузить каталог и анкеты преподавателей.",
        );
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });

    return () => {
      mounted = false;
    };
  }, [reloadKey]);

  useEffect(() => {
    if (!selection) return;
    const nextHash = selectionToHash(selection);
    if (window.location.hash !== nextHash) window.history.replaceState(null, "", nextHash);
  }, [selection]);

  const directory = useMemo(
    () => (workspace ? buildDirectory(workspace.catalog, workspace.wishes) : []),
    [workspace],
  );
  const teacherNames = useMemo(() => directory.map((item) => item.teacher), [directory]);
  const disciplines = useMemo(
    () => (selection ? disciplinesFor(directory, selection.teacher) : []),
    [directory, selection],
  );
  const lessonTypes = useMemo(
    () =>
      workspace && selection
        ? lessonTypesFor(workspace.catalog, workspace.wishes, selection.teacher, selection.discipline)
        : [],
    [workspace, selection],
  );
  const currentWish = useMemo(
    () => (workspace && selection ? findWish(workspace.wishes, selection) : null),
    [workspace, selection],
  );
  const teacherWishes = useMemo(
    () => (workspace && selection ? wishesForTeacher(workspace.wishes, selection.teacher) : []),
    [workspace, selection],
  );
  const currentKey = selection ? entryKey(selection.teacher, selection.discipline, selection.lessonType) : "";

  useEffect(() => {
    if (!workspace) return;
    const loadedWorkspace = workspace;
    function syncFromHash() {
      if (!window.location.hash.startsWith("#teachers") || saving) return;
      const next = pickSelection(
        directory,
        loadedWorkspace.catalog,
        loadedWorkspace.wishes,
        parseSelectionFromHash(window.location.hash),
      );
      if (!next) return;
      setDraft(null);
      setSelection(next);
      setNotice(null);
    }
    window.addEventListener("hashchange", syncFromHash);
    return () => window.removeEventListener("hashchange", syncFromHash);
  }, [directory, saving, workspace]);

  function applySelection(preferred: Partial<TeacherSelection>) {
    if (!workspace || saving) return;
    const next = pickSelection(directory, workspace.catalog, workspace.wishes, preferred);
    if (!next || entryKey(next.teacher, next.discipline, next.lessonType) === currentKey) return;
    if (draft && !window.confirm("Перейти к другой анкете и потерять несохранённые изменения?")) return;
    setDraft(null);
    setSelection(next);
    setNotice(null);
  }

  async function handleSave(entry: WishDraft) {
    if (!workspace || saving) return;
    setSaving(true);
    setNotice(null);
    try {
      const saved = await saveWish(entry);
      setDraft(null);
      setWorkspace((current) =>
        current
          ? {
              ...current,
              wishes: entry.id
                ? current.wishes.map((item) => (item.id === saved.id ? saved : item))
                : [...current.wishes, saved],
            }
          : current,
      );
      setNotice({
        kind: "success",
        text: "Анкета сохранена. Данные останутся при повторном открытии.",
      });
    } catch (error: unknown) {
      setNotice({
        kind: "error",
        text: error instanceof TypeError ? "Сервер недоступен. Проверьте соединение и повторите сохранение."
          : error instanceof Error ? error.message : "Не удалось сохранить анкету.",
      });
    } finally {
      setSaving(false);
    }
  }

  return (
    <AppShell page="teachers" crumb="Анкеты преподавателей">
      <section className="page-heading">
        <div>
          <div className="eyebrow">АНКЕТЫ · ПРЕПОДАВАТЕЛИ</div>
          <h1>Анкеты преподавателей</h1>
          <p>Выбери преподавателя, дисциплину и тип занятия, чтобы открыть нужную анкету семестра.</p>
        </div>
      </section>

      {USE_MOCK_API && (
        <div className="demo-banner">
          <span className="banner-icon">i</span>
          <span>
            <strong>Демо-режим.</strong> Каталог и анкеты показаны из тестовых данных. Сохранение работает локально в
            браузере.
          </span>
        </div>
      )}

      {loading && (
        <div className="notice info" role="status">
          <span className="notice-symbol">i</span>
          Загружаем каталог преподавателей и анкеты выбранного семестра…
        </div>
      )}

      {!loading && loadError && (
        <div className="notice error" role="alert">
          <span className="notice-symbol">!</span>
          {loadError}
          <button type="button" className="notice-action" onClick={() => setReloadKey((value) => value + 1)}>
            Повторить
          </button>
        </div>
      )}

      {!loading && !loadError && workspace && !directory.length && (
        <section className="teacher-questionnaire-card">
          <div className="teacher-empty">
            <span className="teacher-empty-mark">?</span>
            <h2>Каталог преподавателей пуст</h2>
            <p>В семестре «{workspace.semesterName}» пока нет преподавателей, дисциплин и анкет.</p>
            <small>Загрузите нагрузку или анкеты, чтобы выбрать преподавателя.</small>
          </div>
        </section>
      )}

      {!loading && !loadError && workspace && selection && directory.length > 0 && (
        <>
          <section className="section-card teacher-picker-card">
            <div className="section-number">01</div>
            <div className="section-body">
              <div className="section-heading-row">
                <div>
                  <h2>Выбор анкеты</h2>
                  <p>Дисциплины и типы занятий подстраиваются под выбранного преподавателя.</p>
                </div>
                <span className="required-note">{workspace.semesterName}</span>
              </div>

              <div className="teacher-select-grid">
                <label className="teacher-field" htmlFor="teacher-select">
                  <span className="field-label">ФИО преподавателя</span>
                  <div className="select-wrap">
                    <select
                      id="teacher-select"
                      value={selection.teacher}
                      disabled={saving}
                      onChange={(event) => applySelection({ teacher: event.target.value })}
                    >
                      {teacherNames.map((teacher) => (
                        <option key={teacher} value={teacher}>
                          {teacher}
                        </option>
                      ))}
                    </select>
                    <span className="select-chevron">⌄</span>
                  </div>
                </label>

                <label className="teacher-field" htmlFor="discipline-select">
                  <span className="field-label">Дисциплина</span>
                  <div className="select-wrap">
                    <select
                      id="discipline-select"
                      value={selection.discipline}
                      disabled={saving || disciplines.length === 0}
                      onChange={(event) =>
                        applySelection({ teacher: selection.teacher, discipline: event.target.value })
                      }
                    >
                      {disciplines.length === 0 && <option value="">Дисциплины не заданы</option>}
                      {disciplines.map((discipline) => (
                        <option key={discipline} value={discipline}>
                          {discipline}
                        </option>
                      ))}
                    </select>
                    <span className="select-chevron">⌄</span>
                  </div>
                </label>

                <div className="teacher-field">
                  <span className="field-label" id="lesson-type-label">
                    Тип занятия
                  </span>
                  <div
                    className="teacher-type-options"
                    role="group"
                    aria-labelledby="lesson-type-label"
                  >
                    {lessonTypes.length === 0 && <span className="teacher-type-empty">Типы не заданы</span>}
                    {lessonTypes.map((type) => {
                      const active = type === selection.lessonType;
                      return (
                        <button
                          key={type}
                          type="button"
                          className={`teacher-type-button ${active ? "active" : ""}`}
                          aria-pressed={active}
                          disabled={saving}
                          onClick={() =>
                            applySelection({
                              teacher: selection.teacher,
                              discipline: selection.discipline,
                              lessonType: type,
                            })
                          }
                        >
                          {displayLessonType(type)}
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>
            </div>
          </section>

          <div className="teacher-workspace">
            {selection.discipline && selection.lessonType ? (
              <WishForm
                key={currentKey}
                catalog={workspace.catalog}
                value={draft ?? currentWish ?? {
                  semester_id: workspace.semesterId,
                  teacher: selection.teacher,
                  discipline: selection.discipline,
                  lesson_type: selection.lessonType,
                  branch: "Тургенева",
                  groups: [], equipment: [], grid: {},
                }}
                saving={saving}
                notice={notice}
                dirty={Boolean(draft)}
                onChange={(value) => {
                  setDraft(value);
                  setNotice(null);
                }}
                onSave={handleSave}
              />
            ) : (
              <div className="notice info">Выберите дисциплину и тип занятия для заполнения анкеты.</div>
            )}

            <aside className="teacher-nav-card" aria-label="Навигация по анкетам преподавателя">
              <div className="teacher-nav-head">
                <h2>Анкеты преподавателя</h2>
                <span>{teacherWishes.length}</span>
              </div>
              <p>{selection.teacher}</p>
              {teacherWishes.length === 0 ? (
                <div className="teacher-nav-empty">У преподавателя пока нет сохранённых анкет.</div>
              ) : (
                <div className="teacher-nav-list">
                  {teacherWishes.map((wish) => {
                    const key = entryKey(wish.teacher, wish.discipline, wish.lesson_type);
                    const active = key === currentKey;
                    return (
                      <button
                        key={wish.id}
                        type="button"
                        className={`teacher-nav-item ${active ? "active" : ""}`}
                        disabled={saving}
                        aria-current={active ? "true" : undefined}
                        onClick={() =>
                          applySelection({
                            teacher: wish.teacher,
                            discipline: wish.discipline,
                            lessonType: wish.lesson_type,
                          })
                        }
                      >
                        <strong>{wish.discipline}</strong>
                        <span>{displayLessonType(wish.lesson_type)}</span>
                        <small>
                          {wish.groups.length
                            ? `${wish.groups.length} гр. · ${wish.groups.slice(0, 2).join(", ")}${wish.groups.length > 2 ? "…" : ""}`
                            : "Группы не указаны"}
                        </small>
                      </button>
                    );
                  })}
                </div>
              )}
            </aside>
          </div>
        </>
      )}

      <footer className="page-footer">
        <span>Конструктор расписания ИЕНИМ</span>
      </footer>
    </AppShell>
  );
}
