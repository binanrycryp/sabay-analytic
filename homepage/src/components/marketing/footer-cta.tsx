"use client";

import Link from "next/link";
import { useCurrentUser } from "@/hooks/use-current-user";

/**
 * The footer's one call to action.
 *
 * A signed-in trader should never be invited to "create a free account" again,
 * so this follows the same session the header reads. Until the profile resolves
 * it keeps the signed-out wording, which is the safe default for a visitor.
 */
export function FooterCta() {
  const me = useCurrentUser();
  const signedIn = Boolean(me.data);

  return (
    <Link
      href={signedIn ? "/dashboard" : "/register"}
      className="mt-5 inline-flex min-h-6 items-center gap-1.5 text-[14px] font-medium text-ink-100 transition-colors hover:text-gold-300"
    >
      {signedIn ? "Open your workspace" : "Create a free account"}
      <span aria-hidden>→</span>
    </Link>
  );
}
