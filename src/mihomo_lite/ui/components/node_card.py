"""NodeCard: rich list-row painting for the Nodes page.

The backing widget stays a QListWidget so keyboard navigation, pixel scrolling
and the existing selection model keep working; this delegate paints each row as
a compact glass card instead of a plain text line.

Data is read from item roles, never fabricated: latency/jitter come from
ProxyManager, and an untested node shows a neutral dash.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QFont, QFontMetrics, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem

from mihomo_lite.i18n import tr
from mihomo_lite.ui import tokens
from mihomo_lite.ui.components.latency_badge import latency_tier
from mihomo_lite.ui.components.region_badge import paint_region_badge
from mihomo_lite.ui.region import pretty_node_name, region_info

NODE_ROLE = int(Qt.ItemDataRole.UserRole) + 20
DELAY_ROLE = NODE_ROLE + 1
JITTER_ROLE = NODE_ROLE + 2
ACTIVE_ROLE = NODE_ROLE + 3

_TIER_COLOURS = {
    "fast": "ok",
    "fair": "warn",
    "slow": "warn",
    "error": "error",
    "none": "neutral",
}


class NodeCard(QStyledItemDelegate):
    """Paints one node row: region marker, name, live meta, latency pill."""

    ROW_HEIGHT = 66

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:  # noqa: N802 - Qt naming
        return QSize(0, self.ROW_HEIGHT)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme = tokens.active_theme()
        dark = theme != "light"
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        focused = bool(option.state & QStyle.StateFlag.State_HasFocus)
        active = bool(index.data(ACTIVE_ROLE))
        rect = QRectF(option.rect).adjusted(0, 2, 0, -2)
        radius = 13.0

        if selected:
            accent = tokens.accent(theme, "blue")
            fill = QLinearGradient(rect.topLeft(), rect.bottomRight())
            fill.setColorAt(0.0, tokens.with_alpha(accent, 54 if dark else 32))
            fill.setColorAt(1.0, tokens.with_alpha(accent, 26 if dark else 12))
            border = tokens.with_alpha(accent, 96 if dark else 72)
            painter.setPen(QPen(border, 1.0))
            painter.setBrush(fill)
            painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
            if focused:
                painter.setPen(QPen(tokens.with_alpha(tokens.color(theme, "accent"), 210), 1.3))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(rect.adjusted(1.6, 1.6, -1.6, -1.6), radius - 1.2, radius - 1.2)
        elif hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(tokens.with_alpha(tokens.color(theme, "text"), 16 if dark else 12))
            painter.drawRoundedRect(rect, radius, radius)

        # Active route marker: a quiet vertical light on the left edge.
        content_left = rect.left() + 10
        if active:
            bar = tokens.accent(theme, "blue") if not selected else tokens.accent(theme, "ice")
            if dark:
                bar = tokens.accent(theme, "ice")
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(tokens.with_alpha(bar, 235))
            painter.drawRoundedRect(QRectF(rect.left() + 2.0, rect.center().y() - 12, 3.0, 24), 1.5, 1.5)
            content_left = rect.left() + 12

        # Region badge
        badge_rect = QRectF(content_left, rect.center().y() - 17, 34, 34)
        node = str(index.data(NODE_ROLE) or index.data(Qt.ItemDataRole.UserRole) or "")
        region = region_info(node)
        paint_region_badge(painter, badge_rect, region.code, theme=theme)
        content_left = badge_rect.right() + 11

        # Latency pill geometry (right side)
        delay = index.data(DELAY_ROLE)
        delay = int(delay) if delay is not None and str(delay) not in ("", "None") else None
        tier = latency_tier(delay)
        pill_w = 74.0
        pill_h = 26.0
        pill = QRectF(rect.right() - 10 - pill_w, rect.center().y() - pill_h / 2, pill_w, pill_h)
        tier_token = _TIER_COLOURS[tier]
        tier_colour = tokens.color(theme, tier_token)
        painter.setPen(QPen(tokens.with_alpha(tier_colour, 70 if dark else 56), 1.0))
        painter.setBrush(tokens.with_alpha(tier_colour, 26 if dark else 20))
        painter.drawRoundedRect(pill, pill_h / 2, pill_h / 2)

        # Latency text
        if delay is None:
            latency_text = "—"
        elif delay <= 0:
            latency_text = tr("Timeout")
        else:
            latency_text = f"{delay} ms"
        badge_font = QFont(option.font)
        badge_font.setPixelSize(11 if latency_text == "Timeout" else 12)
        badge_font.setWeight(QFont.Weight.DemiBold)
        metrics = QFontMetrics(badge_font)
        text_w = metrics.horizontalAdvance(latency_text)
        dot_r = 2.6
        total_w = dot_r * 2 + 5 + text_w
        start_x = pill.center().x() - total_w / 2
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(tier_colour)
        painter.drawEllipse(QRectF(start_x, pill.center().y() - dot_r, dot_r * 2, dot_r * 2))
        painter.setFont(badge_font)
        painter.setPen(tier_colour if delay is not None and (delay <= 0 or delay > 300) else tokens.color(theme, "text"))
        if tier in ("error", "slow"):
            painter.setPen(tier_colour)
        painter.drawText(
            QRectF(start_x + dot_r * 2 + 5, pill.top(), text_w + 4, pill.height()),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            latency_text,
        )

        # Name and metadata
        text_left = content_left
        text_right = pill.left() - 10
        text_width = max(20.0, text_right - text_left)
        name_font = QFont(option.font)
        name_font.setPixelSize(14)
        name_font.setWeight(QFont.Weight.DemiBold if (active or selected) else QFont.Weight.Medium)
        name_metrics = QFontMetrics(name_font)
        display_name = pretty_node_name(node) or "Unnamed node"
        name_text = name_metrics.elidedText(display_name, Qt.TextElideMode.ElideRight, int(text_width))
        painter.setFont(name_font)
        if selected or active or hovered:
            painter.setPen(tokens.color(theme, "text"))
        else:
            painter.setPen(tokens.color(theme, "text_dim"))
        painter.drawText(
            QRectF(text_left, rect.top() + 13, text_width, 20),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            name_text,
        )

        # Metadata line: active state or measured stability
        jitter = index.data(JITTER_ROLE)
        try:
            jitter = int(jitter) if jitter is not None else 0
        except (TypeError, ValueError):
            jitter = 0
        if active:
            meta_token, meta_text = "ok", tr("Active route")
            if delay is not None and delay > 0 and jitter:
                meta_text = tr("Active route · ±{jitter} ms").format(jitter=jitter)
        elif delay is None:
            meta_token, meta_text = "text_mute", tr("Not tested yet")
        elif delay <= 0:
            meta_token, meta_text = "error", tr("Last probe timed out")
        elif jitter:
            meta_token, meta_text = "text_mute", tr("Jitter ±{jitter} ms").format(jitter=jitter)
        else:
            meta_token, meta_text = "text_mute", tr("Probe measured")
        meta_font = QFont(option.font)
        meta_font.setPixelSize(11)
        meta_font.setWeight(QFont.Weight.DemiBold if active else QFont.Weight.Normal)
        meta_metrics = QFontMetrics(meta_font)
        meta_text = meta_metrics.elidedText(meta_text, Qt.TextElideMode.ElideRight, int(text_width))
        painter.setFont(meta_font)
        painter.setPen(tokens.color(theme, meta_token))
        painter.drawText(
            QRectF(text_left, rect.top() + 35, text_width, 18),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            meta_text,
        )
        painter.restore()


__all__ = ["ACTIVE_ROLE", "DELAY_ROLE", "JITTER_ROLE", "NODE_ROLE", "NodeCard"]
