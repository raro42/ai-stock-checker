"""Speak OpenBB ``/health`` warn fields for host healthcheck + watchdog.

HTTP 200 + ``ok: true`` must not hide ledger damage, last-known LLM death,
Debate unavailable ownership, or thin realized closes that ``/health``
already names (FinRobot / portfolio AI / xang1234 claim honesty).

Used by ``scripts/healthcheck.sh`` and ``scripts/watchdog.sh``. Stdlib
only — host scripts must not import numpy/desk. Display/ops only; not an
entry gate.
"""

from __future__ import annotations

import json
import sys
from typing import Any


def _clip(bit: str, n: int = 120) -> str:
    s = str(bit or "").strip()
    if len(s) <= n:
        return s
    return s[: max(0, n - 1)] + "…"


def _nonneg_int(raw: Any) -> int:
    if isinstance(raw, bool) or raw is None:
        return 0
    try:
        n = int(raw)
    except (TypeError, ValueError):
        return 0
    return n if n > 0 else 0


def format_openbb_health_honesty(
    h: Any,
) -> list[tuple[str, str]]:
    """Return ``(WARN|FAIL, message)`` lines from an OpenBB ``/health`` body.

    FAIL only for unusable ledger shells. Thin realized / dead LLM /
    Debate unavailable stay WARN so overnight ``HEALTH OK`` still means
    the stack is up — while friends see the honesty ``/health`` already
    stamped. Refuse bool invent on counts.
    """
    if not isinstance(h, dict):
        return [("WARN", "openbb /health body unreadable")]

    out: list[tuple[str, str]] = []

    ledger = str(h.get("ledger_status") or "").strip().casefold()
    if ledger in {"missing", "damaged"}:
        out.append(("FAIL", f"openbb ledger_status={ledger}"))

    trades = str(h.get("trades_status") or "").strip().casefold()
    if trades in {"missing", "damaged"}:
        out.append(("WARN", f"openbb trades_status={trades}"))

    ai_mode = str(h.get("ai_mode") or "").strip().casefold()
    unreachable = str(h.get("llm_unreachable") or "").strip()
    if unreachable and ai_mode != "off":
        fresh = str(h.get("llm_unreachable_freshness") or "").strip()
        bit = f"openbb AI unreachable · {unreachable}"
        if fresh:
            bit += f" · {fresh}"
        out.append(("WARN", _clip(bit)))

    debate = str(h.get("debate") or "").strip()
    n_unavail = _nonneg_int(h.get("debate_unavailable"))
    if n_unavail > 0 or "unavailable" in debate.casefold():
        sides = str(
            h.get("debate_unavailable_vs_contentful_delta_lead_size_sides") or ""
        ).strip()
        bit = (
            f"openbb Debate {debate}"
            if debate
            else f"openbb Debate {n_unavail} unavailable"
        )
        if sides and sides not in bit:
            bit += f" · sides {sides}"
        out.append(("WARN", _clip(bit)))

    realized_st = str(h.get("realized_status") or "").strip().casefold()
    if realized_st in {"thin", "n/a"}:
        realized = str(h.get("realized") or "").strip()
        sides = str(
            h.get("realized_unreadable_vs_readable_delta_lead_size_sides") or ""
        ).strip()
        bit = f"openbb {realized}" if realized else f"openbb realized {realized_st}"
        if sides and sides not in bit:
            bit += f" · sides {sides}"
        out.append(("WARN", _clip(bit)))

    return out


def main(argv: list[str] | None = None) -> int:
    """Read ``/health`` JSON from stdin; print ``WARN|FAIL …`` lines."""
    _ = argv
    try:
        raw = sys.stdin.read()
        h = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        print("WARN openbb /health body unreadable", flush=True)
        return 0
    for level, msg in format_openbb_health_honesty(h):
        print(f"{level} {msg}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
