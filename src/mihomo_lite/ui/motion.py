"""Central motion policy.

Animations are a product of the design system, not a per-widget decision:
durations come from :mod:`mihomo_lite.ui.tokens` and every helper here returns
``0`` when the user asked for reduced motion.  Widgets should prefer property
animations on paint state (never layout thrash) and always stop their timers
while hidden or minimised.
"""

from __future__ import annotations

import os

from mihomo_lite.ui.tokens import MOTION

_reduced_motion = False


def set_reduced_motion(enabled: bool) -> None:
    global _reduced_motion
    _reduced_motion = bool(enabled)


def reduced_motion() -> bool:
    return _reduced_motion or os.environ.get("MIHOMO_LITE_REDUCE_MOTION", "") == "1"


def enabled() -> bool:
    return not reduced_motion()


def duration(value: int | str) -> int:
    """Resolve a token name (or raw ms) to an effective duration."""
    ms = MOTION.get(value, value) if isinstance(value, str) else int(value)
    if reduced_motion():
        return 0
    return max(0, int(ms))


def ambient_interval() -> int:
    """Background painter interval; paused entirely under reduced motion."""
    return 0 if reduced_motion() else int(MOTION["ambient"])


__all__ = ["ambient_interval", "duration", "enabled", "reduced_motion", "set_reduced_motion"]
