# SPT Desk — Figma rebuild handoff (2026-12-13)

## Goal
Rebuild all 13 desk modules (dashboard, terminal, signals, news, news-signals,
chart-analyzer, my-trades, subscription, alerts, backtest, settings, workspace,
admin) as high-fidelity Figma frames, using ui-ux-pro-max guidance fused with
the app's own brand.

## State
- Figma file created: "SPT Desk Redesign"
  key QC91635XsmljlQ55dcktxg
  https://www.figma.com/design/QC91635XsmljlQ55dcktxg
- MCP session id (reuse): f53a35c3-7eb3-4cd0-85ba-1081fa345072
- Plan: Starter (team::1698344219646434336) — MCP limit 20 tool calls/MONTH.
  Limit reached → BLOCKED until the plan's monthly cycle resets
  (check: Figma Home → "What's included" tab → Usage tab), or user upgrades
  to Professional (Full seat = 200 calls/day).
- File contents right now: TWO partial "Design System" pages from two failed
  use_figma runs. On resume: DELETE all pages named "Design System" first.

## Design decisions (approved direction)
- Keep the app's own brand (from homepage/src/styles/globals.css @theme):
  ink ramp #08090a→#f8f9f5, gold accent #d9be86, jade bull #5ad9b2,
  bear #ff8e97, warn #f7c98a, info #8fb3e8, violet #b0a0ff, btc #f9ab4b.
- ui-ux-pro-max output: dark terminal style, density 8/10 (8px rhythm),
  Fira-style mono for data — implemented with Inter + JetBrains Mono.
- Components: Panel (14r, ink-850, 1px ink-700 border), Badge (999r pill,
  color at 14% bg), Stat (26 Semi Bold value + mono uppercase label),
  Meter (6px pill bar, gold fill), Buttons (gold primary / outline secondary),
  Sidebar nav items, mono table rows.
- Page 1 "Design System": color ramps, type specimen, component sheet.
- Page 2 "Desk Screens": 1440x900 frames per module — sidebar nav + topbar +
  module body with realistic placeholder data (clearly fake numbers).

## Build recipes (Plugin API pitfalls already hit)
- Font: load Inter Regular/Medium/Semi Bold/Bold + JetBrains Mono
  Regular/Medium BEFORE setCharacters; "Semi Bold" with a space.
- fontSize must be a number (a "13" string failed validation).
- badge() bgHex defaults to the label color at 14% opacity.
- Helper prelude used: hex()->rgb, S(hex,o), txt(), frame(), monoLabel(),
  badge(), panel(); root frame 1600w with 64 padding; screens as separate
  top-level frames at y offsets 0, 980, 1960...

## Resume steps
1. use_figma: remove stale "Design System" pages, rebuild design system
   (script saved in conversation; rewrite from the recipe above).
2. Build screens one use_figma call per 1-2 frames to stay under 50k chars.
3. Verify with get_screenshot (costs calls — budget ~4 for the whole batch).
4. Save a file version via save_file_version when done.
