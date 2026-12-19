"use client";

import { useId } from "react";
import { cn } from "@/lib/utils";
import { SantaHat } from "@/components/festive/santa-hat";

/**
 * SABAY ANALYTICS identity — v2.
 *
 * The mark is drawn as vector geometry, not a raster crop: a deep-ink tile with
 * a gold "S" ribbon and the blue orbit the desk reads along (a small node sits
 * on the ring). Because it is SVG the mark stays crisp from the 16px favicon to
 * the boot screen, renders in both themes without a second asset, and below
 * ~36px drops the node and thickens the orbit so the smallest sizes stay clean.
 *
 * The wordmark pairs the geometric display face for "SABAY" with a mono,
 * letter-spaced "ANALYTICS" after a hairline divider — same lockup everywhere,
 * tone-aware so it reads on night surfaces and on paper.
 */

const S_PATH =
  "M43.6 21.2C41.3 16.3 36.9 13.7 31.3 13.7C24.5 13.7 19.6 17.8 19.6 23.4C19.6 29.3 24.7 31.4 32.2 33.4C39.8 35.4 44.5 37.6 44.5 43C44.5 48.8 39.4 53 31.6 53C25.7 53 21.2 50.5 18.6 45.7";

function BrandMarkSvg({ id, compact }: { id: string; compact: boolean }) {
  const tile = `${id}-tile`;
  const warm = `${id}-warm`;
  const sheen = `${id}-sheen`;
  const gold = `${id}-gold`;
  const orbit = `${id}-orbit`;
  const edge = `${id}-edge`;
  return (
    <svg viewBox="0 0 64 64" width="100%" height="100%" className="block" aria-hidden focusable="false">
      <defs>
        <linearGradient id={tile} x1="6" y1="2" x2="58" y2="62" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#17263f" />
          <stop offset="0.52" stopColor="#0b1526" />
          <stop offset="1" stopColor="#070c15" />
        </linearGradient>
        <radialGradient id={warm} cx="0.5" cy="0.58" r="0.55">
          <stop offset="0" stopColor="#f0b90b" stopOpacity="0.16" />
          <stop offset="1" stopColor="#f0b90b" stopOpacity="0" />
        </radialGradient>
        <linearGradient id={sheen} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ffffff" stopOpacity="0.2" />
          <stop offset="0.45" stopColor="#ffffff" stopOpacity="0" />
        </linearGradient>
        <linearGradient id={gold} x1="0" y1="13" x2="0" y2="54" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#ffedaa" />
          <stop offset="0.42" stopColor="#f7c631" />
          <stop offset="1" stopColor="#d09204" />
        </linearGradient>
        <linearGradient id={orbit} x1="5" y1="42" x2="59" y2="20" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#7cc4ff" stopOpacity="0.2" />
          <stop offset="0.3" stopColor="#a5d9ff" />
          <stop offset="0.72" stopColor="#2e7cf6" />
          <stop offset="1" stopColor="#4a9bff" stopOpacity="0.6" />
        </linearGradient>
        <linearGradient id={edge} x1="2" y1="2" x2="62" y2="62" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#ffffff" stopOpacity="0.28" />
          <stop offset="0.5" stopColor="#ffffff" stopOpacity="0.06" />
          <stop offset="1" stopColor="#ffffff" stopOpacity="0.13" />
        </linearGradient>
      </defs>

      <rect x="2" y="2" width="60" height="60" rx="16" fill={`url(#${tile})`} />
      {compact ? null : <rect x="2" y="2" width="60" height="60" rx="16" fill={`url(#${warm})`} />}

      {compact ? null : (
        <g transform="rotate(-24 32 32)">
          <ellipse cx="32" cy="32" rx="25.5" ry="9.8" fill="none" stroke={`url(#${orbit})`} strokeWidth="2.7" />
          <circle cx="57.5" cy="32" r="2.5" fill="#e8f4ff" />
        </g>
      )}

      <path
        d={S_PATH}
        fill="none"
        stroke="#050a12"
        strokeOpacity="0.5"
        strokeWidth={compact ? 8.8 : 8.4}
        strokeLinecap="round"
        transform="translate(0 1.5)"
      />
      <path
        d={S_PATH}
        fill="none"
        stroke={`url(#${gold})`}
        strokeWidth={compact ? 7.1 : 6.6}
        strokeLinecap="round"
      />

      <rect x="2" y="2" width="60" height="60" rx="16" fill={`url(#${sheen})`} />
      <rect
        x="2.6"
        y="2.6"
        width="58.8"
        height="58.8"
        rx="15.4"
        fill="none"
        stroke={`url(#${edge})`}
        strokeWidth="1.2"
      />
    </svg>
  );
}

