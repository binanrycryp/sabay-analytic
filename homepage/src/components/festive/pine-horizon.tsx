import { cn } from "@/lib/utils";
import s from "@/components/festive/festive.module.css";

/**
 * A cold snow-covered fir treeline for the foot of the footer and the 404
 * page.
 *
 * Two hand-tuned photographic cut-outs of a real snow-laden fir forest: one
 * shot in cold daylight for the paper theme, one at blue hour for the dark
 * theme. Each is a transparent WebP strip whose base fades into the page, so
 * the forest rises straight out of the footer instead of sitting on it.
 */
export function PineHorizon({ className }: { className?: string }) {
  return (
    <div aria-hidden data-winter-item className={cn(s.forest, className)}>
      {/* Two painted layers; the hidden theme is display:none so its file is
          never fetched until the theme actually switches. */}
      <span className={cn(s.forestImg, s.forestLight)} />
      <span className={cn(s.forestImg, s.forestDark)} />
      {/* slow drifting mist and a cold sweep of light across the trees */}
      <span className={s.forestGlow} />
      <span className={s.forestFog} />
    </div>
  );
}
