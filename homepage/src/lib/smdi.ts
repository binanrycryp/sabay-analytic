"use client";

/**
 * SMDI (streaming market data) client.
 *
 * The desk now reads real bars from `/api/v1/market-data/*` — the same service
 * the candle builders, the history cache and the WebSocket gateway use. That
 * means the chart, the analyst and the engines can no longer disagree about
 * what a bar is.
 *
 * The rule from the backend carries over unchanged: a status is never upgraded.
 * If the gateway says `PARTIAL` (Alpaca free plan is IEX only) or `DELAYED`, the
 * chip in the UI says exactly that instead of implying a consolidated tape.
 */

export type SmdiStatus = "LIVE" | "DELAYED" | "STALE" | "OFFLINE" | "UNAVAILABLE" | "PARTIAL";

export type SmdiCandle = {
  /** Open time, epoch milliseconds. */
  t: number;
  o: number;
  h: number;
  l: number;
  c: number;
  /** Trade volume when the venue reports it; `null` when it does not. */
  v: number | null;
};

export type SmdiSeries = {
  symbol: string;
  provider: string;
  timeframe: string;
  status: SmdiStatus;
  entitlement: SmdiStatus;
  cached: boolean;
  count: number;
  gaps: { after_ts: number; before_ts: number }[];
  notes: string[];
  candles: SmdiCandle[];
};

export type SmdiFailure = { code: string; message: string };

export type SmdiResult =
  | { ok: true; series: SmdiSeries }
  | { ok: false; failure: SmdiFailure };

/** Display rules per provider entitlement, written once so no page improvises. */
export type FeedTone = "live" | "partial" | "delayed" | "stale" | "down";

export type FeedBadge = {
  tone: FeedTone;
  label: string;
  title: string;
};

// Short on purpose: these sit in a 120px card chip beside a price. The full
// venue name lives in the tooltip, so the chip keeps the readable word.
const PROVIDER_LABEL: Record<string, string> = {
  binance: "Binance",
  alpaca: "Alpaca",
  twelvedata: "Twelve",
  biquote: "BiQuote",
  yahoo: "Yahoo",
};

export function describeFeed(series: SmdiSeries | null, failure?: SmdiFailure | null): FeedBadge {
  if (!series) {
    const message = failure?.message ?? "market data unavailable";
    const tone: FeedTone = failure?.code === "no_provider" ? "down" : "down";
    return {
      tone,
      label: failure?.code === "no_provider" ? "no provider" : "unavailable",
      title: message,
    };
  }

  const venue = PROVIDER_LABEL[series.provider] ?? series.provider;
  const gaps = series.gaps.length;
  const note = series.notes.find((n) => n && n.length > 0) ?? "";

  switch (series.status) {
    case "LIVE":
      return {
        tone: "live",
        label: `${venue} · live`,
        title: `Real bars from ${venue}.${gaps ? ` ${gaps} gap(s) reported, none filled.` : ""}`,
      };
    case "PARTIAL":
      return {
        tone: "partial",
        label: `${venue} · partial`,
        title:
          series.provider === "alpaca"
            ? "Alpaca free plan covers IEX only — a minority of US volume, not the consolidated tape."
            : [note, gaps ? `${gaps} gap(s) reported.` : ""].filter(Boolean).join(" "),
      };
    case "DELAYED":
      return { tone: "delayed", label: `${venue} · delayed`, title: note || "This feed is delayed, not real time." };
    case "STALE":
      return { tone: "stale", label: `${venue} · stale`, title: note || "No events arrived recently; the last bars are old." };
    default:
      return {
        tone: "down",
        label: `${venue} · ${series.status.toLowerCase()}`,
        title: note || "The provider is not streaming right now.",
      };
  }
}

const BADGE_CLASS: Record<FeedTone, string> = {
  live: "border-[#35c79a]/28 bg-[#35c79a]/10 text-[#35c79a]",
  partial: "border-[#d9be86]/30 bg-[#d9be86]/10 text-[#e0c793]",
  delayed: "border-[#8f6414]/30 bg-[#8f6414]/10 text-[#f0b45c]",
  stale: "border-[#8f6414]/30 bg-[#8f6414]/10 text-[#f0b45c]",
  down: "border-[#f0656f]/30 bg-[#f0656f]/10 text-[#f0656f]",
};

export function badgeClass(tone: FeedTone): string {
  return BADGE_CLASS[tone];
}

type Envelope<T> = { ok: true; data: T } | { ok: false; error: SmdiFailure };

function failure(code: string, message: string): { ok: false; failure: SmdiFailure } {
  return { ok: false, failure: { code, message } };
}

