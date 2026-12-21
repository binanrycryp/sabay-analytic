"use client";

/**
 * The chart analyzer's verdict.
 *
 * Design contract (same grammar as the terminal's reasoning panel):
 * - one accent per meaning: jade = bull/agrees, coral = bear/conflicts,
 *   amber = caution, gold = the desk's own read. Nothing else is coloured.
 * - the card carries a **price ladder**: the four levels placed proportionally
 *   on one line, so the shape of the trade — how far the stop sits, how much
 *   room the targets have — is visible before any number is read.
 * - level tiles repeat the exact numbers with coloured top edges; the ladder is
 *   the shape, the tiles are the precision.
 */

import { useState } from "react";
import { ArrowDownRight, ArrowUpRight, ChevronDown, Minus, ShieldCheck, ShieldAlert } from "lucide-react";
import { cn } from "@/lib/utils";
import { fmtPrice } from "@/lib/market";

const JADE = "#25dca0";
const CORAL = "#ff6b7d";
const AMBER = "#ff9f43";
const GOLD = "#fbd34d";
/* Mid ink, not near-white: the entry marker must stay readable on the light
   theme's tinted card as well as on the dark tiles. */
const INK = "#9fb0c4";

type Levels = {
  direction: "BUY" | "SELL";
  entry: number;
  stop: number;
  tp1: number;
  tp2: number;
  rr_tp1: number | null;
  rr_tp2: number | null;
  source?: string;
  factors?: { met: number; total: number };
  reasoning?: string;
  /** MARKET: enter at the price now. LIMIT: wait for the pullback. */
  order_type?: "MARKET" | "LIMIT";
  entry_vs_price_pct?: number | null;
  /** Which rung of the gate ladder built the plan, and how strong that rung is. */
  tier?: string;
  tier_label?: string;
  quality?: "high" | "medium" | "low";
  quality_note?: string | null;
  engine?: string | null;
  engine_version?: string | null;
  engine_label?: string | null;
};

type Htf = {
  available: boolean;
  timeframe: string;
  bias?: string;
  decision?: string;
  trend?: string;
  momentum?: string;
  summary?: string;
  agreement?: "confirms" | "conflicts" | "neutral" | "unknown";
  reason?: string | null;
  status?: string;
};

