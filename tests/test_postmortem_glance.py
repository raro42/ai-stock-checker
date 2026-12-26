"""Postmortem glance (tradermonty / portfolio AI; display only)."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from stock_checker.trade_context import EXIT_REASON_MAX

from openbb_backend.desk import (
    POSTMORTEM_LINE_CHARS,
    _clip_postmortem_line,
    _coerce_postmortem_line_chars,
    build_postmortem_glance,
    build_scan_log_postmortem_glance,
    ledger_last_fill_stamp,
    load_desk_snapshot,
    postmortem_close_tone,
    postmortem_sell_session_ny,
    postmortem_skip_reason_lead,
    postmortem_skip_reason_lead_size,
    postmortem_skip_reason_lean,
    postmortem_skip_reason_sample_gap,
    postmortem_skip_reason_share_bands,
    postmortem_skip_reason_sides,
    postmortem_skip_vs_unmatched_lean,
    postmortem_unmatched_lean_meta,
    postmortem_unmatched_vs_matched_delta,
    postmortem_unmatched_vs_matched_delta_lead,
    postmortem_unmatched_vs_matched_delta_lead_size,
    postmortem_unmatched_vs_matched_lead,
    postmortem_unmatched_vs_matched_lead_size,
    postmortem_unmatched_vs_matched_lean,
    postmortem_unmatched_vs_matched_sample_gap,
)


def test_postmortem_glance_empty() -> None:
    assert build_postmortem_glance(None)["ready"] is False
    assert build_postmortem_glance([])["ready"] is False
    assert build_postmortem_glance([{"profit_loss_pct": 1}])["ready"] is False


def test_postmortem_glance_winner() -> None:
    g = build_postmortem_glance(
        [
            {
                "symbol": "AAPL",
                "exit_reason": "take_profit",
                "held": "1.2d",
                "sell_at": "2026-07-21 12:00:00",
                "profit_loss_pct": 8.1,
            }
        ]
    )
    assert g["ready"] is True
    assert g["tone"] == "up"
    assert g["count"] == 1
    assert g["symbol"] == "AAPL"
    assert "Last exit · AAPL" in g["line"]
    assert "take_profit" in g["line"]
    assert "held 1.2d" in g["line"]
    assert "sold 2026-07-21" in g["line"]
    assert "NY " not in g["line"]
    assert "+8.1%" in g["line"]
    assert "€" not in g["line"]
    assert g["profit_loss"] is None
    assert g["lean"] == ""
    assert g["lean_meta"] == "quiet"


def test_postmortem_close_tone_counts_only_positive_pnl() -> None:
    """tradermonty #1279: breakeven is not a win; dollars own a rounded 0%."""
    assert postmortem_close_tone(12.5, 0.0) == "up"
    assert postmortem_close_tone(-0.2, 0.0) == "down"
    assert postmortem_close_tone(0.0, 0.0) == "flat"
    assert postmortem_close_tone(None, 8.1) == "up"
    assert postmortem_close_tone(None, 0.0) == "flat"
    assert postmortem_close_tone(True, 8.1) == "up"
    assert postmortem_close_tone(True, True) == "flat"


def test_postmortem_glance_dollar_sign_beats_rounded_zero_pct() -> None:
    """A small loss whose percent rounded to 0.00 is not a last-exit win."""
    g = build_postmortem_glance(
        [
            {
                "symbol": "SPY",
                "exit_reason": "trim",
                "held": "2.0d",
                "sell_at": "2026-07-21 12:00:00",
                "profit_loss": -0.2,
                "profit_loss_pct": 0.0,
            }
        ]
    )
    assert g["ready"] is True
    assert g["tone"] == "down"
    assert "€-0.20" in g["line"]
    assert "+0.0%" in g["line"]
    assert g["profit_loss"] == -0.2
    flat = build_postmortem_glance(
        [
            {
                "symbol": "SPY",
                "exit_reason": "trim",
                "held": "2.0d",
                "sell_at": "2026-07-21 12:00:00",
                "profit_loss": 0.0,
                "profit_loss_pct": 0.0,
            }
        ]
    )
    assert flat["tone"] == "flat"
    assert "€+0.00" in flat["line"]
    assert "+0.0%" in flat["line"]
    invent = build_postmortem_glance(
        [
            {
                "symbol": "SPY",
                "exit_reason": "trim",
                "held": "2.0d",
                "sell_at": "2026-07-21 12:00:00",
                "profit_loss": True,
                "profit_loss_pct": 8.1,
            }
        ]
    )
    assert invent["tone"] == "up"
    assert "€+1.00" not in invent["line"]
    assert "+8.1%" in invent["line"]
    assert invent["profit_loss"] is None


def test_postmortem_glance_keeps_tiny_nonzero_pct() -> None:
    """A real −0.037% close must not print as a flat −0.0% beside euros."""
    g = build_postmortem_glance(
        [
            {
                "symbol": "SPY",
                "exit_reason": "trim",
                "held": "2.0d",
                "sell_at": "2026-07-21 12:00:00",
                "profit_loss": -0.37,
                "profit_loss_pct": -0.037,
            }
        ]
    )
    assert g["ready"] is True
    assert g["tone"] == "down"
    assert "€-0.37" in g["line"]
    assert "-0.04%" in g["line"]
    assert "-0.0%" not in g["line"]
    exact = build_postmortem_glance(
        [
            {
                "symbol": "SPY",
                "exit_reason": "trim",
                "held": "2.0d",
                "sell_at": "2026-07-21 12:00:00",
                "profit_loss": 0.0,
                "profit_loss_pct": 0.0,
            }
        ]
    )
    assert "+0.0%" in exact["line"]
    unread = build_postmortem_glance(
        [
            {
                "symbol": "SPY",
                "exit_reason": "trim",
                "held": "2.0d",
                "sell_at": "2026-07-21 12:00:00",
                "profit_loss": -0.37,
                "profit_loss_pct": True,
            }
        ]
    )
    assert "True" not in unread["line"]
    assert "-0.0%" not in unread["line"]


def test_postmortem_glance_names_ny_session_when_utc_rolled() -> None:
    """A 01:08 UTC Saturday-looking fill is still Friday evening in New York."""
    g = build_postmortem_glance(
        [
            {
                "symbol": "BTC-USD",
                "exit_reason": "rotation",
                "held": "2.1d",
                "sell_at": "2026-12-19 01:08:18",
                "profit_loss": 340.2520130872145,
                "profit_loss_pct": 5.0,
            }
        ]
        + [
            {
                "symbol": f"N{i}",
                "exit_reason": "sl",
                "held": "1d",
                "sell_at": "2026-12-10 12:00:00",
                "profit_loss_pct": -1.0,
            }
            for i in range(11)
        ]
    )
    assert g["ready"] is True
    assert "sold 2026-12-19" in g["line"]
    assert "NY 2026-12-18" in g["line"]
    assert "€+340.25" in g["line"]
    assert "+5.0%" in g["line"]
    assert "12 closed" in g["line"]
    assert len(g["line"]) <= POSTMORTEM_LINE_CHARS
    assert "…" not in g["line"]


