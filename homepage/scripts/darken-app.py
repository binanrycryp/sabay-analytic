"""Repaint the desk (the signed-in app) from cream to the night ground.

The app pages are built from literal hex values, not tokens, so this maps the
cream palette onto the warm-black ground the marketing site already uses. Ink
becomes light, paper becomes ground, and the opacity suffixes keep working
because the colour itself flips — `border-[#16170f]/[0.10]` turns into a faint
light hairline without touching the class.
"""

import io
import os
import re

ROOTS = ["src/app/(app)", "src/components/app"]

MAP = {
    # paper -> ground
    "fbfaf6": "08090a",
    "f7f6f1": "0e0f0e",
    "f2f1eb": "171917",
    "ffffff": "0e0f0e",
    "efe9dc": "1a1c19",
    # ink -> light ink
    "16170f": "eef1ea",
    "1b1d15": "eef1ea",
    "2b2d24": "d5dbd1",
    "3a3d33": "bcc4b8",
    "3d4036": "b3bbaf",
    "44463c": "aab3a7",
    "52564a": "98a294",
    "5f6256": "98a294",
    "6b6e62": "8d978a",
    "6f7264": "8d978a",
    "7c7e71": "99a395",
    "878b7e": "7f8a7d",
    "8a8d7e": "8d978a",
    "8a8d80": "8d978a",
    "5c6a7b": "93a3b5",
    "4f5c6b": "8b9aac",
    "3f6489": "8fb3e8",
    # accents
    "9a7429": "d9be86",
    "8a6a2c": "e0c793",
    "7c5c1f": "ecdab4",
    "8f6414": "f0b45c",
    "0e7a56": "35c79a",
    "0b5f44": "2fbc92",
    "a8363f": "f0656f",
    "b04a52": "f0656f",
    "b8424a": "f0656f",
}

UTIL = [
    ("bg-white/40", "bg-white/[0.03]"),
    ("bg-white/70", "bg-white/[0.06]"),
    ("bg-white/90", "bg-white/[0.08]"),
    ("bg-white ", "bg-[#0e0f0e] "),
    ("hover:bg-white ", "hover:bg-white/[0.08] "),
    ("bg-white/[0.09]", "bg-white/[0.09]"),
]

changed = 0
for root in ROOTS:
    for base, _, files in os.walk(root):
        for name in files:
            if not name.endswith((".tsx", ".ts")):
                continue
            path = os.path.join(base, name)
            text = io.open(path, encoding="utf-8").read()
            before = text

            def swap(match):
                hexval = match.group(1).lower()
                return "#" + MAP[hexval] if hexval in MAP else match.group(0)

            text = re.sub(r"#([0-9a-fA-F]{6})(?!\w)", swap, text)
            for old, new in UTIL:
                text = text.replace(old, new)

            if text != before:
                io.open(path, "w", encoding="utf-8", newline="\n").write(text)
                changed += 1

print(f"repainted {changed} files")
