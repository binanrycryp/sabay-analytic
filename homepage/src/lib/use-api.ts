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

  const reload = useCallback(() => setTick((value) => value + 1), []);

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | null = null;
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
    if (options.pollMs && options.pollMs > 0) {
      timer = setTimeout(() => {
        if (alive) setTick((value) => value + 1);
      }, options.pollMs);
    }
    return () => {
      alive = false;
      if (timer) clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tick, options.pollMs, ...deps]);

  return { data, error, loading, reload };
}
