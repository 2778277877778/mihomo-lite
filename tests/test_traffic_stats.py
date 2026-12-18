from __future__ import annotations

import json
from datetime import date, timedelta

from PySide6.QtCore import QObject, Signal

from mihomo_lite.core.traffic_monitor import TrafficSample
from mihomo_lite.core.traffic_stats import TrafficStats


class FakeTraffic(QObject):
    sample = Signal(object)


def make_stats(paths, qapp, clock=None):
    return TrafficStats(paths, FakeTraffic(), clock=clock or (lambda: 1000.0))


def emit(traffic_source, up, down, up_total, down_total):
    traffic_source.sample.emit(
        TrafficSample(up=up, down=down, up_total=up_total, down_total=down_total)
    )


def test_accumulates_deltas_and_peaks(paths, qapp):
    traffic = FakeTraffic()
    stats = TrafficStats(paths, traffic, clock=lambda: 1000.0)
    emit(traffic, 100, 200, 100, 200)
    emit(traffic, 50, 300, 150, 500)

    snapshot = stats.snapshot
    assert snapshot.today_down == 500
    assert snapshot.today_up == 150
    assert snapshot.session_down == 500
    assert snapshot.session_up == 150
    assert snapshot.peak_down == 300
    assert snapshot.peak_up == 100
    assert len(snapshot.samples) == 2


def test_reset_today_keeps_session(paths, qapp):
    traffic = FakeTraffic()
    stats = TrafficStats(paths, traffic, clock=lambda: 1000.0)
    emit(traffic, 10, 20, 10, 20)
    stats.reset_today()
    snapshot = stats.snapshot
    assert snapshot.today_down == 0
    assert snapshot.session_down == 20


def test_totals_persist_across_restarts(paths, qapp):
    traffic = FakeTraffic()
    stats = TrafficStats(paths, traffic, clock=lambda: 0.0)
    emit(traffic, 10, 20, 10, 20)
    stats.flush()

    reloaded = TrafficStats(paths, FakeTraffic(), clock=lambda: 0.0)
    assert reloaded.snapshot.today_down == 20
    assert reloaded.snapshot.today_up == 10


def test_hours_buckets_and_today_history_are_real_and_complete(paths, qapp):
    traffic = FakeTraffic()
    stats = TrafficStats(paths, traffic, clock=lambda: 0.0)
    emit(traffic, 10, 20, 10, 20)
    emit(traffic, 30, 70, 40, 90)
    snapshot = stats.snapshot

    assert len(snapshot.hours) == 24
    assert sum(down for down, _ in snapshot.hours) == 90
    assert sum(up for _, up in snapshot.hours) == 40
    today = date.today().isoformat()
    assert snapshot.history[-1] == (today, 90, 40)
    assert all(key < today for key, _, _ in snapshot.history[:-1])


def test_hours_and_history_survive_a_restart(paths, qapp):
    traffic = FakeTraffic()
    stats = TrafficStats(paths, traffic, clock=lambda: 0.0)
    emit(traffic, 25, 75, 25, 75)
    stats.flush()
    original = stats.snapshot

    reloaded = TrafficStats(paths, FakeTraffic(), clock=lambda: 0.0)
    assert reloaded.snapshot.hours == original.hours
    assert reloaded.snapshot.history == original.history


def test_yesterdays_file_is_archived_and_today_starts_at_zero(paths, qapp):
    yesterday = date.today() - timedelta(days=1)
    payload = {
        "date": yesterday.isoformat(),
        "down": 4096,
        "up": 1024,
        "hours": [[0, 0] for _ in range(24)],
        "history": {},
    }
    (paths.root / "traffic_stats.json").write_text(json.dumps(payload), encoding="utf-8")

    stats = TrafficStats(paths, FakeTraffic(), clock=lambda: 0.0)
    snapshot = stats.snapshot
    assert snapshot.today_down == 0
    assert snapshot.today_up == 0
    assert (yesterday.isoformat(), 4096, 1024) in snapshot.history
    assert snapshot.history[-1][0] == date.today().isoformat()
    assert snapshot.history[-1][1:] == (0, 0)


def test_reset_today_keeps_archived_days_and_clears_buckets(paths, qapp):
    yesterday = date.today() - timedelta(days=1)
    payload = {
        "date": yesterday.isoformat(),
        "down": 512,
        "up": 128,
        "hours": [[0, 0] for _ in range(24)],
        "history": {},
    }
    (paths.root / "traffic_stats.json").write_text(json.dumps(payload), encoding="utf-8")
    traffic = FakeTraffic()
    stats = TrafficStats(paths, traffic, clock=lambda: 0.0)
    emit(traffic, 10, 20, 10, 20)
    stats.reset_today()
    snapshot = stats.snapshot
    assert snapshot.today_down == 0
    assert sum(down for down, _ in snapshot.hours) == 0
    assert (yesterday.isoformat(), 512, 128) in snapshot.history
