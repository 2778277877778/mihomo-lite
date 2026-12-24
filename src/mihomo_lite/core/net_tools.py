"""Public-IP lookup, exit geolocation and download speed measurement through the local proxy."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx

IP_ENDPOINTS = (
    "https://api.ip.sb/ip",
    "https://ifconfig.me/ip",
    "https://ipinfo.io/ip",
)
# Ordered third-party geolocation providers.  Each one is queried through the
# current exit, so the reported location describes the node's public egress,
# not the machine's local network.  No API key is required for these public
# JSON endpoints.
GEO_ENDPOINTS = (
    ("api.ip.sb", "https://api.ip.sb/geoip"),
    ("ipwho.is", "https://ipwho.is/"),
    ("ipapi.co", "https://ipapi.co/json/"),
)
SPEED_ENDPOINT = "https://speed.cloudflare.com/__down?bytes=25000000"
_MAX_SECONDS = 6.0
_MAX_BYTES = 30 * 1024 * 1024


@dataclass(frozen=True)
class IpResult:
    address: str
    source: str
    country: str = ""
    region: str = ""
    city: str = ""
    isp: str = ""
    org: str = ""
    asn: str = ""
    timezone: str = ""
    latitude: float | None = None
    longitude: float | None = None

    @property
    def location(self) -> str:
        """City, region and country, de-duplicated and in coarse-to-fine order."""
        parts: list[str] = []
        seen: set[str] = set()
        for part in (self.city, self.region, self.country):
            text = str(part or "").strip()
            if text and text.casefold() not in seen:
                parts.append(text)
                seen.add(text.casefold())
        return ", ".join(parts)


def _text(data: dict, *keys: str) -> str:
    for key in keys:
        value = data.get(key)
        if value is None or isinstance(value, (dict, list, bool)):
            continue
        text = str(value).strip()
        if text:
            return text
    return ""


def _number(data: dict, *keys: str) -> float | None:
    for key in keys:
        value = data.get(key)
        if value is None or isinstance(value, bool):
            continue
        try:
            return float(value)
        except (TypeError, ValueError):
            continue
    return None


def _split_asn(org: str) -> str:
    first = org.split(" ", 1)[0].strip()
    return first if first.upper().startswith("AS") and first[2:].isdigit() else ""


def _parse_ip_sb(data: object, source: str) -> IpResult | None:
    if not isinstance(data, dict):
        return None
    address = _text(data, "ip")
    if not address:
        return None
    asn = _text(data, "asn")
    organization = _text(data, "asn_organization", "organization")
    return IpResult(
        address=address,
        source=source,
        country=_text(data, "country"),
        region=_text(data, "region"),
        city=_text(data, "city"),
        isp=_text(data, "isp", "organization") or organization,
        org=organization or _text(data, "organization"),
        asn=asn,
        timezone=_text(data, "timezone"),
        latitude=_number(data, "latitude"),
        longitude=_number(data, "longitude"),
    )


def _parse_ipwhois(data: object, source: str) -> IpResult | None:
    if not isinstance(data, dict) or data.get("success") is False:
        return None
    address = _text(data, "ip")
    if not address:
        return None
    connection = data.get("connection")
    if not isinstance(connection, dict):
        connection = {}
    zone = data.get("timezone")
    timezone = (
        _text(zone, "id", "name")
        if isinstance(zone, dict)
        else _text(data, "timezone")
    )
    isp = _text(connection, "isp", "org") or _text(data, "isp", "org")
    return IpResult(
        address=address,
        source=source,
        country=_text(data, "country"),
        region=_text(data, "region"),
        city=_text(data, "city"),
        isp=isp,
        org=_text(connection, "org") or _text(data, "org"),
        asn=_text(connection, "asn"),
        timezone=timezone,
        latitude=_number(data, "latitude"),
        longitude=_number(data, "longitude"),
    )


def _parse_ipapi(data: object, source: str) -> IpResult | None:
    if not isinstance(data, dict) or data.get("error"):
        return None
    address = _text(data, "ip")
    if not address:
        return None
    org = _text(data, "org")
    return IpResult(
        address=address,
        source=source,
        country=_text(data, "country_name", "country"),
        region=_text(data, "region"),
        city=_text(data, "city"),
        isp=org,
        org=org,
        asn=_split_asn(org),
        timezone=_text(data, "timezone"),
        latitude=_number(data, "latitude"),
        longitude=_number(data, "longitude"),
    )


_GEO_PARSERS: dict[str, Callable[[object, str], IpResult | None]] = {
    "api.ip.sb": _parse_ip_sb,
    "ipwho.is": _parse_ipwhois,
    "ipapi.co": _parse_ipapi,
}


def _proxy_url(server: str | None) -> str | None:
    return f"http://{server}" if server else None


def fetch_public_ip(server: str | None, *, timeout: float = 8.0) -> IpResult:
    """Return the public IP as seen through *server* (or directly if None)."""
    last_error = "no endpoint answered"
    with httpx.Client(
        proxy=_proxy_url(server),
        timeout=timeout,
        follow_redirects=True,
        trust_env=False,
    ) as client:
        for url in IP_ENDPOINTS:
            try:
                response = client.get(url)
                if response.status_code >= 400:
                    last_error = f"HTTP {response.status_code}"
                    continue
                text = response.text.strip()
                if 0 < len(text) <= 64 and "\n" not in text:
                    return IpResult(address=text, source=url.split("/")[2])
                last_error = "unexpected response"
            except httpx.HTTPError as exc:
                last_error = str(exc)
    raise RuntimeError(f"could not detect the public IP: {last_error}")


def fetch_ip_details(server: str | None, *, timeout: float = 6.0) -> IpResult:
    """Return the exit IP plus city/region/country and network from a third party.

    Providers are tried in order through the current proxy.  A provider that
    is blocked, rate-limited or returns malformed data is skipped.  If every
    geolocation provider fails, fall back to the plain-IP endpoints so the
    check still reports the address (with an empty location).
    """
    last_error = "no provider answered"
    headers = {
        "Accept": "application/json",
        "User-Agent": "MihomoLite/1.00",
    }
    with httpx.Client(
        proxy=_proxy_url(server),
        timeout=timeout,
        follow_redirects=True,
        trust_env=False,
        headers=headers,
    ) as client:
        for source, url in GEO_ENDPOINTS:
            parser = _GEO_PARSERS.get(source)
            if parser is None:
                continue
            try:
                response = client.get(url)
                if response.status_code >= 400:
                    last_error = f"{source}: HTTP {response.status_code}"
                    continue
                result = parser(response.json(), source)
                if result is not None:
                    return result
                last_error = f"{source}: no location data"
            except (httpx.HTTPError, ValueError) as exc:
                last_error = f"{source}: {exc}"
            except (KeyError, TypeError) as exc:
                last_error = f"{source}: unexpected response ({exc})"
    try:
        return fetch_public_ip(server, timeout=min(timeout, 4.0))
    except RuntimeError:
        raise RuntimeError(f"could not detect the exit IP location: {last_error}") from None


def speed_mbps(total_bytes: int, seconds: float) -> float:
    if total_bytes <= 0 or seconds <= 0:
        return 0.0
    return (total_bytes * 8) / seconds / 1_000_000


def measure_download(
    server: str | None,
    *,
    url: str = SPEED_ENDPOINT,
    max_seconds: float = _MAX_SECONDS,
) -> float:
    """Download for a few seconds and return the average speed in Mbit/s."""
    total = 0
    started = time.monotonic()
    try:
        with httpx.Client(
            proxy=_proxy_url(server),
            timeout=httpx.Timeout(10.0, read=15.0),
            follow_redirects=True,
            trust_env=False,
        ) as client, client.stream("GET", url) as response:
            response.raise_for_status()
            for chunk in response.iter_bytes(chunk_size=64 * 1024):
                total += len(chunk)
                if total >= _MAX_BYTES or time.monotonic() - started >= max_seconds:
                    break
    except httpx.HTTPError as exc:
        raise RuntimeError(f"speed test failed: {exc}") from exc
    return speed_mbps(total, max(time.monotonic() - started, 0.001))
