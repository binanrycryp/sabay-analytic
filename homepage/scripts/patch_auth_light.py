import io

p = "src/components/auth/auth-form.tsx"
s = io.open(p, encoding="utf-8").read()

# ── card shell ──────────────────────────────────────────────────────────────
s = s.replace(
    '<div className="surface-raised edge-light rounded-2xl p-5 sm:p-7">',
    '<div className="w-full max-w-[420px] rounded-2xl border border-[#16170f]/[0.10] bg-white p-5 shadow-[0_36px_90px_-70px_rgba(22,23,15,0.6)] sm:p-7">',
)

# ── ink scale: the form never used a dark surface again ─────────────────────
for old, new in [
    ("text-ink-50", "text-[#16170f]"),
    ("text-ink-100", "text-[#2b2d24]"),
    ("text-ink-200", "text-[#3f4238]"),
    ("text-ink-300", "text-[#4a4d42]"),
    ("text-ink-400", "text-[#5f6256]"),
    ("text-ink-500", "text-[#6f7264]"),
    ("text-ink-600", "text-[#8a8d80]"),
    ("hover:text-ink-300", "hover:text-[#2b2d24]"),
    ("hover:text-ink-200", "hover:text-[#16170f]"),
    ("hover:text-ink-100", "hover:text-[#16170f]"),
]:
    s = s.replace(old, new)

# ── hairlines, surfaces, dividers ───────────────────────────────────────────
s = s.replace("border-white/[0.06]", "border-[#16170f]/[0.09]")
s = s.replace("border-white/[0.07]", "border-[#16170f]/[0.10]")
s = s.replace("border-white/[0.08]", "border-[#16170f]/[0.11]")
s = s.replace("border-white/[0.09]", "border-[#16170f]/[0.12]")
s = s.replace("border-white/[0.10]", "border-[#16170f]/[0.13]")
s = s.replace("border-white/20", "border-[#16170f]/25")
s = s.replace("decoration-white/15", "decoration-[#16170f]/20")
s = s.replace("decoration-white/20", "decoration-[#16170f]/25")

s = s.replace("bg-black/30", "bg-white")
s = s.replace("bg-black/25", "bg-[#f7f6f1]")
s = s.replace("bg-black/40", "bg-white")
s = s.replace("bg-black/45", "bg-white")
s = s.replace("bg-white/[0.075]", "bg-white")
s = s.replace("bg-white/[0.03]", "bg-[#f7f6f1]")
s = s.replace("bg-white/[0.06]", "bg-[#16170f]/[0.05]")
s = s.replace("bg-white/[0.09]", "bg-[#16170f]/[0.10]")

# ── status tints, on paper this time ───────────────────────────────────────
s = s.replace("border-bear-500/25 bg-bear-500/[0.07]", "border-[#a8363f]/25 bg-[#a8363f]/[0.05]")
s = s.replace("text-bear-400", "text-[#a8363f]")
s = s.replace("text-bear-200", "text-[#8f2f36]")
s = s.replace("border-gold-400/25 bg-gold-400/[0.06]", "border-[#9a7429]/25 bg-[#9a7429]/[0.06]")
s = s.replace("text-gold-200", "text-[#7c5c1f]")
s = s.replace("text-warn-400", "text-[#b07c1d]")

# ── actions ────────────────────────────────────────────────────────────────
s = s.replace(
    '''            google === "ready"
              ? "bg-white text-[#1f2328] shadow-[0_1px_0_rgba(255,255,255,0.7)_inset,0_10px_24px_-18px_rgba(255,255,255,0.9)] hover:bg-[#f6f7f8] active:translate-y-px"
              : "cursor-not-allowed border border-[#16170f]/[0.13] bg-[#f7f6f1] text-[#6f7264]",''',
    '''            google === "ready"
              ? "border border-[#16170f]/[0.14] bg-white text-[#1f2328] shadow-[0_10px_24px_-20px_rgba(22,23,15,0.5)] hover:bg-[#f7f6f1] active:translate-y-px"
              : "cursor-not-allowed border border-[#16170f]/[0.10] bg-[#f7f6f1] text-[#8a8d80]",''',
)

s = s.replace(
    'className="group mt-1 flex h-11 w-full items-center justify-center gap-2 rounded-[10px] bg-gold-400 px-4 text-[13px] font-semibold text-[#161208] shadow-[inset_0_1px_0_rgba(255,255,255,0.45),0_12px_26px_-16px_rgba(217,190,134,0.75)] transition-all duration-200 hover:bg-gold-300 active:translate-y-px disabled:opacity-60"',
    'className="group mt-1 flex h-11 w-full items-center justify-center gap-2 rounded-[10px] bg-[#16170f] px-4 text-[13px] font-semibold text-[#fbfaf6] shadow-[0_14px_30px_-22px_rgba(22,23,15,0.9)] transition-all duration-200 hover:bg-[#2b2d24] active:translate-y-px disabled:opacity-60"',
)

# the logo lockup sits on cream now
s = s.replace("<Wordmark />", '<Wordmark tone="ink" />')

io.open(p, "w", encoding="utf-8").write(s)
print("auth form repainted for the cream theme")
