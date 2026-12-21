"use client";

/**
 * Live desk feed over server-sent events.
 *
 * The backend owns the single upstream provider connection (Biquote SignalR for
 * XAUUSD) and republishes validated ticks here. The chart therefore never talks
 * to a provider: it reads `/api/desk/markets/stream` and applies the deltas.
 *
 * Events, as emitted by the backend:
 *   status  — provider, connection, market state, measured data status
 *   tick    — one validated tick (bid/ask/mid/spread + provider timestamp)
 *   candle  — the newest closed bar plus the current forming bar
 *   snapshot— non-streaming symbols: same shapes, polled server-side
 *
 * A dropped connection is reported (`connected: false`), never papered over, and
 * the hook retries with backoff while the browser keeps the tab open.
 */

import { useEffect, useRef, useState } from "react";

export type LiveTick = {
  symbol: string;
  bid: number;
  ask: number;
  mid: number;
  spread: number;
  source: string;
  ts: number;
  received_at: number;
  provider_age_ms: number;
};

export type LiveBar = { t: number; o: number; h: number; l: number; c: number; v?: number };

export type LiveStatus = {
  provider: string;
  connection: string;
  market_state: "OPEN" | "CLOSED" | "UNKNOWN";
  data_status: "LIVE" | "DELAYED" | "STALE" | "OFFLINE";
  last_tick_at: string | null;
  last_tick_age_ms: number | null;
  feed_source: string | null;
  last_candle_at?: string | null;
  last_candle_age_ms?: number | null;
  reconnects?: number;
  bid: number | null;
  ask: number | null;
  mid: number | null;
  spread: number | null;
  server_time: string | null;
};

export type LiveFeed = {
  connected: boolean;
  status: LiveStatus | null;
  tick: LiveTick | null;
  forming: LiveBar | null;
  /** The newest bar the provider has confirmed closed (deduped by open time). */
  closed: LiveBar | null;
  /** Identifies the active source so the chart can label itself honestly. */
  source: string | null;
};

const EMPTY: LiveFeed = { connected: false, status: null, tick: null, forming: null, closed: null, source: null };

function toBar(raw: unknown): LiveBar | null {
  if (!raw || typeof raw !== "object") return null;
  const row = raw as Record<string, unknown>;
  const t = Number(row.t ?? row.openTime);
  const o = Number(row.o ?? row.open);
  const h = Number(row.h ?? row.high);
  const l = Number(row.l ?? row.low);
  const c = Number(row.c ?? row.close);
  if (![t, o, h, l, c].every(Number.isFinite)) return null;
  return { t, o, h, l, c, v: Number(row.v ?? 0) };
}

export function useLiveFeed(
  symbol: string,
  timeframe: string,
  options: { enabled?: boolean } = {},
): LiveFeed {
  const enabled = options.enabled !== false;
  const [feed, setFeed] = useState<LiveFeed>(EMPTY);
  const retryRef = useRef<number>(1000);

  useEffect(() => {
    if (!enabled || typeof window === "undefined") {
      setFeed(EMPTY);
      return;
    }
    let source: EventSource | null = null;
    let closedByUs = false;
    let timer: number | undefined;

    const connect = () => {
      if (closedByUs) return;
      const url = `/api/desk/markets/stream?symbol=${encodeURIComponent(symbol)}&timeframe=${encodeURIComponent(timeframe)}`;
      source = new EventSource(url);

      source.onopen = () => {
        retryRef.current = 1000;
        setFeed((current) => ({ ...current, connected: true }));
      };

      source.addEventListener("status", (event) => {
        try {
          const data = JSON.parse((event as MessageEvent<string>).data) as LiveStatus;
          setFeed((current) => ({
            ...current,
            connected: true,
            status: data,
            source: data.provider ?? current.source,
          }));
        } catch {
          /* ignore malformed frame */
        }
      });

      source.addEventListener("tick", (event) => {
        try {
          const data = JSON.parse((event as MessageEvent<string>).data) as LiveTick;
          if (!Number.isFinite(data.mid)) return;
          setFeed((current) => ({ ...current, connected: true, tick: data }));
        } catch {
          /* ignore malformed frame */
        }
      });

      source.addEventListener("candle", (event) => {
        try {
          const data = JSON.parse((event as MessageEvent<string>).data) as {
            candle?: unknown;
            forming?: unknown;
            provider?: string;
          };
          const closedBar = toBar(data.candle);
          const formingBar = toBar(data.forming);
          setFeed((current) => ({
            ...current,
            connected: true,
            closed: closedBar ?? current.closed,
            forming: formingBar ?? current.forming,
            source: data.provider ?? current.source,
          }));
        } catch {
          /* ignore malformed frame */
        }
      });

      // Non-streaming symbols are republished as snapshots by the backend.
      source.addEventListener("snapshot", (event) => {
        try {
          const data = JSON.parse((event as MessageEvent<string>).data) as {
            mid?: number;
            bid?: number;
            ask?: number;
            spread?: number;
            provider?: string;
            data_status?: string;
            ts?: number | null;
            source?: string | null;
            forming?: unknown;
            candle?: unknown;
          };
          const mid = Number(data.mid);
          const closedBar = toBar(data.candle);
          const formingBar = toBar(data.forming);
          setFeed((current) => ({
            ...current,
            connected: true,
            forming: formingBar ?? current.forming,
            closed: closedBar ?? current.closed,
            source: data.provider ?? current.source,
            tick: Number.isFinite(mid)
              ? {
                  symbol,
                  bid: Number(data.bid ?? mid),
                  ask: Number(data.ask ?? mid),
                  mid,
                  spread: Number(data.spread ?? 0),
                  source: String(data.source ?? data.provider ?? ""),
                  ts: Number(data.ts ?? Date.now()),
                  received_at: Date.now(),
                  provider_age_ms: 0,
                }
              : current.tick,
            status: current.status ?? {
              provider: String(data.provider ?? ""),
              connection: "CONNECTED",
              market_state: "UNKNOWN",
              data_status: (data.data_status as LiveStatus["data_status"]) ?? "UNKNOWN" as LiveStatus["data_status"],
              last_tick_at: null,
              last_tick_age_ms: null,
              feed_source: null,
              bid: null,
              ask: null,
              mid: null,
              spread: null,
              server_time: null,
            },
          }));
        } catch {
          /* ignore malformed frame */
        }
      });

      source.onerror = () => {
        setFeed((current) => ({ ...current, connected: false }));
        source?.close();
        source = null;
        if (closedByUs) return;
        const delay = Math.min(retryRef.current, 15_000);
        retryRef.current = Math.min(retryRef.current * 2, 15_000);
        timer = window.setTimeout(connect, delay);
      };
    };

    // A stream kept open in a hidden tab occupies a server stream slot and
    // keeps receiving frames nobody is looking at. Close it when hidden and
    // reconnect (retrying from 1s) the moment the tab comes back.
    const onVisibility = () => {
      if (document.visibilityState === "hidden") {
        closedByUs = true;
        if (timer) window.clearTimeout(timer);
        timer = undefined;
        source?.close();
        source = null;
        setFeed((current) => ({ ...current, connected: false }));
      } else if (closedByUs) {
        closedByUs = false;
        retryRef.current = 1000;
        connect();
      }
    };
    document.addEventListener("visibilitychange", onVisibility);

    connect();
    return () => {
      closedByUs = true;
      document.removeEventListener("visibilitychange", onVisibility);
      if (timer) window.clearTimeout(timer);
      source?.close();
    };
  }, [symbol, timeframe, enabled]);

  return feed;
}
