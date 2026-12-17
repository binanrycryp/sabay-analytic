"use client";

/**
 * SABAY ANALYTICS — analysis dock.
 *
 * The working card that floats over the bottom-left of the chart, exactly like
 * the reference workspace: four tabs (Analysis / Scan / History / News), the
 * scan controls, and the read itself once it lands. It never shows a number the
 * engine did not produce.
 */

import { useEffect, useState } from "react";
import Link from "next/link";
import { ChevronDown, ChevronUp, Loader2, Sparkles, Zap } from "lucide-react";
import { OrderTicket } from "@/components/app/terminal/order-ticket";
import styles from "@/components/app/terminal/analysis-dock.module.css";
import { ReasoningPanel } from "@/components/app/terminal/reasoning-panel";
import { DecisionHistory } from "@/components/app/terminal/decision-history";
import { SixAgentsPanel } from "@/components/app/terminal/six-agents-panel";
import { cn } from "@/lib/utils";
import { fmtPrice } from "@/lib/market";
import type { EconEvent, Reasoning, SixAgentOutcome } from "@/lib/analysis-types";

export type ScanState = {
  playbook: string;
  risk: string;
  mode: string;
  target: string;
};

export type ScanRow = {
  id: string;
  symbol: string;
  timeframe: string;
  direction: string;
  confidence: number;
  at: number;
};

const TABS = ["Analysis", "Agents", "Scan", "History", "News"] as const;
type Tab = (typeof TABS)[number];

function until(ts: number, now: number) {
  const diff = ts - now;
  if (diff <= 0) return "released";
  const minutes = Math.round(diff / 60_000);
  if (minutes < 60) return `in ${minutes}m`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `in ${hours}h ${minutes % 60}m`;
  return `in ${Math.floor(hours / 24)}d ${hours % 24}h`;
}

/** Tiny icicles that hang from the lower edge of the iced controls. Decorative. */
function Icicles() {
  return (
    <span aria-hidden className={styles.icicles}>
      <i className={styles.icicle} />
      <i className={styles.icicle} />
      <i className={styles.icicle} />
      <i className={styles.icicle} />
      <i className={styles.icicle} />
      <i className={styles.icicle} />
    </span>
  );
}

/** The dock's one primary action: gold ramp, lit top edge, clear idle / busy / limit states. */
function AnalyzeButton({
  busy,
  blocked,
  onClick,
  wide = false,
}: {
  busy: boolean;
  blocked: boolean;
  onClick: () => void;
  wide?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={busy || blocked}
      aria-busy={busy}
      data-busy={busy ? "true" : undefined}
      title={
        blocked ? "Daily signal limit reached on your plan" : busy ? "Reading the chart…" : "Read this chart"
      }
      className={cn(styles.analyze, styles.iced, wide && styles.wide)}
    >
      {busy ? (
        <Loader2 aria-hidden className={cn(styles.spinner, "h-3.5 w-3.5")} />
      ) : (
        <Zap aria-hidden className="h-3.5 w-3.5" fill="currentColor" strokeWidth={1.75} />
      )}
      {busy ? "Scanning" : blocked ? "Limit" : "Analyze"}
      <Icicles />
    </button>
  );
}

