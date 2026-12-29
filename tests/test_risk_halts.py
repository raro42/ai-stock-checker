"""Offline tests for daily loss halt + concentration cap."""

from pathlib import Path

from stock_checker.risk_halts import (
    concentration_allows,
    daily_loss_halt,
    exit_times_as_of,
    cash_as_of,
    fee_allowance_used_as_of,
    fees_paid_as_of,
    open_holdings_as_of,
    realized_pnl_as_of,
    realized_pnl_for_utc_day,
    utc_day_key,
)


def test_realized_pnl_sums_sells_for_day(tmp_path: Path) -> None:
    day = "2026-08-28"
    (tmp_path / "trades.jsonl").write_text(
        "\n".join(
            [
                '{"type":"SELL","timestamp":"2026-08-28 13:00:00","profit_loss":-400.0}',
                '{"type":"SELL","timestamp":"2026-08-28T15:00:00","profit_loss":-300.5}',
                '{"type":"BUY","timestamp":"2026-08-28 16:00:00","profit_loss":null}',
                '{"type":"SELL","timestamp":"2026-08-27 12:00:00","profit_loss":-999.0}',
            ]
        )
        + "\n"
    )
    assert realized_pnl_for_utc_day(tmp_path, day=day) == -700.5


def test_realized_pnl_refuses_bool_and_gap(tmp_path: Path) -> None:
    """tradermonty #700/#655: True→+€1 / missing or 0 must not invent daily P&L."""
    import json

    day = "2026-08-28"
    rows = [
        {"type": "SELL", "timestamp": "2026-08-28 13:00:00", "profit_loss": -100.0},
        {"type": "SELL", "timestamp": "2026-08-28 14:00:00", "profit_loss": True},
        {"type": "SELL", "timestamp": "2026-08-28 15:00:00", "profit_loss": None},
        {"type": "SELL", "timestamp": "2026-08-28 16:00:00"},  # missing key
    ]
    (tmp_path / "trades.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows)
    )
    assert realized_pnl_for_utc_day(tmp_path, day=day) == -100.0


def test_realized_pnl_none_when_every_day_sell_unreadable(tmp_path: Path) -> None:
    """Sells that day with only bool/gap P&L → None (never invent calm €0 clear)."""
    import json

    day = "2026-08-28"
    rows = [
        {"type": "SELL", "timestamp": "2026-08-28 14:00:00", "profit_loss": True},
        {"type": "SELL", "timestamp": "2026-08-28 15:00:00", "profit_loss": None},
        {"type": "SELL", "timestamp": "2026-08-27 12:00:00", "profit_loss": -999.0},
    ]
    (tmp_path / "trades.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows)
    )
    assert realized_pnl_for_utc_day(tmp_path, day=day) is None


def test_realized_pnl_zero_when_no_sells_that_day(tmp_path: Path) -> None:
    """No closes that UTC day → honest €0 (unreadable ≠ empty day)."""
    (tmp_path / "trades.jsonl").write_text(
        '{"type":"SELL","timestamp":"2026-08-27 12:00:00","profit_loss":-50.0}\n'
    )
    assert realized_pnl_for_utc_day(tmp_path, day="2026-08-28") == 0.0


def test_daily_loss_halt_fail_open_when_pnl_unreadable(tmp_path: Path) -> None:
    """All-day sells unreadable → fail-open (never invent calm €0 → ok)."""
    import json

    (tmp_path / "trades.jsonl").write_text(
        json.dumps(
            {
                "type": "SELL",
                "timestamp": "2026-08-28 10:00:00",
                "profit_loss": True,
            }
        )
        + "\n"
    )
    block, why, pnl = daily_loss_halt(
        tmp_path, initial_cash=100_000.0, threshold_pct=2.0, day="2026-08-28"
    )
    assert block is False
    assert why == "pnl unreadable"
    assert pnl == 0.0


def test_daily_loss_halt_triggers(tmp_path: Path) -> None:
    (tmp_path / "trades.jsonl").write_text(
        '{"type":"SELL","timestamp":"2026-08-28 10:00:00","profit_loss":-2100.0}\n'
    )
    block, why, pnl = daily_loss_halt(
        tmp_path, initial_cash=100_000.0, threshold_pct=2.0, day="2026-08-28"
    )
    assert block is True
    assert pnl == -2100.0
    assert "daily loss halt" in why
    # Glance already speaks ASCII -2% of start; unicode ≤ −2% hid that sibling.
    assert "≤ -2%" in why
    assert "≤ −2%" not in why


def test_daily_loss_halt_allows_small_loss(tmp_path: Path) -> None:
    (tmp_path / "trades.jsonl").write_text(
        '{"type":"SELL","timestamp":"2026-08-28 10:00:00","profit_loss":-500.0}\n'
    )
    block, why, pnl = daily_loss_halt(
        tmp_path, initial_cash=100_000.0, threshold_pct=2.0, day="2026-08-28"
    )
    assert block is False
    assert pnl == -500.0
    assert why == "ok"


def test_daily_loss_halt_refuses_bool_capital(tmp_path: Path) -> None:
    """tradermonty #700/#655: True→€1 must not invent a tiny daily-loss base."""
    (tmp_path / "trades.jsonl").write_text(
        '{"type":"SELL","timestamp":"2026-08-28 10:00:00","profit_loss":-0.5}\n'
    )
    block, why, pnl = daily_loss_halt(
        tmp_path, initial_cash=True, threshold_pct=2.0, day="2026-08-28"  # type: ignore[arg-type]
    )
    assert block is False
    assert why == "no capital"
    assert pnl == 0.0


def test_post_sl_buy_block_refuses_bool_cooldown(tmp_path: Path) -> None:
    """tradermonty #700/#655: True→1s must not invent a near-zero post-SL block."""
    from stock_checker.risk_halts import (
        DEFAULT_POST_SL_COOLDOWN_SEC,
        post_sl_buy_block_until,
    )

    (tmp_path / "trades.jsonl").write_text(
        '{"type":"SELL","timestamp":"2026-08-28T12:00:00+00:00",'
        '"symbol":"AAPL","exit_reason":"sl"}\n'
    )
    until_default = post_sl_buy_block_until(tmp_path)
    until_bool = post_sl_buy_block_until(
        tmp_path, cooldown_seconds=True  # type: ignore[arg-type]
    )
    assert until_default > 0
    assert until_bool == until_default
    # Explicit 1s stays 1s; only bool/gap falls back to the 4h floor.
    until_one = post_sl_buy_block_until(tmp_path, cooldown_seconds=1.0)
    assert until_one < until_default
    assert until_bool - until_one >= DEFAULT_POST_SL_COOLDOWN_SEC - 2.0


def test_concentration_cap() -> None:
    ok, _ = concentration_allows(notional=20_000, portfolio_value=100_000, max_name_pct=30)
    assert ok is True
    bad, why = concentration_allows(
        notional=35_000, portfolio_value=100_000, max_name_pct=30
    )
    assert bad is False
    assert "concentration" in why


def test_utc_day_key_format() -> None:
    assert len(utc_day_key()) == 10


def test_pretrade_status_fail_on_daily_halt(tmp_path: Path) -> None:
    from stock_checker.risk_halts import pretrade_status, utc_day_key

    day = utc_day_key()
    (tmp_path / "trades.jsonl").write_text(
        f'{{"type":"SELL","timestamp":"{day} 10:00:00","profit_loss":-2500.0}}\n'
    )
    level, notes = pretrade_status(tmp_path, initial_cash=100_000.0)
    assert level == "FAIL"
    assert any("daily loss" in n for n in notes)


def test_pretrade_status_warn_when_start_capital_unreadable(
    tmp_path: Path,
) -> None:
    """Unreadable/≤0 start → WARN (never invent calm PASS · ok)."""
    from stock_checker.risk_halts import pretrade_status

    level, notes = pretrade_status(tmp_path, initial_cash=0.0)
    assert level == "WARN"
    assert any("start capital unreadable" in n for n in notes)

    level_bool, notes_bool = pretrade_status(
        tmp_path, initial_cash=True  # type: ignore[arg-type]
    )
    assert level_bool == "WARN"
    assert any("start capital unreadable" in n for n in notes_bool)


def test_pretrade_status_warn_when_day_pnl_unreadable(tmp_path: Path) -> None:
    """All-day sells unreadable → WARN (never invent calm PASS · ok)."""
    import json

    from stock_checker.risk_halts import pretrade_status, utc_day_key

    day = utc_day_key()
    (tmp_path / "trades.jsonl").write_text(
        json.dumps(
            {
                "type": "SELL",
                "timestamp": f"{day} 10:00:00",
                "profit_loss": True,
            }
        )
        + "\n"
    )
    level, notes = pretrade_status(tmp_path, initial_cash=100_000.0)
    assert level == "WARN"
    assert any("UTC day P&L unreadable" in n for n in notes)


def test_pretrade_status_warn_when_fees_unreadable(tmp_path: Path) -> None:
    """Bool fees in portfolio → WARN (never invent calm PASS · ok)."""
    import json

    from stock_checker.risk_halts import pretrade_status

    (tmp_path / "portfolio.json").write_text(
        json.dumps({"initial_cash": 100_000, "total_fees_paid": True})
    )
    level, notes = pretrade_status(tmp_path, initial_cash=100_000.0)
    assert level == "WARN"
    assert any("fees unreadable" in n for n in notes)


def test_pretrade_status_warn_when_fee_burn_start_unreadable(
    tmp_path: Path,
) -> None:
    """Known fees + bool/null start in portfolio → WARN (fee-burn glance peer)."""
    import json

    from stock_checker.risk_halts import pretrade_status

    (tmp_path / "portfolio.json").write_text(
        json.dumps({"initial_cash": True, "total_fees_paid": 250})
    )
    level, notes = pretrade_status(tmp_path, initial_cash=100_000.0)
    assert level == "WARN"
    assert any("fee-burn start capital unreadable" in n for n in notes)


def test_pretrade_status_warn_on_cooldown(tmp_path: Path) -> None:
    from stock_checker.risk_halts import pretrade_status

    level, notes = pretrade_status(
        tmp_path, initial_cash=100_000.0, buy_block_until=9e18, now=1.0
    )
    assert level == "WARN"
    assert any("cooldown" in n for n in notes)


def test_pretrade_status_as_of_uses_that_day_not_later_quiet(
    tmp_path: Path,
) -> None:
    """Older UTC day P&L / last stop must not inherit today's quiet PASS."""
    import json
    from datetime import datetime, timezone

    from stock_checker.risk_halts import pretrade_status

    (tmp_path / "portfolio.json").write_text(
        json.dumps({"initial_cash": 100_000, "total_fees_paid": 2500})
    )
    rows = [
        {
            "type": "SELL",
            "timestamp": "2026-12-16 15:04:54",
            "symbol": "ETH-USD",
            "profit_loss": -778.24,
            "commission": 1,
            "exit_reason": "sl",
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-19 01:15:20",
            "symbol": "ETH-USD",
            "commission": 2500,
        },
    ]
    (tmp_path / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n"
    )
    live_level, live_notes = pretrade_status(tmp_path, initial_cash=100_000.0)
    assert live_level == "WARN"
    assert any("High fee burn" in n for n in live_notes)

    clock = datetime(2026, 12, 16, 23, 46, 39, tzinfo=timezone.utc).timestamp()
    level, notes = pretrade_status(
        tmp_path,
        initial_cash=100_000.0,
        day="2026-12-16",
        as_of_epoch=clock,
        now=clock,
    )
    assert level == "WARN"
    assert any("UTC day realized" in n for n in notes)
    assert not any("High fee burn" in n for n in notes)

    # Scan 2h after that day's stop — later quiet must not clear the cooldown.
    soon = datetime(2026, 12, 16, 17, 4, 54, tzinfo=timezone.utc).timestamp()
    cool_level, cool_notes = pretrade_status(
        tmp_path,
        initial_cash=100_000.0,
        day="2026-12-16",
        as_of_epoch=soon,
        now=soon,
    )
    assert cool_level == "WARN"
    assert any("cooldown" in n for n in cool_notes)


def test_suggest_entry_notional_cash_frac() -> None:
    from stock_checker.risk_halts import suggest_entry_notional

    out = suggest_entry_notional(
        cash=50_000, equity=100_000, open_positions=2, max_positions=5
    )
    assert out["eur"] == 5_000.0
    assert out["capped_by"] == "cash_frac"
    assert out["slots_open"] == 3
    assert out["cash_frac"] == 0.1
    assert out["max_name_pct"] == 30.0


def test_suggest_entry_notional_concentration_cap() -> None:
    from stock_checker.risk_halts import suggest_entry_notional

    # 10% of cash = 20k, but 30% of equity = 9k → concentration wins
    out = suggest_entry_notional(
        cash=200_000, equity=30_000, open_positions=0, max_positions=5
    )
    assert out["eur"] == 9_000.0
    assert out["capped_by"] == "concentration"
    assert out["max_name_pct"] == 30.0


def test_suggest_entry_notional_book_full() -> None:
    from stock_checker.risk_halts import suggest_entry_notional

    out = suggest_entry_notional(
        cash=50_000, equity=100_000, open_positions=5, max_positions=5
    )
    assert out["eur"] == 0.0
    assert out["capped_by"] == "book_full"
    assert out["slots_open"] == 0
    # tradermonty ea666f9: preserve would-be sizer when book is capped.
    assert out["would_eur"] == 5_000.0
    assert out["cash_frac"] == 0.1
    assert "would ~€5,000" in out["note"]
    assert "~10% cash" in out["note"]


def test_suggest_entry_notional_book_full_keeps_live_cents() -> None:
    """Cash already keeps cents; 10% leftover cannot round 6107.87 to €6,108."""
    from stock_checker.risk_halts import suggest_entry_notional

    out = suggest_entry_notional(
        cash=61_078.71, equity=100_763.95, open_positions=5, max_positions=5
    )
    assert out["eur"] == 0.0
    assert out["capped_by"] == "book_full"
    assert out["would_eur"] == 6_107.87
    assert "would ~€6,107.87" in out["note"]
    assert "would ~€6,108" not in out["note"]
    tiny = suggest_entry_notional(
        cash=3.50, equity=100_000, open_positions=5, max_positions=5
    )
    assert tiny["would_eur"] == 0.35
    assert "would ~€0.35" in tiny["note"]
    assert "would ~€0 ·" not in tiny["note"]


def test_suggest_entry_notional_refuses_bool_cash() -> None:
    """tradermonty #700/#655: True→€1 must not invent a ~€0.10 next-buy."""
    from stock_checker.risk_halts import suggest_entry_notional

    out = suggest_entry_notional(
        cash=True,  # type: ignore[arg-type]
        equity=100_000,
        open_positions=0,
        max_positions=5,
    )
    assert out["eur"] == 0.0
    assert out["capped_by"] == "unreadable"


def test_buy_cash_frac_refuses_bool_invent() -> None:
    """tradermonty #700/#655: True cost/cash must not invent fat Buy-% bands."""
    from stock_checker.risk_halts import _buy_cash_frac_from_row

    assert (
        _buy_cash_frac_from_row(
            {"total_cost": 1000.0, "cash_remaining": 9000.0}
        )
        == 0.1
    )
    assert (
        _buy_cash_frac_from_row({"total_cost": True, "cash_remaining": 9000.0})
        is None
    )
    assert (
        _buy_cash_frac_from_row({"total_cost": 1000.0, "cash_remaining": True})
        is None
    )
    assert (
        _buy_cash_frac_from_row(
            {"cost": True, "commission": 0.0, "cash_remaining": 9000.0}
        )
        is None
    )
    assert (
        _buy_cash_frac_from_row(
            {"cost": 900.0, "commission": True, "cash_remaining": 9100.0}
        )
        is None
    )
    # Missing cash_remaining stays unreadable (none band), not invent flat 0.
    assert _buy_cash_frac_from_row({"total_cost": 500.0}) is None


def test_book_risk_report_mix_and_warn() -> None:
    from stock_checker.risk_halts import book_risk_report

    out = book_risk_report(
        cash=20_000,
        equity=100_000,
        max_positions=5,
        holdings=[
            {"symbol": "JPM", "market_value": 40_000, "kind": "stock"},
            {"symbol": "ETH-USD", "market_value": 25_000, "kind": "crypto"},
            {"symbol": "HALO", "market_value": 15_000, "kind": "stock"},
        ],
    )
    assert out["slots"] == "3/5"
    assert out["posture"] == "open"
    assert out["defensive_exits_live"] is True
    # Cap-speak only when adds are blocked — open stays calm.
    assert "TP/SL live" not in out["note"]
    assert out["cash_eur"] == 20_000.0
    assert out["cash_pct"] == 20.0
    assert out["cash_bit"] == "€20,000 · 20%"
    assert "cash €20,000 · 20%" in out["note"]
    assert out["book_eur"] == 100_000.0
    assert out["largest_symbol"] == "JPM"
    assert out["largest_eur"] == 40_000.0
    assert out["largest_pct"] == 40.0
    assert out["largest_bit"] == "JPM €40,000 · 40%"
    assert "largest JPM €40,000 · 40%" in out["note"]
    assert out["concentration_warn"] is True
    assert out["equity_eur"] == 55_000.0
    assert out["crypto_eur"] == 25_000.0
    assert out["equity_pct"] == 68.8  # 55k / 80k
    assert out["crypto_pct"] == 31.2
    assert out["mix_bit"] == "eq €55,000 · 68.8% / cr €25,000 · 31.2%"
    assert "mix eq €55,000 · 68.8% / cr €25,000 · 31.2%" in out["note"]
    assert "· 69%" not in out["mix_bit"]
    assert "· 31%" not in out["mix_bit"]
    # Cost-only rows: missing marks are — not 0 (Group Matrix honesty)
    assert out["sleeve_marks_ready"] is True
    assert out["equity_mark_label"] == "—×2"
    assert out["crypto_mark_label"] == "—×1"
    assert "marks eq —×2 / cr —×1" in out["note"]


