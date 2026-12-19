import type { Metadata } from "next";
import Link from "next/link";
import { Database, Radar, ShieldAlert, ShieldCheck, type LucideIcon } from "lucide-react";
import { PageHero, HeroFact } from "@/components/marketing/page-hero";
import { CtaBand } from "@/components/marketing/cta-band";
import { ScrollDepth } from "@/components/marketing/scroll-3d";
import { SectionHead } from "@/components/marketing/section-head";
import { cn } from "@/lib/utils";

export const metadata: Metadata = {
  title: "Features",
  description:
    "What the platform computes, what it refuses to do, and which data source each claim rests on.",
};

type Group = {
  title: string;
  kicker: string;
  stat: string;
  tone: string;
  icon: LucideIcon;
  items: string[];
};

const GROUPS: Group[] = [
  {
    title: "Market data",
    kicker: "One contract per bar — source, timestamp and quality on every read.",
    stat: "5 providers",
    tone: "#38bdf8",
    icon: Database,
    items: [
      "One canonical contract for every instrument, with provider, timestamp and quality on every bar.",
      "Status is explicit: live, delayed, stale, offline, unavailable, partial. A delayed feed never shows as live.",
      "Binance spot for crypto, Yahoo for FX/metals/indices, Alpaca (IEX) and Twelve Data when you connect them.",
      "Health per provider, so a missing key is visible instead of silently replaced by another venue.",
    ],
  },
  {
    title: "Analysis engines",
    kicker: "Twenty-two deterministic engines, each published with its parameters and evidence.",
    stat: "22 engines",
    tone: "#a78bfa",
    icon: Radar,
    items: [
      "Indicators: EMA/SMA/WMA, RSI, MACD, ATR, Bollinger, Stochastic, ADX, CCI, ROC, volume and volatility.",
      "Structure and levels: swing points, BOS, CHoCH, clustered S/R, pivot and Fibonacci levels, level confluence.",
      "ICT/SMC: fair value gaps, order blocks, liquidity sweeps, dealing range, premium/discount, kill zones.",
      "Strategies: BBMA (extreme, re-entry, CSA, MSB), Wyckoff range events, harmonic ratio patterns, Ichimoku TK/Kumo.",
      "Volume at price: POC, 70% value area, HVN/LVN and naked POC. Order-flow pressure is a labelled OHLCV proxy.",
      "Multi-timeframe context: conflicts are reported rather than averaged away.",
    ],
  },
  {
    title: "Signals and risk",
    kicker: "A plan has to pass the gate before it earns a place on the record.",
    stat: "Fixed risk gate",
    tone: "#2bbe93",
    icon: ShieldCheck,
    items: [
      "Exactly two targets. TP1 must pay at least the risk; TP2 must be beyond TP1.",
      "A plan that fails the risk gate is refused, with the reason kept on the record.",
      "Lifecycle states are tracked, and the history is immutable.",
      "Confidence is rule agreement, not a win probability.",
    ],
  },
  {
    title: "What it does not do",
    kicker: "The refusals are part of the product, not an omission from it.",
    stat: "Explicit limits",
    tone: "#f6465d",
    icon: ShieldAlert,
    items: [
      "No order execution, no broker link, no managed accounts.",
      "No invented prices when a provider fails — the cell says so instead.",
      "No claims that a news event caused a move without evidence.",
      "No promise of profit, and no fixed latency promise for feeds that do not guarantee one.",
    ],
  },
];

const ASSEMBLY = [
  {
    n: "01",
    title: "Read the bars",
    body: "Fetch the closed candles for your symbol and timeframe, and stamp the provider and quality on every bar.",
  },
  {
    n: "02",
    title: "Run the engines",
    body: "Indicators, structure, ICT and the strategy families run over the same candles, in parallel.",
  },
  {
    n: "03",
    title: "Ask the desks",
    body: "Technical, fundamental, sentiment and news analysts answer, then risk validates the plan.",
  },
  {
    n: "04",
    title: "Gate the verdict",
    body: "A deterministic gate checks direction, entry, stop, targets, R:R and staleness before anything ships.",
  },
  {
    n: "05",
    title: "Keep the record",
    body: "Every read — including refusals — is stored with its evidence so it can be graded and audited later.",
  },
];

/** Split a "Label: rest" item so the label can carry weight. */
function splitLead(item: string): { lead?: string; rest: string } {
  const at = item.indexOf(": ");
  if (at > 0 && at <= 32) return { lead: item.slice(0, at), rest: item.slice(at + 2) };
  return { rest: item };
}

