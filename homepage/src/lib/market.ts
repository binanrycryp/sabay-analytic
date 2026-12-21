"use client";

/**
 * Live market data (client).
 *
 * One poller for the whole app: `/api/desk/markets/quotes` every 3s, shared by
 * the shell, the overview and the terminal through a tiny module-level cache so
 * six components do not open six timers. The backend serves this from a warm
 * in-memory cache (2-5 ms), so a 3s cadence costs nothing and the tape feels
 * live instead of stepping every quarter minute.
 *
 * The API always says whether a number is live. When it is not, `live` is false
 * and the UI says "local tape" instead of pretending the price is real.
 */

import { useEffect, useState } from "react";

export type LiveQuote = {
  symbol: string;
  price: number;
  change_pct: number;
  prev_close: number;
  ts: number;
  provider: "binance" | "yahoo" | "biquote";
  ticker: string;
  note: string;
  digits: number;
  label: string;
  /** Freshness as the backend sees it; never inferred from the HTTP status. */
  data_status?: "LIVE" | "DELAYED" | "STALE" | "OFFLINE" | "UNAVAILABLE";
  provider_age_ms?: number;
  cache_age_ms?: number;
};

export type MarketSnapshot = {
  live: boolean;
  updatedAt: number;
  quotes: Record<string, LiveQuote>;
  order: string[];
  error?: string;
};

const EMPTY: MarketSnapshot = { live: false, updatedAt: 0, quotes: {}, order: [] };

type Listener = (snap: MarketSnapshot) => void;

let snapshot: MarketSnapshot = EMPTY;
let listeners = new Set<Listener>();
let timer: number | null = null;
let inFlight: Promise<void> | null = null;

async function pull(): Promise<void> {
  if (inFlight) return inFlight;
  inFlight = (async () => {
    try {
      const response = await fetch("/api/desk/markets/quotes", { cache: "no-store" });
      const body = (await response.json()) as
        | { ok: true; data: { live: boolean; quotes: LiveQuote[] } }
        | { ok: false; error: { message: string } };
      if (!response.ok || !body.ok) throw new Error(body.ok ? "bad response" : body.error.message);
      const quotes: Record<string, LiveQuote> = {};
      const order: string[] = [];
      for (const q of body.data.quotes ?? []) {
        quotes[q.symbol] = q;
        order.push(q.symbol);
      }
      snapshot = { live: Boolean(body.data.live) && order.length > 0, updatedAt: Date.now(), quotes, order };
    } catch (error) {
      snapshot = {
        ...snapshot,
        live: false,
        updatedAt: Date.now(),
        error: error instanceof Error ? error.message : "market feed unreachable",
      };
    } finally {
      listeners.forEach((fn) => fn(snapshot));
      inFlight = null;
    }
  })();
  return inFlight;
}

let wakeBound = false;

function subscribe(fn: Listener) {
  listeners.add(fn);
  fn(snapshot);
  if (timer === null) {
    void pull();
    if (!wakeBound) {
      wakeBound = true;
      // Coming back to the tab should not show a quarter-minute-old price.
      const wake = () => {
        if (document.visibilityState === "visible") void pull();
      };
      document.addEventListener("visibilitychange", wake);
      window.addEventListener("focus", wake);
    }
    // Poll only while the tab is visible: a page left open in the background
    // should cost the server nothing and still be fresh on return (wake above).
    timer = window.setInterval(() => {
      if (document.visibilityState === "visible") void pull();
    }, 3_000);
  }
  return () => {
    listeners.delete(fn);
    if (listeners.size === 0 && timer !== null) {
      window.clearInterval(timer);
      timer = null;
    }
  };
}

export function useLiveMarket(): MarketSnapshot {
  const [snap, setSnap] = useState<MarketSnapshot>(snapshot);
  useEffect(() => subscribe(setSnap), []);
  return snap;
}

/** Price with the instrument's own decimals, and a thin-space thousands mark. */
export function fmtPrice(value: number | undefined, digits = 2): string {
  if (value === undefined || Number.isNaN(value)) return "—";
  return value.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function fmtChange(value: number | undefined): string {
  if (value === undefined || Number.isNaN(value)) return "—";
  return `${value >= 0 ? "+" : ""}${value.toFixed(2)}%`;
}
