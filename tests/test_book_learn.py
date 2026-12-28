"""GitHub #8: measured paper-book learning, not a new entry gate."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from openbb_backend.desk import build_scan_log_book_learn_glance
from stock_checker.book_learn import (
    build_book_learn_from_open_book,
    build_book_learn_glance,
    build_book_learn_summary,
)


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
    assert s["ret_eur"] is None
    assert "vs start n/a" in s["line"]
    assert "+0.0%" not in s["line"]
    assert s["equity"] is None


def test_book_learn_keeps_tiny_nonzero_vs_start() -> None:
    """Overview already named ``-0.004% vs start`` while Learn printed ``-0.0%``."""
    trades = [
        _buy("2026-07-26 10:00:00", "SPY", 100.0),
        _sell("2026-07-28 10:00:00", "SPY", 99.963, -0.37, reason="trim"),
    ]
    s = build_book_learn_summary(trades, equity=99_996.26, initial=100_000.0)
    assert s["ret_pct"] is not None
    assert s["ret_eur"] is not None
    assert abs(float(s["ret_eur"]) + 3.74) < 1e-9
    assert "€-3.74 · -0.004% vs start" in s["line"]
    assert "-0.004% vs start" in s["line"]
    assert "-0.0%" not in s["line"]
    assert "Marked book is €-3.74 · -0.004%" in s["lessons"]
    exact = build_book_learn_summary(trades, equity=100_000.0, initial=100_000.0)
    assert "€0 · +0.00% vs start" in exact["line"]
    assert "+0.00% vs start" in exact["line"]
    live = build_book_learn_summary(trades, equity=100_744.15, initial=100_000.0)
    assert "€+744.15 · +0.74% vs start" in live["line"]
    assert "+0.74% vs start" in live["line"]
    assert "+0.7% vs start" not in live["line"]
    assert "Marked book is €+744.15 · +0.74%" in live["lessons"]


def test_book_learn_vs_start_speaks_overview_hero_euro() -> None:
    """Overview already printed ``€+716.68 · +0.72% vs start``.

    Learn leftover already spoke ``€+298.20`` while the strip still
    stamped percent-only ``+0.72% vs start``. Exact whole euros stay
    compact (``€+10,000``). Cost-only stays ``vs start n/a``.
    """
    trades = [
        _buy("2026-07-26 10:00:00", "SPY", 100.0),
        _sell("2026-07-28 10:00:00", "SPY", 110.0, 10.0, reason="tp"),
    ]
    s = build_book_learn_summary(trades, equity=10_020.0, initial=10_000.0)
    assert "€+20 · +0.20% vs start" in s["line"]
    assert s["line"].startswith("+0.20% vs start") is False
    whole = build_book_learn_summary(trades, equity=20_000.0, initial=10_000.0)
    assert "€+10,000 · +100.00% vs start" in whole["line"]
    assert "€+10,000.00" not in whole["line"]
    loss = build_book_learn_summary(trades, equity=9_970.0, initial=10_000.0)
    assert "€-30 · -0.30% vs start" in loss["line"]
    cost_only = build_book_learn_from_open_book(
        [_buy("2026-07-26 10:00:00", "SPY", 100.0)],
        cash=9_000.0,
        initial=10_000.0,
        holdings={"SPY": 10.0},
        avg_buy={"SPY": 100.0},
        marks={},
    )
    assert "vs start n/a" in cost_only["line"]
    assert "€+20" not in cost_only["line"]
    assert len(s["line"]) <= 140
    assert "…" not in s["line"]


def test_book_learn_leftover_speaks_overview_hero_euro() -> None:
    """Learn leftover must speak Overview Realized ``€+2,200.03``.

    Overview Realized and last-exit already printed ``€+2,200.03`` /
    ``€+340.25`` while Learn still stamped ``+€298.20``. Window A / SL now
    speak that same Overview euro ``€-156.93`` / ``€-10.00``.
    """
    trades = [
        _buy("2026-07-26 10:00:00", "SPY", 100.0),
        _sell("2026-07-28 10:00:00", "SPY", 130.0, 30.0, reason="tp"),
    ]
    s = build_book_learn_summary(trades, equity=10_020.0, initial=10_000.0)
    assert s["leftover"] == 10.0
    assert "leftover €+10.00" in s["line"]
    assert "leftover +€10.00" not in s["line"]
    assert "Gross realized €+30.00" in s["lessons"]
    assert "Gross realized +€30.00" not in s["lessons"]
    assert "leaves €+10.00" in s["lessons"]
    loss = build_book_learn_summary(
        [
            _buy("2026-07-26 10:00:00", "SPY", 100.0, fee=10.0),
            _sell("2026-07-28 10:00:00", "SPY", 90.0, -10.0, fee=10.0, reason="sl"),
        ],
        equity=9_970.0,
        initial=10_000.0,
    )
    assert "leftover €-30.00" in loss["line"]
    assert "leftover −€30.00" not in loss["line"]
    assert "SL €-10.00" in loss["line"]
    assert "SL −€10.00" not in loss["line"]
    assert "Window A" in loss["line"]
    assert "Tagged stops 1 · €-10.00" in loss["lessons"]
    assert "Tagged stops 1 · −€10.00" not in loss["lessons"]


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
    assert "Window A €-" in s["line"]
    assert "Window A −€" not in s["line"]
    assert "Window A +€" not in s["line"]
    assert "SL €-10.00" in s["line"]
    assert "SL −€10.00" not in s["line"]
    assert "Window A (promote off) net €-" in s["lessons"]
    assert "Window A (promote off) net −€" not in s["lessons"]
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
    assert "not a target allocation" in s["lessons"]
    assert "Stay with this cash" in s["lessons"]
    assert "30%" in s["lessons"]
    assert "24h-hold idle-cash replay" in s["lessons"]
    assert s["fund_n"] == 1
    assert s["fund_pnl"] == 158.26
    assert "Open listed funds 1" in s["lessons"]
    assert "cash 61%" in s["laya_lesson"]
    live = build_book_learn_summary(
        trades,
        equity=100_746.0,
        initial=100_000.0,
        cash=61_078.71,
        holdings=[{"symbol": "VWCE.DE", "unrealized": 158.26}],
    )
    assert live["cash_pct"] is not None
    assert abs(float(live["cash_pct"]) - 60.627) < 0.01
    assert "cash 60.6%" in live["line"]
    assert "cash 61%" not in live["line"]
    assert "Cash is 60.6% of the marked book" in live["lessons"]
    assert "cash 60.6%" in live["laya_lesson"]


def test_book_learn_from_open_book_uses_scan_marks() -> None:
    trades = [
        _buy("2026-07-26 10:00:00", "SPY", 100.0),
        _sell("2026-07-28 10:00:00", "SPY", 110.0, 10.0, reason="tp"),
    ]
    g = build_book_learn_from_open_book(
        trades,
        cash=10_000.0,
        initial=10_000.0,
        holdings={},
        avg_buy={},
        marks={},
    )
    assert g["ready"] is True
    assert g["leftover"] == -10.0
    assert "cash 100%" in g["line"]
    marked = build_book_learn_from_open_book(
        [_buy("2026-07-26 10:00:00", "SPY", 100.0)],
        cash=9_000.0,
        initial=10_000.0,
        holdings={"SPY": 10.0},
        avg_buy={"SPY": 100.0},
        marks={"SPY": 110.0},
    )
    assert marked["ret_pct"] is not None
    assert marked["ret_pct"] > 0.0
    cost_only = build_book_learn_from_open_book(
        [_buy("2026-07-26 10:00:00", "SPY", 100.0)],
        cash=9_000.0,
        initial=10_000.0,
        holdings={"SPY": 10.0},
        avg_buy={"SPY": 100.0},
        marks={},
    )
    assert cost_only["ret_pct"] is None
    assert "vs start n/a" in cost_only["line"]
    assert "cash " in cost_only["line"]
    bool_px = build_book_learn_from_open_book(
        [_buy("2026-07-26 10:00:00", "SPY", 100.0)],
        cash=9_000.0,
        initial=10_000.0,
        holdings={"SPY": 10.0},
        avg_buy={"SPY": 100.0},
        marks={"SPY": True},
    )
    assert bool_px["ret_pct"] is None
    assert "+0.0%" not in bool_px["line"]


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


def _write_dec16_learn_book(root: Path) -> None:
    rows = [
        {
            "timestamp": "2026-12-16 15:04:54",
            "type": "BUY",
            "symbol": "SPY",
            "quantity": 1.0,
            "price": 100.0,
            "commission": 10.0,
            "cash_remaining": 9890.0,
        },
        {
            "timestamp": "2026-12-19 01:08:18",
            "type": "SELL",
            "symbol": "SPY",
            "quantity": 1.0,
            "price": 150.0,
            "commission": 10.0,
            "profit_loss": 40.0,
            "cash_remaining": 10030.0,
        },
    ]
    (root / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )
    (root / "portfolio.json").write_text(
        json.dumps({"initial_cash": 10000.0, "cash": 10030.0, "holdings": {}}),
        encoding="utf-8",
    )


def test_scan_log_learn_uses_that_scan_fills_not_live(tmp_path: Path) -> None:
    """A 16 Dec archive must not inherit a later sell's leftover."""
    _write_dec16_learn_book(tmp_path)
    live = build_book_learn_glance(
        [
            {
                "timestamp": "2026-12-16 15:04:54",
                "type": "BUY",
                "symbol": "SPY",
                "quantity": 1.0,
                "price": 100.0,
                "commission": 10.0,
            },
            {
                "timestamp": "2026-12-19 01:08:18",
                "type": "SELL",
                "symbol": "SPY",
                "quantity": 1.0,
                "price": 150.0,
                "commission": 10.0,
                "profit_loss": 40.0,
            },
        ],
        equity=10030.0,
        initial=10000.0,
        cash=10030.0,
    )
    assert live["ready"] is True
    assert live["leftover"] == 20.0
    day = build_scan_log_book_learn_glance(
        tmp_path,
        "2026-12-16",
        json_doc={"listed_funds": [{"symbol": "SPY", "price": 110.0}]},
        scan_time="2026-12-16T23:46:39Z",
        initial=10000.0,
        live_glance=live,
        now=datetime(2026, 12, 22, 1, 0, 0, tzinfo=timezone.utc),
    )
    assert day["ready"] is True
    assert day["leftover"] == -10.0
    assert "leftover €-10.00" in day["line"]
    assert "leftover €+20.00" not in day["line"]
    assert "leftover −€10.00" not in day["line"]
    assert "leftover +€20.00" not in day["line"]
    assert day["wins_n"] == 0
    assert "cash " in day["line"]


