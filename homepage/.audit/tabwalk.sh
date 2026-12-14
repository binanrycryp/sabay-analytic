#!/bin/bash
# Walk the real tab order and check every stop paints a focus ring.
#
#   ./audit/tabwalk.sh <base-url> <session> <route> [count]
#
# Needs the page focused first: a click inside the document, otherwise Chrome
# leaves activeElement on <body> and synthetic Tab does nothing.
set -u
BASE="${1:-http://localhost:3100}"
SESSION="${2:-sabay-audit}"
ROUTE="${3:-/settings}"
COUNT="${4:-20}"
HERE="$(cd "$(dirname "$0")" && pwd)"
S="npx -y agent-browser@0.45.0 --session $SESSION"

$S open "$BASE$ROUTE" >/dev/null 2>&1
sleep 2
$S find role button click --name "Switch theme" >/dev/null 2>&1   # focuses the document, then we re-tab

cat > "$HERE/_tab.js" <<'JS'
(function(){
  var el=document.activeElement;
  if(!el||el===document.body) return JSON.stringify({none:true});
  var cs=getComputedStyle(el);
  var ring=(cs.outlineStyle!=='none'&&parseFloat(cs.outlineWidth)>=1)||cs.boxShadow!=='none';
  return JSON.stringify({
    t:(el.getAttribute('aria-label')||el.textContent||el.placeholder||el.tagName).trim().slice(0,30),
    tag:el.tagName, ring:ring, o:cs.outlineStyle+' '+cs.outlineWidth
  });
})()
JS

: > "$HERE/_tabout.txt"
for i in $(seq 1 "$COUNT"); do
  $S press Tab >/dev/null 2>&1
  sleep 0.12
  cat "$HERE/_tab.js" | $S eval --stdin 2>/dev/null >> "$HERE/_tabout.txt"
done

python - "$HERE/_tabout.txt" <<'PY'
import json, sys
seen, bad, order = set(), [], []
for raw in open(sys.argv[1], encoding="utf-8", errors="ignore"):
    raw = raw.strip()
    if not raw:
        continue
    try:
        inner = json.loads(raw)
        d = json.loads(inner) if isinstance(inner, str) else inner
    except Exception:
        continue
    if not isinstance(d, dict) or d.get("none") or "t" not in d:
        continue
    order.append(d["t"])
    key = d["t"]
    if key in seen:
        continue
    seen.add(key)
    if not d.get("ring"):
        bad.append(d)
print("focus stops:", len(order), "| distinct:", len(seen), "| without ring:", len(bad))
print("order:", " → ".join(order[:12]))
for b in bad[:6]:
    print("  NO RING:", b["tag"], b["t"], "|", b["o"])
PY
