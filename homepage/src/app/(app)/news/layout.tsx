import { PlanGate } from "@/components/app/plan-lock";

export default function NewsLayout({ children }: { children: React.ReactNode }) {
  return <PlanGate feature="news">{children}</PlanGate>;
}
