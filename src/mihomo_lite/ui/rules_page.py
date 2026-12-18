"""Rules page: outbound mode, routing groups and the active profile's rules."""

from __future__ import annotations

import logging

from PySide6.QtCore import (
    QAbstractListModel,
    QModelIndex,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QSizePolicy,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)

from mihomo_lite.config.rules import analyze_rules
from mihomo_lite.core.services import Services
from mihomo_lite.i18n import tr
from mihomo_lite.models.app_state import ConnectionState
from mihomo_lite.ui import tokens
from mihomo_lite.ui.components.floating_nav import FloatingNav
from mihomo_lite.ui.components.panel import GlassButton, GlassPanel
from mihomo_lite.ui.region import pretty_node_name
from mihomo_lite.ui.rules_model import (
    RuleGroupRow,
    RuleRow,
    normalize_mode,
    parse_group_rows,
    parse_rule_rows,
)
from mihomo_lite.ui.widgets.controls import Combo

log = logging.getLogger(__name__)

RULE_ROLE = int(Qt.ItemDataRole.UserRole) + 30
GROUP_ROLE = int(Qt.ItemDataRole.UserRole) + 31

_CATEGORY_TOKEN = {
    "domain": "accent",
    "ip": "teal",
    "logic": "lilac",
    "network": "ice",
    "process": "warn",
    "final": "ok",
    "other": "neutral",
}

_MODE_COPY: dict[str, tuple[str, str]] = {
    "rule": (
        "Rule-based routing",
        "Rules pick the outbound for each connection. Anything unmatched follows the final MATCH policy.",
    ),
    "global": (
        "Global proxy",
        "Every connection uses the policy currently selected in the GLOBAL group.",
    ),
    "direct": (
        "Direct connection",
        "Traffic bypasses every proxy and leaves through your normal network interface.",
    ),
}


