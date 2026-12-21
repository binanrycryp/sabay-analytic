"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties } from "react";

import { SectionHead } from "@/components/marketing/section-head";
import css from "./pipeline-film.module.css";

/**
 * The pipeline, played like a short film.
 *
 * Four chapters, ~2.6s each, on a plate that looks like the desk: the model
 * panel reads, the chart is scanned, the engine rules on the two schools, and
 * the signal drops. The timeline is one number (`elapsed`), so scrubbing, the
 * chapter bars and the scene on screen can never disagree.
 *
 * Each chapter has its own visual language on purpose:
 *   01 a network  — four models wired into one decision gate (flow, pulses)
 *   02 a chart    — real OHLC candles, a scanning beam, structure drawn on top
 *   03 a ledger   — technical vs fundamental, ruled rows and a gate stamp
 *   04 a ticket   — the card that leaves the desk
 *
 * Rules kept from the rest of the page:
 *   - CSS motion over React state, no animation library;
 *   - autoplay once, only when the plate is actually on screen;
 *   - `prefers-reduced-motion` shows every scene finished and never starts;
 *   - every colour is a theme token, so light mode needs no extra rules;
 *   - the numbers are illustrative and the plate says so.
 */

const STEP_MS = 2600;

const STEPS = [
  {
    n: "01",
    title: "LLMs working",
    lead: "Four models, one closed candle.",
    body: "Technical, fundamental, sentiment and news analysts read the same bars in parallel and report through one gate. Each returns a bias and the evidence behind it — no model is allowed to invent a price.",
    detail: "4 models · 1 gate",
  },
  {
    n: "02",
    title: "Reading the chart",
    lead: "Structure decides the side.",
    body: "The candle series is scanned for the higher-timeframe direction, the swing that holds and the sweep that failed. A setup that argues with the bias is refused, never averaged.",
    detail: "ohlc · structure · atr",
  },
  {
    n: "03",
    title: "Analytic",
    lead: "Two lanes, one ruling.",
    body: "Technical structure and fundamental context are scored side by side, then the engine rules on the pair: stop band, R:R floor, calendar blackout, risk budget. A weak line is written down and the card is refused.",
    detail: "2 lanes · 6 readings",
  },
  {
    n: "04",
    title: "The signal drops",
    lead: "A level, not a lecture.",
    body: "Direction, entry, stop and two targets — or NO_SETUP, which is a valid answer. Every level traces back to the candle it came from, and nothing is executed for you.",
    detail: "entry · stop · tp1 · tp2",
  },
] as const;

const TOTAL = STEPS.length * STEP_MS;
const LOOP_HOLD_MS = 1500;

const MODELS = [
  { name: "Technical", reads: "candles · structure · ICT", tag: "BULLISH", tone: "bull" },
  { name: "Fundamental", reads: "calendar · macro", tag: "NEUTRAL", tone: "flat" },
  { name: "Sentiment", reads: "fear & greed · flow", tag: "BEARISH", tone: "bear" },
  { name: "News", reads: "RSS · scheduled events", tag: "NEUTRAL", tone: "flat" },
] as const;

const TONE: Record<string, string> = {
  bull: "text-[var(--bull)] border-[var(--bull)]/40 bg-[var(--bull-soft)]",
  bear: "text-[var(--bear)] border-[var(--bear)]/40 bg-[var(--bear-soft)]",
  flat: "text-[var(--text-4)] border-[var(--line-2)] bg-[rgba(var(--overlay-rgb),0.05)]",
};

/**
 * OHLC for the chart chapter.
 *
 * Generated from a fixed seed rather than hand-typed, so the series looks like a
 * real 15m tape (a drift, a dip, a sweep, a rally) and is still identical on the
 * server and in the browser. It is a made-up series and the plate says so.
 */
function makeSeries(count: number, seed: number) {
  let state = seed;
  const rnd = () => {
    state = (state * 1664525 + 1013904223) % 4294967296;
    return state / 4294967296;
  };
  const out: { o: number; h: number; l: number; c: number }[] = [];
  let price = 3719.4;
  for (let i = 0; i < count; i += 1) {
    const drift = i < 5 ? 0.9 : i < 9 ? -1.35 : i < 10 ? -2.2 : 1.6;
    const open = price;
    const close = open + drift + (rnd() - 0.5) * 2.6;
    const high = Math.max(open, close) + rnd() * 1.5;
    const low = Math.min(open, close) - rnd() * 1.5;
    out.push({ o: open, h: high, l: low, c: close });
    price = close;
  }
  return out;
}

const CANDLES = makeSeries(26, 20261214);
const RAW_LOW = Math.min(...CANDLES.map((c) => c.l));
const RAW_HIGH = Math.max(...CANDLES.map((c) => c.h));
const LAST_CLOSE = CANDLES[CANDLES.length - 1].c;

const CHECKS = [
  { side: "technical", label: "Break and retest held above the mid-range", ok: true },
  { side: "technical", label: "Liquidity sweep at 3,728 absorbed", ok: true },
  { side: "technical", label: "EMA stack aligned with the 4h bias", ok: true },
  { side: "fundamental", label: "No top-tier release inside the window", ok: true },
  { side: "fundamental", label: "DXY momentum cooling into the open", ok: true },
  { side: "fundamental", label: "Sentiment crowded — noted, not vetoed", ok: false },
] as const;

