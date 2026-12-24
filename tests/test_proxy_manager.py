"""Batch latency tests and proxy history persistence."""

from __future__ import annotations

import threading

from mihomo_lite.core.proxy_manager import ProxyManager
from mihomo_lite.core.state_manager import SettingsStore
from mihomo_lite.models.app_state import AppSettings
from mihomo_lite.models.proxy import ProxyGroup, ProxyNode
from mihomo_lite.utils.tasks import TaskRunner


class FakeAPI:
    def proxy_delay(self, name: str, url: str, *, timeout_ms: int = 5000) -> int:
        return {"a": 120, "b": 240, "bad": 0}.get(name, 0)


def test_batch_latency_tests_all_nodes_and_updates_groups(qapp, qtbot):
    manager = ProxyManager(lambda: FakeAPI(), TaskRunner())
    group = ProxyGroup(name="G", type="Selector", now="a", members=["a", "b", "DIRECT"])
    manager._nodes = {"a": ProxyNode("a"), "b": ProxyNode("b")}
    manager._groups = [group]
    finished: list[object] = []
    manager.batch_delay_finished.connect(finished.append)

    assert manager.test_all_delays() is True
    qtbot.waitUntil(lambda: bool(finished), timeout=5000)

    assert manager.batch_running is False
    assert finished[0] == {"a": 120, "b": 240}
    assert manager.stats["a"]["delay"] == 120
    assert len(manager.stats["a"]["history"]) == 1
    assert group.delays["a"] == 120
    assert group.delays["b"] == 240


def test_batch_latency_ignores_a_failing_node(qapp, qtbot):
    class FlakyAPI(FakeAPI):
        def proxy_delay(self, name: str, url: str, *, timeout_ms: int = 5000) -> int:
            if name == "bad":
                raise RuntimeError("timeout")
            return super().proxy_delay(name, url, timeout_ms=timeout_ms)

    manager = ProxyManager(lambda: FlakyAPI(), TaskRunner())
    manager._nodes = {"a": ProxyNode("a"), "bad": ProxyNode("bad")}
    finished: list[object] = []
    manager.batch_delay_finished.connect(finished.append)

    assert manager.test_all_delays() is True
    qtbot.waitUntil(lambda: bool(finished), timeout=5000)
    assert finished[0] == {"a": 120}


def test_last_proxy_nodes_are_persisted(paths, qapp):
    store = SettingsStore(paths)
    store.load()
    store.update(last_proxy_nodes={"G": "node-a"})

    reopened = SettingsStore(paths)
    loaded = reopened.load()
    assert loaded.last_proxy_nodes == {"G": "node-a"}
    assert AppSettings().last_proxy_nodes == {}


def test_batch_latency_uses_one_group_request_for_covered_nodes(qapp, qtbot):
    class GroupAPI(FakeAPI):
        def __init__(self) -> None:
            self.group_calls: list[str] = []
            self.proxy_calls: list[str] = []

        def group_delay(self, group: str, url: str, *, timeout_ms: int = 5000) -> dict[str, int]:
            self.group_calls.append(group)
            return {"a": 111, "b": 222, "DIRECT": 0}

        def proxy_delay(self, name: str, url: str, *, timeout_ms: int = 5000) -> int:
            self.proxy_calls.append(name)
            return 999

    api = GroupAPI()
    manager = ProxyManager(lambda: api, TaskRunner())
    group = ProxyGroup(name="G", type="Selector", now="a", members=["a", "b", "DIRECT"])
    manager._nodes = {"a": ProxyNode("a"), "b": ProxyNode("b")}
    manager._groups = [group]
    finished: list[object] = []
    manager.batch_delay_finished.connect(finished.append)

    assert manager.test_all_delays() is True
    qtbot.waitUntil(lambda: bool(finished), timeout=5000)

    assert api.group_calls == ["G"]
    assert api.proxy_calls == []
    assert finished[0] == {"a": 111, "b": 222}
    assert manager.stats["a"]["history"] == [111]
    assert group.delays == {"a": 111, "b": 222}


def test_batch_latency_falls_back_to_parallel_probes_when_group_fails(qapp, qtbot):
    class GroupFailureAPI(FakeAPI):
        def __init__(self) -> None:
            self.group_calls = 0
            self.proxy_calls: list[str] = []

        def group_delay(self, group: str, url: str, *, timeout_ms: int = 5000) -> dict[str, int]:
            self.group_calls += 1
            raise RuntimeError("nested group unsupported")

        def proxy_delay(self, name: str, url: str, *, timeout_ms: int = 5000) -> int:
            self.proxy_calls.append(name)
            return 120

    api = GroupFailureAPI()
    manager = ProxyManager(lambda: api, TaskRunner())
    manager._nodes = {"a": ProxyNode("a"), "b": ProxyNode("b")}
    manager._groups = [
        ProxyGroup(name="G", type="Selector", now="a", members=["a", "b"])
    ]
    finished: list[object] = []
    manager.batch_delay_finished.connect(finished.append)

    assert manager.test_all_delays() is True
    qtbot.waitUntil(lambda: bool(finished), timeout=5000)

    assert api.group_calls == 1
    assert sorted(api.proxy_calls) == ["a", "b"]
    assert finished[0] == {"a": 120, "b": 120}


def test_batch_latency_runs_all_fallback_probes_concurrently(qapp, qtbot):
    class SlowAPI(FakeAPI):
        def __init__(self) -> None:
            self.barrier = threading.Barrier(4, timeout=3)

        def proxy_delay(self, name: str, url: str, *, timeout_ms: int = 5000) -> int:
            self.barrier.wait()
            return 80

    api = SlowAPI()
    manager = ProxyManager(lambda: api, TaskRunner())
    manager._nodes = {name: ProxyNode(name) for name in ("a", "b", "c", "d")}
    finished: list[object] = []
    manager.batch_delay_finished.connect(finished.append)

    assert manager.test_all_delays() is True
    qtbot.waitUntil(lambda: bool(finished), timeout=5000)

    assert finished[0] == {"a": 80, "b": 80, "c": 80, "d": 80}