function GroupCard({ group, className }: { group: Group; className?: string }) {
  const Icon = group.icon;
  return (
    <section
      className={cn(
        "group relative overflow-hidden rounded-2xl border border-white/[0.09] bg-[linear-gradient(180deg,rgba(255,255,255,0.038),rgba(255,255,255,0.012))] p-6 transition-colors duration-300 hover:border-white/[0.16] sm:p-7",
        className,
      )}
      style={{ "--tone": group.tone } as React.CSSProperties}
    >
      <span
        aria-hidden
        className="pointer-events-none absolute inset-x-7 top-0 h-px"
        style={{
          background: "linear-gradient(90deg, transparent, color-mix(in srgb, var(--tone) 65%, transparent), transparent)",
        }}
      />
      <span
        aria-hidden
        className="pointer-events-none absolute -top-20 -right-16 h-52 w-52 rounded-full opacity-70 blur-2xl transition-opacity duration-500 group-hover:opacity-100"
        style={{
          background: "radial-gradient(circle, color-mix(in srgb, var(--tone) 20%, transparent), transparent 66%)",
        }}
      />

      <div className="relative flex items-start justify-between gap-4">
        <div className="flex items-center gap-3">
          <span
            className="grid h-10 w-10 shrink-0 place-items-center rounded-xl border text-[15px]"
            style={{
              color: group.tone,
              borderColor: "color-mix(in srgb, var(--tone) 34%, transparent)",
              background: "color-mix(in srgb, var(--tone) 12%, transparent)",
            }}
          >
            <Icon size={18} aria-hidden />
          </span>
          <div>
            <h2 className="font-display text-[19px] leading-tight font-bold tracking-[-0.015em] text-ink-50">
              {group.title}
            </h2>
            <p className="mt-1 max-w-[42ch] text-[13.5px] leading-snug text-ink-400">{group.kicker}</p>
          </div>
        </div>
        <span
          className="hidden shrink-0 rounded-full border px-2.5 py-1 font-mono text-[10px] tracking-[0.08em] whitespace-nowrap uppercase sm:inline-block"
          style={{
            color: group.tone,
            borderColor: "color-mix(in srgb, var(--tone) 30%, transparent)",
            background: "color-mix(in srgb, var(--tone) 9%, transparent)",
          }}
        >
          {group.stat}
        </span>
      </div>

      <ul className="relative mt-5 space-y-3">
        {group.items.map((item) => {
          const { lead, rest } = splitLead(item);
          return (
            <li key={item} className="flex gap-3 text-[14.5px] leading-[1.65] text-ink-300">
              <span
                aria-hidden
                className="mt-[9px] h-1.5 w-1.5 shrink-0 rounded-full"
                style={{ background: group.tone, boxShadow: "0 0 8px color-mix(in srgb, var(--tone) 55%, transparent)" }}
              />
              <span>
                {lead ? (
                  <strong className="font-semibold text-ink-100">{lead}: </strong>
                ) : null}
                {rest}
              </span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

export default function FeaturesPage() {
  return (
    <>
      <ScrollDepth />
      <PageHero
        index="01"
        eyebrow="Features"
        title={
          <>
            What the desk computes,
            <br />
            <span className="text-gold-300">and what it refuses to fake.</span>
          </>
        }
        lead="Every item below is implemented in the engine that runs when you press Analyze. Where a provider is delayed or missing, the interface says so instead of hiding it."
        foot={
          <>
            <HeroFact>22 engines per read</HeroFact>
            <HeroFact>Six analyst desks</HeroFact>
            <HeroFact>Zero orders executed</HeroFact>
          </>
        }
      />

      <section className="mx-auto max-w-6xl px-5 pt-14 pb-4 sm:px-8 sm:pt-16">
        <div className="grid gap-5 lg:grid-cols-12">
          <GroupCard group={GROUPS[0]} className="lg:col-span-5" />
          <GroupCard group={GROUPS[1]} className="lg:col-span-7" />
          <GroupCard group={GROUPS[2]} className="lg:col-span-4" />
          <GroupCard group={GROUPS[3]} className="lg:col-span-8" />
        </div>

        <p className="mt-7 text-[14px] text-ink-500">
          Data sources and their limits are documented in the{" "}
          <Link
            href="/legal/risk"
            className="text-ink-200 underline decoration-white/25 underline-offset-4 transition-colors hover:text-gold-300"
          >
            risk disclosure
          </Link>
          .
        </p>
      </section>

      <section className="mx-auto max-w-6xl px-5 py-16 sm:px-8 sm:py-20">
        <SectionHead
          index="02"
          eyebrow="How a read is assembled"
          title="Five steps, one "
          accent="auditable verdict."
          sub="Nothing is averaged into a black box. Each step leaves evidence behind, and the last step keeps the whole record so the call can be graded afterwards."
        />

        <ol className="mt-10 grid gap-px overflow-hidden rounded-2xl border border-white/[0.09] bg-white/[0.08] sm:grid-cols-2 lg:grid-cols-5">
          {ASSEMBLY.map((step) => (
            <li
              key={step.n}
              className="group relative bg-[color-mix(in_srgb,var(--surface-1)_88%,transparent)] p-5 transition-colors duration-300 hover:bg-[color-mix(in_srgb,var(--surface-2)_90%,transparent)]"
            >
              <span className="font-mono text-[11px] tracking-[0.18em] text-gold-300 tabular-nums">
                {step.n}
              </span>
              <span
                aria-hidden
                className="mt-3 block h-px w-7 bg-gradient-to-r from-gold-400/70 to-transparent transition-all duration-300 group-hover:w-12"
              />
              <h3 className="mt-3 font-display text-[16px] leading-snug font-semibold tracking-[-0.01em] text-ink-50">
                {step.title}
              </h3>
              <p className="mt-2 text-[13.5px] leading-[1.6] text-ink-400">{step.body}</p>
            </li>
          ))}
        </ol>
      </section>

      <CtaBand />
    </>
  );
}
