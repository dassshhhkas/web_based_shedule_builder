import { useEffect, useMemo, useState } from "react";
import { USE_MOCK_API } from "../api";
import { AppShell } from "../components/AppShell";
import { loadTeacherWorkspace, saveWish } from "../teachers/api";
import {
  buildDirectory,
  disciplinesFor,
  displayLessonType,
  displaySource,
  entryKey,
  findWish,
  formatTimestamp,
  lessonTypesFor,
  parseSelectionFromHash,
  pickSelection,
  selectionToHash,
  wishesForTeacher,
  type TeacherSelection,
  type TeacherWorkspace,
} from "../teachers/model";
import { QuestionnaireEditor } from "../teachers/QuestionnaireEditor";
import {
  buildEquipmentOptions,
  buildWishPayload,
  countBlockedSlots,
  createDraftFromWish,
  createEmptyDraft,
  draftSignature,
  validateDraft,
  type WishDraft,
  type WishFieldErrors,
} from "../teachers/wishModel";

type Notice = { kind: "success" | "error" | "info"; text: string } | null;
type SaveStatus = "idle" | "saving" | "saved" | "error";

export function TeachersPage() {
  const [workspace, setWorkspace] = useState<TeacherWorkspace | null>(null);
  const [selection, setSelection] = useState<TeacherSelection | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [reloadKey, setReloadKey] = useState(0);
  const [notice, setNotice] = useState<Notice>(null);
  const [saveStatus, setSaveStatus] = useState<SaveStatus>("idle");
  const [draft, setDraft] = useState<WishDraft | null>(null);
  const [baseSignature, setBaseSignature] = useState("");
  const [createMode, setCreateMode] = useState(false);
  const [errors, setErrors] = useState<WishFieldErrors>({});
  const [pendingSelection, setPendingSelection] = useState<TeacherSelection | null>(null);

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    setLoadError("");
    setNotice(null);
    setSaveStatus("idle");
    setDraft(null);
    setBaseSignature("");
    setCreateMode(false);
    setErrors({});
    setPendingSelection(null);
    setWorkspace(null);
    setSelection(null);

    loadTeacherWorkspace()
      .then((loaded) => {
        if (!mounted) return;
        setWorkspace(loaded);
        const directory = buildDirectory(loaded.catalog, loaded.wishes);
        const preferred = parseSelectionFromHash(window.location.hash);
        const nextSelection = pickSelection(directory, loaded.catalog, loaded.wishes, preferred);
        setSelection(nextSelection);
        const nextWish = nextSelection ? findWish(loaded.wishes, nextSelection) : null;
        if (nextWish) {
          const nextDraft = createDraftFromWish(nextWish);
          setDraft(nextDraft);
          setBaseSignature(draftSignature(nextDraft));
        }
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
  const saving = saveStatus === "saving";
  const editingNew = createMode && !currentWish;
  const dirty = Boolean(draft) && draftSignature(draft as WishDraft) !== baseSignature;
  const equipmentOptions = useMemo(
    () => buildEquipmentOptions(workspace?.catalog.equipment_options ?? [], draft?.equipment ?? []),
    [workspace?.catalog.equipment_options, draft?.equipment],
  );

  useEffect(() => {
    if (!workspace) return;
    if (currentWish) {
      const nextDraft = createDraftFromWish(currentWish);
      setDraft(nextDraft);
      setBaseSignature(draftSignature(nextDraft));
      setErrors({});
      setCreateMode(false);
    } else {
      setDraft(null);
      setBaseSignature("");
      setErrors({});
    }
  }, [workspace, currentWish, currentKey]);

  useEffect(() => {
    if (!dirty) return;
    function handleBeforeUnload(event: BeforeUnloadEvent) {
      event.preventDefault();
      event.returnValue = "";
    }
    window.addEventListener("beforeunload", handleBeforeUnload);
    return () => window.removeEventListener("beforeunload", handleBeforeUnload);
  }, [dirty]);

  function commitSelection(next: TeacherSelection) {
    const nextWish = workspace ? findWish(workspace.wishes, next) : null;
    setSelection(next);
    if (nextWish) {
      const nextDraft = createDraftFromWish(nextWish);
      setDraft(nextDraft);
      setBaseSignature(draftSignature(nextDraft));
    } else {
      setDraft(null);
      setBaseSignature("");
    }
    setNotice(null);
    setSaveStatus("idle");
    setErrors({});
    setPendingSelection(null);
    setCreateMode(false);
  }

  function applySelection(preferred: Partial<TeacherSelection>) {
    if (!workspace || saving) return;
    const next = pickSelection(directory, workspace.catalog, workspace.wishes, preferred);
    if (!next) return;
    if (selection && entryKey(next.teacher, next.discipline, next.lessonType) === currentKey) {
      setPendingSelection(null);
      return;
    }
    if (dirty) {
      setPendingSelection(next);
      return;
    }
    commitSelection(next);
  }

  useEffect(() => {
    if (!workspace) return;
    function syncFromHash() {
      if (!window.location.hash.startsWith("#teachers") || saveStatus === "saving") return;
      const next = pickSelection(
        directory,
        workspace!.catalog,
        workspace!.wishes,
        parseSelectionFromHash(window.location.hash),
      );
      if (!next) return;
      if (selection && entryKey(next.teacher, next.discipline, next.lessonType) === currentKey) return;
      if (dirty) {
        setPendingSelection(next);
        if (selection) window.history.replaceState(null, "", selectionToHash(selection));
        return;
      }
      commitSelection(next);
    }
    window.addEventListener("hashchange", syncFromHash);
    return () => window.removeEventListener("hashchange", syncFromHash);
  }, [directory, saveStatus, workspace, selection, currentKey, dirty]);

  function handleCreate() {
    if (!selection || saving) return;
    setCreateMode(true);
    setDraft(createEmptyDraft());
    setBaseSignature("");
    setErrors({});
    setNotice(null);
    setSaveStatus("idle");
    setPendingSelection(null);
  }

  function handleCancelCreate() {
    setCreateMode(false);
    setDraft(null);
    setBaseSignature("");
    setErrors({});
    setNotice(null);
    setSaveStatus("idle");
  }

  function handleReset() {
    if (currentWish) {
      const next = createDraftFromWish(currentWish);
      setDraft(next);
    } else if (editingNew) {
      setDraft(createEmptyDraft());
    }
    setErrors({});
    setNotice(null);
    setSaveStatus("idle");
  }

  function handleBranchDropped(count: number) {
    setNotice({
      kind: "info",
      text: `Сетка перестроена под новую площадку: сброшено отметок за 7-ю пару — ${count}.`,
    });
  }

  async function handleSave() {
    if (!workspace || !selection || !draft || saving) return;
    const validation = validateDraft(draft, selection, editingNew);
    if (Object.keys(validation).length > 0) {
      setErrors(validation);
      setSaveStatus("idle");
      setNotice({
        kind: "error",
        text:
          validation.cannotReason ??
          validation.capacity ??
          validation.identity ??
          "Проверьте заполнение анкеты.",
      });
      window.requestAnimationFrame(() => {
        const targetId = validation.cannotReason
          ? "wish-cannot-reason"
          : validation.capacity
            ? "wish-capacity"
            : "wish-branch";
        document.getElementById(targetId)?.focus();
      });
      return;
    }

    setErrors({});
    setSaveStatus("saving");
    setNotice(null);
    const payload = buildWishPayload(selection, draft);
    try {
      const saved = await saveWish(currentWish?.id ?? null, payload, workspace.semesterId);
      setWorkspace((current) => {
        if (!current) return current;
        const exists = current.wishes.some((item) => item.id === saved.id);
        return {
          ...current,
          wishes: exists
            ? current.wishes.map((item) => (item.id === saved.id ? saved : item))
            : [...current.wishes, saved],
        };
      });
      const savedDraft = createDraftFromWish(saved);
      setDraft(savedDraft);
      setBaseSignature(draftSignature(savedDraft));
      setCreateMode(false);
      setSaveStatus("saved");
      setNotice({
        kind: "success",
        text: "Анкета сохранена. Значения останутся при повторном открытии анкеты.",
      });
    } catch (error: unknown) {
      setSaveStatus("error");
      setNotice({
        kind: "error",
        text: error instanceof Error ? error.message : "Не удалось сохранить анкету.",
      });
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

      {notice && (
        <div
          className={`notice ${notice.kind}`}
          role={notice.kind === "error" ? "alert" : "status"}
        >
          <span className="notice-symbol">{notice.kind === "success" ? "✓" : notice.kind === "error" ? "!" : "i"}</span>
          {notice.text}
          <button
            type="button"
            className="notice-close"
            onClick={() => setNotice(null)}
            aria-label="Закрыть сообщение"
          >
            ×
          </button>
        </div>
      )}

      {pendingSelection && (
        <div className="notice info teacher-guard" role="alert">
          <span className="notice-symbol">!</span>
          <span>
            В текущей анкете есть несохранённые изменения. Перейти к «{pendingSelection.discipline} ·{" "}
            {displayLessonType(pendingSelection.lessonType)}»?
          </span>
          <div className="teacher-guard-actions">
            <button type="button" className="notice-action" onClick={() => commitSelection(pendingSelection)}>
              Перейти без сохранения
            </button>
            <button type="button" className="notice-action" onClick={() => setPendingSelection(null)}>
              Остаться
            </button>
          </div>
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
            {(currentWish || (editingNew && draft)) && draft ? (
              <section className="teacher-questionnaire-card" aria-label="Открытая анкета">
                <div className="teacher-card-head">
                  <div>
                    <h2>{currentWish?.discipline ?? selection.discipline}</h2>
                    <div className="teacher-head-meta">
                      <span>
                        <strong>Источник:</strong>{" "}
                        {currentWish ? displaySource(currentWish.source) : "появится после сохранения"}
                      </span>
                      <span>
                        <strong>Последнее сохранение:</strong>{" "}
                        {currentWish ? formatTimestamp(currentWish.updated_at) : "—"}
                      </span>
                    </div>
                  </div>
                  <span className="teacher-status-badge">
                    {editingNew ? "Новая анкета" : "Анкета найдена"}
                  </span>
                </div>

                <QuestionnaireEditor
                  draft={draft}
                  isNew={editingNew}
                  disabled={saving}
                  dirty={dirty}
                  saveStatus={saveStatus}
                  errors={errors}
                  equipmentOptions={equipmentOptions}
                  onChange={(next) => {
                    setDraft(next);
                    setErrors((current) => {
                      if (!Object.keys(current).length) return current;
                      const updated = { ...current };
                      if (
                        updated.cannotReason &&
                        (countBlockedSlots(next) === 0 || next.cannotReason.trim())
                      ) {
                        delete updated.cannotReason;
                      }
                      if (updated.capacity && /^\d*$/.test(next.capacity.trim())) delete updated.capacity;
                      return updated;
                    });
                    setSaveStatus((current) => (current === "saved" || current === "error" ? "idle" : current));
                  }}
                  onBranchDropped={handleBranchDropped}
                  onReset={handleReset}
                  onCancelCreate={handleCancelCreate}
                  onSave={handleSave}
                />
              </section>
            ) : (
              <section className="teacher-questionnaire-card" aria-live="polite">
                <div className="teacher-empty">
                  <span className="teacher-empty-mark">?</span>
                  <h2>Анкета не найдена</h2>
                  <p>
                    Для сочетания «{selection.teacher} · {selection.discipline} ·{" "}
                    {displayLessonType(selection.lessonType)}» в семестре «{workspace.semesterName}» ещё нет анкеты.
                  </p>
                  <small>Создайте новую анкету — она появится в списке после сохранения.</small>
                  <button
                    type="button"
                    className="primary-button teacher-create-button"
                    disabled={!selection.teacher || !selection.discipline || !selection.lessonType}
                    onClick={handleCreate}
                  >
                    Создать анкету <span>+</span>
                  </button>
                </div>
              </section>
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
