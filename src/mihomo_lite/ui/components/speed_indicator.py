"""SpeedIndicator: a live throughput card driven by real byte counts."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from mihomo_lite.core.traffic_monitor import human_bytes
from mihomo_lite.ui import tokens
from mihomo_lite.ui.components.animated_number import AnimatedNumber
from mihomo_lite.ui.components.panel import GlassPanel


def human_parts(value: float) -> tuple[str, str]:
    """Split humanised throughput into (number, unit) for typographic hierarchy."""
    text = human_bytes(value)
    number, _, unit = text.partition(" ")
    return number, f"{unit}/s"


def _speed_parts(value: float) -> tuple[float, str]:
    amount = float(value)
    units = ("B", "KB", "MB", "GB", "TB")
    for unit in units:
        if abs(amount) < 1024 or unit == units[-1]:
            return amount, f"{unit}/s"
        amount /= 1024
    return amount, "TB/s"


class _SpeedNumber(AnimatedNumber):
    """Animates the magnitude while keeping the unit label in sync."""

    def __init__(self, unit_label: QLabel, parent: QWidget | None = None) -> None:
        super().__init__("0", parent)
        self._unit_label = unit_label

    def _render_value(self, value: float) -> None:
        magnitude, unit = _speed_parts(float(value))
        text = f"{magnitude:.0f}" if unit == "B/s" else (
            f"{magnitude:.1f}" if magnitude < 100 else f"{magnitude:.0f}"
        )
        QLabel.setText(self, text)
        self._unit_label.setText(unit)

    def set_text(self, text: str) -> None:
        super().set_text(text)
        self._unit_label.setText("")

    def snap(self, value: float) -> None:
        self._animation.stop()
        self._target = float(value)
        self._has_value = True
        self._static = False
        self.set_display_value(float(value))


class _MetricGlyph(QWidget):
    """Small line glyph in a tinted rounded square (download / upload)."""

    def __init__(self, direction: str, colour_key: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._direction = direction
        self._colour_key = colour_key
        self.setFixedSize(34, 34)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme = tokens.active_theme()
        dark = theme != "light"
        accent = tokens.accent(theme, self._colour_key)
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        painter.setPen(QPen(tokens.with_alpha(accent, 66 if dark else 55), 1.0))
        painter.setBrush(tokens.with_alpha(accent, 30 if dark else 22))
        painter.drawRoundedRect(rect, 11, 11)
        colour = accent.lighter(125) if dark else accent.darker(108)
        pen = QPen(colour, 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        cx, cy = self.width() / 2, self.height() / 2
        if self._direction == "down":
            painter.drawLine(int(cx), int(cy - 6), int(cx), int(cy + 6))
            painter.drawPolyline([QPointF(cx - 3.6, cy + 2.6), QPointF(cx, cy + 6.2), QPointF(cx + 3.6, cy + 2.6)])
        else:
            painter.drawLine(int(cx), int(cy + 6), int(cx), int(cy - 6))
            painter.drawPolyline([QPointF(cx - 3.6, cy - 2.6), QPointF(cx, cy - 6.2), QPointF(cx + 3.6, cy - 2.6)])
        painter.end()


class SpeedIndicator(GlassPanel):
    def __init__(
        self,
        title: str,
        *,
        direction: str = "down",
        accent_key: str = "blue",
        caption: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            parent,
            tone="panel",
            radius=20,
            padding=(16, 14, 16, 14),
            shadow=True,
        )
        self._direction = direction
        self._accent_key = accent_key
        self._title = title
        layout = self.layout()
        layout.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(10)
        glyph = _MetricGlyph(direction, accent_key)
        top.addWidget(glyph, 0, Qt.AlignmentFlag.AlignVCenter)
        label = QLabel(title.upper())
        label.setObjectName("MetricLabel")
        top.addWidget(label, 1)
        self._trend_label = QLabel(caption)
        self._trend_label.setObjectName("SpeedCaption")
        top.addWidget(self._trend_label, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(top)

        value_row = QHBoxLayout()
        value_row.setSpacing(7)
        value_row.setContentsMargins(0, 2, 0, 0)
        self._unit = QLabel("B/s")
        self._unit.setObjectName("SpeedUnit")
        self._number = _SpeedNumber(self._unit, self)
        self._number.setObjectName("SpeedValue")
        self._number.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBaseline)
        value_row.addWidget(self._number, 0, Qt.AlignmentFlag.AlignBaseline)
        value_row.addWidget(self._unit, 0, Qt.AlignmentFlag.AlignBaseline)
        value_row.addStretch(1)
        layout.addLayout(value_row)
        self.setMinimumHeight(128)
        self.setSizePolicy(self.sizePolicy().horizontalPolicy(), self.sizePolicy().verticalPolicy())

    @property
    def number(self) -> AnimatedNumber:
        return self._number

    def set_speed(self, bytes_per_second: float, *, animate: bool = True) -> None:
        self._number.set_value(float(bytes_per_second), animate=animate)

    def set_caption(self, text: str) -> None:
        self._trend_label.setText(text)

    def sizeHint(self) -> QSize:
        return QSize(240, 132)


__all__ = ["SpeedIndicator", "human_parts"]
