import { API_BASE, getActiveSemester, getSemesters, readError, USE_MOCK_API } from "../api";
import { mockCatalog, mockWishes } from "../mocks/teachersWeek1";
import type { CatalogResponse, Semester, WishEntry, WishListResponse } from "../types";
import type { TeacherWorkspace } from "./model";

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
    data: items.map((item) => ({
      ...item,
      groups: Array.isArray(item.groups) ? item.groups : [],
      equipment: Array.isArray(item.equipment) ? item.equipment : [],
      grid: item.grid && typeof item.grid === "object" ? item.grid : {},
      branch: item.branch || "",
    })),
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

export type WishDraft = Omit<WishEntry, "id" | "source" | "created_at" | "updated_at"> &
  Partial<Pick<WishEntry, "id" | "source" | "created_at" | "updated_at">>;

function wishPayload(entry: WishDraft) {
  return {
    teacher: entry.teacher,
    discipline: entry.discipline,
    lesson_type: entry.lesson_type,
    groups: entry.groups,
    fixed_room: entry.fixed_room ?? null,
    room_campus: entry.room_campus ?? null,
    room_type: entry.room_type ?? null,
    capacity: entry.capacity ?? null,
    equipment: entry.equipment,
    grid: entry.grid,
    branch: entry.branch,
    cannot_reason: entry.cannot_reason ?? "",
    notes: entry.notes ?? "",
  };
}

export async function saveWish(entry: WishDraft): Promise<WishEntry> {
  if (USE_MOCK_API) {
    await delay(MOCK_DELAY_MS);
    const now = new Date().toISOString();
    const saved: WishEntry = {
      ...entry,
      id: entry.id ?? crypto.randomUUID(),
      source: "website",
      created_at: entry.created_at ?? now,
      updated_at: now,
    };
    try {
      const stored = readMockWishes();
      const next = stored.some((item) => item.id === saved.id)
        ? stored.map((item) => (item.id === saved.id ? saved : item))
        : [...stored, saved];
      window.localStorage.setItem(MOCK_STORAGE_KEY, JSON.stringify(next));
    } catch {
      throw new Error("Не удалось сохранить анкету в локальном хранилище браузера.");
    }
    return saved;
  }

  const path = entry.id ? `/wishes/${encodeURIComponent(entry.id)}` : "/wishes";
  const response = await fetch(API_BASE + path, {
    method: entry.id ? "PUT" : "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...wishPayload(entry), semester_id: entry.semester_id }),
  });
  if (!response.ok) throw new Error(await readError(response));
  return (await response.json()) as WishEntry;
}
