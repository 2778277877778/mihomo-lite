"""Dashboard: the one screen that answers 'is it on, and what is it doing'."""

from __future__ import annotations

import time
from collections import deque

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from mihomo_lite.core import net_tools
from mihomo_lite.core.services import Services
from mihomo_lite.core.traffic_monitor import TrafficSample, human_bytes
from mihomo_lite.i18n import tr
from mihomo_lite.models.app_state import ConnectionState
from mihomo_lite.ui.components.animated_number import AnimatedNumber
from mihomo_lite.ui.components.connection_orb import ConnectionOrb
from mihomo_lite.ui.components.latency_badge import LatencyBadge
from mihomo_lite.ui.components.panel import GlassButton, GlassPanel
from mihomo_lite.ui.components.region_badge import RegionBadge
from mihomo_lite.ui.components.speed_indicator import SpeedIndicator
from mihomo_lite.ui.region import pretty_node_name, region_info
from mihomo_lite.ui.widgets.elided import ElidedLabel
from mihomo_lite.ui.widgets.status import StatusPill
from mihomo_lite.ui.widgets.traffic_chart import TrafficChart
from mihomo_lite.utils.net import local_ip


class DashboardPage(QWidget):
    open_settings_requested = Signal()

    def __init__(self, services: Services, parent=None) -> None:
        super().__init__(parent)
        self._services = services
        self._last_sample = TrafficSample()
        self._usage_text = "-"
        self._public_ip: str | None = None
        self._ip_busy = False
        self._watched_window: QWidget | None = None
        self._app_state_connected = False
        self._fallback_samples: deque[tuple[int, int]] = deque(maxlen=60)
        self._has_stats = getattr(services, "stats", None) is not None
        self._build()

        services.connection.state_changed.connect(self._on_state)
        services.connection.session_changed.connect(lambda _s: self._refresh_session())
        services.traffic.sample.connect(self._on_traffic)
        services.proxy.groups_updated.connect(lambda _g, _n: self._refresh_current_node())
        services.proxy.node_stats.connect(self._on_node_stats)
        services.proxy.mode_changed.connect(self._sync_mode)
        services.connection.state_changed.connect(self._on_mode_state)
        services.profiles.profiles_changed.connect(self._refresh_session)
        services.profiles.active_changed.connect(lambda _p: self._refresh_session())
        stats = getattr(services, "stats", None)
        if stats is not None:
            stats.updated.connect(self._on_stats)

        self._uptime_timer = QTimer(self)
        self._uptime_timer.setInterval(1000)
        self._uptime_timer.timeout.connect(self._refresh_uptime)
        self._uptime_timer.start()

        # Latency/jitter sampling: 5 s while the app is in front, 15 s in the
        # background. The timer interval is adjusted on window/app state changes.
        self._delay_timer = QTimer(self)
        self._delay_timer.setInterval(self._probe_interval_ms())
        self._delay_timer.timeout.connect(self._probe_current_node)
        self._delay_timer.start()
        QTimer.singleShot(0, self._watch_window_state)
        QTimer.singleShot(3000, self._probe_current_node)

        self._ip_timer = QTimer(self)
        self._ip_timer.setInterval(60000)
        self._ip_timer.timeout.connect(self._check_public_ip)
        self._ip_timer.start()

        self._on_state(services.connection.state)
        self._refresh_session()
        if stats is not None:
            self._on_stats(stats.snapshot)
        mode = getattr(services.proxy, "mode", "")
        if mode:
            self._sync_mode(mode)

    # -- latency probe cadence --------------------------------------------
    def _probe_interval_ms(self) -> int:
        window = self.window()
        app = QApplication.instance()
        foreground = bool(
            window is not None
            and window.isVisible()
            and not window.isMinimized()
            and app is not None
            and app.applicationState() == Qt.ApplicationState.ApplicationActive
        )
        return 5000 if foreground else 15000

    def _watch_window_state(self) -> None:
        app = QApplication.instance()
        if app is not None and not self._app_state_connected:
            app.applicationStateChanged.connect(self._on_app_state_changed)
            self._app_state_connected = True
        window = self.window()
        if window is not None and window is not self._watched_window:
            window.installEventFilter(self)
            self._watched_window = window
        self._update_probe_interval()

    def _on_app_state_changed(self, _state: object) -> None:
        self._update_probe_interval()

    def _update_probe_interval(self) -> None:
        interval = self._probe_interval_ms()
        if self._delay_timer.interval() != interval:
            self._delay_timer.setInterval(interval)
            if self._delay_timer.isActive():
                self._delay_timer.start(interval)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt naming
        if obj is self._watched_window and event.type() in (
            QEvent.Type.WindowActivate,
            QEvent.Type.WindowDeactivate,
            QEvent.Type.Show,
            QEvent.Type.Hide,
            QEvent.Type.WindowStateChange,
        ):
            self._update_probe_interval()
        return super().eventFilter(obj, event)

    # -- construction ------------------------------------------------------
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 10, 26, 16)
        root.setSpacing(12)

        # Header -----------------------------------------------------------
        header = QHBoxLayout()
        header.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(3)
        title = QLabel("Dashboard")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Your private route at a glance.")
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles, 1)
        self._ip_button = GlassButton("Check IP", variant="quiet", tooltip="Check the public IP seen by websites")
        self._ip_button.setObjectName("QuietButton")
        self._ip_button.setMinimumWidth(96)
        self._ip_button.clicked.connect(self._on_ip_button)
        self._ip_button.setEnabled(False)
        header.addWidget(self._ip_button, 0, Qt.AlignmentFlag.AlignVCenter)
        self._pill = StatusPill()
        header.addWidget(self._pill, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(header)

        # Main grid --------------------------------------------------------
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        self._hero = self._build_hero()
        grid.addWidget(self._hero, 0, 0)
        grid.addLayout(self._build_right_column(), 0, 1)
        grid.addWidget(self._build_stats_strip(), 1, 0, 1, 2)
        grid.setColumnStretch(0, 42)
        grid.setColumnStretch(1, 58)
        grid.setRowStretch(0, 1)
        grid.setRowMinimumHeight(0, 360)
        root.addLayout(grid, 1)

    def _build_hero(self) -> GlassPanel:
        hero = GlassPanel(
            self,
            tone="hero",
            radius=26,
            padding=(22, 18, 22, 22),
            accent="blue",
            glow=True,
            object_name="HeroPanel",
        )
        layout = hero.layout()
        layout.setSpacing(5)

        top = QHBoxLayout()
        top.setSpacing(8)
        label = QLabel("CONNECTION")
        label.setObjectName("MetricLabel")
        top.addWidget(label)
        top.addStretch(1)
        self._mode_chip = QLabel("")
        self._mode_chip.setObjectName("HeroChip")
        self._mode_chip.setVisible(False)
        top.addWidget(self._mode_chip)
        layout.addLayout(top)
        layout.addStretch(1)

        self._orb = ConnectionOrb(diameter=236)
        self._orb.clicked.connect(self._toggle_connection)
        layout.addWidget(self._orb, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addSpacing(4)

        self._headline = QLabel("Disconnected")
        self._headline.setObjectName("HeroHeadline")
        self._headline.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._headline)

        self._headline_sub = QLabel("Traffic is going straight to the internet.")
        self._headline_sub.setObjectName("HeroSub")
        self._headline_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._headline_sub.setWordWrap(True)
        self._headline_sub.setFixedWidth(360)
        layout.addWidget(self._headline_sub, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addSpacing(8)

        self._action_button = GlassButton("Connect", variant="primary")
        self._action_button.setObjectName("HeroButton")
        self._action_button.setFixedHeight(46)
        self._action_button.setAccessibleName("Connect or disconnect")
        self._action_button.clicked.connect(self._toggle_connection)
        layout.addWidget(self._action_button, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)
        return hero

    def _build_right_column(self) -> QVBoxLayout:
        right = QVBoxLayout()
        right.setSpacing(12)

        speeds = QHBoxLayout()
        speeds.setSpacing(12)
        self._download = SpeedIndicator("Download", direction="down", accent_key="blue")
        self._upload = SpeedIndicator("Upload", direction="up", accent_key="lilac")
        speeds.addWidget(self._download, 1)
        speeds.addWidget(self._upload, 1)
        right.addLayout(speeds)

        chart_panel = GlassPanel(
            self,
            tone="panel",
            radius=22,
            padding=(18, 13, 18, 10),
            shadow=True,
            object_name="ChartPanel",
        )
        chart_layout = chart_panel.layout()
        chart_layout.setSpacing(4)
        chart_header = QHBoxLayout()
        chart_header.setSpacing(8)
        chart_title = QLabel("Live traffic")
        chart_title.setObjectName("PanelTitle")
        chart_header.addWidget(chart_title)
        window_label = QLabel("Last 60 seconds")
        window_label.setObjectName("PanelHint")
        chart_header.addWidget(window_label)
        chart_header.addStretch(1)
        down_dot = QLabel()
        down_dot.setObjectName("LegendDotDown")
        down_dot.setFixedSize(7, 7)
        chart_header.addWidget(down_dot, 0, Qt.AlignmentFlag.AlignVCenter)
        down_text = QLabel("Download")
        down_text.setObjectName("LegendText")
        chart_header.addWidget(down_text)
        up_dot = QLabel()
        up_dot.setObjectName("LegendDotUp")
        up_dot.setFixedSize(7, 7)
        chart_header.addWidget(up_dot, 0, Qt.AlignmentFlag.AlignVCenter)
        up_text = QLabel("Upload")
        up_text.setObjectName("LegendText")
        chart_header.addWidget(up_text)
        chart_layout.addLayout(chart_header)
        self._chart = TrafficChart(self, compact=True, max_samples=60)
        self._chart.setMinimumHeight(150)
        chart_layout.addWidget(self._chart, 1)
        right.addWidget(chart_panel, 1)
        return right

    def _stat_column(
        self,
        label: str,
        value: QWidget,
        sub: QWidget,
        *,
        badge: QWidget | None = None,
    ) -> QWidget:
        column = QWidget()
        column.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        outer = QHBoxLayout(column)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(10)
        if badge is not None:
            outer.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        caption = QLabel(label.upper())
        caption.setObjectName("MetricLabel")
        texts.addWidget(caption)
        texts.addWidget(value)
        texts.addWidget(sub)
        outer.addLayout(texts, 1)
        return column

    def _separator(self) -> QFrame:
        line = QFrame()
        line.setObjectName("StatDivider")
        line.setFixedWidth(1)
        return line

    def _build_stats_strip(self) -> GlassPanel:
        strip = GlassPanel(
            self,
            tone="panel",
            radius=22,
            padding=(20, 13, 20, 13),
            shadow=True,
            object_name="StatsStrip",
        )
        layout = strip.layout()
        layout.setSpacing(0)
        row = QHBoxLayout()
        row.setSpacing(16)

        self._region_badge = RegionBadge("NET", size=38)
        self._node_value = ElidedLabel("Not connected")
        self._node_value.setObjectName("StatValue")
        self._node_sub = ElidedLabel("Connect to load nodes")
        self._node_sub.setObjectName("StatSub")
        node_col = self._stat_column("Current node", self._node_value, self._node_sub, badge=self._region_badge)
        row.addWidget(node_col, 5)

        row.addWidget(self._separator(), 0)

        self._latency_badge = LatencyBadge()
        self._latency_badge.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        self._latency_sub = ElidedLabel("No probe yet")
        self._latency_sub.setObjectName("StatSub")
        latency_col = self._stat_column("Latency", self._latency_badge, self._latency_sub)
        row.addWidget(latency_col, 3)

        row.addWidget(self._separator(), 0)

        self._uptime_value = QLabel("—")
        self._uptime_value.setObjectName("StatValue")
        self._uptime_sub = QLabel("Session duration")
        self._uptime_sub.setObjectName("StatSub")
        uptime_col = self._stat_column("Connected for", self._uptime_value, self._uptime_sub)
        row.addWidget(uptime_col, 3)

        row.addWidget(self._separator(), 0)

        self._today_value = AnimatedNumber("0 B", self, formatter=human_bytes)
        self._today_value.setObjectName("StatValue")
        self._today_sub = QLabel("↓ 0 B · ↑ 0 B")
        self._today_sub.setObjectName("StatSub")
        today_col = self._stat_column("Today", self._today_value, self._today_sub)
        row.addWidget(today_col, 4)

        layout.addLayout(row)
        return strip

    # -- layout responsiveness --------------------------------------------
    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        self._fit_orb()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        QTimer.singleShot(0, self._fit_orb)

    def _fit_orb(self) -> None:
        orb = getattr(self, "_orb", None)
        hero = getattr(self, "_hero", None)
        if orb is None or hero is None or hero.width() <= 0:
            return
        by_width = hero.width() - 108
        by_height = hero.height() - 214
        target = int(min(262, max(176, min(by_width, by_height))))
        orb.set_diameter(target)

    # -- behaviour ---------------------------------------------------------
    def _toggle_connection(self) -> None:
        state = self._services.connection.state
        if state.is_busy:
            return
        if state is ConnectionState.CONNECTED:
            self._services.connection.disconnect()
        else:
            self._services.connection.connect()

    def sync_state(self) -> None:
        self._on_state(self._services.connection.state)

    def _style_action_button(self, state: ConnectionState) -> None:
        connected = state is ConnectionState.CONNECTED
        if self._action_button.property("connected") != connected:
            self._action_button.setProperty("connected", connected)
            self._action_button.style().unpolish(self._action_button)
            self._action_button.style().polish(self._action_button)
            self._action_button.update()

    def _on_state(self, state: ConnectionState) -> None:
        self._pill.set_state(state)
        self._orb.set_state(state)
        self._style_action_button(state)
        self._action_button.setEnabled(not state.is_busy)
        if state in (ConnectionState.CONNECTED,):
            self._action_button.setText(tr("Disconnect"))
        elif state is ConnectionState.STARTING:
            self._action_button.setText(tr("Connecting…"))
        elif state is ConnectionState.STOPPING:
            self._action_button.setText(tr("Disconnecting…"))
        else:
            self._action_button.setText(tr("Connect"))
        if state is ConnectionState.STOPPED:
            self._headline.setText(tr("Disconnected"))
            self._headline_sub.setText(tr("Traffic is going straight to the internet."))
        elif state is ConnectionState.STARTING:
            self._headline.setText(tr("Connecting…"))
            self._headline_sub.setText(tr("Validating the profile and starting the core."))
        elif state is ConnectionState.CONNECTED:
            self._headline.setText(tr("Connected"))
            self._headline_sub.setText(tr("Your system proxy points at the local Mihomo instance."))
        elif state is ConnectionState.STOPPING:
            self._headline.setText(tr("Disconnecting…"))
            self._headline_sub.setText(tr("Restoring the previous system proxy."))
        else:
            self._headline.setText(tr("Something went wrong"))
            self._headline_sub.setText(tr("Open the Logs page for the exact reason."))
        self._refresh_session()

    def _refresh_session(self) -> None:
        session = self._services.connection.session
        if session is not None:
            self._uptime_value.setText(self._uptime_text())
            self._refresh_current_node()
            return
        self._usage_text = "-"
        self._uptime_value.setText("—")
        self._node_value.setText(tr("Not connected"))
        self._node_sub.setText(tr("Connect to load nodes"))
        self._region_badge.set_region("NET")
        self._latency_badge.set_delay(None)
        self._latency_sub.setText(tr("No probe yet"))
        self._chart.clear()
        self._fallback_samples.clear()
        if not self._has_stats:
            self._today_value.set_value(0, human_bytes)
            self._today_sub.setText("↓ 0 B · ↑ 0 B")

    def _current_group(self):
        for group in self._services.proxy.groups:
            if group.name != "GLOBAL" and group.now:
                return group
        for group in self._services.proxy.groups:
            if group.now:
                return group
        return None

    def _refresh_current_node(self) -> None:
        if self._services.connection.session is None:
            return
        group = self._current_group()
        if group is None:
            self._node_value.setText(tr("Waiting for nodes…"))
            self._node_sub.setText(tr("The core has not reported a selection yet"))
            self._region_badge.set_region("NET")
            self._latency_badge.set_delay(None)
            self._latency_sub.setText(tr("Waiting for a node"))
            return
        node = str(group.now)
        region = region_info(node)
        self._region_badge.set_region(region.code)
        self._node_value.setText(pretty_node_name(node))
        self._node_value.setToolTip(node)
        if region.name:
            self._node_sub.setText(f"{region.name} · {group.name}")
        else:
            self._node_sub.setText(group.name)
        stats = self._services.proxy.stats.get(node, {})
        delay = stats.get("delay")
        jitter = int(stats.get("jitter", 0) or 0)
        average = stats.get("average")
        self._latency_badge.set_delay(delay)
        if delay is None:
            self._latency_sub.setText(
                tr("Measuring…") if self._services.connection.is_connected else tr("No probe yet")
            )
        elif delay <= 0:
            self._latency_sub.setText(tr("Last probe timed out"))
        elif jitter:
            self._latency_sub.setText(tr("Jitter ±{value} ms").format(value=jitter))
        elif average:
            self._latency_sub.setText(tr("Average {value} ms").format(value=int(average)))
        else:
            self._latency_sub.setText(tr("Latest probe"))

    def _on_node_stats(self, _stats: object) -> None:
        self._refresh_current_node()

    def _check_public_ip(self) -> None:
        if not self._services.connection.is_connected or self._ip_busy:
            return
        session = self._services.connection.session
        if session is None:
            return
        self._ip_busy = True

        def _ok(result: object) -> None:
            self._ip_busy = False
            address = getattr(result, "address", None)
            if address:
                self._public_ip = str(address)
                self._update_ip_button()

        def _failed(_message: str) -> None:
            self._ip_busy = False
            self._update_ip_button()

        self._services.runner.submit(
            net_tools.fetch_public_ip, args=(session.proxy_server,), on_success=_ok, on_error=_failed
        )

    def _update_ip_button(self) -> None:
        connected = self._services.connection.is_connected and not self._ip_busy
        self._ip_button.setEnabled(connected)
        if self._ip_busy:
            self._ip_button.setText(tr("Checking…"))
        elif self._public_ip:
            self._ip_button.setText(f"IP · {self._public_ip}")
            self._ip_button.setToolTip(f"Public IP: {self._public_ip}  ·  LAN {local_ip()}")
        else:
            self._ip_button.setText(tr("Check IP"))
            self._ip_button.setToolTip(f"LAN {local_ip()}  ·  Click to check the public IP")

    def _on_ip_button(self) -> None:
        self._public_ip = None
        self._ip_button.setEnabled(False)
        self._update_ip_button()
        self._check_public_ip()

    def _probe_current_node(self) -> None:
        if not self._services.connection.is_connected:
            return
        group = self._current_group()
        if group is not None and group.now:
            self._services.proxy.test_node_delay(group.now)

    def _sync_mode(self, mode: str) -> None:
        text = str(mode or "").strip().capitalize()
        if text:
            self._mode_chip.setText(tr("{mode} mode").format(mode=tr(text)))
            self._mode_chip.setVisible(True)
        else:
            self._mode_chip.setVisible(False)

    def _on_mode_state(self, state: ConnectionState) -> None:
        self._ip_busy = False
        self._update_ip_button()
        if state is ConnectionState.CONNECTED:
            self._services.proxy.refresh()
            self._services.proxy.load_config()
            QTimer.singleShot(1500, self._check_public_ip)
        elif state in (ConnectionState.STOPPED, ConnectionState.ERROR):
            self._public_ip = None
            self._update_ip_button()
        self._sync_mode(getattr(self._services.proxy, "mode", ""))

    # -- live data ---------------------------------------------------------
    def _on_traffic(self, sample: TrafficSample) -> None:
        self._last_sample = sample
        self._download.set_speed(sample.down)
        self._upload.set_speed(sample.up)
        self._fallback_samples.append((int(sample.down), int(sample.up)))
        if not self._has_stats:
            self._chart.set_samples(tuple(self._fallback_samples))
            total = int(sample.down_total) + int(sample.up_total)
            self._today_value.set_value(float(total), human_bytes)
            self._today_sub.setText(f"↓ {human_bytes(sample.down_total)} · ↑ {human_bytes(sample.up_total)}")
        if self._services.connection.session is not None:
            total = sample.down_total + sample.up_total
            self._usage_text = human_bytes(total)

    def _on_stats(self, snapshot: object) -> None:
        samples = tuple(getattr(snapshot, "samples", ()) or ())
        if samples:
            self._chart.set_samples(samples)
        today_down = int(getattr(snapshot, "today_down", 0) or 0)
        today_up = int(getattr(snapshot, "today_up", 0) or 0)
        self._today_value.set_value(float(today_down + today_up), human_bytes)
        self._today_sub.setText(f"↓ {human_bytes(today_down)} · ↑ {human_bytes(today_up)}")

    def _uptime_text(self) -> str:
        session = self._services.connection.session
        if session is None:
            return "—"
        seconds = max(0, int(time.time() - session.started_at))
        hours, remainder = divmod(seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        if hours:
            return f"{hours}h {minutes:02d}m"
        return f"{minutes:02d}m {seconds:02d}s"

    def _refresh_uptime(self) -> None:
        if self._services.connection.session is not None:
            self._uptime_value.setText(self._uptime_text())