# ---------------------------------------------------------------------------
# Widgets painted per row
# ---------------------------------------------------------------------------
class RuleDelegate(QStyledItemDelegate):
    ROW_HEIGHT = 42

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:  # noqa: N802 - Qt naming
        return QSize(0, self.ROW_HEIGHT)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme = tokens.active_theme()
        dark = theme != "light"
        row: RuleRow | None = index.data(RULE_ROLE)
        if row is None:
            painter.restore()
            return
        rect = QRectF(option.rect)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if selected:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(tokens.with_alpha(tokens.color(theme, "accent"), 34 if dark else 24))
            painter.drawRoundedRect(rect.adjusted(2, 2, -2, -2), 9, 9)
        elif hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(tokens.with_alpha(tokens.color(theme, "text"), 16 if dark else 11))
            painter.drawRoundedRect(rect.adjusted(2, 2, -2, -2), 9, 9)

        base_font = QFont(option.font)
        # Row index ---------------------------------------------------------
        idx_font = QFont(base_font)
        idx_font.setPixelSize(10)
        idx_font.setWeight(QFont.Weight.Medium)
        idx_font.setFamilies(["Cascadia Mono", "Consolas", "Inter"])
        painter.setFont(idx_font)
        painter.setPen(tokens.color(theme, "text_mute", 190))
        painter.drawText(
            QRectF(rect.left() + 2, rect.top(), 34, rect.height()),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"{row.index:04d}",
        )

        # Rule type badge ---------------------------------------------------
        token = _CATEGORY_TOKEN.get(row.category, "neutral")
        colour = tokens.color(theme, token) if token in tokens.palette(theme) else tokens.accent(theme, token)
        badge_font = QFont(base_font)
        badge_font.setPixelSize(9)
        badge_font.setWeight(QFont.Weight.Bold)
        badge_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.6)
        badge_metrics = QFontMetrics(badge_font)
        badge_w = min(112.0, max(72.0, badge_metrics.horizontalAdvance(row.kind) + 16.0))
        badge = QRectF(rect.left() + 44, rect.center().y() - 11, badge_w, 22)
        painter.setFont(badge_font)
        badge_text = badge_metrics.elidedText(row.kind, Qt.TextElideMode.ElideRight, int(badge.width() - 12))
        painter.setPen(QPen(tokens.with_alpha(colour, 62 if dark else 50), 1.0))
        painter.setBrush(tokens.with_alpha(colour, 28 if dark else 20))
        painter.drawRoundedRect(badge, 6.5, 6.5)
        painter.setPen(colour)
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, badge_text)

        # Policy pill (right side) -----------------------------------------
        policy_font = QFont(base_font)
        policy_font.setPixelSize(11)
        policy_font.setWeight(QFont.Weight.DemiBold)
        policy_metrics = QFontMetrics(policy_font)
        policy_text = row.policy or "—"
        policy_w = min(144.0, max(58.0, policy_metrics.horizontalAdvance(policy_text) + 22.0))
        policy_rect = QRectF(rect.right() - 10 - policy_w, rect.center().y() - 11, policy_w, 22)
        is_builtin = policy_text.upper() in {"DIRECT", "REJECT", "REJECT-DROP", "PASS"}
        if is_builtin:
            policy_token = "ok" if policy_text.upper() == "DIRECT" else ("error" if policy_text.upper().startswith("REJECT") else "neutral")
            policy_colour = tokens.color(theme, policy_token)
        else:
            policy_colour = tokens.color(theme, "text_dim")
        painter.setPen(QPen(tokens.with_alpha(policy_colour, 54 if dark else 46), 1.0))
        painter.setBrush(tokens.with_alpha(policy_colour, 22 if dark else 14))
        painter.drawRoundedRect(policy_rect, 7, 7)
        painter.setFont(policy_font)
        painter.setPen(policy_colour)
        elided_policy = policy_metrics.elidedText(policy_text, Qt.TextElideMode.ElideRight, int(policy_w - 16))
        painter.drawText(policy_rect, Qt.AlignmentFlag.AlignCenter, elided_policy)

        arrow_x = policy_rect.left() - 16
        painter.setPen(tokens.color(theme, "text_mute", 160))
        arrow_font = QFont(base_font)
        arrow_font.setPixelSize(12)
        painter.setFont(arrow_font)
        painter.drawText(QRectF(arrow_x - 8, rect.top(), 20, rect.height()), Qt.AlignmentFlag.AlignCenter, "→")

        # Issue marker ------------------------------------------------------
        if row.severity:
            issue_colour = tokens.color(theme, "error" if row.severity == "error" else "warn")
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(issue_colour)
            painter.drawEllipse(QRectF(arrow_x - 24, rect.center().y() - 3, 6, 6))

        # Payload ------------------------------------------------------------
        payload_font = QFont(base_font)
        payload_font.setPixelSize(13)
        payload_font.setWeight(QFont.Weight.Medium if row.category == "final" else QFont.Weight.Normal)
        painter.setFont(payload_font)
        payload_metrics = QFontMetrics(payload_font)
        left = badge.right() + 10
        right = arrow_x - 12 - (10 if row.severity else 0)
        width = max(20.0, right - left)
        payload_text = row.payload or (tr("Everything else") if row.category == "final" else row.raw)
        if row.options:
            payload_text = f"{payload_text}  ·  {', '.join(row.options)}"
        elided = payload_metrics.elidedText(payload_text, Qt.TextElideMode.ElideRight, int(width))
        painter.setPen(tokens.color(theme, "text" if not row.severity else "text_dim"))
        painter.drawText(
            QRectF(left, rect.top(), width, rect.height()),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            elided,
        )

        # Hairline separator --------------------------------------------------
        painter.setPen(QPen(tokens.with_alpha(tokens.color(theme, "text"), 16 if dark else 18), 1.0))
        painter.drawLine(
            QRectF(rect.left() + 44, rect.bottom() - 0.5, rect.width() - 54, 0).topLeft(),
            QRectF(rect.right() - 10, rect.bottom() - 0.5, 0, 0).topLeft(),
        )
        painter.restore()


