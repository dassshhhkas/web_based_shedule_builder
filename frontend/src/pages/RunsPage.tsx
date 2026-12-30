import { useEffect, useState } from "react";
import { artifactUrl, getRun, getSemesters, listRuns, USE_MOCK_API } from "../api";
import { AppShell } from "../components/AppShell";
import type { RunStatus, ScheduleRun, Semester } from "../types";

const labels: Record<RunStatus, string> = {
  queued: "В очереди",
  running: "Рассчитывается",
  done: "Завершён",
  failed: "Ошибка",
};

function dateLabel(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("ru-RU");
}

function RunDetails({ id }: { id: string }) {
  const [run, setRun] = useState<ScheduleRun | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    const controller = new AbortController();
    async function refresh() {
      let terminal = false;
      try {
        const data = await getRun(id, controller.signal);
        if (stopped) return;
        setRun(data);
        setError("");
        terminal = data.status === "done" || data.status === "failed";
      } catch (reason) {
        if (stopped) return;
        setError(reason instanceof Error ? reason.message : "Не удалось получить статус.");
      }
      if (!stopped && !terminal) timer = setTimeout(refresh, 3000);
    }
    void refresh();
    return () => { stopped = true; controller.abort(); clearTimeout(timer); };
  }, [id]);
  return <section className="section-card"><div className="section-body">
    <h2>Прогон {id}</h2>
    {error && <p role="alert">{error} Повторяем подключение.</p>}
    {!run && !error && <p>Загружаем статус…</p>}
    {run && <>
      <p role="status"><strong>{labels[run.status]}</strong>{run.status === "done" && run.is_partial ? " · частичный результат" : ""}</p>
      <p>{run.progress_message}</p>
      {run.error_message && <p role="alert">{run.error_message}</p>}
      <p>Занятий {run.lessons_count ?? "—"} · непоставленных {run.unplaced_count ?? "—"}</p>
      {run.status === "done" && <div className="run-actions">
        <a href={artifactUrl(id, "schedule.xlsx")} download>Скачать Excel</a>
        <a href={artifactUrl(id, "result.json")} download>Скачать JSON</a>
        <a href={`#board?id=${encodeURIComponent(id)}`}>Открыть сетку</a>
      </div>}
    </>}
  </div></section>;
}

export function RunsPage() {
  const id = new URLSearchParams(window.location.hash.split("?")[1] || "").get("id");
  const [semesters, setSemesters] = useState<Semester[]>([]);
  const [semesterId, setSemesterId] = useState("");
  const [runs, setRuns] = useState<ScheduleRun[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    if (USE_MOCK_API) { setLoading(false); return; }
    let live = true;
    getSemesters().then(({ data }) => {
      if (!live) return;
      const available = data.filter(s => !s.is_archived);
      setSemesters(available);
      setSemesterId((available.find(s => s.is_active) ?? available[0])?.id || "");
      setLoading(false);
    }).catch(e => { if (live) { setError(String(e)); setLoading(false); } });
    return () => { live = false; };
  }, []);
  useEffect(() => {
    if (!semesterId) return;
    let live = true;
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      try {
        const data = await listRuns(semesterId, offset);
        if (!live) return;
        setRuns(data.items); setTotal(data.total); setError(""); setLoading(false);
        if (data.items.some(r => r.status === "queued" || r.status === "running"))
          timer = setTimeout(refresh, 5000);
      } catch (e) {
        if (live) { setError(e instanceof Error ? e.message : String(e)); setLoading(false); }
      }
    }
    setLoading(true);
    void refresh();
    return () => { live = false; clearTimeout(timer); };
  }, [semesterId, offset]);
  return <AppShell page="runs" crumb="Прогоны">
    <section className="page-heading"><div><div className="eyebrow">РАСПИСАНИЕ</div><h1>Прогоны</h1><p>История расчётов и результаты.</p></div></section>
    {USE_MOCK_API ? <p>Для истории прогонов подключите API.</p> : id ? <>
      <p><a href="#runs">← Все прогоны</a></p><RunDetails key={id} id={id} />
    </> : <>
      <label>Семестр <select value={semesterId} onChange={e => { setSemesterId(e.target.value); setOffset(0); }}>
        {semesters.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
      </select></label>
      {loading && <p role="status">Загружаем…</p>}
      {error && <p role="alert">{error}</p>}
      {!loading && !error && runs.length === 0 && <p>Прогонов пока нет.</p>}
      <div className="run-list">{runs.map(run => <article className="section-card" key={run.id}><div className="section-body">
        <strong><a href={`#runs?id=${encodeURIComponent(run.id)}`}>{dateLabel(run.created_at)}</a></strong>
        <p>{labels[run.status]} · {run.courses_name || run.id}</p>
        <p>{run.progress_message}</p>
      </div></article>)}</div>
      <div className="run-actions">
        <button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 50))}>Назад</button>
        <button disabled={offset + 50 >= total} onClick={() => setOffset(offset + 50)}>Далее</button>
      </div>
    </>}
  </AppShell>;
}