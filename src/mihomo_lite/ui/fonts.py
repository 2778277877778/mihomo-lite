"""Bundled UI typography.

Muse uses Meta's proprietary Optimistic typeface, which cannot be redistributed
with this MIT/GPL build. Inter is the closest open (SIL OFL) substitute and is
bundled so the UI looks the same on machines without it installed.
"""

from __future__ import annotations

from PySide6.QtGui import QFontDatabase

from mihomo_lite.system.paths import resource_path

FONT_FAMILY = "Inter"
FONT_FALLBACKS = (
    FONT_FAMILY,
    "Segoe UI Variable Text",
    "Segoe UI",
    "Microsoft YaHei UI",
)
_loaded = False


def load_app_fonts() -> bool:
    global _loaded
    if _loaded:
        return True
    path = resource_path("resources", "fonts", "Inter.ttf")
    if not path.exists():
        return False
    font_id = QFontDatabase.addApplicationFont(str(path))
    if font_id < 0:
        return False
    _loaded = FONT_FAMILY in QFontDatabase.applicationFontFamilies(font_id)
    return _loaded
