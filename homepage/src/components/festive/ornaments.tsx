import { cn } from "@/lib/utils";

/**
 * Hanging glass baubles — red, gold and pine green. Fixed festive colours on
 * purpose: they read as decorations against both the dark ground and the cream
 * paper. Shading is layered circles (dark base, lit offset sphere, white glint)
 * so no SVG gradient ids are needed.
 */

type Ornament = { x: number; drop: number; r: number; light: string; dark: string };

const RED = { light: "#ef5a63", dark: "#a91f2c" };
const GOLD = { light: "#f7d364", dark: "#bd8c22" };
const GREEN = { light: "#57c48b", dark: "#1e7649" };

function Bauble({ x, drop, r, light, dark }: Ornament) {
  const cy = drop + 4.5 + r;
  return (
    <g>
      {/* string and metal cap */}
      <line x1={x} y1={0} x2={x} y2={drop - 2} stroke="currentColor" strokeWidth="1" opacity="0.55" />
      <circle cx={x} cy={drop - 2.2} r="1.5" fill="none" stroke="#d4b46a" strokeWidth="1" />
      <rect x={x - 2.8} y={drop - 1.6} width="5.6" height="4.4" rx="1.3" fill="#d4b46a" />
      <rect x={x - 2.8} y={drop - 1.6} width="5.6" height="1.6" rx="0.8" fill="#f1dca4" opacity="0.8" />
      {/* glass ball: dark base, lit sphere offset to the upper left, rim */}
      <circle cx={x} cy={cy} r={r} fill={dark} />
      <circle cx={x - r * 0.1} cy={cy - r * 0.12} r={r * 0.84} fill={light} />
      <circle cx={x} cy={cy} r={r} fill="none" stroke="#000000" strokeOpacity="0.2" strokeWidth="0.8" />
      {/* specular highlight and a secondary glint */}
      <ellipse
        cx={x - r * 0.36}
        cy={cy - r * 0.4}
        rx={r * 0.32}
        ry={r * 0.2}
        fill="#ffffff"
        opacity="0.72"
        transform={`rotate(-30 ${x - r * 0.36} ${cy - r * 0.4})`}
      />
      <circle cx={x + r * 0.3} cy={cy - r * 0.48} r={r * 0.09} fill="#ffffff" opacity="0.6" />
    </g>
  );
}

/**
 * A hairline with three ornaments hanging from its centre — the chapter break
 * between landing sections, threaded through the page like a real garland.
 */
export function OrnamentRule({ className }: { className?: string }) {
  return (
    <div aria-hidden className={cn("relative mx-auto h-[44px] w-full max-w-7xl px-5 sm:px-8", className)}>
      <span className="absolute inset-x-5 top-0 h-px bg-[var(--line-1)] sm:inset-x-8" />
      <svg
        viewBox="0 0 132 44"
        data-winter-item
        focusable="false"
        className="absolute top-0 left-1/2 h-[44px] w-[132px] -translate-x-1/2 text-[var(--text-5)]"
      >
        <Bauble x={42} drop={10} r={7} {...RED} />
        <Bauble x={66} drop={16} r={9} {...GOLD} />
        <Bauble x={90} drop={12} r={8} {...GREEN} />
      </svg>
    </div>
  );
}

/**
 * A wider cluster of baubles to hang from the top edge of a panel (the closing
 * call-to-action band).
 */
export function Baubles({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 192 52"
      aria-hidden
      data-winter-item
      focusable="false"
      className={cn("text-[var(--text-5)]", className)}
    >
      <Bauble x={18} drop={8} r={7} {...RED} />
      <Bauble x={54} drop={22} r={8.5} {...GOLD} />
      <Bauble x={94} drop={6} r={6.5} {...GREEN} />
      <Bauble x={134} drop={27} r={9} {...RED} />
      <Bauble x={170} drop={12} r={7.5} {...GOLD} />
    </svg>
  );
}
