import { cn } from "@/lib/utils";
import s from "@/components/festive/festive.module.css";

/**
 * A frost crystal, used inline wherever the desk says "happy holidays".
 * Replaces the red-and-green holly sprig: six slender arms with side
 * branches, drawn in ice blue so the mark matches the cold winter layer
 * instead of importing a second palette.
 */
const ARMS = Array.from({ length: 6 }).map((_, i) => {
  const a = (Math.PI / 3) * i - Math.PI / 2;
  const c = Math.cos(a);
  const sn = Math.sin(a);
  const cx = 12;
  const cy = 12;
  const tip = { x: cx + c * 9.6, y: cy + sn * 9.6 };
  const point = (t: number, side: number, len: number) => {
    // A point branching off the arm at distance t along it, rotated ±60°.
    const bx = cx + c * 9.6 * t;
    const by = cy + sn * 9.6 * t;
    const ang = a + (side * Math.PI) / 3;
    return { x: bx + Math.cos(ang) * len, y: by + Math.sin(ang) * len };
  };
  const b1 = point(0.62, 1, 2.7);
  const b2 = point(0.62, -1, 2.7);
  const b3 = point(0.36, 1, 1.9);
  const b4 = point(0.36, -1, 1.9);
  return { key: i, tip, b1, b2, b3, b4, cx, cy };
});

export function Holly({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      aria-hidden
      focusable="false"
      className={cn(s.crystalStar, "shrink-0", className)}
    >
      <g fill="none" stroke="currentColor" strokeWidth="1.15" strokeLinecap="round" strokeLinejoin="round">
        {ARMS.map(({ key, tip, b1, b2, b3, b4, cx, cy }) => (
          <g key={key}>
            <line x1={cx} y1={cy} x2={tip.x} y2={tip.y} />
            <line x1={cx + (tip.x - cx) * 0.62} y1={cy + (tip.y - cy) * 0.62} x2={b1.x} y2={b1.y} />
            <line x1={cx + (tip.x - cx) * 0.62} y1={cy + (tip.y - cy) * 0.62} x2={b2.x} y2={b2.y} />
            <line x1={cx + (tip.x - cx) * 0.36} y1={cy + (tip.y - cy) * 0.36} x2={b3.x} y2={b3.y} />
            <line x1={cx + (tip.x - cx) * 0.36} y1={cy + (tip.y - cy) * 0.36} x2={b4.x} y2={b4.y} />
          </g>
        ))}
      </g>
      <circle cx="12" cy="12" r="1.15" fill="currentColor" />
    </svg>
  );
}
