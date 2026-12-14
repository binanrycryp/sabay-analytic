"""Regenerate docs/MASTER_UPGRADE/ENGINES.md from the live engine registry.

The doc is generated, never hand-written, so the table cannot drift away from the
code. Run from the backend directory:

    .venv/Scripts/python.exe scripts/engine_index.py
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.engines.bootstrap import ENGINE_REGISTRY
from app.engines.config import CONFIG_VERSION, DEFAULT_CONFIG

OUTPUT = pathlib.Path(__file__).resolve().parents[2] / "docs" / "MASTER_UPGRADE" / "ENGINES.md"

FOOTER = [
    "",
    "## What is deliberately missing",
    "",
    "* **Elliott wave** - wave counts are not uniquely determined by OHLCV; any automatic labelling",
    "  would be an opinion dressed as data.",
    "* **Live order-book delta** - no adapter here has an L2 feed, so order flow is published only as",
    "  the documented OHLCV proxy in `orderflow.pressure`.",
    "* **News sentiment** - there is no news provider configured; the panel says so rather than scoring",
    "  headlines it does not have.",
]


def main() -> int:
    entries = ENGINE_REGISTRY.catalog()
    lines = [
        "# Engine index",
        "",
        f"Generated from `ENGINE_REGISTRY.catalog()` at engine config `{CONFIG_VERSION}`.",
        "Re-run `backend/scripts/engine_index.py` after adding or removing an engine; do not hand-edit.",
        "",
        f"**{len(entries)} engines.** Every one reads its periods from `IndicatorConfig` (nothing is hard-coded),",
        "returns `results` plus `evidence` sentences, and reports `insufficient_data` instead of guessing",
        "when the history is shorter than its declared minimum.",
        "",
        "| id | category | min bars | description | tags |",
        "| --- | --- | --- | --- | --- |",
    ]
    for meta in entries:
        engine = ENGINE_REGISTRY.get(meta.id)
        bars = engine.minimum_bars(DEFAULT_CONFIG)
        description = " ".join(meta.description.split()).replace("|", "\\|")
        tags = ", ".join(meta.tags or ())
        lines.append(f"| `{meta.id}` | {meta.category} | {bars} | {description} | {tags} |")
    lines += FOOTER
    OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUTPUT} ({len(entries)} engines)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
