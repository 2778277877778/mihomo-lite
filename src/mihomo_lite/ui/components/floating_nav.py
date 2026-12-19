"""FloatingNav: a segmented glass pill with a sliding active indicator.

Reused for routing mode on Rules and the time-range switch on Statistics.  The
indicator is one lightweight child widget animated with QPropertyAnimation, so
switching does not rebuild controls or repaint the whole page.
"""

from __future__ import annotations

from PySide6.QtCore import (
    QEasingCurve,
    QParallelAnimationGroup,
    QPropertyAnimation,
    QRect,
    Qt,
    Signal,
)
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QSizePolicy, QWidget

from mihomo_lite.ui import motion
from mihomo_lite.ui.components.panel import GlassButton


class _Indicator(QWidget):
    """Painted by the parent's palette; sits behind the transparent buttons."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen

        from mihomo_lite.ui import tokens

        theme = tokens.active_theme()
        dark = theme != "light"
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(0.5, 0.5, -0.5, -0.5)
        accent = tokens.accent(theme, "blue")
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        if dark:
            gradient.setColorAt(0.0, tokens.with_alpha(accent, 116))
            gradient.setColorAt(1.0, tokens.with_alpha(accent, 58))
            border = QColor(255, 255, 255, 44)
            top = QColor(255, 255, 255, 34)
        else:
            gradient.setColorAt(0.0, QColor(255, 255, 255, 252))
            gradient.setColorAt(1.0, QColor(244, 248, 255, 248))
            border = QColor(47, 111, 235, 52)
            top = QColor(255, 255, 255, 230)
        painter.setPen(QPen(border, 1.0))
        painter.setBrush(gradient)
        painter.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        # soft top sheen
        sheen = QLinearGradient(rect.topLeft(), rect.topRight())
        sheen.setColorAt(0.0, QColor(255, 255, 255, 0))
        sheen.setColorAt(0.3, top)
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(sheen)
        painter.drawRoundedRect(rect.adjusted(rect.height() * 0.35, 0.6, -rect.height() * 0.35, -rect.height() + 2.0), 1, 1)
        painter.end()


class FloatingNav(QFrame):
    changed = Signal(str)

    def __init__(
        self,
        items: list[tuple[str, str]],
        parent: QWidget | None = None,
        *,
        value: str | None = None,
        min_item_width: int = 78,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("FloatingNav")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self._items = list(items)
        self._value = value or (self._items[0][0] if self._items else "")
        self._buttons: dict[str, QPushButton] = {}
        self._indicator = _Indicator(self)
        self._indicator.lower()
        self._group = QParallelAnimationGroup(self)
        self._indicator_anim: QPropertyAnimation | None = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(2)
        for key, label in self._items:
            button = GlassButton(label, self, variant="ghost")
            button.setObjectName("FloatingNavButton")
            button.setCheckable(True)
            button.setAutoExclusive(False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setMinimumWidth(min_item_width)
            button.setMinimumHeight(32)
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            # Mirror the sidebar: the selection moves as soon as the button is
            # pressed, not only after the mouse is released.
            button.pressed.connect(lambda k=key: self._activate(k, emit=True))
            layout.addWidget(button, 1)
            self._buttons[key] = button
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self._sync_checks()
        self._indicator_anim = QPropertyAnimation(self._indicator, b"geometry", self)
        self._indicator_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._indicator_anim.setDuration(motion.duration("base"))

    # -- public API --------------------------------------------------------
    @property
    def value(self) -> str:
        return self._value

    def button(self, key: str) -> QPushButton | None:
        return self._buttons.get(key)

    def buttons(self) -> list[QPushButton]:
        return list(self._buttons.values())

    def set_value(self, key: str, *, animate: bool = True) -> None:
        if key not in self._buttons or key == self._value:
            return
        self._value = key
        self._sync_checks()
        self._move_indicator(animate=animate)

    def _activate(self, key: str, *, emit: bool) -> None:
        if key not in self._buttons:
            return
        changed = key != self._value
        self._value = key
        self._sync_checks()
        self._move_indicator(animate=True)
        if changed and emit:
            self.changed.emit(key)

    def _sync_checks(self) -> None:
        for key, button in self._buttons.items():
            button.setChecked(key == self._value)
            button.setProperty("active", key == self._value)
            button.style().unpolish(button)
            button.style().polish(button)

    # -- geometry ----------------------------------------------------------
    def _target_rect(self) -> QRect:
        button = self._buttons.get(self._value)
        if button is None:
            return QRect()
        return button.geometry()

    def _move_indicator(self, *, animate: bool) -> None:
        target = self._target_rect()
        if target.isNull() or self._indicator_anim is None:
            return
        self._indicator_anim.stop()
        if not animate or not motion.enabled() or not self.isVisible():
            self._indicator.setGeometry(target)
            self._indicator.show()
            self._indicator.lower()
            return
        self._indicator.setGeometry(self._indicator.geometry() if not self._indicator.geometry().isEmpty() else target)
        self._indicator.show()
        self._indicator_anim.setDuration(motion.duration("base"))
        self._indicator_anim.setStartValue(self._indicator.geometry())
        self._indicator_anim.setEndValue(target)
        self._indicator_anim.start()
        self._indicator.lower()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        target = self._target_rect()
        if not target.isNull():
            self._indicator_anim.stop() if self._indicator_anim is not None else None
            self._indicator.setGeometry(target)
            self._indicator.lower()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        target = self._target_rect()
        if not target.isNull():
            self._indicator.setGeometry(target)
            self._indicator.show()
            self._indicator.lower()

    def sizeHint(self):  # noqa: N802 - Qt naming
        from PySide6.QtCore import QSize

        width = 8 + sum(max(78, b.sizeHint().width()) + 2 for b in self._buttons.values())
        return QSize(width, 42)


#: Public name used in the design-system documentation.
FloatingNavigation = FloatingNav

__all__ = ["FloatingNav", "FloatingNavigation"]
