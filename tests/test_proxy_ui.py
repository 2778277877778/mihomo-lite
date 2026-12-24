"""Offscreen tests for the proxy history and batch-test UI."""

from __future__ import annotations

from types import SimpleNamespace

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QAbstractItemView

from mihomo_lite.core import net_tools
from mihomo_lite.core.net_tools import IpResult
from mihomo_lite.models.app_state import AppSettings, ConnectionState
from mihomo_lite.models.proxy import ProxyGroup, ProxyNode
from mihomo_lite.ui.proxy_page import ProxyPage


class FakeProxy(QObject):
    groups_updated = Signal(object, object)
    delays_updated = Signal(object)
    selection_changed = Signal(str, str)
    failed = Signal(str)
    node_stats = Signal(object)
    mode_changed = Signal(str)
    batch_delay_started = Signal(int)
    batch_delay_progress = Signal(int, int)
    batch_delay_finished = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self.batch_running = False
        self.nodes: dict[str, ProxyNode] = {}
        self.selected: list[tuple[str, str]] = []

    def refresh(self) -> None:
        pass

    def select(self, group: str, node: str) -> None:
        self.selected.append((group, node))


class FakeConnection(QObject):
    state_changed = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self.state = ConnectionState.CONNECTED

    @property
    def is_connected(self) -> bool:
        return True

    @property
    def session(self) -> object:
        return SimpleNamespace(proxy_server="127.0.0.1:1")


class FakeSettings:
    def __init__(self) -> None:
        self.current = AppSettings()
        self.updates: list[dict] = []

    def update(self, **changes: object) -> AppSettings:
        self.updates.append(dict(changes))
        data = self.current.model_dump()
        data.update(changes)
        self.current = AppSettings.model_validate(data)
        return self.current


class FakeProfiles:
    def active_profile(self) -> object:
        return None


def _page(qtbot):
    proxy = FakeProxy()
    settings = FakeSettings()
    services = SimpleNamespace(
        proxy=proxy,
        connection=FakeConnection(),
        settings=settings,
        profiles=FakeProfiles(),
        runner=None,
    )
    page = ProxyPage(services)
    qtbot.addWidget(page)
    page.show()
    qtbot.wait(20)
    group = ProxyGroup(
        name="G", type="Selector", now="node-a", members=["node-a", "node-b", "DIRECT"]
    )
    group.delays.update({"node-a": 100, "node-b": 200})
    nodes = {"node-a": ProxyNode("node-a"), "node-b": ProxyNode("node-b")}
    page._on_groups([group], nodes)
    return page, proxy, settings, group


def test_node_list_uses_pixel_scrolling_and_uniform_items(qtbot):
    page, _proxy, _settings, _group = _page(qtbot)
    assert page._node_list.verticalScrollMode() == QAbstractItemView.ScrollMode.ScrollPerPixel
    assert page._node_list.uniformItemSizes()


def test_sort_checkbox_has_no_focus_frame(qtbot):
    page, _proxy, _settings, _group = _page(qtbot)
    assert page._sort_check.focusPolicy() == Qt.FocusPolicy.NoFocus


def test_selecting_a_node_updates_the_detail_panel(qtbot):
    page, _proxy, _settings, _group = _page(qtbot)
    page._node_list.setCurrentRow(1)
    qtbot.wait(10)
    assert page._detail_name.full_text() == "node-b"
    assert page._use_button.isEnabled()
    assert not page._node_list.item(1).icon().isNull()
    assert page._node_list.item(0).icon().isNull()
    checked = page._chip_group.checkedButton()
    assert checked is not None and not checked.icon().isNull()


def test_previous_node_button_switches_back(qtbot):
    page, proxy, settings, group = _page(qtbot)
    page._apply_item(page._node_list.item(1))
    assert proxy.selected[-1] == ("G", "node-b")
    assert settings.current.last_proxy_nodes == {"G": "node-a"}
    assert page._previous_button.isEnabled()

    page._use_previous_node()
    assert proxy.selected[-1] == ("G", "node-a")
    assert group.now == "node-a"
    assert settings.current.last_proxy_nodes == {"G": "node-b"}


def test_sort_by_latency_orders_nodes(qtbot):
    page, _proxy, _settings, _group = _page(qtbot)
    page._sort_check.setChecked(True)
    labels = [page._node_list.item(i).text() for i in range(page._node_list.count())]
    assert labels[0].startswith("●  node-a")
    assert "node-b" in labels[1]


def test_check_ip_card_shows_city_and_network(qtbot):
    page, _proxy, _settings, _group = _page(qtbot)
    result = IpResult(
        address="203.0.113.7",
        source="ipwho.is",
        country="United States",
        region="California",
        city="Los Angeles",
        isp="Example ISP",
        org="Example Network",
        asn="64500",
        timezone="America/Los_Angeles",
        latitude=34.05,
        longitude=-118.24,
    )

    page._apply_ip_result(result)

    assert "203.0.113.7" in page._ip_value.text()
    assert "Los Angeles" in page._ip_value.text()
    assert "California" in page._ip_value.text()
    assert "Example ISP" in page._ip_detail.text()
    assert "AS64500" in page._ip_detail.text()
    assert "ipwho.is" in page._ip_source.text()
    assert "Location: Los Angeles" in page._ip_panel.toolTip()


def test_check_ip_queries_geolocation_provider(qtbot):
    page, _proxy, _settings, _group = _page(qtbot)

    class Runner:
        def __init__(self) -> None:
            self.fn = None
            self.args = None
            self.on_success = None

        def submit(self, fn, args=(), kwargs=None, on_success=None, on_error=None):
            self.fn = fn
            self.args = args
            self.on_success = on_success

    runner = Runner()
    page._services.runner = runner
    page._check_ip()

    assert runner.fn is net_tools.fetch_ip_details
    assert runner.args == ("127.0.0.1:1",)
    assert page._ip_busy is True
    assert "Checking" in page._ip_value.text()
    runner.on_success(
        IpResult(
            address="198.51.100.9",
            source="ipwho.is",
            city="Tokyo",
            country="Japan",
        )
    )
    assert page._ip_busy is False
    assert "198.51.100.9" in page._ip_value.text()
    assert "Tokyo" in page._ip_value.text()
    assert page._ip_button.isEnabled()
