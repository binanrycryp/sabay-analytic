"use client";

import { cn, formatPrice } from "@/lib/utils";
import { Badge, CopyButton } from "@/components/app/ui";
import type { Card } from "@/lib/desk-constants";
import { ArrowDownRight, ArrowUpRight, Clock, ShieldAlert, Target } from "lucide-react";

const digitsFor = (symbol: string) => (symbol === "EURUSD" || symbol === "GBPUSD" ? 5 : symbol === "NAS100" ? 1 : 2);

export function PriceCard({
  card,
  onSimulate,
  simulated,
  compact,
}: {
  card: Card;
  onSimulate?: () => void;
  simulated?: "live" | "still" | "used" | null;
  compact?: boolean;
}) {
  const d = digitsFor(card.symbol);
  const isBuy = card.direction === "BUY";
  const kindLabel =
    card.kind === "TRADE_NOW"
      ? "TRADE NOW"
      : card.kind === "RESTING"
        ? "PLAN · Resting order"
        : card.kind === "ANALYZER"
          ? "ANALYZER"
          : "PLAN";

  return (
    <article
      className={cn(
        "relative overflow-hidden rounded-xl border bg-gradient-to-b from-white/[0.03] to-transparent",
        isBuy ? "border-bull-500/25" : "border-[#f6465d]/24",
      )}
    >
      <div
        aria-hidden
        className={cn(
          "absolute inset-x-0 top-0 h-px",
          isBuy ? "bg-[#0ecb81]/50" : "bg-[#f6465d]/50",
        )}
      />

      <header className="flex flex-wrap items-start justify-between gap-3 border-b border-[#f2f5f9]/[0.08] px-4 py-3">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-display text-[16px] font-semibold text-[#f2f5f9]">{card.symbol}</span>
            <span className="font-mono text-[13px] tracking-[0.1em] text-[#8d99a6] uppercase">{card.timeframe}</span>
            <Badge tone={isBuy ? "bull" : "bear"}>
              {isBuy ? <ArrowUpRight className="h-2.5 w-2.5" /> : <ArrowDownRight className="h-2.5 w-2.5" />}
              {card.direction}
            </Badge>
          </div>
          <p className="mt-1 font-mono text-[13px] tracking-[0.1em] text-[#8d99a6] uppercase">
            {card.session} · {card.playbook} · {card.ageSeconds}s ago
          </p>
        </div>
        <div className="text-right">
          <Badge tone={card.kind === "TRADE_NOW" ? "jade" : "warn"}>{kindLabel}</Badge>
          <p className="mt-1 font-mono text-[12px] tracking-[0.1em] text-[#7c8794] uppercase">
            {card.factors.met} of {card.factors.total} factors · not a probability
          </p>
        </div>
      </header>

      <div className="grid grid-cols-2 gap-px bg-[#f2f5f9]/[0.03] sm:grid-cols-4">
        {[
          { label: "Entry", value: card.entryZone ? `${formatPrice(card.entryZone[0], d)}–${formatPrice(card.entryZone[1], d)}` : formatPrice(card.entry, d) },
          { label: "Stop loss", value: formatPrice(card.stop, d), tone: "bear" },
          { label: "TP1", value: formatPrice(card.tp1, d), tone: "bull" },
          { label: "TP2", value: formatPrice(card.tp2, d), tone: "bull" },
        ].map((cell) => (
          <div key={cell.label} className="bg-[#141a26] px-4 py-2.5">
            <p className="font-mono text-[12px] tracking-[0.14em] text-[#7c8794] uppercase">{cell.label}</p>
            <p
              className={cn(
                "mt-1 font-mono text-[15px] tabular-nums",
                cell.tone === "bull" ? "text-[#0ecb81]" : cell.tone === "bear" ? "text-[#f6465d]" : "text-[#f2f5f9]",
              )}
            >
              {cell.value}
            </p>
          </div>
        ))}
      </div>

      <div className="space-y-2 px-4 py-3 text-[14px] text-[#b3bbaf]">
        <div className="flex items-start gap-2">
          <Target className="mt-[2px] h-3.5 w-3.5 shrink-0 text-[#f5c542]" />
          <span>
            <span className="text-[#8d99a6]">Reward / Risk</span>{" "}
            <span className="font-mono text-[#f2f5f9]">1:{card.rr}</span> to TP2
          </span>
        </div>
        {card.kind !== "TRADE_NOW" ? (
          <>
            <div className="flex items-start gap-2">
              <Clock className="mt-[2px] h-3.5 w-3.5 shrink-0 text-[#ff9f43]" />
              <span>
                <span className="text-[#8d99a6]">Valid until</span> {card.validUntil}
              </span>
            </div>
            <div className="flex items-start gap-2">
              <ShieldAlert className="mt-[2px] h-3.5 w-3.5 shrink-0 text-[#f6465d]" />
              <span>
                <span className="text-[#8d99a6]">Cancelled if</span> {card.cancelIf}
              </span>
            </div>
            <p className="rounded-md border border-warn-400/25 bg-warn-400/[0.07] px-2.5 py-1.5 font-mono text-[12px] tracking-[0.1em] text-[#ff9f43] uppercase">
              {card.kind === "RESTING" ? "Resting order · wait for price to come to entry" : "A plan, not a live trade · do not enter yet"}
            </p>
          </>
        ) : (
          <p className="rounded-md border border-bull-500/25 bg-[#0ecb81]/[0.07] px-2.5 py-1.5 font-mono text-[12px] tracking-[0.1em] text-[#0ecb81] uppercase">
            Price is at entry · verify spread with your broker
          </p>
        )}
      </div>

      {card.cautions.length > 0 ? (
        <div className="border-t border-[#f2f5f9]/[0.08] px-4 py-2.5">
          <p className="font-mono text-[12px] tracking-[0.14em] text-[#8d99a6] uppercase">
            {card.cautions.length} caution{card.cautions.length > 1 ? "s" : ""}
          </p>
          <ul className="mt-1.5 space-y-1">
            {card.cautions.slice(0, compact ? 2 : 4).map((c) => (
              <li key={c} className="flex gap-1.5 text-[14px] leading-relaxed text-[#ff9f43]/90">
                <span aria-hidden>•</span>
                {c}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {!compact ? (
        <div className="border-t border-[#f2f5f9]/[0.08] px-4 py-2.5">
          <p className="font-mono text-[12px] tracking-[0.14em] text-[#8d99a6] uppercase">Desk read</p>
          <p className="mt-1 text-[14px] leading-relaxed text-[#b3bbaf]">{card.reasoning}</p>
          <p className="mt-1.5 text-[14px] leading-relaxed text-[#8d99a6]">{card.structure}</p>
        </div>
      ) : null}

      <footer className="flex flex-wrap items-center gap-2 border-t border-[#f2f5f9]/[0.08] px-4 py-2.5">
        {onSimulate ? (
          <button
            type="button"
            onClick={onSimulate}
            className="rounded-md border border-[#f0b90b]/40 bg-[#f0b90b]/10 px-2.5 py-1 font-mono text-[12px] tracking-[0.1em] text-[#f5c542] uppercase transition-colors hover:bg-[#f2f5f9]/20"
          >
            Simulate price reaching level
          </button>
        ) : null}
        <CopyButton text={`${card.symbol} ${card.timeframe} ${card.direction} entry ${card.entry} SL ${card.stop} TP1 ${card.tp1} TP2 ${card.tp2}`} label="Copy card" />
        {simulated ? (
          <span
            className={cn(
              "ml-auto font-mono text-[12px] tracking-[0.1em] uppercase",
              simulated === "live" ? "text-jade-300" : simulated === "used" ? "text-[#ff9f43]" : "text-[#9aa6b5]",
            )}
          >
            {simulated === "live"
              ? "Re-check: is now live → open TRADE NOW"
              : simulated === "still"
                ? "Re-check: still a plan, not a trade"
                : "Re-check: today's automatic re-checks are used up"}
          </span>
        ) : null}
      </footer>
    </article>
  );
}
