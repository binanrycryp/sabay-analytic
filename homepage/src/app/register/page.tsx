import type { Metadata } from "next";
import { AuthScreen } from "@/components/auth/auth-screen";

export const metadata: Metadata = {
  title: "Create your account",
  description:
    "Open a free SABAY Analytics desk account with email or Google: one graded signal a day, 50 AI credits and the full public track record.",
};

/**
 * The same screen as `/login` with the sign-up tab open. The marketing footer
 * and pricing cards already link here, and a trader who arrived from "Create a
 * free account" should not land on a sign-in tab.
 */
export default function RegisterPage() {
  return <AuthScreen mode="signup" />;
}
