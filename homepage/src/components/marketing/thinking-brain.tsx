"use client";

import Image from "next/image";
import { useEffect, useRef } from "react";
import type { CSSProperties } from "react";

/**
 * The hero's brain.
 *
 * The one-time intro, on mount:
 *
 *   0.0s  the smallest brain fades in and rolls a full 360°
 *   2.6s  the roll settles at the smallest size
 *   2.6s  eight market documents (PDF, OHLC, CSV, news, JSON, DOC, XLS, PNG)
 *         start flying in, one every 0.7s
 *   each  the file is absorbed: the brain hops, a ring opens, a soft whisper
 *         plays (when the browser has allowed audio) and the brain steps up
 *         one size
 *   9.0s  the brain reaches its resting size
 *   9.2s  the open-ended "thinking" loop starts: a pulse, expanding rings, an
 *         orbiting arc, sparks, rising thoughts and a light sweep that only
 *         touches the illuminated linework (the WebP is its alpha mask)
 *
 * CSS owns the timeline. JS only fires eight impact timers for the hop class
 * and the whisper; no frame loop, no layout reads. `prefers-reduced-motion`
 * gets the finished brain with no intro and no sound.
 */

type Glyph = "pdf" | "candles" | "grid" | "news" | "braces" | "doc" | "sheet" | "image";

const FILES: {
  label: string;
  kind: Glyph;
  tone: string;
  fx: string;
  fy: string;
  rot: string;
  delay: string;
}[] = [
  { label: "PDF", kind: "pdf", tone: "#ff9f8d", fx: "8rem", fy: "-7rem", rot: "-15deg", delay: "2.6s" },
  { label: "OHLC", kind: "candles", tone: "#8ff0cf", fx: "8.5rem", fy: "-4rem", rot: "13deg", delay: "3.3s" },
  { label: "CSV", kind: "grid", tone: "#9fd8ff", fx: "-9rem", fy: "8rem", rot: "9deg", delay: "4s" },
  { label: "NEWS", kind: "news", tone: "#ffd48a", fx: "8.5rem", fy: "3rem", rot: "-9deg", delay: "4.7s" },
  { label: "JSON", kind: "braces", tone: "#c3b5ff", fx: "-2rem", fy: "12rem", rot: "7deg", delay: "5.4s" },
  { label: "DOC", kind: "doc", tone: "#9fd8ff", fx: "5rem", fy: "12.5rem", rot: "-12deg", delay: "6.1s" },
  { label: "XLS", kind: "sheet", tone: "#a6f0b9", fx: "8.5rem", fy: "-1rem", rot: "8deg", delay: "6.8s" },
  { label: "PNG", kind: "image", tone: "#ffc3e1", fx: "-8rem", fy: "11rem", rot: "-7deg", delay: "7.5s" },
];

/** File delay + 1.3s of flight, in ms from mount. */
const IMPACTS = [3900, 4600, 5300, 6000, 6700, 7400, 8100, 8800];

/** Little sparks that drift up from the brain once it starts thinking. */
const RISING = [
  { x: "24%", y: "58%", delay: "9.2s", dur: "5.4s" },
  { x: "68%", y: "62%", delay: "9.8s", dur: "6.2s" },
  { x: "38%", y: "72%", delay: "10.5s", dur: "5.8s" },
  { x: "78%", y: "46%", delay: "11.1s", dur: "6.6s" },
  { x: "52%", y: "66%", delay: "11.8s", dur: "5.2s" },
  { x: "32%", y: "44%", delay: "12.4s", dur: "6.4s" },
  { x: "62%", y: "76%", delay: "13.1s", dur: "5.6s" },
  { x: "46%", y: "50%", delay: "13.7s", dur: "6.8s" },
];

