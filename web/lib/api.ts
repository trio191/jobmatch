// Typed client for the FastAPI backend.

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");
const TOKEN_KEY = "jobmatch_token";

export type JobType = "full_time" | "part_time" | "contract" | "freelance" | "internship";

export interface User {
  id: number;
  name: string;
  email: string;
  is_admin: boolean;
  has_profile: boolean;
}

export interface Profile {
  headline: string;
  summary: string;
  desired_titles: string[];
  skills: string[];
  years_experience: number;
  location: string;
  country: string;
  remote_only: boolean;
  job_types: JobType[];
  min_salary: number | null;
  has_cv?: boolean;
  completeness?: number;
  version?: number;
}

export interface CVParse {
  parsed_with: "llm" | "rules";
  name: string;
  headline: string;
  summary: string;
  desired_titles: string[];
  skills: string[];
  years_experience: number;
  location: string;
  country: string;
  chars: number;
}

export interface JobBrief {
  id: number;
  title: string;
  company: string;
  location: string;
  remote: boolean;
  region: string;
  job_type: string;
  level: string;
  salary_text: string;
  salary_min: number | null;
  salary_max: number | null;
  source: string;
  source_label: string;
  url: string;
  posted_at: string;
  skills: string[];
}

export interface Breakdown {
  semantic: number;
  skills: number;
  title: number | null;
  experience: number;
  location: number;
  job_type_ok: boolean;
  salary_ok: boolean;
}

export type JobStatus = "saved" | "applied" | "hidden";

export interface Match {
  job: JobBrief;
  score: number;
  breakdown: Breakdown;
  matched_skills: string[];
  missing_skills: string[];
  status: JobStatus | null;
}

export interface MatchList {
  items: Match[];
  total: number;
  page: number;
  size: number;
  total_active_jobs: number;
  profile_ready: boolean;
}

export interface JobDetail extends Match {
  description: string;
  category: string;
  tags: string[];
  insight: string;
  insight_source: "ai" | "rules";
}

export interface Insight {
  job_id: number;
  title: string;
  company: string;
  score: number;
  insight: string;
  insight_source: "ai" | "rules";
}

export interface Stats {
  total_active: number;
  by_source: Record<string, number>;
  new_last_24h: number;
  last_run: { status: string; started_at: string; finished_at: string | null; new: number | null; error?: string | null } | null;
  llm_enabled: boolean;
  embedding_backend: string;
  my_saved: number;
  my_applied: number;
}

export interface MatchQuery {
  page?: number;
  size?: number;
  q?: string;
  remote?: boolean | null;
  days?: number | null;
  level?: string;
  job_type?: string;
  min_score?: number;
  status?: "" | JobStatus;
  sort?: "match" | "newest";
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export const tokenStore = {
  get: (): string | null => (typeof window === "undefined" ? null : safe(() => localStorage.getItem(TOKEN_KEY))),
  set: (t: string) => safe(() => localStorage.setItem(TOKEN_KEY, t)),
  clear: () => safe(() => localStorage.removeItem(TOKEN_KEY)),
};

function safe<T>(fn: () => T): T | null {
  try {
    return fn();
  } catch {
    return null;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = tokenStore.get();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");

  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, `Cannot reach the API at ${API_URL}. Is the backend running?`);
  }
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const data = await res.json();
      if (typeof data.detail === "string") msg = data.detail;
      else if (Array.isArray(data.detail)) msg = data.detail.map((d: { msg: string }) => d.msg).join(", ");
    } catch {
      /* not json */
    }
    if (res.status === 401) tokenStore.clear();
    throw new ApiError(res.status, msg || `Request failed (${res.status})`);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

function qs(params: Record<string, unknown>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "" || v === 0) continue;
    sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}

export const api = {
  signup: (name: string, email: string, password: string) =>
    request<{ token: string; user: User }>("/api/auth/signup", {
      method: "POST",
      body: JSON.stringify({ name, email, password }),
    }),
  login: (email: string, password: string) =>
    request<{ token: string; user: User }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  me: () => request<User>("/api/auth/me"),

  getProfile: () => request<Profile | null>("/api/profile"),
  saveProfile: (p: Profile) => request<Profile>("/api/profile", { method: "PUT", body: JSON.stringify(p) }),
  uploadCV: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<CVParse>("/api/profile/cv", { method: "POST", body: fd });
  },
  suggestSkills: (q: string) => request<string[]>(`/api/skills/suggest${qs({ q })}`),

  matches: (q: MatchQuery) => request<MatchList>(`/api/matches${qs({ ...q })}`),
  insights: () => request<Insight[]>("/api/matches/insights"),
  job: (id: number) => request<JobDetail>(`/api/jobs/${id}`),
  setStatus: (id: number, status: JobStatus | "none") =>
    request<{ ok: boolean; status: JobStatus | null }>(`/api/jobs/${id}/status`, {
      method: "POST",
      body: JSON.stringify({ status }),
    }),
  stats: () => request<Stats>("/api/stats"),
  ingest: (sample = false) =>
    request<{ ok: boolean; message: string }>(`/api/admin/ingest${sample ? "?sample=true" : ""}`, { method: "POST" }),
};
