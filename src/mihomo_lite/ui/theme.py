"""Loads QSS themes and exposes the colour tokens used by custom widgets."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QColor

from mihomo_lite.system.paths import resource_path
from mihomo_lite.ui import tokens
from mihomo_lite.ui.tokens import DARK, LIGHT, ThemeName


def palette(theme: str) -> dict[str, str]:
    return tokens.palette(theme)


def qss_path(theme: str) -> Path:
    name = "dark.qss" if theme == "dark" else "light.qss"
    return resource_path("resources", "styles", name)


def load_stylesheet(theme: str) -> str:
    path = qss_path(theme)
    try:
        stylesheet = path.read_text(encoding="utf-8")
    except OSError:
        return ""
    # Qt resolves url(...) inside a string stylesheet against the process
    # working directory, not the QSS file.  The checked-in file therefore keeps
    # a placeholder and the real resource directory is substituted at load time.
    icon_dir = resource_path("resources", "icons").as_posix()
    return stylesheet.replace("__ICON_DIR__", icon_dir)


def color(theme: str, token: str) -> QColor:
    return tokens.color(theme, token)


def resolve(theme: str) -> ThemeName:
    return "light" if theme == "light" else "dark"


__all__ = ["DARK", "LIGHT", "color", "load_stylesheet", "palette", "qss_path", "resolve"]
