"""Liquid-glass helpers: window acrylic, rounded shell, ambient backdrop.

Qt cannot blur "what is behind" an arbitrary widget, so the frosted look comes
from layers that work together:

* the top-level window asks Windows for an acrylic backdrop, which really does
  blur the desktop behind the app;
* one ambient layer paints a deep blue-grey gradient, two very soft colour
  fields (cool blue + lilac) and a fine procedural noise texture;
* individual panels add translucent fills, hairline highlights and restrained
  shadows.  Only the hero/connection surfaces get a coloured glow, so the glass
  keeps a clear hierarchy instead of stacking identical blur cards.

The ambient fields drift a few pixels over roughly twenty seconds.  The layer
paints a cached base and two small pre-blurred pixmaps, runs at a low frame
rate, and stops when the window is hidden, minimised or the user prefers
reduced motion.
"""

from __future__ import annotations

import ctypes
import logging
import math
import random
import sys
from ctypes import wintypes

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from mihomo_lite.ui import tokens

log = logging.getLogger(__name__)

ACCENT_ENABLE_ACRYLICBLURBEHIND = 4
WCA_ACCENT_POLICY = 19
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWCP_ROUND = 2

_GLOW_SIZE = 320
_NOISE_SIZE = 112


class _AccentPolicy(ctypes.Structure):
    _fields_ = [
        ("AccentState", ctypes.c_int),
        ("AccentFlags", ctypes.c_int),
        ("GradientColor", ctypes.c_uint),
        ("AnimationId", ctypes.c_int),
    ]


class _WindowCompositionAttributeData(ctypes.Structure):
    _fields_ = [
        ("Attribute", ctypes.c_int),
        ("Data", ctypes.c_void_p),
        ("SizeOfData", ctypes.c_size_t),
    ]


def _hwnd(widget: QWidget) -> int:
    try:
        return int(widget.winId())
    except Exception:  # noqa: BLE001 - window may not exist yet
        return 0


def enable_acrylic(widget: QWidget, *, tint: int = 0xD91A120C) -> bool:
    """Ask Windows for an acrylic backdrop behind *widget* (AABBGGRR tint)."""
    if sys.platform != "win32":
        return False
    hwnd = _hwnd(widget)
    if not hwnd:
        return False
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        policy = _AccentPolicy(ACCENT_ENABLE_ACRYLICBLURBEHIND, 2, tint, 0)
        data = _WindowCompositionAttributeData(
            WCA_ACCENT_POLICY,
            ctypes.cast(ctypes.pointer(policy), ctypes.c_void_p),
            ctypes.sizeof(policy),
        )
        result = user32.SetWindowCompositionAttribute(hwnd, ctypes.byref(data))
        return bool(result)
    except Exception as exc:  # noqa: BLE001 - cosmetic only
        log.debug("acrylic backdrop unavailable: %s", exc)
        return False


def set_window_attributes(widget: QWidget, *, dark: bool = True) -> None:
    """Rounded corners on Windows 11 plus a matching title-less frame."""
    if sys.platform != "win32":
        return
    hwnd = _hwnd(widget)
    if not hwnd:
        return
    try:
        dwm = ctypes.WinDLL("dwmapi", use_last_error=True)
        corner = ctypes.c_int(DWMWCP_ROUND)
        dwm.DwmSetWindowAttribute(
            wintypes.HWND(hwnd),
            DWMWA_WINDOW_CORNER_PREFERENCE,
            ctypes.byref(corner),
            ctypes.sizeof(corner),
        )
        immersive = ctypes.c_int(1 if dark else 0)
        dwm.DwmSetWindowAttribute(
            wintypes.HWND(hwnd),
            DWMWA_USE_IMMERSIVE_DARK_MODE,
            ctypes.byref(immersive),
            ctypes.sizeof(immersive),
        )
    except Exception as exc:  # noqa: BLE001 - cosmetic only
        log.debug("window corner preference unavailable: %s", exc)