def test_postmortem_sell_session_ny_names_utc_roll() -> None:
    """A 01:08 UTC Saturday-looking fill is still Friday evening in New York."""
    assert postmortem_sell_session_ny("2026-12-19 01:08:18") == "2026-12-18"
    assert postmortem_sell_session_ny("2026-07-21 12:00:00") == ""
    assert postmortem_sell_session_ny(True) == ""
    assert postmortem_sell_session_ny(None) == ""


def test_ledger_last_fill_stamp_names_ny_session_when_utc_rolled() -> None:
    """Ops / Workspace last-fill must name the NY session Book already spoke."""
    assert (
        ledger_last_fill_stamp("2026-12-19T01:15:20.758299")
        == "2026-12-19T01:15:20.758299 · NY 2026-12-18"
    )
    assert ledger_last_fill_stamp("2026-07-21 12:00:00") == "2026-07-21 12:00:00"
    assert ledger_last_fill_stamp(True) == "n/a"
    assert ledger_last_fill_stamp(True, missing="") == ""
    assert ledger_last_fill_stamp(None) == "n/a"
    assert "NY True" not in ledger_last_fill_stamp(True)


def test_book_closed_round_names_ny_session_when_utc_rolled(tmp_path) -> None:
    """Book when-quiet kept Saturday UTC after last-exit named NY Friday."""
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 50000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-19T01:08:18",
            }
        )
    )
    (tmp_path / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-12-16 21:37:09",
                "type": "BUY",
                "symbol": "BTC-USD",
                "quantity": 0.1,
                "price": 45000,
                "commission": 1,
            }
        )
        + "\n"
        + json.dumps(
            {
                "timestamp": "2026-12-19 01:08:18",
                "type": "SELL",
                "symbol": "BTC-USD",
                "quantity": 0.1,
                "price": 47250,
                "commission": 1,
                "profit_loss": 223.0,
                "profit_loss_pct": 5.0,
                "exit_reason": "rotation",
            }
        )
        + "\n"
        + json.dumps(
            {
                "timestamp": "2026-07-21 12:00:00",
                "type": "BUY",
                "symbol": "AAPL",
                "quantity": 1,
                "price": 100,
                "commission": 1,
            }
        )
        + "\n"
        + json.dumps(
            {
                "timestamp": "2026-07-22 12:00:00",
                "type": "SELL",
                "symbol": "AAPL",
                "quantity": 1,
                "price": 108,
                "commission": 1,
                "profit_loss": 7.0,
                "profit_loss_pct": 7.0,
                "exit_reason": "tp",
            }
        )
        + "\n"
    )
    snap = load_desk_snapshot(
        tmp_path, live_marks=False, price_fetcher=lambda _s: {}
    )
    by_sym = {r["symbol"]: r for r in snap["postmortems"]}
    assert by_sym["BTC-USD"]["sell_session_ny"] == "2026-12-18"
    assert by_sym["AAPL"]["sell_session_ny"] == ""
    btc_sell = next(
        r
        for r in snap["recent_trades"]
        if r["symbol"] == "BTC-USD" and r["type"] == "SELL"
    )
    aapl_buy = next(
        r
        for r in snap["recent_trades"]
        if r["symbol"] == "AAPL" and r["type"] == "BUY"
    )
    assert btc_sell["timestamp"] == "2026-12-19 01:08:18"
    assert btc_sell["session_ny"] == "2026-12-18"
    assert aapl_buy["session_ny"] == ""
    assert by_sym["BTC-USD"]["buy_session_ny"] == ""
    assert by_sym["AAPL"]["buy_session_ny"] == ""


def test_book_closed_round_names_ny_buy_session_when_utc_rolled(tmp_path) -> None:
    """Book fill already named NY on a rolled buy; the round kept UTC only."""
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 50000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-16 15:04:54",
            }
        )
    )
    (tmp_path / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-12-10 02:19:20",
                "type": "BUY",
                "symbol": "SPY",
                "quantity": 1,
                "price": 100,
                "commission": 1,
            }
        )
        + "\n"
        + json.dumps(
            {
                "timestamp": "2026-12-16 15:04:54",
                "type": "SELL",
                "symbol": "SPY",
                "quantity": 1,
                "price": 108,
                "commission": 1,
                "profit_loss": 7.0,
                "profit_loss_pct": 7.0,
                "exit_reason": "tp",
            }
        )
        + "\n"
        + json.dumps(
            {
                "timestamp": "2026-07-21 12:00:00",
                "type": "BUY",
                "symbol": "AAPL",
                "quantity": 1,
                "price": 100,
                "commission": 1,
            }
        )
        + "\n"
        + json.dumps(
            {
                "timestamp": "2026-07-22 12:00:00",
                "type": "SELL",
                "symbol": "AAPL",
                "quantity": 1,
                "price": 108,
                "commission": 1,
                "profit_loss": 7.0,
                "profit_loss_pct": 7.0,
                "exit_reason": "tp",
            }
        )
        + "\n"
    )
    snap = load_desk_snapshot(
        tmp_path, live_marks=False, price_fetcher=lambda _s: {}
    )
    by_sym = {r["symbol"]: r for r in snap["postmortems"]}
    assert by_sym["SPY"]["buy_at"] == "2026-12-10 02:19:20"
    assert by_sym["SPY"]["buy_session_ny"] == "2026-12-09"
    assert by_sym["SPY"]["sell_session_ny"] == ""
    assert by_sym["AAPL"]["buy_session_ny"] == ""
    spy_buy = next(
        r
        for r in snap["recent_trades"]
        if r["symbol"] == "SPY" and r["type"] == "BUY"
    )
    assert spy_buy["session_ny"] == "2026-12-09"


def test_postmortem_glance_loser_with_count() -> None:
    g = build_postmortem_glance(
        [
            {
                "symbol": "EXPE",
                "exit_reason": "stop_loss",
                "held": "6h",
                "profit_loss_pct": -5.2,
            },
            {"symbol": "NTRA", "exit_reason": "rotate", "held": "2d", "profit_loss_pct": 3.0},
        ]
    )
    assert g["ready"] is True
    assert g["tone"] == "down"
    assert g["count"] == 2
    assert "EXPE" in g["line"]
    assert "held 6h" in g["line"]
    assert "2 closed" in g["line"]
    assert "NTRA" not in g["line"]
    assert g["lean"] == ""


def test_postmortem_glance_bool_held_does_not_invent_hold() -> None:
    """True must not stamp held True beside Window A last-sell age."""
    g = build_postmortem_glance(
        [
            {
                "symbol": "AAPL",
                "exit_reason": "take_profit",
                "held": True,
                "profit_loss_pct": 8.1,
            }
        ]
    )
    assert g["ready"] is True
    assert "True" not in g["line"]
    assert "held" not in g["line"]
    assert "+8.1%" in g["line"]


def test_postmortem_glance_bool_sell_at_does_not_invent_sold() -> None:
    """True must not stamp sold True beside Book sell date / Window A age."""
    g = build_postmortem_glance(
        [
            {
                "symbol": "AAPL",
                "exit_reason": "take_profit",
                "held": "1.2d",
                "sell_at": True,
                "profit_loss_pct": 8.1,
            }
        ]
    )
    assert g["ready"] is True
    assert "sold" not in g["line"]
    assert "NY " not in g["line"]
    assert "True" not in g["line"]
    assert "held 1.2d" in g["line"]


