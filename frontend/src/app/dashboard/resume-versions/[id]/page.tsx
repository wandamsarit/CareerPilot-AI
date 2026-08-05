"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { authApi, clearTokens, jobsApi } from "@/lib/api";
import { AppHeader } from "@/components/app-header";

type VersionContent = {
  status?: string;
  language?: string;
  notes_to_user?: string;
  resume?: {
    summary?: string;
    skills?: Array<{ name: string }>;
    experience?: Array<{
      company: string;
      title: string;
      start_date?: string;
      end_date?: string;
      achievements?: string[];
      description?: string;
    }>;
    projects?: Array<{
      name: string;
      description?: string;
      bullets?: string[];
      technologies?: string[];
    }>;
    education?: Array<{
      institution?: string;
      degree?: string;
      field?: string;
      start_date?: string;
      end_date?: string;
    }>;
    languages?: string[];
    certifications?: Array<{ name?: string; issuer?: string; date?: string }>;
    additional_sections?: Array<{ title?: string; content?: string[] }>;
  };
  differences?: Array<{
    section: string;
    before?: string;
    after?: string;
    change_reason?: string;
  }>;
};

export default function ResumeVersionDetailPage() {
  const params = useParams();
  const versionId = String(params.id || "");
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const me = useQuery({
    queryKey: ["me"],
    queryFn: authApi.me,
    retry: false,
  });

  const version = useQuery({
    queryKey: ["resume-version", versionId],
    queryFn: () => jobsApi.getVersion(versionId),
    enabled: !!me.data && !!versionId,
  });

  useEffect(() => {
    if (me.isError) {
      clearTokens();
      router.replace("/login");
    }
  }, [me.isError, router]);

  if (me.isLoading || version.isLoading) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-horizon text-mist-300">
        Loading…
      </main>
    );
  }

  const content = (version.data?.content || {}) as VersionContent;
  const resume = content.resume;
  const status = version.data?.status || content.status || "unknown";
  const ready = status === "draft_ready";

  return (
    <main className="min-h-screen bg-horizon">
      <AppHeader email={me.data?.email} />

      <div className="mx-auto max-w-6xl space-y-8 px-6 pb-16 pt-10">
        <Link
          href="/dashboard/resume-versions"
          className="text-sm text-sea-500 hover:text-sea-600"
        >
          ← All versions
        </Link>
        {version.isError || !version.data ? (
          <p className="text-red-300">Version not found.</p>
        ) : (
          <>
            <section className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <p className="text-xs uppercase tracking-wider text-sea-400">
                  Tailored resume
                </p>
                <h1 className="mt-2 max-w-3xl font-display text-3xl text-mist-50">
                  {version.data.version_label}
                </h1>
                <p className="mt-2 text-sm text-mist-400">
                  Status:{" "}
                  <span className={ready ? "text-sea-400" : "text-signal-400"}>
                    {status}
                  </span>
                  {" · "}
                  {content.language || "en"}
                  {" · "}
                  {new Date(version.data.generated_at).toLocaleString()}
                </p>
                {content.notes_to_user && (
                  <p className="mt-3 max-w-3xl text-sm text-mist-300">
                    {content.notes_to_user}
                  </p>
                )}
              </div>
              {ready && (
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
                        err instanceof Error ? err.message : "PDF failed"
                      );
                    } finally {
                      setBusy(false);
                    }
                  }}
                  className="rounded-md border border-sea-500/40 bg-sea-500/15 px-4 py-2 text-sm text-sea-300 hover:bg-sea-500/25 disabled:opacity-50"
                >
                  {busy ? "…" : "Download PDF"}
                </button>
              )}
            </section>

            {error && (
              <p className="text-sm text-red-300">{error}</p>
            )}

            {resume?.summary && (
              <section className="border border-white/5 bg-ink-800/40 p-6">
                <h2 className="font-display text-xl text-mist-50">Summary</h2>
                <p className="mt-3 text-sm leading-relaxed text-mist-300">
                  {resume.summary}
                </p>
              </section>
            )}

            {!!resume?.skills?.length && (
              <section className="border border-white/5 bg-ink-800/40 p-6">
                <h2 className="font-display text-xl text-mist-50">Skills</h2>
                <ul className="mt-3 flex flex-wrap gap-2">
                  {resume.skills.map((s) => (
                    <li
                      key={s.name}
                      className="border border-sea-500/20 bg-sea-500/10 px-2.5 py-1 text-sm text-sea-400"
                    >
                      {s.name}
                    </li>
                  ))}
                </ul>
              </section>
            )}

            {!!resume?.experience?.length && (
              <section className="border border-white/5 bg-ink-800/40 p-6">
                <h2 className="font-display text-xl text-mist-50">Experience</h2>
                <ul className="mt-4 space-y-4">
                  {resume.experience.map((exp) => (
                    <li key={`${exp.company}-${exp.title}`}>
                      <p className="text-mist-50">
                        {exp.title} — {exp.company}
                      </p>
                      <p className="text-xs text-mist-400">
                        {[exp.start_date, exp.end_date || "Present"]
                          .filter(Boolean)
                          .join(" – ")}
                      </p>
                      {exp.description && (
                        <p className="mt-1 text-sm text-mist-300">
                          {exp.description}
                        </p>
                      )}
                      <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-mist-300">
                        {(exp.achievements || []).map((a) => (
                          <li key={a}>{a}</li>
                        ))}
                      </ul>
                    </li>
                  ))}
                </ul>
              </section>
            )}

            {!!resume?.projects?.length && (
              <section className="border border-white/5 bg-ink-800/40 p-6">
                <h2 className="font-display text-xl text-mist-50">Projects</h2>
                <ul className="mt-4 space-y-4">
                  {resume.projects.map((p) => (
                    <li key={p.name}>
                      <p className="text-mist-50">{p.name}</p>
                      {p.description && (
                        <p className="mt-1 text-sm text-mist-300">
                          {p.description}
                        </p>
                      )}
                      <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-mist-300">
                        {(p.bullets || []).map((b) => (
                          <li key={b}>{b}</li>
                        ))}
                      </ul>
                      {!!p.technologies?.length && (
                        <p className="mt-1 text-xs text-mist-400">
                          {p.technologies.join(", ")}
                        </p>
                      )}
                    </li>
                  ))}
                </ul>
              </section>
            )}

            {!!resume?.education?.length && (
              <section className="border border-white/5 bg-ink-800/40 p-6">
                <h2 className="font-display text-xl text-mist-50">Education</h2>
                <ul className="mt-3 space-y-2 text-sm text-mist-300">
                  {resume.education.map((e) => (
                    <li key={`${e.institution}-${e.field}`}>
                      {[e.degree, e.field].filter(Boolean).join(", ")}
                      {e.institution ? ` — ${e.institution}` : ""}
                      {e.end_date ? ` (${e.end_date})` : ""}
                    </li>
                  ))}
                </ul>
              </section>
            )}

            {!!resume?.certifications?.length && (
              <section className="border border-white/5 bg-ink-800/40 p-6">
                <h2 className="font-display text-xl text-mist-50">
                  Certifications
                </h2>
                <ul className="mt-3 space-y-2 text-sm text-mist-300">
                  {resume.certifications.map((c) => (
                    <li key={c.name}>
                      {[c.name, c.issuer, c.date].filter(Boolean).join(" — ")}
                    </li>
                  ))}
                </ul>
              </section>
            )}

            {!!resume?.languages?.length && (
              <section className="border border-white/5 bg-ink-800/40 p-6">
                <h2 className="font-display text-xl text-mist-50">Languages</h2>
                <p className="mt-2 text-sm text-mist-300">
                  {resume.languages.join(", ")}
                </p>
              </section>
            )}

            {(resume?.additional_sections || []).map((s) => (
              <section
                key={s.title}
                className="border border-white/5 bg-ink-800/40 p-6"
              >
                <h2 className="font-display text-xl text-mist-50">{s.title}</h2>
                <p className="mt-2 text-sm leading-relaxed text-mist-300">
                  {(s.content || []).join(" ")}
                </p>
              </section>
            ))}

            {!!content.differences?.length && (
              <section className="border border-white/5 bg-ink-800/40 p-6">
                <h2 className="font-display text-xl text-mist-50">
                  What changed
                </h2>
                <ul className="mt-4 space-y-3 text-sm">
                  {content.differences.map((d) => (
                    <li
                      key={`${d.section}-${d.change_reason}`}
                      className="border-b border-white/5 pb-3"
                    >
                      <p className="text-mist-50">{d.section}</p>
                      <p className="text-mist-400">{d.change_reason}</p>
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </>
        )}
      </div>
    </main>
  );
}
