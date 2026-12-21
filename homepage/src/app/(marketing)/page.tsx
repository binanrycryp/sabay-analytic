import type { Metadata } from "next";
import { DatabaseZap, ScanSearch, ShieldOff } from "lucide-react";
import { FeatureGrid } from "@/components/marketing/feature-sections";
import { ScrollDepth } from "@/components/marketing/scroll-3d";
import { PipelineFilm } from "@/components/marketing/pipeline-film";
import { ReadAnatomy } from "@/components/marketing/read-anatomy";
import { CapabilityStrip } from "@/components/marketing/capability-strip";
import { Hero } from "@/components/marketing/hero";
import { PairSpotlight } from "@/components/marketing/pair-spotlight";
import { PricingCards } from "@/components/marketing/pricing-cards";
import { CtaBand } from "@/components/marketing/cta-band";
import { QuoteTicker } from "@/components/marketing/quote-ticker";
import { LandingChrome } from "@/components/marketing/landing-chrome";
import { SectionHead } from "@/components/marketing/section-head";
import { OrnamentRule } from "@/components/festive/ornaments";

export const metadata: Metadata = {
  title: "Market analysis you can check",
  description:
    "Forex, bitcoin, gold and energy in one workspace. Licensed market data, fixed analysis rules and lifecycle-tracked signals, with no order execution.",
};

const LIMITS = [
  {
    icon: ShieldOff,
    title: "No order execution",
    body: "There is no broker connection and no order ticket. Analysis ends where your decision begins.",
    rule: "No broker module exists in the codebase — not disabled, absent.",
  },
  {
    icon: DatabaseZap,
    title: "No fabricated prices",
    body: "If a data provider fails, the platform returns an explicit error instead of inventing a fallback quote.",
    rule: "A failed feed surfaces as an error, never as a plausible number.",
  },
  {
    icon: ScanSearch,
    title: "No black-box scoring",
    body: "Confidence is rule agreement, and every level traces back to candles you can inspect.",
    rule: "Each rule that fired is listed, named and open to inspection.",
  },
];

/**
 * Landing page.
 *
 * The order is deliberate: a price tape proves the data is real, the headline
 * says what the thing is, the numbers say what it covers, then the mechanism
 * gets shown before anything is sold. Claims come last, after the reader has
 * seen how it works.
 */
const SECTIONS = [
  { id: "hero", label: "Start" },
  { id: "features", label: "Features" },
  { id: "how", label: "How it works" },
  { id: "anatomy", label: "Anatomy" },
  { id: "markets", label: "Markets" },
  { id: "pricing", label: "Pricing" },
  { id: "cta", label: "Get started" },
];

export default function HomePage() {
  return (
    <>
      <ScrollDepth />
      <LandingChrome sections={SECTIONS} />
      <QuoteTicker />
      <Hero />
      <CapabilityStrip />
      <FeatureGrid />
      {/* four chapters, played once on screen: models → chart → engine → signal */}
      <PipelineFilm />
      {/* one finished read, exploded: plan, zones, desks and the rule count */}
      <ReadAnatomy />
      <PairSpotlight />

      <section
        id="limits"
        className="relative scroll-mt-24 overflow-hidden border-y border-[var(--line-1)]"
      >
        <span
          aria-hidden
          className="pointer-events-none absolute -top-20 left-1/4 h-64 w-[46rem] bg-[radial-gradient(closest-side,rgba(240,185,11,0.06),transparent)]"
        />
        <div className="relative mx-auto max-w-7xl px-5 py-14 sm:px-8 sm:py-24">
          <SectionHead
            index="05"
            eyebrow="The limits"
            title="Three things this desk"
            accent="will never do."
            sub="If a limit cannot be checked from the screen, it does not count. Each of these is a rule in the engine, not a line in a brochure."
          />

          <div className="mt-10 grid gap-4 sm:grid-cols-3">
            {LIMITS.map((limit, index) => {
              const Icon = limit.icon;
              return (
                <article
                  key={limit.title}
                  data-slide="up"
                  style={{ "--slide-i": index } as React.CSSProperties}
                  className="group relative flex flex-col overflow-hidden rounded-2xl border border-[rgba(var(--overlay-rgb),0.14)] bg-[linear-gradient(180deg,rgba(var(--overlay-rgb),0.045),rgba(var(--overlay-rgb),0.008))] p-5 transition-all duration-300 hover:-translate-y-1 hover:border-[var(--accent)]/45 sm:p-6"
                >
                  <span
                    aria-hidden
                    className="pointer-events-none absolute -top-14 -right-10 h-36 w-36 rounded-full bg-[radial-gradient(circle,rgba(240,185,11,0.16),transparent_68%)] opacity-0 blur-2xl transition-opacity duration-500 group-hover:opacity-100"
                  />
                  <span
                    aria-hidden
                    className="pointer-events-none absolute top-0 right-4 h-2 w-2 -translate-y-1/2 rotate-45 border border-[var(--line-2)] bg-[var(--surface-0)]"
                  />

                  <div className="relative flex items-center justify-between">
                    <span className="grid h-10 w-10 place-items-center rounded-xl border border-[var(--line-1)] bg-[rgba(var(--overlay-rgb),0.035)] text-[var(--accent)] transition-colors group-hover:border-[var(--accent)]/40">
                      <Icon size={17} strokeWidth={1.9} aria-hidden />
                    </span>
                    <span className="font-mono text-[12px] tracking-[0.16em] text-[var(--text-6)] tabular-nums">
                      {String(index + 1).padStart(2, "0")}
                    </span>
                  </div>

                  <h3 className="relative mt-4 text-[17px] font-semibold tracking-[-0.015em] text-[var(--text-1)]">
                    {limit.title}
                  </h3>
                  <p className="relative mt-2 max-w-[38ch] text-[14.5px] leading-[1.7] text-[var(--text-3)]">
                    {limit.body}
                  </p>

                  <div className="relative mt-auto border-t border-[var(--line-1)] pt-3.5">
                    <span className="block font-mono text-[10px] tracking-[0.14em] text-[var(--accent)] uppercase">
                      enforced
                    </span>
                    <p className="mt-1.5 text-[12px] leading-relaxed text-[var(--text-3)]">{limit.rule}</p>
                  </div>
                </article>
              );
            })}
          </div>
        </div>
      </section>

      {/* the seasonal chapter break between the limits and the plans */}
      <OrnamentRule className="my-10" />

      <section
        id="pricing"
        className="relative scroll-mt-24 border-t border-white/[0.06] px-5 py-14 sm:px-8 sm:py-24"
      >
        <div
          aria-hidden
          className="pointer-events-none absolute inset-x-0 top-0 h-px bg-[linear-gradient(90deg,transparent,rgba(240,185,11,0.26),transparent)]"
        />

        <div className="relative mx-auto max-w-6xl">
          <SectionHead
            index="06"
            eyebrow="Plans"
            title="Start free."
            accent="Upgrade when the routine sticks."
            sub="Every plan runs the same engine and the same risk floor. You pay for volume, history and which desks open — never for a better answer."
            align="center"
          />

          <div className="mt-14">
            <PricingCards compact />
          </div>

          <p className="mt-8 text-center">
            <a
              href="/pricing"
              className="group inline-flex items-center gap-1.5 font-mono text-[12px] tracking-[0.12em] text-gold-300/90 uppercase transition-colors hover:text-gold-200"
            >
              Compare every plan in detail
              <span aria-hidden className="transition-transform group-hover:translate-x-0.5">→</span>
            </a>
          </p>
        </div>
      </section>

      <CtaBand />
    </>
  );
}
