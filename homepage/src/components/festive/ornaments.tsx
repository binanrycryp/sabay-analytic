import { cn } from "@/lib/utils";
import s from "@/components/festive/festive.module.css";

/**
 * Seasonal ornaments — cut from ice, not glass.
 *
 * The warm metal baubles are replaced by faceted crystal drops in frost white,
 * glacier and pale steel blue. One temperature across the set: layered flat
 * fills do the faceting, so no SVG gradient ids are needed.
 */

const ICE_LIGHT = "#fff5e2";
const ICE_MID = "#ecd4a0";
const ICE_DARK = "#b2904f";

/** One hanging ice crystal: silver cap, six-sided drop with a lit left facet. */
function Crystal({ x, drop, h, w }: { x: number; drop: number; h: number; w: number }) {
  const top = drop + 2.6;
  const tipY = top + h;
  const shoulder = top + h * 0.44;
  const body = [
    `${x},${top}`,
    `${x + w / 2},${shoulder}`,
    `${x + w * 0.22},${tipY}`,
    `${x - w * 0.22},${tipY}`,
    `${x - w / 2},${shoulder}`,
  ].join(" ");
  return (
    <g>
      {/* string and silver cap */}
      <line x1={x} y1={0} x2={x} y2={top - 2.2} stroke="currentColor" strokeWidth="1" opacity="0.5" />
      <circle cx={x} cy={top - 2.3} r="1.35" fill="none" stroke={ICE_MID} strokeWidth="1" />
      <rect x={x - 2.4} y={top - 1.6} width="4.8" height="3.6" rx="1.1" fill="#d3bd8e" />
      <rect x={x - 2.4} y={top - 1.6} width="4.8" height="1.2" rx="0.6" fill={ICE_LIGHT} opacity="0.9" />
      {/* faceted crystal: dark body, lit left face, bright top glint */}
      <polygon points={body} fill={ICE_DARK} />
      <polygon points={`${x},${top} ${x},${tipY} ${x - w * 0.22},${tipY} ${x - w / 2},${shoulder}`} fill={ICE_MID} />
      <polygon points={`${x},${top} ${x + w * 0.28},${top + h * 0.26} ${x},${top + h * 0.4}`} fill={ICE_LIGHT} opacity="0.7" />
      <polyline
        points={`${x},${top} ${x - w * 0.3},${top + h * 0.46} ${x - w * 0.12},${tipY - 1}`}
        fill="none"
        stroke={ICE_LIGHT}
        strokeWidth="0.9"
        opacity="0.85"
        strokeLinejoin="round"
      />
      <line x1={x} y1={top + 2} x2={x} y2={tipY - 2} stroke={ICE_LIGHT} strokeWidth="0.7" opacity="0.5" />
    </g>
  );
}

/** An eight-point frost sparkle that marks the centre of a rule. */
function Sparkle({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden focusable="false" className={cn("shrink-0", className)}>
      <path
        d="M12 1.8c.9 5.6 3.8 8.5 10.2 10.2-6.4 1.7-9.3 4.6-10.2 10.2C11.1 16.6 8.2 13.7 1.8 12 8.2 10.3 11.1 7.4 12 1.8Z"
        fill="currentColor"
      />
      <path
        transform="rotate(45 12 12)"
        d="M12 5.9c.55 3.4 2.2 5.05 5.7 5.9-3.5.85-5.15 2.5-5.7 5.9-.55-3.4-2.2-5.05-5.7-5.9 3.5-.85 5.15-2.5 5.7-5.9Z"
        fill="currentColor"
        opacity="0.55"
      />
    </svg>
  );
}

/**
 * A chapter break: cold hairlines fading to either side of a frost sparkle.
 */
export function OrnamentRule({ className }: { className?: string }) {
  return (
    <div
      aria-hidden
      data-winter-item
      className={cn(
        "relative mx-auto flex h-[44px] w-full max-w-7xl items-center justify-center px-5 sm:px-8",
        className,
      )}
    >
      <span className={cn("h-px flex-1", s.ruleLine)} />
      <span className={cn("mx-3.5 inline-flex items-center gap-2.5", s.frostMark)}>
        <i className="h-[3px] w-[3px] rounded-full bg-current opacity-60" />
        <Sparkle className={cn("h-4 w-4", s.sparkleTwinkle)} />
        <i className="h-[3px] w-[3px] rounded-full bg-current opacity-60" />
      </span>
      <span className={cn("h-px flex-1", s.ruleLine, s.ruleLineRev)} />
    </div>
  );
}

/**
 * A cluster of ice crystals hanging from a panel's top edge (the closing
 * call-to-action band): five graduated drops, tall in the centre and on the
 * left, slimmer at the outer shoulders.
 */
export function Baubles({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 192 56"
      aria-hidden
      data-winter-item
      focusable="false"
      className={cn("text-[var(--text-5)]", className)}
    >
      <Crystal x={22} drop={5} h={26} w={9} />
      <Crystal x={56} drop={15} h={36} w={12} />
      <Crystal x={96} drop={3} h={22} w={8} />
      <Crystal x={132} drop={19} h={40} w={13} />
      <Crystal x={168} drop={9} h={29} w={10} />
    </svg>
  );
}

export { Sparkle };
