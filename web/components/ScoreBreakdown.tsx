import type { Breakdown } from "@/lib/api";

const ROWS: { key: keyof Breakdown; label: string; hint: string }[] = [
  { key: "skills", label: "Skills", hint: "Share of the job's key skills on your profile" },
  { key: "title", label: "Job title", hint: "How close the title is to the roles you want" },
  { key: "semantic", label: "Overall fit", hint: "AI similarity between your profile and the full job text" },
  { key: "experience", label: "Experience", hint: "Your years vs the seniority they ask for" },
  { key: "location", label: "Location", hint: "Remote region or city vs where you are" },
];

function barColor(v: number) {
  if (v >= 75) return "bg-emerald-500";
  if (v >= 50) return "bg-sky-500";
  if (v >= 30) return "bg-amber-500";
  return "bg-stone-300";
}

export default function ScoreBreakdown({ b }: { b: Breakdown }) {
  return (
    <div className="space-y-3">
      {ROWS.map(({ key, label, hint }) => {
        const v = b[key];
        if (v === null || typeof v !== "number") return null;
        return (
          <div key={key} title={hint}>
            <div className="mb-1 flex justify-between text-sm">
              <span className="text-stone-600">{label}</span>
              <span className="font-medium tabular-nums">{v}%</span>
            </div>
            <div className="h-1.5 overflow-hidden rounded-full bg-stone-100">
              <div className={`h-full rounded-full ${barColor(v)}`} style={{ width: `${v}%` }} />
            </div>
          </div>
        );
      })}
      {(!b.job_type_ok || !b.salary_ok) && (
        <p className="pt-1 text-xs text-stone-500">
          {!b.job_type_ok && "Job type is not one you picked. "}
          {!b.salary_ok && "Salary is below your minimum."}
        </p>
      )}
    </div>
  );
}
