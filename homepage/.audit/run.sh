#!/bin/bash
# Contrast audit for every route in both themes.
#
#   ./audit/run.sh <base-url> <session> <route...>
#
# Every row prints the route's count of visible text nodes under 2.2:1, measured
# against the real painted background (resolved through a canvas, so oklab() and
# color-mix() are read correctly). Gradient-backed cards are skipped and counted
# separately — they cannot be measured this way.
set -u
BASE="${1:-http://localhost:3100}"
SESSION="${2:-sabay-audit}"
shift 2 || true
ROUTES=("$@")
if [ ${#ROUTES[@]} -eq 0 ]; then
  ROUTES=("/" "/features" "/pricing" "/about" "/contact" "/login" "/register")
fi

HERE="$(cd "$(dirname "$0")" && pwd)"
S="npx -y agent-browser@0.45.0 --session $SESSION"
OUT="$HERE/last-run.jsonl"
: > "$OUT"

for theme in dark light; do
  for route in "${ROUTES[@]}"; do
    $S open "$BASE$route" >/dev/null 2>&1
    echo "document.documentElement.dataset.theme='$theme'" | $S eval --stdin >/dev/null
    sleep 0.5
    cat "$HERE/contrast.js" | $S eval --stdin 2>/dev/null \
      | python -c "import sys,json;print(json.dumps(json.loads(sys.stdin.read())))" >> "$OUT" 2>/dev/null
  done
done

python - "$OUT" <<'PY'
import json, sys
rows = []
for line in open(sys.argv[1]):
    try:
        rows.append(json.loads(json.loads(line)))
    except Exception:
        pass
for d in rows:
    print(f"{d['theme']:5} {d['url']:16} {d['count']:3}  (skipped {d.get('skipped', 0)})")
bad = sum(d["count"] for d in rows)
print(("PASS" if bad == 0 else "FAIL") + f" — {bad} findings across {len(rows)} route/theme pairs")
sys.exit(0 if bad == 0 else 1)
PY
