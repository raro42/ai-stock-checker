"""GitHub #9: fee-aware listed-fund buy-hold marks, not a live buy rule."""

from __future__ import annotations

from stock_checker.fees import calc_commission
from stock_checker.fund_benchmark import (
    close_on_or_before,
    fee_aware_buy_hold_mark,
    held_fund_cap_room,
    park_idle_cash_in_held_funds,
    replay_idle_cash_fund_adds,
    sequential_cash_sizer,
    sizer_leftover_bit,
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


def test_sizer_leftover_bit_names_full_book_cash() -> None:
    """GitHub #10: 40% deployed is leftover from five 10% cash fills."""
    bit = sizer_leftover_bit(5, 5, 60.6, initial=100_000.0)
    assert bit == "sizer leftover · 5/5 · ~59% cash expected"
    assert sizer_leftover_bit(4, 5, 60.6, initial=100_000.0) == ""
    assert sizer_leftover_bit(5, 5, 40.0, initial=100_000.0) == ""
    assert sizer_leftover_bit(True, 5, 60.6) == ""
    assert sizer_leftover_bit(5, True, 60.6) == ""
    assert sizer_leftover_bit(5, 5, True) == ""
    assert sizer_leftover_bit(5, 5, 60.6, initial=True) == ""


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


def _buy(ts: str, symbol: str, cost: float, cash_remaining: float) -> dict:
    fee = cost * 0.0025
    return {
        "timestamp": ts,
        "type": "BUY",
        "symbol": symbol,
        "quantity": cost / 100.0,
        "price": 100.0,
        "cost": cost,
        "commission": fee,
        "total_cost": cost + fee,
        "cash_remaining": cash_remaining,
    }


def _flat_closes(days: list[str], px: float = 100.0) -> dict[str, list[tuple[str, float]]]:
    names = ("SPY", "VWCE.DE", "SXR8.DE", "4GLD.DE", "ETH-USD")
    return {name: [(day, px) for day in days] for name in names}


def _five_slot_buys() -> list[dict]:
    rows = []
    cash = 100_000.0
    names = ("SPY", "VWCE.DE", "SXR8.DE", "4GLD.DE", "ETH-USD")
    for i, name in enumerate(names):
        cash -= 10_025.0
        rows.append(_buy(f"2026-12-01 10:0{i}:00", name, 10_000.0, cash))
    return rows


def test_close_on_or_before_refuses_bool() -> None:
    assert close_on_or_before([("2026-12-01", 100.0)], True) is None
    assert close_on_or_before(True, "2026-12-01") is None
    assert close_on_or_before([("2026-12-01", True)], "2026-12-01") is None


def test_replay_waits_24h_before_idle_cash_add() -> None:
    trades = _five_slot_buys()
    closes = _flat_closes(["2026-12-01", "2026-12-02"])
    inside = replay_idle_cash_fund_adds(trades, _flat_closes(["2026-12-01"]))
    assert inside is not None
    assert inside["add_n"] == 0
    later = replay_idle_cash_fund_adds(trades, closes)
    assert later is not None
    assert later["add_n"] >= 1
    assert later["add_stamps"]
    assert later["extra_buy_fees"] > 0
    assert later["what_equity"] < later["live_equity"]
    assert replay_idle_cash_fund_adds(True, closes) is None
    assert replay_idle_cash_fund_adds(trades, True) is None
    assert replay_idle_cash_fund_adds(trades, closes, hold_hours=True) is None


def test_replay_rising_funds_can_beat_idle_cash() -> None:
    trades = _five_slot_buys()
    days = ["2026-12-01", "2026-12-02", "2026-12-03"]
    closes = {
        "SPY": [(days[0], 100.0), (days[1], 100.0), (days[2], 110.0)],
        "VWCE.DE": [(days[0], 100.0), (days[1], 100.0), (days[2], 110.0)],
        "SXR8.DE": [(days[0], 100.0), (days[1], 100.0), (days[2], 110.0)],
        "4GLD.DE": [(days[0], 100.0), (days[1], 100.0), (days[2], 110.0)],
        "ETH-USD": [(days[0], 100.0), (days[1], 100.0), (days[2], 100.0)],
    }
    row = replay_idle_cash_fund_adds(trades, closes)
    assert row is not None
    assert row["add_n"] >= 1
    assert row["blocked"] is False
    assert row["what_equity"] > row["live_equity"]
    assert row["delta"] > 0


def test_replay_open_slot_does_not_park_idle_cash() -> None:
    trades = _five_slot_buys()[:4]
    closes = _flat_closes(["2026-12-01", "2026-12-02", "2026-12-03"])
    row = replay_idle_cash_fund_adds(trades, closes)
    assert row is not None
    assert row["add_n"] == 0
    assert abs(row["delta"]) < 1e-6


def test_listed_fund_benchmark_speaks_book_live_rr(
    tmp_path, monkeypatch, capsys
) -> None:
    """Summarize already printed live RR thin. Listed-fund park cannot stay silent."""
    import json
    import sys
    from importlib.util import module_from_spec, spec_from_file_location
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    script = root / "scripts" / "benchmark_listed_funds.py"
    spec = spec_from_file_location("benchmark_listed_funds_under_test", script)
    assert spec and spec.loader
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)

    data = tmp_path / "book"
    data.mkdir()
    (data / "accounts" / "anna").mkdir(parents=True)
    book = {
        "initial_cash": 10000,
        "cash": 5000,
        "holdings": {"SXR8.DE": 1, "4GLD.DE": 1, "MSFT": 1},
        "avg_buy_price": {"SXR8.DE": 726.28, "4GLD.DE": 111.79, "MSFT": 400.0},
        "total_fees_paid": 2.0,
        "commission_rate": 0.0025,
        "last_updated": "2026-12-30T00:00:00",
    }
    (data / "portfolio.json").write_text(json.dumps(book), encoding="utf-8")
    (data / "accounts" / "anna" / "portfolio.json").write_text(
        json.dumps(
            {
                **book,
                "holdings": {"4GLD.DE": 1},
                "avg_buy_price": {"4GLD.DE": 111.79},
            }
        ),
        encoding="utf-8",
    )
    (data / "trades.jsonl").write_text("", encoding="utf-8")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "listed_funds": [
                    {"symbol": "SXR8.DE", "price": 751.32, "score": 28.4},
                    {"symbol": "4GLD.DE", "price": 107.48, "score": 22.1},
                ],
                "stock_breakouts": [],
                "recommendations": [],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(mod, "_finite_closes", lambda *a, **k: [])

    def _run(portfolio: Path) -> str:
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "benchmark_listed_funds.py",
                "--portfolio",
                str(portfolio),
                "--trades",
                str(data / "trades.jsonl"),
            ],
        )
        assert mod.main() == 0
        return capsys.readouterr().out

    marked = _run(data / "portfolio.json")
    assert "Live RR: SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in marked
    assert "MSFT · live RR" not in marked
    named = _run(data / "accounts" / "anna" / "portfolio.json")
    assert "Live RR: 4GLD.DE · live RR ok" in named
    assert "SXR8.DE · live RR" not in named
    (data / "archive" / "opportunities_latest.json").write_text("{}", encoding="utf-8")
    cost = _run(data / "portfolio.json")
    assert "Live RR:" not in cost
    assert "live RR thin" not in cost
