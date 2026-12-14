"use client";

import { api, type CurrentUser } from "@/lib/api";
import { usePolled } from "@/hooks/use-remote";

/**
 * The signed-in profile, fetched once per mounted shell.
 *
 * The app shell shows the account's initials, so it needs the name that the
 * identity provider returned rather than a hard-coded placeholder. Panels that
 * need more detail (plan, billing) still read `/account/me` themselves.
 */
export function useCurrentUser() {
  // Polled rather than fetched once. The identity call can transiently fail
  // (a 502 from the proxy while the API restarts is enough), and a one-shot
  // fetch would then pin "signed out" for the life of the page -- which is
  // exactly what made the marketing ticker show dashes to a signed-in user.
  // A slow interval also keeps plan changes from needing a reload.
  //
  // `/api/v1/me` answers with the desk envelope (`{ ok, data: { user, … } }`),
  // so the profile is unwrapped here and the rest of the header keeps seeing a
  // plain user. The earlier path (`/account/me`) does not exist, which is why
  // every marketing page rendered as signed out even with a live cookie.
  return usePolled<CurrentUser>(
    async () => {
      const res = await api.get<{ data: { user: CurrentUser } }>("/api/v1/me");
      return res.data.user;
    },
    { intervalMs: 60_000 },
  );
}

/** Two initials at most, from a display name or an email local-part. */
export function initialsFrom(value: string | null | undefined): string {
  const clean = (value ?? "").trim();
  if (!clean) return "SP";

  const words = clean
    .split(/[\s._-]+/)
    .filter(Boolean)
    .slice(0, 2);

  return words.map((word) => word[0]?.toUpperCase() ?? "").join("") || "SP";
}
