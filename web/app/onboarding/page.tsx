"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { PageSpinner } from "@/components/PageState";
import ProfileForm, { EMPTY_PROFILE } from "@/components/ProfileForm";
import { api, type Profile } from "@/lib/api";
import { useAuth, useRequireAuth } from "@/lib/auth";

export default function OnboardingPage() {
  const { user } = useRequireAuth();
  const { refresh } = useAuth();
  const router = useRouter();
  const [initial, setInitial] = useState<Profile | null>(null);

  useEffect(() => {
    if (!user) return;
    api
      .getProfile()
      .then((p) => setInitial(p ?? EMPTY_PROFILE))
      .catch(() => setInitial(EMPTY_PROFILE));
  }, [user]);

  if (!user || !initial) return <PageSpinner />;

  return (
    <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
      <p className="font-mono text-xs uppercase tracking-wider text-stone-400">Step 1 of 1</p>
      <h1 className="mt-2 text-2xl font-semibold tracking-tight">Hi {user.name.split(" ")[0]}, let&apos;s set up your profile</h1>
      <p className="mt-1 mb-8 text-stone-600">Upload your CV to fill everything in, then check it. You can change it any time.</p>
      <ProfileForm
        initial={initial}
        submitLabel="Save and show my matches"
        onSaved={async () => {
          await refresh();
          router.push("/dashboard");
        }}
      />
    </div>
  );
}
