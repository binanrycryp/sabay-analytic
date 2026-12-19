import type { Metadata } from "next";
import { Eye, FileSearch, Layers, ShieldOff, type LucideIcon } from "lucide-react";
import { PageHero, HeroFact } from "@/components/marketing/page-hero";
import { CtaBand } from "@/components/marketing/cta-band";
import { ScrollDepth } from "@/components/marketing/scroll-3d";
import { SectionHead } from "@/components/marketing/section-head";

export const metadata: Metadata = {
  title: "About",
  description: "A market-analysis desk built around checkable evidence, not promises.",
};

const PRINCIPLES: { title: string; body: string; icon: LucideIcon; tone: string }[] = [
  {
    title: "Say what is missing",
    body: "A provider that is delayed is labelled delayed. A feed that is not connected is labelled unavailable. An error is shown as an error, never replaced with a plausible number.",
    icon: FileSearch,
    tone: "#38bdf8",
  },
  {
    title: "Show the evidence",
    body: "Every level traces back to candles you can inspect, and every verdict carries the rule that fired — plus the reason it fired.",
    icon: Eye,
    tone: "#f0b90b",
  },
  {
    title: "Refuse a bad setup",
    body: "A setup without enough evidence is refused instead of being dressed up with a confidence number. Refusals stay on the record like any other call.",
    icon: ShieldOff,
    tone: "#f6465d",
  },
  {
    title: "Keep it inspectable",
    body: "One API process, one web process and one database. No queue broker, no container runtime — a desk you can run and read end to end.",
    icon: Layers,
    tone: "#a78bfa",
  },
];

const FACTS = [
  { k: "Markets", v: "FX · crypto · metals · indices · energy" },
  { k: "Timeframes", v: "1m to 1 month" },
  { k: "Execution", v: "None. Analysis only." },
  { k: "History", v: "Every read graded and kept" },
];

