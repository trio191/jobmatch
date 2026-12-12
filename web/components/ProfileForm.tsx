"use client";

import { Loader2 } from "lucide-react";
import { useCallback, useState } from "react";
import CVUpload from "@/components/CVUpload";
import TagInput from "@/components/TagInput";
import { api, type CVParse, type JobType, type Profile } from "@/lib/api";
import { JOB_TYPE_LABELS } from "@/lib/format";

export const EMPTY_PROFILE: Profile = {
  headline: "",
  summary: "",
  desired_titles: [],
  skills: [],
  years_experience: 0,
  location: "",
  country: "",
  remote_only: true,
  job_types: ["full_time"],
  min_salary: null,
};

const JOB_TYPES = Object.keys(JOB_TYPE_LABELS) as JobType[];

export default function ProfileForm({
  initial,
  submitLabel = "Save profile",
  onSaved,
}: {
  initial: Profile;
  submitLabel?: string;
  onSaved: (p: Profile) => void;
}) {
  const [p, setP] = useState<Profile>(initial);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const set = <K extends keyof Profile>(k: K, v: Profile[K]) => setP((prev) => ({ ...prev, [k]: v }));
  const suggest = useCallback((q: string) => api.suggestSkills(q), []);

  const applyCV = (c: CVParse) => {
    setP((prev) => {
      const lower = prev.skills.map((s) => s.toLowerCase());
      const titlesLower = prev.desired_titles.map((s) => s.toLowerCase());
      return {
        ...prev,
        headline: prev.headline || c.headline,
        summary: prev.summary || c.summary,
        desired_titles: [...prev.desired_titles, ...c.desired_titles.filter((t) => !titlesLower.includes(t.toLowerCase()))].slice(0, 6),
        skills: [...prev.skills, ...c.skills.filter((s) => !lower.includes(s.toLowerCase()))].slice(0, 60),
        years_experience: prev.years_experience || c.years_experience,
        location: prev.location || c.location,
        country: prev.country || c.country,
      };
    });
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (p.skills.length < 3) return setError("Add at least 3 skills so matching works well.");
    if (!p.desired_titles.length) return setError("Add at least one job title you are looking for.");
    setSaving(true);
    try {
      onSaved(await api.saveProfile(p));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-6">
      <CVUpload onParsed={applyCV} compact={!!initial.headline} />

      <section className="card space-y-5 p-5 sm:p-6">
        <h2 className="font-semibold">What you are looking for</h2>
        <div>
          <label className="label">Job titles you want</label>
          <TagInput
            value={p.desired_titles}
            onChange={(v) => set("desired_titles", v)}
            max={6}
            placeholder="e.g. Full Stack Developer, AI Engineer (press Enter)"
          />
        </div>
        <div>
          <label className="label">Job types</label>
          <div className="flex flex-wrap gap-2">
            {JOB_TYPES.map((t) => {
              const on = p.job_types.includes(t);
              return (
                <button
                  type="button"
                  key={t}
                  onClick={() => set("job_types", on ? p.job_types.filter((x) => x !== t) : [...p.job_types, t])}
                  className={`rounded-lg border px-3 py-1.5 text-sm transition-colors ${
                    on ? "border-ink bg-ink text-white" : "border-stone-200 bg-white text-stone-600 hover:border-stone-300"
                  }`}
                >
                  {JOB_TYPE_LABELS[t]}
                </button>
              );
            })}
          </div>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="flex cursor-pointer items-start gap-3 rounded-lg border border-stone-200 p-3">
            <input
              type="checkbox"
              checked={p.remote_only}
              onChange={(e) => set("remote_only", e.target.checked)}
              className="mt-0.5 h-4 w-4 accent-emerald-600"
            />
            <span>
              <span className="block text-sm font-medium">Remote only</span>
              <span className="block text-xs text-stone-500">On-site jobs outside your city drop to the bottom.</span>
            </span>
          </label>
          <div>
            <label className="label">Minimum salary (USD / year, optional)</label>
            <input
              type="number"
              min={0}
              className="input"
              value={p.min_salary ?? ""}
              onChange={(e) => set("min_salary", e.target.value ? Number(e.target.value) : null)}
              placeholder="e.g. 30000"
            />
          </div>
        </div>
      </section>

      <section className="card space-y-5 p-5 sm:p-6">
        <h2 className="font-semibold">About you</h2>
        <div>
          <label className="label">Headline</label>
          <input className="input" value={p.headline} onChange={(e) => set("headline", e.target.value)} placeholder="Full Stack Developer | AI Integration" />
        </div>
        <div>
          <label className="label">Skills</label>
          <TagInput value={p.skills} onChange={(v) => set("skills", v)} suggest={suggest} placeholder="Type a skill, pick from the list or press Enter" />
          <p className="mt-1.5 text-xs text-stone-500">{p.skills.length} skills. Put your strongest first. Skills carry the most weight in your score.</p>
        </div>
        <div className="grid gap-4 sm:grid-cols-3">
          <div>
            <label className="label">Years of experience</label>
            <input
              type="number"
              min={0}
              max={50}
              step={0.5}
              className="input"
              value={p.years_experience}
              onChange={(e) => set("years_experience", Number(e.target.value) || 0)}
            />
          </div>
          <div>
            <label className="label">City</label>
            <input className="input" value={p.location} onChange={(e) => set("location", e.target.value)} placeholder="Islamabad" />
          </div>
          <div>
            <label className="label">Country</label>
            <input className="input" value={p.country} onChange={(e) => set("country", e.target.value)} placeholder="Pakistan" />
          </div>
        </div>
        <div>
          <label className="label">Short summary (optional)</label>
          <textarea
            rows={3}
            className="input resize-y"
            value={p.summary}
            onChange={(e) => set("summary", e.target.value)}
            placeholder="What you build, the problems you like, industries you know."
          />
        </div>
      </section>

      {error && <p className="text-sm text-red-600">{error}</p>}
      <div className="flex justify-end">
        <button type="submit" disabled={saving} className="btn-accent px-6">
          {saving && <Loader2 size={16} className="animate-spin" />}
          {submitLabel}
        </button>
      </div>
    </form>
  );
}
