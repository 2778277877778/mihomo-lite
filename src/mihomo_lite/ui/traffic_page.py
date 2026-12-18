"""Statistics page: live speed, real daily history and session totals."""

from __future__ import annotations

from datetime import date, timedelta

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from mihomo_lite.core.services import Services
from mihomo_lite.core.traffic_monitor import TrafficSample, human_bytes, human_speed
from mihomo_lite.i18n import tr
from mihomo_lite.ui.components.animated_number import AnimatedNumber
from mihomo_lite.ui.components.floating_nav import FloatingNav
from mihomo_lite.ui.components.panel import GlassButton, GlassPanel
from mihomo_lite.ui.widgets.history_chart import HistoryChart
from mihomo_lite.ui.widgets.traffic_chart import TrafficChart


class TrafficPage(QWidget):
    def __init__(self, services: Services, parent=None) -> None:
        super().__init__(parent)
        self._services = services
        self._history_days = 7
        self._history: tuple[tuple[str, int, int], ...] = ()
        self._build()
        services.traffic.sample.connect(self._on_sample)
        stats = getattr(services, "stats", None)
        if stats is not None:
            stats.updated.connect(self._on_stats)
            snapshot = getattr(stats, "snapshot", None)
            if snapshot is not None:
                self._on_stats(snapshot)

    # -- construction ------------------------------------------------------
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 10, 26, 16)
        root.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(10)
        titles = QVBoxLayout()
        titles.setSpacing(3)
        title = QLabel("Statistics")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Live throughput, session peaks and real traffic history.")
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles, 1)
        self._reset_button = GlassButton("Reset today", variant="secondary")
        self._reset_button.setToolTip(tr("Clear today's counters. Earlier days are kept."))
        self._reset_button.clicked.connect(self._reset_today)
        header.addWidget(self._reset_button, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(header)

        # Summary strip -----------------------------------------------------
        strip = GlassPanel(self, tone="panel", radius=22, padding=(20, 12, 20, 12), shadow=True, object_name="StatsStrip")
        layout = strip.layout()
        layout.setSpacing(0)
        row = QHBoxLayout()
        row.setSpacing(16)
        self._down_value = AnimatedNumber("0 B/s", self, formatter=human_speed)
        self._down_value.setObjectName("StatValueBlue")
        self._down_sub = QLabel(tr("Current rate"))
        self._down_sub.setObjectName("StatSub")
        row.addWidget(self._stat_column("Live download", self._down_value, self._down_sub), 4)
        row.addWidget(self._separator(), 0)
        self._up_value = AnimatedNumber("0 B/s", self, formatter=human_speed)
        self._up_value.setObjectName("StatValueLilac")
        self._up_sub = QLabel(tr("Current rate"))
        self._up_sub.setObjectName("StatSub")
        row.addWidget(self._stat_column("Live upload", self._up_value, self._up_sub), 4)
        row.addWidget(self._separator(), 0)
        self._session_value = AnimatedNumber("0 B", self, formatter=human_bytes)
        self._session_value.setObjectName("StatValue")
        self._session_sub = QLabel("Peak ↓ 0 B/s · ↑ 0 B/s")
        self._session_sub.setObjectName("StatSub")
        row.addWidget(self._stat_column("This session", self._session_value, self._session_sub), 4)
        row.addWidget(self._separator(), 0)
        self._today_value = AnimatedNumber("0 B", self, formatter=human_bytes)
        self._today_value.setObjectName("StatValue")
        self._today_sub = QLabel("↓ 0 B · ↑ 0 B")
        self._today_sub.setObjectName("StatSub")
        row.addWidget(self._stat_column("Today", self._today_value, self._today_sub), 4)
        layout.addLayout(row)
        root.addWidget(strip)

        # Live chart --------------------------------------------------------
        live_panel = GlassPanel(self, tone="panel", radius=22, padding=(18, 13, 18, 10), shadow=True, object_name="LivePanel")
        live_layout = live_panel.layout()
        live_layout.setSpacing(4)
        live_head = QHBoxLayout()
        live_head.setSpacing(8)
        live_title = QLabel("Live traffic")
        live_title.setObjectName("PanelTitle")
        live_head.addWidget(live_title)
        live_hint = QLabel("Last 2 minutes · hover to inspect")
        live_hint.setObjectName("PanelHint")
        live_head.addWidget(live_hint)
        live_head.addStretch(1)
        live_head.addWidget(self._legend_dot("LegendDotDown"))
        live_head.addWidget(self._legend_text("Download"))
        live_head.addWidget(self._legend_dot("LegendDotUp"))
        live_head.addWidget(self._legend_text("Upload"))
        live_layout.addLayout(live_head)
        self._chart = TrafficChart(self, compact=False, max_samples=120)
        self._chart.setMinimumHeight(128)
        live_layout.addWidget(self._chart, 1)
        root.addWidget(live_panel, 3)

        # History -----------------------------------------------------------
        history_panel = GlassPanel(self, tone="panel", radius=22, padding=(18, 13, 18, 10), shadow=True, object_name="HistoryPanel")
        history_layout = history_panel.layout()
        history_layout.setSpacing(4)
        hist_head = QHBoxLayout()
        hist_head.setSpacing(8)
        hist_title = QLabel("Traffic history")
        hist_title.setObjectName("PanelTitle")
        hist_head.addWidget(hist_title)
        hist_hint = QLabel("Daily totals")
        hist_hint.setObjectName("PanelHint")
        hist_head.addWidget(hist_hint)
        hist_head.addStretch(1)
        self._history_nav = FloatingNav(
            [("7d", "7 days"), ("14d", "14 days"), ("30d", "30 days")],
            value="7d",
            min_item_width=62,
        )
        self._history_nav.changed.connect(self._on_range_changed)
        hist_head.addWidget(self._history_nav, 0, Qt.AlignmentFlag.AlignVCenter)
        history_layout.addLayout(hist_head)
        self._trend_label = QLabel("")
        self._trend_label.setObjectName("Hint")
        history_layout.addWidget(self._trend_label)
        self._history = HistoryChart(self)
        self._history.setMinimumHeight(112)
        history_layout.addWidget(self._history, 1)
        root.addWidget(history_panel, 3)

    @staticmethod
    def _legend_dot(name: str) -> QLabel:
        dot = QLabel()
        dot.setObjectName(name)
        dot.setFixedSize(7, 7)
        return dot

    @staticmethod
    def _legend_text(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("LegendText")
        return label

    def _stat_column(self, label: str, value: QWidget, sub: QWidget) -> QWidget:
        column = QWidget()
        column.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        col = QVBoxLayout(column)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)
        caption = QLabel(label.upper())
        caption.setObjectName("MetricLabel")
        col.addWidget(caption)
        col.addWidget(value)
        col.addWidget(sub)
        return column

    @staticmethod
    def _separator() -> QFrame:
        line = QFrame()
        line.setObjectName("StatDivider")
        line.setFixedWidth(1)
        return line

    # -- behaviour ---------------------------------------------------------
    def _reset_today(self) -> None:
        stats = getattr(self._services, "stats", None)
        if stats is not None:
            stats.reset_today()

    def _on_range_changed(self, key: str) -> None:
        days = {"7d": 7, "14d": 14, "30d": 30}.get(key, 7)
        if days == self._history_days:
            return
        self._history_days = days
        self._history.set_days(days)

    # -- live data ---------------------------------------------------------
    def _on_sample(self, sample: TrafficSample) -> None:
        self._down_value.set_value(float(sample.down), human_speed)
        self._up_value.set_value(float(sample.up), human_speed)

    def _on_stats(self, snapshot: object) -> None:
        today_down = int(getattr(snapshot, "today_down", 0) or 0)
        today_up = int(getattr(snapshot, "today_up", 0) or 0)
        session_down = int(getattr(snapshot, "session_down", 0) or 0)
        session_up = int(getattr(snapshot, "session_up", 0) or 0)
        peak_down = float(getattr(snapshot, "peak_down", 0) or 0)
        peak_up = float(getattr(snapshot, "peak_up", 0) or 0)

        self._today_value.set_value(float(today_down + today_up), human_bytes)
        self._today_sub.setText(f"↓ {human_bytes(today_down)} · ↑ {human_bytes(today_up)}")
        self._session_value.set_value(float(session_down + session_up), human_bytes)
        self._session_sub.setText(
            tr("Peak ↓ {down} · ↑ {up}").format(down=human_speed(peak_down), up=human_speed(peak_up))
        )

        samples = tuple(getattr(snapshot, "samples", ()) or ())
        self._chart.set_samples(samples)

        history = tuple(getattr(snapshot, "history", ()) or ())
        self._history.set_history(history)
        self._update_trend(history)

    def _update_trend(self, history: tuple[tuple[str, int, int], ...]) -> None:
        totals: dict[str, int] = {}
        for entry in history:
            try:
                key, down, up = entry
                totals[str(key)] = int(down) + int(up)
            except (TypeError, ValueError):
                continue
        today = date.today()
        today_total = totals.get(today.isoformat(), 0)
        yesterday_total = totals.get((today - timedelta(days=1)).isoformat(), 0)
        if yesterday_total > 0:
            change = (today_total - yesterday_total) / yesterday_total * 100.0
            arrow = "↑" if change >= 0 else "↓"
            text = tr("Today {today} · {arrow} {change:.0f}% vs yesterday").format(
                today=human_bytes(today_total), arrow=arrow, change=abs(change)
            )
        elif today_total > 0:
            text = tr("Today {today} · no earlier day to compare yet").format(today=human_bytes(today_total))
        else:
            text = tr("No traffic recorded yet. Totals appear as soon as data flows.")
        self._trend_label.setText(text)


__all__ = ["TrafficPage"]
