import type { CSSProperties } from "react";
import { cn } from "@/lib/utils";
import s from "@/components/festive/festive.module.css";

/**
 * A strung line of ice lights, hung from the eaves of the hero.
 *
 * Four shallow swags drop between five hooks. Bulb positions are solved on the
 * same quadratic curves the SVG wire is drawn from, so every crystal hangs
 * from the wire at any viewport width (the viewBox stretches horizontally
 * only). The palette is winter-cold: frosted white, glacier and pale steel
 * blue, each drop glowing softly and twinkling out of phase. Reduced motion
 * holds them steady; print drops the string.
 */

const WIDTH = 1200;
const SWAGS = 4;
const SPAN = WIDTH / SWAGS;
/** y of the hooks at x = 0, 300, 600… and the lowest point of each swag. */
const HOOK_Y = 2;
const SAG_Y = 24;
/** The quadratic control y that makes the curve pass through SAG_Y at t=.5. */
const CTRL_Y = SAG_Y * 2 - HOOK_Y;

/** Points along one swag, measured from its left hook. */
const OFFSETS = [52, 106, 150, 194, 248] as const;

const FROST_WHITE = "#fff4dc";
const GLACIER = "#f0d097";
const PALE_STEEL = "#e7dcc4";

function swagY(localX: number): number {
  const t = localX / SPAN;
  const a = 1 - t;
  return a * a * HOOK_Y + 2 * a * t * CTRL_Y + t * t * HOOK_Y;
}

type Bulb = { x: number; y: number; color: string; delay: number; duration: number };

const BULBS: Bulb[] = Array.from({ length: SWAGS }).flatMap((_, swag) =>
  OFFSETS.map((offset, i) => {
    // Brightest frost-white at the centre of each swag, glacier and steel on the shoulders.
    const color = i === 2 ? FROST_WHITE : i % 2 === 0 ? GLACIER : PALE_STEEL;
    const n = swag * OFFSETS.length + i;
    return {
      x: swag * SPAN + offset,
      y: swagY(offset),
      color,
      delay: (n * 0.47) % 4.4,
      duration: 3.8 + ((n * 0.31) % 1.8),
    };
  }),
);

const WIRE = "M0 2 Q150 46 300 2 Q450 46 600 2 Q750 46 900 2 Q1050 46 1200 2";

export function FairyLights({
  className,
  belowHeader = false,
}: {
  className?: string;
  /** Hang from the fixed header's lower edge instead of the top of the parent. */
  belowHeader?: boolean;
}) {
  return (
    <div aria-hidden data-winter-item className={cn(s.garland, belowHeader && s.belowHeader, className)}>
      <svg
        className={s.garlandWire}
        viewBox="0 0 1200 40"
        preserveAspectRatio="none"
        focusable="false"
      >
        <path d={WIRE} />
      </svg>
      {BULBS.map((bulb, i) => (
        <span
          key={i}
          className={s.bulb}
          style={
            {
              left: `${(bulb.x / WIDTH) * 100}%`,
              top: `${bulb.y + 1}px`,
              "--bulb": bulb.color,
              animationDelay: `${bulb.delay}s`,
              animationDuration: `${bulb.duration}s`,
            } as CSSProperties
          }
        />
      ))}
    </div>
  );
}
