"""Historical traffic chart: real per-day download/upload bars with inspection.

Data comes from ``TrafficSnapshot.history`` (persisted daily totals plus today's
running counters).  Missing days are drawn as zero gaps; no interpolation or
sample data is generated.  Hovering a column shows the exact measured totals.
"""

from __future__ import annotations

from datetime import date, timedelta

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPen,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from mihomo_lite.core.traffic_monitor import human_bytes
from mihomo_lite.i18n import tr
from mihomo_lite.ui import motion, tokens


class HistoryChart(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._raw: dict[str, tuple[int, int]] = {}
        self._days = 7
        self._values: list[tuple[date, int, int]] = []
        self._hover_index: int | None = None
        self._progress = 1.0
        self._from_bars: list[tuple[float, float]] = []
        self._end_day: date = date.today()
        self.setMinimumHeight(140)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._animation = QVariantAnimation(self)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.valueChanged.connect(self._on_progress)

    # -- data --------------------------------------------------------------
    @property
    def values(self) -> list[tuple[date, int, int]]:
        return list(self._values)

    def _on_progress(self, value: object) -> None:
        self._progress = float(value)
        self.update()

    def _rebuild(self) -> None:
        end = date.today()
        start = end - timedelta(days=self._days - 1)
        values: list[tuple[date, int, int]] = []
        cursor = start
        while cursor <= end:
            down, up = self._raw.get(cursor.isoformat(), (0, 0))
            values.append((cursor, int(down), int(up)))
            cursor += timedelta(days=1)
        self._values = values

    def set_history(
        self,
        history: tuple[tuple[str, int, int], ...] | list[tuple[str, int, int]],
        *,
        days: int | None = None,
        animate: bool = True,
    ) -> None:
        if days is not None:
            self._days = max(1, int(days))
        mapping: dict[str, tuple[int, int]] = {}
        for entry in history or ():
            try:
                key, down, up = entry
                mapping[str(key)] = (max(0, int(down)), max(0, int(up)))
            except (TypeError, ValueError):
                continue
        if mapping == self._raw and self._values and (days is None or len(self._values) == self._days):
            return
        previous = self._display_values()
        previous_count = len(self._values)
        changed = mapping != self._raw
        self._raw = mapping
        self._rebuild()
        self._hover_index = None
        target = [(float(down), float(up)) for _, down, up in self._values]
        if not animate or not changed or not self.isVisible() or not motion.enabled() or not target:
            self._animation.stop()
            self._from_bars = []
            self._progress = 1.0
            self.update()
            return
        if previous and len(previous) == len(target) and previous_count == len(target):
            # Same date range: continue from the currently displayed heights so
            # a live update to today's bar eases to the new total instead of
            # dropping every bar to zero and regrowing it.
            self._from_bars = previous
        else:
            self._from_bars = [(0.0, 0.0)] * len(target)
        self._animation.stop()
        self._animation.setDuration(motion.duration("chart"))
        self._progress = 0.0
        self._animation.start()

    def set_days(self, days: int, *, animate: bool = True) -> None:
        days = max(1, int(days))
        if days == self._days:
            return
        self._days = days
        self._rebuild()
        self._hover_index = None
        if not animate or not self.isVisible() or not motion.enabled():
            self._animation.stop()
            self._from_bars = []
            self._progress = 1.0
            self.update()
            return
        self._from_bars = [(0.0, 0.0)] * len(self._values)
        self._animation.stop()
        self._animation.setDuration(motion.duration("chart"))
        self._progress = 0.0
        self._animation.start()

    @property
    def days(self) -> int:
        return self._days

    # -- geometry ----------------------------------------------------------
    def _plot_rect(self) -> QRectF:
        return QRectF(self.rect()).adjusted(56, 18, -16, -26)

    def _bar_geometry(self, rect: QRectF, count: int) -> tuple[float, float, float]:
        slot = rect.width() / max(1, count)
        bar_w = max(3.0, min(13.0, slot * 0.24))
        gap = max(2.0, min(5.0, slot * 0.08))
        return slot, bar_w, gap

    def _column_at(self, x: float) -> int | None:
        if not self._values:
            return None
        rect = self._plot_rect()
        if x < rect.left() or x > rect.right():
            return None
        slot, _, _ = self._bar_geometry(rect, len(self._values))
        index = int((x - rect.left()) / max(1.0, slot))
        return max(0, min(len(self._values) - 1, index))

    # -- interaction -------------------------------------------------------
    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt naming
        index = self._column_at(event.position().x())
        if index != self._hover_index:
            self._hover_index = index
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if self._hover_index is not None:
            self._hover_index = None
            self.update()
        super().leaveEvent(event)

    # -- painting ----------------------------------------------------------
    def _display_values(self) -> list[tuple[float, float]]:
        target = [(float(down), float(up)) for _, down, up in self._values]
        if not target:
            return []
        if self._progress >= 1.0 or len(self._from_bars) != len(target):
            return target
        t = self._progress
        return [
            (
                start[0] + (end[0] - start[0]) * t,
                start[1] + (end[1] - start[1]) * t,
            )
            for start, end in zip(self._from_bars, target, strict=False)
        ]

    def _display_peak(self) -> float:
        peak = 0
        for down, up in self._display_values():
            peak = max(peak, int(down + up), int(down), int(up))
        return float(max(1, peak))

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme = tokens.active_theme()
        dark = theme != "light"
        rect = self._plot_rect()
        accent_colours = tokens.ACCENTS[theme]
        down_colour = QColor(accent_colours["blue"])
        up_colour = QColor(accent_colours["lilac"])
        font = QFont(self.font())
        font.setPixelSize(10)
        painter.setFont(font)
        metrics = QFontMetrics(font)

        if not self._values:
            painter.setPen(tokens.color(theme, "text_mute"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, tr("No history yet"))
            painter.end()
            return

        has_data = any(down or up for _, down, up in self._values)
        displayed = self._display_values()
        peak = self._display_peak()

        # Grid + Y labels ---------------------------------------------------
        line_colour = tokens.color(theme, "text", 22 if dark else 24)
        for step in range(5):
            ratio = step / 4
            y = rect.bottom() - rect.height() * ratio
            if step == 0:
                pen = QPen(tokens.with_alpha(tokens.color(theme, "text"), 30 if dark else 34), 1.0)
                painter.setPen(pen)
                painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            elif step < 4:
                pen = QPen(line_colour, 1.0, Qt.PenStyle.DotLine)
                pen.setDashPattern([1.0, 4.0])
                painter.setPen(pen)
                painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            label = human_bytes(peak * ratio) if has_data else "0 B"
            painter.setPen(tokens.color(theme, "text_mute"))
            lw = metrics.horizontalAdvance(label)
            painter.drawText(QPointF(rect.left() - 10 - lw, y + 3.5), label)

        if not has_data:
            painter.setPen(tokens.color(theme, "text_mute"))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, tr("No history yet"))
            painter.end()
            return

        count = len(self._values)
        slot, bar_w, gap = self._bar_geometry(rect, count)
        today = date.today()
        # X label stride keeps at most ~7 labels regardless of range.
        stride = max(1, (count + 6) // 7)
        label_indices = set(range(0, count, stride))
        label_indices.add(count - 1)
        last_label_right = -1e9

        for index, (day, _raw_down, _raw_up) in enumerate(self._values):
            down, up = displayed[index] if index < len(displayed) else (0.0, 0.0)
            slot_left = rect.left() + index * slot
            centre = slot_left + slot / 2
            hovered = self._hover_index == index
            if hovered:
                highlight = tokens.with_alpha(tokens.color(theme, "text"), 20 if dark else 14)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(highlight)
                painter.drawRoundedRect(QRectF(slot_left + 1, rect.top() - 4, slot - 2, rect.height() + 6), 8, 8)
            group_w = bar_w * 2 + gap
            base_x = centre - group_w / 2
            for offset, value, colour in ((0.0, down, down_colour), (bar_w + gap, up, up_colour)):
                scaled = (value / peak) * rect.height()
                if scaled <= 0.2:
                    continue
                bar_h = max(2.0, scaled)
                bar_rect = QRectF(base_x + offset, rect.bottom() - bar_h, bar_w, bar_h)
                gradient = QLinearGradient(bar_rect.topLeft(), bar_rect.bottomLeft())
                gradient.setColorAt(0.0, tokens.with_alpha(colour, 245 if dark else 235))
                gradient.setColorAt(1.0, tokens.with_alpha(colour, 130 if dark else 110))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(gradient)
                radius = min(3.0, bar_w / 2, bar_h / 2)
                painter.drawRoundedRect(bar_rect, radius, radius)

            if index in label_indices:
                label = tr("Today") if day == today else day.strftime("%b %d")
                painter.setPen(tokens.color(theme, "text" if day == today else "text_mute"))
                label_w = metrics.horizontalAdvance(label)
                max_x = self.width() - 4 - label_w
                x = min(max(rect.left(), centre - label_w / 2), max_x)
                if label_indices and index == 0:
                    x = rect.left()
                if index == count - 1:
                    x = min(max_x, rect.right() - label_w)
                if x < last_label_right + 8 and index != 0:
                    pass
                else:
                    painter.drawText(QPointF(x, rect.bottom() + 16), label)
                    last_label_right = x + label_w
            # subtle baseline tick
            if index in label_indices:
                painter.setPen(QPen(tokens.with_alpha(tokens.color(theme, "text"), 40 if dark else 48), 1.0))
                painter.drawLine(QPointF(centre, rect.bottom() + 1), QPointF(centre, rect.bottom() + 4))

        # Hover tooltip -----------------------------------------------------
        if self._hover_index is not None and 0 <= self._hover_index < count:
            day, down, up = self._values[self._hover_index]
            title = tr("Today") if day == today else day.strftime("%A, %b %d")
            lines = [
                (title, tokens.color(theme, "text_dim")),
                (f"↓ {human_bytes(down)}", down_colour.lighter(130) if dark else down_colour.darker(112)),
                (f"↑ {human_bytes(up)}", up_colour.lighter(130) if dark else up_colour.darker(112)),
                (f"Σ {human_bytes(down + up)}", tokens.color(theme, "text")),
            ]
            box_w = max(metrics.horizontalAdvance(line[0]) for line in lines) + 24
            line_h = metrics.height() + 3
            box_h = len(lines) * line_h + 14
            slot_left = rect.left() + self._hover_index * slot
            box_x = slot_left + slot + 6
            if box_x + box_w > self.width() - 4:
                box_x = slot_left - 6 - box_w
            box_x = max(4.0, box_x)
            box_y = rect.top() + 2
            box = QRectF(box_x, box_y, box_w, box_h)
            painter.setPen(QPen(tokens.with_alpha(tokens.color(theme, "text"), 38 if dark else 44), 1.0))
            painter.setBrush(tokens.with_alpha(tokens.color(theme, "surface"), 242 if dark else 248))
            painter.drawRoundedRect(box, 10, 10)
            y = box.top() + 8 + metrics.ascent()
            for text, colour in lines:
                painter.setPen(colour)
                painter.drawText(QPointF(box.left() + 12, y), text)
                y += line_h
        painter.end()


__all__ = ["HistoryChart"]
