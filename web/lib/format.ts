export function timeAgo(iso: string): string {
  const diff = Date.now() - new Date(iso).getTime();
  const h = Math.floor(diff / 3_600_000);
  if (h < 1) return "just now";
  if (h < 24) return `${h}h ago`;
  const d = Math.floor(h / 24);
  if (d < 30) return `${d}d ago`;
  return `${Math.floor(d / 30)}mo ago`;
}

export const JOB_TYPE_LABELS: Record<string, string> = {
  full_time: "Full-time",
  part_time: "Part-time",
  contract: "Contract",
  freelance: "Freelance",
  internship: "Internship",
};

export const LEVEL_LABELS: Record<string, string> = {
  intern: "Intern",
  junior: "Junior",
  mid: "Mid-level",
  senior: "Senior",
  lead: "Lead / Staff",
};

const REGION_LABELS: Record<string, string> = {
  worldwide: "Worldwide",
  americas: "Americas",
  latam: "LatAm",
  europe: "Europe",
  uk: "UK",
  mena: "Middle East",
  asia: "Asia",
  oceania: "Oceania",
  africa: "Africa",
};

export function regionLabel(region: string): string {
  return region
    .split(",")
    .filter((r) => r && r !== "unknown")
    .map((r) => REGION_LABELS[r] || r)
    .join(", ");
}

export function scoreTone(score: number): { text: string; bg: string; ring: string; label: string } {
  if (score >= 75) return { text: "text-emerald-700", bg: "bg-emerald-50", ring: "#059669", label: "Strong match" };
  if (score >= 55) return { text: "text-sky-700", bg: "bg-sky-50", ring: "#0284c7", label: "Good match" };
  if (score >= 35) return { text: "text-amber-700", bg: "bg-amber-50", ring: "#d97706", label: "Partial match" };
  return { text: "text-stone-500", bg: "bg-stone-100", ring: "#a8a29e", label: "Low match" };
}
