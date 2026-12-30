import type { WishEntry, WishPayload } from "../types";
import type { TeacherSelection } from "./model";

export const DAYS = [
  "понедельник",
  "вторник",
  "среда",
  "четверг",
  "пятница",
  "суббота",
] as const;

export type Day = (typeof DAYS)[number];

export function displayDay(day: string): string {
  const text = String(day || "").trim();
  if (!text) return "";
  return text.charAt(0).toLocaleUpperCase("ru") + text.slice(1);
}

export const BRANCHES = ["Тургенева", "Куйбышева"] as const;
export type Branch = (typeof BRANCHES)[number];
export const DEFAULT_BRANCH: Branch = "Тургенева";

export const BRANCH_PAIRS: Record<Branch, number[]> = {
  Тургенева: [1, 2, 3, 4, 5, 6, 7],
  Куйбышева: [1, 2, 3, 4, 5, 6],
};

export const BRANCH_ROOM_CAMPUS: Record<Branch, string> = {
  Тургенева: "Тургенева 4",
  Куйбышева: "Куйбышева 48",
};

export type SlotStatus = "можно" | "нежелательно" | "нельзя";

export const SLOT_STATUSES: SlotStatus[] = ["можно", "нежелательно", "нельзя"];

export const SLOT_META: Record<SlotStatus, { label: string; symbol: string }> = {
  "можно": { label: "Могу", symbol: "✓" },
  "нежелательно": { label: "Нежелательно", symbol: "!" },
  "нельзя": { label: "Не могу", symbol: "×" },
};

export const ROOM_TYPES: { code: string; label: string }[] = [
  { code: "м", label: "Мультимедийная аудитория (м)" },
  { code: "к", label: "Компьютерная аудитория (к)" },
  { code: "лаб", label: "Лабораторная аудитория (лаб)" },
  { code: "без разницы", label: "Без разницы" },
];

export const EQUIPMENT_DEFS: { code: string; label: string }[] = [
  { code: "board", label: "Любая доска" },
  { code: "whiteboard", label: "Маркерная доска" },
  { code: "chalkboard", label: "Меловая доска" },
  { code: "multimedia_board", label: "Мультимедиа доска" },
  { code: "blinds", label: "Жалюзи" },
  { code: "screen", label: "Экран" },
  { code: "acoustic_system", label: "Акустическая система" },
];

const EQUIPMENT_ALIASES: Record<string, string> = {
  "board": "board",
  "любая доска": "board",
  "доска любая": "board",
  "whiteboard": "whiteboard",
  "маркерная доска": "whiteboard",
  "маркерная": "whiteboard",
  "chalkboard": "chalkboard",
  "меловая доска": "chalkboard",
  "меловая": "chalkboard",
  "multimedia_board": "multimedia_board",
  "мультимедиа доска": "multimedia_board",
  "мультимедийная доска": "multimedia_board",
  "blinds": "blinds",
  "жалюзи": "blinds",
  "screen": "screen",
  "экран": "screen",
  "acoustic_system": "acoustic_system",
  "акустическая система": "acoustic_system",
  "акустика": "acoustic_system",
};

export interface EquipmentOption {
  code: string;
  label: string;
}

export interface WishDraft {
  branch: Branch;
  groups: string[];
  grid: Record<string, Record<string, SlotStatus>>;
  cannotReason: string;
  fixedRoom: string;
  roomType: string;
  capacity: string;
  equipment: string[];
  notes: string;
}

export type WishFieldErrors = Partial<Record<"cannotReason" | "capacity" | "identity", string>>;

function normalizeText(value: unknown): string {
  return String(value ?? "").trim();
}

function normalizePart(value: unknown): string {
  return normalizeText(value).replace(/\s+/g, " ").toLocaleLowerCase("ru");
}

export function normalizeBranch(value: unknown): Branch {
  const text = normalizePart(value);
  return BRANCHES.find((branch) => branch.toLocaleLowerCase("ru") === text) ?? DEFAULT_BRANCH;
}

export function roomCampusForBranch(branch: Branch): string {
  return BRANCH_ROOM_CAMPUS[branch];
}

export function pairsForBranch(branch: Branch): number[] {
  return BRANCH_PAIRS[branch];
}

export function normalizeSlotStatus(value: unknown): SlotStatus {
  const text = normalizeText(value).toLocaleLowerCase("ru");
  if (
    text === "нельзя" ||
    text === "blocked" ||
    text === "✕" ||
    text === "x" ||
    text === "х" ||
    text === "🔴"
  ) {
    return "нельзя";
  }
  if (
    text === "нежелательно" ||
    text === "желательно" ||
    text === "хочу" ||
    text === "wanted" ||
    text === "discouraged" ||
    text === "✓" ||
    text === "🟡"
  ) {
    return "нежелательно";
  }
  return "можно";
}

