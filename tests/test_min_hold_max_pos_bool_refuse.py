"""Live min-hold / max-positions call sites must refuse bool invent."""

from __future__ import annotations

from stock_checker.intelligent_trader import (
    IntelligentTrader,
    _DEFAULT_MAX_POSITIONS,
    _DEFAULT_MIN_HOLD_SECONDS,
)


def _bare_trader() -> IntelligentTrader:
    t = IntelligentTrader.__new__(IntelligentTrader)
    t.min_hold_time = _DEFAULT_MIN_HOLD_SECONDS
    t.max_positions = _DEFAULT_MAX_POSITIONS
    t._rebuy_blocks_today = 0
    t._rebuy_blocks_utc_day = ""
    t.position_exit_times = {}
    return t


def test_min_hold_seconds_refuses_bool_gap() -> None:
    """xang1234 refuse-shadow: True→1s must not clear rebuy/trim/rotate."""
    t = _bare_trader()
    assert t._min_hold_seconds() == float(_DEFAULT_MIN_HOLD_SECONDS)

    t.min_hold_time = True  # type: ignore[assignment]
    assert t._min_hold_seconds() == float(_DEFAULT_MIN_HOLD_SECONDS)

    t.min_hold_time = False  # type: ignore[assignment]
    assert t._min_hold_seconds() == float(_DEFAULT_MIN_HOLD_SECONDS)

    t.min_hold_time = "bad"  # type: ignore[assignment]
    assert t._min_hold_seconds() == float(_DEFAULT_MIN_HOLD_SECONDS)

    t.min_hold_time = 0  # type: ignore[assignment]
    assert t._min_hold_seconds() == float(_DEFAULT_MIN_HOLD_SECONDS)

    t.min_hold_time = 12 * 3600
    assert t._min_hold_seconds() == float(12 * 3600)


def test_max_positions_n_refuses_bool_gap() -> None:
    """True→1 must not invent a one-slot book / thin trim budget."""
    t = _bare_trader()
    assert t._max_positions_n() == _DEFAULT_MAX_POSITIONS

    t.max_positions = True  # type: ignore[assignment]
    assert t._max_positions_n() == _DEFAULT_MAX_POSITIONS

    t.max_positions = False  # type: ignore[assignment]
    assert t._max_positions_n() == _DEFAULT_MAX_POSITIONS

    t.max_positions = 3
    assert t._max_positions_n() == 3


def test_rebuy_allowed_uses_coerced_min_hold() -> None:
    """Bool min_hold must not invent a 1s cooldown clear via float(True)."""
    import time

    t = _bare_trader()
    t.min_hold_time = True  # type: ignore[assignment]
    # Exited 30s ago — with invent True→1s would clear; default 24h must block.
    t.position_exit_times = {"AAPL": time.time() - 30.0}

    ok, why = t._rebuy_allowed("AAPL")
    assert t._min_hold_seconds() == float(_DEFAULT_MIN_HOLD_SECONDS)
    assert ok is False
    assert why == "rebuy cooldown"


def test_top_slice_refuses_bool_max_positions() -> None:
    """``[:True]`` must not invent a one-name rebalance top strip."""
    t = _bare_trader()
    t.max_positions = True  # type: ignore[assignment]
    assert t._max_positions_n() == _DEFAULT_MAX_POSITIONS
    # Slice with coerced cap stays full-size default, not 1.
    names = [f"S{i}" for i in range(10)]
    assert len(names[: t._max_positions_n()]) == _DEFAULT_MAX_POSITIONS