export function AnalysisDock({
  symbol,
  timeframe,
  digits,
  playbooks,
  strategyGroups,
  risks,
  modes,
  targets,
  state,
  onState,
  onAnalyze,
  onBestSetup,
  quotaLeft,
  busy,
  reasoning,
  agents,
  agentsBusy,
  agentsError,
  onRunAgents,
  error,
  history,
  lastScan,
  events,
  now,
  spot,
  open,
  onOpen,
  plan,
  readNote,
  modelVerdict,
  onTradePlaced,
}: {
  symbol: string;
  timeframe: string;
  digits: number;
  playbooks: readonly string[];
  /** Every strategy the desk ships, grouped by category (id → display name). */
  strategyGroups?: readonly { label: string; options: readonly { value: string; label: string }[] }[];
  risks: readonly string[];
  modes: readonly string[];
  targets: readonly string[];
  state: ScanState;
  onState: (next: ScanState) => void;
  onAnalyze: () => void;
  onBestSetup: () => void;
  /** Signals left on the plan today; 0 disables both scan buttons before the
   *  request is sent, so the limit is visible rather than a failed click.
   *  `null` means "not known yet" (or unlimited). */
  quotaLeft?: number | null;
  busy: boolean;
  reasoning: Reasoning | null;
  agents: SixAgentOutcome | null;
  agentsBusy: boolean;
  agentsError: string | null;
  onRunAgents: () => void;
  error: string | null;
  history: ScanRow[];
  lastScan: { at: number; ms: number } | null;
  events: EconEvent[];
  now: number;
  spot: number | null;
  open: boolean;
  onOpen: (next: boolean) => void;
  plan: {
    direction: string;
    entry: number;
    stop: number;
    tp1: number;
    tp2: number;
    rr: number;
    confidence: number;
    order_type?: "MARKET" | "LIMIT" | "NONE";
  } | null;
  readNote?: string | null;
  /** The models' own five-way answer, shown beside the desk card. */
  modelVerdict?: { label: string; tone: "buy" | "sell" | "none"; note: string | null } | null;
  onTradePlaced?: (summary: string) => void;
}) {
  const [tab, setTab] = useState<Tab>("Scan");
  // the ticket opens on demand: it sits over the plan bar, not over the chart
  const [ticket, setTicket] = useState(false);
  // A plan at zero cannot start a scan at all: the button says why.
  const blocked = quotaLeft === 0;

  // Opening the tab is a request: the six agents are slow, so they are not run
  // behind the trader's back on every chart change.
  useEffect(() => {
    if (tab !== "Agents" || agents || agentsBusy || agentsError) return;
    onRunAgents();
  }, [tab, agents, agentsBusy, agentsError, onRunAgents]);
  const [advanced, setAdvanced] = useState(false);

  const ready = Boolean(reasoning);
  const nextEvent = now
    ? events.filter((event) => event.ts > now).sort((a, b) => a.ts - b.ts)[0]
    : undefined;

  return (
    <section className="shrink-0 border-t border-[#f2f5f9]/[0.10] bg-[#141a26]">
      {/* plan bar: always visible, never covers the chart */}
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5 px-3 py-2">
        {plan ? (
          <>
            <span
              className={cn(
                "flex items-center gap-1.5 rounded-md px-2 py-1 font-mono text-[12px] tracking-[0.1em] uppercase",
                plan.direction === "BUY" ? "bg-[#0ecb81]/12 text-[#0ecb81]" : "bg-[#f6465d]/12 text-[#f6465d]",
              )}
            >
              {plan.direction === "BUY" ? "▲" : "▼"} {plan.direction === "BUY" ? "LONG" : "SHORT"}
              <span className="text-[#8d99a6]">{plan.confidence}%</span>
            </span>
            {/* Market or resting: the entry is a different order depending on it. */}
            <span
              className={cn(
                "shrink-0 rounded border px-1.5 py-[2px] font-mono text-[11px] tracking-[0.08em] uppercase",
                plan.order_type === "LIMIT"
                  ? "border-[#f0b90b]/35 text-[#f0b90b]"
                  : "border-[#f2f5f9]/[0.14] text-[#9aa6b5]",
              )}
              title={
                plan.order_type === "LIMIT"
                  ? "Price has to come to the entry before this fills"
                  : "Taken at the price when the order is placed"
              }
            >
              {plan.order_type === "LIMIT" ? "limit" : "market"}
            </span>
            <ul className="flex min-w-0 items-center gap-2 overflow-hidden font-mono text-[12px] text-[#8d99a6]">
              {[
                ["entry", plan.entry],
                ["stop", plan.stop],
                ["tp1", plan.tp1],
                ["tp2", plan.tp2],
              ].map(([label, value]) => (
                <li key={String(label)} className="flex shrink-0 items-baseline gap-1">
                  <span className="tracking-[0.1em] text-[#8d99a6] uppercase">{label}</span>
                  <span className="tabular-nums text-[#c2c9d2]">{fmtPrice(Number(value), digits)}</span>
                </li>
              ))}
              <li className="shrink-0 font-mono text-[12px] text-[#8d99a6]">
                R:R 1:{plan.rr}
              </li>
            </ul>
          </>
        ) : readNote ? (
          <span className="flex min-w-0 items-center gap-1.5 font-mono text-[12px] tracking-[0.08em] text-[#f0b90b]">
            <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-[#f0b90b]" />
            <span className="shrink-0 uppercase">no trade</span>
            <span className="truncate text-[#8d99a6] normal-case">{readNote}</span>
          </span>
        ) : (
          <span className="flex items-center gap-1.5 font-mono text-[12px] tracking-[0.1em] text-[#8d99a6] uppercase">
            <Sparkles className="h-3 w-3 text-[#f0b90b]" />
            {symbol} · {timeframe}
          </span>
        )}

        {/* The models' answer, always visible — including when it disagrees with the
            card, and including NO SETUP, which has no levels to print. */}
        {modelVerdict ? (
          <span
            className={cn(
              "ml-auto shrink-0 rounded border px-1.5 py-[2px] font-mono text-[11px] tracking-[0.08em] uppercase",
              modelVerdict.tone === "buy"
                ? "border-[#0ecb81]/30 text-[#0ecb81]"
                : modelVerdict.tone === "sell"
                  ? "border-[#f6465d]/30 text-[#f6465d]"
                  : "border-[#f2f5f9]/[0.14] text-[#9aa6b5]",
            )}
            title={modelVerdict.note ?? "what the models answered on this scan"}
          >
            models · {modelVerdict.label}
          </span>
        ) : null}

        <div className={cn(styles.actions, modelVerdict ? "shrink-0" : "ml-auto shrink-0")}>
          <div className={styles.tools} role="group" aria-label="Chart tools">
            <button
              type="button"
              onClick={() => setTicket((value) => !value)}
              aria-pressed={ticket}
              title="Order ticket — buy or sell at a limit price"
              className={styles.tool}
            >
              Trade
            </button>
            <span aria-hidden className={styles.divider} />
            <button
              type="button"
              onClick={onBestSetup}
              disabled={busy || blocked}
              title={blocked ? "Daily signal limit reached on your plan" : "Scan three timeframes and keep the best"}
              className={cn(styles.tool, styles.iced)}
            >
              Best setup
              <Icicles />
            </button>
          </div>
          <AnalyzeButton busy={busy} blocked={blocked} onClick={onAnalyze} />
          <button
            type="button"
            onClick={() => onOpen(!open)}
            aria-label={open ? "Hide the read" : "Show the read"}
            aria-expanded={open}
            className={styles.iconBtn}
          >
            {open ? <ChevronDown className="h-4 w-4" /> : <ChevronUp className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {ticket ? (
        <OrderTicket
          symbol={symbol}
          digits={digits}
          spot={spot}
          plan={plan}
          onClose={() => setTicket(false)}
          onPlaced={onTradePlaced}
        />
      ) : null}

      <div className={cn("min-h-0", open ? "flex flex-col" : "hidden")}>
      {/* header */}
      <div className="flex items-center gap-1 border-b border-[#f2f5f9]/[0.10] px-2 py-1.5">
        {TABS.map((option) => (
          <button
            key={option}
            type="button"
            onClick={() => setTab(option)}
            className={cn(
              "rounded px-1.5 py-[3px] font-mono text-[12px] tracking-[0.1em] uppercase transition-colors",
              tab === option ? "bg-[#f2f5f9]/[0.07] text-[#ffd75e]" : "text-[#8d99a6] hover:text-[#cfdae6]",
            )}
          >
            {option}
          </button>
        ))}

        <span className="ml-1 flex items-center gap-1 rounded border border-[#f2f5f9]/[0.12] px-1 py-[1px] font-mono text-[12px] text-[#8d99a6]">
          <span className="bg-[#f0b90b] px-[3px] text-[#141a26]">Au</span>
          {symbol} · {timeframe}
        </span>
        <span
          className={cn(
            "ml-auto flex items-center gap-1 font-mono text-[12px] tracking-[0.08em] uppercase",
            ready ? "text-[#0ecb81]" : "text-[#f0b90b]",
          )}
        >
          <span className={cn("h-1.5 w-1.5 rounded-full", ready ? "bg-[#0ecb81]" : "bg-[#f0b90b]")} />
          {busy ? "Scanning" : lastScan ? `Read ${new Date(lastScan.at).toLocaleTimeString()}` : ready ? "Ready" : "Idle"}
        </span>
      </div>

      {tab === "Analysis" ? (
        <div className="max-h-[34vh] min-h-[168px] overflow-y-auto">
          {reasoning ? (
            <ReasoningPanel data={reasoning} loading={busy} error={error} digits={digits} />
          ) : (
            <div className="grid h-[168px] place-items-center px-6 text-center">
              <p className="font-mono text-[12px] leading-relaxed text-[#8d99a6]">
                {busy ? "Reading 260 closed bars across four timeframes…" : "No read yet. Press Analyze on the Scan tab."}
              </p>
            </div>
          )}
        </div>
      ) : null}

            {tab === "Agents" ? (
        <div className="max-h-[34vh] min-h-[168px] overflow-y-auto">
          <SixAgentsPanel data={agents} busy={agentsBusy} error={agentsError} digits={digits} onRetry={onRunAgents} />
        </div>
      ) : null}

{tab === "Scan" ? (
        <div className="space-y-2 p-2.5">
          <div className="flex gap-2">
            <AnalyzeButton busy={busy} blocked={blocked} onClick={onAnalyze} wide />
            <button
              type="button"
              onClick={onBestSetup}
              disabled={busy || blocked}
              title={blocked ? "Daily signal limit reached on your plan" : "Scan three timeframes and keep the best"}
              className={cn(styles.secondary, styles.wide, styles.iced)}
            >
              <Zap aria-hidden className="h-3.5 w-3.5" />
              Best setup
              <Icicles />
            </button>
          </div>

          {blocked ? (
            <p className="rounded-md border border-[#f0b90b]/30 bg-[#f0b90b]/[0.07] px-2 py-1.5 font-mono text-[11px] leading-relaxed text-[#d5dbd1]">
              Daily signal limit reached on your plan.{" "}
              <Link href="/subscription" className="text-[#f0b90b] underline decoration-[#f0b90b]/40 underline-offset-2">
                Upgrade
              </Link>{" "}
              · resets at midnight.
            </p>
          ) : null}

          <button
            type="button"
            onClick={() => setAdvanced((value) => !value)}
            className="flex w-full items-center gap-1 font-mono text-[12px] tracking-[0.12em] text-[#8d99a6] uppercase"
          >
            Advanced
            <ChevronDown className={cn("h-3 w-3 transition-transform", advanced && "rotate-180")} />
          </button>

          {advanced ? (
            <div className="space-y-1.5">
              <Select
                label={`Playbook · ${strategyGroups?.reduce((n, g) => n + g.options.length, 0) ?? playbooks.length - 1} strategies`}
                value={state.playbook}
                options={playbooks}
                groups={strategyGroups}
                onChange={(value) => onState({ ...state, playbook: value })}
              />
              <div className="grid grid-cols-3 gap-1.5">
                <Select label="Risk" value={state.risk} options={risks} onChange={(value) => onState({ ...state, risk: value })} />
                <Select label="Mode" value={state.mode} options={modes} onChange={(value) => onState({ ...state, mode: value })} />
                <Select label="Range" value={state.target} options={targets} onChange={(value) => onState({ ...state, target: value })} />
              </div>
            </div>
          ) : (
            <div className="grid grid-cols-3 gap-1.5">
              <Pill label="Risk" value={state.risk} />
              <Pill label="Mode" value={state.mode} />
              <Pill label="Range" value={state.target} />
            </div>
          )}

          <p className="font-mono text-[12px] leading-relaxed text-[#9aa6b5]">
            Target range (auto) lets structure set stop and target distance. The card shows the numbers it actually
            used — no card means the evidence did not clear the threshold.
          </p>

          <p className="font-mono text-[12px] leading-relaxed text-[#8d99a6]">
            Tap <span className="text-[#d5dbd1]">Analyze</span> for a read of {symbol} {timeframe}
            {spot ? ` · spot ${fmtPrice(spot, digits)}` : ""}, or <span className="text-[#d5dbd1]">Best setup</span> to
            scan 5m and 15m and keep the stronger one.
          </p>

          {error ? <p className="font-mono text-[12px] text-[#f6465d]">{error}</p> : null}
        </div>
      ) : null}

      {tab === "History" ? (
        <div className="max-h-[34vh] min-h-[150px] overflow-y-auto">
          <DecisionHistory symbol={symbol} digits={digits} refreshKey={history.length} />
          <p className="border-t border-[#f2f5f9]/[0.10] px-3 py-1 font-mono text-[11px] tracking-[0.12em] text-[#8d99a6] uppercase">
            This session
          </p>
          {history.length ? (
            history.map((row) => (
              <div key={row.id} className="flex items-center gap-2 border-b border-[#f2f5f9]/[0.08] px-2.5 py-1.5 last:border-0">
                <span className="font-mono text-[12px] text-[#d5dbd1]">{row.symbol}</span>
                <span className="font-mono text-[12px] text-[#8d99a6]">{row.timeframe}</span>
                <span
                  className={cn(
                    "ml-auto rounded px-1 py-[1px] font-mono text-[12px] uppercase",
                    row.direction === "BUY"
                      ? "bg-[#0ecb81]/15 text-[#0ecb81]"
                      : row.direction === "SELL"
                        ? "bg-[#f6465d]/15 text-[#f6465d]"
                        : "border border-[#f2f5f9]/[0.14] text-[#8d99a6]",
                  )}
                >
                  {row.direction === "NO TRADE" ? "no read" : row.direction.toLowerCase()}
                </span>
                <span className="w-8 text-right font-mono text-[12px] text-[#8d99a6]">{row.confidence}%</span>
                <span className="w-10 text-right font-mono text-[12px] text-[#9aa6b5]">
                  {new Date(row.at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                </span>
              </div>
            ))
          ) : (
            <p className="grid h-[150px] place-items-center px-6 text-center font-mono text-[12px] text-[#8d99a6]">
              Scans you run in this session appear here.
            </p>
          )}
        </div>
      ) : null}

      {tab === "News" ? (
        <div className="max-h-[34vh] min-h-[150px] overflow-y-auto">
          {events.length ? (
            events
              .filter((event) => event.ts > now - 6 * 3_600_000)
              .sort((a, b) => a.ts - b.ts)
              .slice(0, 14)
              .map((event) => (
                <div
                  key={`${event.ts}-${event.title}`}
                  className="flex items-center gap-2 border-b border-[#f2f5f9]/[0.08] px-2.5 py-1.5 last:border-0"
                >
                  <span
                    className={cn(
                      "h-1.5 w-1.5 shrink-0 rounded-full",
                      event.impact === "High" ? "bg-[#f6465d]" : "bg-[#f0b90b]",
                    )}
                  />
                  <span className="w-6 font-mono text-[12px] text-[#8d99a6]">{event.country}</span>
                  <span className="min-w-0 flex-1 truncate font-mono text-[12px] text-[#c2c9d2]">{event.title}</span>
                  <span className="font-mono text-[12px] text-[#8d99a6]">{until(event.ts, now)}</span>
                </div>
              ))
          ) : (
            <p className="grid h-[150px] place-items-center px-6 text-center font-mono text-[12px] text-[#8d99a6]">
              No release data from the calendar provider right now.
            </p>
          )}
        </div>
      ) : null}

      {/* footer hint */}
      <div className="flex items-center gap-1.5 border-t border-[#f2f5f9]/[0.09] px-2.5 py-1.5">
        <span className="font-mono text-[12px] tracking-[0.08em] text-[#8d99a6] uppercase">Session read</span>
        <span className="font-mono text-[12px] text-[#8d99a6]">
          {nextEvent ? `${nextEvent.country} ${nextEvent.short || nextEvent.title} ${until(nextEvent.ts, now)}` : "no release scheduled"}
        </span>
        <span className="ml-auto font-mono text-[12px] text-[#9aa6b5]">
          {lastScan ? `${lastScan.ms}ms · analysis, not advice` : "analysis, not advice"}
        </span>
      </div>
      </div>
    </section>
  );
}

function Select({
  label,
  value,
  options,
  groups,
  onChange,
}: {
  label: string;
  value: string;
  options: readonly string[];
  groups?: readonly { label: string; options: readonly { value: string; label: string }[] }[];
  onChange: (value: string) => void;
}) {
  return (
    <label className="flex flex-col gap-[2px] rounded border border-[#f2f5f9]/[0.12] bg-[#141a26] px-1.5 py-1">
      <span className="font-mono text-[11px] tracking-[0.12em] text-[#8d99a6] uppercase">{label}</span>
      <select
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="w-full bg-transparent font-mono text-[12px] text-[#c2c9d2] outline-none"
      >
        {options.map((option) => (
          <option key={option} value={option} className="bg-[#141a26]">
            {option}
          </option>
        ))}
        {groups?.map((group) => (
          <optgroup key={group.label} label={group.label} className="bg-[#141a26] text-[#8d99a6]">
            {group.options.map((option) => (
              <option key={option.value} value={option.value} className="bg-[#141a26]">
                {option.label}
              </option>
            ))}
          </optgroup>
        ))}
      </select>
    </label>
  );
}

function Pill({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded border border-[#f2f5f9]/[0.12] bg-[#141a26] px-1.5 py-1">
      <p className="font-mono text-[11px] tracking-[0.12em] text-[#8d99a6] uppercase">{label}</p>
      <p className="font-mono text-[12px] text-[#c2c9d2]">{value}</p>
    </div>
  );
}
