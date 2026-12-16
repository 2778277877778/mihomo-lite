"""Proxy groups as a chip row, nodes as a clickable list."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from mihomo_lite.core import net_tools
from mihomo_lite.core.services import Services
from mihomo_lite.i18n import tr
from mihomo_lite.models.app_state import ConnectionState
from mihomo_lite.models.proxy import ProxyGroup, ProxyNode
from mihomo_lite.ui.icon import selection_check_icon
from mihomo_lite.ui.widgets.elided import ElidedLabel
from mihomo_lite.ui.widgets.smooth_scroll import enable_smooth_scroll


class ProxyPage(QWidget):
    def __init__(self, services: Services, parent=None) -> None:
        super().__init__(parent)
        self._services = services
        self._groups: list[ProxyGroup] = []
        self._nodes: dict[str, ProxyNode] = {}
        self._stats: dict[str, dict[str, int]] = {}
        self._current_group: str = ""
        self._history: dict[str, str] = dict(services.settings.current.last_proxy_nodes)
        self._ip_busy = False
        self._speed_busy = False
        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(80)
        self._render_timer.timeout.connect(self._render_nodes)
        self._build()

        services.proxy.groups_updated.connect(self._on_groups)
        services.proxy.node_stats.connect(self._on_stats)
        services.proxy.failed.connect(self._on_error)
        services.proxy.batch_delay_started.connect(self._on_batch_started)
        services.proxy.batch_delay_progress.connect(self._on_batch_progress)
        services.proxy.batch_delay_finished.connect(self._on_batch_finished)
        services.connection.state_changed.connect(self._on_state)
        self._on_state(services.connection.state)

    # -- construction ------------------------------------------------------
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(12)

        header = QHBoxLayout()
        titles = QVBoxLayout()
        title = QLabel("Proxies")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Pick a group, then click a node to switch.")
        subtitle.setObjectName("PageSubtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles, 1)

        self._ip_button = QPushButton("Check IP")
        self._ip_button.clicked.connect(self._check_ip)
        self._speed_button = QPushButton("Speed test")
        self._speed_button.clicked.connect(self._speed_test)
        self._refresh_button = QPushButton("Refresh")
        self._refresh_button.clicked.connect(lambda: self._services.proxy.refresh())
        self._delay_button = QPushButton("Test all nodes")
        self._delay_button.setToolTip(tr("Quick latency test for every loaded node."))
        self._delay_button.clicked.connect(self._test_all_delays)
        for button in (self._ip_button, self._speed_button, self._refresh_button, self._delay_button):
            header.addWidget(button)
        root.addLayout(header)

        # Group chips: one row, horizontally scrollable.
        self._group_scroll = QScrollArea()
        self._group_scroll.setWidgetResizable(True)
        self._group_scroll.setFixedHeight(52)
        self._group_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._group_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._chip_host = QWidget()
        self._chip_layout = QHBoxLayout(self._chip_host)
        self._chip_layout.setContentsMargins(0, 0, 0, 0)
        self._chip_layout.setSpacing(8)
        self._chip_layout.addStretch(1)
        self._group_scroll.setWidget(self._chip_host)
        enable_smooth_scroll(self._group_scroll)
        root.addWidget(self._group_scroll)

        self._chip_group = QButtonGroup(self)
        self._chip_group.setExclusive(True)
        self._chip_group.idClicked.connect(self._select_chip)

        self._group_hint = ElidedLabel("")
        self._group_hint.setObjectName("Hint")
        root.addWidget(self._group_hint)

        split = QHBoxLayout()
        split.setSpacing(14)

        left = QVBoxLayout()
        left.setSpacing(8)
        self._filter = QLineEdit()
        self._filter.setPlaceholderText(tr("Filter nodes…"))
        self._filter.setMinimumWidth(180)
        self._filter.textChanged.connect(self._filter_nodes)
        left.addWidget(self._filter)

        self._sort_check = QCheckBox(tr("Sort by latency"))
        # Clicking a checkbox should not leave a focus frame around it; the
        # checked state is the feedback the user asked for.
        self._sort_check.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._sort_check.toggled.connect(self._render_nodes)
        left.addWidget(self._sort_check)

        self._node_list = QListWidget()
        self._node_list.setObjectName("ProxyList")
        self._node_list.setIconSize(QSize(16, 16))
        self._node_list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._node_list.setFixedWidth(300)
        # The inertial scroller feeds pixel deltas into the scrollbar. With Qt's
        # default ScrollPerItem mode those pixels become whole item jumps, which
        # looks like stutter on every wheel notch.
        self._node_list.setVerticalScrollMode(
            QAbstractItemView.ScrollMode.ScrollPerPixel
        )
        self._node_list.setUniformItemSizes(True)
        self._node_list.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        enable_smooth_scroll(self._node_list)
        self._node_list.itemClicked.connect(self._apply_item)
        self._node_list.currentItemChanged.connect(self._on_node_selected)
        left.addWidget(self._node_list, 1)
        split.addLayout(left)

        right = QVBoxLayout()
        right.setSpacing(12)
        detail = QFrame()
        detail.setObjectName("Card")
        detail_layout = QVBoxLayout(detail)
        detail_layout.setContentsMargins(16, 14, 16, 14)
        detail_layout.setSpacing(8)
        detail_title = QLabel(tr("Node details"))
        detail_title.setObjectName("MetricLabel")
        detail_layout.addWidget(detail_title)
        name_row = QHBoxLayout()
        name_row.setSpacing(8)
        self._detail_name = ElidedLabel(tr("Select a node"))
        self._detail_name.setObjectName("ProfileDetailName")
        name_row.addWidget(self._detail_name, 1)
        self._detail_badge = QLabel(tr("Active"))
        self._detail_badge.setObjectName("ProfileBadgeActive")
        self._detail_badge.setVisible(False)
        name_row.addWidget(self._detail_badge, 0)
        detail_layout.addLayout(name_row)
        self._detail_group = ElidedLabel("")
        self._detail_group.setObjectName("ProfileDetailKind")
        detail_layout.addWidget(self._detail_group)
        self._detail_latency = QLabel("—")
        self._detail_latency.setObjectName("DetailLatency")
        detail_layout.addWidget(self._detail_latency)
        self._detail_jitter = ElidedLabel("")
        self._detail_jitter.setObjectName("Hint")
        detail_layout.addWidget(self._detail_jitter)
        self._detail_note = ElidedLabel("")
        self._detail_note.setObjectName("Hint")
        detail_layout.addWidget(self._detail_note)
        detail_layout.addStretch(1)
        right.addWidget(detail, 1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self._use_button = QPushButton(tr("Use this node"))
        self._use_button.setObjectName("Primary")
        self._use_button.clicked.connect(self._use_selected_node)
        actions.addWidget(self._use_button)
        self._previous_button = QPushButton(tr("Previous node"))
        self._previous_button.clicked.connect(self._use_previous_node)
        self._previous_button.setEnabled(False)
        actions.addWidget(self._previous_button)
        actions.addStretch(1)
        right.addLayout(actions)
        split.addLayout(right, 1)
        root.addLayout(split, 1)

        self._status = ElidedLabel("")
        self._status.setObjectName("Hint")
        root.addWidget(self._status)

    # -- data --------------------------------------------------------------
    def _on_groups(self, groups: object, nodes: object) -> None:
        self._groups = list(groups) if isinstance(groups, list) else []
        self._nodes = dict(nodes) if isinstance(nodes, dict) else {}
        self._rebuild_chips()
        self._status.setText(f"{len(self._groups)} groups, {len(self._nodes)} nodes loaded.")
        self._render_nodes()

    def _on_stats(self, stats: object) -> None:
        if isinstance(stats, dict):
            self._stats = dict(stats)
            self._schedule_render()

    def _schedule_render(self) -> None:
        if not self._render_timer.isActive():
            self._render_timer.start()

    def _rebuild_chips(self) -> None:
        for button in self._chip_group.buttons():
            self._chip_group.removeButton(button)
            button.deleteLater()
        while self._chip_layout.count() > 1:
            item = self._chip_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        for index, group in enumerate(self._groups):
            name = group.name
            button = QPushButton(name)
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setObjectName("Chip")
            button.setIconSize(QSize(14, 14))
            button.toggled.connect(
                lambda checked, b=button: b.setIcon(
                    selection_check_icon(14) if checked else QIcon()
                )
            )
            self._chip_group.addButton(button, index)
            self._chip_layout.insertWidget(self._chip_layout.count() - 1, button)

        preferred = self._preferred_group()
        if preferred is not None:
            self._select_group(preferred.name)

    def _preferred_group(self) -> ProxyGroup | None:
        for group in self._groups:
            if group.name != "GLOBAL" and group.is_selector:
                return group
        for group in self._groups:
            if group.name != "GLOBAL":
                return group
        return self._groups[0] if self._groups else None

    def _select_chip(self, index: int) -> None:
        if 0 <= index < len(self._groups):
            self._select_group(self._groups[index].name)
            self._render_nodes()

    def _select_group(self, name: str) -> None:
        self._current_group = name
        for index, group in enumerate(self._groups):
            if group.name == name:
                button = self._chip_group.button(index)
                if button is not None and not button.isChecked():
                    button.setChecked(True)
        group = self._group()
        if group is not None:
            self._group_hint.setText(f"{group.type} · active: {group.now or '-'}")
        self._update_previous_button()

    def _group(self) -> ProxyGroup | None:
        for group in self._groups:
            if group.name == self._current_group:
                return group
        return None

    def _node_title(self, name: str, delay: int | None) -> str:
        stats = self._stats.get(name, {})
        value = delay if delay is not None else stats.get("delay")
        if value is None:
            return name
        if value <= 0:
            return f"{name}    timeout"
        jitter = stats.get("jitter", 0)
        suffix = f"  ±{jitter} ms" if jitter else ""
        return f"{name}    {value} ms{suffix}"

    def _render_nodes(self) -> None:
        self._render_timer.stop()
        group = self._group()
        self._node_list.setUpdatesEnabled(False)
        self._node_list.clear()
        if group is None:
            self._node_list.setUpdatesEnabled(True)
            self._update_previous_button()
            self._update_detail()
            return
        members = list(group.members)
        if self._sort_check.isChecked():
            members.sort(key=self._latency_sort_key)
        current_item = None
        for member in members:
            delay = group.delay_of(member)
            label = self._node_title(member, delay)
            if member == group.now:
                label = f"●  {label}"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, member)
            if member == group.now:
                font = item.font()
                font.setBold(True)
                item.setFont(font)
                current_item = item
            colour = self._delay_colour(delay)
            if colour is not None:
                item.setForeground(QBrush(QColor(colour)))
            self._node_list.addItem(item)
        self._node_list.setUpdatesEnabled(True)
        self._filter_nodes(self._filter.text())
        self._node_list.setCurrentItem(current_item or self._node_list.item(0))
        self._update_previous_button()
        self._update_detail()

    def _latency_sort_key(self, name: str) -> tuple[bool, int, str]:
        delay = self._stats.get(name, {}).get("delay")
        if delay is None:
            group = self._group()
            delay = group.delay_of(name) if group is not None else None
        return (delay is None or delay <= 0, delay or 10**9, name.lower())

    def _update_previous_button(self) -> None:
        group = self._group()
        target = self._history.get(group.name) if group is not None else None
        can_use = bool(
            group is not None
            and target
            and target in group.members
            and target != group.now
        )
        self._previous_button.setEnabled(can_use)
        self._previous_button.setToolTip(
            tr("Switch back to {node}").format(node=target)
            if can_use and target
            else tr("No previous node for this group.")
        )

    def _on_node_selected(self, current: object, _previous: object) -> None:
        self._update_detail()

    def _use_selected_node(self) -> None:
        item = self._node_list.currentItem()
        if item is not None:
            self._apply_item(item)

    def _mark_node_check(self) -> None:
        current = self._node_list.currentItem()
        icon = selection_check_icon(16)
        for row in range(self._node_list.count()):
            entry = self._node_list.item(row)
            if entry is not None:
                entry.setIcon(icon if entry is current else QIcon())

    def _update_detail(self) -> None:
        self._mark_node_check()
        item = self._node_list.currentItem()
        group = self._group()
        if item is None or group is None:
            self._detail_name.setText(tr("Select a node"))
            self._detail_group.setText("")
            self._detail_badge.setVisible(False)
            self._detail_latency.setText("—")
            self._detail_latency.setProperty("state", "none")
            self._detail_latency.style().unpolish(self._detail_latency)
            self._detail_latency.style().polish(self._detail_latency)
            self._detail_jitter.setText("")
            self._detail_note.setText("")
            self._use_button.setEnabled(False)
            return
        member = str(item.data(Qt.ItemDataRole.UserRole) or "")
        delay = group.delay_of(member)
        stats = self._stats.get(member, {})
        if delay is None:
            delay = stats.get("delay")
        if delay is None:
            latency = "—"
            state = "none"
        elif delay <= 0:
            latency = tr("timeout")
            state = "error"
        else:
            latency = f"{delay} ms"
            state = "fast" if delay <= 120 else ("warn" if delay <= 300 else "slow")
        is_current = member == group.now
        self._detail_name.setText(member)
        self._detail_group.setText(f"{group.name} · {group.type}")
        self._detail_badge.setVisible(is_current)
        self._detail_latency.setText(latency)
        self._detail_latency.setProperty("state", state)
        self._detail_latency.style().unpolish(self._detail_latency)
        self._detail_latency.style().polish(self._detail_latency)
        jitter = stats.get("jitter", 0)
        self._detail_jitter.setText(
            tr("Jitter: {value} ms").format(value=jitter) if jitter else ""
        )
        if not group.is_selector:
            self._detail_note.setText(tr("This group cannot be selected manually."))
        elif is_current:
            self._detail_note.setText(tr("Current node"))
        else:
            self._detail_note.setText(tr("Click to use this node"))
        self._use_button.setEnabled(group.is_selector and not is_current)

    @staticmethod
    def _delay_colour(delay: int | None) -> str | None:
        if delay is None:
            return None
        if delay <= 0:
            return "#ff3b30"
        if delay <= 120:
            return "#34c759"
        if delay <= 300:
            return "#ffcc00"
        return "#ff9f0a"

    def _filter_nodes(self, text: str) -> None:
        needle = text.strip().lower()
        for row in range(self._node_list.count()):
            item = self._node_list.item(row)
            item.setHidden(bool(needle) and needle not in item.text().lower())

    # -- actions -----------------------------------------------------------
    def _apply_item(self, item: QListWidgetItem) -> None:
        group = self._group()
        node = str(item.data(Qt.ItemDataRole.UserRole) or "")
        if group is None or not node or not group.is_selector:
            return
        if node == group.now:
            return
        previous = group.now
        if previous:
            self._remember_previous(group.name, previous)
        # Optimistic update so the selection highlights immediately; the next
        # refresh reconciles with the core.
        group.now = node
        self._render_nodes()
        self._services.proxy.select(group.name, node)
        self._status.setText(f"Switching {group.name} to {node}…")

    def _remember_previous(self, group_name: str, node: str) -> None:
        if self._history.get(group_name) == node:
            return
        self._history[group_name] = node
        self._services.settings.update(last_proxy_nodes=dict(self._history))

    def _use_previous_node(self) -> None:
        group = self._group()
        target = self._history.get(group.name) if group is not None else None
        if group is None or not target or target not in group.members:
            self._status.setText(tr("No previous node for this group."))
            self._update_previous_button()
            return
        if target == group.now:
            self._update_previous_button()
            return
        current = group.now
        if current:
            self._remember_previous(group.name, current)
        group.now = target
        self._render_nodes()
        self._services.proxy.select(group.name, target)
        self._status.setText(f"Switching {group.name} back to {target}…")

    def _test_all_delays(self) -> None:
        if not self._services.connection.is_connected:
            self._status.setText(tr("Connect first."))
            return
        if self._services.proxy.batch_running:
            return
        total = len(self._services.proxy.nodes)
        self._status.setText(tr("Testing all nodes: {done}/{total}…").format(done=0, total=total))
        if not self._services.proxy.test_all_delays():
            self._status.setText(tr("No nodes to test."))

    def _on_batch_started(self, total: int) -> None:
        self._delay_button.setEnabled(False)
        self._status.setText(
            tr("Testing all nodes: {done}/{total}…").format(done=0, total=total)
        )

    def _on_batch_progress(self, done: int, total: int) -> None:
        self._status.setText(
            tr("Testing all nodes: {done}/{total}…").format(done=done, total=total)
        )

    def _on_batch_finished(self, results: object) -> None:
        self._delay_button.setEnabled(self._services.connection.is_connected)
        count = len(results) if isinstance(results, dict) else 0
        self._status.setText(tr("Tested {count} nodes.").format(count=count))
        if count:
            self._sort_check.setChecked(True)
            self._render_nodes()

    def _proxy_server(self) -> str | None:
        session = self._services.connection.session
        return session.proxy_server if session is not None else None

    def _check_ip(self) -> None:
        if not self._services.connection.is_connected:
            self._status.setText(tr("Connect first."))
            return
        if self._ip_busy:
            return
        self._ip_busy = True
        self._ip_button.setEnabled(False)
        self._status.setText(tr("Checking the public IP…"))

        def _finish() -> None:
            self._ip_busy = False
            self._ip_button.setEnabled(self._services.connection.is_connected)

        def _ok(result: object) -> None:
            _finish()
            self._status.setText(f"Public IP: {result.address}  ({result.source})")

        def _failed(message: str) -> None:
            _finish()
            self._status.setText(message)

        self._services.runner.submit(
            net_tools.fetch_public_ip,
            args=(self._proxy_server(),),
            on_success=_ok,
            on_error=_failed,
        )

    def _speed_test(self) -> None:
        group = self._group()
        item = self._node_list.currentItem()
        api = self._services.connection.api
        if group is None or item is None or api is None:
            self._status.setText(tr("Connect first and pick a node."))
            return
        if not group.is_selector:
            self._status.setText(tr("Speed test needs a Selector group."))
            return
        node = str(item.data(Qt.ItemDataRole.UserRole) or "")
        if not node:
            return
        if self._speed_busy:
            return
        server = self._proxy_server()
        previous = group.now
        self._speed_busy = True
        self._speed_button.setEnabled(False)
        self._status.setText(f"Testing {node}…")

        def finish() -> None:
            self._speed_busy = False
            self._speed_button.setEnabled(self._services.connection.is_connected)

        def restore() -> None:
            if previous:
                self._services.runner.submit(api.select_proxy, args=(group.name, previous))

        def failed(message: str) -> None:
            restore()
            finish()
            self._status.setText(message)

        def measured(mbps: float) -> None:
            restore()
            finish()
            self._status.setText(f"{node}: {mbps:.1f} Mbit/s")

        def switched(_result: object) -> None:
            self._services.runner.submit(
                net_tools.measure_download,
                args=(server,),
                on_success=measured,
                on_error=failed,
            )

        self._services.runner.submit(
            api.select_proxy, args=(group.name, node), on_success=switched, on_error=failed
        )

    def _on_error(self, message: str) -> None:
        self._status.setText(message)

    def _on_state(self, state: ConnectionState) -> None:
        connected = state is ConnectionState.CONNECTED
        self._refresh_button.setEnabled(connected)
        self._ip_button.setEnabled(connected and not self._ip_busy)
        self._speed_button.setEnabled(connected and not self._speed_busy)
        self._delay_button.setEnabled(connected and not self._services.proxy.batch_running)
        self._update_previous_button()
        self._filter.setEnabled(connected)
        if not connected:
            self._groups = []
            self._nodes = {}
            self._rebuild_chips()
            self._node_list.clear()
            profile = self._services.profiles.active_profile()
            if profile is not None:
                self._group_hint.setText(
                    f"Profile '{profile.name}' is ready. Press Connect to load nodes."
                )
            else:
                self._group_hint.setText(tr("Import a profile first, then connect."))
        elif not self._groups:
            self._services.proxy.refresh()
        self._update_detail()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        slider = getattr(self, "_node_list", None)
        if slider is not None:
            width = max(300, min(342, int(self.width() * 0.44)))
            if slider.width() != width:
                slider.setFixedWidth(width)
        super().resizeEvent(event)
