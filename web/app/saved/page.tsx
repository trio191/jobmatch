"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import JobCard from "@/components/JobCard";
import { EmptyState, ErrorBox, PageSpinner } from "@/components/PageState";
import { api, type Match } from "@/lib/api";
import { useRequireAuth } from "@/lib/auth";

type Tab = "saved" | "applied";

export default function SavedPage() {
  return (
    <Suspense fallback={<PageSpinner />}>
      <SavedView />
    </Suspense>
  );
}

function SavedView() {
  const { user } = useRequireAuth();
  const params = useSearchParams();
  const router = useRouter();
  const tab: Tab = params.get("tab") === "applied" ? "applied" : "saved";
  const [items, setItems] = useState<Match[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!user) return;
    setItems(null);
    api
      .matches({ status: tab, size: 100 })
      .then((r) => setItems(r.items))
      .catch((e) => setError(e instanceof Error ? e.message : "Could not load"));
  }, [user, tab]);

  if (!user) return <PageSpinner />;

  return (
    <div className="mx-auto max-w-4xl px-4 py-8 sm:px-6">
      <h1 className="text-2xl font-semibold tracking-tight">Your jobs</h1>
      <div className="mt-5 mb-6 inline-flex rounded-lg border border-stone-200 bg-white p-1">
        {(["saved", "applied"] as Tab[]).map((t) => (
          <button
            key={t}
            onClick={() => router.replace(t === "saved" ? "/saved" : "/saved?tab=applied")}
            className={`rounded-md px-4 py-1.5 text-sm capitalize transition-colors ${
              tab === t ? "bg-ink text-white" : "text-stone-600 hover:bg-stone-100"
            }`}
          >
            {t}
          </button>
        ))}
      </div>
      {error && <ErrorBox message={error} />}
      {items === null ? (
        <PageSpinner />
      ) : items.length === 0 ? (
        <EmptyState
          title={tab === "saved" ? "No saved jobs yet" : "No applications tracked yet"}
          text={tab === "saved" ? "Tap the bookmark on any job to keep it here." : "Open a job and press “I applied” to track it here."}
          action={<Link href="/dashboard" className="btn-primary">Browse matches</Link>}
        />
      ) : (
        <div className="space-y-3">
          {items.map((m) => (
            <JobCard key={m.job.id} match={m} />
          ))}
        </div>
      )}
    </div>
  );
}
