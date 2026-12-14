"""
Normalise the type scale.

The desk grew a ladder of near-identical micro sizes (8, 8.5, 9, 9.5, 10,
10.5, 11, 11.5, 12, 12.5, 13, 13.5 px) across 66 components and 4 stylesheets,
so labels sat at 8-10px and read as grey mush on a dark ground.

This script maps every hard-coded size onto one deliberate ramp:

    9.5  micro  - overline / axis ticks only
   11    label  - the smallest text a user reads as a word
   12    meta   - timestamps, units, helper copy
   13    body   - default paragraph and table text
   14    lead   - emphasised body, table headers
   15    title  - card titles
   20    h3

Anything at or above 15px is left alone (headlines are already proportioned).
"""

import io
import pathlib
import re
import sys

SRC = pathlib.Path("src")

# old px -> new px. Values above 15 are intentionally absent: headlines stay.
MAP = {
    "6.5": "9.5",
    "7": "9.5",
    "7.5": "9.5",
    "8": "9.5",
    "8.5": "9.5",
    "9": "9.5",
    "9.5": "9.5",
    "10": "11",
    "10.5": "11",
    "11": "11",
    "11.5": "12",
    "12": "12",
    "12.5": "13",
    "13": "13",
    "13.5": "14",
    "14": "14",
    "14.5": "15",
    "15": "15",
}

# Order longest-first so 10.5 is not eaten by the 10 rule.
ORDER = sorted(MAP, key=len, reverse=True)

PX_TAILWIND = re.compile(r"text-\[(" + "|".join(re.escape(k) for k in ORDER) + r")px\]")
CSS_FONT_SIZE = re.compile(
    r"font-size: *(" + "|".join(re.escape(k) for k in ORDER) + r")px"
)

changed = []


def rewrite(text: str) -> str:
    def tw(m):
        return "text-[%spx]" % MAP[m.group(1)]

    def css(m):
        return "font-size: %spx" % MAP[m.group(1)]

    return CSS_FONT_SIZE.sub(css, PX_TAILWIND.sub(tw, text))


for path in sorted(SRC.rglob("*")):
    if path.suffix not in {".tsx", ".ts", ".css"}:
        continue
    raw = io.open(path, encoding="utf-8").read()
    new = rewrite(raw)
    if new != raw:
        io.open(path, "w", encoding="utf-8", newline="\n").write(new)
        changed.append(str(path))

print("rewrote %d files" % len(changed))
for c in changed:
    print("  ", c)

left = []
for path in sorted(SRC.rglob("*")):
    if path.suffix not in {".tsx", ".ts", ".css"}:
        continue
    raw = io.open(path, encoding="utf-8").read()
    for m in PX_TAILWIND.finditer(raw):
        if float(m.group(1)) < 9.5:
            left.append((str(path), m.group(0)))
print("remaining sub-9.5px (should be none): %d" % len(left))
for item in left[:10]:
    print("  ", item)
