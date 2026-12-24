"""Nodes page: pick a routing group, browse live nodes and switch exits."""

from __future__ import annotations

import os

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QSize, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from mihomo_lite.core import net_tools
from mihomo_lite.core.services import Services
from mihomo_lite.i18n import tr
from mihomo_lite.models.app_state import ConnectionState
from mihomo_lite.models.proxy import ProxyGroup, ProxyNode
from mihomo_lite.ui import motion
from mihomo_lite.ui.components.latency_badge import LatencyBadge
from mihomo_lite.ui.components.latency_sparkline import LatencySparkline
from mihomo_lite.ui.components.node_card import (
    ACTIVE_ROLE,
    DELAY_ROLE,
    JITTER_ROLE,
    NODE_ROLE,
    NodeCard,
)
from mihomo_lite.ui.components.panel import GlassButton, GlassPanel
from mihomo_lite.ui.components.region_badge import RegionBadge
from mihomo_lite.ui.icon import selection_check_icon
from mihomo_lite.ui.region import pretty_node_name, region_info
from mihomo_lite.ui.widgets.elided import ElidedLabel
from mihomo_lite.ui.widgets.smooth_scroll import enable_smooth_scroll


class _ChipScroll(QScrollArea):
    """Horizontal chip rail whose hidden scrollbar is driven by the wheel."""

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt naming
        bar = self.horizontalScrollBar()
        delta = event.pixelDelta()
        amount = delta.x() or delta.y()
        if not amount:
            angle = event.angleDelta()
            amount = angle.x() or angle.y()
        if amount:
            bar.setValue(bar.value() - int(amount))
        event.accept()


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
        self._last_member: str | None = None
        self._detail_anim: QPropertyAnimation | None = None
        self._detail_effect: QGraphicsOpacityEffect | None = None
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
        root.setContentsMargins(26, 10, 26, 16)
        root.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(8)
        titles = QVBoxLayout()
        titles.setSpacing(3)
        title = QLabel("Nodes")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Choose where your traffic exits. Latency is measured live.")
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles, 1)
        self._delay_button = GlassButton("Test all nodes", variant="primary", tooltip=tr("Quick latency test for every loaded node."))
        self._delay_button.clicked.connect(self._test_all_delays)
        self._refresh_button = GlassButton("Refresh", variant="secondary")
        self._refresh_button.clicked.connect(lambda: self._services.proxy.refresh())
        header.addWidget(self._delay_button, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self._refresh_button, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(header)

        # Group chips: one row, horizontally scrollable.
        self._group_scroll = _ChipScroll()
        self._group_scroll.setObjectName("ChipScroll")
        self._group_scroll.setWidgetResizable(True)
        self._group_scroll.setFixedHeight(46)
        self._group_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._group_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._group_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._group_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self._chip_host = QWidget()
        self._chip_layout = QHBoxLayout(self._chip_host)
        self._chip_layout.setContentsMargins(0, 2, 0, 4)
        self._chip_layout.setSpacing(6)
        self._chip_layout.addStretch(1)
        self._group_scroll.setWidget(self._chip_host)
        enable_smooth_scroll(self._group_scroll)
        root.addWidget(self._group_scroll)

        self._chip_group = QButtonGroup(self)
        self._chip_group.setExclusive(True)
        self._chip_group.idClicked.connect(self._select_chip)

        self._group_hint = ElidedLabel("")
        self._group_hint.setObjectName("Hint")
        self._list_count = QLabel("")
        self._list_count.setObjectName("Hint")
        self._list_count.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        hint_row = QHBoxLayout()
        hint_row.setContentsMargins(0, 0, 2, 0)
        hint_row.setSpacing(8)
        hint_row.addWidget(self._group_hint, 1)
        hint_row.addWidget(self._list_count, 0)
        root.addLayout(hint_row)

        split = QHBoxLayout()
        split.setSpacing(12)

        # ---- left: search, filters, node list ---------------------------
        self._left_panel = GlassPanel(
            self, tone="panel", radius=22, padding=(12, 12, 12, 12), shadow=True, object_name="NodeListPanel"
        )
        self._left_panel.setFixedWidth(336)
        left = self._left_panel.layout()
        left.setSpacing(8)

        self._filter = QLineEdit()
        self._filter.setObjectName("NodeSearch")
        self._filter.setPlaceholderText(tr("Search nodes…"))
        self._filter.setClearButtonEnabled(True)
        self._filter.setMinimumWidth(160)
        self._filter.textChanged.connect(self._filter_nodes)
        left.addWidget(self._filter)

        filters = QHBoxLayout()
        filters.setSpacing(6)
        self._sort_check = QCheckBox(tr("Fastest first"))
        # Clicking a filter chip should not leave a focus frame around it.
        self._sort_check.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._sort_check.setObjectName("FilterChip")
        self._sort_check.toggled.connect(self._render_nodes)
        filters.addWidget(self._sort_check)
        self._available_only = QCheckBox(tr("Reachable"))
        self._available_only.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._available_only.setObjectName("FilterChip")
        self._available_only.toggled.connect(self._on_filter_option)
        filters.addWidget(self._available_only)
        filters.addStretch(1)
        left.addLayout(filters)

        self._node_list = QListWidget()
        self._node_list.setCursor(Qt.CursorShape.PointingHandCursor)
        self._node_list.setObjectName("ProxyList")
        self._node_list.setItemDelegate(NodeCard(self._node_list))
        self._node_list.setIconSize(QSize(16, 16))
        self._node_list.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        # The inertial scroller feeds pixel deltas into the scrollbar; item
        # scrolling would turn those pixels into whole-row jumps.
        self._node_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._node_list.setUniformItemSizes(True)
        self._node_list.setMouseTracking(True)
        self._node_list.viewport().setMouseTracking(True)
        self._node_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._node_list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        enable_smooth_scroll(self._node_list)
        self._node_list.itemClicked.connect(self._apply_item)
        self._node_list.currentItemChanged.connect(self._on_node_selected)
        left.addWidget(self._node_list, 1)

        split.addWidget(self._left_panel)

        # ---- right: selected node details -------------------------------
        self._detail_panel = GlassPanel(
            self, tone="panel", radius=22, padding=(24, 20, 24, 20), shadow=True, object_name="NodeDetailPanel"
        )
        self._detail_panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        panel_layout = self._detail_panel.layout()
        panel_layout.setSpacing(0)
        self._detail_content = QWidget()
        self._detail_content.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        panel_layout.addWidget(self._detail_content)
        detail = QVBoxLayout(self._detail_content)
        detail.setContentsMargins(0, 0, 0, 0)
        detail.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(14)
        self._detail_region = RegionBadge("NET", size=56)
        top.addWidget(self._detail_region, 0, Qt.AlignmentFlag.AlignTop)
        name_col = QVBoxLayout()
        name_col.setSpacing(3)
        name_row = QHBoxLayout()
        name_row.setSpacing(8)
        self._detail_name = ElidedLabel(tr("Select a node"))
        self._detail_name.setObjectName("ProfileDetailName")
        name_row.addWidget(self._detail_name, 1)
        self._detail_badge = QLabel(tr("Active"))
        self._detail_badge.setObjectName("ProfileBadgeActive")
        self._detail_badge.setVisible(False)
        name_row.addWidget(self._detail_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        name_col.addLayout(name_row)
        self._detail_group = ElidedLabel("")
        self._detail_group.setObjectName("ProfileDetailKind")
        name_col.addWidget(self._detail_group)
        top.addLayout(name_col, 1)
        detail.addLayout(top)

        # Latency + real measured stability figures ------------------------
        metrics = GlassPanel(
            self, tone="subtle", radius=16, padding=(16, 12, 16, 12), shadow=False, object_name="NodeMetrics"
        )
        metrics_layout = metrics.layout()
        metrics_layout.setSpacing(10)
        cap = QLabel("LATENCY")
        cap.setObjectName("MetricLabel")
        metrics_layout.addWidget(cap)
        latency_row = QHBoxLayout()
        latency_row.setSpacing(10)
        self._latency_badge = LatencyBadge()
        latency_row.addWidget(self._latency_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        self._detail_note = ElidedLabel("")
        self._detail_note.setObjectName("Hint")
        latency_row.addWidget(self._detail_note, 1)
        metrics_layout.addLayout(latency_row)

        mini_row = QHBoxLayout()
        mini_row.setSpacing(22)
        self._jitter_value = self._mini_metric(mini_row, "JITTER")
        self._average_value = self._mini_metric(mini_row, "AVERAGE")
        self._best_value = self._mini_metric(mini_row, "BEST")
        mini_row.addStretch(1)
        metrics_layout.addLayout(mini_row)
        detail.addWidget(metrics)

        self._history_panel = GlassPanel(
            self, tone="subtle", radius=16, padding=(16, 10, 16, 10), shadow=False, object_name="NodeHistory"
        )
        history_layout = self._history_panel.layout()
        history_layout.setSpacing(3)
        history_head = QHBoxLayout()
        history_caption = QLabel("LATENCY HISTORY")
        history_caption.setObjectName("MetricLabel")
        history_head.addWidget(history_caption)
        history_head.addStretch(1)
        self._history_hint = QLabel("")
        self._history_hint.setObjectName("Hint")
        history_head.addWidget(self._history_hint)
        history_layout.addLayout(history_head)
        self._sparkline = LatencySparkline()
        history_layout.addWidget(self._sparkline)
        detail.addWidget(self._history_panel)

        # Exit IP + city/region/ISP, filled by a third-party lookup through the
        # current proxy when the user presses Check IP.
        self._ip_panel = GlassPanel(
            self, tone="subtle", radius=16, padding=(16, 10, 16, 10), shadow=False, object_name="NodeExitIp"
        )
        ip_layout = self._ip_panel.layout()
        ip_layout.setSpacing(3)
        ip_head = QHBoxLayout()
        ip_head.setSpacing(6)
        ip_caption = QLabel("EXIT IP")
        ip_caption.setObjectName("MetricLabel")
        ip_head.addWidget(ip_caption)
        ip_head.addStretch(1)
        self._ip_source = QLabel("")
        self._ip_source.setObjectName("Hint")
        ip_head.addWidget(self._ip_source)
        ip_layout.addLayout(ip_head)
        self._ip_value = QLabel(tr("Not checked yet"))
        self._ip_value.setObjectName("MiniValue")
        self._ip_value.setWordWrap(True)
        self._ip_value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        ip_layout.addWidget(self._ip_value)
        self._ip_detail = QLabel(tr("Check the exit city and network with a third-party IP database."))
        self._ip_detail.setObjectName("Hint")
        self._ip_detail.setWordWrap(True)
        ip_layout.addWidget(self._ip_detail)
        detail.addWidget(self._ip_panel)

        detail.addStretch(1)

        secondary = QHBoxLayout()
        secondary.setSpacing(4)
        self._ip_button = GlassButton("Check IP", variant="quiet")
        self._ip_button.clicked.connect(self._check_ip)
        self._speed_button = GlassButton("Speed test", variant="quiet")
        self._speed_button.clicked.connect(self._speed_test)
        secondary.addWidget(self._ip_button)
        secondary.addWidget(self._speed_button)
        secondary.addStretch(1)
        detail.addLayout(secondary)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self._use_button = GlassButton(tr("Use this node"), variant="primary")
        self._use_button.clicked.connect(self._use_selected_node)
        self._previous_button = GlassButton(tr("Previous node"), variant="secondary")
        self._previous_button.clicked.connect(self._use_previous_node)
        self._previous_button.setEnabled(False)
        actions.addWidget(self._use_button)
        actions.addWidget(self._previous_button)
        actions.addStretch(1)
        detail.addLayout(actions)

        split.addWidget(self._detail_panel, 1)
        root.addLayout(split, 1)

        self._status = ElidedLabel("")
        self._status.setObjectName("Hint")
        root.addWidget(self._status)

    @staticmethod
    def _mini_metric(parent_layout: QHBoxLayout, caption: str) -> QLabel:
        col = QVBoxLayout()
        col.setSpacing(1)
        label = QLabel(caption)
        label.setObjectName("MiniCaption")
        value = QLabel("—")
        value.setObjectName("MiniValue")
        col.addWidget(label)
        col.addWidget(value)
        parent_layout.addLayout(col)
        return value

    # -- detail transition -------------------------------------------------
    def _ensure_detail_effect(self) -> None:
        if self._detail_effect is None:
            self._detail_effect = QGraphicsOpacityEffect(self._detail_content)
            self._detail_effect.setOpacity(1.0)
            self._detail_content.setGraphicsEffect(self._detail_effect)
            self._detail_anim = QPropertyAnimation(self._detail_effect, b"opacity", self)
            self._detail_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _reveal_detail(self) -> None:
        self._ensure_detail_effect()
        if (
            self._detail_effect is None
            or self._detail_anim is None
            or not motion.enabled()
            or not self.isVisible()
            or os.environ.get("QT_QPA_PLATFORM") == "offscreen"
        ):
            if self._detail_effect is not None:
                self._detail_effect.setOpacity(1.0)
            return
        self._detail_anim.stop()
        self._detail_effect.setOpacity(0.35)
        self._detail_anim.setDuration(motion.duration("fast"))
        self._detail_anim.setStartValue(0.35)
        self._detail_anim.setEndValue(1.0)
        self._detail_anim.start()

    # -- data --------------------------------------------------------------
    def _on_groups(self, groups: object, nodes: object) -> None:
        self._groups = list(groups) if isinstance(groups, list) else []
        self._nodes = dict(nodes) if isinstance(nodes, dict) else {}
        self._rebuild_chips()
        self._status.setText(
            tr("{groups} groups, {nodes} nodes loaded.").format(
                groups=len(self._groups), nodes=len(self._nodes)
            )
        )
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
            button = GlassButton(name, variant="chip")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setIconSize(QSize(13, 13))
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            button.toggled.connect(
                lambda checked, b=button: b.setIcon(
                    selection_check_icon(13) if checked else QIcon()
                )
            )
            self._chip_group.addButton(button, index)
            self._chip_layout.insertWidget(self._chip_layout.count() - 1, button)
        self._chip_group.setExclusive(True)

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
            node_label = pretty_node_name(group.now) if group.now else "—"
            self._group_hint.setText(
                tr("{type} · active: {node}").format(type=group.type, node=node_label)
            )
        self._update_previous_button()

    def _group(self) -> ProxyGroup | None:
        for group in self._groups:
            if group.name == self._current_group:
                return group
        return None

    def _node_title(self, name: str, delay: int | None) -> str:
        """Plain-text fallback used for search, accessibility and item labels."""
        stats = self._stats.get(name, {})
        value = delay if delay is not None else stats.get("delay")
        if value is None:
            return name
        if value <= 0:
            return f"{name}    timeout"
        jitter = stats.get("jitter", 0)
        suffix = f"  ±{jitter} ms" if jitter else ""
        return f"{name}    {value} ms{suffix}"

    @staticmethod
    def _delay_colour(delay: int | None) -> str | None:
        if delay is None:
            return None
        if delay <= 0:
            return "#ff6b7a"
        if delay <= 120:
            return "#4ade9c"
        if delay <= 300:
            return "#f2b45c"
        return "#f2b45c"

    def _render_nodes(self) -> None:
        self._render_timer.stop()
        group = self._group()
        self._node_list.setUpdatesEnabled(False)
        self._node_list.clear()
        if group is None:
            self._node_list.setUpdatesEnabled(True)
            self._update_previous_button()
            self._update_detail()
            self._update_count()
            return
        members = list(group.members)
        if self._sort_check.isChecked():
            members.sort(key=self._latency_sort_key)
        current_item = None
        for member in members:
            delay = group.delay_of(member)
            stats = self._stats.get(member, {})
            jitter = stats.get("jitter", 0)
            label = self._node_title(member, delay)
            if member == group.now:
                label = f"●  {label}"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, member)
            item.setData(NODE_ROLE, member)
            effective_delay = delay if delay is not None else stats.get("delay")
            item.setData(DELAY_ROLE, int(effective_delay) if effective_delay is not None else None)
            item.setData(JITTER_ROLE, int(jitter or 0))
            item.setData(ACTIVE_ROLE, member == group.now)
            item.setToolTip(member)
            if member == group.now:
                current_item = item
            # Foreground stays as a readable fallback for assistive tech.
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
        if isinstance(current, QListWidgetItem):
            member = str(current.data(Qt.ItemDataRole.UserRole) or "")
            if member and member != self._last_member:
                self._last_member = member
                QTimer.singleShot(0, self._reveal_detail)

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

    def _reset_detail(self) -> None:
        self._detail_name.setText(tr("Select a node"))
        self._detail_group.setText("")
        self._detail_region.set_region("NET")
        self._detail_badge.setVisible(False)
        self._latency_badge.set_delay(None)
        self._detail_note.setText("")
        self._jitter_value.setText("—")
        self._average_value.setText("—")
        self._best_value.setText("—")
        self._sparkline.set_history([])
        self._history_hint.setText("")
        self._use_button.setEnabled(False)

    def _update_detail(self) -> None:
        self._mark_node_check()
        item = self._node_list.currentItem()
        group = self._group()
        if item is None or group is None:
            self._reset_detail()
            return
        member = str(item.data(Qt.ItemDataRole.UserRole) or "")
        stats = self._stats.get(member, {})
        delay = group.delay_of(member)
        if delay is None:
            delay = stats.get("delay")
        if delay is None and member in self._nodes:
            delay = self._stats.get(member, {}).get("delay")
        jitter = int(stats.get("jitter", 0) or 0)
        average = stats.get("average")
        raw_history = stats.get("history", [])
        history = [int(v) for v in raw_history if int(v) > 0]
        best = min(history) if history else None
        self._sparkline.set_history(raw_history)
        self._history_hint.setText(
            tr("{count} probes").format(count=len(raw_history)) if raw_history else ""
        )
        is_current = member == group.now

        self._detail_region.set_region(region_info(member).code)
        self._detail_name.setText(pretty_node_name(member))
        self._detail_name.setToolTip(member)
        self._detail_group.setText(f"{group.name} · {group.type}")
        self._detail_badge.setVisible(is_current)
        self._latency_badge.set_delay(delay)
        self._jitter_value.setText(f"±{jitter} ms" if jitter else "—")
        self._average_value.setText(f"{int(average)} ms" if average else "—")
        self._best_value.setText(f"{best} ms" if best is not None else "—")
        if not group.is_selector:
            self._detail_note.setText(tr("This group cannot be selected manually."))
        elif is_current and delay is None:
            self._detail_note.setText(tr("Current node · waiting for a probe"))
        elif is_current:
            self._detail_note.setText(tr("Current node"))
        elif delay is None:
            self._detail_note.setText(tr("Not tested yet"))
        else:
            self._detail_note.setText(tr("Click to use this node"))
        self._use_button.setEnabled(group.is_selector and not is_current)
        # Keep the whole row in sync with the detail's active state.
        for row in range(self._node_list.count()):
            entry = self._node_list.item(row)
            if entry is not None:
                entry.setData(ACTIVE_ROLE, str(entry.data(Qt.ItemDataRole.UserRole) or "") == group.now)
        self._node_list.viewport().update()

    def _on_filter_option(self, _checked: bool | None = None) -> None:
        self._filter_nodes(self._filter.text())
        self._update_detail()

    def _update_count(self) -> None:
        total = self._node_list.count()
        if total == 0:
            self._list_count.setText("")
            return
        visible = sum(1 for row in range(total) if not self._node_list.item(row).isHidden())
        self._list_count.setText(tr("{visible} of {total} nodes").format(visible=visible, total=total))

    def _filter_nodes(self, text: str) -> None:
        needle = text.strip().casefold()
        reachable_only = self._available_only.isChecked()
        for row in range(self._node_list.count()):
            item = self._node_list.item(row)
            member = str(item.data(Qt.ItemDataRole.UserRole) or "")
            delay = item.data(DELAY_ROLE)
            matches_text = not needle or needle in member.casefold() or needle in item.text().casefold()
            matches_filter = not reachable_only or (delay is not None and int(delay) > 0)
            item.setHidden(not (matches_text and matches_filter))
        self._update_count()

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
        self._status.setText(tr("Switching {group} to {node}…").format(group=group.name, node=node))
        self._reveal_detail()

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
        self._status.setText(tr("Switching {group} back to {node}…").format(group=group.name, node=target))
        self._reveal_detail()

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
        self._status.setText(tr("Checking the exit IP and city…"))
        self._ip_value.setText(tr("Checking…"))
        self._ip_detail.setText(tr("Querying a third-party IP database through the current exit…"))
        self._ip_source.setText("")
        self._ip_panel.setToolTip("")

        def _finish() -> None:
            self._ip_busy = False
            self._ip_button.setEnabled(self._services.connection.is_connected)

        def _ok(result: object) -> None:
            _finish()
            self._apply_ip_result(result)

        def _failed(message: str) -> None:
            _finish()
            self._ip_value.setText(tr("Check failed"))
            self._ip_detail.setText(message)
            self._ip_source.setText("")
            self._ip_panel.setToolTip(message)
            self._status.setText(message)

        self._services.runner.submit(
            net_tools.fetch_ip_details,
            args=(self._proxy_server(),),
            on_success=_ok,
            on_error=_failed,
        )

    def _reset_ip_card(self) -> None:
        if not hasattr(self, "_ip_value"):
            return
        self._ip_value.setText(tr("Not checked yet"))
        self._ip_detail.setText(tr("Check the exit city and network with a third-party IP database."))
        self._ip_source.setText("")
        self._ip_panel.setToolTip("")

    def _apply_ip_result(self, result: object) -> None:
        address = str(getattr(result, "address", "") or "").strip()
        if not address:
            message = tr("Check failed")
            self._ip_value.setText(message)
            self._ip_detail.setText(tr("The IP database returned no address."))
            self._ip_source.setText("")
            self._status.setText(message)
            return
        location = str(getattr(result, "location", "") or "").strip()
        source = str(getattr(result, "source", "") or "").strip()
        isp = str(getattr(result, "isp", "") or getattr(result, "org", "") or "").strip()
        org = str(getattr(result, "org", "") or "").strip()
        asn = str(getattr(result, "asn", "") or "").strip()
        timezone = str(getattr(result, "timezone", "") or "").strip()
        latitude = getattr(result, "latitude", None)
        longitude = getattr(result, "longitude", None)

        headline = f"{address} · {location}" if location else address
        self._ip_value.setText(headline)
        detail_parts: list[str] = []
        if isp:
            detail_parts.append(isp)
        if org and org.casefold() != isp.casefold():
            detail_parts.append(org)
        if asn:
            asn_label = asn if asn.upper().startswith("AS") else f"AS{asn}"
            if not any(asn_label.casefold() in part.casefold() for part in detail_parts):
                detail_parts.append(asn_label)
        if not detail_parts and timezone:
            detail_parts.append(timezone)
        self._ip_detail.setText(
            " · ".join(detail_parts)
            if detail_parts
            else tr("Location unavailable; showing public IP only.")
        )
        self._ip_source.setText(tr("via {source}").format(source=source) if source else "")

        tooltip_lines = [tr("Exit IP: {value}").format(value=address)]
        if location:
            tooltip_lines.append(tr("Location: {value}").format(value=location))
        if isp:
            tooltip_lines.append(tr("ISP: {value}").format(value=isp))
        if asn:
            tooltip_lines.append(tr("ASN: {value}").format(value=asn))
        if timezone:
            tooltip_lines.append(tr("Timezone: {value}").format(value=timezone))
        if latitude is not None and longitude is not None:
            try:
                coordinates = f"{float(latitude):.4f}, {float(longitude):.4f}"
            except (TypeError, ValueError):
                coordinates = ""
            if coordinates:
                tooltip_lines.append(tr("Coordinates: {value}").format(value=coordinates))
        if source:
            tooltip_lines.append(tr("Source: {value}").format(value=source))
        self._ip_panel.setToolTip("\n".join(tooltip_lines))

        status = f"Exit IP: {address}"
        if location:
            status += f" · {location}"
        if source:
            status += f"  ({source})"
        self._status.setText(status)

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
        self._sort_check.setEnabled(connected)
        self._available_only.setEnabled(connected)
        if not connected:
            self._groups = []
            self._nodes = {}
            self._rebuild_chips()
            self._node_list.clear()
            self._reset_ip_card()
            self._update_count()
            profile = self._services.profiles.active_profile()
            if profile is not None:
                self._group_hint.setText(
                    tr("Profile '{name}' is ready. Press Connect to load nodes.").format(name=profile.name)
                )
            else:
                self._group_hint.setText(tr("Import a profile first, then connect."))
        elif not self._groups:
            live_groups = list(getattr(self._services.proxy, "groups", []) or [])
            live_nodes = dict(getattr(self._services.proxy, "nodes", {}) or {})
            live_stats = dict(getattr(self._services.proxy, "stats", {}) or {})
            if live_groups:
                self._stats = live_stats
                self._on_groups(live_groups, live_nodes)
            else:
                self._services.proxy.refresh()
        self._update_detail()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        panel = getattr(self, "_left_panel", None)
        if panel is not None:
            width = max(300, min(348, int(self.width() * 0.42)))
            if panel.width() != width:
                panel.setFixedWidth(width)
        # Keep the metrics, exit-IP card and actions readable in short windows;
        # the latency sparkline is the first optional panel to yield space.
        history = getattr(self, "_history_panel", None)
        if history is not None:
            history.setVisible(self.height() >= 800)
        super().resizeEvent(event)
