"""Shared interaction polish so every control responds like the sidebar.

The sidebar rows feel right because they are large targets with immediate
hover/press feedback and a single activation on mouse press.  The helpers here
bring the same behaviour to ordinary buttons and settings rows without putting
behaviour in each page.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QAbstractButton, QApplication, QWidget

_KEY_ACTIVATION = (Qt.Key.Key_Return, Qt.Key.Key_Enter)


class ButtonKeyboardFilter(QObject):
    """Activate any focused button with Return/Enter, not only Space.

    Qt's QPushButton normally reacts to Space; the sidebar accepts Return and
    arrow keys.  Installing this filter on the application gives every button
    (GlassButton, legacy QPushButton, ToggleSwitch, FloatingNav) the same
    keyboard activation.  Space keeps its native path.
    """

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt naming
        if (
            event.type() == QEvent.Type.KeyPress
            and isinstance(obj, QAbstractButton)
            and obj.isEnabled()
            and obj.focusPolicy() != Qt.FocusPolicy.NoFocus
            and not event.isAutoRepeat()
            and event.key() in _KEY_ACTIVATION
        ):
            obj.click()
            event.accept()
            return True
        return super().eventFilter(obj, event)


def install_button_keyboard_filter(parent: QObject | None = None) -> ButtonKeyboardFilter:
    """Install one application-wide Return/Enter handler for buttons."""
    app = QApplication.instance()
    filter_ = ButtonKeyboardFilter(parent if parent is not None else app)
    if app is not None:
        app.installEventFilter(filter_)
    return filter_


def polish_button_cursors(root: QWidget, *, exclude: set[QWidget] | None = None) -> None:
    """Give plain buttons and clickable rows the sidebar's pointing hand."""
    skip = exclude or set()
    for button in root.findChildren(QAbstractButton):
        if button in skip or button.objectName() in {"WinButton", "WinClose"}:
            continue
        if button.cursor().shape() != Qt.CursorShape.PointingHandCursor:
            button.setCursor(Qt.CursorShape.PointingHandCursor)


__all__ = [
    "ButtonKeyboardFilter",
    "install_button_keyboard_filter",
    "polish_button_cursors",
]
