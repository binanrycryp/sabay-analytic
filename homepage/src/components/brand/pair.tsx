import { cn } from "@/lib/utils";

/**
 * Sector marks and instrument marks.
 *
 * One rule for both: a flat chip, a single hairline, no bevels or gradients.
 * The colour says which market it is; the glyph says the same thing again, so
 * the mark stays readable when the colour is lost to a screenshot or a
 * colour-blind reader.
 */

export type Sector = "fx" | "btc" | "gold" | "energy";

export const SECTOR_META: Record<Sector, { label: string; short: string; pair: string }> = {
  fx: { label: "Forex", short: "FX", pair: "EUR / USD" },
  btc: { label: "Bitcoin", short: "BTC", pair: "BTC / USDT" },
  gold: { label: "Gold", short: "XAU", pair: "XAU / USD" },
  energy: { label: "Energy", short: "WTI", pair: "WTI / BRENT" },
};

/** Flat chip classes per sector. Keys line up with the CSS in globals.css. */
const CHIP: Record<Sector, string> = {
  fx: "coin fx",
  btc: "coin coin-btc",
  gold: "coin coin-gold",
  energy: "coin coin-energy",
};

/** One sector chip, any market. */
export function SectorToken({
  sector,
  size = 56,
  className,
  glyph = true,
}: {
  sector: Sector;
  size?: number;
  className?: string;
  glyph?: boolean;
}) {
  return (
    <span
      className={cn(CHIP[sector], "shrink-0", className)}
      style={{ width: size, height: size }}
      aria-hidden
    >
      {glyph ? <Glyph sector={sector} size={size} /> : null}
    </span>
  );
}

/* ── per-instrument marks ──────────────────────────────────────────────────
 *
 * A sector chip is right for "which market is this" (FX, crypto, metals,
 * energy). In a watchlist it is not enough: every FX pair would share the FX
 * chip, so the rows cannot be scanned by sight.
 *
 * These marks follow the TradingView watchlist convention:
 *   - FX pairs: two overlapping country flags, base currency flag on top.
 *   - crypto: the asset's own logo (Bitcoin, Ethereum).
 *   - gold:  the gold-bar mark; oil: an oil drop.
 *
 * TradingView's own FX logo files (including all country flags) return HTTP 403
 * from their CDN, so the flags are drawn here as original stripped-down SVG
 * that stays readable at 16-22px. The Bitcoin, Ethereum and gold logos are the
 * real TradingView SVG files, downloaded and self-hosted under /public/symbols
 * (no hotlinking).
 */

export type PairKey = "USD" | "EUR" | "GBP" | "JPY" | "BTC" | "ETH" | "XAU" | "WTI";

type FlagName = "eu" | "us" | "gb" | "jp" | "au" | "ca" | "ch";

/** Currency code → flag asset. */
const CURRENCY_FLAG: Record<string, FlagName> = {
  EUR: "eu",
  USD: "us",
  GBP: "gb",
  JPY: "jp",
  AUD: "au",
  CAD: "ca",
  CHF: "ch",
};

/**
 * Which flags a symbol should show, base currency first.
 *
 * Split the six-letter code rather than prefix-matching: AUDUSD must show the
 * Australian flag over the US one, and a prefix test cannot tell base from
 * quote. Index and commodity symbols have no currency pair, so they take the
 * asset mark instead.
 */
function pairFlagsFor(symbol: string): [FlagName, FlagName] | null {
  const sym = symbol.toUpperCase();
  if (sym.length !== 6) return null;
  const base = CURRENCY_FLAG[sym.slice(0, 3)];
  const quote = CURRENCY_FLAG[sym.slice(3, 6)];
  if (!base || !quote) return null;
  return [base, quote];
}

/** Which single-asset mark a symbol should show (non-FX). */
function assetFor(symbol: string): PairKey | null {
  const sym = symbol.toUpperCase();
  if (sym.startsWith("BTC")) return "BTC";
  if (sym.startsWith("ETH")) return "ETH";
  if (sym.startsWith("XAU")) return "XAU";
  // Silver, oil and the index futures have no logo asset of their own. They
  // fall through to the text mark rather than borrowing gold's or WTI's.
  if (sym.includes("OIL") || sym.startsWith("WTI") || sym.startsWith("BRENT")) return "WTI";
  return null;
}

const FLAG_PATH: Record<FlagName, string> = {
  eu: "/symbols/flag-eu.svg",
  us: "/symbols/flag-us.svg",
  gb: "/symbols/flag-uk.svg",
  jp: "/symbols/flag-jp.svg",
  au: "/symbols/flag-au.svg",
  ca: "/symbols/flag-ca.svg",
  ch: "/symbols/flag-ch.svg",
};

/** Self-hosted TradingView asset logos (downloaded once, never hotlinked). */
const ASSET_PATH: Partial<Record<PairKey, string>> = {
  BTC: "/symbols/btc.svg",
  ETH: "/symbols/eth.svg",
  XAU: "/symbols/gold.svg",
  WTI: "/symbols/flag-wti.svg",
};

/**
 * The watchlist mark for one instrument. FX pairs get two overlapping flags
 * (base currency flag on top); anything else gets its own asset logo. Stays
 * legible at the small sizes a list uses.
 */
