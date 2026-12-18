"""Settings: grouped cards for appearance, network, downloads, core and about."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from mihomo_lite import __app_name__, __version__
from mihomo_lite.core.services import Services
from mihomo_lite.i18n import tr
from mihomo_lite.system import startup, wintun
from mihomo_lite.ui import tokens
from mihomo_lite.ui.components.panel import GlassButton, GlassPanel
from mihomo_lite.ui.navigation import BrandMark
from mihomo_lite.ui.widgets.controls import Combo
from mihomo_lite.ui.widgets.elided import ElidedLabel
from mihomo_lite.ui.widgets.smooth_scroll import enable_smooth_scroll
from mihomo_lite.ui.widgets.toggle import ToggleSwitch

PROJECT_URL = "https://github.com/2778277877778/mihomo-lite"


class SettingsRow(QWidget):
    """A settings row that behaves like a sidebar item.

    Clicking anywhere on the row — title, description or empty space — drives
    the control on the right, with the same hover/pressed highlight as the
    navigation rail.  Hits on the control itself stay native so toggles, combo
    popups and text fields keep their own keyboard behaviour.
    """

    activated = Signal()
    _RADIUS = 12.0

    def __init__(
        self,
        control: QWidget | None = None,
        parent: QWidget | None = None,
        *,
        target: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._control = control
        self._target = target if target is not None else control
        self._hover = False
        self._pressed = False
        self.setObjectName("SettingsRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if control is not None:
            control.installEventFilter(self)
        self._sync_cursor()

    # -- state -------------------------------------------------------------
    def _actionable(self) -> bool:
        target = self._target
        if target is None:
            return False
        return bool(target.isEnabled())

    def _sync_cursor(self) -> None:
        self.setCursor(
            Qt.CursorShape.PointingHandCursor if self._actionable() else Qt.CursorShape.ArrowCursor
        )

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt naming
        if obj is self._control and event.type() == QEvent.Type.EnabledChange:
            self._sync_cursor()
            if not self._actionable():
                self._pressed = False
                self._hover = False
            self.update()
        return super().eventFilter(obj, event)

    def enterEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self._hover = False
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if event.button() == Qt.MouseButton.LeftButton and self._actionable():
            self._pressed = True
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if event.button() == Qt.MouseButton.LeftButton and self._pressed:
            was_pressed = self._pressed
            self._pressed = False
            self.update()
            if was_pressed and self.rect().contains(event.position().toPoint()) and self._actionable():
                self._activate()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _activate(self) -> None:
        target = self._target
        if target is None or not target.isEnabled():
            return
        if isinstance(target, ToggleSwitch):
            target.click()
        elif isinstance(target, QComboBox):
            target.setFocus(Qt.FocusReason.MouseFocusReason)
            target.showPopup()
        else:
            target.setFocus(Qt.FocusReason.MouseFocusReason)
        self.activated.emit()

    # -- painting ----------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if not (self._hover or self._pressed):
            return
        theme = tokens.active_theme()
        dark = theme != "light"
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(0, 1, -1, -1)
        if self._pressed:
            fill = QColor(255, 255, 255, 22) if dark else tokens.with_alpha(tokens.color(theme, "text"), 22)
            border = QColor(255, 255, 255, 34) if dark else tokens.with_alpha(tokens.color(theme, "accent"), 46)
            painter.setPen(QPen(border, 1.0))
        else:
            fill = QColor(255, 255, 255, 12) if dark else tokens.with_alpha(tokens.color(theme, "text"), 12)
            painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawRoundedRect(QRectF(rect), self._RADIUS, self._RADIUS)
        painter.end()


class SettingsPage(QWidget):
    theme_changed = Signal(str)
    download_progress = Signal(int, int)
    open_downloads_requested = Signal()

    def __init__(self, services: Services, parent=None) -> None:
        super().__init__(parent)
        self._services = services
        self._build()
        self._load_values()
        self.download_progress.connect(self._on_progress)

    # -- construction ------------------------------------------------------
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        enable_smooth_scroll(scroll)
        outer.addWidget(scroll, 1)

        body = QWidget()
        scroll.setWidget(body)
        root = QVBoxLayout(body)
        root.setContentsMargins(26, 10, 26, 18)
        root.setSpacing(12)

        titles = QVBoxLayout()
        titles.setSpacing(3)
        title = QLabel("Settings")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Appearance, network, downloads and the Mihomo core. Changes are saved locally.")
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        titles.addWidget(title)
        titles.addWidget(subtitle)
        root.addLayout(titles)

        root.addWidget(self._build_appearance_card())
        root.addWidget(self._build_network_card())
        root.addWidget(self._build_downloads_card())
        root.addWidget(self._build_core_card())
        root.addWidget(self._build_about_card())
        root.addStretch(1)

        # Sticky action bar -------------------------------------------------
        footer = QFrame()
        footer.setObjectName("SettingsFooter")
        bar = QHBoxLayout(footer)
        bar.setContentsMargins(26, 8, 26, 12)
        bar.setSpacing(8)
        self._status = QLabel("")
        self._status.setObjectName("Hint")
        self._status.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        bar.addWidget(self._status, 1)
        open_folder = GlassButton("Open data folder", variant="secondary")
        open_folder.clicked.connect(self._open_data_folder)
        bar.addWidget(open_folder, 0)
        self._save_button = GlassButton("Save settings", variant="primary")
        self._save_button.clicked.connect(self._save)
        bar.addWidget(self._save_button, 0)
        outer.addWidget(footer)

    def _section(self, title: str, subtitle: str = "") -> tuple[GlassPanel, QVBoxLayout]:
        card = GlassPanel(
            self,
            tone="panel",
            radius=22,
            padding=(22, 16, 22, 16),
            shadow=True,
            object_name="SettingsCard",
        )
        layout = card.layout()
        layout.setSpacing(8)
        heading = QLabel(title)
        heading.setObjectName("SectionTitle")
        layout.addWidget(heading)
        if subtitle:
            hint = QLabel(subtitle)
            hint.setObjectName("Hint")
            hint.setWordWrap(True)
            layout.addWidget(hint)
        return card, layout

    def _divider(self) -> QFrame:
        line = QFrame()
        line.setObjectName("RowDivider")
        line.setFixedHeight(1)
        return line

    def _toggle(self) -> ToggleSwitch:
        return ToggleSwitch(width=50, height=28)

    def _add_row(
        self,
        layout: QVBoxLayout,
        title: str,
        description: str,
        control: QWidget,
        *,
        divider: bool = True,
        target: QWidget | None = None,
    ) -> SettingsRow:
        row = SettingsRow(control, target=target)
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(10, 5, 10, 5)
        row_layout.setSpacing(14)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        label = QLabel(title)
        label.setObjectName("RowTitle")
        label.setWordWrap(True)
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        texts.addWidget(label)
        if description:
            desc = QLabel(description)
            desc.setObjectName("Hint")
            desc.setWordWrap(True)
            desc.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            texts.addWidget(desc)
        row_layout.addLayout(texts, 1)
        row_layout.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(row)
        if divider:
            layout.addWidget(self._divider())
        return row

    def _build_appearance_card(self) -> QWidget:
        card, layout = self._section("Appearance & startup", "How the window looks, moves and starts.")
        self._theme = Combo()
        self._theme.setMinimumWidth(150)
        self._theme.addItem("Dark", "dark")
        self._theme.addItem("Light", "light")
        self._theme.setToolTip(tr("Theme is applied when you save."))
        self._add_row(layout, "Theme", "Deep glass for low light, pearl glass for daylight. Applied on save.", self._theme)

        self._reduce_motion = self._toggle()
        self._add_row(
            layout,
            "Reduce motion",
            "Pause the ambient light, chart morphs and page transitions.",
            self._reduce_motion,
        )

        self._language = Combo()
        self._language.setMinimumWidth(150)
        self._language.addItem("English", "en")
        self._language.addItem("中文", "zh")
        self._add_row(layout, "Language", "Interface language. A restart applies the change.", self._language)

        self._invert_scroll = self._toggle()
        self._add_row(
            layout,
            "Invert scroll direction",
            "Move lists and pages opposite to the wheel, like natural trackpad scrolling.",
            self._invert_scroll,
        )

        self._autostart = self._toggle()
        self._add_row(layout, "Start with Windows", "Launch Mihomo Lite automatically when you sign in.", self._autostart)

        self._start_minimized = self._toggle()
        self._add_row(
            layout,
            "Start minimised",
            "Open straight to the tray. Use this with Start with Windows for a quiet boot.",
            self._start_minimized,
        )

        self._start_connected = self._toggle()
        self._add_row(layout, "Connect on launch", "Start the core and apply the proxy as soon as the app opens.", self._start_connected)

        self._close_to_tray = self._toggle()
        self._add_row(
            layout,
            "Close to the tray",
            "Closing the window keeps the connection alive. Quit from the tray menu.",
            self._close_to_tray,
        )

        self._minimize_to_tray = self._toggle()
        self._add_row(
            layout,
            "Minimise to the tray",
            "Minimising hides the window instead of keeping a taskbar button.",
            self._minimize_to_tray,
            divider=False,
        )
        return card

    def _build_network_card(self) -> QWidget:
        card, layout = self._section(
            "Network & proxy",
            "Only localhost is exposed. Ports set to 0 pick a free high port on every start.",
        )
        self._system_proxy = self._toggle()
        self._add_row(
            layout,
            "Windows system proxy",
            "Point the system proxy at the local core while connected; restored on disconnect.",
            self._system_proxy,
        )

        self._tun_enabled = self._toggle()
        self._add_row(
            layout,
            "TUN mode",
            "Capture all traffic through a virtual adapter. Requires administrator rights.",
            self._tun_enabled,
        )

        self._tun_stack = Combo()
        for label, value in (("Mixed", "mixed"), ("System", "system"), ("gVisor", "gvisor")):
            self._tun_stack.addItem(label, value)
        self._add_row(
            layout,
            "TUN stack",
            "Choose how TUN routes packets: mixed, system or gVisor.",
            self._tun_stack,
        )

        self._tun_dns = self._toggle()
        self._add_row(
            layout,
            "Hijack DNS in TUN mode",
            "Send DNS queries through the core while TUN is active.",
            self._tun_dns,
        )

        self._wintun_hint = ElidedLabel("")
        self._wintun_hint.setObjectName("Hint")
        self._wintun_button = GlassButton("Download wintun", variant="secondary")
        self._wintun_button.clicked.connect(self._download_wintun)
        wintun_row = QWidget()
        wintun_layout = QHBoxLayout(wintun_row)
        wintun_layout.setContentsMargins(10, 4, 10, 8)
        wintun_layout.setSpacing(10)
        wintun_layout.addWidget(self._wintun_hint, 1)
        wintun_layout.addWidget(self._wintun_button)
        layout.addWidget(wintun_row)
        layout.addWidget(self._divider())

        self._mixed_port = QSpinBox()
        self._mixed_port.setRange(0, 65535)
        self._mixed_port.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus)
        self._mixed_port.setMinimumHeight(34)
        self._mixed_port.setSpecialValueText(tr("Automatic"))
        self._add_row(
            layout,
            "Mixed port",
            "0 picks a free high port automatically on every start.",
            self._mixed_port,
        )
        self._api_port = QSpinBox()
        self._api_port.setRange(0, 65535)
        self._api_port.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus)
        self._api_port.setMinimumHeight(34)
        self._api_port.setSpecialValueText(tr("Automatic"))
        self._add_row(
            layout,
            "API port",
            "Local controller port. 0 also picks a free high port.",
            self._api_port,
        )
        self._bypass = QLineEdit()
        self._bypass.setPlaceholderText("localhost;127.*;<local>")
        self._add_row(
            layout,
            "Bypass list",
            "Hosts and networks that bypass the proxy.",
            self._bypass,
            divider=False,
        )
        return card

    def _build_downloads_card(self) -> QWidget:
        card, layout = self._section(
            "Downloads",
            "Optional parallel downloads through the Mihomo core. Both options are off by default.",
        )
        self._download_multithreaded = self._toggle()
        self._download_multithreaded.toggled.connect(self._sync_download_controls)
        self._add_row(
            layout,
            "Multi-threaded download",
            "Split one file into parallel segments inside a single node.",
            self._download_multithreaded,
        )

        self._download_multi_node = self._toggle()
        self._add_row(
            layout,
            "Multi-node parallel",
            "Segments use different nodes through dedicated loopback ports.",
            self._download_multi_node,
        )
        self._download_dependency_hint = QLabel(tr("Requires multi-threaded download. Turn that on first."))
        self._download_dependency_hint.setObjectName("Hint")
        self._download_dependency_hint.setWordWrap(True)
        layout.addWidget(self._download_dependency_hint)

        self._download_threads = Combo()
        self._download_threads.addItem("Auto (4–16)", 0)
        for count in range(4, 17):
            self._download_threads.addItem(str(count), count)
        self._add_row(
            layout,
            "Threads",
            "Parallel connections per download. Automatic picks a sensible count up to 16.",
            self._download_threads,
            divider=False,
        )
        details = QWidget()
        details_layout = QVBoxLayout(details)
        details_layout.setContentsMargins(10, 4, 10, 0)
        details_layout.setSpacing(2)
        self._download_selected = QLabel("Selected nodes: 0")
        self._download_selected.setObjectName("FieldLabel")
        details_layout.addWidget(self._download_selected)
        nodes_hint = QLabel("Choose nodes on the Downloads page.")
        nodes_hint.setObjectName("Hint")
        nodes_hint.setWordWrap(True)
        details_layout.addWidget(nodes_hint)
        layout.addWidget(details)

        start_hint = QLabel(
            "These switches only enable the optimizer. Enter the URL and start the download on the Downloads page."
        )
        start_hint.setObjectName("Hint")
        start_hint.setWordWrap(True)
        layout.addWidget(start_hint)
        self._open_downloads_button = GlassButton("Open Downloads page", variant="secondary")
        self._open_downloads_button.clicked.connect(self.open_downloads_requested.emit)
        layout.addWidget(self._open_downloads_button, 0, Qt.AlignmentFlag.AlignLeft)
        return card

    def _sync_download_controls(self, _checked: bool | None = None) -> None:
        multithreaded = self._download_multithreaded.isChecked()
        if not multithreaded and self._download_multi_node.isChecked():
            self._download_multi_node.setChecked(False)
        self._download_multi_node.setEnabled(multithreaded)
        self._download_threads.setEnabled(multithreaded)
        self._download_dependency_hint.setVisible(not multithreaded)

    def _update_selected_nodes(self) -> None:
        count = len(self._services.settings.current.download_nodes)
        self._download_selected.setText(tr("Selected nodes: {count}").format(count=count))

    def _build_core_card(self) -> QWidget:
        card, layout = self._section(
            "Mihomo core",
            "A verified core ships with the app. Point it at another mihomo.exe, or download a newer official build.",
        )
        self._core_path = QLineEdit()
        self._core_path.setPlaceholderText("Automatic (app data or next to the executable)")
        browse = GlassButton("Browse…", variant="secondary")
        browse.clicked.connect(self._browse_core)
        path_row_widget = QWidget()
        path_row = QHBoxLayout(path_row_widget)
        path_row.setContentsMargins(0, 0, 0, 0)
        path_row.setSpacing(8)
        path_row.addWidget(self._core_path, 1)
        path_row.addWidget(browse)
        self._add_row(
            layout,
            "Core path",
            "Leave empty to use the bundled core, or choose another mihomo.exe.",
            path_row_widget,
            target=self._core_path,
            divider=False,
        )
        layout.addSpacing(4)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self._download_button = GlassButton("Download core (≈22 MB)", variant="secondary")
        self._download_button.clicked.connect(self._download_core)
        self._verify_button = GlassButton("Verify core", variant="secondary")
        self._verify_button.clicked.connect(self._verify_core)
        self._remove_button = GlassButton("Remove downloaded core", variant="secondary")
        self._remove_button.clicked.connect(self._remove_downloaded_core)
        self._force_stop_button = GlassButton("Force stop core", variant="danger")
        self._force_stop_button.clicked.connect(self._force_stop_core)
        buttons.addWidget(self._download_button)
        buttons.addWidget(self._verify_button)
        buttons.addStretch(1)
        buttons.addWidget(self._remove_button)
        buttons.addWidget(self._force_stop_button)
        layout.addLayout(buttons)

        self._progress = QProgressBar()
        self._progress.setVisible(False)
        self._progress.setRange(0, 100)
        layout.addWidget(self._progress)

        self._core_hint = QLabel("")
        self._core_hint.setObjectName("Hint")
        self._core_hint.setWordWrap(True)
        layout.addWidget(self._core_hint)
        return card

    def _build_about_card(self) -> QWidget:
        card, layout = self._section("About", "")
        layout.setSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(14)
        row.addWidget(BrandMark(44), 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(3)
        name_row = QHBoxLayout()
        name_row.setSpacing(8)
        name = QLabel(__app_name__)
        name.setObjectName("AboutName")
        name_row.addWidget(name)
        version = QLabel(f"v{__version__}")
        version.setObjectName("ProfileBadge")
        name_row.addWidget(version)
        name_row.addStretch(1)
        texts.addLayout(name_row)
        blurb = QLabel(
            "A lightweight desktop client for the Mihomo proxy core. "
            "Local-only controller, system proxy restored on exit, and no telemetry."
        )
        blurb.setObjectName("Hint")
        blurb.setWordWrap(True)
        texts.addWidget(blurb)
        row.addLayout(texts, 1)
        layout.addLayout(row)
        links = QHBoxLayout()
        links.setSpacing(8)
        github = GlassButton("Project on GitHub", variant="ghost")
        github.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(PROJECT_URL)))
        links.addWidget(github)
        links.addStretch(1)
        layout.addLayout(links)
        return card

    # -- data --------------------------------------------------------------
    def _load_values(self) -> None:
        settings = self._services.settings.current
        self._core_path.setText(settings.core_path)
        self._system_proxy.setChecked(settings.system_proxy)
        self._tun_enabled.setChecked(settings.tun_enabled)
        index = self._tun_stack.findData(settings.tun_stack)
        self._tun_stack.setCurrentIndex(max(0, index))
        self._tun_dns.setChecked(settings.tun_dns_hijack)
        self._start_connected.setChecked(settings.start_connected)
        self._invert_scroll.setChecked(settings.invert_scroll)
        self._reduce_motion.setChecked(bool(getattr(settings, "reduce_motion", False)))
        self._start_minimized.setChecked(settings.start_minimized)
        self._auto_update = getattr(self, "_auto_update", None)
        self._update_interval = getattr(self, "_update_interval", None)
        self._bypass.setText(settings.bypass)
        self._mixed_port.setValue(settings.mixed_port)
        self._api_port.setValue(settings.api_port)
        self._autostart.setChecked(startup.is_enabled())
        self._close_to_tray.setChecked(settings.close_to_tray)
        self._minimize_to_tray.setChecked(settings.minimize_to_tray)
        index = self._theme.findData(settings.theme)
        self._theme.setCurrentIndex(max(0, index))
        index = self._log_level.findData(settings.log_level) if hasattr(self, "_log_level") else -1
        if hasattr(self, "_log_level"):
            self._log_level.setCurrentIndex(max(0, index))
        index = self._language.findData(settings.language)
        self._language.setCurrentIndex(max(0, index))
        self._download_multithreaded.setChecked(settings.download_multithreaded)
        self._download_multi_node.setChecked(settings.download_multi_node)
        index = self._download_threads.findData(settings.download_threads)
        self._download_threads.setCurrentIndex(max(0, index))
        self._update_selected_nodes()
        self._sync_download_controls()
        self._refresh_core_status_async()

    def _refresh_core_status_async(self) -> None:
        """Inspect the core and wintun without blocking the Settings page."""
        self._remove_button.setEnabled(self._services.core.downloaded_path().exists())
        self._core_hint.setText(tr("Checking the core…"))
        self._wintun_hint.setText(tr("Checking wintun…"))
        runner = getattr(self._services, "runner", None)
        if runner is None or not hasattr(runner, "submit"):
            self._update_core_hint()
            self._update_wintun_hint()
            return

        def work():
            info = self._services.core.ensure()
            return info, wintun.locate(info.path)

        def done(result: object) -> None:
            info, found = result  # type: ignore[misc]
            self._core_hint.setText(
                f"Core: {getattr(info, 'version', '')} "
                f"({getattr(info, 'source', '')}) at {getattr(info, 'path', '')}"
            )
            if found is None:
                self._wintun_hint.setText(tr("wintun.dll not installed (required for TUN)"))
                self._wintun_button.setEnabled(True)
            else:
                self._wintun_hint.setText(f"wintun.dll ready in {found.parent}")
                self._wintun_button.setEnabled(False)

        def failed(message: str) -> None:
            self._core_hint.setText(f"Core: not ready - {message}")
            self._wintun_hint.setText("wintun.dll: core not ready")
            self._wintun_button.setEnabled(False)

        runner.submit(work, on_success=done, on_error=failed)

    def _update_core_hint(self) -> None:
        downloaded = self._services.core.downloaded_path().exists()
        self._remove_button.setEnabled(downloaded)
        try:
            info = self._services.core.ensure()
        except Exception as exc:  # noqa: BLE001 - hint only
            self._core_hint.setText(f"Core: not ready - {exc}")
        else:
            self._core_hint.setText(f"Core: {info.version} ({info.source}) at {info.path}")

    def _update_wintun_hint(self) -> None:
        try:
            info = self._services.core.ensure()
            found = wintun.locate(info.path)
        except Exception:  # noqa: BLE001 - hint only
            self._wintun_hint.setText("wintun.dll: core not ready")
            self._wintun_button.setEnabled(False)
            return
        if found is None:
            self._wintun_hint.setText(tr("wintun.dll not installed (required for TUN)"))
            self._wintun_button.setEnabled(True)
        else:
            self._wintun_hint.setText(f"wintun.dll ready in {found.parent}")
            self._wintun_button.setEnabled(False)

    def _force_stop_core(self) -> None:
        answer = QMessageBox.question(
            self,
            "Force stop the core",
            "Kill the Mihomo core process immediately and restore the system proxy?",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._services.connection.force_stop()

    def _download_wintun(self) -> None:
        self._wintun_button.setEnabled(False)
        self._wintun_hint.setText("Downloading wintun…")

        def _progress(done: int, total: int) -> None:
            self.download_progress.emit(done, total)

        def _install() -> str:
            info = self._services.core.ensure()
            return str(wintun.install(info.path, progress=_progress))

        def _done(path: object) -> None:
            self._wintun_hint.setText(f"wintun.dll installed at {path}")
            self._status.setText("wintun installed. TUN mode is ready to use.")
            self._update_wintun_hint()

        def _failed(message: str) -> None:
            self._wintun_hint.setText(f"wintun: {message}")
            self._wintun_button.setEnabled(True)
            QMessageBox.warning(self, "wintun", message)

        self._services.runner.submit(_install, on_success=_done, on_error=_failed)

    def _remove_downloaded_core(self) -> None:
        self._services.core.remove_installed()
        self._update_core_hint()
        self._status.setText("Removed the downloaded core; the bundled one is used again.")

    def _save(self) -> None:
        autostart_ok = True
        try:
            startup.set_enabled(self._autostart.isChecked())
        except Exception as exc:  # noqa: BLE001
            autostart_ok = False
            QMessageBox.warning(self, "Autostart", str(exc))

        previous = self._services.settings.current
        previous_language = previous.language
        multithreaded = self._download_multithreaded.isChecked()
        multi_node = self._download_multi_node.isChecked() and multithreaded
        threads = int(self._download_threads.currentData() or 0)
        download_changed = (
            previous.download_multithreaded != multithreaded
            or previous.download_multi_node != multi_node
            or previous.download_threads != threads
        )
        changes = dict(
            language=self._language.currentData(),
            core_path=self._core_path.text().strip(),
            system_proxy=self._system_proxy.isChecked(),
            tun_enabled=self._tun_enabled.isChecked(),
            tun_stack=self._tun_stack.currentData(),
            tun_dns_hijack=self._tun_dns.isChecked(),
            start_connected=self._start_connected.isChecked(),
            start_minimized=self._start_minimized.isChecked(),
            invert_scroll=self._invert_scroll.isChecked(),
            reduce_motion=self._reduce_motion.isChecked(),
            bypass=self._bypass.text().strip(),
            mixed_port=self._mixed_port.value(),
            api_port=self._api_port.value(),
            autostart=self._autostart.isChecked(),
            close_to_tray=self._close_to_tray.isChecked(),
            minimize_to_tray=self._minimize_to_tray.isChecked(),
            theme=self._theme.currentData(),
            download_multithreaded=multithreaded,
            download_multi_node=multi_node,
            download_threads=threads,
            download_nodes=list(previous.download_nodes),
        )
        if hasattr(self, "_auto_update") and self._auto_update is not None:
            changes["auto_update_profiles"] = self._auto_update.isChecked()
            changes["auto_update_interval_hours"] = self._update_interval.currentData()
        if hasattr(self, "_log_level"):
            changes["log_level"] = self._log_level.currentData()
        settings = self._services.settings.update(**changes)
        if settings.language != previous_language:
            QMessageBox.information(
                self,
                "Language",
                "Language changed. Restart Mihomo Lite to apply it."
                if settings.language == "en"
                else "语言已更改，重启 Mihomo Lite 后生效。",
            )
        self.theme_changed.emit(settings.theme)
        from mihomo_lite.ui.widgets.smooth_scroll import set_scroll_inverted

        set_scroll_inverted(settings.invert_scroll)
        # Re-check the core in the background: core.ensure() runs '<core> -v'
        # and must never block the event loop from a Save handler.
        self._refresh_core_status_async()
        self._update_selected_nodes()
        self._sync_download_controls()
        download_note = ""
        if download_changed:
            applied = bool(
                self._services.connection.is_connected
                and self._services.connection.reload_download_config()
            )
            download_note = " " + (
                tr("Download settings applied.")
                if applied
                else tr("Reconnect to apply the download settings.")
            )
        self._status.setText(
            "Saved."
            + ("" if autostart_ok else " Autostart could not be updated.")
            + " Port changes apply on the next connect."
            + download_note
        )

    # -- core management ---------------------------------------------------
    def _browse_core(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(
            self, "Select mihomo.exe", "", "Executable (*.exe);;All files (*)"
        )
        if not path:
            return
        self._core_path.setText(path)
        self._verify_core()

    def _set_core_hint_state(self, state: str) -> None:
        self._core_hint.setProperty("state", state)
        self._core_hint.style().unpolish(self._core_hint)
        self._core_hint.style().polish(self._core_hint)

    def _verify_core(self) -> None:
        self._verify_button.setEnabled(False)
        self._set_core_hint_state("")
        self._core_hint.setText(tr("Verifying…"))

        def _done(info: object) -> None:
            version = str(getattr(info, "version", "?"))
            path = str(getattr(info, "path", ""))
            self._core_hint.setText(
                tr("Core verified: {version} at {path}").format(version=version, path=path)
            )
            self._set_core_hint_state("success")
            self._status.setText(tr("Core verified successfully."))
            self._verify_button.setEnabled(True)
            QMessageBox.information(
                self,
                tr("Core verified"),
                f"{tr('The Mihomo core is usable.')}\n\n"
                f"{tr('Version')}: {version}\n{tr('Path')}: {path}",
            )

        def _failed(message: str) -> None:
            self._set_core_hint_state("error")
            self._core_hint.setText(tr("Core not usable: {error}").format(error=message))
            self._verify_button.setEnabled(True)

        self._services.runner.submit(self._services.core.ensure, on_success=_done, on_error=_failed)

    def _download_core(self) -> None:
        self._download_button.setEnabled(False)
        self._progress.setVisible(True)
        self._progress.setValue(0)
        self._set_core_hint_state("")
        self._core_hint.setText(tr("Downloading the Mihomo core…"))

        def _progress(done: int, total: int) -> None:
            self.download_progress.emit(done, total)

        def _done(info: object) -> None:
            self._download_button.setEnabled(True)
            self._progress.setVisible(False)
            self._set_core_hint_state("success")
            self._core_hint.setText(
                f"Core {getattr(info, 'version', '')} installed at {getattr(info, 'path', '')}"
            )
            self._remove_button.setEnabled(True)

        def _failed(message: str) -> None:
            self._download_button.setEnabled(True)
            self._progress.setVisible(False)
            self._core_hint.setText(f"Download failed: {message}")
            QMessageBox.warning(self, "Download failed", message)

        self._services.runner.submit(
            self._services.core.download,
            kwargs={"progress": _progress},
            on_success=_done,
            on_error=_failed,
        )

    def _on_progress(self, done: int, total: int) -> None:
        if total > 0:
            self._progress.setRange(0, 100)
            self._progress.setValue(int(done * 100 / total))
        else:
            self._progress.setRange(0, 0)
            self._core_hint.setText(f"Downloading… {done / 1024 / 1024:.1f} MB")

    def _open_data_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._services.paths.root)))
