"""Parse Ops/env bool toggles without inventing on from junk.

xang1234 refuse-shadow + tradermonty #700/#655 + portfolio AI: bare
``str not in false-set`` / ``bool("garbage")`` used to invent True
(regime/RS/breadth/multi/promote/LAYA). Only real bools, 0/1, and known
tokens count; otherwise keep ``default``.
"""

from __future__ import annotations

import os
from typing import Any

_BOOL_TRUE = frozenset({"1", "true", "yes", "on"})
_BOOL_FALSE = frozenset({"0", "false", "no", "off", ""})


def as_bool(value: Any, default: bool) -> bool:
    """Coerce a config/env cell; junk keeps ``default`` (never invent on)."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (dict, list, tuple, set)):
        return default
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if value == 0 or value == 0.0:
            return False
        if value == 1 or value == 1.0:
            return True
        return default
    s = str(value).strip().lower()
    if s in _BOOL_FALSE:
        return False
    if s in _BOOL_TRUE:
        return True
    return default


def env_bool(name: str, default: bool = False) -> bool:
    """Read ``os.environ[name]``; missing or junk keeps ``default``."""
    raw = os.getenv(name)
    if raw is None:
        return default
    return as_bool(raw, default)
