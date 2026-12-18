import Link from "next/link";
import { Logo } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";
import { PineHorizon } from "@/components/festive/pine-horizon";

export default function NotFound() {
  return (
    <div className="relative flex min-h-dvh flex-col">
      <header className="flex items-center justify-between px-5 py-5 sm:px-8">
        <Link
          href="/"
          className="rounded-[6px] transition-opacity hover:opacity-80"
          aria-label="SABAY Analytics home"
        >
          <Logo withWordmark size={28} />
        </Link>
        <Link href="/login" className="text-[14px] text-ink-400 transition-colors hover:text-ink-100">
          Sign in
        </Link>
      </header>

      <main className="flex flex-1 items-center justify-center px-5 pb-24">
        <div className="max-w-md text-center">
          <p className="font-mono text-[12px] tracking-[0.16em] text-gold-400 uppercase">404</p>
          <h1 className="mt-4 text-[2rem] leading-tight font-semibold tracking-[-0.035em] text-ink-50 sm:text-[2.4rem]">
            This page does not exist.
          </h1>
          <p className="mt-3 text-[15px] leading-relaxed text-ink-400">
            The link may be out of date, or the page may have moved. Head back to the homepage or
            open your workspace.
          </p>
          <div className="mt-8 flex flex-wrap items-center justify-center gap-2.5">
            <Button href="/" size="lg">
              Back to home
            </Button>
            <Button href="/dashboard" size="lg" variant="secondary">
              Open workspace
            </Button>
          </div>
        </div>
      </main>

      <PineHorizon className="pointer-events-none absolute inset-x-0 bottom-0 h-[64px] w-full sm:h-[96px]" />
    </div>
  );
}
