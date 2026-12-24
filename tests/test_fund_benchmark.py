"""GitHub #9: fee-aware listed-fund buy-hold marks, not a live buy rule."""

from __future__ import annotations

from stock_checker.fees import calc_commission
from stock_checker.fund_benchmark import fee_aware_buy_hold_mark


def test_fee_aware_buy_hold_marks_open_lot() -> None:
    row = fee_aware_buy_hold_mark(100_000.0, 100.0, 110.0)
    assert row is not None
    fee = calc_commission(100_000.0 / 1.0025, rate=0.0025, min_eur=1.0)
    notional = 100_000.0 - fee
    mark = (notional / 100.0) * 110.0
    assert abs(row["buy_fee"] - fee) < 1e-9
    assert abs(row["mark"] - mark) < 1e-6
    assert row["ret_pct"] > 0


def test_fee_aware_buy_hold_bool_refuses() -> None:
    assert fee_aware_buy_hold_mark(True, 100.0, 110.0) is None
    assert fee_aware_buy_hold_mark(100_000.0, True, 110.0) is None
    assert fee_aware_buy_hold_mark(100_000.0, 100.0, True) is None
    assert fee_aware_buy_hold_mark(100_000.0, 0.0, 110.0) is None
    assert fee_aware_buy_hold_mark(100_000.0, 100.0, 110.0, rate=True) is None


def test_fee_aware_buy_hold_flat_loses_the_buy_fee() -> None:
    row = fee_aware_buy_hold_mark(100_000.0, 50.0, 50.0)
    assert row is not None
    assert row["mark"] < 100_000.0
    assert row["ret_pct"] < 0
