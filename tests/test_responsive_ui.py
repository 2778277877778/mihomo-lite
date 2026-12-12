"""Responsive label and narrow-layout coverage."""

from PySide6.QtCore import QPoint

from mihomo_lite.ui.widgets.elided import ElidedLabel


def test_elided_label_keeps_full_text_in_tooltip(qtbot):
    full = "a-very-long-subscription-name-" * 8
    label = ElidedLabel(full)
    qtbot.addWidget(label)
    label.resize(90, 20)
    label.show()
    qtbot.wait(10)
    assert label.text() != full
    assert label.text().endswith("…")
    assert label.toolTip() == full
    assert label.sizeHint().width() == 0


def test_profile_stats_and_source_do_not_overlap_at_narrow_width(qtbot):
    from tests.test_profile_ui import _page

    page, _ = _page(qtbot)
    qtbot.addWidget(page)
    page.resize(670, 420)
    page.show()
    qtbot.wait(20)
    stats_bottom = page._stat_nodes.mapTo(
        page, QPoint(0, page._stat_nodes.height())
    ).y()
    source_top = page._detail_source.mapTo(page, QPoint(0, 0)).y()
    assert source_top >= stats_bottom
