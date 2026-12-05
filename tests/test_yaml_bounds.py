"""Bounds for untrusted YAML aliases."""

import pytest

from mihomo_lite.config.loader import load_yaml_text
from mihomo_lite.utils.exceptions import ConfigError


def test_recursive_alias_is_rejected():
    with pytest.raises(ConfigError, match="recursive"):
        load_yaml_text("a: &a [*a]\n")


def test_alias_expansion_bomb_is_rejected():
    lines = ["a0: &a0 [x]"]
    for level in range(1, 7):
        previous = f"*a{level - 1}"
        lines.append(
            f"a{level}: &a{level} [" + ", ".join([previous] * 10) + "]"
        )
    with pytest.raises(ConfigError, match="alias bomb"):
        load_yaml_text("\n".join(lines))


def test_small_shared_alias_is_accepted():
    data = load_yaml_text("base: &base {a: 1}\ncopy: *base\n")
    assert data["base"] == {"a": 1}
    assert data["copy"] is data["base"]