def _noise_tile(theme: str) -> QPixmap:
    """Fine film grain; light enough to read as texture, never as dots."""
    rng = random.Random(20261217)
    image = QImage(_NOISE_SIZE, _NOISE_SIZE, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    dark = theme != "light"
    for y in range(_NOISE_SIZE):
        for x in range(_NOISE_SIZE):
            base = rng.random()
            if dark:
                alpha = int(base * 10) if base > 0.45 else 0
                colour = QColor(255, 255, 255, alpha)
            else:
                alpha = int(base * 7) if base > 0.55 else 0
                colour = QColor(20, 36, 64, alpha)
            image.setPixelColor(x, y, colour)
    return QPixmap.fromImage(image)


def _glow_pixmap(hex_colour: str) -> QPixmap:
    """A tiny pre-blurred radial light field that can be blitted cheaply."""
    pixmap = QPixmap(_GLOW_SIZE, _GLOW_SIZE)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    centre = QPointF(_GLOW_SIZE / 2, _GLOW_SIZE / 2)
    gradient = QRadialGradient(centre, _GLOW_SIZE / 2)
    start = QColor(hex_colour)
    start.setAlpha(150)
    middle = QColor(hex_colour)
    middle.setAlpha(54)
    end = QColor(hex_colour)
    end.setAlpha(0)
    gradient.setColorAt(0.0, start)
    gradient.setColorAt(0.42, middle)
    gradient.setColorAt(1.0, end)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(gradient)
    painter.drawEllipse(QRectF(0, 0, _GLOW_SIZE, _GLOW_SIZE))
    painter.end()
    return pixmap


class AuroraBackdrop:
    """Ambient colour field painted under the glass surfaces."""

    def __init__(self, theme: str = "dark", radius: float = 22.0) -> None:
        self.theme = "light" if theme == "light" else "dark"
        self.radius = radius
        #: When the OS refuses to blur the backdrop we paint an almost opaque
        #: base instead, otherwise the desktop would show through unblurred.
        self.flat = False
        self.phase = 0.0
        self._base: QPixmap | None = None
        self._base_key: tuple | None = None
        self._noise: dict[str, QPixmap] = {}
        self._glows: dict[str, QPixmap] = {}

    def invalidate(self) -> None:
        self._base = None
        self._base_key = None

    def set_theme(self, theme: str) -> None:
        resolved = "light" if theme == "light" else "dark"
        if resolved != self.theme:
            self.theme = resolved
            self.invalidate()

    # -- cached layers -----------------------------------------------------
    def _noise_tile(self) -> QPixmap:
        tile = self._noise.get(self.theme)
        if tile is None:
            tile = _noise_tile(self.theme)
            self._noise[self.theme] = tile
        return tile

    def _glow(self, key: str) -> QPixmap:
        pixmap = self._glows.get(key)
        if pixmap is None:
            pixmap = _glow_pixmap(tokens.ACCENTS[self.theme][key])
            self._glows[key] = pixmap
        return pixmap

    def _ensure_base(self, size, key: tuple) -> None:
        if self._base is not None and self._base_key == key:
            return
        width = max(1, size.width())
        height = max(1, size.height())
        pixmap = QPixmap(width, height)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(0, 0, width, height)
        if self.theme == "dark":
            base = QLinearGradient(rect.topLeft(), rect.bottomRight())
            base.setColorAt(0.0, QColor(7, 11, 19, 252 if self.flat else 236))
            base.setColorAt(0.48, QColor(10, 17, 30, 252 if self.flat else 238))
            base.setColorAt(1.0, QColor(6, 10, 18, 252 if self.flat else 236))
            painter.fillRect(rect, base)
            # Faint vertical veil adds depth without competing with content.
            veil = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            veil.setColorAt(0.0, QColor(255, 255, 255, 8))
            veil.setColorAt(0.35, QColor(255, 255, 255, 0))
            veil.setColorAt(1.0, QColor(0, 0, 0, 46))
            painter.fillRect(rect, veil)
        else:
            base = QLinearGradient(rect.topLeft(), rect.bottomRight())
            base.setColorAt(0.0, QColor(233, 239, 247, 252 if self.flat else 238))
            base.setColorAt(0.5, QColor(244, 247, 252, 252 if self.flat else 240))
            base.setColorAt(1.0, QColor(232, 238, 247, 252 if self.flat else 238))
            painter.fillRect(rect, base)
            veil = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            veil.setColorAt(0.0, QColor(255, 255, 255, 120))
            veil.setColorAt(0.4, QColor(255, 255, 255, 0))
            veil.setColorAt(1.0, QColor(145, 163, 191, 30))
            painter.fillRect(rect, veil)
        painter.end()
        self._base = pixmap
        self._base_key = key

    def _paint_glows(self, painter: QPainter, rect: QRectF, *, animate: bool) -> None:
        width, height = rect.width(), rect.height()
        extent = max(width, height)
        if animate:
            phase = self.phase
            # Restrained motion: each field drifts on its own slow ellipse.
            fields = (
                ("glow_1", 0.10 + 0.025 * math.sin(phase), 0.03 + 0.020 * math.cos(phase), 0.92, 0.95),
                ("glow_2", 0.94 + 0.022 * math.cos(phase * 0.73 + 1.2), 0.92 + 0.020 * math.sin(phase * 0.73 + 1.2), 0.80, 0.82),
                ("glow_3", 0.88 + 0.020 * math.sin(phase * 0.51 + 2.4), 0.12 + 0.018 * math.cos(phase * 0.51 + 2.4), 0.58, 0.62),
            )
        else:
            fields = (
                ("glow_1", 0.10, 0.03, 0.92, 0.95),
                ("glow_2", 0.94, 0.92, 0.80, 0.82),
                ("glow_3", 0.88, 0.12, 0.58, 0.62),
            )
        opacity = 0.50 if self.theme == "dark" else 0.56
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setOpacity(opacity)
        for key, cx, cy, sx, sy in fields:
            glow = self._glow(key)
            span_x = extent * sx * 1.35
            span_y = extent * sy * 1.35
            target = QRectF(
                width * cx - span_x / 2,
                height * cy - span_y / 2,
                span_x,
                span_y,
            )
            painter.drawPixmap(target, glow, QRectF(glow.rect()))
        painter.restore()

    def paint(self, painter: QPainter, rect: QRectF, *, animate: bool = False) -> None:
        size = rect.size().toSize()
        key = (
            size.width(),
            size.height(),
            self.theme,
            self.flat,
            round(self.radius, 1),
        )
        self._ensure_base(size, key)
        if self._base is not None:
            painter.drawPixmap(rect.topLeft(), self._base)
        self._paint_glows(painter, rect, animate=animate)
        tile = self._noise_tile()
        painter.save()
        painter.setOpacity(0.72 if self.theme == "dark" else 0.64)
        painter.drawTiledPixmap(rect, tile)
        painter.restore()


def rounded_clip_path(rect: QRectF, radius: float):
    """Return a rounded-rect clip path (kept here so shell + overlays agree)."""
    from PySide6.QtGui import QPainterPath

    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    return path


__all__ = [
    "AuroraBackdrop",
    "enable_acrylic",
    "rounded_clip_path",
    "set_window_attributes",
]
