import type { Metadata } from "next";
import Link from "next/link";
import { Check } from "lucide-react";
import { PricingCards } from "@/components/marketing/pricing-cards";
import { PageHero, HeroFact } from "@/components/marketing/page-hero";
import { Holly } from "@/components/festive/holly";
import { OrnamentRule } from "@/components/festive/ornaments";

export const metadata: Metadata = {
  title: "Pricing",
  description:
    "Free, Plus, Pro and Premium. Every plan uses the same analysis engine; the plans differ in how many signals and analyzer reads you get, not in whether the analysis is honest.",
};

const ANSWERS = [
  {
    q: "What does a plan actually change?",
    a: "Terminal signals per day (3, 10, 25 or unlimited), whether the analysis desks and backtest are open, and how many chart-analyzer reads you get. The engines, the risk checks and the data sources are identical on every plan.",
  },
  {
    q: "Is there a card required for Free?",
    a: "No. Free exists so you can check the analysis against the market before paying anything.",
  },
  {
    q: "Do you execute trades?",
    a: "No. There is no broker connection and no order ticket. The platform produces analysis and signals; your broker does the rest.",
  },
  {
    q: "Can I cancel?",
    a: "Yes, from Subscription in the desk. The plan stays active until the period you already paid for ends.",
  },
];

const SAME = [
  "Same engines and data sources",
  "Same risk gate on every plan",
  "Cancel from the desk anytime",
];

export default function PricingPage() {
  return (
    <>
      <PageHero
        index="02"
        eyebrow="Plans"
        title={
          <>
            Same engine on
            <br />
            <span className="text-gold-300">every plan.</span>
          </>
        }
        lead="You are paying for volume and history, not for a better answer. A plan never removes a risk check, and a paid plan does not make a signal more likely to win."
        foot={
          <>
            {SAME.map((item) => (
              <HeroFact key={item}>{item}</HeroFact>
            ))}
          </>
        }
      />

      <section className="mx-auto max-w-7xl px-5 pt-10 pb-4 sm:px-8">
        <div className="flex items-center justify-center gap-2.5">
          <span className="flex items-center gap-2 font-mono text-[10.5px] tracking-[0.2em] text-ink-500 uppercase">
            <Holly className="h-4 w-4" />
            Seasonal pricing
          </span>
        </div>
        <OrnamentRule className="mt-5" />
        <div className="mt-8">
          <PricingCards />
        </div>
      </section>

      <section className="mx-auto max-w-5xl px-5 py-16 sm:px-8 sm:py-20">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="inline-flex items-center gap-2.5 font-mono text-[11.5px] tracking-[0.2em] text-ink-500 uppercase">
              <span className="text-gold-300">FAQ</span>
              <span aria-hidden className="h-px w-6 bg-white/20" />
              Before you pay
            </p>
            <h2 className="mt-4 font-display text-[1.9rem] leading-[1.1] font-bold tracking-[-0.03em] text-white sm:text-[2.2rem]">
              Questions people actually ask.
            </h2>
          </div>
          <Link
            href="/legal/risk"
            className="text-[13.5px] text-ink-400 underline decoration-white/20 underline-offset-4 transition-colors hover:text-gold-300"
          >
            Read the risk disclosure
          </Link>
        </div>

        <dl className="mt-9 grid gap-4 sm:grid-cols-2">
          {ANSWERS.map((item, index) => (
            <div
              key={item.q}
              className="group relative overflow-hidden rounded-2xl border border-white/[0.09] bg-white/[0.018] p-5 transition-colors duration-300 hover:border-white/[0.16] sm:p-6"
            >
              <span
                aria-hidden
                className="pointer-events-none absolute inset-x-6 top-0 h-px bg-[linear-gradient(90deg,transparent,rgba(240,185,11,0.4),transparent)] opacity-0 transition-opacity duration-300 group-hover:opacity-100"
              />
              <span className="font-mono text-[10.5px] tracking-[0.16em] text-gold-300 tabular-nums">
                0{index + 1}
              </span>
              <dt className="mt-2.5 flex items-start gap-2.5 font-display text-[16.5px] leading-snug font-semibold tracking-[-0.01em] text-ink-50">
                <Check size={16} aria-hidden className="mt-0.5 shrink-0 text-jade-400" />
                {item.q}
              </dt>
              <dd className="mt-2 pl-[26px] text-[14.5px] leading-[1.7] text-ink-400">{item.a}</dd>
            </div>
          ))}
        </dl>

        <p className="mt-10 text-center text-[13.5px] text-ink-500">
          Prices are in US dollars. Nothing here is financial advice —{" "}
          <Link
            href="/legal/risk"
            className="text-ink-200 underline decoration-white/25 underline-offset-4 transition-colors hover:text-gold-300"
          >
            read the risk disclosure
          </Link>
          .
        </p>
      </section>
    </>
  );
}
