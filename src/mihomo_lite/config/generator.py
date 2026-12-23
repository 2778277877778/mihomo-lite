"""Turn an imported profile into a safe runtime configuration.

The original profile is never modified: every override happens on a deep copy
that is written to runtime/generated.yaml.
"""

from __future__ import annotations

import copy
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from mihomo_lite.config.defaults import MANAGED_KEYS
from mihomo_lite.config.download_listeners import DownloadListener
from mihomo_lite.config.rules import default_policy, has_final_match
from mihomo_lite.utils.exceptions import ConfigError
from mihomo_lite.utils.fs import atomic_write_text

# Tailscale coexistence: the Tailnet owns 100.64.0.0/10 (and its IPv6 ULA
# range), so TUN auto-route must never capture it, its names must never get
# fake IPs, and anything that still enters the TUN goes DIRECT.
TAILSCALE_ROUTE_EXCLUDES = ["100.64.0.0/10", "fd7a:115c:a1e0::/48"]
TAILSCALE_FAKE_IP_FILTER = ["+.ts.net", "+.tailscale.com", "+.tailscale.io"]
TAILSCALE_DIRECT_RULES = [
    "IP-CIDR,100.64.0.0/10,DIRECT,no-resolve",
    "IP-CIDR6,fd7a:115c:a1e0::/48,DIRECT,no-resolve",
    "DOMAIN-SUFFIX,ts.net,DIRECT",
    "DOMAIN-SUFFIX,tailscale.com,DIRECT",
    "DOMAIN-SUFFIX,tailscale.io,DIRECT",
    "PROCESS-NAME,tailscaled.exe,DIRECT",
    "PROCESS-NAME,tailscale-ipn.exe,DIRECT",
]


@dataclass
class GeneratedConfig:
    data: dict[str, Any]
    notes: list[str] = field(default_factory=list)

    def to_yaml(self) -> str:
        return yaml.safe_dump(self.data, allow_unicode=True, sort_keys=False, width=120)


def _local_dns(dns: Any) -> Any:
    if not isinstance(dns, dict):
        return dns
    listen = str(dns.get("listen", ""))
    if listen and not listen.startswith(("127.", "localhost", "[::1]", "::1")):
        dns = dict(dns)
        dns["listen"] = "127.0.0.1:0"
    return dns


