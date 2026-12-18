"""Frameless, rounded main window with a glass sidebar and a custom title bar."""

from __future__ import annotations

import logging
import math
import os
import sys
from ctypes import wintypes

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QCloseEvent,
    QColor,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from mihomo_lite import __app_name__, i18n
from mihomo_lite.core.services import Services
from mihomo_lite.i18n import tr
from mihomo_lite.models.app_state import ConnectionState
from mihomo_lite.system import elevation
from mihomo_lite.ui import glass, motion, tokens
from mihomo_lite.ui.components.transition import TransitionContainer
from mihomo_lite.ui.dashboard import DashboardPage
from mihomo_lite.ui.download_page import DownloadPage
from mihomo_lite.ui.icon import app_icon
from mihomo_lite.ui.interaction import install_button_keyboard_filter, polish_button_cursors
from mihomo_lite.ui.logs_page import LogsPage
from mihomo_lite.ui.navigation import NAV_ENTRIES, Sidebar
from mihomo_lite.ui.profile_page import ProfilePage
from mihomo_lite.ui.proxy_page import ProxyPage
from mihomo_lite.ui.rules_page import RulesPage
from mihomo_lite.ui.settings_page import SettingsPage
from mihomo_lite.ui.theme_provider import ThemeProvider
from mihomo_lite.ui.traffic_page import TrafficPage
from mihomo_lite.ui.tray import TrayController
from mihomo_lite.ui.widgets.toggle import ToggleSwitch

log = logging.getLogger(__name__)

#: Labels in sidebar order.  Kept as a module constant because UI tests and
#: older integrations index it directly; the real source of truth is
#: :data:`mihomo_lite.ui.navigation.NAV_ENTRIES`.
_NAV = tuple(entry.label for entry in NAV_ENTRIES)

_HT = {
    "client": 1,
    "caption": 2,
    "left": 10,
    "right": 11,
    "top": 12,
    "topleft": 13,
    "topright": 14,
    "bottom": 15,
    "bottomleft": 16,
    "bottomright": 17,
}
_WM_NCHITTEST = 0x0084
_RESIZE_BORDER = 7
_MIN_WIDTH = 1080
_MIN_HEIGHT = 700
_PREFERRED_WIDTH = 1240
_PREFERRED_HEIGHT = 820


class Shell(QWidget):
    """Rounded, clipped surface that paints the ambient backdrop."""

    def __init__(self, backdrop: glass.AuroraBackdrop, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._backdrop = backdrop
        self._ambient = False

    def set_ambient(self, active: bool) -> None:
        if active != self._ambient:
            self._ambient = active
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        path = QPainterPath()
        path.addRoundedRect(rect, self._backdrop.radius, self._backdrop.radius)
        painter.save()
        painter.setClipPath(path)
        self._backdrop.paint(painter, rect, animate=self._ambient)
        painter.restore()

        theme = tokens.active_theme()
        border = QColor(255, 255, 255, 40) if theme == "dark" else QColor(255, 255, 255, 220)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(border, 1.0))
        painter.drawPath(path)
        painter.end()


