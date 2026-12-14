"use client";

/**
 * One shared poller for SMDI quotes and provider health.
 *
 * Same pattern as `lib/market.ts`: a module-level cache plus a single timer, so
 * the shell, the dashboard and any page that asks for the same symbols share one
 * request instead of opening a timer each.
 */

import { useEffect, useState } from "react";
import { fetchProviders, fetchSmdiQuotes, type ProviderRow, type SmdiQuoteRow } from "@/lib/smdi";

type Listener = (rows: Record<string, SmdiQuoteRow>) => void;

let quotes: Record<string, SmdiQuoteRow> = {};
const quoteListeners = new Set<Listener>();
let quoteTimer: number | null = null;
let quoteSymbols: string[] = [];
let quoteInFlight: Promise<void> | null = null;

async function pullQuotes(): Promise<void> {
  if (quoteInFlight) return quoteInFlight;
  quoteInFlight = (async () => {
    const rows = await fetchSmdiQuotes(quoteSymbols);
    if (rows) {
      quotes = Object.fromEntries(rows.map((row) => [row.symbol, row]));
      quoteListeners.forEach((fn) => fn(quotes));
    }
    quoteInFlight = null;
  })();
  return quoteInFlight;
}

function subscribeQuotes(symbols: string[], fn: Listener): () => void {
  quoteListeners.add(fn);
  const merged = [...new Set([...quoteSymbols, ...symbols])];
  if (merged.length !== quoteSymbols.length) {
    quoteSymbols = merged;
    void pullQuotes();
  } else if (Object.keys(quotes).length > 0) {
    fn(quotes);
  }
  if (quoteTimer === null) {
    quoteTimer = window.setInterval(() => void pullQuotes(), 12_000);
  }
  return () => {
    quoteListeners.delete(fn);
    if (quoteListeners.size === 0 && quoteTimer !== null) {
      window.clearInterval(quoteTimer);
      quoteTimer = null;
    }
  };
}

/** Per-symbol SMDI prices; a symbol without a closed bar is simply absent. */
export function useSmdiQuotes(symbols: string[]): Record<string, SmdiQuoteRow> {
  const key = symbols.join(",");
  const [rows, setRows] = useState<Record<string, SmdiQuoteRow>>(quotes);
  useEffect(() => subscribeQuotes(key ? key.split(",") : [], setRows), [key]);
  return rows;
}

/** Provider health for the status strip. Refreshes every 20 s. */
export function useProviders(): ProviderRow[] | null {
  const [rows, setRows] = useState<ProviderRow[] | null>(null);
  useEffect(() => {
    let disposed = false;
    const load = async () => {
      const next = await fetchProviders();
      if (!disposed && next) setRows(next);
    };
    void load();
    const id = window.setInterval(() => void load(), 20_000);
    return () => {
      disposed = true;
      window.clearInterval(id);
    };
  }, []);
  return rows;
}
