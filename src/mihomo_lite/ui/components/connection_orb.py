"""ConnectionOrb: the glowing voice-orb centrepiece of the dashboard.

One widget, four clearly different moods built from the same luminous
material:

* disconnected  - a calm, static pearl / periwinkle / lilac aurora orb
* connecting    - warm amber and rose light moving faster through the sphere
* connected     - a flowing mint / aqua / ice-blue orb breathing with a slow glow
* error         - a static coral and rose orb with a steady glow

The look is a soft, translucent light orb: layered colour fields drift inside
a clipped sphere, a bright bloom and specular sheen float on top, and a
tinted halo spills past the edge.  There are no orbit rings or hard outlines -
state is carried by colour, motion and the text next to the orb.

Only a live session animates.  Disconnected and error orbs are static (phase
0, no timer); connected and connecting/stopping orbs drift at 20-25 fps while
visible, the window is active and not minimised, and motion is enabled.
Hover and press still give immediate static scale/brightness feedback, and
reduced motion leaves one static frame.  Everything is painted with QPainter
(radial gradients only, no QGraphicsEffect); the animation is decorative and
never affects connection state.
"""

from __future__ import annotations

import math
import time

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QEvent,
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

# Each drifting colour field is described by stable, hand-tuned constants so
# the composition at phase 0 already looks balanced and the motion never
# collapses into a single blob:
# (base_x, base_y, orbit_x, orbit_y, speed, phase, radius, aspect, angle, spin)
# Positions and radii are fractions of the sphere radius.
_FLOW_FIELDS = (
    (-0.34, -0.24, 0.20, 0.16, 0.62, 0.20, 0.82, 0.72, 0.55, 0.14),
    (0.30, -0.30, 0.17, 0.19, -0.51, 1.70, 0.70, 0.88, -0.40, -0.12),
    (0.36, 0.28, 0.19, 0.15, 0.57, 3.10, 0.74, 0.80, 0.90, 0.10),
    (-0.36, 0.34, 0.18, 0.14, -0.46, 4.40, 0.66, 0.74, -0.70, -0.11),
    (0.04, -0.44, 0.24, 0.12, 0.68, 5.30, 0.58, 0.90, 0.10, 0.13),
    (-0.02, 0.46, 0.22, 0.12, -0.58, 2.30, 0.50, 0.82, 0.30, -0.08),
)
_VEIL_FIELD = (-0.18, -0.08, 0.22, 0.18, 0.38, 1.00, 0.52, 0.85, 0.20, 0.16)

_WINDOW_EVENTS = {
    QEvent.Type.WindowActivate,
    QEvent.Type.WindowDeactivate,
    QEvent.Type.WindowStateChange,
    QEvent.Type.Show,
    QEvent.Type.Hide,
}

