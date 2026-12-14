"use client";

/**
 * Instrument marks, TradingView style: a round badge with the brand glyph, each
 * one drawn as SVG so it stays sharp at any size and on any display.
 *
 * These are visual marks for the desk's own symbols — gold (Au), Bitcoin, Ether,
 * the euro, the pound, the Nasdaq-100 and WTI crude.
 */

type MarkProps = { size?: number; className?: string };

const ring = "ring-1 ring-white/10";

export function GoldMark({ size = 24, className }: MarkProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" className={className} aria-hidden>
      <defs>
        <linearGradient id="au-g" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#F6DFA6" />
          <stop offset="55%" stopColor="#D8B45F" />
          <stop offset="100%" stopColor="var(--accent)" />
        </linearGradient>
      </defs>
      <circle cx="12" cy="12" r="11.25" fill="url(#au-g)" className={ring} />
      <text
        x="12"
        y="16.2"
        textAnchor="middle"
        fontFamily="Georgia, 'Times New Roman', serif"
        fontSize="10.5"
        fontWeight="700"
        fill="#2A1D05"
      >
        Au
      </text>
    </svg>
  );
}

export function BitcoinMark({ size = 24, className }: MarkProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" className={className} aria-hidden>
      <circle cx="12" cy="12" r="11.25" fill="#F7931A" className={ring} />
      <path
        d="M15.2 10.6c.2-1.4-.85-2.1-2.3-2.6l.47-1.9-1.15-.3-.46 1.85c-.3-.08-.62-.15-.93-.22l.47-1.86-1.15-.3-.47 1.9-2.32-.57-.3 1.23s.85.2.83.2c.46.12.55.43.53.68l-1.27 5.1c-.06.14-.2.35-.52.27.01.01-.83-.2-.83-.2L4.6 18.1l2.2.55c.4.1.8.2 1.19.3l-.48 1.92 1.15.3.47-1.9c.32.09.62.17.93.24l-.46 1.87 1.15.3.48-1.92c1.97.37 3.45.22 4.07-1.56.5-1.44-.02-2.27-1.06-2.81.76-.18 1.33-.68 1.48-1.72Zm-2.63 3.72c-.36 1.44-2.78.66-3.56.47l.63-2.52c.78.2 3.3.58 2.93 2.05Zm.36-3.92c-.32 1.3-2.35.64-3 .48l.57-2.29c.65.16 2.76.46 2.43 1.81Z"
        fill="#fff"
      />
    </svg>
  );
}

export function EthereumMark({ size = 24, className }: MarkProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" className={className} aria-hidden>
      <circle cx="12" cy="12" r="11.25" fill="#343A52" className={ring} />
      <path d="M12 3.6 7.2 12.1 12 15l4.8-2.9L12 3.6Z" fill="#C9D0F5" />
      <path d="M7.2 13.2 12 20.4l4.8-7.2L12 16.1l-4.8-2.9Z" fill="#8A93C8" />
    </svg>
  );
}

export function EuroMark({ size = 24, className }: MarkProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" className={className} aria-hidden>
      <circle cx="12" cy="12" r="11.25" fill="#1B4FBF" className={ring} />
      <text x="12" y="16.4" textAnchor="middle" fontFamily="Inter, system-ui, sans-serif" fontSize="12" fontWeight="700" fill="#fff">
        €
      </text>
    </svg>
  );
}

export function PoundMark({ size = 24, className }: MarkProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" className={className} aria-hidden>
      <circle cx="12" cy="12" r="11.25" fill="#6C3FA8" className={ring} />
      <text x="12" y="16.4" textAnchor="middle" fontFamily="Inter, system-ui, sans-serif" fontSize="12" fontWeight="700" fill="#fff">
        £
      </text>
    </svg>
  );
}

export function NasdaqMark({ size = 24, className }: MarkProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" className={className} aria-hidden>
      <circle cx="12" cy="12" r="11.25" fill="#0B2A3D" className={ring} />
      <path d="M6.5 15.5 10 9.5l3 4 4.5-7" fill="none" stroke="#31C3B4" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="17.5" cy="6.5" r="1.6" fill="#31C3B4" />
    </svg>
  );
}

export function CrudeMark({ size = 24, className }: MarkProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" className={className} aria-hidden>
      <circle cx="12" cy="12" r="11.25" fill="#2B2B33" className={ring} />
      <path
        d="M12 5.5c2.4 3 4.1 5 4.1 7.2A4.1 4.1 0 0 1 12 16.8a4.1 4.1 0 0 1-4.1-4.1c0-2.2 1.7-4.2 4.1-7.2Z"
        fill="#E6B24C"
      />
      <path d="M10.6 12.1c0 1 .7 1.7 1.6 1.9" stroke="#2B2B33" strokeWidth="1" strokeLinecap="round" fill="none" />
    </svg>
  );
}

const MARKS: Record<string, (props: MarkProps) => React.ReactElement> = {
  XAUUSD: GoldMark,
  BTCUSDT: BitcoinMark,
  ETHUSDT: EthereumMark,
  EURUSD: EuroMark,
  GBPUSD: PoundMark,
  NAS100: NasdaqMark,
  USO: CrudeMark,
};

export function SymbolLogo({ symbol, size = 24, className }: { symbol: string; size?: number; className?: string }) {
  const Mark = MARKS[symbol] ?? GoldMark;
  return <Mark size={size} className={className} />;
}
