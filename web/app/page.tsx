"use client";

import { ArrowRight, FileSearch, Gauge, RefreshCw } from "lucide-react";
import Link from "next/link";
import MatchRing from "@/components/MatchRing";
import { useAuth } from "@/lib/auth";

const STEPS = [
  { icon: FileSearch, title: "Build your profile once", text: "Upload your CV. Skills, titles and experience fill in by themselves. Fix anything, save." },
  { icon: RefreshCw, title: "Fresh jobs every morning", text: "Thousands of new jobs are pulled daily from public job boards, cleaned and de-duplicated." },
  { icon: Gauge, title: "Every job gets a match %", text: "Skills, title, seniority, location and overall fit, all scored. See why, and what you're missing." },
];

const DEMO = [
  { score: 91, title: "Full Stack Developer · AI Automation", meta: "Brightloop · Remote, Asia", skills: ["Python", "Next.js", "LLMs"] },
  { score: 78, title: "AI Integration Engineer", meta: "Cobalt Signal · Remote, Worldwide", skills: ["RAG", "FastAPI"] },
  { score: 44, title: "Backend Engineer (Python)", meta: "Ledgerly · USA only", skills: ["Python"] },
];

export default function Home() {
  const { user } = useAuth();
  return (
    <div className="mx-auto max-w-6xl px-4 sm:px-6">
      <section className="grid items-center gap-12 py-16 md:grid-cols-2 md:py-24">
        <div className="min-w-0">
          <p className="mb-4 inline-block rounded-full border border-stone-200 bg-white px-3 py-1 text-xs font-medium text-stone-600">
            Free · updated daily
          </p>
          <h1 className="text-4xl font-semibold leading-[1.1] tracking-tight sm:text-5xl">
            Stop scrolling job boards.
            <br />
            <span className="text-accent">See how well each job fits you.</span>
          </h1>
          <p className="mt-5 max-w-md text-lg text-stone-600">
            JobMatch reads every new job and scores it against your profile, then shows the best ones first with the reasons.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link href={user ? "/dashboard" : "/signup"} className="btn-primary px-5 py-2.5">
              {user ? "Open my matches" : "Create free profile"} <ArrowRight size={16} />
            </Link>
            {!user && (
              <Link href="/login" className="btn-ghost px-5 py-2.5">
                I have an account
              </Link>
            )}
          </div>
        </div>

        <div className="min-w-0 space-y-3">
          {DEMO.map((d) => (
            <div key={d.title} className="card flex items-center gap-4 p-4 shadow-sm">
              <MatchRing score={d.score} />
              <div className="min-w-0">
                <p className="truncate font-medium">{d.title}</p>
                <p className="text-sm text-stone-500">{d.meta}</p>
                <div className="mt-2 flex gap-1.5">
                  {d.skills.map((s) => (
                    <span key={s} className="chip bg-emerald-50 text-emerald-800">
                      ✓ {s}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="grid gap-4 border-t border-stone-200 py-16 md:grid-cols-3">
        {STEPS.map(({ icon: Icon, title, text }, i) => (
          <div key={title} className="p-2">
            <div className="mb-4 flex items-center gap-3">
              <span className="grid h-9 w-9 place-items-center rounded-lg bg-ink text-white">
                <Icon size={18} />
              </span>
              <span className="font-mono text-xs text-stone-400">0{i + 1}</span>
            </div>
            <h3 className="font-semibold">{title}</h3>
            <p className="mt-1.5 text-sm text-stone-600">{text}</p>
          </div>
        ))}
      </section>

      <footer className="border-t border-stone-200 py-8 text-sm text-stone-500">
        Jobs come from public job board APIs (Remotive, Arbeitnow, Remote OK, Jobicy). Apply buttons go to the original listing.
      </footer>
    </div>
  );
}