def test_postmortem_glance_line_cap() -> None:
    g = build_postmortem_glance(
        [
            {
                "symbol": "VERYLONGSYMBOLNAME",
                "exit_reason": "take_profit_very_long_reason",
                "held": "12.5d",
                "profit_loss_pct": 12.345,
            }
            for _ in range(9)
        ]
    )
    assert g["ready"] is True
    assert len(g["line"]) <= POSTMORTEM_LINE_CHARS
    assert g["line"].endswith("…") or len(g["line"]) < POSTMORTEM_LINE_CHARS


def test_clip_postmortem_line_refuses_bool_ceiling() -> None:
    """True→1 / False→0 must not invent a one-char strip or wipe."""
    long = "x" * 120
    assert len(long) > POSTMORTEM_LINE_CHARS
    default = _clip_postmortem_line(long)
    assert len(default) == POSTMORTEM_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: POSTMORTEM_LINE_CHARS - 1] + "…"
    assert _clip_postmortem_line(long, True) == default
    assert _clip_postmortem_line(long, False) == default
    assert _clip_postmortem_line(long, 0) == default
    assert _coerce_postmortem_line_chars(True) == POSTMORTEM_LINE_CHARS
    assert _coerce_postmortem_line_chars(False) == POSTMORTEM_LINE_CHARS
    thin = _clip_postmortem_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12


def test_postmortem_glance_refuses_bool_line_ceiling() -> None:
    """line_n=True must not invent a one-char strip; False must not wipe."""
    rows = [
        {
            "symbol": "VERYLONGSYMBOLNAME",
            "exit_reason": "take_profit_very_long_reason",
            "held": "12.5d",
            "profit_loss_pct": 12.345,
        }
        for _ in range(9)
    ]
    g = build_postmortem_glance(rows)
    g_bool = build_postmortem_glance(rows, line_n=True)
    g_false = build_postmortem_glance(rows, line_n=False)
    assert g_bool["line"] == g["line"]
    assert g_false["line"] == g["line"]
    assert len(g["line"]) <= POSTMORTEM_LINE_CHARS
    assert g["line"].startswith("Last exit")
    thin = build_postmortem_glance(rows, line_n=12)
    assert len(thin["line"]) == 12
    assert thin["line"].endswith("…")


def test_postmortem_glance_refuses_bool_exit_reason_ceiling() -> None:
    """True→1 must not invent a one-char Last-exit tag via reason[:True]."""
    long_reason = "take_profit_" + ("z" * 40)
    row = {
        "symbol": "AAPL",
        "exit_reason": long_reason,
        "held": "1d",
        "profit_loss_pct": 8.0,
    }
    clipped = long_reason[:EXIT_REASON_MAX]
    g_true = build_postmortem_glance([row], reason_n=True)
    assert g_true["ready"] is True
    assert clipped in g_true["line"]
    # True→1 would keep only "t" — default ceiling must survive.
    assert clipped != "t"
    g_false = build_postmortem_glance([row], reason_n=False)
    assert clipped in g_false["line"]
    g_short = build_postmortem_glance([row], reason_n=8)
    assert long_reason[:8] in g_short["line"]
    assert long_reason[:9] not in g_short["line"]


def test_postmortem_glance_unmatched_skips_pnl() -> None:
    """tradermonty #689: unmatched sell speaks skipped, not invented %."""
    g = build_postmortem_glance(
        [
            {
                "symbol": "TSLA",
                "exit_reason": "unmatched",
                "accounting": "skipped",
                "profit_loss_pct": None,
            }
        ]
    )
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["matched_count"] == 0
    assert g["unmatched_count"] == 1
    assert g["count"] == 0
    assert g["n_rounds"] == 1
    assert g["unmatched_share_pct"] == 100
    assert g["unmatched_share_severity"] == "hot"
    assert g["matched_share_pct"] == 0
    assert g["matched_share_severity"] == "thin"
    assert g["lean"] == (
        "vs 0 matched · thin · 0%"
        " · unmatched vs matched align · hot|thin"
        " · Δ wide · +100pp · lean vs Δ align · wide"
        " · Δ lead · unmatched"
    )
    assert g["lean_warn"] is True
    assert g["vs_matched_lean"] == "unmatched vs matched align · hot|thin"
    assert g["vs_matched_lean_warn"] is False
    assert g["vs_matched_delta_pp"] == 100
    assert g["vs_matched_delta_severity"] == "wide"
    assert g["vs_matched_lean_vs_delta"] == "align · wide"
    assert g["vs_matched_lean_vs_delta_warn"] is True
    assert g["vs_matched_delta_lead"] == "unmatched"
    # Sole-side — no ownership lead / Δ lead size when quieter% is 0.
    assert g["vs_matched_lead"] == ""
    assert g["vs_matched_sample_gap"] == ""
    assert g["vs_matched_lead_size"] is None
    assert g["vs_matched_delta_lead_size"] is None
    assert g["vs_matched_delta_lead_size_louder_pct"] is None
    assert g["vs_matched_delta_lead_size_quieter_pct"] is None
    assert "vs matched" in g["lean_meta"]
    assert "align" in g["lean_meta"]
    assert "Δ" in g["lean_meta"]
    assert "lead" in g["lean_meta"]
    assert "Unmatched · TSLA" in g["line"]
    assert "skipped" in g["line"]
    assert "no closed" in g["line"]
    assert "hot · 100%" in g["line"]
    # Primary clip stays short — vs matched lives under lean.
    assert "vs 0 matched" not in g["line"]
    assert g["profit_loss_pct"] is None
    assert "+%" not in g["line"] and "-%" not in g["line"]


def test_postmortem_glance_unobserved_skips_pnl() -> None:
    """tradermonty #714: missing price speaks Unobserved, not invented %."""
    g = build_postmortem_glance(
        [
            {
                "symbol": "MSFT",
                "exit_reason": "unobserved",
                "accounting": "skipped",
                "profit_loss_pct": None,
            }
        ]
    )
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["unmatched_count"] == 1
    assert g["orphan_unmatched_count"] == 0
    assert g["unobserved_count"] == 1
    assert g["matched_count"] == 0
    assert g["skip_reason_bit"] == "1 unobserved"
    assert "Unobserved · MSFT" in g["line"]
    assert "Unmatched ·" not in g["line"]
    assert "skipped" in g["line"]
    assert g["profit_loss_pct"] is None


