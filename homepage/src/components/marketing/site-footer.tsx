import Link from "next/link";
import { Logo } from "@/components/brand/logo";
import { FooterCta } from "@/components/marketing/footer-cta";
import { Holly } from "@/components/festive/holly";
import { PineHorizon } from "@/components/festive/pine-horizon";
import { WinterToggle } from "@/components/festive/winter-toggle";

const columns = [
  {
    title: "Product",
    links: [
      { label: "Features", href: "/features" },
      { label: "Pricing", href: "/pricing" },
      { label: "Terminal", href: "/dashboard/terminal" },
      { label: "Signals", href: "/dashboard/signals" },
    ],
  },
  {
    title: "Company",
    links: [
      { label: "About", href: "/about" },
      { label: "Contact", href: "/contact" },
    ],
  },
  {
    title: "Legal",
    links: [
      { label: "Terms", href: "/legal/terms" },
      { label: "Privacy", href: "/legal/privacy" },
      { label: "Risk disclosure", href: "/legal/risk" },
      { label: "Legal index", href: "/legal" },
    ],
  },
];

const COVERAGE = ["Forex", "Bitcoin", "Gold", "Energy", "Indices"];

export function SiteFooter() {
  return (
    <footer className="relative overflow-hidden border-t border-white/[0.07]">
      {/* soft ground bloom + paper grid, quiet behind the links */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            "radial-gradient(60% 70% at 12% 0%, rgba(240,185,11,0.08), transparent 62%), radial-gradient(50% 60% at 92% 8%, rgba(46,124,246,0.07), transparent 66%)",
        }}
      />
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 opacity-70"
        style={{
          backgroundImage:
            "linear-gradient(90deg, rgba(var(--overlay-rgb),0.04) 1px, transparent 1px)",
          backgroundSize: "25% 100%",
          maskImage: "linear-gradient(to bottom, #000, transparent 78%)",
          WebkitMaskImage: "linear-gradient(to bottom, #000, transparent 78%)",
        }}
      />
      <span
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-0 h-px bg-[linear-gradient(90deg,transparent,rgba(240,185,11,0.45),transparent)]"
      />

      {/* the wordmark as a watermark, cropped by the page edge */}
      <span
        aria-hidden
        className="pointer-events-none absolute right-[-1.5rem] bottom-16 hidden font-display text-[11rem] leading-none font-extrabold tracking-[-0.06em] text-white/[0.028] select-none lg:block"
      >
        SABAY
      </span>

      <PineHorizon className="pointer-events-none absolute inset-x-0 bottom-0 h-[112px] w-full sm:h-[168px]" />

      <div className="relative mx-auto max-w-6xl px-5 pt-14 pb-[124px] sm:px-8 sm:pt-18 sm:pb-[176px]">
        <div className="grid grid-cols-2 gap-x-5 gap-y-9 sm:grid-cols-2 sm:gap-12 lg:grid-cols-[1.35fr_repeat(3,0.75fr)] lg:gap-10">
          <div className="col-span-2 max-w-sm lg:col-span-1">
            <Logo withWordmark size={34} />
            <p className="mt-5 text-[14px] leading-relaxed text-ink-400">
              A structured market-analysis workspace for forex, bitcoin, gold and energy.
              Licensed data, fixed rules, no order execution.
            </p>

            <ul className="mt-5 flex flex-wrap gap-1.5" aria-label="Markets covered">
              {COVERAGE.map((market) => (
                <li
                  key={market}
                  className="rounded-full border border-white/[0.09] bg-white/[0.03] px-2.5 py-1 font-mono text-[10.5px] tracking-[0.1em] text-ink-400 uppercase"
                >
                  {market}
                </li>
              ))}
            </ul>

            <p className="mt-5 text-[13px] leading-relaxed text-ink-600">
              Market data by Twelve Data. Nothing on this site is investment advice.
            </p>
            <FooterCta />
          </div>

          {columns.map((col) => (
            <div key={col.title}>
              <p className="flex items-center gap-2 text-[11.5px] font-semibold tracking-[0.16em] text-ink-500 uppercase">
                <span aria-hidden className="h-1 w-1 rounded-full bg-gold-400/80" />
                {col.title}
              </p>
              <ul className="mt-3.5 space-y-1">
                {col.links.map((l) => (
                  <li key={l.href}>
                    <Link
                      href={l.href}
                      className="inline-flex min-h-6 items-center rounded-[4px] text-[14px] text-ink-300 transition-colors hover:text-gold-300 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-gold-300"
                    >
                      {l.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>

        <div className="mt-10 flex flex-col gap-3 border-t border-white/[0.07] pt-6 sm:mt-14 sm:flex-row sm:items-center sm:justify-between">
          <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] text-ink-600">
            <span>© {new Date().getFullYear()} SABAY Analytics. All rights reserved.</span>
            <span aria-hidden className="text-ink-600">
              ·
            </span>
            <span className="inline-flex items-center gap-1.5 text-ink-500">
              <Holly className="h-4 w-4" />
              Happy holidays from the desk
            </span>
          </p>
          <div className="flex flex-wrap items-center gap-3">
            <p className="text-[13px] text-ink-600">
              Analysis only. We do not execute orders or manage funds.
            </p>
            <WinterToggle className="text-ink-500" />
          </div>
        </div>
      </div>
    </footer>
  );
}
