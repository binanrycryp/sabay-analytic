"use client";

/**
 * Instrument marks.
 *
 * The brand artwork is the same one TradingView serves on its symbol pages
 * (`s3-symbol-logo.tradingview.com`), downloaded once into `public/logos/` so the
 * desk never hot-links a third-party CDN at render time. Each file keeps its
 * original "by TradingView" comment, which is the attribution.
 *
 * If an image is missing the hand-drawn mark is used instead, so a broken asset
 * can never leave an empty circle in the watchlist.
 */

import { useState } from "react";
import {
  BitcoinMark,
  CrudeMark,
  EthereumMark,
  EuroMark,
  GoldMark,
  NasdaqMark,
  PoundMark,
} from "@/components/app/terminal/symbol-logo";

const SOURCES: Record<string, { src: string; alt: string }> = {
  XAUUSD: { src: "/logos/xau.svg", alt: "Gold" },
  BTCUSDT: { src: "/logos/xtvcbtc.svg", alt: "Bitcoin" },
  ETHUSDT: { src: "/logos/xtvceth.svg", alt: "Ethereum" },
  EURUSD: { src: "/logos/eur.svg", alt: "Euro" },
  GBPUSD: { src: "/logos/gbp.svg", alt: "Pound sterling" },
  NAS100: { src: "/logos/ndx.svg", alt: "Nasdaq 100" },
  USO: { src: "/logos/wti.svg", alt: "WTI crude" },
};

const FALLBACK: Record<string, (props: { size?: number; className?: string }) => React.ReactElement> = {
  XAUUSD: GoldMark,
  BTCUSDT: BitcoinMark,
  ETHUSDT: EthereumMark,
  EURUSD: EuroMark,
  GBPUSD: PoundMark,
  NAS100: NasdaqMark,
  USO: CrudeMark,
};

export function TradingViewLogo({ symbol, size = 24, className }: { symbol: string; size?: number; className?: string }) {
  const [failed, setFailed] = useState(false);
  const source = SOURCES[symbol];
  const Fallback = FALLBACK[symbol] ?? GoldMark;

  if (!source || failed) {
    return <Fallback size={size} className={className} />;
  }

  return (
    // eslint-disable-next-line @next/next/no-img-element -- local, fixed-size vector asset
    <img
      src={source.src}
      alt={source.alt}
      width={size}
      height={size}
      onError={() => setFailed(true)}
      className={className}
      style={{ width: size, height: size, borderRadius: "50%", objectFit: "cover", flex: "0 0 auto" }}
    />
  );
}
