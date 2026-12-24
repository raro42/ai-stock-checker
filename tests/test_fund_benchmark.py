"""GitHub #9: fee-aware listed-fund buy-hold marks, not a live buy rule."""

from __future__ import annotations

from stock_checker.fees import calc_commission
from stock_checker.fund_benchmark import (
    fee_aware_buy_hold_mark,
    held_fund_cap_room,
    park_idle_cash_in_held_funds,
    sequential_cash_sizer,
)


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


def test_five_cash_sizer_slots_leave_most_cash_idle() -> None:
    row = sequential_cash_sizer(100_000.0)
    assert row is not None
    assert row["slots"] == 5
    assert row["cash_pct"] > 58.0
    assert row["cash_pct"] < 60.0
    assert sequential_cash_sizer(True) is None
    assert sequential_cash_sizer(100_000.0, slots=True) is None
    assert sequential_cash_sizer(100_000.0, frac=True) is None


def test_held_funds_together_can_park_idle_cash() -> None:
    marks = {
        "VWCE.DE": 9_297.19,
        "SXR8.DE": 8_408.66,
        "SPY": 8_430.14,
        "4GLD.DE": 6_541.03,
        "ETH-USD": 6_727.08,
    }
    room = held_fund_cap_room(marks, 100_482.81)
    assert room is not None
    assert room["fund_n"] == 4
    assert "ETH-USD" not in room["funds"]
    assert room["max_one_room"] < 61_078.71
    assert room["room"] > 61_078.71
    parked = park_idle_cash_in_held_funds(marks, 61_078.71, 100_482.81)
    assert parked is not None
    assert parked["one_name_fits"] is False
    assert parked["held_funds_fit"] is True
    assert parked["buy_fees"] > 0
    assert parked["cash_left"] < 1.0
    assert park_idle_cash_in_held_funds(marks, True, 100_482.81) is None
    assert held_fund_cap_room(marks, True) is None
