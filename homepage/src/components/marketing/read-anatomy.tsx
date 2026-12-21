import Link from "next/link";
import {
  Gauge,
  Layers,
  ScanSearch,
  Scale,
  ScrollText,
  ShieldCheck,
  ArrowRight,
} from "lucide-react";

import { PairMark } from "@/components/brand/pair";
import { SectionHead } from "@/components/marketing/section-head";
import { TiltCard } from "@/components/marketing/tilt3d";

/**
 * 03 — anatomy of a read.
 *
 * The pipeline film shows the stages; this section shows the artefact they
 * produce. One example card with every part of a real read labelled — plan
 * levels, the risk/reward zones drawn on the candles, each desk's answer and
 * the rule-agreement bar — beside a plain list of what is always attached.
 *
 * Values are illustrative and the card says so. Every colour is a theme token
 * so the same component works on night and paper.
 */

const DESKS: { name: string; state: string; tone: string }[] = [
  { name: "Technical", state: "Bullish", tone: "var(--bull)" },
  { name: "Fundamental", state: "Neutral", tone: "var(--text-4)" },
  { name: "Sentiment", state: "Bullish", tone: "var(--bull)" },
  { name: "News", state: "Neutral", tone: "var(--text-4)" },
  { name: "Risk", state: "Pass", tone: "var(--accent)" },
  { name: "Final", state: "Buy", tone: "var(--bull)" },
];

const DETAILS = [
  {
    icon: Scale,
    title: "A priced plan, not a direction",
    body: "Entry, a stop beyond the swing and two targets. A plan that cannot clear the risk gate is refused and the refusal is kept.",
  },
  {
    icon: Layers,
    title: "Six desks answer on their own",
    body: "Technical, fundamental, sentiment, news and risk read the same closed bars, then the final desk weighs their answers.",
  },
  {
    icon: ScanSearch,
    title: "Every level traces to the candles",
    body: "Entry, stop and targets sit on structure you can inspect on the chart — no line appears without a reason.",
  },
  {
    icon: Gauge,
    title: "Rule agreement, not a win promise",
    body: "The percentage counts how many rules agree with the direction. It is never a probability of profit.",
  },
  {
    icon: ScrollText,
    title: "Graded afterwards, losses included",
    body: "Every published card is measured to target, stop or expiry and kept on the record for anyone to audit.",
  },
];

/** Pixel-space candles (stored in the SVG the same way the chart draws them). */
const CANDLES = (() => {
  const out: { x: number; o: number; c: number; h: number; l: number; up: boolean }[] = [];
  let prev = 151;
  for (let i = 0; i < 26; i++) {
    const drift = -1.55 + Math.sin(i * 1.3) * 1.5 + (i > 19 ? -1.1 : 0);
    const o = Math.max(104, Math.min(158, prev + Math.sin(i * 1.9) * 1.3));
    const c = Math.max(103, Math.min(160, o + drift));
    const h = Math.min(165, Math.min(o, c) - 2.2 - Math.abs(Math.sin(i * 2.1)) * 2.6);
    const l = Math.max(102, Math.max(o, c) + 2.2 + Math.abs(Math.cos(i * 1.7)) * 2.4);
    out.push({ x: 22 + i * 15.6, o, c, h, l, up: c <= o });
    prev = c;
  }
  return out;
})();

const LEVELS = [
  { key: "TP2", value: "2,451.00", y: 30, tone: "var(--bull)" },
  { key: "TP1", value: "2,432.10", y: 66, tone: "var(--bull)" },
  { key: "ENTRY", value: "2,418.60", y: 106, tone: "var(--accent)" },
  { key: "STOP", value: "2,405.10", y: 138, tone: "var(--bear)" },
];