def test_postmortem_skip_reason_sides_and_lead() -> None:
    """Orphan vs unobserved sides — do not call missing prices unmatched."""
    assert postmortem_skip_reason_sides(2, 0) == ("2 unmatched", 2, 0)
    assert postmortem_skip_reason_sides(0, 2) == ("2 unobserved", 0, 2)
    assert postmortem_skip_reason_sides(1, 1) == (
        "1 unmatched · 1 unobserved",
        1,
        1,
    )
    assert postmortem_skip_reason_lead(2, 1) == (
        "lead unmatched · 66.7%",
        "unmatched",
        66.7,
    )
    assert postmortem_skip_reason_lead(1, 2) == (
        "lead unobserved · 66.7%",
        "unobserved",
        66.7,
    )
    assert postmortem_skip_reason_lead(1, 1) == ("", "", None)
    assert postmortem_skip_reason_sample_gap(1, 1) == "unmatched/unobserved tied"
    assert postmortem_skip_reason_sample_gap(2, 1) == ""
    # Lead size only after a strict lead; tied / sole-side stay silent.
    assert postmortem_skip_reason_lead_size(
        2, 1, lead_name="unmatched"
    ) == (2.0, 2, 1)
    assert postmortem_skip_reason_lead_size(
        1, 2, lead_name="unobserved"
    ) == (2.0, 2, 1)
    assert postmortem_skip_reason_lead_size(1, 1, lead_name="") == (
        None,
        None,
        None,
    )
    assert postmortem_skip_reason_lead_size(
        2, 0, lead_name="unmatched"
    ) == (None, None, None)
    # Share bands + severity lean (hot|quiet of skipped).
    assert postmortem_skip_reason_share_bands(3, 1) == (
        75.0,
        "hot",
        25.0,
        "quiet",
    )
    assert postmortem_skip_reason_share_bands(2, 1) == (
        66.7,
        "hot",
        33.3,
        "",
    )
    assert postmortem_skip_reason_share_bands(1, 1) == (
        50.0,
        "hot",
        50.0,
        "hot",
    )
    assert postmortem_skip_reason_share_bands(2, 0) == (None, "", None, "")
    assert postmortem_skip_reason_lean("hot", "quiet") == (
        "unmatched vs unobserved align · hot|quiet",
        False,
    )
    assert postmortem_skip_reason_lean("quiet", "hot") == (
        "unmatched vs unobserved align · quiet|hot",
        False,
    )
    bit, warn = postmortem_skip_reason_lean("hot", "")
    assert bit == "unmatched vs unobserved clash · unmatched hot · unobserved ok"
    assert warn is True
    bit, warn = postmortem_skip_reason_lean("hot", "hot")
    assert "clash" in bit and "hot" in bit
    assert warn is True
    assert postmortem_skip_reason_lean("", "") == ("", False)
    # tradermonty #700/#655: True→1 must not invent skip-reason leads.
    assert postmortem_skip_reason_sides(True, 2) == ("2 unobserved", 0, 2)
    assert postmortem_skip_reason_sides(2, False) == ("2 unmatched", 2, 0)
    assert postmortem_skip_reason_lead(True, 2) == ("", "", None)
    assert postmortem_skip_reason_lead(2, True) == ("", "", None)
    assert postmortem_skip_reason_sample_gap(True, True) == ""
    assert postmortem_skip_reason_lead_size(
        True, 1, lead_name="unmatched"
    ) == (None, None, None)
    assert postmortem_skip_reason_lead_size(
        2, False, lead_name="unmatched"
    ) == (None, None, None)
    assert postmortem_skip_reason_share_bands(True, 1) == (
        None,
        "",
        None,
        "",
    )
    assert postmortem_skip_reason_share_bands(3, False) == (
        None,
        "",
        None,
        "",
    )


def test_postmortem_skip_vs_unmatched_lean_bridge() -> None:
    """Outer bridge when skip lean and unmatched lean both spoke."""
    assert postmortem_skip_vs_unmatched_lean("", "unmatched vs matched clash · x") == (
        "",
        False,
    )
    assert postmortem_skip_vs_unmatched_lean(
        "unmatched vs unobserved align · hot|quiet",
        "",
    ) == ("", False)
    assert postmortem_skip_vs_unmatched_lean(
        "unmatched vs unobserved align · hot|quiet",
        "unmatched vs matched align · hot|thin",
    ) == ("skip↔ vs um/m align · both align", False)
    assert postmortem_skip_vs_unmatched_lean(
        "unmatched vs unobserved clash · unmatched hot · unobserved hot",
        "unmatched vs matched clash · unmatched hot · matched ok",
    ) == ("skip↔ vs um/m align · both clash", True)
    assert postmortem_skip_vs_unmatched_lean(
        "unmatched vs unobserved clash · unmatched hot · unobserved ok",
        "unmatched vs matched align · hot|thin",
    ) == ("clash · skip↔ vs um/m · skip clash · um/m align", True)
    assert postmortem_skip_vs_unmatched_lean(
        "unmatched vs unobserved align · hot|quiet",
        "unmatched vs matched clash · unmatched hot · matched ok",
    ) == ("clash · skip↔ vs um/m · skip align · um/m clash", True)
    assert "skip↔" in postmortem_unmatched_lean_meta(
        "skip↔ vs um/m align · both clash", warn=True
    )


def test_postmortem_glance_two_unobserved_not_unmatched_label() -> None:
    """All-unobserved peer count speaks unobserved, not unmatched."""
    g = build_postmortem_glance(
        [
            {
                "symbol": "MSFT",
                "exit_reason": "unobserved",
                "accounting": "skipped",
            },
            {
                "symbol": "AMD",
                "exit_reason": "unobserved",
                "accounting": "skipped",
            },
        ]
    )
    assert g["orphan_unmatched_count"] == 0
    assert g["unobserved_count"] == 2
    assert g["skip_reason_bit"] == "2 unobserved"
    assert "2 unobserved" in g["line"]
    assert "2 unmatched" not in g["line"]


def test_postmortem_glance_orphan_vs_unobserved_tied() -> None:
    """Mixed skip reasons speak sides + tied ownership."""
    g = build_postmortem_glance(
        [
            {
                "symbol": "MSFT",
                "exit_reason": "unobserved",
                "accounting": "skipped",
            },
            {
                "symbol": "TSLA",
                "exit_reason": "unmatched",
                "accounting": "skipped",
            },
        ]
    )
    assert g["orphan_unmatched_count"] == 1
    assert g["unobserved_count"] == 1
    assert g["skip_reason_bit"] == "1 unmatched · 1 unobserved"
    assert g["skip_reason_sample_gap"] == "unmatched/unobserved tied"
    assert g["skip_reason_lead"] == ""
    assert g["skip_reason_lead_size"] is None
    assert "1 unmatched · 1 unobserved" in g["line"]
    # Primary clip uses short ``tied`` after sides; field keeps the prefix.
    assert "tied" in g["line"]
    assert "hot · 100%" in g["line"]
    assert "skip size" not in g["lean"]
    # 50/50 both hot → severity clash under lean (no lead size).
    assert g["skip_reason_lean"] == (
        "unmatched vs unobserved clash · unmatched hot · unobserved hot"
    )
    assert g["skip_reason_lean_warn"] is True
    assert "unmatched vs unobserved clash" in g["lean"]
    assert g["lean_warn"] is True


