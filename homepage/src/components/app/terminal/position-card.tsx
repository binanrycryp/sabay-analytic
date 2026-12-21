"use client";

/**
 * The open plan, shown where a trader looks: on the chart.
 *
 * Rendered only when the desk actually has a tradeable read, so an empty chart
 * never carries a decorative card. Every level here comes from the same
 * `reasoning.decision` the engines produced — nothing is recomputed and nothing
 * is invented. Slim on purpose: the plan bar under the chart already repeats
 * entry/stop/targets, so this card keeps the side, the levels and the one thing
 * the plan bar cannot show — where price sits against the plan right now.
 */

import { ArrowDownRight, ArrowUpRight, Crosshair, Radar, TrendingUp } from "lucide-react";
import { cn } from "@/lib/utils";
import { fmtPrice } from "@/lib/market";

export type PositionPlan = {
  side: "LONG" | "SHORT";
  symbol: string;
  timeframe: string;
  entry: number;
  stop: number;
  tp1: number;
  tp2: number;
  rr: number;
  confidence: number;
  digits: number;
  /** Last traded price, when the feed has one. Used for progress only. */
  spot?: number | null;
  /** Entry style from the card engine: market, resting limit, or plan only. */
  orderKind?: "TRADE_NOW" | "RESTING" | "PLAN" | null;
  /** Limit band, when the engine armed a resting order instead of a market fill. */
  entryZone?: [number, number] | null;
  tierLabel?: string | null;
  engineLabel?: string | null;
  grade?: string | null;
  strength?: number | null;
  tradeReady?: boolean | null;
  warnings?: string[];
  exitPolicy?: string | null;
};

function Row({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone: "entry" | "stop" | "target";
}) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <span className="font-mono text-[11px] tracking-[0.16em] text-[#7c8794] uppercase">{label}</span>
      <span
        className={cn(
          "font-mono text-[14px] leading-none font-semibold tabular-nums",
          tone === "entry" ? "text-[#f2f5f9]" : tone === "stop" ? "text-[#f6465d]" : "text-[#0ecb81]",
        )}
      >
        {value}
      </span>
    </div>
  );
}

