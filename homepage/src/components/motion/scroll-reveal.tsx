"use client";

import { useEffect } from "react";

/**
 * Reduced-motion fallback for the [data-reveal] elements.
 *
 * The reveal itself is a CSS scroll-driven animation (see globals.css), so no
 * JavaScript participates in the normal path — which also means there is
 * nothing here that can race hydration.
 *
 * This component exists only to keep content visible for browsers where the
 * scroll timeline is unsupported *and* the user has asked for reduced motion;
 * in that combination the CSS animation is off, so we mark the nodes revealed
 * once. It runs in an effect after commit, and it only ever touches elements
 * that are already fully visible, so no visual change occurs.
 */
export function ScrollReveal() {
  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const reveal = () => {
      document
        .querySelectorAll("[data-reveal]:not([data-revealed])")
        .forEach((el) => el.setAttribute("data-revealed", ""));
    };

    reveal();

    // Route changes and late-mounted sections get the same treatment.
    const mutations = new MutationObserver(reveal);
    mutations.observe(document.body, { childList: true, subtree: true });
    return () => mutations.disconnect();
  }, []);

  return null;
}
