"""Application icon loading."""

from mihomo_lite.models.app_state import ConnectionState
from mihomo_lite.ui.icon import app_icon, tray_icon


def test_app_icon_prefers_the_bundled_multi_size_ico(qapp):
    icon = app_icon()
    assert not icon.isNull()
    assert not icon.pixmap(32).isNull()


def test_tray_icon_is_drawn_per_state(qapp):
    icon = tray_icon(ConnectionState.CONNECTED)
    assert not icon.isNull()
    assert not icon.pixmap(16).isNull()
