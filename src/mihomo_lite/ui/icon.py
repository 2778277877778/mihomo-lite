"""Programmatically drawn icons - no binary assets, deterministic output."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap

from mihomo_lite.models.app_state import ConnectionState
from mihomo_lite.system.paths import resource_path

_STATE_COLORS = {
    ConnectionState.STOPPED: "#6b7280",
    ConnectionState.STARTING: "#f5a524",
    ConnectionState.CONNECTED: "#3ecf8e",
    ConnectionState.STOPPING: "#f5a524",
    ConnectionState.ERROR: "#f2585b",
}


def _pixmap(size: int, state: ConnectionState, *, badge: bool) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    body = QColor("#4f8cff")
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(body)
    painter.drawRoundedRect(QRectF(0, 0, size, size), size * 0.26, size * 0.26)

    painter.setPen(QColor("#ffffff"))
    font = QFont("Segoe UI", int(size * 0.44))
    font.setBold(True)
    painter.setFont(font)
    painter.drawText(
        QRectF(0, -size * 0.03, size, size),
        Qt.AlignmentFlag.AlignCenter,
        "M",
    )

    if badge:
        dot = size * 0.34
        painter.setBrush(QColor(_STATE_COLORS.get(state, "#6b7280")))
        painter.setPen(QColor("#14161a"))
        painter.drawEllipse(QRectF(size - dot - 1, size - dot - 1, dot, dot))

    painter.end()
    return pixmap


def app_icon() -> QIcon:
    # Prefer the multi-resolution ICO used by the executable; Windows picks
    # the right size for the taskbar and Alt-Tab switcher.
    bundled = resource_path("resources", "icons", "app.ico")
    if bundled.exists():
        icon = QIcon(str(bundled))
        if not icon.isNull():
            return icon
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(_pixmap(size, ConnectionState.STOPPED, badge=False))
    return icon


def selection_check_icon(size: int = 16) -> QIcon:
    """Small white/blue check used in addition to a blue selection fill."""
    scale = 2
    canvas = size * scale
    pixmap = QPixmap(canvas, canvas)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#007aff"), 2 * scale))
    painter.setBrush(QColor("#ffffff"))
    painter.drawEllipse(QRectF(2 * scale, 2 * scale, canvas - 4 * scale, canvas - 4 * scale))
    pen = QPen(QColor("#007aff"), 2.4 * scale)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.drawPolyline(
        [QPointF(canvas * 0.28, canvas * 0.52),
         QPointF(canvas * 0.44, canvas * 0.68),
         QPointF(canvas * 0.74, canvas * 0.34)]
    )
    painter.end()
    pixmap.setDevicePixelRatio(scale)
    return QIcon(pixmap)


def tray_icon(state: ConnectionState) -> QIcon:
    base_path = resource_path("resources", "icons", "app.png")
    base = QPixmap(str(base_path)) if base_path.exists() else QPixmap()
    icon = QIcon()
    for size in (16, 24, 32, 48, 64):
        if base.isNull():
            icon.addPixmap(_pixmap(size, state, badge=True))
            continue
        pixmap = base.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        dot = max(5, int(size * 0.32))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor(_STATE_COLORS.get(state, "#6b7280")))
        painter.setPen(QColor("#14161a"))
        painter.drawEllipse(
            QRectF(size - dot - 1, size - dot - 1, dot, dot)
        )
        painter.end()
        icon.addPixmap(pixmap)
    return icon


def save_app_icon_png(path: str) -> None:
    _pixmap(256, ConnectionState.STOPPED, badge=False).save(path, "PNG")
