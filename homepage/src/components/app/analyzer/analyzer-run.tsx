"use client";

import { Check, CircleDashed, Loader2, ScanLine } from "lucide-react";
import { cn } from "@/lib/utils";

export type RunStep = { key: string; label: string };
export type DoneStep = { key: string; label: string; at: number; detail: Record<string, unknown> };

/**
 * One line per stage: what the desk is actually doing while that step is on
 * screen. Read-only copy — the state itself still comes from the job payload.
 */
const HINTS: Record<string, string> = {
  upload: "Screenshot received and queued for the vision pass.",
  vision: "Reading the price axis, candles and labels from your picture.",
  candles: "Turning the picture into an OHLC series.",
  agents: "Technical, fundamental, sentiment, news and risk desks read the same bars.",
  htf: "The higher timeframe confirms or contradicts the plan.",
  signal: "Building entry, stop and targets, then testing the risk gate.",
  verdict: "Writing the verdict and its evidence to the record.",
};

function clock(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

function duration(ms: number): string | null {
  if (!Number.isFinite(ms) || ms <= 0) return null;
  if (ms < 950) return `${Math.round(ms)}ms`;
  return `${(ms / 1000).toFixed(1)}s`;
}

/**
 * The read, while it runs.
 *
 * Every number here is a step the backend actually reported — the animation
 * decorates real progress, it does not stand in for it. The scan viewport
 * previews the screenshot, the segmented bar shows which stage the desk is on,
 * and the timeline below fills in stage by stage with what each step produced.
 */
export function AnalyzerRun({
  steps,
  done,
  stage,
  stageLabel,
  elapsedMs,
  thumbnail,
}: {
  steps: RunStep[];
  done: DoneStep[];
  stage: string;
  stageLabel: string;
  elapsedMs: number;
  thumbnail?: string | null;
}) {
  // A stage can be reported twice (e.g. the vision quality check) — keep the
  // most recent report for its detail and timestamp.
  const latest = new Map<string, DoneStep>();
  for (const row of done) latest.set(row.key, row);

  const finished = new Set(done.map((step) => step.key));
  const total = steps.length || 1;
  const pendingIndex = steps.findIndex((step) => !finished.has(step.key));
  const currentIndex = pendingIndex === -1 ? Math.max(0, total - 1) : pendingIndex;
  const currentStep = steps[currentIndex];
  const currentKey = currentStep?.key ?? stage;
  const completed = steps.filter((step) => finished.has(step.key)).length;
  const active = completed < total;
  const pct = Math.round((active ? Math.min(1, (completed + 0.42) / total) : 1) * 100);
  const hint = HINTS[currentKey] ?? "Working through the chart…";

  // Duration per stage, from the timestamps the backend stamps on each report.
  const atFor = (index: number): number | null => {
    for (let i = index; i >= 0; i--) {
      const at = latest.get(steps[i]?.key)?.at;
      if (typeof at === "number" && at > 0) return at;
    }
    return null;
  };

  const chipsFor = (step: RunStep): string[] => {
    const detail = latest.get(step.key)?.detail ?? {};
    const chips: string[] = [];
    if (step.key === "upload" && typeof detail.symbol === "string") {
      chips.push(`${detail.symbol}${typeof detail.timeframe === "string" ? ` · ${detail.timeframe}` : ""}`);
    }
    if (step.key === "candles" && typeof detail.count === "number") chips.push(`${detail.count} candles`);
    if (step.key === "vision" && detail.cached === true) chips.push("cached");
    if (step.key === "agents" && typeof detail.source === "string") chips.push(String(detail.source));
    if (step.key === "verdict" && typeof detail.decision === "string") {
      chips.push(String(detail.decision).replace("_", " "));
    }
    return chips;
  };

  return (
    <section
      className="overflow-hidden rounded-xl border border-[#f2f5f9]/[0.10] bg-[#151a22]"
      role="status"
      aria-live="polite"
      aria-busy="true"
    >
      {/* ── scan viewport + live status ─────────────────────────────── */}
      <div className="flex flex-col gap-4 border-b border-[#f2f5f9]/[0.08] p-3.5 sm:flex-row sm:gap-4">
        <div className="relative h-[126px] w-full shrink-0 overflow-hidden rounded-lg border border-[#f2f5f9]/[0.12] bg-[#0e1218] sm:h-[124px] sm:w-[186px]">
          {thumbnail ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={thumbnail}
              alt="The screenshot being read"
              className="h-full w-full object-cover opacity-[0.88]"
            />
          ) : (
            <span className="grid h-full w-full place-items-center text-[#5C6055]">
              <ScanLine className="h-5 w-5" />
            </span>
          )}
          <span aria-hidden className="ax-grid pointer-events-none absolute inset-0" />
          <span aria-hidden className="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#0b0f15]/55 via-transparent to-[#0b0f15]/35" />
          <span aria-hidden className="ax-scanbeam pointer-events-none" />

          {/* reticle corners */}
          <span aria-hidden className="pointer-events-none absolute top-1.5 left-1.5 h-3 w-3 rounded-tl border-t border-l border-[#2fbc92]/70" />
          <span aria-hidden className="pointer-events-none absolute top-1.5 right-1.5 h-3 w-3 rounded-tr border-t border-r border-[#2fbc92]/70" />
          <span aria-hidden className="pointer-events-none absolute bottom-1.5 left-1.5 h-3 w-3 rounded-bl border-b border-l border-[#2fbc92]/70" />
          <span aria-hidden className="pointer-events-none absolute right-1.5 bottom-1.5 h-3 w-3 rounded-br border-r border-b border-[#2fbc92]/70" />

          <span className="absolute bottom-1.5 left-1/2 inline-flex -translate-x-1/2 items-center gap-1 rounded-full bg-[#0b0f15]/80 px-2 py-[3px] font-mono text-[10px] tracking-[0.14em] text-[#2fbc92] uppercase backdrop-blur-sm">
            <span className="relative flex h-1.5 w-1.5">
              <span className="ax-node-pulse absolute inset-0 rounded-full bg-[#2fbc92]" />
              <span className="relative h-1.5 w-1.5 rounded-full bg-[#2fbc92]" />
            </span>
            scanning
          </span>
        </div>

        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <span className="relative flex h-2 w-2 shrink-0">
              <span className="ax-node-pulse absolute inset-0 rounded-full bg-[#2fbc92]" />
              <span className="relative h-2 w-2 rounded-full bg-[#2fbc92]" />
            </span>
            <p className="font-mono text-[11px] tracking-[0.16em] text-[#2fbc92] uppercase">Analyzing chart</p>
            <span className="ml-auto inline-flex items-baseline gap-1.5 font-mono tabular-nums">
              <span className="text-[22px] leading-none font-semibold tracking-[-0.02em] text-[#f2f5f9]">
                {clock(elapsedMs)}
              </span>
              <span className="text-[11px] tracking-[0.08em] text-[#7c8794] uppercase">elapsed</span>
            </span>
          </div>

          <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-0.5">
            <h3 className="text-[17px] leading-tight font-semibold tracking-[-0.015em] text-[#f2f5f9]">
              {stageLabel || "Analysing"}
            </h3>
            <span aria-hidden className="inline-flex items-end gap-[3px] pb-[4px]">
              {[0, 1, 2].map((i) => (
                <i
                  key={i}
                  className="ax-dot h-[3px] w-[3px] rounded-full bg-[var(--accent)]"
                  style={{ animationDelay: `${i * 0.16}s` }}
                />
              ))}
            </span>
          </div>
          <p className="mt-1 text-[13px] leading-relaxed text-[#9aa6b5]">{hint}</p>

          {/* segmented progress: one segment per planned stage */}
          <div className="mt-3 flex gap-1" aria-hidden>
            {steps.map((step, index) => {
              const isDone = finished.has(step.key);
              const isCurrent = index === currentIndex && !isDone;
              return (
                <span
                  key={`${step.key}-${index}`}
                  className={cn(
                    "relative h-[5px] flex-1 overflow-hidden rounded-full",
                    isDone ? "bg-[#2fbc92]" : isCurrent ? "bg-[#2fbc92]/[0.16]" : "bg-[#f2f5f9]/[0.08]",
                  )}
                >
                  {isCurrent ? (
                    <span className="ax-bar absolute inset-0 rounded-full bg-[linear-gradient(90deg,rgba(47,188,146,0)_0%,rgba(47,188,146,0.85)_42%,rgba(255,215,94,0.85)_52%,rgba(47,188,146,0.7)_62%,rgba(47,188,146,0)_100%)]" />
                  ) : null}
                </span>
              );
            })}
          </div>
          <div className="mt-1.5 flex items-center justify-between font-mono text-[11px] text-[#7c8794]">
            <span>
              step {Math.min(currentIndex + 1, total)} of {total} · {completed} done
            </span>
            <span className="tabular-nums">{pct}%</span>
          </div>
        </div>
      </div>

      {/* ── stage timeline ──────────────────────────────────────────── */}
      <ol className="px-3.5 py-1.5">
        {steps.map((step, index) => {
          const isDone = finished.has(step.key);
          const isCurrent = !isDone && index === currentIndex;
          const isFuture = !isDone && !isCurrent;
          const doneAt = atFor(index);
          const prevAt = index > 0 ? atFor(index - 1) : null;
          const took =
            isDone && doneAt !== null && prevAt !== null && doneAt > prevAt
              ? duration(doneAt - prevAt)
              : null;
          const chips = isDone ? chipsFor(step) : [];
          const isLast = index === steps.length - 1;

          return (
            <li key={`${step.key}-${index}`} className="relative flex gap-3">
              {/* timeline rail + node */}
              <div className="relative flex w-5 shrink-0 flex-col items-center">
                {!isLast ? (
                  <span
                    aria-hidden
                    className={cn(
                      "absolute top-[28px] bottom-[-8px] left-1/2 w-px -translate-x-1/2",
                      isDone ? "bg-[#2fbc92]/35" : "bg-[#f2f5f9]/[0.08]",
                    )}
                  />
                ) : null}
                <span className="relative mt-[9px] grid h-5 w-5 shrink-0 place-items-center">
                  {isDone ? (
                    <span className="ax-pop grid h-5 w-5 place-items-center rounded-full border border-[#2fbc92]/45 bg-[#2fbc92]/[0.14] text-[#2fbc92]">
                      <Check className="h-3 w-3" strokeWidth={2.6} />
                    </span>
                  ) : isCurrent ? (
                    <>
                      <span aria-hidden className="ax-node-pulse ax-live-pulse absolute inset-0 rounded-full" />
                      <span className="ax-live-border ax-live-bg ax-live relative grid h-5 w-5 place-items-center rounded-full border">
                        <Loader2 className="h-3 w-3 animate-spin" />
                      </span>
                    </>
                  ) : (
                    <span className="grid h-5 w-5 place-items-center rounded-full border border-dashed border-[#f2f5f9]/[0.16] text-[#3f4540]">
                      <CircleDashed className="h-3 w-3" />
                    </span>
                  )}
                </span>
              </div>

              {/* row body */}
              <div
                className={cn(
                  "relative min-w-0 flex-1 overflow-hidden rounded-lg",
                  isCurrent && "ax-row-sweep ax-live-row ring-1 ring-[#2fbc92]/20 ring-inset",
                  isDone && "ax-step-done",
                )}
              >
                <div
                  className={cn(
                    "flex flex-wrap items-center gap-x-2 gap-y-1 py-[7px]",
                    isCurrent && "px-2.5",
                  )}
                >
                  <span
                    className={cn(
                      "min-w-0 truncate text-[14px]",
                      isDone ? "text-[#c9d1c6]" : isCurrent ? "ax-live font-medium" : "text-[#7c8794]",
                    )}
                  >
                    {step.label}
                  </span>

                  {chips.map((chip) => (
                    <span
                      key={chip}
                      className="rounded-full border border-[#2fbc92]/25 bg-[#2fbc92]/[0.10] px-1.5 py-[1px] font-mono text-[10.5px] leading-relaxed text-[#2fbc92]"
                    >
                      {chip}
                    </span>
                  ))}

                  <span className="ml-auto inline-flex items-center gap-2 font-mono text-[11px] tabular-nums">
                    {isDone && took ? <span className="text-[#7c8794]">{took}</span> : null}
                    {isCurrent ? (
                      <span className="ax-live inline-flex items-center gap-1.5">
                        <ScanLine className="ax-breathe h-3 w-3" />
                        live
                      </span>
                    ) : null}
                    {isFuture ? <span className="text-[#5C6055]">queued</span> : null}
                  </span>
                </div>
                <p
                  className={cn(
                    "pb-2 text-[12.5px] leading-snug",
                    isCurrent ? "px-2.5 text-[#b3bbaf]" : isDone ? "text-[#6d7783]" : "text-[#7c8794]",
                  )}
                >
                  {HINTS[step.key] ?? ""}
                </p>
              </div>
            </li>
          );
        })}
      </ol>

      <div className="flex items-center gap-2 border-t border-[#f2f5f9]/[0.07] px-3.5 py-2.5">
        <span className="font-mono text-[11px] leading-relaxed text-[#5C6055]">
          A full read transcribes the candles, runs six desks and checks the higher timeframe — usually 30–90 s.
          Nothing here times out.
        </span>
      </div>
    </section>
  );
}
