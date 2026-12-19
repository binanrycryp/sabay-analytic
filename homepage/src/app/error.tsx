"use client";

import { useEffect } from "react";
import Link from "next/link";
import { Logo } from "@/components/brand/logo";
import { AlertTriangle, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <div className="relative flex min-h-dvh flex-col overflow-hidden">
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            "radial-gradient(60% 60% at 50% 20%, rgba(246,70,93,0.10), transparent 64%), radial-gradient(50% 50% at 18% 76%, rgba(240,185,11,0.08), transparent 68%)",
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

      <main className="relative flex flex-1 items-center justify-center px-5 pb-16">
        <div className="w-full max-w-lg rounded-3xl border border-white/[0.1] bg-[linear-gradient(180deg,rgba(255,255,255,0.045),rgba(255,255,255,0.015))] p-7 text-center shadow-[0_44px_90px_-50px_rgba(0,0,0,0.75)] backdrop-blur-md sm:p-9">
          <span
            aria-hidden
            className="mx-auto grid h-12 w-12 place-items-center rounded-2xl border border-bear-500/30 bg-bear-500/10 text-bear-300"
          >
            <AlertTriangle size={21} />
          </span>
          <p className="mt-5 font-mono text-[10.5px] tracking-[0.2em] text-ink-500 uppercase">
            Unexpected error
          </p>
          <h1 className="mt-3 font-display text-[1.9rem] leading-[1.1] font-bold tracking-[-0.03em] text-ink-50">
            Something went wrong.
          </h1>
          <p className="mx-auto mt-3 max-w-sm text-[14.5px] leading-[1.7] text-ink-400">
            The page could not be rendered. Your account and data are unaffected. Try again, and if
            the problem continues, send us the reference below.
          </p>

          {error.digest ? (
            <p className="mx-auto mt-4 w-fit rounded-full border border-white/[0.1] bg-white/[0.03] px-3.5 py-1.5 font-mono text-[11.5px] text-ink-400">
              Reference {error.digest}
            </p>
          ) : null}

          <div className="mt-7 flex flex-wrap items-center justify-center gap-2.5">
            <Button size="md" onClick={reset}>
              <RotateCcw size={13} aria-hidden />
              Try again
            </Button>
            <Button size="md" variant="secondary" href="/">
              Back to home
            </Button>
          </div>
        </div>
      </main>
    </div>
  );
}
