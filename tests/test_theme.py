"""Theme stylesheet smoke checks."""

from mihomo_lite.ui.theme import load_stylesheet


def test_tray_popup_menus_have_readable_styles_in_both_themes():
    for theme in ("dark", "light"):
        css = load_stylesheet(theme)
        assert "QMenu {" in css
        assert "QMenu::item:selected" in css
        assert "QMenu::separator" in css
