"use client";

import { useEffect } from "react";

/**
 * Landing page decoration: cursor spotlight, side rail, scroll progress.
 *
 * These are three independent behaviours that all need the browser, so they
 * live in one client component rather than turning the whole marketing tree
 * into client components. Each one is a no-op if its markup is absent, so the
 * component can sit in any layout.
 */
export function LandingChrome({
  sections,
}: {
  /** Anchor ids to show in the side rail, in page order. */
  sections: { id: string; label: string }[];
}) {
  // ── cursor spotlight ──────────────────────────────────────────────
  useEffect(() => {
    const cards = Array.from(document.querySelectorAll<HTMLElement>("[data-spotlight]"));
    if (cards.length === 0) return;

    const onMove = (e: PointerEvent) => {
      const card = (e.currentTarget as HTMLElement);
      const r = card.getBoundingClientRect();
      card.style.setProperty("--mx", `${e.clientX - r.left}px`);
      card.style.setProperty("--my", `${e.clientY - r.top}px`);
    };

    cards.forEach((c) => c.addEventListener("pointermove", onMove, { passive: true }));
    return () => cards.forEach((c) => c.removeEventListener("pointermove", onMove));
  }, []);

  // ── pointer tilt ──────────────────────────────────────────────────
  // The one depth effect scroll timelines cannot express, because it follows
  // a pointer rather than position. Angles go straight onto custom properties
  // so React never re-renders; the element's own CSS does the transform.
  useEffect(() => {
    const cards = Array.from(document.querySelectorAll<HTMLElement>(".tilt3d"));
    if (cards.length === 0) return;

    const onMove = (e: PointerEvent) => {
      const card = e.currentTarget as HTMLElement;
      const r = card.getBoundingClientRect();
      // -1 .. 1 from the centre, so the sign is what tilts the card.
      const px = (e.clientX - r.left) / r.width - 0.5;
      const py = (e.clientY - r.top) / r.height - 0.5;
      card.style.setProperty("--tilt-y", `${(px * 7).toFixed(2)}deg`);
      card.style.setProperty("--tilt-x", `${(-py * 7).toFixed(2)}deg`);
    };

    const onLeave = (e: PointerEvent) => {
      const card = e.currentTarget as HTMLElement;
      card.style.setProperty("--tilt-x", "0deg");
      card.style.setProperty("--tilt-y", "0deg");
    };

    cards.forEach((c) => {
      c.addEventListener("pointermove", onMove, { passive: true });
      c.addEventListener("pointerleave", onLeave, { passive: true });
    });

    return () =>
      cards.forEach((c) => {
        c.removeEventListener("pointermove", onMove);
        c.removeEventListener("pointerleave", onLeave);
      });
  }, []);

  // ── scroll progress (fallback only) ───────────────────────────────
  // Browsers with scroll-driven animations drive the bar from CSS and never
  // touch this. The rest need the value written on scroll.
  useEffect(() => {
    const supportsTimeline =
      typeof CSS !== "undefined" && CSS.supports("animation-timeline: scroll()");
    if (supportsTimeline) return;

    const bar = document.querySelector<HTMLElement>(".lp-progress");
    if (!bar) return;

    const update = () => {
      const max = document.documentElement.scrollHeight - window.innerHeight;
      const pct = max > 0 ? Math.min(1, Math.max(0, window.scrollY / max)) : 0;
      bar.style.setProperty("--lp-scroll", pct.toFixed(4));
    };

    update();
    window.addEventListener("scroll", update, { passive: true });
    window.addEventListener("resize", update);
    return () => {
      window.removeEventListener("scroll", update);
      window.removeEventListener("resize", update);
    };
  }, []);

  // ── active section in the rail ────────────────────────────────────
  useEffect(() => {
    const links = Array.from(document.querySelectorAll<HTMLAnchorElement>(".lp-rail a"));
    if (links.length === 0) return;

    const targets = links
      .map((a) => {
        const id = a.getAttribute("href")?.replace(/^#/, "");
        const el = id ? document.getElementById(id) : null;
        return el ? { link: a, el } : null;
      })
      .filter((v): v is { link: HTMLAnchorElement; el: HTMLElement } => v !== null);

    if (targets.length === 0) return;

    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          const hit = targets.find((t) => t.el === entry.target);
          if (!hit) return;
          targets.forEach((t) => t.link.classList.toggle("is-active", t.link === hit.link));
        });
      },
      // A band across the middle of the viewport, so the dot flips when a
      // section actually owns the screen rather than when it first peeks in.
      { rootMargin: "-45% 0px -45% 0px", threshold: 0 },
    );

    targets.forEach((t) => observer.observe(t.el));
    return () => observer.disconnect();
  }, []);

  // ── markup ────────────────────────────────────────────────────────
  return (
    <>
      <div className="lp-progress" aria-hidden>
        <i />
      </div>

      <nav className="lp-rail" aria-label="Page sections">
        {sections.map((s) => (
          <a key={s.id} href={`#${s.id}`}>
            <span>{s.label}</span>
          </a>
        ))}
      </nav>
    </>
  );
}
