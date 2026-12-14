"use client";

import { useEffect } from "react";

/**
 * Scroll depth.
 *
 * One passive scroll listener, one rAF per frame, and two numbers written to
 * every [data-d3] element: --p (how far it has crossed the viewport) and --px
 * (its distance from the centre). The CSS in globals.css turns those into the
 * rotate/translate that gives the sections their depth. No library, no layout
 * reads outside the frame, and nothing runs at all under reduced motion.
 */
export function ScrollDepth() {
  useEffect(() => {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
    if (reduced.matches) return;

    let frame = 0;
    const nodes = Array.from(document.querySelectorAll<HTMLElement>("[data-d3]"));
    const bar = document.querySelector<HTMLElement>("[data-d3-bar]");

    const paint = () => {
      frame = 0;
      const vh = window.innerHeight;
      const width = window.innerWidth;

      for (const node of nodes) {
        const box = node.getBoundingClientRect();
        const p = (vh - box.top) / (vh + box.height);
        node.style.setProperty("--p", Math.min(1, Math.max(0, p)).toFixed(4));
        node.style.setProperty("--px", ((box.left + box.width / 2 - width / 2) / width).toFixed(4));
      }

      if (bar) {
        const span = document.documentElement.scrollHeight - vh;
        bar.style.transform = `scaleX(${span > 0 ? Math.min(1, window.scrollY / span) : 0})`;
      }
    };

    const request = () => {
      if (!frame) frame = requestAnimationFrame(paint);
    };

    paint();
    window.addEventListener("scroll", request, { passive: true });
    window.addEventListener("resize", request);

    return () => {
      window.removeEventListener("scroll", request);
      window.removeEventListener("resize", request);
      if (frame) cancelAnimationFrame(frame);
    };
  }, []);

  return (
    <div aria-hidden className="pointer-events-none fixed inset-x-0 top-0 z-[60] h-[2px]">
      <div
        data-d3-bar
        className="h-full origin-left scale-x-0 bg-[linear-gradient(90deg,rgba(240,185,11,0.95),rgba(240,185,11,0.28))]"
      />
    </div>
  );
}
