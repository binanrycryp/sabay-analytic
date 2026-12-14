#!/bin/bash
# Reachable horizontal overflow check.
#
#   ./audit/overflow.sh <base-url> <session> <route...>
#
# `body { overflow-x: clip }` means document.scrollWidth can exceed the viewport
# while the page still cannot be scrolled sideways. That is not a defect, so this
# test asks the only question that matters: can the page be scrolled right?
set -u
BASE="${1:-http://localhost:3100}"
SESSION="${2:-sabay-audit}"
shift 2 || true
ROUTES=("$@")
if [ ${#ROUTES[@]} -eq 0 ]; then
  ROUTES=("/" "/dashboard" "/terminal" "/signals")
fi

HERE="$(cd "$(dirname "$0")" && pwd)"
S="npx -y agent-browser@0.45.0 --session $SESSION"
fail=0

for vp in "1440 900" "1024 768" "390 844"; do
  set -- $vp
  $S set viewport "$1" "$2" >/dev/null 2>&1
  for route in "${ROUTES[@]}"; do
    $S open "$BASE$route" >/dev/null 2>&1
    sleep 1.4
    printf "%-10s %-16s " "${1}x${2}" "$route"
    out=$(cat "$HERE/overflow.js" | $S eval --stdin 2>/dev/null | python -c "
import sys, json
d = json.loads(json.loads(sys.stdin.read()))
print(('FAIL' if d['canScrollX'] else 'ok') + f\" scrollW={d['scrollW']} vw={d['vw']}\")
")
    echo "$out"
    case "$out" in FAIL*) fail=1;; esac
  done
done

echo "----------------------------------------"
if [ "$fail" -eq 0 ]; then
  echo "PASS — no page scrolls sideways"
  exit 0
fi
echo "FAIL — a page can be scrolled horizontally"
exit 1
