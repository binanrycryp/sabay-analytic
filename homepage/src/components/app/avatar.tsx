"use client";

/**
 * The account logo, everywhere it appears.
 *
 * Priority: the **preset the user picked** on the profile page (`color/icon`
 * from the backend's `AVATAR_PRESETS`), then the **Google profile photo** of
 * the identity they signed in with, then the initials disc. A photo the user
 * cannot override would make the picker a silent no-op for Google accounts; a
 * reset (null) falls back to the Gmail photo, which is what they expect to see
 * by default. Any unreadable value degrades down that chain, so a stale
 * preference can never break the top bar.
 *
 * The preset colours are the desk's own tokens (`gold-400`, `jade-400`,
 * `bear-500`, `btc-500`) on purpose: the generated light theme remaps exactly
 * those classes, so the disc keeps its contrast when the user flips themes.
 */

import {
  Activity,
  Brain,
  CandlestickChart,
  Shield,
  TrendingUp,
  Zap,
  type LucideIcon,
} from "lucide-react";
import { cn } from "@/lib/utils";

const COLORS: Record<string, string> = {
  gold: "bg-gold-400 text-ink-950",
  jade: "bg-jade-400 text-ink-950",
  coral: "bg-bear-500 text-ink-950",
  amber: "bg-btc-500 text-ink-950",
};

const ICONS: Record<string, LucideIcon> = {
  candlestick: CandlestickChart,
  trending: TrendingUp,
  activity: Activity,
  zap: Zap,
  shield: Shield,
  brain: Brain,
};

export const DEFAULT_AVATAR_COLOR = "gold";

/** Parse a stored preset; anything unreadable falls back to gold + initials. */
export function parseAvatar(preset: string | null | undefined): { color: string; icon: string } {
  const [color, icon] = (preset ?? "").split("/");
  return {
    color: color && COLORS[color] ? color : DEFAULT_AVATAR_COLOR,
    icon: icon && ICONS[icon] ? icon : "",
  };
}

/**
 * The disc itself. `size` in px; below ~24px the icon drops for the initials,
 * because a candlestick glyph at 10px is noise, not a logo.
 *
 * The Google photo renders as a plain `<img>`: it is served by Google's own
 * CDN (`lh3.googleusercontent.com`), sized to the disc, and `referrerPolicy`
 * keeps the desk's address out of the request.
 */
export function Avatar({
  preset,
  googlePicture,
  initials,
  size = 28,
  className = "",
}: {
  preset: string | null | undefined;
  googlePicture?: string | null | undefined;
  initials: string;
  size?: number;
  className?: string;
}) {
  const parsed = parseAvatar(preset);
  // A preset only counts when both halves are real: a bare colour or a stale id
  // means "no choice made", and the Google photo (if any) gets its turn.
  const hasPreset = Boolean(preset) && parsed.icon !== "";

  if (!hasPreset && googlePicture) {
    return (
      // eslint-disable-next-line @next/next/no-img-element -- a foreign CDN photo, never in next/image
      <img
        src={googlePicture}
        alt=""
        referrerPolicy="no-referrer"
        style={{ width: size, height: size }}
        className={cn("shrink-0 rounded-full object-cover", className)}
      />
    );
  }

  const { color, icon } = parsed;
  const Icon = icon ? ICONS[icon] : null;
  const showIcon = Icon !== null && size >= 24;

  return (
    <span
      aria-hidden
      style={{ width: size, height: size }}
      className={cn(
        "grid shrink-0 place-items-center overflow-hidden rounded-full",
        COLORS[color] ?? COLORS.gold,
        className,
      )}
    >
      {showIcon && Icon ? (
        <Icon strokeWidth={2.1} style={{ width: size * 0.52, height: size * 0.52 }} />
      ) : (
        <span className="font-mono font-semibold" style={{ fontSize: Math.max(10, size * 0.42) }}>
          {initials}
        </span>
      )}
    </span>
  );
}
