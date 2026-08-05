"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { applicationsApi } from "@/lib/api";
import { AppHeader } from "@/components/app-header";

export default function ApplicationDetails() {
  const {id}=useParams<{id:string}>(); const client=useQueryClient();
  const app=useQuery({queryKey:["application",id],queryFn:()=>applicationsApi.get(id)});
  const history=useQuery({queryKey:["application-history",id],queryFn:()=>applicationsApi.history(id)});
  const save=useMutation({mutationFn:(data:Record<string,string>)=>applicationsApi.update(id,data),onSuccess:()=>client.invalidateQueries({queryKey:["application",id]})});
  if(app.isLoading)return <main className="min-h-screen bg-horizon p-10 text-mist-300">Loading…</main>;
  if(!app.data)return <main className="min-h-screen bg-horizon p-10 text-red-300">Application not found.</main>;
  const a=app.data;
  return <main className="min-h-screen bg-horizon text-mist-100"><AppHeader/><div className="mx-auto max-w-5xl space-y-8 px-6 py-10"><Link href="/applications" className="text-sea-400">← Application Tracker</Link><div><h1 className="font-display text-4xl">{a.job_title}</h1><p className="mt-2 text-xl text-mist-400">{a.company} · {a.location||"Location unavailable"}</p></div>
    <section className="grid gap-4 border border-white/5 bg-ink-800/40 p-6 sm:grid-cols-2 lg:grid-cols-4">{[["Status",a.status.replace(/_/g," ")],["Applied",new Date(a.application_date+"T00:00:00").toLocaleDateString()],["Match score",a.match_score?`${a.match_score}/10 (${a.match_score_100}/100)`:"—"],["Source",a.source||"Manual"]].map(([k,v])=><div key={k}><p className="text-xs uppercase text-mist-400">{k}</p><p className="mt-1 capitalize">{v}</p></div>)}</section>
    <form className="space-y-4 border border-white/5 bg-ink-800/40 p-6" onSubmit={e=>{e.preventDefault();const f=new FormData(e.currentTarget);save.mutate(Object.fromEntries(f) as Record<string,string>)}}><h2 className="font-display text-2xl">Edit application</h2><div className="grid gap-4 md:grid-cols-2"><label>Job title<input name="job_title" defaultValue={a.job_title} required className="mt-1 w-full rounded bg-ink-900 px-3 py-2"/></label><label>Company<input name="company" defaultValue={a.company} required className="mt-1 w-full rounded bg-ink-900 px-3 py-2"/></label><label>Next follow-up<input type="date" name="next_follow_up_date" defaultValue={a.next_follow_up_date} className="mt-1 w-full rounded bg-ink-900 px-3 py-2"/></label><label>Interview date<input type="datetime-local" name="interview_date" defaultValue={a.interview_date?.slice(0,16)} className="mt-1 w-full rounded bg-ink-900 px-3 py-2"/></label><label>Recruiter / Contact<input name="recruiter_contact" defaultValue={a.recruiter_contact} className="mt-1 w-full rounded bg-ink-900 px-3 py-2"/></label><label>Result<input name="result" defaultValue={a.result} className="mt-1 w-full rounded bg-ink-900 px-3 py-2"/></label></div><label className="block">About the job<textarea name="notes" defaultValue={a.notes} rows={5} className="mt-1 w-full rounded-xl border border-sea-500/20 bg-[#f6e8ee] px-3 py-2.5 text-[#4a3038]"/></label><button disabled={save.isPending} className="rounded bg-sea-500 px-5 py-2 text-white">{save.isPending?"Saving…":"Save changes"}</button>{save.isSuccess&&<span className="ml-3 text-sea-500">Saved</span>}</form>
    <section className="border border-white/5 bg-ink-800/40 p-6"><h2 className="font-display text-2xl">Status history</h2><ol className="mt-5 border-l border-sea-500/40 pl-6">{history.data?.map(h=><li key={h.id} className="relative pb-6 before:absolute before:-left-[29px] before:top-1 before:h-2 before:w-2 before:rounded-full before:bg-sea-400"><p className="capitalize">{h.new_status.replace(/_/g," ")}</p><p className="text-sm text-mist-400">{new Date(h.changed_at).toLocaleString()}{h.note?` · ${h.note}`:""}</p></li>)}</ol></section>
    {a.job_url&&<a href={a.job_url} target="_blank" className="inline-block text-sea-400">Open original job listing ↗</a>}
  </div></main>;
}
