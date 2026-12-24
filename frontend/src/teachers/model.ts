import type { CatalogResponse, CatalogTeacher, WishEntry } from "../types";

export interface TeacherSelection {
  teacher: string;
  discipline: string;
  lessonType: string;
}

export interface TeacherWorkspace {
  semesterId: string;
  semesterName: string;
  catalog: CatalogResponse;
  wishes: WishEntry[];
  source: "api" | "mock";
}

function normalizePart(value: string): string {
  return String(value || "").trim().replace(/\s+/g, " ").toLocaleLowerCase("ru");
}

function compareRu(left: string, right: string): number {
  return left.localeCompare(right, "ru");
}

export function entryKey(teacher: string, discipline: string, lessonType: string): string {
  return [normalizePart(teacher), normalizePart(discipline), normalizePart(lessonType)].join("|");
}

export function selectionKey(selection: TeacherSelection): string {
  return entryKey(selection.teacher, selection.discipline, selection.lessonType);
}

export function displayLessonType(value: string): string {
  const text = String(value || "").trim();
  if (!text) return "Тип не указан";
  return text.charAt(0).toLocaleUpperCase("ru") + text.slice(1);
}

export function displaySource(value: string): string {
  const source = String(value || "").trim().toLocaleLowerCase("ru");
  if (source === "import") return "Импорт из Excel";
  if (source === "website" || source === "web") return "Сохранено на сайте";
  return value || "Источник не указан";
}

export function formatTimestamp(value: string | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("ru-RU", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function buildDirectory(catalog: CatalogResponse, wishes: WishEntry[]): CatalogTeacher[] {
  const byTeacher = new Map<string, { teacher: string; disciplines: Map<string, string> }>();

  function add(teacherValue: string, disciplineValue: string) {
    const teacher = String(teacherValue || "").trim();
    if (!teacher) return;
    const teacherKey = normalizePart(teacher);
    const item = byTeacher.get(teacherKey) ?? { teacher, disciplines: new Map<string, string>() };
    byTeacher.set(teacherKey, item);
    const discipline = String(disciplineValue || "").trim();
    if (discipline) {
      const disciplineKey = normalizePart(discipline);
      if (!item.disciplines.has(disciplineKey)) item.disciplines.set(disciplineKey, discipline);
    }
  }

  for (const item of catalog.teachers || []) {
    add(item.teacher, "");
    for (const discipline of item.disciplines || []) add(item.teacher, discipline);
  }
  for (const wish of wishes) add(wish.teacher, wish.discipline);

  return [...byTeacher.values()]
    .map((item) => ({
      teacher: item.teacher,
      disciplines: [...item.disciplines.values()].sort(compareRu),
    }))
    .sort((left, right) => compareRu(left.teacher, right.teacher));
}

export function disciplinesFor(directory: CatalogTeacher[], teacher: string): string[] {
  const item = directory.find((entry) => normalizePart(entry.teacher) === normalizePart(teacher));
  return item ? item.disciplines : [];
}

export function lessonTypesFor(
  catalog: CatalogResponse,
  wishes: WishEntry[],
  teacher: string,
  discipline: string,
): string[] {
  const types: string[] = [];
  const seen = new Set<string>();

  function add(value: string) {
    const type = String(value || "").trim();
    const key = normalizePart(type);
    if (!key || seen.has(key)) return;
    seen.add(key);
    types.push(type);
  }

  for (const type of catalog.lesson_types || []) add(type);
  const extra = wishes
    .filter(
      (wish) =>
        normalizePart(wish.teacher) === normalizePart(teacher) &&
        normalizePart(wish.discipline) === normalizePart(discipline),
    )
    .map((wish) => wish.lesson_type)
    .sort(compareRu);
  for (const type of extra) add(type);
  return types;
}

export function wishesForTeacher(wishes: WishEntry[], teacher: string): WishEntry[] {
  return wishes
    .filter((wish) => normalizePart(wish.teacher) === normalizePart(teacher))
    .sort((left, right) => {
      const byDiscipline = compareRu(left.discipline, right.discipline);
      if (byDiscipline !== 0) return byDiscipline;
      return compareRu(left.lesson_type, right.lesson_type);
    });
}

export function findWish(wishes: WishEntry[], selection: TeacherSelection): WishEntry | null {
  const key = selectionKey(selection);
  const matches = wishes.filter(
    (wish) => entryKey(wish.teacher, wish.discipline, wish.lesson_type) === key,
  );
  if (!matches.length) return null;
  return [...matches].sort((left, right) => compareRu(right.updated_at, left.updated_at))[0];
}

export function pickSelection(
  directory: CatalogTeacher[],
  catalog: CatalogResponse,
  wishes: WishEntry[],
  preferred: Partial<TeacherSelection> = {},
): TeacherSelection | null {
  if (!directory.length) return null;

  const teacherEntry = preferred.teacher
    ? directory.find((item) => normalizePart(item.teacher) === normalizePart(preferred.teacher || ""))
    : undefined;
  const teacherWithWishes = directory.find((item) => wishesForTeacher(wishes, item.teacher).length > 0);
  const teacher = (teacherEntry ?? teacherWithWishes ?? directory[0]).teacher;

  const disciplines = disciplinesFor(directory, teacher);
  const teacherWishes = wishesForTeacher(wishes, teacher);
  const preferredDiscipline = preferred.discipline
    ? disciplines.find((item) => normalizePart(item) === normalizePart(preferred.discipline || ""))
    : undefined;
  const disciplineFromWish = teacherWishes.find((wish) =>
    disciplines.some((item) => normalizePart(item) === normalizePart(wish.discipline)),
  );
  const canonicalDisciplineFromWish = disciplineFromWish
    ? disciplines.find((item) => normalizePart(item) === normalizePart(disciplineFromWish.discipline))
    : undefined;
  const discipline =
    preferredDiscipline
    ?? canonicalDisciplineFromWish
    ?? disciplines[0]
    ?? teacherWishes[0]?.discipline
    ?? "";

  const lessonTypes = lessonTypesFor(catalog, wishes, teacher, discipline);
  const preferredType = preferred.lessonType
    ? lessonTypes.find((item) => normalizePart(item) === normalizePart(preferred.lessonType || ""))
    : undefined;
  const typeFromWish = teacherWishes.find(
    (wish) => normalizePart(wish.discipline) === normalizePart(discipline),
  )?.lesson_type;
  const existingType = typeFromWish
    ? lessonTypes.find((item) => normalizePart(item) === normalizePart(typeFromWish))
    : undefined;
  const lessonType =
    preferredType
    ?? existingType
    ?? lessonTypes[0]
    ?? typeFromWish
    ?? "";

  return { teacher, discipline, lessonType };
}

export function parseSelectionFromHash(hash: string): Partial<TeacherSelection> {
  const queryIndex = hash.indexOf("?");
  if (queryIndex < 0) return {};
  const params = new URLSearchParams(hash.slice(queryIndex + 1));
  const teacher = params.get("teacher")?.trim() || "";
  const discipline = params.get("discipline")?.trim() || "";
  const lessonType = params.get("lessonType")?.trim() || "";
  return { teacher, discipline, lessonType };
}

export function selectionToHash(selection: TeacherSelection): string {
  const params = new URLSearchParams();
  params.set("teacher", selection.teacher);
  params.set("discipline", selection.discipline);
  params.set("lessonType", selection.lessonType);
  return `#teachers?${params.toString()}`;
}
