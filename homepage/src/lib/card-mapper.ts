/**
 * Adapter between the desk API card shape and the local view model.
 *
 * Kept in one place because three screens render cards (terminal, best setup,
 * chart analyzer) and every one of them must map the API shape identically.
 */

import type { Card as ApiCard } from "@/lib/desk-api";
import type { Card as ViewCard } from "@/lib/desk-constants";

export function toViewCard(input: ApiCard): ViewCard {
  return {
    id: input.id,
    symbol: input.symbol,
    timeframe: input.timeframe,
    kind: input.kind === "TRADE_NOW" ? "TRADE_NOW" : input.kind === "RESTING" ? "RESTING" : "PLAN",
    direction: input.direction,
    entry: input.entry,
    entryZone: input.entry_zone ?? undefined,
    stop: input.stop,
    tp1: input.tp1,
    tp2: input.tp2,
    rr: input.rr,
    validUntil: input.valid_until_label,
    cancelIf: input.cancel_if,
    alertAt: input.alert_at,
    fresh: !input.cached,
    factors: input.factors,
    conviction: input.conviction as ViewCard["conviction"],
    cautions: input.cautions,
    session: input.session,
    playbook: input.playbook,
    ageSeconds: 0,
    structure: input.structure,
    smartMoney: input.smart_money,
    reasoning: input.reasoning,
  };
}

/** Chart levels for a card: entry, stop and both targets. */
export function levelsForCard(card: ViewCard | null) {
  if (!card) return [];
  return [
    { price: card.entry, label: "entry", tone: "entry" as const },
    { price: card.stop, label: "stop", tone: "stop" as const },
    { price: card.tp1, label: "tp1", tone: "tp" as const },
    { price: card.tp2, label: "tp2", tone: "tp" as const },
  ];
}