def test_postmortem_glance_orphan_vs_unobserved_lead_size() -> None:
    """Skip-reason lead size under lean — lead name/% ≠ magnitude."""
    g = build_postmortem_glance(
        [
            {
                "symbol": "MSFT",
                "exit_reason": "unobserved",
                "accounting": "skipped",
            },
            {
                "symbol": "TSLA",
                "exit_reason": "unmatched",
                "accounting": "skipped",
            },
            {
                "symbol": "NVDA",
                "exit_reason": "unmatched",
                "accounting": "skipped",
            },
        ]
    )
    assert g["orphan_unmatched_count"] == 2
    assert g["unobserved_count"] == 1
    assert g["skip_reason_bit"] == "2 unmatched · 1 unobserved"
    assert g["skip_reason_lead"] == "lead unmatched · 66.7%"
    assert g["skip_reason_lead_name"] == "unmatched"
    assert g["skip_reason_lead_size"] == 2.0
    assert g["skip_reason_lead_size_louder"] == 2
    assert g["skip_reason_lead_size_quieter"] == 1
    # Primary keeps sides + lead; size stays under lean fold.
    assert "lead unmatched · 66.7%" in g["line"]
    assert "skip size" not in g["line"]
    assert "skip size · 2×" in g["lean"]
    assert "skip size sides · unmatched 2 · unobserved 1" in g["lean"]
    assert "skip size" in g["lean_meta"]
    # 67/33 → hot vs mid clash (severity after size).
    assert g["skip_reason_orphan_share_severity"] == "hot"
    assert g["skip_reason_unobserved_share_severity"] == ""
    assert g["skip_reason_lean"] == (
        "unmatched vs unobserved clash · unmatched hot · unobserved ok"
    )
    assert g["skip_reason_lean_warn"] is True
    assert "unmatched vs unobserved clash" in g["lean"]
    # Outer skip↔ (vs 0 matched) fronts the meta; skip clash may sit in +N.
    assert "skip↔" in g["lean_meta"] or "skip clash" in g["lean_meta"]
    assert g["lean_warn"] is True


def test_postmortem_glance_orphan_vs_unobserved_severity_align() -> None:
    """Complementary hot|quiet skip shares align under lean (no warn)."""
    g = build_postmortem_glance(
        [
            {
                "symbol": "MSFT",
                "exit_reason": "unobserved",
                "accounting": "skipped",
            },
            {
                "symbol": "TSLA",
                "exit_reason": "unmatched",
                "accounting": "skipped",
            },
            {
                "symbol": "NVDA",
                "exit_reason": "unmatched",
                "accounting": "skipped",
            },
            {
                "symbol": "AMD",
                "exit_reason": "unmatched",
                "accounting": "skipped",
            },
        ]
    )
    assert g["orphan_unmatched_count"] == 3
    assert g["unobserved_count"] == 1
    assert g["skip_reason_orphan_share_pct"] == 75.0
    assert g["skip_reason_unobserved_share_pct"] == 25.0
    assert g["skip_reason_orphan_share_severity"] == "hot"
    assert g["skip_reason_unobserved_share_severity"] == "quiet"
    assert g["skip_reason_lean"] == (
        "unmatched vs unobserved align · hot|quiet"
    )
    assert g["skip_reason_lean_warn"] is False
    assert "unmatched vs unobserved align · hot|quiet" in g["lean"]
    # Align is calm — fold may still warn from thin matched remainder.
    assert "skip align" in g["lean_meta"] or "align" in g["lean_meta"]
    # All-skip roster still speaks vs 0 matched · thin → both-align bridge.
    assert g["vs_matched_lean"] == (
        "unmatched vs matched align · hot|thin"
    )
    assert g["skip_vs_unmatched_lean"] == (
        "skip↔ vs um/m align · both align"
    )
    assert g["skip_vs_unmatched_lean_warn"] is False
    assert "skip↔ vs um/m align · both align" in g["lean"]
    assert "skip↔" in g["lean_meta"]


def test_postmortem_glance_skip_vs_unmatched_bridge() -> None:
    """Skip lean beside unmatched lean speaks outer-bridge mood under fold."""
    g = build_postmortem_glance(
        [
            {
                "symbol": "AAPL",
                "exit_reason": "tp",
                "held": "1d",
                "profit_loss_pct": 8.0,
            },
            {
                "symbol": "MSFT",
                "exit_reason": "unobserved",
                "accounting": "skipped",
            },
            {
                "symbol": "TSLA",
                "exit_reason": "unmatched",
                "accounting": "skipped",
            },
            {
                "symbol": "NVDA",
                "exit_reason": "unmatched",
                "accounting": "skipped",
            },
        ]
    )
    assert g["orphan_unmatched_count"] == 2
    assert g["unobserved_count"] == 1
    assert g["matched_count"] == 1
    assert g["unmatched_count"] == 3
    # 2/3 skip → hot vs mid unobserved; 75% unmatched hot · 25% matched thin.
    assert g["skip_reason_lean"] == (
        "unmatched vs unobserved clash · unmatched hot · unobserved ok"
    )
    assert g["vs_matched_lean"] == (
        "unmatched vs matched align · hot|thin"
    )
    assert g["skip_vs_unmatched_lean"] == (
        "clash · skip↔ vs um/m · skip clash · um/m align"
    )
    assert g["skip_vs_unmatched_lean_warn"] is True
    assert "skip↔ vs um/m" in g["lean"]
    assert "skip↔" in g["lean_meta"]
    # Primary clip keeps sides/share; bridge stays under lean.
    assert "skip↔" not in g["line"]


def test_postmortem_glance_matched_beside_unmatched() -> None:
    g = build_postmortem_glance(
        [
            {
                "symbol": "AAPL",
                "exit_reason": "tp",
                "held": "1d",
                "profit_loss_pct": 8.0,
            },
            {
                "symbol": "TSLA",
                "exit_reason": "unmatched",
                "accounting": "skipped",
            },
        ]
    )
    assert g["matched_count"] == 1
    assert g["unmatched_count"] == 1
    assert g["count"] == 1
    assert g["n_rounds"] == 2
    assert g["unmatched_share_pct"] == 50
    assert g["unmatched_share_severity"] == "hot"
    assert g["matched_share_pct"] == 50
    assert g["matched_share_severity"] == ""
    # 1·1 → tied (no strict lead / size); hot vs mid matched → severity clash.
    # 50−50 = 0pp → thin Δ (mid share band stays silent on severity lean only).
    assert g["lean"] == (
        "vs 1 matched · 50% · unmatched/matched tied"
        " · unmatched vs matched clash · unmatched hot · matched ok"
        " · Δ thin · 0pp · lean vs Δ align · thin"
    )
    assert g["vs_matched_lead"] == ""
    assert g["vs_matched_sample_gap"] == "unmatched/matched tied"
    assert g["vs_matched_lead_size"] is None
    assert g["vs_matched_lean"] == (
        "unmatched vs matched clash · unmatched hot · matched ok"
    )
    assert g["vs_matched_lean_warn"] is True
    assert g["vs_matched_delta_pp"] == 0
    assert g["vs_matched_delta_severity"] == "thin"
    assert g["vs_matched_lean_vs_delta"] == "align · thin"
    assert g["vs_matched_lean_vs_delta_warn"] is False
    # 0pp → no Δ lead / size (signed spread has no owner).
    assert g["vs_matched_delta_lead"] == ""
    assert g["vs_matched_delta_lead_size"] is None
    assert g["lean_warn"] is True
    assert "tied" in g["lean_meta"]
    assert "clash" in g["lean_meta"]
    assert "Δ" in g["lean_meta"]
    # Hot unmatched peers escalate a green last-exit strip.
    assert g["tone"] == "warn"
    assert "Last exit · AAPL" in g["line"]
    assert "+8.0%" in g["line"]
    assert "1 unmatched · skipped · hot · 50%" in g["line"]
    assert "vs 1 matched" not in g["line"]
    assert "tied" not in g["line"]
    assert "clash" not in g["line"]
    assert "Δ thin" not in g["line"]
    assert "Δ lead" not in g["line"]


