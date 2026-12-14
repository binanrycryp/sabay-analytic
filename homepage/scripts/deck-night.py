"""Replace deck.css's light override block with the night equivalent.

The v2 tokens are the dark originals; the later "DECK v4 — light overrides"
block repainted the whole signed-in app white. This swaps that block for one
that keeps the geometry and gives the shell the same warm-black ground the
marketing site uses.
"""

import io

PATH = "src/styles/deck.css"
MARKER = "   DECK v4 — light overrides, scoped to the app shell"

text = io.open(PATH, encoding="utf-8").read()
start = text.index("/* ============================================================================\n" + MARKER)
head = text[:start]

block = '''/* ============================================================================
   DECK v4 — the night shell
   ============================================================================

   The marketing site and the desk share one ground: warm black, one champagne
   bloom, hairlines at 9% white. Only tokens and the rules that used to hardcode
   paper are set here, so the geometry and motion of v2/v3 are untouched.
   ========================================================================== */

.deck-ground {
  --deck-0: #08090a;
  --deck-1: #0c0d0c;
  --deck-2: #101110;
  --deck-3: #15170f;

  --deck-line: rgba(238, 241, 234, 0.09);
  --deck-line-2: rgba(238, 241, 234, 0.16);
  --deck-line-3: rgba(238, 241, 234, 0.26);

  --deck-gold: #d9be86;
  --deck-gold-dim: #a4844b;
  --deck-ice: #9ec8f0;
  --deck-jade: #35c79a;
  --deck-coral: #f0656f;
  --deck-violet: #b0a0ff;
  --deck-amber: #f0b45c;

  --deck-ink-1: #f0f3ec;
  --deck-ink-2: #cbd2c6;
  --deck-ink-3: #a2ab9e;
  --deck-ink-4: #828c80;

  background:
    radial-gradient(120% 62% at 82% -10%, rgba(217, 190, 134, 0.06), transparent 62%),
    radial-gradient(80% 44% at 0% 0%, rgba(217, 190, 134, 0.03), transparent 58%),
    var(--deck-0);
}

.deck-ground::before {
  opacity: 0.22;
}

/* surfaces */
.deck-panel,
.deck-card,
.deck-heat,
.deck-tile,
.deck-well {
  border-color: var(--deck-line);
  background: var(--deck-1);
  box-shadow: inset 0 1px 0 rgba(238, 241, 234, 0.045);
}

.deck-panel {
  background: var(--deck-1);
}

.deck-card:hover,
.deck-heat:hover {
  border-color: var(--deck-line-2);
  box-shadow: inset 0 1px 0 rgba(238, 241, 234, 0.07);
}

.deck-hero {
  border-color: rgba(217, 190, 134, 0.24);
  background:
    radial-gradient(90% 120% at 88% -20%, rgba(217, 190, 134, 0.1), transparent 62%),
    linear-gradient(180deg, #10120f, #0c0d0c 240px);
  box-shadow: inset 0 1px 0 rgba(238, 241, 234, 0.06);
}

.deck-sheen::after {
  opacity: 0.35;
}

.deck-well {
  background: #0a0b0a;
}

/* chrome */
.deck-rail {
  background: #0a0b0a;
  border-right: 1px solid var(--deck-line);
}

.deck-nav-item {
  color: var(--deck-ink-3);
}

.deck-nav-item:hover {
  color: var(--deck-ink-1);
  background: rgba(238, 241, 234, 0.04);
}

.deck-nav-item.is-on {
  color: var(--deck-ink-1);
  background: rgba(217, 190, 134, 0.1);
  box-shadow: inset 0 0 0 1px rgba(217, 190, 134, 0.22);
}

.deck-nav-item.is-on .deck-nav-icon {
  background: rgba(217, 190, 134, 0.12);
  border-color: rgba(217, 190, 134, 0.3);
}

.deck-nav-icon {
  border-color: transparent;
}

.deck-nav-item:hover .deck-nav-icon {
  background: rgba(238, 241, 234, 0.05);
  border-color: var(--deck-line);
}

.deck-topbar {
  background: rgba(8, 9, 10, 0.88);
  backdrop-filter: blur(14px) saturate(120%);
  border-bottom: 1px solid var(--deck-line);
}

.deck-sym {
  color: var(--deck-ink-3);
}

.deck-sym:hover {
  color: var(--deck-ink-1);
  background: rgba(238, 241, 234, 0.04);
}

.deck-sym.is-on {
  color: var(--deck-ink-1);
  border-color: var(--deck-line-2);
  background: rgba(238, 241, 234, 0.05);
  box-shadow: none;
}

.deck-cta {
  border: 1px solid #eef1ea;
  background: #eef1ea;
  color: #0a0b0a;
  box-shadow: none;
}

.deck-cta:hover {
  filter: none;
  background: #ffffff;
  box-shadow: 0 10px 30px -18px rgba(238, 241, 234, 0.5);
  transform: translateY(-1px);
}

/* atoms */
.deck-chip {
  border-color: var(--deck-line);
  background: rgba(238, 241, 234, 0.035);
  color: var(--deck-ink-2);
}

.deck-chip.is-buy {
  border-color: rgba(53, 199, 154, 0.3);
  background: rgba(53, 199, 154, 0.1);
  color: #7fe8c4;
}

.deck-chip.is-sell {
  border-color: rgba(240, 101, 111, 0.3);
  background: rgba(240, 101, 111, 0.1);
  color: #ffa8b0;
}

.deck-chip.is-gold {
  border-color: rgba(217, 190, 134, 0.32);
  background: rgba(217, 190, 134, 0.1);
  color: #ecdab4;
}

.deck-chip.is-ice {
  border-color: rgba(158, 200, 240, 0.28);
  background: rgba(158, 200, 240, 0.09);
  color: #c2ddf5;
}

.deck-chip.is-amber {
  border-color: rgba(240, 180, 92, 0.3);
  background: rgba(240, 180, 92, 0.1);
  color: #fbd6a4;
}

.deck-label {
  color: var(--deck-ink-4);
}

.deck-metric,
.deck-num,
.deck-title {
  color: var(--deck-ink-1);
}

/* data furniture */
.deck-tape {
  background: transparent;
}

.deck-tape-label {
  color: var(--deck-ink-4);
  background: transparent;
  border-right: 1px solid var(--deck-line);
}

.deck-chart {
  background: #0a0b0a;
  box-shadow: inset 0 0 0 1px var(--deck-line);
}

.deck-gauge-track {
  stroke: rgba(238, 241, 234, 0.12);
}

.deck-ladder::before {
  background: linear-gradient(
    180deg,
    rgba(240, 101, 111, 0.55),
    rgba(240, 101, 111, 0.14) 40%,
    rgba(217, 190, 134, 0.42) 52%,
    rgba(53, 199, 154, 0.42) 84%,
    rgba(53, 199, 154, 0.14)
  );
}

.deck-heat::after {
  opacity: 0.9;
}

.skeleton {
  background: #15170f;
}

.deck-scroll::-webkit-scrollbar-thumb {
  background: rgba(238, 241, 234, 0.16);
}

/* the risk band and strip read as ink on the night ground */
.deck-riskbar-track {
  border-color: var(--deck-line);
  background: #141613;
}

.deck-riskbar-label,
.deck-riskbar-caption {
  color: var(--deck-ink-4);
}

.deck-riskbar-label .v {
  color: var(--deck-ink-1);
}

.deck-session-cell {
  background: #171918;
}

/* page footer inside the app */
.deck-ground footer {
  border-color: var(--deck-line);
}

/* Seven quotes have to fit the strip at 1440; tighter items keep the trailing
   figure whole instead of clipping its change. */
.deck-tape-track > span {
  padding-inline: 0.6rem;
}

.deck-tape {
  mask-image: linear-gradient(90deg, #000 0, #000 92%, transparent 100%);
  -webkit-mask-image: linear-gradient(90deg, #000 0, #000 92%, transparent 100%);
}

.deck-tape-track {
  padding-right: 2.5rem;
}
'''

io.open(PATH, "w", encoding="utf-8", newline="\n").write(head + block)
print("deck.css now paints the night shell")
