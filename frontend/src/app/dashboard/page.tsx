"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  authApi,
  applicationsApi,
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
  const [applicationChoice, setApplicationChoice] = useState<"yes"|"no"|null>(null);
  const [applicationSaved, setApplicationSaved] = useState(false);
  const [applicationDestination, setApplicationDestination] = useState<"tracker"|"sheet"|"both">("tracker");
  const [applicationSuccess, setApplicationSuccess] = useState("");
  const [applicationError, setApplicationError] = useState("");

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
    setApplicationChoice(null);
    setApplicationSaved(false);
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
          <Link href="/applications" className="hover:text-sea-400">Application Tracker</Link>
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
            <div className="mt-8 border-t border-white/10 pt-6">
              <h3 className="font-display text-2xl text-mist-50">Application Status</h3>
              {applicationSaved ? <div className="mt-4 rounded border border-sea-500/30 bg-sea-500/10 p-4 text-sea-300"><strong>Application Submitted</strong><p className="mt-1 text-sm">{applicationSuccess}</p>{applicationDestination!=="sheet"&&<Link href="/applications" className="mt-2 inline-block underline">View Application Tracker</Link>}</div> : <>
                <p className="mt-2 text-mist-300">Did you apply for this position?</p>
                <div className="mt-4 flex flex-wrap gap-3"><button type="button" onClick={()=>setApplicationChoice("yes")} className="rounded bg-sea-500 px-4 py-2 text-white">Yes, I applied</button><button type="button" onClick={()=>setApplicationChoice("no")} className="rounded border border-white/15 px-4 py-2 text-mist-200">No, I did not apply</button></div>
                {applicationChoice==="no"&&<p className="mt-4 text-sm text-mist-400">No tracker record was created. You can mark this job as applied later.</p>}
                {applicationChoice==="yes"&&<form className="mt-5 space-y-4 rounded border border-white/10 bg-ink-900/50 p-5" onSubmit={async e=>{e.preventDefault();setApplicationError("");const f=new FormData(e.currentTarget);const job=matchResult.job||{};const payload={job_id:matchResult.job_id,application_date:String(f.get("application_date")),job_title:String(f.get("job_title")),company:String(f.get("company")),location:String(f.get("location")||"")||undefined,job_url:String(job.url||"")||undefined,match_score:matchResult.score,match_score_100:matchResult.score*10,notes:String(f.get("notes")||"")||undefined,status:String(f.get("status")),source:String(job.source_name||"manual"),next_follow_up_date:String(f.get("next_follow_up_date")||"")||undefined,recruiter_contact:String(f.get("recruiter_contact")||"")||undefined,interview_date:String(f.get("interview_date")||"")||undefined,result:String(f.get("result")||"")||undefined,published_date:job.published_at as string|undefined,first_seen_date:job.first_seen_at as string|undefined};try{if(applicationDestination!=="sheet")await applicationsApi.create(payload);if(applicationDestination!=="tracker")await applicationsApi.appendToGoogleSheet(String(f.get("spreadsheet_url")),payload,String(f.get("tab_name")||"Applications"));setApplicationSuccess(applicationDestination==="tracker"?"The application was added to your tracker successfully.":applicationDestination==="sheet"?"The application was added to your Google Sheet successfully.":"The application was added to your tracker and Google Sheet successfully.");setApplicationSaved(true);stats.refetch()}catch(err){setApplicationError(err instanceof Error?err.message:"Could not save application")}}}>
                  <p className="text-sm text-mist-400">Review and edit the details before saving.</p>{applicationError&&<p className="rounded bg-red-500/10 p-3 text-sm text-red-300">{applicationError}</p>}
                  <fieldset><legend className="text-sm font-medium text-mist-200">Where should this application be saved?</legend><div className="mt-2 flex flex-wrap gap-3">{[["tracker","CareerPilot Tracker"],["sheet","Google Sheet"],["both","Both"]].map(([value,text])=><label key={value} className={`cursor-pointer rounded border px-4 py-2 text-sm ${applicationDestination===value?"border-sea-500 bg-sea-500/10 text-sea-300":"border-white/10 text-mist-300"}`}><input type="radio" name="destination" value={value} checked={applicationDestination===value} onChange={()=>setApplicationDestination(value as "tracker"|"sheet"|"both")} className="mr-2"/>{text}</label>)}</div></fieldset>
                  {applicationDestination!=="tracker"&&<div className="grid gap-4 sm:grid-cols-2"><label className="text-sm sm:col-span-2">Google Sheet link<input required type="url" name="spreadsheet_url" placeholder="https://docs.google.com/spreadsheets/d/..." className="mt-1 w-full rounded bg-ink-900 px-3 py-2"/></label><label className="text-sm">Sheet tab name<input name="tab_name" defaultValue="Applications" className="mt-1 w-full rounded bg-ink-900 px-3 py-2"/></label><p className="self-end pb-2 text-xs text-mist-400">Share the Sheet with the configured service account as Editor.</p></div>}
                  <div className="grid gap-4 sm:grid-cols-2"><label className="text-sm">Application date<input required type="date" name="application_date" defaultValue={new Date().toLocaleDateString("en-CA")} className="mt-1 w-full rounded bg-ink-900 px-3 py-2"/></label><label className="text-sm">Status<select name="status" defaultValue="applied" className="mt-1 w-full rounded bg-ink-900 px-3 py-2"><option value="applied">Applied</option><option value="preparing">Preparing</option><option value="saved">Saved</option></select></label><label className="text-sm">Job title<input required name="job_title" defaultValue={String(matchResult.job?.title||"")} className="mt-1 w-full rounded bg-ink-900 px-3 py-2"/></label><label className="text-sm">Company<input required name="company" defaultValue={String(matchResult.job?.company||"")} className="mt-1 w-full rounded bg-ink-900 px-3 py-2"/></label><label className="text-sm">Location<input name="location" defaultValue={String(matchResult.job?.location||"")} className="mt-1 w-full rounded bg-ink-900 px-3 py-2"/></label><label className="text-sm">Match score<input readOnly value={`${matchResult.score}/10`} className="mt-1 w-full rounded bg-ink-900 px-3 py-2 text-signal-400"/></label><label className="text-sm">Next follow-up<input type="date" name="next_follow_up_date" className="mt-1 w-full rounded bg-ink-900 px-3 py-2"/></label><label className="text-sm">Recruiter / Contact<input name="recruiter_contact" className="mt-1 w-full rounded bg-ink-900 px-3 py-2"/></label><label className="text-sm">Interview date<input type="datetime-local" name="interview_date" className="mt-1 w-full rounded bg-ink-900 px-3 py-2"/></label><label className="text-sm">Result<select name="result" defaultValue="Pending" className="mt-1 w-full rounded bg-ink-900 px-3 py-2"><option>Pending</option><option>Rejected</option><option>Offer Received</option><option>No Response</option><option>Other</option></select></label></div><label className="block text-sm">Notes<textarea name="notes" rows={3} className="mt-1 w-full rounded bg-ink-900 px-3 py-2"/></label>
                  <div className="flex gap-3"><button type="button" onClick={()=>setApplicationChoice(null)} className="rounded border border-white/15 px-4 py-2">Cancel</button><button className="rounded bg-sea-500 px-4 py-2 text-white">Save Application</button></div>
                </form>}
              </>}
            </div>
          </section>
        )}
      </div>
    </main>
  );
}
