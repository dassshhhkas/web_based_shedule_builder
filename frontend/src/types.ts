export interface Semester {
  id: string;
  name: string;
  is_active: boolean;
  is_archived: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface SemesterListResponse {
  items: Semester[];
}

export interface RunCreated {
  run_id: string;
  semester_id: string;
  status: "queued" | "running" | "done" | "failed";
}

export interface RunUpload {
  semesterId: string;
  coursesFile: File;
  roomsFile: File;
  wishesFile: File | null;
  peFile?: File | null;
}

export interface ApiResult<T> {
  data: T;
  source: "api" | "mock";
}

export interface CatalogTeacher {
  teacher: string;
  disciplines: string[];
}

export interface CatalogResponse {
  semester_id: string;
  teachers: CatalogTeacher[];
  lesson_types: string[];
  room_types: string[];
  equipment_options: string[];
}

export interface WishEntry {
  id: string;
  semester_id: string;
  teacher: string;
  discipline: string;
  lesson_type: string;
  groups: string[];
  fixed_room?: string | null;
  room_campus?: string | null;
  room_type?: string | null;
  capacity?: number | null;
  equipment: string[];
  grid: Record<string, Record<string, string>>;
  branch: string;
  cannot_reason?: string;
  notes?: string;
  source: string;
  created_at: string;
  updated_at: string;
}

export interface WishListResponse {
  items: WishEntry[];
  total: number;
}

export type WeekPatternType = "all" | "odd" | "even" | string;

export interface WeekPattern {
  type: WeekPatternType;
}

export interface SolverLesson {
  course_id: string;
  course_name: string;
  teacher_id?: string;
  teacher_ids?: string[];
  teacher_missing?: boolean;
  teacher_is_placeholder?: boolean;
  teaching_mode?: string;
  lesson_kind?: string;
  students_needed?: number;
  group_ids: string[];
  day: string;
  slot_index: number;
  slot_index_start: number;
  slot_index_end: number;
  timeslots_ids?: number[];
  duration_slots: number;
  time?: string;
  room_id: string;
  venue_type?: string;
  needs_physical_room?: boolean;
  requirements?: string[];
  instance_id: string;
  week_pattern?: WeekPattern | string;
  weeks?: number[];
  subgroup_index?: number;
  subgroup_count?: number;
  is_preassigned?: boolean;
}

export interface UnplacedLesson {
  code: string;
  message: string;
  course_id: string;
  entity_ids: string[];
  instance_id?: string;
  name: string;
  group_ids: string[];
  students_needed?: number;
  requirements?: string[];
  cause_code?: string;
}

export interface BoardConflict {
  instance_id: string;
  reasons: string[];
}

export interface BoardWarning {
  code?: string;
  message?: string;
  entity_ids?: string[];
  [key: string]: unknown;
}

export interface BoardCheckRequest {
  instance_id: string;
  day: string;
  slot_index: number;
  room_id?: string | null;
}

export interface BoardCheckResponse {
  ok: boolean;
  conflicts: BoardConflict[];
  warnings: BoardWarning[];
}

export interface ReservedEvent {
  course_id: string;
  course_name: string;
  lesson_type?: string;
  teacher_ids: string[];
  group_ids: string[];
  timeslots_ids: number[];
  weeks?: number[];
  duration_slots: number;
  venue_type?: string;
  room_id: string;
  is_preassigned?: boolean;
}

export interface BoardMockResult {
  run_id: string;
  semester_id: string;
  status: string;
  schedule: SolverLesson[];
  unplaced: UnplacedLesson[];
  reserved_events: ReservedEvent[];
  meta: {
    lessons_count?: number;
    unplaced_instances?: number;
    unplaced_warning_count?: number;
    solver_status?: string;
    source?: string;
    note?: string;
  };
}

export interface BoardFilters {
  group_id: string;
  teacher_id: string;
  room_id: string;
  day: string;
}

export interface BoardFilterOptions {
  groups: string[];
  teachers: string[];
  rooms: string[];
  days: string[];
}

export interface BoardViewModel {
  run_id: string;
  semester_id: string;
  status: string;
  lessons: SolverLesson[];
  unplaced: UnplacedLesson[];
  filters: BoardFilterOptions;
  available_rooms: string[];
  conflicts: BoardConflict[];
  meta: BoardMockResult["meta"];
}

export interface BoardSlotSelection {
  day: string;
  slot: number;
  group_id: string;
}
export type RunStatus = "queued" | "running" | "done" | "failed";

export interface ScheduleRun {
  id: string;
  semester_id: string;
  status: RunStatus;
  strategy: string;
  max_time_sec: number;
  courses_name?: string | null;
  rooms_name?: string | null;
  desires_name?: string | null;
  pe_name?: string | null;
  progress_message?: string | null;
  error_message?: string | null;
  lessons_count?: number | null;
  unplaced_count?: number | null;
  warnings_count?: number | null;
  errors_count?: number | null;
  solve_time_sec?: number | null;
  is_partial: boolean;
  created_at: string;
  started_at?: string | null;
  finished_at?: string | null;
}

export interface RunListResponse {
  items: ScheduleRun[];
  total: number;
}