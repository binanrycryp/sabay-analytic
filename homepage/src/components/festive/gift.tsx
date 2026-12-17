import { cn } from "@/lib/utils";

/**
 * A wrapped gift — red box, gold ribbon and bow. Context only: the free plan
 * and the yearly "two months free" note, where something is actually given.
 */
export function GiftIcon({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden focusable="false" className={cn("shrink-0", className)}>
      {/* bow loops */}
      <path
        d="M12 7.6C10.2 4.4 6.3 3.4 5.2 5.6 4.2 7.7 8 8.6 12 7.6Z"
        fill="none"
        stroke="#f2c14e"
        strokeWidth="1.7"
        strokeLinejoin="round"
      />
      <path
        d="M12 7.6C13.8 4.4 17.7 3.4 18.8 5.6 19.8 7.7 16 8.6 12 7.6Z"
        fill="none"
        stroke="#f2c14e"
        strokeWidth="1.7"
        strokeLinejoin="round"
      />
      {/* box and lid */}
      <rect x="3.4" y="10.2" width="17.2" height="10.6" rx="1.8" fill="#c92736" />
      <rect x="2.6" y="7.8" width="18.8" height="3.9" rx="1.4" fill="#e0424f" />
      {/* ribbon and knot */}
      <rect x="10.6" y="7.8" width="2.8" height="13" fill="#f2c14e" />
      <circle cx="12" cy="7.6" r="1.5" fill="#f2c14e" />
    </svg>
  );
}