def test_book_risk_report_at_cap_speaks_tp_sl_live() -> None:
    """at_cap strip must not hide that defensive exits still fire."""
    from stock_checker.risk_halts import book_risk_report

    holds = [
        {"symbol": f"S{i}", "market_value": 10_000, "kind": "stock"}
        for i in range(5)
    ]
    out = book_risk_report(
        cash=5_000, equity=55_000, holdings=holds, max_positions=5
    )
    assert out["posture"] == "at_cap"
    assert out["slots"] == "5/5"
    assert out["defensive_exits_live"] is True
    assert "5/5 slots · at_cap" in out["note"]
    assert "TP/SL live" in out["note"]


def test_book_risk_report_overweight_speaks_tp_sl_live() -> None:
    from stock_checker.risk_halts import book_risk_report

    holds = [
        {"symbol": f"S{i}", "market_value": 8_000, "kind": "stock"}
        for i in range(6)
    ]
    out = book_risk_report(
        cash=2_000, equity=50_000, holdings=holds, max_positions=5
    )
    assert out["posture"] == "overweight"
    assert out["defensive_exits_live"] is True
    assert "TP/SL live" in out["note"]


def test_book_risk_report_sleeve_marks_weighted() -> None:
    from stock_checker.risk_halts import book_risk_report, sleeve_mark_returns

    holds = [
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 10_000,
            "market_value": 11_000,
            "unrealized_pct": 10.0,
            "marked": True,
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 30_000,
            "market_value": 27_000,
            "unrealized_pct": -10.0,
            "marked": True,
        },
        {
            "symbol": "ETH-USD",
            "kind": "crypto",
            "cost_basis": 5_000,
            "market_value": 5_000,
            "unrealized_pct": 0.0,
            "marked": False,  # cost flat — not a real mark
        },
    ]
    marks = sleeve_mark_returns(holds)
    # (10k*10 + 30k*-10) / 40k = -5.0
    assert marks["equity_mark_pct"] == -5.0
    assert marks["equity_mark_label"] == "-5.0%×2"
    assert marks["crypto_mark_label"] == "—×1"
    assert marks["crypto_mark_pct"] is None
    assert marks["equity_marked"] == 2
    assert "marks eq -5.0%×2 / cr —×1" in marks["sleeve_marks_bit"]

    out = book_risk_report(
        cash=10_000, equity=53_000, holdings=holds, max_positions=5
    )
    assert out["equity_mark_pct"] == -5.0
    assert "marks eq -5.0%×2 / cr —×1" in out["note"]
    # No hold ages → tenure strip empty (not in glance note)
    assert out["tenure_marks_ready"] is False
    assert out["tenure_marks_bit"] == ""
    assert out["tenure_unknown_lots"] == 3


def test_from_high_pct_keeps_tiny_nonzero() -> None:
    """Overview ``-0.0% from high`` hid the scan report's Visa ``-0.01%``."""
    from stock_checker.risk_halts import (
        format_chg_24h_pct,
        format_from_high_pct,
        format_pp,
        format_unsigned_pct,
    )

    assert format_from_high_pct(-0.00893954631801623) == "-0.01%"
    assert format_from_high_pct(0.0) == "+0.00%"
    assert format_from_high_pct(-1.1517624121434575) == "-1.15%"
    assert format_from_high_pct(-1.67) == "-1.67%"
    assert format_from_high_pct(-0.004) == "-0.004%"
    assert format_from_high_pct(0.006) == "+0.01%"
    assert format_chg_24h_pct(1.666305442584501) == "+1.67%"
    assert format_chg_24h_pct(0.6968924562069663) == "+0.70%"
    assert format_chg_24h_pct(-0.036985668053635) == "-0.04%"
    assert format_chg_24h_pct(0.0) == "+0.00%"
    assert format_unsigned_pct(0.002) == "0.002%"
    assert format_unsigned_pct(0.0) == "0.0%"
    assert format_unsigned_pct(1.65561) == "1.7%"
    assert format_pp(1.2) == "1.2"
    assert format_pp(2.0) == "2"
    assert format_pp(0.0) == "0"
    assert format_pp(0.004) == "0.004"


def test_sleeve_signed_pct_speaks_chip_ascii_minus() -> None:
    """Live chips ``-3.4%`` cannot sit beside sleeve marks ``lose −3.4%``."""
    from stock_checker.risk_halts import (
        format_ascii_signed_pct,
        format_sleeve_signed_pct,
    )

    assert format_sleeve_signed_pct(-3.4) == format_ascii_signed_pct(-3.4)
    assert format_sleeve_signed_pct(-3.4) == "-3.4%"
    assert "−" not in format_sleeve_signed_pct(-3.4)
    assert format_sleeve_signed_pct(2.1) == "+2.1%"


def test_sleeve_mark_label_keeps_tiny_nonzero_pct() -> None:
    """Book Marks ``cr −0.0%×1`` hid the same live ETH ``€-3`` lot."""
    from stock_checker.risk_halts import sleeve_mark_returns

    marks = sleeve_mark_returns(
        [
            {
                "symbol": "ETH-USD",
                "kind": "crypto",
                "cost_basis": 6_788.41,
                "market_value": 6_785.20,
                "unrealized_pct": -0.0472,
                "marked": True,
            }
        ]
    )
    assert marks["crypto_mark_label"] == "-0.05%×1"
    assert "+0.0%" not in marks["crypto_mark_label"]


def test_book_risk_report_refuses_bool_mv_and_mark_pct() -> None:
    """tradermonty #700/#655 + xang1234: True→€1 / ±1% must not invent conc/sleeve."""
    import math

    from stock_checker.risk_halts import book_risk_report, sleeve_mark_returns

    # Bool MV skipped — only readable AAPL owns largest weight.
    out = book_risk_report(
        cash=20_000,
        equity=100_000,
        max_positions=5,
        holdings=[
            {"symbol": "AAPL", "market_value": 10_000, "kind": "stock"},
            {"symbol": "FAKE", "market_value": True, "kind": "stock"},
            {"symbol": "GAP", "market_value": math.nan, "kind": "stock"},
        ],
    )
    assert out["largest_symbol"] == "AAPL"
    assert out["largest_eur"] == 10_000.0
    assert out["largest_pct"] == 10.0
    assert out["largest_bit"] == "AAPL €10,000 · 10%"
    assert out["concentration_warn"] is False
    tenth = book_risk_report(
        cash=91_437.96,
        equity=100_735.15,
        max_positions=5,
        holdings=[
            {"symbol": "VWCE.DE", "market_value": 9_297.19, "kind": "stock"},
        ],
    )
    assert tenth["largest_pct"] == 9.2
    assert tenth["largest_bit"] == "VWCE.DE €9,297.19 · 9.2%"
    assert "€9,297 ·" not in tenth["largest_bit"]
    assert tenth["cash_pct"] == 90.8
    assert tenth["cash_bit"] == "€91,437.96 · 90.8%"
    assert "· 91%" not in tenth["cash_bit"]
    assert "€91,438" not in tenth["cash_bit"]
    live_cash = book_risk_report(
        cash=61_078.71,
        equity=100_746.0,
        max_positions=5,
        holdings=[
            {"symbol": "VWCE.DE", "market_value": 9_297.19, "kind": "stock"},
        ],
    )
    assert live_cash["cash_pct"] == 60.6
    assert live_cash["cash_bit"] == "€61,078.71 · 60.6%"
    assert "· 61%" not in live_cash["cash_bit"]
    assert "€61,079" not in live_cash["cash_bit"]
    tiny_cash = book_risk_report(
        cash=40.0,
        equity=100_000.0,
        max_positions=5,
        holdings=[
            {"symbol": "AAPL", "market_value": 99_960.0, "kind": "stock"},
        ],
    )
    assert tiny_cash["cash_bit"] == "€40 · 0.04%"
    assert "· 0%" not in tiny_cash["cash_bit"]
    live_mix = book_risk_report(
        cash=61_078.71,
        equity=100_746.0,
        max_positions=5,
        holdings=[
            {"symbol": "VWCE.DE", "market_value": 32_592.99, "kind": "stock"},
            {"symbol": "ETH-USD", "market_value": 6_804.21, "kind": "crypto"},
        ],
    )
    assert live_mix["equity_pct"] == 82.7
    assert live_mix["crypto_pct"] == 17.3
    assert live_mix["mix_bit"] == "eq €32,592.99 · 82.7% / cr €6,804.21 · 17.3%"
    assert "· 83%" not in live_mix["mix_bit"]
    assert "· 17%" not in live_mix["mix_bit"]
    assert "€32,593" not in live_mix["mix_bit"]
    assert "€6,804 ·" not in live_mix["mix_bit"]
    tiny_mix = book_risk_report(
        cash=0.0,
        equity=100_000.0,
        max_positions=5,
        holdings=[
            {"symbol": "AAPL", "market_value": 99_960.0, "kind": "stock"},
            {"symbol": "ETH-USD", "market_value": 40.0, "kind": "crypto"},
        ],
    )
    assert tiny_mix["mix_bit"] == "eq €99,960 · 100% / cr €40 · 0.04%"
    assert "· 0%" not in tiny_mix["mix_bit"]
    tiny_mix_cents = book_risk_report(
        cash=0.0,
        equity=100_000.0,
        max_positions=5,
        holdings=[
            {"symbol": "AAPL", "market_value": 99_999.65, "kind": "stock"},
            {"symbol": "ETH-USD", "market_value": 0.35, "kind": "crypto"},
        ],
    )
    assert "cr €0.35" in tiny_mix_cents["mix_bit"]
    assert "cr €0 ·" not in tiny_mix_cents["mix_bit"]
    assert out["open_positions"] == 3

    # All MV unreadable → largest n/a (not empty-book 0% / invent €1).
    bad = book_risk_report(
        cash=20_000,
        equity=100_000,
        holdings=[
            {"symbol": "X", "market_value": True, "kind": "stock"},
            {"symbol": "Y", "market_value": False, "kind": "crypto"},
        ],
        max_positions=5,
    )
    assert bad["open_positions"] == 2
    assert bad["largest_symbol"] == ""
    assert bad["largest_eur"] is None
    assert bad["largest_pct"] is None
    assert bad["largest_bit"] == ""
    assert bad["concentration_warn"] is False
    assert "largest n/a · mv unreadable" in bad["note"]

    # Bool cash/equity → % n/a, but open lots still count (not wipe → 0 open /
    # invent calm empty book). Never invent cash 0% / largest 100% from a
    # holdings-only denom (xang1234 #772 incomplete-denom / desk strip €0 peer).
    # Absolute sleeve € still speaks when denom is missing (count≠€).
    junk = book_risk_report(
        cash=True,  # type: ignore[arg-type]
        equity=100_000,
        holdings=[{"symbol": "AAPL", "market_value": 10_000, "kind": "stock"}],
        max_positions=5,
    )
    assert junk["cash_eur"] is None
    assert junk["cash_pct"] is None
    assert junk["cash_bit"] == ""
    assert junk["largest_pct"] is None
    assert junk["largest_eur"] == 10_000.0
    assert junk["largest_symbol"] == "AAPL"
    assert junk["largest_bit"] == "AAPL €10,000"
    assert junk["open_positions"] == 1
    assert junk["slots"] == "1/5"
    assert "largest AAPL €10,000 · cash unreadable" in junk["note"]
    assert junk["concentration_warn"] is False
    # Sleeve mix of invested MV still honest (no cash in denom).
    assert junk["equity_eur"] == 10_000.0
    assert junk["crypto_eur"] == 0.0
    assert junk["equity_pct"] == 100.0
    assert junk["crypto_pct"] == 0.0
    assert junk["mix_bit"] == "eq €10,000 · 100% / cr €0 · 0%"
    assert "mix eq €10,000 · 100% / cr €0 · 0%" in junk["note"]

    # Bool unrealized_pct → unmarked (—), not invent +1.0%.
    marks = sleeve_mark_returns(
        [
            {
                "symbol": "AAPL",
                "kind": "stock",
                "cost_basis": 10_000,
                "market_value": 10_000,
                "unrealized_pct": True,
                "marked": True,
            }
        ]
    )
    assert marks["equity_mark_pct"] is None
    assert marks["equity_mark_label"] == "—×1"
    assert marks["equity_marked"] == 0


def test_tenure_mark_returns_week_month_buckets() -> None:
    from stock_checker.risk_halts import (
        TENURE_MONTH_SEC,
        TENURE_WEEK_SEC,
        book_risk_report,
        tenure_mark_returns,
    )

    holds = [
        {
            "symbol": "NEW",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": 4.0,
            "marked": True,
            "held_seconds": TENURE_WEEK_SEC - 1,
        },
        {
            "symbol": "MID",
            "kind": "stock",
            "cost_basis": 20_000,
            "unrealized_pct": -2.0,
            "marked": True,
            "held_seconds": TENURE_WEEK_SEC + 100,
        },
        {
            "symbol": "OLD",
            "kind": "crypto",
            "cost_basis": 5_000,
            "unrealized_pct": 8.0,
            "marked": True,
            "held_seconds": TENURE_MONTH_SEC + 1,
        },
        {
            "symbol": "NOAGE",
            "kind": "stock",
            "cost_basis": 1_000,
            "unrealized_pct": 50.0,
            "marked": True,
            # missing held_seconds
        },
        {
            "symbol": "FLAT",
            "kind": "stock",
            "cost_basis": 2_000,
            "held_seconds": TENURE_WEEK_SEC - 10,
            "marked": False,
        },
    ]
    tenure = tenure_mark_returns(holds)
    assert tenure["tenure_lt_7d_pct"] == 4.0
    assert tenure["tenure_lt_7d_label"] == "+4.0%×1"
    assert tenure["tenure_7_30d_pct"] == -2.0
    assert tenure["tenure_ge_30d_pct"] == 8.0
    assert tenure["tenure_unknown_lots"] == 1
    # FLAT has age but unmarked — does not dilute NEW's marked %
    assert "tenure <7d +4.0%×1 · 7–30d -2.0%×1 · ≥30d +8.0%×1" in tenure["tenure_marks_bit"]

    out = book_risk_report(cash=5_000, equity=43_000, holdings=holds, max_positions=5)
    assert out["tenure_marks_ready"] is True
    assert out["tenure_lt_7d_pct"] == 4.0
    # Tenure stays off the glance note (Book strip only)
    assert "tenure" not in out["note"]


def test_polarity_mark_returns_win_lose() -> None:
    from stock_checker.risk_halts import book_risk_report, polarity_mark_returns

    holds = [
        {
            "symbol": "WIN1",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": 10.0,
            "marked": True,
        },
        {
            "symbol": "WIN2",
            "kind": "stock",
            "cost_basis": 30_000,
            "unrealized_pct": 5.0,
            "marked": True,
        },
        {
            "symbol": "LOSE",
            "kind": "crypto",
            "cost_basis": 20_000,
            "unrealized_pct": -8.0,
            "marked": True,
        },
        {
            "symbol": "FLAT",
            "kind": "stock",
            "cost_basis": 5_000,
            "unrealized_pct": 0.0,
            "marked": True,
        },
        {
            "symbol": "DARK",
            "kind": "stock",
            "cost_basis": 4_000,
            "marked": False,
        },
    ]
    pol = polarity_mark_returns(holds)
    # win: (10k*10 + 30k*5) / 40k = 6.25
    assert pol["polarity_win_pct"] == 6.25
    assert pol["polarity_win_label"] == "+6.2%×2"
    assert pol["polarity_lose_pct"] == -8.0
    assert pol["polarity_lose_label"] == "-8.0%×1"
    assert pol["polarity_win_lots"] == 2
    assert pol["polarity_lose_lots"] == 1
    assert pol["polarity_flat_lots"] == 1
    assert pol["polarity_unmarked_lots"] == 1
    assert "polarity win +6.2%×2 · lose -8.0%×1" in pol["polarity_marks_bit"]

    out = book_risk_report(cash=10_000, equity=70_000, holdings=holds, max_positions=5)
    assert out["polarity_marks_ready"] is True
    assert out["polarity_win_pct"] == 6.25
    # Polarity stays off the glance note (Book strip only)
    assert "polarity" not in out["note"]
    assert "win +" not in out["note"]


def test_size_mark_returns_median_split() -> None:
    from stock_checker.risk_halts import book_risk_report, size_mark_returns

    holds = [
        {
            "symbol": "SM",
            "kind": "stock",
            "cost_basis": 5_000,
            "unrealized_pct": 10.0,
            "marked": True,
        },
        {
            "symbol": "LG1",
            "kind": "stock",
            "cost_basis": 20_000,
            "unrealized_pct": -4.0,
            "marked": True,
        },
        {
            "symbol": "LG2",
            "kind": "crypto",
            "cost_basis": 30_000,
            "unrealized_pct": 2.0,
            "marked": True,
        },
        {
            "symbol": "DARK",
            "kind": "stock",
            "cost_basis": 1_000,
            "marked": False,
        },
    ]
    size = size_mark_returns(holds)
    # Sorted costs: 1k DARK, 5k SM | 20k LG1, 30k LG2 (mid=2)
    # small: DARK unmarked + SM marked → only SM in weight → +10%
    assert size["size_small_pct"] == 10.0
    assert size["size_small_label"] == "+10.0%×1"
    assert size["size_small_lots"] == 2
    # large: (20k*-4 + 30k*2) / 50k = -0.4
    assert size["size_large_pct"] == -0.4
    assert size["size_large_label"] == "-0.4%×2"
    assert size["size_large_lots"] == 2
    assert "size lg -0.4%×2 · sm +10.0%×1" in size["size_marks_bit"]

    alone = size_mark_returns(
        [
            {
                "symbol": "ONLY",
                "cost_basis": 10_000,
                "unrealized_pct": 5.0,
                "marked": True,
            }
        ]
    )
    assert alone["size_marks_ready"] is False
    assert alone["size_marks_bit"] == ""

    out = book_risk_report(cash=10_000, equity=66_000, holdings=holds, max_positions=5)
    assert out["size_marks_ready"] is True
    assert out["size_large_pct"] == -0.4
    # Size stays off the glance note (Book strip only)
    assert "size " not in out["note"]


