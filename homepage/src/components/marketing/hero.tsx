import type { CSSProperties } from "react";
import Link from "next/link";
import { ChartCandlestick, ShieldCheck, Zap } from "lucide-react";
import { FoundersTerminal } from "@/components/marketing/founders-terminal";
import { ThinkingBrain } from "@/components/marketing/thinking-brain";
import { FairyLights } from "@/components/festive/fairy-lights";
import { SantaSleigh } from "@/components/festive/sleigh";

/**
 * Letters rise in sequence; `--i` sets each character's place in the queue.
 *
 * The full string stays available to assistive tech through the parent
 * heading; the per-letter spans are decorative, so they are hidden from it.
 */
function Stagger({ text, start = 0 }: { text: string; start?: number }) {
  // Words are wrapped in a nowrap span so a letter-level split cannot break a
  // word in half ("cr / ypto"). The queue index keeps running across words so
  // the rise reads as one sentence.
  let n = start;

  return (
    <span aria-hidden>
      {text.split(" ").map((word, w, all) => (
        <span key={w} className="inline-block whitespace-nowrap">
          {Array.from(word).map((ch) => {
            const i = n++;
            return (
              <span key={i} className="zq-letter" style={{ "--i": i } as React.CSSProperties}>
                {ch}
              </span>
            );
          })}
          {/* A real non-breaking space between words: the letters can rise
              independently without the sentence collapsing into one token. */}
          {w < all.length - 1 ? " " : null}
        </span>
      ))}
    </span>
  );
}

/**
 * Landing hero.
 *
 * One column of copy over the teal field. No chart, no marketing panel: the
 * landing page states what the engine does and gets out of the way. The
 * terminal itself lives behind the sign-in.
 */
export function Hero() {
  return (
    <section id="hero" className="relative flex min-h-[78vh] scroll-mt-24 items-center overflow-hidden">
      <div aria-hidden className="hero-field absolute inset-0 z-0" />
      <div
        aria-hidden
        className="grid-bg pointer-events-none absolute inset-0 z-0 opacity-[0.3]"
        style={{
          maskImage: "radial-gradient(ellipse 80% 70% at 60% 20%, #000 10%, transparent 75%)",
        }}
      />
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 z-[1] bg-gradient-to-t from-[var(--hero-base)] via-transparent to-[var(--hero-base)]/40"
      />

      {/* the thinking brain: the hero's animated background */}
      <ThinkingBrain />

      {/* the season: lights strung under the header, Santa crossing the sky */}
      <FairyLights className="z-[3]" />
      <SantaSleigh />

      <div className="depth-hero relative z-10 mx-auto w-full max-w-7xl px-5 pt-16 pb-16 sm:px-8 sm:pb-20">
       <div className="grid items-start gap-10 lg:grid-cols-[minmax(0,1fr)_24rem] lg:gap-14 xl:grid-cols-[minmax(0,1fr)_26rem]">
        {/* Copy stays left. On a phone the terminal stacks underneath. */}
        <div className="text-left lg:max-w-[36rem] xl:max-w-[39rem]">
        <p className="lp-eyebrow" data-reveal>
          <span className="relative flex h-2 w-2" aria-hidden>
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-jade-400 opacity-60" />
            <span className="relative inline-flex h-2 w-2 rounded-full bg-jade-400" />
          </span>
          Market engine · AI panel on rules
        </p>

        <h1
          data-reveal
          style={{ "--reveal-delay": "60ms" } as CSSProperties}
          className="mt-6 font-display text-[2.5rem] leading-[1.08] font-bold tracking-[-0.03em] text-white sm:text-[3.2rem] lg:text-[3.35rem] xl:text-[3.75rem]"
          aria-label="Take money from the market with the AI analyzer."
        >
          <Stagger text="Take money from the market" />{" "}
          <span className="hero-sheen">
            <Stagger text="with the AI analyzer." start={26} />
          </span>
        </h1>

        <p
          data-reveal
          style={{ "--reveal-delay": "130ms" } as CSSProperties}
          className="mt-6 max-w-[26rem] text-[17px] leading-[1.72] text-ink-200 xl:max-w-[27rem]"
        >
          Six models read the same closed candles the rules read. They can refuse a setup or
          support it — entry, stop and targets still come from one fixed rule set, drawn on the
          candles they came from, across four markets and six timeframes.
        </p>

        <div
          data-reveal
          style={{ "--reveal-delay": "190ms" } as CSSProperties}
          className="mt-8 flex flex-wrap items-center gap-3"
        >
          <Link
            href="/register"
            className="inline-flex items-center gap-2 rounded-xl bg-[var(--ink-solid)] px-6 py-3.5 text-[15px] font-bold text-[var(--ink-solid-on)] shadow-[0_12px_32px_-14px_rgba(240,185,11,0.55)] transition-transform hover:-translate-y-0.5"
          >
            <Zap size={15} strokeWidth={2.4} aria-hidden />
            Create free account
          </Link>
          <Link
            href="/features"
            className="inline-flex items-center gap-2 rounded-xl border border-white/[0.2] bg-white/[0.07] px-6 py-3.5 text-[15px] font-semibold text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.09)] backdrop-blur transition-all hover:-translate-y-0.5 hover:border-white/35 hover:bg-white/[0.11]"
          >
            <ChartCandlestick size={15} aria-hidden />
            See the workspace
          </Link>
        </div>

        <ul
          data-reveal
          style={{ "--reveal-delay": "250ms" } as CSSProperties}
          className="mt-8 flex flex-wrap items-center gap-x-5 gap-y-2.5 text-[13px] text-ink-400 sm:text-[14px]"
        >
          {["Free plan", "No card required", "No order execution"].map((item) => (
            <li key={item} className="inline-flex items-center gap-1.5">
              <ShieldCheck size={12} className="text-jade-500" aria-hidden />
              {item}
            </li>
          ))}
        </ul>
        </div>

        {/* The founders card stays a supporting element: narrower than before,
            and dropped slightly so the centred brain keeps the middle. */}
        <div className="lg:mt-6">
          <FoundersTerminal />
        </div>
       </div>
      </div>
    </section>
  );
}