/** Coerce the wire's Decimal-as-string into a number, or `null` if unusable. */
function num(value: unknown): number | null {
  if (typeof value === "number") return Number.isFinite(value) ? value : null;
  if (typeof value === "string" && value.trim() !== "") {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}

export async function fetchSmdiCandles(
  symbol: string,
  timeframe: string,
  limit = 200,
  signal?: AbortSignal,
): Promise<SmdiResult> {
  try {
    const params = new URLSearchParams({ symbol, timeframe, limit: String(limit) });
    const response = await fetch(`/api/desk/market-data/candles?${params.toString()}`, {
      cache: "no-store",
      signal,
    });
    const body = (await response.json()) as Envelope<SmdiSeries>;
    if (!body.ok) return failure(body.error?.code ?? "error", body.error?.message ?? "market data request failed");

    const rows = (body.data.candles ?? [])
      .map((row) => {
        const o = num(row.o);
        const h = num(row.h);
        const l = num(row.l);
        const c = num(row.c);
        if (o === null || h === null || l === null || c === null) return null;
        return { t: Number(row.t), o, h, l, c, v: num(row.v) };
      })
      .filter((row): row is SmdiCandle => row !== null)
      .sort((a, b) => a.t - b.t);

    if (rows.length === 0) return failure("empty", "the provider returned no closed bars for this window");

    return { ok: true, series: { ...body.data, candles: rows } };
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") return failure("aborted", "request timed out");
    return failure("network", error instanceof Error ? error.message : "market data unreachable");
  }
}

// ── Quotes ───────────────────────────────────────────────────────────────────
// A price only exists when a closed bar exists. `price: null` is a real answer
// and must be rendered as missing, never as zero.

export type SmdiQuote = {
  symbol: string;
  price: number | null;
  ts: number | null;
  provider: string | null;
  status: SmdiStatus;
  entitlement: SmdiStatus | null;
  stream: SmdiStatus | null;
  timeframe?: string;
  detail?: string | null;
  providers?: string[];
};

export type SmdiQuoteRow = SmdiQuote & { badge: FeedBadge };

function badgeFor(quote: SmdiQuote): FeedBadge {
  if (quote.price === null || !quote.provider) {
    return {
      tone: "down",
      label: "no bars",
      title: quote.detail ?? "No configured provider returned a closed bar for this symbol.",
    };
  }
  return describeFeed({
    symbol: quote.symbol,
    provider: quote.provider,
    timeframe: quote.timeframe ?? "1m",
    status: quote.status,
    entitlement: quote.entitlement ?? quote.status,
    cached: false,
    count: 1,
    gaps: [],
    notes: quote.detail ? [quote.detail] : [],
    candles: [],
  });
}

export async function fetchSmdiQuotes(symbols: string[], signal?: AbortSignal): Promise<SmdiQuoteRow[] | null> {
  if (symbols.length === 0) return [];
  try {
    const params = new URLSearchParams({ symbols: symbols.join(",") });
    const response = await fetch(`/api/desk/market-data/quotes?${params.toString()}`, {
      cache: "no-store",
      signal,
    });
    const body = (await response.json()) as Envelope<{ quotes: SmdiQuote[] }>;
    if (!body.ok) return null;
    return (body.data.quotes ?? []).map((quote) => ({ ...quote, badge: badgeFor(quote) }));
  } catch {
    return null;
  }
}

/** Provider-level truth for the status strip: who is connected, who is not. */
export type ProviderRow = {
  provider: string;
  display_name: string;
  enabled: boolean;
  secrets_present: boolean;
  disabled_reason: string | null;
  status: { status: SmdiStatus; detail: string; connected: boolean };
  entitlement: { default_status: SmdiStatus; note: string };
};

export async function fetchProviders(signal?: AbortSignal): Promise<ProviderRow[] | null> {
  try {
    const response = await fetch("/api/desk/market-data/providers", { cache: "no-store", signal });
    const body = (await response.json()) as Envelope<{
      providers: (Omit<ProviderRow, "secrets_present"> & { credentials_present: boolean })[];
    }>;
    if (!body.ok) return null;
    return (body.data.providers ?? []).map((row) => ({ ...row, secrets_present: row.credentials_present }));
  } catch {
    return null;
  }
}

/** Human age of a bar timestamp, for the freshness line under a chart. */
export function ageLabel(ts: number | null | undefined, now = Date.now()): string {
  if (!ts || !Number.isFinite(ts)) return "no bar";
  const seconds = Math.max(0, Math.round((now - ts) / 1000));
  if (seconds < 90) return `${seconds}s ago`;
  if (seconds < 5400) return `${Math.round(seconds / 60)}m ago`;
  if (seconds < 172800) return `${Math.round(seconds / 3600)}h ago`;
  return `${Math.round(seconds / 86400)}d ago`;
}

/** UTC clock label, so a provider timestamp is never ambiguous. */
export function utcClock(ts: number | null | undefined): string {
  if (!ts || !Number.isFinite(ts)) return "—";
  return `${new Date(ts).toISOString().slice(11, 16)} UTC`;
}
