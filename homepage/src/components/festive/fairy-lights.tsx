import type { CSSProperties } from "react";
import { cn } from "@/lib/utils";
import s from "@/components/festive/festive.module.css";

/**
 * A string of fairy lights hung from the eaves of the hero.
 *
 * A smooth double swag (two soft troughs meeting at a rounded centre peak);
 * the bulbs sit on the curve at fixed points, so the picture cannot drift from
 * the wire when the viewport changes width (the SVG stretches horizontally
 * only). Warm white, gold, red and pine green, each twinkling on its own beat;
 * reduced motion holds them steady.
 */

const COLORS = ["#ffd66b", "#fff1c9", "#ff8278", "#70d79b"] as const;

/** x, y along the wire (viewBox 1200 x 50) and which bulb colour to use. */
const BULBS: ReadonlyArray<readonly [number, number, number]> = [
  [50, 18.2, 0],
  [130, 32, 1],
  [215, 38.6, 2],
  [300, 36.8, 3],
  [385, 26.6, 0],
  [470, 13.3, 1],
  [555, 7.5, 2],
  [640, 7.3, 3],
  [725, 12.8, 0],
  [810, 25.8, 1],
  [895, 36.4, 2],
  [980, 38.8, 3],
  [1065, 32.6, 0],
  [1150, 18.2, 1],
];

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
        viewBox="0 0 1200 50"
        preserveAspectRatio="none"
        focusable="false"
      >
        <path d="M0 6 C140 44 270 48 400 24 C510 1 690 1 800 24 C930 48 1060 44 1200 6" />
      </svg>
      {BULBS.map(([x, y, color], i) => (
        <span
          key={i}
          className={s.bulb}
          style={
            {
              left: `${(x / 1200) * 100}%`,
              top: `${y + 1}px`,
              "--bulb": COLORS[color],
              animationDelay: `${(i * 0.45) % 3.4}s`,
            } as CSSProperties
          }
        />
      ))}
    </div>
  );
}
