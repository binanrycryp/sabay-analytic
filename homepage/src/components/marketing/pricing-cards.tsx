"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowUpRight, Check, Lock } from "lucide-react";
import { cn } from "@/lib/utils";
import { CountUp } from "@/components/marketing/count-up";
import { TiltCard } from "@/components/marketing/tilt3d";
import { GiftIcon } from "@/components/festive/gift";
import { Holly } from "@/components/festive/holly";
import snow from "./pricing-cards.module.css";

/**
 * The public price list.
 *
 * These four plans are the same catalogue the desk sells: Free, Plus $15,
 * Pro $25, Premium $50 (see backend PLAN_LIMITS). Nothing here is a mock-up —
 * the numbers below are the entitlements the API enforces, so the marketing page
 * cannot promise a limit the product does not honour.
 */

type Plan = {
  id: "free" | "plus" | "pro" | "premium";
  name: string;
  tagline: string;
  price: number;
  signals: string;
  analyzer: string;
  desks: string;
  features: string[];
  badge?: string;
};

const PLANS: Plan[] = [
  {
    id: "free",
    name: "Free",
    tagline: "Check the desk against the market before paying.",
    price: 0,
    signals: "3 a day",
    analyzer: "Locked",
    desks: "Locked",
    features: ["Live terminal and LLM scan", "Real candles, 25 instruments", "No card required"],
  },
  {
    id: "plus",
    name: "Plus",
    tagline: "More room on the terminal for a daily routine.",
    price: 15,
    signals: "10 a day",
    analyzer: "Locked",
    desks: "Locked",
    features: ["Everything in Free", "10 terminal signals a day", "Signal history, 12 months"],
  },
  {
    id: "pro",
    name: "Pro",
    tagline: "The analysis desks open up.",
    price: 25,
    signals: "25 a day",
    analyzer: "3 a day",
    desks: "Included",
    badge: "Most popular",
    features: ["Chart analyzer, 3 reads a day", "Signals and news dashboards", "Backtest lab"],
  },
  {
    id: "premium",
    name: "Premium",
    tagline: "No ceiling on signals or analysis.",
    price: 50,
    signals: "Unlimited",
    analyzer: "Unlimited",
    desks: "Included",
    badge: "Unlimited",
    features: ["Everything in Pro", "Unlimited signals and analyzer", "Priority on new desks"],
  },
];

const ROWS = [
  { key: "signals", label: "Terminal signals", get: (p: Plan) => p.signals },
  { key: "analyzer", label: "Chart analyzer", get: (p: Plan) => p.analyzer },
  { key: "desks", label: "Signals, news, backtest", get: (p: Plan) => p.desks },
] as const;

/** A drift of snow sitting on the roof of a plan card. Decorative only. */
function SnowCap({ className }: { className?: string }) {
  return (
    <span aria-hidden data-winter-item className={cn(snow.snowcap, "pointer-events-none absolute z-0", className)}>
      <svg viewBox="0 0 240 12" preserveAspectRatio="none" focusable="false">
        <path
          d="M0 1 H240 V1.6 C232 6.4 222 5.4 212 4 C200 2.4 192 8.8 177 8.6 C162 8.4 156 3.4 141 3.6 C126 3.8 119 9.2 104 8.9 C89 8.6 83 3.8 68 4 C53 4.2 46 9.4 31 9 C19 8.6 9 5.6 0 4 Z"
          fill="currentColor"
        />
      </svg>
    </span>
  );
}

