"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "@/lib/api";

type Options = { intervalMs?: number; enabled?: boolean };

/**
 * Polls an async function and returns its result.
 *
 * Used for POST-style reads (scanner runs, analysis bundles) where the call
 * carries a body. The previous result stays visible while refreshing so the UI
 * never blanks out on a slow request.
 */
export function usePolled<T>(run: () => Promise<T>, options: Options = {}) {
  const { intervalMs = 0, enabled = true } = options;

  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(enabled);
  const [version, setVersion] = useState(0);

  // Keep the latest closure without touching it during render.
  const runRef = useRef(run);
  useEffect(() => {
    runRef.current = run;
  }, [run]);

  // Must start true. A separate effect that flips it on mount runs *after*
  // the fetching effect below, which meant the first load saw mounted===false,
  // bailed out, and left `loading` stuck true forever.
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;

    const load = async () => {
      try {
        const result = await runRef.current();
        if (cancelled || !mounted.current) return;
        setData(result);
        setError(null);
      } catch (err) {
        if (cancelled || !mounted.current) return;
        setError(err instanceof ApiError ? err.message : "Unable to load this data");
      } finally {
        if (!cancelled && mounted.current) setLoading(false);
      }
    };

    void load();

    if (!intervalMs) return () => { cancelled = true; };

    const id = setInterval(() => void load(), intervalMs);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, [enabled, intervalMs, version]);

  const refresh = useCallback(() => {
    setLoading(true);
    setVersion((v) => v + 1);
  }, []);

  return { data, error, loading, refresh };
}
