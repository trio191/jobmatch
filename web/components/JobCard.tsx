"use client";

import { Bookmark, BookmarkCheck, EyeOff, MapPin } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import MatchRing from "@/components/MatchRing";
import { api, type JobStatus, type Match } from "@/lib/api";
import { JOB_TYPE_LABELS, LEVEL_LABELS, regionLabel, timeAgo } from "@/lib/format";

export default function JobCard({ match, onHidden }: { match: Match; onHidden?: (id: number) => void }) {
  const { job } = match;
  const [status, setStatus] = useState<JobStatus | null>(match.status);
  const [busy, setBusy] = useState(false);

  const toggle = async (next: JobStatus | "none") => {
    setBusy(true);
    try {
      const r = await api.setStatus(job.id, next);
      setStatus(r.status);
      if (next === "hidden") onHidden?.(job.id);
    } finally {
      setBusy(false);
    }
  };

  const where = job.remote ? `Remote${regionLabel(job.region) ? ` · ${regionLabel(job.region)}` : ""}` : job.location;
  const extraMissing = match.missing_skills.slice(0, 3);

  return (
    <article className="card group flex gap-4 p-4 transition-shadow hover:shadow-sm sm:p-5">
      <MatchRing score={match.score} />
      <div className="min-w-0 flex-1">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <Link href={`/job?id=${job.id}`} className="block truncate font-semibold hover:underline">
              {job.title}
            </Link>
            <p className="mt-0.5 truncate text-sm text-stone-600">
              {job.company || "Unknown company"}
              <span className="text-stone-400"> · {timeAgo(job.posted_at)} · {job.source_label}</span>
            </p>
          </div>
          <div className="flex shrink-0 items-center gap-1">
            <button
              disabled={busy}
              onClick={() => toggle(status === "saved" ? "none" : "saved")}
              className="rounded-lg p-2 text-stone-500 hover:bg-stone-100 hover:text-ink"
              title={status === "saved" ? "Remove from saved" : "Save"}
            >
              {status === "saved" ? <BookmarkCheck size={18} className="text-accent" /> : <Bookmark size={18} />}
            </button>
            {onHidden && (
              <button
                disabled={busy}
                onClick={() => toggle("hidden")}
                className="rounded-lg p-2 text-stone-400 opacity-0 transition-opacity hover:bg-stone-100 hover:text-ink group-hover:opacity-100"
                title="Not interested"
              >
                <EyeOff size={18} />
              </button>
            )}
          </div>
        </div>

        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-stone-500">
          <span className="flex items-center gap-1">
            <MapPin size={13} />
            {where || "Location not stated"}
          </span>
          {job.job_type && <span>{JOB_TYPE_LABELS[job.job_type] || job.job_type}</span>}
          {job.level && <span>{LEVEL_LABELS[job.level] || job.level}</span>}
          {job.salary_text && <span className="font-medium text-stone-700">{job.salary_text}</span>}
          {status === "applied" && <span className="chip bg-emerald-50 text-emerald-700">Applied</span>}
        </div>

        {(match.matched_skills.length > 0 || extraMissing.length > 0) && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {match.matched_skills.slice(0, 6).map((s) => (
              <span key={s} className="chip bg-emerald-50 text-emerald-800">
                ✓ {s}
              </span>
            ))}
            {extraMissing.map((s) => (
              <span key={s} className="chip bg-stone-100 text-stone-500">
                {s}
              </span>
            ))}
          </div>
        )}
      </div>
    </article>
  );
}
