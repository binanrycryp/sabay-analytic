"""
Second pass: lift the ramp one step and normalise the rem sizes.

After the first pass the ladder was 9.5 / 11 / 12 / 13 / 14 / 15. On a warm
black ground 9.5px still reads as a smudge, so the floor moves to 11 and the
whole ramp shifts up one step. Rem values in the stylesheets (0.54rem = 8.6px)
are folded into the same ramp so no stylesheet keeps a private micro scale.
"""

import io
import pathlib
import re

SRC = pathlib.Path("src")
BASE_PX = 16.0

# pass 2 - tailwind arbitrary px
PX_MAP = {
    "9.5": "11",
    "11": "12",
    "12": "13",
    "13": "14",
    "14": "15",
    "15": "16",
    "16": "17",
    "17": "18",
    "19": "20",
    "20": "21",
    "22": "24",
    "24": "26",
    "26": "28",
    "28": "30",
    "30": "32",
}
PX_ORDER = sorted(PX_MAP, key=len, reverse=True)
PX_RE = re.compile(r"text-\[(" + "|".join(re.escape(k) for k in PX_ORDER) + r")px\]")

# rem font-sizes -> px on the same ramp
REM_RE = re.compile(r"font-size: *\.?(\d*\.?\d+)rem")


def px_from_rem(value: str) -> float:
    return float("0." + value if value.startswith(".") else value) * BASE_PX


def rem_target(px: float) -> float:
    """Smallest ramp step at or above the original size."""
    for step in (11, 12, 13, 14, 15, 16):
        if px <= step + 0.2:
            return step / BASE_PX
    return 1.02


changed = []

for path in sorted(SRC.rglob("*")):
    if path.suffix not in {".tsx", ".ts", ".css"}:
        continue
    raw = io.open(path, encoding="utf-8").read()
    new = PX_RE.sub(lambda m: "text-[%spx]" % PX_MAP[m.group(1)], raw)

    if path.suffix == ".css":

        def fix_rem(m, _orig=None):
            px = px_from_rem(m.group(1))
            if px >= 16.3:  # headings stay put
                return m.group(0)
            target = rem_target(px)
            return "font-size: %grem" % round(target, 4)

        new = REM_RE.sub(fix_rem, new)

    if new != raw:
        io.open(path, "w", encoding="utf-8", newline="\n").write(new)
        changed.append(str(path))

print("rewrote %d files" % len(changed))
