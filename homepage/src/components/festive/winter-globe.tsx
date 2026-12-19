"use client";

import { useId } from "react";
import { cn } from "@/lib/utils";
import s from "./winter-globe.module.css";

/**
 * A small snow globe for quiet corners of the desk: a midnight glass dome with
 * three snow-capped firs, one gold star and a slow flurry inside. Drawn as SVG
 * so it stays crisp at any size; the caption is real text next to it.
 */
export function WinterGlobe({ className }: { className?: string }) {
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const glass = `g${uid}`;
  const glassStop = `gs${uid}`;
  const base = `b${uid}`;
  const glow = `gl${uid}`;
  const clipId = `c${uid}`;

  return (
    <svg
      viewBox="0 0 220 232"
      className={cn(s.globe, className)}
      aria-hidden
      focusable="false"
    >
      <defs>
        <radialGradient id={glow} cx="0.5" cy="0.46" r="0.55">
          <stop offset="0" stopColor="#f0b90b" stopOpacity="0.26" />
          <stop offset="0.55" stopColor="#2e7cf6" stopOpacity="0.12" />
          <stop offset="1" stopColor="#2e7cf6" stopOpacity="0" />
        </radialGradient>
        <radialGradient id={glass} cx="0.36" cy="0.24" r="0.9">
          <stop offset="0" stopColor="#1d3350" stopOpacity="0.96" />
          <stop offset="0.52" stopColor="#0d1a2e" stopOpacity="0.94" />
          <stop offset="1" stopColor="#060c16" stopOpacity="0.97" />
        </radialGradient>
        <radialGradient id={glassStop} cx="0.7" cy="0.86" r="0.6">
          <stop offset="0" stopColor="#2e7cf6" stopOpacity="0.28" />
          <stop offset="1" stopColor="#2e7cf6" stopOpacity="0" />
        </radialGradient>
        <linearGradient id={base} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#27323f" />
          <stop offset="0.5" stopColor="#141c26" />
          <stop offset="1" stopColor="#0b1119" />
        </linearGradient>
        <clipPath id={clipId}>
          <circle cx="110" cy="100" r="76" />
        </clipPath>
      </defs>

      {/* halo behind the glass */}
      <ellipse
        className={s.glow}
        cx="110"
        cy="108"
        rx="102"
        ry="96"
        fill={`url(#${glow})`}
      />

      {/* shadow on the sill */}
      <ellipse cx="110" cy="203" rx="64" ry="8" fill="#03070d" opacity="0.5" />

      {/* glass dome */}
      <circle
        cx="110"
        cy="100"
        r="78"
        fill={`url(#${glass})`}
        stroke="#9ec8f0"
        strokeOpacity="0.35"
        strokeWidth="1.4"
      />
      <circle cx="110" cy="100" r="78" fill={`url(#${glassStop})`} />

      <g clipPath={`url(#${clipId})`}>
        {/* distant sky sparkles */}
        <g fill="#dbe9ff">
          <circle cx="62" cy="62" r="1.1" opacity="0.6" />
          <circle cx="146" cy="56" r="0.9" opacity="0.5" />
          <circle cx="166" cy="86" r="1" opacity="0.45" />
          <circle cx="52" cy="96" r="0.8" opacity="0.45" />
          <circle cx="130" cy="44" r="0.85" opacity="0.5" />
        </g>

        {/* snow ground inside the globe */}
        <path
          d="M26 158 C48 146 78 142 110 143 C144 142 174 148 196 160 L196 186 L26 186 Z"
          fill="#eaf3ff"
        />
        <path
          d="M26 158 C48 146 78 142 110 143 C144 142 174 148 196 160 L196 166 C170 154 142 150 110 150 C78 150 48 154 26 165 Z"
          fill="#ffffff"
          opacity="0.65"
        />

        {/* three firs, the centre one tallest */}
        <g>
          {/* left fir */}
          <path
            d="M78 104 L92 124 L85 124 L99 143 L88 143 L104 160 L52 160 L68 143 L57 143 L71 124 L64 124 Z"
            fill="#1c4a3c"
          />
          <path
            d="M78 104 L86 116 L81 116 L92 130 L84 130 L98 150 L104 160 L88 160 L74 138 L80 138 L71 124 L75 124 Z"
            fill="#256450"
            opacity="0.65"
          />
          <g fill="#f4f9ff">
            <path d="M78 103 L84 113 Q80 116 77 112 Q74 115 72 113 Z" />
            <path
              d="M99 142 L103 149 Q100 151 98 148 Q95 150 93 148 Z"
              opacity="0.9"
            />
            <path
              d="M71 123 L75 130 Q72 132 70 129 Q68 131 67 129 Z"
              opacity="0.85"
            />
          </g>

          {/* right fir */}
          <path
            d="M144 96 L159 118 L152 118 L166 138 L154 138 L172 160 L114 160 L132 138 L120 138 L134 118 L127 118 Z"
            fill="#1a4538"
          />
          <path
            d="M144 96 L152 109 L146 109 L158 125 L150 125 L165 148 L172 160 L154 160 L139 132 L145 132 L134 118 L138 118 Z"
            fill="#24604d"
            opacity="0.6"
          />
          <g fill="#f4f9ff">
            <path d="M144 95 L150 106 Q146 109 143 105 Q140 108 138 106 Z" />
            <path
              d="M166 137 L170 145 Q167 147 165 144 Q162 146 161 144 Z"
              opacity="0.9"
            />
            <path
              d="M134 117 L138 124 Q135 126 133 123 Q131 125 130 123 Z"
              opacity="0.85"
            />
          </g>

          {/* centre fir */}
          <path
            d="M110 68 L126 92 L118 92 L134 114 L124 114 L142 138 L128 138 L148 160 L72 160 L92 138 L78 138 L96 114 L86 114 L102 92 L94 92 Z"
            fill="#154032"
          />
          <path
            d="M110 68 L119 83 L112 83 L126 103 L118 103 L133 125 L124 125 L140 148 L148 160 L128 160 L112 126 L118 126 L104 106 L109 106 L94 92 L98 92 Z"
            fill="#215a48"
            opacity="0.7"
          />
          <g fill="#f6faff">
            <path d="M110 67 L118 81 Q114 84 110 79 Q106 84 102 81 Z" />
            <path d="M134 113 L140 123 Q136 126 133 122 Q130 125 127 123 Z" />
            <path
              d="M142 137 L147 146 Q143 149 140 145 Q137 148 135 146 Z"
              opacity="0.9"
            />
            <path d="M96 113 L101 122 Q98 125 95 121 Q92 124 90 122 Z" />
            <path
              d="M92 137 L97 146 Q93 149 91 145 Q88 148 86 146 Z"
              opacity="0.9"
            />
          </g>
        </g>

        {/* a small warm cabin light tucked between the firs */}
        <g>
          <rect x="106" y="146" width="18" height="12" rx="2" fill="#2a1c12" />
          <path d="M103 147 L115 139 L127 147 Z" fill="#3a2618" />
          <path
            d="M103 147 L115 139 L127 147 Z"
            fill="#eaf3ff"
            opacity="0.55"
          />
          <rect x="112" y="150" width="6" height="6" rx="1" fill="#ffd66b" />
          <rect
            x="112"
            y="150"
            width="6"
            height="6"
            rx="1"
            fill="#fff3c4"
            opacity="0.35"
          />
        </g>

        {/* flurry inside */}
        <g fill="#ffffff">
          {[
            [66, 52, 1.5, 0],
            [88, 40, 1.1, 1.6],
            [118, 36, 1.4, 3.1],
            [142, 48, 1.2, 0.8],
            [156, 68, 1.6, 2.3],
            [58, 76, 1.3, 4.2],
            [128, 62, 1.1, 1.1],
            [98, 58, 1.2, 2.8],
            [172, 104, 1.2, 3.7],
            [44, 112, 1.1, 1.9],
            [120, 88, 1.3, 5],
            [150, 118, 1.2, 0.5],
          ].map(([cx, cy, r, delay], i) => (
            <circle
              key={i}
              className={s.flake}
              cx={cx}
              cy={cy}
              r={r}
              style={{
                animationDelay: `${delay}s`,
                animationDuration: `${6 + (i % 4) * 1.4}s`,
              }}
            />
          ))}
        </g>
      </g>

      {/* the gold star on top of the tall fir */}
      <g className={s.star}>
        <path
          d="M110 55 L112.1 60.4 L118 60.8 L113.4 64.4 L114.9 70 L110 66.8 L105.1 70 L106.6 64.4 L102 60.8 L107.9 60.4 Z"
          fill="#ffd66b"
        />
        <circle cx="110" cy="62" r="10" fill="#ffd66b" opacity="0.16" />
      </g>

      {/* glass reflections */}
      <path
        className={s.rim}
        d="M52 76 A78 78 0 0 1 98 23"
        fill="none"
        stroke="#dbe9ff"
        strokeWidth="3.2"
        strokeLinecap="round"
        opacity="0.55"
      />
      <path
        d="M40 118 A78 78 0 0 0 76 164"
        fill="none"
        stroke="#8bb8e8"
        strokeWidth="1.4"
        strokeLinecap="round"
        opacity="0.3"
      />

      {/* plinth */}
      <path
        d="M56 170 H164 C166 170 168 172 168 174 V190 C168 196 162 201 156 201 H64 C58 201 52 196 52 190 V174 C52 172 54 170 56 170 Z"
        fill={`url(#${base})`}
      />
      <rect
        x="56"
        y="170"
        width="108"
        height="3.2"
        rx="1.6"
        fill="#f0b90b"
        opacity="0.55"
      />
      <rect
        x="74"
        y="182"
        width="72"
        height="2"
        rx="1"
        fill="#9ec8f0"
        opacity="0.28"
      />
      <circle cx="110" cy="189" r="3.2" fill="#f0b90b" opacity="0.8" />
      <circle cx="110" cy="189" r="6.4" fill="#f0b90b" opacity="0.16" />
    </svg>
  );
}
