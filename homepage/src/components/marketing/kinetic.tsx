"use client";

import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";

/**
 * Kinetic type.
 *
 * Words lift out of the page in 3D, one after another, when the block crosses
 * the fold. The accent phrase keeps its gold gradient. Splitting on spaces (not
 * letters) keeps copy-paste, screen readers and non-Latin scripts intact — each
 * word is its own inline-block, so a line can still wrap naturally.
 */
export function Kinetic({
  lead,
  accent,
  tail,
  as: Tag = "span",
  className,
  accentClassName = "bg-[linear-gradient(180deg,#f4e8cf,#f0b90b_60%,#a98b4e)] bg-clip-text text-transparent",
  step = 42,
}: {
  lead: string;
  accent?: string;
  tail?: string;
  as?: "h1" | "h2" | "h3" | "p" | "span";
  className?: string;
  accentClassName?: string;
  step?: number;
}) {
  const ref = useRef<HTMLElement | null>(null);
  const [shown, setShown] = useState(false);

  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setShown(true);
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            setShown(true);
            observer.disconnect();
          }
        }
      },
      { threshold: 0.2, rootMargin: "0px 0px -8% 0px" },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  const words: { text: string; accent: boolean }[] = lead
    .split(" ")
    .filter(Boolean)
    .map((text) => ({ text, accent: false }));

  if (accent) {
    for (const text of accent.split(" ").filter(Boolean)) words.push({ text, accent: true });
  }
  if (tail) {
    for (const text of tail.split(" ").filter(Boolean)) words.push({ text, accent: false });
  }

  return (
    <Tag
      ref={ref as React.Ref<never>}
      data-kinetic={shown ? "in" : "out"}
      className={cn("block", className)}
    >
      {words.map((word, index) => (
        <span
          key={`${word.text}-${index}`}
          className="mr-[0.26em] inline-block overflow-hidden align-bottom"
        >
          <span
            className={cn("kw", word.accent && accentClassName)}
            style={{ "--i": index, "--step": `${step}ms` } as React.CSSProperties}
          >
            {word.text}
          </span>
          {/* a real space node: the words are inline-blocks, so this keeps the
              sentence readable to copy-paste, search engines and screen readers */}
          {index < words.length - 1 ? " " : null}
        </span>
      ))}
    </Tag>
  );
}
