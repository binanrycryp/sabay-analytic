import s from "@/components/festive/festive.module.css";

/**
 * Santa's sleigh crossing the hero sky on a slow loop.
 *
 * One silhouette drawn with currentColor: soft white on the dark hero, soft ink
 * on the cream theme. It sits behind the copy (z-2; content is z-10), never
 * takes pointer events, and is removed entirely under prefers-reduced-motion.
 */
export function SantaSleigh() {
  return (
    <div aria-hidden data-winter-item className={s.sleigh}>
      <svg
        viewBox="0 0 300 84"
        focusable="false"
        fill="none"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        {/* sleigh: runner, struts, seat and the curled back */}
        <path d="M2 62 C22 63.5 45 62 66 55.5 C74 52.5 73 44.5 65.5 45.5" strokeWidth="2.6" />
        <path d="M17 58 L21 47 M46 57.5 L48 45" strokeWidth="2" />
        <path
          d="M10 45 C16 45 18 35 28 32 L58 34 C54 42 50 49 36 51 L14 51 C10 51 8 47.5 10 45 Z"
          fill="currentColor"
          stroke="none"
        />
        <path
          d="M11 45 C3 41 5 28 16 26 C20.5 25 22.5 28.5 19.5 30.5 C17 32 14 31 14 28.5"
          strokeWidth="2.6"
        />
        {/* the sack behind Santa */}
        <path
          d="M13 30 C13 19 22 13 31 16.5 C36 19.5 35.5 28 29 32 Z"
          fill="currentColor"
          stroke="none"
        />
        {/* Santa seated, hat and pom-pom */}
        <path
          d="M30 34 C31.5 24 40 20 46.5 23.5 C51 26.5 50.5 34 46 38.5 L33 38.5 Z"
          fill="currentColor"
          stroke="none"
        />
        <circle cx="43" cy="16.5" r="6" fill="currentColor" stroke="none" />
        <path
          d="M36.5 14 C39 6.5 48 3.6 53.5 5.6 C50.5 8 47.2 11.4 47.4 16.6 Z"
          fill="currentColor"
          stroke="none"
        />
        <circle cx="54" cy="5.4" r="2.1" fill="currentColor" stroke="none" />

        {/* reins to the team */}
        <path d="M47 27 Q118 10 170 28" strokeWidth="1.4" opacity="0.7" />
        <path d="M174 32 Q214 18 250 26" strokeWidth="1.4" opacity="0.7" />

        <Reindeer transform="translate(120 14) scale(0.82)" />
        <Reindeer transform="translate(192 8) scale(0.95)" />

        {/* stardust ahead of the team */}
        <g fill="currentColor" stroke="none" opacity="0.7">
          <circle cx="274" cy="16" r="1.1" />
          <circle cx="287" cy="30" r="0.8" />
          <circle cx="268" cy="44" r="0.7" />
          <circle cx="294" cy="10" r="0.6" />
        </g>
      </svg>
    </div>
  );
}

/** One leaping reindeer, facing right, drawn in a 80 x 60 local box. */
function Reindeer({ transform }: { transform: string }) {
  return (
    <g transform={transform}>
      {/* hind legs stretched back, front legs reaching ahead */}
      <path d="M22 31 L6 43 L1 49 M27 33 L12 47 L9 55" strokeWidth="2.4" />
      <path d="M45 32 L59 42 L67 47 M50 30 L64 37 L77 40" strokeWidth="2.4" />
      <path d="M17 29 L10 25" strokeWidth="2.2" />
      {/* body, neck, head and ear */}
      <path
        d="M15 30 C19 20 35 17 49 21 C54 23 56 30 51 35 C43 40 26 40 18 36 C14 34 13 32 15 30 Z"
        fill="currentColor"
        stroke="none"
      />
      <path
        d="M45 25 C49 17 55 10 62 8 C68 6.2 74.5 9 74.5 13.6 C74.5 17.6 70.5 19.6 65.5 19.6 C61.5 19.6 58 20.8 55 25.2 Z"
        fill="currentColor"
        stroke="none"
      />
      <path d="M62 8 L64.5 2.4 L68 7.4 Z" fill="currentColor" stroke="none" />
      {/* antlers */}
      <path
        d="M63.5 8 C61 3.6 57 1.6 53 1.4 M59.5 4.2 C57 2.6 54.8 2.4 52 3"
        strokeWidth="1.8"
      />
      <path
        d="M65 8 C67 3.8 70.6 1.8 75 1.6 M69 4.4 C71.4 2.8 73.6 2.6 76.4 3.2"
        strokeWidth="1.8"
      />
    </g>
  );
}
