"""A QLabel that elides long text instead of forcing the layout wider."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QLabel, QSizePolicy


class ElidedLabel(QLabel):
    """Single-line label that preserves its full text in a tooltip."""

    def __init__(self, text: str = "", parent=None) -> None:
        super().__init__(parent)
        self._full_text = ""
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setText(text)

    def full_text(self) -> str:
        return self._full_text

    def setText(self, text: str) -> None:  # noqa: N802 - Qt naming
        self._full_text = str(text)
        self._refresh()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self._refresh()
        super().resizeEvent(event)

    def sizeHint(self):  # noqa: N802 - Qt naming
        hint = super().sizeHint()
        return QSize(0, hint.height())

    def minimumSizeHint(self):  # noqa: N802 - Qt naming
        hint = super().minimumSizeHint()
        return QSize(0, hint.height())

    def _refresh(self) -> None:
        available = max(0, self.width() - 2)
        shown = self._full_text
        if available > 0:
            shown = QFontMetrics(self.font()).elidedText(
                self._full_text, Qt.TextElideMode.ElideRight, available
            )
        super().setText(shown)
        self.setToolTip(self._full_text if shown != self._full_text else "")
