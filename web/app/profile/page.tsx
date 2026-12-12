"use client";

import { CheckCircle2 } from "lucide-react";
import { useEffect, useState } from "react";
import { PageSpinner } from "@/components/PageState";
import ProfileForm, { EMPTY_PROFILE } from "@/components/ProfileForm";
import { api, type Profile } from "@/lib/api";
import { useRequireAuth } from "@/lib/auth";

export default function ProfilePage() {
  const { user } = useRequireAuth();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [saved, setSaved] = useState(false);
  const [formKey, setFormKey] = useState(0);

  useEffect(() => {
    if (!user) return;
    api
      .getProfile()
      .then((p) => setProfile(p ?? EMPTY_PROFILE))
      .catch(() => setProfile(EMPTY_PROFILE));
  }, [user]);

  if (!user || !profile) return <PageSpinner />;

  return (
    <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
      <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Your profile</h1>
          <p className="mt-1 text-stone-600">
            {user.email} · {profile.has_cv ? "CV on file" : "No CV uploaded"}
          </p>
        </div>
        {profile.completeness !== undefined && (
          <div className="w-48">
            <div className="mb-1 flex justify-between text-xs text-stone-500">
              <span>Profile strength</span>
              <span className="font-medium text-ink">{profile.completeness}%</span>
            </div>
            <div className="h-1.5 overflow-hidden rounded-full bg-stone-200">
              <div className="h-full rounded-full bg-accent" style={{ width: `${profile.completeness}%` }} />
            </div>
          </div>
        )}
      </div>
      {saved && (
        <div className="mb-6 flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          <CheckCircle2 size={16} /> Saved. Your matches are re-scored with the new profile.
        </div>
      )}
      <ProfileForm
        key={formKey}
        initial={profile}
        onSaved={(p) => {
          setProfile(p);
          setFormKey((k) => k + 1);
          setSaved(true);
          window.scrollTo({ top: 0, behavior: "smooth" });
        }}
      />
    </div>
  );
}
