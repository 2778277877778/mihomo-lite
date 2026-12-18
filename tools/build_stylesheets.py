"""Regenerate resources/styles/{dark,light}.qss from the design tokens.

Usage (from the repository root):
    python tools/build_stylesheets.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mihomo_lite.ui.style_builder import build_all  # noqa: E402


def main() -> int:
    target = ROOT / "src" / "mihomo_lite" / "resources" / "styles"
    for theme, stylesheet in build_all().items():
        path = target / f"{theme}.qss"
        path.write_text(stylesheet, encoding="utf-8", newline="\n")
        print(f"wrote {path.relative_to(ROOT)} ({len(stylesheet)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
