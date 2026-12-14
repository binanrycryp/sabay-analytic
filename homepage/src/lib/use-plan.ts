"use client";

/**
 * One shared read of /me for entitlement checks.
 *
 * Pages used to each fetch /me; a lock screen needs the same answer everywhere
 * and should not add a request per page. The cache is module-level and cleared
 * on demand after a plan change.
 */

import { useEffect, useState } from "react";

import { deskApi, type Me, type PlanFeature } from "@/lib/desk-api";

let cached: Me | null = null;
let inflight: Promise<Me> | null = null;
const listeners = new Set<(me: Me | null) => void>();

export function clearPlanCache() {
  cached = null;
  inflight = null;
  listeners.forEach((notify) => notify(null));
}

async function loadMe(): Promise<Me> {
  if (cached) return cached;
  if (!inflight) {
    inflight = deskApi
      .me()
      .then((me) => {
        cached = me;
        listeners.forEach((notify) => notify(me));
        return me;
      })
      .finally(() => {
        inflight = null;
      });
  }
  return inflight;
}

export function usePlan() {
  const [me, setMe] = useState<Me | null>(cached);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(!cached);

  useEffect(() => {
    let live = true;
    const notify = (next: Me | null) => {
      if (!live) return;
      setMe(next);
      if (next) setLoading(false);
    };
    listeners.add(notify);
    loadMe()
      .then((next) => live && (setMe(next), setLoading(false)))
      .catch((cause) => live && (setError(cause instanceof Error ? cause.message : "Could not read your plan"), setLoading(false)));
    return () => {
      live = false;
      listeners.delete(notify);
    };
  }, []);

  const features: PlanFeature[] = me?.plan?.features ?? [];
  return {
    me,
    loading,
    error,
    planId: me?.plan?.id ?? me?.user.plan ?? null,
    isAdmin: Boolean(me?.plan?.is_admin),
    features,
    allows: (feature: PlanFeature) => features.includes(feature),
    reload: async () => {
      clearPlanCache();
      setLoading(true);
      const next = await loadMe();
      setMe(next);
      setLoading(false);
      return next;
    },
  };
}
