"""Minimal synchronous client for the Mihomo REST API.

The client is synchronous on purpose: every call is cheap and the GUI runs it
from a worker thread, which keeps the dependency surface small (no qasync).
"""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import quote

import httpx

from mihomo_lite.utils.exceptions import ApiError

log = logging.getLogger(__name__)


def _segment(value: str) -> str:
    """Percent-encode one URL path segment.

    Node and group names are user data: a name containing "?", "#" or "/" would
    otherwise change the endpoint that is being called (httpx keeps those
    characters as URL syntax), so "/proxies/a?b/delay" silently hits
    "/proxies/a" and the request fails or touches the wrong node.
    """
    return quote(str(value), safe="")


class MihomoAPI:
    def __init__(
        self,
        base_url: str,
        secret: str,
        *,
        timeout: float = 5.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._secret = secret
        self._owns_client = client is None
        if client is None:
            self._client = httpx.Client(
                base_url=self.base_url,
                headers={"Authorization": f"Bearer {secret}"},
                timeout=timeout,
                # The controller is always loopback. On Windows urllib picks up
                # the WinINET proxy here, which would send 127.0.0.1 API calls
                # to an unrelated local proxy port (or fail if it is down).
                trust_env=False,
            )
        else:
            self._client = client
            self._client.headers.setdefault("Authorization", f"Bearer {secret}")

    def __enter__(self) -> MihomoAPI:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    # -- low level ---------------------------------------------------------
    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            response = self._client.request(method, path, **kwargs)
        except httpx.TimeoutException as exc:
            raise ApiError(f"core API timed out: {path}") from exc
        except httpx.ConnectError as exc:
            raise ApiError("the Mihomo core API is not reachable") from exc
        except httpx.HTTPError as exc:
            raise ApiError(f"core API request failed: {exc}") from exc
        except RuntimeError as exc:
            # httpx raises RuntimeError when the shared client was closed by a
            # disconnect while this background request was still in flight.
            raise ApiError(f"the core API client was closed for {path}") from exc

        if response.status_code >= 400:
            detail = response.text.strip()[:200]
            raise ApiError(
                f"core API returned HTTP {response.status_code} for {path}"
                + (f": {detail}" if detail else ""),
                status=response.status_code,
            )
        if not response.content:
            return None
        try:
            return response.json()
        except ValueError as exc:
            raise ApiError(f"core API returned invalid JSON for {path}") from exc

    # -- endpoints ---------------------------------------------------------
    def version(self) -> dict[str, Any]:
        data = self._request("GET", "/version")
        return data if isinstance(data, dict) else {}

    def configs(self) -> dict[str, Any]:
        data = self._request("GET", "/configs")
        return data if isinstance(data, dict) else {}

    def proxies(self) -> dict[str, Any]:
        data = self._request("GET", "/proxies")
        return data if isinstance(data, dict) else {}

    def connections(self) -> dict[str, Any]:
        data = self._request("GET", "/connections")
        return data if isinstance(data, dict) else {}

    def select_proxy(self, group: str, name: str) -> None:
        self._request("PUT", f"/proxies/{_segment(group)}", json={"name": name})

    def proxy_delay(self, name: str, url: str, *, timeout_ms: int = 5000) -> int:
        data = self._request(
            "GET",
            f"/proxies/{_segment(name)}/delay",
            params={"url": url, "timeout": timeout_ms},
            # The core's own probe timeout is timeout_ms; allow extra time for
            # connection setup/queueing so a slow node is reported by the core
            # instead of the client aborting the loopback request early.
            timeout=max(8.0, timeout_ms / 1000.0 + 5.0),
        )
        if isinstance(data, dict):
            try:
                return int(data.get("delay", 0))
            except (TypeError, ValueError):
                return 0
        return 0

    def group_delay(self, group: str, url: str, *, timeout_ms: int = 5000) -> dict[str, int]:
        data = self._request(
            "GET",
            f"/group/{_segment(group)}/delay",
            params={"url": url, "timeout": timeout_ms},
            # A group test fans out to every member inside the core and only
            # returns once the whole batch has finished.
            timeout=max(15.0, timeout_ms / 1000.0 + 10.0),
        )
        result: dict[str, int] = {}
        if isinstance(data, dict):
            for key, value in data.items():
                try:
                    result[str(key)] = int(value)
                except (TypeError, ValueError):
                    continue
        return result

    def set_mode(self, mode: str) -> None:
        mode = mode.lower()
        if mode not in {"rule", "global", "direct"}:
            raise ApiError(f"unsupported outbound mode: {mode}")
        self._request("PATCH", "/configs", json={"mode": mode})

    def close_connections(self) -> None:
        self._request("DELETE", "/connections")

    def reload_config(self, path: str) -> None:
        self._request("PUT", "/configs", json={"path": path, "force": True})