class GroupDelegate(QStyledItemDelegate):
    ROW_HEIGHT = 52

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:  # noqa: N802 - Qt naming
        return QSize(0, self.ROW_HEIGHT)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme = tokens.active_theme()
        dark = theme != "light"
        group: RuleGroupRow | None = index.data(GROUP_ROLE)
        if group is None:
            painter.restore()
            return
        rect = QRectF(option.rect).adjusted(0, 2, 0, -2)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if selected:
            accent = tokens.accent(theme, "blue")
            painter.setPen(QPen(tokens.with_alpha(accent, 84 if dark else 64), 1.0))
            painter.setBrush(tokens.with_alpha(accent, 40 if dark else 24))
            painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
        elif hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(tokens.with_alpha(tokens.color(theme, "text"), 14 if dark else 11))
            painter.drawRoundedRect(rect, 12, 12)

        # Name
        name_font = QFont(option.font)
        name_font.setPixelSize(13)
        name_font.setWeight(QFont.Weight.DemiBold if selected else QFont.Weight.Medium)
        painter.setFont(name_font)
        painter.setPen(tokens.color(theme, "text" if selected else "text_dim"))
        name_metrics = QFontMetrics(name_font)
        text_left = rect.left() + 12
        right = rect.right() - 10
        # Type label on the right
        type_font = QFont(option.font)
        type_font.setPixelSize(10)
        type_font.setWeight(QFont.Weight.DemiBold)
        type_metrics = QFontMetrics(type_font)
        type_label = group.type.upper()
        type_w = min(88.0, type_metrics.horizontalAdvance(type_label) + 10)
        name_width = max(30.0, right - type_w - 10 - text_left)
        painter.drawText(
            QRectF(text_left, rect.top() + 6, name_width, 19),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            name_metrics.elidedText(group.name, Qt.TextElideMode.ElideRight, int(name_width)),
        )
        painter.setFont(type_font)
        painter.setPen(tokens.color(theme, "text_mute"))
        painter.drawText(
            QRectF(right - type_w, rect.top() + 6, type_w, 19),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            type_label,
        )
        # Active policy line
        meta_font = QFont(option.font)
        meta_font.setPixelSize(11)
        meta_metrics = QFontMetrics(meta_font)
        painter.setFont(meta_font)
        if group.live_now:
            meta_text = tr("Active · {node}").format(node=pretty_node_name(group.live_now))
            painter.setPen(tokens.color(theme, "text_mute"))
        else:
            meta_text = tr("{count} policies · not connected").format(count=len(group.members))
            painter.setPen(tokens.color(theme, "text_mute", 180))
        painter.drawText(
            QRectF(text_left, rect.top() + 25, rect.width() - 22, 18),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            meta_metrics.elidedText(meta_text, Qt.TextElideMode.ElideRight, int(rect.width() - 24)),
        )
        painter.restore()