def test_postmortem_glance_unmatched_share_quiet() -> None:
    """Quiet share when orphans are a small slice of closed rounds."""
    rows = [
        {
            "symbol": "AAPL",
            "exit_reason": "tp",
            "held": "1d",
            "profit_loss_pct": 8.0,
        }
    ]
    for i, sym in enumerate(["MSFT", "NVDA", "META", "AMZN"]):
        rows.append(
            {
                "symbol": sym,
                "exit_reason": "tp",
                "held": f"{i + 1}d",
                "profit_loss_pct": 1.0,
            }
        )
    rows.append(
        {
            "symbol": "TSLA",
            "exit_reason": "unmatched",
            "accounting": "skipped",
        }
    )
    g = build_postmortem_glance(rows)
    assert g["matched_count"] == 5
    assert g["unmatched_count"] == 1
    assert g["n_rounds"] == 6
    assert g["unmatched_share_pct"] == 16.7
    assert g["unmatched_share_severity"] == "quiet"
    assert g["matched_share_pct"] == 83.3
    assert g["matched_share_severity"] == "strong"
    assert g["lean"] == (
        "vs 5 matched · strong · 83.3% · lead matched · 83.3%"
        " · lead size · 5× · lead size sides · matched 5 · unmatched 1"
        " · unmatched vs matched align · quiet|strong"
        " · Δ wide · -66.6pp · lean vs Δ align · wide"
        " · Δ lead · matched"
        " · Δ lead size · 4.99×"
        " · Δ lead size sides · matched 83.3% · unmatched 16.7%"
    )
    assert g["vs_matched_lead"] == "lead matched · 83.3%"
    assert g["vs_matched_lead_name"] == "matched"
    assert g["vs_matched_lead_pct"] == 83.3
    assert g["vs_matched_sample_gap"] == ""
    assert g["vs_matched_lead_size"] == 5.0
    assert g["vs_matched_lead_size_louder"] == 5
    assert g["vs_matched_lead_size_quieter"] == 1
    assert g["vs_matched_lean"] == (
        "unmatched vs matched align · quiet|strong"
    )
    assert g["vs_matched_lean_warn"] is False
    assert g["vs_matched_delta_pp"] == -66.6
    assert g["vs_matched_delta_severity"] == "wide"
    assert g["vs_matched_lean_vs_delta"] == "align · wide"
    assert g["vs_matched_lean_vs_delta_warn"] is False
    assert g["vs_matched_delta_lead"] == "matched"
    assert g["vs_matched_delta_lead_size"] == 4.99
    assert g["vs_matched_delta_lead_size_louder_pct"] == 83.3
    assert g["vs_matched_delta_lead_size_quieter_pct"] == 16.7
    assert g["lean_warn"] is False
    assert "matched" in g["lean_meta"]
    assert "size" in g["lean_meta"]
    assert "align" in g["lean_meta"]
    assert "Δ" in g["lean_meta"]
    assert "lead" in g["lean_meta"]
    assert g["tone"] == "up"
    assert "1 unmatched · skipped · quiet · 16.7%" in g["line"]
    assert "vs 5 matched" not in g["line"]
    assert "lead matched" not in g["line"]
    assert "lead size" not in g["line"]
    assert "align" not in g["line"]
    assert "Δ wide" not in g["line"]
    assert "Δ lead" not in g["line"]


def test_postmortem_glance_unmatched_share_mid() -> None:
    """Mid band shows % only (not hot/quiet); tone stays on last exit."""
    g = build_postmortem_glance(
        [
            {
                "symbol": "AAPL",
                "exit_reason": "tp",
                "held": "1d",
                "profit_loss_pct": 8.0,
            },
            {
                "symbol": "MSFT",
                "exit_reason": "tp",
                "held": "2d",
                "profit_loss_pct": 3.0,
            },
            {
                "symbol": "TSLA",
                "exit_reason": "unmatched",
                "accounting": "skipped",
            },
        ]
    )
    assert g["unmatched_count"] == 1
    assert g["n_rounds"] == 3
    assert g["unmatched_share_pct"] == 33.3
    assert g["unmatched_share_severity"] == ""
    assert g["matched_share_pct"] == 66.7
    assert g["matched_share_severity"] == ""
    assert g["lean"] == (
        "vs 2 matched · 66.7% · lead matched · 66.7%"
        " · lead size · 2× · lead size sides · matched 2 · unmatched 1"
    )
    assert g["vs_matched_lead"] == "lead matched · 66.7%"
    assert g["vs_matched_lead_name"] == "matched"
    assert g["vs_matched_lead_pct"] == 66.7
    assert g["vs_matched_lead_size"] == 2.0
    assert g["vs_matched_lead_size_louder"] == 2
    assert g["vs_matched_lead_size_quieter"] == 1
    # Mid both → severity lean silent → share Δ / Δ lead / size stay silent too.
    assert g["vs_matched_lean"] == ""
    assert g["vs_matched_lean_warn"] is False
    assert g["vs_matched_delta_pp"] is None
    assert g["vs_matched_delta_severity"] == ""
    assert g["vs_matched_lean_vs_delta"] == ""
    assert g["vs_matched_delta_lead"] == ""
    assert g["vs_matched_delta_lead_size"] is None
    assert g["lean_warn"] is False
    assert g["tone"] == "up"
    assert "1 unmatched · skipped · 33.3%" in g["line"]
    assert "hot" not in g["line"]
    assert "quiet" not in g["line"]
    assert "vs 2 matched" not in g["line"]
    assert "lead matched" not in g["line"]
    assert "lead size" not in g["line"]


def test_postmortem_glance_unmatched_owns_roster() -> None:
    """Unmatched majority beside matched closes → lead unmatched under lean."""
    g = build_postmortem_glance(
        [
            {
                "symbol": "AAPL",
                "exit_reason": "tp",
                "held": "1d",
                "profit_loss_pct": 8.0,
            },
            {
                "symbol": "TSLA",
                "exit_reason": "unmatched",
                "accounting": "skipped",
            },
            {
                "symbol": "NVDA",
                "exit_reason": "unmatched",
                "accounting": "skipped",
            },
        ]
    )
    assert g["matched_count"] == 1
    assert g["unmatched_count"] == 2
    assert g["n_rounds"] == 3
    assert g["unmatched_share_pct"] == 66.7
    assert g["unmatched_share_severity"] == "hot"
    assert g["matched_share_pct"] == 33.3
    assert g["matched_share_severity"] == "thin"
    assert g["lean"] == (
        "vs 1 matched · thin · 33.3% · lead unmatched · 66.7%"
        " · lead size · 2× · lead size sides · unmatched 2 · matched 1"
        " · unmatched vs matched align · hot|thin"
        " · Δ wide · +33.4pp · lean vs Δ align · wide"
        " · Δ lead · unmatched"
        " · Δ lead size · 2×"
        " · Δ lead size sides · unmatched 66.7% · matched 33.3%"
    )
    assert g["vs_matched_lead"] == "lead unmatched · 66.7%"
    assert g["vs_matched_lead_name"] == "unmatched"
    assert g["vs_matched_lead_pct"] == 66.7
    assert g["vs_matched_lead_size"] == 2.0
    assert g["vs_matched_lead_size_louder"] == 2
    assert g["vs_matched_lead_size_quieter"] == 1
    assert g["vs_matched_lean"] == "unmatched vs matched align · hot|thin"
    assert g["vs_matched_lean_warn"] is False
    assert g["vs_matched_delta_pp"] == 33.4
    assert g["vs_matched_delta_severity"] == "wide"
    assert g["vs_matched_lean_vs_delta"] == "align · wide"
    assert g["vs_matched_lean_vs_delta_warn"] is True
    assert g["vs_matched_delta_lead"] == "unmatched"
    assert g["vs_matched_delta_lead_size"] == 2.0
    assert g["vs_matched_delta_lead_size_louder_pct"] == 66.7
    assert g["vs_matched_delta_lead_size_quieter_pct"] == 33.3
    assert g["lean_warn"] is True
    assert "unmatched" in g["lean_meta"]
    assert "size" in g["lean_meta"]
    assert "align" in g["lean_meta"]
    assert "Δ" in g["lean_meta"]
    assert "lead" in g["lean_meta"]
    assert g["tone"] == "warn"
    assert "lead unmatched" not in g["line"]
    assert "lead size" not in g["line"]
    assert "align" not in g["line"]
    assert "Δ wide" not in g["line"]
    assert "Δ lead" not in g["line"]


