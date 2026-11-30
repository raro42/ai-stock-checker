"""Live scan/trade cadence + position-size call sites must refuse bool invent."""

from __future__ import annotations

import time

from stock_checker.crypto_policy import DEFAULT_MAX_CRYPTO_POSITIONS
from stock_checker.intelligent_trader import (
    IntelligentTrader,
    _DEFAULT_POSITION_SIZE,
    _DEFAULT_SCAN_INTERVAL_SEC,
    _DEFAULT_TRADE_INTERVAL_SEC,
)


def _bare_trader() -> IntelligentTrader:
    t = IntelligentTrader.__new__(IntelligentTrader)
    t.scan_interval = _DEFAULT_SCAN_INTERVAL_SEC
    t.trade_interval = _DEFAULT_TRADE_INTERVAL_SEC
    t.position_size = _DEFAULT_POSITION_SIZE
    t.max_crypto_positions = int(DEFAULT_MAX_CRYPTO_POSITIONS)
    t.last_scan_time = 0.0
    return t


def test_scan_interval_seconds_refuses_bool_gap() -> None:
    """xang1234 refuse-shadow: True→1s must not invent a scan spin."""
    t = _bare_trader()
    assert t._scan_interval_seconds() == float(_DEFAULT_SCAN_INTERVAL_SEC)

    t.scan_interval = True  # type: ignore[assignment]
    assert t._scan_interval_seconds() == float(_DEFAULT_SCAN_INTERVAL_SEC)

    t.scan_interval = False  # type: ignore[assignment]
    assert t._scan_interval_seconds() == float(_DEFAULT_SCAN_INTERVAL_SEC)

    t.scan_interval = 1800
    assert t._scan_interval_seconds() == 1800.0


def test_trade_interval_seconds_refuses_bool_gap() -> None:
    """True→1s must not invent a 1s trade-check sleep."""
    t = _bare_trader()
    assert t._trade_interval_seconds() == float(_DEFAULT_TRADE_INTERVAL_SEC)

    t.trade_interval = True  # type: ignore[assignment]
    assert t._trade_interval_seconds() == float(_DEFAULT_TRADE_INTERVAL_SEC)

    t.trade_interval = 600
    assert t._trade_interval_seconds() == 600.0


def test_position_size_frac_refuses_bool_gap() -> None:
    """True→100% must not invent an all-cash entry slice."""
    t = _bare_trader()
    assert t._position_size_frac() == _DEFAULT_POSITION_SIZE

    t.position_size = True  # type: ignore[assignment]
    assert t._position_size_frac() == _DEFAULT_POSITION_SIZE

    t.position_size = False  # type: ignore[assignment]
    assert t._position_size_frac() == _DEFAULT_POSITION_SIZE

    t.position_size = 0.25
    assert t._position_size_frac() == 0.25


def test_max_crypto_n_refuses_bool_gap() -> None:
    """True→1 is the default slot — False/gap must not invent 0 or crash."""
    t = _bare_trader()
    assert t._max_crypto_n() == int(DEFAULT_MAX_CRYPTO_POSITIONS)

    t.max_crypto_positions = False  # type: ignore[assignment]
    assert t._max_crypto_n() == int(DEFAULT_MAX_CRYPTO_POSITIONS)

    t.max_crypto_positions = "bad"  # type: ignore[assignment]
    assert t._max_crypto_n() == int(DEFAULT_MAX_CRYPTO_POSITIONS)

    t.max_crypto_positions = 1
    assert t._max_crypto_n() == 1


def test_should_scan_refuses_bool_interval_and_last() -> None:
    """Bool scan_interval / last_scan_time must not invent continuous scanning."""
    t = _bare_trader()
    t.scan_interval = True  # type: ignore[assignment]
    t.last_scan_time = time.time() - 30.0
    # With invent True→1s, 30s ago would already be due; default 900s must wait.
    assert t.should_scan() is False

    t.scan_interval = _DEFAULT_SCAN_INTERVAL_SEC
    t.last_scan_time = True  # type: ignore[assignment]
    # Bool last stamp → treated as never scanned (0), so due under real 900s.
    assert t.should_scan() is True

    t.last_scan_time = time.time()
    assert t.should_scan() is False


def test_post_stop_cooldown_uses_coerced_trade_interval() -> None:
    """Bool trade_interval still floors post-SL cooldown at 4h."""
    t = _bare_trader()
    t.trade_interval = True  # type: ignore[assignment]
    assert t._post_stop_cooldown_seconds() == 14400.0
