import { API_BASE, getActiveSemester, getSemesters, readError, USE_MOCK_API } from "../api";
import { mockCatalog, mockWishes } from "../mocks/teachersWeek1";
import type { CatalogResponse, Semester, WishEntry, WishListResponse, WishPayload } from "../types";
import type { TeacherWorkspace } from "./model";
import { normalizeWishEntry } from "./wishModel";

const MOCK_STORAGE_KEY = "ienim.teacher-wishes.v1";
const MOCK_DELAY_MS = 350;

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

function readMockWishes(): WishEntry[] {
  try {
    const stored = window.localStorage.getItem(MOCK_STORAGE_KEY);
    if (!stored) return mockWishes.map((wish) => ({ ...wish }));
    const parsed = JSON.parse(stored) as unknown;
    if (!Array.isArray(parsed)) return mockWishes.map((wish) => ({ ...wish }));
    const valid = parsed.filter(
      (item): item is WishEntry =>
        Boolean(item) &&
        typeof item === "object" &&
        typeof (item as WishEntry).id === "string" &&
        typeof (item as WishEntry).teacher === "string" &&
        typeof (item as WishEntry).discipline === "string" &&
        typeof (item as WishEntry).lesson_type === "string",
    );
    return valid.length ? valid : mockWishes.map((wish) => ({ ...wish }));
  } catch {
    return mockWishes.map((wish) => ({ ...wish }));
  }
}

function getMockCatalog(semesterId: string): CatalogResponse {
  return { ...mockCatalog, semester_id: semesterId };
}

function getMockWishes(semesterId: string): WishEntry[] {
  return readMockWishes()
    .filter((wish) => !wish.semester_id || wish.semester_id === semesterId)
    .map((wish) => ({ ...wish, semester_id: wish.semester_id || semesterId }));
}

async function fetchCatalog(semesterId: string): Promise<{ data: CatalogResponse; source: "api" | "mock" }> {
  if (USE_MOCK_API) {
    await delay(MOCK_DELAY_MS);
    return { data: getMockCatalog(semesterId), source: "mock" };
  }
  const response = await fetch(`${API_BASE}/catalog?semester_id=${encodeURIComponent(semesterId)}`);
  if (!response.ok) throw new Error(await readError(response));
  const raw = (await response.json()) as Partial<CatalogResponse>;
  return {
    source: "api",
    data: {
      semester_id: raw.semester_id || semesterId,
      teachers: raw.teachers || [],
      lesson_types: raw.lesson_types || [],
      room_types: raw.room_types || [],
      equipment_options: raw.equipment_options || [],
    },
  };
}

async function fetchWishes(semesterId: string): Promise<{ data: WishEntry[]; source: "api" | "mock" }> {
  if (USE_MOCK_API) {
    await delay(MOCK_DELAY_MS);
    return { data: getMockWishes(semesterId), source: "mock" };
  }
  const response = await fetch(`${API_BASE}/wishes?semester_id=${encodeURIComponent(semesterId)}`);
  if (!response.ok) throw new Error(await readError(response));
  const body = (await response.json()) as Partial<WishListResponse>;
  const items = Array.isArray(body.items) ? body.items : [];
  return {
    source: "api",
    data: items.map((item) => normalizeWishEntry(item)),
  };
}

function chooseSemester(semesters: Semester[], active: Semester | null): Semester | null {
  const available = semesters.filter((semester) => !semester.is_archived);
  return (
    available.find((semester) => semester.id === active?.id)
    ?? available.find((semester) => semester.is_active)
    ?? available[0]
    ?? null
  );
}

export async function loadTeacherWorkspace(): Promise<TeacherWorkspace> {
  const [{ data: semesters }, active] = await Promise.all([
    getSemesters(),
    getActiveSemester().catch(() => null),
  ]);
  const semester = chooseSemester(semesters, active);
  if (!semester) {
    throw new Error("Нет доступного семестра. Сначала создайте или активируйте семестр в системе.");
  }

  const [catalogResult, wishesResult] = await Promise.all([
    fetchCatalog(semester.id),
    fetchWishes(semester.id),
  ]);
  return {
    semesterId: semester.id,
    semesterName: semester.name,
    catalog: catalogResult.data,
    wishes: wishesResult.data,
    source: catalogResult.source === "mock" || wishesResult.source === "mock" ? "mock" : "api",
  };
}

function saveErrorMessage(status: number, detail: string): string {
  if (status === 404) {
    return "Анкета или семестр не найдены на сервере. Обновите страницу и попробуйте снова.";
  }
  if (status === 409) {
    return "Анкета для этой связки преподавателя, дисциплины и типа занятия уже существует.";
  }
  if (status === 422) {
    return `Сервер отклонил данные анкеты: ${detail}`;
  }
  if (status === 400) {
    return `Некорректный запрос: ${detail}`;
  }
  return detail || "Не удалось сохранить анкету.";
}

export async function saveWish(
  entryId: string | null,
  payload: WishPayload,
  semesterId: string,
): Promise<WishEntry> {
  if (USE_MOCK_API) {
    await delay(MOCK_DELAY_MS);
    const now = new Date().toISOString();
    const stored = readMockWishes();
    const existing = entryId ? stored.find((item) => item.id === entryId) : undefined;
    const id = entryId ?? `wish-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
    const saved = normalizeWishEntry({
      id,
      semester_id: existing?.semester_id || semesterId,
      ...payload,
      source: "website",
      created_at: existing?.created_at || now,
      updated_at: now,
    });
    const next = existing
      ? stored.map((item) => (item.id === saved.id ? saved : item))
      : [...stored, saved];
    try {
      window.localStorage.setItem(MOCK_STORAGE_KEY, JSON.stringify(next));
    } catch {
      throw new Error("Не удалось сохранить анкету в локальном хранилище браузера.");
    }
    return saved;
  }

  const url = entryId
    ? `${API_BASE}/wishes/${encodeURIComponent(entryId)}`
    : `${API_BASE}/wishes`;
  const response = await fetch(url, {
    method: entryId ? "PUT" : "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...payload, semester_id: semesterId }),
  });
  if (!response.ok) {
    throw new Error(saveErrorMessage(response.status, await readError(response)));
  }
  return normalizeWishEntry((await response.json()) as WishEntry);
}