const LEVELS = [
  { label: "Entry", value: "3,731.90" },
  { label: "Stop", value: "3,722.40" },
  { label: "TP 1", value: "3,744.60" },
  { label: "TP 2", value: "3,751.60" },
];

const d = (ms: number) => ({ "--d": `${ms}ms` }) as CSSProperties;

/* ── 01 · the model network ─────────────────────────────────────── */

function SceneModels() {
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3">
      <div className="flex min-h-0 flex-1 items-stretch gap-3 sm:gap-4">
        {/* the four models, wired out */}
        <ul className="flex min-w-0 flex-1 flex-col justify-between gap-1.5">
          {MODELS.map((model, i) => (
            <li
              key={model.name}
              className={`${css.anim} flex items-center gap-2.5 rounded-lg border border-[var(--line-1)] bg-[rgba(var(--overlay-rgb),0.035)] px-2.5 py-2`}
              style={d(i * 120)}
            >
              <span className="min-w-0 flex-1">
                <span className="flex items-baseline gap-2">
                  <span className="truncate text-[12.5px] font-semibold text-[var(--text-2)]">{model.name}</span>
                  <span className="truncate font-mono text-[9px] tracking-[0.04em] text-[var(--text-4)]">
                    {model.reads}
                  </span>
                </span>
                <span className={`${css.readBar} mt-1.5`} style={d(240 + i * 120)} />
              </span>
              <span
                className={`${css.popIn} shrink-0 rounded border px-1.5 py-[1px] font-mono text-[9.5px] font-semibold tracking-[0.08em] ${TONE[model.tone]}`}
                style={d(700 + i * 120)}
              >
                {model.tag}
              </span>
            </li>
          ))}
        </ul>

        {/* wires: pulses travel from each model into the gate */}
        <div aria-hidden className="hidden w-16 shrink-0 flex-col justify-between py-1 sm:flex">
          {MODELS.map((model, i) => (
            <span key={model.name} className="relative h-[2px] w-full rounded-full bg-[var(--line-2)]">
              <span
                className={`${css.pulseDot} absolute top-1/2 h-[5px] w-[5px] -translate-y-1/2 rounded-full bg-[var(--accent)] shadow-[0_0_8px_1px_rgba(var(--accent-rgb,240,185,11),0.55)]`}
                style={d(320 + i * 120)}
              />
            </span>
          ))}
        </div>

        {/* the gate */}
        <div
          className={`${css.anim} relative flex w-[138px] shrink-0 flex-col items-center justify-center gap-1.5 rounded-xl border border-[var(--accent)]/30 bg-[var(--accent-soft)] px-2 text-center sm:w-[150px]`}
          style={d(140)}
        >
          <span className={`${css.ring} absolute h-14 w-14 rounded-full border border-[var(--accent)]/35`} />
          <span className="relative grid h-11 w-11 place-items-center rounded-full border border-[var(--accent)]/50 bg-[var(--surface-0)]">
            <span className="font-mono text-[13px] font-bold text-[var(--accent)]">4→1</span>
          </span>
          <span className="relative font-mono text-[9.5px] leading-[1.4] tracking-[0.06em] text-[var(--accent)] uppercase">
            decision gate
          </span>
        </div>
      </div>

      <div className={`${css.fadeIn} flex items-center gap-2`} style={d(1300)}>
        <span className="inline-flex items-center gap-1.5 rounded border border-[var(--line-2)] bg-[rgba(var(--overlay-rgb),0.04)] px-2 py-[2px] font-mono text-[9.5px] tracking-[0.06em] text-[var(--text-5)] uppercase">
          <span className={`${css.blink} h-1 w-1 rounded-full bg-[var(--accent)]`} />
          reading closed bars
        </span>
        <span className="font-mono text-[9.5px] tracking-[0.06em] text-[var(--text-5)] uppercase">
          parallel · no model writes a price
        </span>
      </div>
    </div>
  );
}

/* ── 02 · the candle chart ──────────────────────────────────────── */

const VB_W = 500;
const VB_H = 196;
const PAD_L = 8;
const PAD_R = 64;
const PAD_T = 10;
const PAD_B = 26;
const PLOT_W = VB_W - PAD_L - PAD_R;
const PLOT_H = VB_H - PAD_T - PAD_B;
const PRICE_MIN = Math.floor(RAW_LOW - 2.5);
const PRICE_MAX = Math.ceil(RAW_HIGH + 3.5);
const SLOT = PLOT_W / CANDLES.length;
const BODY_W = Math.max(5, SLOT * 0.52);

const priceY = (price: number) => PAD_T + ((PRICE_MAX - price) / (PRICE_MAX - PRICE_MIN)) * PLOT_H;
const slotX = (index: number) => PAD_L + index * SLOT + SLOT / 2;

/** four gridlines across the plotted range, plus the bias level itself */
const GRID = Array.from({ length: 5 }, (_, i) => {
  const price = PRICE_MIN + ((PRICE_MAX - PRICE_MIN) * i) / 4;
  return Math.round(price * 10) / 10;
}).reverse();

