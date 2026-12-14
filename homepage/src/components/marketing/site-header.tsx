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
        "fixed inset-x-0 top-0 z-50 transition-colors duration-300",
        scrolled || open
          ? "border-b border-white/[0.075] bg-[color-mix(in_srgb,var(--surface-0)_92%,transparent)] backdrop-blur-xl"
          : "border-b border-transparent",
      )}
    >
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-5 px-5 sm:px-8">
        <Link
          href="/"
          className="shrink-0 rounded-[6px] transition-opacity hover:opacity-80"
          aria-label="SABAY Analytics home"
        >
          <Logo withWordmark size={34} />
        </Link>

        <nav className="hidden items-center gap-1 lg:flex" aria-label="Main">
          {MARKETING_NAV.map((item) => {
            const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "rounded-[6px] px-3 py-2 text-[14px] transition-colors duration-200",
                  active
                    ? "text-ink-50"
                    : "text-ink-400 hover:bg-white/[0.035] hover:text-ink-100",
                )}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="hidden items-center gap-1.5 lg:flex">
          <ThemeToggle className="mr-1 h-8 w-8" />
          {signedIn ? (
            <>
              <Link
                href="/dashboard"
                className="flex items-center gap-2 rounded-full border border-white/[0.09] bg-white/[0.03] py-1 pr-3 pl-1 text-[14px] text-ink-200 transition-colors hover:border-white/[0.16] hover:text-ink-50"
              >
                <span className="grid h-6 w-6 place-items-center rounded-full bg-white/[0.07] text-[12px] font-semibold text-ink-100">
                  {initials}
                </span>
                Open workspace
              </Link>
              <button
                type="button"
                onClick={() => void signOut()}
                aria-label="Sign out"
                title="Sign out of this device"
                className="rounded-[6px] p-2 text-ink-400 transition-colors hover:text-ink-50"
              >
                <LogOut size={15} aria-hidden />
              </button>
            </>
          ) : (
            <>
              <Link
                href="/login"
                className="rounded-[6px] px-3 py-2 text-[14px] text-ink-300 transition-colors hover:text-ink-50"
              >
                Sign in
              </Link>
              <Button href="/register" size="sm" className="h-9 px-4 text-[14px]">
                Start free
                <ArrowRight size={14} aria-hidden />
              </Button>
            </>
          )}
        </div>

        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className="grid h-9 w-9 place-items-center rounded-[7px] border border-white/[0.1] text-ink-100 transition-colors hover:bg-white/[0.05] lg:hidden"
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
          className="border-t border-white/[0.07] bg-[var(--surface-0)] px-5 pt-3 pb-7 lg:hidden"
        >
          <nav className="flex flex-col" aria-label="Mobile">
            {MARKETING_NAV.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setOpen(false)}
                className="border-b border-white/[0.055] py-3.5 text-[16px] text-ink-200 transition-colors hover:text-ink-50"
              >
                {item.label}
              </Link>
            ))}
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
                <Button size="md" href="/register">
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
