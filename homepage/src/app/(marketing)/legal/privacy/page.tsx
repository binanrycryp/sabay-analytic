import type { Metadata } from "next";
import { LegalArticle } from "@/components/marketing/legal-article";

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
    <LegalArticle
      index="02"
      title="Privacy"
      lead="What is stored about you, where it lives, and how to have it deleted."
      current="/legal/privacy"
      sections={ITEMS}
    />
  );
}
