"""Design tokens for the Mihomo Lite desktop interface.

QSS cannot express variables, so the stylesheet files under
``resources/styles`` mirror the colour values below and the custom painted
widgets read them through :func:`color` / :func:`rgba`.  Everything else
(spacing, radii, type scale, timing) lives here as the single source of truth.

The palette is deliberately small: deep blue-grey ground, cool blue as the
primary accent, ice blue / lilac as restrained highlights and three semantic
colours for connection state.
"""

from __future__ import annotations

from typing import Literal

from PySide6.QtGui import QColor

ThemeName = Literal["dark", "light"]

# --------------------------------------------------------------------------
# Colour
# --------------------------------------------------------------------------
DARK: dict[str, str] = {
    # ground
    "bg": "#070b13",
    "bg_alt": "#0b1220",
    "bg_deep": "#05080e",
    # glass surfaces (solid fallbacks for QSS; custom painting uses rgba())
    "surface": "#111a29",
    "surface_alt": "#172235",
    "surface_raised": "#1c2a40",
    "glass": "#141d2c",
    "glass_strong": "#1a2638",
    "glass_soft": "#0f1724",
    # lines
    "border": "#263449",
    "border_strong": "#354965",
    "divider": "#1c283a",
    # type
    "text": "#f2f6fd",
    "text_dim": "#a3b0c4",
    "text_mute": "#7d8ca3",
    "text_faint": "#5f6e84",
    # accent
    "accent": "#6ea8ff",
    "accent_hover": "#8bbdff",
    "accent_pressed": "#4f8ce8",
    "accent_soft": "#1c355e",
    "accent_ink": "#0a1629",
    "ice": "#9bd8ff",
    "lilac": "#b8a8ff",
    "teal": "#73d9d0",
    # semantic
    "ok": "#4ade9c",
    "ok_soft": "#12352a",
    "warn": "#f2b45c",
    "warn_soft": "#3a2c17",
    "error": "#ff6b7a",
    "error_soft": "#3d1d25",
    "neutral": "#7d8ca3",
    "neutral_soft": "#1c2636",
    # misc
    "input": "#0e1623",
    "track": "#1d2a3d",
    "selection": "#2a4f8f",
    "shadow": "#000000",
}

LIGHT: dict[str, str] = {
    "bg": "#eef2f8",
    "bg_alt": "#f6f8fc",
    "bg_deep": "#e4eaf3",
    "surface": "#ffffff",
    "surface_alt": "#f2f5fa",
    "surface_raised": "#ffffff",
    "glass": "#ffffff",
    "glass_strong": "#ffffff",
    "glass_soft": "#f8fafd",
    "border": "#d5deea",
    "border_strong": "#b9c7da",
    "divider": "#e2e8f1",
    "text": "#0e1726",
    "text_dim": "#4c5b71",
    "text_mute": "#636366",
    "text_faint": "#6f737a",
    "accent": "#2563d9",
    "accent_hover": "#3c7bf0",
    "accent_pressed": "#1f56c4",
    "accent_soft": "#dce8ff",
    "accent_ink": "#ffffff",
    "ice": "#2586c4",
    "lilac": "#7461e8",
    "teal": "#0f8f8a",
    "ok": "#087a55",
    "ok_soft": "#dcf5ea",
    "warn": "#9a5b00",
    "warn_soft": "#fbeed7",
    "error": "#c02f3f",
    "error_soft": "#fbe2e4",
    "neutral": "#647187",
    "neutral_soft": "#e9eef5",
    "input": "#ffffff",
    "track": "#dbe3ee",
    "selection": "#bcd3ff",
    "shadow": "#1b2a44",
}

#: Flagship hues, used only for vector decoration (orb / backdrop / chart).
ACCENTS: dict[str, dict[str, str]] = {
    "dark": {
        "blue": "#5b9bff",
        "ice": "#9bd8ff",
        "lilac": "#b8a8ff",
        "mint": "#4ade9c",
        "amber": "#f2b45c",
        "coral": "#ff6b7a",
        "glow_1": "#2c63c8",
        "glow_2": "#5d4fbf",
        "glow_3": "#1f6f95",
    },
    "light": {
        "blue": "#3f7ef0",
        "ice": "#3aa5df",
        "lilac": "#8574f0",
        "mint": "#18ad7a",
        "amber": "#d68a1c",
        "coral": "#dd4d5c",
        "glow_1": "#8fb8ff",
        "glow_2": "#b7a9ff",
        "glow_3": "#9ad9f5",
    },
}

# --------------------------------------------------------------------------
# Geometry, type, motion
# --------------------------------------------------------------------------
SPACE = (0, 4, 8, 12, 16, 20, 24, 28, 32, 40, 48)
RADIUS = {
    "xs": 6,
    "sm": 10,
    "md": 14,
    "lg": 18,
    "xl": 22,
    "xxl": 28,
    "pill": 999,
}
FONT = {
    "family": '"Inter", "Segoe UI Variable Text", "Segoe UI", "Microsoft YaHei UI", sans-serif',
    "mono": '"JetBrains Mono", "Cascadia Code", "Consolas", monospace',
    "micro": 10,
    "caption": 11,
    "small": 12,
    "body": 14,
    "subtitle": 15,
    "title": 24,
    "display": 34,
    "hero": 46,
}
MOTION = {
    "instant": 80,
    "fast": 140,
    "base": 200,
    "slow": 320,
    "chart": 280,
    "number": 420,
    "ambient": 160,  # interval; glows rotate over ~24 s
    "page": 200,
    "hover": 140,
}
EASING = {
    "out": "OutCubic",
    "in_out": "InOutCubic",
    "gentle": "OutQuart",
    "spring": "OutBack",
}

_active_theme: ThemeName = "dark"


def active_theme() -> ThemeName:
    """Return the theme most recently applied to the application."""
    return _active_theme


def set_active_theme(theme: str) -> ThemeName:
    global _active_theme
    _active_theme = "light" if theme == "light" else "dark"
    return _active_theme


def palette(theme: str) -> dict[str, str]:
    return LIGHT if theme == "light" else DARK


def accent(theme: str, key: str) -> QColor:
    return QColor(ACCENTS.get("light" if theme == "light" else "dark", {}).get(key, "#6ea8ff"))


def color(theme: str, token: str, alpha: int | None = None) -> QColor:
    value = QColor(palette(theme).get(token, "#ffffff"))
    if alpha is not None:
        value.setAlpha(max(0, min(255, int(alpha))))
    return value


def rgba(theme: str, token: str, alpha: int) -> QColor:
    """Palette colour at an explicit opacity."""
    return color(theme, token, alpha)


def qcolor(hex_value: str, alpha: int | None = None) -> QColor:
    value = QColor(hex_value)
    if alpha is not None:
        value.setAlpha(max(0, min(255, int(alpha))))
    return value


def with_alpha(value: QColor | str, alpha: int) -> QColor:
    c = QColor(value) if isinstance(value, str) else QColor(value)
    c.setAlpha(max(0, min(255, int(alpha))))
    return c


__all__ = [
    "ACCENTS",
    "DARK",
    "EASING",
    "FONT",
    "LIGHT",
    "MOTION",
    "RADIUS",
    "SPACE",
    "ThemeName",
    "accent",
    "active_theme",
    "color",
    "palette",
    "qcolor",
    "rgba",
    "set_active_theme",
    "with_alpha",
]