def test_scan_log_learn_today_keeps_live(tmp_path: Path) -> None:
    """Today's UTC scan-log keeps the live Learn glance."""
    _write_dec16_learn_book(tmp_path)
    live = build_book_learn_glance(
        [
            {
                "timestamp": "2026-12-16 15:04:54",
                "type": "BUY",
                "symbol": "SPY",
                "commission": 10.0,
            }
        ],
        equity=10030.0,
        initial=10000.0,
        cash=10030.0,
    )
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    got = build_scan_log_book_learn_glance(
        tmp_path,
        today,
        scan_time=f"{today}T12:00:00Z",
        initial=10000.0,
        live_glance=live,
    )
    assert got == live


def test_scan_log_learn_missing_clock(tmp_path: Path) -> None:
    """Missing archive clock speaks missing — does not invent today's leftover."""
    _write_dec16_learn_book(tmp_path)
    live = build_book_learn_glance(
        [
            {
                "timestamp": "2026-12-19 01:08:18",
                "type": "SELL",
                "symbol": "SPY",
                "commission": 10.0,
                "profit_loss": 40.0,
            }
        ],
        equity=10030.0,
        initial=10000.0,
    )
    got = build_scan_log_book_learn_glance(
        tmp_path,
        "2026-12-16",
        scan_time=None,
        body="",
        initial=10000.0,
        live_glance=live,
        now=datetime(2026, 12, 22, 1, 0, 0, tzinfo=timezone.utc),
    )
    assert got["ready"] is True
    assert got["tone"] == "unknown"
    assert "learn clock missing" in got["line"]
    assert "leftover" not in got["line"]


