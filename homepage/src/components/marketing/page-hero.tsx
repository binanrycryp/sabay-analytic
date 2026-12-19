import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import { DeskOrbit } from "./desk-orbit";
import s from "./page-hero.module.css";

/**
 * Shared hero band for every marketing inner page.
 *
 * One structure, one type scale, one visual anchor (the desk orbit): the
 * Features, Pricing, About and Contact pages then read as chapters of the same
 * document instead of four differently-built pages.
 */
export function PageHero({
  index,
  eyebrow,
  title,
  lead,
  foot,
  aside,
  className,
}: {
  index: string;
  eyebrow: string;
  title: ReactNode;
  lead?: ReactNode;
  foot?: ReactNode;
  /** Custom right-hand visual; defaults to the desk constellation. */
  aside?: ReactNode;
  className?: string;
}) {
  return (
    <section className={cn(s.band, className)}>
      <div aria-hidden className={s.grid} />
      <div aria-hidden className={s.glow} />
      <div className="relative mx-auto grid max-w-6xl items-center gap-12 px-5 pt-14 pb-14 sm:px-8 sm:pt-18 sm:pb-18 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,0.9fr)] lg:gap-10">
        <div className="min-w-0">
          <p className={s.eyebrow}>
            <span className={s.index}>{index}</span>
            <span aria-hidden className={s.dash} />
            {eyebrow}
          </p>
          <h1 className="mt-5 font-display text-[2.4rem] leading-[1.03] font-extrabold tracking-[-0.035em] text-balance text-white sm:text-[3.05rem] lg:text-[3.4rem]">
            {title}
          </h1>
          {lead ? (
            <p className="mt-5 max-w-[39rem] text-[16.5px] leading-[1.7] text-ink-300">{lead}</p>
          ) : null}
          {foot ? <div className="mt-7 flex flex-wrap items-center gap-2.5">{foot}</div> : null}
        </div>
        <div className="relative">{aside ?? <DeskOrbit />}</div>
      </div>
    </section>
  );
}

/** Small pill used under a page hero headline (e.g. "22 engines", "No execution"). */
export function HeroFact({ children }: { children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-2 rounded-full border border-white/[0.11] bg-white/[0.035] px-3 py-1.5 font-mono text-[11px] tracking-[0.08em] text-ink-300 uppercase">
      <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-gold-400" />
      {children}
    </span>
  );
}