def test_leader_mark_returns_top_vs_rest() -> None:
    from stock_checker.risk_halts import book_risk_report, leader_mark_returns

    holds = [
        {
            "symbol": "big",
            "kind": "stock",
            "cost_basis": 40_000,
            "unrealized_pct": -5.0,
            "marked": True,
        },
        {
            "symbol": "A",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": 10.0,
            "marked": True,
        },
        {
            "symbol": "B",
            "kind": "crypto",
            "cost_basis": 20_000,
            "unrealized_pct": 4.0,
            "marked": True,
        },
        {
            "symbol": "DARK",
            "kind": "stock",
            "cost_basis": 5_000,
            "marked": False,
        },
    ]
    leader = leader_mark_returns(holds)
    assert leader["leader_symbol"] == "BIG"
    assert leader["leader_mark_pct"] == -5.0
    assert leader["leader_mark_label"] == "-5.0%×1"
    # rest: (10k*10 + 20k*4) / 30k = 6.0 — DARK unmarked does not dilute
    assert leader["leader_rest_pct"] == 6.0
    assert leader["leader_rest_label"] == "+6.0%×2"
    assert leader["leader_lots"] == 1
    assert leader["leader_rest_lots"] == 3
    assert leader["leader_cost_share"] == round(40_000 / 75_000 * 100.0, 1)
    assert "leader top BIG -5.0%×1 · rest +6.0%×2" in leader["leader_marks_bit"]

    alone = leader_mark_returns(
        [
            {
                "symbol": "ONLY",
                "cost_basis": 10_000,
                "unrealized_pct": 5.0,
                "marked": True,
            }
        ]
    )
    assert alone["leader_marks_ready"] is False
    assert alone["leader_marks_bit"] == ""

    out = book_risk_report(cash=5_000, equity=80_000, holdings=holds, max_positions=5)
    assert out["leader_marks_ready"] is True
    assert out["leader_symbol"] == "BIG"
    assert out["leader_mark_pct"] == -5.0
    # Leader stays off the glance note (Book strip only)
    assert "leader " not in out["note"]


def test_venue_mark_returns_us_xetra_crypto() -> None:
    from stock_checker.risk_halts import book_risk_report, venue_mark_returns

    holds = [
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": 10.0,
            "marked": True,
        },
        {
            "symbol": "SAP.DE",
            "kind": "stock",
            "cost_basis": 20_000,
            "unrealized_pct": -5.0,
            "marked": True,
        },
        {
            "symbol": "BTC-USD",
            "kind": "crypto",
            "cost_basis": 5_000,
            "unrealized_pct": 8.0,
            "marked": True,
        },
        {
            "symbol": "SIE.DE",
            "kind": "stock",
            "cost_basis": 8_000,
            "marked": False,
        },
    ]
    venue = venue_mark_returns(holds)
    assert venue["venue_us_pct"] == 10.0
    assert venue["venue_us_label"] == "+10.0%×1"
    assert venue["venue_xetra_pct"] == -5.0
    assert venue["venue_xetra_label"] == "-5.0%×1"
    assert venue["venue_xetra_lots"] == 2
    assert venue["venue_crypto_pct"] == 8.0
    assert venue["venue_crypto_label"] == "+8.0%×1"
    assert venue["venue_marks_ready"] is True
    assert "venue us +10.0%×1 · de -5.0%×1 · cr +8.0%×1" in venue["venue_marks_bit"]

    out = book_risk_report(cash=5_000, equity=80_000, holdings=holds, max_positions=5)
    assert out["venue_marks_ready"] is True
    assert out["venue_xetra_label"] == "-5.0%×1"
    # Venue stays off the glance note (Book strip only)
    assert "venue " not in out["note"]


def test_exit_band_mark_returns_tp_mid_sl() -> None:
    from stock_checker.risk_halts import book_risk_report, exit_band_mark_returns

    holds = [
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": 7.0,  # ≥75% of +8% → near TP
            "marked": True,
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 20_000,
            "unrealized_pct": 2.0,  # mid
            "marked": True,
        },
        {
            "symbol": "SAP.DE",
            "kind": "stock",
            "cost_basis": 5_000,
            "unrealized_pct": -4.0,  # ≤−75% of −5% → near SL
            "marked": True,
        },
        {
            "symbol": "BTC-USD",
            "kind": "crypto",
            "cost_basis": 8_000,
            "unrealized_pct": 8.0,  # ≥75% of +10% → near TP
            "marked": True,
        },
        {
            "symbol": "ETH-USD",
            "kind": "crypto",
            "cost_basis": 4_000,
            "marked": False,
        },
    ]
    band = exit_band_mark_returns(holds)
    # TP: AAPL 10k@7 + BTC 8k@8 → (70k+64k)/18k = 7.444… → 7.44
    assert band["exit_band_tp_pct"] == 7.44
    assert band["exit_band_tp_label"] == "+7.4%×2"
    assert band["exit_band_tp_lots"] == 2
    assert band["exit_band_mid_pct"] == 2.0
    assert band["exit_band_mid_label"] == "+2.0%×1"
    assert band["exit_band_sl_pct"] == -4.0
    assert band["exit_band_sl_label"] == "-4.0%×1"
    assert band["exit_band_unmarked_lots"] == 1
    assert band["exit_band_marks_ready"] is True
    assert "exit tp +7.4%×2 · mid +2.0%×1 · sl -4.0%×1" in band["exit_band_marks_bit"]

    out = book_risk_report(cash=5_000, equity=80_000, holdings=holds, max_positions=5)
    assert out["exit_band_marks_ready"] is True
    assert out["exit_band_tp_label"] == "+7.4%×2"
    # Exit band stays off the glance note (Book strip only)
    assert "exit " not in out["note"]


def test_entry_session_mark_returns_weekday_vs_weekend() -> None:
    from stock_checker.risk_halts import (
        book_risk_report,
        entry_session_mark_returns,
    )

    holds = [
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": 3.0,
            "marked": True,
            "bought_at": "2026-09-15T14:00:00Z",
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 5_000,
            "unrealized_pct": -1.0,
            "marked": True,
            "bought_at": "2026-09-16T10:00:00Z",
        },
        {
            "symbol": "BTC-USD",
            "kind": "crypto",
            "cost_basis": 8_000,
            "unrealized_pct": 5.0,
            "marked": True,
            "bought_at": "2026-09-13T18:00:00Z",
        },
        {
            "symbol": "ETH-USD",
            "kind": "crypto",
            "cost_basis": 2_000,
            "marked": False,
            "bought_at": "2026-09-12T12:00:00Z",
        },
        {
            "symbol": "SAP.DE",
            "kind": "stock",
            "cost_basis": 4_000,
            "unrealized_pct": 2.0,
            "marked": True,
        },
    ]
    sm = entry_session_mark_returns(holds)
    assert sm["entry_session_wd_pct"] == 1.67
    assert sm["entry_session_wd_label"] == "+1.7%×2"
    assert sm["entry_session_wd_lots"] == 2
    assert sm["entry_session_we_pct"] == 5.0
    assert sm["entry_session_we_label"] == "+5.0%×1"
    assert sm["entry_session_we_lots"] == 2
    assert sm["entry_session_unknown_lots"] == 1
    assert sm["entry_session_marks_ready"] is True
    assert "wd +1.7%×2" in sm["entry_session_marks_bit"]
    assert "we +5.0%×1" in sm["entry_session_marks_bit"]

    empty = entry_session_mark_returns([])
    assert empty["entry_session_marks_ready"] is False
    assert empty["entry_session_marks_bit"] == ""

    out = book_risk_report(
        cash=1_000,
        equity=30_000,
        holdings=holds,
        max_positions=5,
    )
    assert out["entry_session_marks_ready"] is True
    assert out["entry_session_wd_pct"] == 1.67


def test_entry_hours_mark_returns_open_closed_crypto() -> None:
    from stock_checker.risk_halts import (
        book_risk_report,
        entry_hours_mark_returns,
    )

    # Tue 2026-09-15 14:00Z = 10:00 ET → US RTH open
    # Tue 2026-09-15 22:00Z = 18:00 ET → US closed (AH)
    # Sat 2026-09-12 → weekend equity closed
    # Crypto always cr (24/7)
    holds = [
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": 4.0,
            "marked": True,
            "bought_at": "2026-09-15T14:00:00Z",
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 5_000,
            "unrealized_pct": -2.0,
            "marked": True,
            "bought_at": "2026-09-15T22:00:00Z",
        },
        {
            "symbol": "SAP.DE",
            "kind": "stock",
            "cost_basis": 5_000,
            "unrealized_pct": 1.0,
            "marked": True,
            "bought_at": "2026-09-12T12:00:00Z",
        },
        {
            "symbol": "BTC-USD",
            "kind": "crypto",
            "cost_basis": 8_000,
            "unrealized_pct": 6.0,
            "marked": True,
            "bought_at": "2026-09-13T03:00:00Z",
        },
        {
            "symbol": "NVDA",
            "kind": "stock",
            "cost_basis": 3_000,
            "unrealized_pct": 2.0,
            "marked": True,
        },
    ]
    hm = entry_hours_mark_returns(holds)
    assert hm["entry_hours_open_pct"] == 4.0
    assert hm["entry_hours_open_label"] == "+4.0%×1"
    assert hm["entry_hours_open_lots"] == 1
    assert hm["entry_hours_closed_pct"] == -0.5
    assert hm["entry_hours_closed_label"] == "-0.5%×2"
    assert hm["entry_hours_closed_lots"] == 2
    assert hm["entry_hours_cr_pct"] == 6.0
    assert hm["entry_hours_cr_label"] == "+6.0%×1"
    assert hm["entry_hours_cr_lots"] == 1
    assert hm["entry_hours_unknown_lots"] == 1
    assert hm["entry_hours_marks_ready"] is True
    assert "open +4.0%×1" in hm["entry_hours_marks_bit"]
    assert "closed -0.5%×2" in hm["entry_hours_marks_bit"]
    assert "cr +6.0%×1" in hm["entry_hours_marks_bit"]

    empty = entry_hours_mark_returns([])
    assert empty["entry_hours_marks_ready"] is False
    assert empty["entry_hours_marks_bit"] == ""

    out = book_risk_report(
        cash=1_000,
        equity=32_000,
        holdings=holds,
        max_positions=5,
    )
    assert out["entry_hours_marks_ready"] is True
    assert out["entry_hours_open_pct"] == 4.0


def test_entry_rebuy_mark_returns_prior_sell_vs_fresh() -> None:
    from stock_checker.risk_halts import (
        book_risk_report,
        entry_rebuy_mark_returns,
    )

    holds = [
        {
            "symbol": "SCHW",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": -1.5,
            "marked": True,
            "bought_at": "2026-09-15T16:00:00Z",
        },
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 8_000,
            "unrealized_pct": 3.0,
            "marked": True,
            "bought_at": "2026-09-14T14:00:00Z",
        },
        {
            "symbol": "BTC-USD",
            "kind": "crypto",
            "cost_basis": 5_000,
            "unrealized_pct": 2.0,
            "marked": True,
            "bought_at": "2026-09-13T12:00:00Z",
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 4_000,
            "unrealized_pct": 1.0,
            "marked": True,
        },
    ]
    trades = [
        {
            "type": "SELL",
            "symbol": "SCHW",
            "timestamp": "2026-09-15T12:00:00Z",
            "quantity": 10,
            "price": 70,
        },
        {
            "type": "BUY",
            "symbol": "SCHW",
            "timestamp": "2026-09-15T16:00:00Z",
            "quantity": 10,
            "price": 71,
        },
        {
            "type": "SELL",
            "symbol": "AAPL",
            "timestamp": "2026-09-16T10:00:00Z",
            "quantity": 5,
            "price": 200,
        },
    ]
    rm = entry_rebuy_mark_returns(holds, trades)
    assert rm["entry_rebuy_rebuy_pct"] == -1.5
    assert rm["entry_rebuy_rebuy_label"] == "-1.5%×1"
    assert rm["entry_rebuy_rebuy_lots"] == 1
    assert rm["entry_rebuy_fresh_pct"] == round(
        (8_000 * 3.0 + 5_000 * 2.0) / 13_000, 2
    )
    assert rm["entry_rebuy_fresh_label"] == "+2.6%×2"
    assert rm["entry_rebuy_fresh_lots"] == 2
    assert rm["entry_rebuy_unknown_lots"] == 1
    assert rm["entry_rebuy_marks_ready"] is True
    assert "rebuy -1.5%×1" in rm["entry_rebuy_marks_bit"]
    assert "fresh +2.6%×2" in rm["entry_rebuy_marks_bit"]

    empty = entry_rebuy_mark_returns([], [])
    assert empty["entry_rebuy_marks_ready"] is False
    assert empty["entry_rebuy_marks_bit"] == ""

    no_ledger = entry_rebuy_mark_returns(
        [
            {
                "symbol": "NVDA",
                "kind": "stock",
                "cost_basis": 2_000,
                "unrealized_pct": 4.0,
                "marked": True,
                "bought_at": "2026-09-10T12:00:00Z",
            }
        ],
        None,
    )
    assert no_ledger["entry_rebuy_fresh_pct"] == 4.0
    assert no_ledger["entry_rebuy_rebuy_lots"] == 0

    out = book_risk_report(
        cash=1_000,
        equity=28_000,
        holdings=holds,
        max_positions=5,
        trades=trades,
    )
    assert out["entry_rebuy_marks_ready"] is True
    assert out["entry_rebuy_rebuy_pct"] == -1.5
    assert "rebuy " not in out["note"]


def test_entry_rebuy_gap_mark_returns_fast_vs_cool_vs_fresh() -> None:
    from stock_checker.risk_halts import (
        DEFAULT_REBUY_COOLDOWN_SEC,
        book_risk_report,
        entry_rebuy_gap_mark_returns,
    )

    # SCHW: sell → buy 1h later (fast, inside 24h cooldown)
    # WMT: sell → buy 25h later (cool)
    # AAPL: no prior sell (fresh)
    # MSFT: missing bought_at (unknown)
    holds = [
        {
            "symbol": "SCHW",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": -1.5,
            "marked": True,
            "bought_at": "2026-09-15T13:00:00Z",
        },
        {
            "symbol": "WMT",
            "kind": "stock",
            "cost_basis": 8_000,
            "unrealized_pct": 2.0,
            "marked": True,
            "bought_at": "2026-09-16T13:00:00Z",
        },
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 5_000,
            "unrealized_pct": 3.0,
            "marked": True,
            "bought_at": "2026-09-14T14:00:00Z",
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 4_000,
            "unrealized_pct": 1.0,
            "marked": True,
        },
    ]
    trades = [
        {
            "type": "SELL",
            "symbol": "SCHW",
            "timestamp": "2026-09-15T12:00:00Z",
            "exit_reason": "rotation",
            "quantity": 10,
            "price": 70,
        },
        {
            "type": "SELL",
            "symbol": "WMT",
            "timestamp": "2026-09-15T12:00:00Z",
            "exit_reason": "tp",
            "quantity": 20,
            "price": 80,
        },
        {
            "type": "BUY",
            "symbol": "SCHW",
            "timestamp": "2026-09-15T13:00:00Z",
            "quantity": 10,
            "price": 71,
        },
        {
            "type": "BUY",
            "symbol": "WMT",
            "timestamp": "2026-09-16T13:00:00Z",
            "quantity": 20,
            "price": 82,
        },
    ]
    gm = entry_rebuy_gap_mark_returns(holds, trades)
    assert gm["entry_rebuy_gap_cooldown_sec"] == float(DEFAULT_REBUY_COOLDOWN_SEC)
    assert gm["entry_rebuy_gap_fast_pct"] == -1.5
    assert gm["entry_rebuy_gap_fast_label"] == "-1.5%×1"
    assert gm["entry_rebuy_gap_fast_lots"] == 1
    assert gm["entry_rebuy_gap_cool_pct"] == 2.0
    assert gm["entry_rebuy_gap_cool_label"] == "+2.0%×1"
    assert gm["entry_rebuy_gap_cool_lots"] == 1
    assert gm["entry_rebuy_gap_fresh_pct"] == 3.0
    assert gm["entry_rebuy_gap_fresh_label"] == "+3.0%×1"
    assert gm["entry_rebuy_gap_fresh_lots"] == 1
    assert gm["entry_rebuy_gap_unknown_lots"] == 1
    assert gm["entry_rebuy_gap_marks_ready"] is True
    assert "fast -1.5%×1" in gm["entry_rebuy_gap_marks_bit"]
    assert "cool +2.0%×1" in gm["entry_rebuy_gap_marks_bit"]
    assert "fresh +3.0%×1" in gm["entry_rebuy_gap_marks_bit"]

    empty = entry_rebuy_gap_mark_returns([], [])
    assert empty["entry_rebuy_gap_marks_ready"] is False
    assert empty["entry_rebuy_gap_marks_bit"] == ""

    no_ledger = entry_rebuy_gap_mark_returns(
        [
            {
                "symbol": "NVDA",
                "kind": "stock",
                "cost_basis": 2_000,
                "unrealized_pct": 4.0,
                "marked": True,
                "bought_at": "2026-09-10T12:00:00Z",
            }
        ],
        None,
    )
    assert no_ledger["entry_rebuy_gap_fresh_pct"] == 4.0
    assert no_ledger["entry_rebuy_gap_fast_lots"] == 0

    # Custom short cooldown: WMT 25h gap becomes fast when cooldown is 48h
    short = entry_rebuy_gap_mark_returns(
        holds, trades, cooldown_seconds=48 * 3600
    )
    assert short["entry_rebuy_gap_fast_lots"] == 2
    assert short["entry_rebuy_gap_cool_lots"] == 0

    out = book_risk_report(
        cash=1_000,
        equity=28_000,
        holdings=holds,
        max_positions=5,
        min_hold_seconds=float(DEFAULT_REBUY_COOLDOWN_SEC),
        trades=trades,
    )
    assert out["entry_rebuy_gap_marks_ready"] is True
    assert out["entry_rebuy_gap_fast_pct"] == -1.5
    assert out["entry_rebuy_gap_cool_pct"] == 2.0
    assert "gap " not in out["note"]