def test_postmortem_glance_unmatched_share_keeps_tiny_tenth() -> None:
    """A real tiny unmatched slice cannot print ``0%`` beside ``1/250``."""
    rows = [
        {
            "symbol": f"S{i}",
            "exit_reason": "tp",
            "held": "1d",
            "profit_loss_pct": 1.0,
        }
        for i in range(249)
    ]
    rows.append(
        {
            "symbol": "TSLA",
            "exit_reason": "unmatched",
            "accounting": "skipped",
        }
    )
    g = build_postmortem_glance(rows)
    assert g["unmatched_count"] == 1
    assert g["n_rounds"] == 250
    assert g["unmatched_share_pct"] == 0.4
    assert "quiet · 0.4%" in g["line"]
    assert "quiet · 0%" not in g["line"]


def test_postmortem_unmatched_vs_matched_lead_helpers() -> None:
    # tradermonty #700/#655: True→1 must not invent unmatched/matched leads.
    assert postmortem_unmatched_vs_matched_lead(True, 2) == ("", "", None)
    assert postmortem_unmatched_vs_matched_lead(2, True) == ("", "", None)
    assert postmortem_unmatched_vs_matched_sample_gap(True, True) == ""
    assert postmortem_unmatched_vs_matched_lead_size(
        True, 1, lead_name="unmatched"
    ) == (None, None, None)
    assert postmortem_unmatched_vs_matched_lead_size(
        2, False, lead_name="unmatched"
    ) == (None, None, None)
    bit, name, pct = postmortem_unmatched_vs_matched_lead(2, 3)
    assert bit == "lead matched · 60%"
    assert name == "matched"
    assert pct == 60
    bit, name, pct = postmortem_unmatched_vs_matched_lead(3, 2)
    assert bit == "lead unmatched · 60%"
    assert name == "unmatched"
    assert pct == 60
    bit, name, pct = postmortem_unmatched_vs_matched_lead(2, 1)
    assert bit == "lead unmatched · 66.7%"
    assert name == "unmatched"
    assert pct == 66.7
    assert postmortem_unmatched_vs_matched_lead(2, 2) == ("", "", None)
    assert postmortem_unmatched_vs_matched_lead(2, 0) == ("", "", None)
    assert postmortem_unmatched_vs_matched_sample_gap(1, 1) == (
        "unmatched/matched tied"
    )
    assert postmortem_unmatched_vs_matched_sample_gap(2, 1) == ""
    assert postmortem_unmatched_vs_matched_sample_gap(2, 0) == ""
    assert postmortem_unmatched_vs_matched_lead_size(
        2, 1, lead_name="unmatched"
    ) == (2.0, 2, 1)
    assert postmortem_unmatched_vs_matched_lead_size(
        5, 1, lead_name="matched"
    ) == (5.0, 5, 1)
    assert postmortem_unmatched_vs_matched_lead_size(
        3, 2, lead_name="unmatched"
    ) == (1.5, 3, 2)
    assert postmortem_unmatched_vs_matched_lead_size(
        2, 2, lead_name=""
    ) == (None, None, None)
    assert postmortem_unmatched_vs_matched_lead_size(
        2, 0, lead_name="unmatched"
    ) == (None, None, None)


def test_postmortem_unmatched_vs_matched_lean_helpers() -> None:
    bit, warn = postmortem_unmatched_vs_matched_lean("hot", "thin")
    assert bit == "unmatched vs matched align · hot|thin"
    assert warn is False
    bit, warn = postmortem_unmatched_vs_matched_lean("quiet", "strong")
    assert bit == "unmatched vs matched align · quiet|strong"
    assert warn is False
    bit, warn = postmortem_unmatched_vs_matched_lean("hot", "strong")
    assert bit == (
        "unmatched vs matched clash · unmatched hot · matched strong"
    )
    assert warn is True
    bit, warn = postmortem_unmatched_vs_matched_lean("hot", "")
    assert bit == (
        "unmatched vs matched clash · unmatched hot · matched ok"
    )
    assert warn is True
    bit, warn = postmortem_unmatched_vs_matched_lean("quiet", "")
    assert bit == (
        "unmatched vs matched clash · unmatched quiet · matched ok"
    )
    assert warn is False
    assert postmortem_unmatched_vs_matched_lean("", "") == ("", False)
    assert postmortem_unmatched_vs_matched_lean("ok", "ok") == ("", False)


