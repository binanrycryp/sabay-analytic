import type { Metadata } from "next";
import { DeskShell } from "@/components/app/shell";
import { WinterScene } from "@/components/festive/winter-scene";
import "@/components/festive/winter-desk.css";

export const metadata: Metadata = {
  title: "Desk",
  description: "SABAY-style trading desk: cards, plans, alerts and the audit trail behind them.",
};

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <DeskShell>{children}</DeskShell>
      {/* the winter night behind the desk chrome — gutters and edges only */}
      <WinterScene />
    </>
  );
}
