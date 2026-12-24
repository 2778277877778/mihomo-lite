"""Proxy groups, node selection and latency tests."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, Signal

from mihomo_lite.mihomo.api import MihomoAPI
from mihomo_lite.models.proxy import ProxyGroup, ProxyNode, parse_proxies
from mihomo_lite.utils.tasks import TaskRunner

DEFAULT_DELAY_URL = "http://www.gstatic.com/generate_204"

log = logging.getLogger(__name__)


class ProxyManager(QObject):
    groups_updated = Signal(object, object)  # list[ProxyGroup], dict[str, ProxyNode]
    delays_updated = Signal(object)  # dict[str, int]
    selection_changed = Signal(str, str)
    failed = Signal(str)
    node_stats = Signal(object)  # {name: {"delay": ms, "jitter": ms}}
    mode_changed = Signal(str)
    batch_delay_started = Signal(int)
    batch_delay_progress = Signal(int, int)
    batch_delay_result = Signal(str, int)
    batch_delay_finished = Signal(object)

    def __init__(
        self,
        api_provider: Callable[[], MihomoAPI | None],
        runner: TaskRunner,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._api_provider = api_provider
        self._runner = runner
        self._groups: list[ProxyGroup] = []
        self._nodes: dict[str, ProxyNode] = {}
        self._history: dict[str, list[int]] = {}
        self._stats: dict[str, dict[str, int]] = {}
        self._mode = ""
        self._batch_running = False
        self.batch_delay_result.connect(self._on_batch_delay_result)

    @property
    def groups(self) -> list[ProxyGroup]:
        return list(self._groups)

    @property
    def nodes(self) -> dict[str, ProxyNode]:
        return dict(self._nodes)

    def refresh(self) -> None:
        api = self._api_provider()
        if api is None:
            return
        self._runner.submit(
            api.proxies,
            on_success=self._on_proxies,
            on_error=self.failed.emit,
        )

    def _on_proxies(self, payload: object) -> None:
        if not isinstance(payload, dict):
            return
        if self._api_provider() is None:
            # The result arrived after a disconnect; do not repopulate the page.
            return
        groups, nodes = parse_proxies(payload)
        self._groups = groups
        self._nodes = nodes
        log.info("loaded %s proxy groups and %s nodes", len(groups), len(nodes))
        self.groups_updated.emit(groups, nodes)

    def _record_delays(self, delays: dict[str, int]) -> None:
        for name, delay in delays.items():
            if delay <= 0:
                continue
            samples = self._history.setdefault(name, [])
            samples.append(delay)
            del samples[:-60]
            window = samples[-5:]
            jitter = max(window) - min(window) if len(window) > 1 else 0
            average = int(sum(window) / len(window))
            self._stats[name] = {
                "delay": delay,
                "jitter": jitter,
                "average": average,
                "history": list(samples),
            }

    @property
    def stats(self) -> dict[str, dict[str, int]]:
        return dict(self._stats)

    @property
    def batch_running(self) -> bool:
        return self._batch_running

    @property
    def mode(self) -> str:
        return self._mode

    def load_config(self) -> None:
        api = self._api_provider()
        if api is None:
            return

        def _ok(result: object) -> None:
            if isinstance(result, dict) and result.get("mode"):
                self._mode = str(result["mode"]).lower()
                self.mode_changed.emit(self._mode)

        self._runner.submit(api.configs, on_success=_ok, on_error=self.failed.emit)

    def set_mode(self, mode: str) -> None:
        api = self._api_provider()
        if api is None:
            return

        def _ok(_result: object) -> None:
            self._mode = mode
            self.mode_changed.emit(mode)

        self._runner.submit(
            api.set_mode, args=(mode,), on_success=_ok, on_error=self.failed.emit
        )

    def test_node_delay(self, name: str, url: str = DEFAULT_DELAY_URL, *, timeout_ms: int = 5000) -> None:
        api = self._api_provider()
        if api is None or not name:
            return

        def _ok(delay: object) -> None:
            try:
                value = int(delay)  # type: ignore[arg-type]
            except (TypeError, ValueError):
                return
            if value > 0:
                self._record_delays({name: value})
                self.node_stats.emit(dict(self._stats))

        self._runner.submit(
            api.proxy_delay,
            args=(name, url),
            kwargs={"timeout_ms": timeout_ms},
            on_success=_ok,
            on_error=lambda _message: None,
        )

    def select(self, group: str, name: str) -> None:
        api = self._api_provider()
        if api is None:
            return

        def _ok(_: object) -> None:
            self.selection_changed.emit(group, name)
            self.refresh()

        self._runner.submit(
            api.select_proxy,
            args=(group, name),
            on_success=_ok,
            on_error=self.failed.emit,
        )

    def test_all_delays(self) -> bool:
        """Probe every loaded node in one pass and publish partial results.

        A single Mihomo ``/group/{name}/delay`` request lets the core test all
        members of the largest covering group concurrently.  Any nodes not
        covered by that group are probed directly in a bounded thread pool, so
        a large selector group finishes in one core round-trip instead of one
        loopback request per node.  If the group endpoint is unavailable or
        rejects nested groups, every remaining node falls back to the parallel
        per-node probes.
        """
        api = self._api_provider()
        names = sorted(self._nodes)
        if api is None or not names or self._batch_running:
            return False
        self._batch_running = True
        total = len(names)
        # Snapshot on the caller thread; the proxy list may be replaced when a
        # refresh completes while the worker is running.
        group_members = [
            (group.name, tuple(group.members)) for group in self._groups if group.members
        ]
        self.batch_delay_started.emit(total)

        def work() -> dict[str, int]:
            results: dict[str, int] = {}
            done = 0
            lock = threading.Lock()

            def record(name: str, delay: int) -> None:
                nonlocal done
                delay = max(0, int(delay))
                results[name] = delay
                if delay > 0:
                    self.batch_delay_result.emit(name, delay)
                with lock:
                    done += 1
                    current = done
                self.batch_delay_progress.emit(current, total)

            def probe(name: str) -> None:
                try:
                    delay = int(
                        api.proxy_delay(name, DEFAULT_DELAY_URL, timeout_ms=3000)
                    )
                except Exception:  # noqa: BLE001 - one dead node must not stop the batch
                    delay = 0
                record(name, delay)

            pending = list(names)
            pending_set = set(pending)
            best_name = ""
            best_covered: tuple[str, ...] = ()
            for group_name, members in group_members:
                covered = tuple(
                    name for name in dict.fromkeys(members) if name in pending_set
                )
                if len(covered) > len(best_covered):
                    best_name = group_name
                    best_covered = covered

            group_probe = getattr(api, "group_delay", None)
            if callable(group_probe) and len(best_covered) >= 2:
                try:
                    payload = group_probe(
                        best_name, DEFAULT_DELAY_URL, timeout_ms=3000
                    )
                except Exception:  # noqa: BLE001 - fall back to per-node probes
                    payload = None
                if isinstance(payload, dict):
                    for name in best_covered:
                        if name not in payload:
                            continue
                        try:
                            delay = int(payload[name])
                        except (TypeError, ValueError):
                            delay = 0
                        if name in pending:
                            pending.remove(name)
                            record(name, delay)

            # Delay probes are independent loopback requests; run the whole
            # remainder concurrently (capped to avoid flooding a huge
            # subscription with hundreds of simultaneous requests).
            if pending:
                with ThreadPoolExecutor(
                    max_workers=min(96, len(pending)), thread_name_prefix="proxy-delay"
                ) as pool:
                    list(pool.map(probe, pending))
            return results

        self._runner.submit(
            work,
            on_success=self._on_all_delays_done,
            on_error=self._on_all_delays_failed,
        )
        return True

    def _on_batch_delay_result(self, name: str, delay: int) -> None:
        if delay <= 0:
            return
        self._record_delays({name: delay})
        self._apply_delays_to_groups({name: delay})
        self.node_stats.emit(dict(self._stats))

    def _apply_delays_to_groups(self, delays: dict[str, int]) -> None:
        for group in self._groups:
            for member in group.members:
                if member in delays:
                    group.delays[member] = delays[member]

    def _on_all_delays_done(self, results: object) -> None:
        self._batch_running = False
        if self._api_provider() is None:
            # Disconnected while the batch was running: drop the stale result
            # instead of repopulating the proxy page.
            self.batch_delay_finished.emit({})
            return
        parsed: dict[str, int] = {}
        if isinstance(results, dict):
            for name, delay in results.items():
                try:
                    parsed[str(name)] = max(0, int(delay))
                except (TypeError, ValueError):
                    continue
        valid = {name: delay for name, delay in parsed.items() if delay > 0}
        if parsed:
            # Include zero results so nodes that just timed out stop showing
            # a stale latency from an earlier probe.  History is recorded once
            # per successful result in _on_batch_delay_result.
            self._apply_delays_to_groups(parsed)
        self.groups_updated.emit(self._groups, self._nodes)
        self.node_stats.emit(dict(self._stats))
        self.batch_delay_finished.emit(valid)

    def _on_all_delays_failed(self, message: str) -> None:
        self._batch_running = False
        self.failed.emit(message)
        self.batch_delay_finished.emit({})

    def test_group_delay(
        self, group: str, url: str = DEFAULT_DELAY_URL, timeout_ms: int = 5000
    ) -> None:
        api = self._api_provider()
        if api is None:
            return

        def _ok(result: object) -> None:
            if isinstance(result, dict):
                self.delays_updated.emit(result)
                self._record_delays(result)
                for existing in self._groups:
                    if existing.name == group:
                        existing.delays.update(result)
                self.groups_updated.emit(self._groups, self._nodes)
                self.node_stats.emit(dict(self._stats))

        self._runner.submit(
            api.group_delay,
            args=(group, url),
            kwargs={"timeout_ms": timeout_ms},
            on_success=_ok,
            on_error=self.failed.emit,
        )
