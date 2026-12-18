"""Application-wide theme provider.

Owns the active theme, applies the stylesheet in one place and notifies any
custom-painted widget that needs to refresh.  Pages never read QSS directly.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from mihomo_lite.ui import tokens
from mihomo_lite.ui.theme import load_stylesheet


class ThemeProvider(QObject):
    changed = Signal(str)

    def __init__(self, theme: str = "dark", parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._theme = tokens.set_active_theme(theme)

    @property
    def theme(self) -> str:
        return self._theme

    @property
    def tokens(self) -> dict[str, str]:
        return tokens.palette(self._theme)

    def set_theme(self, theme: str, *, apply_stylesheet: bool = True) -> None:
        resolved = tokens.set_active_theme(theme)
        if apply_stylesheet:
            stylesheet = load_stylesheet(resolved)
            app = QApplication.instance()
            if app is not None and stylesheet:
                app.setStyleSheet(stylesheet)
        self._theme = resolved
        self.changed.emit(resolved)


__all__ = ["ThemeProvider"]
