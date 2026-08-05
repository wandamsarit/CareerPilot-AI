"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  authApi,
  clearTokens,
  dashboardApi,
  jobsApi,
  profileApi,
} from "@/lib/api";

export default function DashboardPage() {
  const router = useRouter();
  const [jobUrl, setJobUrl] = useState("");
  const [jobDesc, setJobDesc] = useState("");
  const [matchResult, setMatchResult] = useState<Awaited<
    ReturnType<typeof jobsApi.match>
  > | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const me = useQuery({
    queryKey: ["me"],
    queryFn: authApi.me,
    retry: false,
  });

  const stats = useQuery({
    queryKey: ["dashboard"],
    queryFn: dashboardApi.stats,
    enabled: !!me.data,
  });

  const skills = useQuery({
    queryKey: ["skills"],
    queryFn: profileApi.skills,
    enabled: !!me.data,
  });

  useEffect(() => {
    if (me.isError) {
      clearTokens();
      router.replace("/login");
    }
  }, [me.isError, router]);

  async function analyzeAndMatch(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setMatchResult(null);
    try {
      const job = await jobsApi.analyze({
        url: jobUrl || undefined,
        description: jobDesc || undefined,
      });
      const match = await jobsApi.match(job.id as string);
      setMatchResult(match);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Analysis failed");
    } finally {
      setBusy(false);
    }
  }

  if (me.isLoading) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-horizon text-mist-300">
        Loading…
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-horizon">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-6 py-6">
        <Link href="/" className="font-display text-xl text-mist-50">
          CareerPilot<span className="text-sea-400"> AI</span>
        </Link>
        <div className="flex items-center gap-4 text-sm text-mist-300">
          <span>{me.data?.email}</span>
          <button
            type="button"
            onClick={() => {
              clearTokens();
              router.push("/login");
            }}
            className="text-mist-400 hover:text-mist-50"
          >
            Sign out
          </button>
        </div>
      </header>

      <div className="mx-auto max-w-6xl space-y-10 px-6 pb-16">
        <section>
          <h1 className="font-display text-4xl text-mist-50">Dashboard</h1>
          <p className="mt-2 text-mist-400">
            Track matches, applications, and evidence-backed profile data.
          </p>
        </section>

        <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["Active applications", stats.data?.active_applications ?? "—"],
            ["Avg match score", stats.data?.avg_match_score ?? "—"],
            ["Upcoming interviews", stats.data?.upcoming_interviews ?? "—"],
            ["Resume versions", stats.data?.recent_resume_versions ?? "—"],
          ].map(([label, value]) => (
            <div
              key={label as string}
              className="border-l-2 border-sea-500/50 bg-ink-800/40 px-5 py-4"
            >
              <p className="text-xs uppercase tracking-wider text-mist-400">
                {label}
              </p>
              <p className="mt-2 font-display text-3xl text-mist-50">{value}</p>
            </div>
          ))}
        </section>

        <section className="grid gap-8 lg:grid-cols-2">
          <form
            onSubmit={analyzeAndMatch}
            className="space-y-4 border border-white/5 bg-ink-800/40 p-6"
          >
            <h2 className="font-display text-2xl text-mist-50">Analyze a job</h2>
            <p className="text-sm text-mist-400">
              Paste a job URL or description. Match score is calculated
              deterministically — never guessed by the LLM.
            </p>
            {error && (
              <p className="rounded-md bg-red-500/10 px-3 py-2 text-sm text-red-300">
                {error}
              </p>
            )}
            <label className="block space-y-1.5 text-sm text-mist-300">
              Job URL
              <input
                value={jobUrl}
                onChange={(e) => setJobUrl(e.target.value)}
                placeholder="https://…"
                className="w-full rounded-md border border-white/10 bg-ink-900 px-3 py-2.5 text-mist-50 outline-none focus:border-sea-500"
              />
            </label>
            <label className="block space-y-1.5 text-sm text-mist-300">
              Or paste description
              <textarea
                value={jobDesc}
                onChange={(e) => setJobDesc(e.target.value)}
                rows={6}
                className="w-full rounded-md border border-white/10 bg-ink-900 px-3 py-2.5 text-mist-50 outline-none focus:border-sea-500"
              />
            </label>
            <button
              type="submit"
              disabled={busy || (!jobUrl && !jobDesc)}
              className="rounded-md bg-sea-500 px-5 py-2.5 font-medium text-white hover:bg-sea-400 disabled:opacity-50"
            >
              {busy ? "Analyzing…" : "Analyze & score match"}
            </button>
          </form>

          <div className="space-y-4 border border-white/5 bg-ink-800/40 p-6">
            <h2 className="font-display text-2xl text-mist-50">Verified skills</h2>
            <p className="text-sm text-mist-400">
              Extracted from your resumes with evidence provenance.
            </p>
            <ul className="flex flex-wrap gap-2">
              {(skills.data || []).slice(0, 40).map((s) => (
                <li
                  key={s.id}
                  className="border border-sea-500/20 bg-sea-500/10 px-2.5 py-1 text-sm text-sea-400"
                >
                  {s.name}
                </li>
              ))}
              {!skills.data?.length && (
                <li className="text-sm text-mist-400">
                  No skills yet —{" "}
                  <Link href="/onboarding" className="text-sea-400 underline">
                    complete onboarding
                  </Link>
                </li>
              )}
            </ul>
          </div>
        </section>

        {matchResult && (
          <section className="border border-white/5 bg-ink-800/40 p-6">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <h2 className="font-display text-2xl text-mist-50">Match result</h2>
                <p className="mt-1 text-mist-400">
                  {(matchResult.job?.title as string) || "Job"} @{" "}
                  {(matchResult.job?.company as string) || "Company"}
                </p>
              </div>
              <p className="font-display text-5xl text-signal-400">
                {matchResult.score}
                <span className="text-2xl text-mist-400">/10</span>
              </p>
            </div>
            <p className="mt-4 max-w-3xl text-sm leading-relaxed text-mist-300">
              {matchResult.explanation}
            </p>
            <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {Object.entries(matchResult.breakdown).map(([k, v]) => (
                <div key={k} className="bg-ink-900/60 px-3 py-2">
                  <p className="text-xs uppercase tracking-wide text-mist-400">
                    {k.replace(/_/g, " ")}
                  </p>
                  <p className="mt-1 text-lg text-mist-50">{v}/10</p>
                </div>
              ))}
            </div>
            <div className="mt-6">
              <h3 className="text-sm font-medium text-mist-200">Keywords</h3>
              <ul className="mt-3 space-y-2">
                {matchResult.keyword_analysis.items.map((item) => (
                  <li
                    key={item.requirement}
                    className="flex items-center justify-between border-b border-white/5 py-2 text-sm"
                  >
                    <span className="text-mist-200">{item.requirement}</span>
                    <span
                      className={
                        item.status === "matched"
                          ? "text-sea-400"
                          : item.status === "unknown"
                            ? "text-signal-400"
                            : "text-red-300"
                      }
                    >
                      {item.status}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          </section>
        )}
      </div>
    </main>
  );
}
