"use client";

import { useId } from "react";
import { cn } from "@/lib/utils";
import { SantaHat } from "@/components/festive/santa-hat";

/**
 * SABAY ANALYTICS identity — v3 "gilded monogram".
 *
 * A deep-ink squircle carrying a warm champagne-lit gold "S", framed by a
 * hairline gold keyline and a single champagne orbit (the desk's market ring)
 * with one bright node. The whole mark stays in the brand's graphite + champagne
 * family — no blue — so it sits naturally beside the site's accent colour in
 * both themes. Below ~36px the orbit and keyline drop away and the S thickens,
 * so the favicon and the 24px app-rail mark stay crisp.
 *
 * The seasonal Santa hat sits on the mark by default: drawn as vector geometry
 * (soft red cap, fluffy fur brim, pom-pom) so it stays sharp at every size.
 */

const S_PATH =
  "M43.6 21.2C41.3 16.3 36.9 13.7 31.3 13.7C24.5 13.7 19.6 17.8 19.6 23.4C19.6 29.3 24.7 31.4 32.2 33.4C39.8 35.4 44.5 37.6 44.5 43C44.5 48.8 39.4 53 31.6 53C25.7 53 21.2 50.5 18.6 45.7";

function BrandMarkSvg({ id, compact }: { id: string; compact: boolean }) {
  const tile = `${id}-tile`;
  const warm = `${id}-warm`;
  const sheen = `${id}-sheen`;
  const gold = `${id}-gold`;
  const goldHi = `${id}-goldhi`;
  const orbit = `${id}-orbit`;
  const edge = `${id}-edge`;
  return (
    <svg viewBox="0 0 64 64" width="100%" height="100%" className="block" aria-hidden focusable="false">
      <defs>
        <linearGradient id={tile} x1="8" y1="3" x2="56" y2="61" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#1d2838" />
          <stop offset="0.52" stopColor="#0e1622" />
          <stop offset="1" stopColor="#070b12" />
        </linearGradient>
        <radialGradient id={warm} cx="0.5" cy="0.56" r="0.55">
          <stop offset="0" stopColor="#f0b90b" stopOpacity="0.2" />
          <stop offset="1" stopColor="#f0b90b" stopOpacity="0" />
        </radialGradient>
        <linearGradient id={sheen} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ffffff" stopOpacity="0.22" />
          <stop offset="0.42" stopColor="#ffffff" stopOpacity="0" />
        </linearGradient>
        <linearGradient id={gold} x1="20" y1="12" x2="44" y2="55" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#fff4c8" />
          <stop offset="0.36" stopColor="#f8d36a" />
          <stop offset="0.7" stopColor="#e8ae32" />
          <stop offset="1" stopColor="#b9821d" />
        </linearGradient>
        <linearGradient id={goldHi} x1="20" y1="12" x2="36" y2="34" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#fffbe8" stopOpacity="0.85" />
          <stop offset="1" stopColor="#fffbe8" stopOpacity="0" />
        </linearGradient>
        <linearGradient id={orbit} x1="6" y1="45" x2="58" y2="18" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#f0c96a" stopOpacity="0.05" />
          <stop offset="0.34" stopColor="#f8d77e" />
          <stop offset="0.7" stopColor="#e8b23e" />
          <stop offset="1" stopColor="#c08d2a" stopOpacity="0.85" />
        </linearGradient>
        <linearGradient id={edge} x1="2" y1="2" x2="62" y2="62" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#ffe9ad" stopOpacity="0.42" />
          <stop offset="0.48" stopColor="#ffffff" stopOpacity="0.07" />
          <stop offset="1" stopColor="#ffdd94" stopOpacity="0.16" />
        </linearGradient>
      </defs>

      {/* tile */}
      <rect x="2" y="2" width="60" height="60" rx="16" fill={`url(#${tile})`} />
      <rect x="2" y="2" width="60" height="60" rx="16" fill={`url(#${warm})`} />

      {/* inner gold keyline */}
      {compact ? null : (
        <rect
          x="5.4"
          y="5.4"
          width="53.2"
          height="53.2"
          rx="12.4"
          fill="none"
          stroke="#f3cd72"
          strokeOpacity="0.22"
          strokeWidth="0.9"
        />
      )}

      {/* the desk's orbit, in champagne */}
      {compact ? null : (
        <g transform="rotate(-24 32 32)">
          <ellipse cx="32" cy="32" rx="25.6" ry="9.4" fill="none" stroke={`url(#${orbit})`} strokeWidth="2.5" />
          <circle cx="57.6" cy="32" r="4.6" fill="#ffe9a8" opacity="0.28" />
          <circle cx="57.6" cy="32" r="2.2" fill="#fff6d8" />
        </g>
      )}

      {/* the S: soft drop shadow, gilded stroke, top-left highlight */}
      <path
        d={S_PATH}
        fill="none"
        stroke="#03060b"
        strokeOpacity="0.55"
        strokeWidth={compact ? 9 : 8}
        strokeLinecap="round"
        transform="translate(0 1.7)"
      />
      <path
        d={S_PATH}
        fill="none"
        stroke={`url(#${gold})`}
        strokeWidth={compact ? 7.6 : 6.5}
        strokeLinecap="round"
      />
      {compact ? null : (
        <path
          d={S_PATH}
          fill="none"
          stroke={`url(#${goldHi})`}
          strokeWidth="1.5"
          strokeLinecap="round"
          transform="translate(-0.8 -0.9)"
          opacity="0.6"
        />
      )}

      {/* glass sheen + outer edge */}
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
  /** Seasonal Santa hat, on by default. */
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
              "radial-gradient(circle at 50% 50%, rgba(240,185,11,0.30), rgba(232,174,50,0.14) 52%, rgba(232,174,50,0) 72%)",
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
          className="pointer-events-none absolute -top-[35%] left-1/2 w-[78%] origin-bottom select-none"
          style={{ transform: "translateX(-41%) rotate(-8deg)" }}
        >
          <SantaHat className="block h-auto w-full drop-shadow-[0_2px_3px_rgba(4,8,16,0.35)]" />
        </span>
      ) : null}
    </span>
  );
}