function ReadCard() {
  return (
    <TiltCard
      slide="up"
      intensity={5}
      className="relative overflow-hidden rounded-2xl border border-[var(--line-1)] bg-[linear-gradient(180deg,rgba(var(--overlay-rgb),0.055),rgba(var(--overlay-rgb),0.012))] shadow-[0_40px_120px_-70px_rgba(0,0,0,0.75)]"
    >
      <span
        aria-hidden
        className="pointer-events-none absolute -top-24 -right-16 h-56 w-56 rounded-full bg-[radial-gradient(circle,rgba(240,185,11,0.16),transparent_65%)] blur-2xl"
      />

      {/* ── header: instrument, price, bias ─────────────────────────── */}
      <div className="relative flex flex-wrap items-center gap-3 border-b border-[var(--line-1)] px-4 py-3.5 sm:px-5">
        <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl border border-[var(--accent)]/35 bg-[color-mix(in_srgb,var(--accent)_10%,transparent)]">
          <PairMark symbol="XAUUSD" size={22} />
        </span>
        <div className="min-w-0">
          <div className="flex items-baseline gap-2">
            <p className="font-display text-[17px] leading-none font-semibold tracking-[-0.01em] text-[var(--text-1)]">
              XAUUSD
            </p>
            <span className="font-mono text-[11px] tracking-[0.08em] text-[var(--text-4)] uppercase">Gold · 15m</span>
          </div>
          <p className="mt-1 font-mono text-[11px] tracking-[0.06em] text-[var(--text-5)]">
            example read · illustrative values
          </p>
        </div>

        <div className="ml-auto flex items-center gap-2.5">
          <div className="text-right">
            <p className="font-mono text-[16px] leading-none font-semibold tabular-nums text-[var(--text-1)]">
              2,418.60
            </p>
            <p className="mt-1 font-mono text-[11px] text-[var(--bull)]">+0.42%</p>
          </div>
          <span className="rounded-lg border border-[var(--bull)]/35 bg-[color-mix(in_srgb,var(--bull)_12%,transparent)] px-2.5 py-2 text-center">
            <span className="block font-mono text-[13px] leading-none font-bold tracking-[0.08em] text-[var(--bull)]">
              BUY
            </span>
            <span className="mt-1 block font-mono text-[9px] tracking-[0.1em] text-[var(--text-4)] uppercase">
              71% agree
            </span>
          </span>
        </div>
      </div>

      {/* ── chart: candles + risk/reward zones + level labels ────────── */}
      <div className="relative px-3 pt-3 sm:px-4">
        <svg viewBox="0 0 520 176" className="block w-full" role="img" aria-label="Illustrative XAUUSD 15-minute candles with entry, stop and two target levels">
          {/* horizontal guides */}
          {LEVELS.map((level) => (
            <line
              key={`guide-${level.key}`}
              x1="6"
              y1={level.y}
              x2="436"
              y2={level.y}
              stroke="var(--line-1)"
              strokeWidth="1"
              strokeDasharray={level.key === "ENTRY" ? undefined : "2 4"}
            />
          ))}

          {/* risk / reward boxes to the right of the last candle */}
          <rect x="360" y="30" width="78" height="76" fill="var(--bull)" opacity="0.1" />
          <rect x="360" y="106" width="78" height="32" fill="var(--bear)" opacity="0.13" />
          <rect x="360" y="66" width="78" height="40" fill="var(--bull)" opacity="0.08" />

          {/* level lines across the whole plot */}
          {LEVELS.map((level) => (
            <line
              key={`line-${level.key}`}
              x1="6"
              y1={level.y}
              x2="436"
              y2={level.y}
              stroke={level.tone}
              strokeWidth={level.key === "ENTRY" ? 1.3 : 1}
              strokeDasharray={level.key === "ENTRY" ? "5 4" : "3 5"}
              opacity={level.key === "ENTRY" ? 0.9 : 0.6}
            />
          ))}

          {/* candles */}
          {CANDLES.map((c, i) => {
            const color = c.up ? "var(--bull)" : "var(--bear)";
            const top = Math.min(c.o, c.c);
            const height = Math.max(1.6, Math.abs(c.o - c.c));
            return (
              <g key={i} stroke={color} fill={color} opacity={i > 21 ? 1 : 0.88}>
                <line x1={c.x} y1={c.h} x2={c.x} y2={c.l} strokeWidth="1.1" />
                <rect x={c.x - 4.2} y={top} width="8.4" height={height} stroke="none" rx="0.8" />
              </g>
            );
          })}

          {/* entry marker on the latest candle */}
          <circle cx={CANDLES[CANDLES.length - 1].x} cy={106} r="3" fill="var(--accent)" />
          <circle cx={CANDLES[CANDLES.length - 1].x} cy={106} r="6.5" fill="none" stroke="var(--accent)" strokeOpacity="0.45" />

          {/* right-axis level labels */}
          {LEVELS.map((level) => (
            <g key={`label-${level.key}`}>
              <rect x="444" y={level.y - 8} width="72" height="16" rx="4" fill={level.tone} opacity="0.14" />
              <text
                x="448"
                y={level.y + 3}
                fill={level.tone}
                style={{ fontFamily: "var(--font-mono)", fontSize: 8.4, letterSpacing: "0.02em" }}
              >
                {level.key} {level.value}
              </text>
            </g>
          ))}
        </svg>
      </div>

      {/* ── the four prices ─────────────────────────────────────────── */}
      <dl className="relative mx-4 grid grid-cols-2 gap-px overflow-hidden rounded-xl border border-[var(--line-1)] bg-[var(--line-1)] sm:mx-5 sm:grid-cols-4">
        {[
          { label: "Entry", value: "2,418.60", note: "now" },
          { label: "Stop", value: "2,405.10", note: "13.5 risk", tone: "var(--bear)" },
          { label: "Target 1", value: "2,432.10", note: "1.0R", tone: "var(--bull)" },
          { label: "Target 2", value: "2,451.00", note: "2.4R", tone: "var(--bull)" },
        ].map((row) => (
          <div key={row.label} className="bg-[var(--surface-2)] px-3 py-2.5">
            <dt className="font-mono text-[10.5px] tracking-[0.1em] text-[var(--text-5)] uppercase">{row.label}</dt>
            <dd
              className="mt-1 font-mono text-[14px] leading-none font-semibold tabular-nums"
              style={{ color: row.tone ?? "var(--text-1)" }}
            >
              {row.value}
            </dd>
            <p className="mt-1 font-mono text-[10.5px] text-[var(--text-5)]">{row.note}</p>
          </div>
        ))}
      </dl>

      {/* ── desks + agreement meter ─────────────────────────────────── */}
      <div className="relative px-4 py-4 sm:px-5">
        <div className="flex flex-wrap items-center gap-1.5">
          {DESKS.map((desk) => (
            <span
              key={desk.name}
              className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line-1)] bg-[rgba(var(--overlay-rgb),0.03)] px-2.5 py-1 text-[11.5px] text-[var(--text-3)]"
            >
              <i aria-hidden className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: desk.tone }} />
              {desk.name}
              <span className="text-[var(--text-5)]">{desk.state}</span>
            </span>
          ))}
        </div>

        <div className="mt-4 flex items-center gap-4">
          <div className="min-w-0 flex-1">
            <div className="flex items-baseline justify-between gap-2">
              <span className="font-mono text-[10.5px] tracking-[0.12em] text-[var(--text-5)] uppercase">
                Rule agreement
              </span>
              <span className="font-mono text-[12px] tabular-nums text-[var(--text-3)]">13 / 18 rules</span>
            </div>
            <div aria-hidden className="mt-1.5 flex gap-[3px]">
              {Array.from({ length: 18 }, (_, i) => (
                <i
                  key={i}
                  className="h-1.5 flex-1 rounded-full"
                  style={{
                    background: i < 13 ? "var(--accent)" : "rgba(var(--overlay-rgb),0.12)",
                    opacity: i < 13 ? 0.55 + (i / 13) * 0.45 : 1,
                  }}
                />
              ))}
            </div>
          </div>
          <div className="shrink-0 border-l border-[var(--line-1)] pl-4 text-right">
            <p className="font-display text-[22px] leading-none font-semibold tabular-nums text-[var(--text-1)]">71%</p>
            <p className="mt-1 font-mono text-[10px] tracking-[0.08em] text-[var(--text-5)] uppercase">agreement</p>
          </div>
        </div>

        <p className="mt-3.5 flex items-center gap-1.5 font-mono text-[11px] tracking-[0.04em] text-[var(--text-5)]">
          <ShieldCheck size={12} aria-hidden className="text-[var(--bull)]" />
          Risk gate passed · R:R 2.4 · stop beyond the swing · two targets
        </p>
      </div>
    </TiltCard>
  );
}