def test_entry_post_sl_mark_returns_sl_vs_oth_vs_fresh() -> None:
    from stock_checker.risk_halts import (
        book_risk_report,
        entry_post_sl_mark_returns,
    )

    holds = [
        {
            "symbol": "ESP",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": -2.0,
            "marked": True,
            "bought_at": "2026-09-15T18:00:00Z",
        },
        {
            "symbol": "SCHW",
            "kind": "stock",
            "cost_basis": 8_000,
            "unrealized_pct": 1.5,
            "marked": True,
            "bought_at": "2026-09-15T16:00:00Z",
        },
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 5_000,
            "unrealized_pct": 3.0,
            "marked": True,
            "bought_at": "2026-09-14T14:00:00Z",
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 4_000,
            "unrealized_pct": 1.0,
            "marked": True,
        },
    ]
    trades = [
        {
            "type": "SELL",
            "symbol": "ESP",
            "timestamp": "2026-09-15T12:00:00Z",
            "exit_reason": "sl",
            "quantity": 10,
            "price": 50,
        },
        {
            "type": "SELL",
            "symbol": "ESP",
            "timestamp": "2026-09-14T12:00:00Z",
            "exit_reason": "tp",
            "quantity": 5,
            "price": 55,
        },
        {
            "type": "SELL",
            "symbol": "SCHW",
            "timestamp": "2026-09-15T12:00:00Z",
            "exit_reason": "rotation",
            "quantity": 10,
            "price": 70,
        },
        {
            "type": "BUY",
            "symbol": "ESP",
            "timestamp": "2026-09-15T18:00:00Z",
            "quantity": 10,
            "price": 48,
        },
    ]
    pm = entry_post_sl_mark_returns(holds, trades)
    assert pm["entry_post_sl_sl_pct"] == -2.0
    assert pm["entry_post_sl_sl_label"] == "-2.0%×1"
    assert pm["entry_post_sl_sl_lots"] == 1
    assert pm["entry_post_sl_oth_pct"] == 1.5
    assert pm["entry_post_sl_oth_label"] == "+1.5%×1"
    assert pm["entry_post_sl_oth_lots"] == 1
    assert pm["entry_post_sl_fresh_pct"] == 3.0
    assert pm["entry_post_sl_fresh_label"] == "+3.0%×1"
    assert pm["entry_post_sl_fresh_lots"] == 1
    assert pm["entry_post_sl_unknown_lots"] == 1
    assert pm["entry_post_sl_marks_ready"] is True
    assert "sl -2.0%×1" in pm["entry_post_sl_marks_bit"]
    assert "oth +1.5%×1" in pm["entry_post_sl_marks_bit"]
    assert "fresh +3.0%×1" in pm["entry_post_sl_marks_bit"]

    empty = entry_post_sl_mark_returns([], [])
    assert empty["entry_post_sl_marks_ready"] is False
    assert empty["entry_post_sl_marks_bit"] == ""

    no_ledger = entry_post_sl_mark_returns(
        [
            {
                "symbol": "NVDA",
                "kind": "stock",
                "cost_basis": 2_000,
                "unrealized_pct": 4.0,
                "marked": True,
                "bought_at": "2026-09-10T12:00:00Z",
            }
        ],
        None,
    )
    assert no_ledger["entry_post_sl_fresh_pct"] == 4.0
    assert no_ledger["entry_post_sl_sl_lots"] == 0

    out = book_risk_report(
        cash=1_000,
        equity=28_000,
        holdings=holds,
        max_positions=5,
        trades=trades,
    )
    assert out["entry_post_sl_marks_ready"] is True
    assert out["entry_post_sl_sl_pct"] == -2.0
    assert "post-sl " not in out["note"]


def test_entry_post_tp_mark_returns_tp_vs_oth_vs_fresh() -> None:
    from stock_checker.risk_halts import (
        book_risk_report,
        entry_post_tp_mark_returns,
    )

    holds = [
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": -1.0,
            "marked": True,
            "bought_at": "2026-09-15T18:00:00Z",
        },
        {
            "symbol": "ESP",
            "kind": "stock",
            "cost_basis": 8_000,
            "unrealized_pct": 2.0,
            "marked": True,
            "bought_at": "2026-09-15T16:00:00Z",
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 5_000,
            "unrealized_pct": 3.5,
            "marked": True,
            "bought_at": "2026-09-14T14:00:00Z",
        },
        {
            "symbol": "NVDA",
            "kind": "stock",
            "cost_basis": 4_000,
            "unrealized_pct": 1.0,
            "marked": True,
        },
    ]
    trades = [
        {
            "type": "SELL",
            "symbol": "AAPL",
            "timestamp": "2026-09-15T12:00:00Z",
            "exit_reason": "tp",
            "quantity": 10,
            "price": 200,
        },
        {
            "type": "SELL",
            "symbol": "AAPL",
            "timestamp": "2026-09-14T12:00:00Z",
            "exit_reason": "sl",
            "quantity": 5,
            "price": 180,
        },
        {
            "type": "SELL",
            "symbol": "ESP",
            "timestamp": "2026-09-15T12:00:00Z",
            "exit_reason": "sl",
            "quantity": 10,
            "price": 50,
        },
        {
            "type": "BUY",
            "symbol": "AAPL",
            "timestamp": "2026-09-15T18:00:00Z",
            "quantity": 10,
            "price": 195,
        },
    ]
    pm = entry_post_tp_mark_returns(holds, trades)
    assert pm["entry_post_tp_tp_pct"] == -1.0
    assert pm["entry_post_tp_tp_label"] == "-1.0%×1"
    assert pm["entry_post_tp_tp_lots"] == 1
    assert pm["entry_post_tp_oth_pct"] == 2.0
    assert pm["entry_post_tp_oth_label"] == "+2.0%×1"
    assert pm["entry_post_tp_oth_lots"] == 1
    assert pm["entry_post_tp_fresh_pct"] == 3.5
    assert pm["entry_post_tp_fresh_label"] == "+3.5%×1"
    assert pm["entry_post_tp_fresh_lots"] == 1
    assert pm["entry_post_tp_unknown_lots"] == 1
    assert pm["entry_post_tp_marks_ready"] is True
    assert "tp -1.0%×1" in pm["entry_post_tp_marks_bit"]
    assert "oth +2.0%×1" in pm["entry_post_tp_marks_bit"]
    assert "fresh +3.5%×1" in pm["entry_post_tp_marks_bit"]

    empty = entry_post_tp_mark_returns([], [])
    assert empty["entry_post_tp_marks_ready"] is False
    assert empty["entry_post_tp_marks_bit"] == ""

    no_ledger = entry_post_tp_mark_returns(
        [
            {
                "symbol": "GOOG",
                "kind": "stock",
                "cost_basis": 2_000,
                "unrealized_pct": 4.0,
                "marked": True,
                "bought_at": "2026-09-10T12:00:00Z",
            }
        ],
        None,
    )
    assert no_ledger["entry_post_tp_fresh_pct"] == 4.0
    assert no_ledger["entry_post_tp_tp_lots"] == 0

    out = book_risk_report(
        cash=1_000,
        equity=28_000,
        holdings=holds,
        max_positions=5,
        trades=trades,
    )
    assert out["entry_post_tp_marks_ready"] is True
    assert out["entry_post_tp_tp_pct"] == -1.0
    assert "post-tp " not in out["note"]


def test_entry_post_rotation_mark_returns_rot_vs_oth_vs_fresh() -> None:
    from stock_checker.risk_halts import (
        book_risk_report,
        entry_post_rotation_mark_returns,
    )

    holds = [
        {
            "symbol": "SCHW",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": -1.2,
            "marked": True,
            "bought_at": "2026-09-15T18:00:00Z",
        },
        {
            "symbol": "ESP",
            "kind": "stock",
            "cost_basis": 8_000,
            "unrealized_pct": 2.0,
            "marked": True,
            "bought_at": "2026-09-15T16:00:00Z",
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 5_000,
            "unrealized_pct": 3.5,
            "marked": True,
            "bought_at": "2026-09-14T14:00:00Z",
        },
        {
            "symbol": "NVDA",
            "kind": "stock",
            "cost_basis": 4_000,
            "unrealized_pct": 1.0,
            "marked": True,
        },
    ]
    trades = [
        {
            "type": "SELL",
            "symbol": "SCHW",
            "timestamp": "2026-09-15T12:00:00Z",
            "exit_reason": "rotation",
            "quantity": 10,
            "price": 70,
        },
        {
            "type": "SELL",
            "symbol": "SCHW",
            "timestamp": "2026-09-14T12:00:00Z",
            "exit_reason": "tp",
            "quantity": 5,
            "price": 72,
        },
        {
            "type": "SELL",
            "symbol": "ESP",
            "timestamp": "2026-09-15T12:00:00Z",
            "exit_reason": "sl",
            "quantity": 10,
            "price": 50,
        },
        {
            "type": "BUY",
            "symbol": "SCHW",
            "timestamp": "2026-09-15T18:00:00Z",
            "quantity": 10,
            "price": 68,
        },
    ]
    pm = entry_post_rotation_mark_returns(holds, trades)
    assert pm["entry_post_rot_rot_pct"] == -1.2
    assert pm["entry_post_rot_rot_label"] == "-1.2%×1"
    assert pm["entry_post_rot_rot_lots"] == 1
    assert pm["entry_post_rot_oth_pct"] == 2.0
    assert pm["entry_post_rot_oth_label"] == "+2.0%×1"
    assert pm["entry_post_rot_oth_lots"] == 1
    assert pm["entry_post_rot_fresh_pct"] == 3.5
    assert pm["entry_post_rot_fresh_label"] == "+3.5%×1"
    assert pm["entry_post_rot_fresh_lots"] == 1
    assert pm["entry_post_rot_unknown_lots"] == 1
    assert pm["entry_post_rot_marks_ready"] is True
    assert "rot -1.2%×1" in pm["entry_post_rot_marks_bit"]
    assert "oth +2.0%×1" in pm["entry_post_rot_marks_bit"]
    assert "fresh +3.5%×1" in pm["entry_post_rot_marks_bit"]

    empty = entry_post_rotation_mark_returns([], [])
    assert empty["entry_post_rot_marks_ready"] is False
    assert empty["entry_post_rot_marks_bit"] == ""

    no_ledger = entry_post_rotation_mark_returns(
        [
            {
                "symbol": "GOOG",
                "kind": "stock",
                "cost_basis": 2_000,
                "unrealized_pct": 4.0,
                "marked": True,
                "bought_at": "2026-09-10T12:00:00Z",
            }
        ],
        None,
    )
    assert no_ledger["entry_post_rot_fresh_pct"] == 4.0
    assert no_ledger["entry_post_rot_rot_lots"] == 0

    out = book_risk_report(
        cash=1_000,
        equity=28_000,
        holdings=holds,
        max_positions=5,
        trades=trades,
    )
    assert out["entry_post_rot_marks_ready"] is True
    assert out["entry_post_rot_rot_pct"] == -1.2
    assert "post-rot " not in out["note"]


def test_entry_post_trim_mark_returns_trim_vs_oth_vs_fresh() -> None:
    from stock_checker.risk_halts import (
        book_risk_report,
        entry_post_trim_mark_returns,
    )

    holds = [
        {
            "symbol": "WMT",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": -0.8,
            "marked": True,
            "bought_at": "2026-09-15T18:00:00Z",
        },
        {
            "symbol": "ESP",
            "kind": "stock",
            "cost_basis": 8_000,
            "unrealized_pct": 2.0,
            "marked": True,
            "bought_at": "2026-09-15T16:00:00Z",
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 5_000,
            "unrealized_pct": 3.5,
            "marked": True,
            "bought_at": "2026-09-14T14:00:00Z",
        },
        {
            "symbol": "NVDA",
            "kind": "stock",
            "cost_basis": 4_000,
            "unrealized_pct": 1.0,
            "marked": True,
        },
    ]
    trades = [
        {
            "type": "SELL",
            "symbol": "WMT",
            "timestamp": "2026-09-15T12:00:00Z",
            "exit_reason": "trim",
            "quantity": 10,
            "price": 70,
        },
        {
            "type": "SELL",
            "symbol": "WMT",
            "timestamp": "2026-09-14T12:00:00Z",
            "exit_reason": "tp",
            "quantity": 5,
            "price": 72,
        },
        {
            "type": "SELL",
            "symbol": "ESP",
            "timestamp": "2026-09-15T12:00:00Z",
            "exit_reason": "sl",
            "quantity": 10,
            "price": 50,
        },
        {
            "type": "BUY",
            "symbol": "WMT",
            "timestamp": "2026-09-15T18:00:00Z",
            "quantity": 10,
            "price": 68,
        },
    ]
    pm = entry_post_trim_mark_returns(holds, trades)
    assert pm["entry_post_trim_trim_pct"] == -0.8
    assert pm["entry_post_trim_trim_label"] == "-0.8%×1"
    assert pm["entry_post_trim_trim_lots"] == 1
    assert pm["entry_post_trim_oth_pct"] == 2.0
    assert pm["entry_post_trim_oth_label"] == "+2.0%×1"
    assert pm["entry_post_trim_oth_lots"] == 1
    assert pm["entry_post_trim_fresh_pct"] == 3.5
    assert pm["entry_post_trim_fresh_label"] == "+3.5%×1"
    assert pm["entry_post_trim_fresh_lots"] == 1
    assert pm["entry_post_trim_unknown_lots"] == 1
    assert pm["entry_post_trim_marks_ready"] is True
    assert "trim -0.8%×1" in pm["entry_post_trim_marks_bit"]
    assert "oth +2.0%×1" in pm["entry_post_trim_marks_bit"]
    assert "fresh +3.5%×1" in pm["entry_post_trim_marks_bit"]

    empty = entry_post_trim_mark_returns([], [])
    assert empty["entry_post_trim_marks_ready"] is False
    assert empty["entry_post_trim_marks_bit"] == ""

    no_ledger = entry_post_trim_mark_returns(
        [
            {
                "symbol": "GOOG",
                "kind": "stock",
                "cost_basis": 2_000,
                "unrealized_pct": 4.0,
                "marked": True,
                "bought_at": "2026-09-10T12:00:00Z",
            }
        ],
        None,
    )
    assert no_ledger["entry_post_trim_fresh_pct"] == 4.0
    assert no_ledger["entry_post_trim_trim_lots"] == 0

    out = book_risk_report(
        cash=1_000,
        equity=28_000,
        holdings=holds,
        max_positions=5,
        trades=trades,
    )
    assert out["entry_post_trim_marks_ready"] is True
    assert out["entry_post_trim_trim_pct"] == -0.8
    assert "post-trim " not in out["note"]


def test_entry_buy_fee_mark_returns_free_vs_paid() -> None:
    from stock_checker.risk_halts import (
        book_risk_report,
        entry_buy_fee_mark_returns,
    )

    holds = [
        {
            "symbol": "WMT",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": -0.5,
            "marked": True,
            "bought_at": "2026-09-15T18:00:00Z",
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 8_000,
            "unrealized_pct": 2.5,
            "marked": True,
            "bought_at": "2026-09-14T14:00:00Z",
        },
        {
            "symbol": "NVDA",
            "kind": "stock",
            "cost_basis": 4_000,
            "unrealized_pct": 1.0,
            "marked": True,
        },
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 3_000,
            "unrealized_pct": 0.5,
            "marked": True,
            "bought_at": "2026-09-13T12:00:00Z",
        },
    ]
    trades = [
        {
            "type": "BUY",
            "symbol": "WMT",
            "timestamp": "2026-09-15T18:00:00Z",
            "quantity": 10,
            "price": 68,
            "commission": 0.0,
        },
        {
            "type": "BUY",
            "symbol": "MSFT",
            "timestamp": "2026-09-14T14:00:00Z",
            "quantity": 5,
            "price": 400,
            "commission": 12.5,
        },
        {
            "type": "BUY",
            "symbol": "GOOG",
            "timestamp": "2026-09-10T12:00:00Z",
            "quantity": 2,
            "price": 100,
            "commission": 1.0,
        },
        # AAPL buy missing commission → unknown for that lot
        {
            "type": "BUY",
            "symbol": "AAPL",
            "timestamp": "2026-09-13T12:00:00Z",
            "quantity": 3,
            "price": 180,
        },
    ]
    pm = entry_buy_fee_mark_returns(holds, trades)
    assert pm["entry_buy_fee_free_pct"] == -0.5
    assert pm["entry_buy_fee_free_label"] == "-0.5%×1"
    assert pm["entry_buy_fee_free_lots"] == 1
    assert pm["entry_buy_fee_paid_pct"] == 2.5
    assert pm["entry_buy_fee_paid_label"] == "+2.5%×1"
    assert pm["entry_buy_fee_paid_lots"] == 1
    assert pm["entry_buy_fee_unknown_lots"] == 2
    assert pm["entry_buy_fee_marks_ready"] is True
    assert "free -0.5%×1" in pm["entry_buy_fee_marks_bit"]
    assert "paid +2.5%×1" in pm["entry_buy_fee_marks_bit"]

    empty = entry_buy_fee_mark_returns([], [])
    assert empty["entry_buy_fee_marks_ready"] is False
    assert empty["entry_buy_fee_marks_bit"] == ""

    no_ledger = entry_buy_fee_mark_returns(
        [
            {
                "symbol": "GOOG",
                "kind": "stock",
                "cost_basis": 2_000,
                "unrealized_pct": 4.0,
                "marked": True,
                "bought_at": "2026-09-10T12:00:00Z",
            }
        ],
        None,
    )
    assert no_ledger["entry_buy_fee_marks_ready"] is False
    assert no_ledger["entry_buy_fee_unknown_lots"] == 1

    out = book_risk_report(
        cash=1_000,
        equity=26_000,
        holdings=holds,
        max_positions=5,
        trades=trades,
    )
    assert out["entry_buy_fee_marks_ready"] is True
    assert out["entry_buy_fee_free_pct"] == -0.5
    assert "fee " not in out["note"]


