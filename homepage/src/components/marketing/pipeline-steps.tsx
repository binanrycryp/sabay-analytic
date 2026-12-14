import { Check, Minus } from "lucide-react";

import { SectionHead } from "@/components/marketing/section-head";

/**
 * How a signal is produced — four steps, no animation.
 *
 * Static by design: the page used to animate this pipeline (a scroll-driven 3D
 * panel showcase plus a scripted six-agent "scan"). The mechanism is the point,
 * so it is shown once, plainly, in the order the backend runs it:
 *
 *   six_agents.analyze_six()  →  the chart read  →  engine + gate  →  publish
 *
 * Colours come from the theme tokens (`--text-N`, `--line-N`, `--surface-N`,
 * `--accent`, `--bull`, `--bear`, `--info`), so both themes work without a
 * single literal palette value. Every number below is an illustrative example
 * and the section says so — the landing page never calls the desk API.
 */

const PANEL = [
  { name: "Technical", tag: "BULLISH", tone: "bull" },
  { name: "Fundamental", tag: "NEUTRAL", tone: "flat" },
  { name: "Sentiment", tag: "BEARISH", tone: "bear" },
  { name: "News", tag: "NEUTRAL", tone: "flat" },
] as const;

const CHECKS = [
  { label: "Structure agrees with the 4h bias", ok: true },
  { label: "Stop inside the 10–15 USD band", ok: true },
  { label: "No release inside the window", ok: true },
  { label: "Sentiment crowded — noted", ok: false },
];

const LEVELS = [
  { label: "Entry", value: "3,731.90" },
  { label: "Stop", value: "3,722.40" },
  { label: "TP 1", value: "3,744.60" },
  { label: "TP 2", value: "3,751.60" },
];

const TONE: Record<string, string> = {
  bull: "text-[var(--bull)] border-[var(--bull)]/40 bg-[var(--bull-soft)]",
  bear: "text-[var(--bear)] border-[var(--bear)]/40 bg-[var(--bear-soft)]",
  flat: "text-[var(--text-4)] border-[var(--line-2)] bg-[rgba(var(--overlay-rgb),0.05)]",
};

/** 01 — the four analysts, side by side. */
function PanelVisual() {
  return (
    <div className="mt-5 grid grid-cols-2 gap-2">
      {PANEL.map((agent) => (
        <div
          key={agent.name}
          className="rounded-lg border border-[var(--line-1)] bg-[rgba(var(--overlay-rgb),0.03)] px-2.5 py-2"
        >
          <p className="truncate text-[12px] font-semibold text-[var(--text-2)]">{agent.name}</p>
          <span
            className={`mt-1.5 inline-block rounded border px-1.5 py-[1px] font-mono text-[10px] font-semibold tracking-[0.08em] ${TONE[agent.tone]}`}
          >
            {agent.tag}
          </span>
        </div>
      ))}
    </div>
  );
}

/** 02 — closed candles and the structure drawn on them. */
function ChartVisual() {
  const bars = [38, 52, 44, 63, 56, 74, 66, 82];
  return (
    <div className="mt-5">
      <div className="mb-1.5 flex items-center justify-between font-mono text-[9.5px] tracking-[0.1em] text-[var(--text-6)] uppercase">
        <span>closed bars</span>
        <span className="text-[var(--info)]">4h bias</span>
      </div>
      <div className="relative h-[74px] overflow-hidden rounded-lg border border-[var(--line-1)] bg-[var(--surface-0)] px-3 pt-3">
        <div className="flex h-full items-end gap-[5px] pb-2.5">
          {bars.map((height, index) => (
            <span
              key={index}
              className="flex-1 rounded-sm bg-[linear-gradient(180deg,rgba(240,185,11,0.8),rgba(240,185,11,0.22))]"
              style={{ height: `${height}%` }}
            />
          ))}
        </div>
        <span aria-hidden className="absolute inset-x-3 top-[26%] h-px bg-[var(--info)]/70" />
      </div>
    </div>
  );
}

/** 03 — the panel's reports against the engine's non-negotiables. */
function ChecksVisual() {
  return (
    <ul className="mt-5 space-y-1.5">
      {CHECKS.map((check) => (
        <li key={check.label} className="flex items-start gap-2 text-[12px] leading-[1.5]">
          <span
            aria-hidden
            className={`mt-[2px] grid h-3.5 w-3.5 shrink-0 place-items-center rounded-full border ${
              check.ok
                ? "border-[var(--bull)]/45 bg-[var(--bull-soft)] text-[var(--bull)]"
                : "border-[var(--line-3)] bg-[rgba(var(--overlay-rgb),0.06)] text-[var(--text-6)]"
            }`}
          >
            {check.ok ? <Check size={9} strokeWidth={3.2} /> : <Minus size={9} strokeWidth={3.2} />}
          </span>
          <span className={check.ok ? "text-[var(--text-3)]" : "text-[var(--text-6)]"}>{check.label}</span>
        </li>
      ))}
    </ul>
  );
}

