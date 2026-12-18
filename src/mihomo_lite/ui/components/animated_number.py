"""AnimatedNumber: smooth numeric transitions for live metrics."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Property, QEasingCurve, QPropertyAnimation
from PySide6.QtWidgets import QLabel, QSizePolicy, QWidget

from mihomo_lite.ui import motion


class AnimatedNumber(QLabel):
    """A label that eases from its current value to a new value.

    Formatting is delegated to a callable so the same widget serves bytes/s,
    milliseconds, percentages and durations.  When the user prefers reduced
    motion (or the widget is hidden) the target is applied immediately.
    """

    def __init__(
        self,
        text: str = "0",
        parent: QWidget | None = None,
        *,
        formatter: Callable[[float], str] | None = None,
        duration: str | int = "number",
        threshold: float = 0.0,
    ) -> None:
        super().__init__(text, parent)
        self._formatter = formatter
        self._duration = duration
        self._threshold = threshold
        self._value = 0.0
        self._target = 0.0
        self._has_value = False
        self._static = True
        self._animation = QPropertyAnimation(self, b"displayValue", self)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    # -- Qt property -------------------------------------------------------
    def get_display_value(self) -> float:
        return self._value

    def set_display_value(self, value: float) -> None:
        self._value = float(value)
        self._render_value(self._value)

    def _render_value(self, value: float) -> None:
        if self._formatter is not None:
            super().setText(self._formatter(value))

    displayValue = Property(float, get_display_value, set_display_value)

    @property
    def value(self) -> float:
        return self._target if self._has_value else 0.0

    def set_value(
        self,
        value: float,
        formatter: Callable[[float], str] | None = None,
        *,
        animate: bool = True,
    ) -> None:
        if formatter is not None:
            self._formatter = formatter
        value = float(value)
        self._target = value
        self._has_value = True
        self._static = False
        self._animation.stop()
        if (
            not animate
            or not motion.enabled()
            or not self.isVisible()
            or (self._threshold > 0 and abs(value - self._value) <= self._threshold)
        ):
            self.set_display_value(value)
            return
        self._animation.setDuration(motion.duration(self._duration))
        self._animation.setStartValue(self._value)
        self._animation.setEndValue(value)
        self._animation.start()

    def set_text(self, text: str) -> None:
        """Show a non-numeric state such as an em dash or "timeout"."""
        self._animation.stop()
        self._static = True
        self._has_value = False
        self._target = 0.0
        super().setText(text)

    def snap(self, value: float) -> None:
        self._animation.stop()
        self._value = float(value)
        self._target = float(value)
        self._has_value = True
        self._static = False
        if self._formatter is not None:
            super().setText(self._formatter(self._value))

    def setText(self, text: str) -> None:  # noqa: N802 - Qt naming
        # Translation walkers call setText; keep the numeric mode intact.
        self.set_text(text)

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt naming
        # Do not keep an offscreen animation running; jump to the final value.
        if self._animation.state() == QPropertyAnimation.State.Running:
            self._animation.stop()
            self.set_display_value(self._target)
        super().hideEvent(event)


__all__ = ["AnimatedNumber"]
