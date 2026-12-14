import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatPrice(value: number | null | undefined, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return value.toLocaleString("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function formatPct(value: number | null | undefined, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toFixed(digits)}%`;
}

export function formatCompact(value: number | null | undefined) {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 }).format(value);
}

export function formatTime(value: string | number | null | undefined) {
  if (value === null || value === undefined) return "—";
  // API timestamps are epoch seconds; strings are ISO.
  const d = typeof value === "number" ? new Date(value * 1000) : new Date(value);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit", hour12: false });
}

export function relativeTime(value: string | number | null | undefined) {
  if (value === null || value === undefined) return "—";
  const then =
    typeof value === "number"
      ? value > 1_000_000_000_000
        ? value
        : value * 1000
      : new Date(value).getTime();
  if (Number.isNaN(then)) return "—";
  const diff = Date.now() - then;
  const mins = Math.round(diff / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.round(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.round(hrs / 24)}d ago`;
}

export function toneForValue(value: number | null | undefined) {
  if (value === null || value === undefined || value === 0) return "text-ink-300";
  return value > 0 ? "text-bull-500" : "text-bear-500";
}

export type BadgeTone = "neutral" | "jade" | "bull" | "bear" | "warn" | "info" | "violet";

/** Maps a signal lifecycle state to its badge tone. */
export function stateTone(state: string): BadgeTone {
  switch (state.toUpperCase()) {
    case "CONFIRMED":
      return "jade";
    case "EARLY":
      return "info";
    case "COMPLETED":
      return "violet";
    case "INVALIDATED":
      return "bear";
    case "EXPIRED":
      return "warn";
    default:
      return "neutral";
  }
}

/** Probability-free rule agreement label — never presented as a chance. */
export function agreementLabel(confidence: number | null): string {
  if (confidence === null) return "—";
  return `${Math.round(confidence * 100)}% rules`;
}