def test_entry_buy_confidence_mark_returns_hi_med_lo_none() -> None:
    from stock_checker.risk_halts import (
        book_risk_report,
        entry_buy_confidence_mark_returns,
    )

    holds = [
        {
            "symbol": "WMT",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": -0.5,
            "marked": True,
            "bought_at": "2026-09-15T18:00:00Z",
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 8_000,
            "unrealized_pct": 2.5,
            "marked": True,
            "bought_at": "2026-09-14T14:00:00Z",
        },
        {
            "symbol": "NVDA",
            "kind": "stock",
            "cost_basis": 4_000,
            "unrealized_pct": 1.0,
            "marked": True,
            "bought_at": "2026-09-13T12:00:00Z",
        },
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 3_000,
            "unrealized_pct": 0.5,
            "marked": True,
            "bought_at": "2026-09-12T10:00:00Z",
        },
        {
            "symbol": "GOOG",
            "kind": "stock",
            "cost_basis": 2_000,
            "unrealized_pct": 3.0,
            "marked": True,
        },
    ]
    trades = [
        {
            "type": "BUY",
            "symbol": "WMT",
            "timestamp": "2026-09-15T18:00:00Z",
            "quantity": 10,
            "price": 68,
            "confidence": "HIGH",
        },
        {
            "type": "BUY",
            "symbol": "MSFT",
            "timestamp": "2026-09-14T14:00:00Z",
            "quantity": 5,
            "price": 400,
            "confidence": "MEDIUM",
        },
        {
            "type": "BUY",
            "symbol": "NVDA",
            "timestamp": "2026-09-13T12:00:00Z",
            "quantity": 2,
            "price": 100,
            "confidence": "LOW",
        },
        {
            "type": "BUY",
            "symbol": "AAPL",
            "timestamp": "2026-09-12T10:00:00Z",
            "quantity": 3,
            "price": 180,
        },
    ]
    pm = entry_buy_confidence_mark_returns(holds, trades)
    assert pm["entry_buy_conf_hi_pct"] == -0.5
    assert pm["entry_buy_conf_hi_label"] == "-0.5%×1"
    assert pm["entry_buy_conf_hi_lots"] == 1
    assert pm["entry_buy_conf_med_pct"] == 2.5
    assert pm["entry_buy_conf_med_label"] == "+2.5%×1"
    assert pm["entry_buy_conf_lo_pct"] == 1.0
    assert pm["entry_buy_conf_lo_label"] == "+1.0%×1"
    assert pm["entry_buy_conf_none_pct"] == 0.5
    assert pm["entry_buy_conf_none_label"] == "+0.5%×1"
    assert pm["entry_buy_conf_unknown_lots"] == 1
    assert pm["entry_buy_conf_marks_ready"] is True
    assert "hi -0.5%×1" in pm["entry_buy_conf_marks_bit"]
    assert "med +2.5%×1" in pm["entry_buy_conf_marks_bit"]
    assert "lo +1.0%×1" in pm["entry_buy_conf_marks_bit"]
    assert "none +0.5%×1" in pm["entry_buy_conf_marks_bit"]

    empty = entry_buy_confidence_mark_returns([], [])
    assert empty["entry_buy_conf_marks_ready"] is False
    assert empty["entry_buy_conf_marks_bit"] == ""

    no_ledger = entry_buy_confidence_mark_returns(
        [
            {
                "symbol": "META",
                "kind": "stock",
                "cost_basis": 2_000,
                "unrealized_pct": 4.0,
                "marked": True,
                "bought_at": "2026-09-10T12:00:00Z",
            }
        ],
        None,
    )
    assert no_ledger["entry_buy_conf_marks_ready"] is False
    assert no_ledger["entry_buy_conf_unknown_lots"] == 1

    out = book_risk_report(
        cash=1_000,
        equity=28_000,
        holdings=holds,
        max_positions=5,
        trades=trades,
    )
    assert out["entry_buy_conf_marks_ready"] is True
    assert out["entry_buy_conf_hi_pct"] == -0.5
    assert "buy-c " not in out["note"]


def test_entry_buy_source_mark_returns_scan_rebal_other_none() -> None:
    from stock_checker.risk_halts import (
        book_risk_report,
        entry_buy_source_mark_returns,
    )

    holds = [
        {
            "symbol": "WMT",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": -0.5,
            "marked": True,
            "bought_at": "2026-09-15T18:00:00Z",
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 8_000,
            "unrealized_pct": 2.5,
            "marked": True,
            "bought_at": "2026-09-14T14:00:00Z",
        },
        {
            "symbol": "NVDA",
            "kind": "stock",
            "cost_basis": 4_000,
            "unrealized_pct": 1.0,
            "marked": True,
            "bought_at": "2026-09-13T12:00:00Z",
        },
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 3_000,
            "unrealized_pct": 0.5,
            "marked": True,
            "bought_at": "2026-09-12T10:00:00Z",
        },
        {
            "symbol": "GOOG",
            "kind": "stock",
            "cost_basis": 2_000,
            "unrealized_pct": 3.0,
            "marked": True,
        },
    ]
    trades = [
        {
            "type": "BUY",
            "symbol": "WMT",
            "timestamp": "2026-09-15T18:00:00Z",
            "quantity": 10,
            "price": 68,
            "source": "scan",
        },
        {
            "type": "BUY",
            "symbol": "MSFT",
            "timestamp": "2026-09-14T14:00:00Z",
            "quantity": 5,
            "price": 400,
            "source": "rebalance",
        },
        {
            "type": "BUY",
            "symbol": "NVDA",
            "timestamp": "2026-09-13T12:00:00Z",
            "quantity": 2,
            "price": 100,
            "source": "interactive",
        },
        {
            "type": "BUY",
            "symbol": "AAPL",
            "timestamp": "2026-09-12T10:00:00Z",
            "quantity": 3,
            "price": 180,
        },
    ]
    pm = entry_buy_source_mark_returns(holds, trades)
    assert pm["entry_buy_src_scan_pct"] == -0.5
    assert pm["entry_buy_src_scan_label"] == "-0.5%×1"
    assert pm["entry_buy_src_scan_lots"] == 1
    assert pm["entry_buy_src_rebal_pct"] == 2.5
    assert pm["entry_buy_src_rebal_label"] == "+2.5%×1"
    assert pm["entry_buy_src_rebal_lots"] == 1
    assert pm["entry_buy_src_other_pct"] == 1.0
    assert pm["entry_buy_src_other_label"] == "+1.0%×1"
    assert pm["entry_buy_src_other_lots"] == 1
    assert pm["entry_buy_src_none_pct"] == 0.5
    assert pm["entry_buy_src_none_label"] == "+0.5%×1"
    assert pm["entry_buy_src_unknown_lots"] == 1
    assert pm["entry_buy_src_marks_ready"] is True
    assert "scan -0.5%×1" in pm["entry_buy_src_marks_bit"]
    assert "rebal +2.5%×1" in pm["entry_buy_src_marks_bit"]
    assert "other +1.0%×1" in pm["entry_buy_src_marks_bit"]
    assert "none +0.5%×1" in pm["entry_buy_src_marks_bit"]

    empty = entry_buy_source_mark_returns([], [])
    assert empty["entry_buy_src_marks_ready"] is False
    assert empty["entry_buy_src_marks_bit"] == ""

    no_ledger = entry_buy_source_mark_returns(
        [
            {
                "symbol": "META",
                "kind": "stock",
                "cost_basis": 2_000,
                "unrealized_pct": 4.0,
                "marked": True,
                "bought_at": "2026-09-10T12:00:00Z",
            }
        ],
        None,
    )
    assert no_ledger["entry_buy_src_marks_ready"] is False
    assert no_ledger["entry_buy_src_unknown_lots"] == 1

    out = book_risk_report(
        cash=1_000,
        equity=28_000,
        holdings=holds,
        max_positions=5,
        trades=trades,
    )
    assert out["entry_buy_src_marks_ready"] is True
    assert out["entry_buy_src_scan_pct"] == -0.5
    assert out["entry_buy_src_rebal_pct"] == 2.5
    assert "src " not in out["note"]


def test_normalize_buy_score_refuses_bool() -> None:
    """tradermonty #700/#655: True→1.0 must not invent a 'lo' buy-score band."""
    from stock_checker.risk_halts import _normalize_buy_score

    assert _normalize_buy_score(True) == "none"
    assert _normalize_buy_score(False) == "none"
    assert _normalize_buy_score(None) == "none"
    assert _normalize_buy_score(0) == "lo"
    assert _normalize_buy_score(30.0) == "mid"
    assert _normalize_buy_score(62.0) == "hi"


def test_entry_buy_score_mark_returns_hi_mid_lo_none() -> None:
    from stock_checker.risk_halts import (
        book_risk_report,
        entry_buy_score_mark_returns,
    )

    holds = [
        {
            "symbol": "WMT",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": -0.5,
            "marked": True,
            "bought_at": "2026-09-15T18:00:00Z",
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 8_000,
            "unrealized_pct": 2.5,
            "marked": True,
            "bought_at": "2026-09-14T14:00:00Z",
        },
        {
            "symbol": "NVDA",
            "kind": "stock",
            "cost_basis": 4_000,
            "unrealized_pct": 1.0,
            "marked": True,
            "bought_at": "2026-09-13T12:00:00Z",
        },
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 3_000,
            "unrealized_pct": 0.5,
            "marked": True,
            "bought_at": "2026-09-12T10:00:00Z",
        },
        {
            "symbol": "GOOG",
            "kind": "stock",
            "cost_basis": 2_000,
            "unrealized_pct": 3.0,
            "marked": True,
        },
    ]
    trades = [
        {
            "type": "BUY",
            "symbol": "WMT",
            "timestamp": "2026-09-15T18:00:00Z",
            "quantity": 10,
            "price": 68,
            "score": 62.0,
        },
        {
            "type": "BUY",
            "symbol": "MSFT",
            "timestamp": "2026-09-14T14:00:00Z",
            "quantity": 5,
            "price": 400,
            "score": 30.0,
        },
        {
            "type": "BUY",
            "symbol": "NVDA",
            "timestamp": "2026-09-13T12:00:00Z",
            "quantity": 2,
            "price": 100,
            "score": 10.0,
        },
        {
            "type": "BUY",
            "symbol": "AAPL",
            "timestamp": "2026-09-12T10:00:00Z",
            "quantity": 3,
            "price": 180,
        },
    ]
    pm = entry_buy_score_mark_returns(holds, trades)
    assert pm["entry_buy_score_hi_pct"] == -0.5
    assert pm["entry_buy_score_hi_label"] == "-0.5%×1"
    assert pm["entry_buy_score_hi_lots"] == 1
    assert pm["entry_buy_score_mid_pct"] == 2.5
    assert pm["entry_buy_score_mid_label"] == "+2.5%×1"
    assert pm["entry_buy_score_mid_lots"] == 1
    assert pm["entry_buy_score_lo_pct"] == 1.0
    assert pm["entry_buy_score_lo_label"] == "+1.0%×1"
    assert pm["entry_buy_score_lo_lots"] == 1
    assert pm["entry_buy_score_none_pct"] == 0.5
    assert pm["entry_buy_score_none_label"] == "+0.5%×1"
    assert pm["entry_buy_score_none_lots"] == 1
    assert pm["entry_buy_score_unknown_lots"] == 1
    assert pm["entry_buy_score_marks_ready"] is True
    assert "hi -0.5%×1" in pm["entry_buy_score_marks_bit"]
    assert "mid +2.5%×1" in pm["entry_buy_score_marks_bit"]
    assert "lo +1.0%×1" in pm["entry_buy_score_marks_bit"]
    assert "none +0.5%×1" in pm["entry_buy_score_marks_bit"]
    assert pm["entry_buy_score_hi_floor"] == 50.0
    assert pm["entry_buy_score_mid_floor"] == 25.0

    empty = entry_buy_score_mark_returns([], [])
    assert empty["entry_buy_score_marks_ready"] is False
    assert empty["entry_buy_score_marks_bit"] == ""

    no_ledger = entry_buy_score_mark_returns(
        [
            {
                "symbol": "META",
                "kind": "stock",
                "cost_basis": 2_000,
                "unrealized_pct": 4.0,
                "marked": True,
                "bought_at": "2026-09-10T12:00:00Z",
            }
        ],
        None,
    )
    assert no_ledger["entry_buy_score_marks_ready"] is False
    assert no_ledger["entry_buy_score_unknown_lots"] == 1

    out = book_risk_report(
        cash=1_000,
        equity=28_000,
        holdings=holds,
        max_positions=5,
        trades=trades,
    )
    assert out["entry_buy_score_marks_ready"] is True
    assert out["entry_buy_score_hi_pct"] == -0.5
    assert out["entry_buy_score_mid_pct"] == 2.5
    assert "buy-s " not in out["note"]


def test_entry_buy_strategy_mark_returns_brk_mom_oth_none() -> None:
    from stock_checker.risk_halts import (
        book_risk_report,
        entry_buy_strategy_mark_returns,
    )

    holds = [
        {
            "symbol": "WMT",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": -0.5,
            "marked": True,
            "bought_at": "2026-09-15T18:00:00Z",
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 8_000,
            "unrealized_pct": 2.5,
            "marked": True,
            "bought_at": "2026-09-14T14:00:00Z",
        },
        {
            "symbol": "NVDA",
            "kind": "stock",
            "cost_basis": 4_000,
            "unrealized_pct": 1.0,
            "marked": True,
            "bought_at": "2026-09-13T12:00:00Z",
        },
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 3_000,
            "unrealized_pct": 0.5,
            "marked": True,
            "bought_at": "2026-09-12T10:00:00Z",
        },
        {
            "symbol": "GOOG",
            "kind": "stock",
            "cost_basis": 2_000,
            "unrealized_pct": 3.0,
            "marked": True,
        },
    ]
    trades = [
        {
            "type": "BUY",
            "symbol": "WMT",
            "timestamp": "2026-09-15T18:00:00Z",
            "quantity": 10,
            "price": 68,
            "strategy": "breakout",
        },
        {
            "type": "BUY",
            "symbol": "MSFT",
            "timestamp": "2026-09-14T14:00:00Z",
            "quantity": 5,
            "price": 400,
            "strategy": "momentum",
        },
        {
            "type": "BUY",
            "symbol": "NVDA",
            "timestamp": "2026-09-13T12:00:00Z",
            "quantity": 2,
            "price": 100,
            "strategy": "mtf",
        },
        {
            "type": "BUY",
            "symbol": "AAPL",
            "timestamp": "2026-09-12T10:00:00Z",
            "quantity": 3,
            "price": 180,
        },
    ]
    pm = entry_buy_strategy_mark_returns(holds, trades)
    assert pm["entry_buy_strat_brk_pct"] == -0.5
    assert pm["entry_buy_strat_brk_label"] == "-0.5%×1"
    assert pm["entry_buy_strat_brk_lots"] == 1
    assert pm["entry_buy_strat_mom_pct"] == 2.5
    assert pm["entry_buy_strat_mom_label"] == "+2.5%×1"
    assert pm["entry_buy_strat_mom_lots"] == 1
    assert pm["entry_buy_strat_oth_pct"] == 1.0
    assert pm["entry_buy_strat_oth_label"] == "+1.0%×1"
    assert pm["entry_buy_strat_oth_lots"] == 1
    assert pm["entry_buy_strat_none_pct"] == 0.5
    assert pm["entry_buy_strat_none_label"] == "+0.5%×1"
    assert pm["entry_buy_strat_none_lots"] == 1
    assert pm["entry_buy_strat_unknown_lots"] == 1
    assert pm["entry_buy_strat_marks_ready"] is True
    assert "brk -0.5%×1" in pm["entry_buy_strat_marks_bit"]
    assert "mom +2.5%×1" in pm["entry_buy_strat_marks_bit"]
    assert "oth +1.0%×1" in pm["entry_buy_strat_marks_bit"]
    assert "none +0.5%×1" in pm["entry_buy_strat_marks_bit"]

    empty = entry_buy_strategy_mark_returns([], [])
    assert empty["entry_buy_strat_marks_ready"] is False
    assert empty["entry_buy_strat_marks_bit"] == ""

    no_ledger = entry_buy_strategy_mark_returns(
        [
            {
                "symbol": "META",
                "kind": "stock",
                "cost_basis": 2_000,
                "unrealized_pct": 4.0,
                "marked": True,
                "bought_at": "2026-09-10T12:00:00Z",
            }
        ],
        None,
    )
    assert no_ledger["entry_buy_strat_marks_ready"] is False
    assert no_ledger["entry_buy_strat_unknown_lots"] == 1

    out = book_risk_report(
        cash=1_000,
        equity=28_000,
        holdings=holds,
        max_positions=5,
        trades=trades,
    )
    assert out["entry_buy_strat_marks_ready"] is True
    assert out["entry_buy_strat_brk_pct"] == -0.5
    assert out["entry_buy_strat_mom_pct"] == 2.5
    assert "strat " not in out["note"]


def test_entry_buy_size_mark_returns_fat_ok_thin_none() -> None:
    from stock_checker.risk_halts import (
        book_risk_report,
        entry_buy_size_mark_returns,
    )

    holds = [
        {
            "symbol": "WMT",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": -0.5,
            "marked": True,
            "bought_at": "2026-09-15T18:00:00Z",
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 8_000,
            "unrealized_pct": 2.5,
            "marked": True,
            "bought_at": "2026-09-14T14:00:00Z",
        },
        {
            "symbol": "NVDA",
            "kind": "stock",
            "cost_basis": 4_000,
            "unrealized_pct": 1.0,
            "marked": True,
            "bought_at": "2026-09-13T12:00:00Z",
        },
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 3_000,
            "unrealized_pct": 0.5,
            "marked": True,
            "bought_at": "2026-09-12T10:00:00Z",
        },
        {
            "symbol": "GOOG",
            "kind": "stock",
            "cost_basis": 2_000,
            "unrealized_pct": 3.0,
            "marked": True,
        },
    ]
    # fat: 2000/(8000+2000)=0.20 · ok: 1000/(9000+1000)=0.10 ·
    # thin: 200/(9800+200)≈0.02 · none: missing cash_remaining
    trades = [
        {
            "type": "BUY",
            "symbol": "WMT",
            "timestamp": "2026-09-15T18:00:00Z",
            "total_cost": 2000.0,
            "cash_remaining": 8000.0,
        },
        {
            "type": "BUY",
            "symbol": "MSFT",
            "timestamp": "2026-09-14T14:00:00Z",
            "total_cost": 1000.0,
            "cash_remaining": 9000.0,
        },
        {
            "type": "BUY",
            "symbol": "NVDA",
            "timestamp": "2026-09-13T12:00:00Z",
            "total_cost": 200.0,
            "cash_remaining": 9800.0,
        },
        {
            "type": "BUY",
            "symbol": "AAPL",
            "timestamp": "2026-09-12T10:00:00Z",
            "total_cost": 500.0,
        },
    ]
    pm = entry_buy_size_mark_returns(holds, trades)
    assert pm["entry_buy_size_fat_pct"] == -0.5
    assert pm["entry_buy_size_fat_label"] == "-0.5%×1"
    assert pm["entry_buy_size_fat_lots"] == 1
    assert pm["entry_buy_size_ok_pct"] == 2.5
    assert pm["entry_buy_size_ok_label"] == "+2.5%×1"
    assert pm["entry_buy_size_ok_lots"] == 1
    assert pm["entry_buy_size_thin_pct"] == 1.0
    assert pm["entry_buy_size_thin_label"] == "+1.0%×1"
    assert pm["entry_buy_size_thin_lots"] == 1
    assert pm["entry_buy_size_none_pct"] == 0.5
    assert pm["entry_buy_size_none_label"] == "+0.5%×1"
    assert pm["entry_buy_size_none_lots"] == 1
    assert pm["entry_buy_size_unknown_lots"] == 1
    assert pm["entry_buy_size_marks_ready"] is True
    assert pm["entry_buy_size_default_frac"] == 0.10
    assert "fat -0.5%×1" in pm["entry_buy_size_marks_bit"]
    assert "ok +2.5%×1" in pm["entry_buy_size_marks_bit"]
    assert "thin +1.0%×1" in pm["entry_buy_size_marks_bit"]
    assert "none +0.5%×1" in pm["entry_buy_size_marks_bit"]

    empty = entry_buy_size_mark_returns([], [])
    assert empty["entry_buy_size_marks_ready"] is False
    assert empty["entry_buy_size_marks_bit"] == ""

    no_ledger = entry_buy_size_mark_returns(
        [
            {
                "symbol": "META",
                "kind": "stock",
                "cost_basis": 2_000,
                "unrealized_pct": 4.0,
                "marked": True,
                "bought_at": "2026-09-10T12:00:00Z",
            }
        ],
        None,
    )
    assert no_ledger["entry_buy_size_marks_ready"] is False
    assert no_ledger["entry_buy_size_unknown_lots"] == 1

    out = book_risk_report(
        cash=1_000,
        equity=28_000,
        holdings=holds,
        max_positions=5,
        trades=trades,
    )
    assert out["entry_buy_size_marks_ready"] is True
    assert out["entry_buy_size_fat_pct"] == -0.5
    assert out["entry_buy_size_ok_pct"] == 2.5
    assert "buy-% " not in out["note"]


