import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "About",
  description: "A market-analysis desk built around checkable evidence, not promises.",
};

export default function AboutPage() {
  return (
    <div className="mx-auto max-w-3xl px-5 py-16 sm:px-8">
      <p className="font-mono text-[12px] tracking-[0.2em] text-white/45 uppercase">About</p>
      <h1 className="mt-3 font-display text-3xl font-bold text-white sm:text-4xl">
        Analysis you can check.
      </h1>
      <div className="mt-8 space-y-5 text-[16px] leading-relaxed text-white/70">
        <p>
          SABAY Analytics is a market-analysis workspace for forex, crypto, metals, indices and
          energy. It reads public market data, runs deterministic engines over it, and shows the
          evidence: the bar, the level, the rule that fired, the reason a setup was refused.
        </p>
        <p>
          The design rule is simple and uncomfortable: if the platform cannot verify something, it
          says so. A provider that is delayed is labelled delayed. A provider whose feed is not
          connected is labelled unavailable. A setup without enough evidence is refused instead of
          being dressed up with a confidence number.
        </p>
        <p>
          There is no broker connection and no order execution. The output is a plan you can accept,
          modify or ignore, and the history of what the desk said is kept so you can audit it later.
        </p>
        <p>
          It runs as a small, local-first system: one API process and one web process, a SQLite
          database by default, no queue broker and no container runtime. That is deliberate — a desk
          you can run on a laptop is a desk you can inspect.
        </p>
      </div>

      <dl className="mt-12 grid gap-6 border-t border-white/10 pt-8 sm:grid-cols-3">
        <div>
          <dt className="font-mono text-[12px] tracking-[0.18em] text-white/40 uppercase">Markets</dt>
          <dd className="mt-1 text-[15px] text-white/80">FX · crypto · metals · indices · energy</dd>
        </div>
        <div>
          <dt className="font-mono text-[12px] tracking-[0.18em] text-white/40 uppercase">Timeframes</dt>
          <dd className="mt-1 text-[15px] text-white/80">1m to 1 month</dd>
        </div>
        <div>
          <dt className="font-mono text-[12px] tracking-[0.18em] text-white/40 uppercase">Execution</dt>
          <dd className="mt-1 text-[15px] text-white/80">None. Analysis only.</dd>
        </div>
      </dl>
    </div>
  );
}
