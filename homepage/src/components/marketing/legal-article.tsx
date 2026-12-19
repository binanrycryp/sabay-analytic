import type { ReactNode } from "react";
import Link from "next/link";
import { LifeBuoy } from "lucide-react";
import ph from "./page-hero.module.css";

const DOCS = [
  { href: "/legal/terms", label: "Terms of use" },
  { href: "/legal/privacy", label: "Privacy" },
  { href: "/legal/risk", label: "Risk disclosure" },
];

function slugify(text: string) {
  return text
    .toLowerCase()
    .replace(/^\d+\.\s*/, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/(^-|-$)/g, "");
}

function cleanTitle(title: string) {
  return title.replace(/^\d+\.\s*/, "");
}

/**
 * Shared layout for a legal document: a quiet band with the title, a sticky
 * section index on the left (plus the three-document switch) and a readable
 * article column. The structure is identical for Terms, Privacy and Risk, so
 * the documents read as one set rather than three one-off pages.
 */
export function LegalArticle({
  index,
  title,
  lead,
  updated = "This release",
  current,
  sections,
  children,
}: {
  index: string;
  title: string;
  lead: string;
  updated?: string;
  current: string;
  sections: { title: string; body: string }[];
  /** Extra copy rendered after the sections (e.g. the risk warning callout). */
  children?: ReactNode;
}) {
  return (
    <div>
      <section className={ph.band}>
        <div aria-hidden className={ph.grid} />
        <div aria-hidden className={ph.glow} />
        <div className="relative mx-auto max-w-6xl px-5 pt-12 pb-12 sm:px-8 sm:pt-16 sm:pb-14">
          <nav
            aria-label="Breadcrumb"
            className="flex items-center gap-2 font-mono text-[11px] tracking-[0.16em] text-ink-500 uppercase"
          >
            <Link href="/legal" className="-my-1 inline-flex min-h-6 items-center py-1 transition-colors hover:text-ink-100">
              Legal
            </Link>
            <span aria-hidden className="text-gold-300/70">
              /
            </span>
            <span className="text-ink-300">{title}</span>
          </nav>

          <div className="mt-6 flex flex-wrap items-end justify-between gap-6">
            <div className="min-w-0">
              <p className={ph.eyebrow}>
                <span className={ph.index}>{index}</span>
                <span aria-hidden className={ph.dash} />
                Legal document
              </p>
              <h1 className="mt-4 font-display text-[2.25rem] leading-[1.05] font-extrabold tracking-[-0.035em] text-balance text-white sm:text-[2.9rem]">
                {title}
              </h1>
              <p className="mt-4 max-w-[46rem] text-[16px] leading-[1.7] text-ink-300">{lead}</p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-2 rounded-full border border-white/[0.11] bg-white/[0.035] px-3 py-1.5 font-mono text-[10.5px] tracking-[0.08em] text-ink-400 uppercase">
                <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-gold-400" />
                Last updated · {updated}
              </span>
            </div>
          </div>
        </div>
      </section>

      <div className="mx-auto grid max-w-5xl gap-10 px-5 py-12 sm:px-8 sm:py-16 lg:grid-cols-[220px_minmax(0,1fr)] lg:gap-14">
        <aside className="h-fit lg:sticky lg:top-24">
          <p className="font-mono text-[10.5px] tracking-[0.18em] text-ink-500 uppercase">
            On this page
          </p>
          <nav aria-label="Sections" className="mt-4">
            <ol className="space-y-0.5 border-l border-white/[0.09] pl-4">
              {sections.map((section, i) => (
                <li key={section.title}>
                  <a
                    href={`#${slugify(section.title)}`}
                    className="group flex min-h-6 items-start gap-2.5 py-1 text-[13.5px] leading-snug text-ink-400 transition-colors hover:text-ink-50"
                  >
                    <span className="font-mono text-[10.5px] text-gold-300/80 tabular-nums">
                      {String(i + 1).padStart(2, "0")}
                    </span>
                    <span>{cleanTitle(section.title)}</span>
                  </a>
                </li>
              ))}
            </ol>
          </nav>

          <div className="mt-8 border-t border-white/[0.08] pt-5">
            <p className="font-mono text-[10.5px] tracking-[0.18em] text-ink-500 uppercase">
              Documents
            </p>
            <ul className="mt-3 space-y-1">
              {DOCS.map((doc) => {
                const active = doc.href === current;
                return (
                  <li key={doc.href}>
                    <Link
                      href={doc.href}
                      aria-current={active ? "page" : undefined}
                      className={
                        active
                          ? "flex min-h-9 items-center gap-2 rounded-lg bg-white/[0.06] px-2.5 py-2 text-[13.5px] font-medium text-ink-50"
                          : "flex min-h-9 items-center gap-2 rounded-lg px-2.5 py-2 text-[13.5px] text-ink-400 transition-colors hover:bg-white/[0.035] hover:text-ink-100"
                      }
                    >
                      <span
                        aria-hidden
                        className={
                          active
                            ? "h-1.5 w-1.5 rounded-full bg-gold-300"
                            : "h-1.5 w-1.5 rounded-full bg-white/15"
                        }
                      />
                      {doc.label}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        </aside>

        <article className="min-w-0 max-w-[72ch]">
          {sections.map((section, i) => (
            <section
              key={section.title}
              id={slugify(section.title)}
              className="scroll-mt-28 border-t border-white/[0.07] py-7 first:border-t-0 first:pt-0"
            >
              <div className="flex items-baseline gap-3">
                <span className="font-mono text-[11px] tracking-[0.1em] text-gold-300 tabular-nums">
                  {String(i + 1).padStart(2, "0")}
                </span>
                <h2 className="font-display text-[19px] leading-snug font-semibold tracking-[-0.015em] text-ink-50">
                  {cleanTitle(section.title)}
                </h2>
              </div>
              <p className="mt-3 text-[15.5px] leading-[1.8] text-ink-300">{section.body}</p>
            </section>
          ))}

          {children}

          <div className="mt-10 flex flex-col gap-4 rounded-2xl border border-white/[0.09] bg-white/[0.022] p-5 sm:flex-row sm:items-center sm:justify-between sm:p-6">
            <div className="flex items-start gap-3">
              <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl border border-gold-400/30 bg-gold-400/10 text-gold-300">
                <LifeBuoy size={16} aria-hidden />
              </span>
              <div>
                <p className="text-[14.5px] font-medium text-ink-100">Something unclear?</p>
                <p className="mt-0.5 text-[13.5px] leading-relaxed text-ink-400">
                  Ask before you pay — the desk answers its own mailboxes.
                </p>
              </div>
            </div>
            <Link
              href="/contact"
              className="inline-flex h-9 w-fit shrink-0 items-center gap-1.5 rounded-full border border-white/[0.13] bg-white/[0.04] px-4 text-[13px] font-medium text-ink-100 transition-colors hover:border-gold-300/45 hover:text-gold-300"
            >
              Contact the desk
              <span aria-hidden>→</span>
            </Link>
          </div>
        </article>
      </div>
    </div>
  );
}
