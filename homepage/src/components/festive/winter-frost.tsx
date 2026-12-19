import styles from "./winter-frost.module.css";

/**
 * Winter layer — snow drift on the top edge, frost in the corners, cold mist
 * at the bottom. See winter-frost.module.css for how each piece is built.
 *
 * The drift is one inline SVG path tiled through an SVG <pattern>: the bumps
 * stay at their natural size no matter how wide the viewport gets (a stretched
 * path would flatten into a straight line on ultrawide screens). A second,
 * offset copy in a cooler tone sits behind the first so the edge has depth.
 */

/** Snow hanging from the top edge, 460 × 26, generated once and fixed. */
const DRIFT =
  "M0,0 H460 V8.9 C452.3,8.9 452.3,8.7 444.7,8.7 C437,8.7 437,11.1 429.3,11.1 " +
  "C421.7,11.1 421.7,12.5 414,12.5 C406.3,12.5 406.3,11.6 398.7,11.6 " +
  "C391,11.6 391,9.3 383.3,9.3 C375.7,9.3 375.7,7.8 368,7.8 " +
  "C360.3,7.8 360.3,9.1 352.7,9.1 C345,9.1 345,10.3 337.3,10.3 " +
  "C329.7,10.3 329.7,11 322,11 C314.3,11 314.3,10.8 306.7,10.8 " +
  "C299,10.8 299,9.8 291.3,9.8 C283.7,9.8 283.7,9 276,9 " +
  "C268.3,9 268.3,7.9 260.7,7.9 C253,7.9 253,7.7 245.3,7.7 " +
  "C237.7,7.7 237.7,10 230,10 C222.3,10 222.3,12.5 214.7,12.5 " +
  "C207,12.5 207,13.9 199.3,13.9 C191.7,13.9 191.7,13.3 184,13.3 " +
  "C176.3,13.3 176.3,11.1 168.7,11.1 C161,11.1 161,8.6 153.3,8.6 " +
  "C145.7,8.6 145.7,6.8 138,6.8 C130.3,6.8 130.3,7.8 122.7,7.8 " +
  "C115,7.8 115,9.5 107.3,9.5 C99.7,9.5 99.7,11.2 92,11.2 " +
  "C84.3,11.2 84.3,12 76.7,12 C69,12 69,11.6 61.3,11.6 " +
  "C53.7,11.6 53.7,10.1 46,10.1 C38.3,10.1 38.3,10 30.7,10 " +
  "C23,10 23,10.4 15.3,10.4 C7.7,10.4 7.7,8.9 0,8.9 Z";

/** A low snow bank sitting on the bottom edge, 64 x 9, tiles seamlessly. */
const SILL =
  "M0 9 V6 C3 6 3 4 6 4 C9 4 9 5.6 12 5.6 C15 5.6 15 2.8 18 2.8 " +
  "C21 2.8 21 4.8 24 4.8 C27 4.8 27 6 30 6 C33 6 33 3.6 36 3.6 " +
  "C39 3.6 39 5.2 42 5.2 C45 5.2 45 6.8 48 6.8 C51 6.8 51 5 54 5 " +
  "C57 5 57 6.2 60 6.2 C62 6.2 62 6.8 64 6.8 V9 Z";

export function WinterFrost() {
  return (
    <div
      aria-hidden
      data-winter="frost"
      data-winter-item
      className={styles.frost}
    >
      <svg className={styles.cap} aria-hidden focusable="false">
        <defs>
          {/* the back drift is the same path, shifted sideways and drawn first */}
          <pattern
            id="sabay-snow-back"
            width="460"
            height="26"
            patternUnits="userSpaceOnUse"
            patternTransform="translate(170 0)"
          >
            <path d={DRIFT} className={styles.capBack} />
          </pattern>
          <pattern
            id="sabay-snow-front"
            width="460"
            height="26"
            patternUnits="userSpaceOnUse"
          >
            <path d={DRIFT} className={styles.capFront} />
          </pattern>
        </defs>
        <rect width="100%" height="26" fill="url(#sabay-snow-back)" />
        <rect width="100%" height="26" fill="url(#sabay-snow-front)" />
      </svg>
      {/* icicles hanging from the snow lip: a fixed pattern behind the drift */}
      <svg className={styles.ice} aria-hidden focusable="false">
        <defs>
          <pattern
            id="sabay-ice"
            width="84"
            height="26"
            patternUnits="userSpaceOnUse"
          >
            <g className={styles.iceShape}>
              <path d="M6 8 L9.6 8 L7.8 20 Z" />
              <path d="M18 10 L20.4 10 L19.2 16 Z" />
              <path d="M31 9 L35.2 9 L33 24 Z" />
              <path d="M46 10 L48.6 10 L47.3 15.5 Z" />
              <path d="M59 9 L62.4 9 L60.7 21 Z" />
              <path d="M72 10 L74.8 10 L73.4 14.6 Z" />
            </g>
          </pattern>
        </defs>
        <rect width="100%" height="26" fill="url(#sabay-ice)" />
      </svg>
      {/* a slim drift on the bottom sill — low enough to clear every footer line */}
      <svg className={styles.sill} aria-hidden focusable="false">
        <defs>
          <pattern
            id="sabay-sill-back"
            width="64"
            height="9"
            patternUnits="userSpaceOnUse"
            patternTransform="translate(26 0)"
          >
            <path d={SILL} className={styles.sillBack} />
          </pattern>
          <pattern
            id="sabay-sill-front"
            width="64"
            height="9"
            patternUnits="userSpaceOnUse"
          >
            <path d={SILL} className={styles.sillFront} />
          </pattern>
        </defs>
        <rect width="100%" height="9" fill="url(#sabay-sill-back)" />
        <rect width="100%" height="9" fill="url(#sabay-sill-front)" />
      </svg>
      <div className={styles.aurora} />
      <div className={styles.mist} />
    </div>
  );
}
