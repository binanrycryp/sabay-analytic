import { PlanGate } from "@/components/app/plan-lock";

export default function BacktestLayout({ children }: { children: React.ReactNode }) {
  return <PlanGate feature="backtest">{children}</PlanGate>;
}