def test_live_rr_mark_returns_ok_thin_hit() -> None:
    from stock_checker.risk_halts import book_risk_report, live_rr_mark_returns

    holds = [
        {
            "symbol": "WMT",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": 0.0,
            "marked": True,
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 8_000,
            "unrealized_pct": 4.0,
            "marked": True,
        },
        {
            "symbol": "NVDA",
            "kind": "stock",
            "cost_basis": 4_000,
            "unrealized_pct": 8.0,
            "marked": True,
        },
        {
            "symbol": "BTC-USD",
            "kind": "crypto",
            "cost_basis": 3_000,
            "unrealized_pct": -10.0,
            "marked": True,
        },
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 2_000,
            "unrealized_pct": 1.0,
            "marked": False,
        },
    ]
    rr = live_rr_mark_returns(holds)
    assert rr["live_rr_stock_designed"] == 1.6
    assert rr["live_rr_crypto_designed"] == 1.0
    # entry flat stock: remaining 8/5 = 1.6 ≥ designed → ok
    assert rr["live_rr_ok_pct"] == 0.0
    assert rr["live_rr_ok_label"] == "+0.0%×1"
    assert rr["live_rr_ok_lots"] == 1
    # +4% stock: remaining 4/9 ≈ 0.44 < 1.6 → thin
    assert rr["live_rr_thin_pct"] == 4.0
    assert rr["live_rr_thin_label"] == "+4.0%×1"
    assert rr["live_rr_thin_lots"] == 1
    # at TP + at crypto SL → hit (cost-weighted)
    assert rr["live_rr_hit_lots"] == 2
    hit_cost = 4_000 + 3_000
    hit_w = 4_000 * 8.0 + 3_000 * (-10.0)
    assert rr["live_rr_hit_pct"] == round(hit_w / hit_cost, 2)
    assert rr["live_rr_unknown_lots"] == 1
    assert rr["live_rr_marks_ready"] is True
    assert rr["live_rr_marks_bit"].startswith("rr 1.6/1")
    assert "ok +0.0%×1" in rr["live_rr_marks_bit"]
    assert "thin +4.0%×1" in rr["live_rr_marks_bit"]
    assert "hit " in rr["live_rr_marks_bit"]

    empty = live_rr_mark_returns([])
    assert empty["live_rr_marks_ready"] is True
    assert empty["live_rr_marks_bit"] == "rr designed 1.6/1"
    assert empty["live_rr_stock_designed"] == 1.6

    out = book_risk_report(
        cash=1_000,
        equity=28_000,
        holdings=holds,
        max_positions=5,
    )
    assert out["live_rr_marks_ready"] is True
    assert out["live_rr_ok_pct"] == 0.0
    assert out["live_rr_thin_pct"] == 4.0
    assert "rr " not in out["note"]

    empty_book = book_risk_report(cash=1_000, equity=1_000, holdings=[], max_positions=5)
    assert empty_book["live_rr_marks_ready"] is True
    assert empty_book["live_rr_marks_bit"] == "rr designed 1.6/1"


def test_entry_concentration_mark_returns_at_vs_under() -> None:
    from stock_checker.risk_halts import (
        book_risk_report,
        entry_concentration_mark_returns,
    )

    holds = [
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 40_000,
            "market_value": 40_000,
            "unrealized_pct": -2.0,
            "marked": True,
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 10_000,
            "market_value": 10_000,
            "unrealized_pct": 3.0,
            "marked": True,
        },
        {
            "symbol": "GOOG",
            "kind": "stock",
            "cost_basis": 5_000,
            "market_value": 5_000,
            "unrealized_pct": 1.5,
            "marked": True,
        },
        {
            "symbol": "BAD",
            "kind": "stock",
            "cost_basis": 0,
            "market_value": 0,
            "unrealized_pct": 0.0,
            "marked": False,
        },
    ]
    # Equity 100k → AAPL 40% at-cap; MSFT 10% + GOOG 5% under. BAD skipped (no basis).
    cm = entry_concentration_mark_returns(holds, equity=100_000, max_name_pct=30.0)
    assert cm["entry_conc_at_pct"] == -2.0
    assert cm["entry_conc_at_label"] == "-2.0%×1"
    assert cm["entry_conc_at_lots"] == 1
    assert cm["entry_conc_under_pct"] == round((10_000 * 3.0 + 5_000 * 1.5) / 15_000, 2)
    assert cm["entry_conc_under_lots"] == 2
    assert cm["entry_conc_unknown_lots"] == 0
    assert cm["entry_conc_cap_pct"] == 30.0
    assert cm["entry_conc_marks_ready"] is True
    assert "at -2.0%×1" in cm["entry_conc_marks_bit"]
    assert "under" in cm["entry_conc_marks_bit"]

    empty = entry_concentration_mark_returns([], equity=100_000)
    assert empty["entry_conc_marks_ready"] is False
    assert empty["entry_conc_marks_bit"] == ""

    no_equity = entry_concentration_mark_returns(
        [
            {
                "symbol": "X",
                "kind": "stock",
                "cost_basis": 1_000,
                "market_value": 1_000,
                "unrealized_pct": 1.0,
                "marked": True,
            }
        ],
        equity=0,
    )
    assert no_equity["entry_conc_unknown_lots"] == 1
    assert no_equity["entry_conc_marks_ready"] is False

    # Bool MV must not invent True→€1 weight (falls back to cost → at-cap).
    bool_mv = entry_concentration_mark_returns(
        [
            {
                "symbol": "AAPL",
                "kind": "stock",
                "cost_basis": 40_000,
                "market_value": True,  # type: ignore[dict-item]
                "unrealized_pct": -2.0,
                "marked": True,
            }
        ],
        equity=100_000,
        max_name_pct=30.0,
    )
    assert bool_mv["entry_conc_at_lots"] == 1
    assert bool_mv["entry_conc_under_lots"] == 0
    assert bool_mv["entry_conc_at_pct"] == -2.0

    bool_equity = entry_concentration_mark_returns(
        [
            {
                "symbol": "AAPL",
                "kind": "stock",
                "cost_basis": 40_000,
                "market_value": 40_000,
                "unrealized_pct": -2.0,
                "marked": True,
            }
        ],
        equity=True,  # type: ignore[arg-type]
        max_name_pct=30.0,
    )
    assert bool_equity["entry_conc_unknown_lots"] == 1
    assert bool_equity["entry_conc_marks_ready"] is False

    out = book_risk_report(
        cash=45_000,
        equity=100_000,
        holdings=holds[:3],
        max_positions=5,
        max_name_pct=30.0,
    )
    assert out["entry_conc_marks_ready"] is True
    assert out["entry_conc_at_pct"] == -2.0
    assert "cap " not in out["note"]


def test_min_hold_mark_returns_lock_vs_free() -> None:
    from stock_checker.risk_halts import book_risk_report, min_hold_mark_returns

    day = 24 * 3600
    holds = [
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": 3.0,
            "marked": True,
            "held_seconds": day * 2,
            "past_min_hold": True,
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 20_000,
            "unrealized_pct": -1.0,
            "marked": True,
            "held_seconds": day * 0.5,
            "past_min_hold": False,
        },
        {
            "symbol": "SAP.DE",
            "kind": "stock",
            "cost_basis": 5_000,
            "unrealized_pct": 1.0,
            "marked": True,
            "held_seconds": day * 0.25,
            "past_min_hold": False,
        },
        {
            "symbol": "BTC-USD",
            "kind": "crypto",
            "cost_basis": 8_000,
            "unrealized_pct": 4.0,
            "marked": True,
            # Missing age → unknown (A7), not lock
        },
        {
            "symbol": "ETH-USD",
            "kind": "crypto",
            "cost_basis": 4_000,
            "held_seconds": day * 3,
            "past_min_hold": True,
            "marked": False,
        },
    ]
    mh = min_hold_mark_returns(holds, min_hold_seconds=day)
    # lock: MSFT 20k@−1 + SAP 5k@1 → (−20k+5k)/25k = −0.6
    assert mh["min_hold_lock_pct"] == -0.6
    assert mh["min_hold_lock_label"] == "-0.6%×2"
    assert mh["min_hold_lock_lots"] == 2
    assert mh["min_hold_free_pct"] == 3.0
    assert mh["min_hold_free_label"] == "+3.0%×1"
    assert mh["min_hold_free_lots"] == 2  # AAPL marked + ETH unmarked lot
    assert mh["min_hold_unknown_lots"] == 1
    assert mh["min_hold_marks_ready"] is True
    assert "hold lock -0.6%×2 · free +3.0%×1" in mh["min_hold_marks_bit"]

    # Without past_min_hold flags, fall back to min_hold_seconds vs held
    computed = min_hold_mark_returns(
        [
            {
                "symbol": "AAPL",
                "cost_basis": 10_000,
                "unrealized_pct": 2.0,
                "marked": True,
                "held_seconds": day * 2,
            },
            {
                "symbol": "MSFT",
                "cost_basis": 10_000,
                "unrealized_pct": -2.0,
                "marked": True,
                "held_seconds": day * 0.5,
            },
        ],
        min_hold_seconds=day,
    )
    assert computed["min_hold_free_pct"] == 2.0
    assert computed["min_hold_lock_pct"] == -2.0

    out = book_risk_report(
        cash=5_000,
        equity=80_000,
        holdings=holds,
        max_positions=5,
        min_hold_seconds=day,
    )
    assert out["min_hold_marks_ready"] is True
    assert out["min_hold_lock_label"] == "-0.6%×2"
    # Min-hold marks stay off the glance note (Book strip only)
    assert "hold " not in out["note"]


def test_scan_mark_returns_on_vs_off() -> None:
    from stock_checker.risk_halts import book_risk_report, scan_mark_returns

    holds = [
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": 4.0,
            "marked": True,
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 20_000,
            "unrealized_pct": -2.0,
            "marked": True,
        },
        {
            "symbol": "SAP.DE",
            "kind": "stock",
            "cost_basis": 5_000,
            "unrealized_pct": 1.0,
            "marked": True,
        },
        {
            "symbol": "BTC-USD",
            "kind": "crypto",
            "cost_basis": 8_000,
            "unrealized_pct": 6.0,
            "marked": True,
        },
        {
            "symbol": "ETH-USD",
            "kind": "crypto",
            "cost_basis": 4_000,
            "marked": False,
        },
    ]
    scan = {"AAPL", "BTC-USD", "NVDA"}
    sm = scan_mark_returns(holds, scan)
    # on: AAPL 10k@4 + BTC 8k@6 → (40k+48k)/18k = 4.888… → 4.89
    assert sm["scan_on_pct"] == 4.89
    assert sm["scan_on_label"] == "+4.9%×2"
    assert sm["scan_on_lots"] == 2
    # off: MSFT 20k@−2 + SAP 5k@1 → (−40k+5k)/25k = −1.4; ETH unmarked lot
    assert sm["scan_off_pct"] == -1.4
    assert sm["scan_off_label"] == "-1.4%×2"
    assert sm["scan_off_lots"] == 3
    assert sm["scan_marks_ready"] is True
    assert "scan on +4.9%×2 · off -1.4%×2" in sm["scan_marks_bit"]

    empty = scan_mark_returns(holds, None)
    assert empty["scan_marks_ready"] is False
    assert empty["scan_marks_bit"] == ""
    assert empty["scan_on_lots"] == 0

    out = book_risk_report(
        cash=5_000,
        equity=80_000,
        holdings=holds,
        max_positions=5,
        scan_symbols=scan,
    )
    assert out["scan_marks_ready"] is True
    assert out["scan_on_label"] == "+4.9%×2"
    assert out["scan_off_label"] == "-1.4%×2"
    # Scan marks stay off the glance note (Book strip only)
    assert "scan " not in out["note"]


def test_scan_list_mark_returns_lead_brk_rec_off() -> None:
    from stock_checker.risk_halts import book_risk_report, scan_list_mark_returns

    holds = [
        {
            "symbol": "BTC-USD",
            "kind": "crypto",
            "cost_basis": 10_000,
            "unrealized_pct": 5.0,
            "marked": True,
        },
        {
            "symbol": "NVDA",
            "kind": "stock",
            "cost_basis": 20_000,
            "unrealized_pct": 2.0,
            "marked": True,
        },
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 8_000,
            "unrealized_pct": -1.0,
            "marked": True,
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 12_000,
            "unrealized_pct": 3.0,
            "marked": True,
        },
        {
            "symbol": "ETH-USD",
            "kind": "crypto",
            "cost_basis": 4_000,
            "marked": False,
        },
    ]
    # NVDA in both breakouts + recs → brk wins; BTC also in recs → lead wins
    lm = scan_list_mark_returns(
        holds,
        leaders=["BTC-USD"],
        breakouts=["NVDA"],
        recommendations=["NVDA", "AAPL", "BTC-USD"],
    )
    assert lm["scan_list_lead_pct"] == 5.0
    assert lm["scan_list_lead_label"] == "+5.0%×1"
    assert lm["scan_list_brk_pct"] == 2.0
    assert lm["scan_list_brk_label"] == "+2.0%×1"
    assert lm["scan_list_rec_pct"] == -1.0
    assert lm["scan_list_rec_label"] == "-1.0%×1"
    assert lm["scan_list_off_pct"] == 3.0
    assert lm["scan_list_off_label"] == "+3.0%×1"
    assert lm["scan_list_off_lots"] == 2  # MSFT marked + ETH unmarked
    assert lm["scan_list_marks_ready"] is True
    assert (
        "list lead +5.0%×1 · brk +2.0%×1 · rec -1.0%×1 · off +3.0%×1"
        in lm["scan_list_marks_bit"]
    )
    assert lm["scan_list_fund_lots"] == 0
    assert "fund " not in lm["scan_list_marks_bit"]

    # Fund-sleeve names that missed recs are ``fund``, not off-list.
    fund_holds = holds + [
        {
            "symbol": "SPY",
            "kind": "stock",
            "cost_basis": 6_000,
            "unrealized_pct": 1.5,
            "marked": True,
        },
        {
            "symbol": "SXR8.DE",
            "kind": "stock",
            "cost_basis": 5_000,
            "unrealized_pct": 0.5,
            "marked": True,
        },
    ]
    fund_lm = scan_list_mark_returns(
        fund_holds,
        leaders=["BTC-USD"],
        breakouts=["NVDA"],
        recommendations=["NVDA", "AAPL", "BTC-USD", "SXR8.DE"],
        funds=["SPY", "SXR8.DE"],
    )
    assert fund_lm["scan_list_fund_pct"] == 1.5
    assert fund_lm["scan_list_fund_label"] == "+1.5%×1"
    assert fund_lm["scan_list_fund_lots"] == 1
    assert fund_lm["scan_list_rec_lots"] == 2  # AAPL + ranked fund SXR8.DE
    assert fund_lm["scan_list_off_lots"] == 2  # MSFT marked + ETH unmarked
    assert "fund +1.5%×1" in fund_lm["scan_list_marks_bit"]

    funds_only = scan_list_mark_returns(fund_holds, funds=["SPY"])
    assert funds_only["scan_list_marks_ready"] is True
    assert funds_only["scan_list_fund_lots"] == 1

    skipped = scan_list_mark_returns(holds)
    assert skipped["scan_list_marks_ready"] is False
    assert skipped["scan_list_marks_bit"] == ""

    out = book_risk_report(
        cash=5_000,
        equity=80_000,
        holdings=holds
        + [
            {
                "symbol": "SPY",
                "kind": "stock",
                "cost_basis": 6_000,
                "unrealized_pct": 1.5,
                "marked": True,
            }
        ],
        max_positions=5,
        scan_leaders=["BTC-USD"],
        scan_breakouts=["NVDA"],
        scan_recommendations=["NVDA", "AAPL", "BTC-USD"],
        scan_funds=["SPY"],
        scan_symbols=["BTC-USD", "NVDA", "AAPL", "SPY"],
    )
    assert out["scan_list_marks_ready"] is True
    assert out["scan_list_lead_label"] == "+5.0%×1"
    assert out["scan_list_brk_label"] == "+2.0%×1"
    assert out["scan_list_fund_label"] == "+1.5%×1"
    assert out["scan_on_lots"] == 4  # BTC NVDA AAPL SPY
    # List marks stay off the glance note (Book strip only)
    assert "list " not in out["note"]


