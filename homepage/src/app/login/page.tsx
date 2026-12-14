import type { Metadata } from "next";
import { AuthScreen } from "@/components/auth/auth-screen";

export const metadata: Metadata = {
  title: "Sign in",
  description:
    "Sign in to the SABAY Analytics desk with email or your Google account to pick up today's graded cards, the terminal and the public track record.",
};

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ signed_out?: string }>;
}) {
  const params = await searchParams;
  // Sign out lands here with ?signed_out=1, so the desk can say the session
  // really ended instead of leaving the reader guessing at a bare form.
  return <AuthScreen mode="signin" signedOut={params?.signed_out === "1"} />;
}