export function PairMark({
  symbol,
  size = 26,
  className,
}: {
  symbol: string;
  size?: number;
  className?: string;
}) {
  const flags = pairFlagsFor(symbol);
  if (flags) {
    const inner = size * 0.72; // each flag disc; the pair almost fills `size`
    return (
      <span
        className={cn("relative block shrink-0", className)}
        style={{ width: size, height: size }}
        aria-hidden
      >
        {/* quote currency flag, behind */}
        {/* eslint-disable-next-line @next/next/no-img-element -- tiny svg icon; next/image adds no value here */}
        <img
          src={FLAG_PATH[flags[1]]}
          alt=""
          width={inner}
          height={inner}
          className="absolute top-0 right-0 rounded-full object-cover object-center ring-[1.5px] ring-white/15"
          style={{ width: inner, height: inner }}
        />
        {/* base currency flag, in front */}
        {/* eslint-disable-next-line @next/next/no-img-element -- tiny svg icon; next/image adds no value here */}
        <img
          src={FLAG_PATH[flags[0]]}
          alt=""
          width={inner}
          height={inner}
          className="absolute bottom-0 left-0 rounded-full object-cover object-center ring-[1.5px] ring-white/15"
          style={{ width: inner, height: inner }}
        />
      </span>
    );
  }

  const asset = assetFor(symbol);
  const path = asset ? ASSET_PATH[asset] : null;
  return (
    <span
      className={cn(
        "relative grid shrink-0 place-items-center overflow-hidden rounded-[6px]",
        "border border-white/[0.08]",
        asset === "WTI" ? "bg-transparent" : "bg-ink-900",
        className,
      )}
      style={{ width: size, height: size }}
      aria-hidden
    >
      {path ? (
        // eslint-disable-next-line @next/next/no-img-element -- tiny svg icon; next/image adds no value here
        <img src={path} alt="" width={size} height={size} className="h-full w-full object-contain" draggable={false} />
      ) : (
        <span className="font-mono text-[12px] font-semibold text-ink-400">
          {symbol.slice(0, 3)}
        </span>
      )}
    </span>
  );
}

/**
 * Sector glyphs. Every path is drawn in `currentColor` so the chip's tone
 * controls it, and each is a single silhouette that survives 14px.
 */
function Glyph({ sector, size }: { sector: Sector; size: number }) {
  const s = size * 0.72;

  if (sector === "fx") {
    return (
      <svg width={s} height={s} viewBox="0 0 40 40" fill="none" aria-hidden>
        <g stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
          <path d="M9 15h17.5" />
          <path d="M21.5 9.8 27.6 15l-6.1 5.2" />
        </g>
        <g
          stroke="currentColor"
          strokeWidth="3"
          strokeLinecap="round"
          strokeLinejoin="round"
          opacity="0.55"
        >
          <path d="M31 25H13.5" />
          <path d="M18.5 19.8 12.4 25l6.1 5.2" />
        </g>
      </svg>
    );
  }

  if (sector === "btc") {
    return (
      <svg width={s} height={s} viewBox="0 0 40 40" fill="none" aria-hidden>
        <path
          d="M16.2 12.4h2.5v2.1h2.1v-2.1h2.5v2.1h1.2c1.9 0 3.1 1.1 3.1 2.7 0 1.1-.6 1.9-1.5 2.3 1.3.4 2 1.4 2 2.8 0 2-1.5 3.1-3.8 3.1h-1v2.3h-2.5V25h-2.1v2.4h-2.5V25h-1.9v-2.4h1.4v-8h-1.4v-2.2h1.9v-2Zm4.6 4.5v3.2h2c1.1 0 1.8-.6 1.8-1.6s-.7-1.6-1.8-1.6h-2Zm0 5.4v3.6h2.3c1.2 0 1.9-.6 1.9-1.8s-.7-1.8-1.9-1.8h-2.3Z"
          fill="currentColor"
        />
      </svg>
    );
  }

  if (sector === "gold") {
    return (
      <svg width={s} height={s} viewBox="0 0 40 40" fill="none" aria-hidden>
        <path d="M11.4 9.6h17.2l3 5.6H8.4l3-5.6Z" fill="currentColor" opacity="0.9" />
        <path d="M8.4 15.2h23.2l3.2 6H5.2l3.2-6Z" fill="currentColor" opacity="0.7" />
        <path d="M5.2 21.2h29.6l3 5.8H2.2z" fill="currentColor" opacity="0.5" />
        <path d="M5.2 27h29.6l2.4 4.8H2.8L5.2 27Z" fill="currentColor" opacity="0.35" />
      </svg>
    );
  }

  return (
    <svg width={s} height={s} viewBox="0 0 40 40" fill="none" aria-hidden>
      <path
        d="M20 4.4c5.6 7.1 9 11.4 9 15.2a9 9 0 1 1-18 0c0-3.8 3.4-8.1 9-15.2Z"
        fill="currentColor"
      />
      <path
        d="M20 14.6c2 2.7 3.2 4.4 3.2 5.8a3.2 3.2 0 0 1-6.4 0c0-1.4 1.2-3.1 3.2-5.8Z"
        fill="#181d26"
        opacity="0.45"
      />
    </svg>
  );
}
