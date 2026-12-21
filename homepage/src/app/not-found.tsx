import Link from "next/link";
import { Compass, FileQuestion } from "lucide-react";
import { Logo } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";
import { PineHorizon } from "@/components/festive/pine-horizon";

const QUICK = [
  { label: "Features", href: "/features" },
  { label: "Pricing", href: "/pricing" },
  { label: "About", href: "/about" },
  { label: "Contact", href: "/contact" },
];

export default function NotFound() {
  return (
    <div className="relative flex min-h-dvh flex-col overflow-hidden">
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            "radial-gradient(60% 60% at 50% 18%, rgba(240,185,11,0.12), transparent 64%), radial-gradient(50% 50% at 82% 70%, rgba(46,124,246,0.08), transparent 68%)",
        }}
      />
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 opacity-80"
        style={{
          backgroundImage:
            "linear-gradient(90deg, rgba(var(--overlay-rgb),0.045) 1px, transparent 1px), linear-gradient(180deg, rgba(var(--overlay-rgb),0.04) 1px, transparent 1px)",
          backgroundSize: "92px 92px",
          maskImage: "radial-gradient(80% 70% at 50% 30%, #000, transparent 74%)",
          WebkitMaskImage: "radial-gradient(80% 70% at 50% 30%, #000, transparent 74%)",
        }}
      />

      <header className="relative flex items-center justify-between px-5 py-5 sm:px-8">
        <Link
          href="/"
          className="rounded-[8px] transition-opacity hover:opacity-85 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-gold-300"
          aria-label="SABAY Analytics home"
        >
          <Logo withWordmark size={30} />
        </Link>
        <Link
          href="/login"
          className="rounded-full px-3.5 py-2 text-[13.5px] font-medium text-ink-400 transition-colors hover:bg-white/[0.05] hover:text-ink-50"
        >
          Sign in
        </Link>
      </header>

      <main className="relative flex flex-1 items-center justify-center px-5 pb-28">
        <div className="w-full max-w-xl text-center">
          <p className="mx-auto flex w-fit items-center gap-2 rounded-full border border-white/[0.11] bg-white/[0.035] px-3 py-1.5 font-mono text-[10.5px] tracking-[0.18em] text-ink-400 uppercase">
            <FileQuestion size={12} aria-hidden className="text-gold-300" />
            Error 404 · page not found
          </p>

          <h1 className="mt-6 font-display text-[4.6rem] leading-none font-extrabold tracking-[-0.06em] text-white sm:text-[6rem]">
            4<span className="text-gold-300">0</span>4
          </h1>
          <p className="mt-4 font-display text-[1.5rem] leading-tight font-semibold tracking-[-0.025em] text-ink-50 sm:text-[1.8rem]">
            This page is not on the desk.
          </p>
          <p className="mx-auto mt-3 max-w-md text-[15px] leading-[1.7] text-ink-400">
            The link may be out of date, or the page may have moved. Head back to the homepage, or
            jump straight to one of these.
          </p>

          <div className="mt-8 flex flex-wrap items-center justify-center gap-2.5">
            <Button href="/" size="lg">
              Back to home
            </Button>
            <Button href="/dashboard" size="lg" variant="secondary">
              Open workspace
            </Button>
          </div>

          <nav
            aria-label="Quick links"
            className="mt-8 flex flex-wrap items-center justify-center gap-x-5 gap-y-2 text-[13.5px] text-ink-500"
          >
            {QUICK.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                className="inline-flex min-h-8 items-center gap-1.5 rounded-full px-3 py-1.5 transition-colors hover:text-gold-300"
              >
                <Compass size={12} aria-hidden className="opacity-60" />
                {item.label}
              </Link>
            ))}
          </nav>
        </div>
      </main>

      <PineHorizon className="pointer-events-none absolute inset-x-0 bottom-0 h-[112px] w-full sm:h-[168px]" />
    </div>
  );
}
