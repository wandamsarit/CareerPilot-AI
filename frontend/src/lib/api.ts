const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export type TokenPair = {
  access_token: string;
  refresh_token: string;
  token_type: string;
};

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("cp_access_token");
}

function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("cp_refresh_token");
}

export function setTokens(tokens: TokenPair) {
  localStorage.setItem("cp_access_token", tokens.access_token);
  localStorage.setItem("cp_refresh_token", tokens.refresh_token);
}

export function clearTokens() {
  localStorage.removeItem("cp_access_token");
  localStorage.removeItem("cp_refresh_token");
}

// Concurrent 401s must share a single refresh call, otherwise parallel requests
// each rotate the token and invalidate each other.
let refreshInFlight: Promise<boolean> | null = null;

function refreshTokens(): Promise<boolean> {
  if (refreshInFlight) return refreshInFlight;

  const refresh_token = getRefreshToken();
  if (!refresh_token) return Promise.resolve(false);

  refreshInFlight = (async () => {
    try {
      const res = await fetch(`${API_URL}/api/v1/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token }),
      });
      if (!res.ok) return false;
      setTokens(await res.json());
      return true;
    } catch {
      return false;
    } finally {
      refreshInFlight = null;
    }
  })();

  return refreshInFlight;
}

const AUTH_FREE_PATHS = [
  "/auth/login",
  "/auth/register",
  "/auth/refresh",
  "/auth/forgot-password",
  "/auth/reset-password",
];

export async function api<T>(
  path: string,
  options: RequestInit = {},
  allowRetry = true
): Promise<T> {
  const headers = new Headers(options.headers);
  if (!(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);

  let res: Response;
  try {
    res = await fetch(`${API_URL}/api/v1${path}`, {
      ...options,
      headers,
    });
  } catch {
    throw new ApiError(
      "Cannot reach the server. Make sure the API is running on " + API_URL,
      0
    );
  }

  if (
    res.status === 401 &&
    allowRetry &&
    !AUTH_FREE_PATHS.some((p) => path.startsWith(p))
  ) {
    if (await refreshTokens()) {
      return api<T>(path, options, false);
    }
    clearTokens();
  }

  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail || JSON.stringify(body);
    } catch {
      /* ignore */
    }
    throw new ApiError(
      typeof detail === "string" ? detail : JSON.stringify(detail),
      res.status
    );
  }

  if (res.status === 204) return undefined as T;
  return res.json();
}

export const authApi = {
  register: (email: string, password: string, full_name?: string) =>
    api<TokenPair>("/auth/register", {
      method: "POST",
      body: JSON.stringify({
        email: email.trim().toLowerCase(),
        password,
        full_name,
      }),
    }),
  login: (email: string, password: string) =>
    api<TokenPair>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email: email.trim().toLowerCase(), password }),
    }),
  me: () => api<{ id: string; email: string; full_name?: string }>("/auth/me"),
  isLoggedIn: () => Boolean(getToken()),
  forgotPassword: (email: string) =>
    api<{ message: string; reset_token?: string | null }>(
      "/auth/forgot-password",
      {
        method: "POST",
        body: JSON.stringify({ email: email.trim().toLowerCase() }),
      }
    ),
  resetPassword: (reset_token: string, new_password: string) =>
    api<TokenPair>("/auth/reset-password", {
      method: "POST",
      body: JSON.stringify({ reset_token, new_password }),
    }),
  changePassword: (current_password: string, new_password: string) =>
    api<{ message: string }>("/auth/change-password", {
      method: "POST",
      body: JSON.stringify({ current_password, new_password }),
    }),
};

export const profileApi = {
  get: () =>
    api<{
      id: string;
      user_id: string;
      email?: string;
      full_name?: string | null;
      github_url?: string | null;
      preferred_job_titles: string[];
      preferred_locations: string[];
      work_preference: string;
      seniority?: string | null;
      preferred_industries: string[];
      languages: string[];
      companies_to_follow: string[];
      personal_info: {
        full_name?: string;
        email?: string;
        phone?: string;
        address?: string;
        location?: string;
        linkedin_url?: string;
        linkedin?: string;
        github_url?: string;
        website?: string;
        portfolio_url?: string;
      };
      summary_en?: string | null;
      summary_he?: string | null;
      structured_profile: Record<string, unknown>;
      onboarding_completed: boolean;
    }>("/profile"),
  update: (data: Record<string, unknown>) =>
    api<Record<string, unknown>>("/profile", {
      method: "PATCH",
      body: JSON.stringify(data),
    }),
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
  reparseResume: (resumeId: string) =>
    api<{ resume: unknown; message: string }>(`/resumes/${resumeId}/reparse`, {
      method: "POST",
    }),
  listResumes: () =>
    api<
      Array<{
        id: string;
        language: string;
        original_filename: string;
        content_type: string;
        is_original: boolean;
        created_at: string;
      }>
    >("/resumes"),
  downloadResume: async (resumeId: string, fallbackName = "resume.pdf") => {
    const token = getToken();
    const res = await fetch(`${API_URL}/api/v1/resumes/${resumeId}/download`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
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
    const blob = await res.blob();
    const disposition = res.headers.get("Content-Disposition") || "";
    const match = /filename="?([^"]+)"?/.exec(disposition);
    const filename = match?.[1] || fallbackName;
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  },
  skills: () =>
    api<Array<{ id: string; name: string; evidence_source: string }>>(
      "/profile/skills"
    ),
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
        atomic_required?: string[];
        recommendations?: Record<string, unknown>;
      };
      recommendations?: {
        summary_he?: string;
        summary_en?: string;
        learn?: Array<{
          skill: string;
          priority: string;
          why: string;
          action: string;
        }>;
        do_now?: string[];
        confirm_if_true?: string[];
        matched_strengths?: string[];
        priority_gaps?: string[];
      };
      job?: Record<string, unknown>;
    }>(`/jobs/${jobId}/match`, { method: "POST" }),
  tailor: (
    jobId: string,
    payload: {
      language?: string;
      exclude_terms?: string[];
      add_claims?: string[];
      user_answers?: Record<string, string>;
      revision_notes?: string;
      persist?: boolean;
    } = {}
  ) =>
    api<{
      version_id: string | null;
      tailored: {
        status: string;
        language: string;
        resume: {
          summary: string;
          skills: Array<{ name: string; evidence_source: string }>;
          experience: Array<{
            company: string;
            title: string;
            start_date: string;
            end_date: string;
            achievements: string[];
          }>;
          projects: Array<{
            name: string;
            description: string;
            bullets: string[];
            technologies: string[];
          }>;
          education: Array<{
            institution: string;
            degree: string;
            field: string;
            start_date?: string;
            end_date?: string;
          }>;
          languages: string[];
          certifications: Array<{ name: string; issuer?: string; date?: string }>;
          additional_sections: Array<{ title: string; content: string[] }>;
        };
        job_fit_map: Array<{ requirement: string; status: string; notes?: string }>;
        pending_questions: Array<{
          id: string;
          topic: string;
          question: string;
          related_requirement: string;
        }>;
        suggested_resume_gaps: Array<{
          requirement: string;
          why_it_helps: string;
          ask_user: string;
        }>;
        match_improvements: Array<{
          requirement: string;
          how_addressed: string;
          section: string;
        }>;
        differences: Array<{
          section: string;
          before: string;
          after: string;
          change_reason: string;
        }>;
        clarification_question: {
          id: string;
          topic: string;
          question: string;
        } | null;
        notes_to_user: string;
        excluded_terms: string[];
      };
    }>(`/jobs/${jobId}/tailor`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  downloadPdf: async (versionId: string) => {
    const token = getToken();
    const res = await fetch(
      `${API_URL}/api/v1/resume-versions/${versionId}/pdf`,
      {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      }
    );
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
    const blob = await res.blob();
    const disposition = res.headers.get("Content-Disposition") || "";
    const match = /filename="?([^"]+)"?/.exec(disposition);
    const filename = match?.[1] || "tailored_resume.pdf";
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  },
  listVersions: () =>
    api<
      Array<{
        id: string;
        job_id: string | null;
        version_label: string;
        status: string | null;
        generated_at: string;
        content: {
          status?: string;
          language?: string;
          resume?: {
            summary?: string;
            skills?: Array<{ name: string }>;
          };
          notes_to_user?: string;
          differences?: Array<{ section: string }>;
        };
        differences: Record<string, unknown> | unknown[];
      }>
    >("/resume-versions"),
  getVersion: (versionId: string) =>
    api<{
      id: string;
      job_id: string | null;
      version_label: string;
      status: string | null;
      generated_at: string;
      content: Record<string, unknown>;
      differences: Record<string, unknown> | unknown[];
    }>(`/resume-versions/${versionId}`),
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
