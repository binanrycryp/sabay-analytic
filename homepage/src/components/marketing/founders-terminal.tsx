import Image from "next/image";

/**
 * Founders card.
 *
 * A macOS-style terminal window listing the two founders, one row each, with
 * the traffic lights in their real order and colours. It sits to the right of
 * the markets copy and slides in from the right when that section arrives.
 *
 * Everything shown is real: their own names, their own roles, their own public
 * profiles. Nothing here is invented, and the portraits are the supplied files
 * rather than stock imagery.
 */

type Founder = {
  name: string;
  role: string;
  handle: string;
  href: string;
  image: string;
};

const FOUNDERS: Founder[] = [
  {
    name: "Chheng Mengsithy",
    role: "Dev · Founder",
    handle: "@chhengmengsithy0",
    href: "https://www.tiktok.com/@chhengmengsithy0?_r=1&_t=ZS-9AydKLF3NPI",
    image: "/team/sithy.jpg",
  },
  {
    name: "Koeun Sela",
    role: "CEO · Founder",
    handle: "@futuremillionairee2",
    href: "https://www.tiktok.com/@futuremillionairee2",
    image: "/team/sela.jpg",
  },
];

/** The TikTok glyph, drawn rather than imported so it inherits currentColor. */
function TikTokGlyph() {
  return (
    <svg width="13" height="13" viewBox="0 0 24 24" fill="currentColor" aria-hidden>
      <path d="M16.6 5.82A5.62 5.62 0 0 1 15.2 2h-3.17v13.24a2.79 2.79 0 1 1-1.98-2.67V9.3a5.96 5.96 0 1 0 5.15 5.9V8.9a8.7 8.7 0 0 0 4.8 1.44V7.16a5.6 5.6 0 0 1-3.4-1.34Z" />
    </svg>
  );
}

export function FoundersTerminal() {
  return (
    <div className="term-slide">
      <div className="term-card">
        {/* title bar: traffic lights in macOS order, then the window name */}
        <div className="term-bar">
          <span className="term-dot term-dot-red" aria-hidden />
          <span className="term-dot term-dot-amber" aria-hidden />
          <span className="term-dot term-dot-green" aria-hidden />
          <span className="term-title">founders — spt</span>
        </div>

        {FOUNDERS.map((f) => (
          <div key={f.handle} className="term-row">
            <span className="term-face">
              <Image
                src={f.image}
                alt={`${f.name}, ${f.role.replace(" · ", " and ")} of SABAY Analytics`}
                width={160}
                height={160}
                sizes="(min-width: 1024px) 68px, 55px"
                priority={false}
              />
            </span>

            <span className="term-meta">
              <span className="term-name">{f.name}</span>
              <span className="term-role">{f.role}</span>
              <span className="term-handle">{f.handle}</span>
            </span>

            <a
              className="term-link"
              href={f.href}
              target="_blank"
              rel="noopener noreferrer"
              aria-label={`${f.name} on TikTok`}
              title={`${f.name} on TikTok`}
            >
              <TikTokGlyph />
            </a>
          </div>
        ))}

        {/* the shell prompt, which is what makes it read as a terminal */}
        <div className="term-prompt">
          <span aria-hidden>❯</span>
          <span aria-hidden>whoami</span>
          <span className="term-caret" aria-hidden />
          <span className="ml-auto text-[11px] tracking-[0.08em]">2 metas</span>
        </div>
      </div>
    </div>
  );
}