export function Wordmark({
  className,
  showSectors = false,
  tone = "light",
  layout = "stack",
  align = "start",
  size,
}: {
  className?: string;
  showSectors?: boolean;
  /** "light" for dark surfaces, "ink" for the cream pages. */
  tone?: "light" | "ink";
  /** "stack" sets ANALYTICS under SABAY; "inline" keeps them on one line. */
  layout?: "stack" | "inline";
  /** Horizontal alignment of the stacked lockup. */
  align?: "start" | "center";
  /** Base font size in px; every part scales in em from here. */
  size?: number;
}) {
  const sabay = cn(
    "font-display text-[1em] leading-none font-extrabold tracking-[-0.015em]",
    tone === "ink" ? "text-[#101b2e]" : "text-ink-50",
  );
  const analytics = cn(
    "font-mono text-[0.58em] leading-none font-medium tracking-[0.3em] uppercase",
    tone === "ink" ? "text-[#8a6420]" : "text-gold-300",
  );

  if (layout === "inline") {
    return (
      <span
        className={cn("inline-flex items-center leading-none text-[16px]", className)}
        style={size ? { fontSize: size } : undefined}
      >
        <span className={sabay}>SABAY</span>
        <span
          aria-hidden
          className={cn(
            "mx-[0.52em] inline-block h-[0.16em] w-[0.16em] rounded-full",
            tone === "ink" ? "bg-[#8a6420]/60" : "bg-gold-300/75",
          )}
        />
        <span className={analytics}>Analytics</span>
        {showSectors ? <span className="sr-only"> — forex, bitcoin, gold and energy</span> : null}
      </span>
    );
  }

  return (
    <span
      className={cn(
        "inline-flex flex-col leading-none text-[16px]",
        align === "center" ? "items-center text-center" : "items-start",
        className,
      )}
      style={size ? { fontSize: size } : undefined}
    >
      <span className={sabay}>SABAY</span>
      <span className={cn(analytics, "mt-[0.42em]")}>Analytics</span>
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
    <span className={cn("inline-flex items-center gap-3", className)}>
      <LogoMark size={size} />
      <span className="flex flex-col">
        <Wordmark showSectors={showSectors} tone={tone} size={Math.max(15, Math.round(size * 0.52))} />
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
    <span className={cn("inline-flex items-center gap-3", className)}>
      <LogoMark size={size} hat={hat} />
      {withWordmark ? <Wordmark tone={tone} size={Math.max(15, Math.round(size * 0.52))} /> : null}
    </span>
  );
}
