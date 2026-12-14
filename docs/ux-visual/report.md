# UX Visual Review — Marketing Pages (Dec 13)

Scope: public marketing surfaces of the SovannaPhumTrade homepage app
(`/`, `/pricing`, `/features`, `/about`, `/contact`, `/legal/*`), audited at
1440x900 and 390x844 against the running production build. Desk pages
(require sign-in) were not audited this pass.

## What was audited

- Full-page and viewport screenshots per page (`pages/<slug>/shots/`)
- Vision-model critique of home (hero + full), features, about, contact, pricing
- DOM measurements: horizontal overflow, table clipping, leaked text, mailto links
- Live console/network check (only expected 401s from `/api/desk/me` when signed out)

## Findings and fixes (all implemented and verified live)

| # | Sev | Page | Problem | Fix | Verified |
|---|-----|------|---------|-----|----------|
| 1 | P1 | `/` pricing section + `/pricing` | Raw JS comments written bare in JSX rendered as visible text inside every plan card ("// A plan is a top-level section…") — 4x on home, 4x on /pricing | `src/components/marketing/pricing-cards.tsx` — comments wrapped in `{/* */}` | Served HTML contains 0 occurrences; screenshots show clean cards |
| 2 | P2 | `/features` | Broken copy: "No invented prices when a provider fails — the cell reads — instead." | Copy rewritten to "…the cell says so instead." | DOM text confirms |
| 3 | P2 | `/contact` | The three mailboxes rendered as plain text — not clickable, no primary action | Each email is now a `mailto:` link with hover underline and visible focus ring | 3 mailto links present in DOM |

## Checked and found fine (no change)

- Mobile 390px horizontal overflow: `scrollWidth` reads 408px but `overflow-x: clip`
  on body means the user cannot scroll sideways (scrollX stays 0). False positive.
- Pricing comparison table on mobile: wrapped in `overflow-x: auto`, scrollable.
- CTA band stat zeros in full-page captures: CountUp animation mid-state, values are
  3 / 18 / 0 / 100 in code.
- "Missing" tables/cards in full-page captures: scroll-reveal animations not
  triggered during capture; live scroll shows them rendered.
- Dark/light theming: dark is default (`color-scheme: dark`), light theme is a
  generated `[data-theme="light"]` layer — both render correctly.
- Footer, FAQ, badges, card alignment at 1440px: clean per vision + DOM checks.

## Deferred observations (not fixed, judgment calls)

- `/about` is deliberately sparse (editorial manifesto). Could add a visual anchor
  (product screenshot, team, metrics) if a richer About is wanted.
- `/features` 2x2 list grid is lopsided (Analysis engines has 7 bullets vs 4);
  headings share baselines so it reads as intentional density, not breakage.
- Nav CTA says "Start free", hero says "Create free account" — common pattern, left as is.

## Artifacts

- Screenshots: `docs/ux-visual/pages/<slug>/shots/`
- After-fix evidence: `pages/pricing/shots/1440x900-after-full2.png` (desktop, clean)
