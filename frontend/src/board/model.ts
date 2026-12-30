import type {
  BoardFilterOptions,
  BoardFilters,
  ReservedEvent,
  SolverLesson,
  UnplacedLesson,
  WeekPattern,
} from "../types";

export const DAYS = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота"] as const;

export const SLOT_INDEXES = [1, 2, 3, 4, 5, 6] as const;

export const SLOT_TIMES: Record<number, string> = {
  1: "09:00-10:35",
  2: "10:50-12:25",
  3: "13:10-14:45",
  4: "15:00-16:35",
  5: "16:50-18:25",
  6: "18:40-20:15",
};

export const SLOT_TIMES_SHEET: Record<number, string> = {
  1: "09.00–10.35",
  2: "10.50–12.25",
  3: "13.10–14.45",
  4: "15.00–16.35",
  5: "16.50–18.25",
  6: "18.40–20.15",
};

const COURSE_COLORS = [
  "#FFF2CC", "#D9EAD3", "#D9EAF7", "#FCE4D6", "#E4DFEC", "#DDEBF7",
  "#E2F0D9", "#F4CCCC", "#EADCF8", "#D9E1F2", "#FCE5CD", "#D0E0E3",
];

export const EMPTY_FILTERS: BoardFilters = {
  group_id: "",
  teacher_id: "",
  room_id: "",
  day: "",
};

export function teacherIdsOf(lesson: SolverLesson): string[] {
  if (lesson.teacher_ids?.length) return lesson.teacher_ids.filter(Boolean);
  return lesson.teacher_id ? [lesson.teacher_id] : [];
}

export function slotRange(lesson: SolverLesson): { start: number; end: number } {
  const start = Number(lesson.slot_index_start || lesson.slot_index || 0);
  const duration = Math.max(1, Number(lesson.duration_slots || 1));
  const end = Number(lesson.slot_index_end || 0);
  return { start, end: end >= start ? end : start + duration - 1 };
}

export function weekPatternType(pattern: WeekPattern | string | undefined): string {
  if (!pattern) return "all";
  if (typeof pattern === "string") return pattern;
  return pattern.type || "all";
}

export function weekLabel(lesson: SolverLesson): string {
  const type = weekPatternType(lesson.week_pattern);
  if (type === "odd") return "нечётные";
  if (type === "even") return "чётные";
  return "все недели";
}

export function displayTeacher(lesson: SolverLesson): string {
  const names = teacherIdsOf(lesson).filter((id) => !id.startsWith("UNKNOWN:"));
  if (names.length) return names.join(", ");
  if (lesson.is_preassigned) return "закреплено заранее";
  return "без преподавателя";
}

export function displayRoom(roomId: string | undefined): string {
  const value = String(roomId || "").trim();
  if (!value) return "—";
  if (value.toUpperCase().startsWith("__ONLINE")) return "Онлайн";
  if (value.toUpperCase().startsWith("__SPORT")) return "Спортзал";
  if (value.toUpperCase().startsWith("__SLOT")) return "Слот";
  return value;
}

export function displayGroups(groupIds: string[], limit = 2): string {
  if (!groupIds.length) return "—";
  if (groupIds.length <= limit) return groupIds.join(", ");
  return `${groupIds.slice(0, limit).join(", ")} +${groupIds.length - limit}`;
}

export function causeLabel(cause: string | undefined): string {
  if (cause === "NO_FEASIBLE_ROOM") return "Нет подходящей аудитории";
  if (cause === "NO_FEASIBLE_SLOT_OR_ROOM") return "Нет свободного слота или аудитории";
  return cause || "Не удалось поставить";
}

export function reservedEventToLesson(event: ReservedEvent, index: number): SolverLesson | null {
  const timeslotId = event.timeslots_ids[0];
  if (!timeslotId) return null;
  const dayIndex = Math.floor((timeslotId - 1) / 6);
  const slot = ((timeslotId - 1) % 6) + 1;
  const day = DAYS[dayIndex];
  if (!day) return null;
  const duration = Math.max(1, Number(event.duration_slots || 1));
  return {
    course_id: event.course_id,
    course_name: event.course_name,
    teacher_ids: event.teacher_ids,
    group_ids: event.group_ids,
    day,
    slot_index: slot,
    slot_index_start: slot,
    slot_index_end: slot + duration - 1,
    timeslots_ids: event.timeslots_ids,
    duration_slots: duration,
    time: SLOT_TIMES[slot],
    room_id: event.room_id,
    venue_type: event.venue_type,
    needs_physical_room: false,
    instance_id: `reserved:${event.course_id}:${timeslotId}:${index}`,
    week_pattern: { type: "all" },
    weeks: event.weeks,
    is_preassigned: true,
  };
}

export function collectLessons(schedule: SolverLesson[], reserved: ReservedEvent[]): SolverLesson[] {
  const reservedLessons = reserved
    .map((event, index) => reservedEventToLesson(event, index))
    .filter((lesson): lesson is SolverLesson => Boolean(lesson));
  return [...schedule, ...reservedLessons];
}

export function filterOptions(lessons: SolverLesson[]): BoardFilterOptions {
  const groups = new Set<string>();
  const teachers = new Set<string>();
  const rooms = new Set<string>();
  const days = new Set<string>();
  for (const lesson of lessons) {
    for (const groupId of lesson.group_ids || []) {
      if (groupId) groups.add(groupId);
    }
    for (const teacherId of teacherIdsOf(lesson)) {
      teachers.add(teacherId);
    }
    if (lesson.room_id) rooms.add(displayRoom(lesson.room_id));
    if (lesson.day) days.add(lesson.day);
  }
  return {
    groups: [...groups].sort((a, b) => a.localeCompare(b, "ru")),
    teachers: [...teachers].sort((a, b) => a.localeCompare(b, "ru")),
    rooms: [...rooms].sort((a, b) => a.localeCompare(b, "ru")),
    days: DAYS.filter((day) => days.has(day)),
  };
}

