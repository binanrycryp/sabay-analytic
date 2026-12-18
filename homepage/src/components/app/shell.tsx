"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Activity,
  BellRing,
  CandlestickChart,
  ChevronRight,
  CreditCard,
  Crosshair,
  FlaskConical,
  Gift,
  LayoutDashboard,
  MessageSquare,
  Newspaper,
  Radio,
  ScanLine,
  Send,
  Settings,
  ShieldCheck,
  ShieldAlert,
  Trophy,
  Zap,
} from "lucide-react";
import { cn, formatPrice } from "@/lib/utils";
import { Logo } from "@/components/brand/logo";
import { ThemeToggle } from "@/components/theme/theme-toggle";
import { AccountMenu } from "@/components/app/account-menu";
import { Holly } from "@/components/festive/holly";
import { WinterToggle } from "@/components/festive/winter-toggle";
import { signOut } from "@/lib/sign-out";
import { SYMBOLS } from "@/lib/desk-constants";
import { deskApi, type Me } from "@/lib/desk-api";
import { fmtChange, fmtPrice, useLiveMarket } from "@/lib/market";
import { LiveDot, TickerTape } from "@/components/app/deck";

const GROUPS = [
  {
    label: "Trade",
    items: [
      { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
      { href: "/terminal", label: "Terminal", icon: Crosshair },
      { href: "/chart", label: "Chart", icon: CandlestickChart },
      { href: "/signals", label: "Signals", icon: Radio },
    ],
  },
  {
    label: "Read the market",
    items: [
      { href: "/chart-analyzer", label: "Chart Analyzer", icon: ScanLine },
      { href: "/news-signals", label: "News Signals", icon: ShieldAlert },
      { href: "/news", label: "News", icon: Newspaper },
    ],
  },
  {
    label: "Account",
    items: [
      { href: "/alerts", label: "Alerts", icon: BellRing },
      { href: "/backtest", label: "Backtest", icon: FlaskConical },
      { href: "/subscription", label: "Subscription", icon: CreditCard },
      { href: "/settings", label: "Settings", icon: Settings },
    ],
  },
] as const;

const SECTION_LABELS: Record<string, string> = {
  "/dashboard": "Overview",
  "/terminal": "Terminal",
  "/chart": "Chart",
  "/signals": "Desk feed",
  "/chart-analyzer": "Chart analyzer",
  "/news-signals": "News signals",
  "/news": "News",
  "/alerts": "Alerts",
  "/backtest": "Backtest",
  "/subscription": "Subscription",
  "/settings": "Settings",
  "/admin": "Staff console",
};

function sectionLabel(pathname: string): string {
  const key = Object.keys(SECTION_LABELS).find((href) => pathname === href || pathname.startsWith(`${href}/`));
  return key ? SECTION_LABELS[key] : "Desk";
}

const ADMIN_GROUP = {
  label: "Staff",
  items: [{ href: "/admin", label: "Admin console", icon: ShieldCheck }],
} as const;

export function DeskShell({
  children,
  signalsLeft = 0,
  credits = 0,
  plan = "—",
}: {
  children: React.ReactNode;
  signalsLeft?: number;
  credits?: number;
  plan?: string;
}) {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [me, setMe] = useState<Me | null>(null);
  const [apiUp, setApiUp] = useState<boolean | null>(null);

  useEffect(() => {
    let alive = true;
    deskApi
      .me()
      .then((data) => {
        if (!alive) return;
        setMe(data);
        setApiUp(true);
      })
      .catch(() => {
        if (alive) setApiUp(false);
      });
    return () => {
      alive = false;
    };
  }, []);

  const market = useLiveMarket();
  const livePlan = me?.user.plan ?? plan;
  const signalsMax = me?.usage.signals.limit ?? 3;
  const initials = (me?.user.name ?? "RT").slice(0, 2).toUpperCase();
  // Staff see the console in their own group; everyone else never learns it exists.
  type NavGroup = { label: string; items: ReadonlyArray<{ href: string; label: string; icon: typeof Settings }> };
  const groups: ReadonlyArray<NavGroup> = me?.plan?.is_admin ? [...GROUPS, ADMIN_GROUP] : GROUPS;

  // Real prices when the feed answers, desk-tape values otherwise — the badge
  // in the top bar says which one you are looking at.
  const tape = SYMBOLS.map((s, i) => {
    const quote = market.quotes[s.id];
    return {
      id: s.id,
      price: quote ? fmtPrice(quote.price, s.digits) : "—",
      change: quote ? quote.change_pct : null,
      tone: s.id.endsWith("USDT") ? ("crypto" as const) : s.id === "XAUUSD" ? ("metal" as const) : ("fx" as const),
    };
  });

  return (
    <div className="deck-ground min-h-dvh text-[#f2f5f9]">
      <div className="relative z-10 flex min-h-dvh md:h-dvh">
        {/* ── rail ─────────────────────────────────────────────── */}
        <aside
          className={cn(
            "deck-rail fixed inset-y-0 left-0 z-40 flex w-[254px] shrink-0 flex-col px-3.5 py-5",
            "transition-transform duration-300 lg:sticky lg:top-0 lg:h-dvh lg:translate-x-0",
            open ? "translate-x-0" : "-translate-x-full",
          )}
        >
          <div className="flex items-center justify-between px-1.5">
            <Link href="/" className="group flex items-center gap-2.5">
              <Logo className="h-6 w-auto transition-transform group-hover:scale-[1.04]" />
              <span className="flex flex-col leading-none">
                <span className="font-display text-[14px] font-bold tracking-[-0.01em] text-[#f2f5f9]">
                  SABAY
                </span>
                <span className="mt-1 font-mono text-[11px] tracking-[0.22em] text-[#7c8794] uppercase">
                  Analytics
                </span>
              </span>
            </Link>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="text-[#8d99a6] hover:text-[#d5dbd1] lg:hidden"
              aria-label="Close navigation"
            >
              <ChevronRight className="h-4 w-4 rotate-180" />
            </button>
          </div>

          <nav className="deck-scroll mt-5 flex-1 space-y-4 overflow-y-auto pr-0.5">
            {groups.map((group, gi) => (
              <div key={group.label}>
                {gi > 0 ? <div className="deck-rule mb-3" aria-hidden /> : null}
                <p className="deck-label mb-1.5 px-1.5 text-[12px] tracking-[0.2em]">{group.label}</p>
                <ul className="space-y-[1px]">
                  {group.items.map((item) => {
                    const active = pathname === item.href;
                    const Icon = item.icon;
                    return (
                      <li key={item.href}>
                        <Link
                          href={item.href}
                          onClick={() => setOpen(false)}
                          className={cn("deck-nav-item", active && "is-on")}
                          aria-current={active ? "page" : undefined}
                        >
                          <span className="deck-nav-icon">
                            <Icon
                              strokeWidth={1.75}
                              className={cn(
                                "h-[14px] w-[14px] shrink-0 transition-colors",
                                active ? "text-[#f5c542]" : "text-[#7c8794]",
                              )}
                            />
                          </span>
                          <span className="truncate">{item.label}</span>
                        </Link>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))}
          </nav>

          {/* plan + quota */}
          <div className="mt-4 rounded-xl border border-[#f2f5f9]/[0.09] bg-[#f2f5f9]/[0.02] p-3">
            <div className="flex items-center justify-between">
              <span className="deck-label text-[12px]">Plan</span>
              <span className="rounded-full border border-[#f0b90b]/30 bg-[#f0b90b]/10 px-2 py-[2px] font-mono text-[12px] tracking-[0.12em] text-[#f5c542] uppercase">
                {livePlan}
              </span>
            </div>

            <div className="mt-3 flex items-center gap-1.5 border-t border-[#f2f5f9]/[0.08] pt-2.5">
              <LiveDot tone={apiUp === false ? "amber" : "jade"} />
              <span className="font-mono text-[12px] tracking-[0.12em] text-[#8d99a6] uppercase">
                {apiUp === false ? "local data" : apiUp ? "engine live" : "linking"}
              </span>
              <span className="ml-auto text-[12px] text-[#7c8794]">GMT+7</span>
            </div>

            {/* The drawer is the only navigation a phone gets, so signing out has
                to be reachable here as well as from the account menu. */}
            {me ? (
              <button
                type="button"
                onClick={() => void signOut()}
                className="mt-2.5 flex w-full items-center gap-2 border-t border-[#f2f5f9]/[0.08] pt-2.5 font-mono text-[12px] tracking-[0.06em] text-[#8d99a6] transition-colors hover:text-[#f6465d]"
              >
                <span aria-hidden className="grid h-[14px] w-[14px] place-items-center">⏻</span>
                Sign out
              </button>
            ) : null}
          </div>
        </aside>

        {open ? (
          <button
            type="button"
            aria-label="Close navigation overlay"
            onClick={() => setOpen(false)}
            className="fixed inset-0 z-30 bg-[#f2f5f9]/25 backdrop-blur-sm lg:hidden"
          />
        ) : null}

        {/* ── main ─────────────────────────────────────────────── */}
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="deck-topbar sticky top-0 z-20">
            <div className="flex items-center gap-3 px-4 py-2.5 sm:px-6">
              <button
                type="button"
                onClick={() => setOpen(true)}
                className="grid h-9 w-9 place-items-center rounded-[10px] border border-[#f2f5f9]/[0.12] text-[#aab3a7] lg:hidden"
                aria-label="Open navigation"
              >
                ☰
              </button>

              {/* The header used to repeat four live quotes on every page. Each
                  page already shows its own prices (the workspace cards, the
                  watchlist on the terminal), so the strip was noise: a section
                  label takes its place and leaves the numbers where they belong. */}
              {/* The plan name used to sit here as well as in the rail card and
                  on the plan stat, so "VIP" appeared three times before the
                  reader reached a price. The bar keeps the section only. */}
              <div className="min-w-0 flex-1">
                <span className="flex items-center gap-2 truncate">
                  <span aria-hidden className="h-[3px] w-3.5 shrink-0 rounded-full bg-gradient-to-r from-[#f0b90b] to-[#f0b90b]/30" />
                  <span className="font-mono text-[12px] font-semibold tracking-[0.16em] text-[#f0b90b] uppercase">
                    {sectionLabel(pathname)}
                  </span>
                </span>
              </div>

              <div className="ml-auto flex items-center gap-2 sm:gap-3">
                <ThemeToggle className="h-8 w-8" />

                {pathname === "/terminal" ? null : (
                  <Link href="/terminal" className="deck-cta">
                    <Crosshair className="h-3.5 w-3.5" />
                    Analyze
                  </Link>
                )}

                <AccountMenu
                  email={me?.user.email ?? null}
                  plan={livePlan}
                  initials={initials}
                  admin={Boolean(me?.plan?.is_admin)}
                />
              </div>
            </div>

            {/* The overview already carries a Market panel with the same six
                quotes, so the global tape repeats every value twice on the one
                screen that has to stay quiet. It stays on the other pages. */}
            {pathname === "/terminal" || pathname === "/dashboard" ? null : <TickerTape items={tape} />}
          </header>

          {pathname === "/terminal" ? (
            // The terminal is a workstation, not a document: it owns the whole
            // viewport. A max-width and page padding here is what made the chart
            // a small square in the middle of the screen.
            <main className="flex min-h-0 w-full flex-1 flex-col overflow-hidden">{children}</main>
          ) : (
            <main className="deck-scroll mx-auto flex min-h-0 w-full max-w-[1440px] flex-1 flex-col overflow-y-auto px-4 py-6 sm:px-6 sm:py-7">
              {children}
            </main>
          )}

          {/* the terminal owns the full viewport: a page footer here would be clipped mid-line */}
          <footer
            className={cn(
              "mt-2 border-t border-[#f2f5f9]/[0.07] px-4 py-4 text-[13px] text-[#7c8794] sm:px-6",
              pathname === "/terminal" && "hidden",
            )}
          >
            <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-2">
              <span>Illustrative desk — analysis, not financial advice.</span>
              <span className="inline-flex items-center gap-1.5 text-[12px] tracking-[0.12em] uppercase">
                <Holly className="h-4 w-4" />
                Happy holidays
                <span aria-hidden>·</span>
                Desk v2 · {livePlan}
                <WinterToggle className="ml-1.5 text-[#9aa6b5]" />
              </span>
            </div>
          </footer>
        </div>
      </div>
    </div>
  );
}
