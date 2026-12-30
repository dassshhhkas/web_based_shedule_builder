import { API_BASE, readError, USE_MOCK_API } from "../api";
import boardWeek1 from "../mocks/boardWeek1.json";
import type {
  ApiResult,
  BoardCheckRequest,
  BoardCheckResponse,
  BoardConflict,
  BoardFilterOptions,
  BoardMockResult,
  BoardViewModel,
  SolverLesson,
  UnplacedLesson,
} from "../types";
import { collectLessons, filterOptions } from "./model";

const mockBoard = boardWeek1 as BoardMockResult;

function asStringList(value: unknown): string[] {
  return Array.isArray(value) ? value.map((item) => String(item)).filter(Boolean) : [];
}

function normalizeLesson(raw: Record<string, unknown>): SolverLesson {
  const slot = Number(raw.slot_index_start || raw.slot_index || 0);
  const duration = Math.max(1, Number(raw.duration_slots || 1));
  return {
    course_id: String(raw.course_id || ""),
    course_name: String(raw.course_name || raw.discipline || "Занятие"),
    teacher_id: raw.teacher_id ? String(raw.teacher_id) : undefined,
    teacher_ids: asStringList(raw.teacher_ids),
    teacher_missing: Boolean(raw.teacher_missing),
    teacher_is_placeholder: Boolean(raw.teacher_is_placeholder),
    teaching_mode: raw.teaching_mode ? String(raw.teaching_mode) : undefined,
    lesson_kind: raw.lesson_kind ? String(raw.lesson_kind) : undefined,
    students_needed: raw.students_needed == null ? undefined : Number(raw.students_needed),
    group_ids: asStringList(raw.group_ids),
    day: String(raw.day || ""),
    slot_index: Number(raw.slot_index || slot),
    slot_index_start: slot,
    slot_index_end: Number(raw.slot_index_end || slot + duration - 1),
    timeslots_ids: Array.isArray(raw.timeslots_ids) ? raw.timeslots_ids.map(Number) : undefined,
    duration_slots: duration,
    time: raw.time ? String(raw.time) : undefined,
    room_id: String(raw.room_id || ""),
    venue_type: raw.venue_type ? String(raw.venue_type) : undefined,
    needs_physical_room: raw.needs_physical_room !== false,
    requirements: asStringList(raw.requirements),
    instance_id: String(raw.instance_id || ""),
    week_pattern: (raw.week_pattern as SolverLesson["week_pattern"]) || { type: "all" },
    weeks: Array.isArray(raw.weeks) ? raw.weeks.map(Number) : undefined,
    subgroup_index: raw.subgroup_index == null ? undefined : Number(raw.subgroup_index),
    subgroup_count: raw.subgroup_count == null ? undefined : Number(raw.subgroup_count),
    is_preassigned: Boolean(raw.is_preassigned),
  };
}

function normalizeUnplaced(raw: Record<string, unknown>): UnplacedLesson {
  const entityIds = asStringList(raw.entity_ids);
  const instanceId = String(raw.instance_id || entityIds[0] || "");
  return {
    code: String(raw.code || ""),
    message: String(raw.message || ""),
    course_id: String(raw.course_id || ""),
    entity_ids: instanceId && !entityIds.includes(instanceId) ? [instanceId, ...entityIds] : entityIds,
    instance_id: instanceId,
    name: String(raw.name || raw.course_id || "Занятие"),
    group_ids: asStringList(raw.group_ids),
    students_needed: raw.students_needed == null ? undefined : Number(raw.students_needed),
    requirements: asStringList(raw.requirements),
    cause_code: raw.cause_code ? String(raw.cause_code) : undefined,
  };
}

function normalizeConflicts(value: unknown): BoardConflict[] {
  if (!Array.isArray(value)) return [];
  return value.map((item) => {
    const row = (item || {}) as Record<string, unknown>;
    return {
      instance_id: String(row.instance_id || ""),
      reasons: asStringList(row.reasons),
    };
  });
}

function roomsFromLessons(lessons: SolverLesson[]): string[] {
  return [...new Set(lessons.map((lesson) => lesson.room_id).filter(Boolean))].sort((a, b) => a.localeCompare(b, "ru"));
}

export function unplacedInstanceId(item: UnplacedLesson): string {
  return item.instance_id || item.entity_ids[0] || "";
}

export async function getBoardMock(): Promise<ApiResult<BoardViewModel>> {
  const lessons = collectLessons(mockBoard.schedule, mockBoard.reserved_events);
  return {
    source: "mock",
    data: {
      run_id: mockBoard.run_id,
      semester_id: mockBoard.semester_id,
      status: mockBoard.status,
      lessons,
      unplaced: mockBoard.unplaced,
      filters: filterOptions(lessons),
      available_rooms: roomsFromLessons(lessons),
      conflicts: [],
      meta: mockBoard.meta,
    },
  };
}

export async function getBoard(runId: string): Promise<ApiResult<BoardViewModel>> {
  if (USE_MOCK_API) return getBoardMock();

  const response = await fetch(`${API_BASE}/board/${encodeURIComponent(runId)}`);
  if (!response.ok) throw new Error(await readError(response));
  const body = (await response.json()) as {
    run_id: string;
    semester_id: string;
    filters?: Partial<BoardFilterOptions>;
    lessons?: Record<string, unknown>[];
    unplaced?: Record<string, unknown>[];
    conflicts?: unknown;
    available_rooms?: string[];
    meta?: BoardMockResult["meta"] & { status?: string };
  };
  const lessons = (body.lessons || []).map(normalizeLesson);
  const filters = body.filters
    ? {
        groups: body.filters.groups || [],
        teachers: body.filters.teachers || [],
        rooms: body.filters.rooms || [],
        days: body.filters.days || [],
      }
    : filterOptions(lessons);
  return {
    source: "api",
    data: {
      run_id: body.run_id,
      semester_id: body.semester_id,
      status: String(body.meta?.status || "done"),
      lessons,
      unplaced: (body.unplaced || []).map(normalizeUnplaced),
      filters,
      available_rooms: body.available_rooms?.length ? body.available_rooms : roomsFromLessons(lessons),
      conflicts: normalizeConflicts(body.conflicts),
      meta: body.meta || {},
    },
  };
}

export async function requestPlacement(runId: string, payload: BoardCheckRequest, action: "check" | "place"): Promise<BoardCheckResponse> {
  const path = action === "place" ? "place?save=true" : "check";
  const response = await fetch(`${API_BASE}/board/${encodeURIComponent(runId)}/${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) throw new Error(await readError(response));
  const body = (await response.json()) as Partial<BoardCheckResponse>;
  return {
    ok: Boolean(body.ok),
    conflicts: normalizeConflicts(body.conflicts),
    warnings: Array.isArray(body.warnings) ? body.warnings : [],
  };
}