/** A low, airy noise burst — closer to a whisper than a beep. */
function whisper(ctx: AudioContext, seed: number) {
  if (ctx.state !== "running") return;

  const dur = 0.55;
  const length = Math.floor(ctx.sampleRate * dur);
  const buffer = ctx.createBuffer(1, length, ctx.sampleRate);
  const data = buffer.getChannelData(0);

  // Brown-ish noise: softer than white noise, reads as breath.
  let last = 0;
  for (let i = 0; i < length; i++) {
    const white = Math.random() * 2 - 1;
    last = last * 0.62 + white * 0.38;
    data[i] = last * Math.pow(1 - i / length, 1.4);
  }

  const src = ctx.createBufferSource();
  src.buffer = buffer;

  const band = ctx.createBiquadFilter();
  band.type = "bandpass";
  band.frequency.value = 820 + ((seed * 197) % 760);
  band.Q.value = 0.9;

  const air = ctx.createBiquadFilter();
  air.type = "highpass";
  air.frequency.value = 380;

  const pan = ctx.createStereoPanner();
  pan.pan.value = seed % 2 === 0 ? -0.32 : 0.32;

  const gain = ctx.createGain();
  const now = ctx.currentTime;
  gain.gain.setValueAtTime(0.0001, now);
  gain.gain.exponentialRampToValueAtTime(0.055, now + 0.11);
  gain.gain.exponentialRampToValueAtTime(0.0001, now + dur);

  src.connect(band).connect(air).connect(gain).connect(pan).connect(ctx.destination);
  src.start(now);
  src.stop(now + dur);
}

