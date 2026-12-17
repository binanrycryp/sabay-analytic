import { cn } from "@/lib/utils";

/**
 * A holly sprig: two leaves and three berries. Used inline wherever the desk
 * says "happy holidays" — the seasonal mark that replaces a generic snowflake.
 */
export function Holly({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 22" aria-hidden focusable="false" className={cn("shrink-0", className)}>
      {/* back leaf */}
      <path d="M11.8 12.2C8.6 12 4.4 9.3 2.6 4.4 7 4 11.4 6.5 13.2 11.2Z" fill="#2f8a58" />
      <path
        d="M4.6 5.4C7.4 6.6 10 8.8 11.6 11.4"
        fill="none"
        stroke="#54b983"
        strokeWidth="0.7"
        strokeLinecap="round"
        opacity="0.8"
      />
      {/* front leaf */}
      <path d="M12.2 12.2C15.4 12 19.6 9.3 21.4 4.4 17 4 12.6 6.5 10.8 11.2Z" fill="#3a9c66" />
      <path
        d="M19.4 5.4C16.6 6.6 14 8.8 12.4 11.4"
        fill="none"
        stroke="#6ecb97"
        strokeWidth="0.7"
        strokeLinecap="round"
        opacity="0.8"
      />
      {/* berries */}
      <circle cx="12" cy="14.2" r="2.5" fill="#d6343f" />
      <circle cx="9.2" cy="18" r="2.1" fill="#c22b36" />
      <circle cx="14.8" cy="18" r="2.1" fill="#c22b36" />
      <circle cx="11.2" cy="13.4" r="0.7" fill="#ff8d95" opacity="0.8" />
      <circle cx="8.5" cy="17.2" r="0.6" fill="#ff8d95" opacity="0.7" />
      <circle cx="14.1" cy="17.2" r="0.6" fill="#ff8d95" opacity="0.7" />
    </svg>
  );
}
