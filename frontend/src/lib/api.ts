const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export type TokenPair = {
  access_token: string;
  refresh_token: string;
  token_type: string;
};

function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("cp_access_token");
}

export function setTokens(tokens: TokenPair) {
  localStorage.setItem("cp_access_token", tokens.access_token);
  localStorage.setItem("cp_refresh_token", tokens.refresh_token);
}

export function clearTokens() {
  localStorage.removeItem("cp_access_token");
  localStorage.removeItem("cp_refresh_token");
}

export async function api<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const headers = new Headers(options.headers);
  if (!(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const res = await fetch(`${API_URL}/api/v1${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail || JSON.stringify(body);
    } catch {
      /* ignore */
    }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }

  if (res.status === 204) return undefined as T;
  return res.json();
}

export const authApi = {
  register: (email: string, password: string, full_name?: string) =>
    api<TokenPair>("/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password, full_name }),
    }),
  login: (email: string, password: string) =>
    api<TokenPair>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  forgotPassword: (email: string) => api<{message:string; reset_token?:string}>("/auth/forgot-password", {method:"POST", body:JSON.stringify({email})}),
  resetPassword: (reset_token: string, new_password: string) => api<TokenPair>("/auth/reset-password", {method:"POST", body:JSON.stringify({reset_token,new_password})}),
  me: () => api<{ id: string; email: string; full_name?: string }>("/auth/me"),
};

export const profileApi = {
  get: () => api<Record<string, unknown>>("/profile"),
  onboarding: (data: Record<string, unknown>) =>
    api("/onboarding", { method: "POST", body: JSON.stringify(data) }),
  uploadResume: async (language: "en" | "he", file: File) => {
    const form = new FormData();
    form.append("language", language);
    form.append("file", file);
    return api<{ resume: unknown; message: string }>("/resumes", {
      method: "POST",
      body: form,
    });
  },
  listResumes: () => api<unknown[]>("/resumes"),
  skills: () => api<Array<{ id: string; name: string; evidence_source: string }>>("/profile/skills"),
};

export const jobsApi = {
  analyze: (payload: { url?: string; description?: string }) =>
    api<Record<string, unknown>>("/jobs/analyze", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  match: (jobId: string) =>
    api<{
      id: string;
      job_id: string;
      score: number;
      breakdown: Record<string, number>;
      explanation: string;
      keyword_analysis: {
        items: Array<{ requirement: string; status: string; evidence?: string }>;
        matched: number;
        missing: number;
        unknown: number;
      };
      job?: Record<string, unknown>;
    }>(`/jobs/${jobId}/match`, { method: "POST" }),
};

export const dashboardApi = {
  stats: () =>
    api<{
      active_applications: number;
      avg_match_score: number | null;
      upcoming_interviews: number;
      new_relevant_jobs: number;
      recent_resume_versions: number;
      frequent_missing_skills: unknown[];
    }>("/dashboard"),
};

export type Application = {
  id: string; job_id?: string; resume_version_id?: string; application_date: string;
  job_title: string; company: string; location?: string; job_url?: string;
  match_score?: number; match_score_100?: number; notes?: string; status: string;
  source?: string; next_follow_up_date?: string; recruiter_contact?: string;
  interview_date?: string; result?: string; published_date?: string;
  first_seen_date?: string; created_at: string; updated_at: string;
};

export type ApplicationPayload = Omit<Application, "id" | "created_at" | "updated_at"> & { allow_duplicate?: boolean };

export const applicationsApi = {
  list: (params: Record<string, string | number | undefined> = {}) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => value !== undefined && value !== "" && query.set(key, String(value)));
    return api<{items: Application[]; total: number; page: number; page_size: number; pages: number}>(`/applications?${query}`);
  },
  get: (id: string) => api<Application>(`/applications/${id}`),
  forJob: (jobId: string) => api<Application | null>(`/jobs/${jobId}/application`),
  create: (data: ApplicationPayload) => api<Application>("/applications", {method: "POST", body: JSON.stringify(data)}),
  update: (id: string, data: Partial<ApplicationPayload>) => api<Application>(`/applications/${id}`, {method: "PATCH", body: JSON.stringify(data)}),
  updateStatus: (id: string, status: string, note?: string) => api<Application>(`/applications/${id}/status`, {method: "POST", body: JSON.stringify({status, note})}),
  history: (id: string) => api<Array<{id: string; previous_status?: string; new_status: string; note?: string; changed_at: string}>>(`/applications/${id}/status-history`),
  remove: (id: string) => api<void>(`/applications/${id}`, {method: "DELETE"}),
  appendToGoogleSheet: (spreadsheetUrl: string, application: ApplicationPayload, tabName="Applications") =>
    api<{message:string; spreadsheet_id:string}>("/applications/google-sheet", {
      method: "POST",
      body: JSON.stringify({spreadsheet_url: spreadsheetUrl, tab_name: tabName, application}),
    }),
};
