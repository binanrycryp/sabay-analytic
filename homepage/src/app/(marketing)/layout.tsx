import { SiteFooter } from "@/components/marketing/site-footer";
import { SiteHeader } from "@/components/marketing/site-header";
import { MarketingLights } from "@/components/marketing/marketing-lights";

export default function MarketingLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col">
      <SiteHeader />
      <main className="flex-1 pt-16">
        <MarketingLights />
        {children}
      </main>
      <SiteFooter />
    </div>
  );
}