/** 04 — the card that leaves the desk. */
function SignalVisual() {
  return (
    <div className="mt-5 rounded-lg border border-[var(--bull)]/35 bg-[var(--bull-soft)]">
      <div className="flex items-center justify-between gap-2 border-b border-[var(--bull)]/20 px-3 py-2">
        <span className="rounded border border-[var(--bull)]/50 bg-[var(--bull-soft)] px-2 py-[1px] font-mono text-[11px] font-bold tracking-[0.12em] text-[var(--bull)]">
          ▲ BUY
        </span>
        <span className="font-mono text-[10px] text-[var(--text-6)]">XAUUSD · 15m</span>
      </div>
      <dl className="grid grid-cols-2 gap-px bg-[var(--bull)]/[0.12]">
        {LEVELS.map((level) => (
          <div key={level.label} className="bg-[var(--surface-0)] px-2.5 py-1.5">
            <dt className="font-mono text-[9px] tracking-[0.1em] text-[var(--text-6)] uppercase">{level.label}</dt>
            <dd className="font-mono text-[11.5px] font-semibold tabular-nums text-[var(--text-1)]">{level.value}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

const STEPS = [
  {
    n: "01",
    title: "LLMs working",
    lead: "Four models, one closed candle.",
    body: "Technical, fundamental, sentiment and news analysts read the same bars in parallel. Each returns a bias and the evidence it used — no model is allowed to invent a price.",
    detail: "4 analysts · parallel",
    Visual: PanelVisual,
  },
  {
    n: "02",
    title: "Reading the chart",
    lead: "Structure decides the side.",
    body: "Higher-timeframe direction, swings, sweeps and equal highs are measured on the live feed. A setup that argues with the bias is refused, never averaged.",
    detail: "structure · liquidity · atr",
    Visual: ChartVisual,
  },
  {
    n: "03",
    title: "Technical + fundamental",
    lead: "The engine has the last word.",
    body: "The reports are checked against the deterministic rules: stop band, R:R floor, calendar blackout, risk budget. A failed check is written down and the card is refused.",
    detail: "8 checks · r:r 1:1.35",
    Visual: ChecksVisual,
  },
  {
    n: "04",
    title: "The signal drops",
    lead: "A level, not a lecture.",
    body: "Direction, entry, stop and two targets — or NO_SETUP, which is a valid answer. Every level traces back to the candle it came from, and nothing is executed for you.",
    detail: "entry · stop · tp1 · tp2",
    Visual: SignalVisual,
  },
];

export function PipelineSteps() {
  return (
    <section id="how" className="relative scroll-mt-24 overflow-hidden border-t border-[var(--line-1)]">
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-0 h-px bg-[linear-gradient(90deg,transparent,rgba(var(--accent-rgb,240,185,11),0.35),transparent)]"
      />

      <div className="mx-auto max-w-7xl px-5 py-20 sm:px-8 sm:py-28">
        <SectionHead
          index="02"
          eyebrow="The pipeline"
          title="Four steps from candles"
          accent="to a signal."
          sub="Models read, the chart decides the side, the rules approve or refuse, and only then does a card leave the desk. Nothing is skipped and every step keeps its evidence."
          aside={
            <p className="max-w-[21rem] border-l border-[var(--line-2)] pl-5 font-mono text-[12px] leading-[1.7] tracking-[0.05em] text-[var(--text-6)] uppercase">
              the same four steps on every instrument, every timeframe, every plan
            </p>
          }
        />

        <ol className="mt-14 grid gap-4 sm:grid-cols-2 lg:grid-cols-4 lg:gap-5">
          {STEPS.map((step) => (
            <li key={step.n} className="relative">
              <article className="flex h-full flex-col rounded-2xl border border-[var(--line-1)] bg-[linear-gradient(180deg,rgba(var(--overlay-rgb),0.035),rgba(var(--overlay-rgb),0.004))] p-5 sm:p-6">
                <div className="flex items-start justify-between gap-3">
                  <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full border border-[var(--accent)]/35 bg-[var(--accent-soft)] font-mono text-[12px] tabular-nums text-[var(--accent)]">
                    {step.n}
                  </span>
                  <span className="pt-1 text-right font-mono text-[10.5px] leading-[1.4] tracking-[0.08em] text-[var(--text-6)] uppercase">
                    {step.detail}
                  </span>
                </div>

                <step.Visual />

                <h3 className="mt-5 flex min-h-[2.6em] items-end font-display text-[21px] leading-tight font-semibold tracking-[-0.015em] text-[var(--text-1)]">
                  {step.title}
                </h3>
                <p className="mt-1.5 text-[14px] font-medium text-[var(--accent)]">{step.lead}</p>
                <p className="mt-2.5 text-[14px] leading-[1.7] text-[var(--text-4)]">{step.body}</p>
              </article>
            </li>
          ))}
        </ol>

        <div className="mt-10 flex flex-wrap items-center justify-between gap-4 border-t border-[var(--line-1)] pt-5">
          <p className="font-mono text-[12px] tracking-[0.1em] text-[var(--text-6)] uppercase">
            illustrative example · on the desk every level is traced to its candle
          </p>
          <a
            href="/login"
            className="group inline-flex items-center gap-2 text-[14px] font-semibold text-[var(--accent)] transition-colors hover:text-[var(--accent-strong)]"
          >
            Watch it run on the desk
            <span aria-hidden className="transition-transform group-hover:translate-x-1">→</span>
          </a>
        </div>
      </div>
    </section>
  );
}