/** Engine vocabulary in a human shape: bullish_bias -> bullish bias. */
export function tidy(text: string | null | undefined): string {
  if (!text) return "";
  return text
    .replace(/\bNOT_APPLICABLE\b/g, "not applicable")
    .replace(/\bINSUFFICIENT_DATA\b/g, "insufficient data")
    .replace(/\bNO_SETUP\b/g, "no setup")
    .replace(/\bNO_TRADE\b/g, "no setup")
    .replace(/\bNO TRADE\b/g, "no setup")
    .replace(/_/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

/** A model's paragraph, split into short points a trader can scan. */
export function toPoints(text: string | null | undefined, max = 4): string[] {
  if (!text) return [];
  return text
    .replace(/\s+/g, " ")
    .split(/(?<=[.!?])\s+(?=[A-Z0-9“"'(])/)
    .map((sentence) => sentence.trim())
    .filter((sentence) => sentence.length > 12)
    .map((sentence) => (sentence.length > 190 ? `${sentence.slice(0, 187).trimEnd()}…` : sentence))
    .slice(0, max);
}

/** A reason point: gold index chip, not a bare bullet. */
function Point({ index, text }: { index: number; text: string }) {
  return (
    <li className="flex items-start gap-2">
      <span className="mt-[2px] grid h-4 w-4 shrink-0 place-items-center rounded bg-[#f0b90b]/[0.14] font-mono text-[9px] font-bold text-[#fbd34d]">
        {index}
      </span>
      <span className="min-w-0 text-[14px] leading-relaxed text-[#b3bbaf]">{text}</span>
    </li>
  );
}

function Points({ text, max = 3 }: { text?: string | null; max?: number }) {
  const points = toPoints(text, max);
  if (!points.length) return null;
  return (
    <ul className="space-y-1.5">
      {points.map((point, index) => (
        <Point key={point} index={index + 1} text={point} />
      ))}
    </ul>
  );
}

/** Everything behind the verdict, folded away until asked for. */
function More({ label, children }: { label: string; children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="border-t border-[#f2f5f9]/[0.07]">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="flex w-full items-center gap-1.5 px-1 py-2 font-mono text-[12px] tracking-[0.08em] text-[#7c8794] uppercase hover:text-[#b3bbaf]"
      >
        <ChevronDown className={cn("h-3 w-3 transition-transform", open && "rotate-180")} />
        {label}
      </button>
      {open ? <div className="pb-2">{children}</div> : null}
    </div>
  );
}

function LevelCell({
  label,
  value,
  tone,
  reward,
}: {
  label: string;
  value: number | null;
  tone?: "entry" | "stop" | "target";
  /** R:R to this level, printed under the price so the target carries its own price. */
  reward?: number | null;
}) {
  const edge = tone === "stop" ? CORAL : tone === "target" ? JADE : INK;
  return (
    <div
      className="rounded-lg border border-white/[0.08] bg-[#10151c] px-2.5 py-2"
      style={{ borderTopColor: edge, borderTopWidth: 2 }}
    >
      <p className="d3-label text-[12px]">{label}</p>
      <p className="d3-num mt-1 text-[1.02rem]" style={{ color: tone === "stop" ? CORAL : tone === "target" ? JADE : INK }}>
        {value === null || value === undefined ? "—" : fmtPrice(value, 2)}
      </p>
      {reward !== undefined ? (
        <p className="mt-0.5 font-mono text-[11px] tracking-[0.04em]" style={{ color: JADE }} title="reward to risk at this target">
          {reward === null ? "R:R —" : `R:R 1:${reward}`}
        </p>
      ) : null}
    </div>
  );
}

/**
 * The price ladder: stop — entry — TP1 — TP2 on one proportional line.
 * The percentages come from the levels themselves; nothing is aestheticised,
 * so a stop hugging the entry *looks* like it hugs the entry.
 */
function PriceLadder({ signal }: { signal: Levels }) {
  const values = [signal.stop, signal.entry, signal.tp1, signal.tp2].filter(
    (value) => Number.isFinite(value),
  );
  if (values.length < 4) return null;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const at = (value: number) => ((value - min) / span) * 100;

  const marks: Array<{ key: string; label: string; value: number; color: string }> = [
    { key: "stop", label: "STOP", value: signal.stop, color: CORAL },
    { key: "entry", label: "ENTRY", value: signal.entry, color: INK },
    { key: "tp1", label: "TP 1", value: signal.tp1, color: JADE },
    { key: "tp2", label: "TP 2", value: signal.tp2, color: "#7fe8c4" },
  ];

  return (
    <div className="mt-3 rounded-xl border border-white/[0.08] bg-white/[0.02] px-3 pb-2.5 pt-3">
      <div className="flex items-center justify-between font-mono text-[10px] tracking-[0.14em] text-[#7c8794] uppercase">
        <span>trade geometry</span>
        <span>
          {signal.direction === "BUY" ? "risk left · reward right" : "reward left · risk right"}
        </span>
      </div>
      <div className="relative mt-4 mb-9 h-1 rounded-full bg-white/[0.08]">
        {/* the risk leg and the reward leg, drawn on the line itself */}
        <span
          aria-hidden
          className="absolute top-0 h-full rounded-full"
          style={{
            left: `${Math.min(at(signal.entry), at(signal.stop))}%`,
            width: `${Math.abs(at(signal.entry) - at(signal.stop))}%`,
            background: CORAL,
            opacity: 0.55,
          }}
        />
        <span
          aria-hidden
          className="absolute top-0 h-full rounded-full"
          style={{
            left: `${Math.min(at(signal.entry), at(signal.tp2))}%`,
            width: `${Math.abs(at(signal.entry) - at(signal.tp2))}%`,
            background: `linear-gradient(90deg, ${JADE}55, ${JADE})`,
            opacity: 0.8,
          }}
        />
        {marks.map((mark, index) => (
          <span
            key={mark.key}
            className="absolute top-1/2 -translate-x-1/2 -translate-y-1/2"
            style={{ left: `${at(mark.value)}%` }}
          >
            <span
              className="block h-2.5 w-2.5 rounded-full border-2 border-[#10151c]"
              style={{ background: mark.color }}
            />
            <span
              className={cn(
                "absolute left-1/2 -translate-x-1/2 whitespace-nowrap font-mono text-[10px] tabular-nums",
                // alternate the labels so neighbouring prices never collide
                index % 2 === 0 ? "top-3" : "top-3.5",
              )}
              style={{ color: mark.color }}
            >
              {fmtPrice(mark.value, 2)}
            </span>
            <span
              className={cn(
                "absolute left-1/2 -translate-x-1/2 whitespace-nowrap font-mono text-[9px] tracking-[0.1em]",
                index % 2 === 0 ? "-top-3.5" : "-top-4",
              )}
              style={{ color: mark.color, opacity: 0.75 }}
            >
              {mark.label}
            </span>
          </span>
        ))}
      </div>
    </div>
  );
}

/** The verdict, in one glance: side, the trade's shape, four levels, and whether HTF agrees. */
export function VerdictCard({
  signal,
  htf,
  decision,
  confidence,
  withheld,
  noSetupReason,
  agentsDecision,
  agentsReason,
  digits = 2,
}: {
  signal: Levels | null;
  htf?: Htf | null;
  decision?: string | null;
  confidence?: number | null;
  withheld?: string | null;
  noSetupReason?: string | null;
  agentsDecision?: string | null;
  agentsReason?: string | null;
  digits?: number;
}) {
  const isBuy = signal?.direction === "BUY";
  const isSell = signal?.direction === "SELL";
  const accent = isBuy ? JADE : isSell ? CORAL : "#98a3b0";
  const agreement = htf?.agreement ?? "unknown";
  const confidencePct = confidence !== null && confidence !== undefined ? Math.round(confidence * 100) : null;

  return (
    <div
      className={cn(
        "relative overflow-hidden rounded-xl border",
        isBuy
          ? "border-[#0ecb81]/28"
          : isSell
            ? "border-[#f6465d]/28"
            : "border-[#f2f5f9]/[0.12] bg-[#10151c]",
      )}
      style={
        signal
          ? {
              background: isBuy
                ? "linear-gradient(135deg, rgba(14,203,129,0.09), transparent 55%)"
                : "linear-gradient(135deg, rgba(246,70,93,0.09), transparent 55%)",
            }
          : undefined
      }
    >
      {signal ? (
        <span aria-hidden className="absolute inset-y-0 left-0 w-[3px]" style={{ background: accent, opacity: 0.75 }} />
      ) : (
        <span aria-hidden className="absolute inset-y-0 left-0 w-[3px]" style={{ background: AMBER, opacity: 0.75 }} />
      )}
      <div
        aria-hidden
        className={cn(
          "pointer-events-none absolute -right-10 -top-14 h-36 w-36 rounded-full blur-3xl",
          isBuy ? "bg-[#0ecb81]/[0.13]" : isSell ? "bg-[#f6465d]/[0.13]" : "bg-[#ff9f43]/[0.08]",
        )}
      />

      <div className="relative p-3.5 pl-4">
        {signal ? (
          <>
            {/* the hero: side, order type, confidence with its own label */}
            <div className="flex items-end justify-between gap-3">
              <div className="flex items-center gap-3">
                <span
                  className="grid h-11 w-11 shrink-0 place-items-center rounded-xl border"
                  style={{
                    background: isBuy ? "rgba(14,203,129,0.12)" : "rgba(246,70,93,0.12)",
                    borderColor: isBuy ? "rgba(14,203,129,0.35)" : "rgba(246,70,93,0.35)",
                  }}
                >
                  {isBuy ? (
                    <ArrowUpRight className="h-5 w-5" style={{ color: JADE }} />
                  ) : (
                    <ArrowDownRight className="h-5 w-5" style={{ color: CORAL }} />
                  )}
                </span>
                <div>
                  <p
                    className="font-display text-[26px] leading-none font-extrabold tracking-[-0.03em]"
                    style={{ color: isBuy ? JADE : CORAL }}
                  >
                    {signal.direction}
                  </p>
                  <p className="mt-1 font-mono text-[10px] tracking-[0.14em] text-[#7c8794] uppercase">
                    {signal.order_type === "LIMIT" ? "limit · wait for the pullback" : "market · enter at the price"}
                  </p>
                </div>
              </div>
              {confidencePct !== null ? (
                <div className="text-right">
                  <p
                    className="font-display text-[22px] leading-none font-extrabold tabular-nums"
                    style={{ color: isBuy ? JADE : CORAL }}
                  >
                    {confidencePct}%
                  </p>
                  <p className="mt-1 font-mono text-[10px] tracking-[0.14em] text-[#7c8794] uppercase">confidence</p>
                </div>
              ) : null}
            </div>

            {confidencePct !== null ? (
              <div className="mt-3 h-[5px] overflow-hidden rounded-full bg-white/[0.08]">
                <div
                  className="h-full rounded-full"
                  style={{
                    width: `${confidencePct}%`,
                    background: isBuy
                      ? "linear-gradient(90deg, rgba(14,203,129,0.5), #0ecb81)"
                      : "linear-gradient(90deg, rgba(246,70,93,0.5), #f6465d)",
                  }}
                />
              </div>
            ) : null}

            <PriceLadder signal={signal} />

            <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
              <LevelCell label="Entry" value={signal.entry} tone="entry" />
              <LevelCell label="Stop" value={signal.stop} tone="stop" />
              <LevelCell label="TP1" value={signal.tp1} tone="target" reward={signal.rr_tp1} />
              <LevelCell label="TP2" value={signal.tp2} tone="target" reward={signal.rr_tp2} />
            </div>

            {/* the facts that qualify the plan, as pills: gate, higher timeframe */}
            <div className="mt-3 flex flex-wrap items-center gap-1.5">
              {signal.quality && signal.quality !== "high" ? (
                <span
                  className="inline-flex items-center gap-1 rounded-full border px-2 py-[2px] font-mono text-[10px] tracking-[0.1em] uppercase"
                  style={{
                    color: signal.quality === "medium" ? GOLD : AMBER,
                    borderColor: signal.quality === "medium" ? "rgba(251,211,77,0.35)" : "rgba(255,159,67,0.35)",
                  }}
                  title={signal.tier_label ?? undefined}
                >
                  {signal.quality === "medium" ? "partial gate" : "weak gate"}
                </span>
              ) : (
                <span
                  className="inline-flex items-center gap-1 rounded-full border px-2 py-[2px] font-mono text-[10px] tracking-[0.1em] uppercase"
                  style={{ color: JADE, borderColor: "rgba(37,220,160,0.3)" }}
                  title="trend, higher timeframe and trigger all agreed"
                >
                  <ShieldCheck className="h-3 w-3" /> full gate
                </span>
              )}
              {signal.factors ? (
                <span className="rounded-full border border-white/[0.09] bg-white/[0.03] px-2 py-[2px] font-mono text-[10px] tabular-nums text-[#9aa6b5]">
                  {signal.factors.met}/{signal.factors.total} checks
                </span>
              ) : null}
              {signal.source ? (
                <span className="rounded-full border border-white/[0.09] bg-white/[0.03] px-2 py-[2px] font-mono text-[10px] text-[#9aa6b5]">
                  {signal.source}
                </span>
              ) : null}
              {htf?.available ? (
                <span
                  className="ml-auto inline-flex items-center gap-1 rounded-full border px-2 py-[2px] font-mono text-[10px] tracking-[0.1em] uppercase"
                  style={{
                    color:
                      agreement === "confirms" ? JADE : agreement === "conflicts" ? CORAL : "#9aa6b5",
                    borderColor:
                      agreement === "confirms"
                        ? "rgba(37,220,160,0.35)"
                        : agreement === "conflicts"
                          ? "rgba(255,107,125,0.35)"
                          : "rgba(255,255,255,0.12)",
                  }}
                  title={`${htf.timeframe} read: ${htf.decision ?? "—"}`}
                >
                  {agreement === "confirms" ? (
                    <ShieldCheck className="h-3 w-3" />
                  ) : agreement === "conflicts" ? (
                    <ShieldAlert className="h-3 w-3" />
                  ) : (
                    <Minus className="h-3 w-3" />
                  )}
                  {htf.timeframe} {agreement === "confirms" ? "confirms" : agreement === "conflicts" ? "conflicts" : "neutral"}
                </span>
              ) : null}
            </div>

            {signal.tier_label && signal.quality !== "high" ? (
              <p className="mt-2.5 rounded-md border-l-2 border-[#fbd34d]/60 bg-white/[0.02] px-2.5 py-1.5 text-[13px] leading-relaxed text-[#9aa6b5]">
                <span className="font-mono text-[12px] tracking-[0.1em] uppercase" style={{ color: GOLD }}>
                  Setup strength
                </span>
                {" — "}
                {signal.tier_label}
                {signal.quality_note ? ` ${signal.quality_note}` : ""}
              </p>
            ) : null}

            {signal.order_type === "LIMIT" && typeof signal.entry_vs_price_pct === "number" ? (
              <p className="mt-2 font-mono text-[12px]" style={{ color: GOLD }}>
                the limit sits {Math.abs(signal.entry_vs_price_pct).toFixed(2)}%{" "}
                {signal.entry_vs_price_pct < 0 ? "below" : "above"} the price — a market order here would pay that away
              </p>
            ) : null}

            <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[12px] text-[#7c8794]">
              <span>
                R:R 1:{signal.rr_tp1 ?? "—"} / 1:{signal.rr_tp2 ?? "—"}
              </span>
              {signal.engine_label || signal.engine ? (
                <span title={[signal.engine, signal.engine_version].filter(Boolean).join(" · ")}>
                  {signal.engine_label ?? "SABAY Engine v10.0"}
                </span>
              ) : null}
            </div>

            {/* The desk publishes the engine's plan. When the agents would rather wait,
                that is worth one line, not a second contradicting card. */}
            {agentsDecision === "NO_SETUP" ? (
              <p
                className="mt-2.5 rounded-md border-l-2 bg-white/[0.02] px-2.5 py-1.5 text-[13px] leading-relaxed text-[#d8bd86]"
                style={{ borderLeftColor: AMBER }}
              >
                <span className="font-mono text-[12px] tracking-[0.1em] uppercase" style={{ color: AMBER }}>
                  Agents would wait
                </span>
                {agentsReason ? ` — ${toPoints(agentsReason, 1)[0] ?? agentsReason.slice(0, 160)}` : ""}
              </p>
            ) : null}
          </>
        ) : (
          /* no setup: same card, amber edge, the reason in full */
          <>
            <div className="flex items-center gap-3">
              <span
                className="grid h-11 w-11 shrink-0 place-items-center rounded-xl border"
                style={{ background: "rgba(255,159,67,0.10)", borderColor: "rgba(255,159,67,0.3)" }}
              >
                <Minus className="h-5 w-5" style={{ color: AMBER }} />
              </span>
              <div>
                <p className="font-display text-[22px] leading-none font-extrabold tracking-[-0.02em]" style={{ color: AMBER }}>
                  NO SETUP
                </p>
                <p className="mt-1 font-mono text-[10px] tracking-[0.14em] text-[#7c8794] uppercase">
                  {tidy(decision ?? "no setup")}
                </p>
              </div>
            </div>
            <p className="mt-3 rounded-lg border border-[#ff9f43]/20 bg-[#ff9f43]/[0.05] px-3 py-2.5 text-[14px] leading-relaxed text-[#e8c79a]">
              {withheld ??
                noSetupReason ??
                "No setup met the desk's threshold on this chart. Waiting is a decision, not a failure."}
            </p>
          </>
        )}
      </div>
    </div>
  );
}

/** The reasons behind a verdict, with the rest one click away. */
export function WhyThisTrade({ reasoning, extra }: { reasoning?: string | null; extra?: string | null }) {
  const points = toPoints(reasoning, 3);
  const rest = toPoints(extra, 3);
  if (!points.length && !rest.length) return null;
  return (
    <div className="mt-2 rounded-xl border border-[#f2f5f9]/[0.08] bg-[#f2f5f9]/[0.02] px-3 py-2.5">
      <p className="font-mono text-[12px] tracking-[0.12em] text-[#7c8794] uppercase">Why this read</p>
      <div className="mt-2">
        <Points text={reasoning} max={3} />
      </div>
      {rest.length ? (
        <More label="more detail">
          <Points text={extra} max={4} />
        </More>
      ) : null}
    </div>
  );
}

export { Points, More };
