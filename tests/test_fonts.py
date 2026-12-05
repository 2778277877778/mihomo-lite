"""Bundled typography checks."""

from PySide6.QtGui import QFontDatabase

from mihomo_lite.ui.fonts import FONT_FAMILY, load_app_fonts


def test_inter_font_is_bundled_and_registered(qapp):
    assert load_app_fonts() is True
    assert FONT_FAMILY in QFontDatabase.families()
