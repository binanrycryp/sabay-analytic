"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, type MarketSnapshot } from "@/lib/api";
import { useCurrentUser } from "@/hooks/use-current-user";
import { PairMark } from "@/components/brand/pair";

/**
 * Quote ticker.
 *
 * A continuously drifting strip of instruments under the header. It always
 * moves, signed in or not: the motion is what makes it read as a live tape
 * rather than a row of labels.
 *
 * The prices are the honest part. Every market endpoint sits behind a profile,
 * there is no anonymous quote feed, so:
 *
 *   signed in  -> real price and change from the licensed feed, polled.
 *   signed out -> the pair and its name only, with one explicit note that
 *                 live prices need an account.
 *
 * A number never appears unless it came from the feed. The slot where a price
 * would be holds a neutral dash instead, so the shape of the row is the same
 * and nothing looks like a frozen quote.
 */

const TICKER_SYMBOLS = ["XAUUSD", "BTCUSDT", "EURUSD", "GBPUSD", "ETHUSDT", "USOIL"];

/** Friendly names, so a visitor with no feed still learns what each row is. */
const LABELS: Record<string, string> = {
  XAUUSD: "Gold",
  BTCUSDT: "Bitcoin",
  EURUSD: "Euro",
  GBPUSD: "Sterling",
  ETHUSDT: "Ethereum",
  USOIL: "Crude",
};

/**
 * Decimal places for a quote.
 *
 * FX pairs quote to five decimals and a yen pair to three; everything else to
 * two. Without this the strip showed EURUSD as "1.1", which reads as broken
 * rather than precise.
 */
function fmtPrice(symbol: string, price: number): string {
  const digits = /JPY/.test(symbol) ? 3 : /^(EUR|GBP|AUD|USD|CAD|CHF|NZD)/.test(symbol) ? 5 : 2;
  return price.toLocaleString(undefined, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

/**
 * One row of the tape.
 *
 * Shared by the live list and its duplicate so the two cannot drift apart in
 * markup, which would show as a visible jump at the loop seam.
 */
function Row({
  symbol,
  quote,
  hidden,
}: {
  symbol: string;
  quote?: MarketSnapshot;
  hidden?: boolean;
}) {
  const up = quote ? quote.changePct >= 0 : false;

  return (
    <span
      aria-hidden={hidden || undefined}
      className="group flex items-center gap-2.5 text-[14px] whitespace-nowrap"
    >
      <PairMark symbol={symbol} size={17} />

      <span className="flex flex-col leading-none">
        <span className="font-semibold text-ink-100">{symbol}</span>
        <span className="mt-1 text-[12px] tracking-[0.02em] text-ink-500">{LABELS[symbol]}</span>
      </span>

      {quote ? (
        <>
          <span className="ml-1 font-medium text-ink-200 tabular-nums">
            {fmtPrice(symbol, quote.price)}
          </span>
          <span
            className={`text-[12px] font-semibold tabular-nums ${up ? "text-jade-400" : "text-rose-400"}`}
          >
            {up ? "▲" : "▼"} {Math.abs(quote.changePct).toFixed(2)}%
          </span>
        </>
      ) : (
        // No feed, so no number. A dash holds the slot rather than a fake.
        <span className="ml-1 text-ink-500 tabular-nums">—</span>
      )}
    </span>
  );
}

export function QuoteTicker() {
  const user = useCurrentUser();
  const [quotes, setQuotes] = useState<MarketSnapshot[]>([]);

  const signedIn = Boolean(user.data);

  useEffect(() => {
    if (!signedIn) return;
    let alive = true;

    const load = async () => {
      try {
        const snaps = await api.get<(MarketSnapshot | null)[]>(
          `/api/v1/market/snapshots?symbols=${TICKER_SYMBOLS.join(",")}&timeframe=15m`,
        );
        if (!alive) return;
        setQuotes(snaps.filter((s): s is MarketSnapshot => s !== null));
      } catch {
        // Keep whatever we already have; the strip degrades to the quiet state.
      }
    };

    void load();
    const id = window.setInterval(load, 30_000);
    return () => {
      alive = false;
      window.clearInterval(id);
    };
  }, [signedIn]);

  // Map by symbol so a partial response still fills the rows it can, and keep
  // the declared order rather than whatever order the API returned.
  const bySymbol = new Map(quotes.map((q) => [q.symbol, q]));
  const rows = TICKER_SYMBOLS.map((s) => ({ symbol: s, quote: bySymbol.get(s) }));

  return (
    <div
      className="relative border-y border-white/5 bg-[var(--surface-navy-soft)]/80"
      aria-label={signedIn ? "Live quotes" : "Tracked instruments"}
    >
      {/*
       * The stripe note sits in the flex row, not over it. It used to be an
       * absolutely-positioned pill across the middle of the tape, which covered
       * two instruments outright and read as a rendering bug.
       */}
      <div className="flex items-stretch">
        <div
          aria-hidden
          className="relative z-10 hidden shrink-0 select-none items-center gap-2 border-r border-[var(--line-1)] px-3.5 font-mono text-[11px] font-semibold tracking-[0.18em] text-[var(--accent-ink)] uppercase sm:flex"
        >
          <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent)] shadow-[0_0_8px_rgba(240,185,11,0.6)]" />
          Markets
        </div>
        <div className="relative min-w-0 flex-1 overflow-hidden">
          {/* edges fade so rows enter and leave instead of being chopped */}
          <div
            aria-hidden
            className="pointer-events-none absolute inset-y-0 left-0 z-10 w-28 bg-gradient-to-r from-[var(--surface-navy-soft)] via-[var(--surface-navy-soft)]/70 to-transparent"
          />
          <div
            aria-hidden
            className="pointer-events-none absolute inset-y-0 right-0 z-10 w-14 bg-gradient-to-l from-[var(--surface-navy-soft)] to-transparent"
          />

          <div className="quote-marquee flex w-max items-center gap-9 px-4 py-2">
            {rows.map((r) => (
              <Row key={r.symbol} symbol={r.symbol} quote={r.quote} />
            ))}
            {/* the loop needs an exact second copy to be seamless */}
            {rows.map((r) => (
              <Row key={`dup-${r.symbol}`} symbol={r.symbol} quote={r.quote} hidden />
            ))}
          </div>
        </div>

        {!signedIn ? (
          <Link
            href="/login"
            className="hidden shrink-0 items-center gap-1.5 border-l border-[var(--line-1)] px-3.5 font-mono text-[12px] tracking-[0.06em] text-[color:var(--text-3)] uppercase transition-colors hover:text-[color:var(--text-1)] sm:flex"
          >
            Sign in for live prices
          </Link>
        ) : null}
      </div>
    </div>
  );
}
