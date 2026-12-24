import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { createRun, getSemesters, USE_MOCK_API } from "./api";
import type { Semester } from "./types";

type FileKind = "courses" | "rooms" | "wishes" | "pe";
type Files = Record<FileKind, File | null>;
type Notice = { kind: "success" | "error" | "info"; text: string } | null;

const MAX_FILE_SIZE = 50 * 1024 * 1024;
const fileFields: Array<{
  key: FileKind;
  title: string;
  description: string;
  required: boolean;
  icon: string;
}> = [
  { key: "courses", title: "Нагрузка и группы", description: "Основная таблица занятий и групп", required: true, icon: "01" },
  { key: "rooms", title: "Аудитории", description: "Справочник помещений и вместимости", required: true, icon: "02" },
  { key: "wishes", title: "Анкеты преподавателей", description: "Пожелания по времени и аудиториям", required: true, icon: "03" },
  { key: "pe", title: "Физкультура и закреплённые пары", description: "Файл с заранее занятыми слотами", required: false, icon: "04" },
];

function formatBytes(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} КБ`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} МБ`;
}

function App() {
  const [semesters, setSemesters] = useState<Semester[]>([]);
  const [semesterId, setSemesterId] = useState("");
  const [semesterLoading, setSemesterLoading] = useState(true);
  const [semesterError, setSemesterError] = useState("");
  const [files, setFiles] = useState<Files>({ courses: null, rooms: null, wishes: null, pe: null });
  const [notice, setNotice] = useState<Notice>(null);
  const [sending, setSending] = useState(false);
  const fileRefs = useRef<Record<FileKind, HTMLInputElement | null>>({ courses: null, rooms: null, wishes: null, pe: null });

  useEffect(() => {
    let mounted = true;
    getSemesters()
      .then(({ data }) => {
        if (!mounted) return;
        const available = data.filter((semester) => !semester.is_archived);
        setSemesters(available);
        const preferred = available.find((semester) => semester.is_active) ?? available[0];
        if (preferred) setSemesterId(preferred.id);
        if (available.length === 0) setSemesterError("Сначала создайте или активируйте семестр в системе.");
      })
      .catch((error: unknown) => {
        if (mounted) setSemesterError(error instanceof Error ? error.message : "Не удалось загрузить семестры.");
      })
      .finally(() => {
        if (mounted) setSemesterLoading(false);
      });
    return () => { mounted = false; };
  }, []);

  const selectedSemester = useMemo(
    () => semesters.find((semester) => semester.id === semesterId),
    [semesterId, semesters],
  );
  const readyCount = Object.values(files).filter(Boolean).length;
  const requiredCount = fileFields.filter((field) => field.required).length;
  const validRequiredCount = fileFields.filter((field) => field.required && files[field.key]).length;

  function updateFile(kind: FileKind, file: File | null) {
    setNotice(null);
    if (file) {
      if (!file.name.toLowerCase().endsWith(".xlsx")) {
        setNotice({ kind: "error", text: `Файл «${file.name}» не похож на Excel .xlsx.` });
        return;
      }
      if (file.size > MAX_FILE_SIZE) {
        setNotice({ kind: "error", text: `Файл «${file.name}» больше лимита 50 МБ.` });
        return;
      }
    }
    setFiles((current) => ({ ...current, [kind]: file }));
  }

  function validateFiles(): boolean {
    if (!semesterId) {
      setNotice({ kind: "error", text: "Выбери семестр, для которого собирается расписание." });
      return false;
    }
    const missing = fileFields.filter((field) => field.required && !files[field.key]);
    if (missing.length) {
      setNotice({ kind: "error", text: `Добавь обязательные файлы: ${missing.map((field) => field.title).join(", ")}.` });
      return false;
    }
    return true;
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setNotice(null);
    if (!validateFiles()) return;
    if (USE_MOCK_API) {
      setNotice({ kind: "info", text: "Файлы проверены в браузере. Для отправки на сервер нужен рабочий endpoint создания прогона." });
      return;
    }
    if (!files.courses || !files.rooms || !files.wishes) return;

    setSending(true);
    try {
      const run = await createRun({
        semesterId,
        coursesFile: files.courses,
        roomsFile: files.rooms,
        wishesFile: files.wishes,
        peFile: files.pe,
      });
      setNotice({ kind: "success", text: `Файлы приняты. Прогон ${run.run_id} создан со статусом «${run.status}».` });
    } catch (error) {
      setNotice({ kind: "error", text: error instanceof Error ? error.message : "Не удалось отправить файлы." });
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#top" aria-label="Конструктор расписания ИЕНИМ">
          <span className="brand-mark">И</span>
          <span className="brand-copy"><strong>ИЕНИМ</strong><small>конструктор расписания</small></span>
        </a>
        <div className="side-label">РАБОЧЕЕ ПРОСТРАНСТВО</div>
        <nav className="nav-list" aria-label="Разделы">
          <a className="nav-item active" href="#top"><span className="nav-icon">▦</span>Собрать расписание</a>
          <a className="nav-item muted" href="#semester"><span className="nav-icon">◷</span>Семестры</a>
          <a className="nav-item muted" href="#uploads"><span className="nav-icon">♧</span>Входные файлы</a>
        </nav>
        <div className="sidebar-foot">
          <span className="online-dot" />
          <span><strong>Рабочее место</strong><small>локальная разработка</small></span>
        </div>
      </aside>

      <main className="main-content" id="top">
        <header className="topbar">
          <div className="breadcrumbs"><span>Рабочее пространство</span><span className="crumb-sep">/</span><strong>Собрать расписание</strong></div>
          <span className={`api-pill ${USE_MOCK_API ? "mock" : "live"}`}><i />{USE_MOCK_API ? "Демо-режим" : "Подключение к API"}</span>
        </header>

        <section className="page-heading">
          <div>
            <div className="eyebrow">РАСПИСАНИЕ · НОВЫЙ ПРОГОН</div>
            <h1>Собрать расписание</h1>
            <p>Выбери семестр и добавь файлы, на основе которых будет рассчитано расписание.</p>
          </div>
          <div className="heading-art" aria-hidden="true"><span>ПН</span><span>ВТ</span><span>СР</span><b>+</b></div>
        </section>

        {USE_MOCK_API && <div className="demo-banner"><span className="banner-icon">i</span><span><strong>Демо-режим.</strong> Семестр показан из тестовых данных. Файлы пока проверяются локально, серверный запуск подключится вместе с API.</span></div>}
        {notice && <div className={`notice ${notice.kind}`} role={notice.kind === "error" ? "alert" : "status"}><span className="notice-symbol">{notice.kind === "success" ? "✓" : notice.kind === "error" ? "!" : "i"}</span>{notice.text}<button type="button" className="notice-close" onClick={() => setNotice(null)} aria-label="Закрыть сообщение">×</button></div>}

        <form onSubmit={submit}>
          <section className="section-card semester-card" id="semester">
            <div className="section-number">01</div>
            <div className="section-body">
              <div className="section-heading-row"><div><h2>Период расписания</h2><p>Все входные данные и прогоны будут привязаны к выбранному семестру.</p></div><span className="required-note">Обязательно</span></div>
              <label className="field-label" htmlFor="semester-select">Семестр</label>
              <div className="select-wrap">
                <select id="semester-select" value={semesterId} disabled={semesterLoading || semesters.length === 0} onChange={(event) => { setSemesterId(event.target.value); setNotice(null); }}>
                  {semesterLoading && <option value="">Загружаем семестры…</option>}
                  {!semesterLoading && semesters.length === 0 && <option value="">Семестры не найдены</option>}
                  {semesters.map((semester) => <option value={semester.id} key={semester.id}>{semester.name}{semester.is_active ? " · активный" : ""}</option>)}
                </select>
                <span className="select-chevron">⌄</span>
              </div>
              {semesterError && <p className="field-error">{semesterError}</p>}
              {selectedSemester && <p className="field-help"><span className="status-dot" />{selectedSemester.is_active ? "Активный семестр" : "Архивный семестр недоступен для нового прогона"}</p>}
            </div>
          </section>

          <section className="section-card uploads-card" id="uploads">
            <div className="section-number">02</div>
            <div className="section-body">
              <div className="section-heading-row"><div><h2>Входные файлы</h2><p>Загрузи таблицы Excel. Один файл на каждый раздел.</p></div><span className="file-counter">{readyCount} из 4 добавлено</span></div>
              <div className="file-grid">
                {fileFields.map((field) => {
                  const file = files[field.key];
                  return <div className={`file-card ${file ? "has-file" : ""}`} key={field.key}>
                    <input
                      ref={(element) => { fileRefs.current[field.key] = element; }}
                      className="visually-hidden"
                      type="file"
                      accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                      onChange={(event) => { updateFile(field.key, event.target.files?.[0] ?? null); event.currentTarget.value = ""; }}
                      aria-label={field.title}
                    />
                    <div className="file-card-top"><span className="file-index">{field.icon}</span><span className={`file-state ${file ? "selected" : field.required ? "needed" : "optional"}`}>{file ? "Выбран" : field.required ? "Нужен файл" : "Опционально"}</span></div>
                    <h3>{field.title}{field.required && <span className="asterisk"> *</span>}</h3>
                    <p className="file-description">{field.description}</p>
                    {file ? <div className="file-picked"><span className="xlsx-icon">X</span><span className="file-meta"><strong title={file.name}>{file.name}</strong><small>{formatBytes(file.size)}</small></span><button type="button" className="remove-file" onClick={() => updateFile(field.key, null)} aria-label={`Убрать файл ${file.name}`}>×</button></div> : <button type="button" className="file-select" onClick={() => fileRefs.current[field.key]?.click()}><span>＋</span>Выбрать Excel</button>}
                    {file && <button type="button" className="replace-link" onClick={() => fileRefs.current[field.key]?.click()}>Заменить файл</button>}
                  </div>;
                })}
              </div>
              <div className="upload-hint"><span>i</span><p>Поддерживается формат .xlsx. Максимальный размер файла — 50 МБ. Физкультуру можно приложить отдельно, если пары уже закреплены.</p></div>
              <div className="form-footer">
                <div className="readiness"><span className={`readiness-mark ${validRequiredCount === requiredCount ? "ready" : ""}`}>{validRequiredCount === requiredCount ? "✓" : "○"}</span><span><strong>{validRequiredCount === requiredCount ? "Обязательные файлы добавлены" : `Добавлены ${validRequiredCount} из ${requiredCount} обязательных файлов`}</strong><small>{selectedSemester ? selectedSemester.name : "Выбери семестр выше"}</small></span></div>
                <button className="primary-button" type="submit" disabled={sending || semesterLoading || !semesterId}>{sending ? <><span className="spinner" />Отправляем…</> : <>Проверить и отправить <span>→</span></>}</button>
              </div>
            </div>
          </section>
        </form>
        <footer className="page-footer"><span>Конструктор расписания ИЕНИМ</span><span>Новая рабочая область</span></footer>
      </main>
    </div>
  );
}

export default App;