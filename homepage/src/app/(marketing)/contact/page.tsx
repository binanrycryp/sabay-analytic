import type { Metadata } from "next";
import { ArrowUpRight, CreditCard, LifeBuoy, ShieldCheck, type LucideIcon } from "lucide-react";
import { PageHero, HeroFact } from "@/components/marketing/page-hero";
import { cn } from "@/lib/utils";

export const metadata: Metadata = {
  title: "Contact",
  description: "How to reach the desk about data, billing or a bug.",
};

const CHANNELS: {
  label: string;
  detail: string;
  note: string;
  icon: LucideIcon;
  tone: string;
  subject: string;
}[] = [
  {
    label: "Product and data questions",
    detail: "support@sabay-analytics.app",
    note: "Include the symbol, timeframe and the exact time you saw the problem. A screenshot of the status chip helps more than a paragraph.",
    icon: LifeBuoy,
    tone: "#38bdf8",
    subject: "Desk support",
  },
  {
    label: "Billing",
    detail: "billing@sabay-analytics.app",
    note: "Send the email address on the account. We do not ask for card numbers by email and never will.",
    icon: CreditCard,
    tone: "#f0b90b",
    subject: "Billing question",
  },
  {
    label: "Security",
    detail: "security@sabay-analytics.app",
    note: "If you think you found a vulnerability, report it here before disclosing it publicly.",
    icon: ShieldCheck,
    tone: "#2bbe93",
    subject: "Security report",
  },
];

const CHECKLIST = [
  "The instrument and timeframe you were looking at",
  "The time (with timezone) the problem appeared",
  "What you expected, and what the screen showed instead",
  "The status chip wording — live, delayed, stale, offline or unavailable",
];

export default function ContactPage() {
  return (
    <>
      <PageHero
        index="04"
        eyebrow="Contact"
        title={
          <>
            Talk to
            <br />
            <span className="text-gold-300">the desk.</span>
          </>
        }
        lead="There is no live-chat widget pretending to be a person. These are the three mailboxes that are actually read."
        foot={
          <>
            <HeroFact>Three real inboxes</HeroFact>
            <HeroFact>No chatbot relay</HeroFact>
            <HeroFact>No card details by email</HeroFact>
          </>
        }
      />

      <section className="mx-auto max-w-6xl px-5 pt-14 pb-16 sm:px-8 sm:pt-16 sm:pb-20">
        <div className="grid gap-5 lg:grid-cols-3">
          {CHANNELS.map((channel, index) => {
            const Icon = channel.icon;
            return (
              <article
                key={channel.detail}
                className="group relative flex flex-col overflow-hidden rounded-2xl border border-white/[0.09] bg-[linear-gradient(180deg,rgba(255,255,255,0.038),rgba(255,255,255,0.012))] p-6 transition-colors duration-300 hover:border-white/[0.16]"
                style={{ "--tone": channel.tone } as React.CSSProperties}
              >
                <span
                  aria-hidden
                  className="pointer-events-none absolute inset-x-6 top-0 h-px"
                  style={{
                    background:
                      "linear-gradient(90deg, transparent, color-mix(in srgb, var(--tone) 60%, transparent), transparent)",
                  }}
                />
                <span
                  aria-hidden
                  className="pointer-events-none absolute -top-16 -right-12 h-44 w-44 rounded-full opacity-60 blur-2xl transition-opacity duration-500 group-hover:opacity-100"
                  style={{
                    background:
                      "radial-gradient(circle, color-mix(in srgb, var(--tone) 18%, transparent), transparent 66%)",
                  }}
                />

                <div className="relative flex items-center justify-between">
                  <span
                    className="grid h-10 w-10 place-items-center rounded-xl border"
                    style={{
                      color: channel.tone,
                      borderColor: "color-mix(in srgb, var(--tone) 34%, transparent)",
                      background: "color-mix(in srgb, var(--tone) 12%, transparent)",
                    }}
                  >
                    <Icon size={18} aria-hidden />
                  </span>
                  <span className="font-mono text-[11px] tracking-[0.18em] text-ink-600 tabular-nums">
                    0{index + 1}
                  </span>
                </div>

                <p className="relative mt-5 font-mono text-[10.5px] tracking-[0.18em] text-ink-500 uppercase">
                  {channel.label}
                </p>
                <a
                  href={`mailto:${channel.detail}?subject=${encodeURIComponent(`${channel.subject} · SABAY Analytics`)}`}
                  className="relative mt-2 inline-flex items-center gap-1.5 text-[15.5px] font-medium text-ink-50 underline decoration-white/20 underline-offset-4 transition-colors hover:text-gold-300 hover:decoration-gold-300/60 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-gold-300"
                >
                  {channel.detail}
                  <ArrowUpRight size={14} aria-hidden className="shrink-0 opacity-70" />
                </a>
                <p className="relative mt-3 text-[14px] leading-[1.7] text-ink-400">{channel.note}</p>

                <a
                  href={`mailto:${channel.detail}?subject=${encodeURIComponent(`${channel.subject} · SABAY Analytics`)}`}
                  className="relative mt-6 inline-flex h-9 w-fit items-center gap-1.5 rounded-full border border-white/[0.12] bg-white/[0.035] px-4 text-[13px] font-medium text-ink-100 transition-colors hover:border-gold-300/45 hover:text-gold-300"
                >
                  Write to this inbox
                  <span aria-hidden>→</span>
                </a>
              </article>
            );
          })}
        </div>

        <div className="mt-10 grid gap-5 lg:grid-cols-[1.15fr_0.85fr]">
          <div className="rounded-2xl border border-white/[0.09] bg-white/[0.018] p-6 sm:p-7">
            <h2 className="font-display text-[18px] font-semibold tracking-[-0.015em] text-ink-50">
              A useful report has four things
            </h2>
            <ul className="mt-4 grid gap-2.5 sm:grid-cols-2">
              {CHECKLIST.map((item) => (
                <li key={item} className="flex gap-2.5 text-[14px] leading-[1.6] text-ink-300">
                  <span aria-hidden className="mt-[9px] h-1.5 w-1.5 shrink-0 rounded-full bg-gold-400" />
                  {item}
                </li>
              ))}
            </ul>
            <p className="mt-5 text-[13.5px] leading-relaxed text-ink-500">
              A screenshot of the status chip saves a round trip — it tells us which provider was
              answering, and whether the data was live, delayed or stale.
            </p>
          </div>

          <div
            className={cn(
              "relative overflow-hidden rounded-2xl border border-[#f0b90b]/25 bg-[#f0b90b]/[0.055] p-6 sm:p-7",
            )}
          >
            <span
              aria-hidden
              className="pointer-events-none absolute inset-x-6 top-0 h-px bg-[linear-gradient(90deg,transparent,rgba(240,185,11,0.55),transparent)]"
            />
            <p className="font-mono text-[10.5px] tracking-[0.18em] text-gold-300 uppercase">
              What we cannot do
            </p>
            <p className="mt-3 text-[15px] leading-[1.7] text-ink-200">
              We cannot tell you what to trade, and we will not comment on whether to hold a position.
              The desk shows evidence and a plan; the decision, and the risk that comes with it, stay
              yours.
            </p>
          </div>
        </div>
      </section>
    </>
  );
}
