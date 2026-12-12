"use client";

import { Loader2, RefreshCw, Search, Sparkles } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import JobCard from "@/components/JobCard";
import { EmptyState, ErrorBox, PageSpinner } from "@/components/PageState";
import { api, type Insight, type Match, type MatchQuery, type Stats } from "@/lib/api";
import { useRequireAuth } from "@/lib/auth";
import { JOB_TYPE_LABELS, LEVEL_LABELS, scoreTone, timeAgo } from "@/lib/format";

const PAGE_SIZE = 20;

type FilterState = Required<Pick<MatchQuery, "q" | "level" | "job_type" | "min_score" | "sort">> & {
  remote: "" | "true" | "false";
  days: string;
};

const INITIAL: FilterState = { q: "", remote: "", days: "", level: "", job_type: "", min_score: 0, sort: "match" };

export default function DashboardPage() {
  const { user } = useRequireAuth();
  const [filters, setFilters] = useState<FilterState>(INITIAL);
  const [search, setSearch] = useState("");
  const [items, setItems] = useState<Match[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [ready, setReady] = useState<boolean | null>(null);
  const [activeJobs, setActiveJobs] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");
  const [stats, setStats] = useState<Stats | null>(null);
  const [insights, setInsights] = useState<Insight[] | null>(null);
  const [ingestMsg, setIngestMsg] = useState("");
  const reqId = useRef(0);

  const query = useCallback(
    (p: number): MatchQuery => ({
      page: p,
      size: PAGE_SIZE,
      q: filters.q,
      remote: filters.remote === "" ? null : filters.remote === "true",
      days: filters.days ? Number(filters.days) : null,
      level: filters.level,
      job_type: filters.job_type,
      min_score: filters.min_score,
      sort: filters.sort,
    }),
    [filters],
  );

  const load = useCallback(async () => {
    const id = ++reqId.current;
    setLoading(true);
    setError("");
    try {
      const res = await api.matches(query(1));
      if (id !== reqId.current) return;
      setItems(res.items);
      setTotal(res.total);
      setPage(1);
      setReady(res.profile_ready);
      setActiveJobs(res.total_active_jobs);
    } catch (e) {
      if (id === reqId.current) setError(e instanceof Error ? e.message : "Could not load matches");
    } finally {
      if (id === reqId.current) setLoading(false);
    }
  }, [query]);

  const loadStats = useCallback(() => {
    api.stats().then(setStats).catch(() => {});
  }, []);

  useEffect(() => {
    if (user) load();
  }, [user, load]);

  useEffect(() => {
    if (!user) return;
    loadStats();
    api.insights().then(setInsights).catch(() => setInsights([]));
  }, [user, loadStats]);

  // debounce the search box
  useEffect(() => {
    const t = setTimeout(() => setFilters((f) => (f.q === search ? f : { ...f, q: search })), 350);
    return () => clearTimeout(t);
  }, [search]);

  const more = async () => {
    setLoadingMore(true);
    try {
      const res = await api.matches(query(page + 1));
      setItems((prev) => [...prev, ...res.items]);
      setPage(page + 1);
    } finally {
      setLoadingMore(false);
    }
  };

  const ingest = async (sample: boolean) => {
    setIngestMsg("");
    try {
      const r = await api.ingest(sample);
      setIngestMsg(r.message);
      // poll a few times so new jobs show up without a manual refresh
      let tries = 0;
      const timer = setInterval(async () => {
        tries += 1;
        loadStats();
        await load();
        if (tries >= 6) clearInterval(timer);
      }, sample ? 2000 : 10000);
    } catch (e) {
      setIngestMsg(e instanceof Error ? e.message : "Failed to start");
    }
  };

  if (!user || ready === null) return error ? <div className="mx-auto max-w-6xl p-6"><ErrorBox message={error} /></div> : <PageSpinner />;

  if (!ready) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-16">
        <EmptyState
          title="Finish your profile first"
          text="We need your target titles and at least 3 skills to score jobs for you."
          action={<Link href="/onboarding" className="btn-accent">Complete profile</Link>}
        />
      </div>
    );
  }

  const set = <K extends keyof FilterState>(k: K, v: FilterState[K]) => setFilters((f) => ({ ...f, [k]: v }));
  const filtersOn = JSON.stringify({ ...filters, q: search }) !== JSON.stringify(INITIAL);

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Your matches</h1>
          <p className="mt-1 text-sm text-stone-600">
            {activeJobs.toLocaleString()} active jobs
            {stats && <> · {stats.new_last_24h.toLocaleString()} updated in the last 24h</>}
            {stats?.last_run?.finished_at && <> · last fetch {timeAgo(stats.last_run.finished_at)}</>}
          </p>
        </div>
        {user.is_admin && (
          <div className="flex items-center gap-2">
            {ingestMsg && <span className="text-xs text-stone-500">{ingestMsg}</span>}
            <button onClick={() => ingest(false)} className="btn-ghost" title="Fetch new jobs from all sources now">
              <RefreshCw size={15} /> Fetch jobs now
            </button>
          </div>
        )}
      </div>

      {activeJobs === 0 ? (
        <div className="mt-8">
          <EmptyState
            title="No jobs in the database yet"
            text="The first fetch starts automatically when the API boots and takes a minute or two. You can also start it now, or load 28 sample jobs to try the app offline."
            action={
              <div className="flex flex-wrap justify-center gap-2">
                {user.is_admin && (
                  <>
                    <button onClick={() => ingest(false)} className="btn-primary">Fetch real jobs</button>
                    <button onClick={() => ingest(true)} className="btn-ghost">Load sample jobs</button>
                  </>
                )}
                <button onClick={load} className="btn-ghost">Refresh</button>
              </div>
            }
          />
          {ingestMsg && <p className="mt-3 text-center text-sm text-stone-500">{ingestMsg}</p>}
        </div>
      ) : (
        <div className="mt-8 grid gap-8 lg:grid-cols-[1fr_300px]">
          <div className="min-w-0">
            <div className="card mb-4 space-y-3 p-3">
              <div className="relative">
                <Search size={16} className="absolute top-1/2 left-3 -translate-y-1/2 text-stone-400" />
                <input
                  className="input pl-9"
                  placeholder="Search title, company or keyword"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
              </div>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                <Select value={filters.remote} onChange={(v) => set("remote", v as FilterState["remote"])}
                  options={[["", "Remote + on-site"], ["true", "Remote only"], ["false", "On-site / hybrid"]]} />
                <Select value={filters.days} onChange={(v) => set("days", v)}
                  options={[["", "Any date"], ["1", "Last 24h"], ["3", "Last 3 days"], ["7", "Last week"], ["14", "Last 2 weeks"]]} />
                <Select value={filters.level} onChange={(v) => set("level", v)}
                  options={[["", "Any level"], ...Object.entries(LEVEL_LABELS)]} />
                <Select value={filters.job_type} onChange={(v) => set("job_type", v)}
                  options={[["", "Any type"], ...Object.entries(JOB_TYPE_LABELS)]} />
                <Select value={String(filters.min_score)} onChange={(v) => set("min_score", Number(v))}
                  options={[["0", "Any match"], ["40", "40%+"], ["60", "60%+"], ["75", "75%+"]]} />
                <Select value={filters.sort} onChange={(v) => set("sort", v as FilterState["sort"])}
                  options={[["match", "Best match"], ["newest", "Newest"]]} />
              </div>
              {filtersOn && (
                <button onClick={() => { setFilters(INITIAL); setSearch(""); }} className="text-xs text-stone-500 underline">
                  Clear filters
                </button>
              )}
            </div>

            {error && <ErrorBox message={error} />}
            <p className="mb-3 text-sm text-stone-500">
              {loading ? "Scoring jobs..." : `${total.toLocaleString()} jobs, ranked for you`}
            </p>
            <div className={`space-y-3 transition-opacity ${loading ? "opacity-50" : ""}`}>
              {items.map((m) => (
                <JobCard
                  key={m.job.id}
                  match={m}
                  onHidden={(id) => {
                    setItems((prev) => prev.filter((x) => x.job.id !== id));
                    setTotal((t) => t - 1);
                  }}
                />
              ))}
              {!loading && items.length === 0 && (
                <EmptyState title="Nothing matches these filters" text="Try clearing a filter or searching for something broader." />
              )}
            </div>
            {items.length < total && (
              <div className="mt-6 flex justify-center">
                <button onClick={more} disabled={loadingMore} className="btn-ghost">
                  {loadingMore && <Loader2 size={15} className="animate-spin" />} Show more
                </button>
              </div>
            )}
          </div>

          <aside className="space-y-4 lg:sticky lg:top-20 lg:self-start">
            <div className="card p-4">
              <h2 className="flex items-center gap-2 text-sm font-semibold">
                <Sparkles size={15} className="text-accent" /> Top picks for you
              </h2>
              {insights === null ? (
                <div className="py-6 text-center text-stone-400"><Loader2 size={18} className="mx-auto animate-spin" /></div>
              ) : insights.length === 0 ? (
                <p className="mt-2 text-sm text-stone-500">Picks appear once jobs are loaded.</p>
              ) : (
                <ul className="mt-3 space-y-3">
                  {insights.map((i) => (
                    <li key={i.job_id} className="border-t border-stone-100 pt-3 first:border-0 first:pt-0">
                      <Link href={`/job?id=${i.job_id}`} className="flex items-start justify-between gap-2 hover:underline">
                        <span className="text-sm font-medium leading-snug">{i.title}</span>
                        <span className={`chip shrink-0 ${scoreTone(i.score).bg} ${scoreTone(i.score).text}`}>{i.score}%</span>
                      </Link>
                      <p className="text-xs text-stone-500">{i.company}</p>
                      <p className="mt-1 text-xs leading-relaxed text-stone-600">{i.insight}</p>
                    </li>
                  ))}
                </ul>
              )}
              {stats && !stats.llm_enabled && insights && insights.length > 0 && (
                <p className="mt-3 text-[11px] text-stone-400">Add a GROQ_API_KEY on the API for AI-written picks.</p>
              )}
            </div>
            {stats && (
              <div className="card p-4 text-sm">
                <h2 className="font-semibold">Job sources</h2>
                <ul className="mt-2 space-y-1 text-stone-600">
                  {Object.entries(stats.by_source).map(([k, v]) => (
                    <li key={k} className="flex justify-between">
                      <span>{k}</span>
                      <span className="tabular-nums">{v.toLocaleString()}</span>
                    </li>
                  ))}
                </ul>
                <div className="mt-3 flex gap-4 border-t border-stone-100 pt-3 text-stone-600">
                  <Link href="/saved" className="hover:underline">{stats.my_saved} saved</Link>
                  <Link href="/saved?tab=applied" className="hover:underline">{stats.my_applied} applied</Link>
                </div>
              </div>
            )}
          </aside>
        </div>
      )}
    </div>
  );
}

function Select({ value, onChange, options }: { value: string; onChange: (v: string) => void; options: [string, string][] }) {
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)} className="input cursor-pointer py-1.5 pr-7 text-sm">
      {options.map(([v, l]) => (
        <option key={v} value={v}>{l}</option>
      ))}
    </select>
  );
}
