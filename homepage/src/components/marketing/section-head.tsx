import { cn } from "@/lib/utils";
import { Kinetic } from "@/components/marketing/kinetic";

/**
 * One section header for the marketing page: numbered eyebrow, a display line
 * that can carry a gold phrase, and a measured sub. Keeping it in one place is
 * what makes the sections read as one document rather than five landing pages.
 */
export function SectionHead({
  index,
  eyebrow,
  title,
  accent,
  sub,
  align = "left",
  aside,
  className,
}: {
  index: string;
  eyebrow: string;
  title: string;
  accent?: string;
  sub?: string;
  align?: "left" | "center";
  aside?: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex flex-wrap items-end justify-between gap-8",
        align === "center" && "flex-col items-center text-center",
        className,
      )}
    >
      <div className={cn("max-w-[42rem]", align === "center" && "mx-auto")}>
        <span className="inline-flex items-center gap-3 font-mono text-[12px] tracking-[0.2em] text-ink-500 uppercase">
          <span className="tabular-nums text-gold-300">{index}</span>
          <span aria-hidden className="h-px w-7 bg-white/15" />
          {eyebrow}
        </span>
        <h2 className="mt-5 font-display text-[2.05rem] leading-[1.06] font-bold tracking-[-0.025em] text-balance text-white sm:text-[2.6rem] lg:text-[3rem]">
          <Kinetic lead={title} accent={accent} as="span" step={38} />
        </h2>
        {sub ? <p className="mt-5 max-w-[36rem] text-[16px] leading-[1.7] text-ink-300">{sub}</p> : null}
      </div>
      {aside}
    </div>
  );
}
