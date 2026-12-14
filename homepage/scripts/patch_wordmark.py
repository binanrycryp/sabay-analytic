import io

p = "src/components/brand/logo.tsx"
s = io.open(p, encoding="utf-8").read()

old = '''export function Wordmark({
  className,
  showSectors = false,
}: {
  className?: string;
  showSectors?: boolean;
}) {
  return (
    <span className={cn("inline-flex items-baseline leading-none", className)}>
      <span className="text-[15px] leading-none font-semibold tracking-[-0.028em] text-ink-50">
        SovannaPhum
      </span>
      <span className="text-[15px] leading-none font-medium tracking-[-0.028em] text-gold-300">
        Trade
      </span>'''

new = '''export function Wordmark({
  className,
  showSectors = false,
  tone = "light",
}: {
  className?: string;
  showSectors?: boolean;
  /** "light" for dark surfaces, "ink" for the cream pages. */
  tone?: "light" | "ink";
}) {
  return (
    <span className={cn("inline-flex items-baseline leading-none", className)}>
      <span
        className={cn(
          "text-[15px] leading-none font-semibold tracking-[-0.028em]",
          tone === "ink" ? "text-[#16170f]" : "text-ink-50",
        )}
      >
        SovannaPhum
      </span>
      <span
        className={cn(
          "text-[15px] leading-none font-medium tracking-[-0.028em]",
          tone === "ink" ? "text-[#9a7429]" : "text-gold-300",
        )}
      >
        Trade
      </span>'''

assert old in s
s = s.replace(old, new)
io.open(p, "w", encoding="utf-8").write(s)
print("wordmark tone prop added")
