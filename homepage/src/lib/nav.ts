export const MARKETING_NAV = [
  { label: "Product", href: "/features" },
  { label: "Pricing", href: "/pricing" },
  { label: "About", href: "/about" },
  { label: "Contact", href: "/contact" },
] as const;

export const PLATFORM_NAV = [
  { label: "Overview", href: "/dashboard", icon: "LayoutDashboard" },
  { label: "Terminal", href: "/dashboard/terminal", icon: "CandlestickChart" },
  { label: "Chart Analyzer", href: "/dashboard/chart-analyzer", icon: "ScanLine" },
  { label: "Signals", href: "/dashboard/signals", icon: "Zap" },
  { label: "Alerts", href: "/dashboard/alerts", icon: "Bell" },
  { label: "News", href: "/dashboard/news", icon: "Newspaper" },
] as const;

export const ACCOUNT_NAV = [
  { label: "Profile", href: "/dashboard/profile" },
  { label: "Subscription", href: "/dashboard/subscription" },
  { label: "Settings", href: "/dashboard/settings" },
] as const;
