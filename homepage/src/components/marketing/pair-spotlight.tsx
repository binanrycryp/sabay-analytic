import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { PairMark } from "@/components/brand/pair";
import { SectionHead } from "@/components/marketing/section-head";

/**
 * 03 — coverage.
 *
 * Four markets, one clock. Every card carries the same four facts (mark, venue,
 * hours, what the read does with it) and the same 24-slot session strip, so the
 * four cards can be compared at a glance instead of read one by one.
 *
 * The strip is filled to the hours the market actually trades: 24/7 for crypto,
 * 23 of 24 for gold and crude, 24 of 24 inside a 24/5 week for FX. It is drawn
 * from the same numbers the session label prints, so the picture cannot drift
 * away from the text.
 */

const MARKETS: {
  name: string;
  symbol: string;
  copy: string;
  session: string;
  /** UTC hour the market is closed, or -1 when it trades all 24 */
  gapHour: number;
  venue: string;
  tone: string;
  /** What the desk actually leans on when it reads this market. */
  tags: string[];
  /** Illustrative 12-point shape for the card sparkline. */
  spark: number[];
}[] = [
  {
    name: "Gold",
    symbol: "XAUUSD",
    copy: "Macro pressure weighed against swing structure — no forecast attached.",
    session: "Sun–Fri · 23h",
    gapHour: 22,
    venue: "Spot mid",
    tone: "var(--accent)",
    tags: ["DXY", "ATR stop", "structure"],
    spark: [46, 50, 47, 55, 52, 58, 54, 62, 60, 66, 63, 70],
  },
  {
    name: "Bitcoin",
    symbol: "BTCUSDT",
    copy: "Round-the-clock momentum, read on liquidity rather than headlines.",
    session: "24/7",
    gapHour: -1,
    venue: "Binance",
    tone: "#d08a2f",
    tags: ["liquidity", "funding", "24/7"],
    spark: [40, 46, 43, 52, 49, 56, 60, 55, 64, 61, 68, 72],
  },
  {
    name: "Forex",
    symbol: "EURUSD",
    copy: "Majors read on session structure, the same rules across every pair.",
    session: "24/5",
    gapHour: -1,
    venue: "Yahoo",
    tone: "#6f9ecb",
    tags: ["sessions", "majors", "carry"],
    spark: [60, 58, 61, 56, 59, 54, 57, 52, 55, 50, 53, 48],
  },
  {
    name: "Energy",
    symbol: "USO",
    copy: "WTI tracked over the long trends crude actually produces.",
    session: "Sun–Fri · 23h",
    gapHour: 22,
    venue: "Front month",
    tone: "#5f9b83",
    tags: ["trend", "inventories", "roll"],
    spark: [52, 55, 50, 58, 54, 60, 56, 63, 59, 66, 62, 68],
  },
];

/** A small area sparkline drawn from the illustrative series above. */
function Spark({ points, tone }: { points: number[]; tone: string }) {
  const max = Math.max(...points);
  const min = Math.min(...points);
  const span = max - min || 1;
  const coords = points.map((value, i) => {
    const x = (i / (points.length - 1)) * 100;
    const y = 26 - ((value - min) / span) * 22;
    return [x, y] as const;
  });
  const line = coords.map(([x, y], i) => `${i === 0 ? "M" : "L"} ${x.toFixed(1)} ${y.toFixed(1)}`).join(" ");
  const area = `${line} L 100 28 L 0 28 Z`;
  return (
    <svg viewBox="0 0 100 28" preserveAspectRatio="none" aria-hidden className="h-7 w-24 shrink-0 overflow-visible">
      <path d={area} fill={tone} opacity="0.1" />
      <path d={line} fill="none" stroke={tone} strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
      <circle cx="100" cy={coords[coords.length - 1][1]} r="2" fill={tone} />
    </svg>
  );
}

const INSTRUMENTS = ["XAUUSD", "BTCUSDT", "ETHUSDT", "EURUSD", "GBPUSD", "NAS100", "USO"];

/**
 * 24 slots, one per hour of the trading day in UTC. Filled = open, hollow =
 * closed, so Gold and Crude show their one-hour break and Crypto runs end to
 * end. The clock under it says which hours these are.
 */
function SessionStrip({ gapHour, tone }: { gapHour: number; tone: string }) {
  return (
    <div className="mt-2.5">
      <span aria-hidden className="flex h-4 items-end gap-[3px]">
        {Array.from({ length: 24 }, (_, i) => {
          const open = i !== gapHour;
          return (
            <span
              key={i}
              className="flex-1 rounded-[1px]"
              style={{
                height: "100%",
                background: open ? tone : "transparent",
                opacity: open ? 0.85 : 1,
                boxShadow: open ? undefined : "inset 0 0 0 1px var(--line-3)",
              }}
            />
          );
        })}
      </span>
      <span
        aria-hidden
        className="mt-1 flex justify-between font-mono text-[8.5px] tracking-[0.08em] text-[var(--text-6)] uppercase"
      >
        <span>00</span>
        <span>06</span>
        <span>12</span>
        <span>18</span>
        <span>24 utc</span>
      </span>
    </div>
  );
}

