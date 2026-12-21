"use client";

import { useEffect, useRef } from "react";

/**
 * Winter layer — fine snow drifting down every page.
 *
 * One fixed canvas (pointer-events: none, aria-hidden), mounted once in the
 * root layout so the landing page, the auth screens and the desk all share the
 * same weather. The flakes are kept small, slow and translucent: atmosphere,
 * not confetti. There are two depths (fine dust and a few closer flakes), all
 * white in the dark theme and a cool ink-blue on paper. No coloured sparks.
 *
 * - `prefers-reduced-motion`: no animation — a still scatter is painted once.
 * - Pauses while the tab is hidden; DPR-aware and capped at 2x.
 * - The Snow switch writes data-winter="off" on <html>; the canvas then stops
 *   and clears itself.
 */

type Flake = {
  x: number;
  y: number;
  r: number;
  vy: number;
  drift: number;
  phase: number;
  sway: number;
  glow: number;
  alpha: number;
};

const DARK_RGB = "255,246,228";
const LIGHT_RGB = "118,104,82";

/** A soft round flake sprite, built once per palette. */
function makeSprite(rgb: string): HTMLCanvasElement {
  const sprite = document.createElement("canvas");
  sprite.width = 32;
  sprite.height = 32;
  const g = sprite.getContext("2d");
  if (g) {
    const grad = g.createRadialGradient(16, 16, 0, 16, 16, 16);
    grad.addColorStop(0, `rgba(${rgb},1)`);
    grad.addColorStop(0.4, `rgba(${rgb},0.72)`);
    grad.addColorStop(1, `rgba(${rgb},0)`);
    g.fillStyle = grad;
    g.fillRect(0, 0, 32, 32);
  }
  return sprite;
}

export function Snowfall() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const context2d = canvas.getContext("2d");
    if (!context2d) return;
    // Bound after the guard: the nested painters below close over it, and a
    // captured nullable name would need a check at every use.
    const ctx: CanvasRenderingContext2D = context2d;

    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let reduced = motion.matches;

    let width = 0;
    let height = 0;
    let dpr = 1;
    let flakes: Flake[] = [];
    let raf = 0;
    let last = 0;
    let sprite = makeSprite(DARK_RGB);
    let alphaScale = 1;
    // The Snow switch writes data-winter="off" on <html>; while it is set the
    // canvas neither paints nor schedules frames, and clears what it left.
    let winterOff = document.documentElement.dataset.winter === "off";

    const pickPalette = () => {
      const light = document.documentElement.dataset.theme === "light";
      sprite = makeSprite(light ? LIGHT_RGB : DARK_RGB);
      // Ink-blue reads heavier on paper than white does on night.
      alphaScale = light ? 0.86 : 1;
    };

    /** Flake count by viewport area: ~44 on a 1440×900 screen, fewer on phones. */
    const targetCount = () => {
      const byArea = Math.round((width * height) / 20000);
      return Math.max(24, Math.min(84, byArea));
    };

    const spawn = (initial: boolean): Flake => {
      const near = Math.random() < 0.2;
      return {
        x: Math.random() * (width + 120) - 60,
        y: initial ? Math.random() * height : -20 - Math.random() * 40,
        r: near ? 1.45 + Math.random() * 1.25 : 0.7 + Math.random() * 0.9,
        vy: (near ? 15 : 7) + Math.random() * (near ? 15 : 11),
        drift: (near ? 8 : 4) + Math.random() * 9,
        phase: Math.random() * Math.PI * 2,
        sway: 0.3 + Math.random() * 0.6,
        glow: 0.0009 + Math.random() * 0.0014,
        alpha: near ? 0.4 + Math.random() * 0.24 : 0.24 + Math.random() * 0.24,
      };
    };

    function paint(t: number) {
      ctx.clearRect(0, 0, width, height);
      for (const f of flakes) {
        const twinkle = 0.82 + 0.18 * Math.sin(f.phase + t * f.glow);
        const size = f.r * 4.8;
        ctx.globalAlpha = Math.max(0, Math.min(1, f.alpha * alphaScale * twinkle));
        ctx.drawImage(sprite, f.x - size / 2, f.y - size / 2, size, size);
      }
      ctx.globalAlpha = 1;
    }

    function frame(t: number) {
      raf = 0;
      if (!last) last = t;
      const dt = Math.min(0.05, (t - last) / 1000);
      last = t;
      if (!document.hidden) {
        const wind = Math.sin(t * 0.00013) * 18 + Math.sin(t * 0.00031) * 6;
        for (const f of flakes) {
          f.y += f.vy * dt;
          f.x += (Math.sin(f.phase + t * 0.0005 * f.sway) * f.drift + wind) * dt;
          if (f.y - f.r * 4 > height) Object.assign(f, spawn(false));
          else if (f.x < -40) f.x = width + 24;
          else if (f.x > width + 40) f.x = -24;
        }
        paint(t);
      }
      if (!reduced && !document.hidden && !winterOff)
        raf = requestAnimationFrame(frame);
    }

    const stop = () => {
      if (raf) cancelAnimationFrame(raf);
      raf = 0;
    };

    const start = () => {
      winterOff = document.documentElement.dataset.winter === "off";
      if (winterOff) {
        ctx.clearRect(0, 0, width, height);
        return;
      }
      if (reduced) {
        paint(0);
        return;
      }
      if (!raf) {
        last = 0;
        raf = requestAnimationFrame(frame);
      }
    };

    const resize = () => {
      dpr = Math.min(2, window.devicePixelRatio || 1);
      width = window.innerWidth;
      height = window.innerHeight;
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const n = reduced ? Math.round(targetCount() * 0.55) : targetCount();
      flakes = Array.from({ length: n }, () => spawn(true));
    };

    let resizeRaf = 0;
    const onResize = () => {
      if (resizeRaf) cancelAnimationFrame(resizeRaf);
      resizeRaf = requestAnimationFrame(() => {
        resizeRaf = 0;
        stop();
        resize();
        start();
      });
    };

    const onVisibility = () => {
      if (document.hidden) stop();
      else start();
    };

    const onMotionChange = () => {
      reduced = motion.matches;
      stop();
      resize();
      start();
    };

    // Repaint when the theme switch changes the palette; stop or resume when
    // the Snow switch toggles data-winter.
    const observer = new MutationObserver(() => {
      pickPalette();
      winterOff = document.documentElement.dataset.winter === "off";
      if (winterOff) {
        stop();
        ctx.clearRect(0, 0, width, height);
      } else {
        start();
      }
    });

    pickPalette();
    resize();
    start();

    window.addEventListener("resize", onResize);
    document.addEventListener("visibilitychange", onVisibility);
    motion.addEventListener("change", onMotionChange);
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme", "data-winter"],
    });

    return () => {
      stop();
      if (resizeRaf) cancelAnimationFrame(resizeRaf);
      window.removeEventListener("resize", onResize);
      document.removeEventListener("visibilitychange", onVisibility);
      motion.removeEventListener("change", onMotionChange);
      observer.disconnect();
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden
      data-winter="snow"
      data-winter-item
      className="pointer-events-none fixed inset-0 z-[45] block h-full w-full print:hidden"
    />
  );
}
