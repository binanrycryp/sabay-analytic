"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Minimal data-fetch hook for the desk pages.
 *
 * Every page reads from the Python API through this hook and renders an explicit
 * loading / error / empty state. There is no local mock fallback anywhere in the
 * product: if the API is down the page says so instead of inventing numbers.
 */

export type Query<T> = {
  data: T | null;
  error: string | null;
  loading: boolean;
  reload: () => void;
};

export function useApi<T>(loader: () => Promise<T>, deps: unknown[] = [], options: { pollMs?: number } = {}): Query<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);
  const loaderRef = useRef(loader);
  loaderRef.current = loader;
  const pollMs = options.pollMs ?? 0;

  const reload = useCallback(() => setTick((value) => value + 1), []);

  // Initial load and explicit reloads / dependency changes show the loading
  // state. Background polling below updates data in place so the page never
  // flickers back to a skeleton every few seconds.
  useEffect(() => {
    let alive = true;
    setLoading(true);
    void (async () => {
      try {
        const result = await loaderRef.current();
        if (!alive) return;
        setData(result);
        setError(null);
      } catch (cause) {
        if (!alive) return;
        setError(cause instanceof Error ? cause.message : "Request failed.");
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tick, ...deps]);

  // Polling: chained timeouts, paused while the tab is hidden (a background
  // tab should not keep hitting the API), and it never flips `loading`.
  useEffect(() => {
    if (!pollMs || pollMs <= 0) return;
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let inFlight = false;
    const schedule = () => {
      timer = setTimeout(() => {
        if (!alive) return;
        if (typeof document !== "undefined" && document.visibilityState === "hidden") {
          schedule();
          return;
        }
        if (inFlight) {
          schedule();
          return;
        }
        inFlight = true;
        void (async () => {
          try {
            const result = await loaderRef.current();
            if (!alive) return;
            setData(result);
            setError(null);
          } catch (cause) {
            if (!alive) return;
            setError(cause instanceof Error ? cause.message : "Request failed.");
          } finally {
            inFlight = false;
            if (alive) schedule();
          }
        })();
      }, pollMs);
    };
    schedule();
    return () => {
      alive = false;
      if (timer) clearTimeout(timer);
    };
  }, [pollMs]);

  return { data, error, loading, reload };
}
