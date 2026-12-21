import { cn } from "@/lib/utils";

/**
 * Santa hat for the brand mark.
 *
 * Drawn as soft vector geometry: a warm red cap with a folded tip that droops
 * to the right, a fluffy fur brim built from overlapping lobes, and a shaded
 * pom-pom. Fixed Christmas red on purpose — the one ornament that does not
 * follow the theme — with a hairline on the fur so it reads on cream paper too.
 * Purely decorative: hidden from assistive tech, never takes pointer events.
 */
export function SantaHat({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 64 50"
      aria-hidden
      focusable="false"
      className={cn("pointer-events-none select-none overflow-visible", className)}
    >
      <defs>
        <linearGradient id="santa-cap" x1="12" y1="8" x2="54" y2="38" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#f2505e" />
          <stop offset="0.52" stopColor="#d62839" />
          <stop offset="1" stopColor="#a51425" />
        </linearGradient>
        <linearGradient id="santa-fur" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ffffff" />
          <stop offset="0.7" stopColor="#f2f5fa" />
          <stop offset="1" stopColor="#dfe6f0" />
        </linearGradient>
        <radialGradient id="santa-pom" cx="0.36" cy="0.3" r="0.85">
          <stop offset="0" stopColor="#ffffff" />
          <stop offset="0.62" stopColor="#f1f4fa" />
          <stop offset="1" stopColor="#d3dce9" />
        </radialGradient>
      </defs>

      {/* soft shadow that seats the hat on the mark */}
      <ellipse cx="30" cy="45.6" rx="23" ry="3.9" fill="rgba(4, 8, 16, 0.4)" />

      {/* the red cap */}
      <path
        d="M11 34 C12 19 25 6 39 5.5 C50 5.2 59 13.5 56.5 27 C55.5 32 50 35.5 46.5 33 C47.5 27 46 20.5 40.5 16.5 C31 10 19.5 18 17.5 34 Z"
        fill="url(#santa-cap)"
      />
      {/* shaded fold of the drooping tip */}
      <path
        d="M39 5.5 C50 5.2 59 13.5 56.5 27 C55.5 32 50 35.5 46.5 33 C48.5 27.5 47.5 20 41.5 16 C40 13.5 39.4 9.5 39 5.5 Z"
        fill="#8b1020"
        opacity="0.42"
      />
      {/* warm highlight down the left side */}
      <path
        d="M17.5 26 C19 16 27 9.5 36.5 7.4 C28 11.5 22 18.5 20.5 28.5 Z"
        fill="#ffffff"
        opacity="0.28"
      />

      {/* fluffy fur brim: a rounded band plus soft lobes top and bottom */}
      <rect
        x="4.5"
        y="30.6"
        width="40.5"
        height="13"
        rx="6.5"
        fill="url(#santa-fur)"
        stroke="rgba(15, 23, 42, 0.14)"
        strokeWidth="0.75"
      />
      {[
        [10.5, 31.8, 3.2],
        [17.5, 30.8, 3.5],
        [24.5, 31.4, 3.1],
        [31, 30.6, 3.6],
        [37.5, 31.4, 3.2],
        [42.6, 33.4, 2.8],
        [10, 42.4, 2.4],
        [17.5, 43.2, 2.6],
        [25, 43.4, 2.5],
        [32.5, 43.2, 2.6],
        [39.5, 42.6, 2.4],
      ].map(([cx, cy, r], i) => (
        <circle key={i} cx={cx} cy={cy} r={r} fill={cy < 35 ? "#ffffff" : "#eaf0f7"} opacity="0.97" />
      ))}
      {/* fur crease */}
      <path
        d="M9 37.4 C17 36.2 32 36.2 41 37.4"
        fill="none"
        stroke="rgba(148, 163, 184, 0.35)"
        strokeWidth="0.9"
        strokeLinecap="round"
      />

      {/* pom-pom: fluff cluster with a soft core */}
      {[
        [61.8, 24.2, 2.3],
        [62.4, 29.6, 2.2],
        [57.2, 33.6, 2.2],
        [52.8, 23.2, 2.1],
        [53.4, 31.6, 2.1],
      ].map(([cx, cy, r], i) => (
        <circle key={i} cx={cx} cy={cy} r={r} fill="#eef3fa" />
      ))}
      <circle cx="57.6" cy="28.2" r="5.6" fill="url(#santa-pom)" stroke="rgba(15, 23, 42, 0.12)" strokeWidth="0.7" />
      <circle cx="55.9" cy="26.4" r="1.5" fill="#ffffff" opacity="0.85" />
    </svg>
  );
}
