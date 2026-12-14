/**
 * Generate the light-theme bridge for legacy hardcoded colours.
 *
 * The desk was written dark-first: `text-white`, `text-ink-200`, `bg-[#0c1018]`
 * and hundreds of siblings point at literal values. Rewriting every one of them
 * into semantic tokens is the right long-term move, but doing it in one sweep
 * risks silently re-meaning a colour (a dark hex can be a ground on one screen
 * and a text colour on another).
 *
 * So the migration is staged:
 *
 *   1. Components that carry identity (shell, hero, header, brand) now read
 *      `var(--text-1)`, `var(--line-1)`, `var(--accent)` … directly.
 *   2. Everything still on literals gets a scoped `[data-theme="light"]` rule
 *      here, generated from the real class inventory in `src/`. The dark theme
 *      is untouched, so this cannot regress night mode.
 *
 * Two families are covered:
 *
 *   • ARBITRARY HEX  `text-[#d9be86]`, `bg-[#08090a]/[0.6]`, `border-[#fff]`
 *     mapped by luminance/hue role: dark grounds become paper steps, light
 *     inks become the ink ramp, accents become the AA-darkened paper accents.
 *
 *   • NAMED PALETTE  `text-white`, `text-ink-300/70`, `bg-white/[0.04]`,
 *     `text-jade-400`, `bg-gold-300` … mapped by *role*, because the name
 *     already states the role: white/ink-N are the text ramp, jade is bull,
 *     gold is the accent. An alpha suffix stays an alpha, expressed with
 *     color-mix so a 4% white wash becomes a 4% ink wash rather than vanishing.
 *
 * Usage:  node scripts/gen-light.mjs           (writes the CSS)
 *         node scripts/gen-light.mjs --report  (print what would change)
 */
import fs from "node:fs";
import path from "node:path";

const root = path.join(process.cwd(), "src");
const OUT = path.join(root, "styles", "theme-light.generated.css");
const report = process.argv.includes("--report");

const files = [];
(function walk(dir) {
  for (const name of fs.readdirSync(dir)) {
    // Dot-directories hold archived copies of the app (.backup-dark) and the
    // screenshot profile. Scanning them re-introduced classes that no longer
    // exist and generated rules for markup nothing renders.
    if (name.startsWith(".")) continue;
    const full = path.join(dir, name);
    const st = fs.statSync(full);
    if (st.isDirectory()) walk(full);
    else if (/\.(tsx|ts)$/.test(name)) files.push(full);
  }
})(root);

/* ── arbitrary hex ──────────────────────────────────────────────────────── */