export function PricingCards({ compact = false }: { compact?: boolean }) {
  const [yearly, setYearly] = useState(false);

  return (
    <div>
      <div className="flex flex-col items-center gap-2">
        <div className="inline-flex rounded-full border border-white/[0.10] p-0.5">
          {[
            { label: "Monthly", value: false },
            { label: "Yearly", value: true },
          ].map((option) => (
            <button
              key={option.label}
              type="button"
              onClick={() => setYearly(option.value)}
              aria-pressed={yearly === option.value}
              className={cn(
                "rounded-full px-3.5 py-1.5 text-[13px] transition-colors",
                yearly === option.value ? "bg-ink-50 text-ink-950" : "text-ink-400 hover:text-ink-100",
              )}
            >
              {option.label}
            </button>
          ))}
        </div>
        <p className="inline-flex items-center gap-1.5 font-mono text-[12px] tracking-[0.1em] text-ink-500 uppercase">
          {yearly ? <GiftIcon className="h-4 w-4" /> : null}
          {yearly ? "Yearly: two months free on Pro and Premium" : "Monthly · cancel whenever"}
        </p>
      </div>

      <div className={cn("mt-9 grid items-stretch gap-3 sm:grid-cols-2 xl:grid-cols-4", compact && "xl:gap-3")}>
        {PLANS.map((plan, planIndex) => {
          const billable = plan.price > 0 && (yearly ? plan.id !== "plus" : true);
          const shown = yearly && billable ? Math.round(plan.price * 10) : plan.price;
          const period = plan.price === 0 ? "forever" : yearly && billable ? "year" : "month";
          const emphasis = plan.id === "pro";

          return (
            <TiltCard
              key={plan.id}
              intensity={5}
              /* plans answer the reader one after another as the row arrives */
              slide="up"
              delay={planIndex}
              className={cn(
                "flex flex-col rounded-2xl border bg-[linear-gradient(180deg,rgba(255,255,255,0.04),rgba(255,255,255,0.008))] p-6 transition-colors",
                emphasis
                  ? "border-gold-400/40 shadow-[0_30px_90px_-50px_rgba(240,185,11,0.65)] hover:border-gold-300/60"
                  : "border-white/[0.09] hover:border-white/25",
              )}
            >
              <SnowCap
                className={
                  plan.id === "pro"
                    ? "-top-[4px] right-[170px] left-3 h-[13px]"
                    : plan.id === "premium"
                      ? "-top-[3px] right-[122px] left-4 h-[11px]"
                      : "-top-[3px] right-4 left-4 h-[10px]"
                }
              />

              {plan.badge ? (
                <span
                  className={cn(
                    "absolute -top-2.5 right-4 z-10 inline-flex items-center gap-1.5 rounded-full px-2 py-[3px] font-mono text-[12px] tracking-[0.14em] uppercase",
                    emphasis
                      ? "bg-gold-300 text-ink-950 shadow-[0_0_24px_-6px_rgba(240,185,11,0.8)]"
                      : "border border-white/25 bg-white/[0.07] text-ink-100",
                  )}
                >
                  {emphasis ? <Holly className="h-3.5 w-3.5" /> : null}
                  {plan.badge}
                </span>
              ) : null}

              {/* A plan is a top-level section of this page, so it is an h2: an
                  h1 → h3 jump skipped a level and made the outline read wrong to
                  a screen reader. */}
              <h2 className="flex items-center gap-1.5 font-display text-[18px] font-semibold tracking-[-0.01em] text-ink-50">
                {plan.name}
                {plan.id === "free" ? <GiftIcon className="h-[18px] w-[18px]" /> : null}
                {plan.id === "premium" ? <Holly className="h-4 w-4" /> : null}
              </h2>
              <p className="mt-1.5 min-h-[36px] text-[14px] leading-relaxed text-ink-500">{plan.tagline}</p>

              <div className="mt-4 flex items-end gap-1.5">
                <span className="font-display text-[2.9rem] leading-none font-semibold tracking-[-0.04em] tabular-nums text-ink-50">
                  <CountUp value={shown} prefix="$" />
                </span>
                <span className="pb-1.5 font-mono text-[12px] tracking-[0.06em] text-ink-500 uppercase">/ {period}</span>
              </div>
              <p className="mt-1.5 h-4 text-[12px] text-ink-500">
                {plan.price === 0
                  ? "Free forever"
                  : yearly && billable
                    ? `$${plan.price}/mo, billed once`
                    : plan.id === "plus"
                      ? "Monthly only"
                      : "Cancel anytime"}
              </p>

              <ul className="mt-4 flex-1 space-y-1.5 border-t border-white/[0.07] pt-4">
                {plan.features.map((line) => (
                  <li key={line} className="flex gap-2 text-[14px] leading-snug text-ink-300">
                    <Check size={12} strokeWidth={2} className="mt-[2px] shrink-0 text-jade-400" aria-hidden />
                    {line}
                  </li>
                ))}
              </ul>

              <Link
                href={plan.price === 0 ? "/register" : `/register?plan=${plan.id}`}
                className={cn(
                  "mt-6 inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-2.5 text-[14px] font-semibold transition-colors",
                  emphasis
                    ? "bg-gold-300 text-ink-950 hover:bg-gold-200"
                    : "border border-white/[0.14] text-ink-100 hover:border-white/30 hover:bg-white/[0.04]",
                )}
              >
                {plan.price === 0 ? "Start free" : `Choose ${plan.name}`}
                <ArrowUpRight size={13} aria-hidden />
              </Link>
            </TiltCard>
          );
        })}
      </div>

      {/* the comparison the cards cannot show side by side */}
      <div className="mt-8 overflow-x-auto rounded-xl border border-white/[0.08]">
        <table className="w-full min-w-[560px] border-collapse text-left">
          <thead>
            <tr className="border-b border-white/[0.08]">
              <th className="px-3 py-2 font-mono text-[12px] tracking-[0.16em] text-ink-600 uppercase">What changes</th>
              {PLANS.map((plan) => (
                <th key={plan.id} className="px-3 py-2 text-center font-mono text-[12px] tracking-[0.16em] text-ink-500 uppercase">
                  {plan.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {ROWS.map((row) => (
              <tr key={row.key} className="border-b border-white/[0.05] last:border-0">
                <td className="px-3 py-2.5 text-[14px] text-ink-300">{row.label}</td>
                {PLANS.map((plan, planIndex) => {
                  const value = row.get(plan);
                  const locked = /locked/i.test(value);
                  return (
                    <td key={plan.id} className="px-3 py-2 text-center">
                      <span
                        className={cn(
                          "inline-flex items-center gap-1 font-mono text-[12px] whitespace-nowrap",
                          locked ? "text-ink-600" : "text-ink-100",
                        )}
                      >
                        {locked ? <Lock size={9} aria-hidden /> : null}
                        {value}
                      </span>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <p className="mt-3 text-center font-mono text-[12px] tracking-[0.08em] text-ink-600 uppercase">
        Prices in USD · no auto-renewal · the same engine on every plan
      </p>
    </div>
  );
}
