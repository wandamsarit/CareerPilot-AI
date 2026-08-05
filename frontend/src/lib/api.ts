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
