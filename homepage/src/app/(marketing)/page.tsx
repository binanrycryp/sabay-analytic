import type { Metadata } from "next";
import { FeatureGrid } from "@/components/marketing/feature-sections";
import { ScrollDepth } from "@/components/marketing/scroll-3d";
import { PipelineFilm } from "@/components/marketing/pipeline-film";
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
    title: "No order execution",
    body: "There is no broker connection and no order ticket. Analysis ends where your decision begins.",
  },
  {
    title: "No fabricated prices",
    body: "If a data provider fails, the platform returns an explicit error instead of inventing a fallback quote.",
  },
  {
    title: "No black-box scoring",
    body: "Confidence is rule agreement, and every level traces back to candles you can inspect.",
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
      <PairSpotlight />

      <section className="border-y border-white/[0.07]">
        <div className="mx-auto max-w-7xl px-5 sm:px-8">
          <div className="grid gap-8 py-14 sm:grid-cols-3 sm:gap-12">
            {LIMITS.map((limit, index) => (
              <div
                key={limit.title}
                data-slide="up"
                style={{ "--slide-i": index } as React.CSSProperties}
                className="border-t border-white/[0.09] pt-4"
              >
                <span aria-hidden className="block h-[2px] w-6 rounded-full bg-gold-400/60" />
                <h3 className="mt-3.5 text-[17px] font-semibold text-ink-50">{limit.title}</h3>
                <p className="mt-2 max-w-[38ch] text-[15px] leading-[1.7] text-ink-400">{limit.body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* the seasonal chapter break between the limits and the plans */}
      <OrnamentRule className="my-10" />

      <section
        id="pricing"
        className="relative scroll-mt-24 border-t border-white/[0.06] px-5 py-20 sm:px-8 sm:py-24"
      >
        <div
          aria-hidden
          className="pointer-events-none absolute inset-x-0 top-0 h-px bg-[linear-gradient(90deg,transparent,rgba(240,185,11,0.26),transparent)]"
        />

        <div className="relative mx-auto max-w-6xl">
          <SectionHead
            index="04"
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
