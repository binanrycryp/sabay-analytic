import styles from "./winter-frost.module.css";

/**
 * Winter layer — cold air: a glacier wash falling from the top edge, frost
 * bleeding into the top corners, and two faint snow crystals tucked into the
 * corners. Fixed, pointer-events: none, mounted once in the root layout.
 */

const CX = 60;
const CY = 60;
const R = 52;

type Branch = { x1: number; y1: number; x2: number; y2: number };

/** One large six-armed snow crystal, drawn in a 120 × 120 box. */
function SnowCrystal() {
  const arm = (i: number) => {
    const a = (Math.PI / 3) * i - Math.PI / 2;
    const c = Math.cos(a);
    const sn = Math.sin(a);
    const at = (r: number) => ({ x: CX + c * r, y: CY + sn * r });
    const branch = (r0: number, side: number, len: number): Branch => {
      const o = at(r0);
      const ang = a + (side * Math.PI) / 3;
      return { x1: o.x, y1: o.y, x2: o.x + Math.cos(ang) * len, y2: o.y + Math.sin(ang) * len };
    };
    return {
      tip: at(R),
      hexA: at(15),
      hexB: { x: CX + Math.cos(a + Math.PI / 3) * 15, y: CY + Math.sin(a + Math.PI / 3) * 15 },
      branches: [
        branch(R * 0.64, 1, 16),
        branch(R * 0.64, -1, 16),
        branch(R * 0.38, 1, 10),
        branch(R * 0.38, -1, 10),
        branch(R * 0.86, 1, 7),
        branch(R * 0.86, -1, 7),
      ],
    };
  };
  const arms = Array.from({ length: 6 }, (_, i) => ({ key: i, ...arm(i) }));

  return (
    <svg viewBox="0 0 120 120" aria-hidden focusable="false">
      <g fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
        {arms.map(({ key, tip, hexA, hexB, branches }) => (
          <g key={key}>
            <line x1={CX} y1={CY} x2={tip.x} y2={tip.y} />
            <line x1={hexA.x} y1={hexA.y} x2={hexB.x} y2={hexB.y} />
            {branches.map((b, i) => (
              <line key={i} x1={b.x1} y1={b.y1} x2={b.x2} y2={b.y2} />
            ))}
          </g>
        ))}
      </g>
      <circle cx={CX} cy={CY} r="4" fill="none" stroke="currentColor" strokeWidth="1.6" />
    </svg>
  );
}

export function WinterFrost() {
  return (
    <div aria-hidden data-winter="frost" data-winter-item className={styles.frost}>
      <span className={styles.crystalA}>
        <SnowCrystal />
      </span>
      <span className={styles.crystalB}>
        <SnowCrystal />
      </span>
    </div>
  );
}
