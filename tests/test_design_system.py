"""Design-system invariants: tokens, generated stylesheets and motion helpers."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QImage, QPainter

from mihomo_lite.models.app_state import ConnectionState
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
            "QPushButton#WinButton:hover",
            "QPushButton#WinButton:pressed",
            "QPushButton#WinClose:hover",
            "QPushButton#WinClose:pressed",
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


def test_light_caption_buttons_have_visible_hover_and_pressed_feedback():
    """White overlays on the pale title bar are invisible; use ink washes."""
    light = (STYLES / "light.qss").read_text(encoding="utf-8")
    dark = (STYLES / "dark.qss").read_text(encoding="utf-8")
    assert "background: rgba(21, 36, 60, 0.075);" in light
    assert "background: rgba(21, 36, 60, 0.16);" in light
    assert "background: rgba(255, 255, 255, 0.11);" in dark
    assert "background: rgba(255, 255, 255, 0.22);" in dark
    # Close is red on hover and fully saturated while pressed (never lighter).
    assert "QPushButton#WinClose:pressed {\n    background: rgba(192, 47, 63, 1.000);" in light
    assert "QPushButton#WinClose:hover {\n    background: rgba(192, 47, 63, 0.863);" in light


def test_connection_orb_is_static_when_disconnected_and_moves_only_when_live(qtbot, monkeypatch):
    previous = motion.reduced_motion()
    orb = ConnectionOrb()
    qtbot.addWidget(orb)
    monkeypatch.setattr(orb, "_window_active", lambda: True)
    try:
        motion.set_reduced_motion(False)
        # Disconnected / error: no timer, even in an active visible window.
        assert orb.state is ConnectionState.STOPPED
        assert not orb._needs_animation()
        orb.show()
        assert not orb._needs_animation()
        assert not orb._timer.isActive(), "disconnected orb must stay static"
        orb.set_state(ConnectionState.ERROR)
        assert not orb._needs_animation()
        assert not orb._timer.isActive()

        # A live session is the only thing that animates.
        orb.set_state(ConnectionState.CONNECTED)
        assert orb._needs_animation()
        orb._ensure_animation()
        assert orb._timer.isActive()
        orb.set_state(ConnectionState.STARTING)
        assert orb._needs_animation()
        assert orb._frame_interval() == 40

        # Disconnecting freezes on the clean phase-0 composition and stops.
        orb.set_state(ConnectionState.STOPPED)
        orb._ensure_animation()
        assert not orb._needs_animation()
        assert not orb._timer.isActive()
        assert orb._phase == 0.0

        # Hidden or reduced-motion orbs never tick, even when connected.
        orb.set_state(ConnectionState.CONNECTED)
        orb.hide()
        assert not orb._needs_animation()
        orb.show()
        assert orb._needs_animation()
        motion.set_reduced_motion(True)
        orb._ensure_animation()
        assert not orb._needs_animation()
        assert not orb._timer.isActive()
    finally:
        motion.set_reduced_motion(previous)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_connection_orb_glow_is_contained_and_has_no_square_fill(qtbot, theme):
    previous = tokens.active_theme()
    try:
        tokens.set_active_theme(theme)
        for state in ConnectionState:
            orb = ConnectionOrb(diameter=236)
            qtbot.addWidget(orb)
            orb._state = state
            orb._phase = 1.3
            image = QImage(236, 236, QImage.Format.Format_ARGB32)
            image.fill(0)
            painter = QPainter(image)
            orb.render(painter, QPoint(0, 0))
            painter.end()

            # Corners stay transparent: the halo fades out inside the widget
            # instead of being clipped into a visible square on the hero glass.
            for x, y in ((0, 0), (235, 0), (0, 235), (235, 235), (2, 2)):
                assert image.pixelColor(x, y).alpha() == 0
            # The sphere centre is opaque and there is visible colour spread
            # across the body (not a flat single-colour disc).
            assert image.pixelColor(118, 118).alpha() > 220
            samples = {
                image.pixelColor(x, y).name()
                for x, y in ((80, 118), (118, 80), (156, 118), (118, 156))
                if image.pixelColor(x, y).alpha() > 200
            }
            assert len(samples) >= 2
    finally:
        tokens.set_active_theme(previous)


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
