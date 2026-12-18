"""LatencyBadge: a compact semantic pill for measured delay."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QWidget

from mihomo_lite.i18n import tr
from mihomo_lite.ui.components.animated_number import AnimatedNumber


def latency_tier(delay: int | None) -> str:
    """Map a measured delay to a semantic tier (never invented)."""
    if delay is None:
        return "none"
    if delay <= 0:
        return "error"
    if delay <= 120:
        return "fast"
    if delay <= 300:
        return "fair"
    return "slow"


class LatencyBadge(QFrame):
    def __init__(self, parent: QWidget | None = None, *, compact: bool = False) -> None:
        super().__init__(parent)
        self._delay: int | None = None
        self._compact = compact
        self.setObjectName("LatencyBadge")
        self.setProperty("state", "none")
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10 if not compact else 8, 4, 11 if not compact else 8, 4)
        layout.setSpacing(6)
        self._dot = QLabel()
        self._dot.setObjectName("LatencyDot")
        self._dot.setFixedSize(7, 7)
        layout.addWidget(self._dot, 0, Qt.AlignmentFlag.AlignVCenter)
        self._value = AnimatedNumber("—", self, formatter=lambda value: f"{int(round(value))}")
        self._value.setObjectName("LatencyValue")
        layout.addWidget(self._value, 0, Qt.AlignmentFlag.AlignVCenter)
        self._unit = QLabel("")
        self._unit.setObjectName("LatencyUnit")
        layout.addWidget(self._unit, 0, Qt.AlignmentFlag.AlignVCenter)

    @property
    def delay(self) -> int | None:
        return self._delay

    def set_delay(self, delay: int | None, *, animate: bool = True, force_animate: bool = False) -> None:
        if delay == self._delay and not force_animate:
            return
        self._delay = delay
        state = latency_tier(delay)
        if delay is None:
            self._value.set_text("—")
            self._unit.setText("")
        elif delay <= 0:
            self._value.set_text(tr("Timeout"))
            self._unit.setText("")
        else:
            self._unit.setText("ms")
            self._value.set_value(float(delay), animate=animate)
        if self.property("state") != state:
            self.setProperty("state", state)
            self._dot.setProperty("state", state)
            for widget in (self, self._dot):
                widget.style().unpolish(widget)
                widget.style().polish(widget)
            self.update()


__all__ = ["LatencyBadge", "latency_tier"]
