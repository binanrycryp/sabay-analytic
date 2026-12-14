export const MARKETING_NAV = [
  { label: "Product", href: "/features" },
  { label: "Pricing", href: "/pricing" },
  { label: "About", href: "/about" },
  { label: "Contact", href: "/contact" },
] as const;

export const PLATFORM_NAV = [
  { label: "Overview", href: "/dashboard", icon: "LayoutDashboard" },
  { label: "Terminal", href: "/terminal", icon: "CandlestickChart" },
  { label: "Chart Analyzer", href: "/chart-analyzer", icon: "ScanLine" },
  { label: "Signals", href: "/signals", icon: "Zap" },
  { label: "Alerts", href: "/alerts", icon: "Bell" },
  { label: "News", href: "/news", icon: "Newspaper" },
] as const;

export const ACCOUNT_NAV = [
  { label: "Profile", href: "/account/profile" },
  { label: "Subscription", href: "/account/subscription" },
  { label: "Billing", href: "/account/billing" },
  { label: "Settings", href: "/account/settings" },
] as const;
