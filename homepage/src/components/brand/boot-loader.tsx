"use client";

import { useEffect, useState } from "react";
import { LogoMark, Wordmark } from "@/components/brand/logo";

/**
 * Boot screen with a real sense of progress.
 *
 * The App Router gives this component no measurable progress to report, so the
 * steps are deliberately quick and honest about being a startup sequence rather
 * than a data-percentage bar. Each step advances on its own, one at a time, so
 * a pause that lasts a second reads as work being done instead of a frozen
 * screen. If the route resolves sooner, the fallback simply unmounts mid-step.
 */

const PATH =
  "M2 44 C 22 40 30 30 46 32 C 62 34 66 44 82 41 C 98 38 104 22 122 24 C 140 26 144 36 160 32 C 176 28 182 14 200 16 C 218 18 224 28 240 22 C 254 17 262 12 270 10";

const STEPS = [
  "Connecting to market feed",
  "Loading price structure",
  "Syncing watchlists",
  "Opening the market desk",
] as const;

/** Readable pacing: each stage is allowed to land before the next begins. */
const STEP_MS = 380;
const REDUCED_STEP_MS = 120;

export function BootLoader() {
  const [step, setStep] = useState(0);

  useEffect(() => {
    const reduced = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;
    const interval = reduced ? REDUCED_STEP_MS : STEP_MS;

    const timers = STEPS.map((_, index) =>
      index === 0
        ? null
        : window.setTimeout(() => setStep(index), interval * index),
    );

    return () => {
      for (const timer of timers) {
        if (timer !== null) window.clearTimeout(timer);
      }
    };
  }, []);

  const progress = ((step + 1) / STEPS.length) * 100;

  return (
    <div className="boot">
      <div className="boot-glow" aria-hidden />

      <div className="boot-stage">
        <div className="boot-brand" aria-hidden>
          <LogoMark size={56} />
        </div>

        <Wordmark className="mt-5" size={21} align="center" />
        <p className="boot-tagline">Market analysis workspace</p>

        <div className="boot-chart" aria-hidden>
          <svg
            viewBox="0 0 272 58"
            width="320"
            height="68"
            fill="none"
            role="presentation"
          >
            <defs>
              <linearGradient
                id="boot-stroke"
                x1="0"
                y1="0"
                x2="272"
                y2="0"
                gradientUnits="userSpaceOnUse"
              >
                <stop stopColor="#D9BE86" stopOpacity="0.24" />
                <stop offset="0.45" stopColor="#D9BE86" stopOpacity="0.9" />
                <stop offset="1" stopColor="#F6EBD4" stopOpacity="1" />
              </linearGradient>
              <linearGradient
                id="boot-fill"
                x1="0"
                y1="0"
                x2="0"
                y2="58"
                gradientUnits="userSpaceOnUse"
              >
                <stop stopColor="#D9BE86" stopOpacity="0.15" />
                <stop offset="1" stopColor="#D9BE86" stopOpacity="0" />
              </linearGradient>
              <filter
                id="boot-soft"
                x="-20%"
                y="-60%"
                width="140%"
                height="220%"
              >
                <feGaussianBlur stdDeviation="3.4" />
              </filter>
              <radialGradient id="boot-tip-halo" cx="0.5" cy="0.5" r="0.5">
                <stop stopColor="#F6EBD4" stopOpacity="0.34" />
                <stop offset="1" stopColor="#F6EBD4" stopOpacity="0" />
              </radialGradient>
            </defs>

            <g stroke="rgba(174,203,235,0.085)" strokeDasharray="1 5">
              <line x1="2" y1="17" x2="270" y2="17" />
              <line x1="2" y1="34" x2="270" y2="34" />
              <line x1="2" y1="51" x2="270" y2="51" />
            </g>

            <path
              className="boot-area"
              d={`${PATH} L270 58 L2 58 Z`}
              fill="url(#boot-fill)"
            />
            <path
              className="boot-line-glow"
              d={PATH}
              pathLength={1}
              stroke="rgba(240,185,11,0.22)"
              strokeWidth="5"
              strokeLinecap="round"
              filter="url(#boot-soft)"
            />
            <path
              className="boot-line"
              d={PATH}
              pathLength={1}
              stroke="url(#boot-stroke)"
              strokeWidth="1.9"
              strokeLinecap="round"
              strokeLinejoin="round"
            />

            <g className="boot-tip">
              <circle cx="270" cy="10" r="12" fill="url(#boot-tip-halo)" />
              <circle cx="270" cy="10" r="2.2" fill="#F6EBD4" />
            </g>
          </svg>
        </div>

        <div className="boot-loading">
          <ol className="boot-steps" aria-hidden>
            {STEPS.map((label, index) => {
              const state =
                index < step ? "done" : index === step ? "active" : "idle";
              return (
                <li key={label} className="boot-step" data-state={state}>
                  <span className="boot-dot" aria-hidden />
                  <span>{label}</span>
                </li>
              );
            })}
          </ol>

          <span className="boot-rail" aria-hidden>
            <span style={{ width: `${progress}%` }} />
          </span>
        </div>

        <span className="sr-only" role="status" aria-live="polite">
          {STEPS[step]}
        </span>
      </div>

      <p className="boot-foot" aria-hidden>
        Forex <span>·</span> Crypto <span>·</span> Metals <span>·</span> Energy
      </p>
    </div>
  );
}
