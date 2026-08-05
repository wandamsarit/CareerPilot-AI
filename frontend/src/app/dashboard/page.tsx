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

type Tailored = Awaited<ReturnType<typeof jobsApi.tailor>>["tailored"];

export default function DashboardPage() {
  const router = useRouter();
  const [jobUrl, setJobUrl] = useState("");
  const [jobDesc, setJobDesc] = useState("");
  const [jobId, setJobId] = useState<string | null>(null);
  const [matchResult, setMatchResult] = useState<Awaited<
    ReturnType<typeof jobsApi.match>
  > | null>(null);
  const [tailored, setTailored] = useState<Tailored | null>(null);
  const [versionId, setVersionId] = useState<string | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [revisionNotes, setRevisionNotes] = useState("");
  const [language, setLanguage] = useState<"en" | "he">("en");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [needsManualDescription, setNeedsManualDescription] = useState(false);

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
    setTailored(null);
    setVersionId(null);
    setNeedsManualDescription(false);
    try {
      const job = await jobsApi.analyze({
        url: jobUrl || undefined,
        description: jobDesc || undefined,
      });
      const id = job.id as string;
      setJobId(id);
      const match = await jobsApi.match(id);
      const recs =
        match.recommendations && Object.keys(match.recommendations).length
          ? match.recommendations
          : (match.keyword_analysis?.recommendations as typeof match.recommendations) ||
            {};
      setMatchResult({ ...match, recommendations: recs });
    } catch (err) {
      const message = err instanceof Error ? err.message : "Analysis failed";
      setError(message);
      setNeedsManualDescription(/blocks automated access|paste the job description/i.test(message));
    } finally {
      setBusy(false);
    }
  }

  async function runTailor(extraAnswers?: Record<string, string>) {
    if (!jobId) return;
    setBusy(true);
    setError("");
    try {
      const result = await jobsApi.tailor(jobId, {
        language,
        user_answers: { ...answers, ...(extraAnswers || {}) },
        revision_notes: revisionNotes,
        persist: true,
      });
      setTailored(result.tailored);
      setVersionId(result.version_id);
      stats.refetch();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Tailoring failed");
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
          <Link href="/profile" className="hover:text-mist-50">
            Profile
          </Link>
          <Link href="/dashboard/resume-versions" className="hover:text-mist-50">
            Resume versions
          </Link>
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
            Track matches, tailor resumes with verified evidence only, and review gaps.
          </p>
        </section>

        <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            {
              label: "Active applications",
              value: stats.data?.active_applications ?? "—",
            },
            {
              label: "Avg match score",
              value: stats.data?.avg_match_score ?? "—",
            },
            {
              label: "Upcoming interviews",
              value: stats.data?.upcoming_interviews ?? "—",
            },
            {
              label: "Resume versions",
              value: stats.data?.recent_resume_versions ?? "—",
              href: "/dashboard/resume-versions",
            },
          ].map((item) => {
            const inner = (
              <>
                <p className="text-xs uppercase tracking-wider text-mist-400">
                  {item.label}
                </p>
                <p className="mt-2 font-display text-3xl text-mist-50">
                  {item.value}
                </p>
                {"href" in item && item.href && (
                  <p className="mt-2 text-xs text-sea-400">View all →</p>
                )}
              </>
            );
            const className =
              "border-l-2 border-sea-500/50 bg-ink-800/40 px-5 py-4 transition hover:bg-ink-800/70";
            return "href" in item && item.href ? (
              <Link key={item.label} href={item.href} className={className}>
                {inner}
              </Link>
            ) : (
              <div key={item.label} className={className}>
                {inner}
              </div>
            );
          })}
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
              <div
                className={
                  needsManualDescription
                    ? "rounded-md border-l-2 border-signal-500/60 bg-signal-500/10 px-3 py-2 text-sm text-signal-400"
                    : "rounded-md bg-red-500/10 px-3 py-2 text-sm text-red-300"
                }
              >
                <p>{error}</p>
                {needsManualDescription && (
                  <p className="mt-1 text-mist-300">
                    Sites like Glassdoor, LinkedIn and Indeed block server-side
                    requests. Paste the description below and analyze again.
                  </p>
                )}
              </div>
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
                autoFocus={needsManualDescription}
                placeholder={
                  needsManualDescription
                    ? "Paste the full job description here…"
                    : undefined
                }
                className={
                  needsManualDescription
                    ? "w-full rounded-md border border-signal-500/60 bg-ink-900 px-3 py-2.5 text-mist-50 outline-none focus:border-sea-500"
                    : "w-full rounded-md border border-white/10 bg-ink-900 px-3 py-2.5 text-mist-50 outline-none focus:border-sea-500"
                }
              />
            </label>
            <button
              type="submit"
              disabled={busy || (!jobUrl && !jobDesc)}
              className="rounded-md bg-sea-500 px-5 py-2.5 font-medium text-white hover:bg-sea-400 disabled:opacity-50"
            >
              {busy ? "Working…" : "Analyze & score match"}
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
          <section className="space-y-6 border border-white/5 bg-ink-800/40 p-6">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <h2 className="font-display text-2xl text-mist-50">
                  התאמת משרה · Match result
                </h2>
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

            {(matchResult.recommendations?.summary_he ||
              matchResult.keyword_analysis?.recommendations) && (
              <div className="border-l-2 border-sea-500/50 bg-ink-900/50 px-4 py-3">
                <p className="text-xs uppercase tracking-wider text-sea-400">
                  מה כדאי לעשות
                </p>
                <p className="mt-2 text-mist-100">
                  {matchResult.recommendations?.summary_he ||
                    (matchResult.keyword_analysis.recommendations as { summary_he?: string })
                      ?.summary_he}
                </p>
              </div>
            )}

            <p className="max-w-3xl text-sm leading-relaxed text-mist-300">
              {matchResult.explanation}
            </p>

            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {Object.entries(matchResult.breakdown).map(([k, v]) => (
                <div key={k} className="bg-ink-900/60 px-3 py-2">
                  <p className="text-xs uppercase tracking-wide text-mist-400">
                    {k.replace(/_/g, " ")}
                  </p>
                  <p className="mt-1 text-lg text-mist-50">{v}/10</p>
                </div>
              ))}
            </div>

            {!!(matchResult.recommendations?.matched_strengths || []).length && (
              <div>
                <h3 className="text-sm font-medium text-mist-200">
                  חוזקות שכבר יש לך למשרה
                </h3>
                <ul className="mt-2 flex flex-wrap gap-2">
                  {matchResult.recommendations!.matched_strengths!.map((s) => (
                    <li
                      key={s}
                      className="border border-sea-500/20 bg-sea-500/10 px-2.5 py-1 text-sm text-sea-400"
                    >
                      {s}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {!!(matchResult.recommendations?.learn || []).length && (
              <div>
                <h3 className="font-display text-xl text-mist-50">
                  מה ללמוד / להשלים
                </h3>
                <ul className="mt-3 space-y-3">
                  {matchResult.recommendations!.learn!.map((item) => (
                    <li
                      key={item.skill}
                      className="border-b border-white/5 pb-3 text-sm"
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-mist-50">{item.skill}</span>
                        <span
                          className={
                            item.priority === "high"
                              ? "text-xs text-signal-400"
                              : "text-xs text-mist-400"
                          }
                        >
                          {item.priority === "high" ? "עדיפות גבוהה" : "מומלץ"}
                        </span>
                      </div>
                      <p className="mt-1 text-mist-400">{item.why}</p>
                      <p className="mt-1 text-mist-300">{item.action}</p>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {!!(matchResult.recommendations?.do_now || []).length && (
              <div>
                <h3 className="font-display text-xl text-mist-50">צעדים עכשיו</h3>
                <ol className="mt-3 list-decimal space-y-2 pl-5 text-sm text-mist-300">
                  {matchResult.recommendations!.do_now!.map((step) => (
                    <li key={step}>{step}</li>
                  ))}
                </ol>
              </div>
            )}

            <div>
              <h3 className="text-sm font-medium text-mist-200">מילות מפתח</h3>
              <ul className="mt-3 space-y-2">
                {matchResult.keyword_analysis.items.map((item) => (
                  <li
                    key={item.requirement}
                    className="flex items-center justify-between gap-4 border-b border-white/5 py-2 text-sm"
                  >
                    <span className="text-mist-200">{item.requirement}</span>
                    <span
                      className={
                        item.status === "matched"
                          ? "shrink-0 text-sea-400"
                          : item.status === "unknown"
                            ? "shrink-0 text-signal-400"
                            : "shrink-0 text-red-300"
                      }
                    >
                      {item.status === "matched"
                        ? "קיים"
                        : item.status === "missing"
                          ? "חסר"
                          : item.status}
                    </span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="rounded-md border border-signal-500/30 bg-signal-500/10 p-4">
              <h3 className="font-display text-xl text-mist-50">
                התאמת קורות חיים
              </h3>
              <p className="mt-2 text-sm text-mist-300">
                כפתור ההתאמה יוצר גרסה מותאמת למשרה הזו — רק על בסיס ראיות מהקו״ח /
                GitHub / אישור שלך. בלי להמציא ניסיון.
              </p>
              {!skills.data?.length && (
                <p className="mt-2 text-sm text-signal-400">
                  עדיין אין כישורים בפרופיל —{" "}
                  <Link href="/onboarding" className="underline">
                    העלי קו״ח ב־Onboarding
                  </Link>{" "}
                  ואז חזרי להתאים.
                </p>
              )}
              <div className="mt-4 flex flex-wrap items-center gap-3">
                <label className="text-sm text-mist-300">
                  שפת קורות חיים{" "}
                  <select
                    value={language}
                    onChange={(e) => setLanguage(e.target.value as "en" | "he")}
                    className="ml-2 rounded-md border border-white/10 bg-ink-900 px-2 py-1.5 text-mist-50"
                  >
                    <option value="en">English</option>
                    <option value="he">עברית</option>
                  </select>
                </label>
                <button
                  type="button"
                  disabled={busy || !jobId}
                  onClick={() => runTailor()}
                  className="rounded-md bg-signal-500 px-5 py-2.5 font-medium text-ink-950 hover:bg-signal-400 disabled:opacity-50"
                >
                  {busy ? "מתאים…" : "התאם קורות חיים למשרה"}
                </button>
              </div>
            </div>
          </section>
        )}

        {tailored && (
          <section className="space-y-6 border border-white/5 bg-ink-800/40 p-6">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <h2 className="font-display text-2xl text-mist-50">
                  Tailored resume
                </h2>
                <p className="mt-1 text-sm text-mist-400">
                  Status: <span className="text-sea-400">{tailored.status}</span>
                  {versionId ? ` · version ${versionId.slice(0, 8)}` : ""}
                </p>
                <p className="mt-2 max-w-3xl text-sm text-mist-300">
                  {tailored.notes_to_user}
                </p>
              </div>
              {tailored.status === "draft_ready" && versionId && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={async () => {
                    setBusy(true);
                    setError("");
                    try {
                      await jobsApi.downloadPdf(versionId);
                    } catch (err) {
                      setError(
                        err instanceof Error ? err.message : "PDF download failed"
                      );
                    } finally {
                      setBusy(false);
                    }
                  }}
                  className="rounded-md border border-sea-500/40 bg-sea-500/15 px-4 py-2 text-sm text-sea-300 hover:bg-sea-500/25 disabled:opacity-50"
                >
                  הורד PDF
                </button>
              )}
            </div>

            {tailored.status === "needs_clarification" && (
              <div className="border-l-2 border-signal-500/60 bg-ink-900/50 px-4 py-3">
                <p className="text-xs uppercase tracking-wider text-signal-400">
                  Clarification needed — no draft yet
                </p>
                <p className="mt-2 text-sm text-mist-300">
                  Answer the gaps below. A tailored draft is produced only after
                  these are resolved (yes with evidence, or no).
                </p>
                {tailored.clarification_question && (
                  <>
                    <p className="mt-3 text-mist-100">
                      {tailored.clarification_question.question}
                    </p>
                    <div className="mt-3 flex flex-wrap gap-2">
                      <input
                        value={answers[tailored.clarification_question.id] || ""}
                        onChange={(e) =>
                          setAnswers({
                            ...answers,
                            [tailored.clarification_question!.id]: e.target.value,
                          })
                        }
                        placeholder="Yes / No / short evidence note"
                        className="min-w-[240px] flex-1 rounded-md border border-white/10 bg-ink-950 px-3 py-2 text-mist-50 outline-none focus:border-sea-500"
                      />
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() =>
                          runTailor({
                            [tailored.clarification_question!.id]:
                              answers[tailored.clarification_question!.id] || "yes",
                          })
                        }
                        className="rounded-md bg-sea-500 px-4 py-2 text-white hover:bg-sea-400"
                      >
                        Submit & continue
                      </button>
                    </div>
                  </>
                )}
              </div>
            )}

            {tailored.status === "draft_ready" && (
              <>
            <div>
              <h3 className="font-display text-xl text-mist-50">Summary</h3>
              <p className="mt-2 text-sm leading-relaxed text-mist-300">
                {tailored.resume.summary}
              </p>
            </div>

            <div>
              <h3 className="font-display text-xl text-mist-50">Skills</h3>
              <ul className="mt-3 flex flex-wrap gap-2">
                {tailored.resume.skills.map((s) => (
                  <li
                    key={s.name}
                    className="border border-sea-500/20 bg-sea-500/10 px-2.5 py-1 text-sm text-sea-400"
                    title={s.evidence_source}
                  >
                    {s.name}
                  </li>
                ))}
              </ul>
            </div>

            <div className="space-y-4">
              <h3 className="font-display text-xl text-mist-50">Experience</h3>
              {tailored.resume.experience.map((exp) => (
                <div key={`${exp.company}-${exp.title}`} className="bg-ink-900/40 px-4 py-3">
                  <p className="text-mist-50">
                    {exp.title} · {exp.company}
                  </p>
                  <p className="text-xs text-mist-400">
                    {exp.start_date} – {exp.end_date}
                  </p>
                  <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-mist-300">
                    {exp.achievements.map((a) => (
                      <li key={a}>{a}</li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>

            {!!tailored.resume.projects.length && (
              <div className="space-y-4">
                <h3 className="font-display text-xl text-mist-50">Projects</h3>
                {tailored.resume.projects.map((p) => (
                  <div key={p.name} className="bg-ink-900/40 px-4 py-3">
                    <p className="text-mist-50">{p.name}</p>
                    <p className="mt-1 text-sm text-mist-300">{p.description}</p>
                    {!!p.technologies.length && (
                      <p className="mt-2 text-xs text-sea-400">
                        {p.technologies.join(" · ")}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            )}
              </>
            )}

            {!!tailored.pending_questions.length && (
              <div>
                <h3 className="font-display text-xl text-mist-50">
                  Pending questions
                </h3>
                <ul className="mt-3 space-y-3">
                  {tailored.pending_questions.map((q) => (
                    <li key={q.id} className="border-b border-white/5 pb-3">
                      <p className="text-sm text-mist-200">{q.question}</p>
                      <input
                        value={answers[q.id] || ""}
                        onChange={(e) =>
                          setAnswers({ ...answers, [q.id]: e.target.value })
                        }
                        placeholder="Your answer"
                        className="mt-2 w-full rounded-md border border-white/10 bg-ink-950 px-3 py-2 text-sm text-mist-50 outline-none focus:border-sea-500"
                      />
                    </li>
                  ))}
                </ul>
                {tailored.status === "needs_clarification" && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => runTailor()}
                    className="mt-4 rounded-md bg-signal-500 px-5 py-2.5 font-medium text-ink-950 hover:bg-signal-400 disabled:opacity-50"
                  >
                    Submit all answers
                  </button>
                )}
              </div>
            )}

            {tailored.status === "draft_ready" && !!tailored.differences.length && (
              <div>
                <h3 className="font-display text-xl text-mist-50">Differences</h3>
                <ul className="mt-3 space-y-3">
                  {tailored.differences.map((d) => (
                    <li key={d.section} className="bg-ink-900/40 px-4 py-3 text-sm">
                      <p className="text-sea-400">{d.section}</p>
                      <p className="mt-1 text-mist-400">{d.change_reason}</p>
                      <p className="mt-2 text-mist-500 line-through">{d.before}</p>
                      <p className="text-mist-200">{d.after}</p>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {tailored.status === "draft_ready" && (
            <div className="space-y-3 border-t border-white/5 pt-4">
              <h3 className="font-display text-xl text-mist-50">Revise</h3>
              <p className="text-sm text-mist-400">
                Example: &quot;don&apos;t mention React&quot; or answer pending questions above.
              </p>
              <textarea
                value={revisionNotes}
                onChange={(e) => setRevisionNotes(e.target.value)}
                rows={3}
                placeholder="Revision notes…"
                className="w-full rounded-md border border-white/10 bg-ink-900 px-3 py-2.5 text-mist-50 outline-none focus:border-sea-500"
              />
              <button
                type="button"
                disabled={busy}
                onClick={() => runTailor()}
                className="rounded-md border border-sea-500/40 px-5 py-2.5 text-sea-400 hover:bg-sea-500/10 disabled:opacity-50"
              >
                Apply revisions
              </button>
            </div>
            )}
          </section>
        )}
      </div>
    </main>
  );
}