const BIAS_PRICE = LAST_CLOSE - 10.6;
const ENTRY_PRICE = LAST_CLOSE - 4.6;
const SWEEP_INDEX = 9;
const TIME_LABELS = [
  { index: 1, label: "09:30" },
  { index: 9, label: "11:15" },
  { index: 17, label: "13:00" },
  { index: 24, label: "15:30" },
];

const fmt = (price: number) =>
  price.toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

function SceneChart() {
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2">
      <div className="flex items-center justify-between font-mono text-[10px] tracking-[0.1em] uppercase">
        <span className="text-[var(--text-6)]">XAUUSD · 15m · scan</span>
        <span className={`${css.fadeIn} text-[var(--info)]`} style={d(820)}>
          4h bias · long only
        </span>
      </div>

      <div className="relative min-h-[156px] flex-1 overflow-hidden rounded-xl border border-[var(--line-1)] bg-[var(--surface-0)]">
        <svg
          viewBox={`0 0 ${VB_W} ${VB_H}`}
          preserveAspectRatio="none"
          className="absolute inset-0 h-full w-full"
          role="img"
          aria-label="Illustrative 15m gold candlestick chart with a 4h bias line, a failed sweep and a scan in progress"
        >
          {/* gridlines + price axis */}
          {GRID.map((price) => (
            <g key={price}>
              <line
                x1={PAD_L}
                x2={VB_W - PAD_R}
                y1={priceY(price)}
                y2={priceY(price)}
                stroke="var(--line-2)"
                strokeWidth="0.8"
                strokeDasharray="3 5"
                opacity="0.7"
              />
              <text
                x={VB_W - PAD_R + 6}
                y={priceY(price) + 3}
                fill="var(--text-6)"
                fontSize="9"
                fontFamily="var(--font-mono)"
              >
                {fmt(price)}
              </text>
            </g>
          ))}

          {/* time axis */}
          {TIME_LABELS.map((tick) => (
            <text
              key={tick.label}
              x={slotX(tick.index)}
              y={VB_H - 8}
              textAnchor="middle"
              fill="var(--text-6)"
              fontSize="8.5"
              fontFamily="var(--font-mono)"
            >
              {tick.label}
            </text>
          ))}

          {/* candles */}
          {CANDLES.map((candle, i) => {
            const up = candle.c >= candle.o;
            const colour = up ? "var(--bull)" : "var(--bear)";
            const bodyTop = priceY(Math.max(candle.o, candle.c));
            const bodyBottom = priceY(Math.min(candle.o, candle.c));
            const x = slotX(i);
            return (
              <g key={i} className={css.candle} style={d(100 + i * 34)}>
                <line
                  x1={x}
                  x2={x}
                  y1={priceY(candle.h)}
                  y2={priceY(candle.l)}
                  stroke={colour}
                  strokeWidth="1"
                  strokeLinecap="round"
                  opacity="0.85"
                />
                <rect
                  x={x - BODY_W / 2}
                  y={bodyTop}
                  width={BODY_W}
                  height={Math.max(1.8, bodyBottom - bodyTop)}
                  fill={colour}
                  rx="0.6"
                />
              </g>
            );
          })}

          {/* the higher-timeframe bias, drawn across the closed bars */}
          <line
            className={css.drawLine}
            x1={PAD_L}
            x2={VB_W - PAD_R}
            y1={priceY(BIAS_PRICE)}
            y2={priceY(BIAS_PRICE)}
            stroke="var(--info)"
            strokeWidth="1.2"
            strokeDasharray="7 4"
          />
          <g className={css.fadeIn} style={d(1000)}>
            <rect
              x={VB_W - PAD_R + 2}
              y={priceY(BIAS_PRICE) - 5.5}
              width={PAD_R - 12}
              height="11"
              rx="2"
              fill="var(--info)"
              opacity="0.16"
            />
            <text
              x={VB_W - PAD_R + 5}
              y={priceY(BIAS_PRICE) + 2.5}
              fill="var(--info)"
              fontSize="8"
              fontFamily="var(--font-mono)"
              letterSpacing="0.4"
            >
              BIAS
            </text>
          </g>

          {/* the failed sweep the desk marks */}
          <g className={css.popIn} style={d(1420)}>
            <circle
              cx={slotX(SWEEP_INDEX)}
              cy={priceY(CANDLES[SWEEP_INDEX].l)}
              r="3.4"
              fill="none"
              stroke="var(--accent)"
              strokeWidth="1.2"
            />
            <text
              x={slotX(SWEEP_INDEX) - 4}
              y={priceY(CANDLES[SWEEP_INDEX].l) + 12}
              fill="var(--accent)"
              fontSize="8.5"
              fontFamily="var(--font-mono)"
              letterSpacing="0.5"
            >
              sweep held
            </text>
          </g>

          {/* entry, once the read is done */}
          <g className={css.fadeIn} style={d(1700)}>
            <line
              x1={PAD_L}
              x2={VB_W - PAD_R}
              y1={priceY(ENTRY_PRICE)}
              y2={priceY(ENTRY_PRICE)}
              stroke="var(--accent)"
              strokeWidth="1.1"
              strokeDasharray="5 3"
              opacity="0.9"
            />
            <rect
              x={VB_W - PAD_R + 2}
              y={priceY(ENTRY_PRICE) - 5.5}
              width={PAD_R - 12}
              height="11"
              rx="2"
              fill="var(--accent)"
              opacity="0.18"
            />
            <text
              x={VB_W - PAD_R + 5}
              y={priceY(ENTRY_PRICE) + 2.5}
              fill="var(--accent)"
              fontSize="8"
              fontFamily="var(--font-mono)"
              letterSpacing="0.4"
            >
              ENTRY
            </text>
          </g>

          {/* last price tag on the axis */}
          <g className={css.fadeIn} style={d(1900)}>
            <rect
              x={VB_W - PAD_R + 3}
              y={priceY(LAST_CLOSE) - 5.5}
              width={PAD_R - 9}
              height="12"
              rx="2"
              fill="var(--bull)"
              opacity="0.9"
            />
            <text
              x={VB_W - PAD_R + 6.5}
              y={priceY(LAST_CLOSE) + 3}
              fill="var(--surface-0)"
              fontSize="8.5"
              fontFamily="var(--font-mono)"
              fontWeight="700"
            >
              {fmt(LAST_CLOSE)}
            </text>
          </g>
        </svg>

        {/* the scan itself */}
        <span aria-hidden className={css.scanBeam} />
        <span
          className={`${css.fadeIn} absolute top-2 left-2 rounded border border-[var(--accent)]/35 bg-[var(--surface-0)]/90 px-1.5 py-[1px] font-mono text-[9px] tracking-[0.1em] text-[var(--accent)] uppercase`}
          style={d(200)}
        >
          scanning
        </span>
      </div>
    </div>
  );
}

