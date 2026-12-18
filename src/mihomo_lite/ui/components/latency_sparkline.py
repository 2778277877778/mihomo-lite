"""Small real-data latency history chart for the selected node.

It plots the delay samples already collected by ProxyManager (the same history
used for average/jitter).  No estimate is drawn when there is no history.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from mihomo_lite.i18n import tr
from mihomo_lite.ui import tokens
from mihomo_lite.ui.components.latency_badge import latency_tier

_TIER_TOKEN = {"fast": "ok", "fair": "warn", "slow": "warn", "error": "error", "none": "neutral"}


class LatencySparkline(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._values: list[int] = []
        self._latest: int | None = None
        self.setMinimumHeight(46)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_history(self, values) -> None:
        history: list[int] = []
        if isinstance(values, (list, tuple)):
            for value in values:
                try:
                    history.append(max(0, int(value)))
                except (TypeError, ValueError):
                    continue
        self._values = history
        self._latest = next((v for v in reversed(history) if v > 0), None)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme = tokens.active_theme()
        dark = theme != "light"
        rect = QRectF(self.rect()).adjusted(1, 5, -1, -4)
        font = QFont(self.font())
        font.setPixelSize(10)
        painter.setFont(font)

        if not self._values:
            painter.setPen(tokens.color(theme, "text_mute"))
            painter.drawText(rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, tr("No probe history yet"))
            painter.end()
            return

        positives = [v for v in self._values if v > 0]
        if not positives:
            painter.setPen(tokens.color(theme, "text_mute"))
            painter.drawText(rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, tr("Every probe has timed out"))
            painter.end()
            return
        high = max(positives)
        low = min(positives)
        span = max(1, high - low)
        pad = max(4, int(span * 0.25))
        top_value = high + pad
        bottom_value = max(0, low - pad)
        value_span = max(1, top_value - bottom_value)

        # Quiet grid lines
        grid_colour = tokens.with_alpha(tokens.color(theme, "text"), 22 if dark else 24)
        pen = QPen(grid_colour, 1.0, Qt.PenStyle.DotLine)
        pen.setDashPattern([1.0, 4.0])
        painter.setPen(pen)
        for ratio in (0.25, 0.5, 0.75):
            y = rect.top() + rect.height() * ratio
            painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))

        count = len(self._values)
        step = rect.width() / max(1, count - 1)
        points: list[QPointF] = []
        for index, value in enumerate(self._values):
            y_value = value if value > 0 else bottom_value
            ratio = (y_value - bottom_value) / value_span
            points.append(QPointF(rect.left() + step * index, rect.bottom() - ratio * rect.height()))

        accent = tokens.accent(theme, "blue")
        path = QPainterPath(points[0])
        for index in range(1, len(points)):
            prev = points[index - 1]
            current = points[index]
            mid_x = (prev.x() + current.x()) / 2
            path.cubicTo(QPointF(mid_x, prev.y()), QPointF(mid_x, current.y()), current)
        area = QPainterPath(path)
        area.lineTo(QPointF(rect.right(), rect.bottom()))
        area.lineTo(QPointF(rect.left(), rect.bottom()))
        area.closeSubpath()
        gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        gradient.setColorAt(0.0, tokens.with_alpha(accent, 80 if dark else 62))
        gradient.setColorAt(1.0, tokens.with_alpha(accent, 0))
        painter.fillPath(area, gradient)
        pen = QPen(tokens.with_alpha(accent, 235), 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

        # Mark timeout samples at the baseline so gaps are explicit.
        for point, value in zip(points, self._values, strict=False):
            if value <= 0:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(tokens.color(theme, "error"))
                painter.drawEllipse(point, 2.2, 2.2)

        tier = latency_tier(self._latest)
        dot_colour = tokens.color(theme, _TIER_TOKEN[tier])
        end = points[-1]
        painter.setPen(QPen(tokens.with_alpha(dot_colour, 70), 3.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(end, 4.2, 4.2)
        painter.setPen(QPen(tokens.color(theme, "surface"), 1.5))
        painter.setBrush(dot_colour)
        painter.drawEllipse(end, 3.2, 3.2)
        painter.end()


__all__ = ["LatencySparkline"]
