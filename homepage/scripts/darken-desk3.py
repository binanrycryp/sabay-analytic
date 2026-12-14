"""Turn desk3.css (the d3-* component system) from paper to the night ground."""

import io
import re

PATH = "src/styles/desk3.css"
text = io.open(PATH, encoding="utf-8").read()

# 1. the token block: paper -> night, ink -> light, accents -> their dark tints
tokens = {
    "--d3-bg": "#08090a",
    "--d3-surface": "#0c0d0c",
    "--d3-surface-2": "#0a0b0a",
    "--d3-line": "rgba(238, 241, 234, 0.09)",
    "--d3-line-2": "rgba(238, 241, 234, 0.16)",
    "--d3-text": "#f0f3ec",
    "--d3-text-2": "#c3cabf",
    "--d3-text-3": "#8d978a",
    "--d3-gold": "#d9be86",
    "--d3-gold-soft": "rgba(217, 190, 134, 0.12)",
    "--d3-jade": "#35c79a",
    "--d3-jade-soft": "rgba(53, 199, 154, 0.12)",
    "--d3-coral": "#f0656f",
    "--d3-coral-soft": "rgba(240, 101, 111, 0.12)",
    "--d3-ice": "#9ec8f0",
}

for name, value in tokens.items():
    text = re.sub(rf"({name}:\s*)[^;]+;", rf"\g<1>{value};", text)

# 2. every literal that still assumes paper
MAP = {
    "ffffff": "0e0e0d",
    "fbfaf6": "0a0b0a",
    "f6f5f1": "08090a",
    "f4f3ee": "141613",
    "fffdf8": "101210",
    "f3efe4": "15170f",
    "f3ead6": "191a14",
    "e6f2ec": "0f1a15",
    "f7e8e8": "1a1113",
    "16170f": "f0f3ec",
    "2c2d24": "e2e8dc",
    "44463c": "c3cabf",
    "6b6e62": "8d978a",
    "7c5c1f": "ecdab4",
    "0b5f44": "7fe8c4",
    "8d2b33": "ffa8b0",
    "9a7429": "d9be86",
    "0e7a56": "35c79a",
    "a8363f": "f0656f",
    "3f6489": "9ec8f0",
    "23, 23, 18": "238, 241, 234",
    "154, 116, 41": "217, 190, 134",
    "14, 122, 86": "53, 199, 154",
    "168, 54, 63": "240, 101, 111",
}


def swap_hex(match):
    value = match.group(1).lower()
    return "#" + MAP[value] if value in MAP else match.group(0)


text = re.sub(r"#([0-9a-fA-F]{6})(?!\w)", swap_hex, text)
for old, new in MAP.items():
    if "," in old:
        text = text.replace(f"rgba({old}", f"rgba({new}")

io.open(PATH, "w", encoding="utf-8", newline="\n").write(text)
print("desk3.css is on the night ground")
