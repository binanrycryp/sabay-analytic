"use client";

import { useEffect } from "react";
import Link from "next/link";
import { Logo } from "@/components/brand/logo";
import { RotateCcw } from "lucide-react";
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
    <div className="relative flex min-h-dvh flex-col items-center justify-center px-6">
      <Link href="/" className="absolute top-8 left-8">
        <Logo withWordmark size={28} />
      </Link>

      <div className="w-full max-w-md text-center">
        <p className="eyebrow justify-center">Unexpected error</p>
        <h1 className="mt-5 text-[1.8rem] leading-tight font-semibold tracking-[-0.035em] text-ink-50">
          Something went wrong.
        </h1>
        <p className="mt-3 text-[14px] leading-relaxed text-ink-400">
          The page could not be rendered. Your account and data are unaffected. Try again, and if
          the problem continues, send us the reference below.
        </p>

        {error.digest ? (
          <p className="mt-4 rounded-[6px] border border-white/[0.07] bg-white/[0.02] px-3 py-2 font-mono text-[12px] text-ink-500">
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
    </div>
  );
}
