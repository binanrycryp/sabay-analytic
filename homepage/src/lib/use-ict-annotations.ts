"use client";

/**
 * One source for ICT/SMC chart overlays.
 *
 * The geometry comes from `/charts/annotations` (engines). Narration is a
 * separate, on-demand call so a chart poll never spends a model call unless the
 * trader asks a question.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import type { ChartZone, ChartZoneLine } from "@/components/app/candles-chart";

export type IctExplanation = {
  available: boolean;
  text?: string;
  grounded?: boolean;
  provider?: string;
  model?: string;
  cited?: string[];
  unsupported_citations?: string[];
  reason?: string;
};

type AnnotationData = {
  available: boolean;
  zones?: ChartZone[];
  lines?: ChartZoneLine[];
  last_price?: number;
  summary?: { zones: number; lines: number; by_group: Record<string, number> };
};

export function useIctAnnotations(
  symbol: string | null | undefined,
  timeframe: string | null | undefined,
  enabled = true,
  pollMs = 30_000,
) {
  const [zones, setZones] = useState<ChartZone[]>([]);
  const [lines, setLines] = useState<ChartZoneLine[]>([]);
  const [summary, setSummary] = useState<AnnotationData["summary"]>(undefined);
  const [explanation, setExplanation] = useState<IctExplanation | null>(null);
  const [explaining, setExplaining] = useState(false);
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  useEffect(() => {
    if (!enabled || !symbol || !timeframe) {
      setZones([]);
      setLines([]);
      setSummary(undefined);
      setExplanation(null);
      return;
    }
    let cancelled = false;

    const load = async () => {
      try {
        const response = await fetch(
          `/api/desk/charts/annotations?symbol=${encodeURIComponent(symbol)}&timeframe=${encodeURIComponent(timeframe)}&limit=60`,
          { cache: "no-store" },
        );
        if (!response.ok) return;
        const payload = await response.json();
        const data: AnnotationData | undefined = payload?.data;
        if (cancelled || !data?.available) return;
        setZones(Array.isArray(data.zones) ? data.zones : []);
        setLines(Array.isArray(data.lines) ? data.lines : []);
        setSummary(data.summary);
      } catch {
        // Additive layer: a failed poll leaves the chart exactly as it was.
      }
    };

    void load();
    const timer = setInterval(load, pollMs);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [symbol, timeframe, enabled, pollMs]);

  /** Ask the model to rank the zones it was given. Never invents geometry. */
  const explain = useCallback(async () => {
    if (!symbol || !timeframe || explaining) return;
    setExplaining(true);
    try {
      // F-11: the metered narration is a POST, never a GET — a cross-site
      // navigation cannot spend credits or trigger a model call.
      const response = await fetch(`/api/desk/charts/annotations/explain`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ symbol, timeframe, limit: 60 }),
        cache: "no-store",
      });
      const payload = await response.json();
      const body = payload?.data;
      if (!alive.current) return;
      if (body?.available && Array.isArray(body.zones)) {
        setZones(body.zones);
        setLines(Array.isArray(body.lines) ? body.lines : []);
        setSummary(body.summary);
      }
      setExplanation(
        body?.explanation ?? { available: false, reason: "no explanation returned" },
      );
    } catch (error) {
      if (alive.current) {
        setExplanation({
          available: false,
          reason: error instanceof Error ? error.message : "request failed",
        });
      }
    } finally {
      if (alive.current) setExplaining(false);
    }
  }, [symbol, timeframe, explaining]);

  return {
    zones,
    lines,
    summary,
    explanation,
    explaining,
    explain,
    clearExplanation: useCallback(() => setExplanation(null), []),
  };
}
