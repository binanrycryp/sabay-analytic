import { cn } from "@/lib/utils";

/**
 * A wrapped gift — frost-blue line icon, drawn to match the cold winter layer.
 * Used only where something is actually given: the free plan, the yearly
 * offer and the sign-up tab. Soft ice fills keep it legible on the dark panels
 * and on the paper theme alike.
 */
export function GiftIcon({ className }: { className?: string }) {
  const line = "#c9a253";
  const bright = "#f7e8c6";
  return (
    <svg viewBox="0 0 24 24" aria-hidden focusable="false" className={cn("shrink-0", className)}>
      {/* box and lid, softly iced */}
      <rect x="3.9" y="10.2" width="16.2" height="9.6" rx="2" fill="#ecd4a0" fillOpacity="0.16" stroke={line} strokeWidth="1.5" />
      <rect x="3" y="7.2" width="18" height="3.9" rx="1.4" fill="#f3e0b4" fillOpacity="0.24" stroke={line} strokeWidth="1.5" />
      {/* ribbon */}
      <path d="M12 7.4v12.2" stroke={bright} strokeWidth="1.7" strokeLinecap="round" />
      {/* bow loops */}
      <path
        d="M12 7.3C10.4 4.4 6.9 3.5 5.9 5.5 5 7.4 8.4 8.2 12 7.3Z"
        fill="none"
        stroke={bright}
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
      <path
        d="M12 7.3c1.6-2.9 5.1-3.8 6.1-1.8.9 1.9-2.5 2.7-6.1 1.8Z"
        fill="none"
        stroke={bright}
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
      <circle cx="12" cy="7.3" r="1.35" fill={bright} />
    </svg>
  );
}
