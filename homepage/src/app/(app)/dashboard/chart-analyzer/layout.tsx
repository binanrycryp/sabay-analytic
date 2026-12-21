import { PlanGate } from "@/components/app/plan-lock";

export default function ChartAnalyzerLayout({ children }: { children: React.ReactNode }) {
  return <PlanGate feature="chart_analyzer">{children}</PlanGate>;
}