export function ReadAnatomy() {
  return (
    <section
      id="anatomy"
      aria-labelledby="anatomy-heading"
      className="relative scroll-mt-24 overflow-hidden border-t border-[var(--line-1)]"
    >
      <span
        aria-hidden
        className="pointer-events-none absolute top-10 right-0 h-72 w-[42rem] bg-[radial-gradient(closest-side,rgba(240,185,11,0.07),transparent)]"
      />

      <div className="relative mx-auto max-w-7xl px-5 py-14 sm:px-8 sm:py-28">
        <SectionHead
          index="03"
          eyebrow="Anatomy of a read"
          title="One card, every part"
          accent="of the argument."
          sub="A read is not a tip. It is a priced plan with its evidence attached — the levels, the desks, the rule count and the risk gate, all on one card."
          aside={
            <div className="flex max-w-[21rem] flex-wrap items-center justify-end gap-1.5 font-mono text-[11px] tracking-[0.08em] text-[var(--text-5)] uppercase">
              <span className="rounded-md border border-[var(--line-1)] px-2 py-1">18 engines</span>
              <span className="rounded-md border border-[var(--line-1)] px-2 py-1">6 desks</span>
              <span className="rounded-md border border-[var(--line-1)] px-2 py-1">2 targets</span>
              <span className="rounded-md border border-[var(--line-1)] px-2 py-1">audit trail</span>
            </div>
          }
        />

        <div className="mt-12 grid items-center gap-8 lg:grid-cols-[minmax(0,1.02fr)_minmax(0,0.98fr)] lg:gap-12">
          <ReadCard />

          <div>
            <ul className="space-y-1">
              {DETAILS.map((item, index) => {
                const Icon = item.icon;
                return (
                  <li
                    key={item.title}
                    data-slide="up"
                    style={{ "--slide-i": index } as React.CSSProperties}
                    className="group flex gap-4 rounded-xl border-b border-[var(--line-1)] px-2 py-4 transition-colors hover:bg-[rgba(var(--overlay-rgb),0.025)]"
                  >
                    <span className="mt-0.5 grid h-9 w-9 shrink-0 place-items-center rounded-lg border border-[var(--line-1)] bg-[rgba(var(--overlay-rgb),0.03)] text-[var(--accent)] transition-colors group-hover:border-[var(--accent)]/40">
                      <Icon size={16} strokeWidth={1.9} aria-hidden />
                    </span>
                    <div className="min-w-0">
                      <h3 className="text-[15.5px] font-semibold tracking-[-0.01em] text-[var(--text-1)]">
                        {item.title}
                      </h3>
                      <p className="mt-1 text-[14px] leading-[1.65] text-[var(--text-4)]">{item.body}</p>
                    </div>
                  </li>
                );
              })}
            </ul>

            <div className="mt-6 flex flex-wrap items-center gap-x-5 gap-y-2 pl-2">
              <Link
                href="/dashboard/chart-analyzer"
                className="group inline-flex items-center gap-2 rounded-xl border border-[var(--line-2)] px-4 py-2.5 text-[14px] font-semibold text-[var(--text-1)] transition-colors hover:border-[var(--accent)]/50 hover:bg-[rgba(var(--overlay-rgb),0.04)]"
              >
                Read a chart for yourself
                <ArrowRight
                  size={14}
                  aria-hidden
                  className="transition-transform group-hover:translate-x-0.5"
                />
              </Link>
              <span className="font-mono text-[11px] tracking-[0.08em] text-[var(--text-5)] uppercase">
                Example values · illustrative only
              </span>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