export default function AboutPage() {
  return (
    <>
      <ScrollDepth />
      <PageHero
        index="03"
        eyebrow="About"
        title={
          <>
            Analysis you
            <br />
            <span className="text-gold-300">can check.</span>
          </>
        }
        lead="SABAY Analytics is a market-analysis workspace for forex, crypto, metals, indices and energy. It reads public market data, runs deterministic engines over it, and shows the evidence behind every verdict."
        foot={
          <>
            <HeroFact>Built around evidence</HeroFact>
            <HeroFact>No broker connection</HeroFact>
            <HeroFact>Auditable history</HeroFact>
          </>
        }
      />

      {/* ── the story ──────────────────────────────────────────────── */}
      <section className="mx-auto max-w-6xl px-5 py-16 sm:px-8 sm:py-20">
        <div className="grid gap-10 lg:grid-cols-[1.05fr_0.95fr] lg:gap-16">
          <div>
            <p className="inline-flex items-center gap-2.5 font-mono text-[11.5px] tracking-[0.2em] text-ink-500 uppercase">
              <span className="text-gold-300">01</span>
              <span aria-hidden className="h-px w-6 bg-white/20" />
              Why it exists
            </p>
            <h2 className="mt-4 font-display text-[1.9rem] leading-[1.1] font-bold tracking-[-0.03em] text-balance text-white sm:text-[2.3rem]">
              The design rule is simple and uncomfortable: if the platform cannot verify something, it
              says so.
            </h2>
            <div className="mt-6 space-y-5 text-[16px] leading-[1.75] text-ink-300">
              <p>
                Plenty of tools will print a confident arrow over a missing feed. This one will not.
                A provider that is delayed is labelled delayed. A provider whose feed is not connected
                is labelled unavailable. A setup without enough evidence is refused instead of being
                dressed up with a confidence number.
              </p>
              <p>
                There is no broker connection and no order execution. The output is a plan you can
                accept, modify or ignore, and the history of what the desk said is kept so you can
                audit it later — including the calls that did not work.
              </p>
            </div>
          </div>

          <aside className="relative overflow-hidden rounded-2xl border border-white/[0.09] bg-[linear-gradient(180deg,rgba(255,255,255,0.04),rgba(255,255,255,0.012))] p-7 sm:p-8">
            <span
              aria-hidden
              className="pointer-events-none absolute inset-x-8 top-0 h-px bg-[linear-gradient(90deg,transparent,rgba(240,185,11,0.55),transparent)]"
            />
            <span
              aria-hidden
              className="pointer-events-none absolute -top-24 -right-16 h-64 w-64 rounded-full bg-[radial-gradient(circle,rgba(240,185,11,0.14),transparent_64%)]"
            />
            <p className="font-mono text-[11px] tracking-[0.2em] text-ink-500 uppercase">
              What the desk is
            </p>
            <p className="mt-4 font-display text-[1.55rem] leading-[1.22] font-semibold tracking-[-0.02em] text-ink-50">
              A desk you can run on a laptop is a desk you can inspect.
            </p>
            <p className="mt-4 text-[14.5px] leading-[1.7] text-ink-400">
              It runs as a small system: one API process, one web process and one database, with no
              queue broker and no container runtime. Every number on screen has a source, a timestamp
              and a reason it is there.
            </p>
            <div className="mt-7 grid grid-cols-2 gap-3">
              {FACTS.map((fact) => (
                <div
                  key={fact.k}
                  className="rounded-xl border border-white/[0.08] bg-white/[0.025] px-3.5 py-3"
                >
                  <p className="font-mono text-[10px] tracking-[0.16em] text-ink-500 uppercase">
                    {fact.k}
                  </p>
                  <p className="mt-1.5 text-[13.5px] leading-snug font-medium text-ink-100">{fact.v}</p>
                </div>
              ))}
            </div>
          </aside>
        </div>
      </section>

      {/* ── principles ─────────────────────────────────────────────── */}
      <section className="border-y border-white/[0.07] bg-white/[0.014]">
        <div className="mx-auto max-w-6xl px-5 py-16 sm:px-8 sm:py-20">
          <SectionHead
            index="02"
            eyebrow="Principles"
            title="Four habits "
            accent="behind every screen."
            sub="They are not slogans: each one removes a feature a competitor might ship, and that is the point."
          />
          <div className="mt-10 grid gap-5 sm:grid-cols-2">
            {PRINCIPLES.map((item) => {
              const Icon = item.icon;
              return (
                <article
                  key={item.title}
                  className="group relative overflow-hidden rounded-2xl border border-white/[0.09] p-6 transition-colors duration-300 hover:border-white/[0.16]"
                  style={{ "--tone": item.tone } as React.CSSProperties}
                >
                  <span
                    aria-hidden
                    className="pointer-events-none absolute -top-16 -right-12 h-44 w-44 rounded-full opacity-60 blur-2xl transition-opacity duration-500 group-hover:opacity-100"
                    style={{
                      background:
                        "radial-gradient(circle, color-mix(in srgb, var(--tone) 18%, transparent), transparent 66%)",
                    }}
                  />
                  <span
                    className="grid h-10 w-10 place-items-center rounded-xl border"
                    style={{
                      color: item.tone,
                      borderColor: "color-mix(in srgb, var(--tone) 34%, transparent)",
                      background: "color-mix(in srgb, var(--tone) 12%, transparent)",
                    }}
                  >
                    <Icon size={18} aria-hidden />
                  </span>
                  <h3 className="mt-4 font-display text-[18px] font-semibold tracking-[-0.015em] text-ink-50">
                    {item.title}
                  </h3>
                  <p className="mt-2 max-w-[46ch] text-[15px] leading-[1.7] text-ink-400">{item.body}</p>
                </article>
              );
            })}
          </div>
        </div>
      </section>

      <CtaBand />
    </>
  );
}