class TitleBar(QWidget):
    def __init__(self, window: MainWindow) -> None:
        super().__init__(window)
        self._window = window
        self.setObjectName("TitleBar")
        self.setFixedHeight(46)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(22, 6, 12, 0)
        layout.setSpacing(8)

        dot = QLabel("●")
        dot.setObjectName("TitleDot")
        title = QLabel(__app_name__.upper())
        title.setObjectName("TitleText")
        layout.addWidget(dot)
        layout.addWidget(title)
        layout.addSpacing(6)

        divider = QFrame()
        divider.setObjectName("TitleDivider")
        divider.setFixedSize(1, 12)
        layout.addWidget(divider)
        layout.addSpacing(2)

        self._status_dot = QLabel()
        self._status_dot.setObjectName("TitleStatusDot")
        self._status_dot.setFixedSize(6, 6)
        layout.addWidget(self._status_dot, 0, Qt.AlignmentFlag.AlignVCenter)
        self.status = QLabel("")
        self.status.setObjectName("TitleStatus")
        layout.addWidget(self.status)
        layout.addStretch(1)

        self._min = self._button("–", "WinButton", self._window.showMinimized, "Minimise")
        self._max = self._button("□", "WinButton", self._window.toggle_maximised, "Maximise")
        # Go through closeEvent so the "close to the tray" setting is honoured.
        self._close = self._button("✕", "WinClose", self._window.close, "Close")
        for button in (self._min, self._max, self._close):
            layout.addWidget(button)

        self._drag_offset = None
        if sys.platform != "win32":
            self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if sys.platform != "win32" and event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self._window.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self._window.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self._drag_offset = None

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if sys.platform != "win32":
            self._window.toggle_maximised()

    def _button(self, text: str, name: str, slot, label: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName(name)
        button.setFixedSize(34, 27)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setAccessibleName(label)
        button.setToolTip(label)
        button.clicked.connect(slot)
        return button

    def set_state(self, state: ConnectionState) -> None:
        self.status.setText(state.label)
        if self.status.property("state") != state.value:
            self.status.setProperty("state", state.value)
            self._status_dot.setProperty("state", state.value)
            for widget in (self.status, self._status_dot):
                widget.style().unpolish(widget)
                widget.style().polish(widget)
            self._status_dot.style().unpolish(self._status_dot)
            self._status_dot.style().polish(self._status_dot)


class MainWindow(QMainWindow):
    restart_elevated = Signal()

    def __init__(self, services: Services, tray: TrayController, parent=None) -> None:
        super().__init__(parent)
        self._services = services
        self._tray = tray
        self._force_quit = False
        self._minimize_notified = False
        settings = services.settings.current
        motion.set_reduced_motion(bool(getattr(settings, "reduce_motion", False)))
        self._theme_provider = ThemeProvider(settings.theme, self)
        self._backdrop = glass.AuroraBackdrop(settings.theme)
        self._ambient_phase = 0.0
        self._ambient_timer = QTimer(self)
        self._ambient_timer.timeout.connect(self._tick_ambient)

        self.setWindowTitle(__app_name__)
        self.setWindowIcon(app_icon())
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setMinimumSize(QSize(_MIN_WIDTH, _MIN_HEIGHT))
        target_width = max(_PREFERRED_WIDTH, settings.window_width)
        target_height = max(_PREFERRED_HEIGHT, settings.window_height)
        app = QApplication.instance()
        screen = app.primaryScreen() if app is not None else None
        if screen is not None:
            available = screen.availableGeometry()
            # A 1240×820 preference must still fit a 1366×768 laptop or a
            # scaled 1080p desktop once the taskbar is accounted for.
            target_width = min(target_width, max(_MIN_WIDTH, available.width() - 32))
            target_height = min(target_height, max(_MIN_HEIGHT, available.height() - 48))
        self.resize(target_width, target_height)
        if screen is not None:
            frame = self.frameGeometry()
            frame.moveCenter(screen.availableGeometry().center())
            self.move(frame.topLeft())

        self._prewarm_queue: list[int] = []
        self._prewarm_started = False
        self._build()
        self._wire()
        self._install_shortcuts()
        # Return/Enter should activate a focused button just like the sidebar's
        # keyboard navigation; plain QPushButtons only handle Space natively.
        self._button_keys = install_button_keyboard_filter(self)
        self.installEventFilter(self)
        app = QApplication.instance()
        if app is not None and hasattr(app, "applicationStateChanged"):
            app.applicationStateChanged.connect(lambda _state: self._sync_ambient_timer())
        self.apply_theme(settings.theme)
        glass.set_window_attributes(self, dark=settings.theme == "dark")
        self._status_label.setText(services.connection.state.label)
        self._titlebar.set_state(services.connection.state)
        self._sync_sidebar_summary()

    # -- construction ------------------------------------------------------
    def _build(self) -> None:
        self._shell = Shell(self._backdrop)
        self.setCentralWidget(self._shell)

        outer = QVBoxLayout(self._shell)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._titlebar = TitleBar(self)
        outer.addWidget(self._titlebar)

        body = QHBoxLayout()
        body.setContentsMargins(18, 2, 18, 4)
        body.setSpacing(14)
        self._sidebar = Sidebar(self._shell)
        self._nav = self._sidebar.nav
        body.addWidget(self._sidebar)

        self._stack = TransitionContainer(self._shell)
        self._pages: dict[int, QWidget] = {}
        self._factories = [
            lambda: DashboardPage(self._services),
            lambda: ProxyPage(self._services),
            lambda: RulesPage(self._services),
            lambda: TrafficPage(self._services),
            lambda: ProfilePage(self._services),
            lambda: DownloadPage(self._services),
            lambda: LogsPage(self._services),
            lambda: SettingsPage(self._services),
        ]
        # Only the dashboard is built up front; every other page is created the
        # first time it is opened, which keeps cold start short.
        self._dashboard = self._ensure_page(0)
        self._prewarm_queue = list(range(1, len(self._factories)))

        body.addWidget(self._stack, 1)
        outer.addLayout(body, 1)
        outer.addWidget(self._build_footer())

        self._nav.currentRowChanged.connect(self._show_index)
        self._nav.setCurrentRow(0)

    def _build_footer(self) -> QWidget:
        footer = QFrame()
        footer.setObjectName("Footer")
        footer.setFixedHeight(28)
        layout = QHBoxLayout(footer)
        layout.setContentsMargins(26, 0, 26, 6)

        self._footer_message = QLabel("Ready")
        self._footer_message.setObjectName("FooterText")
        self._status_label = QLabel("Disconnected")
        self._status_label.setObjectName("FooterText")
        self._status_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self._footer_message)
        layout.addStretch(1)
        layout.addWidget(self._status_label)

        self._footer_timer = QTimer(self)
        self._footer_timer.setSingleShot(True)
        self._footer_timer.timeout.connect(self._clear_flash)
        return footer

    def _wire(self) -> None:
        connection = self._services.connection
        connection.state_changed.connect(self._on_state)
        connection.error_changed.connect(self._on_error)
        connection.warning.connect(self._on_warning)
        connection.session_changed.connect(lambda _s: self._status_label.setText(connection.state.label))
        connection.elevation_required.connect(self._on_elevation_required)

        proxy = getattr(self._services, "proxy", None)
        if proxy is not None:
            proxy.groups_updated.connect(lambda _g, _n: self._sync_sidebar_summary())
            proxy.node_stats.connect(lambda _s: self._sync_sidebar_summary())
        profiles = getattr(self._services, "profiles", None)
        if profiles is not None:
            profiles.profiles_changed.connect(self._sync_sidebar_summary)
            profiles.active_changed.connect(lambda _p: self._sync_sidebar_summary())

        self._tray.show_requested.connect(self.show_and_raise)
        self._tray.quit_requested.connect(self.request_quit)

    def _install_shortcuts(self) -> None:
        for index in range(min(9, len(NAV_ENTRIES))):
            shortcut = QShortcut(QKeySequence(f"Ctrl+{index + 1}"), self)
            shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
            shortcut.activated.connect(lambda i=index: self.show_page(i))

    # -- theme & ambient background ---------------------------------------
    def apply_theme(self, theme: str) -> None:
        settings = self._services.settings.current
        reduced = bool(getattr(settings, "reduce_motion", False))
        motion.set_reduced_motion(reduced)
        self._theme_provider.set_theme(theme)
        self._backdrop.set_theme(theme)
        for toggle in self.findChildren(ToggleSwitch):
            toggle.set_theme(theme)
        for widget in self.findChildren(QWidget):
            widget.update()
        self._shell.update()
        glass.set_window_attributes(self, dark=theme == "dark")
        blurred = glass.enable_acrylic(
            self, tint=0xE61E1C1C if theme == "dark" else 0xE6F7F2F2
        )
        # Off-screen renders and systems with transparency switched off keep a
        # readable, nearly opaque base instead of an unblurred desktop.
        self._backdrop.flat = not blurred and os.environ.get("MIHOMO_LITE_TRANSLUCENT") != "1"
        self._backdrop.invalidate()
        self._shell.update()
        self._sync_ambient_timer()

    def _ambient_allowed(self) -> bool:
        app = QApplication.instance()
        return bool(
            motion.enabled()
            and self.isVisible()
            and self.isActiveWindow()
            and not self.isMinimized()
            and os.environ.get("QT_QPA_PLATFORM") != "offscreen"
            and (app is None or app.applicationState() != Qt.ApplicationState.ApplicationSuspended)
        )

    def _sync_ambient_timer(self) -> None:
        interval = motion.ambient_interval()
        if interval <= 0 or not self._ambient_allowed():
            self._ambient_timer.stop()
            self._shell.set_ambient(False)
            return
        self._ambient_timer.setInterval(interval)
        if not self._ambient_timer.isActive():
            self._ambient_timer.start()
        self._shell.set_ambient(True)

    def _tick_ambient(self) -> None:
        if not self._ambient_allowed():
            self._sync_ambient_timer()
            return
        interval = max(1, self._ambient_timer.interval())
        # One full drift takes roughly 24 seconds; slow enough to feel like light.
        self._ambient_phase = (self._ambient_phase + math.tau * interval / 24000.0) % math.tau
        self._backdrop.phase = self._ambient_phase
        self._shell.update()

    def show_and_raise(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    # -- pages -------------------------------------------------------------
    def _ensure_page(self, index: int) -> QWidget | None:
        if index in self._pages:
            return self._pages[index]
        if not 0 <= index < len(self._factories):
            return None
        page = self._factories[index]()
        if isinstance(page, SettingsPage):  # SettingsPage emits theme changes
            page.theme_changed.connect(self.apply_theme)
            page.open_downloads_requested.connect(self._open_downloads_page)
        if isinstance(page, DownloadPage):
            page.open_settings_requested.connect(self._open_settings_page)
        if isinstance(page, DashboardPage):
            page.open_settings_requested.connect(self._open_settings_page)
        if isinstance(page, RulesPage):
            page.open_profiles_requested.connect(self._open_profiles_page)
        i18n.translate_widget_tree(page)
        polish_button_cursors(page)
        # Pages are lazy, so toggles built after apply_theme() need the current
        # theme applied here instead of waiting for the next theme change.
        for toggle in page.findChildren(ToggleSwitch):
            toggle.set_theme(self._services.settings.current.theme)
        for widget in page.findChildren(QWidget):
            widget.update()
        self._pages[index] = page
        self._stack.addWidget(page)
        return page

    def _show_index(self, index: int) -> None:
        page = self._ensure_page(index)
        if page is None:
            return
        current = self._stack.currentWidget()
        if current is page:
            return
        self._stack.set_current_widget(page, animate=True)

    def _show_key(self, key: str) -> None:
        for index, entry in enumerate(NAV_ENTRIES):
            if entry.key == key:
                self.show_page(index)
                return

    def _prewarm_next(self) -> None:
        if not self._prewarm_queue:
            return
        index = self._prewarm_queue.pop(0)
        if index not in self._pages:
            self._ensure_page(index)
        if self._prewarm_queue:
            QTimer.singleShot(90, self._prewarm_next)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        self._sync_ambient_timer()
        if not self._prewarm_started:
            self._prewarm_started = True
            QTimer.singleShot(300, self._prewarm_next)

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self._sync_ambient_timer()
        super().hideEvent(event)

    def show_page(self, index: int) -> None:
        if 0 <= index < self._nav.count():
            self._nav.setCurrentRow(index)

    def _index_of(self, key: str) -> int:
        for index, entry in enumerate(NAV_ENTRIES):
            if entry.key == key:
                return index
        return 0

    def _open_downloads_page(self) -> None:
        self.show_page(self._index_of("downloads"))

    def _open_settings_page(self) -> None:
        self.show_page(self._index_of("settings"))

    def _open_profiles_page(self) -> None:
        self.show_page(self._index_of("profiles"))

    def toggle_maximised(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _sync_corner_radius(self) -> None:
        radius = 0.0 if self.isMaximized() else _PREFERRED_WIDTH / 54.0
        if abs(self._backdrop.radius - radius) > 0.1:
            self._backdrop.radius = radius
            self._shell.update()

    # -- status & complaints ----------------------------------------------
    def _flash(self, message: str, msecs: int = 6000) -> None:
        self._footer_message.setText(message)
        self._footer_timer.stop()
        self._footer_timer.start(msecs)

    def _clear_flash(self) -> None:
        self._footer_message.setText("Ready")

    def _current_node(self) -> str:
        proxy = getattr(self._services, "proxy", None)
        groups = getattr(proxy, "groups", []) if proxy is not None else []
        for group in groups:
            if group.name != "GLOBAL" and getattr(group, "now", ""):
                return str(group.now)
        for group in groups:
            if getattr(group, "now", ""):
                return str(group.now)
        return ""

    def _sync_sidebar_summary(self, *_args) -> None:
        sidebar = getattr(self, "_sidebar", None)
        if sidebar is None:
            return
        self._sidebar.set_state(self._services.connection.state)
        self._sidebar.set_node(self._current_node())
        profile = None
        try:
            profile = self._services.profiles.active_profile()
        except Exception:  # noqa: BLE001 - summary only
            profile = None
        self._sidebar.set_profile(profile.name if profile is not None else "")

    def _on_state(self, state: ConnectionState) -> None:
        self._titlebar.set_state(state)
        self._status_label.setText(state.label)
        self._sidebar.set_state(state)
        if state is ConnectionState.CONNECTED:
            self._flash(tr("Connected - traffic is going through Mihomo."))
            QTimer.singleShot(400, self._sync_sidebar_summary)
        elif state is ConnectionState.STOPPED:
            self._flash(tr("Disconnected."))
            self._sync_sidebar_summary()
        elif state is ConnectionState.ERROR:
            self._flash(tr("Connection error - see Logs for details."), 10000)
        self._sync_sidebar_summary()

    def _on_error(self, message: str) -> None:
        log.error("%s", message)
        self._flash(message, 12000)
        if self._tray.available():
            self._tray.notify("Mihomo Lite", message)

    def _on_warning(self, message: str) -> None:
        log.warning("%s", message)
        self._flash(message, 10000)

    def _on_elevation_required(self, message: str) -> None:
        if not elevation.is_windows():
            QMessageBox.warning(self, tr("TUN mode"), message)
            self._dashboard.sync_state()
            return
        answer = QMessageBox.question(
            self,
            tr("Administrator required"),
            message + "\n\n" + tr("The app will restart and connect again automatically."),
        )
        if answer != QMessageBox.StandardButton.Yes:
            self._dashboard.sync_state()
            return
        self.restart_elevated.emit()

    def elevation_failed(self) -> None:
        QMessageBox.warning(
            self,
            tr("Restart failed"),
            tr(
                "Mihomo Lite could not restart as administrator. "
                "Start it manually with 'Run as administrator', or turn off TUN mode."
            ),
        )
        self._dashboard.sync_state()

    def request_quit(self) -> None:
        self._force_quit = True
        QApplication.instance().quit()

    # -- window behaviour --------------------------------------------------
    def nativeEvent(self, event_type, message):  # noqa: N802 - Qt naming
        if sys.platform == "win32" and event_type == b"windows_generic_MSG":
            try:
                msg = wintypes.MSG.from_address(int(message))
            except Exception:  # noqa: BLE001
                return super().nativeEvent(event_type, message)
            if msg.message == _WM_NCHITTEST:
                return True, self._hit_test(msg)

        return super().nativeEvent(event_type, message)

    def _hit_test(self, msg) -> int:
        pos = self.mapFromGlobal(self.cursor().pos())
        if self.isMaximized():
            return _HT["client"]

        width, height = self.width(), self.height()
        left = pos.x() < _RESIZE_BORDER
        right = pos.x() >= width - _RESIZE_BORDER
        top = pos.y() < _RESIZE_BORDER
        bottom = pos.y() >= height - _RESIZE_BORDER

        if top and left:
            return _HT["topleft"]
        if top and right:
            return _HT["topright"]
        if bottom and left:
            return _HT["bottomleft"]
        if bottom and right:
            return _HT["bottomright"]
        if left:
            return _HT["left"]
        if right:
            return _HT["right"]
        if top:
            return _HT["top"]
        if bottom:
            return _HT["bottom"]

        if self._titlebar.isVisible() and self._titlebar.geometry().contains(pos):
            child = self.childAt(pos)
            if isinstance(child, QPushButton):
                return _HT["client"]
            return _HT["caption"]
        return _HT["client"]

    # -- window events -----------------------------------------------------
    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt naming
        settings = self._services.settings.current
        if not self._force_quit and settings.close_to_tray and self._tray.available():
            event.ignore()
            self.hide()
            self._tray.notify(
                tr("Mihomo Lite is still running"),
                tr("The proxy keeps working. Use the tray icon to reopen or quit."),
            )
            return
        event.accept()
        if not self._force_quit:
            # quitOnLastWindowClosed is disabled, so an accepted close would
            # otherwise leave a headless process (and the system proxy) running.
            QApplication.instance().quit()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt naming
        if obj is self and event.type() in (
            QEvent.Type.WindowActivate,
            QEvent.Type.WindowDeactivate,
            QEvent.Type.WindowStateChange,
        ):
            self._sync_ambient_timer()
        return super().eventFilter(obj, event)

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 - Qt naming
        if event.type() == QEvent.Type.WindowStateChange:
            self._sync_corner_radius()
            if self.isMinimized():
                self._ambient_timer.stop()
                self._shell.set_ambient(False)
            self._sync_ambient_timer()
        if (
            event.type() == QEvent.Type.WindowStateChange
            and self.isMinimized()
            and self._services.settings.current.minimize_to_tray
            and self._tray.available()
        ):
            self.hide()
            self._tray.show()
            if not self._minimize_notified:
                self._tray.notify(
                    tr("Mihomo Lite is still running"),
                    tr("The window is in the tray. Click the tray icon to reopen it."),
                )
                self._minimize_notified = True
        super().changeEvent(event)