class RuleListModel(QAbstractListModel):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._rows: list[RuleRow] = []
        self._visible: list[int] = []
        self._needle = ""
        self._category = "all"
        self._issues_only = False

    def set_rows(self, rows: list[RuleRow]) -> None:
        self._rows = list(rows)
        self._refilter()

    def set_filter(self, needle: str, category: str, issues_only: bool) -> None:
        self._needle = needle.strip().casefold()
        self._category = category
        self._issues_only = bool(issues_only)
        self._refilter()

    def _matches(self, row: RuleRow) -> bool:
        if self._category != "all" and row.category != self._category:
            return False
        if self._issues_only and not row.severity:
            return False
        if not self._needle:
            return True
        return self._needle in row.raw.casefold() or self._needle in row.policy.casefold()

    def _refilter(self) -> None:
        self.beginResetModel()
        self._visible = [index for index, row in enumerate(self._rows) if self._matches(row)]
        self.endResetModel()

    @property
    def visible_count(self) -> int:
        return len(self._visible)

    @property
    def total_count(self) -> int:
        return len(self._rows)

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802 - Qt naming
        return 0 if parent.isValid() else len(self._visible)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not (0 <= index.row() < len(self._visible)):
            return None
        row = self._rows[self._visible[index.row()]]
        if role == RULE_ROLE:
            return row
        if role == Qt.ItemDataRole.DisplayRole:
            return row.raw
        if role == Qt.ItemDataRole.ToolTipRole:
            if row.issue:
                return f"{row.raw}\n{row.issue}"
            return row.raw
        if role == Qt.ItemDataRole.AccessibleTextRole:
            return f"{row.kind} {row.payload} to {row.policy}"
        return None


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------
class RulesPage(QWidget):
    open_profiles_requested = Signal()

    def __init__(self, services: Services, parent=None) -> None:
        super().__init__(parent)
        self._services = services
        self._config: dict | None = None
        self._rows: list[RuleRow] = []
        self._group_rows: list[RuleGroupRow] = []
        self._live_groups: list = []
        self._mode = "rule"
        self._selected_group: str = ""
        self._connected = False
        self._profile_name = ""
        self._warnings = 0
        self._errors = 0
        self._apply_timer = QTimer(self)
        self._apply_timer.setSingleShot(True)
        self._apply_timer.setInterval(1600)
        self._apply_timer.timeout.connect(self._update_group_editor)
        self._build()
        self._wire()
        self._reload_profile()

    # -- construction ------------------------------------------------------
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 10, 26, 16)
        root.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(3)
        title = QLabel("Rules")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Outbound mode, routing groups and every rule in the active profile.")
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles, 1)
        self._summary = QLabel("")
        self._summary.setObjectName("Hint")
        self._summary.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self._summary, 0)
        root.addLayout(header)

        # Routing mode -----------------------------------------------------
        mode_card = GlassPanel(
            self, tone="panel", radius=22, padding=(20, 14, 16, 14), shadow=True, object_name="ModePanel"
        )
        mode_layout = mode_card.layout()
        mode_layout.setSpacing(0)
        mode_row = QHBoxLayout()
        mode_row.setSpacing(16)
        copy = QVBoxLayout()
        copy.setSpacing(3)
        caption = QLabel("ROUTING MODE")
        caption.setObjectName("MetricLabel")
        copy.addWidget(caption)
        self._mode_title = QLabel("Rule-based routing")
        self._mode_title.setObjectName("ModeTitle")
        copy.addWidget(self._mode_title)
        self._mode_desc = QLabel("")
        self._mode_desc.setObjectName("Hint")
        self._mode_desc.setWordWrap(True)
        copy.addWidget(self._mode_desc)
        mode_row.addLayout(copy, 1)
        side = QVBoxLayout()
        side.setSpacing(4)
        self._mode_nav = FloatingNav(
            [("rule", "Rule"), ("global", "Global"), ("direct", "Direct")],
            value="rule",
            min_item_width=74,
        )
        self._mode_nav.changed.connect(self._on_mode_requested)
        side.addWidget(self._mode_nav, 0, Qt.AlignmentFlag.AlignRight)
        self._mode_hint = QLabel("")
        self._mode_hint.setObjectName("Hint")
        self._mode_hint.setAlignment(Qt.AlignmentFlag.AlignRight)
        side.addWidget(self._mode_hint, 0, Qt.AlignmentFlag.AlignRight)
        mode_row.addLayout(side, 0)
        mode_layout.addLayout(mode_row)
        root.addWidget(mode_card)

        # Split: groups | rules -------------------------------------------
        split = QHBoxLayout()
        split.setSpacing(12)

        self._groups_panel = GlassPanel(
            self, tone="panel", radius=22, padding=(14, 14, 14, 14), shadow=True, object_name="GroupsPanel"
        )
        self._groups_panel.setFixedWidth(310)
        groups_layout = self._groups_panel.layout()
        groups_layout.setSpacing(8)
        g_head = QHBoxLayout()
        g_caption = QLabel("RULE GROUPS")
        g_caption.setObjectName("MetricLabel")
        g_head.addWidget(g_caption)
        g_head.addStretch(1)
        self._group_count = QLabel("")
        self._group_count.setObjectName("Hint")
        g_head.addWidget(self._group_count)
        groups_layout.addLayout(g_head)

        self._group_list = QListWidget()
        self._group_list.setCursor(Qt.CursorShape.PointingHandCursor)
        self._group_list.setObjectName("GroupList")
        self._group_list.setItemDelegate(GroupDelegate(self._group_list))
        self._group_list.setUniformItemSizes(True)
        self._group_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._group_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._group_list.setMouseTracking(True)
        self._group_list.viewport().setMouseTracking(True)
        self._group_list.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._group_list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._group_list.currentRowChanged.connect(self._on_group_selected)
        groups_layout.addWidget(self._group_list, 1)

        self._group_editor = QWidget()
        self._group_editor.setObjectName("GroupEditor")
        editor = QVBoxLayout(self._group_editor)
        editor.setContentsMargins(0, 2, 0, 0)
        editor.setSpacing(6)
        self._group_editor_hint = QLabel("")
        self._group_editor_hint.setObjectName("Hint")
        self._group_editor_hint.setWordWrap(True)
        editor.addWidget(self._group_editor_hint)
        combo_row = QHBoxLayout()
        combo_row.setSpacing(6)
        self._group_combo = Combo()
        self._group_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        combo_row.addWidget(self._group_combo, 1)
        self._group_apply = GlassButton("Apply", variant="secondary")
        self._group_apply.clicked.connect(self._apply_group_choice)
        combo_row.addWidget(self._group_apply)
        editor.addLayout(combo_row)
        groups_layout.addWidget(self._group_editor)

        split.addWidget(self._groups_panel)

        self._rules_panel = GlassPanel(
            self, tone="panel", radius=22, padding=(16, 14, 16, 12), shadow=True, object_name="RulesPanel"
        )
        rules_layout = self._rules_panel.layout()
        rules_layout.setSpacing(8)
        toolbar = QHBoxLayout()
        toolbar.setSpacing(6)
        self._rule_search = QLineEdit()
        self._rule_search.setObjectName("RuleSearch")
        self._rule_search.setPlaceholderText(tr("Search rules, domains or policies…"))
        self._rule_search.setClearButtonEnabled(True)
        self._rule_search.setMinimumWidth(150)
        self._rule_search.textChanged.connect(self._apply_rule_filter)
        toolbar.addWidget(self._rule_search, 1)
        self._type_filter = Combo()
        self._type_filter.setMinimumWidth(118)
        for label, value in (
            ("All types", "all"),
            ("Domain", "domain"),
            ("IP", "ip"),
            ("Network", "network"),
            ("Process", "process"),
            ("Logic", "logic"),
            ("Final", "final"),
            ("Other", "other"),
        ):
            self._type_filter.addItem(tr(label), value)
        self._type_filter.currentIndexChanged.connect(self._apply_rule_filter)
        toolbar.addWidget(self._type_filter)
        self._issues_only = QCheckBox("Issues only")
        self._issues_only.setObjectName("FilterChip")
        self._issues_only.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._issues_only.toggled.connect(self._apply_rule_filter)
        toolbar.addWidget(self._issues_only)
        rules_layout.addLayout(toolbar)

        count_row = QHBoxLayout()
        count_row.setContentsMargins(2, 0, 2, 0)
        self._rule_count = QLabel("")
        self._rule_count.setObjectName("Hint")
        count_row.addWidget(self._rule_count)
        count_row.addStretch(1)
        self._rules_status = QLabel("")
        self._rules_status.setObjectName("Hint")
        self._rules_status.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        count_row.addWidget(self._rules_status, 1)
        rules_layout.addLayout(count_row)

        self._rule_model = RuleListModel(self)
        self._rule_list = QListView()
        self._rule_list.setObjectName("RuleList")
        self._rule_list.setModel(self._rule_model)
        self._rule_list.setItemDelegate(RuleDelegate(self._rule_list))
        self._rule_list.setUniformItemSizes(True)
        self._rule_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._rule_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._rule_list.setMouseTracking(True)
        self._rule_list.viewport().setMouseTracking(True)
        self._rule_list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._rule_list.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._rule_list.setFrameShape(QFrame.Shape.NoFrame)
        self._rule_list.setStyleSheet("QListView#RuleList { background: transparent; border: none; padding: 0; outline: none; }")

        self._empty_page = QWidget()
        empty_layout = QVBoxLayout(self._empty_page)
        empty_layout.setContentsMargins(20, 20, 20, 20)
        empty_layout.setSpacing(8)
        empty_layout.addStretch(1)
        self._empty_title = QLabel("No active profile")
        self._empty_title.setObjectName("EmptyTitle")
        self._empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(self._empty_title)
        self._empty_hint = QLabel("Import or activate a profile to inspect its routing rules.")
        self._empty_hint.setObjectName("Hint")
        self._empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_hint.setWordWrap(True)
        empty_layout.addWidget(self._empty_hint)
        empty_button_row = QHBoxLayout()
        empty_button_row.addStretch(1)
        open_button = GlassButton("Open Profiles", variant="secondary")
        open_button.clicked.connect(self.open_profiles_requested.emit)
        empty_button_row.addWidget(open_button)
        empty_button_row.addStretch(1)
        empty_layout.addLayout(empty_button_row)
        empty_layout.addStretch(1)

        self._rules_stack = QStackedWidget()
        self._rules_stack.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self._rules_stack.setStyleSheet("QStackedWidget { background: transparent; border: none; }")
        self._rules_stack.addWidget(self._rule_list)
        self._rules_stack.addWidget(self._empty_page)
        rules_layout.addWidget(self._rules_stack, 1)

        split.addWidget(self._rules_panel, 1)
        root.addLayout(split, 1)

    def _wire(self) -> None:
        profiles = getattr(self._services, "profiles", None)
        if profiles is not None:
            for name in ("profiles_changed", "active_changed"):
                signal = getattr(profiles, name, None)
                if signal is not None:
                    signal.connect(lambda *_args: self._reload_profile())
        proxy = getattr(self._services, "proxy", None)
        if proxy is not None:
            for name in ("groups_updated", "selection_changed"):
                signal = getattr(proxy, name, None)
                if signal is not None:
                    signal.connect(lambda *_args: self._on_live_groups_changed())
            signal = getattr(proxy, "mode_changed", None)
            if signal is not None:
                signal.connect(self._on_proxy_mode)
            signal = getattr(proxy, "failed", None)
            if signal is not None:
                signal.connect(self._on_proxy_failed)
        connection = getattr(self._services, "connection", None)
        if connection is not None and getattr(connection, "state_changed", None) is not None:
            connection.state_changed.connect(self._on_connection_state)
            self._on_connection_state(connection.state)

    # -- profile data ------------------------------------------------------
    def _reload_profile(self) -> None:
        profiles = getattr(self._services, "profiles", None)
        config: dict | None = None
        profile_name = ""
        try:
            profile = profiles.active_profile() if profiles is not None else None
            if profile is not None:
                profile_name = str(getattr(profile, "name", "") or "")
                if hasattr(profiles, "load_active_config"):
                    loaded = profiles.load_active_config()
                    if isinstance(loaded, dict):
                        config = loaded
        except Exception as exc:  # noqa: BLE001 - the page must stay usable
            log.info("Rules page could not load the active profile: %s", exc)
        self._profile_name = profile_name
        self._config = config
        self._rows = parse_rule_rows(config) if config is not None else []
        try:
            analysis = analyze_rules(config) if config is not None else None
            self._warnings = len(analysis.warnings) if analysis is not None else 0
            self._errors = len(analysis.errors) if analysis is not None else 0
        except Exception:  # noqa: BLE001
            self._warnings = 0
            self._errors = 0
        self._rule_model.set_rows(self._rows)
        self._refresh_groups(keep_selection=False)
        if config is not None:
            proxy_mode = getattr(getattr(self._services, "proxy", None), "mode", "") or config.get("mode", "rule")
            self._mode = normalize_mode(proxy_mode)
        else:
            self._mode = "rule"
        self._sync_mode_ui()
        self._update_summary()
        self._update_rule_counts()
        has_rows = bool(self._rows)
        self._rules_stack.setCurrentWidget(self._rule_list if has_rows else self._empty_page)
        if not has_rows:
            if config is None:
                self._empty_title.setText(tr("No active profile"))
                self._empty_hint.setText(tr("Import or activate a profile to inspect its routing rules."))
            else:
                self._empty_title.setText(tr("No routing rules"))
                self._empty_hint.setText(
                    tr("This profile has no 'rules' section; traffic uses the default outbound.")
                )

    def _update_summary(self) -> None:
        if self._config is None:
            self._summary.setText("")
            return
        final = getattr(self._config, "get", lambda *_: None)("rules") or []
        final_policy = ""
        for raw in reversed(final):
            if isinstance(raw, str) and raw.strip().upper().startswith("MATCH,"):
                parts = raw.split(",")
                final_policy = parts[1].strip() if len(parts) > 1 else ""
                break
        parts = [tr("{count} rules").format(count=f"{len(self._rows):,}")]
        if final_policy:
            parts.append(tr("final MATCH → {policy}").format(policy=final_policy))
        if self._errors:
            parts.append(tr("{count} errors").format(count=self._errors))
        if self._warnings:
            parts.append(tr("{count} warnings").format(count=self._warnings))
        self._summary.setText(" · ".join(parts))

    # -- routing mode ------------------------------------------------------
    def _sync_mode_ui(self) -> None:
        title, description = _MODE_COPY.get(self._mode, _MODE_COPY["rule"])
        self._mode_title.setText(tr(title))
        self._mode_desc.setText(tr(description))
        if self._mode_nav.value != self._mode:
            self._mode_nav.set_value(self._mode, animate=False)
        self._mode_nav.setEnabled(self._connected)
        if self._connected:
            self._mode_hint.setText(tr("Applies immediately"))
        else:
            self._mode_hint.setText(tr("Connect to change the routing mode"))

    def _on_mode_requested(self, mode: str) -> None:
        mode = normalize_mode(mode)
        connection = getattr(self._services, "connection", None)
        if connection is None or not getattr(connection, "is_connected", False):
            self._mode_nav.set_value(self._mode, animate=False)
            self._sync_mode_ui()
            return
        self._mode_hint.setText(tr("Switching mode…"))
        self._services.proxy.set_mode(mode)

    def _on_proxy_mode(self, mode: object) -> None:
        self._mode = normalize_mode(mode)
        self._sync_mode_ui()
        self._mode_hint.setText(tr("Applies immediately"))

    def _on_proxy_failed(self, message: str) -> None:
        self._mode_hint.setText(tr("Mode switch failed"))
        self._sync_mode_ui()
        if getattr(self._services.proxy, "mode", ""):
            self._mode = normalize_mode(self._services.proxy.mode)
            self._mode_nav.set_value(self._mode, animate=False)

    # -- routing groups ----------------------------------------------------
    def _refresh_groups(self, *, keep_selection: bool = True) -> None:
        selected_name = self._selected_group if keep_selection else ""
        proxy = getattr(self._services, "proxy", None)
        live_groups = getattr(proxy, "groups", []) if proxy is not None else []
        self._live_groups = list(live_groups) if isinstance(live_groups, list) else []
        self._group_rows = parse_group_rows(self._config or {}, self._live_groups)
        self._group_list.blockSignals(True)
        self._group_list.clear()
        selected_row = 0
        for row_index, group in enumerate(self._group_rows):
            item = QListWidgetItem(group.name)
            item.setData(GROUP_ROLE, group)
            item.setToolTip(f"{group.name} · {group.type}")
            self._group_list.addItem(item)
            if group.name == selected_name:
                selected_row = row_index
        self._group_list.blockSignals(False)
        self._group_count.setText(
            tr("{count} groups").format(count=len(self._group_rows)) if self._group_rows else ""
        )
        if self._group_rows:
            self._group_list.setCurrentRow(selected_row)
            self._on_group_selected(selected_row)
        else:
            self._selected_group = ""
            self._group_combo.clear()
            self._group_combo.setVisible(False)
            self._group_apply.setVisible(False)
            self._group_editor_hint.setText(
                tr("No proxy groups in this profile.") if self._config is not None else ""
            )

    def _live_group(self, name: str):
        for group in self._live_groups:
            if getattr(group, "name", None) == name:
                return group
        return None

    def _group_row(self, name: str) -> RuleGroupRow | None:
        for group in self._group_rows:
            if group.name == name:
                return group
        return None

    def _on_group_selected(self, row: int) -> None:
        if row < 0 or row >= len(self._group_rows):
            self._selected_group = ""
            return
        self._selected_group = self._group_rows[row].name
        self._update_group_editor()

    def _update_group_editor(self) -> None:
        group = self._group_row(self._selected_group)
        if group is None:
            return
        live = self._live_group(group.name)
        current = str(getattr(live, "now", "") or "") if live is not None else ""
        members = group.members
        if not group.is_selector:
            self._group_combo.setVisible(False)
            self._group_apply.setVisible(False)
            if current:
                self._group_editor_hint.setText(
                    tr("Managed automatically ({type}). Active now: {now}.").format(
                        type=group.type, now=current
                    )
                )
            else:
                self._group_editor_hint.setText(
                    tr("Managed automatically ({type}); the core picks a member.").format(type=group.type)
                )
            return
        self._group_combo.setVisible(True)
        self._group_apply.setVisible(True)
        self._group_combo.blockSignals(True)
        self._group_combo.clear()
        for member in members:
            self._group_combo.addItem(member, member)
        if current and current in members:
            self._group_combo.setCurrentIndex(members.index(current))
        elif members:
            self._group_combo.setCurrentIndex(0)
        self._group_combo.blockSignals(False)
        can_switch = self._connected and live is not None and len(members) > 0
        self._group_combo.setEnabled(can_switch)
        if not self._connected:
            self._group_editor_hint.setText(tr("Connect to switch the active policy for this group."))
            self._group_apply.setEnabled(False)
        elif live is None:
            self._group_editor_hint.setText(tr("Waiting for the core to report this group…"))
            self._group_apply.setEnabled(False)
        elif not members:
            self._group_editor_hint.setText(tr("This group has no selectable members."))
            self._group_apply.setEnabled(False)
        else:
            self._group_editor_hint.setText(tr("Active policy: {now}").format(now=current or "—"))
            self._group_apply.setEnabled(True)

    def _apply_group_choice(self) -> None:
        group = self._group_row(self._selected_group)
        if group is None or not group.is_selector or not self._connected:
            return
        target = self._group_combo.currentData() or self._group_combo.currentText()
        if not target:
            return
        live = self._live_group(group.name)
        current = str(getattr(live, "now", "") or "") if live is not None else ""
        if target == current:
            self._group_editor_hint.setText(tr("Already using {node}.").format(node=target))
            return
        self._group_editor_hint.setText(tr("Switching to {node}…").format(node=target))
        self._group_apply.setEnabled(False)
        self._services.proxy.select(group.name, target)
        self._apply_timer.start()

    def _on_live_groups_changed(self) -> None:
        self._apply_timer.stop()
        self._refresh_groups(keep_selection=True)

    # -- rules filtering ---------------------------------------------------
    def _apply_rule_filter(self, *_args) -> None:
        category = self._type_filter.currentData() if hasattr(self, "_type_filter") else "all"
        self._rule_model.set_filter(self._rule_search.text(), str(category or "all"), self._issues_only.isChecked())
        self._update_rule_counts()

    def _update_rule_counts(self) -> None:
        total = self._rule_model.total_count
        visible = self._rule_model.visible_count
        if total == 0:
            self._rule_count.setText("")
        elif visible == total:
            self._rule_count.setText(tr("{count} rules").format(count=f"{total:,}"))
        else:
            self._rule_count.setText(
                tr("Showing {visible} of {total} rules").format(visible=f"{visible:,}", total=f"{total:,}")
            )
        if self._errors or self._warnings:
            parts = []
            if self._errors:
                parts.append(tr("{count} errors").format(count=self._errors))
            if self._warnings:
                parts.append(tr("{count} warnings").format(count=self._warnings))
            self._rules_status.setText(" · ".join(parts))
        else:
            self._rules_status.setText("")

    def _on_connection_state(self, state: ConnectionState) -> None:
        connected = state is ConnectionState.CONNECTED
        if connected == self._connected:
            pass
        self._connected = connected
        self._sync_mode_ui()
        self._refresh_groups(keep_selection=True)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        panel = getattr(self, "_groups_panel", None)
        if panel is not None:
            width = max(278, min(326, int(self.width() * 0.33)))
            if panel.width() != width:
                panel.setFixedWidth(width)
        super().resizeEvent(event)


__all__ = ["GroupDelegate", "RuleDelegate", "RuleListModel", "RulesPage"]
