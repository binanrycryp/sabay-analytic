"use client";

/**
 * The scan, played live.
 *
 * This panel mirrors the real backend pipeline (backend/app/services/six_agents.py,
 * `analyze_six`) step for step:
 *
 *   1. four analysts read in parallel — technical, fundamental, sentiment, news
 *      (the backend gathers them with asyncio.gather, so they finish at their own
 *      pace — the demo staggers them the same way);
 *   2. the risk agent validates the plan deterministically (entry, stop, targets,
 *      R:R — no model arithmetic);
 *   3. one final LLM call reads the five reports and a fixed gate turns it into
 *      BUY | SELL | BUY_LIMIT | SELL_LIMIT | NO_SETUP.
 *
 * The numbers shown are a worked example, clearly labelled as simulated — the
 * landing page never calls the desk API for marketing copy.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  CalendarClock,
  Check,
  Gauge,
  Newspaper,
  Play,
  RotateCcw,
  ShieldCheck,
  Sparkles,
} from "lucide-react";

type Phase = "idle" | "agents" | "risk" | "final" | "verdict";

type AgentState = "queued" | "reading" | "done";

const AGENTS = [
  {
    id: "technical",
    name: "Technical",
    icon: Activity,
    reads: "candles · structure · ICT/SMC · MTF",
    finishAt: 1500,
    bias: "BULLISH" as const,
    note: "Break + retest holding above the mid-range",
  },
  {
    id: "fundamental",
    name: "Fundamental",
    icon: Gauge,
    reads: "economic calendar · macro readings",
    finishAt: 2100,
    bias: "NEUTRAL" as const,
    note: "No top-tier release inside the window",
  },
  {
    id: "sentiment",
    name: "Sentiment",
    icon: Sparkles,
    reads: "fear & greed · order-flow proxies",
    finishAt: 2600,
    bias: "BEARISH" as const,
    note: "Positioning crowded short — fade risk noted",
  },
  {
    id: "news",
    name: "News",
    icon: Newspaper,
    reads: "RSS headlines · scheduled events",
    finishAt: 3100,
    bias: "NEUTRAL" as const,
    note: "Headlines quiet; one medium-impact event later",
  },
];

const BIASES: Record<string, string> = {
  BULLISH: "text-[#0ecb81] border-[#0ecb81]/40 bg-[#0ecb81]/10",
  BEARISH: "text-[#f6465d] border-[#f6465d]/40 bg-[#f6465d]/10",
  NEUTRAL: "text-[#9aa6b5] border-white/15 bg-white/[0.06]",
};

/** ms offsets from run start for each phase hand-off */
const RISK_AT = 3600;
const FINAL_AT = 4700;
const VERDICT_AT = 6100;

