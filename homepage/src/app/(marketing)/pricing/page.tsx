import type { Metadata } from "next";
import Link from "next/link";
import { PricingCards } from "@/components/marketing/pricing-cards";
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

export default function PricingPage() {
  return (
    <div className="mx-auto max-w-7xl px-5 py-16 sm:px-8">
      <p className="inline-flex items-center gap-2 font-mono text-[12px] tracking-[0.2em] text-white/45 uppercase">
        <Holly className="h-3.5 w-3.5" />
        Plans
      </p>
      <h1 className="mt-3 font-display text-3xl font-bold text-white sm:text-4xl">
        Same engine on every plan.
      </h1>
      <p className="mt-4 max-w-2xl text-[16px] leading-relaxed text-white/65">
        You are paying for volume and history, not for a better answer. A plan never removes a risk
        check, and a paid plan does not make a signal more likely to win.
      </p>

      <OrnamentRule className="mt-10" />

      <div className="mt-8">
        <PricingCards />
      </div>

      <section className="mt-16 border-t border-white/10 pt-10">
        <h2 className="font-display text-xl font-semibold text-white">Questions</h2>
        <dl className="mt-6 grid gap-6 sm:grid-cols-2">
          {ANSWERS.map((item) => (
            <div key={item.q}>
              <dt className="text-[15px] font-semibold text-white/90">{item.q}</dt>
              <dd className="mt-1.5 text-[15px] leading-relaxed text-white/60">{item.a}</dd>
            </div>
          ))}
        </dl>
      </section>

      <p className="mt-12 text-[14px] text-white/45">
        Prices are in US dollars. Nothing here is financial advice —{" "}
        <Link href="/legal/risk" className="underline decoration-white/25 hover:text-white/70">
          read the risk disclosure
        </Link>
        .
      </p>
    </div>
  );
}
