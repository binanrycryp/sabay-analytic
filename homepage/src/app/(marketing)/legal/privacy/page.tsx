import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: "Privacy",
  description: "What is stored about you, where it lives, and how to have it deleted.",
};

const ITEMS = [
  {
    title: "What is stored",
    body: "Your name, email address, a password hash (never the password itself), your plan and usage counters, the cards and signals the desk produced for you, your alerts and chat messages, and a session cookie identifier while you are signed in.",
  },
  {
    title: "Where it lives",
    body: "In the platform's own database on the machine that runs it. There is no third-party analytics script, no advertising pixel and no data broker in the path.",
  },
  {
    title: "Third parties",
    body: "Two kinds of outbound calls exist: market-data providers (to read prices) and language-model providers (only when you run an AI analysis). They receive the symbol and the computed evidence — never your email or your identity.",
  },
  {
    title: "Cookies",
    body: "One first-party session cookie, HttpOnly, used to keep you signed in. No tracking cookies.",
  },
  {
    title: "Retention",
    body: "Cards, signals and trades stay so the record can be audited. Chat threads stay until you delete them. Deleting your account removes the rows that belong to you.",
  },
  {
    title: "Your controls",
    body: "Ask support@sabay-analytics.app to export or delete your data. A deletion request is honoured within 30 days, except where a record must be kept for billing.",
  },
];

export default function PrivacyPage() {
  return (
    <div className="mx-auto max-w-3xl px-5 py-16 sm:px-8">
      <p className="font-mono text-[12px] tracking-[0.2em] text-white/45 uppercase">Legal</p>
      <h1 className="mt-3 font-display text-3xl font-bold text-white sm:text-4xl">Privacy</h1>
      <p className="mt-3 text-[14px] text-white/45">Last updated: this release.</p>

      <div className="mt-10 space-y-8">
        {ITEMS.map((item) => (
          <section key={item.title}>
            <h2 className="text-[16px] font-semibold text-white/90">{item.title}</h2>
            <p className="mt-2 text-[15px] leading-relaxed text-white/65">{item.body}</p>
          </section>
        ))}
      </div>

      <p className="mt-12 text-[14px] text-white/45">
        Questions about any of this go to{" "}
        <Link href="/contact" className="underline decoration-white/25 hover:text-white/70">
          the contact page
        </Link>
        .
      </p>
    </div>
  );
}
