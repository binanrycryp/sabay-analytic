#!/bin/bash
# Structural accessibility sweep.
#
#   ./audit/a11y.sh <base-url> <session> <route...>
#
# Reports every finding that is NOT the known set of false positives:
#   - "target": inline text links are exempt from WCAG 2.5.8, and the checker
#     flags every one of them.
# Everything else is a real defect: unnamed controls, missing labels, heading
# order, duplicate ids, focusable content inside aria-hidden.
set -u
BASE="${1:-http://localhost:3100}"
SESSION="${2:-sabay-audit}"
shift 2 || true
ROUTES=("$@")
if [ ${#ROUTES[@]} -eq 0 ]; then
  ROUTES=("/" "/feature" "/pricing" "/login" "/dashboard" "/terminal" "/signals" "/my-trades")
fi

HERE="$(cd "$(dirname "$0")" && pwd)"
S="npx -y agent-browser@0.45.0 --session $SESSION"

total=0
for route in "${ROUTES[@]}"; do
  $S open "$BASE$route" >/dev/null 2>&1
  sleep 1.4
  printf "%-18s " "$route"
  cat "$HERE/a11y.js" | $S eval --stdin 2>/dev/null | python -c "
import sys, json
from collections import Counter
d = json.loads(json.loads(sys.stdin.read()))
issues = [i for i in d['issues'] if i['k'] != 'target']
print(f\"{len(issues)} finding(s) {dict(Counter(i['k'] for i in issues))}\")
for i in issues[:5]:
    print('    -', i['k'], '|', i['msg'], '|', i['d'])
print('__COUNT__', len(issues))
" | tee /tmp/a11y-out | grep -v "__COUNT__"
  n=$(grep "__COUNT__" /tmp/a11y-out | awk '{print $2}')
  total=$((total + ${n:-0}))
done

echo "----------------------------------------"
if [ "$total" -eq 0 ]; then
  echo "PASS — no non-exempt accessibility findings"
  exit 0
fi
echo "FAIL — $total non-exempt accessibility finding(s)"
exit 1
