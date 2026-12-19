import type { Metadata } from "next";
import { LegalArticle } from "@/components/marketing/legal-article";

export const metadata: Metadata = {
  title: "Risk disclosure",
  description:
    "Leverage, delayed data and why a confidence score is not a probability of profit.",
};

const RISKS = [
  {
    title: "Leverage cuts both ways",
    body: "FX and CFDs are usually traded with leverage. A small move against a levered position can lose more than the margin you posted. Position sizing is your decision, and the platform never knows your account balance unless you enter it.",
  },
  {
    title: "Public data is delayed or partial",
    body: "Yahoo is a chart feed with no guaranteed delay; Alpaca's free plan is IEX, a minority of US volume; Twelve Data's basic plan is limited by credits. Each of these is labelled on screen. A price that is labelled delayed must not be treated as the current touch price.",
  },
  {
    title: "Futures are not spot",
    body: "The desk labels gold via COMEX front month (GC=F), oil via WTI front month (CL=F) and the Nasdaq-100 via the cash index (^NDX). A futures print carries a basis against spot, and a cash index has no tradable price at all.",
  },
  {
    title: "Confidence is rule agreement",
    body: "When the desk shows a confidence value, it is the share of configured rules that agree — not a win rate and not a probability. A 0.9 agreement score can still lose, and often does in a ranging market.",
  },
  {
    title: "Signals expire",
    body: "A plan has a validity window and an invalidation condition. If price leaves the zone, the plan is dead: it is not to be entered late, widened, or averaged into.",
  },
  {
    title: "No track record is a forecast",
    body: "Past results are computed from closed trades only and say nothing about the next one. The platform publishes its record including the losing trades; it will not publish a win-rate claim without a denominator.",
  },
  {
    title: "Technology risk",
    body: "Providers go down, sockets drop, databases can be lost. Keep your own records of anything that matters, and never rely on a single screen during a live position.",
  },
];

export default function RiskPage() {
  return (
    <LegalArticle
      index="03"
      title="Risk disclosure"
      lead="Trading can lose money faster than most people expect. This page is the short version of why, and where the platform's own limits sit."
      current="/legal/risk"
      sections={RISKS}
    >
      <div className="mt-8 overflow-hidden rounded-2xl border border-[#f0b90b]/30 bg-[#f0b90b]/[0.055] p-5 sm:p-6">
        <p className="font-mono text-[10.5px] tracking-[0.18em] text-gold-300 uppercase">
          The one-line version
        </p>
        <p className="mt-2.5 text-[15px] leading-[1.75] text-ink-200">
          Nothing on this platform is financial advice, and no output is a recommendation to buy or
          sell any instrument. If you are unsure, do not trade — talk to a licensed adviser in your
          jurisdiction.
        </p>
      </div>
    </LegalArticle>
  );
}