export function lessonMatchesFilters(lesson: SolverLesson, filters: BoardFilters): boolean {
  if (filters.group_id && !lesson.group_ids.includes(filters.group_id)) return false;
  if (filters.teacher_id && !teacherIdsOf(lesson).includes(filters.teacher_id)) return false;
  if (filters.room_id && displayRoom(lesson.room_id) !== filters.room_id && lesson.room_id !== filters.room_id) return false;
  if (filters.day && lesson.day !== filters.day) return false;
  return true;
}

export function unplacedMatchesFilters(item: UnplacedLesson, filters: BoardFilters): boolean {
  if (filters.group_id && !item.group_ids.includes(filters.group_id)) return false;
  return true;
}

export function warningText(warning: { message?: string; code?: string }): string {
  return String(warning.message || warning.code || "Предупреждение");
}

export function conflictText(conflict: { instance_id: string; reasons: string[] }): string {
  const reasons = conflict.reasons.length ? conflict.reasons.join("; ") : "есть пересечение";
  return conflict.instance_id ? `${conflict.instance_id}: ${reasons}` : reasons;
}

export function visibleDays(filters: BoardFilters): string[] {
  return filters.day ? [filters.day] : [...DAYS];
}

export function lessonsStartingAt(lessons: SolverLesson[], day: string, slot: number): SolverLesson[] {
  return lessons.filter((lesson) => lesson.day === day && slotRange(lesson).start === slot);
}

export function continuationAt(lessons: SolverLesson[], day: string, slot: number): boolean {
  return lessons.some((lesson) => {
    if (lesson.day !== day) return false;
    const { start, end } = slotRange(lesson);
    return start < slot && slot <= end;
  });
}

export function courseLabel(lesson: SolverLesson): string {
  return String(lesson.course_name || "Занятие")
    .replace(/,\s*подгруппа\s+\d+\s*\/\s*\d+\s*$/i, "")
    .replace(/\s*\((?:лекция|практика|лабораторная)\)\s*$/i, "")
    .trim();
}

export function lessonTypeLabel(lesson: SolverLesson): string {
  const match = String(lesson.course_name || "").match(/\((лекция|практика|лабораторная)\)/i);
  if (match) return match[1][0].toLocaleUpperCase("ru") + match[1].slice(1).toLocaleLowerCase("ru");
  const kind = String(lesson.lesson_kind || "").toLocaleLowerCase("ru");
  if (kind.includes("lecture") || kind.includes("лекц")) return "Лекция";
  if (kind.includes("lab") || kind.includes("лаборатор")) return "Лабораторная";
  if (kind.includes("practice") || kind.includes("практ")) return "Практика";
  return "Занятие";
}

export function weeksRangeLabel(lesson: SolverLesson): string {
  const type = weekPatternType(lesson.week_pattern);
  if (type === "odd") return "нечётные нед.";
  if (type === "even") return "чётные нед.";
  const weeks = [...new Set((lesson.weeks || []).map(Number).filter((week) => week > 0))].sort((a, b) => a - b);
  if (!weeks.length) return "";
  if (weeks.length === 16 && weeks[0] === 1 && weeks[15] === 16) return "";
  const ranges: string[] = [];
  let start = weeks[0];
  let previous = weeks[0];
  for (const week of weeks.slice(1)) {
    if (week !== previous + 1) {
      ranges.push(start === previous ? String(start) : `${start}–${previous}`);
      start = week;
    }
    previous = week;
  }
  ranges.push(start === previous ? String(start) : `${start}–${previous}`);
  return `${ranges.join(", ")} нед.`;
}

export function courseColor(lesson: SolverLesson): string {
  const key = String(lesson.course_id || lesson.course_name || "");
  const sum = [...key].reduce((total, char) => total + char.charCodeAt(0), 0);
  return COURSE_COLORS[sum % COURSE_COLORS.length];
}

export function visibleGroups(filters: BoardFilters, groups: string[]): string[] {
  return filters.group_id ? groups.filter((group) => group === filters.group_id) : groups;
}

export function lessonsForGroupSlot(lessons: SolverLesson[], groupId: string, day: string, slot: number): SolverLesson[] {
  return lessons
    .filter((lesson) => {
      if (lesson.day !== day || !lesson.group_ids.includes(groupId)) return false;
      const { start, end } = slotRange(lesson);
      return start <= slot && slot <= end;
    })
    .sort((left, right) => {
      const leftTeam = Number(left.subgroup_index || 0);
      const rightTeam = Number(right.subgroup_index || 0);
      if (leftTeam !== rightTeam) return leftTeam - rightTeam;
      return courseLabel(left).localeCompare(courseLabel(right), "ru");
    });
}

export function groupSizeHint(lessons: SolverLesson[], groupId: string): number | "" {
  const sizes = lessons
    .filter((lesson) => lesson.group_ids.length === 1 && lesson.group_ids[0] === groupId)
    .map((lesson) => Number(lesson.students_needed || 0))
    .filter((size) => size > 0);
  return sizes.length ? Math.max(...sizes) : "";
}
