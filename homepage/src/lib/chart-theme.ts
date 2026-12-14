/**
 * Resolve design tokens for canvas-based consumers.
 *
 * `lightweight-charts` paints into a canvas through its own options object. It
 * parses colour strings itself, so `var(--bull)` is not a colour to it — it
 * fails or paints black. The desk's theme is expressed entirely in CSS custom
 * properties, so the chart has to read those properties and hand the library
 * concrete values, then re-read them when the theme changes.
 *
 * One resolver, one place that knows the mapping: every chart option that
 * belongs to the palette comes from here instead of a literal.
 */

export type ChartTheme = {
  theme: "light" | "dark";
  /** Axis / scale label type. */
  text: string;
  /** Panel chrome: scale borders and the grid. */
  border: string;
  gridVert: string;
  gridHorz: string;
  up: string;
  down: string;
  wickUp: string;
  wickDown: string;
  /** Crosshair lines and the label plate behind their price. */
  crosshair: string;
  crosshairHorz: string;
  crosshairLabelBg: string;
  crosshairLabelText: string;
  /** The quiet SABAY watermark under the candles. */
  watermark: string;
  watermarkSub: string;
  /** Chart level lines (entry / stop / target / spot / position side). */
  levelEntry: string;
  levelStop: string;
  levelTarget: string;
  levelSpot: string;
  levelLong: string;
  levelShort: string;
  /** Volume columns. */
  volumeUp: string;
  volumeDown: string;
  /** The signal plates drawn by the canvas primitive. */
  labelBuyFill: string;
  labelSellFill: string;
  labelText: string;
};

/** The tokens the chart reads. Keep in sync with theme.css. */
const TOKENS = [
  "--chart-axis",
  "--chart-grid",
  "--line-1",
  "--chart-up",
  "--chart-down",
  "--bull",
  "--bear",
  "--accent",
  "--warn",
  "--info",
  "--text-7",
] as const;

function read(styles: CSSStyleDeclaration, name: string, fallback: string): string {
  const value = styles.getPropertyValue(name).trim();
  return value || fallback;
}

/**
 * Read the current theme. Safe on the server: returns the dark defaults, which
 * is also what the first paint of the chart shows before `data-theme` is known.
 */
export function chartTheme(): ChartTheme {
  if (typeof window === "undefined") return DARK_FALLBACK;

  const styles = getComputedStyle(document.documentElement);
  const theme = document.documentElement.dataset.theme === "light" ? "light" : "dark";
  const up = read(styles, "--chart-up", DARK_FALLBACK.up);
  const down = read(styles, "--chart-down", DARK_FALLBACK.down);
  const grid = read(styles, "--chart-grid", DARK_FALLBACK.gridVert);
  // Hairline alpha is theme-aware already; the chart needs it as a colour.
  const line = read(styles, "--line-1", "rgba(238,241,234,0.09)");
  const axis = read(styles, "--chart-axis", DARK_FALLBACK.text);
  const accent = read(styles, "--accent", DARK_FALLBACK.levelEntry);
  const labelBg = theme === "light" ? "#f8f7f3" : "#0e131c";

  return {
    theme,
    text: axis,
    border: line,
    gridVert: grid,
    gridHorz: grid,
    up,
    down,
    wickUp: withAlpha(up, 0.72),
    wickDown: withAlpha(down, 0.72),
    crosshair: withAlpha(accent, 0.38),
    crosshairHorz: withAlpha(accent, 0.28),
    crosshairLabelBg: labelBg,
    crosshairLabelText: theme === "light" ? "#16170f" : "#f2f6fb",
    watermark: theme === "light" ? "rgba(22,23,15,0.055)" : "rgba(238,241,234,0.05)",
    watermarkSub: theme === "light" ? "rgba(22,23,15,0.04)" : "rgba(238,241,234,0.035)",
    levelEntry: accent,
    levelStop: down,
    levelTarget: up,
    levelSpot: read(styles, "--text-7", "#8b93a7"),
    levelLong: up,
    levelShort: down,
    volumeUp: withAlpha(up, 0.34),
    volumeDown: withAlpha(down, 0.34),
    labelBuyFill: theme === "light" ? "#0d7a58" : "#26a269",
    labelSellFill: theme === "light" ? "#b8333f" : "#cc2f3a",
    labelText: "#ffffff",
  };
}

/** `#35c79a` + 0.3 → `rgba(53,199,154,0.3)`. Leaves non-hex values alone. */
export function withAlpha(color: string, alpha: number): string {
  const hex = color.trim();
  if (!hex.startsWith("#")) return hex;
  let h = hex.slice(1);
  if (h.length === 3) h = h.split("").map((c) => c + c).join("");
  if (h.length !== 6) return hex;
  const r = parseInt(h.slice(0, 2), 16);
  const g = parseInt(h.slice(2, 4), 16);
  const b = parseInt(h.slice(4, 6), 16);
  return `rgba(${r},${g},${b},${alpha})`;
}

const DARK_FALLBACK: ChartTheme = {
  theme: "dark",
  text: "#8d978a",
  border: "rgba(238,241,234,0.09)",
  gridVert: "rgba(238,241,234,0.06)",
  gridHorz: "rgba(238,241,234,0.06)",
  up: "#35c79a",
  down: "#f0656f",
  wickUp: "rgba(53,199,154,0.72)",
  wickDown: "rgba(240,101,111,0.72)",
  crosshair: "rgba(217,190,134,0.38)",
  crosshairHorz: "rgba(217,190,134,0.28)",
  crosshairLabelBg: "#0e131c",
  crosshairLabelText: "#f2f6fb",
  watermark: "rgba(238,241,234,0.05)",
  watermarkSub: "rgba(238,241,234,0.035)",
  levelEntry: "#d9be86",
  levelStop: "#f0656f",
  levelTarget: "#35c79a",
  levelSpot: "#8b93a7",
  levelLong: "#35c79a",
  levelShort: "#f0656f",
  volumeUp: "rgba(53,199,154,0.34)",
  volumeDown: "rgba(240,101,111,0.34)",
  labelBuyFill: "#26a269",
  labelSellFill: "#cc2f3a",
  labelText: "#ffffff",
};

/**
 * Call `onChange` whenever the theme flips.
 *
 * The toggle writes `document.documentElement.dataset.theme`, and the OS
 * preference can flip it too, so the observer watches the attribute rather than
 * trusting a single caller.
 */
export function watchTheme(onChange: (theme: ChartTheme) => void): () => void {
  if (typeof window === "undefined") return () => {};
  const root = document.documentElement;
  let last = root.dataset.theme;
  const observer = new MutationObserver(() => {
    if (root.dataset.theme === last) return;
    last = root.dataset.theme;
    onChange(chartTheme());
  });
  observer.observe(root, { attributes: true, attributeFilter: ["data-theme"] });

  const media = window.matchMedia("(prefers-color-scheme: light)");
  const onMedia = () => {
    if (!window.localStorage.getItem("sabay-theme")) onChange(chartTheme());
  };
  media.addEventListener?.("change", onMedia);

  return () => {
    observer.disconnect();
    media.removeEventListener?.("change", onMedia);
  };
}
