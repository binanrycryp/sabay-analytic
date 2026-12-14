import { ArrowUpRight, Check, Minus, ShieldCheck } from "lucide-react";

/**
 * Scroll showcase — three product panels that slide out of depth.
 *
 * The choreography is CSS, not JavaScript. `ScrollDepth` already writes `--p`
 * (how far the section has crossed the viewport) onto every `[data-d3]` node
 * once per frame; custom properties inherit, so each panel derives its own
 * progress from that single number and the browser interpolates the rest on the
 * compositor. One property write per frame, no layout, no library.
 *
 * The section is tall and its inner block is sticky, which is what produces the
 * "held while the panels arrive" feeling. Under reduced motion or on a phone the
 * section collapses to a normal block and the panels simply sit in a stack.
 *
 * The panels are illustrative UI, and they say so: they are drawn from the same
 * tokens as the real desk but they do not display a live quote, a real signal or
 * a real reading.
 */

const WATCH = [
  { symbol: "XAUUSD", label: "Gold", tone: "var(--accent)", change: "−2.38%" },
  { symbol: "BTCUSDT", label: "Bitcoin", tone: "var(--bull)", change: "+1.09%" },
  { symbol: "EURUSD", label: "Euro", tone: "var(--info)", change: "+0.20%" },
  { symbol: "USO", label: "Crude", tone: "var(--bear)", change: "−0.75%" },
];

const LEVELS = [
  { label: "Entry", value: "3,731.90", tone: "var(--accent)" },
  { label: "Stop", value: "3,722.40", tone: "var(--bear)" },
  { label: "Target", value: "3,751.60", tone: "var(--bull)" },
];

const REASONING = [
  { text: "Structure agrees with the 4h bias", ok: true },
  { text: "Volatility inside the ATR budget", ok: true },
  { text: "No release inside the window", ok: true },
  { text: "Sentiment reads crowded", ok: false },
];

function Panel({
  side,
  label,
  children,
}: {
  side: "left" | "center" | "right";
  label: string;
  children: React.ReactNode;
}) {
  return (
    <article className="showcase-panel" data-side={side} aria-hidden>
      <div className="showcase-panel-inner">
        <header className="showcase-panel-head">
          <span className="showcase-panel-title">{label}</span>
          <span className="showcase-panel-chip">Illustrative</span>
        </header>
        {children}
      </div>
    </article>
  );
}

export function ScrollShowcase() {
  return (
    <section id="showcase" data-d3="stage" className="showcase scroll-mt-24">
      <div className="showcase-sticky">
        <div className="showcase-grid">
          <div className="showcase-copy">
            <p className="lp-eyebrow" data-slide="up">
              <span className="relative flex h-2 w-2" aria-hidden>
                <span className="relative inline-flex h-2 w-2 rounded-full bg-jade-400" />
              </span>
              The workspace
            </p>
            <h2 data-slide="up" className="showcase-h2">
              Three surfaces,{" "}
              <span className="hero-sheen">one decision.</span>
            </h2>
            <p data-slide="up" className="showcase-sub">
              The watchlist, the card and the reasoning behind it live on one screen.
              Scroll and they settle into place the way they do when you open the desk.
            </p>
            <ul data-slide="up" className="showcase-list">
              <li>
                <ShieldCheck size={13} aria-hidden /> No order execution
              </li>
              <li>
                <ShieldCheck size={13} aria-hidden /> Every level traced to a candle
              </li>
              <li>
                <ShieldCheck size={13} aria-hidden /> Same rules on all four markets
              </li>
            </ul>
            <a href="/login" className="showcase-cta" data-slide="up">
              Open the desk <ArrowUpRight size={14} aria-hidden />
            </a>
          </div>

          <div className="showcase-stage d3-stage">
            <Panel side="left" label="Watchlist">
              <ul className="showcase-watch">
                {WATCH.map((row) => (
                  <li key={row.symbol}>
                    <span className="showcase-dot" style={{ background: row.tone }} aria-hidden />
                    <span className="showcase-sym">{row.symbol}</span>
                    <span className="showcase-name">{row.label}</span>
                    <span
                      className="showcase-delta"
                      style={{ color: row.change.startsWith("−") ? "var(--bear)" : "var(--bull)" }}
                    >
                      {row.change}
                    </span>
                    <svg viewBox="0 0 52 16" className="showcase-spark" aria-hidden>
                      <path
                        d="M1 12 L8 9 L15 11 L22 6 L29 8 L36 4 L43 6 L51 3"
                        fill="none"
                        stroke={row.tone}
                        strokeWidth="1.4"
                        strokeLinecap="round"
                      />
                    </svg>
                  </li>
                ))}
              </ul>
              <p className="showcase-foot">6 instruments · 6 timeframes</p>
            </Panel>

            <Panel side="center" label="Signal card">
              <div className="showcase-card-top">
                <span className="showcase-buy">BUY</span>
                <span className="showcase-tf">15m · XAUUSD</span>
              </div>
              <dl className="showcase-levels">
                {LEVELS.map((level) => (
                  <div key={level.label}>
                    <dt>{level.label}</dt>
                    <dd style={{ color: level.tone }}>{level.value}</dd>
                  </div>
                ))}
              </dl>
              <div className="showcase-rr">
                <span>Risk / reward</span>
                <strong>1 : 2.1</strong>
              </div>
              <div className="showcase-bar" aria-hidden>
                <span style={{ width: "34%", background: "var(--bear)" }} />
                <span style={{ width: "66%", background: "var(--bull)" }} />
              </div>
            </Panel>

            <Panel side="right" label="Reasoning">
              <ul className="showcase-reasons">
                {REASONING.map((row) => (
                  <li key={row.text} data-ok={row.ok || undefined}>
                    <span className="showcase-mark" aria-hidden>
                      {row.ok ? <Check size={11} strokeWidth={3} /> : <Minus size={11} strokeWidth={3} />}
                    </span>
                    {row.text}
                  </li>
                ))}
              </ul>
              <div className="showcase-verdict">
                <span>Verdict</span>
                <strong>Take it, 0.5R</strong>
              </div>
              <p className="showcase-foot">4 of 8 checks · one veto stops it</p>
            </Panel>
          </div>
        </div>

        {/* The sticky block is a full viewport tall, so its lower third was
            empty. This rail earns it: the three panels are named in the order
            they arrive, which also tells the reader what they are looking at. */}
        <div className="showcase-rail">
          <span data-step="1">
            <b>01</b> Watchlist
          </span>
          <span data-step="2">
            <b>02</b> Signal card
          </span>
          <span data-step="3">
            <b>03</b> Reasoning
          </span>
          <span className="showcase-rail-note">One decision, three surfaces</span>
        </div>
      </div>
    </section>
  );
}