def test_scan_score_mark_returns_hi_mid_lo_off() -> None:
    from stock_checker.risk_halts import (
        SCAN_SCORE_HI,
        SCAN_SCORE_MID,
        book_risk_report,
        scan_score_mark_returns,
    )

    holds = [
        {
            "symbol": "NVDA",
            "kind": "stock",
            "cost_basis": 20_000,
            "unrealized_pct": 4.0,
            "marked": True,
        },
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": 1.0,
            "marked": True,
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 8_000,
            "unrealized_pct": -2.0,
            "marked": True,
        },
        {
            "symbol": "BTC-USD",
            "kind": "crypto",
            "cost_basis": 5_000,
            "unrealized_pct": 6.0,
            "marked": True,
        },
        {
            "symbol": "ETH-USD",
            "kind": "crypto",
            "cost_basis": 4_000,
            "marked": False,
        },
    ]
    scores = {
        "NVDA": 55.0,
        "AAPL": 30.0,
        "MSFT": 10.0,
        # BTC absent → off; ETH unmarked off
    }
    sm = scan_score_mark_returns(holds, scores)
    assert sm["scan_score_hi_floor"] == SCAN_SCORE_HI
    assert sm["scan_score_mid_floor"] == SCAN_SCORE_MID
    assert sm["scan_score_hi_pct"] == 4.0
    assert sm["scan_score_hi_label"] == "+4.0%×1"
    assert sm["scan_score_mid_pct"] == 1.0
    assert sm["scan_score_mid_label"] == "+1.0%×1"
    assert sm["scan_score_lo_pct"] == -2.0
    assert sm["scan_score_lo_label"] == "-2.0%×1"
    assert sm["scan_score_off_pct"] == 6.0
    assert sm["scan_score_off_label"] == "+6.0%×1"
    assert sm["scan_score_off_lots"] == 2  # BTC marked + ETH unmarked
    assert sm["scan_score_marks_ready"] is True
    assert (
        "score hi +4.0%×1 · mid +1.0%×1 · lo -2.0%×1 · off +6.0%×1"
        in sm["scan_score_marks_bit"]
    )

    skipped = scan_score_mark_returns(holds, None)
    assert skipped["scan_score_marks_ready"] is False
    assert skipped["scan_score_marks_bit"] == ""

    empty_map = scan_score_mark_returns(holds, {})
    assert empty_map["scan_score_off_lots"] == 5
    assert empty_map["scan_score_marks_ready"] is True

    out = book_risk_report(
        cash=5_000,
        equity=80_000,
        holdings=holds,
        max_positions=5,
        scan_scores=scores,
    )
    assert out["scan_score_marks_ready"] is True
    assert out["scan_score_hi_label"] == "+4.0%×1"
    assert out["scan_score_mid_label"] == "+1.0%×1"
    # Score marks stay off the glance note (Book strip only)
    assert "score " not in out["note"]

    # Bool/gap scores are unavailable — never invent True→1.0 lo-band.
    bool_scores = scan_score_mark_returns(
        [
            {
                "symbol": "NVDA",
                "kind": "stock",
                "cost_basis": 10_000,
                "unrealized_pct": 2.0,
                "marked": True,
            }
        ],
        {"NVDA": True},  # type: ignore[dict-item]
    )
    assert bool_scores["scan_score_off_lots"] == 1
    assert bool_scores["scan_score_lo_lots"] == 0
    nan_scores = scan_score_mark_returns(
        [
            {
                "symbol": "AAPL",
                "kind": "stock",
                "cost_basis": 5_000,
                "unrealized_pct": 1.0,
                "marked": True,
            }
        ],
        {"AAPL": float("nan")},
    )
    assert nan_scores["scan_score_off_lots"] == 1


def test_scan_near_high_mark_returns_near_mid_deep_off() -> None:
    from stock_checker.risk_halts import (
        SCAN_NEAR_HIGH_MID,
        SCAN_NEAR_HIGH_PCT,
        book_risk_report,
        scan_near_high_mark_returns,
    )

    holds = [
        {
            "symbol": "NVDA",
            "kind": "stock",
            "cost_basis": 20_000,
            "unrealized_pct": 4.0,
            "marked": True,
        },
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": 1.0,
            "marked": True,
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 8_000,
            "unrealized_pct": -2.0,
            "marked": True,
        },
        {
            "symbol": "BTC-USD",
            "kind": "crypto",
            "cost_basis": 5_000,
            "unrealized_pct": 6.0,
            "marked": True,
        },
        {
            "symbol": "ETH-USD",
            "kind": "crypto",
            "cost_basis": 4_000,
            "marked": False,
        },
    ]
    highs = {
        "NVDA": -2.0,  # near (≥ −5)
        "AAPL": -12.0,  # mid
        "MSFT": -25.0,  # deep
        # BTC absent → off; ETH unmarked off
    }
    nh = scan_near_high_mark_returns(holds, highs)
    assert nh["scan_near_high_floor"] == SCAN_NEAR_HIGH_PCT
    assert nh["scan_near_high_mid_floor"] == SCAN_NEAR_HIGH_MID
    assert nh["scan_near_high_near_pct"] == 4.0
    assert nh["scan_near_high_near_label"] == "+4.0%×1"
    assert nh["scan_near_high_mid_pct"] == 1.0
    assert nh["scan_near_high_mid_label"] == "+1.0%×1"
    assert nh["scan_near_high_deep_pct"] == -2.0
    assert nh["scan_near_high_deep_label"] == "-2.0%×1"
    assert nh["scan_near_high_off_pct"] == 6.0
    assert nh["scan_near_high_off_label"] == "+6.0%×1"
    assert nh["scan_near_high_off_lots"] == 2
    assert nh["scan_near_high_marks_ready"] is True
    assert (
        "high near +4.0%×1 · mid +1.0%×1 · deep -2.0%×1 · off +6.0%×1"
        in nh["scan_near_high_marks_bit"]
    )

    skipped = scan_near_high_mark_returns(holds, None)
    assert skipped["scan_near_high_marks_ready"] is False
    assert skipped["scan_near_high_marks_bit"] == ""

    empty_map = scan_near_high_mark_returns(holds, {})
    assert empty_map["scan_near_high_off_lots"] == 5
    assert empty_map["scan_near_high_marks_ready"] is True

    out = book_risk_report(
        cash=5_000,
        equity=80_000,
        holdings=holds,
        max_positions=5,
        scan_pct_from_high=highs,
    )
    assert out["scan_near_high_marks_ready"] is True
    assert out["scan_near_high_near_label"] == "+4.0%×1"
    assert out["scan_near_high_mid_label"] == "+1.0%×1"
    assert "high " not in out["note"]

    # Bool/gap pct_from_high unavailable — never invent True→1.0 near band.
    bool_high = scan_near_high_mark_returns(
        [
            {
                "symbol": "NVDA",
                "kind": "stock",
                "cost_basis": 10_000,
                "unrealized_pct": 2.0,
                "marked": True,
            }
        ],
        {"NVDA": True},  # type: ignore[dict-item]
    )
    assert bool_high["scan_near_high_off_lots"] == 1
    assert bool_high["scan_near_high_near_lots"] == 0


def test_scan_mover_mark_returns_hot_cold_quiet_off() -> None:
    from stock_checker.risk_halts import (
        SCAN_MOVER_PCT,
        book_risk_report,
        scan_mover_mark_returns,
    )

    holds = [
        {
            "symbol": "NVDA",
            "kind": "stock",
            "cost_basis": 20_000,
            "unrealized_pct": 4.0,
            "marked": True,
        },
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": 1.0,
            "marked": True,
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 8_000,
            "unrealized_pct": -2.0,
            "marked": True,
        },
        {
            "symbol": "BTC-USD",
            "kind": "crypto",
            "cost_basis": 5_000,
            "unrealized_pct": 6.0,
            "marked": True,
        },
        {
            "symbol": "ETH-USD",
            "kind": "crypto",
            "cost_basis": 4_000,
            "marked": False,
        },
    ]
    changes = {
        "NVDA": 5.5,  # hot (≥ +4)
        "AAPL": -6.0,  # cold
        "MSFT": 1.2,  # quiet
        # BTC absent → off; ETH unmarked off
    }
    mv = scan_mover_mark_returns(holds, changes)
    assert mv["scan_mover_floor"] == SCAN_MOVER_PCT
    assert mv["scan_mover_hot_pct"] == 4.0
    assert mv["scan_mover_hot_label"] == "+4.0%×1"
    assert mv["scan_mover_cold_pct"] == 1.0
    assert mv["scan_mover_cold_label"] == "+1.0%×1"
    assert mv["scan_mover_quiet_pct"] == -2.0
    assert mv["scan_mover_quiet_label"] == "-2.0%×1"
    assert mv["scan_mover_off_pct"] == 6.0
    assert mv["scan_mover_off_label"] == "+6.0%×1"
    assert mv["scan_mover_off_lots"] == 2
    assert mv["scan_mover_marks_ready"] is True
    assert (
        "move hot +4.0%×1 · cold +1.0%×1 · quiet -2.0%×1 · off +6.0%×1"
        in mv["scan_mover_marks_bit"]
    )

    skipped = scan_mover_mark_returns(holds, None)
    assert skipped["scan_mover_marks_ready"] is False
    assert skipped["scan_mover_marks_bit"] == ""

    empty_map = scan_mover_mark_returns(holds, {})
    assert empty_map["scan_mover_off_lots"] == 5
    assert empty_map["scan_mover_marks_ready"] is True

    out = book_risk_report(
        cash=5_000,
        equity=80_000,
        holdings=holds,
        max_positions=5,
        scan_change_24h=changes,
    )
    assert out["scan_mover_marks_ready"] is True
    assert out["scan_mover_hot_label"] == "+4.0%×1"
    assert out["scan_mover_cold_label"] == "+1.0%×1"
    assert "move " not in out["note"]

    # Bool/gap day-change unavailable — never invent True→1.0 quiet band.
    bool_move = scan_mover_mark_returns(
        [
            {
                "symbol": "NVDA",
                "kind": "stock",
                "cost_basis": 10_000,
                "unrealized_pct": 2.0,
                "marked": True,
            }
        ],
        {"NVDA": True},  # type: ignore[dict-item]
    )
    assert bool_move["scan_mover_off_lots"] == 1
    assert bool_move["scan_mover_quiet_lots"] == 0


def test_ai_debate_mark_returns_buy_hold_sell_none() -> None:
    from stock_checker.risk_halts import ai_debate_mark_returns, book_risk_report

    holds = [
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": 4.0,
            "marked": True,
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 20_000,
            "unrealized_pct": -2.0,
            "marked": True,
        },
        {
            "symbol": "SAP.DE",
            "kind": "stock",
            "cost_basis": 5_000,
            "unrealized_pct": 1.0,
            "marked": True,
        },
        {
            "symbol": "BTC-USD",
            "kind": "crypto",
            "cost_basis": 8_000,
            "unrealized_pct": 6.0,
            "marked": True,
        },
        {
            "symbol": "ETH-USD",
            "kind": "crypto",
            "cost_basis": 4_000,
            "marked": False,
        },
    ]
    actions = {"AAPL": "BUY", "MSFT": "HOLD", "BTC-USD": "SELL"}
    am = ai_debate_mark_returns(holds, actions)
    assert am["ai_debate_buy_pct"] == 4.0
    assert am["ai_debate_buy_label"] == "+4.0%×1"
    assert am["ai_debate_hold_pct"] == -2.0
    assert am["ai_debate_hold_label"] == "-2.0%×1"
    assert am["ai_debate_sell_pct"] == 6.0
    assert am["ai_debate_sell_label"] == "+6.0%×1"
    # none: SAP 5k@1 marked + ETH unmarked lot
    assert am["ai_debate_none_pct"] == 1.0
    assert am["ai_debate_none_label"] == "+1.0%×1"
    assert am["ai_debate_none_lots"] == 2
    assert am["ai_debate_marks_ready"] is True
    assert "ai buy +4.0%×1 · hold -2.0%×1 · sell +6.0%×1 · none +1.0%×1" in am[
        "ai_debate_marks_bit"
    ]

    skipped = ai_debate_mark_returns(holds, None)
    assert skipped["ai_debate_marks_ready"] is False
    assert skipped["ai_debate_marks_bit"] == ""

    empty_map = ai_debate_mark_returns(holds, {})
    assert empty_map["ai_debate_marks_ready"] is True
    assert empty_map["ai_debate_none_lots"] == 5
    assert empty_map["ai_debate_buy_lots"] == 0

    out = book_risk_report(
        cash=5_000,
        equity=80_000,
        holdings=holds,
        max_positions=5,
        ai_actions=actions,
    )
    assert out["ai_debate_marks_ready"] is True
    assert out["ai_debate_buy_label"] == "+4.0%×1"
    assert out["ai_debate_sell_label"] == "+6.0%×1"
    # AI debate marks stay off the glance note (Book strip only)
    assert "ai " not in out["note"]


def test_ai_confidence_mark_returns_hi_med_lo_none() -> None:
    from stock_checker.risk_halts import ai_confidence_mark_returns, book_risk_report

    holds = [
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": 4.0,
            "marked": True,
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 20_000,
            "unrealized_pct": -2.0,
            "marked": True,
        },
        {
            "symbol": "SAP.DE",
            "kind": "stock",
            "cost_basis": 5_000,
            "unrealized_pct": 1.0,
            "marked": True,
        },
        {
            "symbol": "BTC-USD",
            "kind": "crypto",
            "cost_basis": 8_000,
            "unrealized_pct": 6.0,
            "marked": True,
        },
        {
            "symbol": "ETH-USD",
            "kind": "crypto",
            "cost_basis": 4_000,
            "marked": False,
        },
    ]
    confs = {"AAPL": "HIGH", "MSFT": "MEDIUM", "BTC-USD": "LOW"}
    cm = ai_confidence_mark_returns(holds, confs)
    assert cm["ai_conf_high_pct"] == 4.0
    assert cm["ai_conf_high_label"] == "+4.0%×1"
    assert cm["ai_conf_med_pct"] == -2.0
    assert cm["ai_conf_med_label"] == "-2.0%×1"
    assert cm["ai_conf_low_pct"] == 6.0
    assert cm["ai_conf_low_label"] == "+6.0%×1"
    assert cm["ai_conf_none_pct"] == 1.0
    assert cm["ai_conf_none_label"] == "+1.0%×1"
    assert cm["ai_conf_none_lots"] == 2
    assert cm["ai_conf_marks_ready"] is True
    assert "conf hi +4.0%×1 · med -2.0%×1 · lo +6.0%×1 · none +1.0%×1" in cm[
        "ai_conf_marks_bit"
    ]

    skipped = ai_confidence_mark_returns(holds, None)
    assert skipped["ai_conf_marks_ready"] is False
    assert skipped["ai_conf_marks_bit"] == ""

    empty_map = ai_confidence_mark_returns(holds, {})
    assert empty_map["ai_conf_marks_ready"] is True
    assert empty_map["ai_conf_none_lots"] == 5
    assert empty_map["ai_conf_high_lots"] == 0

    out = book_risk_report(
        cash=5_000,
        equity=80_000,
        holdings=holds,
        max_positions=5,
        ai_confidences=confs,
    )
    assert out["ai_conf_marks_ready"] is True
    assert out["ai_conf_high_label"] == "+4.0%×1"
    assert out["ai_conf_low_label"] == "+6.0%×1"
    # Confidence marks stay off the glance note (Book strip only)
    assert "conf " not in out["note"]


def test_ai_gated_mark_returns_gated_free_none() -> None:
    from stock_checker.risk_halts import ai_gated_mark_returns, book_risk_report

    holds = [
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": 4.0,
            "marked": True,
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 20_000,
            "unrealized_pct": -2.0,
            "marked": True,
        },
        {
            "symbol": "SAP.DE",
            "kind": "stock",
            "cost_basis": 5_000,
            "unrealized_pct": 1.0,
            "marked": True,
        },
        {
            "symbol": "BTC-USD",
            "kind": "crypto",
            "cost_basis": 8_000,
            "unrealized_pct": 6.0,
            "marked": True,
        },
        {
            "symbol": "ETH-USD",
            "kind": "crypto",
            "cost_basis": 4_000,
            "marked": False,
        },
    ]
    gated = {"AAPL": True, "MSFT": False, "BTC-USD": False}
    gm = ai_gated_mark_returns(holds, gated)
    assert gm["ai_roles_gated_pct"] == 4.0
    assert gm["ai_roles_gated_label"] == "+4.0%×1"
    # free: MSFT 20k@−2 + BTC 8k@6 → (−40k+48k)/28k = 0.2857…
    assert gm["ai_roles_free_pct"] == 0.29
    assert gm["ai_roles_free_label"] == "+0.3%×2"
    assert gm["ai_roles_free_lots"] == 2
    # none: SAP 5k@1 marked + ETH unmarked lot
    assert gm["ai_roles_none_pct"] == 1.0
    assert gm["ai_roles_none_label"] == "+1.0%×1"
    assert gm["ai_roles_none_lots"] == 2
    assert gm["ai_roles_marks_ready"] is True
    assert "roles gated +4.0%×1 · free +0.3%×2 · none +1.0%×1" in gm[
        "ai_roles_marks_bit"
    ]

    skipped = ai_gated_mark_returns(holds, None)
    assert skipped["ai_roles_marks_ready"] is False
    assert skipped["ai_roles_marks_bit"] == ""

    empty_map = ai_gated_mark_returns(holds, {})
    assert empty_map["ai_roles_marks_ready"] is True
    assert empty_map["ai_roles_none_lots"] == 5
    assert empty_map["ai_roles_gated_lots"] == 0

    out = book_risk_report(
        cash=5_000,
        equity=80_000,
        holdings=holds,
        max_positions=5,
        ai_gated=gated,
    )
    assert out["ai_roles_marks_ready"] is True
    assert out["ai_roles_gated_label"] == "+4.0%×1"
    assert out["ai_roles_free_label"] == "+0.3%×2"
    # Roles marks stay off the glance note (Book strip only)
    assert "roles " not in out["note"]


