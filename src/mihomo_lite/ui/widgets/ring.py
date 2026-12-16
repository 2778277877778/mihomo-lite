"""Small status ring for latency values (no text inside; the label sits beside it)."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget


def latency_colour(delay: int | None) -> QColor:
    if delay is None:
        return QColor("#8e8e93")
    if delay <= 0:
        return QColor("#ff3b30")
    if delay <= 120:
        return QColor("#34c759")
    if delay <= 300:
        return QColor("#ffcc00")
    return QColor("#ff9f0a")


class LatencyRing(QWidget):
    def __init__(self, size: int = 58, parent=None) -> None:
        super().__init__(parent)
        self._delay: int | None = None
        self.setFixedSize(size, size)

    def set_delay(self, delay: int | None) -> None:
        if delay != self._delay:
            self._delay = delay
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = 6.0
        rect = QRectF(width / 2 + 1, width / 2 + 1, self.width() - width - 2, self.height() - width - 2)
        track = QPen(QColor(142, 142, 147, 70), width)
        track.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(track)
        painter.drawArc(rect, 90 * 16, -360 * 16)
        if self._delay is not None:
            pen = QPen(latency_colour(self._delay), width)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawArc(rect, 90 * 16, -360 * 16)
        painter.end()
