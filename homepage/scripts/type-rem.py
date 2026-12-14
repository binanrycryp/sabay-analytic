"""
Fold the stylesheet rem sizes into the same ramp the components now use
(11 / 12 / 13 / 14 / 15 / 16 px). Fixed the capture: `.54rem` is 0.54rem,
not 54rem.
"""

import io
import pathlib
import re

BASE = 16.0
RAMP = (11, 12, 13, 14, 15, 16, 17, 18)

REM_RE = re.compile(r"font-size: *([0-9]*\.?[0-9]+)rem")

changed = []

for path in sorted(pathlib.Path("src").rglob("*.css")):
    raw = io.open(path, encoding="utf-8").read()

    def fix(m):
        px = float(m.group(1)) * BASE
        if px >= 18.3:  # display sizes: leave alone
            return m.group(0)
        for step in RAMP:
            if px <= step + 0.25:
                return "font-size: %grem" % round(step / BASE, 4)
        return "font-size: %grem" % round(18 / BASE, 4)

    new = REM_RE.sub(fix, raw)
    if new != raw:
        io.open(path, "w", encoding="utf-8", newline="\n").write(new)
        changed.append(str(path))

print("rewrote", changed)
