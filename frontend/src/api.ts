import type { ApiResult, RunCreated, RunUpload, Semester, SemesterListResponse } from "./types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000/api").replace(/\/$/, "");
export const USE_MOCK_API = import.meta.env.VITE_USE_MOCK_API === "true";

const demoSemesters: Semester[] = [
  {
    id: "demo-2026-27",
    name: "2026–2027 · весенний семестр",
    is_active: true,
    is_archived: false,
  },
];

async function readError(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: string };
    if (body.detail) return body.detail;
  } catch {
    // Keep a useful status message for non-JSON responses.
  }
  return `Ошибка сервера (${response.status})`;
}

export async function getSemesters(): Promise<ApiResult<Semester[]>> {
  if (USE_MOCK_API) return { data: demoSemesters, source: "mock" };

  const response = await fetch(`${API_BASE}/semesters`);
  if (!response.ok) throw new Error(await readError(response));
  const body = (await response.json()) as SemesterListResponse;
  return { data: body.items ?? [], source: "api" };
}

export async function createRun(input: RunUpload): Promise<RunCreated> {
  const form = new FormData();
  form.append("semester_id", input.semesterId);
  form.append("courses_file", input.coursesFile);
  form.append("rooms_file", input.roomsFile);
  form.append("wishes_file", input.wishesFile);
  if (input.peFile) form.append("pe_file", input.peFile);
  form.append("strategy", "two_phase");
  form.append("max_time_sec", "900");
  form.append("parse_room_occupancy", "false");

  const response = await fetch(`${API_BASE}/runs`, { method: "POST", body: form });
  if (!response.ok) throw new Error(await readError(response));
  return (await response.json()) as RunCreated;
}