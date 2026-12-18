"""Presentation-neutral parsing for the Rules page.

The profile stays the single source of truth.  These helpers only translate
``rules`` and ``proxy-groups`` entries from the active YAML into small row
objects; nothing here edits the profile or invents routing state.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from mihomo_lite.config.rules import LOGICAL_TYPES, analyze_rules

DOMAIN_TYPES = frozenset({"DOMAIN", "DOMAIN-SUFFIX", "DOMAIN-KEYWORD", "DOMAIN-REGEX", "GEOSITE"})
IP_TYPES = frozenset({"GEOIP", "SRC-GEOIP", "IP-ASN", "SRC-IP-ASN", "IP-CIDR", "IP-CIDR6", "SRC-IP-CIDR"})
NETWORK_TYPES = frozenset({"DST-PORT", "SRC-PORT", "IN-PORT", "NETWORK", "IN-TYPE", "IN-USER", "IN-NAME"})
PROCESS_TYPES = frozenset({"PROCESS-NAME", "PROCESS-PATH", "PROCESS-NAME-REGEX", "PROCESS-PATH-REGEX", "UID"})


def rule_category(kind: str) -> str:
    """Coarse category used for badge colour and filtering."""
    kind = (kind or "").upper()
    if kind == "MATCH":
        return "final"
    if kind in DOMAIN_TYPES:
        return "domain"
    if kind in IP_TYPES:
        return "ip"
    if kind in LOGICAL_TYPES or kind == "SUB-RULE":
        return "logic"
    if kind in NETWORK_TYPES:
        return "network"
    if kind in PROCESS_TYPES:
        return "process"
    return "other"


@dataclass(frozen=True)
class RuleRow:
    index: int
    raw: str
    kind: str
    payload: str
    policy: str
    options: tuple[str, ...] = ()
    category: str = "other"
    issue: str = ""
    severity: str = ""

    @property
    def target_label(self) -> str:
        return self.policy or "—"


@dataclass
class RuleGroupRow:
    name: str
    type: str
    members: list[str] = field(default_factory=list)
    is_selector: bool = False
    live_now: str = ""


def parse_rule_rows(config: dict[str, Any]) -> list[RuleRow]:
    raw_rules = config.get("rules") if isinstance(config, dict) else None
    if not isinstance(raw_rules, list):
        return []
    analysis = analyze_rules(config)
    issues: dict[int, list[Any]] = {}
    for issue in analysis.issues:
        issues.setdefault(int(issue.line), []).append(issue)
    rows: list[RuleRow] = []
    for index, raw in enumerate(raw_rules, start=1):
        if not isinstance(raw, str):
            continue
        text = raw.strip()
        parts = [part.strip() for part in text.split(",")]
        kind = parts[0].upper() if parts and parts[0] else ""
        if kind == "MATCH":
            payload = ""
            policy = parts[1] if len(parts) > 1 else ""
            options: tuple[str, ...] = ()
        elif kind in LOGICAL_TYPES:
            policy = parts[-1] if len(parts) >= 3 else ""
            payload = ", ".join(parts[1:-1]) if len(parts) > 3 else (parts[1] if len(parts) > 2 else "")
            options = ()
        else:
            payload = parts[1] if len(parts) > 1 else ""
            policy = parts[2] if len(parts) > 2 else ""
            options = tuple(parts[3:]) if len(parts) > 3 else ()
        row_issues = issues.get(index, [])
        worst = ""
        if any(issue.severity == "error" for issue in row_issues):
            worst = "error"
        elif row_issues:
            worst = "warning"
        rows.append(
            RuleRow(
                index=index,
                raw=text,
                kind=kind,
                payload=payload,
                policy=policy,
                options=options,
                category=rule_category(kind),
                issue=row_issues[0].message if row_issues else "",
                severity=worst,
            )
        )
    return rows


_GROUP_TYPE_NAMES = {
    "select": "Selector",
    "selector": "Selector",
    "url-test": "URLTest",
    "urltest": "URLTest",
    "fallback": "Fallback",
    "load-balance": "LoadBalance",
    "loadbalance": "LoadBalance",
    "relay": "Relay",
}


def canonical_group_type(raw: object) -> str:
    value = str(raw or "Selector").strip()
    return _GROUP_TYPE_NAMES.get(value.casefold(), value)


def parse_group_rows(config: dict[str, Any], live_groups: object = None) -> list[RuleGroupRow]:
    raw_groups = config.get("proxy-groups") if isinstance(config, dict) else None
    if not isinstance(raw_groups, list):
        return []
    live: dict[str, Any] = {}
    if isinstance(live_groups, (list, tuple)):
        for group in live_groups:
            name = getattr(group, "name", None)
            if name:
                live[str(name)] = group
    rows: list[RuleGroupRow] = []
    for raw in raw_groups:
        if not isinstance(raw, dict) or not raw.get("name"):
            continue
        name = str(raw["name"])
        group_type = canonical_group_type(raw.get("type", "select"))
        members = [str(member) for member in (raw.get("proxies") or []) if member is not None]
        live_group = live.get(name)
        if live_group is not None and getattr(live_group, "members", None):
            members = [str(member) for member in live_group.members]
        current = str(getattr(live_group, "now", "") or "") if live_group is not None else ""
        rows.append(
            RuleGroupRow(
                name=name,
                type=group_type,
                members=members,
                is_selector=group_type.casefold() == "selector",
                live_now=current,
            )
        )
    return rows


def normalize_mode(value: object) -> str:
    mode = str(value or "").strip().casefold()
    return mode if mode in {"rule", "global", "direct"} else "rule"


__all__ = [
    "RuleGroupRow",
    "RuleRow",
    "canonical_group_type",
    "normalize_mode",
    "parse_group_rows",
    "parse_rule_rows",
    "rule_category",
]
