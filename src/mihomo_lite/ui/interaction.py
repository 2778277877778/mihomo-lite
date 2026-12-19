"""Shared interaction polish so every control responds like the sidebar.

The sidebar rows feel right because they are large targets with immediate
hover/press feedback and keyboard activation.  These helpers give plain
buttons and clickable lists the same pointing-hand cursor without putting
behaviour in each page.  Keyboard activation for custom controls lives on the
controls themselves (GlassButton, ToggleSwitch, FloatingNav) so there is no
application-wide event filter to outlive the UI at shutdown.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractButton, QWidget


def polish_button_cursors(root: QWidget, *, exclude: set[QWidget] | None = None) -> None:
    """Give plain buttons and clickable rows the sidebar's pointing hand."""
    skip = exclude or set()
    for button in root.findChildren(QAbstractButton):
        if button in skip or button.objectName() in {"WinButton", "WinClose"}:
            continue
        if button.cursor().shape() != Qt.CursorShape.PointingHandCursor:
            button.setCursor(Qt.CursorShape.PointingHandCursor)


__all__ = ["polish_button_cursors"]
