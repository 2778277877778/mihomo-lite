"""TransitionContainer: cross-fade page changes without re-rendering the page.

Snapshotting the outgoing page once and fading that single pixmap is far
cheaper than wrapping a page in QGraphicsOpacityEffect.  Under reduced motion
(or offscreen) the switch is instant.
"""

from __future__ import annotations

import os

from PySide6.QtCore import QEasingCurve, QRect, Qt, QVariantAnimation
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QStackedWidget, QWidget

from mihomo_lite.ui import motion


class _FadeOverlay(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pixmap = QPixmap()
        self._opacity = 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.hide()

    def set_snapshot(self, pixmap: QPixmap) -> None:
        self._pixmap = pixmap
        self._opacity = 1.0
        self.update()

    def set_opacity(self, value: float) -> None:
        self._opacity = max(0.0, min(1.0, float(value)))
        self.update()

    def clear(self) -> None:
        self._pixmap = QPixmap()
        self._opacity = 0.0
        self.hide()
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if self._pixmap.isNull() or self._opacity <= 0.0:
            return
        painter = QPainter(self)
        painter.setOpacity(self._opacity)
        painter.drawPixmap(self.rect(), self._pixmap)
        painter.end()


class TransitionContainer(QStackedWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._overlay = _FadeOverlay(self)
        self._animation: QVariantAnimation | None = None
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setObjectName("PageStack")

    def set_current_widget(self, page: QWidget, *, animate: bool = True) -> None:
        current = self.currentWidget()
        if current is page:
            return
        can_animate = (
            animate
            and current is not None
            and self.isVisible()
            and motion.enabled()
            and os.environ.get("QT_QPA_PLATFORM") != "offscreen"
        )
        snapshot: QPixmap | None = None
        if can_animate:
            self._stop_fade()
            if self.width() > 0 and self.height() > 0:
                snapshot = self.grab(QRect(0, 0, self.width(), self.height()))
        else:
            self._stop_fade()
        self.setCurrentWidget(page)
        if snapshot is None:
            return
        self._overlay.setGeometry(self.rect())
        self._overlay.set_snapshot(snapshot)
        self._overlay.show()
        self._overlay.raise_()
        animation = QVariantAnimation(self)
        animation.setDuration(motion.duration("page"))
        animation.setStartValue(1.0)
        animation.setEndValue(0.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.valueChanged.connect(lambda value: self._overlay.set_opacity(float(value)))
        animation.finished.connect(lambda anim=animation: self._finish_fade(anim))
        self._animation = animation
        animation.start()

    def _stop_fade(self) -> None:
        animation = self._animation
        self._animation = None
        if animation is not None:
            animation.stop()
            animation.deleteLater()
        self._overlay.clear()

    def _finish_fade(self, animation: QVariantAnimation | None) -> None:
        if animation is not self._animation:
            return
        self._overlay.clear()
        self._animation = None
        if animation is not None:
            animation.deleteLater()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if self._animation is not None:
            self._stop_fade()
        super().resizeEvent(event)
        self._overlay.setGeometry(self.rect())


__all__ = ["TransitionContainer"]