export function LogoMark({
  size = 32,
  className,
  id,
  glow = true,
  hat = true,
}: {
  size?: number;
  className?: string;
  /** Optional stable id prefix; otherwise React's useId is used. */
  id?: string;
  /** Soft radial halo behind the tile (on by default). */
  glow?: boolean;
  /** The seasonal Santa hat. On by default so every mark is dressed alike. */
  hat?: boolean;
}) {
  const auto = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const uid = `sb${id ?? auto}`;
  const compact = size <= 36;
  return (
    <span
      style={{ width: size, height: size }}
      className={cn("relative inline-grid shrink-0 place-items-center", className)}
    >
      {glow ? (
        <span
          aria-hidden
          className="pointer-events-none absolute -inset-[18%] rounded-full opacity-80 blur-[12px]"
          style={{
            background:
              "radial-gradient(circle at 50% 50%, rgba(240,185,11,0.30), rgba(46,124,246,0.16) 52%, rgba(46,124,246,0) 72%)",
          }}
        />
      ) : null}
      <span aria-hidden className="relative block h-full w-full">
        <BrandMarkSvg id={uid} compact={compact} />
      </span>
      {hat ? (
        <span
          aria-hidden
          data-winter-item
          className="pointer-events-none absolute top-[-26%] left-1/2 w-[72%] origin-bottom -translate-x-1/2 -rotate-[7deg] select-none"
        >
          <SantaHat className="block h-auto w-full" />
        </span>
      ) : null}
    </span>
  );
}

export function Wordmark({
  className,
  showSectors = false,
  tone = "light",
}: {
  className?: string;
  showSectors?: boolean;
  /** "light" for dark surfaces, "ink" for the cream pages. */
  tone?: "light" | "ink";
}) {
  // Sized in em against the wrapper so a call site can scale the whole lockup
  // with one font-size and every part stays optically correct.
  return (
    <span className={cn("inline-flex items-center leading-none text-[16px]", className)}>
      <span
        className={cn(
          "font-display text-[1em] leading-none font-extrabold tracking-[-0.01em]",
          tone === "ink" ? "text-[#101b2e]" : "text-ink-50",
        )}
      >
        SABAY
      </span>
      <span
        aria-hidden
        className={cn(
          "mx-[0.52em] h-[0.86em] w-px rotate-[16deg]",
          tone === "ink" ? "bg-[#8a6420]/45" : "bg-gold-300/35",
        )}
      />
      <span
        className={cn(
          "font-mono text-[0.6em] leading-none font-medium tracking-[0.22em] uppercase",
          tone === "ink" ? "text-[#7d5a16]" : "text-gold-300",
        )}
      >
        Analytics
      </span>
      {showSectors ? <span className="sr-only"> — forex, bitcoin, gold and energy</span> : null}
    </span>
  );
}

export function LogoLockup({
  size = 32,
  tagline,
  className,
  showSectors = false,
  tone = "light",
}: {
  size?: number;
  tagline?: string;
  className?: string;
  showSectors?: boolean;
  tone?: "light" | "ink";
}) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <LogoMark size={size} />
      <span className="flex flex-col">
        <Wordmark showSectors={showSectors} tone={tone} />
        {tagline ? (
          <span
            className={cn(
              "mt-1.5 text-[11px] font-medium tracking-[0.18em] uppercase",
              tone === "ink" ? "text-[#6b7686]" : "text-ink-500",
            )}
          >
            {tagline}
          </span>
        ) : null}
      </span>
    </span>
  );
}

export function Logo({
  className,
  size = 32,
  withWordmark = false,
  hat = true,
  tone = "light",
}: {
  className?: string;
  size?: number;
  withWordmark?: boolean;
  hat?: boolean;
  tone?: "light" | "ink";
}) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <LogoMark size={size} hat={hat} />
      {withWordmark ? <Wordmark tone={tone} /> : null}
    </span>
  );
}