function emptyGrid(branch: Branch): Record<string, Record<string, SlotStatus>> {
  const grid: Record<string, Record<string, SlotStatus>> = {};
  for (const day of DAYS) {
    grid[day] = {};
    for (const pair of pairsForBranch(branch)) grid[day][String(pair)] = "можно";
  }
  return grid;
}

function normalizeGrid(raw: unknown, branch: Branch): Record<string, Record<string, SlotStatus>> {
  const grid = emptyGrid(branch);
  if (!raw || typeof raw !== "object") return grid;
  const source = raw as Record<string, unknown>;
  for (const day of DAYS) {
    const daySource = source[day];
    if (!daySource || typeof daySource !== "object") continue;
    const dayRecord = daySource as Record<string, unknown>;
    for (const pair of pairsForBranch(branch)) {
      const key = String(pair);
      if (key in dayRecord) grid[day][key] = normalizeSlotStatus(dayRecord[key]);
    }
  }
  return grid;
}

export function normalizeEquipmentValue(value: unknown): string {
  const text = normalizeText(value);
  if (!text) return "";
  return EQUIPMENT_ALIASES[text.toLocaleLowerCase("ru")] ?? text;
}

function normalizeEquipmentList(values: unknown): string[] {
  if (!Array.isArray(values)) return [];
  const result: string[] = [];
  const seen = new Set<string>();
  for (const item of values) {
    const code = normalizeEquipmentValue(item);
    if (!code) continue;
    const key = code.toLocaleLowerCase("ru");
    if (seen.has(key)) continue;
    seen.add(key);
    result.push(code);
  }
  return result;
}

export function normalizeRoomType(value: unknown): string {
  const text = normalizePart(value);
  if (!text) return "без разницы";
  if (text === "м" || text === "мультимедийная" || text === "мультимедийная аудитория") return "м";
  if (text === "к" || text === "компьютерная" || text === "компьютерная аудитория") return "к";
  if (
    text === "лаб" ||
    text === "л" ||
    text === "лабораторная" ||
    text === "лабораторная аудитория"
  ) {
    return "лаб";
  }
  return text === "без разницы" ? "без разницы" : normalizeText(value);
}

export function normalizeWishEntry(entry: WishEntry): WishEntry {
  const branch = normalizeBranch(entry.branch);
  return {
    ...entry,
    groups: Array.isArray(entry.groups) ? entry.groups.filter((item) => Boolean(normalizeText(item))) : [],
    equipment: normalizeEquipmentList(entry.equipment),
    grid: normalizeGrid(entry.grid, branch) as unknown as WishEntry["grid"],
    branch,
    fixed_room: entry.fixed_room ?? null,
    room_campus: entry.room_campus ?? null,
    room_type: entry.room_type ? normalizeRoomType(entry.room_type) : null,
    capacity: typeof entry.capacity === "number" ? entry.capacity : null,
    cannot_reason: entry.cannot_reason ?? "",
    notes: entry.notes ?? "",
  };
}

export function normalizeGroups(values: unknown): string[] {
  if (!Array.isArray(values)) return [];
  const result: string[] = [];
  const seen = new Set<string>();
  for (const item of values) {
    const group = normalizeText(item);
    if (!group) continue;
    const key = group.toLocaleLowerCase("ru");
    if (seen.has(key)) continue;
    seen.add(key);
    result.push(group);
  }
  return result;
}

export function createDraftFromWish(wish: WishEntry): WishDraft {
  const normalized = normalizeWishEntry(wish);
  return {
    branch: normalized.branch as Branch,
    groups: normalizeGroups(normalized.groups),
    grid: normalizeGrid(normalized.grid, normalized.branch as Branch),
    cannotReason: normalized.cannot_reason ?? "",
    fixedRoom: normalized.fixed_room ?? "",
    roomType: normalizeRoomType(normalized.room_type),
    capacity: normalized.capacity == null ? "" : String(normalized.capacity),
    equipment: [...normalized.equipment],
    notes: normalized.notes ?? "",
  };
}

export function createEmptyDraft(): WishDraft {
  const branch = DEFAULT_BRANCH;
  return {
    branch,
    groups: [],
    grid: emptyGrid(branch),
    cannotReason: "",
    fixedRoom: "",
    roomType: "без разницы",
    capacity: "",
    equipment: [],
    notes: "",
  };
}

export function changeDraftBranch(draft: WishDraft, nextBranch: Branch): { draft: WishDraft; droppedMarks: number } {
  if (draft.branch === nextBranch) return { draft, droppedMarks: 0 };
  const nextGrid = emptyGrid(nextBranch);
  let droppedMarks = 0;
  for (const day of DAYS) {
    for (const pair of pairsForBranch(nextBranch)) {
      const key = String(pair);
      const previous = draft.grid[day]?.[key];
      nextGrid[day][key] = previous ? normalizeSlotStatus(previous) : "можно";
    }
    for (const pair of pairsForBranch(draft.branch)) {
      if (pairsForBranch(nextBranch).includes(pair)) continue;
      if (normalizeSlotStatus(draft.grid[day]?.[String(pair)]) !== "можно") droppedMarks += 1;
    }
  }
  return { draft: { ...draft, branch: nextBranch, grid: nextGrid }, droppedMarks };
}

