"""GlassPanel and GlassButton: the two surfaces every screen is built from.

GlassPanel paints its own material so the hierarchy is explicit:

* ``hero``   strongest lift, soft inner light, optional accent field
* ``panel``  standard translucent card with a hairline edge
* ``subtle`` quieter nested surface, no shadow (used inside panels)
* ``inset``  recessed well for lists / empty track backgrounds
* ``sidebar`` tall tinted rail

Only one or two surfaces on a screen should use ``hero``/glow.  Shadows are
painted manually with a handful of rounded rects instead of QGraphicsEffect so
we avoid offscreen blur passes and keep scrolling smooth.
"""

from __future__ import annotations

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QEvent,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
)
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QFrame, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from mihomo_lite.ui import motion, tokens
from mihomo_lite.ui.tokens import RADIUS

_TONES = {"hero", "panel", "subtle", "inset", "sidebar"}


class GlassPanel(QFrame):
    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        tone: str = "panel",
        radius: int = RADIUS["xl"],
        padding: tuple[int, int, int, int] = (20, 18, 20, 18),
        interactive: bool = False,
        accent: str | None = None,
        glow: bool = False,
        shadow: bool | None = None,
        object_name: str | None = None,
    ) -> None:
        super().__init__(parent)
        self._tone = tone if tone in _TONES else "panel"
        self._radius = float(radius)
        self._content_pad = tuple(int(v) for v in padding)
        self._interactive = interactive
        self._accent = accent
        self._glow = glow
        if shadow is None:
            shadow = self._tone in ("hero", "panel", "sidebar")
        self._shadow = 14 if self._tone == "hero" else (8 if shadow else 0)
        self._top_pad = int(self._shadow * 0.55) if self._shadow else 0
        self._hover = 0.0
        self._hover_anim: QPropertyAnimation | None = None
        self.setObjectName(object_name or "GlassPanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        if interactive:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
            self._hover_anim = QPropertyAnimation(self, b"hoverProgress", self)
            self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._layout = QVBoxLayout(self)
        self._apply_margins()
        self._layout.setSpacing(12)

    # -- layout helpers ----------------------------------------------------
    def _apply_margins(self) -> None:
        left, top, right, bottom = self._content_pad
        sh = self._shadow
        self._layout.setContentsMargins(left + sh, top + self._top_pad, right + sh, bottom + sh)

    def set_padding(self, left: int, top: int, right: int, bottom: int) -> None:
        self._content_pad = (left, top, right, bottom)
        self._apply_margins()

    def layout(self) -> QVBoxLayout:  # type: ignore[override]
        return self._layout

    def set_tone(self, tone: str) -> None:
        self._tone = tone if tone in _TONES else "panel"
        self.update()

    def set_accent(self, accent: str | None, glow: bool | None = None) -> None:
        self._accent = accent
        if glow is not None:
            self._glow = glow
        self.update()

    def glass_rect(self) -> QRectF:
        sh = self._shadow
        lift = -2.0 * self._hover if self._interactive else 0.0
        return QRectF(self.rect()).adjusted(
            sh + 0.5, self._top_pad + 0.5 + lift, -sh - 0.5, -sh - 0.5 + lift
        )

    # -- hover property ----------------------------------------------------
    def get_hover(self) -> float:
        return self._hover

    def set_hover(self, value: float) -> None:
        self._hover = max(0.0, min(1.0, float(value)))
        self.update()

    hoverProgress = Property(float, get_hover, set_hover)

    def enterEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if self._interactive and self._hover_anim is not None:
            self._hover_anim.stop()
            self._hover_anim.setDuration(motion.duration("hover"))
            self._hover_anim.setStartValue(self._hover)
            self._hover_anim.setEndValue(1.0)
            self._hover_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if self._interactive and self._hover_anim is not None:
            self._hover_anim.stop()
            self._hover_anim.setDuration(motion.duration("hover"))
            self._hover_anim.setStartValue(self._hover)
            self._hover_anim.setEndValue(0.0)
            self._hover_anim.start()
        super().leaveEvent(event)

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if event.type() == QEvent.Type.EnabledChange:
            self.update()
        super().changeEvent(event)

    # -- painting ----------------------------------------------------------
    def _paint_shadow(self, painter: QPainter, glass: QRectF, theme: str) -> None:
        if not self._shadow:
            return
        dark = theme == "dark"
        if dark:
            base = QColor(0, 0, 0)
            alphas = (5, 8, 11, 13)
        else:
            base = QColor(27, 42, 68)
            alphas = (5, 7, 9, 11)
        layers = 4 if self._tone == "hero" else 3
        step = 1.9 if self._tone == "hero" else 1.4
        for index in range(layers, 0, -1):
            spread = index * step
            rect = glass.adjusted(-spread, -spread * 0.25, spread, spread * 0.95)
            alpha = alphas[min(index - 1, len(alphas) - 1)]
            colour = QColor(base)
            colour.setAlpha(alpha)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(colour)
            painter.drawRoundedRect(rect, self._radius + spread * 0.45, self._radius + spread * 0.45)

    def _fill_for(self, theme: str, glass: QRectF) -> QLinearGradient:
        dark = theme == "dark"
        top = QColor(255, 255, 255)
        bottom = QColor(255, 255, 255)
        if self._tone == "hero":
            top.setAlpha(34 if dark else 248)
            bottom.setAlpha(12 if dark else 196)
        elif self._tone == "panel":
            top.setAlpha(19 if dark else 232)
            bottom.setAlpha(9 if dark else 182)
        elif self._tone == "subtle":
            top.setAlpha(11 if dark else 160)
            bottom.setAlpha(6 if dark else 98)
        elif self._tone == "inset":
            if dark:
                top = QColor(5, 9, 16, 150)
                bottom = QColor(5, 9, 16, 105)
            else:
                top = QColor(226, 233, 243, 150)
                bottom = QColor(238, 243, 250, 120)
        else:  # sidebar
            top.setAlpha(30 if dark else 238)
            bottom.setAlpha(16 if dark else 202)
        gradient = QLinearGradient(glass.topLeft(), glass.bottomRight())
        gradient.setColorAt(0.0, top)
        gradient.setColorAt(1.0, bottom)
        return gradient

    def _paint_material(self, painter: QPainter, glass: QRectF, theme: str) -> None:
        dark = theme == "dark"
        path = QPainterPath()
        path.addRoundedRect(glass, self._radius, self._radius)
        painter.save()
        painter.setClipPath(path)
        base_fill = self._fill_for(theme, glass)
        painter.fillPath(path, base_fill)

        # One restrained coloured field per hero/glow surface, anchored top-left.
        if self._glow or self._accent:
            accent_hex = self._accent or ("#3f7ef0" if dark else "#5b8ff5")
            glow_colour = QColor(tokens.ACCENTS[theme].get(accent_hex, accent_hex))
            centre = QPointF(glass.left() + glass.width() * 0.22, glass.top() + glass.height() * 0.10)
            radius = max(glass.width(), glass.height()) * (0.64 if self._tone == "hero" else 0.72)
            radial = QRadialGradient(centre, radius)
            strength = ((34 if dark else 26) if self._tone == "hero" else (24 if dark else 20)) + int(self._hover * 16)
            glow_colour.setAlpha(strength)
            radial.setColorAt(0.0, glow_colour)
            fade = QColor(glow_colour)
            fade.setAlpha(0)
            radial.setColorAt(1.0, fade)
            painter.fillRect(glass, radial)

        if self._tone == "hero":
            # Second, quieter lilac counter-light bottom-right.
            lilac = QColor(tokens.ACCENTS[theme]["lilac"])
            lilac.setAlpha(18 if dark else 10)
            radial = QRadialGradient(
                QPointF(glass.right() - glass.width() * 0.12, glass.bottom() - glass.height() * 0.08),
                max(glass.width(), glass.height()) * 0.62,
            )
            radial.setColorAt(0.0, lilac)
            fade = QColor(lilac)
            fade.setAlpha(0)
            radial.setColorAt(1.0, fade)
            painter.fillRect(glass, radial)

        if self._interactive and self._hover > 0:
            sheen = QLinearGradient(glass.topLeft(), glass.topRight())
            sheen.setColorAt(0.0, QColor(255, 255, 255, 0))
            sheen.setColorAt(0.5, QColor(255, 255, 255, int((20 if dark else 40) * self._hover)))
            sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.fillRect(QRectF(glass.left(), glass.top(), glass.width(), 1.6), sheen)
        painter.restore()

        # Outer hairline + inner light edge (inspired by machined glass, not neon).
        if dark:
            border_alpha = {"hero": 46, "panel": 30, "subtle": 20, "inset": 16, "sidebar": 40}[self._tone]
            border = QColor(255, 255, 255, border_alpha + int(self._hover * 28))
            pen = QPen(border, 1.0)
        else:
            border_alpha = {"hero": 242, "panel": 238, "subtle": 205, "inset": 120, "sidebar": 242}[self._tone]
            border = QColor(255, 255, 255, border_alpha)
            outer = QColor(29, 47, 78, 20 if self._tone != "inset" else 30)
            painter.setPen(QPen(outer, 1.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(glass.adjusted(-0.5, -0.5, 0.5, 0.5), self._radius + 0.5, self._radius + 0.5)
            pen = QPen(border, 1.0)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(glass, self._radius, self._radius)

        # Top edge sheen, brightest around the quarter point.
        sheen_rect = QRectF(glass.left() + self._radius * 0.8, glass.top() + 0.8, glass.width() - self._radius * 1.6, 1.0)
        sheen = QLinearGradient(sheen_rect.topLeft(), sheen_rect.topRight())
        highlight = QColor(255, 255, 255, 0)
        bright = QColor(255, 255, 255, 58 if dark else 170)
        sheen.setColorAt(0.0, highlight)
        sheen.setColorAt(0.22, bright)
        sheen.setColorAt(0.55, QColor(255, 255, 255, 20 if dark else 120))
        sheen.setColorAt(1.0, highlight)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(sheen)
        painter.drawRoundedRect(sheen_rect, 0.5, 0.5)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme = tokens.active_theme()
        glass = self.glass_rect()
        self._paint_shadow(painter, glass, theme)
        self._paint_material(painter, glass, theme)
        painter.end()


class GlassButton(QPushButton):
    """Push button with a small, consistent variant vocabulary."""

    _VARIANTS = {
        "primary": "Primary",
        "secondary": "Secondary",
        "ghost": "Ghost",
        "danger": "Danger",
        "chip": "Chip",
        "quiet": "QuietButton",
        "icon": "IconButton",
        "link": "LinkButton",
    }

    def __init__(
        self,
        text: str = "",
        parent: QWidget | None = None,
        *,
        variant: str = "secondary",
        icon_size: int = 16,
        min_width: int | None = None,
        tooltip: str | None = None,
    ) -> None:
        super().__init__(text, parent)
        self._variant = variant
        self.setObjectName(self._VARIANTS.get(variant, "Secondary"))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIconSize(QSize(icon_size, icon_size))
        self.setAutoDefault(False)
        self.setDefault(False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        if min_width is not None:
            self.setMinimumWidth(min_width)
        if tooltip:
            self.setToolTip(tooltip)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

    @property
    def variant(self) -> str:
        return self._variant

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt naming
        # Space is handled by QPushButton itself; Enter/Return should activate
        # a focused button just like the sidebar's keyboard navigation.
        if (
            self.isEnabled()
            and not event.isAutoRepeat()
            and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
        ):
            self.click()
            event.accept()
            return
        super().keyPressEvent(event)

    def set_variant(self, variant: str) -> None:
        self._variant = variant
        self.setObjectName(self._VARIANTS.get(variant, "Secondary"))
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()


__all__ = ["GlassButton", "GlassPanel"]