function FileGlyph({ kind, tone }: { kind: Glyph; tone: string }) {
  if (kind === "candles") {
    return (
      <svg viewBox="0 0 24 24" width="20" height="20" fill="none" aria-hidden>
        <path d="M7 4v3M7 16v4M17 5v3M17 15v4" stroke={tone} strokeWidth="1.2" strokeLinecap="round" />
        <rect x="5" y="7" width="4" height="9" rx="0.8" stroke={tone} strokeWidth="1.2" />
        <rect x="15" y="8" width="4" height="7" rx="0.8" fill={tone} fillOpacity="0.75" stroke={tone} strokeWidth="1.2" />
      </svg>
    );
  }
  if (kind === "grid" || kind === "sheet") {
    return (
      <svg viewBox="0 0 24 24" width="20" height="20" fill="none" aria-hidden>
        <rect x="3.5" y="4.5" width="17" height="15" rx="2" stroke={tone} strokeWidth="1.2" />
        <path d="M3.5 9.5h17M9.5 9.5v10M15 9.5v10" stroke={tone} strokeWidth="1.1" strokeOpacity="0.8" />
        {kind === "sheet" ? (
          <path d="M6 13.5h1.6M6 16.5h1.6" stroke={tone} strokeWidth="1.3" strokeLinecap="round" />
        ) : null}
      </svg>
    );
  }
  if (kind === "image") {
    return (
      <svg viewBox="0 0 24 24" width="20" height="20" fill="none" aria-hidden>
        <rect x="3.5" y="4.5" width="17" height="15" rx="2" stroke={tone} strokeWidth="1.2" />
        <circle cx="9" cy="10" r="1.5" stroke={tone} strokeWidth="1.2" />
        <path
          d="M5 17l4.2-4.4 3.1 3 2.4-2.2 4.3 3.6"
          stroke={tone}
          strokeWidth="1.2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    );
  }
  if (kind === "news") {
    return (
      <svg viewBox="0 0 24 24" width="20" height="20" fill="none" aria-hidden>
        <rect x="3.5" y="5" width="17" height="14" rx="2" stroke={tone} strokeWidth="1.2" />
        <path d="M7 9h10M7 12.5h10M7 16h6" stroke={tone} strokeWidth="1.2" strokeLinecap="round" />
      </svg>
    );
  }
  if (kind === "braces") {
    return (
      <svg viewBox="0 0 24 24" width="20" height="20" fill="none" aria-hidden>
        <path
          d="M9 4.5c-2.2 0-2.6 1.2-2.6 3v2.1c0 1.9-.7 2.4-2.1 2.4 1.4 0 2.1.5 2.1 2.4v2.1c0 1.8.4 3 2.6 3M15 4.5c2.2 0 2.6 1.2 2.6 3v2.1c0 1.9.7 2.4 2.1 2.4-1.4 0-2.1.5-2.1 2.4v2.1c0 1.8-.4 3-2.6 3"
          stroke={tone}
          strokeWidth="1.3"
          strokeLinecap="round"
        />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 24 24" width="20" height="20" fill="none" aria-hidden>
      <path d="M6 2.8h7.4L19 8.4v12.8H6z" stroke={tone} strokeWidth="1.2" strokeLinejoin="round" />
      <path d="M13.2 2.8v5.8H19" stroke={tone} strokeWidth="1.2" strokeLinejoin="round" />
      {kind === "pdf" ? (
        <path d="M9 14h6M9 17h4" stroke={tone} strokeWidth="1.2" strokeLinecap="round" />
      ) : (
        <path d="M9 13h6M9 16.5h6" stroke={tone} strokeWidth="1.2" strokeLinecap="round" strokeOpacity="0.75" />
      )}
    </svg>
  );
}

export function ThinkingBrain() {
  const hitRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const Ctor =
      window.AudioContext ??
      (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;

    let ctx: AudioContext | null = null;
    if (Ctor) {
      try {
        ctx = new Ctor();
      } catch {
        ctx = null;
      }
    }

    // Browsers keep a new context suspended until the visitor interacts.
    // Any early click or tap during the intro unlocks the whispers.
    const unlock = () => {
      if (ctx?.state === "suspended") void ctx.resume();
    };
    window.addEventListener("pointerdown", unlock, { once: true });

    const timers = IMPACTS.map((ms, i) =>
      window.setTimeout(() => {
        const el = hitRef.current;
        if (el) {
          el.classList.remove("is-hit");
          void el.offsetWidth;
          el.classList.add("is-hit");
        }
        if (ctx) whisper(ctx, i);
      }, ms),
    );

    return () => {
      window.removeEventListener("pointerdown", unlock);
      timers.forEach((timer) => window.clearTimeout(timer));
      if (ctx) void ctx.close();
    };
  }, []);

  return (
    <div className="brain-field" aria-hidden>
      <div className="brain-halo" />
      <div className="brain-scrim" />

      <div className="brain-stage">
        <div className="brain-bounce" ref={hitRef}>
          <div className="brain-grow">
            <div className="brain-spin">
              <div className="brain-art">
                <Image
                  className="brain-image"
                  src="/hero-brain.webp"
                  alt=""
                  width={760}
                  height={811}
                  sizes="(min-width: 768px) 21rem, 72vw"
                  priority={false}
                />
                <span className="brain-sweep" />
              </div>
            </div>
          </div>
        </div>

        {/* one-shot rings, timed to each impact */}
        <div className="brain-impacts">
          {FILES.map((file) => (
            <span key={file.label} className="brain-impact" style={{ "--delay": file.delay } as CSSProperties} />
          ))}
        </div>

        {/* the open-ended thinking loop */}
        <div className="brain-thinking">
          <span className="brain-loop" />
          <span className="brain-core" />
          <span className="brain-arc" />
          <span className="brain-think-ring" />
          <span className="brain-think-ring brain-think-ring--late" />
          <span className="brain-thought brain-thought--a" />
          <span className="brain-thought brain-thought--b" />
          {RISING.map((dot) => (
            <span
              key={`${dot.x}-${dot.y}`}
              className="brain-rise"
              style={
                {
                  "--x": dot.x,
                  "--y": dot.y,
                  "--delay": dot.delay,
                  "--dur": dot.dur,
                } as CSSProperties
              }
            />
          ))}
        </div>

        {/* the incoming documents */}
        <div className="brain-inbox">
          {FILES.map((file) => (
            <div
              key={file.label}
              className="brain-file"
              style={
                {
                  "--fx": file.fx,
                  "--fy": file.fy,
                  "--rot": file.rot,
                  "--delay": file.delay,
                  "--tone": file.tone,
                } as CSSProperties
              }
            >
              <FileGlyph kind={file.kind} tone={file.tone} />
              <span className="brain-file-label" style={{ color: file.tone }}>
                {file.label}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
