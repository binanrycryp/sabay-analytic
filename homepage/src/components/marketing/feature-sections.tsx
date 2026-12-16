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

/** The four numbers that summarise the read, each with its own accent. */
const FACTS = [
  { value: "8", label: "checks per read", tone: "var(--accent)" },
  { value: "18", label: "engines behind it", tone: "var(--info)" },
  { value: "0", label: "orders placed", tone: "var(--bull)" },
  { value: "0", label: "made-up prices", tone: "var(--bear)" },
];

/**
 * 01 — the read.
 *
 * Eight checks that every card has to survive. Presented as one ruled sheet
 * (hairline cells, watermark numerals) rather than eight floating boxes: the
 * point is that they are one list applied in order, and a sheet says that.
 *
 * Every colour is a theme token, so the light theme needs no bridge rules.
 */
export function FeatureGrid() {
  return (
    <section
      className="relative scroll-mt-24 overflow-hidden border-t border-[var(--line-1)]"
      id="features"
    >
      {/* a wash of accent behind the header, so the section has a light source */}
      <span
        aria-hidden
        className="pointer-events-none absolute -top-32 left-1/2 h-72 w-[70rem] -translate-x-1/2 bg-[radial-gradient(closest-side,rgba(var(--accent-rgb,240,185,11),0.10),transparent)]"
      />

      <div className="relative mx-auto max-w-7xl px-5 py-20 sm:px-8 sm:py-28">
        <SectionHead
          index="01"
          eyebrow="The read"
          title="Everything you need to read a setup —"
          accent="checked, not guessed."
          sub="Structure, volatility, liquidity, sentiment, the calendar and your own risk floor. Any single veto stops the card, and every verdict keeps its receipts."
          aside={
            <dl className="grid w-full grid-cols-2 gap-px overflow-hidden rounded-2xl border border-[var(--line-1)] bg-[var(--line-1)] sm:w-auto sm:min-w-[320px]">
              {FACTS.map((fact) => (
                <div
                  key={fact.label}
                  className="relative bg-[var(--surface-1)] px-5 py-4 transition-colors hover:bg-[rgba(var(--overlay-rgb),0.04)]"
                >
                  <span
                    aria-hidden
                    className="absolute top-4 right-4 h-1.5 w-1.5 rounded-full"
                    style={{ background: fact.tone, boxShadow: `0 0 10px 1px ${fact.tone}` }}
                  />
                  <dd className="font-display text-[30px] leading-none font-semibold tabular-nums text-[var(--text-1)]">
                    {fact.value}
                  </dd>
                  <dt className="mt-2.5 font-mono text-[11px] tracking-[0.1em] text-[var(--text-5)] uppercase">
                    {fact.label}
                  </dt>
                </div>
              ))}
            </dl>
          }
        />

        {/* one ruled sheet: hairline cells, watermark numerals */}
        <div className="d3-stage mt-14 grid gap-px overflow-hidden rounded-[1.4rem] border border-[var(--line-1)] bg-[var(--line-1)] sm:grid-cols-2">
          {CHECKS.map((check, index) => (
            <article
              key={check.title}
              data-d3="tilt"
              data-slide={index % 2 === 0 ? "left" : "right"}
              style={{ "--reveal-delay": `${index * 40}ms`, "--slide-i": index % 4 } as CSSProperties}
              className="group relative overflow-hidden bg-[var(--surface-1)] p-5 transition-colors duration-300 hover:bg-[rgba(var(--overlay-rgb),0.045)] sm:p-6"
            >
              {/* the accent hairline that draws across the top on hover */}
              <span
                aria-hidden
                className="absolute inset-x-0 top-0 h-px w-0 bg-[linear-gradient(90deg,var(--accent),transparent)] transition-[width] duration-500 ease-out group-hover:w-full"
              />
              {/* the index as a watermark, so the card has depth without another chip */}
              <span
                aria-hidden
                className="pointer-events-none absolute -bottom-3 right-2 font-display text-[58px] leading-none font-bold text-[var(--text-1)] opacity-[0.04] transition-opacity duration-300 group-hover:opacity-[0.07]"
              >
                {String(index + 1).padStart(2, "0")}
              </span>

              <div className="relative flex items-start gap-4">
                <span
                  aria-hidden
                  className="grid h-11 w-11 shrink-0 place-items-center rounded-xl border border-[var(--accent)]/25 bg-[var(--accent-soft)] text-[var(--accent)] shadow-[inset_0_1px_0_rgba(var(--overlay-rgb),0.12)] transition-all duration-300 group-hover:border-[var(--accent)]/55 group-hover:shadow-[0_10px_26px_-14px_rgba(var(--accent-rgb,240,185,11),0.9)]"
                >
                  <check.icon size={19} strokeWidth={1.6} />
                </span>

                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                    <span className="font-mono text-[11px] tabular-nums text-[var(--text-6)] transition-colors group-hover:text-[var(--accent)]">
                      {String(index + 1).padStart(2, "0")}
                    </span>
                    <h3 className="text-[18px] leading-tight font-semibold tracking-[-0.01em] text-[var(--text-1)]">
                      {check.title}
                    </h3>
                    <span className="ml-auto shrink-0 rounded-md border border-[var(--accent)]/25 bg-[var(--accent-soft)] px-2 py-[2px] font-mono text-[10.5px] tracking-[0.1em] text-[var(--accent)] uppercase">
                      {check.tag}
                    </span>
                  </div>
                  <p className="mt-2.5 max-w-[52ch] text-[15px] leading-[1.7] text-[var(--text-4)]">{check.body}</p>
                </div>
              </div>
            </article>
          ))}
        </div>

        <div className="mt-10 flex flex-wrap items-center justify-between gap-4 border-t border-[var(--line-1)] pt-5">
          <p className="inline-flex items-center gap-2 font-mono text-[12px] tracking-[0.08em] text-[var(--text-5)] uppercase">
            <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-[var(--bear)]" />
            a check that fails is written down · the card is refused, not softened
          </p>
          <Link
            href="/register"
            className="group inline-flex items-center gap-2 text-[14px] font-semibold text-[var(--accent)] transition-colors hover:text-[var(--accent-strong)]"
          >
            Read one for yourself
            <span aria-hidden className="transition-transform group-hover:translate-x-1">→</span>
          </Link>
        </div>
      </div>
    </section>
  );
}
