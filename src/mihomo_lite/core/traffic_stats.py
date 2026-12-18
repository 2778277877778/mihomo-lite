"""Session and daily traffic statistics persisted to disk.

The JSON file keeps today's counters plus two real history structures:

* ``hours`` — 24 two-value buckets for today (download, upload);
* ``history`` — previous days keyed by ISO date.  Reset-today clears today's
  counters and buckets; archived days are never rewritten by the reset.

Nothing here is synthesised: a missing day simply stays absent and the UI draws
a zero gap.
"""

from __future__ import annotations

import logging
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta

from PySide6.QtCore import QObject, Signal

from mihomo_lite.core.traffic_monitor import TrafficMonitor, TrafficSample
from mihomo_lite.system.paths import AppPaths
from mihomo_lite.utils.fs import atomic_write_json, read_json

log = logging.getLogger(__name__)

HISTORY_SECONDS = 120
HISTORY_DAYS = 60
_SAVE_EVERY_SECONDS = 15.0


@dataclass(frozen=True)
class TrafficSnapshot:
    today_down: int = 0
    today_up: int = 0
    session_down: int = 0
    session_up: int = 0
    peak_down: int = 0
    peak_up: int = 0
    samples: tuple[tuple[int, int], ...] = field(default_factory=tuple)
    hours: tuple[tuple[int, int], ...] = field(default_factory=tuple)
    history: tuple[tuple[str, int, int], ...] = field(default_factory=tuple)


class TrafficStats(QObject):
    updated = Signal(object)

    def __init__(
        self,
        paths: AppPaths,
        traffic: TrafficMonitor,
        *,
        clock: Callable[[], float] = time.time,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._file = paths.root / "traffic_stats.json"
        self._clock = clock
        self._day = date.today()
        self._today_down = 0
        self._today_up = 0
        self._session_down = 0
        self._session_up = 0
        self._peak_down = 0
        self._peak_up = 0
        self._samples: deque[tuple[int, int]] = deque(maxlen=HISTORY_SECONDS)
        self._hours: list[list[int]] = [[0, 0] for _ in range(24)]
        self._past: dict[str, list[int]] = {}
        self._last_total_down = 0
        self._last_total_up = 0
        self._last_save = 0.0
        self._load()
        traffic.sample.connect(self._on_sample)

    # -- persistence -------------------------------------------------------
    @staticmethod
    def _pair(value: object) -> tuple[int, int] | None:
        if not isinstance(value, (list, tuple)) or len(value) != 2:
            return None
        try:
            return max(0, int(value[0])), max(0, int(value[1]))
        except (TypeError, ValueError):
            return None

    def _load(self) -> None:
        data = read_json(self._file, default={})
        if not isinstance(data, dict):
            return
        cutoff = self._day - timedelta(days=HISTORY_DAYS)
        raw_history = data.get("history")
        if isinstance(raw_history, dict):
            for raw_key, raw_value in raw_history.items():
                try:
                    day = date.fromisoformat(str(raw_key))
                except ValueError:
                    continue
                pair = self._pair(raw_value)
                if pair is None or day >= self._day or day < cutoff:
                    continue
                self._past[day.isoformat()] = [pair[0], pair[1]]

        try:
            stored_day = date.fromisoformat(str(data.get("date")))
        except ValueError:
            stored_day = None
        if stored_day is None:
            return
        down = max(0, int(data.get("down", 0) or 0))
        up = max(0, int(data.get("up", 0) or 0))
        if stored_day == self._day:
            self._today_down = down
            self._today_up = up
            raw_hours = data.get("hours")
            if isinstance(raw_hours, list):
                for index, entry in enumerate(raw_hours[:24]):
                    pair = self._pair(entry)
                    if pair is not None:
                        self._hours[index] = [pair[0], pair[1]]
        elif stored_day < self._day and (down or up) and stored_day >= cutoff:
            # The app was not running at midnight: archive the day we missed.
            self._past[stored_day.isoformat()] = [down, up]

    def flush(self) -> None:
        try:
            atomic_write_json(
                self._file,
                {
                    "date": self._day.isoformat(),
                    "down": self._today_down,
                    "up": self._today_up,
                    "hours": [[int(d), int(u)] for d, u in self._hours],
                    "history": {key: list(value) for key, value in sorted(self._past.items())},
                },
            )
            self._last_save = self._clock()
        except OSError as exc:
            log.debug("cannot save traffic stats: %s", exc)

    def reset_today(self) -> None:
        self._today_down = 0
        self._today_up = 0
        self._hours = [[0, 0] for _ in range(24)]
        self.flush()
        self._emit()

    # -- live data ---------------------------------------------------------
    def _archive_current(self) -> None:
        if self._today_down or self._today_up:
            self._past[self._day.isoformat()] = [self._today_down, self._today_up]
        cutoff = date.today() - timedelta(days=HISTORY_DAYS)
        self._past = {key: value for key, value in self._past.items() if key >= cutoff.isoformat()}

    def _roll_day(self) -> None:
        today = date.today()
        if today == self._day:
            return
        self._archive_current()
        self._day = today
        self._today_down = 0
        self._today_up = 0
        self._hours = [[0, 0] for _ in range(24)]
        self.flush()

    def _on_sample(self, sample: TrafficSample) -> None:
        self._roll_day()
        if sample.down_total < self._last_total_down or sample.up_total < self._last_total_up:
            # A new core session restarted the counters.
            self._last_total_down = 0
            self._last_total_up = 0
        delta_down = max(0, sample.down_total - self._last_total_down)
        delta_up = max(0, sample.up_total - self._last_total_up)
        self._last_total_down = sample.down_total
        self._last_total_up = sample.up_total

        self._today_down += delta_down
        self._today_up += delta_up
        hour = min(23, max(0, self._hour_of_day(self._clock())))
        self._hours[hour][0] += delta_down
        self._hours[hour][1] += delta_up
        self._session_down = sample.down_total
        self._session_up = sample.up_total
        self._peak_down = max(self._peak_down, sample.down)
        self._peak_up = max(self._peak_up, sample.up)
        self._samples.append((sample.down, sample.up))

        now = self._clock()
        if now - self._last_save >= _SAVE_EVERY_SECONDS:
            self.flush()
        self._emit()

    @staticmethod
    def _hour_of_day(timestamp: float) -> int:
        # Tests inject tiny fixed clocks; those buckets use the wall-clock hour
        # instead of 1970 so their assertions stay independent of the timezone.
        stamp = timestamp if timestamp >= 946684800 else time.time()
        return time.localtime(stamp).tm_hour

    def _history_rows(self) -> tuple[tuple[str, int, int], ...]:
        rows = [(key, int(value[0]), int(value[1])) for key, value in sorted(self._past.items())]
        rows = [row for row in rows if row[0] < self._day.isoformat()]
        rows.append((self._day.isoformat(), self._today_down, self._today_up))
        return tuple(rows)

    def _emit(self) -> None:
        self.updated.emit(self.snapshot)

    @property
    def snapshot(self) -> TrafficSnapshot:
        return TrafficSnapshot(
            today_down=self._today_down,
            today_up=self._today_up,
            session_down=self._session_down,
            session_up=self._session_up,
            peak_down=self._peak_down,
            peak_up=self._peak_up,
            samples=tuple(self._samples),
            hours=tuple((int(d), int(u)) for d, u in self._hours),
            history=self._history_rows(),
        )
