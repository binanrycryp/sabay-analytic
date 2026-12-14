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
import { TiltCard } from "@/components/marketing/tilt3d";
import { AgentFlow } from "@/components/marketing/agent-flow";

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

const STEPS = [
  {
    n: "01",
    title: "Analyze",
    lead: "The desk reads first.",
    body: "Rules evaluate the symbol on the same clock, against the licensed chart — structure, momentum, volatility and liquidity in one pass.",
    detail: "18 engines · 8 checks",
  },
  {
    n: "02",
    title: "Read",
    lead: "You get a level, not a lecture.",
    body: "Direction, entry, stop and two targets with the R:R already worked out. The evidence behind them sits one click away.",
    detail: "entry · stop · tp1 · tp2",
  },
  {
    n: "03",
    title: "Track",
    lead: "Then it is graded.",
    body: "Confirmation, completion, expiry and invalidation are recorded as they happen, so the record stays honest after the fact.",
    detail: "kept, never rewritten",
  },
];

/** Stage one: a scan passing over a column of bars. */
function ScanDiagram() {
  const bars = [26, 46, 34, 62, 40, 72, 50, 66, 38];
  return (
    <div className="relative h-[92px] overflow-hidden rounded-xl border border-white/[0.07] bg-[#0b0e13] px-4 pt-4">
      <div className="flex h-full items-end gap-[6px] pb-3">
        {bars.map((height, index) => (
          <span
            key={index}
            className="loop-bar flex-1 rounded-sm bg-[linear-gradient(180deg,rgba(240,185,11,0.85),rgba(240,185,11,0.25))]"
            style={{ height: `${height}%`, animationDelay: `${index * 120}ms` }}
          />
        ))}
      </div>
      <span
        aria-hidden
        className="loop-sweep absolute inset-x-3 top-3 h-px bg-gold-300/80 shadow-[0_0_12px_2px_rgba(240,185,11,0.5)]"
      />
    </div>
  );
}

/** Stage two: a plan drawn as levels, not as numbers. */
function LevelDiagram() {
  const lines = [
    { top: "22%", width: "58%", color: "rgba(240,185,11,0.9)" },
    { top: "52%", width: "82%", color: "rgba(143,180,217,0.85)" },
    { top: "78%", width: "70%", color: "rgba(147,184,164,0.85)" },
  ];
  return (
    <div className="relative h-[92px] overflow-hidden rounded-xl border border-white/[0.07] bg-[#0b0e13] px-4 py-4">
      {lines.map((line, index) => (
        <span
          key={line.top}
          className="loop-line absolute left-4 h-px"
          style={{
            top: line.top,
            width: line.width,
            background: line.color,
            animationDelay: `${index * 160}ms`,
          }}
        />
      ))}
      <span aria-hidden className="absolute top-3 bottom-3 right-[26%] w-px bg-white/10" />
      <span
        aria-hidden
        className="absolute top-3 bottom-3 right-[26%] w-px bg-gold-300/70 shadow-[0_0_10px_1px_rgba(240,185,11,0.6)]"
      />
    </div>
  );
}

/** Stage three: the record being ticked off, one bar at a time. */
function TrackDiagram() {
  return (
    <div className="flex h-[92px] items-end gap-[6px] rounded-xl border border-white/[0.07] bg-[#0b0e13] px-4 pt-4 pb-3">
      {[46, 32, 64, 28, 58, 40, 70].map((height, index) => (
        <span
          key={index}
          className="loop-tick flex-1 rounded-sm bg-[linear-gradient(180deg,rgba(14,122,86,0.85),rgba(14,122,86,0.2))]"
          style={{ height: `${height}%`, animationDelay: `${index * 130}ms` }}
        />
      ))}
    </div>
  );
}

const DIAGRAMS = [ScanDiagram, LevelDiagram, TrackDiagram];

export function HowItWorks() {
  return (
    <section id="how" className="relative scroll-mt-24 overflow-hidden border-t border-white/[0.06]">
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-0 h-px bg-[linear-gradient(90deg,transparent,rgba(240,185,11,0.35),transparent)]"
      />

      <div className="mx-auto max-w-7xl px-5 py-20 sm:px-8 sm:py-28">
        <SectionHead
          index="02"
          eyebrow="The loop"
          title="A loop you can"
          accent="audit, line by line."
          sub="Three stages. Each one writes a record you can reopen later and compare against what the market actually did."
          aside={
            <p className="max-w-[21rem] border-l border-white/[0.12] pl-5 font-mono text-[12px] leading-[1.7] tracking-[0.05em] text-ink-500 uppercase">
              the same three stages run on every instrument, every timeframe, every plan
            </p>
          }
        />

        <div data-d3="track" className="d3-stage relative mt-14">
          {/* the rail the three stages hang from, filled as the section scrolls */}
          <div aria-hidden className="absolute inset-x-0 top-0 hidden h-px bg-white/[0.09] lg:block">
            <span className="loop-rail-x block h-px bg-[linear-gradient(90deg,rgba(240,185,11,0.85),rgba(240,185,11,0.2))]" />
          </div>

          <ol className="grid gap-4 lg:grid-cols-3 lg:gap-5 lg:pt-10">
            {STEPS.map((step, index) => {
              const Diagram = DIAGRAMS[index];
              return (
                <li key={step.n} className="relative">
                  <span
                    aria-hidden
                    className="absolute -top-[46px] left-6 hidden h-[46px] w-px bg-white/[0.12] lg:block"
                  />
                  <span
                    aria-hidden
                    className="absolute -top-[51px] left-[21px] hidden h-2.5 w-2.5 rounded-full border border-gold-300/70 bg-[#151a22] lg:block"
                  />

                  <TiltCard
                    intensity={6}
                    className="h-full overflow-hidden rounded-2xl border border-white/[0.09] bg-[linear-gradient(180deg,rgba(255,255,255,0.032),rgba(255,255,255,0.004))] p-6 transition-all duration-300 hover:-translate-y-1 hover:border-gold-400/35 hover:shadow-[0_20px_44px_-26px_rgba(240,185,11,0.3)] sm:p-7"
                  >
                    <div data-d3-layer="near" className="relative">
                      <div className="flex items-center justify-between gap-3">
                        <span className="grid h-8 w-8 place-items-center rounded-full border border-gold-400/35 bg-gold-400/[0.12] font-mono text-[12px] tabular-nums text-gold-300">
                          {step.n}
                        </span>
                        <span className="font-mono text-[12px] tracking-[0.12em] text-ink-500 uppercase">
                          {step.detail}
                        </span>
                      </div>

                      <div className="mt-5">
                        <Diagram />
                      </div>

                      <h3 className="mt-5 font-display text-[24px] font-semibold tracking-[-0.015em] text-ink-50">
                        {step.title}
                      </h3>
                      <p className="mt-1.5 text-[15px] font-medium text-gold-300">{step.lead}</p>
                      <p className="mt-3 text-[15px] leading-[1.7] text-ink-400">{step.body}</p>
                    </div>
                  </TiltCard>
                </li>
              );
            })}
          </ol>
        </div>

        {/* the scan, played live: the same six agents the backend runs, staged
            in the order analyze_six actually executes them */}
        <AgentFlow />
      </div>
    </section>
  );
}
