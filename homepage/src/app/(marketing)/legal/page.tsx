import type { Metadata } from "next";
import Link from "next/link";
import { ArrowUpRight, FileText, ShieldCheck, TriangleAlert, type LucideIcon } from "lucide-react";
import { PageHero, HeroFact } from "@/components/marketing/page-hero";

export const metadata: Metadata = {
  title: "Legal",
  description: "Terms, privacy and the risk disclosure, in plain language.",
};

const DOCS: { href: string; title: string; body: string; icon: LucideIcon; tone: string }[] = [
  {
    href: "/legal/terms",
    title: "Terms of use",
    body: "What you may do with the platform, what a subscription covers, and why the analysis is not advice.",
    icon: FileText,
    tone: "#38bdf8",
  },
  {
    href: "/legal/privacy",
    title: "Privacy",
    body: "The four things stored about you, where they live, and how to have them deleted.",
    icon: ShieldCheck,
    tone: "#2bbe93",
  },
  {
    href: "/legal/risk",
    title: "Risk disclosure",
    body: "Leverage, delays in public data, and the fact that no confidence score is a probability of profit.",
    icon: TriangleAlert,
    tone: "#f0b90b",
  },
];

export default function LegalIndexPage() {
  return (
    <>
      <PageHero
        index="05"
        eyebrow="Legal"
        title={
          <>
            The boring pages,
            <br />
            <span className="text-gold-300">written to be read.</span>
          </>
        }
        lead="Terms, privacy and the risk disclosure in plain language. If any of it is unclear, ask before you pay."
        foot={
          <>
            <HeroFact>Plain language</HeroFact>
            <HeroFact>No tracking cookies</HeroFact>
            <HeroFact>Deletion within 30 days</HeroFact>
          </>
        }
      />

      <section className="mx-auto max-w-6xl px-5 py-14 sm:px-8 sm:py-18">
        <div className="grid gap-5 lg:grid-cols-3">
          {DOCS.map((doc) => {
            const Icon = doc.icon;
            return (
              <Link
                key={doc.href}
                href={doc.href}
                className="group relative flex flex-col overflow-hidden rounded-2xl border border-white/[0.09] bg-[linear-gradient(180deg,rgba(255,255,255,0.038),rgba(255,255,255,0.012))] p-6 transition-all duration-300 hover:-translate-y-0.5 hover:border-white/[0.17] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-gold-300"
                style={{ "--tone": doc.tone } as React.CSSProperties}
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
                      color: doc.tone,
                      borderColor: "color-mix(in srgb, var(--tone) 34%, transparent)",
                      background: "color-mix(in srgb, var(--tone) 12%, transparent)",
                    }}
                  >
                    <Icon size={18} aria-hidden />
                  </span>
                  <ArrowUpRight
                    size={17}
                    aria-hidden
                    className="text-ink-500 transition-all duration-300 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-gold-300"
                  />
                </div>

                <h2 className="relative mt-5 font-display text-[19px] font-semibold tracking-[-0.015em] text-ink-50">
                  {doc.title}
                </h2>
                <p className="relative mt-2 text-[14.5px] leading-[1.7] text-ink-400">{doc.body}</p>
                <span className="relative mt-6 inline-flex items-center gap-1.5 font-mono text-[10.5px] tracking-[0.14em] text-ink-500 uppercase transition-colors group-hover:text-gold-300">
                  Read the document
                  <span aria-hidden>→</span>
                </span>
              </Link>
            );
          })}
        </div>

        <p className="mt-9 max-w-3xl text-[14px] leading-relaxed text-ink-500">
          Nothing on SABAY Analytics is financial advice, and no output is a recommendation to buy or
          sell any instrument. Questions about any document go to{" "}
          <Link
            href="/contact"
            className="text-ink-200 underline decoration-white/25 underline-offset-4 transition-colors hover:text-gold-300"
          >
            the contact page
          </Link>
          .
        </p>
      </section>
    </>
  );
}
