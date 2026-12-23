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
  wishesFile: File;
  peFile?: File | null;
}

export interface ApiResult<T> {
  data: T;
  source: "api" | "mock";
}