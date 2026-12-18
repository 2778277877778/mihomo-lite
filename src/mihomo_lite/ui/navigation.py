"""Navigation model, vector icons, sidebar and floating navigation."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)

from mihomo_lite import __version__
from mihomo_lite.i18n import tr
from mihomo_lite.models.app_state import ConnectionState
from mihomo_lite.ui import tokens
from mihomo_lite.ui.components.panel import GlassPanel
from mihomo_lite.ui.widgets.elided import ElidedLabel


@dataclass(frozen=True)
class NavEntry:
    key: str
    label: str
    icon: str
    section: str = ""


NAV_ENTRIES: tuple[NavEntry, ...] = (
    NavEntry("dashboard", "Dashboard", "dashboard", "OVERVIEW"),
    NavEntry("nodes", "Nodes", "nodes"),
    NavEntry("rules", "Rules", "rules"),
    NavEntry("statistics", "Statistics", "statistics"),
    NavEntry("profiles", "Profiles", "profiles", "LIBRARY"),
    NavEntry("downloads", "Downloads", "downloads"),
    NavEntry("logs", "Logs", "logs", "SYSTEM"),
    NavEntry("settings", "Settings", "settings"),
)

SECTION_ROLE = int(Qt.ItemDataRole.UserRole) + 1
KEY_ROLE = int(Qt.ItemDataRole.UserRole) + 2


def _p(x: float, y: float, rect: QRectF, scale: float) -> QPointF:
    return QPointF(rect.left() + x * scale, rect.top() + y * scale)


def paint_nav_icon(painter: QPainter, rect: QRectF, key: str, colour: QColor, *, weight: float = 1.65) -> None:
    """Draw one 18x18 line icon.  Vector-only so it stays crisp at any DPI."""
    s = rect.width() / 18.0
    pen = QPen(colour, weight * s)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.save()
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    if key == "dashboard":
        for x, y, w, h in ((2.6, 2.6, 5.4, 6.6), (10.0, 2.6, 5.4, 4.0), (2.6, 11.2, 5.4, 4.2), (10.0, 8.6, 5.4, 6.8)):
            painter.drawRoundedRect(QRectF(rect.left() + x * s, rect.top() + y * s, w * s, h * s), 1.6 * s, 1.6 * s)
    elif key == "nodes":
        c = _p(9, 9, rect, s)
        painter.drawEllipse(c, 6.4 * s, 6.4 * s)
        painter.drawEllipse(c, 2.9 * s, 6.4 * s)
        painter.drawLine(_p(2.6, 9, rect, s), _p(15.4, 9, rect, s))
        painter.drawArc(QRectF(rect.left() + 4.2 * s, rect.top() + 2.6 * s, 9.6 * s, 6.2 * s), 200 * 16, 140 * 16)
    elif key == "rules":
        path = QPainterPath(_p(2.8, 9, rect, s))
        path.lineTo(_p(6.2, 9, rect, s))
        path.cubicTo(_p(8.0, 9, rect, s), _p(8.3, 4.6, rect, s), _p(10.4, 4.6, rect, s))
        path.lineTo(_p(13.8, 4.6, rect, s))
        painter.drawPath(path)
        path = QPainterPath(_p(6.2, 9, rect, s))
        path.cubicTo(_p(8.0, 9, rect, s), _p(8.3, 13.4, rect, s), _p(10.4, 13.4, rect, s))
        path.lineTo(_p(13.8, 13.4, rect, s))
        painter.drawPath(path)
        painter.drawLine(_p(12.2, 3.0, rect, s), _p(14.4, 4.6, rect, s))
        painter.drawLine(_p(12.2, 6.2, rect, s), _p(14.4, 4.6, rect, s))
        painter.drawLine(_p(12.2, 11.8, rect, s), _p(14.4, 13.4, rect, s))
        painter.drawLine(_p(12.2, 15.0, rect, s), _p(14.4, 13.4, rect, s))
        painter.drawEllipse(_p(2.8, 9, rect, s), 1.0 * s, 1.0 * s)
    elif key == "statistics":
        bar = QPen(colour, 2.4 * s)
        bar.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(bar)
        painter.drawLine(_p(4.2, 13.8, rect, s), _p(4.2, 8.4, rect, s))
        painter.drawLine(_p(9.0, 13.8, rect, s), _p(9.0, 4.2, rect, s))
        painter.drawLine(_p(13.8, 13.8, rect, s), _p(13.8, 10.2, rect, s))
        soft = QPen(QColor(colour.red(), colour.green(), colour.blue(), 110), weight * s)
        soft.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(soft)
        painter.drawLine(_p(2.8, 15.5, rect, s), _p(15.2, 15.5, rect, s))
    elif key == "profiles":
        painter.drawRoundedRect(QRectF(rect.left() + 2.2 * s, rect.top() + 3.8 * s, 13.6 * s, 10.4 * s), 2.4 * s, 2.4 * s)
        painter.drawEllipse(_p(6.2, 8.2, rect, s), 1.9 * s, 1.9 * s)
        painter.drawLine(_p(5.0, 11.7, rect, s), _p(7.6, 11.7, rect, s))
        painter.drawLine(_p(10.2, 7.8, rect, s), _p(13.6, 7.8, rect, s))
        painter.drawLine(_p(10.2, 10.6, rect, s), _p(13.6, 10.6, rect, s))
    elif key == "downloads":
        painter.drawLine(_p(9, 2.8, rect, s), _p(9, 11.2, rect, s))
        painter.drawPolyline([_p(5.8, 8.2, rect, s), _p(9, 11.4, rect, s), _p(12.2, 8.2, rect, s)])
        painter.drawPolyline([_p(3.0, 12.6, rect, s), _p(3.0, 15.2, rect, s), _p(15.0, 15.2, rect, s), _p(15.0, 12.6, rect, s)])
    elif key == "logs":
        painter.drawRoundedRect(QRectF(rect.left() + 3.8 * s, rect.top() + 2.4 * s, 10.4 * s, 13.2 * s), 2.2 * s, 2.2 * s)
        for y, end in ((6.2, 11.4), (9.0, 11.4), (11.8, 9.4)):
            painter.drawLine(_p(6.4, y, rect, s), _p(end, y, rect, s))
    elif key == "settings":
        for y, knob, left_end, right_start in ((4.8, 11.4, 8.8, 14.0), (9.0, 6.0, 3.6, 8.6), (13.2, 10.0, 7.4, 12.6)):
            painter.drawLine(_p(2.8, y, rect, s), _p(left_end, y, rect, s))
            painter.drawLine(_p(right_start, y, rect, s), _p(15.2, y, rect, s))
            painter.setBrush(colour)
            painter.drawEllipse(_p(knob, y, rect, s), 1.9 * s, 1.9 * s)
            painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.restore()


class NavDelegate(QStyledItemDelegate):
    """Paints section captions, vector icons and the active glass pill."""

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:  # noqa: N802 - Qt naming
        section = index.data(SECTION_ROLE)
        return QSize(0, 76 if section else 46)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme = tokens.active_theme()
        dark = theme != "light"
        active = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        focused = bool(option.state & QStyle.StateFlag.State_HasFocus)
        rect = QRectF(option.rect)
        section = index.data(SECTION_ROLE)
        top_inset = 0.0
        if section:
            top_inset = 26.0
            section_font = QFont(option.font)
            section_font.setPixelSize(10)
            section_font.setWeight(QFont.Weight.DemiBold)
            section_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.5)
            painter.setFont(section_font)
            painter.setPen(tokens.color(theme, "text_mute", 190 if dark else 220))
            painter.drawText(
                QRectF(rect.left() + 14, rect.top() + 4, rect.width() - 20, 18),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                str(section),
            )
        content = QRectF(rect.left() + 2, rect.top() + top_inset, rect.width() - 4, 42)
        radius = 12.0

        if active:
            accent = tokens.accent(theme, "blue")
            gradient = QLinearGradient(content.topLeft(), content.bottomRight())
            if dark:
                gradient.setColorAt(0.0, tokens.with_alpha(accent, 74))
                gradient.setColorAt(0.55, tokens.with_alpha(accent, 44))
                gradient.setColorAt(1.0, tokens.with_alpha(accent, 24))
                border = QColor(255, 255, 255, 38)
            else:
                gradient.setColorAt(0.0, tokens.with_alpha(accent, 38))
                gradient.setColorAt(1.0, tokens.with_alpha(accent, 15))
                border = tokens.with_alpha(accent, 55)
            painter.setPen(QPen(border, 1.0))
            painter.setBrush(gradient)
            painter.drawRoundedRect(content.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
            # Left light bar anchors the active row without shouting.
            bar_colour = QColor(255, 255, 255, 190) if dark else accent
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(tokens.with_alpha(bar_colour, 200 if dark else 230))
            painter.drawRoundedRect(QRectF(content.left() + 0.0, content.center().y() - 9, 3.0, 18), 1.5, 1.5)
        elif hovered:
            fill = QColor(255, 255, 255, 12) if dark else tokens.with_alpha(tokens.color(theme, "text"), 12)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(content, radius, radius)

        if focused and active:
            painter.setPen(QPen(tokens.with_alpha(tokens.color(theme, "accent"), 190), 1.2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(content.adjusted(1.5, 1.5, -1.5, -1.5), radius - 1, radius - 1)

        # Icon
        icon_colour = (
            QColor(212, 232, 255) if dark and active else (accent if active else tokens.color(theme, "text_mute"))
        )
        if not active and hovered:
            icon_colour = tokens.color(theme, "text_dim")
        icon_rect = QRectF(content.left() + 15, content.center().y() - 9, 18, 18)
        paint_nav_icon(painter, icon_rect, str(index.data(KEY_ROLE) or ""), icon_colour, weight=1.7 if active else 1.6)

        # Label
        font = QFont(option.font)
        font.setPixelSize(14)
        font.setWeight(QFont.Weight.DemiBold if active else QFont.Weight.Medium)
        painter.setFont(font)
        if active:
            text_colour = QColor(244, 249, 255) if dark else accent.darker(128)
        else:
            text_colour = tokens.color(theme, "text_dim")
        painter.setPen(text_colour)
        text_rect = QRectF(content.left() + 44, content.top(), content.width() - 50, content.height())
        metrics = QFontMetrics(font)
        label = metrics.elidedText(str(index.data(Qt.ItemDataRole.DisplayRole) or ""), Qt.TextElideMode.ElideRight, int(text_rect.width()))
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, label)
        painter.restore()


class BrandMark(QWidget):
    """Compact in-app brand mark: ice-blue squircle with a sculpted M."""

    def __init__(self, size: int = 38, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._size = size
        self.setFixedSize(size, size)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme = tokens.active_theme()
        dark = theme != "light"
        size = float(self._size)
        body = QRectF(0.5, 0.5, size - 1, size - 1)
        radius = size * 0.30
        gradient = QLinearGradient(body.topLeft(), body.bottomRight())
        if dark:
            gradient.setColorAt(0.0, QColor("#7fb7ff"))
            gradient.setColorAt(0.55, QColor("#4f8ce8"))
            gradient.setColorAt(1.0, QColor("#3468c8"))
        else:
            gradient.setColorAt(0.0, QColor("#6ea8ff"))
            gradient.setColorAt(1.0, QColor("#2f6feb"))
        painter.setPen(QPen(QColor(255, 255, 255, 54 if dark else 150), 1.0))
        painter.setBrush(gradient)
        painter.drawRoundedRect(body, radius, radius)
        # top gloss
        gloss = QLinearGradient(body.topLeft(), QPointF(body.left(), body.center().y()))
        gloss.setColorAt(0.0, QColor(255, 255, 255, 64))
        gloss.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gloss)
        painter.drawRoundedRect(body.adjusted(1.5, 1.5, -1.5, -size * 0.4), radius - 1, radius - 1)
        # M glyph
        s = size / 38.0
        pen = QPen(QColor(255, 255, 255, 246), 3.5 * s)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPolyline(
            [
                QPointF(10.2 * s, 26.2 * s),
                QPointF(10.2 * s, 12.0 * s),
                QPointF(19.0 * s, 21.0 * s),
                QPointF(27.8 * s, 12.0 * s),
                QPointF(27.8 * s, 26.2 * s),
            ]
        )
        painter.end()


class Sidebar(GlassPanel):
    """The left rail: brand, grouped navigation and live session summary."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(
            parent,
            tone="sidebar",
            radius=24,
            padding=(10, 16, 10, 14),
            shadow=True,
            object_name="Sidebar",
        )
        self.setFixedWidth(232)
        layout = self.layout()
        layout.setSpacing(0)

        # Brand -----------------------------------------------------------
        brand_row = QWidget()
        brand_layout = QHBoxLayout(brand_row)
        brand_layout.setContentsMargins(8, 2, 8, 12)
        brand_layout.setSpacing(11)
        brand_layout.addWidget(BrandMark(38), 0, Qt.AlignmentFlag.AlignVCenter)
        texts = QVBoxLayout()
        texts.setSpacing(0)
        title = QLabel("Mihomo Lite")
        title.setObjectName("Brand")
        sub = QLabel("Secure network workspace")
        sub.setObjectName("BrandSub")
        texts.addWidget(title)
        texts.addWidget(sub)
        brand_layout.addLayout(texts, 1)
        layout.addWidget(brand_row)

        line = QFrame()
        line.setObjectName("SidebarLine")
        line.setFixedHeight(1)
        layout.addWidget(line)
        layout.addSpacing(4)

        # Navigation ------------------------------------------------------
        self.nav = QListWidget(self)
        self.nav.setObjectName("Nav")
        self.nav.setFrameShape(QFrame.Shape.NoFrame)
        self.nav.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.nav.setMouseTracking(True)
        self.nav.viewport().setMouseTracking(True)
        self.nav.setCursor(Qt.CursorShape.PointingHandCursor)
        self.nav.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.nav.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.nav.setStyleSheet("QListWidget#Nav { background: transparent; border: none; padding: 0; outline: none; }")
        self.nav.setItemDelegate(NavDelegate(self.nav))
        for entry in NAV_ENTRIES:
            item = QListWidgetItem(entry.label)
            item.setData(KEY_ROLE, entry.key)
            if entry.section:
                item.setData(SECTION_ROLE, tr(entry.section))
            item.setSizeHint(QSize(0, 76 if entry.section else 46))
            self.nav.addItem(item)
        self.nav.setSpacing(0)
        self.nav.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout.addWidget(self.nav, 1)

        # Session summary card -------------------------------------------
        summary = GlassPanel(
            self,
            tone="subtle",
            radius=15,
            padding=(12, 10, 12, 10),
            shadow=False,
            object_name="SidebarSummary",
        )
        summary_layout = summary.layout()
        summary_layout.setSpacing(3)
        state_row = QHBoxLayout()
        state_row.setSpacing(7)
        self.status_dot = QLabel()
        self.status_dot.setObjectName("SidebarStatusDot")
        self.status_dot.setFixedSize(8, 8)
        self.state_label = ElidedLabel("Disconnected")
        self.state_label.setObjectName("SidebarState")
        state_row.addWidget(self.status_dot, 0, Qt.AlignmentFlag.AlignVCenter)
        state_row.addWidget(self.state_label, 1)
        summary_layout.addLayout(state_row)
        self.node_label = ElidedLabel("No node selected")
        self.node_label.setObjectName("SidebarNode")
        summary_layout.addWidget(self.node_label)
        self.profile_label = ElidedLabel("No profile")
        self.profile_label.setObjectName("SidebarMeta")
        summary_layout.addWidget(self.profile_label)
        layout.addWidget(summary)
        layout.addSpacing(8)

        footer = QHBoxLayout()
        footer.setContentsMargins(8, 0, 8, 0)
        version = QLabel(f"v{__version__}")
        version.setObjectName("BrandSub")
        core = QLabel("Local core")
        core.setObjectName("BrandSub")
        footer.addWidget(version)
        footer.addStretch(1)
        footer.addWidget(core)
        layout.addLayout(footer)

        self.state_label.setText(ConnectionState.STOPPED.label)
        self._set_dot(ConnectionState.STOPPED)

    # -- live summary ------------------------------------------------------
    def _set_dot(self, state: ConnectionState) -> None:
        if self.status_dot.property("state") != state.value:
            self.status_dot.setProperty("state", state.value)
            self.status_dot.style().unpolish(self.status_dot)
            self.status_dot.style().polish(self.status_dot)

    def set_state(self, state: ConnectionState) -> None:
        self.state_label.setText(state.label)
        self.state_label.setToolTip(state.label)
        self._set_dot(state)

    def set_node(self, name: str) -> None:
        text = name or "No node selected"
        self.node_label.setText(text)
        self.node_label.setToolTip(text)

    def set_profile(self, name: str) -> None:
        text = f"Profile · {name}" if name else "No profile"
        self.profile_label.setText(text)
        self.profile_label.setToolTip(text)

    def page_index(self, key: str) -> int:
        for index, entry in enumerate(NAV_ENTRIES):
            if entry.key == key:
                return index
        return 0


__all__ = [
    "BrandMark",
    "KEY_ROLE",
    "NAV_ENTRIES",
    "NavDelegate",
    "NavEntry",
    "SECTION_ROLE",
    "Sidebar",
    "paint_nav_icon",
]
