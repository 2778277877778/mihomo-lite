"""Profile list: import a local YAML, add a subscription, switch and refresh."""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from mihomo_lite.config.loader import load_yaml_file
from mihomo_lite.config.rules import analyze_rules
from mihomo_lite.core import qr
from mihomo_lite.core.services import Services
from mihomo_lite.i18n import tr
from mihomo_lite.models.app_state import ConnectionState
from mihomo_lite.models.profile import Profile, ProfileKind
from mihomo_lite.ui.components.panel import GlassButton, GlassPanel
from mihomo_lite.ui.widgets.elided import ElidedLabel
from mihomo_lite.ui.widgets.smooth_scroll import enable_smooth_scroll
from mihomo_lite.ui.widgets.status import KeyValueRow
from mihomo_lite.utils.logger import redact_url


class ProfileCard(QFrame):
    """One profile rendered as a clickable glass card."""

    clicked = Signal(str)
    activated = Signal(str)

    def __init__(
        self,
        profile: Profile,
        *,
        active: bool,
        selected: bool,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.profile_id = profile.id
        self.setObjectName("ProfileCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setProperty("active", "true" if active else "false")
        self.setProperty("selected", "true" if selected else "false")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(11)

        icon = QLabel("S" if profile.kind is ProfileKind.SUBSCRIPTION else "L")
        icon.setObjectName("ProfileIcon")
        icon.setProperty("kind", profile.kind.value)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setFixedSize(38, 38)
        layout.addWidget(icon, 0, Qt.AlignmentFlag.AlignVCenter)

        text = QVBoxLayout()
        text.setSpacing(2)
        name_row = QHBoxLayout()
        name_row.setSpacing(6)
        name = ElidedLabel(profile.name)
        name.setObjectName("ProfileName")
        name_row.addWidget(name, 1)
        if profile.note:
            warning = QLabel("⚠")
            warning.setObjectName("ProfileWarning")
            warning.setToolTip(profile.note)
            name_row.addWidget(warning, 0, Qt.AlignmentFlag.AlignTop)
        text.addLayout(name_row)

        meta = ElidedLabel(
            f"{profile.proxy_count} {tr('nodes')} · "
            f"{profile.group_count} {tr('groups')} · "
            f"{profile.rule_count} {tr('rules')}"
        )
        meta.setObjectName("ProfileMeta")
        text.addWidget(meta)
        layout.addLayout(text, 1)

        right = QVBoxLayout()
        right.setSpacing(3)
        right.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if active:
            badge = QLabel(tr("Active"))
            badge.setObjectName("ProfileBadgeActive")
            right.addWidget(badge, 0, Qt.AlignmentFlag.AlignRight)
        self._check = QLabel("✓")
        self._check.setObjectName("SelectionCheck")
        self._check.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._check.setFixedSize(18, 18)
        self._check.setVisible(selected)
        right.addWidget(self._check, 0, Qt.AlignmentFlag.AlignRight)
        self._chevron = QLabel("›")
        self._chevron.setObjectName("ProfileChevron")
        self._chevron.setVisible(not selected)
        right.addWidget(self._chevron, 0, Qt.AlignmentFlag.AlignRight)
        layout.addLayout(right, 0)

        # Let clicks reach the card itself rather than being swallowed by labels.
        for child in self.findChildren(QLabel):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_selected(self, selected: bool) -> None:
        if self.property("selected") == ("true" if selected else "false"):
            return
        self.setProperty("selected", "true" if selected else "false")
        self._check.setVisible(selected)
        self._chevron.setVisible(not selected)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.profile_id)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit(self.profile_id)
        super().mouseDoubleClickEvent(event)


class ProfilePage(QWidget):
    def __init__(self, services: Services, parent=None) -> None:
        super().__init__(parent)
        self._services = services
        self._cards: dict[str, ProfileCard] = {}
        self._selected_id = ""
        self._rule_cache: dict[str, tuple[float, str]] = {}
        self._rule_generation = 0
        self._build()
        services.profiles.profiles_changed.connect(self._reload)
        services.profiles.active_changed.connect(lambda _p: self._reload())
        services.updates.started.connect(self._on_update_started)
        services.updates.finished.connect(self._on_update_finished)
        services.updates.profile_failed.connect(self._on_update_failed)
        services.updates.active_profile_updated.connect(self._on_active_updated)
        services.connection.state_changed.connect(self._on_state)
        self._reload()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 10, 26, 16)
        root.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(10)
        titles = QVBoxLayout()
        titles.setSpacing(3)
        title = QLabel("Profiles")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Imports stay untouched; a generated copy runs.")
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        titles.addWidget(title)
        titles.addWidget(subtitle)
        self._summary = QLabel("")
        self._summary.setObjectName("Hint")
        titles.addWidget(self._summary)
        header.addLayout(titles, 1)

        actions = QHBoxLayout()
        actions.setSpacing(6)
        self._update_all_button = GlassButton("Update all", variant="secondary")
        self._update_all_button.setToolTip("Refresh every subscription that is due")
        self._update_all_button.clicked.connect(self._update_all)
        self._import_button = GlassButton("Import YAML…", variant="secondary")
        self._import_button.clicked.connect(self._import_file)
        self._subscribe_button = GlassButton("Add subscription…", variant="secondary")
        self._subscribe_button.clicked.connect(self._add_subscription)
        self._qr_button = GlassButton("Import QR…", variant="secondary")
        self._qr_button.clicked.connect(self._import_qr)
        actions.addWidget(self._update_all_button)
        actions.addWidget(self._import_button)
        actions.addWidget(self._qr_button)
        actions.addWidget(self._subscribe_button)
        header.addLayout(actions)
        root.addLayout(header)

        split = QHBoxLayout()
        split.setSpacing(12)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFixedWidth(300)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        enable_smooth_scroll(self._scroll)
        self._cards_host = QWidget()
        self._cards_layout = QVBoxLayout(self._cards_host)
        self._cards_layout.setContentsMargins(0, 0, 6, 0)
        self._cards_layout.setSpacing(8)
        self._cards_layout.addStretch(1)
        self._scroll.setWidget(self._cards_host)
        split.addWidget(self._scroll)

        detail_column = QVBoxLayout()
        detail_column.setSpacing(10)
        details = GlassPanel(
            self,
            tone="panel",
            radius=22,
            padding=(20, 16, 20, 16),
            shadow=True,
            object_name="ProfileDetailPanel",
        )
        details_outer = details.layout()
        details_outer.setSpacing(0)
        details_scroll = QScrollArea()
        details_scroll.setWidgetResizable(True)
        details_scroll.setFrameShape(QFrame.Shape.NoFrame)
        details_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        details_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        details_content = QWidget()
        details_layout = QVBoxLayout(details_content)
        details_layout.setContentsMargins(0, 0, 0, 0)
        details_layout.setSpacing(8)
        details_scroll.setWidget(details_content)
        details_outer.addWidget(details_scroll)
        details_title = QLabel("Profile details")
        details_title.setObjectName("MetricLabel")
        details_header = QHBoxLayout()
        details_header.setSpacing(6)
        details_header.addWidget(details_title)
        details_header.addStretch(1)
        self._rename_button = GlassButton(tr("Rename"), variant="ghost")
        self._rename_button.setToolTip(tr("Rename this profile"))
        self._rename_button.clicked.connect(self._rename)
        details_header.addWidget(self._rename_button)
        details_layout.addLayout(details_header)
        self._detail_name = ElidedLabel("—")
        self._detail_name.setObjectName("ProfileDetailName")
        details_layout.addWidget(self._detail_name)
        self._detail_kind = QLabel("")
        self._detail_kind.setObjectName("ProfileDetailKind")
        details_layout.addWidget(self._detail_kind)

        stats_host = QWidget()
        stats_host.setFixedHeight(56)
        stats = QHBoxLayout(stats_host)
        stats.setContentsMargins(0, 0, 0, 0)
        stats.setSpacing(8)
        self._stat_nodes, self._value_nodes = self._stat_tile(tr("nodes"))
        self._stat_groups, self._value_groups = self._stat_tile(tr("groups"))
        self._stat_rules, self._value_rules = self._stat_tile(tr("rules"))
        stats.addWidget(self._stat_nodes)
        stats.addWidget(self._stat_groups)
        stats.addWidget(self._stat_rules)
        details_layout.addWidget(stats_host)

        self._detail_source = KeyValueRow(tr("Source"))
        self._detail_updated = KeyValueRow(tr("Updated"))
        self._detail_size = KeyValueRow(tr("Size"))
        details_layout.addWidget(self._detail_source)
        details_layout.addWidget(self._detail_updated)
        details_layout.addWidget(self._detail_size)

        self._detail_note = KeyValueRow(tr("Notes"))
        details_layout.addWidget(self._detail_note)

        rule_title = QLabel("Rule check")
        rule_title.setObjectName("MetricLabel")
        details_layout.addWidget(rule_title)
        self._rule_hint = ElidedLabel("")
        self._rule_hint.setObjectName("Hint")
        details_layout.addWidget(self._rule_hint)

        self._details = ElidedLabel("")
        self._details.setObjectName("Hint")
        details_layout.addWidget(self._details)
        details_layout.addStretch(1)
        detail_column.addWidget(details, 1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self._activate_button = GlassButton("Use this profile", variant="primary")
        self._activate_button.clicked.connect(self._activate)
        self._refresh_button = GlassButton("Update subscription", variant="secondary")
        self._refresh_button.clicked.connect(self._refresh)
        self._delete_button = GlassButton("Delete", variant="danger")
        self._delete_button.clicked.connect(self._delete)
        actions.addWidget(self._activate_button)
        actions.addWidget(self._refresh_button)
        actions.addStretch(1)
        actions.addWidget(self._delete_button)
        detail_column.addLayout(actions)

        split.addLayout(detail_column, 1)
        root.addLayout(split, 1)

    @staticmethod
    def _stat_tile(title: str) -> tuple[QFrame, QLabel]:
        tile = QFrame()
        tile.setObjectName("StatTile")
        tile.setFixedHeight(56)
        layout = QVBoxLayout(tile)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(1)
        label = QLabel(title.upper())
        label.setObjectName("MetricLabel")
        value = QLabel("-")
        value.setObjectName("StatValue")
        layout.addWidget(label)
        layout.addWidget(value)
        return tile, value

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        scroll = getattr(self, "_scroll", None)
        if scroll is not None:
            width = max(300, min(342, int(self.width() * 0.44)))
            if scroll.width() != width:
                scroll.setFixedWidth(width)
        super().resizeEvent(event)

    # -- data --------------------------------------------------------------
    def _reload(self) -> None:
        profiles = self._services.profiles.profiles
        current = self._services.profiles.active_id
        if self._services.profiles.get(self._selected_id) is None:
            self._selected_id = current or (profiles[0].id if profiles else "")

        while self._cards_layout.count():
            item = self._cards_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._cards.clear()

        for profile in profiles:
            card = ProfileCard(
                profile,
                active=profile.id == current,
                selected=profile.id == self._selected_id,
            )
            card.clicked.connect(self._select_profile)
            card.activated.connect(self._activate_profile)
            self._cards[profile.id] = card
            self._cards_layout.addWidget(card)
        self._cards_layout.addStretch(1)

        active_count = sum(1 for profile in profiles if profile.id == current)
        self._summary.setText(
            tr("{count} profiles · {active} active").format(
                count=len(profiles), active=active_count
            )
            if profiles
            else tr("No profiles yet. Import a YAML file or add a subscription.")
        )
        self._select_profile(self._selected_id)

    @staticmethod
    def _count(value: int, singular: str, plural: str) -> str:
        return f"{value} {singular if value == 1 else plural}"

    def _selected_profile(self) -> Profile | None:
        if not self._selected_id:
            return None
        return self._services.profiles.get(self._selected_id)

    def _select_profile(self, profile_id: str) -> None:
        if self._services.profiles.get(profile_id) is None:
            profile_id = ""
        self._selected_id = profile_id
        for card in self._cards.values():
            card.set_selected(card.profile_id == profile_id)
        self._update_details()
        selected = self._cards.get(profile_id)
        if selected is not None:
            self._scroll.ensureWidgetVisible(selected, 24, 24)

    def _update_details(self) -> None:
        profile = self._selected_profile()
        if profile is None:
            self._rule_generation += 1
            self._detail_name.setText("—")
            self._detail_kind.setText("")
            for label, value in (
                (self._value_nodes, "-"),
                (self._value_groups, "-"),
                (self._value_rules, "-"),
            ):
                label.setText(value)
            self._detail_source.set_value("-")
            self._detail_updated.set_value("-")
            self._detail_size.set_value("-")
            self._detail_note.set_value("-")
            self._detail_note.setVisible(False)
            self._details.setText(tr("No profile selected."))
            self._rule_hint.setText("")
            self._activate_button.setEnabled(False)
            self._refresh_button.setEnabled(False)
            self._delete_button.setEnabled(False)
            self._rename_button.setEnabled(False)
            return
        active = profile.id == self._services.profiles.active_id
        self._detail_name.setText(profile.name)
        kind_text = tr(profile.kind.label) + (f" · {tr('Active')}" if active else "")
        self._detail_kind.setText(kind_text)
        self._value_nodes.setText(str(profile.proxy_count))
        self._value_groups.setText(str(profile.group_count))
        self._value_rules.setText(str(profile.rule_count))
        source = redact_url(profile.url) if profile.url else tr("Local file")
        self._detail_source.set_value(source)
        self._detail_updated.set_value(_when(profile.updated_at))
        self._detail_size.set_value(f"{profile.size / 1024:.1f} KB")
        self._detail_note.set_value(profile.note or "-")
        self._detail_note.setVisible(bool(profile.note))
        self._details.setText("")
        self._refresh_rule_hint(profile)
        self._activate_button.setEnabled(not active)
        self._refresh_button.setEnabled(profile.kind is ProfileKind.SUBSCRIPTION)
        self._delete_button.setEnabled(True)
        self._rename_button.setEnabled(True)

    def _refresh_rule_hint(self, profile: Profile) -> None:
        """Show the cached rule result, or run the checker off the UI thread."""
        cached = self._rule_cache.get(profile.id)
        if cached is not None and cached[0] == profile.updated_at:
            self._show_rule(cached[1])
            return

        self._rule_generation += 1
        token = self._rule_generation
        self._rule_hint.setText(tr("Rule check: checking…"))
        self._rule_hint.setToolTip("")
        runner = getattr(self._services, "runner", None)
        if runner is None or not hasattr(runner, "submit"):
            result = self._describe_rules(profile)
            self._rule_cache[profile.id] = (profile.updated_at, result)
            self._show_rule(result)
            return

        def done(text: object) -> None:
            if token != self._rule_generation or self._selected_id != profile.id:
                return
            result = str(text)
            self._rule_cache[profile.id] = (profile.updated_at, result)
            self._show_rule(result)

        def failed(message: str) -> None:
            if token != self._rule_generation or self._selected_id != profile.id:
                return
            self._show_rule(f"Rule check unavailable: {message}")

        runner.submit(
            self._describe_rules,
            args=(profile,),
            on_success=done,
            on_error=failed,
        )

    def _show_rule(self, text: str) -> None:
        self._rule_hint.setText(text.splitlines()[0] if text else "")
        self._rule_hint.setToolTip(text)

    def _describe_rules(self, profile: Profile) -> str:
        """Run the rule checker on the stored file, so problems show before Connect."""
        try:
            data = load_yaml_file(self._services.profiles.profile_path(profile.id))
        except Exception as exc:  # noqa: BLE001 - display only
            return f"Rule check unavailable: {exc}"
        analysis = analyze_rules(data)
        if analysis.total == 0:
            summary = tr("No routing rules.")
        else:
            parts = [tr("{count} rules").format(count=f"{analysis.total:,}")]
            if analysis.final_match:
                parts.append(tr("final {policy}").format(policy=analysis.final_match))
            if analysis.errors:
                parts.append(tr("{count} errors").format(count=len(analysis.errors)))
            if analysis.warnings:
                parts.append(tr("{count} warnings").format(count=len(analysis.warnings)))
            summary = " · ".join(parts)
        head = tr("Rule check: {summary}").format(summary=summary)
        if not analysis.issues:
            return head
        problems = analysis.messages(limit=3)
        more = len(analysis.issues) - len(problems)
        text = head + "\n" + "\n".join(problems)
        if more > 0:
            text += f"\n(+{more} more, see Logs after connecting)"
        return text

    # -- subscription updates ---------------------------------------------
    def _update_all(self) -> None:
        if not self._services.updates.update_all(force=True):
            self._details.setText(
                "Nothing to update (no subscription profiles), or an update is already running."
            )

    def _on_update_started(self) -> None:
        self._update_all_button.setEnabled(False)
        self._update_all_button.setText("Updating…")
        self._details.setText("Updating subscriptions…")

    def _on_update_finished(self, updated: int, failed: int) -> None:
        self._update_all_button.setEnabled(True)
        self._update_all_button.setText("Update all")
        self._details.setText(f"Subscription update finished: {updated} updated, {failed} failed.")

    def _on_update_failed(self, name: str, message: str) -> None:
        self._details.setText(f"Update failed for {name}: {message}")

    def _on_active_updated(self, profile: object) -> None:
        name = getattr(profile, "name", "the active profile")
        if self._services.connection.is_connected:
            self._details.setText(
                f"{name} was updated. Disconnect and connect again to apply the new configuration."
            )

    # -- actions -----------------------------------------------------------
    def _import_file(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(
            self, "Import a Mihomo profile", "", "YAML files (*.yaml *.yml);;All files (*)"
        )
        if not path:
            return
        self._import_button.setEnabled(False)
        self._services.runner.submit(
            self._services.profiles.import_file,
            args=(Path(path),),
            on_success=lambda profile: self._after_import(profile),
            on_error=self._show_error,
            on_finished=lambda: self._import_button.setEnabled(True),
        )

    def _import_qr(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(
            self,
            "Import a QR code",
            "",
            "Images (*.png *.jpg *.jpeg *.bmp *.webp);;All files (*)",
        )
        if not path:
            return
        self._qr_button.setEnabled(False)

        def work() -> tuple[str, str]:
            text = qr.decode_image(Path(path))
            return qr.classify(text)

        def decoded(result: object) -> None:
            kind, payload = result  # type: ignore[misc]
            if kind == "url":
                self._services.runner.submit(
                    self._services.profiles.import_subscription,
                    args=(payload,),
                    on_success=self._after_import,
                    on_error=self._show_error,
                    on_finished=lambda: self._qr_button.setEnabled(True),
                )
            else:
                self._services.runner.submit(
                    self._services.profiles.import_text,
                    kwargs={"text": payload, "name": "QR import"},
                    on_success=self._after_import,
                    on_error=self._show_error,
                    on_finished=lambda: self._qr_button.setEnabled(True),
                )

        def failed(message: str) -> None:
            self._qr_button.setEnabled(True)
            self._show_error(message)

        self._services.runner.submit(work, on_success=decoded, on_error=failed)

    def _add_subscription(self) -> None:
        url, ok = QInputDialog.getText(
            self, "Add subscription", "Subscription URL (http:// or https://):"
        )
        if not ok or not url.strip():
            return
        self._subscribe_button.setEnabled(False)
        self._services.runner.submit(
            self._services.profiles.import_subscription,
            args=(url.strip(),),
            on_success=lambda profile: self._after_import(profile),
            on_error=self._show_error,
            on_finished=lambda: self._subscribe_button.setEnabled(True),
        )

    def _after_import(self, profile: object) -> None:
        if isinstance(profile, Profile):
            self._details.setText(f"Imported <b>{profile.name}</b>.")
            self._reload()
            self._select_profile(profile.id)

    def _activate_profile(self, profile_id: str) -> None:
        self._select_profile(profile_id)
        self._activate()

    def _rename(self) -> None:
        profile = self._selected_profile()
        if profile is None:
            return
        name, accepted = QInputDialog.getText(
            self,
            tr("Rename profile"),
            tr("Profile name:"),
            text=profile.name,
        )
        if not accepted:
            return
        try:
            self._services.profiles.rename(profile.id, name)
        except Exception as exc:  # noqa: BLE001 - show validation errors inline
            QMessageBox.warning(self, tr("Rename profile"), str(exc))

    def _activate(self) -> None:
        profile = self._selected_profile()
        if profile is None:
            return
        if self._services.connection.state in (
            ConnectionState.CONNECTED,
            ConnectionState.STARTING,
        ):
            QMessageBox.information(
                self,
                "Disconnect first",
                "Disconnect before switching profiles so the running core is not reloaded mid-session.",
            )
            return
        try:
            self._services.profiles.set_active(profile.id)
            self._services.settings.update(last_profile_id=profile.id)
        except Exception as exc:  # noqa: BLE001
            self._show_error(str(exc))
            return
        self._details.setText(f"<b>{profile.name}</b> is now the active profile.")

    def _refresh(self) -> None:
        profile = self._selected_profile()
        if profile is None:
            return
        self._refresh_button.setEnabled(False)
        self._services.runner.submit(
            self._services.profiles.refresh,
            args=(profile.id,),
            on_success=lambda p: self._details.setText(
                f"Updated <b>{p.name}</b>. The previous file was kept as previous.yaml."
            ),
            on_error=self._show_error,
            on_finished=lambda: self._refresh_button.setEnabled(True),
        )

    def _delete(self) -> None:
        profile = self._selected_profile()
        if profile is None:
            return
        confirm = QMessageBox.question(
            self,
            "Delete profile",
            f"Delete '{profile.name}'? The imported file will be removed from this app.",
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        self._services.profiles.delete(profile.id)
        self._selected_id = ""
        self._reload()

    def _show_error(self, message: str) -> None:
        QMessageBox.warning(self, "Profile error", message)

    def _on_state(self, state: ConnectionState) -> None:
        busy = state in (ConnectionState.CONNECTED, ConnectionState.STARTING)
        self._activate_button.setEnabled(busy is False and self._selected_profile() is not None)


def _when(timestamp: float) -> str:
    if not timestamp:
        return "never"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(timestamp))
