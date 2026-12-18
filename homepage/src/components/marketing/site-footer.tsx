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
      { label: "Terminal", href: "/terminal" },
      { label: "Signals", href: "/signals" },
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

export function SiteFooter() {
  return (
    <footer className="relative overflow-hidden border-t border-white/[0.07]">
      <PineHorizon className="absolute inset-x-0 bottom-0 h-[64px] w-full sm:h-[96px]" />
      <div className="relative mx-auto max-w-6xl px-5 pt-14 pb-24 sm:px-8 sm:pt-16 sm:pb-32">
        <div className="grid gap-12 sm:grid-cols-2 lg:grid-cols-[1.4fr_repeat(3,0.8fr)]">
          <div className="max-w-xs">
            <Logo withWordmark size={28} />
            <p className="mt-5 text-[14px] leading-relaxed text-ink-400">
              A structured market-analysis workspace for forex, bitcoin, gold and energy.
              Licensed data, fixed rules, no order execution.
            </p>
            <p className="mt-4 text-[13px] leading-relaxed text-ink-600">
              Market data by Twelve Data. Nothing on this site is investment advice.
            </p>
            <FooterCta />
          </div>

          {columns.map((col) => (
            <div key={col.title}>
              <p className="text-[12px] font-semibold tracking-[0.1em] text-ink-500 uppercase">
                {col.title}
              </p>
              <ul className="mt-4 space-y-2.5">
                {col.links.map((l) => (
                  <li key={l.href}>
                    <Link
                      href={l.href}
                      className="text-[14px] text-ink-300 transition-colors hover:text-ink-50"
                    >
                      {l.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>

        <div className="mt-14 flex flex-col gap-3 border-t border-white/[0.07] pt-6 sm:flex-row sm:items-center sm:justify-between">
          <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] text-ink-600">
            <span>© {new Date().getFullYear()} SABAY Analytics. All rights reserved.</span>
            <span aria-hidden className="text-ink-600">·</span>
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
