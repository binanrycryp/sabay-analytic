"use client";

import type { CSSProperties } from "react";
import Link from "next/link";

import {
  Activity,
  Bell,
  FlaskConical,
  Gauge,
  Radar,
  ShieldCheck,
  Waves,
  Workflow,
} from "lucide-react";

import { SectionHead } from "@/components/marketing/section-head";

const CHECKS = [
  {
    icon: Radar,
    title: "Direction first",
    body: "The higher timeframe decides which side is even allowed. A setup that argues with it is refused, never averaged.",
    tag: "structure",
  },
  {
    icon: Gauge,
    title: "Volatility sized",
    body: "ATR sets the stop distance, so a quiet market can't hand you a wide stop dressed up as a plan.",
    tag: "atr",
  },
  {
    icon: Waves,
    title: "Liquidity mapped",
    body: "Sweeps, gaps and equal highs are read from the same candles you see, on the same clock.",
    tag: "order flow",
  },
  {
    icon: Workflow,
    title: "One engine, every market",
    body: "Crypto, gold, FX and crude run identical rules, so a gold read is directly comparable to a bitcoin one.",
    tag: "consistency",
  },
  {
    icon: Activity,
    title: "Sentiment as context",
    body: "Fear & greed and volatility state only adjust conviction. They never invent a direction on their own.",
    tag: "context",
  },
  {
    icon: Bell,
    title: "Calendar aware",
    body: "A release inside the blackout window holds the desk back instead of publishing straight into the print.",
    tag: "news",
  },
  {
    icon: ShieldCheck,
    title: "Risk before entry",
    body: "The R:R floor, cooldown after a stop-out and the daily limit are applied before a card can leave.",
    tag: "risk",
  },
  {
    icon: FlaskConical,
    title: "Graded afterwards",
    body: "Every card is measured to target, stop or expiry and kept in the record — the losses included.",
    tag: "record",
  },
];

export function FeatureGrid() {
  return (
    <section className="relative scroll-mt-24 overflow-hidden border-t border-white/[0.06]" id="features">
      <div className="relative mx-auto max-w-7xl px-5 py-20 sm:px-8 sm:py-28">
        <SectionHead
          index="01"
          eyebrow="The read"
          title="Everything you need to read a setup —"
          accent="checked, not guessed."
          sub="Structure, volatility, liquidity, sentiment, the calendar and your own risk floor. Any single veto stops the card, and every verdict keeps its receipts."
          aside={
            <dl className="grid w-full grid-cols-2 gap-px overflow-hidden rounded-2xl border border-white/[0.09] bg-white/[0.08] sm:w-auto sm:min-w-[300px]">
              {[
                ["8", "checks per read"],
                ["18", "engines behind it"],
                ["0", "orders placed"],
                ["0", "made-up prices"],
              ].map(([value, label]) => (
                <div key={label} className="bg-[#151a22] px-5 py-4">
                  <dd className="font-display text-[28px] leading-none font-semibold tabular-nums text-ink-50">{value}</dd>
                  <dt className="mt-2 font-mono text-[12px] tracking-[0.12em] text-ink-500 uppercase">{label}</dt>
                </div>
              ))}
            </dl>
          }
        />

        <div className="d3-stage mt-14 grid gap-3 sm:grid-cols-2 sm:gap-4">
          {CHECKS.map((check, index) => (
            <article
              key={check.title}
              data-d3="tilt"
              data-slide={index % 2 === 0 ? "left" : "right"}
              style={{ "--reveal-delay": `${index * 40}ms`, "--slide-i": index % 4 } as CSSProperties}
              className="group relative flex gap-4 rounded-2xl border border-white/[0.08] bg-[linear-gradient(180deg,rgba(255,255,255,0.028),rgba(255,255,255,0.006))] p-5 transition-all duration-300 hover:-translate-y-1 hover:border-gold-400/35 hover:bg-white/[0.035] hover:shadow-[0_20px_44px_-26px_rgba(240,185,11,0.35)] sm:gap-5 sm:p-6"
            >
              <span
                aria-hidden
                className="grid h-10 w-10 shrink-0 place-items-center rounded-xl border border-gold-400/30 bg-gold-400/[0.12] text-gold-400 shadow-[inset_0_1px_0_rgba(255,255,255,0.1)] transition-all group-hover:border-gold-400/55 group-hover:bg-gold-400/[0.18] group-hover:text-gold-300"
              >
                <check.icon size={18} strokeWidth={1.6} />
              </span>

              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                  <span className="font-mono text-[12px] tabular-nums text-ink-600 transition-colors group-hover:text-gold-300">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <h3 className="text-[18px] leading-tight font-semibold tracking-[-0.01em] text-ink-50">{check.title}</h3>
                  <span className="ml-auto shrink-0 rounded border border-gold-400/25 bg-gold-400/[0.08] px-2 py-[2px] font-mono text-[12px] tracking-[0.1em] text-gold-400 uppercase">
                    {check.tag}
                  </span>
                </div>
                <p className="mt-2.5 max-w-[52ch] text-[15px] leading-[1.7] text-ink-400">{check.body}</p>
              </div>
            </article>
          ))}
        </div>

        <div className="mt-10 flex flex-wrap items-center justify-between gap-4 border-t border-white/[0.08] pt-5">
          <p className="font-mono text-[12px] tracking-[0.1em] text-ink-500 uppercase">
            A check that fails is written down · the card is refused, not softened
          </p>
          <Link
            href="/register"
            className="group inline-flex items-center gap-2 text-[14px] font-semibold text-gold-200 transition-colors hover:text-gold-100"
          >
            Read one for yourself
            <span aria-hidden className="transition-transform group-hover:translate-x-1">→</span>
          </Link>
        </div>
      </div>
    </section>
  );
}

