import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { PairMark } from "@/components/brand/pair";
import { SectionHead } from "@/components/marketing/section-head";

const MARKETS: {
  name: string;
  symbol: string;
  copy: string;
  session: string;
  venue: string;
  tone: string;
}[] = [
  {
    name: "Gold",
    symbol: "XAUUSD",
    copy: "Macro pressure weighed against swing structure — no forecast attached.",
    session: "Sun–Fri · 23h",
    venue: "Spot mid",
    tone: "var(--accent)",
  },
  {
    name: "Bitcoin",
    symbol: "BTCUSDT",
    copy: "Round-the-clock momentum, read on liquidity rather than headlines.",
    session: "24/7",
    venue: "Binance",
    tone: "#e0a35a",
  },
  {
    name: "Forex",
    symbol: "EURUSD",
    copy: "Majors read on session structure, the same rules across every pair.",
    session: "24/5",
    venue: "Yahoo",
    tone: "#8fb4d9",
  },
  {
    name: "Energy",
    symbol: "USO",
    copy: "WTI tracked over the long trends crude actually produces.",
    session: "Sun–Fri",
    venue: "Front month",
    tone: "#93b8a4",
  },
];

/**
 * Markets band.
 *
 * A coverage ledger: instrument, how the read uses it, the venue that priced the
 * number and the hours it trades. The marks are large enough to scan from a
 * sofa — a watchlist that cannot be recognised at a glance is a list, not a desk.
 */
export function PairSpotlight() {
  return (
    <section id="markets" aria-labelledby="markets-heading" className="scroll-mt-24 border-y border-white/[0.07]">
      <div className="mx-auto max-w-7xl px-5 py-20 sm:px-8 sm:py-28">
        <SectionHead
          index="03"
          eyebrow="Coverage"
          title="Four markets,"
          accent="one clock."
          sub="Seven instruments across four asset classes, read by the same rules. A venue is stamped on every quote, so delayed data can never pass itself off as live."
          aside={
            <div className="flex max-w-[22rem] flex-wrap items-center gap-1.5">
              {["XAUUSD", "BTCUSDT", "ETHUSDT", "EURUSD", "GBPUSD", "NAS100", "USO"].map((symbol) => (
                <span
                  key={symbol}
                  className="rounded-md border border-white/[0.09] bg-white/[0.025] px-2 py-1 font-mono text-[12px] tracking-[0.05em] text-ink-400"
                >
                  {symbol}
                </span>
              ))}
            </div>
          }
        />

        <div className="d3-stage mt-12 border-t border-white/[0.09]">
          {MARKETS.map((market, index) => (
            <Link
              key={market.symbol}
              href="/terminal"
              data-d3="tilt"
              data-slide={index % 2 === 0 ? "left" : "right"}
              style={{ "--slide-i": index % 4 } as React.CSSProperties}
              className="group relative grid grid-cols-[1fr_auto] items-center gap-4 border-b border-white/[0.07] py-6 transition-colors hover:bg-white/[0.022] sm:grid-cols-[1.1fr_1.45fr_auto_auto] sm:gap-6 sm:pl-3"
            >
              <span
                aria-hidden
                className="absolute inset-y-3 left-0 w-[2px] scale-y-0 rounded-full bg-gold-400/60 transition-transform duration-300 group-hover:scale-y-100"
              />

              <span className="flex min-w-0 items-center gap-4">
                <span className="font-mono text-[12px] tabular-nums text-ink-600 transition-colors group-hover:text-gold-300">
                  {String(index + 1).padStart(2, "0")}
                </span>
                <span
                  className="grid h-12 w-12 shrink-0 place-items-center rounded-full border transition-transform duration-300 group-hover:scale-105 sm:h-14 sm:w-14"
                  style={{
                    borderColor: `${market.tone}45`,
                    background: `radial-gradient(circle at 50% 35%, ${market.tone}18, rgba(255,255,255,0.02) 70%)`,
                    boxShadow: `inset 0 0 26px -12px ${market.tone}90`,
                  }}
                >
                  <PairMark symbol={market.symbol} size={26} />
                </span>
                <span className="min-w-0">
                  <span className="block font-display text-[18px] font-semibold tracking-[-0.01em] text-ink-50">
                    {market.name}
                  </span>
                  <span className="mt-0.5 block font-mono text-[12px] tracking-[0.1em] text-ink-500 uppercase">
                    {market.symbol}
                  </span>
                </span>
              </span>

              <span className="hidden max-w-[50ch] text-[15px] leading-[1.65] text-ink-400 sm:block">{market.copy}</span>

              <span className="hidden items-center gap-2 font-mono text-[12px] tracking-[0.05em] text-ink-400 sm:flex">
                <span aria-hidden className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: market.tone }} />
                {market.venue}
              </span>

              <span className="flex items-center justify-end gap-2.5 font-mono text-[12px] tracking-[0.05em] text-ink-300">
                {market.session}
                <ArrowUpRight
                  size={14}
                  aria-hidden
                  className="text-ink-600 transition-transform group-hover:-translate-y-0.5 group-hover:text-gold-300"
                />
              </span>
            </Link>
          ))}
        </div>

        <div className="mt-5 flex flex-wrap items-center justify-between gap-4 font-mono text-[12px] tracking-[0.07em] text-ink-500 uppercase">
          <span>every quote carries its provider · a dash means the feed did not answer</span>
          <Link
            href="/register"
            className="group inline-flex items-center gap-2 text-gold-200 transition-colors hover:text-gold-100"
          >
            Open the terminal
            <span aria-hidden className="transition-transform group-hover:translate-x-1">→</span>
          </Link>
        </div>
      </div>
    </section>
  );
}