export function cycleSlotStatus(status: SlotStatus): SlotStatus {
  const index = SLOT_STATUSES.indexOf(status);
  return SLOT_STATUSES[(index + 1) % SLOT_STATUSES.length];
}

export function countBlockedSlots(draft: WishDraft): number {
  let count = 0;
  for (const day of DAYS) {
    for (const pair of pairsForBranch(draft.branch)) {
      if (draft.grid[day]?.[String(pair)] === "нельзя") count += 1;
    }
  }
  return count;
}

export function draftSignature(draft: WishDraft): string {
  const equipment = [...new Set(draft.equipment.map(normalizeEquipmentValue).filter(Boolean))].sort((left, right) =>
    left.localeCompare(right, "ru"),
  );
  const groups = normalizeGroups(draft.groups).sort((left, right) => left.localeCompare(right, "ru"));
  return JSON.stringify({
    branch: draft.branch,
    groups,
    grid: draft.grid,
    cannotReason: countBlockedSlots(draft) > 0 ? draft.cannotReason.trim() : "",
    fixedRoom: draft.fixedRoom.trim(),
    roomType: normalizeRoomType(draft.roomType),
    capacity: draft.capacity.trim(),
    equipment,
    notes: draft.notes.trim(),
  });
}

export function validateDraft(
  draft: WishDraft,
  selection: TeacherSelection,
  isNew: boolean,
): WishFieldErrors {
  const errors: WishFieldErrors = {};
  if (isNew) {
    if (!selection.teacher.trim() || !selection.discipline.trim() || !selection.lessonType.trim()) {
      errors.identity = "Не выбраны преподаватель, дисциплина или тип занятия.";
    }
  }
  if (countBlockedSlots(draft) > 0 && !draft.cannotReason.trim()) {
    errors.cannotReason = "Укажите причину, если хотя бы одна пара отмечена как «Не могу».";
  }
  const capacityText = draft.capacity.trim();
  if (capacityText) {
    if (!/^\d+$/.test(capacityText)) {
      errors.capacity = "Вместимость должна быть целым неотрицательным числом или пустой.";
    }
  }
  return errors;
}

export function buildWishPayload(
  selection: TeacherSelection,
  draft: WishDraft,
): WishPayload {
  const grid: Record<string, Record<string, string>> = {};
  for (const day of DAYS) {
    grid[day] = {};
    for (const pair of pairsForBranch(draft.branch)) {
      grid[day][String(pair)] = normalizeSlotStatus(draft.grid[day]?.[String(pair)]);
    }
  }
  const capacityText = draft.capacity.trim();
  const fixedRoom = draft.fixedRoom.trim();
  return {
    teacher: selection.teacher.trim(),
    discipline: selection.discipline.trim(),
    lesson_type: selection.lessonType.trim(),
    groups: normalizeGroups(draft.groups),
    fixed_room: fixedRoom || null,
    room_campus: roomCampusForBranch(draft.branch),
    room_type: normalizeRoomType(draft.roomType),
    capacity: capacityText ? Number(capacityText) : null,
    equipment: normalizeEquipmentList(draft.equipment),
    grid,
    branch: draft.branch,
    cannot_reason: countBlockedSlots(draft) > 0 ? draft.cannotReason.trim() : "",
    notes: draft.notes.trim(),
  };
}

export function buildEquipmentOptions(catalogOptions: string[], selected: string[]): EquipmentOption[] {
  const options: EquipmentOption[] = [];
  const seen = new Set<string>();
  const labels = catalogOptions.length
    ? catalogOptions
    : EQUIPMENT_DEFS.map((item) => item.label);

  for (const rawLabel of labels) {
    const labelText = normalizeText(rawLabel);
    if (!labelText) continue;
    const code = normalizeEquipmentValue(labelText);
    const key = code.toLocaleLowerCase("ru");
    if (seen.has(key)) continue;
    seen.add(key);
    const known = EQUIPMENT_DEFS.find((item) => item.code === code);
    options.push({ code, label: known && normalizePart(labelText) === normalizePart(known.code) ? known.label : labelText });
  }

  for (const rawCode of selected) {
    const code = normalizeEquipmentValue(rawCode);
    if (!code) continue;
    const key = code.toLocaleLowerCase("ru");
    if (seen.has(key)) continue;
    seen.add(key);
    options.push({ code, label: code });
  }
  return options;
}

export function displayRoomType(value: string): string {
  const code = normalizeRoomType(value);
  return ROOM_TYPES.find((item) => item.code === code)?.label ?? code;
}