def test_scan_vol_mark_returns_with_soft_off() -> None:
    from stock_checker.risk_halts import book_risk_report, scan_vol_mark_returns

    holds = [
        {
            "symbol": "NVDA",
            "kind": "stock",
            "cost_basis": 20_000,
            "unrealized_pct": 4.0,
            "marked": True,
        },
        {
            "symbol": "AAPL",
            "kind": "stock",
            "cost_basis": 10_000,
            "unrealized_pct": 1.0,
            "marked": True,
        },
        {
            "symbol": "MSFT",
            "kind": "stock",
            "cost_basis": 8_000,
            "unrealized_pct": -2.0,
            "marked": True,
        },
        {
            "symbol": "BTC-USD",
            "kind": "crypto",
            "cost_basis": 5_000,
            "unrealized_pct": 6.0,
            "marked": True,
        },
        {
            "symbol": "ETH-USD",
            "kind": "crypto",
            "cost_basis": 4_000,
            "marked": False,
        },
    ]
    has_vol = {
        "NVDA": True,  # with
        "AAPL": False,  # soft n/a
        "MSFT": True,  # with
        # BTC absent → off; ETH unmarked off
    }
    vol = scan_vol_mark_returns(holds, has_vol)
    # with: NVDA 20k@4 + MSFT 8k@−2 → (80k − 16k)/28k = 2.2857…
    assert vol["scan_vol_with_pct"] == 2.29
    assert vol["scan_vol_with_label"] == "+2.3%×2"
    assert vol["scan_vol_with_lots"] == 2
    assert vol["scan_vol_soft_pct"] == 1.0
    assert vol["scan_vol_soft_label"] == "+1.0%×1"
    assert vol["scan_vol_off_pct"] == 6.0
    assert vol["scan_vol_off_label"] == "+6.0%×1"
    assert vol["scan_vol_off_lots"] == 2
    assert vol["scan_vol_marks_ready"] is True
    assert (
        "vol with +2.3%×2 · soft +1.0%×1 · off +6.0%×1"
        in vol["scan_vol_marks_bit"]
    )

    skipped = scan_vol_mark_returns(holds, None)
    assert skipped["scan_vol_marks_ready"] is False
    assert skipped["scan_vol_marks_bit"] == ""

    empty_map = scan_vol_mark_returns(holds, {})
    assert empty_map["scan_vol_off_lots"] == 5
    assert empty_map["scan_vol_marks_ready"] is True

    prefer2 = scan_vol_mark_returns(
        [
            {
                "symbol": "AAPL",
                "kind": "stock",
                "cost_basis": 10_000,
                "unrealized_pct": 3.0,
                "marked": True,
            }
        ],
        {"aapl": False, "AAPL": True},
    )
    assert prefer2["scan_vol_with_lots"] == 1
    assert prefer2["scan_vol_soft_lots"] == 0

    out = book_risk_report(
        cash=5_000,
        equity=80_000,
        holdings=holds,
        max_positions=5,
        scan_has_vol=has_vol,
    )
    assert out["scan_vol_marks_ready"] is True
    assert out["scan_vol_with_label"] == "+2.3%×2"
    assert out["scan_vol_soft_label"] == "+1.0%×1"
    assert "vol " not in out["note"]


def test_book_risk_report_empty_book() -> None:
    from stock_checker.risk_halts import book_risk_report

    out = book_risk_report(cash=100_000, equity=100_000, holdings=[], max_positions=5)
    assert out["slots"] == "0/5"
    assert out["posture"] == "open"
    assert out["largest_symbol"] == ""
    assert out["concentration_warn"] is False
    assert out["cash_eur"] == 100_000.0
    assert out["cash_pct"] == 100.0
    assert out["cash_bit"] == "€100,000 · 100%"
    assert "cash €100,000 · 100%" in out["note"]
    assert out["sleeve_marks_ready"] is False
    assert out["sleeve_marks_bit"] == ""
    assert out["tenure_marks_ready"] is False
    assert out["tenure_marks_bit"] == ""
    assert out["polarity_marks_ready"] is False
    assert out["polarity_marks_bit"] == ""
    assert out["size_marks_ready"] is False
    assert out["size_marks_bit"] == ""
    assert out["leader_marks_ready"] is False
    assert out["leader_marks_bit"] == ""
    assert out["venue_marks_ready"] is False
    assert out["venue_marks_bit"] == ""
    assert out["exit_band_marks_ready"] is False
    assert out["exit_band_marks_bit"] == ""
    assert out["min_hold_marks_ready"] is False
    assert out["min_hold_marks_bit"] == ""
    assert out["scan_marks_ready"] is False
    assert out["scan_marks_bit"] == ""
    assert out["scan_list_marks_ready"] is False
    assert out["scan_list_marks_bit"] == ""
    assert out["scan_vol_marks_ready"] is False
    assert out["scan_vol_marks_bit"] == ""
    assert out["ai_debate_marks_ready"] is False
    assert out["ai_conf_marks_ready"] is False
    assert out["ai_roles_marks_ready"] is False
    assert out["ai_roles_marks_bit"] == ""


def test_book_risk_report_overweight() -> None:
    from stock_checker.risk_halts import book_risk_report

    holds = [
        {"symbol": f"S{i}", "market_value": 10_000, "kind": "stock"} for i in range(6)
    ]
    out = book_risk_report(
        cash=40_000, equity=100_000, holdings=holds, max_positions=5
    )
    assert out["posture"] == "overweight"
    assert out["slots"] == "6/5"


def test_exit_times_as_of_keeps_last_sell_before_clock(tmp_path: Path) -> None:
    """Later sells must not rewrite an older scan clock's last exit."""
    import json
    from datetime import datetime, timezone

    rows = [
        {
            "type": "SELL",
            "timestamp": "2026-12-16 15:04:54",
            "symbol": "ETH-USD",
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-16 21:37:09",
            "symbol": "BTC-USD",
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-19 01:08:18",
            "symbol": "BTC-USD",
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-16 23:50:00",
            "symbol": "SPY",
        },
    ]
    (tmp_path / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )
    clock = datetime(2026, 12, 16, 23, 46, 39, tzinfo=timezone.utc).timestamp()
    got = exit_times_as_of(tmp_path, clock)
    assert set(got) == {"ETH-USD"}
    assert abs(got["ETH-USD"] - datetime(2026, 12, 16, 15, 4, 54, tzinfo=timezone.utc).timestamp()) < 1
    assert exit_times_as_of(tmp_path, True) == {}  # type: ignore[arg-type]
    assert exit_times_as_of(tmp_path, False) == {}  # type: ignore[arg-type]


def test_latest_stop_loss_sell_as_of_ignores_later_stop(tmp_path: Path) -> None:
    """Later stops must not rewrite an older scan clock's last SL."""
    import json
    from datetime import datetime, timezone

    from stock_checker.risk_halts import latest_stop_loss_sell

    rows = [
        {
            "type": "SELL",
            "timestamp": "2026-12-16 15:04:54",
            "symbol": "ETH-USD",
            "exit_reason": "sl",
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-19 01:08:18",
            "symbol": "BTC-USD",
            "exit_reason": "sl",
        },
    ]
    (tmp_path / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )
    clock = datetime(2026, 12, 16, 23, 46, 39, tzinfo=timezone.utc).timestamp()
    hit = latest_stop_loss_sell(tmp_path, as_of_epoch=clock)
    assert hit is not None
    assert hit[0] == "ETH-USD"
    live = latest_stop_loss_sell(tmp_path)
    assert live is not None
    assert live[0] == "BTC-USD"
    assert latest_stop_loss_sell(tmp_path, as_of_epoch=True) is None  # type: ignore[arg-type]
    assert latest_stop_loss_sell(tmp_path, as_of_epoch=False) is None  # type: ignore[arg-type]


def test_open_holdings_as_of_ignores_later_fills(tmp_path: Path) -> None:
    """Later buys and sells must not rewrite an older scan clock's book."""
    import json
    from datetime import datetime, timezone

    rows = [
        {
            "type": "BUY",
            "timestamp": "2026-12-10 16:29:46",
            "symbol": "4GLD.DE",
            "quantity": 60.5,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-16 21:37:09",
            "symbol": "BTC-USD",
            "quantity": 0.15,
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-19 01:08:18",
            "symbol": "BTC-USD",
            "quantity": 0.15,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-19 01:15:20",
            "symbol": "ETH-USD",
            "quantity": 4.39,
        },
    ]
    (tmp_path / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )
    clock = datetime(2026, 12, 16, 23, 46, 39, tzinfo=timezone.utc).timestamp()
    lots = {r["symbol"]: r for r in open_holdings_as_of(tmp_path, clock)}
    assert set(lots) == {"4GLD.DE", "BTC-USD"}
    assert lots["BTC-USD"]["held_seconds"] < 24 * 3600
    assert lots["4GLD.DE"]["held_seconds"] > 24 * 3600
    assert "avg_buy" not in lots["4GLD.DE"]
    assert open_holdings_as_of(tmp_path, True) == []  # type: ignore[arg-type]
    assert open_holdings_as_of(tmp_path, False) == []  # type: ignore[arg-type]


def test_cash_as_of_uses_last_fill_not_later_wallet(tmp_path: Path) -> None:
    """Later fills must not rewrite an older scan clock's cash."""
    import json
    from datetime import datetime, timezone

    (tmp_path / "portfolio.json").write_text(
        json.dumps({"initial_cash": 100_000.0, "cash": 61_078.71}),
        encoding="utf-8",
    )
    rows = [
        {
            "type": "BUY",
            "timestamp": "2026-12-16 21:37:09",
            "symbol": "BTC-USD",
            "quantity": 0.15,
            "price": 44000.0,
            "cash_remaining": 60_803.73,
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-19 01:08:18",
            "symbol": "BTC-USD",
            "quantity": 0.15,
            "price": 45000.0,
            "cash_remaining": 67_884.09,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-19 01:15:20",
            "symbol": "ETH-USD",
            "quantity": 4.0,
            "price": 1500.0,
            "cash_remaining": 61_078.71,
        },
    ]
    (tmp_path / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )
    clock = datetime(2026, 12, 16, 23, 46, 39, tzinfo=timezone.utc).timestamp()
    assert cash_as_of(tmp_path, clock) == 60_803.73
    later = datetime(2026, 12, 19, 2, 0, 0, tzinfo=timezone.utc).timestamp()
    assert cash_as_of(tmp_path, later) == 61_078.71
    assert cash_as_of(tmp_path, True) is None  # type: ignore[arg-type]
    empty = tmp_path / "empty"
    empty.mkdir()
    (empty / "portfolio.json").write_text(
        json.dumps({"initial_cash": 100_000.0}), encoding="utf-8"
    )
    (empty / "trades.jsonl").write_text("", encoding="utf-8")
    assert cash_as_of(empty, clock) == 100_000.0
    (empty / "portfolio.json").write_text(
        json.dumps({"initial_cash": True}), encoding="utf-8"
    )
    assert cash_as_of(empty, clock) is None
    bad = dict(rows[0])
    bad["cash_remaining"] = True
    (tmp_path / "trades.jsonl").write_text(
        json.dumps(bad) + "\n", encoding="utf-8"
    )
    assert cash_as_of(tmp_path, clock) is None
    zero = dict(rows[0])
    zero["cash_remaining"] = 0.0
    (tmp_path / "trades.jsonl").write_text(
        json.dumps(zero) + "\n", encoding="utf-8"
    )
    assert cash_as_of(tmp_path, clock) == 0.0


def test_fees_paid_as_of_ignores_later_fills(tmp_path: Path) -> None:
    """Later commissions must not rewrite an older scan clock's fee burn."""
    import json
    from datetime import datetime, timezone

    rows = [
        {
            "type": "BUY",
            "timestamp": "2026-12-16 21:37:09",
            "symbol": "BTC-USD",
            "quantity": 0.15,
            "price": 44000.0,
            "commission": 16.5,
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-19 01:08:18",
            "symbol": "BTC-USD",
            "quantity": 0.15,
            "price": 45000.0,
            "commission": 16.9,
            "profit_loss": 100.0,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-19 01:15:20",
            "symbol": "ETH-USD",
            "quantity": 4.0,
            "price": 1500.0,
            "commission": 15.0,
        },
    ]
    (tmp_path / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )
    clock = datetime(2026, 12, 16, 23, 46, 39, tzinfo=timezone.utc).timestamp()
    assert fees_paid_as_of(tmp_path, clock) == 16.5
    later = datetime(2026, 12, 19, 2, 0, 0, tzinfo=timezone.utc).timestamp()
    assert fees_paid_as_of(tmp_path, later) == 48.4
    assert fees_paid_as_of(tmp_path, True) is None  # type: ignore[arg-type]
    assert fees_paid_as_of(tmp_path, False) is None  # type: ignore[arg-type]


def test_fee_allowance_used_as_of_ignores_later_fills_and_month(
    tmp_path: Path,
) -> None:
    """Later fills / a later month must not rewrite an older scan's quota."""
    import json
    from datetime import datetime, timezone

    rows = [
        {
            "type": "SELL",
            "timestamp": "2026-11-30 14:34:21",
            "symbol": "SPY",
            "quantity": 1.0,
            "price": 100.0,
            "commission": 1.0,
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-03 11:10:52",
            "symbol": "BTC-USD",
            "quantity": 0.17,
            "price": 52905.5,
            "commission": 0.0,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-16 21:37:09",
            "symbol": "BTC-USD",
            "quantity": 0.15,
            "price": 44000.0,
            "commission": 16.5,
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-19 01:08:18",
            "symbol": "BTC-USD",
            "quantity": 0.15,
            "price": 45000.0,
            "commission": 16.9,
        },
        {
            "type": "BUY",
            "timestamp": "2027-01-02 12:00:00",
            "symbol": "ETH-USD",
            "quantity": 1.0,
            "price": 1500.0,
            "commission": 0.0,
        },
    ]
    (tmp_path / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )
    before_dec = datetime(2026, 12, 2, 23, 0, 0, tzinfo=timezone.utc).timestamp()
    assert fee_allowance_used_as_of(tmp_path, before_dec) == 0
    dec16 = datetime(2026, 12, 16, 23, 46, 39, tzinfo=timezone.utc).timestamp()
    assert fee_allowance_used_as_of(tmp_path, dec16) == 2
    later_dec = datetime(2026, 12, 19, 2, 0, 0, tzinfo=timezone.utc).timestamp()
    assert fee_allowance_used_as_of(tmp_path, later_dec) == 3
    jan = datetime(2027, 1, 3, 1, 0, 0, tzinfo=timezone.utc).timestamp()
    assert fee_allowance_used_as_of(tmp_path, jan) == 1
    assert fee_allowance_used_as_of(tmp_path, True) is None  # type: ignore[arg-type]
    assert fee_allowance_used_as_of(tmp_path, False) is None  # type: ignore[arg-type]


def test_fees_paid_as_of_unreadable_commission(tmp_path: Path) -> None:
    """Present bool/NaN commission → None when no readable fees remain."""
    import json
    from datetime import datetime, timezone

    rows = [
        {
            "type": "BUY",
            "timestamp": "2026-12-16 21:37:09",
            "symbol": "BTC-USD",
            "quantity": 0.15,
            "commission": True,
        },
    ]
    (tmp_path / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )
    clock = datetime(2026, 12, 16, 23, 46, 39, tzinfo=timezone.utc).timestamp()
    assert fees_paid_as_of(tmp_path, clock) is None


def test_realized_pnl_as_of_ignores_later_sells(tmp_path: Path) -> None:
    """Later closes must not rewrite an older scan clock's realized P&L."""
    import json
    from datetime import datetime, timezone

    rows = [
        {
            "type": "SELL",
            "timestamp": "2026-12-16 15:04:00",
            "symbol": "ETH-USD",
            "quantity": 1.0,
            "profit_loss": -778.24,
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-19 01:08:18",
            "symbol": "BTC-USD",
            "quantity": 0.15,
            "profit_loss": 340.0,
        },
    ]
    (tmp_path / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )
    clock = datetime(2026, 12, 16, 23, 46, 39, tzinfo=timezone.utc).timestamp()
    pnl, sells, readable = realized_pnl_as_of(tmp_path, clock)
    assert pnl == -778.24
    assert sells == 1
    assert readable == 1
    later = datetime(2026, 12, 19, 2, 0, 0, tzinfo=timezone.utc).timestamp()
    pnl2, sells2, readable2 = realized_pnl_as_of(tmp_path, later)
    assert pnl2 == -438.24
    assert sells2 == 2
    assert readable2 == 2
    assert realized_pnl_as_of(tmp_path, True) == (None, 0, 0)  # type: ignore[arg-type]


def test_open_holdings_as_of_rebuilds_avg_buy_from_priced_fills(tmp_path: Path) -> None:
    """Adds average like the paper book; a later sell keeps remaining cost."""
    import json
    from datetime import datetime, timezone

    rows = [
        {
            "type": "BUY",
            "timestamp": "2026-12-10 16:29:46",
            "symbol": "4GLD.DE",
            "quantity": 10.0,
            "price": 100.0,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-11 16:29:46",
            "symbol": "4GLD.DE",
            "quantity": 10.0,
            "price": 120.0,
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-16 15:04:54",
            "symbol": "4GLD.DE",
            "quantity": 5.0,
            "price": 110.0,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-19 01:15:20",
            "symbol": "ETH-USD",
            "quantity": 4.39,
            "price": 1546.25,
        },
    ]
    (tmp_path / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )
    clock = datetime(2026, 12, 16, 23, 46, 39, tzinfo=timezone.utc).timestamp()
    lots = {r["symbol"]: r for r in open_holdings_as_of(tmp_path, clock)}
    assert set(lots) == {"4GLD.DE"}
    assert lots["4GLD.DE"]["quantity"] == 15.0
    assert lots["4GLD.DE"]["avg_buy"] == 110.0


def test_displayed_lot_unrealized_matches_rounded_mv_minus_cost() -> None:
    """Displayed lot P&L equals displayed MV minus displayed cost."""
    from stock_checker.risk_halts import displayed_lot_unrealized

    spy_mv = 11.478322717196512 * 740.23
    spy_cost = 11.478322717196512 * 723.6
    assert round(spy_mv - spy_cost, 2) == 190.88
    assert displayed_lot_unrealized(spy_mv, spy_cost) == 190.89
    assert displayed_lot_unrealized(1000.0, 900.0) == 100.0
