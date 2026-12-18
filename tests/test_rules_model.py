"""Pure parsing tests for the Rules page model."""

from __future__ import annotations

from types import SimpleNamespace

from mihomo_lite.ui.rules_model import (
    canonical_group_type,
    normalize_mode,
    parse_group_rows,
    parse_rule_rows,
)


def sample_config() -> dict:
    return {
        "rules": [
            "DOMAIN-SUFFIX,example.com,Proxy",
            "IP-CIDR,10.0.0.0/8,DIRECT,no-resolve",
            "AND,((DOMAIN,ads.example), (NETWORK,UDP)),REJECT",
            "MATCH,Proxy",
        ],
        "proxy-groups": [
            {"name": "Proxy", "type": "select", "proxies": ["node-a", "DIRECT"]},
            {"name": "Auto", "type": "url-test", "proxies": ["node-a", "node-b"]},
        ],
    }


def test_rule_rows_keep_order_type_payload_policy_and_options():
    rows = parse_rule_rows(sample_config())
    assert [row.index for row in rows] == [1, 2, 3, 4]
    assert rows[0].kind == "DOMAIN-SUFFIX"
    assert rows[0].payload == "example.com"
    assert rows[0].policy == "Proxy"
    assert rows[0].category == "domain"
    assert rows[1].options == ("no-resolve",)
    assert rows[1].category == "ip"
    assert rows[2].kind == "AND"
    assert rows[2].category == "logic"
    assert rows[2].policy == "REJECT"
    assert rows[3].kind == "MATCH"
    assert rows[3].payload == ""
    assert rows[3].category == "final"


def test_rule_rows_of_a_missing_or_malformed_section_are_empty():
    assert parse_rule_rows({}) == []
    assert parse_rule_rows({"rules": None}) == []
    assert parse_rule_rows({"rules": [123, ""]})[0].kind == ""


def test_group_rows_normalise_yaml_types_and_adopt_live_state():
    live = [SimpleNamespace(name="Proxy", members=["node-b", "DIRECT"], now="node-b", type="Selector")]
    groups = parse_group_rows(sample_config(), live)
    assert [(group.name, group.type, group.is_selector) for group in groups] == [
        ("Proxy", "Selector", True),
        ("Auto", "URLTest", False),
    ]
    assert groups[0].live_now == "node-b"
    assert groups[0].members == ["node-b", "DIRECT"]
    assert groups[1].live_now == ""


def test_group_type_and_mode_normalisation():
    assert canonical_group_type("select") == "Selector"
    assert canonical_group_type("URL-TEST") == "URLTest"
    assert canonical_group_type("load-balance") == "LoadBalance"
    assert canonical_group_type("Relay") == "Relay"
    assert canonical_group_type("CustomType") == "CustomType"
    assert normalize_mode("GLOBAL") == "global"
    assert normalize_mode("nonsense") == "rule"
    assert normalize_mode(None) == "rule"


def test_rule_list_model_filters_by_text_category_and_issues(qapp):
    from mihomo_lite.ui.rules_model import RuleRow
    from mihomo_lite.ui.rules_page import RULE_ROLE, RuleListModel

    rows = [
        RuleRow(1, "DOMAIN,a.example,Proxy", "DOMAIN", "a.example", "Proxy", category="domain"),
        RuleRow(2, "IP-CIDR,10.0.0.0/8,DIRECT", "IP-CIDR", "10.0.0.0/8", "DIRECT", category="ip", severity="warning"),
        RuleRow(3, "MATCH,Proxy", "MATCH", "", "Proxy", category="final"),
    ]
    model = RuleListModel()
    model.set_rows(rows)
    assert model.rowCount() == 3
    assert model.data(model.index(0, 0), RULE_ROLE).kind == "DOMAIN"

    model.set_filter("", "ip", False)
    assert model.rowCount() == 1
    assert model.data(model.index(0, 0), RULE_ROLE).payload == "10.0.0.0/8"

    model.set_filter("proxy", "all", False)
    assert model.rowCount() == 2

    model.set_filter("", "all", True)
    assert model.rowCount() == 1
