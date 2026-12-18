import { cn } from "@/lib/utils";
import s from "@/components/festive/festive.module.css";

/**
 * A snowy fir line for the bottom of the footer.
 *
 * A full-width forest of mixed heights with snow resting on the branch tips and
 * a thin snow base. The viewBox is wide and sliced from the centre so phones
 * keep a legible tree scale instead of shrinking to a fringe. Colours come from
 * the module's variables so the silhouette reads on dark and cream alike.
 */

const TREES: ReadonlyArray<{ x: number; scale: number; alt?: boolean }> = [
  { x: 30, scale: 0.5 },
  { x: 95, scale: 0.78, alt: true },
  { x: 165, scale: 0.62 },
  { x: 240, scale: 0.96, alt: true },
  { x: 325, scale: 0.7 },
  { x: 405, scale: 0.85, alt: true },
  { x: 490, scale: 0.56 },
  { x: 565, scale: 0.92, alt: true },
  { x: 650, scale: 0.66 },
  { x: 730, scale: 0.8, alt: true },
  { x: 810, scale: 0.58 },
  { x: 885, scale: 0.98, alt: true },
  { x: 970, scale: 0.72 },
  { x: 1050, scale: 0.86, alt: true },
  { x: 1130, scale: 0.6 },
  { x: 1205, scale: 0.9, alt: true },
  { x: 1285, scale: 0.68 },
  { x: 1360, scale: 0.82, alt: true },
  { x: 1435, scale: 0.58 },
  { x: 1505, scale: 0.94, alt: true },
  { x: 1570, scale: 0.66 },
];

export function PineHorizon({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 1600 110"
      preserveAspectRatio="xMidYMax slice"
      aria-hidden
      data-winter-item
      focusable="false"
      className={cn(s.pines, className)}
    >
      {TREES.map((tree) => (
        <Tree key={tree.x} {...tree} />
      ))}
      {/* snow settled along the ground */}
      <path
        d="M0 110 C120 104 240 107 360 108 C520 110 640 105 800 107 C980 109 1100 104 1260 107 C1400 109 1500 105 1600 108 L1600 110 Z"
        fill="var(--pine-ground)"
      />
    </svg>
  );
}

function Tree({ x, scale, alt }: { x: number; scale: number; alt?: boolean }) {
  return (
    <g transform={`translate(${x} 110) scale(${scale})`}>
      {/* three-tier fir with a short trunk (local box: 68 wide, 100 tall) */}
      <path
        d="M0 -100 L20 -68 L10 -68 L28 -40 L15 -40 L34 -10 L6 -10 L6 0 L-6 0 L-6 -10 L-34 -10 L-15 -40 L-28 -40 L-10 -68 L-20 -68 Z"
        fill={alt ? "var(--pine-2)" : "var(--pine)"}
      />
      {/* snow resting on the tip and each pair of branch shoulders */}
      <g fill="var(--snow-cap)">
        <path d="M0 -100 L10 -84 Q7 -81 4 -86 Q1 -82 -3 -86 Q-6 -82 -10 -84 Z" />
        <path d="M20 -68 L25.5 -55 Q22 -53 20 -58 Q17 -54 14.5 -58 Z" />
        <path d="M-20 -68 L-14.5 -58 Q-17 -54 -20 -58 Q-22 -53 -25.5 -55 Z" />
        <path d="M28 -40 L33 -24 Q29 -22 27 -28 Q24 -24 21 -28 Z" />
        <path d="M-28 -40 L-21 -28 Q-24 -24 -27 -28 Q-29 -22 -33 -24 Z" />
      </g>
    </g>
  );
}
