"""Post-SL buy-block epoch must refuse bool/gap invent (pretrade peer)."""

from __future__ import annotations

import time

from stock_checker.intelligent_trader import IntelligentTrader


def _bare_trader() -> IntelligentTrader:
    t = IntelligentTrader.__new__(IntelligentTrader)
    t._cycle_had_stop_loss = False
    t._buy_block_until = 0.0
    t.trade_interval = 300
    return t


def test_buy_block_until_ts_refuses_bool_gap():
    """xang1234 refuse-shadow: True→1 / junk must not invent epoch-1 clear."""
    t = _bare_trader()
    assert t._buy_block_until_ts() == 0.0

    t._buy_block_until = True
    assert t._buy_block_until_ts() == 0.0

    t._buy_block_until = False
    assert t._buy_block_until_ts() == 0.0

    t._buy_block_until = "bad"
    assert t._buy_block_until_ts() == 0.0

    t._buy_block_until = -1.0
    assert t._buy_block_until_ts() == 0.0

    future = time.time() + 3600.0
    t._buy_block_until = future
    assert t._buy_block_until_ts() == future


def test_entries_blocked_ignores_bool_buy_block():
    """Bool block stamp must not pause buys via float(True)→epoch 1."""
    t = _bare_trader()
    t._buy_block_until = True

    # daily_loss_halt path needs a fake portfolio/persistence — stub halt clear.
    class _P:
        initial_cash = 100_000.0
        data_dir = "/tmp"

    class _Pers:
        data_dir = "/tmp"

    t.portfolio = _P()  # type: ignore[assignment]
    t.persistence = _Pers()  # type: ignore[assignment]

    import stock_checker.risk_halts as rh

    orig = rh.daily_loss_halt
    rh.daily_loss_halt = lambda *_a, **_k: (False, "", 0.0)  # type: ignore[assignment]
    try:
        assert t._entries_blocked_this_cycle() is False
    finally:
        rh.daily_loss_halt = orig


def test_arm_post_stop_cooldown_extends_past_bool_junk():
    """Arming must not max() against float(True)→1 as a prior block."""
    t = _bare_trader()
    t._buy_block_until = True
    before = time.time()
    t._arm_post_stop_cooldown()
    assert t._cycle_had_stop_loss is True
    assert t._buy_block_until >= before + 4 * 3600 - 1
    assert isinstance(t._buy_block_until, float)
