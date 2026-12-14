"use client";

import { cva, type VariantProps } from "class-variance-authority";
import Link from "next/link";
import { forwardRef } from "react";
import { cn } from "@/lib/utils";

/**
 * Buttons — quiet surfaces, one clear action.
 *
 * The primary is warm ivory on graphite (not a neon gradient); depth comes from
 * a single inset highlight and a short shadow. Everything else steps back.
 */
const buttonVariants = cva(
  [
    "group relative inline-flex items-center justify-center gap-2 whitespace-nowrap",
    "font-medium transition-all duration-200 ease-[cubic-bezier(0.22,1,0.36,1)]",
    "disabled:pointer-events-none disabled:opacity-40",
    "active:translate-y-px",
  ].join(" "),
  {
    variants: {
      variant: {
        primary: [
          "bg-ink-50 text-ink-950",
          "shadow-[0_1px_0_0_rgba(255,255,255,0.55)_inset,0_8px_22px_-14px_rgba(248,249,245,0.5)]",
          "hover:bg-white",
        ].join(" "),
        accent: [
          "bg-gold-400 text-[#1a1d23]",
          "shadow-[0_1px_0_0_rgba(255,255,255,0.35)_inset,0_10px_24px_-14px_rgba(240,185,11,0.6)]",
          "hover:bg-gold-300",
        ].join(" "),
        secondary: [
          "border border-white/[0.11] bg-white/[0.035] text-ink-100",
          "shadow-[0_1px_0_0_rgba(255,255,255,0.05)_inset]",
          "hover:border-white/[0.18] hover:bg-white/[0.06]",
        ].join(" "),
        ghost: "text-ink-300 hover:bg-white/[0.05] hover:text-ink-50",
        outline:
          "border border-white/[0.14] text-ink-100 hover:border-white/[0.26] hover:bg-white/[0.03]",
        danger:
          "border border-bear-500/30 bg-bear-500/[0.09] text-bear-300 hover:bg-bear-500/[0.16]",
      },
      size: {
        sm: "h-8 rounded-[7px] px-3 text-[13px]",
        md: "h-9.5 rounded-[8px] px-4 text-[14px]",
        lg: "h-11 rounded-[9px] px-5 text-[15px]",
        icon: "h-9 w-9 rounded-[8px]",
      },
    },
    defaultVariants: { variant: "primary", size: "md" },
  },
);

type Props = React.ButtonHTMLAttributes<HTMLButtonElement> &
  VariantProps<typeof buttonVariants> & { href?: string };

export const Button = forwardRef<HTMLButtonElement, Props>(function Button(
  { className, variant, size, href, children, ...props },
  ref,
) {
  const cls = cn(buttonVariants({ variant, size }), className);

  if (href) {
    return (
      <Link href={href} className={cls}>
        {children}
      </Link>
    );
  }

  return (
    <button ref={ref} className={cls} {...props}>
      {children}
    </button>
  );
});
