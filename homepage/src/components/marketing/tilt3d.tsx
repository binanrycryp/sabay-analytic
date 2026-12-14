"use client";

import { useRef, useState } from "react";
import { cn } from "@/lib/utils";

/**
 * Pointer tilt.
 *
 * The card leans under the cursor (a few degrees, never a funhouse mirror) and
 * presses in when clicked. Values are written as CSS variables so the whole
 * movement stays on the compositor; nothing re-renders per frame.
 * Touch screens and reduced motion get a plain card.
 */
export function TiltCard({
  children,
  className,
  intensity = 7,
  glare = true,
  slide,
  delay = 0,
}: {
  children: React.ReactNode;
  className?: string;
  intensity?: number;
  glare?: boolean;
  /** Optional scroll entrance, so a row of cards can arrive in sequence. */
  slide?: "up" | "left" | "right";
  delay?: number;
}) {
  const ref = useRef<HTMLDivElement | null>(null);
  const [pressed, setPressed] = useState(false);

  const move = (event: React.PointerEvent<HTMLDivElement>) => {
    const node = ref.current;
    if (!node || event.pointerType !== "mouse") return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const box = node.getBoundingClientRect();
    const x = (event.clientX - box.left) / box.width;
    const y = (event.clientY - box.top) / box.height;
    node.style.setProperty("--ry", `${((x - 0.5) * 2 * intensity).toFixed(2)}deg`);
    node.style.setProperty("--rx", `${((0.5 - y) * 2 * intensity).toFixed(2)}deg`);
    node.style.setProperty("--mx", `${(x * 100).toFixed(1)}%`);
    node.style.setProperty("--my", `${(y * 100).toFixed(1)}%`);
  };

  const reset = () => {
    const node = ref.current;
    if (!node) return;
    node.style.setProperty("--rx", "0deg");
    node.style.setProperty("--ry", "0deg");
  };

  return (
    <div
      ref={ref}
      onPointerMove={move}
      onPointerLeave={reset}
      onPointerDown={() => setPressed(true)}
      onPointerUp={() => setPressed(false)}
      onPointerCancel={() => setPressed(false)}
      data-pressed={pressed ? "true" : undefined}
      data-slide={slide}
      style={slide ? ({ "--slide-i": delay } as React.CSSProperties) : undefined}
      className={cn("tilt-card", className)}
    >
      {children}
      {glare ? (
        <span
          aria-hidden
          className="tilt-glare pointer-events-none absolute inset-0 rounded-[inherit]"
        />
      ) : null}
    </div>
  );
}
