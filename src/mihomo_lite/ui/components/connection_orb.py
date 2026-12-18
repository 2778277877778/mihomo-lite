"""ConnectionOrb: the visual centre of the dashboard.

One widget, four clearly different states:

* disconnected — cool, quiet glass sphere with a low-contrast power glyph
* connecting / disconnecting — amber energy arcs orbiting the sphere
* connected — mint-green core with an ice-blue rim and a slow breathing halo
* error — coral core with a steady, non-animated warning halo

The animation runs only while the orb is visible and the user has not asked
for reduced motion.  Everything is painted with QPainter (no QGraphicsEffect).
"""

from __future__ import annotations

import math
import time

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QKeyEvent,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from mihomo_lite.models.app_state import ConnectionState
from mihomo_lite.ui import motion, tokens

_POWER_ARC = 300.0  # degrees of the broken ring in the power glyph


class ConnectionOrb(QWidget):
    clicked = Signal()

    def __init__(self, parent: QWidget | None = None, *, diameter: int = 248) -> None:
        super().__init__(parent)
        self._state = ConnectionState.STOPPED
        self._diameter = diameter
        self._phase = 0.0
        self._hover = 0.0
        self._press = 0.0
        self._last_tick = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._tick)
        self._hover_anim = QPropertyAnimation(self, b"hover", self)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._press_anim = QPropertyAnimation(self, b"press", self)
        self._press_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setFixedSize(diameter, diameter)
        self.setAccessibleName("Connection")
        self.setToolTip("Connect")
        # The timer is owned by the widget; only run it while visible.
        self._ensure_animation()

    # -- public API --------------------------------------------------------
    @property
    def state(self) -> ConnectionState:
        return self._state

    def set_state(self, state: ConnectionState) -> None:
        if state is self._state:
            return
        self._state = state
        self.setProperty("state", state.value)
        self.setToolTip(state.label)
        self.setAccessibleDescription(state.label)
        self.setAccessibleName(state.label)
        self._ensure_animation()
        self.update()

    def set_theme(self, _theme: str) -> None:
        self.update()

    def set_diameter(self, diameter: int) -> None:
        """Resize the orb for compact windows without scaling its paint code."""
        diameter = max(168, min(300, int(diameter)))
        if diameter != self._diameter:
            self._diameter = diameter
            self.setFixedSize(diameter, diameter)
            self.updateGeometry()
            self.update()

    def sizeHint(self):  # noqa: N802 - Qt naming
        return QSize(self._diameter, self._diameter)

    def minimumSizeHint(self):  # noqa: N802 - Qt naming
        return QSize(self._diameter, self._diameter)

    # -- properties --------------------------------------------------------
    def get_hover(self) -> float:
        return self._hover

    def set_hover(self, value: float) -> None:
        self._hover = max(0.0, min(1.0, float(value)))
        self.update()

    hover = Property(float, get_hover, set_hover)

    def get_press(self) -> float:
        return self._press

    def set_press(self, value: float) -> None:
        self._press = max(0.0, min(1.0, float(value)))
        self.update()

    press = Property(float, get_press, set_press)

    # -- animation ---------------------------------------------------------
    def _needs_animation(self) -> bool:
        if not self.isVisible() or not motion.enabled():
            return False
        if self._state in (ConnectionState.CONNECTED, ConnectionState.STARTING, ConnectionState.STOPPING):
            return True
        return self._hover > 0.001

    def _ensure_animation(self) -> None:
        if self._needs_animation():
            if not self._timer.isActive():
                self._last_tick = time.monotonic()
                self._timer.start()
        elif self._timer.isActive():
            self._timer.stop()

    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(0.1, max(0.0, now - self._last_tick))
        self._last_tick = now
        speed = 0.42 if self._state is ConnectionState.CONNECTED else 0.95
        if self._state is ConnectionState.STOPPING:
            speed = -0.95
        self._phase = (self._phase + dt * speed) % (math.tau * 8)
        if not self._needs_animation():
            self._timer.stop()
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        self._last_tick = time.monotonic()
        self._ensure_animation()

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self._timer.stop()
        super().hideEvent(event)

    # -- input -------------------------------------------------------------
    def enterEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self._hover_anim.stop()
        self._hover_anim.setDuration(motion.duration("hover"))
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(1.0)
        self._hover_anim.start()
        self._ensure_animation()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self._hover_anim.stop()
        self._hover_anim.setDuration(motion.duration("hover"))
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt naming
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_anim.stop()
            self._press_anim.setDuration(motion.duration("instant"))
            self._press_anim.setStartValue(self._press)
            self._press_anim.setEndValue(1.0)
            self._press_anim.start()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt naming
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_anim.stop()
            self._press_anim.setDuration(motion.duration("base"))
            self._press_anim.setStartValue(self._press)
            self._press_anim.setEndValue(0.0)
            self._press_anim.start()
            if self.rect().contains(event.position().toPoint()):
                self.clicked.emit()
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt naming
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.clicked.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    # -- palette -----------------------------------------------------------
    def _palette(self, theme: str) -> dict[str, QColor]:
        """Return the semantic palette for the current state/theme."""
        dark = theme != "light"
        state = self._state
        if state is ConnectionState.CONNECTED:
            if dark:
                return {
                    "highlight": QColor("#7af0c4"),
                    "mid": QColor("#20a986"),
                    "deep": QColor("#0a4650"),
                    "halo": QColor("#4ade9c"),
                    "rim": QColor("#9bd8ff"),
                    "glyph": QColor("#f4fffb"),
                    "ring_a": QColor("#8ff3d0"),
                    "ring_b": QColor("#6ea8ff"),
                }
            return {
                "highlight": QColor("#b8f7de"),
                "mid": QColor("#33c79b"),
                "deep": QColor("#128f73"),
                "halo": QColor("#18ad7a"),
                "rim": QColor("#ffffff"),
                "glyph": QColor("#ffffff"),
                "ring_a": QColor("#2ecfa0"),
                "ring_b": QColor("#2f6feb"),
            }
        if state in (ConnectionState.STARTING, ConnectionState.STOPPING):
            if dark:
                return {
                    "highlight": QColor("#ffe0ac"),
                    "mid": QColor("#c98a2e"),
                    "deep": QColor("#5a3410"),
                    "halo": QColor("#f2b45c"),
                    "rim": QColor("#ffe3b3"),
                    "glyph": QColor("#fff8ea"),
                    "ring_a": QColor("#ffd18a"),
                    "ring_b": QColor("#8bbdff"),
                }
            return {
                "highlight": QColor("#fff0d2"),
                "mid": QColor("#eda53c"),
                "deep": QColor("#bc7412"),
                "halo": QColor("#e39a2d"),
                "rim": QColor("#ffffff"),
                "glyph": QColor("#ffffff"),
                "ring_a": QColor("#e8a13c"),
                "ring_b": QColor("#4a85f5"),
            }
        if state is ConnectionState.ERROR:
            if dark:
                return {
                    "highlight": QColor("#ffb6bf"),
                    "mid": QColor("#c9505f"),
                    "deep": QColor("#561a25"),
                    "halo": QColor("#ff6b7a"),
                    "rim": QColor("#ffc6cd"),
                    "glyph": QColor("#fff3f4"),
                    "ring_a": QColor("#ff8b97"),
                    "ring_b": QColor("#ff6b7a"),
                }
            return {
                "highlight": QColor("#ffd5d9"),
                "mid": QColor("#e26b77"),
                "deep": QColor("#b73745"),
                "halo": QColor("#dd4d5c"),
                "rim": QColor("#ffffff"),
                "glyph": QColor("#ffffff"),
                "ring_a": QColor("#dd4d5c"),
                "ring_b": QColor("#b06a06"),
            }
        # idle
        if dark:
            return {
                "highlight": QColor("#30455f"),
                "mid": QColor("#152235"),
                "deep": QColor("#0a121f"),
                "halo": QColor("#5b9bff"),
                "rim": QColor("#8fa9cc"),
                "glyph": QColor("#c6d7ee"),
                "ring_a": QColor("#6ea8ff"),
                "ring_b": QColor("#9bd8ff"),
            }
        return {
            "highlight": QColor("#ffffff"),
            "mid": QColor("#dbe5f3"),
            "deep": QColor("#b4c4db"),
            "halo": QColor("#5b8ff5"),
            "rim": QColor("#ffffff"),
            "glyph": QColor("#435a80"),
            "ring_a": QColor("#5b8ff5"),
            "ring_b": QColor("#9bd8ff"),
        }

    # -- painting ----------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme = tokens.active_theme()
        pal = self._palette(theme)
        dark = theme != "light"
        state = self._state

        side = min(self.width(), self.height())
        centre = QPointF(self.width() / 2, self.height() / 2)
        scale = 1.0 + 0.010 * self._hover - 0.028 * self._press
        radius = side / 2 - 24
        r = radius * scale
        cx, cy = centre.x(), centre.y()
        breathing = math.sin(self._phase * 1.4) if state is ConnectionState.CONNECTED else 0.0
        if state in (ConnectionState.STARTING, ConnectionState.STOPPING):
            pulse = 0.5 + 0.5 * math.sin(self._phase * 2.4)
        else:
            pulse = 0.5 + 0.5 * breathing

        # 1) halo ---------------------------------------------------------
        halo = QColor(pal["halo"])
        halo_alpha = {
            ConnectionState.CONNECTED: 92,
            ConnectionState.STARTING: 70,
            ConnectionState.STOPPING: 70,
            ConnectionState.ERROR: 68,
            ConnectionState.STOPPED: 34,
        }[state]
        halo_alpha = int(halo_alpha + self._hover * 26)
        halo_radius = r * (1.30 + (0.035 * breathing if state is ConnectionState.CONNECTED else 0.0))
        gradient = QRadialGradient(centre, halo_radius)
        gradient.setColorAt(0.0, tokens.with_alpha(halo, halo_alpha))
        gradient.setColorAt(0.52, tokens.with_alpha(halo, int(halo_alpha * 0.45)))
        gradient.setColorAt(0.82, tokens.with_alpha(halo, int(halo_alpha * 0.10)))
        gradient.setColorAt(1.0, tokens.with_alpha(halo, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawEllipse(centre, halo_radius, halo_radius)

        # 2) orbit rings (outside the sphere) -----------------------------
        self._paint_rings(painter, centre, r, pal, dark)

        # 3) soft drop shadow under the sphere -----------------------------
        shadow = QColor(0, 0, 0, 90 if dark else 44)
        if not dark:
            shadow = QColor(27, 42, 68, 46)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(shadow)
        painter.drawEllipse(
            QPointF(cx, cy + r * 0.09),
            r * 0.98,
            r * 0.98,
        )

        # 4) sphere body ---------------------------------------------------
        body = QRectF(cx - r, cy - r, r * 2, r * 2)
        body_grad = QRadialGradient(
            QPointF(cx - r * 0.38, cy - r * 0.44),
            r * 1.75,
            QPointF(cx - r * 0.15, cy - r * 0.1),
        )
        body_grad.setColorAt(0.0, pal["highlight"])
        body_grad.setColorAt(0.40, pal["mid"])
        body_grad.setColorAt(0.88, pal["deep"])
        body_grad.setColorAt(1.0, tokens.with_alpha(pal["deep"], 255))
        painter.setBrush(body_grad)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(body)

        # 5) inner specular highlight, clipped to the sphere ---------------
        painter.save()
        clip = QPainterPath()
        clip.addEllipse(body)
        painter.setClipPath(clip)
        inner = QRadialGradient(
            QPointF(cx - r * 0.36, cy - r * 0.50), r * 0.78,
            QPointF(cx - r * 0.22, cy - r * 0.28),
        )
        spec_alpha = 84 if dark else 170
        inner.setColorAt(0.0, QColor(255, 255, 255, spec_alpha))
        inner.setColorAt(0.45, QColor(255, 255, 255, int(spec_alpha * 0.22)))
        inner.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(inner)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(body)
        # bottom-right bounce light
        bounce = QRadialGradient(
            QPointF(cx + r * 0.55, cy + r * 0.62), r * 0.80
        )
        bounce.setColorAt(0.0, tokens.with_alpha(pal["rim"], 42 if dark else 98))
        bounce.setColorAt(1.0, tokens.with_alpha(pal["rim"], 0))
        painter.setBrush(bounce)
        painter.drawEllipse(body)
        painter.restore()

        # 6) rim highlight -------------------------------------------------
        rim_grad = QLinearGradient(cx - r, cy - r, cx + r, cy + r)
        rim_grad.setColorAt(0.0, tokens.with_alpha(pal["rim"], 128 if dark else 230))
        rim_grad.setColorAt(0.42, tokens.with_alpha(QColor(255, 255, 255), 26 if dark else 80))
        rim_grad.setColorAt(1.0, tokens.with_alpha(pal["rim"], 44 if dark else 140))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(rim_grad, 1.6))
        painter.drawEllipse(body.adjusted(0.8, 0.8, -0.8, -0.8))

        # 7) power glyph ---------------------------------------------------
        glyph_opacity = 1.0
        if state in (ConnectionState.STARTING, ConnectionState.STOPPING):
            glyph_opacity = 0.62 + 0.38 * pulse
        painter.save()
        painter.setOpacity(glyph_opacity)
        self._paint_glyph(painter, centre, r, pal, state)
        painter.restore()

        # 8) focus ring for keyboard users ---------------------------------
        if self.hasFocus():
            focus = QColor(tokens.palette(theme)["accent"])
            focus.setAlpha(190 if dark else 170)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(focus, 2.0))
            painter.drawEllipse(centre, r + 9, r + 9)

    def _paint_rings(self, painter: QPainter, centre: QPointF, r: float, pal: dict[str, QColor], dark: bool) -> None:
        state = self._state
        angle = math.degrees(self._phase) % 360.0
        ring_r = r * 1.105
        rect = QRectF(centre.x() - ring_r, centre.y() - ring_r, ring_r * 2, ring_r * 2)

        # Base hairline ring.
        base = QColor(255, 255, 255, 26 if dark else 120)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(base, 1.0))
        painter.drawEllipse(rect)

        if state is ConnectionState.STOPPED:
            # A single quiet arc marks the top so the sphere does not read as flat.
            pen = QPen(tokens.with_alpha(pal["ring_a"], 130 if dark else 150), 2.0)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawArc(rect, int(72 * 16), int(56 * 16))
            return
        if state is ConnectionState.ERROR:
            pen = QPen(tokens.with_alpha(pal["ring_a"], 165), 2.2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawArc(rect, int(120 * 16), int(300 * 16))
            return

        # Connected: two long, slowly counter-rotating arcs.
        if state is ConnectionState.CONNECTED:
            arcs = (
                (angle, 104, pal["ring_a"], 220, 2.2),
                (-angle * 0.62 + 140, 62, pal["ring_b"], 150, 1.8),
            )
            for start, span, colour, alpha, width in arcs:
                pen = QPen(tokens.with_alpha(colour, alpha if dark else min(235, alpha + 15)), width)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                painter.setPen(pen)
                painter.drawArc(rect, int(-start * 16), int(-span * 16))
        else:
            # Connecting: three amber arcs chasing around the sphere.
            span = 58 if state is ConnectionState.STARTING else 44
            for index, offset in enumerate((0, 120, 240)):
                start = angle + offset * (1 if state is ConnectionState.STARTING else -1)
                alpha = (215, 120, 64)[index]
                pen = QPen(tokens.with_alpha(pal["ring_a"], alpha), 2.4)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                painter.setPen(pen)
                painter.drawArc(rect, int(-start * 16), int(-span * 16))

    def _paint_glyph(self, painter: QPainter, centre: QPointF, r: float, pal: dict[str, QColor], state: ConnectionState) -> None:
        """Draw a power symbol, or a small communication glyph when connected."""
        glyph_r = r * 0.225
        colour = pal["glyph"]
        if state is ConnectionState.ERROR:
            # A rounded vertical stroke + dot reads faster than a power icon for errors.
            pen = QPen(colour, r * 0.075)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(QPointF(centre.x(), centre.y() - glyph_r * 1.05), QPointF(centre.x(), centre.y() + glyph_r * 0.20))
            painter.setBrush(colour)
            painter.setPen(Qt.PenStyle.NoPen)
            dot_r = r * 0.052
            painter.drawEllipse(QPointF(centre.x(), centre.y() + glyph_r * 0.78), dot_r, dot_r)
            return

        if state is ConnectionState.CONNECTED:
            # Linked-node glyph: two overlapping rings joined by a soft bridge.
            pen = QPen(colour, r * 0.058)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            dx = glyph_r * 0.50
            ring = glyph_r * 0.72
            painter.drawEllipse(QPointF(centre.x() - dx, centre.y() + glyph_r * 0.04), ring, ring)
            painter.drawEllipse(QPointF(centre.x() + dx, centre.y() - glyph_r * 0.04), ring, ring)
            painter.drawLine(QPointF(centre.x() - dx + ring * 0.70, centre.y() + glyph_r * 0.04),
                             QPointF(centre.x() + dx - ring * 0.70, centre.y() - glyph_r * 0.04))
            return

        # Power symbol: broken ring + vertical bar.
        box = QRectF(centre.x() - glyph_r, centre.y() - glyph_r, glyph_r * 2, glyph_r * 2)
        box.translate(0, glyph_r * 0.12)
        pen = QPen(colour, r * 0.058)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        # QPainter angles: 0° = 3 o'clock, counter-clockwise positive.
        start_angle = 90 + _POWER_ARC / 2
        painter.drawArc(box, int(start_angle * 16), int(-_POWER_ARC * 16))
        top = box.top() - glyph_r * 0.34
        painter.drawLine(
            QPointF(centre.x(), top), QPointF(centre.x(), centre.y() + glyph_r * 0.16)
        )


__all__ = ["ConnectionOrb"]
