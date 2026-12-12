"use client";

import { ArrowLeft, Bookmark, BookmarkCheck, CheckCircle2, ExternalLink, MapPin, Sparkles } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import MatchRing from "@/components/MatchRing";
import { ErrorBox, PageSpinner } from "@/components/PageState";
import ScoreBreakdown from "@/components/ScoreBreakdown";
import { api, type JobDetail, type JobStatus } from "@/lib/api";
import { useRequireAuth } from "@/lib/auth";
import { JOB_TYPE_LABELS, LEVEL_LABELS, regionLabel, scoreTone, timeAgo } from "@/lib/format";

export default function JobPage() {
  return (
    <Suspense fallback={<PageSpinner />}>
      <JobView />
    </Suspense>
  );
}

function JobView() {
  const { user } = useRequireAuth();
  const params = useSearchParams();
  const router = useRouter();
  const id = Number(params.get("id"));
  const [job, setJob] = useState<JobDetail | null>(null);
  const [status, setStatus] = useState<JobStatus | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!user || !id) return;
    api
      .job(id)
      .then((j) => {
        setJob(j);
        setStatus(j.status);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Could not load job"));
  }, [user, id]);

  const update = async (s: JobStatus | "none") => {
    const r = await api.setStatus(id, s);
    setStatus(r.status);
  };

  if (!id) return <div className="mx-auto max-w-4xl p-6"><ErrorBox message="No job selected." /></div>;
  if (error) return <div className="mx-auto max-w-4xl p-6"><ErrorBox message={error} /></div>;
  if (!user || !job) return <PageSpinner />;

  const j = job.job;
  const tone = scoreTone(job.score);
  const where = j.remote ? `Remote${regionLabel(j.region) ? ` · ${regionLabel(j.region)}` : ""}` : j.location;

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
      <button onClick={() => router.back()} className="mb-6 flex items-center gap-1.5 text-sm text-stone-500 hover:text-ink">
        <ArrowLeft size={15} /> Back
      </button>

      <div className="grid gap-8 lg:grid-cols-[1fr_320px]">
        <div className="min-w-0">
          <p className="text-sm text-stone-500">
            {j.company} · posted {timeAgo(j.posted_at)} on {j.source_label}
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight sm:text-3xl">{j.title}</h1>
          <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-stone-600">
            <span className="flex items-center gap-1"><MapPin size={14} />{where || "Location not stated"}</span>
            {j.job_type && <span>{JOB_TYPE_LABELS[j.job_type] || j.job_type}</span>}
            {j.level && <span>{LEVEL_LABELS[j.level] || j.level}</span>}
            {j.salary_text && <span className="font-medium text-ink">{j.salary_text}</span>}
          </div>

          <div className="mt-6 flex flex-wrap gap-2">
            <a
              href={j.url}
              target="_blank"
              rel="noopener noreferrer"
              className="btn-primary"
            >
              Apply on {j.source_label} <ExternalLink size={15} />
            </a>
            <button onClick={() => update(status === "saved" ? "none" : "saved")} className="btn-ghost">
              {status === "saved" ? <BookmarkCheck size={16} className="text-accent" /> : <Bookmark size={16} />}
              {status === "saved" ? "Saved" : "Save"}
            </button>
            <button onClick={() => update(status === "applied" ? "none" : "applied")} className="btn-ghost">
              <CheckCircle2 size={16} className={status === "applied" ? "text-accent" : ""} />
              {status === "applied" ? "Marked as applied" : "I applied"}
            </button>
          </div>

          <article className="card mt-8 p-5 sm:p-6">
            <h2 className="mb-3 font-semibold">Job description</h2>
            <div className="text-[15px] leading-relaxed whitespace-pre-line text-stone-700">{job.description || "No description provided."}</div>
          </article>
        </div>

        <aside className="space-y-4 lg:sticky lg:top-20 lg:self-start">
          <div className="card p-5">
            <div className="flex items-center gap-4">
              <MatchRing score={job.score} size={84} />
              <div>
                <p className={`font-semibold ${tone.text}`}>{tone.label}</p>
                <p className="text-xs text-stone-500">Based on your profile</p>
              </div>
            </div>
            <div className="mt-5">
              <ScoreBreakdown b={job.breakdown} />
            </div>
          </div>

          <div className="card p-5">
            <h2 className="flex items-center gap-2 text-sm font-semibold">
              <Sparkles size={15} className="text-accent" /> Why this job
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-stone-700">{job.insight}</p>
          </div>

          {(job.matched_skills.length > 0 || job.missing_skills.length > 0) && (
            <div className="card space-y-4 p-5">
              {job.matched_skills.length > 0 && (
                <div>
                  <h3 className="mb-2 text-xs font-medium tracking-wide text-stone-500 uppercase">You have</h3>
                  <div className="flex flex-wrap gap-1.5">
                    {job.matched_skills.map((s) => (
                      <span key={s} className="chip bg-emerald-50 text-emerald-800">✓ {s}</span>
                    ))}
                  </div>
                </div>
              )}
              {job.missing_skills.length > 0 && (
                <div>
                  <h3 className="mb-2 text-xs font-medium tracking-wide text-stone-500 uppercase">Missing from your profile</h3>
                  <div className="flex flex-wrap gap-1.5">
                    {job.missing_skills.map((s) => (
                      <span key={s} className="chip bg-stone-100 text-stone-600">{s}</span>
                    ))}
                  </div>
                  <p className="mt-2 text-xs text-stone-500">
                    Have any of these? <Link href="/profile" className="underline">Add them to your profile</Link>.
                  </p>
                </div>
              )}
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
