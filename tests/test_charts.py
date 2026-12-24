"""Smooth transitions for the live traffic and daily history charts."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from mihomo_lite.ui import motion
from mihomo_lite.ui.widgets.history_chart import HistoryChart
from mihomo_lite.ui.widgets.traffic_chart import TrafficChart


def _assert_rows(actual, expected) -> None:
    assert len(actual) == len(expected)
    for got, want in zip(actual, expected, strict=True):
        assert got == pytest.approx(want, abs=1e-6)


def test_traffic_chart_append_slides_instead_of_shifting_at_frame_zero(qtbot):
    chart = TrafficChart(max_samples=8)
    chart.resize(420, 220)
    qtbot.addWidget(chart)
    chart.show()
    qtbot.wait(20)

    chart.set_samples(((100, 50), (200, 80)), animate=False)
    old_points = chart._display_points()
    _assert_rows(old_points, [(0.0, 100.0, 50.0), (1.0, 200.0, 80.0)])

    chart.set_samples(((100, 50), (200, 80), (300, 90)), animate=True)

    # Frame zero must be continuous with the previous frame: existing points
    # stay at their old x positions, and the new point enters at the right
    # with the previous tail value.
    start_points = chart._display_points()
    _assert_rows(
        start_points,
        [
            (0.0, 100.0, 50.0),
            (1.0, 200.0, 80.0),
            (1.0, 200.0, 80.0),
        ],
    )

    qtbot.waitUntil(lambda: chart._progress >= 1.0, timeout=1500)
    _assert_rows(
        chart._display_points(),
        [
            (0.0, 100.0, 50.0),
            (0.5, 200.0, 80.0),
            (1.0, 300.0, 90.0),
        ],
    )


def test_traffic_chart_sliding_window_morphs_in_place_without_jump(qtbot):
    chart = TrafficChart(max_samples=4)
    chart.resize(420, 220)
    qtbot.addWidget(chart)
    chart.show()
    qtbot.wait(20)

    first = ((100, 10), (200, 20), (300, 30), (400, 40))
    chart.set_samples(first, animate=False)
    old_points = chart._display_points()

    chart.set_samples(first[1:] + ((500, 50),), animate=True)
    _assert_rows(chart._display_points(), old_points)

    qtbot.waitUntil(lambda: chart._progress >= 1.0, timeout=1500)
    _assert_rows(
        chart._display_points(),
        [
            (0.0, 200.0, 20.0),
            (1 / 3, 300.0, 30.0),
            (2 / 3, 400.0, 40.0),
            (1.0, 500.0, 50.0),
        ],
    )


def test_traffic_chart_respects_reduced_motion(qtbot, monkeypatch):
    monkeypatch.setattr(motion, "_reduced_motion", True)
    chart = TrafficChart(max_samples=8)
    chart.resize(420, 220)
    qtbot.addWidget(chart)
    chart.show()
    qtbot.wait(20)

    chart.set_samples(((100, 50), (200, 80)), animate=True)
    assert chart._progress == 1.0
    _assert_rows(
        chart._display_points(),
        [(0.0, 100.0, 50.0), (1.0, 200.0, 80.0)],
    )


def test_history_chart_live_update_does_not_drop_bars_to_zero(qtbot):
    chart = HistoryChart()
    chart.resize(520, 240)
    qtbot.addWidget(chart)
    chart.show()
    qtbot.wait(20)
    today = date.today()
    yesterday = today - timedelta(days=1)

    chart.set_history(
        ((yesterday.isoformat(), 100, 50), (today.isoformat(), 200, 60)),
        days=2,
        animate=True,
    )
    qtbot.waitUntil(lambda: chart._progress >= 1.0, timeout=1500)
    _assert_rows(chart._display_values(), [(100.0, 50.0), (200.0, 60.0)])

    chart.set_history(
        ((yesterday.isoformat(), 100, 50), (today.isoformat(), 400, 80)),
        days=2,
        animate=True,
    )
    # The live bar starts at its previously displayed height, not at zero.
    _assert_rows(chart._display_values(), [(100.0, 50.0), (200.0, 60.0)])

    qtbot.waitUntil(lambda: chart._progress >= 1.0, timeout=1500)
    _assert_rows(chart._display_values(), [(100.0, 50.0), (400.0, 80.0)])


def test_history_chart_range_change_grows_from_zero(qtbot):
    chart = HistoryChart()
    chart.resize(520, 240)
    qtbot.addWidget(chart)
    chart.show()
    qtbot.wait(20)
    today = date.today()
    history = tuple(
        ((today - timedelta(days=offset)).isoformat(), 100, 20) for offset in range(7)
    )
    chart.set_history(history, days=7, animate=False)

    chart.set_days(14, animate=True)
    _assert_rows(chart._display_values(), [(0.0, 0.0)] * 14)
    qtbot.waitUntil(lambda: chart._progress >= 1.0, timeout=1500)
    assert len(chart._display_values()) == 14
    _assert_rows([chart._display_values()[-1]], [(100.0, 20.0)])