export function AgentFlow() {
  const [phase, setPhase] = useState<Phase>("idle");
  const [agents, setAgents] = useState<AgentState[]>(AGENTS.map(() => "queued"));
  const timers = useRef<ReturnType<typeof setTimeout>[]>([]);
  const hostRef = useRef<HTMLDivElement | null>(null);
  const played = useRef(false);

  const clear = useCallback(() => {
    timers.current.forEach(clearTimeout);
    timers.current = [];
  }, []);

  const run = useCallback(() => {
    clear();
    setAgents(AGENTS.map(() => "queued"));
    setPhase("agents");
    AGENTS.forEach((agent, i) => {
      timers.current.push(
        setTimeout(() => {
          setAgents((prev) => prev.map((s, j) => (j === i ? "reading" : s)));
        }, 120 + i * 140),
      );
      timers.current.push(
        setTimeout(() => {
          setAgents((prev) => prev.map((s, j) => (j === i ? "done" : s)));
        }, agent.finishAt),
      );
    });
    timers.current.push(setTimeout(() => setPhase("risk"), RISK_AT));
    timers.current.push(setTimeout(() => setPhase("final"), FINAL_AT));
    timers.current.push(setTimeout(() => setPhase("verdict"), VERDICT_AT));
  }, [clear]);

  // Auto-play once when the panel scrolls into view; users with reduced motion
  // get the finished verdict immediately instead of a staged run.
  useEffect(() => {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const host = hostRef.current;
    if (reduced) {
      setAgents(AGENTS.map(() => "done"));
      setPhase("verdict");
      return;
    }
    if (!host || played.current) return;
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          played.current = true;
          io.disconnect();
          run();
        }
      },
      { threshold: 0.35 },
    );
    io.observe(host);
    return () => io.disconnect();
  }, [run]);

  useEffect(() => clear, [clear]);

  const running = phase !== "idle" && phase !== "verdict";

  return (
    <div className="flow-dark">
    <div
      ref={hostRef}
      className="relative mt-14 overflow-hidden rounded-2xl border border-white/[0.1] bg-[#0b0e13] shadow-[0_40px_90px_-50px_rgba(0,0,0,0.9)]"
    >
      {/* header strip */}
      <div className="flex flex-wrap items-center gap-3 border-b border-white/[0.08] px-5 py-3.5 sm:px-7">
        <span className="font-mono text-[12px] font-semibold tracking-[0.14em] text-[#f0b90b] uppercase">
          XAUUSD
        </span>
        <span className="font-mono text-[12px] text-[#78889c]">15m</span>
        <span className="hidden font-mono text-[11px] tracking-[0.1em] text-[#5f6b7d] uppercase sm:inline">
          six-agent panel — live simulation
        </span>
        <span className="ml-auto inline-flex items-center gap-2 font-mono text-[11px] tracking-[0.12em] uppercase">
          {running ? (
            <>
              <span className="h-1.5 w-1.5 rounded-full bg-[#f0b90b] shadow-[0_0_8px_rgba(240,185,11,0.7)]" />
              <span className="text-[#c8d4e1]">scanning</span>
            </>
          ) : phase === "verdict" ? (
            <>
              <span className="h-1.5 w-1.5 rounded-full bg-[#0ecb81]" />
              <span className="text-[#9aa6b5]">complete</span>
            </>
          ) : (
            <>
              <span className="h-1.5 w-1.5 rounded-full bg-[#5f6b7d]" />
              <span className="text-[#5f6b7d]">idle</span>
            </>
          )}
        </span>
      </div>

      <div className="px-5 py-6 sm:px-7 sm:py-8">
        {/* stage 1 — four analysts in parallel */}
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {AGENTS.map((agent, i) => {
            const state = agents[i];
            const Icon = agent.icon;
            return (
              <div
                key={agent.id}
                className={`rounded-xl border p-4 transition-all duration-500 ${
                  state === "done"
                    ? "border-white/[0.14] bg-white/[0.045]"
                    : state === "reading"
                      ? "border-[#f0b90b]/40 bg-[#f0b90b]/[0.06]"
                      : "border-white/[0.07] bg-white/[0.02] opacity-55"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`grid h-8 w-8 place-items-center rounded-lg border transition-colors duration-300 ${
                      state === "done"
                        ? "border-[#f0b90b]/35 bg-[#f0b90b]/[0.12] text-[#f0b90b]"
                        : "border-white/[0.12] bg-white/[0.04] text-[#9aa6b5]"
                    }`}
                  >
                    <Icon size={15} aria-hidden />
                  </span>
                  {state === "done" ? (
                    <span
                      className={`rounded border px-1.5 py-[2px] font-mono text-[10px] font-semibold tracking-[0.1em] ${BIASES[agent.bias]}`}
                    >
                      {agent.bias}
                    </span>
                  ) : state === "reading" ? (
                    <span className="inline-flex items-center gap-1.5 font-mono text-[10px] tracking-[0.14em] text-[#f0b90b] uppercase">
                      <span className="h-1 w-1 animate-pulse rounded-full bg-[#f0b90b]" />
                      reading
                    </span>
                  ) : (
                    <span className="font-mono text-[10px] tracking-[0.14em] text-[#5f6b7d] uppercase">
                      queued
                    </span>
                  )}
                </div>
                <p className="mt-3 text-[14px] font-semibold text-[#f2f6fb]">{agent.name}</p>
                <p className="mt-1 font-mono text-[10.5px] leading-[1.5] text-[#78889c]">{agent.reads}</p>
                {state === "done" ? (
                  <p className="mt-2.5 border-t border-white/[0.07] pt-2.5 text-[12px] leading-[1.55] text-[#9aa6b5]">
                    {agent.note}
                  </p>
                ) : null}
              </div>
            );
          })}
        </div>

        {/* stage 2 — risk validation */}
        <div
          className={`mt-3 flex items-center gap-4 rounded-xl border p-4 transition-all duration-500 ${
            phase === "risk" || phase === "final" || phase === "verdict"
              ? "border-white/[0.14] bg-white/[0.045]"
              : "border-white/[0.07] bg-white/[0.02] opacity-55"
          }`}
        >
          <span
            className={`grid h-8 w-8 shrink-0 place-items-center rounded-lg border ${
              phase === "risk" || phase === "final"
                ? "border-[#f0b90b]/40 bg-[#f0b90b]/[0.1] text-[#f0b90b]"
                : "border-[#0ecb81]/40 bg-[#0ecb81]/[0.1] text-[#0ecb81]"
            }`}
          >
            {phase === "risk" || phase === "final" ? (
              <ShieldCheck size={15} aria-hidden />
            ) : (
              <Check size={15} aria-hidden />
            )}
          </span>
          <div className="min-w-0 flex-1">
            <p className="text-[14px] font-semibold text-[#f2f6fb]">Risk validation</p>
            <p className="mt-0.5 font-mono text-[10.5px] text-[#78889c]">
              entry · stop · tp1 · tp2 · r:r · spread — checked without model arithmetic
            </p>
          </div>
          {phase === "risk" || phase === "final" ? (
            <span className="font-mono text-[10px] tracking-[0.14em] text-[#f0b90b] uppercase">checking</span>
          ) : (
            <span className="rounded border border-[#0ecb81]/40 bg-[#0ecb81]/10 px-2 py-[2px] font-mono text-[10px] font-semibold tracking-[0.1em] text-[#0ecb81]">
              PLAN VALID · R 1:2.4
            </span>
          )}
        </div>

        {/* stage 3 — the final call */}
        <div
          className={`mt-3 flex items-center gap-4 rounded-xl border p-4 transition-all duration-500 ${
            phase === "final"
              ? "border-[#f0b90b]/40 bg-[#f0b90b]/[0.06]"
              : phase === "verdict"
                ? "border-white/[0.14] bg-white/[0.045]"
                : "border-white/[0.07] bg-white/[0.02] opacity-55"
          }`}
        >
          <span
            className={`grid h-8 w-8 shrink-0 place-items-center rounded-lg border ${
              phase === "verdict"
                ? "border-[#0ecb81]/40 bg-[#0ecb81]/[0.1] text-[#0ecb81]"
                : "border-[#f0b90b]/40 bg-[#f0b90b]/[0.12] text-[#f0b90b]"
            }`}
          >
            {phase === "verdict" ? <Check size={15} aria-hidden /> : <Sparkles size={15} aria-hidden />}
          </span>
          <div className="min-w-0 flex-1">
            <p className="text-[14px] font-semibold text-[#f2f6fb]">Final call — one model, one gate</p>
            <p className="mt-0.5 font-mono text-[10.5px] text-[#78889c]">
              five reports in · BUY / SELL / NO_SETUP out
            </p>
          </div>
          {phase === "final" ? (
            <span className="inline-flex items-center gap-1.5 font-mono text-[10px] tracking-[0.14em] text-[#f0b90b] uppercase">
              <span className="h-1 w-1 animate-pulse rounded-full bg-[#f0b90b]" />
              deciding
            </span>
          ) : phase === "verdict" ? (
            <span className="rounded border border-[#0ecb81]/40 bg-[#0ecb81]/10 px-2 py-[2px] font-mono text-[10px] font-semibold tracking-[0.1em] text-[#0ecb81]">
              GATE PASSED
            </span>
          ) : null}
        </div>

        {/* the verdict drops here */}
        {phase === "verdict" ? (
          <div className="mt-4 overflow-hidden rounded-xl border border-[#0ecb81]/35 bg-[linear-gradient(180deg,rgba(14,203,129,0.09),rgba(14,203,129,0.02))]">
            <div className="flex flex-wrap items-center gap-3 px-5 py-4">
              <span className="inline-flex items-center gap-2 rounded-lg border border-[#0ecb81]/50 bg-[#0ecb81]/15 px-3 py-1.5 font-mono text-[13px] font-bold tracking-[0.14em] text-[#0ecb81]">
                ▲ BUY
              </span>
              <span className="font-mono text-[12px] text-[#c8d4e1]">confidence 78%</span>
              <span className="font-mono text-[12px] text-[#78889c]">3 of 4 agents agree</span>
            </div>
            <div className="grid grid-cols-2 gap-px border-t border-[#0ecb81]/20 bg-[#0ecb81]/[0.08] sm:grid-cols-4">
              {[
                ["Entry", "3,702.40"],
                ["Stop", "3,696.80"],
                ["TP 1", "3,712.00"],
                ["TP 2", "3,721.00"],
              ].map(([label, value]) => (
                <div key={label} className="bg-[#0b0e13] px-5 py-3.5">
                  <p className="font-mono text-[10px] tracking-[0.16em] text-[#78889c] uppercase">{label}</p>
                  <p className="mt-1 font-mono text-[15px] font-semibold tabular-nums text-[#f2f6fb]">{value}</p>
                </div>
              ))}
            </div>
            <p className="border-t border-[#0ecb81]/20 px-5 py-3 font-mono text-[10.5px] leading-[1.6] text-[#78889c]">
              simulated example of the real pipeline — on the desk, every level traces back to the candles
              it came from, and NO_SETUP is a valid answer
            </p>
          </div>
        ) : null}

        {/* controls */}
        <div className="mt-6 flex flex-wrap items-center gap-3">
          {phase === "idle" ? (
            <button
              type="button"
              onClick={run}
              className="inline-flex items-center gap-2 rounded-xl bg-[var(--ink-solid)] px-5 py-2.5 text-[14px] font-bold text-[var(--ink-solid-on)] transition-transform hover:-translate-y-0.5"
            >
              <Play size={14} aria-hidden />
              Run the scan
            </button>
          ) : null}
          {phase === "verdict" ? (
            <button
              type="button"
              onClick={run}
              className="inline-flex items-center gap-2 rounded-xl border border-[#f0b90b]/40 bg-[#f0b90b]/[0.1] px-5 py-2.5 text-[14px] font-semibold text-[#f0b90b] transition-colors hover:bg-[#f0b90b]/[0.16]"
            >
              <RotateCcw size={14} aria-hidden />
              Run it again
            </button>
          ) : null}
          <p className="inline-flex items-center gap-2 font-mono text-[11px] tracking-[0.06em] text-[#5f6b7d]">
            <CalendarClock size={12} aria-hidden />
            the same six agents run on every instrument and timeframe
          </p>
        </div>
      </div>
    </div>
    </div>
  );
}
