"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { profileApi } from "@/lib/api";

export default function OnboardingPage() {
  const router = useRouter();
  const [step, setStep] = useState(1);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [resumeEn, setResumeEn] = useState<File | null>(null);
  const [resumeHe, setResumeHe] = useState<File | null>(null);
  const [form, setForm] = useState({
    github_url: "",
    preferred_job_titles: "",
    preferred_locations: "",
    work_preference: "any",
    seniority: "mid",
    preferred_industries: "",
    languages: "English, Hebrew",
    companies_to_follow: "",
  });

  function splitList(value: string) {
    return value
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      if (resumeEn) await profileApi.uploadResume("en", resumeEn);
      if (resumeHe) await profileApi.uploadResume("he", resumeHe);
      await profileApi.onboarding({
        github_url: form.github_url || null,
        preferred_job_titles: splitList(form.preferred_job_titles),
        preferred_locations: splitList(form.preferred_locations),
        work_preference: form.work_preference,
        seniority: form.seniority,
        preferred_industries: splitList(form.preferred_industries),
        languages: splitList(form.languages),
        companies_to_follow: splitList(form.companies_to_follow),
      });
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Onboarding failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="min-h-screen bg-horizon px-6 py-12">
      <div className="mx-auto max-w-2xl">
        <p className="font-display text-lg text-mist-50">
          CareerPilot<span className="text-sea-400"> AI</span>
        </p>
        <h1 className="mt-4 font-display text-4xl text-mist-50">Onboarding</h1>
        <p className="mt-2 text-mist-400">
          Resumes are uploaded once. Every skill must be backed by evidence.
        </p>

        <div className="mt-8 flex gap-2 text-sm">
          {[1, 2].map((n) => (
            <button
              key={n}
              type="button"
              onClick={() => setStep(n)}
              className={`rounded-md px-3 py-1.5 ${
                step === n
                  ? "bg-sea-500/20 text-sea-400"
                  : "text-mist-400 hover:text-mist-200"
              }`}
            >
              Step {n}
            </button>
          ))}
        </div>

        <form onSubmit={onSubmit} className="mt-6 space-y-5">
          {error && (
            <p className="rounded-md bg-red-500/10 px-3 py-2 text-sm text-red-300">
              {error}
            </p>
          )}

          {step === 1 && (
            <div className="space-y-5 rounded-2xl border border-white/5 bg-ink-800/50 p-6">
              <h2 className="font-display text-xl text-mist-50">Resumes & GitHub</h2>
              <label className="block space-y-1.5 text-sm text-mist-300">
                Resume (English) — PDF or DOCX
                <input
                  type="file"
                  accept=".pdf,.docx,.doc,.txt"
                  onChange={(e) => setResumeEn(e.target.files?.[0] || null)}
                  className="block w-full text-mist-200 file:mr-3 file:rounded-md file:border-0 file:bg-sea-500/20 file:px-3 file:py-1.5 file:text-sea-400"
                />
              </label>
              <label className="block space-y-1.5 text-sm text-mist-300">
                Resume (Hebrew) — PDF or DOCX
                <input
                  type="file"
                  accept=".pdf,.docx,.doc,.txt"
                  onChange={(e) => setResumeHe(e.target.files?.[0] || null)}
                  className="block w-full text-mist-200 file:mr-3 file:rounded-md file:border-0 file:bg-sea-500/20 file:px-3 file:py-1.5 file:text-sea-400"
                />
              </label>
              <label className="block space-y-1.5 text-sm text-mist-300">
                GitHub profile URL
                <input
                  value={form.github_url}
                  onChange={(e) => setForm({ ...form, github_url: e.target.value })}
                  placeholder="https://github.com/username"
                  className="w-full rounded-md border border-white/10 bg-ink-900 px-3 py-2.5 text-mist-50 outline-none focus:border-sea-500"
                />
              </label>
              <button
                type="button"
                onClick={() => setStep(2)}
                className="rounded-md bg-sea-500 px-5 py-2.5 text-white hover:bg-sea-400"
              >
                Next: preferences
              </button>
            </div>
          )}

          {step === 2 && (
            <div className="space-y-5 rounded-2xl border border-white/5 bg-ink-800/50 p-6">
              <h2 className="font-display text-xl text-mist-50">Job preferences</h2>
              {(
                [
                  ["preferred_job_titles", "Preferred job titles (comma-separated)"],
                  ["preferred_locations", "Preferred locations"],
                  ["preferred_industries", "Preferred industries"],
                  ["languages", "Languages"],
                  ["companies_to_follow", "Companies to follow (optional)"],
                ] as const
              ).map(([key, label]) => (
                <label key={key} className="block space-y-1.5 text-sm text-mist-300">
                  {label}
                  <input
                    value={form[key]}
                    onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                    className="w-full rounded-md border border-white/10 bg-ink-900 px-3 py-2.5 text-mist-50 outline-none focus:border-sea-500"
                  />
                </label>
              ))}
              <div className="grid grid-cols-2 gap-4">
                <label className="block space-y-1.5 text-sm text-mist-300">
                  Work preference
                  <select
                    value={form.work_preference}
                    onChange={(e) =>
                      setForm({ ...form, work_preference: e.target.value })
                    }
                    className="w-full rounded-md border border-white/10 bg-ink-900 px-3 py-2.5 text-mist-50 outline-none focus:border-sea-500"
                  >
                    <option value="any">Any</option>
                    <option value="remote">Remote</option>
                    <option value="hybrid">Hybrid</option>
                    <option value="onsite">On-site</option>
                  </select>
                </label>
                <label className="block space-y-1.5 text-sm text-mist-300">
                  Seniority
                  <select
                    value={form.seniority}
                    onChange={(e) => setForm({ ...form, seniority: e.target.value })}
                    className="w-full rounded-md border border-white/10 bg-ink-900 px-3 py-2.5 text-mist-50 outline-none focus:border-sea-500"
                  >
                    {["intern", "junior", "mid", "senior", "lead", "principal"].map(
                      (s) => (
                        <option key={s} value={s}>
                          {s}
                        </option>
                      )
                    )}
                  </select>
                </label>
              </div>
              <button
                type="submit"
                disabled={loading}
                className="rounded-md bg-signal-500 px-5 py-2.5 font-medium text-ink-950 hover:bg-signal-400 disabled:opacity-60"
              >
                {loading ? "Saving…" : "Finish onboarding"}
              </button>
            </div>
          )}
        </form>
      </div>
    </main>
  );
}
