from mihomo_lite.core import net_tools


def test_speed_mbps_math():
    assert net_tools.speed_mbps(1_000_000, 1.0) == 8.0
    assert net_tools.speed_mbps(0, 1.0) == 0.0
    assert net_tools.speed_mbps(1000, 0) == 0.0


def test_fetch_public_ip_uses_the_first_answer(monkeypatch):
    class Response:
        status_code = 200
        text = "203.0.113.7\n"

    class Client:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def get(self, url):
            return Response()

    monkeypatch.setattr(net_tools.httpx, "Client", Client)
    result = net_tools.fetch_public_ip("127.0.0.1:7890")
    assert result.address == "203.0.113.7"
    assert result.source == "api.ip.sb"


def test_fetch_public_ip_reports_failure(monkeypatch):
    class Client:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def get(self, url):
            raise net_tools.httpx.ConnectError("refused")

    monkeypatch.setattr(net_tools.httpx, "Client", Client)
    try:
        net_tools.fetch_public_ip(None)
    except RuntimeError as exc:
        assert "could not detect" in str(exc)
    else:
        raise AssertionError("expected RuntimeError")


def test_fetch_ip_details_parses_city_region_and_network(monkeypatch):
    class Response:
        status_code = 200

        def json(self):
            return {
                "ip": "203.0.113.7",
                "city": "Los Angeles",
                "region": "California",
                "country": "United States",
                "isp": "Example ISP",
                "asn_organization": "Example Network",
                "asn": 64500,
                "timezone": "America/Los_Angeles",
                "latitude": 34.05,
                "longitude": -118.24,
            }

    class Client:
        def __init__(self, *args, **kwargs):
            self.headers = kwargs.get("headers", {})

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def get(self, url):
            assert url == "https://api.ip.sb/geoip"
            return Response()

    monkeypatch.setattr(net_tools.httpx, "Client", Client)
    result = net_tools.fetch_ip_details("127.0.0.1:7890")

    assert result.address == "203.0.113.7"
    assert result.source == "api.ip.sb"
    assert result.location == "Los Angeles, California, United States"
    assert result.isp == "Example ISP"
    assert result.org == "Example Network"
    assert result.asn == "64500"
    assert result.timezone == "America/Los_Angeles"
    assert result.latitude == 34.05
    assert result.longitude == -118.24


def test_fetch_ip_details_falls_back_to_next_provider(monkeypatch):
    requested: list[str] = []

    class Response:
        def __init__(self, status: int, payload: dict | None = None) -> None:
            self.status_code = status
            self._payload = payload

        def json(self):
            return self._payload

    class Client:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def get(self, url):
            requested.append(url)
            if url.endswith("/geoip"):
                return Response(503)
            if "ipwho.is" in url:
                return Response(
                    200,
                    {
                        "success": True,
                        "ip": "198.51.100.9",
                        "city": "Tokyo",
                        "region": "Tokyo",
                        "country": "Japan",
                        "connection": {"asn": 64501, "org": "Example JP", "isp": "JP ISP"},
                        "timezone": {"id": "Asia/Tokyo"},
                    },
                )
            raise AssertionError(f"unexpected provider: {url}")

    monkeypatch.setattr(net_tools.httpx, "Client", Client)
    result = net_tools.fetch_ip_details(None)

    assert requested == ["https://api.ip.sb/geoip", "https://ipwho.is/"]
    assert result.address == "198.51.100.9"
    assert result.source == "ipwho.is"
    assert result.location == "Tokyo, Japan"
    assert result.isp == "JP ISP"
    assert result.org == "Example JP"
    assert result.asn == "64501"
    assert result.timezone == "Asia/Tokyo"


def test_fetch_ip_details_reports_failure_when_every_provider_is_down(monkeypatch):
    class Client:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def get(self, url):
            raise net_tools.httpx.ConnectError("blocked")

    monkeypatch.setattr(net_tools.httpx, "Client", Client)
    try:
        net_tools.fetch_ip_details(None)
    except RuntimeError as exc:
        assert "exit IP location" in str(exc)
    else:
        raise AssertionError("expected RuntimeError")
