"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { authApi, clearTokens, jobsApi } from "@/lib/api";

function formatDate(iso: string) {
  try {
    return new Date(iso).toLocaleString(undefined, {
      dateStyle: "medium",
      timeStyle: "short",
    });
  } catch {
    return iso;
  }
}

function shortLabel(label: string) {
  if (!label) return "Untitled version";
  return label.length > 90 ? `${label.slice(0, 90)}…` : label;
}

export default function ResumeVersionsPage() {
  const router = useRouter();
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState("");

  const me = useQuery({
    queryKey: ["me"],
    queryFn: authApi.me,
    retry: false,
  });

  const versions = useQuery({
    queryKey: ["resume-versions"],
    queryFn: jobsApi.listVersions,
    enabled: !!me.data,
  });

  useEffect(() => {
    if (me.isError) {
      clearTokens();
      router.replace("/login");
    }
  }, [me.isError, router]);

  async function downloadPdf(id: string) {
    setBusyId(id);
    setError("");
    try {
      await jobsApi.downloadPdf(id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "PDF download failed");
    } finally {
      setBusyId(null);
    }
  }

  if (me.isLoading || versions.isLoading) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-horizon text-mist-300">
        Loading…
      </main>
    );
  }

  const items = versions.data || [];

  return (
    <main className="min-h-screen bg-horizon">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-6 py-6">
        <Link href="/" className="font-display text-xl text-mist-50">
          CareerPilot<span className="text-sea-400"> AI</span>
        </Link>
        <div className="flex items-center gap-4 text-sm text-mist-300">
          <Link href="/dashboard" className="hover:text-mist-50">
            Dashboard
          </Link>
          <Link href="/profile" className="hover:text-mist-50">
            Profile
          </Link>
          <Link href="/applications" className="hover:text-mist-50">
            Applications
          </Link>
          <span>{me.data?.email}</span>
        </div>
      </header>

      <div className="mx-auto max-w-6xl space-y-8 px-6 pb-16">
        <section>
          <p className="text-xs uppercase tracking-wider text-sea-400">
            <Link href="/dashboard" className="hover:underline">
              Dashboard
            </Link>{" "}
            / Resume versions
          </p>
          <h1 className="mt-2 font-display text-4xl text-mist-50">
            Tailored resume versions
          </h1>
          <p className="mt-2 max-w-2xl text-mist-400">
            All evidence-based resume drafts generated for specific jobs.
          </p>
        </section>

        {error && (
          <p className="rounded-md bg-red-500/10 px-3 py-2 text-sm text-red-300">
            {error}
          </p>
        )}

        {versions.isError && (
          <p className="text-sm text-red-300">
            Failed to load versions. Try again from the dashboard.
          </p>
        )}

        {!items.length && !versions.isError && (
          <div className="border border-white/5 bg-ink-800/40 px-6 py-10 text-center">
            <p className="text-mist-300">No tailored versions yet.</p>
            <Link
              href="/dashboard"
              className="mt-3 inline-block text-sm text-sea-400 underline"
            >
              Analyze a job and tailor a resume
            </Link>
          </div>
        )}

        <ul className="space-y-4">
          {items.map((v) => {
            const status = v.status || v.content?.status || "unknown";
            const summary = v.content?.resume?.summary || "";
            const skillCount = v.content?.resume?.skills?.length ?? 0;
            const lang = v.content?.language || "—";
            const ready = status === "draft_ready";

            return (
              <li
                key={v.id}
                className="border border-white/5 bg-ink-800/40 p-5"
              >
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div className="min-w-0 flex-1">
                    <Link
                      href={`/dashboard/resume-versions/${v.id}`}
                      className="font-display text-xl text-mist-50 hover:text-sea-400"
                    >
                      {shortLabel(v.version_label)}
                    </Link>
                    <div className="mt-2 flex flex-wrap gap-3 text-xs text-mist-400">
                      <span>
                        Status:{" "}
                        <span
                          className={
                            ready ? "text-sea-400" : "text-signal-400"
                          }
                        >
                          {status}
                        </span>
                      </span>
                      <span>Language: {lang}</span>
                      <span>{formatDate(v.generated_at)}</span>
                      {skillCount > 0 && <span>{skillCount} skills</span>}
                    </div>
                    {summary && (
                      <p className="mt-3 line-clamp-2 text-sm text-mist-300">
                        {summary}
                      </p>
                    )}
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Link
                      href={`/dashboard/resume-versions/${v.id}`}
                      className="rounded-md border border-white/10 px-3 py-2 text-sm text-mist-200 hover:border-sea-500/40 hover:text-sea-400"
                    >
                      Open
                    </Link>
                    <button
                      type="button"
                      disabled={!ready || busyId === v.id}
                      onClick={() => downloadPdf(v.id)}
                      className="rounded-md border border-sea-500/40 bg-sea-500/15 px-3 py-2 text-sm text-sea-300 hover:bg-sea-500/25 disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      {busyId === v.id ? "…" : "PDF"}
                    </button>
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      </div>
    </main>
  );
}
