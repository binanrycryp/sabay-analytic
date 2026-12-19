"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ArrowRight, LogOut, Menu, X } from "lucide-react";
import { Logo } from "@/components/brand/logo";
import { ThemeToggle } from "@/components/theme/theme-toggle";
import { Button } from "@/components/ui/button";
import { MARKETING_NAV } from "@/lib/nav";
import { initialsFrom, useCurrentUser } from "@/hooks/use-current-user";
import { signOut } from "@/lib/sign-out";
import { cn } from "@/lib/utils";

export function SiteHeader() {
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);
  const pathname = usePathname();

  // The header is shared by the marketing pages, so it must reflect the same
  // session the app shell uses. Without this a signed-in visitor was still
  // shown "Sign in" after a reload and reasonably concluded they were logged out.
  const me = useCurrentUser();
  const signedIn = Boolean(me.data);
  const initials = initialsFrom(me.data?.name || me.data?.email);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    document.body.style.overflow = open ? "hidden" : "";
    return () => {
      document.body.style.overflow = "";
    };
  }, [open]);

  return (
    <header
      className={cn(
        "fixed inset-x-0 top-0 z-50 transition-all duration-300",
        scrolled || open
          ? "border-b border-white/[0.075] bg-[color-mix(in_srgb,var(--surface-0)_86%,transparent)] shadow-[0_20px_44px_-42px_rgba(0,0,0,0.9)] backdrop-blur-xl"
          : "border-b border-transparent",
      )}
    >
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-5 sm:px-8">
        <Link
          href="/"
          className="shrink-0 rounded-[8px] transition-opacity hover:opacity-85 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-gold-300"
          aria-label="SABAY Analytics home"
        >
          <Logo withWordmark size={32} />
        </Link>

        <nav
          className="hidden items-center gap-0.5 rounded-full border border-white/[0.07] bg-white/[0.028] p-1 backdrop-blur-md lg:flex"
          aria-label="Main"
        >
          {MARKETING_NAV.map((item) => {
            const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "relative rounded-full px-3.5 py-1.5 text-[13.5px] font-medium transition-colors duration-200",
                  active
                    ? "bg-white/[0.09] text-ink-50 shadow-[inset_0_1px_0_rgba(255,255,255,0.08)]"
                    : "text-ink-400 hover:bg-white/[0.045] hover:text-ink-100",
                )}
              >
                {item.label}
                {active ? (
                  <span
                    aria-hidden
                    className="absolute inset-x-3.5 -bottom-[5px] h-px bg-gradient-to-r from-transparent via-gold-300/80 to-transparent"
                  />
                ) : null}
              </Link>
            );
          })}
        </nav>

        <div className="hidden items-center gap-2 lg:flex">
          <ThemeToggle className="mr-0.5 h-8 w-8" />
          {signedIn ? (
            <>
              <Link
                href="/dashboard"
                className="flex items-center gap-2 rounded-full border border-white/[0.10] bg-white/[0.035] py-1 pr-3.5 pl-1 text-[13.5px] font-medium text-ink-100 transition-colors hover:border-gold-300/40 hover:text-ink-50"
              >
                <span className="grid h-6 w-6 place-items-center rounded-full bg-gradient-to-b from-gold-300 to-gold-500 text-[11px] font-bold text-[#141109]">
                  {initials}
                </span>
                Open workspace
              </Link>
              <button
                type="button"
                onClick={() => void signOut()}
                aria-label="Sign out"
                title="Sign out of this device"
                className="rounded-full p-2 text-ink-400 transition-colors hover:bg-white/[0.05] hover:text-ink-50"
              >
                <LogOut size={15} aria-hidden />
              </button>
            </>
          ) : (
            <>
              <Link
                href="/login"
                className="rounded-full px-3.5 py-2 text-[13.5px] font-medium text-ink-300 transition-colors hover:bg-white/[0.045] hover:text-ink-50"
              >
                Sign in
              </Link>
              <Button
                href="/register"
                size="sm"
                variant="accent"
                className="h-9 rounded-full px-4 text-[13.5px] font-semibold"
              >
                Start free
                <ArrowRight size={14} aria-hidden />
              </Button>
            </>
          )}
        </div>

        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className="grid h-9 w-9 place-items-center rounded-full border border-white/[0.1] text-ink-100 transition-colors hover:bg-white/[0.05] lg:hidden"
          aria-label={open ? "Close menu" : "Open menu"}
          aria-expanded={open}
          aria-controls="mobile-nav"
        >
          {open ? <X size={18} /> : <Menu size={18} />}
        </button>
      </div>

      {open ? (
        <div
          id="mobile-nav"
          className="border-t border-white/[0.07] bg-[color-mix(in_srgb,var(--surface-0)_96%,transparent)] px-5 pt-2 pb-7 backdrop-blur-xl lg:hidden"
        >
          <nav className="flex flex-col" aria-label="Mobile">
            {MARKETING_NAV.map((item) => {
              const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={() => setOpen(false)}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "flex items-center justify-between border-b border-white/[0.055] py-3.5 text-[16px] transition-colors",
                    active ? "font-semibold text-ink-50" : "text-ink-200 hover:text-ink-50",
                  )}
                >
                  {item.label}
                  <span
                    aria-hidden
                    className={cn(
                      "h-1.5 w-1.5 rounded-full transition-opacity",
                      active ? "bg-gold-300 opacity-100" : "opacity-0",
                    )}
                  />
                </Link>
              );
            })}
          </nav>
          <div className="mt-6 flex items-center justify-between border-t border-white/[0.055] pt-4">
            <span className="text-[13px] text-ink-400">Appearance</span>
            <ThemeToggle />
          </div>
          <div className="mt-4 grid grid-cols-2 gap-2.5">
            {signedIn ? (
              <>
                <Button className="col-span-2" size="md" href="/dashboard">
                  Open workspace
                </Button>
                <Button
                  variant="secondary"
                  size="md"
                  className="col-span-2"
                  onClick={() => void signOut()}
                >
                  Sign out
                </Button>
              </>
            ) : (
              <>
                <Button variant="secondary" size="md" href="/login">
                  Sign in
                </Button>
                <Button size="md" variant="accent" href="/register">
                  Start free
                </Button>
              </>
            )}
          </div>
        </div>
      ) : null}
    </header>
  );
}
