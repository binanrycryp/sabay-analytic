"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties } from "react";
import { Check, Minus, Pause, Play, RotateCcw } from "lucide-react";

import { SectionHead } from "@/components/marketing/section-head";
import css from "./pipeline-film.module.css";

/**
 * The pipeline, played like a short film.
 *
 * Four chapters, ~2.6s each, on a plate that looks like the desk: models read,
 * the chart is drawn, the engine ticks its checks, and the signal drops. The
 * timeline is one number (`elapsed`), so scrubbing, the chapter bars and the
 * scene that is on screen can never disagree.
 *
 * Rules kept from the rest of the page:
 *   - it is CSS motion over React state, no animation library;
 *   - autoplay happens once, when the plate is actually on screen;
 *   - `prefers-reduced-motion` shows every scene in its finished state and
 *     never starts the clock;
 *   - every colour is a theme token, so light mode needs no extra rules;
 *   - the numbers are an illustrative example and the plate says so.
 */

const STEP_MS = 2600;

const STEPS = [
  {
    n: "01",
    title: "LLMs working",
    lead: "Four models, one closed candle.",
    body: "Technical, fundamental, sentiment and news analysts read the same bars in parallel. Each returns a bias and the evidence behind it — no model is allowed to invent a price.",
    detail: "4 analysts · parallel",
  },
  {
    n: "02",
    title: "Reading the chart",
    lead: "Structure decides the side.",
    body: "Higher-timeframe direction, swings, sweeps and equal highs are measured on the live feed. A setup that argues with the bias is refused, never averaged.",
    detail: "structure · liquidity · atr",
  },
  {
    n: "03",
    title: "Technical + fundamental",
    lead: "The engine has the last word.",
    body: "The reports are checked against the deterministic rules: stop band, R:R floor, calendar blackout, risk budget. A failed check is written down and the card is refused.",
    detail: "8 checks · r:r 1:1.35",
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

const PANEL = [
  { name: "Technical", tag: "BULLISH", tone: "bull" },
  { name: "Fundamental", tag: "NEUTRAL", tone: "flat" },
  { name: "Sentiment", tag: "BEARISH", tone: "bear" },
  { name: "News", tag: "NEUTRAL", tone: "flat" },
] as const;

const TONE: Record<string, string> = {
  bull: "text-[var(--bull)] border-[var(--bull)]/40 bg-[var(--bull-soft)]",
  bear: "text-[var(--bear)] border-[var(--bear)]/40 bg-[var(--bear-soft)]",
  flat: "text-[var(--text-4)] border-[var(--line-2)] bg-[rgba(var(--overlay-rgb),0.05)]",
};

const CHECKS = [
  { side: "technical", label: "Break + retest holding above mid-range", ok: true },
  { side: "technical", label: "Liquidity sweep at 3,728 absorbed", ok: true },
  { side: "fundamental", label: "No top-tier release inside the window", ok: true },
  { side: "fundamental", label: "Sentiment crowded — noted, not vetoed", ok: false },
] as const;

const LEVELS = [
  { label: "Entry", value: "3,731.90" },
  { label: "Stop", value: "3,722.40" },
  { label: "TP 1", value: "3,744.60" },
  { label: "TP 2", value: "3,751.60" },
];

const d = (ms: number) => ({ "--d": `${ms}ms` }) as CSSProperties;

/* ── scenes ─────────────────────────────────────────────────────── */

function ScenePanel() {
  return (
    <div className="flex min-h-0 flex-1 flex-col justify-between gap-4">
      <div className="grid flex-1 grid-cols-2 gap-2 sm:grid-cols-4 sm:gap-2.5">
        {PANEL.map((agent, i) => (
          <div
            key={agent.name}
            className={`${css.anim} flex min-h-[112px] flex-col justify-between rounded-xl border border-[var(--line-1)] bg-[rgba(var(--overlay-rgb),0.035)] p-3.5`}
            style={d(i * 110)}
          >
            <p className="text-[12.5px] font-semibold text-[var(--text-2)]">{agent.name}</p>
            <p className="font-mono text-[9px] tracking-[0.08em] text-[var(--text-6)] uppercase">reading h1 · m15</p>
            <div className={`${css.readBar} mt-2`} style={d(180 + i * 110)} />
            <span
              className={`${css.popIn} mt-2 inline-block rounded border px-1.5 py-[1px] font-mono text-[10px] font-semibold tracking-[0.08em] ${TONE[agent.tone]}`}
              style={d(640 + i * 110)}
            >
              {agent.tag}
            </span>
          </div>
        ))}
      </div>

      <div className={`${css.fadeIn} flex items-center gap-3`} style={d(1240)}>
        <span className="font-mono text-[10.5px] tracking-[0.1em] text-[var(--text-6)] uppercase">
          4 reports in
        </span>
        <span aria-hidden className={`${css.growRight} h-px flex-1 bg-[var(--line-2)]`} style={d(1300)} />
        <span className="rounded border border-[var(--accent)]/35 bg-[var(--accent-soft)] px-2 py-[2px] font-mono text-[10.5px] font-semibold tracking-[0.08em] text-[var(--accent)]">
          1 decision
        </span>
      </div>
    </div>
  );
}

function SceneChart() {
  const bars = [34, 48, 40, 59, 51, 68, 60, 74, 66, 81, 73, 88];
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2">
      <div className="flex items-center justify-between font-mono text-[10px] tracking-[0.1em] text-[var(--text-6)] uppercase">
        <span>closed bars · 15m</span>
        <span className={`${css.fadeIn} text-[var(--info)]`} style={d(780)}>
          4h bias · long only
        </span>
      </div>

      <div className="relative min-h-[150px] flex-1 overflow-hidden rounded-xl border border-[var(--line-1)] bg-[var(--surface-0)] px-3 pt-4 pb-3">
        <div className="flex h-full items-end gap-[5px]">
          {bars.map((height, i) => (
            <span
              key={i}
              className={`${css.growUp} flex-1 rounded-[2px] bg-[linear-gradient(180deg,rgba(240,185,11,0.82),rgba(240,185,11,0.2))]`}
              style={{ height: `${height}%`, ...d(i * 55) }}
            />
          ))}
        </div>

        <span
          aria-hidden
          className={`${css.growRight} absolute inset-x-3 top-[24%] h-px bg-[var(--info)]/70`}
          style={d(720)}
        />
        <span
          className={`${css.popIn} absolute top-[24%] left-3 -translate-y-[135%] rounded border border-[var(--info)]/45 bg-[var(--surface-0)] px-1.5 py-[1px] font-mono text-[9px] tracking-[0.1em] text-[var(--info)] uppercase`}
          style={d(900)}
        >
          4h bias
        </span>
        <span
          className={`${css.popIn} absolute bottom-[16%] left-[46%] h-1.5 w-1.5 rounded-full bg-[var(--accent)] shadow-[0_0_10px_2px_rgba(240,185,11,0.55)]`}
          style={d(1080)}
        />
        <span
          className={`${css.fadeIn} absolute bottom-[8%] left-[52%] font-mono text-[9px] tracking-[0.08em] text-[var(--accent)] uppercase`}
          style={d(1180)}
        >
          sweep held
        </span>
      </div>
    </div>
  );
}

function SceneChecks() {
  return (
    <div className="flex min-h-0 flex-1 flex-col justify-between gap-4">
      <div className="grid flex-1 gap-2.5 sm:grid-cols-2 sm:gap-3">
        {CHECKS.map((check, i) => (
          <div
            key={check.label}
            className={`${css.anim} flex items-start gap-2.5 rounded-xl border border-[var(--line-1)] bg-[rgba(var(--overlay-rgb),0.03)] px-3 py-2.5`}
            style={d(i * 190)}
          >
            <span
              aria-hidden
              className={`${css.popIn} mt-[1px] grid h-4 w-4 shrink-0 place-items-center rounded-full border ${
                check.ok
                  ? "border-[var(--bull)]/45 bg-[var(--bull-soft)] text-[var(--bull)]"
                  : "border-[var(--line-3)] bg-[rgba(var(--overlay-rgb),0.06)] text-[var(--text-6)]"
              }`}
              style={d(i * 190 + 120)}
            >
              {check.ok ? <Check size={10} strokeWidth={3.2} /> : <Minus size={10} strokeWidth={3.2} />}
            </span>
            <div className="min-w-0">
              <p className="font-mono text-[9px] tracking-[0.1em] text-[var(--text-6)] uppercase">{check.side}</p>
              <p
                className={`mt-0.5 text-[12.5px] leading-[1.45] ${
                  check.ok ? "text-[var(--text-3)]" : "text-[var(--text-6)]"
                }`}
              >
                {check.label}
              </p>
            </div>
          </div>
        ))}
      </div>

      <div
        className={`${css.fadeIn} flex flex-wrap items-center gap-2 border-t border-[var(--line-1)] pt-3`}
        style={d(1080)}
      >
        {["stop 9.5 USD · inside band", "r:r 1:2.4 · above floor", "no blackout"].map((item, i) => (
          <span
            key={item}
            className={`${css.anim} rounded border border-[var(--bull)]/30 bg-[var(--bull-soft)] px-2 py-[2px] font-mono text-[10px] tracking-[0.05em] text-[var(--bull)]`}
            style={d(1160 + i * 140)}
          >
            {item}
          </span>
        ))}
      </div>
    </div>
  );
}

function SceneDrop() {
  return (
    <div className="flex min-h-0 flex-1 flex-col justify-center gap-3">
      <div className={`${css.anim} overflow-hidden rounded-xl border border-[var(--bull)]/35 bg-[var(--bull-soft)]`}>
        <div className="flex flex-wrap items-center gap-2.5 border-b border-[var(--bull)]/20 px-4 py-2.5">
          <span
            className={`${css.popIn} rounded border border-[var(--bull)]/50 bg-[var(--bull-soft)] px-2.5 py-[2px] font-mono text-[12px] font-bold tracking-[0.12em] text-[var(--bull)]`}
            style={d(140)}
          >
            ▲ BUY
          </span>
          <span className="font-mono text-[11px] text-[var(--text-4)]">XAUUSD · 15m</span>
          <span
            className={`${css.fadeIn} ml-auto font-mono text-[10px] tracking-[0.1em] text-[var(--text-6)] uppercase`}
            style={d(260)}
          >
            confidence 78%
          </span>
        </div>

        <dl className="grid grid-cols-2 gap-px bg-[var(--bull)]/[0.13] sm:grid-cols-4">
          {LEVELS.map((level, i) => (
            <div key={level.label} className="bg-[var(--surface-0)] px-3 py-2.5" style={d(560 + i * 130)}>
              <dt className="font-mono text-[9px] tracking-[0.1em] text-[var(--text-6)] uppercase">{level.label}</dt>
              <dd
                className={`${css.anim} font-mono text-[12.5px] font-semibold tabular-nums text-[var(--text-1)]`}
                style={d(600 + i * 130)}
              >
                {level.value}
              </dd>
            </div>
          ))}
        </dl>

        <div className="flex items-center gap-2 px-4 py-2.5">
          <span className="font-mono text-[9px] tracking-[0.1em] text-[var(--text-6)] uppercase">risk</span>
          <span aria-hidden className="relative h-1.5 flex-1 overflow-hidden rounded-full bg-[rgba(var(--overlay-rgb),0.12)]">
            <span
              className={`${css.growWidth} absolute inset-y-0 left-0 w-[34%] rounded-full bg-[var(--bear)]`}
              style={d(1040)}
            />
            <span
              className={`${css.growWidth} absolute inset-y-0 left-[34%] w-[66%] rounded-full bg-[var(--bull)]`}
              style={d(1140)}
            />
          </span>
          <span className="font-mono text-[10px] tabular-nums text-[var(--text-4)]">1 : 2.4</span>
        </div>
      </div>

      <p
        className={`${css.fadeIn} text-center font-mono text-[10px] tracking-[0.08em] text-[var(--text-6)] uppercase`}
        style={d(1420)}
      >
        no order placed · the desk ends where your decision begins
      </p>
    </div>
  );
}

const SCENES = [ScenePanel, SceneChart, SceneChecks, SceneDrop];

/* ── the film ───────────────────────────────────────────────────── */

const pad = (n: number) => String(n).padStart(2, "0");
const clock = (ms: number) => `${pad(Math.floor(ms / 60000))}:${pad(Math.floor((ms % 60000) / 1000))}`;

export function PipelineFilm() {
  const [elapsed, setElapsed] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [started, setStarted] = useState(false);
  // bumped whenever the playhead is moved by hand, so the running clock
  // re-anchors instead of overwriting the jump
  const [runKey, setRunKey] = useState(0);
  const plate = useRef<HTMLDivElement | null>(null);
  const elapsedRef = useRef(0);
  // a reader who paused stays paused when they click a chapter
  const userPaused = useRef(false);

  const reducedMotion = useRef(false);
  const finished = elapsed >= TOTAL;
  const step = Math.min(STEPS.length - 1, Math.floor(elapsed / STEP_MS));

  useEffect(() => {
    reducedMotion.current = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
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
        if (!reducedMotion.current) setPlaying(true);
      },
      { threshold: 0.35 },
    );
    io.observe(host);
    return () => io.disconnect();
  }, [started]);

  useEffect(() => {
    elapsedRef.current = elapsed;
  }, [elapsed]);

  // One clock, read from a timestamp rather than accumulated ticks: a second
  // interval (React strict mode mounts effects twice in development) computes
  // the same value instead of doubling the speed, and a throttled tab cannot
  // make the film drift out of sync with its chapter bars.
  useEffect(() => {
    if (!playing) return;
    const from = elapsedRef.current;
    const startedAt = performance.now();
    const id = window.setInterval(() => {
      const next = Math.min(TOTAL, from + (performance.now() - startedAt));
      setElapsed(next);
      if (next >= TOTAL) setPlaying(false);
    }, 60);
    return () => window.clearInterval(id);
  }, [playing, runKey]);

  const jumpTo = useCallback((index: number) => {
    setElapsed(index * STEP_MS + 10);
    setRunKey((key) => key + 1);
    setPlaying(!userPaused.current);
  }, []);

  const toggle = useCallback(() => {
    if (finished) {
      userPaused.current = false;
      setElapsed(0);
      setRunKey((key) => key + 1);
      setPlaying(true);
      return;
    }
    userPaused.current = playing;
    if (!playing) setRunKey((key) => key + 1);
    setPlaying((current) => !current);
  }, [finished, playing]);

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

      <div className="mx-auto max-w-7xl px-5 py-20 sm:px-8 sm:py-28">
        <SectionHead
          index="02"
          eyebrow="The pipeline"
          title="Four steps from candles"
          accent="to a signal."
          sub="Watch the whole routine: models read, the chart is drawn, the rules approve or refuse, and only then does a card leave the desk. Click any step to jump to it."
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
                {finished ? "ready" : playing ? "playing" : elapsed > 0 ? "paused" : "queued"}
              </span>
              <span className="tabular-nums text-[var(--text-6)]">
                {clock(elapsed)} / {clock(TOTAL)}
              </span>
            </span>
          </div>

          {/* body: chapters + stage */}
          <div className="relative grid lg:grid-cols-[minmax(0,290px)_minmax(0,1fr)]">
            <ol className="order-2 border-t border-[var(--line-1)] p-3 sm:p-4 lg:order-1 lg:border-t-0 lg:border-r">
              {STEPS.map((item, index) => {
                const active = index === step;
                const chapter = chapters[index];
                return (
                  <li key={item.n}>
                    <button
                      type="button"
                      onClick={() => jumpTo(index)}
                      aria-current={active ? "step" : undefined}
                      className={`group w-full rounded-xl px-2.5 py-2.5 text-left transition-colors ${
                        active
                          ? "bg-[rgba(var(--overlay-rgb),0.06)]"
                          : "hover:bg-[rgba(var(--overlay-rgb),0.035)]"
                      }`}
                    >
                      <span className="flex items-center gap-2.5">
                        <span
                          className={`grid h-6 w-6 shrink-0 place-items-center rounded-full border font-mono text-[10.5px] tabular-nums transition-colors ${
                            active
                              ? "border-[var(--accent)]/50 bg-[var(--accent-soft)] text-[var(--accent)]"
                              : chapter.state === "done"
                                ? "border-[var(--bull)]/40 bg-[var(--bull-soft)] text-[var(--bull)]"
                                : "border-[var(--line-2)] text-[var(--text-6)]"
                          }`}
                        >
                          {item.n}
                        </span>
                        <span className="min-w-0">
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

              <p className="mt-2 flex items-start gap-1.5 border-t border-[var(--line-1)] px-2.5 pt-3 font-mono text-[10px] leading-[1.6] tracking-[0.04em] text-[var(--text-5)] uppercase">
                <span aria-hidden className="text-[var(--accent)]">▸</span>
                plays once on screen · click a chapter to jump
              </p>
            </ol>

            <div className="order-1 min-w-0 lg:order-2">
              <div className={`${css.stage} flex min-h-[264px] flex-1 flex-col px-4 py-5 sm:px-6 sm:py-6`}>
                <div key={step} className={`${css.scene} relative flex flex-1 flex-col`}>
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

          {/* controls */}
          <div className="relative flex flex-wrap items-center gap-3 border-t border-[var(--line-1)] px-4 py-3 sm:px-5">
            <button
              type="button"
              onClick={toggle}
              aria-label={finished ? "Replay the pipeline" : playing ? "Pause the pipeline" : "Play the pipeline"}
              className="inline-flex items-center gap-2 rounded-xl border border-[var(--accent)]/40 bg-[var(--accent-soft)] px-3.5 py-2 text-[13px] font-semibold text-[var(--accent)] transition-colors hover:border-[var(--accent)]/70 hover:bg-[var(--accent)]/[0.18]"
            >
              {finished ? <RotateCcw size={13} aria-hidden /> : playing ? <Pause size={13} aria-hidden /> : <Play size={13} aria-hidden />}
              {finished ? "Replay" : playing ? "Pause" : "Play"}
            </button>

            <span className="font-mono text-[10.5px] tracking-[0.1em] text-[var(--text-6)] uppercase">
              step {step + 1} of {STEPS.length}
            </span>

            <span
              role="progressbar"
              aria-label="Pipeline progress"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={Math.round((elapsed / TOTAL) * 100)}
              className="relative mx-1 hidden h-1.5 min-w-[140px] flex-1 rounded-full bg-[var(--line-2)] sm:block"
            >
              <span
                className="absolute inset-y-0 left-0 rounded-full bg-[var(--accent)]"
                style={{ width: `${(elapsed / TOTAL) * 100}%` }}
              />
              <span
                aria-hidden
                className="absolute top-1/2 h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border border-[var(--accent)] bg-[var(--surface-0)]"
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