/* ── 03 · the analytic ─────────────────────────────────────────── */

const LANES = [
  {
    name: "technical",
    tone: "var(--accent)",
    rows: [
      { label: "structure", strength: 92, ok: true },
      { label: "liquidity", strength: 78, ok: true },
      { label: "ema stack", strength: 66, ok: true },
    ],
  },
  {
    name: "fundamental",
    tone: "var(--info)",
    rows: [
      { label: "calendar", strength: 88, ok: true },
      { label: "dollar index", strength: 71, ok: true },
      { label: "sentiment", strength: 44, ok: false },
    ],
  },
] as const;

const GAUGE_R = 34;
const GAUGE_C = 2 * Math.PI * GAUGE_R;
const AGREEMENT = 0.78;

function SceneAnalytic() {
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2.5">
      <div className="grid min-h-0 flex-1 gap-3 sm:grid-cols-[1fr_auto] sm:gap-4">
        {/* the two lanes that feed the ruling */}
        <div className="grid min-w-0 grid-cols-2 gap-3 sm:gap-5">
          {LANES.map((lane, li) => (
            <div key={lane.name} className="flex min-w-0 flex-col">
              <p
                className={`${css.fadeIn} flex items-center gap-1.5 font-mono text-[9.5px] tracking-[0.16em] text-[var(--text-5)] uppercase`}
                style={d(li * 90)}
              >
                <span aria-hidden className="h-px w-3" style={{ background: lane.tone }} />
                {lane.name}
              </p>
              <ul className="mt-2 flex flex-1 flex-col justify-between gap-2">
                {lane.rows.map((row, i) => (
                  <li key={row.label} className={`${css.anim} min-w-0`} style={d(220 + (li * 3 + i) * 130)}>
                    <div className="flex items-baseline justify-between gap-2">
                      <span
                        className={`truncate text-[11.5px] ${row.ok ? "text-[var(--text-3)]" : "text-[var(--text-6)]"}`}
                      >
                        {row.label}
                      </span>
                      <span className="flex items-baseline gap-1.5">
                        {!row.ok ? (
                          <span className="rounded border border-[var(--line-2)] px-1 font-mono text-[8px] tracking-[0.06em] text-[var(--text-6)] uppercase">
                            noted
                          </span>
                        ) : null}
                        <span
                          className={`font-mono text-[9.5px] tabular-nums ${
                            row.ok ? "text-[var(--text-5)]" : "text-[var(--text-6)]"
                          }`}
                        >
                          {row.strength}
                        </span>
                      </span>
                    </div>
                    <span
                      aria-hidden
                      className="relative mt-1 block h-1.5 overflow-hidden rounded-full bg-[rgba(var(--overlay-rgb),0.12)]"
                    >
                      <span
                        className={`${css.meter} block h-full rounded-full`}
                        style={{
                          width: `${row.strength}%`,
                          background: row.ok
                            ? `linear-gradient(90deg, ${lane.tone}, rgba(var(--overlay-rgb),0.25))`
                            : "var(--line-3)",
                        }}
                      />
                      {/* the 50 line: below it a reading is context, not a signal */}
                      <span className="absolute inset-y-0 left-1/2 w-px bg-[var(--text-6)] opacity-45" />
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>

        {/* the ruling: how much the two lanes agree, and the gate's verdict */}
        <div className="flex items-center justify-center gap-4 rounded-xl border border-[var(--line-1)] bg-[rgba(var(--overlay-rgb),0.03)] px-4 py-3 sm:w-[152px] sm:flex-col sm:gap-2 sm:self-stretch sm:px-3">
          <div className="relative grid h-[84px] w-[84px] shrink-0 place-items-center">
            <svg viewBox="0 0 96 96" className="absolute inset-0 h-full w-full -rotate-90" aria-hidden>
              <circle cx="48" cy="48" r={GAUGE_R} fill="none" stroke="var(--line-2)" strokeWidth="8" />
              <circle
                className={css.gauge}
                cx="48"
                cy="48"
                r={GAUGE_R}
                fill="none"
                stroke="var(--bull)"
                strokeWidth="8"
                strokeLinecap="round"
                strokeDasharray={GAUGE_C}
                strokeDashoffset={GAUGE_C * (1 - AGREEMENT)}
              />
            </svg>
            <span className="relative font-mono text-[17px] leading-none font-bold tabular-nums text-[var(--text-1)]">
              78<span className="text-[10px] text-[var(--text-5)]">%</span>
            </span>
          </div>

          <span className="-mt-1 font-mono text-[9px] tracking-[0.14em] text-[var(--text-5)] uppercase">
            agreement
          </span>

          <div className="flex flex-col items-center gap-1.5">
            <span
              className={`${css.stamp} rounded border-2 border-[var(--bull)]/60 bg-[var(--bull-soft)] px-2.5 py-[3px] font-mono text-[11.5px] font-bold tracking-[0.14em] text-[var(--bull)] uppercase shadow-[0_6px_18px_-10px_rgba(14,203,129,0.8)]`}
              style={d(1240)}
            >
              pass
            </span>
            <p className="text-center font-mono text-[8.5px] leading-[1.7] tracking-[0.04em] text-[var(--text-5)] uppercase">
              stop 9.5 · band
              <br />
              r:r 1:2.4
              <br />
              no blackout
            </p>
          </div>
        </div>
      </div>

      {/* what the engine did with the two lanes */}
      <p
        className={`${css.fadeIn} flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-[var(--line-1)] pt-2 font-mono text-[9.5px] tracking-[0.05em] text-[var(--text-5)] uppercase`}
        style={d(1420)}
      >
        <span>2 lanes in</span>
        <span aria-hidden className="text-[var(--line-3)]">→</span>
        <span className="text-[var(--accent)]">8 engine rules applied</span>
        <span aria-hidden className="text-[var(--line-3)]">→</span>
        <span className="text-[var(--bull)]">1 ruling</span>
        <span className="ml-auto text-[var(--text-6)]">weak line kept, never averaged</span>
      </p>
    </div>
  );
}

/* ── 04 · the ticket ────────────────────────────────────────────── */

const LEVEL_ROWS = [
  { label: "entry", value: "3,731.90", tone: "var(--accent)" },
  { label: "stop", value: "3,722.40", tone: "var(--bear)" },
  { label: "tp 1", value: "3,744.60", tone: "var(--bull)" },
  { label: "tp 2", value: "3,751.60", tone: "var(--bull)" },
];

function SceneTicket() {
  return (
    <div className="relative flex min-h-0 flex-1 flex-col items-center justify-center gap-3">
      {/* the glow the card sits in */}
      <span
        aria-hidden
        className={`${css.halo} pointer-events-none absolute h-[190px] w-[80%] rounded-full bg-[var(--bull)]/15 blur-3xl`}
      />

      <div className={`${css.dropIn} relative w-full max-w-[540px] overflow-hidden rounded-2xl border border-[var(--bull)]/40 bg-[var(--surface-0)] shadow-[0_24px_60px_-30px_rgba(14,203,129,0.45)]`}>
        {/* header */}
        <div className="flex items-center gap-2.5 bg-[var(--bull-soft)] px-4 py-2.5">
          <span
            className={`${css.popIn} inline-flex items-center gap-1 rounded-md border border-[var(--bull)]/60 bg-[var(--bull)]/20 px-2 py-[2px] font-mono text-[12px] font-bold tracking-[0.12em] text-[var(--bull)]`}
            style={d(160)}
          >
            ▲ BUY
          </span>
          <span className="font-mono text-[11px] text-[var(--text-4)]">XAUUSD · 15m</span>
          <span className="ml-auto inline-flex items-center gap-1.5 font-mono text-[9.5px] tracking-[0.08em] text-[var(--text-5)] uppercase">
            <span aria-hidden className="h-1 w-1 rounded-full bg-[var(--bull)]" />
            78% · 3 of 4
          </span>
        </div>

        {/* levels */}
        <dl className="grid grid-cols-2 gap-px bg-[var(--line-1)]">
          {LEVEL_ROWS.map((level, i) => (
            <div key={level.label} className="bg-[var(--surface-0)] px-3.5 py-2">
              <dt className="font-mono text-[9px] tracking-[0.1em] text-[var(--text-6)] uppercase">{level.label}</dt>
              <dd
                className={`${css.anim} font-mono text-[13px] font-semibold tabular-nums`}
                style={{ ...d(520 + i * 120), color: level.tone }}
              >
                {level.value}
              </dd>
            </div>
          ))}
        </dl>

        {/* the path the plan expects, with the levels drawn on it */}
        <div className="px-3.5 pt-2.5">
          <svg viewBox="0 0 340 54" preserveAspectRatio="none" className={`${css.fadeIn} h-[54px] w-full`} style={d(880)} aria-hidden>
            {[
              { y: 46, label: "stop", tone: "var(--bear)" },
              { y: 30, label: "entry", tone: "var(--accent)" },
              { y: 8, label: "tp 2", tone: "var(--bull)" },
            ].map((level) => (
              <g key={level.label}>
                <line
                  x1="0"
                  x2="296"
                  y1={level.y}
                  y2={level.y}
                  stroke={level.tone}
                  strokeWidth="0.8"
                  strokeDasharray="3 4"
                  opacity="0.45"
                />
                <text
                  x="300"
                  y={level.y + 2.6}
                  fill={level.tone}
                  fontSize="8"
                  fontFamily="var(--font-mono)"
                  letterSpacing="0.4"
                >
                  {level.label}
                </text>
              </g>
            ))}
            <path
              className={css.drawLine}
              d="M2 30 C 60 29, 86 20, 126 17 S 196 12, 236 7 S 278 5, 294 4"
              fill="none"
              stroke="var(--bull)"
              strokeWidth="1.8"
              strokeLinecap="round"
            />
            <circle cx="2" cy="30" r="3" fill="var(--accent)" />
            <circle cx="294" cy="4" r="3" fill="var(--bull)" />
          </svg>
        </div>

        {/* risk line */}
        <div className="flex items-center gap-2 px-3.5 py-2.5">
          <span className="font-mono text-[9px] tracking-[0.1em] text-[var(--text-6)] uppercase">risk</span>
          <span aria-hidden className="relative h-1.5 flex-1 overflow-hidden rounded-full bg-[rgba(var(--overlay-rgb),0.12)]">
            <span className={`${css.growWidth} absolute inset-y-0 left-0 w-[29.4%] rounded-full bg-[var(--bear)]`} style={d(1000)} />
            <span
              className={`${css.growWidth} absolute inset-y-0 left-[29.4%] w-[70.6%] rounded-full bg-[var(--bull)]`}
              style={d(1100)}
            />
          </span>
          <span className="font-mono text-[10px] tabular-nums text-[var(--text-3)]">1 : 2.4</span>
          <span className="rounded border border-[var(--line-2)] px-1.5 py-[1px] font-mono text-[9px] tracking-[0.06em] text-[var(--text-5)] uppercase">
            risked 0.5r
          </span>
        </div>
      </div>

      <p
        className={`${css.fadeIn} text-center font-mono text-[9.5px] tracking-[0.08em] text-[var(--text-6)] uppercase`}
        style={d(1360)}
      >
        no order placed · the desk ends where your decision begins
      </p>
    </div>
  );
}

const SCENES = [SceneModels, SceneChart, SceneAnalytic, SceneTicket];

/* ── the film ───────────────────────────────────────────────────── */

const pad = (n: number) => String(n).padStart(2, "0");
const clock = (ms: number) => `${pad(Math.floor(ms / 60000))}:${pad(Math.floor((ms % 60000) / 1000))}`;

export function PipelineFilm() {
  const [elapsed, setElapsed] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [started, setStarted] = useState(false);
  const plate = useRef<HTMLDivElement | null>(null);

  // The playhead lives in refs, and exactly one interval owns it for the whole
  // life of the component. Keeping the clock out of effect dependencies means a
  // re-render, a strict-mode double mount, or a click can never leave a second
  // timer running that drags the film towards its end.
  const filmMs = useRef(0); // film time at the anchor
  const anchor = useRef(0); // performance.now() at the anchor
  const holdAt = useRef(0); // when the film last reached its end (loop hold)
  const running = useRef(false);
  const reducedMotion = useRef(false);

  const currentMs = useCallback(
    () => (running.current ? Math.min(TOTAL, filmMs.current + (performance.now() - anchor.current)) : filmMs.current),
    [],
  );

  const step = Math.min(STEPS.length - 1, Math.floor(elapsed / STEP_MS));

  useEffect(() => {
    reducedMotion.current = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }, []);

  // one interval, mounted once. The film loops: it holds the last frame for a
  // moment, then starts over, for as long as the plate is on screen.
  useEffect(() => {
    const id = window.setInterval(() => {
      if (!running.current) return;
      const next = filmMs.current + (performance.now() - anchor.current);
      if (next >= TOTAL) {
        if (holdAt.current === 0) holdAt.current = performance.now();
        if (performance.now() - holdAt.current >= LOOP_HOLD_MS) {
          holdAt.current = 0;
          filmMs.current = 0;
          anchor.current = performance.now();
          setElapsed(0);
          return;
        }
        setElapsed(TOTAL);
        return;
      }
      setElapsed(next);
    }, 60);
    return () => window.clearInterval(id);
  }, []);

  // one autoplay, only once the plate is on screen
  useEffect(() => {
    const host = plate.current;
    if (!host || started) return;
    const io = new IntersectionObserver(
      (entries) => {
        if (!entries.some((entry) => entry.isIntersecting)) return;
        io.disconnect();
        setStarted(true);
        if (reducedMotion.current) return;
        anchor.current = performance.now();
        running.current = true;
        setPlaying(true);
      },
      { threshold: 0.35 },
    );
    io.observe(host);
    return () => io.disconnect();
  }, [started]);

  // Picking a chapter holds the film there: a reader who clicks "03" wants to
  // look at step 3, not to be carried into step 4 three seconds later. Play
  // resumes it from that point.
  const jumpTo = useCallback((index: number) => {
    const target = Math.min(TOTAL - 1, index * STEP_MS + 10);
    holdAt.current = 0;
    filmMs.current = target;
    anchor.current = performance.now();
    setElapsed(target);
    running.current = !reducedMotion.current;
    setPlaying(running.current);
  }, []);

  const Scene = SCENES[step];
  const current = STEPS[step];

  const chapters = useMemo(
    () =>
      STEPS.map((_, index) => {
        const start = index * STEP_MS;
        const end = start + STEP_MS;
        if (elapsed >= end) return { state: "done" as const, width: 100 };
        if (elapsed <= start) return { state: "pending" as const, width: 0 };
        return { state: "active" as const, width: ((elapsed - start) / STEP_MS) * 100 };
      }),
    [elapsed],
  );

  return (
    <section id="how" className="relative scroll-mt-24 overflow-hidden border-t border-[var(--line-1)]">
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-0 h-px bg-[linear-gradient(90deg,transparent,rgba(var(--accent-rgb,240,185,11),0.35),transparent)]"
      />

      <div className="mx-auto max-w-7xl px-5 py-14 sm:px-8 sm:py-28">
        <SectionHead
          index="02"
          eyebrow="The pipeline"
          title="Four steps from candles"
          accent="to a signal."
          sub="Watch the whole routine: the model panel reads, the chart is scanned, the engine rules on the two schools, and only then does a card leave the desk. Click any step to jump to it."
          aside={
            <p className="max-w-[21rem] border-l border-[var(--line-2)] pl-5 font-mono text-[12px] leading-[1.7] tracking-[0.05em] text-[var(--text-6)] uppercase">
              the same four steps on every instrument, every timeframe, every plan
            </p>
          }
        />

        <div
          ref={plate}
          data-playing={playing}
          className={`${css.film} mt-12`}
        >
          <span aria-hidden className={css.sheen} />
          <span aria-hidden className={css.topRail}>
            <span style={{ width: `${(elapsed / TOTAL) * 100}%` }}>
              <span className={css.topKnob} />
            </span>
          </span>

          {/* chrome */}
          <div className="relative flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-[var(--line-1)] px-4 py-2.5 sm:px-5">
            <span aria-hidden className="flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-[var(--bear)]/55" />
              <span className="h-2 w-2 rounded-full bg-[var(--accent)]/55" />
              <span className="h-2 w-2 rounded-full bg-[var(--bull)]/55" />
            </span>
            <span className="font-mono text-[10.5px] tracking-[0.14em] text-[var(--text-5)] uppercase">
              sabay · pipeline
            </span>
            <span className="ml-auto inline-flex items-center gap-2 font-mono text-[10px] tracking-[0.12em] uppercase">
              <span
                className={`relative h-1.5 w-1.5 rounded-full ${
                  playing ? "bg-[var(--accent)] text-[var(--accent)]" : "bg-[var(--text-6)]"
                } ${playing ? css.pulse : ""}`}
              />
              <span className={playing ? "text-[var(--text-3)]" : "text-[var(--text-6)]"}>
                {playing ? "playing" : elapsed > 0 ? "paused" : "queued"}
              </span>
              <span aria-hidden className={`text-[var(--text-6)] ${playing ? css.spinLoop : ""}`}>
                ↻
              </span>
              <span className="tabular-nums text-[var(--text-6)]">
                {clock(elapsed)} / {clock(TOTAL)}
              </span>
            </span>
          </div>

          {/* body: chapters + stage */}
          <div className="relative grid lg:grid-cols-[minmax(0,290px)_minmax(0,1fr)]">
            <ol className="order-2 flex flex-col border-t border-[var(--line-1)] p-3 sm:p-4 lg:order-1 lg:border-t-0 lg:border-r">
              {STEPS.map((item, index) => {
                const active = index === step;
                const chapter = chapters[index];
                return (
                  <li key={item.n}>
                    <button
                      type="button"
                      onClick={() => jumpTo(index)}
                      aria-current={active ? "step" : undefined}
                      className={`group relative w-full rounded-xl px-2.5 py-2.5 text-left transition-all duration-300 ${
                        active
                          ? "bg-[rgba(var(--overlay-rgb),0.07)] shadow-[inset_0_0_0_1px_rgba(var(--accent-rgb,240,185,11),0.18)]"
                          : "hover:bg-[rgba(var(--overlay-rgb),0.035)]"
                      }`}
                    >
                      {index < STEPS.length - 1 ? (
                        <span
                          aria-hidden
                          className="absolute top-[38px] left-[23px] h-[calc(100%-30px)] w-[1.5px] rounded-full bg-[var(--line-3)]"
                        >
                          <span
                            className="block w-px bg-[var(--bull)] transition-[height] duration-200"
                            style={{ height: chapter.state === "done" ? "100%" : `${chapter.width}%` }}
                          />
                        </span>
                      ) : null}
                      <span className="flex items-center gap-2.5">
                        <span
                          className={`grid h-7 w-7 shrink-0 place-items-center rounded-full border font-mono text-[11px] font-semibold tabular-nums transition-colors ${active ? css.badgeLive : ""} ${
                            active
                              ? "border-[var(--accent)]/50 bg-[var(--accent-soft)] text-[var(--accent)]"
                              : chapter.state === "done"
                                ? "border-[var(--bull)]/40 bg-[var(--bull-soft)] text-[var(--bull)]"
                                : "border-[var(--line-3)] text-[var(--text-5)]"
                          }`}
                        >
                          {index + 1}
                        </span>
                        <span className="min-w-0">
                          <span
                            className={`block font-mono text-[8.5px] tracking-[0.14em] uppercase ${
                              active ? "text-[var(--accent)]" : "text-[var(--text-6)]"
                            }`}
                          >
                            step {index + 1}
                          </span>
                          <span
                            className={`block truncate text-[13.5px] font-semibold ${
                              active ? "text-[var(--text-1)]" : "text-[var(--text-3)]"
                            }`}
                          >
                            {item.title}
                          </span>
                          <span
                            className={`block truncate font-mono text-[9.5px] tracking-[0.08em] uppercase ${
                              active ? "text-[var(--text-4)]" : "text-[var(--text-6)]"
                            }`}
                          >
                            {item.detail}
                          </span>
                        </span>
                      </span>
                      <span className={`${css.chapter} mt-2`} data-state={chapter.state}>
                        <span style={{ width: `${chapter.width}%` }} />
                      </span>
                    </button>
                  </li>
                );
              })}

              <p className="mt-auto flex items-start gap-1.5 border-t border-[var(--line-1)] px-2.5 pt-3 font-mono text-[10px] leading-[1.6] tracking-[0.04em] text-[var(--text-4)] uppercase">
                <span aria-hidden className="text-[var(--accent)]">▸</span>
loops while on screen · click a step to jump
              </p>
            </ol>

            <div className="order-1 min-w-0 lg:order-2">
              <div className={`${css.stage} flex min-h-[264px] flex-1 flex-col px-4 py-5 sm:px-6 sm:py-6`}>
                <span aria-hidden className={css.aura} data-step={step} />
                <div key={step} className={`${css.scene} ${css.sceneIn} relative flex flex-1 flex-col`}>
                  <Scene />
                </div>
              </div>

              {/* caption for the step on screen */}
              <div key={`caption-${step}`} className={`${css.fadeIn} border-t border-[var(--line-1)] px-4 py-4 sm:px-6`}>
                <div className="flex flex-wrap items-baseline gap-x-3.5 gap-y-1">
                  <span className="font-mono text-[11px] tabular-nums text-[var(--accent)]">{current.n}</span>
                  <h3 className="font-display text-[18px] font-semibold tracking-[-0.01em] text-[var(--text-1)]">
                    {current.title}
                  </h3>
                  <span className="text-[13.5px] font-medium text-[var(--accent)]">{current.lead}</span>
                </div>
                <p className="mt-1.5 max-w-[62ch] text-[14px] leading-[1.65] text-[var(--text-4)]">{current.body}</p>
              </div>
            </div>
          </div>

          {/* footer: where we are, how far in, and the honest note */}
          <div className="relative flex flex-wrap items-center gap-3 border-t border-[var(--line-1)] px-4 py-3 sm:px-5">
            <span className="inline-flex items-center gap-2 rounded-lg border border-[var(--accent)]/35 bg-[var(--accent-soft)] px-2.5 py-1.5 font-mono text-[10.5px] tracking-[0.1em] text-[var(--accent)] uppercase">
              <span aria-hidden className={css.stepDot} />
              step {step + 1} of {STEPS.length}
            </span>

            <span
              role="progressbar"
              aria-label="Pipeline progress"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={Math.round((elapsed / TOTAL) * 100)}
              className="relative mx-1 hidden h-1.5 min-w-[140px] flex-1 rounded-full bg-[var(--line-3)]/60 sm:block"
            >
              <span
                className="absolute inset-y-0 left-0 rounded-full bg-[var(--accent)]"
                style={{ width: `${(elapsed / TOTAL) * 100}%` }}
              />
              {STEPS.slice(1).map((_, i) => (
                <span
                  key={i}
                  aria-hidden
                  className="absolute top-1/2 h-3.5 w-[2px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-[var(--text-6)]"
                  style={{ left: `${((i + 1) / STEPS.length) * 100}%` }}
                />
              ))}
              <span
                aria-hidden
                className="absolute top-1/2 h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border border-[var(--accent)] bg-[var(--surface-0)] shadow-[0_0_10px_1px_rgba(var(--accent-rgb,240,185,11),0.5)]"
                style={{ left: `${(elapsed / TOTAL) * 100}%` }}
              />
            </span>

            <span className="ml-auto font-mono text-[10.5px] tracking-[0.06em] text-[var(--text-5)] uppercase sm:ml-0">
              illustrative example · nothing is executed
            </span>
          </div>

          <p aria-live="polite" className="sr-only">
            Step {step + 1} of {STEPS.length}: {current.title}
          </p>
        </div>
      </div>
    </section>
  );
}
