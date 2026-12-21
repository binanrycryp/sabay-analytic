/**
 * Capability strip.
 *
 * Five facts across one hairline band, directly under the hero. Sits in the
 * rhythm a marketing page needs after a large headline — a short breath of
 * numbers before the first real section.
 *
 * Every figure here describes what the engine actually does. No user counts,
 * no follower numbers, no growth claims: those are the things a copywriter
 * invents and an auditor cannot check.
 */
const FACTS = [
  { value: "7", label: "Timeframes", note: "1m to 1d" },
  { value: "4", label: "Markets", note: "FX · BTC · gold · oil" },
  { value: "24/5", label: "FX coverage", note: "Session-aware clock" },
  { value: "Live", label: "Prices", note: "Licensed feed" },
  { value: "Risk-1st", label: "System", note: "Entry, stop, target" },
] as const;

export function CapabilityStrip() {
  return (
    <section
      aria-label="Platform at a glance"
      className="border-y border-white/5 bg-[var(--surface-navy-soft)]/50"
    >
      <div className="mx-auto max-w-7xl px-5 sm:px-8">
        <dl className="grid grid-cols-2 divide-white/[0.07] py-9 sm:grid-cols-5 sm:divide-x sm:py-12">
          {FACTS.map((f, index) => (
            <div
              key={f.label}
              data-slide="up"
              style={{ "--slide-i": index } as React.CSSProperties}
              className="px-1 py-3 sm:px-5"
            >
              <dd className="font-display text-[1.95rem] leading-none font-semibold tabular-nums text-ink-50">{f.value}</dd>
              <dt className="mt-2.5 font-mono text-[12px] tracking-[0.14em] text-gold-400/85 uppercase">{f.label}</dt>
              <p className="mt-1 text-[14px] text-ink-500">{f.note}</p>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}
