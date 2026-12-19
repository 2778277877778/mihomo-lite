"""Interaction consistency: settings rows, button feedback and keyboard triggers."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QLabel, QPushButton, QWidget

from mihomo_lite.ui import settings_page as settings_page_module
from mihomo_lite.ui.components.floating_nav import FloatingNav
from mihomo_lite.ui.components.panel import GlassButton
from mihomo_lite.ui.interaction import polish_button_cursors
from mihomo_lite.ui.settings_page import SettingsPage, SettingsRow
from mihomo_lite.ui.widgets.toggle import ToggleSwitch
from test_download_ui import settings_services


@pytest.fixture
def no_startup_writes(monkeypatch):
    monkeypatch.setattr(
        settings_page_module,
        "startup",
        SimpleNamespace(is_enabled=lambda: False, set_enabled=lambda enabled: True),
    )


def make_settings_page(qtbot, tmp_path):
    page = SettingsPage(settings_services(tmp_path))
    qtbot.addWidget(page)
    page.resize(760, 760)
    page.show()
    qtbot.wait(20)
    return page


def test_settings_row_is_the_parent_of_each_control(qtbot, tmp_path, no_startup_writes):
    page = make_settings_page(qtbot, tmp_path)

    for control in (
        page._reduce_motion,
        page._theme,
        page._tun_stack,
        page._tun_dns,
        page._mixed_port,
        page._bypass,
        page._download_multithreaded,
        page._download_threads,
    ):
        row = control.parentWidget()
        assert isinstance(row, SettingsRow), f"{control} should live in a SettingsRow"

    # Labels must be transparent so clicks on the text reach the row itself.
    row = page._reduce_motion.parentWidget()
    labels = row.findChildren(QLabel)
    assert labels
    assert all(label.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents) for label in labels)
    assert row.cursor().shape() == Qt.CursorShape.PointingHandCursor


def test_clicking_a_settings_row_toggles_its_switch(qtbot, tmp_path, no_startup_writes):
    page = make_settings_page(qtbot, tmp_path)
    toggle = page._autostart
    row = toggle.parentWidget()
    before = toggle.isChecked()

    qtbot.mousePress(row, Qt.MouseButton.LeftButton, pos=QPoint(row.width() // 2, 10))
    assert toggle.isChecked() is before, "press should only arm the row"
    qtbot.mouseRelease(row, Qt.MouseButton.LeftButton, pos=QPoint(row.width() // 2, 10))
    assert toggle.isChecked() is (not before)


def test_dragging_off_a_settings_row_cancels_activation(qtbot, tmp_path, no_startup_writes):
    page = make_settings_page(qtbot, tmp_path)
    toggle = page._autostart
    row = toggle.parentWidget()
    before = toggle.isChecked()

    qtbot.mousePress(row, Qt.MouseButton.LeftButton, pos=QPoint(20, 10))
    qtbot.mouseRelease(row, Qt.MouseButton.LeftButton, pos=QPoint(-30, 10))
    assert toggle.isChecked() is before


def test_a_disabled_setting_row_ignores_clicks(qtbot, tmp_path, no_startup_writes):
    page = make_settings_page(qtbot, tmp_path)
    toggle = page._download_multi_node
    row = toggle.parentWidget()
    assert not toggle.isEnabled()
    assert row.cursor().shape() == Qt.CursorShape.ArrowCursor

    qtbot.mouseClick(row, Qt.MouseButton.LeftButton, pos=QPoint(20, 10))
    assert not toggle.isChecked()
    assert not toggle.isEnabled()


def test_combo_row_opens_its_popup_from_the_text_area(qtbot, tmp_path, no_startup_writes):
    page = make_settings_page(qtbot, tmp_path)
    row = page._theme.parentWidget()
    opened: list[bool] = []
    page._theme.showPopup = lambda: opened.append(True)

    qtbot.mouseClick(row, Qt.MouseButton.LeftButton, pos=QPoint(20, 10))
    assert opened == [True]


def test_core_path_label_row_focuses_the_line_edit(qtbot, tmp_path, no_startup_writes):
    page = make_settings_page(qtbot, tmp_path)
    row = page._core_path.parentWidget().parentWidget()
    assert isinstance(row, SettingsRow)
    qtbot.mouseClick(row, Qt.MouseButton.LeftButton, pos=QPoint(20, 10))
    assert page._core_path.hasFocus()


def test_enter_and_return_activate_focused_buttons_without_global_filters(qtbot):
    host = QWidget()
    qtbot.addWidget(host)
    glass = GlassButton("Save", host, variant="primary")
    toggle = ToggleSwitch(parent=host)
    nav = FloatingNav([("a", "A"), ("b", "B")], value="a", parent=host)
    for widget in (glass, toggle, nav):
        widget.show()
    qtbot.wait(20)

    clicks: list[bool] = []
    glass.clicked.connect(lambda: clicks.append(True))
    glass.setFocus()
    qtbot.keyClick(glass, Qt.Key.Key_Return)
    qtbot.keyClick(glass, Qt.Key.Key_Enter)
    qtbot.keyClick(glass, Qt.Key.Key_Space)
    assert clicks == [True, True, True]

    before = toggle.isChecked()
    toggle.setFocus()
    qtbot.keyClick(toggle, Qt.Key.Key_Return)
    assert toggle.isChecked() is (not before)
    qtbot.keyClick(toggle, Qt.Key.Key_Enter)
    assert toggle.isChecked() is before

    # FloatingNav selects on the button's pressed signal, so Return moves the
    # value immediately like the sidebar and emits once.
    changed: list[str] = []
    nav.changed.connect(changed.append)
    nav_button = nav.button("b")
    assert nav_button is not None
    nav_button.setFocus()
    qtbot.keyClick(nav_button, Qt.Key.Key_Return)
    assert nav.value == "b"
    assert changed == ["b"]


def test_floating_nav_moves_on_press_like_the_sidebar(qtbot):
    nav = FloatingNav([("a", "A"), ("b", "B"), ("c", "C")], value="a")
    qtbot.addWidget(nav)
    nav.show()
    changed: list[str] = []
    nav.changed.connect(changed.append)
    button = nav.button("b")
    assert button is not None

    qtbot.mousePress(button, Qt.MouseButton.LeftButton)
    assert nav.value == "b"
    assert changed == ["b"]
    qtbot.mouseRelease(button, Qt.MouseButton.LeftButton)
    assert changed == ["b"]


def test_polish_button_cursors_skips_window_buttons(qtbot):
    host = QWidget()
    qtbot.addWidget(host)
    raw = QPushButton("Legacy", host)
    glass = GlassButton("Glass", host)
    window_control = QPushButton("x", host)
    window_control.setObjectName("WinButton")

    polish_button_cursors(host)

    assert glass.cursor().shape() == Qt.CursorShape.PointingHandCursor
    assert raw.cursor().shape() == Qt.CursorShape.PointingHandCursor
    assert window_control.cursor().shape() != Qt.CursorShape.PointingHandCursor