export function PairSpotlight() {
  return (
    <section
      id="markets"
      aria-labelledby="markets-heading"
      className="relative scroll-mt-24 overflow-hidden border-y border-[var(--line-1)]"
    >
      <span
        aria-hidden
        className="pointer-events-none absolute -bottom-28 left-1/2 h-64 w-[64rem] -translate-x-1/2 bg-[radial-gradient(closest-side,rgba(74,163,255,0.09),transparent)]"
      />

      <div className="relative mx-auto max-w-7xl px-5 py-14 sm:px-8 sm:py-28">
        <SectionHead
          index="04"
          eyebrow="Coverage"
          title="Four markets,"
          accent="one clock."
          sub="Seven instruments across four asset classes, read by the same rules. A venue is stamped on every quote, so delayed data can never pass itself off as live."
          aside={
            <div className="flex max-w-[22rem] flex-wrap items-center justify-end gap-1.5">
              {INSTRUMENTS.map((symbol) => (
                <span
                  key={symbol}
                  className="rounded-md border border-[var(--line-1)] bg-[rgba(var(--overlay-rgb),0.035)] px-2 py-1 font-mono text-[11.5px] tracking-[0.05em] text-[var(--text-4)] transition-colors hover:border-[var(--accent)]/40 hover:text-[var(--text-2)]"
                >
                  {symbol}
                </span>
              ))}
            </div>
          }
        />

        <div className="d3-stage mt-12 grid gap-3 sm:grid-cols-2 sm:gap-4">
          {MARKETS.map((market, index) => (
            <Link
              key={market.symbol}
              href="/dashboard/terminal"
              data-d3="tilt"
              data-slide={index % 2 === 0 ? "left" : "right"}
              style={{ "--slide-i": index % 4, "--tone": market.tone } as React.CSSProperties}
              className="group relative overflow-hidden rounded-2xl border border-[var(--line-1)] bg-[linear-gradient(180deg,rgba(var(--overlay-rgb),0.04),rgba(var(--overlay-rgb),0.008))] p-5 transition-all duration-300 hover:-translate-y-1 hover:border-[color-mix(in_oklab,var(--tone)_45%,var(--line-2))] sm:p-6"
            >
              {/* the market's own light, behind its mark */}
              <span
                aria-hidden
                className="pointer-events-none absolute -top-16 -right-10 h-44 w-44 rounded-full opacity-0 blur-3xl transition-opacity duration-500 group-hover:opacity-100"
                style={{ background: market.tone }}
              />

              <div className="relative flex items-start gap-4">
                <span
                  className="grid h-14 w-14 shrink-0 place-items-center rounded-2xl border transition-transform duration-300 group-hover:scale-105 sm:h-16 sm:w-16"
                  style={{
                    borderColor: `color-mix(in oklab, ${market.tone} 38%, transparent)`,
                    background: `radial-gradient(circle at 50% 30%, color-mix(in oklab, ${market.tone} 16%, transparent), rgba(var(--overlay-rgb),0.02) 70%)`,
                    boxShadow: `inset 0 0 26px -14px ${market.tone}`,
                  }}
                >
                  <PairMark symbol={market.symbol} size={30} />
                </span>

                <div className="min-w-0 flex-1">
                  <div className="flex items-baseline gap-2.5">
                    <h3 className="font-display text-[20px] font-semibold tracking-[-0.01em] text-[var(--text-1)]">
                      {market.name}
                    </h3>
                    <span className="font-mono text-[12px] tracking-[0.08em] text-[var(--text-4)] uppercase">
                      {market.symbol}
                    </span>
                  </div>
                  <p className="mt-1.5 min-h-[2.9em] max-w-[46ch] text-[14.5px] leading-[1.65] text-[var(--text-4)]">
                    {market.copy}
                  </p>
                  <div className="mt-3 flex flex-wrap items-center gap-1.5">
                    {market.tags.map((tag) => (
                      <span
                        key={tag}
                        className="rounded-md border border-[var(--line-1)] px-1.5 py-0.5 font-mono text-[10px] tracking-[0.08em] text-[var(--text-5)] uppercase"
                      >
                        {tag}
                      </span>
                    ))}
                  </div>
                </div>

                <ArrowUpRight
                  size={16}
                  aria-hidden
                  className="mt-1 shrink-0 text-[var(--text-6)] transition-all duration-300 group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-[var(--accent)]"
                />
              </div>

              {/* venue + hours + the session strip they describe */}
              <div className="relative mt-5 border-t border-[var(--line-1)] pt-3.5">
                <div className="flex items-center justify-between gap-4">
                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 font-mono text-[11px] tracking-[0.06em] text-[var(--text-5)] uppercase">
                  <span className="inline-flex items-center gap-1.5">
                    <span
                      aria-hidden
                      className="h-1.5 w-1.5 rounded-full"
                      style={{ backgroundColor: market.tone }}
                    />
                    {market.venue}
                  </span>
                  <span className="text-[var(--text-6)]">·</span>
                  <span>{market.session}</span>
                  </div>
                  <Spark points={market.spark} tone={market.tone} />
                </div>
                <div className="mt-2.5">
                  <SessionStrip gapHour={market.gapHour} tone={market.tone} />
                </div>
              </div>
            </Link>
          ))}
        </div>

        <div className="mt-6 flex flex-wrap items-center justify-between gap-4 border-t border-[var(--line-1)] pt-5 font-mono text-[11.5px] tracking-[0.06em] text-[var(--text-5)] uppercase">
          <span>every quote carries its provider · a dash means the feed did not answer</span>
          <Link
            href="/register"
            className="group inline-flex items-center gap-2 text-[var(--accent)] transition-colors hover:text-[var(--accent-strong)]"
          >
            Open the terminal
            <span aria-hidden className="transition-transform group-hover:translate-x-1">→</span>
          </Link>
        </div>
      </div>
    </section>
  );
}
