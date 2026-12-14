import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: "Terms of use",
  description: "What the platform is, what it is not, and the terms of a subscription.",
};

const CLAUSES = [
  {
    title: "1. What you are buying",
    body: "A software subscription that computes market analysis from public and licensed data and shows the result. It is not a brokerage, not an investment adviser, not a fund, and not a signal-copying service. Nothing on the platform is personalised advice.",
  },
  {
    title: "2. No execution",
    body: "The platform has no broker connection and cannot place, modify or close an order. Any trade you take is placed by you, at your broker, under that broker's terms.",
  },
  {
    title: "3. Data is not guaranteed",
    body: "Market data comes from third-party providers and can be delayed, interrupted, revised or wrong. Each screen shows the source and its status, and you agree not to treat a value as authoritative when the platform labels it delayed, stale or unavailable.",
  },
  {
    title: "4. Plans and limits",
    body: "Free, Plus and Pro differ in signal volume, analyzer reads and archive length. Limits are enforced by the API and are shown in your account. Attempting to bypass a limit is a breach of these terms.",
  },
  {
    title: "5. Your account",
    body: "You are responsible for keeping your password private. One account per person. We may suspend an account that attacks the service, scrapes it, or resells its output.",
  },
  {
    title: "6. Availability",
    body: "The service is provided as-is. We aim for high availability but do not promise a specific uptime, latency or uninterrupted access, and a provider outage is not a service credit event.",
  },
  {
    title: "7. Liability",
    body: "To the extent the law allows, we are not liable for trading losses, lost profit or indirect damages. Your remedy for a defective month is a refund of that month's subscription.",
  },
  {
    title: "8. Changes",
    body: "Material changes to these terms are announced in the app before they take effect. Continued use after the effective date is acceptance.",
  },
];

export default function TermsPage() {
  return (
    <div className="mx-auto max-w-3xl px-5 py-16 sm:px-8">
      <p className="font-mono text-[12px] tracking-[0.2em] text-white/45 uppercase">Legal</p>
      <h1 className="mt-3 font-display text-3xl font-bold text-white sm:text-4xl">Terms of use</h1>
      <p className="mt-3 text-[14px] text-white/45">Last updated: this release.</p>

      <div className="mt-10 space-y-8">
        {CLAUSES.map((clause) => (
          <section key={clause.title}>
            <h2 className="text-[16px] font-semibold text-white/90">{clause.title}</h2>
            <p className="mt-2 text-[15px] leading-relaxed text-white/65">{clause.body}</p>
          </section>
        ))}
      </div>

      <p className="mt-12 text-[14px] text-white/45">
        See also{" "}
        <Link href="/legal/risk" className="underline decoration-white/25 hover:text-white/70">
          the risk disclosure
        </Link>{" "}
        and{" "}
        <Link href="/legal/privacy" className="underline decoration-white/25 hover:text-white/70">
          privacy
        </Link>
        .
      </p>
    </div>
  );
}
