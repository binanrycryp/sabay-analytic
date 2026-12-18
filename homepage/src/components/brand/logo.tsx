"use client";

import { cn } from "@/lib/utils";
import { SantaHat } from "@/components/festive/santa-hat";

/**
 * SABAY ANALYTICS identity.
 *
 * The emblem is the official supplied mark (chrome "S" in a blue orbit) saved
 * as transparent PNGs, so it renders identically to the designed logo. The
 * wordmark stays real type — crisp at every size, theme-aware, and selectable —
 * rather than a raster crop that would blur on a retina display.
 */

export function LogoMark({
  size = 32,
  className,
  id,
  glow = true,
  hat = true,
}: {
  size?: number;
  className?: string;
  /** Kept for API compatibility with earlier call sites. */
  id?: string;
  /** Soft radial halo behind the mark. */
  glow?: boolean;
  /** The seasonal Santa hat. On by default so every mark is dressed alike. */
  hat?: boolean;
}) {
  void id;
  return (
    <span
      style={{ width: size, height: size }}
      className={cn("relative inline-grid shrink-0 place-items-center", className)}
    >
      {glow ? (
        <span
          aria-hidden
          className="pointer-events-none absolute inset-0 rounded-full opacity-70 blur-[10px]"
          style={{
            background:
              "radial-gradient(circle at 50% 45%, rgba(46,124,246,0.35), rgba(46,124,246,0) 68%)",
          }}
        />
      ) : null}
      <img
        src="/brand/sabay-mark-256.png"
        alt=""
        aria-hidden
        width={size}
        height={size}
        draggable={false}
        className="relative h-full w-full object-contain"
      />
      {hat ? (
        <span
          aria-hidden
          data-winter-item
          className="pointer-events-none absolute top-[-27%] left-1/2 w-[76%] origin-bottom -translate-x-1/2 -rotate-[6deg] select-none"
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
  // Sized in em against the wrapper so a call site can scale the whole
  // lockup with one font-size and the tag stays optically correct.
  return (
    <span className={cn("inline-flex items-baseline text-[16px] leading-none", className)}>
      <span
        className={cn(
          "text-[1em] leading-none font-semibold tracking-[-0.028em]",
          tone === "ink" ? "text-[#2b3440]" : "text-ink-50",
        )}
      >
        SABAY
      </span>
      <span
        className={cn(
          "ml-[0.34em] text-[0.72em] leading-none font-medium tracking-[0.16em] uppercase",
          tone === "ink" ? "text-[#9a7429]" : "text-gold-300",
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
}: {
  size?: number;
  tagline?: string;
  className?: string;
  showSectors?: boolean;
}) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <LogoMark size={size} />
      <span className="flex flex-col">
        <Wordmark showSectors={showSectors} />
        {tagline ? (
          <span className="mt-1 text-[12px] font-medium tracking-[0.16em] text-ink-500 uppercase">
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
}: {
  className?: string;
  size?: number;
  withWordmark?: boolean;
  hat?: boolean;
}) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <LogoMark size={size} hat={hat} />
      {withWordmark ? <Wordmark /> : null}
    </span>
  );
}