def generate_runtime_config(
    profile: dict[str, Any],
    *,
    mixed_port: int,
    api_port: int,
    secret: str,
    log_level: str = "info",
    system_proxy: bool = True,
    tun: bool = False,
    tun_stack: str = "mixed",
    tun_dns_hijack: bool = True,
    dns_port: int | None = None,
    download_listeners: Sequence[DownloadListener] | None = None,
    extra_proxies: Sequence[dict[str, Any]] | None = None,
) -> GeneratedConfig:
    """Return a hardened copy of *profile* ready for the core to load."""
    if not isinstance(profile, dict):
        raise ConfigError("profile must be a mapping")
    if not secret:
        raise ConfigError("an API secret is required")
    if not (1 <= api_port <= 65535 and 1 <= mixed_port <= 65535):
        raise ConfigError("ports must be between 1 and 65535")

    data = copy.deepcopy(profile)
    notes: list[str] = []

    for key in ("external-controller-tls", "external-controller-unix", "external-controller-pipe"):
        if key in data:
            data.pop(key)
            notes.append(f"removed '{key}' (only the local REST endpoint is exposed)")

    data["external-controller"] = f"127.0.0.1:{api_port}"
    data["secret"] = secret
    data["bind-address"] = "127.0.0.1"
    data["allow-lan"] = False
    data["mixed-port"] = mixed_port
    data["port"] = 0
    data["socks-port"] = 0
    data["redir-port"] = 0
    data["tproxy-port"] = 0
    data["log-level"] = log_level.lower()
    data["mode"] = str(data.get("mode", "rule")).lower()
    data["ipv6"] = bool(data.get("ipv6", False))

    if tun:
        stack = tun_stack if tun_stack in {"system", "gvisor", "mixed"} else "mixed"
        tun_section = {
            "enable": True,
            "stack": stack,
            "auto-route": True,
            "auto-detect-interface": True,
            "device": "MihomoLite",
            # Keep Tailnet traffic out of the TUN entirely; Tailscale's own
            # adapter owns these ranges. Without this, auto-route captures
            # 100.x and MagicDNS (100.100.100.100) and both break.
            "route-exclude-address": list(TAILSCALE_ROUTE_EXCLUDES),
        }
        if tun_dns_hijack:
            tun_section["dns-hijack"] = ["any:53"]
        data["tun"] = tun_section

        dns = data.get("dns")
        dns = dict(dns) if isinstance(dns, dict) else {}
        dns["enable"] = True
        dns.setdefault("enhanced-mode", "fake-ip")
        dns.setdefault("fake-ip-range", "198.18.0.1/16")
        fake_ip_filter = dns.get("fake-ip-filter")
        merged_filter = list(fake_ip_filter) if isinstance(fake_ip_filter, list) else []
        default_filter = ("*.lan", "*.local", "localhost.ptlogin2.qq.com")
        for entry in (*default_filter, *TAILSCALE_FAKE_IP_FILTER):
            if entry not in merged_filter:
                merged_filter.append(entry)
        dns["fake-ip-filter"] = merged_filter
        nameserver_policy = dns.get("nameserver-policy")
        nameserver_policy = (
            dict(nameserver_policy) if isinstance(nameserver_policy, dict) else {}
        )
        nameserver_policy.setdefault("+.ts.net", ["100.100.100.100"])
        dns["nameserver-policy"] = nameserver_policy
        data["dns"] = dns
        notes.append(f"TUN enabled (stack={stack})")
    else:
        profile_tun = data.get("tun")
        if isinstance(profile_tun, dict) and profile_tun.get("enable"):
            notes.append("TUN was requested by the profile but is disabled in Settings")
        data["tun"] = {"enable": False}

    if download_listeners:
        # Multi-node downloads are the only feature allowed to add listeners.
        # They replace any listeners that came from the imported profile.
        proxies = data.get("proxies")
        proxies = proxies if isinstance(proxies, list) else []
        by_name: dict[str, dict[str, Any]] = {
            str(proxy.get("name")): proxy
            for proxy in proxies
            if isinstance(proxy, dict) and proxy.get("name")
        }
        for proxy in extra_proxies or ():
            if not isinstance(proxy, dict) or not proxy.get("name"):
                raise ConfigError("an extra proxy for a download listener is invalid")
            name = str(proxy["name"])
            existing = by_name.get(name)
            if existing is not None:
                if existing != proxy:
                    raise ConfigError(
                        f"node '{name}' has different definitions in different profiles; "
                        "rename one of them before selecting it for multi-node downloads"
                    )
                continue
            copied = copy.deepcopy(proxy)
            proxies.append(copied)
            by_name[name] = copied
        data["proxies"] = proxies
        for listener in download_listeners:
            if listener.node not in by_name:
                raise ConfigError(
                    f"the selected download node '{listener.node}' is not available in the runtime config"
                )
        data["listeners"] = [listener.to_config() for listener in download_listeners]
        notes.append(
            f"added {len(download_listeners)} loopback listener(s) for multi-node downloads"
        )
    else:
        if data.get("listeners"):
            notes.append("custom listeners were removed; only the local mixed port is exposed")
        data.pop("listeners", None)

    rules = data.get("rules")
    if isinstance(rules, list):
        cleaned = [rule for rule in rules if isinstance(rule, str) and rule.strip()]
        if tun:
            # Belt and braces for anything that still enters the TUN
            # (tailscaled's own control/DERP connections to public IPs):
            # never send Tailscale destinations through a proxy node.
            cleaned = [rule for rule in cleaned if rule not in TAILSCALE_DIRECT_RULES]
            cleaned = [*TAILSCALE_DIRECT_RULES, *cleaned]
        if not has_final_match(data):
            policy = default_policy(data)
            cleaned.append(f"MATCH,{policy}")
            notes.append(f"appended a final 'MATCH,{policy}' rule for unmatched traffic")
        data["rules"] = cleaned

    profile_section = data.get("profile")
    profile_section = dict(profile_section) if isinstance(profile_section, dict) else {}
    profile_section["store-selected"] = True
    profile_section.setdefault("store-fake-ip", True)
    data["profile"] = profile_section

    if isinstance(data.get("dns"), dict):
        dns = dict(data["dns"])
        if dns_port and dns.get("listen"):
            # A fixed DNS listen port is a common startup failure: use a free one.
            dns["listen"] = f"127.0.0.1:{dns_port}"
            notes.append(f"DNS listen bound to a free port: {dns_port}")
        data["dns"] = _local_dns(dns)

    if system_proxy:
        notes.append(f"system proxy target: 127.0.0.1:{mixed_port}")

    for key in MANAGED_KEYS:
        if key not in data:
            notes.append(f"added '{key}'")
    return GeneratedConfig(data=data, notes=notes)


def write_runtime_config(path: Path, generated: GeneratedConfig) -> Path:
    text = generated.to_yaml()
    if "secret:" not in text:
        raise ConfigError("refusing to write a runtime config without a secret")
    atomic_write_text(path, text)
    return path
