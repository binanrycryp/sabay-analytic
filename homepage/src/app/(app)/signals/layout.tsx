import { PlanGate } from "@/components/app/plan-lock";

/** The API refuses a locked plan; this stops the page mounting at all and shows
 *  the upgrade path instead. */
export default function SignalsLayout({ children }: { children: React.ReactNode }) {
  return <PlanGate feature="signals">{children}</PlanGate>;
}
