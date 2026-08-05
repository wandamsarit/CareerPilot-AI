"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Application, applicationsApi, authApi, clearTokens } from "@/lib/api";
import { AppHeader } from "@/components/app-header";

const STATUSES = ["saved", "preparing", "applied", "recruiter_contact", "phone_screen", "technical_interview", "home_assignment", "final_interview", "offer", "rejected", "withdrawn", "closed"];
const label = (value: string) => value.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

export default function ApplicationsPage() {
  const router = useRouter(); const client = useQueryClient();
  const [search, setSearch] = useState(""); const [status, setStatus] = useState("");
  const [score, setScore] = useState(""); const [page, setPage] = useState(1);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draft, setDraft] = useState<Partial<Application>>({});
  const me = useQuery({queryKey: ["me"], queryFn: authApi.me, retry: false});
  useEffect(() => { if (me.isError) { clearTokens(); router.replace("/login"); } }, [me.isError, router]);
  const ranges: Record<string, [number?, number?]> = {"9-10": [9,10], "8-8.9":[8,8.9], "7-7.9":[7,7.9], "6.5-6.9":[6.5,6.9], "below":[1,6.49]};
  const range = ranges[score] || [];
  const apps = useQuery({queryKey:["applications", search, status, score, page], queryFn: () => applicationsApi.list({search, status, min_score:range[0], max_score:range[1], page, page_size:10}), enabled:!!me.data});
  const remove = useMutation({mutationFn: applicationsApi.remove, onSuccess:()=>client.invalidateQueries({queryKey:["applications"]})});
  const updateStatus = useMutation({mutationFn: ({id, value}:{id:string; value:string})=>applicationsApi.updateStatus(id,value), onSuccess:()=>client.invalidateQueries({queryKey:["applications"]})});
  const update = useMutation({mutationFn: ({id, data}:{id:string; data:Partial<Application>})=>applicationsApi.update(id,data), onSuccess:()=>{setEditingId(null);setDraft({});client.invalidateQueries({queryKey:["applications"]})}});
  const startEditing = (application: Application) => { setEditingId(application.id); setDraft({...application}); };
  const field = (name: keyof Application, className="min-w-40") => <input value={String(draft[name]??"")} onChange={e=>setDraft(current=>({...current,[name]:e.target.value}))} className={`${className} rounded border border-sea-500/40 bg-ink-900 px-2 py-1`} />;
  return <main className="min-h-screen bg-horizon text-mist-100">
    <AppHeader email={me.data?.email} />
    <div className="mx-auto max-w-7xl space-y-6 px-6 pb-16 pt-10">
      <div><h1 className="font-display text-4xl">Application Tracker</h1><p className="mt-2 text-mist-400">Search, filter, and update every application in one place.</p></div>
      <div className="grid gap-3 border border-white/5 bg-ink-800/40 p-4 md:grid-cols-4">
        <input aria-label="Search applications" value={search} onChange={e=>{setSearch(e.target.value);setPage(1)}} placeholder="Search title, company, location..." className="rounded border border-white/10 bg-ink-900 px-3 py-2 md:col-span-2" />
        <select aria-label="Filter by status" value={status} onChange={e=>{setStatus(e.target.value);setPage(1)}} className="rounded border border-white/10 bg-ink-900 px-3 py-2"><option value="">All statuses</option>{STATUSES.map(s=><option key={s} value={s}>{label(s)}</option>)}</select>
        <select aria-label="Filter by match score" value={score} onChange={e=>{setScore(e.target.value);setPage(1)}} className="rounded border border-white/10 bg-ink-900 px-3 py-2"><option value="">All match scores</option><option value="9-10">9.0–10.0</option><option value="8-8.9">8.0–8.9</option><option value="7-7.9">7.0–7.9</option><option value="6.5-6.9">6.5–6.9</option><option value="below">Below 6.5</option></select>
      </div>
      {apps.isLoading && <p className="py-16 text-center text-mist-400">Loading applications…</p>}
      {apps.isError && <p className="bg-red-500/10 p-4 text-red-300">Could not load applications. Please try again.</p>}
      {apps.data && apps.data.items.length===0 && <div className="border border-dashed border-white/10 py-16 text-center"><p className="text-xl">You have not tracked any applications yet.</p><p className="mt-2 text-mist-400">Analyze a job and mark it as applied to add it here.</p><Link href="/dashboard" className="mt-5 inline-block rounded bg-sea-500 px-4 py-2">Analyze a job</Link></div>}
      {!!apps.data?.items.length && <div className="overflow-x-auto rounded-2xl border border-sea-500/10 bg-white/70 shadow-[0_18px_50px_rgba(116,72,84,0.07)]"><table className="min-w-[1600px] w-full text-left text-sm"><thead className="bg-[#f6e8ee] text-xs uppercase tracking-wide text-sea-600"><tr>{["Application Date","Job Title","Company","Location","Job URL","Match Score","About the job","Status","Resume Version","Source","Next Follow-up","Recruiter / Contact","Interview Date","Result","Published Date","First Seen Date","Actions"].map(h=><th key={h} className="whitespace-nowrap px-3 py-3">{h}</th>)}</tr></thead><tbody>{apps.data.items.map(a=><tr key={a.id} className="border-t border-sea-500/10 hover:bg-[#fff7f9]">
        <td className="px-3 py-3 text-mist-100">{editingId===a.id?<input type="date" value={String(draft.application_date||"")} onChange={e=>setDraft(c=>({...c,application_date:e.target.value}))} className="rounded bg-ink-900 px-2 py-1"/>:new Date(a.application_date+"T00:00:00").toLocaleDateString()}</td><td className="px-3 font-medium text-mist-50">{editingId===a.id?field("job_title","min-w-64"):a.job_title}</td><td className="px-3 text-mist-100">{editingId===a.id?field("company"):a.company}</td><td className="px-3 text-mist-100">{editingId===a.id?field("location"):a.location||"—"}</td><td className="px-3">{a.job_url?<a className="text-sea-500 underline" href={a.job_url} target="_blank">Open</a>:"—"}</td><td className="px-3 font-medium text-signal-600">{a.match_score?.toFixed(1)??"—"}/10</td><td className="max-w-72 px-3">{editingId===a.id?field("notes","min-w-56"):<span className="block max-w-72 whitespace-pre-wrap rounded-xl bg-[#f3e4ea] px-3 py-2 text-sm leading-relaxed text-[#4a3038]">{a.notes||"—"}</span>}</td>
        <td className="px-3"><select value={a.status} onChange={e=>updateStatus.mutate({id:a.id,value:e.target.value})} className="rounded bg-ink-900 px-2 py-1 text-mist-50">{STATUSES.map(s=><option key={s} value={s}>{label(s)}</option>)}</select></td><td className="px-3 text-mist-100">{a.resume_version_id?"Selected":"Original / none"}</td><td className="px-3 text-mist-100">{editingId===a.id?field("source"):a.source||"Manual"}</td><td className="px-3 text-mist-100">{editingId===a.id?<input type="date" value={String(draft.next_follow_up_date||"")} onChange={e=>setDraft(c=>({...c,next_follow_up_date:e.target.value}))} className="rounded bg-ink-900 px-2 py-1"/>:a.next_follow_up_date||"—"}</td><td className="px-3 text-mist-100">{editingId===a.id?field("recruiter_contact"):a.recruiter_contact||"—"}</td><td className="px-3 text-mist-100">{a.interview_date?new Date(a.interview_date).toLocaleString():"—"}</td><td className="px-3 text-mist-100">{editingId===a.id?field("result"):a.result||"Pending"}</td><td className="px-3 text-mist-100">{a.published_date?new Date(a.published_date).toLocaleDateString():"—"}</td><td className="px-3 text-mist-100">{a.first_seen_date?new Date(a.first_seen_date).toLocaleDateString():"—"}</td>
        <td className="px-3"><div className="flex gap-3">{editingId===a.id?<><button className="text-sea-500" onClick={()=>update.mutate({id:a.id,data:draft})}>Save</button><button className="text-mist-300" onClick={()=>{setEditingId(null);setDraft({})}}>Cancel</button></>:<><button className="text-signal-600" onClick={()=>startEditing(a)}>Edit</button><Link href={`/applications/${a.id}`} className="text-sea-500">Details</Link><button className="text-red-500" onClick={()=>confirm("Delete this application?")&&remove.mutate(a.id)}>Delete</button></>}</div></td>
      </tr>)}</tbody></table></div>}
      {!!apps.data?.pages && <div className="flex items-center justify-between"><p className="text-sm text-mist-400">{apps.data.total} applications</p><div className="flex gap-2"><button disabled={page===1} onClick={()=>setPage(p=>p-1)} className="border border-white/10 px-3 py-1 disabled:opacity-40">Previous</button><span className="px-3 py-1">{page} / {apps.data.pages}</span><button disabled={page>=apps.data.pages} onClick={()=>setPage(p=>p+1)} className="border border-white/10 px-3 py-1 disabled:opacity-40">Next</button></div></div>}
    </div>
  </main>;
}
