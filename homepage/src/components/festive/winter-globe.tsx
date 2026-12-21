"use client";

import { useId } from "react";
import { cn } from "@/lib/utils";
import s from "./winter-globe.module.css";

/**
 * A small ice snow globe for the terminal's idle rail.
 *
 * The interior is a photographic miniature: real snow-laden firs on a snowy
 * mound under a navy night sky. The SVG frame supplies the glass dome, cold
 * rim light, drifting flakes and the icy pedestal, so the scene reads as a
 * real object sitting on the rail.
 */

const FLAKES: ReadonlyArray<{ x: number; r: number; delay: number; duration: number }> = [
  { x: 52, r: 1.35, delay: 0, duration: 7.4 },
  { x: 74, r: 1.0, delay: 2.1, duration: 8.6 },
  { x: 96, r: 1.55, delay: 4.4, duration: 7.9 },
  { x: 118, r: 1.05, delay: 1.2, duration: 9.2 },
  { x: 140, r: 1.4, delay: 3.3, duration: 8.1 },
  { x: 86, r: 0.85, delay: 5.6, duration: 9.6 },
  { x: 130, r: 0.9, delay: 6.6, duration: 8.8 },
  { x: 62, r: 1.0, delay: 3.9, duration: 9.4 },
];

export function WinterGlobe({ className }: { className?: string }) {
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const clipId = `globe-clip-${uid}`;
  const sheenId = `globe-sheen-${uid}`;

  return (
    <svg viewBox="0 0 200 196" className={cn(s.globe, className)} aria-hidden focusable="false">
      <defs>
        <clipPath id={clipId}>
          <circle cx="100" cy="92" r="68" />
        </clipPath>
        <radialGradient id={sheenId} cx="0.32" cy="0.22" r="0.85">
          <stop offset="0" stopColor="#dff1ff" stopOpacity="0.24" />
          <stop offset="0.45" stopColor="#9ccbf2" stopOpacity="0.04" />
          <stop offset="1" stopColor="#06111f" stopOpacity="0.34" />
        </radialGradient>
        <linearGradient id={`base-body-${uid}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#3a3327" />
          <stop offset="0.55" stopColor="#1c1813" />
          <stop offset="1" stopColor="#0f0d0a" />
        </linearGradient>
        <linearGradient id={`base-top-${uid}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#5a4d36" />
          <stop offset="1" stopColor="#2a2419" />
        </linearGradient>
      </defs>

      {/* shadow on the shelf */}
      <ellipse cx="100" cy="179" rx="52" ry="6" className={s.shadow} />

      {/* glass dome outer ring */}
      <circle cx="100" cy="92" r="70" className={s.glass} />

      <g clipPath={`url(#${clipId})`}>
        {/* photographic winter scene */}
        <image
          href="/festive/globe-scene.jpg"
          x="26"
          y="18"
          width="148"
          height="148"
          preserveAspectRatio="xMidYMid slice"
        />

        {/* glass sheen + interior depth */}
        <circle cx="100" cy="92" r="68" fill={`url(#${sheenId})`} />

        {/* slow falling flakes in front of the scene */}
        {FLAKES.map((f, i) => (
          <circle
            key={i}
            cx={f.x}
            cy={40}
            r={f.r}
            className={s.flake}
            style={{ animationDelay: `${f.delay}s`, animationDuration: `${f.duration}s` }}
          />
        ))}
      </g>

      {/* crystal highlight on the dome */}
      <path d="M48 64 A 62 62 0 0 1 82 33" className={s.rim} fill="none" strokeWidth="2.2" strokeLinecap="round" />
      <circle cx="100" cy="92" r="70" className={s.glassStroke} fill="none" />

      {/* pedestal: shaded body with an elliptical top plate */}
      <path
        d="M52 161 C52 156 70 153.5 100 153.5 C130 153.5 148 156 148 161 L153 174 C153 181 131 186 100 186 C69 186 47 181 47 174 Z"
        fill={`url(#base-body-${uid})`}
        stroke="rgba(227, 201, 143, 0.4)"
        strokeWidth="1"
      />
      <ellipse cx="100" cy="161" rx="48" ry="7.2" fill={`url(#base-top-${uid})`} stroke="rgba(240, 220, 170, 0.45)" strokeWidth="0.9" />
      <ellipse cx="100" cy="161" rx="36" ry="4.2" fill="rgba(10, 9, 7, 0.55)" />
      <path d="M66 177 C84 181 116 181 134 177" fill="none" stroke="rgba(227, 201, 143, 0.22)" strokeWidth="1.2" strokeLinecap="round" />
    </svg>
  );
}