export function PositionCard({ plan, className }: { plan: PositionPlan; className?: string }) {
  const long = plan.side === "LONG";
  const Arrow = long ? ArrowUpRight : ArrowDownRight;
  // Where price sits against the plan — the one live fact the plan bar repeats
  // nowhere. "In profit" is only claimed against TP1, never promised beyond it.
  const spot = typeof plan.spot === "number" && Number.isFinite(plan.spot) ? plan.spot : null;
  const position =
    spot === null
      ? null
      : long
        ? spot >= plan.tp1
          ? "past tp1"
          : spot >= plan.entry
            ? "in profit"
            : spot <= plan.stop
              ? "invalidated"
              : "below entry"
        : spot <= plan.tp1
          ? "past tp1"
          : spot <= plan.entry
            ? "in profit"
            : spot >= plan.stop
              ? "invalidated"
              : "above entry";
  const positionTone =
    position === "past tp1"
      ? "text-[#0ecb81]"
      : position === "in profit"
        ? "text-[#7fe8c4]"
        : position === "invalidated"
          ? "text-[#f6465d]"
          : "text-[#f0b90b]";

  return (
    <div
      className={cn(
        "pointer-events-none w-[262px] overflow-hidden rounded-xl border backdrop-blur-[7px]",
        long
          ? "border-[#0ecb81]/35 bg-[#10151c]/[0.9] shadow-[0_18px_44px_-18px_rgba(53,199,154,0.5)]"
          : "border-[#f6465d]/35 bg-[#130a0b]/[0.9] shadow-[0_18px_44px_-18px_rgba(240,101,111,0.5)]",
        className,
      )}
    >
      {/* side banner */}
      <div
        className={cn(
          "flex items-center gap-2 px-2.5 py-2",
          long
            ? "bg-gradient-to-r from-[#0ecb81]/20 to-transparent"
            : "bg-gradient-to-r from-[#f6465d]/20 to-transparent",
        )}
      >
        <span
          className={cn(
            "grid h-7 w-7 place-items-center rounded-md",
            long ? "bg-[#0ecb81]/20 text-[#0ecb81]" : "bg-[#f6465d]/20 text-[#f6465d]",
          )}
        >
          <Arrow className="h-4 w-4" />
        </span>
        <span className="leading-none">
          <span
            className={cn(
              "block font-display text-[16px] leading-none font-extrabold tracking-[0.01em]",
              long ? "text-[#0ecb81]" : "text-[#f6465d]",
            )}
          >
            {plan.side}
          </span>
          <span className="mt-1 block font-mono text-[11px] tracking-[0.14em] text-[#8d99a6] uppercase">
            {plan.orderKind === "RESTING" ? "limit · " : plan.orderKind === "TRADE_NOW" ? "market · " : ""}
            {plan.symbol} · {plan.timeframe}
          </span>
        </span>
        <span className="ml-auto text-right leading-none">
          <span className="block font-mono text-[11px] tracking-[0.14em] text-[#7c8794] uppercase">r:r</span>
          <span className="mt-1 block font-mono text-[13px] font-semibold tabular-nums text-[#f2f5f9]">
            1:{plan.rr}
          </span>
        </span>
      </div>

      <div className="space-y-1.5 px-2.5 py-2">
        <Row
          label={plan.entryZone ? "limit entry" : "entry"}
          value={
            plan.entryZone
              ? `${fmtPrice(plan.entryZone[0], plan.digits)}–${fmtPrice(plan.entryZone[1], plan.digits)}`
              : fmtPrice(plan.entry, plan.digits)
          }
          tone="entry"
        />
        <Row label="stop" value={fmtPrice(plan.stop, plan.digits)} tone="stop" />
        <Row label="tp 1" value={fmtPrice(plan.tp1, plan.digits)} tone="target" />
        <Row label="tp 2" value={fmtPrice(plan.tp2, plan.digits)} tone="target" />
      </div>

      {plan.grade || typeof plan.strength === "number" || plan.tradeReady !== undefined ? (
        <div className="flex flex-wrap items-center gap-1.5 border-t border-[#f2f5f9]/[0.07] px-2.5 py-1.5 font-mono text-[10px] tracking-[0.06em] uppercase">
          <span className="text-[#f0b90b]">{plan.engineLabel ?? "SABAY Engine v10.0"}</span>
          {plan.grade ? <span className="text-[#9aa6b5]">grade {plan.grade}</span> : null}
          {typeof plan.strength === "number" ? (
            <span className="text-[#9aa6b5]">{Math.round(plan.strength * 100)}%</span>
          ) : null}
          {plan.tradeReady === false ? <span className="text-[#e8c79a]">plan only</span> : null}
          {plan.tradeReady === true ? <span className="text-[#7fe8c4]">trade ready</span> : null}
          <span className="ml-auto text-[#6f7a6c]">half TP1 · runner TP2</span>
        </div>
      ) : null}
      {plan.warnings?.length ? (
        <p className="px-2.5 pb-1.5 font-mono text-[10px] leading-relaxed text-[#e8c79a]">
          {plan.warnings[0]}
        </p>
      ) : null}

      {/* what price is doing against the plan, when the feed is live — the one
          row the plan bar cannot repeat */}
      {position ? (
        <div className="flex items-center gap-1.5 border-t border-[#f2f5f9]/[0.07] px-2.5 py-1.5">
          <TrendingUp className="h-3 w-3 shrink-0 text-[#7c8794]" />
          <span className={cn("font-mono text-[11px] tracking-[0.08em] uppercase", positionTone)}>{position}</span>
          <span className="ml-auto font-mono text-[11px] tabular-nums text-[#9aa6b5]">
            {spot !== null ? fmtPrice(spot, plan.digits) : "—"}
          </span>
        </div>
      ) : null}
    </div>
  );
}

/**
 * The chart before a read exists. It says what the desk is doing and what the
 * trader can press, instead of a bare "no position" that reads like a failure.
 */
export function NoPositionCard({ className, busy = false }: { className?: string; busy?: boolean }) {
  return (
    <div
      className={cn(
        "pointer-events-none flex w-[262px] items-center gap-2 rounded-xl border border-[#f2f5f9]/[0.12] bg-[#151a22]/[0.85] px-2.5 py-2 backdrop-blur-[6px]",
        className,
      )}
    >
      <span className="grid h-7 w-7 place-items-center rounded-md bg-[#f0b90b]/[0.12] text-[#f0b90b]">
        {busy ? <Radar className="h-3.5 w-3.5" /> : <Crosshair className="h-3.5 w-3.5" />}
      </span>
      <span className="leading-tight">
        <span className="block font-mono text-[11px] tracking-[0.14em] text-[#8d99a6] uppercase">
          {busy ? "reading the chart" : "no position"}
        </span>
        <span className="block font-mono text-[11px] text-[#6f7a6c]">
          {busy ? "engines + one model call" : "press analyze for a read"}
        </span>
      </span>
    </div>
  );
}
