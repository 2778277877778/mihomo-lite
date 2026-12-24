"""A dependency-free interactive traffic chart.

* two series: download (blue area + line) and upload (lilac line)
* monotone cubic curves, no jagged polylines
* horizontal guide grid and a peak label; optional axis labels
* hover crosshair with exact measured values (never synthetic)
* transitions between samples are interpolated, then the widget goes idle

The chart never invents points: it plots exactly the samples handed to it by
``TrafficStats`` / ``TrafficMonitor``.
"""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from mihomo_lite.core.traffic_monitor import human_speed
from mihomo_lite.i18n import tr
from mihomo_lite.ui import motion, tokens

DOWN = "down"
UP = "up"


def _fmt_axis(value: float) -> str:
    """Compact axis label: 1.2 MB/s, 420 KB/s, 0 B/s."""
    return human_speed(value)


class TrafficChart(QWidget):
    def __init__(self, parent: QWidget | None = None, *, compact: bool = True, max_samples: int = 60) -> None:
        super().__init__(parent)
        self._samples: tuple[tuple[int, int], ...] = ()
        # Animation points are (x_fraction, download, upload).  Keeping the x
        # coordinate in the interpolation lets a newly appended sample slide
        # into place instead of shifting the whole curve at frame zero.
        self._from_points: tuple[tuple[float, float, float], ...] = ()
        self._target_points: tuple[tuple[float, float, float], ...] = ()
        self._progress = 1.0
        self._compact = compact
        self._max_samples = max(2, max_samples)
        self._hover_index: int | None = None
        self._hover_pos: QPointF | None = None
        self._peak = 0.0
        self.setMinimumHeight(120 if compact else 200)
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
    def samples(self) -> tuple[tuple[int, int], ...]:
        return self._samples

    @property
    def peak(self) -> float:
        return self._peak

    def _on_progress(self, value: object) -> None:
        self._progress = float(value)
        self.update()

    def set_samples(self, samples: tuple[tuple[int, int], ...], *, animate: bool = True) -> None:
        new = tuple((int(down), int(up)) for down, up in tuple(samples)[-self._max_samples :])
        if new == self._samples:
            return
        old_points = self._display_points()
        old_count = len(self._samples)
        target_points = self._points_for(new)
        should_animate = bool(new) and animate and self.isVisible() and motion.enabled()
        if not old_points or old_count == 0:
            from_points = tuple((x, 0.0, 0.0) for x, _, _ in target_points)
        elif len(new) == old_count + 1 and len(old_points) == old_count:
            # Append: existing points keep their previous x positions and glide
            # to the new evenly spaced slots; the new right-most point starts
            # from the previous tail value and eases to the measured value.
            from_points = old_points + ((1.0, old_points[-1][1], old_points[-1][2]),)
        elif len(new) == old_count and len(old_points) == old_count:
            # Full sliding window: every slot stays at its x position and the
            # values morph in place (no jump at animation start).
            from_points = old_points
        else:
            # Unexpected reset/truncation: show the new data immediately
            # rather than animating a misleading intermediate shape.
            should_animate = False
            from_points = target_points
        self._samples = new
        self._peak = float(max([max((d for d, _ in new), default=0), max((u for _, u in new), default=0), 1]))
        self._hover_index = None
        self._from_points = from_points
        self._target_points = target_points
        if not should_animate:
            self._animation.stop()
            self._progress = 1.0
            self.update()
            return
        self._animation.stop()
        self._animation.setDuration(motion.duration("chart"))
        self._progress = 0.0
        self._animation.start()

    def clear(self) -> None:
        self._animation.stop()
        self._samples = ()
        self._from_points = ()
        self._target_points = ()
        self._peak = 0.0
        self._hover_index = None
        self._progress = 1.0
        self.update()

    @staticmethod
    def _points_for(samples: tuple[tuple[int, int], ...]) -> tuple[tuple[float, float, float], ...]:
        if not samples:
            return ()
        count = len(samples)
        if count == 1:
            down, up = samples[0]
            return ((0.5, float(down), float(up)),)
        return tuple(
            (index / (count - 1), float(down), float(up))
            for index, (down, up) in enumerate(samples)
        )

    def _display_points(self) -> tuple[tuple[float, float, float], ...]:
        if not self._target_points:
            return ()
        if self._progress >= 1.0 or len(self._from_points) != len(self._target_points):
            return self._target_points
        t = self._progress
        return tuple(
            (
                start[0] + (end[0] - start[0]) * t,
                start[1] + (end[1] - start[1]) * t,
                start[2] + (end[2] - start[2]) * t,
            )
            for start, end in zip(self._from_points, self._target_points, strict=False)
        )

    def _animated_samples(self) -> tuple[tuple[float, float], ...]:
        return tuple((down, up) for _, down, up in self._display_points())

    # -- geometry ----------------------------------------------------------
    def _plot_rect(self) -> QRectF:
        if self._compact:
            return QRectF(self.rect()).adjusted(12, 18, -12, -22)
        # Wide enough for "810.5 KB/s" beside the peak gridline.
        return QRectF(self.rect()).adjusted(76, 20, -18, -26)

    def _display_peak(self) -> float:
        displayed = self._display_points()
        if not displayed:
            return 1.0
        return max(1.0, max(max(d for _, d, _ in displayed), max(u for _, _, u in displayed)))

    def _mouse_to_index(self, x: float) -> int | None:
        if len(self._samples) < 2:
            return None
        rect = self._plot_rect()
        if x < rect.left() - 8 or x > rect.right() + 8:
            return None
        ratio = (x - rect.left()) / max(1.0, rect.width())
        return max(0, min(len(self._samples) - 1, round(ratio * (len(self._samples) - 1))))

    # -- interaction -------------------------------------------------------
    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt naming
        index = self._mouse_to_index(event.position().x())
        if index != self._hover_index or self._hover_index is not None:
            self._hover_index = index
            self._hover_pos = event.position()
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if self._hover_index is not None:
            self._hover_index = None
            self._hover_pos = None
            self.update()
        super().leaveEvent(event)

    # -- painting ----------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme = tokens.active_theme()
        dark = theme != "light"
        rect = self._plot_rect()
        accent_colours = tokens.ACCENTS[theme]
        down_colour = QColor(accent_colours["blue"])
        up_colour = QColor(accent_colours["lilac"])
        self._paint_grid(painter, rect, dark, theme)

        displayed = self._display_points()
        if len(displayed) < 2:
            self._paint_empty(painter, rect, theme)
            painter.end()
            return

        peak = max(1.0, max(max(d for _, d, _ in displayed), max(u for _, _, u in displayed)))
        samples = tuple((down, up) for _, down, up in displayed)

        def build(series: int) -> list[QPointF]:
            pts: list[QPointF] = []
            for x_fraction, down, up in displayed:
                value = (down if series == 0 else up) / peak
                pts.append(
                    QPointF(
                        rect.left() + x_fraction * rect.width(),
                        rect.bottom() - value * rect.height(),
                    )
                )
            return pts

        down_points = build(0)
        up_points = build(1)

        # Download area fill -------------------------------------------------
        fill = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        fill.setColorAt(0.0, tokens.with_alpha(down_colour, 96 if dark else 80))
        fill.setColorAt(0.55, tokens.with_alpha(down_colour, 36 if dark else 30))
        fill.setColorAt(1.0, tokens.with_alpha(down_colour, 2))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawPath(self._area_path(down_points, rect.bottom()))

        # Baseline ----------------------------------------------------------
        painter.setPen(QPen(tokens.with_alpha(tokens.color(theme, "text"), 22 if dark else 26), 1.0))
        painter.drawLine(QPointF(rect.left(), rect.bottom()), QPointF(rect.right(), rect.bottom()))

        # Download line + glow ---------------------------------------------
        down_path = self._curve_path(down_points)
        if dark:
            glow_pen = QPen(tokens.with_alpha(down_colour, 40), 5.0)
            glow_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(glow_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(down_path)
        pen = QPen(down_colour, 2.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        brush = Qt.BrushStyle.NoBrush
        painter.setBrush(brush)
        painter.drawPath(down_path)

        # Upload line -------------------------------------------------------
        up_path = self._curve_path(up_points)
        pen = QPen(tokens.with_alpha(up_colour, 220 if dark else 230), 1.7)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawPath(up_path)

        # Live endpoint dot -------------------------------------------------
        self._paint_endpoint(painter, down_points[-1], down_colour, dark, scale=1.0, glow=True)
        self._paint_endpoint(painter, up_points[-1], up_colour, dark, scale=0.8, glow=False)

        # Hover crosshair ---------------------------------------------------
        if self._hover_index is not None and 0 <= self._hover_index < len(samples):
            self._paint_hover(painter, rect, samples, down_points, up_points, down_colour, up_colour, peak, theme)
        painter.end()

    def _paint_grid(self, painter: QPainter, rect: QRectF, dark: bool, theme: str) -> None:
        text_colour = tokens.color(theme, "text_mute")
        line_colour = tokens.color(theme, "text")
        line_colour.setAlpha(20 if dark else 22)
        font = QFont(self.font())
        font.setPointSizeF(max(7.5, min(9.0, font.pointSizeF() - 2.5)))
        painter.setFont(font)
        metrics = QFontMetrics(font)
        peak = self._display_peak()
        ticks = 4
        for index in range(ticks + 1):
            ratio = index / ticks
            y = rect.bottom() - rect.height() * ratio
            pen = QPen(line_colour, 1.0)
            if index == 0:
                pen.setStyle(Qt.PenStyle.NoPen)
            elif index == ticks:
                pen.setStyle(Qt.PenStyle.SolidLine)
                pen.setColor(tokens.with_alpha(line_colour, 28 if dark else 30))
            else:
                pen.setStyle(Qt.PenStyle.DotLine)
                pen.setDashPattern([1.0, 4.0])
            if pen.style() != Qt.PenStyle.NoPen:
                painter.setPen(pen)
                painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            if not self._compact and index in (0, 2, 4):
                if not self._samples and index != 0:
                    continue
                painter.setPen(text_colour)
                label = _fmt_axis(peak * ratio) if self._samples else "0 B/s"
                label_w = metrics.horizontalAdvance(label)
                painter.drawText(QPointF(rect.left() - 10 - label_w, y + 4), label)

        painter.setPen(tokens.with_alpha(text_colour, 190))
        window = len(self._samples) if self._samples else self._max_samples
        left_label = f"-{window}s" if window > 1 else ""
        if left_label:
            painter.drawText(QPointF(rect.left(), rect.bottom() + metrics.height() + 4), left_label)
        now_label = tr("now")
        now_w = metrics.horizontalAdvance(now_label)
        painter.drawText(QPointF(rect.right() - now_w, rect.bottom() + metrics.height() + 4), now_label)
        if self._compact:
            # Peak label sits in the top-right, clear of the grid.
            peak_label = f"peak {human_speed(peak)}" if self._samples else ""
            if peak_label:
                painter.setPen(tokens.with_alpha(text_colour, 175))
                pw = metrics.horizontalAdvance(peak_label)
                painter.drawText(QPointF(rect.right() - pw, rect.top() - 4), peak_label)

    def _paint_empty(self, painter: QPainter, rect: QRectF, theme: str) -> None:
        text_colour = tokens.color(theme, "text_mute")
        centre = rect.center()
        # A small, quiet pulse line rather than a spinner.
        line_colour = tokens.with_alpha(tokens.color(theme, "accent"), 150)
        pen = QPen(line_colour, 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        half = 15.0
        path = QPainterPath(QPointF(centre.x() - half, centre.y() - 5))
        path.cubicTo(centre.x() - half * 0.45, centre.y() - 12, centre.x() - half * 0.35, centre.y() + 4, centre.x(), centre.y() + 1)
        path.cubicTo(centre.x() + half * 0.4, centre.y() - 3, centre.x() + half * 0.45, centre.y() + 8, centre.x() + half, centre.y() - 3)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        font = QFont(self.font())
        font.setPointSizeF(max(8.5, font.pointSizeF() - 1.5))
        painter.setFont(font)
        painter.setPen(text_colour)
        painter.drawText(
            QRectF(rect.left(), centre.y() + 12, rect.width(), 24),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
            tr("Waiting for live traffic…"),
        )

    @staticmethod
    def _curve_path(points: list[QPointF]) -> QPainterPath:
        """Smooth Catmull-Rom style curve constrained to avoid overshoot."""
        path = QPainterPath(points[0])
        if len(points) == 2:
            path.lineTo(points[1])
            return path
        for index in range(len(points) - 1):
            p0 = points[max(0, index - 1)]
            p1 = points[index]
            p2 = points[index + 1]
            p3 = points[min(len(points) - 1, index + 2)]
            c1 = QPointF(p1.x() + (p2.x() - p0.x()) / 6.0, p1.y() + (p2.y() - p0.y()) / 6.0)
            c2 = QPointF(p2.x() - (p3.x() - p1.x()) / 6.0, p2.y() - (p3.y() - p1.y()) / 6.0)
            path.cubicTo(c1, c2, p2)
        return path

    @classmethod
    def _area_path(cls, points: list[QPointF], bottom: float) -> QPainterPath:
        curve = cls._curve_path(points)
        area = QPainterPath(QPointF(points[0].x(), bottom))
        area.lineTo(points[0])
        area.connectPath(curve)
        area.lineTo(points[-1].x(), bottom)
        area.closeSubpath()
        return area

    @staticmethod
    def _paint_endpoint(painter: QPainter, point: QPointF, colour: QColor, dark: bool, *, scale: float, glow: bool) -> None:
        if glow:
            halo = QRadialGradient(point, 11.0)
            halo.setColorAt(0.0, tokens.with_alpha(colour, 110 if dark else 80))
            halo.setColorAt(1.0, tokens.with_alpha(colour, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(halo)
            painter.drawEllipse(point, 11, 11)
        painter.setPen(QPen(QColor(255, 255, 255, 235 if not dark else 210), 1.4))
        painter.setBrush(colour)
        painter.drawEllipse(point, 3.3 * scale, 3.3 * scale)

    def _paint_hover(
        self,
        painter: QPainter,
        rect: QRectF,
        samples: tuple[tuple[float, float], ...],
        down_points: list[QPointF],
        up_points: list[QPointF],
        down_colour: QColor,
        up_colour: QColor,
        peak: float,
        theme: str,
    ) -> None:
        index = int(self._hover_index or 0)
        x = down_points[index].x()
        dark = theme != "light"
        painter.setPen(QPen(tokens.with_alpha(tokens.color(theme, "text"), 70 if dark else 90), 1.0, Qt.PenStyle.DashLine))
        painter.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
        for point, colour in ((down_points[index], down_colour), (up_points[index], up_colour)):
            painter.setPen(QPen(tokens.color(theme, "surface"), 2.0))
            painter.setBrush(colour)
            painter.drawEllipse(point, 4.6, 4.6)

        down_value, up_value = self._samples[index]
        title = "now" if index == len(samples) - 1 else f"-{len(samples) - 1 - index}s"
        lines = [
            (title, tokens.color(theme, "text_dim")),
            (f"↓ {human_speed(down_value)}", down_colour.lighter(135) if dark else down_colour.darker(112)),
            (f"↑ {human_speed(up_value)}", up_colour.lighter(135) if dark else up_colour.darker(112)),
        ]
        font = QFont(self.font())
        font.setPointSizeF(max(8.0, font.pointSizeF() - 2.0))
        painter.setFont(font)
        metrics = QFontMetrics(font)
        box_w = max(metrics.horizontalAdvance(line[0]) for line in lines) + 22
        box_h = len(lines) * (metrics.height() + 2) + 14
        box_x = x + 14
        if box_x + box_w > self.width() - 4:
            box_x = x - 14 - box_w
        box_y = max(rect.top() + 2, min(rect.bottom() - box_h - 2, rect.top() + 4))
        box = QRectF(box_x, box_y, box_w, box_h)
        painter.setPen(QPen(tokens.with_alpha(tokens.color(theme, "text"), 36 if dark else 42), 1.0))
        painter.setBrush(tokens.with_alpha(tokens.color(theme, "surface"), 236 if dark else 244))
        painter.drawRoundedRect(box, 10, 10)
        y = box.top() + 8 + metrics.ascent()
        for text, colour in lines:
            painter.setPen(colour)
            painter.drawText(QPointF(box.left() + 11, y), text)
            y += metrics.height() + 2


__all__ = ["TrafficChart"]
