"""Regression tests for the issues found in the 2026-12 code audit.

Each test pins one specific defect so it cannot silently come back:

1. node names with URL syntax characters must be percent-encoded in API paths
2. a closed API client must surface as ApiError, not a raw RuntimeError
3. stopping the traffic socket must not leave a running QThread behind
4. the system proxy is restored before the traffic socket/core are stopped
5. a cancelled startup retry must not reconnect the user
6. a stale multi-node selection must not block the VPN from connecting
7. is_port_free must not report an occupied port as free on Windows
"""

from __future__ import annotations

import sys
import time

import httpx
import pytest
from PySide6.QtCore import QObject, Signal

from mihomo_lite.config.loader import load_yaml_text
from mihomo_lite.core.connection_manager import ConnectionManager
from mihomo_lite.core.profile_manager import ProfileManager
from mihomo_lite.core.state_manager import SettingsStore
from mihomo_lite.mihomo.api import MihomoAPI
from mihomo_lite.mihomo.websocket import TrafficSocket
from mihomo_lite.models.app_state import ConnectionState
from mihomo_lite.system.proxy import ProxyState
from mihomo_lite.utils.exceptions import ApiError, ConfigError
from mihomo_lite.utils.net import is_port_free

P1 = """
proxies:
  - name: n1
    type: socks5
    server: 127.0.0.1
    port: 1080
proxy-groups:
  - name: G
    type: select
    proxies: [n1, DIRECT]
rules:
  - MATCH,G
"""


class FakeProcess(QObject):
    started = Signal(int)
    stopped = Signal(int, bool)
    output = Signal(str)
    failed = Signal(str)

    def __init__(self, events: list[str] | None = None) -> None:
        super().__init__()
        self.running = False
        self.pid = 0
        self.start_calls = 0
        self.events = events if events is not None else []

    def start(self, core, config, workdir, extra_env=None):
        self.start_calls += 1
        self.running = True
        self.pid = 4242
        self.started.emit(self.pid)
        return True

    def stop(self, **kwargs):
        self.events.append("core_stop")
        self.running = False
        self.stopped.emit(0, False)

    def kill_now(self, *args, **kwargs):
        self.running = False


class FakeProxy:
    def __init__(self, events: list[str] | None = None) -> None:
        self.events = events if events is not None else []

    def owns_system_proxy(self) -> bool:
        return True

    def restore(self) -> bool:
        self.events.append("restore")

    def read(self) -> ProxyState:
        return ProxyState()

    def apply(self, server, bypass=None) -> ProxyState:
        return ProxyState()


class FakeTraffic(QObject):
    sample = Signal(object)
    link_changed = Signal(bool, str)

    def __init__(self, events: list[str] | None = None) -> None:
        super().__init__()
        self.events = events if events is not None else []

    def start(self, port, secret):
        pass

    def stop(self):
        self.events.append("traffic_stop")


class FakeCatalog:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error

    def resolve(self, selected, active_data):
        if self.error is not None:
            raise self.error
        return [], []


def _connection(paths, *, catalog=None, proxy=None, events=None):
    events = events if events is not None else []
    settings = SettingsStore(paths)
    settings.load()
    profiles = ProfileManager(paths)
    profiles.import_text(P1, name="First")
    connection = ConnectionManager(
        paths,
        settings,
        profiles,
        process=FakeProcess(events),
        proxy=proxy or FakeProxy(events),
        catalog=catalog or FakeCatalog(),
        traffic=FakeTraffic(events),
    )
    return connection, settings, profiles


# 1 ---------------------------------------------------------------------
def test_api_paths_percent_encode_node_names():
    seen: list[httpx.URL] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url)
        return httpx.Response(200, json={"delay": 12})

    client = httpx.Client(
        transport=httpx.MockTransport(handler), base_url="http://127.0.0.1:9090"
    )
    api = MihomoAPI("http://127.0.0.1:9090", "s", client=client)
    api.proxy_delay("a?b/c#d%e", "http://example.invalid")
    api.group_delay("g?x/#y", "http://example.invalid")
    api.select_proxy("g?x/#y", "node")
    raw_paths = [url.raw_path.partition(b"?")[0].decode() for url in seen]
    assert "%3F" in raw_paths[0] and "%2F" in raw_paths[0] and "%23" in raw_paths[0]
    assert "%25" in raw_paths[0]
    assert raw_paths[0].endswith("/delay")
    assert raw_paths[1].startswith("/group/g%3Fx")
    assert raw_paths[2].startswith("/proxies/g%3Fx")
    # the node name travels in the JSON body and must stay verbatim
    assert seen[2].query == b""


# 2 ---------------------------------------------------------------------
def test_closed_api_client_raises_api_error_not_runtime_error():
    client = httpx.Client(base_url="http://127.0.0.1:9090")
    api = MihomoAPI("http://127.0.0.1:9090", "s", client=client)
    client.close()
    with pytest.raises(ApiError) as info:
        api.version()
    assert "closed" in str(info.value)


# 3 ---------------------------------------------------------------------
def test_traffic_socket_stop_is_prompt_and_joins(qapp):
    socket = TrafficSocket(1, "secret")  # nothing listens here: backoff loop
    socket.start()
    time.sleep(1.4)  # inside the reconnect backoff
    started = time.monotonic()
    stopped = socket.wait(0) is False  # still running before stop
    socket.stop_and_wait(2000)
    elapsed = time.monotonic() - started
    assert stopped
    assert not socket.isRunning(), "stop_and_wait must join the thread"
    assert elapsed < 2.0, f"stopping the socket blocked for {elapsed:.2f}s"


# 4 ---------------------------------------------------------------------
def test_proxy_is_restored_before_traffic_socket_and_core_stop(paths, qapp):
    events: list[str] = []
    connection, _settings, _profiles = _connection(paths, events=events)
    connection._process.running = True
    connection._set_state(ConnectionState.CONNECTED)
    connection.disconnect()
    assert events[:3] == ["restore", "traffic_stop", "core_stop"]
    assert connection.state is ConnectionState.STOPPED


# 5 ---------------------------------------------------------------------
def test_cancelled_startup_retry_does_not_reconnect(paths, qapp):
    connection, _settings, _profiles = _connection(paths)
    token = connection._retry_token
    connection.disconnect()  # cancels the pending retry by bumping the token
    assert connection._retry_token != token
    connection._retry_connect(token)
    assert connection._process.start_calls == 0
    assert connection.state is ConnectionState.STOPPED


# 6 ---------------------------------------------------------------------
def test_stale_multi_node_selection_falls_back_instead_of_failing(paths, qapp):
    catalog = FakeCatalog(ConfigError("node 'x' is no longer available"))
    connection, settings, _profiles = _connection(paths, catalog=catalog)
    settings.update(download_multithreaded=True, download_multi_node=True)
    warnings: list[str] = []
    connection.warning.connect(warnings.append)
    data = load_yaml_text(P1, source="p")
    listeners, proxies = connection._download_plan(
        data, settings.current, mixed_port=1000, api_port=1001
    )
    assert listeners == ()
    assert proxies == []
    assert warnings and "ignored" in warnings[-1]


# 7 ---------------------------------------------------------------------
@pytest.mark.skipif(sys.platform != "win32", reason="Windows SO_REUSEADDR semantics")
def test_port_probe_detects_reuseaddr_occupied_port():
    import socket

    holder = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    holder.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    holder.bind(("127.0.0.1", 0))
    port = holder.getsockname()[1]
    try:
        assert is_port_free(port) is False
    finally:
        holder.close()
