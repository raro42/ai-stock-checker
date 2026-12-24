"""GitHub #8: measured paper-book learning, not a new entry gate."""

from __future__ import annotations

from stock_checker.book_learn import build_book_learn_glance, build_book_learn_summary


def _buy(ts: str, symbol: str, price: float, fee: float = 10.0) -> dict:
    return {
        "timestamp": ts,
        "type": "BUY",
        "symbol": symbol,
        "quantity": 1.0,
        "price": price,
        "commission": fee,
        "note": "test buy",
        "strategy": "momentum",
    }


def _sell(
    ts: str,
    symbol: str,
    price: float,
    pnl: float,
    fee: float = 10.0,
    reason: str = "",
) -> dict:
    row = {
        "timestamp": ts,
        "type": "SELL",
        "symbol": symbol,
        "quantity": 1.0,
        "price": price,
        "commission": fee,
        "profit_loss": pnl,
        "buy_price": price - pnl,
    }
    if reason:
        row["exit_reason"] = reason
    return row


def test_book_learn_empty_not_ready() -> None:
    g = build_book_learn_glance([])
    assert g["ready"] is False
    assert g["line"] == ""


def test_book_learn_bool_equity_does_not_invent_vs_start() -> None:
    trades = [
        _buy("2026-07-26 10:00:00", "SPY", 100.0),
        _sell("2026-07-28 10:00:00", "SPY", 110.0, 10.0, reason="tp"),
    ]
    s = build_book_learn_summary(trades, equity=True, initial=10_000.0)
    assert s["ready"] is True
    assert s["ret_pct"] is None
    assert "vs start n/a" in s["line"]
    assert "+0.0%" not in s["line"]
    assert s["ret_pct"] is None
    assert s["equity"] is None


def test_book_learn_fees_and_window_a_warn() -> None:
    trades = [
        _buy("2026-07-26 10:00:00", "BTC-USD", 100.0, fee=20.0),
        _sell("2026-07-27 12:00:00", "BTC-USD", 130.0, 30.0, fee=20.0),
        _buy("2026-08-13 10:00:00", "ETH-USD", 100.0, fee=40.0),
        _sell(
            "2026-08-15 10:00:00",
            "ETH-USD",
            90.0,
            -10.0,
            fee=40.0,
            reason="sl",
        ),
    ]
    s = build_book_learn_summary(trades, equity=10_020.0, initial=10_000.0)
    assert s["ready"] is True
    assert s["leftover"] == 30.0 - 10.0 - 120.0
    assert s["window_a_net"] is not None and s["window_a_net"] < 0
    assert s["sl_n"] == 1
    assert s["untagged_n"] == 1
    assert s["tone"] == "warn"
    assert "Window A" in s["line"]
    assert "SL" in s["line"]
    assert "new buy rule" in s["lessons"]
    g = build_book_learn_glance(trades, equity=10_020.0, initial=10_000.0)
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert len(g["line"]) <= 120
    assert "1W/1L" in g["line"]
    assert "Closed rounds 1 wins" in s["lessons"]
    assert "Best close BTC-USD" in s["lessons"]
    assert "worst ETH-USD" in s["lessons"]
    assert "Ledger lesson" in s["laya_lesson"]
    assert "not a gate" in s["laya_lesson"]
    assert "YTD" in s["laya_lesson"]
    assert "10% cash sizer" in s["laya_lesson"]
    assert "Prefer HOLD" in s["laya_lesson"]
    assert len(s["laya_lesson"]) <= 220


def test_book_learn_cash_idle_and_open_funds() -> None:
    trades = [
        _buy("2026-07-26 10:00:00", "SPY", 100.0),
        _sell("2026-07-28 10:00:00", "SPY", 110.0, 10.0, reason="tp"),
    ]
    s = build_book_learn_summary(
        trades,
        equity=10_000.0,
        initial=10_000.0,
        cash=6_100.0,
        holdings=[
            {"symbol": "VWCE.DE", "unrealized": 158.26},
            {"symbol": "ETH-USD", "unrealized": -47.15},
            {"symbol": "SXR8.DE", "unrealized": True},
        ],
    )
    assert s["cash_pct"] == 61.0
    assert "cash 61%" in s["line"]
    assert s["tone"] == "warn"
    assert "Idle cash does not track" in s["lessons"]
    assert "Paper fills start 2026-07-26" in s["lessons"]
    assert "YTD print is not this paper window" in s["lessons"]
    assert "10% of remaining cash" in s["lessons"]
    assert "30%" in s["lessons"]
    assert "24h-hold idle-cash replay" in s["lessons"]
    assert s["fund_n"] == 1
    assert s["fund_pnl"] == 158.26
    assert "Open listed funds 1" in s["lessons"]
    assert "cash 61%" in s["laya_lesson"]


def test_book_learn_bool_cash_does_not_invent_idle() -> None:
    trades = [
        _buy("2026-07-26 10:00:00", "SPY", 100.0),
        _sell("2026-07-28 10:00:00", "SPY", 110.0, 10.0, reason="tp"),
    ]
    s = build_book_learn_summary(
        trades, equity=10_020.0, initial=10_000.0, cash=True
    )
    assert s["cash_pct"] is None
    assert "cash " not in s["line"]
    assert "Idle cash" not in s["lessons"]