def test_scan_log_learn_missing_day(tmp_path: Path) -> None:
    live = build_book_learn_glance(
        [
            {
                "timestamp": "2026-12-16 15:04:54",
                "type": "BUY",
                "symbol": "SPY",
                "commission": 10.0,
            }
        ],
        equity=10000.0,
        initial=10000.0,
    )
    missing_day = build_scan_log_book_learn_glance(
        tmp_path,
        True,  # type: ignore[arg-type]
        scan_time="2026-12-16T23:46:39Z",
        initial=10000.0,
        live_glance=live,
    )
    assert "learn day missing" in missing_day["line"]
    bad = build_scan_log_book_learn_glance(
        tmp_path,
        "not-a-day",
        scan_time="2026-12-16T23:46:39Z",
        initial=10000.0,
        live_glance=live,
    )
    assert "learn day missing" in bad["line"]


def test_scan_log_learn_bool_cash_does_not_invent_idle(tmp_path: Path) -> None:
    """A last fill with bool cash_remaining stays cash-silent."""
    rows = [
        {
            "timestamp": "2026-12-16 15:04:54",
            "type": "BUY",
            "symbol": "SPY",
            "quantity": 1.0,
            "price": 100.0,
            "commission": 10.0,
            "cash_remaining": True,
        }
    ]
    (tmp_path / "trades.jsonl").write_text(
        json.dumps(rows[0]) + "\n", encoding="utf-8"
    )
    got = build_scan_log_book_learn_glance(
        tmp_path,
        "2026-12-16",
        json_doc={"listed_funds": [{"symbol": "SPY", "price": 110.0}]},
        scan_time="2026-12-16T23:46:39Z",
        initial=10000.0,
        now=datetime(2026, 12, 22, 1, 0, 0, tzinfo=timezone.utc),
    )
    assert got["ready"] is True
    assert got["cash_pct"] is None
    assert "cash " not in got["line"]
    assert got["leftover"] == -10.0
