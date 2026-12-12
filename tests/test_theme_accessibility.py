"""Accessibility invariants for the Qt stylesheet."""

import re

from mihomo_lite.system.paths import resource_path


def _theme(name: str) -> str:
    return resource_path("resources", "styles", name).read_text(encoding="utf-8")


def test_light_secondary_text_meets_aa_contrast():
    text = _theme("light.qss")
    assert "#8e8e93" not in text
    assert "#636366" in text


def test_focus_is_visible_on_primary_and_chip_buttons():
    for name in ("dark.qss", "light.qss"):
        text = _theme(name)
        assert "QPushButton#Primary:focus" in text
        assert "QPushButton#Chip:focus" in text


def test_body_font_size_is_at_least_14px():
    for name in ("dark.qss", "light.qss"):
        text = _theme(name)
        match = re.search(r"QWidget\s*\{[^}]*font-size:\s*(\d+)px", text, re.S)
        assert match is not None
        assert int(match.group(1)) >= 14
