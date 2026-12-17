import { cn } from "@/lib/utils";

/**
 * Santa hat for the brand mark.
 *
 * Fixed Christmas red on purpose — the one ornament that should not follow the
 * theme. The fur brim carries a hairline so it still reads on the cream theme.
 * Purely decorative: hidden from assistive tech, never takes pointer events.
 */
export function SantaHat({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 56 44"
      aria-hidden
      focusable="false"
      className={cn("pointer-events-none select-none", className)}
    >
      {/* soft shadow that seats the hat on the mark */}
      <ellipse cx="27" cy="39" rx="21" ry="3.8" fill="rgba(8, 12, 20, 0.3)" />
      {/* the red cap, tip drooping to the right */}
      <path
        d="M8 33 C9 19 20 7 34 7 C45 7 52 15 50 26 C49 31 44 33 41 30 C45 25 42 17 33 15 C22 12 14 22 13 34 Z"
        fill="#c8202f"
      />
      <path
        d="M34 7 C45 7 52 15 50 26 C49 31 44 33 41 30 C44 26 44 22 41 19 C38 14 36 10 34 7 Z"
        fill="#a81826"
      />
      <path
        d="M14 26 C15 18 22 11 31 9 C23 12 17 19 16 28 Z"
        fill="#e25460"
        opacity="0.85"
      />
      {/* fur brim */}
      <rect
        x="5"
        y="29.5"
        width="35"
        height="10.5"
        rx="5.25"
        fill="#f8fafc"
        stroke="rgba(15, 23, 42, 0.16)"
        strokeWidth="0.8"
      />
      {/* pom-pom */}
      <circle
        cx="50"
        cy="27"
        r="5.2"
        fill="#f8fafc"
        stroke="rgba(15, 23, 42, 0.16)"
        strokeWidth="0.8"
      />
    </svg>
  );
}
