import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { createRun, getActiveSemester, getSemesters, USE_MOCK_API } from "../api";
import { AppShell } from "../components/AppShell";
import type { Semester } from "../types";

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

export function UploadPage() {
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
    Promise.all([getSemesters(), getActiveSemester().catch(() => null)])
      .then(([{ data }, active]) => {
        if (!mounted) return;
        const available = data.filter((semester) => !semester.is_archived);
        setSemesters(available);
        const preferred = available.find((semester) => semester.id === active?.id)
          ?? available.find((semester) => semester.is_active)
          ?? available[0];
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
  const [useSaved, setUseSaved] = useState(false);
  const fields = fileFields.filter(field => !useSaved || field.key !== "wishes");
  const readyCount = fields.filter(field => files[field.key]).length;
  const requiredCount = fields.filter((field) => field.required).length;
  const validRequiredCount = fields.filter((field) => field.required && files[field.key]).length;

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
    const missing = fields.filter((field) => field.required && !files[field.key]);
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
    if (!files.courses || !files.rooms || (!useSaved && !files.wishes)) return;

    setSending(true);
    try {
      const run = await createRun({
        semesterId,
        coursesFile: files.courses,
        roomsFile: files.rooms,
        wishesFile: useSaved ? null : files.wishes,
        peFile: files.pe,
      });
      setNotice({ kind: "success", text: `Файлы отправлены. Прогон ${run.run_id} создан.` });
      window.location.hash = `runs?id=${encodeURIComponent(run.run_id)}`;
    } catch (error) {
      setNotice({ kind: "error", text: error instanceof Error ? error.message : "Не удалось отправить файлы на сервер." });
    } finally {
      setSending(false);
    }
  }

  return (
    <AppShell page="upload" crumb="Собрать расписание">
      <section className="page-heading">
        <div>
          <div className="eyebrow">РАСПИСАНИЕ · НОВЫЙ ПРОГОН</div>
          <h1>Собрать расписание</h1>
          <p>Выбери семестр и добавь файлы, на основе которых будет рассчитано расписание.</p>
        </div>
        <div className="heading-art" aria-hidden="true"><span>ПН</span><span>ВТ</span><span>СР</span><b>+</b></div>
      </section>

      {USE_MOCK_API && <div className="demo-banner"><span className="banner-icon">i</span><span><strong>Демо-режим.</strong> Семестр показан из тестовых данных. Для отправки файлов на сервер выключите mock API.</span></div>}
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
            <div className="section-heading-row"><div><h2>Входные файлы</h2><p>Загрузи таблицы Excel. Один файл на каждый раздел.</p></div><span className="file-counter">{readyCount} из {fields.length} добавлено</span></div>
            <label className="field-label" htmlFor="wish-source">Анкеты преподавателей</label>
            <div className="select-wrap" style={{ marginBottom: 16 }}>
              <select id="wish-source" value={useSaved ? "semester" : "file"} disabled={sending}
                onChange={event => { setUseSaved(event.target.value === "semester"); setNotice(null); }}>
                <option value="file">Загрузить файл Excel</option>
                <option value="semester">Использовать анкеты выбранного семестра</option>
              </select>
              <span className="select-chevron">⌄</span>
            </div>
            {useSaved && <p className="notice info">При запуске в прогон попадут все сохранённые анкеты семестра «{selectedSemester?.name}». Последующие правки не изменят этот прогон.</p>}
            <div className="file-grid">
              {fields.map((field) => {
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
    </AppShell>
  );
}
