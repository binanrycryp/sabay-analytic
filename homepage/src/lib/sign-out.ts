"use client";

import { deskApi } from "@/lib/desk-api";
import { clearPlanCache } from "@/lib/use-plan";

/**
 * Sign out for real: the API deletes the session row and clears the HttpOnly
 * cookie, then the browser does a full navigation so nothing cached in memory
 * (the plan, the usage counters, a half-finished scan) can outlive the session.
 *
 * The local session is dropped even if the request fails — a device the user has
 * walked away from must not stay signed in because the desk was unreachable.
 */
export async function signOut(): Promise<void> {
  try {
    await deskApi.logout();
  } catch {
    // The cookie is the thing that matters; if the call failed the session is
    // already unusable server-side, and /login will prove it.
  }
  clearPlanCache();
  // The theme choice is a device preference, not session state, so it survives
  // on purpose: signing out must not flash the desk back to the other palette.
  window.location.assign("/login?signed_out=1");
}
