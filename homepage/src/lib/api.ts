/**
 * Types mirror the FastAPI contract exactly. The API serialises with a
 * camelCase alias generator, so field names here are camelCase on the wire.
 *
 * Auth: the API expects `Authorization: Bearer <jwt>`. The token lives in an
 * httpOnly cookie, so it is read here via the browser cookie jar only when it
 * is not httpOnly (server-rendered requests pass it explicitly).
 */

/**
 * All browser calls go through the same-origin rewrite at `/api/desk/*`, which
 * forwards them to the FastAPI service. Same-origin keeps the HttpOnly session
 * cookie first-party: the browser sends it and the rewrite passes it on, so no
 * token ever has to touch client JavaScript.
 */
export const API_BASE = "/api/desk";

/** Fired when the proxy reports the session cannot be recovered. */
export const SESSION_EXPIRED_EVENT = "spt:session-expired";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly detail?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

function messageFromDetail(detail: unknown, status: number): string {
  if (typeof detail === "object" && detail !== null) {
    const d = detail as { detail?: unknown; message?: unknown; code?: unknown };
    // The API wraps errors as { detail: { code, message } } or { code, detail }.
    const inner = d.detail ?? d.message;
    if (typeof inner === "string") return inner;
    if (typeof inner === "object" && inner !== null && "message" in inner) {
      return String((inner as { message: unknown }).message);
    }
  }
  if (typeof detail === "string" && detail.trim()) return detail;
  if (status === 401) return "Your session expired. Sign in to continue.";
  if (status === 403) return "Your plan does not include this feature.";
  return `Request failed (${status})`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  // Callers pass API paths like "/api/v1/market/symbols"; the proxy adds that
  // prefix itself, so strip it to keep one convention everywhere.
  const clean = path.replace(/^\/api\/v1/, "");
  const res = await fetch(`${API_BASE}${clean}`, {
    ...init,
    headers: {
      Accept: "application/json",
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...init?.headers,
    },
  });

  if (!res.ok) {
    let detail: unknown;
    try {
      detail = await res.json();
    } catch {
      detail = await res.text().catch(() => undefined);
    }

    // A dead session is not a data error the user can retry away: raise a
    // session event that <SessionGuard /> turns into a router navigation to
    // sign-in, preserving where they were. A business-rule 401 keeps its
    // inline message.
    const code = (detail as { code?: string } | undefined)?.code;
    if (
      res.status === 401 &&
      (code === "session_expired" || code === "not_signed_in") &&
      typeof window !== "undefined" &&
      !window.location.pathname.startsWith("/login")
    ) {
      const next = window.location.pathname + window.location.search;
      window.dispatchEvent(new CustomEvent(SESSION_EXPIRED_EVENT, { detail: { next } }));
    }

    throw new ApiError(messageFromDetail(detail, res.status), res.status, detail);
  }

  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const api = {
  get: <T>(path: string, init?: RequestInit) => request<T>(path, { ...init, method: "GET" }),
  post: <T>(path: string, body?: unknown, init?: RequestInit) =>
    request<T>(path, {
      ...init,
      method: "POST",
      body: body === undefined ? undefined : JSON.stringify(body),
    }),
  put: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PUT", body: body === undefined ? undefined : JSON.stringify(body) }),
  patch: <T>(path: string, body?: unknown) =>
    request<T>(path, {
      method: "PATCH",
      body: body === undefined ? undefined : JSON.stringify(body),
    }),
  del: <T>(path: string) => request<T>(path, { method: "DELETE" }),
};

/* ---------- market ---------- */

export type Instrument = {
  symbol: string;
  name: string;
  assetClass: string;
  exchange: string;
  precision: number;
  tickSize: number;
  description: string;
};

export type Candle = {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
};

export type MarketSnapshot = {
  symbol: string;
  timeframe: string;
  price: number;
  change: number;
  changePct: number;
  high: number;
  low: number;
  volume: number;
  atr: number;
  sentiment: number;
  bias: "bullish" | "bearish" | "neutral";
  regime: "trending" | "ranging" | "expansion" | "contraction";
  volatility: "low" | "normal" | "elevated" | "high";
  updatedAt: number;
};

/* ---------- signals ---------- */

export type LifecycleState =
  | "early"
  | "confirmed"
  | "completed"
  | "expired"
  | "invalidated"
  | "EARLY"
  | "CONFIRMED"
  | "COMPLETED"
  | "EXPIRED"
  | "INVALIDATED";

export type Signal = {
  id: string;
  setupKey: string | null;
  symbol: string;
  timeframe: string;
  direction: "buy" | "sell";
  plan: string;
  strategyId: string | null;
  strategyName: string | null;
  strategyVersion: string | null;
  state: LifecycleState;
  detectedAt: number;
  sourceBarTime: number | null;
  entry: number | null;
  stop: number | null;
  targets: number[];
  riskReward: number | null;
  confidence: number | null;
  explanation: string[];
  invalidationConditions: string[];
  expiresAt: number | null;
  lastUpdateAt: number;
  outcomeR: number | null;
};

/* ---------- account ---------- */

export type Plan = {
  id: "free" | "plus" | "pro";
  name: string;
  monthlyPriceCents: number;
  limits: Record<string, number | null>;
};

export type CurrentUser = {
  id: string;
  name: string;
  email: string;
  emailVerified: boolean;
  role: "member" | "admin";
  plan: Plan;
  suspended: boolean;
  joinedAt: string;
};

/* ---------- news ---------- */

export type NewsOrigin = "policy" | "google" | "x";

export type NewsItem = {
  id: string;
  source: string;
  title: string;
  excerpt: string;
  url: string;
  category: string;
  publishedAt: number;
  symbols: string[];
  /** `policy` = official central-bank feed, `google` = Google News RSS,
   *  `x` = official X recent-search API. */
  origin?: NewsOrigin;
  /** NFP / CPI / PPI / FOMC when the headline clearly maps to a tracked event. */
  event?: string | null;
  hot?: boolean;
  breaking?: boolean;
  /** Deterministic discovery score, not a trade confidence. */
  score?: number;
  coverage?: number;
};

export type NewsSource = {
  provider: NewsOrigin;
  configured: boolean;
  reachable: boolean;
  lastError?: string | null;
  itemCount?: number;
};

export type NewsResearch = {
  generatedAt: number;
  event: string | null;
  symbol: string | null;
  items: NewsItem[];
  calendar: CalendarEvent[];
  sources: NewsSource[];
  hotCount: number;
  breakingCount: number;
};

export type NewsBriefItem = NewsItem & {
  titleKm: string;
  excerptKm: string;
  /** True only when the model returned Khmer for this id. */
  translated: boolean;
};

export type NewsBrief = {
  generatedAt: number;
  symbol: string | null;
  event: string | null;
  bias: AIBias;
  confidence: number;
  headlineEn: string;
  headlineKm: string;
  summaryEn: string;
  summaryKm: string;
  impactEn: string;
  impactKm: string;
  driversEn: string[];
  driversKm: string[];
  risksEn: string[];
  risksKm: string[];
  items: NewsBriefItem[];
  calendar: CalendarEvent[];
  sources: NewsSource[];
  hotCount: number;
  breakingCount: number;
  /** False when no model produced a synthesis; the packet is still real. */
  analysisAvailable: boolean;
  fallbackUsed: boolean;
  provider: string | null;
  model: string | null;
  cached: boolean;
  disclaimer: string;
};

/** A high- or medium-impact release from the economic calendar. */
export type CalendarEvent = {
  id: string;
  title: string;
  currency: string;
  impact: "High" | "Medium";
  forecast: string;
  previous: string;
  /** Epoch milliseconds, UTC. */
  startsAt: number;
  symbols: string[];
};

/** Trading session state for one asset class, derived from the clock. */
export type SessionState = "open" | "opening" | "closed";

export type MarketSession = {
  assetClass: string;
  state: SessionState;
  asOf: number;
  /** Epoch ms when a closed market reopens; null while open. */
  reopensAt: number | null;
  timezone: string;
};

/* ---------- strategies ---------- */

export type Strategy = {
  id: string;
  name: string;
  category: string;
  tier: string;
  version: string;
  tagline: string;
  timeframes: string[];
  surfaced: boolean;
};

export type StrategyCatalog = {
  plan: string;
  signalLimit: number;
  total: number;
  strategies: Strategy[];
};

/* ---------- backtests ---------- */

export type BacktestStats = {
  trades: number;
  wins: number;
  losses: number;
  winRate: number;
  avgR: number;
  expectancy: number;
  profitFactor: number;
  maxDrawdown: number;
  netR: number;
  netProfit: number;
  returnPercent: number;
  maxDrawdownPercent: number;
  consecutiveWins: number;
  consecutiveLosses: number;
};

export type EquityPoint = {
  time: number;
  value: number;
  balance: number | null;
  drawdown: number;
};

export type Backtest = {
  id: string;
  strategyId: string;
  strategyName: string;
  symbol: string;
  timeframe: string;
  bars: number;
  stats: BacktestStats;
  equity: EquityPoint[];
  ranAt: number;
  strategyVersion: string | null;
  risk: "low" | "medium" | "high" | null;
  style: "scalper" | "intraday" | "swing" | null;
};

/* ---------- watchlists & alerts ---------- */

export type Watchlist = {
  id: string;
  name: string;
  symbols: string[];
  createdAt: string;
  updatedAt: string;
};

export type Alert = {
  id: string;
  symbol: string;
  direction: "above" | "below";
  price: number;
  note: string;
  status: "active" | "paused" | "triggered";
  createdAt: string;
  triggeredAt: string | null;
  triggeredPrice: number | null;
};

/* ---------- analysis ---------- */

export type TrendState = {
  direction: string;
  strength?: number | null;
  note?: string | null;
  [k: string]: unknown;
};

export type AnalysisLevel = {
  price: number;
  strength?: number | null;
  kind?: string | null;
  [k: string]: unknown;
};

export type AnalysisZone = {
  low?: number | null;
  high?: number | null;
  kind?: string | null;
  direction?: string | null;
  [k: string]: unknown;
};

export type AnalysisBundle = {
  symbol: string;
  timeframe: string;
  price: number;
  trend: TrendState;
  structureEvents: { kind?: string; direction?: string | null; price?: number | null }[];
  swings: { price?: number; kind?: string }[];
  supports: AnalysisLevel[];
  resistances: AnalysisLevel[];
  equalLevels: unknown[];
  fvgs: AnalysisZone[];
  orderBlocks: AnalysisZone[];
  sweeps: { direction?: string; price?: number | null }[];
  patterns: { name?: string; direction?: string | null }[];
  breakouts: { direction?: string; price?: number | null }[];
  mtf: Record<string, unknown>;
  guide?: string | null;
  summary: string[];
  generatedAt: number;
  causal: boolean;
};

/* ---------- analysis (structure read) ---------- */

export type Timeframe = "1m" | "5m" | "15m" | "30m" | "1h" | "4h" | "1d";

export const TIMEFRAMES: readonly Timeframe[] = ["1m", "5m", "15m", "30m", "1h", "4h", "1d"];

export type TrendRead = {
  direction: "bullish" | "bearish" | "sideways";
  structure: string;
  strength: number;
  emaFast: number;
  emaSlow: number;
  emaLong: number;
  lastHigh: number;
  lastLow: number;
  confirmedAt: number;
  valid: boolean;
  invalidation: string;
};

export type StructureZone = {
  kind: string;
  low: number;
  high: number;
  direction: "bullish" | "bearish";
  label: string;
  createdAt: number;
  confirmedAt: number;
  mitigated: boolean;
  invalidation: string;
  valid: boolean;
};

export type SwingPoint = {
  index: number;
  time: number;
  price: number;
  kind: "high" | "low";
  confirmedAt: number;
  direction: "bullish" | "bearish";
  valid: boolean;
  invalidation: string;
};

export type StructureEvent = {
  kind: string;
  direction: "bullish" | "bearish";
  time: number;
  confirmedAt: number;
  price: number;
  brokenSwingTime: number;
  note: string;
};

export type MultiTimeframe = {
  alignment: number;
  bias: "bullish" | "bearish" | "neutral";
  dominantTimeframe: string;
  note: string;
};

export type Analysis = {
  symbol: string;
  timeframe: string;
  price: number;
  trend: TrendRead;
  structureEvents: StructureEvent[];
  swings: SwingPoint[];
  supports: AnalysisLevel[];
  resistances: AnalysisLevel[];
  equalLevels: AnalysisLevel[];
  fvgs: StructureZone[];
  orderBlocks: StructureZone[];
  premium: StructureZone;
  discount: StructureZone;
  equilibrium: number;
  sweeps: StructureZone[];
  patterns: Record<string, unknown>[];
  breakouts: Record<string, unknown>[];
  mtf: MultiTimeframe;
  summary: string[];
  generatedAt: number;
  causal: boolean;
};

export type SignalCard = {
  id: string;
  symbol: string;
  timeframe: string;
  direction: "buy" | "sell";
  strategyId: string | null;
  strategyName: string | null;
  state: string;
  confidence: number;
  /** Engine blend score; higher means more strategies agreed. */
  confluence?: number;
  entry: number;
  stop: number;
  target: number;
  /** Full target ladder, strongest first. */
  targets?: number[];
  rr: number;
  reasons: string[];
  narrative: string;
  invalidation: string;
};

/**
 * A setup as the scan returns it (`SignalLifecycleOut`).
 *
 * Distinct from `SignalCard`, and every numeric field is nullable: a lifecycle
 * record can exist before an entry is resolved, so the panel must never assume
 * `entry`/`stop`/`riskReward` are present. Note `riskReward`, not `rr` — the
 * lifecycle schema renames it.
 */
/** A recorded signal, from GET /api/v1/signals/chart — history to draw on the chart. */
export type ChartSignal = {
  id: string;
  symbol: string;
  timeframe: string;
  direction: "buy" | "sell";
  plan: string;
  /** Lifecycle state: `early`/`confirmed` are live, the rest are resolved. */
  state: string;
  strategyId: string | null;
  strategyName: string | null;
  confidence: number | null;
  entry: number | null;
  stop: number | null;
  targets: number[];
  riskReward: number | null;
  /** Epoch seconds of the bar the strategy evaluated. */
  barTime: number | null;
  detectedAt: number;
  entryTiming: string | null;
  limitPrice: number | null;
};

export type ScanSignal = {
  id: string;
  symbol: string;
  timeframe: string;
  direction: "buy" | "sell";
  strategyId: string | null;
  strategyName: string | null;
  state: string;
  entry: number | null;
  stop: number | null;
  targets: number[];
  riskReward: number | null;
  confidence: number | null;
  explanation: string[];
  invalidationConditions: string[];
  expiresAt: number | null;
};

/** Response of POST /api/v1/signals/scan — the strategy engine's own answer. */
export type ScanResult = {
  plan: string;
  limit: number;
  shown: number;
  withheld: number;
  duplicates: number;
  scanned: number;
  threshold: number;
  signals: ScanSignal[];
  /** Setups that were found but had already expired or been invalidated. */
  waits?: ScanSignal[];
  generatedAt: number;
  /**
   * The model panel's answer, when the scan asked it to review the setup.
   * `null` means no panel ran — no provider, a spent budget, or no setup to
   * review. The engine's answer is published either way.
   */
  ai?: AIDebate | null;
  /** How many engine setups the panel refused on this scan. */
  aiVetoed?: number;
  /** What the panel did in one line, including why it stood down. */
  aiNote?: string;
  aiReasons?: string[];
};

/* ---------- chart scanner (image → deterministic read) ---------- */

/** Normalised OHLC bar, 0..1 with 1 = top of the plot area. */
export type ScanBarInput = { o: number; h: number; l: number; c: number };

export type ChartScanRequest = {
  symbol: string;
  timeframe: Timeframe;
  series: ScanBarInput[];
  image: {
    width: number;
    height: number;
    bullColor: string;
    bearColor: string;
    columns: number;
  };
  note?: string;
};

export type ChartScanPlan = {
  direction: "buy" | "sell" | "none";
  entry: number | null;
  stop: number | null;
  targets: number[];
  /** The furthest continuation price — where the plan expects the move to run. */
  continuation: number | null;
  rr: number | null;
  riskPct: number | null;
  anchored: boolean;
  entryNote: string;
  atrUnits: number;
  risk: AnalyzerRisk;
  style: AnalyzerStyle;
};

export type AnalyzerRisk = "low" | "medium" | "high";
export type AnalyzerStyle = "scalper" | "intraday" | "swing";

export type ChartScanVerdict = "buy" | "sell" | "no_trade";

export type ScanUsage = {
  usedToday: number;
  dailyLimit: number | null;
  remaining: number | null;
};

export type ChartScanResult = {
  id: string;
  symbol: string;
  timeframe: Timeframe;
  verdict: ChartScanVerdict;
  /** strong / qualified / caution — the side is always present. */
  strength: "strong" | "qualified" | "caution";
  /** How the side was earned: engine_qualified (full gate), engine_degraded
   *  (survived the no-threshold pass) or structure_fallback (no setup fired). */
  signalSource?: "engine_qualified" | "engine_degraded" | "structure_fallback" | null;
  risk: AnalyzerRisk;
  style: AnalyzerStyle;
  engine: string;
  confidence: number;
  headline: string;
  setupId: string;
  /** The engine leaves this null on the live analyze response; `headline`
   *  always carries the readable name. */
  setupName: string | null;
  runnerUp: Record<string, unknown> | null;
  checks: { label: string; passed: boolean }[];
  reasons: string[];
  noTradeReasons: string[];
  patterns: { name: string; direction: string; note: string }[];
  plan: ChartScanPlan;
  structure: {
    trend: string;
    swingHigh: number;
    swingLow: number;
    compression: number;
    notes: string[];
  };
  bars: number;
  anchorPrice: number | null;
  candles: ScanBarInput[];
  source: string;
  scans: number;
  createdAt: string | null;
  usage?: ScanUsage | null;
  consensus?: ChartConsensus | null;
  /** A scheduled release near this instrument, when the calendar covers it.
   *  `level: "clear"` means nothing tracked sits inside the caution window. */
  newsCaution?: ScanNewsCaution | null;
};

export type ScanNewsCaution = {
  level: "clear" | "elevated" | "blackout";
  event: string | null;
  impact: string | null;
  minutes: number | null;
  reason: string;
  confidenceCap: number | null;
};

/* ---------- all-model consensus over a chart scan ---------- */

export type ConsensusReader = {
  provider: AIProviderId;
  providerLabel: string;
  model: string;
  modelKey: string;
  label: string;
  ok: boolean;
  kind: string;
  latencyMs: number;
  bias: AIBias;
  confidence: number;
  action: AIAction;
  stance: "support" | "oppose" | "neutral";
  summary: string;
  reasons: string[];
  risk: string;
  retried: boolean;
};

export type ChartConsensus = {
  available: boolean;
  published: boolean;
  action: AIAction;
  confidence: number;
  agreement: "agrees" | "disagrees" | "split" | "neutral";
  vetoed: boolean;
  vetoReasons: string[];
  tally: {
    readers: number;
    successful: number;
    buy: number;
    sell: number;
    wait: number;
    support: number;
    oppose: number;
    neutral: number;
  };
  readers: ConsensusReader[];
  reasoning: string[];
  risks: string[];
};

/* ---------- chart analyzer (uploaded image → deterministic read) ---------- */

/**
 * Send an extracted OHLC series to the engine and get a signal back.
 *
 * The image itself never leaves the browser: `extractBarsFromImage` turns the
 * pixels into normalised bars, and only those numbers are posted.
 */
export function analyzeChartImage(input: {
  symbol: string;
  timeframe: Timeframe;
  series: ScanBarInput[];
  image: { width: number; height: number; bullColor: string; bearColor: string; columns: number };
  /** The price axis visible on the uploaded chart: levels then follow the image. */
  priceScale?: { top: number; bottom: number } | null;
  risk?: AnalyzerRisk;
  style?: AnalyzerStyle;
  note?: string;
  /** Every configured AI model also reads the chart and votes. The signal
   *  drops only on majority support with no high-confidence opposition. */
  allModels?: boolean;
}): Promise<ChartScanResult> {
  return api.post<ChartScanResult>("/api/v1/scanner/analyze", input);
}

/** How many Chart Analyzer reads the plan has left today. */
export function chartAnalyzerUsage(): Promise<ScanUsage & { used: number; included: number | null }> {
  return api.get<ScanUsage & { used: number; included: number | null }>(
    "/api/v1/scanner/usage",
  );
}

export type ChartScanSummary = {
  id: string;
  symbol: string;
  timeframe: string;
  verdict: ChartScanVerdict;
  confidence: number;
  setupName: string;
  createdAt: string | null;
};

/** The reader's recent uploaded-chart reads, newest first. */
export function listChartScans(limit = 10): Promise<ChartScanSummary[]> {
  return api.get<ChartScanSummary[]>(`/api/v1/scanner/scans?limit=${limit}`);
}

/* ---------- AI analysis layer ---------- */

export type AIProviderId = "nvidia" | "cloudflare" | "google";
export type AIAction = "buy" | "sell" | "wait";
export type AIBias = "bullish" | "bearish" | "neutral";

export type AIModel = {
  id: string;
  provider: AIProviderId;
  providerLabel: string;
  model: string;
  label: string;
  task: "text" | "vision";
  vision: boolean;
  contextWindow: number;
  note: string;
  configured: boolean;
  available: boolean | null;
};

export type AIHealthProvider = {
  provider: AIProviderId;
  label: string;
  configured: boolean;
  reachable: boolean;
  latencyMs: number;
  error: string | null;
  modelIds?: string[];
  models: AIModel[];
};

export type AIHealth = {
  status: "ready" | "degraded" | "unconfigured";
  configured: boolean;
  cached: boolean;
  cacheSeconds: number;
  checkedAt: number;
  providers: AIHealthProvider[];
  analysisOnly: true;
};

export type AIAttempt = {
  provider: string;
  model: string;
  modelKey: string | null;
  ok: boolean;
  kind: string;
  latencyMs: number;
  status: number | null;
  message: string | null;
};

export type AIMarketRead = {
  bias: AIBias;
  confidence: number;
  trend: string;
  momentum: string;
  volatility: string;
  structure: string;
};

export type AIEnginePlan = {
  action: "buy" | "sell";
  strategyId: string;
  strategyName: string;
  verdict: string;
  confidence: number;
  confluence: number;
  entry: number;
  stop: number;
  targets: number[];
  tp1: number | null;
  tp2: number | null;
  tp3: number | null;
  riskReward: number;
  reasons: string[];
  invalidation: string;
  expiresAt: number | null;
  validated: boolean;
  validationReasons: string[];
};

export type AIAnalysis = {
  symbol: string;
  timeframe: Timeframe;
  generatedAt: number;
  price: number;
  action: AIAction;
  confidence: number;
  engineConfidence: number | null;
  aiConfidence: number;
  agreement: "agrees" | "disagrees" | "neutral" | "no_engine_signal";
  provider: {
    provider: AIProviderId;
    label: string;
    model: string;
    modelKey: string;
    task: "text" | "vision";
    vision: boolean;
  };
  fallbackUsed: boolean;
  attempts: AIAttempt[];
  marketRead: AIMarketRead;
  enginePlan: AIEnginePlan | null;
  levels: {
    supports: number[];
    resistances: number[];
    nearestSupport: number | null;
    nearestResistance: number | null;
  };
  scenarios: { name: string; trigger: string; invalidation: string }[];
  reasoning: string[];
  risks: string[];
  chart: {
    visibleTimeframe: string | null;
    pattern: string;
    observations: string;
    imageQuality: "clear" | "partial" | "unreadable";
  } | null;
  usage: { promptTokens: number | null; completionTokens: number | null; latencyMs: number };
  analysisOnly: true;
  orderExecution: false;
  disclaimer: string;
};

export type AIAnalyzeInput = {
  symbol: string;
  timeframe: Timeframe;
  provider?: AIProviderId;
  model?: string;
  risk?: AnalyzerRisk;
  style?: AnalyzerStyle;
  allowFallback?: boolean;
};

export type AINewsTranslation = {
  id: string;
  source: string;
  titleEn: string;
  titleKm: string;
  excerptEn: string;
  excerptKm: string;
  translated: boolean;
};

export type AINewsAnalysis = {
  symbol: string;
  timeframe: Timeframe;
  generatedAt: number;
  price: number;
  action: AIAction;
  confidence: number;
  engineConfidence: number | null;
  newsConfidence: number;
  newsBias: AIBias;
  confirmation: "confirms" | "conflicts" | "neutral" | "no_news" | "no_engine_signal";
  vetoed: boolean;
  dropRisk: "high" | "medium" | "low" | "none";
  event: string | null;
  hot: boolean;
  breaking: boolean;
  headlineEn: string;
  headlineKm: string;
  summaryEn: string;
  summaryKm: string;
  marketImpactEn: string;
  marketImpactKm: string;
  translations: AINewsTranslation[];
  translationComplete: boolean;
  items: NewsItem[];
  calendar: CalendarEvent[];
  provider: AIAnalysis["provider"];
  fallbackUsed: boolean;
  attempts: AIAttempt[];
  enginePlan: AIEnginePlan | null;
  reasoning: string[];
  risks: string[];
  sources: NewsSource[];
  usage: { promptTokens: number | null; completionTokens: number | null; latencyMs: number };
  analysisAvailable: boolean;
  analysisOnly: true;
  orderExecution: false;
  disclaimer: string;
};

export type AINewsInput = AIAnalyzeInput & {
  event?: string;
  newsLimit?: number;
  includeTranslation?: boolean;
};

/** Live Google News + X radar packet, with event and symbol filters. */
export function getNewsResearch(event?: string, symbol?: string): Promise<NewsResearch> {
  const params = new URLSearchParams();
  if (event) params.set("event", event);
  if (symbol) params.set("symbol", symbol);
  const query = params.toString();
  return api.get<NewsResearch>(`/api/v1/news/research${query ? `?${query}` : ""}`);
}

/** The bilingual newsroom brief: live packet plus one model synthesis. */
export function getNewsBrief(params: {
  symbol?: string;
  event?: string;
  limit?: number;
  lang?: "both" | "en";
} = {}): Promise<NewsBrief> {
  const search = new URLSearchParams();
  if (params.symbol) search.set("symbol", params.symbol);
  if (params.event) search.set("event", params.event);
  if (params.limit) search.set("limit", String(params.limit));
  if (params.lang) search.set("lang", params.lang);
  const query = search.toString();
  return api.get<NewsBrief>(`/api/v1/news/brief${query ? `?${query}` : ""}`);
}

/** Connection state for Google News and X. */
export function newsSources(): Promise<NewsSource[]> {
  return api.get<NewsSource[]>("/api/v1/news/sources");
}

/**
 * Confirm or contradict the engine with live news, and translate the packet
 * into English and Khmer. The engine plan remains authoritative.
 */
export function analyzeNews(input: AINewsInput): Promise<AINewsAnalysis> {
  return api.post<AINewsAnalysis>("/api/v1/ai/news/analyze", input);
}

/** The four-model selector, with live configuration and availability. */
export function listAIModels(): Promise<AIModel[]> {
  return api.get<AIModel[]>("/api/v1/ai/models");
}

/** Provider connection status, cached server-side for a minute. */
export function aiHealth(force = false): Promise<AIHealth> {
  return api.get<AIHealth>(`/api/v1/ai/health${force ? "?force=true" : ""}`);
}

/** Explain the live deterministic read. The engine still owns the plan. */
export function analyzeWithAI(input: AIAnalyzeInput): Promise<AIAnalysis> {
  return api.post<AIAnalysis>("/api/v1/ai/analyze", input);
}

/** Chart screenshot + live evidence. Base64 stays in the request body. */
export function analyzeChartWithAI(
  input: AIAnalyzeInput & { imageBase64: string; imageMediaType?: string },
): Promise<AIAnalysis> {
  return api.post<AIAnalysis>("/api/v1/ai/chart/analyze", input);
}

/* ---------- multi-model debate ---------- */

export type AIDebateReader = {
  provider: AIProviderId;
  label: string;
  model: string;
  modelKey: string;
  ok: boolean;
  kind: string;
  latencyMs: number;
  bias: AIBias;
  confidence: number;
  action: AIAction;
  stance: "support" | "oppose" | "neutral";
  agreeWithEngine: boolean;
  summary: string;
  reasons: string[];
  risk: string;
  error: string | null;
  /** The first answer was unreadable and one repair call recovered the vote. */
  retried: boolean;
};

export type AIDebate = {
  symbol: string;
  timeframe: Timeframe;
  generatedAt: number;
  price: number;
  published: boolean;
  action: AIAction;
  confidence: number;
  engineConfidence: number | null;
  consensus: AIBias;
  agreement: "agrees" | "disagrees" | "split" | "neutral" | "no_engine_signal";
  vetoed: boolean;
  vetoReasons: string[];
  enginePlan: AIEnginePlan | null;
  readers: AIDebateReader[];
  tally: {
    readers: number;
    successful: number;
    buy: number;
    sell: number;
    wait: number;
    support: number;
    oppose: number;
    neutral: number;
  };
  knowledge: AIKnowledge[];
  reasoning: string[];
  risks: string[];
  usage: { promptTokens: number | null; completionTokens: number | null; latencyMs: number };
  analysisOnly: true;
  orderExecution: false;
  disclaimer: string;
};

/** A cited doctrine entry that framed the debate. */
export type AIKnowledge = {
  id: string;
  title: string;
  source: string;
  tags: string[];
  /** Where a public-source entry can be verified. */
  url?: string | null;
  /** The desk's measured record for a strategy family, when one exists. */
  metrics?: {
    trades: number;
    expectancyR: number;
    datasets: number;
    losingDatasets: number;
    demoted: boolean;
    qualified: boolean;
  } | null;
};

export type AIDebateInput = AIAnalyzeInput & { models?: string[] };

/** Run every configured model over one read. The engine still publishes. */
export function debateWithAI(input: AIDebateInput): Promise<AIDebate> {
  return api.post<AIDebate>("/api/v1/ai/debate", input);
}

/* ---------- admin ---------- */

export type AdminAnalytics = {
  users: { total: number; active: number; suspended: number };
  planMix: Record<string, number>;
  workspace: { watchlists: number; alerts: number };
  signals: { total: number; last30Days: number };
  signupSeries: { label: string; value: number }[];
  signalSeries: { label: string; value: number }[];
};

export type AdminUserRow = {
  id: string;
  name: string;
  email: string;
  plan: "free" | "plus" | "pro";
  status: "active" | "suspended";
  joinedAt: string;
  lastSeenAt: string;
};

export type AdminPlanRow = {
  id: string;
  name: string;
  monthlyPriceCents: number;
  limits: Record<string, number | null>;
  active: boolean;
  stripePriceId: string | null;
};

export type AdminAuditRow = {
  id: string;
  actor: string;
  action: string;
  target: string;
  at: string;
  ip: string;
  severity: "info" | "warning" | "critical";
  metadata: Record<string, unknown> | null;
};

export type AdminSettings = {
  maintenance: boolean;
  featureFlags: Record<string, boolean>;
};

export const admin = {
  analytics: () => api.get<AdminAnalytics>("/api/v1/admin/analytics"),
  users: () => api.get<AdminUserRow[]>("/api/v1/admin/users"),
  plans: () => api.get<AdminPlanRow[]>("/api/v1/admin/plans"),
  auditLogs: () => api.get<AdminAuditRow[]>("/api/v1/admin/audit-logs"),
  settings: () => api.get<AdminSettings>("/api/v1/admin/settings"),
  updateUser: (id: string, patch: { plan?: string; status?: string }) =>
    api.patch<AdminUserRow>(`/api/v1/admin/users/${id}`, patch),
  updateSettings: (patch: Partial<AdminSettings>) =>
    api.patch<AdminSettings>("/api/v1/admin/settings", patch),
};