_SPEED_BY_STATE = {
    ConnectionState.STOPPED: 0.0,
    ConnectionState.CONNECTED: 1.30,
    ConnectionState.STARTING: 2.50,
    ConnectionState.STOPPING: -2.50,
    ConnectionState.ERROR: 0.0,
}
# Only a live session moves: disconnected and error orbs stay as a calm,
# static light.  Hover/press still give immediate static feedback.
_DYNAMIC_STATES = frozenset(
    {ConnectionState.CONNECTED, ConnectionState.STARTING, ConnectionState.STOPPING}
)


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
        self._watched_window: QWidget | None = None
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
        # The halo must show the hero glass underneath, never a widget fill.
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setFixedSize(diameter, diameter)
        self.setAccessibleName("Connection")
        self.setToolTip("Connect")
        # The timer is owned by the widget; it only runs for a live session
        # (connected / starting / stopping) while visible, the window is
        # active and motion is allowed.  Disconnected and error stay static.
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
        if state in _DYNAMIC_STATES:
            self._last_tick = time.monotonic()
        else:
            # Disconnected / error show the deterministic, hand-tuned static
            # composition at phase 0 (and stop the timer immediately).
            self._phase = 0.0
        self._timer.setInterval(self._frame_interval())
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
    def _window_active(self) -> bool:
        window = self.window()
        if window is None:
            return False
        if not window.isVisible() or window.isMinimized():
            return False
        return bool(window.isActiveWindow())

    def _frame_interval(self) -> int:
        # 25 fps while switching (snappy feedback), 20 fps for the slow
        # connected drift; nothing ticks at all when static.
        if self._state in (ConnectionState.STARTING, ConnectionState.STOPPING):
            return 40
        return 50

    def _needs_animation(self) -> bool:
        if self._state not in _DYNAMIC_STATES:
            return False
        if not self.isVisible() or not motion.enabled():
            return False
        return self._window_active()

    def _ensure_animation(self) -> None:
        if self._needs_animation():
            if not self._timer.isActive():
                self._last_tick = time.monotonic()
                self._timer.start()
        elif self._timer.isActive():
            self._timer.stop()

    def _watch_window(self) -> None:
        window = self.window()
        if window is self._watched_window:
            return
        if self._watched_window is not None:
            try:
                self._watched_window.removeEventFilter(self)
            except RuntimeError:
                pass
        self._watched_window = window
        if window is not None:
            window.installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt naming
        if obj is self._watched_window and event.type() in _WINDOW_EVENTS:
            if self._needs_animation():
                self._last_tick = time.monotonic()
                self._ensure_animation()
            else:
                self._timer.stop()
        return super().eventFilter(obj, event)

    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(0.1, max(0.0, now - self._last_tick))
        self._last_tick = now
        if not self._needs_animation():
            self._timer.stop()
            return
        speed = _SPEED_BY_STATE.get(self._state, 1.30)
        speed *= 1.0 + 0.75 * self._hover
        self._phase = (self._phase + dt * speed) % (math.tau * 16)
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        self._watch_window()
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
    def _palette(self, theme: str) -> dict[str, object]:
        """Return the luminous colour set for the current state and theme."""
        dark = theme != "light"
        state = self._state
        if state is ConnectionState.CONNECTED:
            if dark:
                return {
                    "core": QColor("#f1fff9"),
                "tint": QColor("#8ff0d5"),
                "mid": QColor("#23927f"),
                "edge": QColor("#083f3c"),
                "shore": QColor("#245d7a"),
                "glow": QColor("#45e0b6"),
                "glow2": QColor("#86e6d2"),
                "rim": QColor("#e8fff9"),
                "shadow": QColor("#020c14"),
                "blob_alpha": 166,
                "bloom_alpha": 156,
                "spec_alpha": 122,
                "veil_alpha": 62,
                "flow": [
                    QColor("#37e0ad"),
                    QColor("#6eefc8"),
                    QColor("#78d6ff"),
                    QColor("#4ec7a6"),
                    QColor("#a8f8dd"),
                    QColor("#b6ffe9"),
                ],
                }
            return {
                "core": QColor("#ffffff"),
                "tint": QColor("#eafff7"),
                "mid": QColor("#b4f0dc"),
                "edge": QColor("#7bd4bd"),
                "shore": QColor("#a8d7ee"),
                "glow": QColor("#4fd3b1"),
                "glow2": QColor("#86e6d2"),
                "rim": QColor("#ffffff"),
                "shadow": QColor("#427aa4"),
                "blob_alpha": 160,
                "bloom_alpha": 112,
                "spec_alpha": 170,
                "veil_alpha": 58,
                "flow": [
                    QColor("#37cba6"),
                    QColor("#6fe0c2"),
                    QColor("#8bd7ff"),
                    QColor("#55c9ac"),
                    QColor("#a6f0e0"),
                    QColor("#78b8ff"),
                ],
            }
        if state in (ConnectionState.STARTING, ConnectionState.STOPPING):
            if dark:
                return {
                    "core": QColor("#fff8e9"),
                    "tint": QColor("#ffd08a"),
                    "mid": QColor("#b16a24"),
                    "edge": QColor("#3c1f09"),
                    "shore": QColor("#823a46"),
                    "glow": QColor("#ffb454"),
                    "glow2": QColor("#ff8a6b"),
                    "rim": QColor("#fff1dc"),
                    "shadow": QColor("#130a02"),
                    "blob_alpha": 166,
                    "bloom_alpha": 162,
                    "spec_alpha": 124,
                    "veil_alpha": 64,
                    "flow": [
                        QColor("#ffb44f"),
                        QColor("#ffd48e"),
                        QColor("#ff8f6a"),
                        QColor("#ffdca8"),
                        QColor("#b99aff"),
                        QColor("#ffc07a"),
                    ],
                }
            return {
                "core": QColor("#fffdf8"),
                "tint": QColor("#fff1e0"),
                "mid": QColor("#ffd3a4"),
                "edge": QColor("#ecaa70"),
                "shore": QColor("#ff9f95"),
                "glow": QColor("#ffb454"),
                "glow2": QColor("#ff987f"),
                "rim": QColor("#ffffff"),
                "shadow": QColor("#b0784a"),
                "blob_alpha": 160,
                "bloom_alpha": 112,
                "spec_alpha": 172,
                "veil_alpha": 60,
                "flow": [
                    QColor("#ffb347"),
                    QColor("#ffd08a"),
                    QColor("#ff906e"),
                    QColor("#ffc7a6"),
                    QColor("#a9b8ff"),
                    QColor("#ffe3a8"),
                ],
            }
        if state is ConnectionState.ERROR:
            if dark:
                return {
                    "core": QColor("#fff2f3"),
                    "tint": QColor("#ff9aa5"),
                    "mid": QColor("#9a2f42"),
                    "edge": QColor("#360d18"),
                    "shore": QColor("#5e2552"),
                    "glow": QColor("#ff5f73"),
                    "glow2": QColor("#ff8e7a"),
                    "rim": QColor("#ffe8ea"),
                    "shadow": QColor("#100305"),
                    "blob_alpha": 162,
                    "bloom_alpha": 156,
                    "spec_alpha": 122,
                    "veil_alpha": 62,
                    "flow": [
                        QColor("#ff5f73"),
                        QColor("#ff8c7c"),
                        QColor("#ffb1bf"),
                        QColor("#c27bff"),
                        QColor("#ffd0b4"),
                        QColor("#ff9e9e"),
                    ],
                }
            return {
                "core": QColor("#fffafb"),
                "tint": QColor("#ffe9ee"),
                "mid": QColor("#ffc0cb"),
                "edge": QColor("#e77e90"),
                "shore": QColor("#ffb0a0"),
                "glow": QColor("#ff6b7a"),
                "glow2": QColor("#ff9a8a"),
                "rim": QColor("#ffffff"),
                "shadow": QColor("#b05a66"),
                "blob_alpha": 160,
                "bloom_alpha": 112,
                "spec_alpha": 172,
                "veil_alpha": 60,
                "flow": [
                    QColor("#ff6278"),
                    QColor("#ff8e82"),
                    QColor("#ffb6c6"),
                    QColor("#ffd0bd"),
                    QColor("#c58bff"),
                    QColor("#ffe3e8"),
                ],
            }
        # Idle: pearl / periwinkle / lilac aurora.
        if dark:
            return {
                "core": QColor("#eef5ff"),
                "tint": QColor("#90a8ff"),
                "mid": QColor("#4c58cf"),
                "edge": QColor("#171b5a"),
                "shore": QColor("#592c8c"),
                "glow": QColor("#6f7dff"),
                "glow2": QColor("#ff62c4"),
                "rim": QColor("#dbe8ff"),
                "shadow": QColor("#030614"),
                "blob_alpha": 164,
                "bloom_alpha": 156,
                "spec_alpha": 122,
                "veil_alpha": 64,
                "flow": [
                    QColor("#4f8bff"),
                    QColor("#7a6dff"),
                    QColor("#c07dff"),
                    QColor("#ff6ec7"),
                    QColor("#39d7ff"),
                    QColor("#ffb56e"),
                ],
            }
        return {
            "core": QColor("#ffffff"),
            "tint": QColor("#eaf0ff"),
            "mid": QColor("#b9c7ff"),
            "edge": QColor("#8799ff"),
            "shore": QColor("#dbb4ff"),
            "glow": QColor("#7d8dff"),
            "glow2": QColor("#ff9bd4"),
            "rim": QColor("#ffffff"),
            "shadow": QColor("#4f5fc7"),
            "blob_alpha": 162,
            "bloom_alpha": 112,
            "spec_alpha": 170,
            "veil_alpha": 58,
            "flow": [
                QColor("#5a8bff"),
                QColor("#7e77ff"),
                QColor("#bd85ff"),
                QColor("#ff9bd0"),
                QColor("#7cdcff"),
                QColor("#ffd2b8"),
            ],
        }

    # -- painting ----------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme = tokens.active_theme()
        pal = self._palette(theme)
        dark = theme != "light"
        state = self._state

        side = float(min(self.width(), self.height()))
        centre = QPointF(self.width() / 2.0, self.height() / 2.0)
        phase = self._phase
        hover = self._hover
        press = self._press

        # Breathing is slow for idle/connected and a little quicker while busy.
        speed = _SPEED_BY_STATE.get(state, 0.70)
        breathe = math.sin(phase * 1.15 + 0.4)
        if state is ConnectionState.STARTING:
            breathe = math.sin(phase * 1.9)
        elif state is ConnectionState.STOPPING:
            breathe = math.sin(-phase * 1.9)
        breath_amp = {
            ConnectionState.CONNECTED: 0.016,
            ConnectionState.STARTING: 0.012,
            ConnectionState.STOPPING: 0.012,
            ConnectionState.ERROR: 0.006,
            ConnectionState.STOPPED: 0.009,
        }[state]
        scale = 1.0 + 0.018 * hover - 0.032 * press + breath_amp * breathe
        # 0.375 leaves enough room for the softly animated halo and rim bloom
        # to fade to zero inside the square widget bounds on every state.
        r = side * 0.375 * scale

        self._paint_halo(painter, centre, r, pal, dark, hover, phase, speed)
        self._paint_body(painter, centre, r, pal, dark, phase, speed, hover, breathe, state)
        self._paint_rim_glow(painter, centre, r, pal, dark, hover, breathe)
        self._paint_focus(painter, centre, r, theme, dark)

    # 1) Outer iridescent halo --------------------------------------------
    def _paint_halo(
        self,
        painter: QPainter,
        centre: QPointF,
        r: float,
        pal: dict[str, object],
        dark: bool,
        hover: float,
        phase: float,
        speed: float,
    ) -> None:
        glow = pal["glow"]
        glow2 = pal["glow2"]
        assert isinstance(glow, QColor) and isinstance(glow2, QColor)
        cx, cy = centre.x(), centre.y()

        # Three offset colour glows give the halo an iridescent edge rather than
        # one flat neon ring.  Their centres and radii are kept inside 1.30 r
        # so the aura reaches zero before the widget boundary (never a square
        # clip against the hero glass).
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        base_alpha = 88 if dark else 46
        drift = 0.10 * math.sin(phase * 0.55 * max(0.4, abs(speed)))
        for colour, ang, power, weight in (
            (glow, 0.0 + drift, 1.20, 1.0),
            (glow2, 2.35 - drift * 1.6, 1.18, 0.68),
            (glow, 4.45 + drift * 0.8, 1.16, 0.46),
        ):
            gx = cx + math.cos(ang) * r * 0.10
            gy = cy + math.sin(ang) * r * 0.10
            radius = r * (power + 0.010 * math.sin(phase * 0.8 + ang))
            alpha = base_alpha * weight * (1.0 + 0.30 * hover)
            grad = QRadialGradient(QPointF(gx, gy), radius)
            grad.setColorAt(0.0, tokens.with_alpha(colour, 0))
            grad.setColorAt(0.70, tokens.with_alpha(colour, 0))
            grad.setColorAt(0.80, tokens.with_alpha(colour, int(alpha * 0.52)))
            grad.setColorAt(0.86, tokens.with_alpha(colour, int(alpha)))
            grad.setColorAt(0.93, tokens.with_alpha(colour, int(alpha * 0.30)))
            grad.setColorAt(1.0, tokens.with_alpha(colour, 0))
            painter.setBrush(grad)
            painter.drawEllipse(QPointF(gx, gy), radius, radius)
        painter.restore()

    # 2) Sphere body: coloured base, drifting light fields, bloom, sheen ----
    def _paint_body(
        self,
        painter: QPainter,
        centre: QPointF,
        r: float,
        pal: dict[str, object],
        dark: bool,
        phase: float,
        speed: float,
        hover: float,
        breathe: float,
        state: ConnectionState,
    ) -> None:
        cx, cy = centre.x(), centre.y()
        body = QRectF(cx - r, cy - r, r * 2.0, r * 2.0)
        core = pal["core"]
        tint = pal["tint"]
        mid = pal["mid"]
        edge = pal["edge"]
        shore = pal["shore"]
        rim = pal["rim"]
        flow = pal["flow"]
        assert isinstance(flow, list)
        for value in (core, tint, mid, edge, shore, rim):
            assert isinstance(value, QColor)

        # Base pearl / saturation gradient.
        base = QRadialGradient(
            QPointF(cx - r * 0.28, cy - r * 0.34),
            r * 1.72,
            QPointF(cx - r * 0.04, cy + r * 0.04),
        )
        base.setColorAt(0.0, core)
        base.setColorAt(0.34, tint)
        base.setColorAt(0.72, mid)
        base.setColorAt(1.0, edge)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(base)
        painter.drawEllipse(body)

        painter.save()
        clip = QPainterPath()
        clip.addEllipse(body)
        painter.setClipPath(clip)

        # Drifting colour fields (soft, slightly tilted ellipses).  They are
        # blended normally so the pastel / jewel colours stay readable instead
        # of clipping to white; bloom and sheen are added on top afterwards.
        pulse = 1.0 + 0.08 * hover
        blob_alpha = float(pal["blob_alpha"])
        # Use an effective angular phase so busy states visibly move faster
        # even when a single frame is requested.
        eff_phase = phase * (0.82 + 0.30 * min(2.2, abs(speed)))
        # A little extra travel makes the connected drift clearly readable at
        # 20 fps without the colour fields leaving the clipped sphere.
        orbit = 1.32
        for index, spec in enumerate(_FLOW_FIELDS):
            bx, by, ox, oy, fspeed, fphase, fradius, aspect, angle, spin = spec
            colour = flow[index % len(flow)]
            theta = eff_phase * fspeed + fphase
            x = cx + r * (bx + orbit * ox * math.sin(theta) + 0.09 * math.sin(theta * 1.7 + index))
            y = cy + r * (by + orbit * oy * math.cos(theta * 0.83 + fphase * 1.37))
            radius = r * fradius * (1.0 + 0.11 * math.sin(theta * 1.32 + index * 0.9))
            alpha = blob_alpha * (0.78 + 0.22 * math.sin(theta * 0.9 + index * 1.1)) * pulse
            grad = QRadialGradient(QPointF(0.0, 0.0), radius)
            grad.setColorAt(0.0, tokens.with_alpha(colour, int(alpha)))
            grad.setColorAt(0.52, tokens.with_alpha(colour, int(alpha * 0.46)))
            grad.setColorAt(0.80, tokens.with_alpha(colour, int(alpha * 0.12)))
            grad.setColorAt(1.0, tokens.with_alpha(colour, 0))
            painter.save()
            painter.translate(x, y)
            painter.rotate(angle + spin * eff_phase * 16.0)
            painter.scale(1.0, aspect)
            painter.setBrush(grad)
            painter.drawEllipse(QPointF(0.0, 0.0), radius, radius)
            painter.restore()

        # A pale luminous veil near the upper-left keeps the centre pearlescent
        # and hides the seams between individual colour fields.
        vx, vy, vox, voy, vspeed, vphase, vradius, vaspect, vangle, vspin = _VEIL_FIELD
        vtheta = eff_phase * vspeed + vphase
        px = cx + r * (vx + 1.25 * vox * math.sin(vtheta))
        py = cy + r * (vy + 1.25 * voy * math.cos(vtheta * 0.9 + 0.4))
        vrad = r * vradius * (1.0 + 0.08 * math.sin(vtheta * 1.3))
        veil = QRadialGradient(QPointF(0.0, 0.0), vrad)
        v_alpha = int(float(pal["veil_alpha"]) * (1.0 + 0.20 * hover))
        veil.setColorAt(0.0, tokens.with_alpha(core, v_alpha))
        veil.setColorAt(0.50, tokens.with_alpha(core, int(v_alpha * 0.42)))
        veil.setColorAt(1.0, tokens.with_alpha(core, 0))
        painter.save()
        painter.translate(px, py)
        painter.rotate(vangle + vspin * eff_phase * 16.0)
        painter.scale(1.0, vaspect)
        painter.setBrush(veil)
        painter.drawEllipse(QPointF(0.0, 0.0), vrad, vrad)
        painter.restore()

        # Edge saturation: carries the shore colour into the rim and deepens
        # the outer third so the orb reads as a volume, not a flat disc.
        edge_grad = QRadialGradient(QPointF(cx, cy), r)
        edge_grad.setColorAt(0.0, tokens.with_alpha(shore, 0))
        edge_grad.setColorAt(0.58, tokens.with_alpha(shore, 0))
        edge_grad.setColorAt(0.82, tokens.with_alpha(shore, 74 if dark else 54))
        edge_grad.setColorAt(0.95, tokens.with_alpha(edge, 150 if dark else 118))
        edge_grad.setColorAt(1.0, tokens.with_alpha(edge, 205 if dark else 168))
        painter.setBrush(edge_grad)
        painter.drawEllipse(body)

        # Luminous core bloom (additive) sits slightly above/left of centre and
        # drifts gently; this is what makes the orb feel lit from inside.
        bloom = math.sin(eff_phase * 0.9 + 0.7)
        bx2 = cx + r * (-0.08 + 0.10 * math.sin(eff_phase * 0.55))
        by2 = cy + r * (-0.10 + 0.085 * math.cos(eff_phase * 0.63))
        bloom_r = r * (0.56 + 0.03 * bloom)
        bloom_alpha = float(pal["bloom_alpha"]) * (1.0 + 0.16 * hover + 0.05 * breathe)
        bloom_grad = QRadialGradient(QPointF(bx2, by2), bloom_r)
        bloom_grad.setColorAt(0.0, tokens.with_alpha(core, int(min(255, bloom_alpha))))
        bloom_grad.setColorAt(0.36, tokens.with_alpha(tint, int(min(255, bloom_alpha * 0.55))))
        bloom_grad.setColorAt(0.72, tokens.with_alpha(tint, int(bloom_alpha * 0.14)))
        bloom_grad.setColorAt(1.0, tokens.with_alpha(tint, 0))
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        painter.setBrush(bloom_grad)
        painter.drawEllipse(QPointF(bx2, by2), bloom_r, bloom_r)

        # Second soft highlight low-right, tinted by the secondary glow so the
        # lower edge picks up a complementary hue.
        bounce = QRadialGradient(QPointF(cx + r * 0.46, cy + r * 0.54), r * 0.72)
        glow2 = pal["glow2"]
        assert isinstance(glow2, QColor)
        bounce_alpha = 62 if dark else 74
        bounce.setColorAt(0.0, tokens.with_alpha(glow2, bounce_alpha + int(hover * 16)))
        bounce.setColorAt(0.52, tokens.with_alpha(glow2, int(bounce_alpha * 0.36)))
        bounce.setColorAt(1.0, tokens.with_alpha(glow2, 0))
        painter.setBrush(bounce)
        painter.drawEllipse(QPointF(cx + r * 0.46, cy + r * 0.54), r * 0.72, r * 0.72)

        # Pearl specular: a broad window highlight upper-left plus a tighter
        # glint.  Kept additive so it reads as light on the surface.
        spec_alpha = float(pal["spec_alpha"]) * (1.0 + 0.10 * hover)
        spec = QRadialGradient(
            QPointF(cx - r * 0.36, cy - r * 0.42),
            r * 0.56,
            QPointF(cx - r * 0.20, cy - r * 0.22),
        )
        spec.setColorAt(0.0, QColor(255, 255, 255, int(min(255, spec_alpha))))
        spec.setColorAt(0.38, QColor(255, 255, 255, int(min(255, spec_alpha * 0.30))))
        spec.setColorAt(0.75, QColor(255, 255, 255, int(spec_alpha * 0.06)))
        spec.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(spec)
        painter.drawEllipse(QPointF(cx - r * 0.22, cy - r * 0.25), r * 0.58, r * 0.52)

        glint = QRadialGradient(QPointF(cx - r * 0.36, cy - r * 0.44), r * 0.17)
        glint.setColorAt(0.0, QColor(255, 255, 255, 220 if not dark else 170))
        glint.setColorAt(0.45, QColor(255, 255, 255, 92 if not dark else 68))
        glint.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(glint)
        painter.save()
        painter.translate(cx - r * 0.36, cy - r * 0.44)
        painter.rotate(-28.0)
        painter.scale(1.0, 0.62)
        painter.drawEllipse(QPointF(0.0, 0.0), r * 0.19, r * 0.19)
        painter.restore()

        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        painter.restore()

        # Thin luminous rim: pearlescent rather than a hard glass edge.
        rim_grad = QLinearGradient(cx - r, cy - r, cx + r, cy + r)
        rim_grad.setColorAt(0.0, tokens.with_alpha(rim, 224 if dark else 235))
        rim_grad.setColorAt(0.38, tokens.with_alpha(rim, 88 if dark else 120))
        rim_grad.setColorAt(0.68, tokens.with_alpha(rim, 22 if dark else 36))
        rim_grad.setColorAt(1.0, tokens.with_alpha(rim, 154 if dark else 190))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(rim_grad, 1.5))
        painter.drawEllipse(body.adjusted(0.8, 0.8, -0.8, -0.8))

    # 3) Bloom that spills just outside the body ---------------------------
    def _paint_rim_glow(
        self,
        painter: QPainter,
        centre: QPointF,
        r: float,
        pal: dict[str, object],
        dark: bool,
        hover: float,
        breathe: float,
    ) -> None:
        glow = pal["glow"]
        glow2 = pal["glow2"]
        assert isinstance(glow, QColor) and isinstance(glow2, QColor)
        painter.save()
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        painter.setPen(Qt.PenStyle.NoPen)

        radius = r * (1.22 + 0.012 * breathe)
        grad = QRadialGradient(centre, radius)
        alpha = (58 if dark else 38) + int(hover * 18)
        grad.setColorAt(0.0, tokens.with_alpha(glow, 0))
        grad.setColorAt(0.76, tokens.with_alpha(glow, 0))
        grad.setColorAt(0.80, tokens.with_alpha(glow, max(0, alpha - 14)))
        grad.setColorAt(0.845, tokens.with_alpha(glow, alpha))
        grad.setColorAt(0.93, tokens.with_alpha(glow, max(0, alpha // 3)))
        grad.setColorAt(1.0, tokens.with_alpha(glow, 0))
        painter.setBrush(grad)
        painter.drawEllipse(centre, radius, radius)

        # A small counter-coloured halo lobe at lower-right adds iridescence;
        # its reach (centre + radius) also stays inside the widget bounds.
        gx = centre.x() + r * 0.18
        gy = centre.y() + r * 0.20
        g2_radius = r * 0.98
        g2 = QRadialGradient(QPointF(gx, gy), g2_radius)
        a2 = 50 if dark else 34
        g2.setColorAt(0.0, tokens.with_alpha(glow2, 0))
        g2.setColorAt(0.72, tokens.with_alpha(glow2, 0))
        g2.setColorAt(0.82, tokens.with_alpha(glow2, a2 + int(hover * 10)))
        g2.setColorAt(0.93, tokens.with_alpha(glow2, a2 // 5))
        g2.setColorAt(1.0, tokens.with_alpha(glow2, 0))
        painter.setBrush(g2)
        painter.drawEllipse(QPointF(gx, gy), g2_radius, g2_radius)
        painter.restore()

    # 4) Keyboard focus ring ------------------------------------------------
    def _paint_focus(
        self,
        painter: QPainter,
        centre: QPointF,
        r: float,
        theme: str,
        dark: bool,
    ) -> None:
        if not self.hasFocus():
            return
        focus = QColor(tokens.palette(theme)["accent"])
        focus.setAlpha(190 if dark else 170)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(focus, 2.0))
        painter.drawEllipse(centre, r + 10.0, r + 10.0)


__all__ = ["ConnectionOrb"]
