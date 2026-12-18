"""RegionBadge: two-letter region marker used on node cards and the dashboard."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from mihomo_lite.ui import tokens
from mihomo_lite.ui.region import region_tint


def paint_region_badge(
    painter: QPainter,
    rect: QRectF,
    code: str,
    *,
    theme: str | None = None,
    font: QFont | None = None,
) -> None:
    """Draw the tinted region marker into *rect* (shared by widget and delegate)."""
    theme = theme or tokens.active_theme()
    dark = theme != "light"
    normalized = "".join(ch for ch in (code or "").upper() if "A" <= ch <= "Z")[:3] or "NET"
    bg_hex, fg_hex = region_tint(normalized, dark)
    empty = normalized == "NET"
    bg = QColor(bg_hex)
    fg = QColor(fg_hex)
    if empty:
        bg = tokens.color(theme, "neutral_soft")
        fg = tokens.color(theme, "text_mute")
    radius = rect.width() * 0.34
    if dark:
        painter.setPen(QPen(tokens.with_alpha(fg, 46), 1.0))
        painter.setBrush(tokens.with_alpha(bg, 96 if not empty else 220))
    else:
        painter.setPen(QPen(tokens.with_alpha(fg, 36), 1.0))
        painter.setBrush(bg)
    painter.drawRoundedRect(rect, radius, radius)
    label_font = font or QFont()
    label_font.setPixelSize(max(9, int(rect.width() * (0.34 if len(normalized) <= 2 else 0.29))))
    label_font.setWeight(QFont.Weight.Bold)
    label_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.4)
    painter.save()
    painter.setFont(label_font)
    painter.setPen(fg)
    painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, normalized)
    painter.restore()


class RegionBadge(QWidget):
    def __init__(self, code: str = "NET", parent: QWidget | None = None, *, size: int = 34) -> None:
        super().__init__(parent)
        self._code = self._normalise(code)
        self._size = size
        self.setFixedSize(size, size)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    @staticmethod
    def _normalise(code: str) -> str:
        clean = "".join(ch for ch in (code or "").upper() if "A" <= ch <= "Z")[:3]
        return clean or "NET"

    @property
    def code(self) -> str:
        return self._code

    def set_region(self, code: str) -> None:
        clean = self._normalise(code)
        if clean != self._code:
            self._code = clean
            self.update()

    def sizeHint(self) -> QSize:
        return QSize(self._size, self._size)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_region_badge(painter, QRectF(0.5, 0.5, self._size - 1, self._size - 1), self._code, font=self.font())
        painter.end()


__all__ = ["RegionBadge", "paint_region_badge"]
