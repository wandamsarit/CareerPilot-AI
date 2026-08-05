"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { authApi, clearTokens, jobsApi, profileApi } from "@/lib/api";
import { AppHeader } from "@/components/app-header";

type FormState = {
  full_name: string;
  email: string;
  phone: string;
  address: string;
  location: string;
  linkedin_url: string;
  github_url: string;
  website: string;
  portfolio_url: string;
  summary_en: string;
  preferred_job_titles: string;
  preferred_locations: string;
  languages: string;
  work_preference: string;
  seniority: string;
};

const emptyForm: FormState = {
  full_name: "",
  email: "",
  phone: "",
  address: "",
  location: "",
  linkedin_url: "",
  github_url: "",
  website: "",
  portfolio_url: "",
  summary_en: "",
  preferred_job_titles: "",
  preferred_locations: "",
  languages: "",
  work_preference: "any",
  seniority: "",
};

function splitList(value: string) {
  return value
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

export default function ProfilePage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [form, setForm] = useState<FormState>(emptyForm);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [downloadBusy, setDownloadBusy] = useState<string | null>(null);
  const [reparseBusy, setReparseBusy] = useState<string | null>(null);

  const me = useQuery({
    queryKey: ["me"],
    queryFn: authApi.me,
    retry: false,
  });

  const profile = useQuery({
    queryKey: ["profile"],
    queryFn: profileApi.get,
    enabled: !!me.data,
  });

  const resumes = useQuery({
    queryKey: ["resumes"],
    queryFn: profileApi.listResumes,
    enabled: !!me.data,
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

  useEffect(() => {
    if (!profile.data) return;
    const pi = profile.data.personal_info || {};
    setForm({
      full_name: profile.data.full_name || pi.full_name || "",
      email: profile.data.email || pi.email || me.data?.email || "",
      phone: pi.phone || "",
      address: pi.address || "",
      location: pi.location || "",
      linkedin_url: pi.linkedin_url || pi.linkedin || "",
      github_url: profile.data.github_url || pi.github_url || "",
      website: pi.website || "",
      portfolio_url: pi.portfolio_url || "",
      summary_en: profile.data.summary_en || "",
      preferred_job_titles: (profile.data.preferred_job_titles || []).join(", "),
      preferred_locations: (profile.data.preferred_locations || []).join(", "),
      languages: (profile.data.languages || []).join(", "),
      work_preference: profile.data.work_preference || "any",
      seniority: profile.data.seniority || "",
    });
  }, [profile.data, me.data?.email]);

  function setField<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  async function onSave(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await profileApi.update({
        full_name: form.full_name,
        email: form.email,
        phone: form.phone,
        address: form.address,
        location: form.location,
        linkedin_url: form.linkedin_url,
        github_url: form.github_url,
        website: form.website,
        portfolio_url: form.portfolio_url,
        summary_en: form.summary_en,
        preferred_job_titles: splitList(form.preferred_job_titles),
        preferred_locations: splitList(form.preferred_locations),
        languages: splitList(form.languages),
        work_preference: form.work_preference,
        seniority: form.seniority || null,
      });
      setMessage("Profile saved.");
      await queryClient.invalidateQueries({ queryKey: ["profile"] });
      await queryClient.invalidateQueries({ queryKey: ["me"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setBusy(false);
    }
  }

  if (me.isLoading || profile.isLoading) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-horizon text-mist-300">
        Loading…
      </main>
    );
  }

  const inputClass =
    "w-full rounded-md border border-white/10 bg-ink-950 px-3 py-2 text-mist-50 outline-none focus:border-sea-500";
  const labelClass = "block space-y-1.5 text-sm text-mist-300";

  return (
    <main className="min-h-screen bg-horizon">
      <AppHeader email={me.data?.email} />

      <div className="mx-auto max-w-6xl space-y-10 px-6 pb-16 pt-10">
        <section>
          <h1 className="font-display text-4xl text-mist-50">Profile</h1>
          <p className="mt-2 text-mist-400">
            Update your contact details and manage uploaded CVs and tailored
            versions.
          </p>
        </section>

        <div className="grid gap-8 lg:grid-cols-[1.4fr_1fr]">
          <form
            onSubmit={onSave}
            className="space-y-5 border border-white/5 bg-ink-800/40 p-6"
          >
            <h2 className="font-display text-2xl text-mist-50">
              Contact & info
            </h2>

            {error && (
              <p className="rounded-md bg-red-500/10 px-3 py-2 text-sm text-red-300">
                {error}
              </p>
            )}
            {message && (
              <p className="rounded-md bg-sea-500/10 px-3 py-2 text-sm text-sea-400">
                {message}
              </p>
            )}

            <div className="grid gap-4 sm:grid-cols-2">
              <label className={labelClass}>
                Full name
                <input
                  className={inputClass}
                  value={form.full_name}
                  onChange={(e) => setField("full_name", e.target.value)}
                />
              </label>
              <label className={labelClass}>
                Email
                <input
                  type="email"
                  required
                  className={inputClass}
                  value={form.email}
                  onChange={(e) => setField("email", e.target.value)}
                />
              </label>
              <label className={labelClass}>
                Phone
                <input
                  className={inputClass}
                  value={form.phone}
                  onChange={(e) => setField("phone", e.target.value)}
                  placeholder="+972…"
                />
              </label>
              <label className={labelClass}>
                City / location
                <input
                  className={inputClass}
                  value={form.location}
                  onChange={(e) => setField("location", e.target.value)}
                />
              </label>
            </div>

            <label className={labelClass}>
              Home address
              <input
                className={inputClass}
                value={form.address}
                onChange={(e) => setField("address", e.target.value)}
              />
            </label>

            <div className="grid gap-4 sm:grid-cols-2">
              <label className={labelClass}>
                LinkedIn URL
                <input
                  className={inputClass}
                  value={form.linkedin_url}
                  onChange={(e) => setField("linkedin_url", e.target.value)}
                  placeholder="https://linkedin.com/in/…"
                />
              </label>
              <label className={labelClass}>
                GitHub URL
                <input
                  className={inputClass}
                  value={form.github_url}
                  onChange={(e) => setField("github_url", e.target.value)}
                  placeholder="https://github.com/…"
                />
              </label>
              <label className={labelClass}>
                Website
                <input
                  className={inputClass}
                  value={form.website}
                  onChange={(e) => setField("website", e.target.value)}
                />
              </label>
              <label className={labelClass}>
                Portfolio URL
                <input
                  className={inputClass}
                  value={form.portfolio_url}
                  onChange={(e) => setField("portfolio_url", e.target.value)}
                />
              </label>
            </div>

            <label className={labelClass}>
              Professional summary
              <textarea
                rows={4}
                className={inputClass}
                value={form.summary_en}
                onChange={(e) => setField("summary_en", e.target.value)}
              />
            </label>

            <div className="grid gap-4 sm:grid-cols-2">
              <label className={labelClass}>
                Preferred job titles (comma-separated)
                <input
                  className={inputClass}
                  value={form.preferred_job_titles}
                  onChange={(e) =>
                    setField("preferred_job_titles", e.target.value)
                  }
                />
              </label>
              <label className={labelClass}>
                Preferred locations (comma-separated)
                <input
                  className={inputClass}
                  value={form.preferred_locations}
                  onChange={(e) =>
                    setField("preferred_locations", e.target.value)
                  }
                />
              </label>
              <label className={labelClass}>
                Languages (comma-separated)
                <input
                  className={inputClass}
                  value={form.languages}
                  onChange={(e) => setField("languages", e.target.value)}
                />
              </label>
              <label className={labelClass}>
                Work preference
                <select
                  className={inputClass}
                  value={form.work_preference}
                  onChange={(e) => setField("work_preference", e.target.value)}
                >
                  <option value="any">Any</option>
                  <option value="remote">Remote</option>
                  <option value="hybrid">Hybrid</option>
                  <option value="onsite">On-site</option>
                </select>
              </label>
              <label className={labelClass}>
                Seniority
                <select
                  className={inputClass}
                  value={form.seniority}
                  onChange={(e) => setField("seniority", e.target.value)}
                >
                  <option value="">—</option>
                  <option value="intern">Intern</option>
                  <option value="junior">Junior</option>
                  <option value="mid">Mid</option>
                  <option value="senior">Senior</option>
                  <option value="lead">Lead</option>
                </select>
              </label>
            </div>

            <button
              type="submit"
              disabled={busy}
              className="rounded-md bg-sea-500 px-5 py-2.5 font-medium text-white hover:bg-sea-400 disabled:opacity-50"
            >
              {busy ? "Saving…" : "Save profile"}
            </button>
          </form>

          <div className="space-y-6">
            <section className="border border-white/5 bg-ink-800/40 p-6">
              <h2 className="font-display text-2xl text-mist-50">
                Uploaded CVs
              </h2>
              <p className="mt-1 text-sm text-mist-400">
                Original resume files from onboarding.
              </p>
              <ul className="mt-4 space-y-3">
                {(resumes.data || []).map((r) => (
                  <li
                    key={r.id}
                    className="flex flex-wrap items-center justify-between gap-2 border-b border-white/5 pb-3"
                  >
                    <div>
                      <p className="text-mist-100">{r.original_filename}</p>
                      <p className="text-xs text-mist-400">
                        {r.language.toUpperCase()}
                        {r.is_original ? " · original" : ""}
                        {" · "}
                        {new Date(r.created_at).toLocaleDateString()}
                      </p>
                    </div>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={reparseBusy === r.id}
                        onClick={async () => {
                          setReparseBusy(r.id);
                          setError("");
                          setMessage("");
                          try {
                            const res = await profileApi.reparseResume(r.id);
                            setMessage(res.message);
                            await queryClient.invalidateQueries({
                              queryKey: ["profile"],
                            });
                          } catch (err) {
                            setError(
                              err instanceof Error
                                ? err.message
                                : "Re-parse failed"
                            );
                          } finally {
                            setReparseBusy(null);
                          }
                        }}
                        title="Rebuild the structured data from this file"
                        className="rounded-md border border-sea-500/40 px-3 py-1.5 text-sm text-sea-300 hover:bg-sea-500/15 disabled:opacity-50"
                      >
                        {reparseBusy === r.id ? "…" : "Re-scan"}
                      </button>
                      <button
                        type="button"
                        disabled={downloadBusy === r.id}
                        onClick={async () => {
                          setDownloadBusy(r.id);
                          setError("");
                          try {
                            await profileApi.downloadResume(
                              r.id,
                              r.original_filename
                            );
                          } catch (err) {
                            setError(
                              err instanceof Error
                                ? err.message
                                : "Download failed"
                            );
                          } finally {
                            setDownloadBusy(null);
                          }
                        }}
                        className="rounded-md border border-sea-500/40 px-3 py-1.5 text-sm text-sea-300 hover:bg-sea-500/15 disabled:opacity-50"
                      >
                        {downloadBusy === r.id ? "…" : "Download"}
                      </button>
                    </div>
                  </li>
                ))}
                {!resumes.data?.length && (
                  <li className="text-sm text-mist-400">
                    No CVs uploaded yet.{" "}
                    <Link href="/onboarding" className="text-sea-400 underline">
                      Complete onboarding
                    </Link>
                  </li>
                )}
              </ul>
            </section>

            <section className="border border-white/5 bg-ink-800/40 p-6">
              <div className="flex items-center justify-between gap-3">
                <h2 className="font-display text-2xl text-mist-50">
                  Tailored versions
                </h2>
                <Link
                  href="/dashboard/resume-versions"
                  className="text-sm text-sea-400 hover:underline"
                >
                  View all →
                </Link>
              </div>
              <ul className="mt-4 space-y-3">
                {(versions.data || []).slice(0, 5).map((v) => (
                  <li key={v.id} className="border-b border-white/5 pb-3">
                    <Link
                      href={`/dashboard/resume-versions/${v.id}`}
                      className="text-sm text-mist-100 hover:text-sea-400"
                    >
                      {(v.version_label || "Version").slice(0, 70)}
                      {(v.version_label || "").length > 70 ? "…" : ""}
                    </Link>
                    <p className="mt-1 text-xs text-mist-400">
                      {v.status || v.content?.status || "—"} ·{" "}
                      {new Date(v.generated_at).toLocaleDateString()}
                    </p>
                  </li>
                ))}
                {!versions.data?.length && (
                  <li className="text-sm text-mist-400">
                    No tailored resumes yet.
                  </li>
                )}
              </ul>
            </section>
          </div>
        </div>
      </div>
    </main>
  );
}
