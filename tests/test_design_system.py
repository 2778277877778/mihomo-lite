"""Design-system invariants: tokens, generated stylesheets and motion helpers."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import Qt

from mihomo_lite.ui import motion, tokens
from mihomo_lite.ui.components.animated_number import AnimatedNumber
from mihomo_lite.ui.components.connection_orb import ConnectionOrb
from mihomo_lite.ui.components.panel import GlassPanel
from mihomo_lite.ui.style_builder import build_all

STYLES = Path(__file__).resolve().parents[1] / "src" / "mihomo_lite" / "resources" / "styles"


def _luminance(hex_colour: str) -> float:
    value = hex_colour.lstrip("#")
    channels = [int(value[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(foreground: str, background: str) -> float:
    lighter, darker = sorted((_luminance(foreground), _luminance(background)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def test_dark_and_light_share_the_same_token_keys():
    assert set(tokens.DARK) == set(tokens.LIGHT)


def test_text_tokens_meet_wcag_aa_on_their_grounds():
    for theme in ("dark", "light"):
        palette = tokens.palette(theme)
        for token in ("text", "text_dim", "text_mute"):
            ratio = _contrast(palette[token], palette["bg"])
            assert ratio >= 4.5, f"{theme}.{token} contrast {ratio:.2f}"


def test_semantic_state_colours_are_distinct_and_readable():
    for theme in ("dark", "light"):
        palette = tokens.palette(theme)
        assert len({palette["ok"], palette["warn"], palette["error"]}) == 3
        assert _contrast(palette["ok"], palette["bg"]) >= 4.4
        assert _contrast(palette["warn"], palette["bg"]) >= 4.5
        assert _contrast(palette["error"], palette["bg"]) >= 4.5


def test_committed_stylesheets_match_the_design_tokens():
    generated = build_all()
    for theme, expected in generated.items():
        committed = (STYLES / f"{theme}.qss").read_text(encoding="utf-8")
        assert committed == expected
        assert "__ICON_DIR__" in committed
        for selector in (
            "QFrame#FloatingNav",
            "QPushButton#FloatingNavButton",
            "QPushButton#HeroButton",
            "QFrame#LatencyBadge[state=\"fast\"]",
            "QLabel#PageTitle",
            "QListWidget#Nav",
            "QPushButton#Secondary:pressed",
            "QPushButton#Ghost:pressed",
            "QPushButton#Danger:pressed",
            "QPushButton#Chip:checked:pressed",
            "QPushButton#FloatingNavButton:pressed",
            "QPushButton#IconButton:pressed",
            "QPushButton#LinkButton:pressed",
            "QPushButton#QuietButton:pressed",
            "QPushButton#HeroButton:pressed",
        ):
            assert selector in committed, f"{theme} stylesheet is missing {selector}"


def test_icon_placeholder_is_resolved_when_loading():
    from mihomo_lite.ui import theme

    loaded = theme.load_stylesheet("light")
    assert "__ICON_DIR__" not in loaded
    assert "check.svg" in loaded
    assert "chevron-down.svg" in loaded


def test_reduced_motion_disables_every_duration_and_ambient():
    previous = motion.reduced_motion()
    try:
        motion.set_reduced_motion(True)
        assert motion.duration("base") == 0
        assert motion.duration("chart") == 0
        assert motion.duration(120) == 0
        assert motion.ambient_interval() == 0
        assert not motion.enabled()
    finally:
        motion.set_reduced_motion(previous)
    assert motion.duration("base") == tokens.MOTION["base"]
    assert motion.ambient_interval() == tokens.MOTION["ambient"]


def test_animated_number_lands_immediately_with_reduced_motion(qtbot):
    label = AnimatedNumber("0")
    qtbot.addWidget(label)
    label.show()
    previous = motion.reduced_motion()
    try:
        motion.set_reduced_motion(True)
        label.set_value(1536.0, lambda value: f"{value:.0f}")
        assert label.text() == "1536"
    finally:
        motion.set_reduced_motion(previous)


def test_connection_orb_is_keyboard_operable(qtbot):
    orb = ConnectionOrb()
    qtbot.addWidget(orb)
    orb.show()
    clicked: list[bool] = []
    orb.clicked.connect(lambda: clicked.append(True))
    qtbot.keyClick(orb, Qt.Key.Key_Space)
    qtbot.keyClick(orb, Qt.Key.Key_Return)
    assert clicked == [True, True]


def test_glass_panel_keeps_its_shadow_inside_its_bounds(qtbot):
    panel = GlassPanel(tone="hero", radius=26, object_name="HeroPanel")
    qtbot.addWidget(panel)
    panel.resize(360, 280)
    assert panel.objectName() == "HeroPanel"
    glass = panel.glass_rect()
    assert glass.width() < panel.width()
    assert glass.height() < panel.height()
    assert panel.rect().contains(glass.toRect())


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_active_theme_round_trips(theme):
    previous = tokens.active_theme()
    try:
        tokens.set_active_theme(theme)
        assert tokens.active_theme() == theme
        assert tokens.color(theme, "text").isValid()
    finally:
        tokens.set_active_theme(previous)