def test_postmortem_unmatched_vs_matched_delta_helpers() -> None:
    """Wide / thin / mid + adverse hot|thin warn for unmatched vs matched Δ."""
    lean = "unmatched vs matched align · hot|thin"
    pp, sev, lvd, warn = postmortem_unmatched_vs_matched_delta(
        67, 33, lean_bit=lean
    )
    assert pp == 34
    assert sev == "wide"
    assert lvd == "align · wide"
    assert warn is True
    assert (
        postmortem_unmatched_vs_matched_delta_lead(pp, sev, lean_vs_delta=lvd)
        == "unmatched"
    )
    pp, sev, lvd, warn = postmortem_unmatched_vs_matched_delta(
        55, 45, lean_bit=lean
    )
    assert pp == 10
    assert sev == ""
    assert lvd == "clash · lean · Δ mid"
    assert warn is True
    assert (
        postmortem_unmatched_vs_matched_delta_lead(pp, sev, lean_vs_delta=lvd)
        == ""
    )
    pp, sev, lvd, warn = postmortem_unmatched_vs_matched_delta(
        52, 48, lean_bit=lean
    )
    assert pp == 4
    assert sev == "thin"
    assert lvd == "align · thin"
    assert warn is False
    assert (
        postmortem_unmatched_vs_matched_delta_lead(pp, sev, lean_vs_delta=lvd)
        == "unmatched"
    )
    calm = "unmatched vs matched align · quiet|strong"
    pp, sev, lvd, warn = postmortem_unmatched_vs_matched_delta(
        20, 80, lean_bit=calm
    )
    assert pp == -60
    assert sev == "wide"
    assert lvd == "align · wide"
    assert warn is False
    assert (
        postmortem_unmatched_vs_matched_delta_lead(pp, sev, lean_vs_delta=lvd)
        == "matched"
    )
    size, louder, quieter = postmortem_unmatched_vs_matched_delta_lead_size(
        20, 80, delta_lead="matched"
    )
    assert size == 4.0
    assert louder == 80
    assert quieter == 20
    assert postmortem_unmatched_vs_matched_delta_lead_size(
        100, 0, delta_lead="unmatched"
    ) == (None, None, None)
    assert postmortem_unmatched_vs_matched_delta_lead_size(
        67, 33, delta_lead=""
    ) == (None, None, None)
    assert postmortem_unmatched_vs_matched_delta(75, 25, lean_bit="") == (
        None,
        "",
        "",
        False,
    )
    assert postmortem_unmatched_vs_matched_delta(
        None, 25, lean_bit=lean
    ) == (None, "", "", False)
    assert (
        postmortem_unmatched_vs_matched_delta_lead(
            0, "thin", lean_vs_delta="align · thin"
        )
        == ""
    )
    # tradermonty #700/#655: True→1pp / 1× must not invent unmatched/matched Δ.
    assert postmortem_unmatched_vs_matched_delta(True, 75, lean_bit=lean) == (
        None,
        "",
        "",
        False,
    )
    assert postmortem_unmatched_vs_matched_delta(25, False, lean_bit=lean) == (
        None,
        "",
        "",
        False,
    )
    # Refuse bool lean — str(True) must not unlock Δ after lean never spoke.
    assert postmortem_unmatched_vs_matched_delta(
        75, 25, lean_bit=True  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert postmortem_unmatched_vs_matched_delta(
        75, 25, lean_bit=False  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert (
        postmortem_unmatched_vs_matched_delta_lead(
            True, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert postmortem_unmatched_vs_matched_delta_lead_size(
        True, 75, delta_lead="matched"
    ) == (None, None, None)
    assert postmortem_unmatched_vs_matched_delta_lead_size(
        25, False, delta_lead="matched"
    ) == (None, None, None)


def test_postmortem_unmatched_lean_meta() -> None:
    assert postmortem_unmatched_lean_meta("") == "quiet"
    quiet = postmortem_unmatched_lean_meta(
        "vs 5 matched · strong · 83.3% · lead matched · 83.3%"
        " · lead size · 5× · lead size sides · matched 5 · unmatched 1"
        " · unmatched vs matched align · quiet|strong"
        " · Δ wide · -66.6pp · lean vs Δ align · wide"
        " · Δ lead · matched"
        " · Δ lead size · 4.99×"
        " · Δ lead size sides · matched 83.3% · unmatched 16.7%"
    )
    assert quiet.startswith("quiet")
    assert "vs matched" in quiet
    assert "matched" in quiet
    assert "size" in quiet
    assert "align" in quiet
    assert "Δ" in quiet
    assert "lead" in quiet
    warn = postmortem_unmatched_lean_meta(
        "vs 0 matched · thin · 0%"
        " · unmatched vs matched align · hot|thin"
        " · Δ wide · +100pp · lean vs Δ align · wide"
        " · Δ lead · unmatched",
        warn=True,
    )
    assert warn.startswith("warn")
    assert "vs matched" in warn
    assert "lead" in warn
    tied = postmortem_unmatched_lean_meta(
        "vs 1 matched · 50% · unmatched/matched tied"
        " · unmatched vs matched clash · unmatched hot · matched ok"
    )
    assert "tied" in tied
    assert "clash" in tied


NOW = datetime(2026, 12, 21, 16, 50, tzinfo=timezone.utc)


def _write_eth_then_btc_rounds(root) -> None:
    rows = [
        {
            "type": "BUY",
            "timestamp": "2026-12-10 12:00:00",
            "symbol": "ETH-USD",
            "quantity": 1,
            "price": 100,
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-16 15:04:54",
            "symbol": "ETH-USD",
            "quantity": 1,
            "price": 90,
            "exit_reason": "sl",
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-17 12:00:00",
            "symbol": "BTC-USD",
            "quantity": 1,
            "price": 100,
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-19 01:08:18",
            "symbol": "BTC-USD",
            "quantity": 1,
            "price": 105,
            "exit_reason": "rotation",
        },
    ]
    (root / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )


def test_scan_log_postmortem_uses_that_scan_clock_not_live_last_exit(tmp_path) -> None:
    """A 16 Dec archive must not inherit a later 19 Dec BTC rotation."""
    _write_eth_then_btc_rounds(tmp_path)
    live = build_postmortem_glance(
        [
            {
                "symbol": "BTC-USD",
                "exit_reason": "rotation",
                "held": "2.1d",
                "profit_loss_pct": 5.0,
            }
        ]
    )
    day = build_scan_log_postmortem_glance(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
    )
    assert "BTC-USD" in str(live.get("line") or "")
    assert day["ready"] is True
    assert "ETH-USD" in str(day.get("line") or "")
    assert "BTC-USD" not in str(day.get("line") or "")
    assert "sl" in str(day.get("line") or "")
    assert "sold 2026-12-16" in str(day.get("line") or "")
    assert "sold 2026-12-19" not in str(day.get("line") or "")
    later = build_scan_log_postmortem_glance(
        tmp_path,
        "2026-12-19",
        scan_time="2026-12-19T23:43:35Z",
        live_glance=live,
        now=datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc),
    )
    assert "BTC-USD" in str(later.get("line") or "")
    assert "sold 2026-12-19" in str(later.get("line") or "")
    assert "NY 2026-12-18" in str(later.get("line") or "")


def test_scan_log_postmortem_keeps_live_glance_on_today(tmp_path) -> None:
    live = {
        "ready": True,
        "tone": "up",
        "line": "Last exit · BTC-USD · rotation · held 2.1d · sold 2026-12-19 · +5.0% · 12 closed",
        "symbol": "BTC-USD",
    }
    got = build_scan_log_postmortem_glance(
        tmp_path,
        "2026-12-21",
        scan_time="2026-12-21T15:45:51Z",
        live_glance=live,
        now=NOW,
    )
    assert got["line"] == live["line"]
    assert got["tone"] == "up"


def test_scan_log_postmortem_missing_clock_does_not_invent_live_exit(tmp_path) -> None:
    live = build_postmortem_glance(
        [
            {
                "symbol": "BTC-USD",
                "exit_reason": "rotation",
                "held": "2.1d",
                "profit_loss_pct": 5.0,
            }
        ]
    )
    got = build_scan_log_postmortem_glance(
        tmp_path,
        "2026-12-16",
        scan_time=None,
        body="no generated stamp",
        live_glance=live,
        now=NOW,
    )
    assert got["ready"] is True
    assert "missing" in str(got.get("line") or "")
    assert "BTC-USD" not in str(got.get("line") or "")
    missing_day = build_scan_log_postmortem_glance(
        tmp_path,
        True,
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
    )
    assert "missing" in str(missing_day.get("line") or "")
    assert "BTC-USD" not in str(missing_day.get("line") or "")
