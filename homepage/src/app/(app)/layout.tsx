import type { Metadata } from "next";
import { DeskShell } from "@/components/app/shell";

export const metadata: Metadata = {
  title: "Desk",
  description: "SABAY-style trading desk: cards, plans, alerts and the audit trail behind them.",
};

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <DeskShell>{children}</DeskShell>
  );
}
