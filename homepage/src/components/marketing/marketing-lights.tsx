"use client";

import { usePathname } from "next/navigation";
import { FairyLights } from "@/components/festive/fairy-lights";

/**
 * The season's garland on every marketing page that has no hero to hang one.
 * The landing page hangs its own string under the price ticker, so it is
 * skipped here. On the other pages the lights drop from the header's edge
 * into the 64px top padding, clear of every heading.
 */
export function MarketingLights() {
  const pathname = usePathname();
  if (pathname === "/") return null;
  return <FairyLights belowHeader className="z-[3]" />;
}