const HEX_TOKEN =
  /(?<![\w-])((?:text|bg|border|from|to|via|ring|divide|fill|stroke|placeholder|outline|decoration|caret|accent|shadow)-\[#([0-9a-fA-F]{3,8})\](?:\/(?:\[([\d.]+)\]|(\d{1,3})))?)/g;

function parseHex(hex) {
  let h = hex.toLowerCase().replace("#", "");
  if (h.length === 3) h = h.split("").map((c) => c + c).join("");
  if (h.length === 4) h = h.slice(0, 3).split("").map((c) => c + c).join("");
  if (h.length === 8) h = h.slice(0, 6);
  return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
}

function rgbToHsl(r, g, b) {
  r /= 255; g /= 255; b /= 255;
  const max = Math.max(r, g, b), min = Math.min(r, g, b);
  let h = 0, s = 0;
  const l = (max + min) / 2;
  if (max !== min) {
    const d = max - min;
    s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
    if (max === r) h = ((g - b) / d + (g < b ? 6 : 0)) / 6;
    else if (max === g) h = ((b - r) / d + 2) / 6;
    else h = ((r - g) / d + 4) / 6;
  }
  return [h * 360, s, l];
}

const PAPER = [244, 243, 238];
const PAPER_RAISED = [248, 247, 243];
const WHITE = [255, 255, 255];
const PAPER_SUNK = [238, 237, 230];
const PAPER_DEEP = [228, 226, 217];
const INK_1 = [22, 23, 15];
const INK_2 = [47, 50, 40];
const INK_3 = [74, 79, 67];
const INK_4 = [92, 98, 84];
const INK_5 = [106, 112, 98];
const ACCENT = [138, 106, 34];
const BULL = [13, 122, 88];
const BEAR = [194, 59, 76];
const WARN = [161, 98, 15];
const INFO = [63, 98, 133];
const VIOLET = [106, 88, 191];

/**
 * Literal hex → paper-theme role.
 *
 * The property matters. `bg-[#f7f6f1]` is a panel and stays a light panel;
 * `text-[#f7f6f1]` is primary type on night and must invert to ink. Judging
 * both on luminance alone turned the auth page's cream aside into a solid gold
 * block — a near-white cream has high *HSL* saturation (a 3/255 channel spread
 * at l≈0.95), so the accent branch claimed it.
 */
const SURFACE_PROPS = new Set(["bg", "from", "via", "to", "fill", "stroke", "shadow"]);

function mapHex(hex, alpha, prop) {
  const [r, g, b] = parseHex(hex);
  const [h, s, l] = rgbToHsl(r, g, b);
  const a = alpha == null ? 1 : Number(alpha);
  const isSurface = SURFACE_PROPS.has(prop);
  // Absolute channel spread, not HSL saturation: 14/255 is a neutral whatever
  // the lightness says.
  const chroma = Math.max(r, g, b) - Math.min(r, g, b);
  const neutral = chroma < 14;

  if (isSurface) {
    // Dark grounds and raised night surfaces step up into paper.
    if (l < 0.2) {
      if (l < 0.055) return [...PAPER, a];
      if (l < 0.085) return [...PAPER_RAISED, a];
      if (l < 0.12) return [...WHITE, a];
      if (l < 0.18) return [...PAPER_SUNK, a];
      return [...PAPER_DEEP, a];
    }
    // A fill that is already light is a paper island (the auth panels, code
    // blocks, cream cards). Leave it exactly as designed.
    if (l > 0.82) return null;
    if (neutral) return [...PAPER_SUNK, a];
  } else if (neutral) {
    // Foreground neutrals follow the text ramp in both directions.
    if (l > 0.94) return [...INK_1, a];
    if (l > 0.87) return [...INK_2, a];
    if (l > 0.80) return [...INK_3, a];
    if (l > 0.74) return [...INK_4, a];
    if (l > 0.2) return [...INK_5, a];
    return [...PAPER, a];
  }
  // Light *tinted* type (a cream label on a gold wash) keeps its hue and
  // deepens, rather than turning neutral: #f6e9cf on a 12% gold pill is high
  // contrast on night, and ink-brown on the same pill in light mode is 1:1.

  // Pale champagne (a cream label on a gold wash) is a very desaturated
  // gold: it has to keep the accent hue, so the saturation gate is wide.
  if (25 <= h && h <= 70 && s < 0.8) return [...ACCENT, a];
  if (130 <= h && h <= 180) return [...BULL, a];
  if (h >= 330 || h < 15) return [...BEAR, a];
  if (h >= 15 && h < 35) return [...WARN, a];
  if (h >= 180 && h <= 250) return [...INFO, a];
  if (h >= 250 && h <= 320) return [...VIOLET, a];
  // Everything else: keep a readable neutral rather than inventing a hue.
  return [...INK_5, a];
}

/* ── named palette ──────────────────────────────────────────────────────── */

/** Named ink steps describe a light-on-dark ramp. Invert the ramp direction. */
const INK_STEP = {
  50: "var(--text-1)",
  100: "var(--text-1)",
  200: "var(--text-2)",
  300: "var(--text-3)",
  400: "var(--text-4)",
  500: "var(--text-5)",
  600: "var(--text-6)",
  // The 700–950 end is used as grounds (bg-ink-950 and friends).
  700: "var(--surface-3)",
  800: "var(--surface-2)",
  850: "var(--surface-2)",
  900: "var(--surface-1)",
  950: "var(--surface-0)",
};

const NEUTRAL_NAME = /^(white|black|ink-\d{2,3})$/;
const HUE_NAME = /^(jade|gold|btc|bull|bear|warn|info|violet|ice)-(\d{3})$/;

/** Named hue step → semantic token, per property family. */
function hueToken(name, prop) {
  const solid = prop !== "text" && prop !== "placeholder" && prop !== "caret";
  const m = HUE_NAME.exec(name);
  if (!m) return null;
  const [family, step] = [m[1], Number(m[2])];

  if (family === "jade" || family === "bull") return solid ? "var(--bull)" : "var(--bull-strong)";
  if (family === "bear") return solid ? "var(--bear)" : "var(--bear-strong)";
  if (family === "warn") return "var(--warn)";
  if (family === "info" || family === "ice") return "var(--info)";
  if (family === "violet") return "var(--violet)";
  if (family === "gold") return solid ? "var(--accent)" : "var(--accent)";
  if (family === "btc") return "var(--warn)";
  // Unreachable, but a step-specific fallback keeps older class names alive.
  return step >= 500 ? "var(--accent)" : "var(--accent-ink)";
}

/**
 * Compose the declaration value.
 * `alpha` is the suffix on the utility (`/45`, `/[0.04]`); a white wash on
 * night becomes an ink wash on paper, which is what the alpha is for.
 */
function namedValue(name, alpha, prop) {
  if (name === "white" || name === "black") {
    if (!alpha) return prop === "text" || prop === "placeholder" || prop === "caret" ? "var(--text-1)" : "var(--ink-solid)";
    const pct = alpha <= 1 ? alpha * 100 : alpha;
    return `color-mix(in srgb, var(--text-1) ${pct.toFixed(2).replace(/\.?0+$/, "")}%, transparent)`;
  }
  const ink = INK_STEP[name.replace("ink-", "")];
  if (ink) {
    if (!alpha) return ink;
    const pct = alpha <= 1 ? alpha * 100 : alpha;
    // A translucent ink step is a wash, not a second text colour.
    return `color-mix(in srgb, ${ink} ${pct.toFixed(2).replace(/\.?0+$/, "")}%, transparent)`;
  }
  const hue = hueToken(name, prop);
  if (hue) {
    if (!alpha) return hue;
    const pct = alpha <= 1 ? alpha * 100 : alpha;
    return `color-mix(in srgb, ${hue} ${pct.toFixed(2).replace(/\.?0+$/, "")}%, transparent)`;
  }
  return null;
}

// The opacity suffix is part of the captured class, so `text-white` and
// `text-white/45` stay distinct keys instead of collapsing into one rule.
const NAMED_TOKEN =
  /(?<![\w-])((?:text|bg|border|from|to|via|ring|divide|fill|stroke|placeholder|outline|decoration|caret)-(?:white|black|ink-\d{2,3}|jade-\d{3}|gold-\d{3}|btc-\d{3}|bull-\d{3}|bear-\d{3}|warn-\d{3}|info-\d{3}|violet-\d{3}|ice)(?:\/(?:\[([\d.]+)\]|(\d{1,3})))?)/g;

/* ── scan ───────────────────────────────────────────────────────────────── */

const HEX_CLASSES = new Map();
const NAMED_CLASSES = new Map();

for (const file of files) {
  const src = fs.readFileSync(file, "utf8");
  let m;
  HEX_TOKEN.lastIndex = 0;
  while ((m = HEX_TOKEN.exec(src))) {
    const cls = m[1];
    // `bg-[#hex]/10` is a percentage (0.10); `bg-[#hex]/[0.1]` is already a
    // fraction. Mixing them up emitted opaque backgrounds wherever a bare
    // `/10` appeared, which painted chips solid mid-grey in light mode.
    const alpha = m[3] != null ? Number(m[3]) : m[4] != null ? Number(m[4]) / 100 : null;
    HEX_CLASSES.set(`${cls}|${m[2]}|${alpha}`, { cls, hex: m[2], alpha });
  }
  NAMED_TOKEN.lastIndex = 0;
  while ((m = NAMED_TOKEN.exec(src))) {
    const cls = m[1];
    const bracket = m[2] ?? null;
    const plain = m[3] ?? null;
    const alpha = bracket != null ? Number(bracket) : plain != null ? Number(plain) / 100 : null;
    NAMED_CLASSES.set(`${cls}|${alpha}`, { cls, alpha });
  }
}

/* ── emit ───────────────────────────────────────────────────────────────── */

const PROP = {
  text: "color",
  bg: "background-color",
  border: "border-color",
  ring: "--tw-ring-color",
  divide: "border-color",
  fill: "fill",
  stroke: "stroke",
  placeholder: "color",
  outline: "outline-color",
  decoration: "text-decoration-color",
  caret: "caret-color",
  accent: "accent-color",
  from: "--tw-gradient-from",
  via: "--tw-gradient-via",
  to: "--tw-gradient-to",
};

const escapeClass = (cls) => cls.replace(/[.#%\[\]\/()]/g, (c) => "\\" + c);

/* ── identity islands ───────────────────────────────────────────────────── */
/*
 * Some screens pick their own ground in *both* themes and must therefore opt
 * out of the light bridge entirely:
 *
 *   `.auth-paper`  the old cream auth design (kept for reference pages that
 *                  still use it) — literal cream ground, ink type.
 *   `.auth-dark`   the current auth design — literal night ground, bone type,
 *                  gold accent. Inverting it to paper would destroy it.
 *
 * For each island the classes below are pinned to their original literals, so
 * nothing inside them changes with the theme. That is exactly the intent.
 */
const PAPER_ISLAND_FILES = [
  "src/components/auth/auth-screen.tsx",
  "src/components/auth/auth-form.tsx",
  "src/components/auth/auth-visual.tsx",
  "src/components/auth/google-mark.tsx",
  // The lockup is rendered inside the dark island, so its ink ramp must not
  // flip to paper there (it is still used on cream pages via tone="ink").
  "src/components/brand/logo.tsx",
  "src/app/login/page.tsx",
  "src/app/register/page.tsx",
  // The homepage scan demo is a product visual: a literal night terminal
  // panel in both themes, like the hero's founders card.
  "src/components/marketing/agent-flow.tsx",
];

/** `--color-gold-300: #ebd8b2;` → { "gold-300": "#ebd8b2" } */
function paletteFromTheme() {
  const css = fs.readFileSync(path.join(root, "styles", "globals.css"), "utf8");
  const map = new Map([["white", "#ffffff"], ["black", "#000000"]]);
  const re = /--color-([a-z0-9-]+):\s*(#[0-9a-fA-F]{3,8});/g;
  let m;
  while ((m = re.exec(css))) map.set(m[1], m[2]);
  return map;
}

const PALETTE = paletteFromTheme();

const ISLAND_SCOPES = [".auth-paper", ".auth-dark", ".flow-dark"];

function paperIslandRules() {
  const rules = [];
  const seen = new Set();
  for (const scope of ISLAND_SCOPES)
  for (const rel of PAPER_ISLAND_FILES) {
    const abs = path.join(process.cwd(), rel);
    if (!fs.existsSync(abs)) continue;
    const src = fs.readFileSync(abs, "utf8");

    HEX_TOKEN.lastIndex = 0;
    let m;
    while ((m = HEX_TOKEN.exec(src))) {
      const cls = m[1];
      const prop = cls.split("-")[0];
      const cssProp = PROP[prop];
      if (!cssProp) continue;
      const alpha = m[3] != null ? Number(m[3]) : m[4] != null ? Number(m[4]) / 100 : null;
      const [r, g, b] = parseHex(m[2]);
      const value = alpha == null || alpha > 0.999
        ? `rgb(${r}, ${g}, ${b})`
        : `rgba(${r}, ${g}, ${b}, ${alpha.toFixed(3)})`;
      const key = `${scope}|${cls}|${cssProp}`;
      if (seen.has(key)) continue;
      seen.add(key);
      rules.push(`[data-theme="light"] ${scope} .${escapeClass(cls)} { ${cssProp}: ${value}; }`);
    }

    NAMED_TOKEN.lastIndex = 0;
    while ((m = NAMED_TOKEN.exec(src))) {
      const cls = m[1];
      const prop = cls.split("-")[0];
      const cssProp = PROP[prop];
      if (!cssProp) continue;
      const name = cls.slice(prop.length + 1).split("/")[0];
      const hex = PALETTE.get(name);
      if (!hex) continue;
      const alpha = m[2] != null ? Number(m[2]) : m[3] != null ? Number(m[3]) / 100 : null;
      const [r, g, b] = parseHex(hex);
      const value = alpha == null || alpha > 0.999
        ? `rgb(${r}, ${g}, ${b})`
        : `rgba(${r}, ${g}, ${b}, ${alpha.toFixed(3)})`;
      const key = `${scope}|${cls}|${cssProp}`;
      if (seen.has(key)) continue;
      seen.add(key);
      rules.push(`[data-theme="light"] ${scope} .${escapeClass(cls)} { ${cssProp}: ${value}; }`);
    }
  }
  return rules.sort();
}

const lines = [
  "/* AUTO-GENERATED light-theme bridge for the legacy hardcoded palette.",
  "   Generated by scripts/gen-light.mjs — do not edit by hand.",
  "",
  "   Every rule is scoped to [data-theme=\"light\"], so the dark theme is",
  "   untouched and this file can never regress night mode. Values are semantic",
  "   tokens, not new literals: a rule here says \"this class means the text",
  "   ramp\", which is exactly why it has to flip on paper.",
  "",
  "   New components should use the tokens in theme.css directly and not need",
  "   this bridge at all. */",
  "",
  "/* ── named palette roles ─────────────────────────────────────────────── */",
];

const emit = (section, cls, cssProp, value, seen) => {
  const key = `${cls}|${cssProp}`;
  if (seen.has(key)) return;
  seen.add(key);
  section.push(`[data-theme="light"] .${escapeClass(cls)} { ${cssProp}: ${value}; }`);
};

const seenNamed = new Set();
const namedOut = [];
const hexOut = [];

for (const { cls, alpha } of [...NAMED_CLASSES.values()].sort((a, b) => a.cls.localeCompare(b.cls))) {
  const prop = cls.split("-")[0];
  const cssProp = PROP[prop];
  if (!cssProp) continue;
  // Strip the property prefix AND the opacity suffix to get the palette name
  // (`text-ink-300/70` → `ink-300`). Leaving the suffix in meant every
  // translucent utility missed the lookup and kept its literal white.
  const name = cls.slice(prop.length + 1).split("/")[0];
  const value = namedValue(name, alpha, prop);
  if (!value) continue;
  emit(namedOut, cls, cssProp, value, seenNamed);
}

const seenHex = new Set();
for (const { cls, hex, alpha } of [...HEX_CLASSES.values()].sort((a, b) => a.cls.localeCompare(b.cls))) {
  const prop = cls.split("-")[0];
  const cssProp = PROP[prop];
  if (!cssProp) continue;
  const mapped = mapHex(hex, alpha, prop);
  if (!mapped) continue;
  const [r, g, b, a] = mapped;
  const value = a < 0.999 ? `rgba(${r}, ${g}, ${b}, ${a.toFixed(3)})` : `rgb(${r}, ${g}, ${b})`;
  emit(hexOut, cls, cssProp, value, seenHex);
}

const islandOut = paperIslandRules();
lines.push(
  ...namedOut,
  "",
  "/* ── literal hex roles ───────────────────────────────────────────────── */",
  ...hexOut,
  "",
  "/* ── identity islands hold their literal values in both themes ─────────── */",
  ...islandOut,
  "",
);

if (report) {
  console.log("files:", files.length);
  console.log("named classes:", seenNamed.size / 2);
  console.log("hex classes:", seenHex.size / 2);
  console.log(namedOut.slice(0, 20).join("\n"));
} else {
  fs.writeFileSync(OUT, lines.join("\n"));
  console.log(
    `wrote ${path.relative(process.cwd(), OUT)} — ${seenNamed.size / 2} named + ${seenHex.size / 2} hex rules`,
  );
}
