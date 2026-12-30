"""Offline tests for ATR / R:R display helpers."""

import pytest

from stock_checker.atr_risk import (
    ascii_scan_doc_stop_signs,
    ascii_stop_risk_sign,
    atr_vol_coverage,
    average_true_range,
    displayed_scan_last,
    format_atr_risk_pct,
    heal_atr_risk_pct,
    heal_atr_stop_thousands,
    heal_listed_fund_missing_range_note,
    heal_listed_fund_missing_range_text,
    heal_scan_report_atr_risk_pct,
    speak_inside_live_stop,
    speak_designed_rr,
    speak_held_live_rr,
    speak_held_live_rr_in_text,
    speak_live_tp_rr,
    speak_research_atr_target,
    speak_research_rr_from_risk,
    note_from_day_range,
    note_from_ohlc_rows,
    risk_note_has_vol,
    risk_reward_note,
)


def test_average_true_range_simple():
    # Flat then one wide bar
    highs = [10.0] * 15 + [12.0]
    lows = [9.0] * 15 + [8.0]
    closes = [9.5] * 15 + [11.0]
    atr = average_true_range(highs, lows, closes, period=14)
    assert atr is not None
    assert atr > 0


def test_average_true_range_wilder_matches_indicators():
    """Screener ATR delegates to TechnicalIndicators Wilder RMA (xang1234 #749)."""
    from stock_checker.technical_indicators import TechnicalIndicators

    n = 30
    highs = [10.5] * n
    lows = [9.5] * n
    closes = [10.0] * n
    highs[3] = 18.0
    closes[3] = 14.0
    desk = average_true_range(highs, lows, closes, period=14)
    core = TechnicalIndicators.calculate_atr(highs, lows, closes, period=14)
    assert desk is not None and core is not None
    assert desk == pytest.approx(core, rel=1e-12)


def test_average_true_range_inverted_ohlc_unavailable():
    """Screener ATR must not invent stops from high < low bars."""
    highs = [10.0] * 15 + [12.0]
    lows = [9.0] * 15 + [8.0]
    closes = [9.5] * 15 + [11.0]
    highs[5], lows[5] = 8.0, 10.0
    assert average_true_range(highs, lows, closes, period=14) is None


def test_average_true_range_close_outside_range_unavailable():
    highs = [10.0] * 15 + [12.0]
    lows = [9.0] * 15 + [8.0]
    closes = [9.5] * 15 + [11.0]
    closes[3] = 10.5  # above high
    assert average_true_range(highs, lows, closes, period=14) is None


def test_average_true_range_refuses_bool_before_float():
    """tradermonty #655/#798: True→1.0 must not invent Screener ATR."""
    highs = [10.0] * 15 + [12.0]
    lows = [9.0] * 15 + [8.0]
    closes = [9.5] * 15 + [11.0]
    highs[4] = True
    assert average_true_range(highs, lows, closes, period=14) is None


def test_risk_reward_refuses_bool_entry_and_atr():
    """Bool entry/ATR/swing must speak risk n/a — never invent €1 stops."""
    bad_entry = risk_reward_note(entry=True, atr=2.0)  # type: ignore[arg-type]
    assert bad_entry["stop"] is None
    assert str(bad_entry["summary"]).startswith("risk n/a")

    bad_atr = risk_reward_note(entry=100.0, atr=True)  # type: ignore[arg-type]
    assert bad_atr["stop"] is None
    assert str(bad_atr["summary"]).startswith("risk n/a")

    bad_swing = risk_reward_note(entry=100.0, atr=None, swing_low=True)  # type: ignore[arg-type]
    assert bad_swing["stop"] is None


def test_risk_reward_prefer_higher_stop():
    note = risk_reward_note(entry=100.0, atr=2.0, swing_low=90.0, atr_mult=2.0)
    # ATR stop = 96; swing stop = 88.2 → prefer ATR (higher)
    assert note["stop_type"] == "atr"
    assert note["stop"] == 96.0
    assert note["rr_ok"] is True
    assert note["rr"] is not None and note["rr"] >= 2.0


def test_risk_reward_uses_reported_cent_stop():
    """tradermonty #813: −risk% from rounded €stop, not raw atr×mult."""
    # entry 5 · atr 0.024 · mult 1.5 → raw 4.964 → report 4.96 · risk 0.04
    note = risk_reward_note(entry=5.0, atr=0.024, atr_mult=1.5)
    assert note["stop_type"] == "atr"
    assert note["stop"] == 4.96
    assert note["risk_pct"] == pytest.approx(0.8, rel=1e-9)
    assert "€4.96" in str(note["summary"])
    assert "(-0.80%)" in str(note["summary"])
    assert "research tgt +20%" in str(note["summary"])
    assert "research R:R " in str(note["summary"])
    assert " · tgt +20%" not in str(note["summary"])
    assert " · R:R " not in str(note["summary"])
    assert "−0.80%" not in str(note["summary"])
    assert "−0.8%" not in str(note["summary"])


def test_risk_reward_stop_keeps_scan_last_thousands():
    """Live ETH last ``€1,594.50`` cannot sit beside stop ``€1518.02``."""
    note = risk_reward_note(entry=1594.50, atr=38.24, atr_mult=2.0)
    assert note["stop"] == 1518.02
    assert "stop atr €1,518.02" in str(note["summary"])
    assert "€1518.02" not in str(note["summary"])

    btc = risk_reward_note(entry=49845.79, atr=1284.015, atr_mult=2.0)
    assert "€47," in str(btc["summary"])
    leftover = str(btc["summary"]).replace("€47,", "€")
    assert "€47277" not in leftover


def test_risk_reward_stop_pct_keeps_from_high_two_decimals():
    """Live DIS from-high ``-0.27%`` cannot sit beside stop ``−2.0%``."""
    note = risk_reward_note(entry=136.27, atr=1.385, atr_mult=2.0)
    assert note["stop"] == 133.50
    assert note["risk_pct"] == pytest.approx(2.0327291406766053, rel=1e-9)
    assert "(-2.03%)" in str(note["summary"])
    assert "−2.03%" not in str(note["summary"])
    assert "−2.0%" not in str(note["summary"])


def test_format_atr_risk_pct_refuses_bool_and_keeps_tiny():
    assert format_atr_risk_pct(True) is None
    assert format_atr_risk_pct(None) is None
    assert format_atr_risk_pct(2.0327291406766053) == "2.03%"
    assert format_atr_risk_pct(0.0) == "0.00%"
    assert format_atr_risk_pct(0.004) == "0.004%"


def test_heal_atr_risk_pct_rewrites_archived_one_decimal():
    archived = "STRONG breakout, -0.27% from 52w high · stop atr €133.50 (−2.0%)"
    got = heal_atr_risk_pct(archived, entry=136.27, risk_pct=2.0327291406766053)
    assert "(-2.03%)" in got
    assert "−2.03%" not in got
    assert "−2.0%" not in got
    assert heal_atr_risk_pct(got, entry=136.27, risk_pct=2.0327291406766053) == got
    recomputed = heal_atr_risk_pct(
        "stop atr €1,504.27 (−6.5%) · tgt +20% · R:R 3.1 (ok)",
        entry=1609.16,
    )
    assert "(-6.52%)" in recomputed
    assert "research tgt +20%" in recomputed
    assert "research R:R 3.1" in recomputed
    assert " · tgt +20%" not in recomputed
    assert " · R:R " not in recomputed
    assert "−6.52%" not in recomputed
    assert "−6.5%" not in recomputed
    already = heal_atr_risk_pct(
        "stop atr €133.50 (−2.03%) · tgt +20% · R:R 3.1 (ok)",
        entry=136.27,
        risk_pct=2.0327291406766053,
    )
    assert "(-2.03%)" in already
    assert "research tgt +20%" in already
    assert "research R:R 9.8" in already
    assert "research R:R 3.1" not in already
    assert "vs live TP +8% R:R 3.9 (ok)" in already
    assert "inside live SL -5%" in already
    assert "−2.03%" not in already
    assert heal_atr_risk_pct("risk n/a (stop ≥ entry)") == "risk n/a (stop ≥ entry)"
    wide = heal_atr_risk_pct(
        "stop atr €1,504.27 (-6.52%) · research tgt +20% · research R:R 3.1 (ok)",
        symbol="AAPL",
        risk_pct=6.52,
    )
    assert "inside live SL" not in wide
    assert wide.endswith("wider than live SL -5%")
    assert heal_atr_risk_pct(wide, symbol="AAPL", risk_pct=6.52) == wide
    crypto = heal_atr_risk_pct(
        "stop atr €1,474.99 (-6.52%) · tgt +20% · R:R 3.1 (ok)",
        symbol="ETH-USD",
        risk_pct=6.52,
    )
    assert "vs live TP +10% R:R 1.5 (thin)" in crypto
    assert " · RR 1 · " in crypto
    assert crypto.endswith("inside live SL -10%")
    assert heal_atr_risk_pct(crypto, symbol="ETH-USD", risk_pct=6.52) == crypto


def test_speak_inside_live_stop_names_tight_research_stops():
    """Live SL -5% cannot sit beside a -0.16% fund stop stamped (ok)."""
    fund = (
        "stop atr €371.56 (-0.16%) · research tgt +20% · research R:R 124.1 (ok)"
    )
    got = speak_inside_live_stop(fund, symbol="XAD6.DE", risk_pct=0.16)
    assert got.endswith("inside live SL -5%")
    assert speak_inside_live_stop(got, symbol="XAD6.DE", risk_pct=0.16) == got
    assert "inside live SL" not in speak_inside_live_stop(
        "stop atr €90.00 (-10.00%) · research tgt +20% · research R:R 2.0 (ok)",
        symbol="AAPL",
        risk_pct=10.0,
    )
    swing = (
        "stop swing €144.91 (-5.65%) · research tgt +20% · research R:R 3.5 (ok)"
    )
    wider = speak_inside_live_stop(swing, symbol="CSCO", risk_pct=5.65)
    assert wider.endswith("wider than live SL -5%")
    assert speak_inside_live_stop(wider, symbol="CSCO", risk_pct=5.65) == wider
    equal = speak_inside_live_stop(
        "stop atr €95.00 (-5.00%) · research tgt +20% · research R:R 4.0 (ok)",
        symbol="AAPL",
        risk_pct=5.0,
    )
    assert "inside live SL" not in equal
    assert "wider than live SL" not in equal
    crypto_wide = speak_inside_live_stop(
        "stop atr €40,000.00 (-12.00%) · research tgt +20% · research R:R 1.7 (thin)",
        symbol="BTC-USD",
        risk_pct=12.0,
    )
    assert crypto_wide.endswith("wider than live SL -10%")
    bool_got = speak_inside_live_stop(
        fund, symbol="XAD6.DE", risk_pct=True  # type: ignore[arg-type]
    )
    assert "inside live SL -5%" in bool_got
    assert "(-1" not in bool_got
    generated = risk_reward_note(
        entry=372.16, atr=0.30, live_sl_pct=5.0
    )
    assert "vs live TP +8% R:R" in str(generated["summary"])
    assert "inside live SL -5%" in str(generated["summary"])
    assert "designed RR 1.6" in str(generated["summary"])
    wide = risk_reward_note(entry=100.0, atr=4.0, live_sl_pct=5.0)
    assert "inside live SL" not in str(wide["summary"])
    assert "vs live TP +8% R:R 1.0 (thin)" in str(wide["summary"])
    assert "designed RR 1.6" in str(wide["summary"])
    assert "wider than live SL -5%" in str(wide["summary"])


def test_speak_live_tp_rr_names_research_ok_vs_live_thin():
    """Live TP +10% cannot sit beside research R:R 3.1 (ok) on a -6.52% stop."""
    crypto = (
        "stop atr €1,474.99 (-6.52%) · research tgt +20% · research R:R 3.1 (ok)"
    )
    got = speak_live_tp_rr(crypto, symbol="ETH-USD", risk_pct=6.52)
    assert got.endswith("vs live TP +10% R:R 1.5 (thin)")
    assert speak_live_tp_rr(got, symbol="ETH-USD", risk_pct=6.52) == got
    stock = (
        "stop swing €33.47 (-3.18%) · research tgt +20% · research R:R 6.3 (ok)"
        " · inside live SL -5%"
    )
    spoken = speak_live_tp_rr(stock, symbol="CSCO", risk_pct=3.18)
    assert "vs live TP +8% R:R 2.5 (ok) · inside live SL -5%" in spoken
    assert speak_live_tp_rr(spoken, symbol="CSCO", risk_pct=3.18) == spoken
    assert speak_live_tp_rr("risk n/a") == "risk n/a"
    assert speak_live_tp_rr(
        crypto, symbol="ETH-USD", risk_pct=True  # type: ignore[arg-type]
    ).endswith("vs live TP +10% R:R 1.5 (thin)")


def test_speak_research_atr_target_matches_live_tp_glance():
    """Live TP +8% / designed RR 1.6 cannot sit beside unlabeled ATR prints."""
    archived = "stop atr €742.92 (-0.90%) · tgt +20% · R:R 22.3 (ok)"
    got = speak_research_atr_target(archived)
    assert got == (
        "stop atr €742.92 (-0.90%) · research tgt +20% · research R:R 22.3 (ok)"
    )
    assert speak_research_atr_target(got) == got
    assert speak_research_atr_target(
        "stop atr €742.92 (-0.90%) · research tgt +20% · R:R 22.3 (ok)"
    ) == got
    assert speak_research_atr_target("designed RR 1.6") == "designed RR 1.6"
    live_tp = (
        "stop atr €1,474.99 (-6.52%) · research tgt +20% · "
        "research R:R 3.1 (ok) · vs live TP +10% R:R 1.5 (thin)"
    )
    assert speak_research_atr_target(live_tp) == live_tp
    assert speak_research_atr_target("risk n/a") == "risk n/a"
    assert speak_research_atr_target(None) == ""


def test_speak_designed_rr_names_paper_ratio_beside_live_tp():
    """Glance designed RR 1.6 cannot sit beside vs live TP R:R 5.8 (ok)."""
    stock = (
        "stop atr €716.62 (-1.37%) · research tgt +20% · "
        "research R:R 14.6 (ok) · vs live TP +8% R:R 5.8 (ok) · "
        "inside live SL -5%"
    )
    got = speak_designed_rr(stock, symbol="DIS")
    assert (
        "vs live TP +8% R:R 5.8 (ok) · designed RR 1.6 · inside live SL -5%"
        in got
    )
    assert speak_designed_rr(got, symbol="DIS") == got
    crypto = (
        "stop atr €1,435.44 (-6.99%) · research tgt +20% · "
        "research R:R 2.9 (ok) · vs live TP +10% R:R 1.4 (thin) · "
        "inside live SL -10%"
    )
    spoken = speak_designed_rr(crypto, symbol="BTC-USD")
    assert (
        "vs live TP +10% R:R 1.4 (thin) · RR 1 · inside live SL -10%"
        in spoken
    )
    assert speak_designed_rr(spoken, symbol="BTC-USD") == spoken
    assert speak_designed_rr("risk n/a") == "risk n/a"
    assert speak_designed_rr(
        "stop atr €716.62 (-1.37%) · research tgt +20% · research R:R 14.6 (ok)"
    ) == (
        "stop atr €716.62 (-1.37%) · research tgt +20% · research R:R 14.6 (ok)"
    )
    generated = risk_reward_note(
        entry=100.0, atr=2.0, live_sl_pct=10.0, live_tp_pct=10.0
    )
    assert " · RR 1" in str(generated["summary"])


def test_speak_held_live_rr_names_book_band_beside_research_ok():
    """Book RR thin cannot sit beside Screener research R:R (ok) on a held name."""
    held = (
        "stop atr €742.92 (-0.84%) · research tgt +20% · "
        "research R:R 23.8 (ok) · vs live TP +8% R:R 9.5 (ok) · "
        "designed RR 1.6 · inside live SL -5%"
    )
    got = speak_held_live_rr(held, "thin")
    assert got.endswith(" · live RR thin")
    assert speak_held_live_rr(got, "thin") == got
    assert speak_held_live_rr(held, "ok").endswith(" · live RR ok")
    assert speak_held_live_rr(held, "hit").endswith(" · live RR hit")
    assert speak_held_live_rr(held, None) == held
    assert speak_held_live_rr(held, "") == held
    assert speak_held_live_rr(held, "wide") == held
    assert speak_held_live_rr("risk n/a", "thin") == "risk n/a"
    text = (
        "1 SXR8.DE etf fund 28.4 €751.32 " + held + "\n"
        "2 SPY etf fund 28.0 €735.97 " + held + "\n"
        "3 MSFT " + held + "\n"
    )
    spoken = speak_held_live_rr_in_text(text, {"SXR8.DE": "thin", "SPY": "ok"})
    lines = spoken.splitlines()
    assert lines[0].endswith(" · live RR thin")
    assert lines[1].endswith(" · live RR ok")
    assert "live RR" not in lines[2]
    assert speak_held_live_rr_in_text(text, {}) == text
    from datetime import datetime, timezone

    from openbb_backend.desk import speak_today_scan_log_live_rr

    now = datetime(2026, 12, 30, 6, 0, tzinfo=timezone.utc)
    holdings = [
        {
            "symbol": "SXR8.DE",
            "marked": True,
            "unrealized_pct": 3.45,
            "kind": "stock",
        }
    ]
    funds = [{"symbol": "SXR8.DE", "risk_note": held}]
    spoken, rows = speak_today_scan_log_live_rr(
        "2026-12-30", text, funds, holdings, now=now
    )
    assert spoken.splitlines()[0].endswith(" · live RR thin")
    assert str(rows[0]["risk_note"]).endswith(" · live RR thin")
    silent, old_rows = speak_today_scan_log_live_rr(
        "2026-12-29", text, funds, holdings, now=now
    )
    assert silent == text
    assert old_rows[0]["risk_note"] == held
    unmarked, unmarked_rows = speak_today_scan_log_live_rr(
        "2026-12-30",
        text,
        funds,
        [{**holdings[0], "marked": False}],
        now=now,
    )
    assert unmarked == text
    assert unmarked_rows[0]["risk_note"] == held


def test_heal_listed_fund_missing_range_note_rewrites_archived_lie():
    """Older fund scans stamped stop ≥ entry when the day tape was missing."""
    lie = "risk n/a (stop ≥ entry)"
    assert heal_listed_fund_missing_range_note(lie) == "risk n/a"
    assert heal_listed_fund_missing_range_note(lie, {"symbol": "SXR8.DE"}) == "risk n/a"
    kept = {
        "symbol": "SXR8.DE",
        "day_high": 751.0,
        "day_low": 748.0,
    }
    assert heal_listed_fund_missing_range_note(lie, kept) == lie
    assert heal_listed_fund_missing_range_note("risk n/a") == "risk n/a"
    why = "US equity fund · +0.70% 24h · -1.67% from 52w high · " + lie
    assert heal_listed_fund_missing_range_text(why).endswith("· risk n/a")
    assert "stop ≥ entry" not in heal_listed_fund_missing_range_text(why)
    assert heal_listed_fund_missing_range_text(why, kept) == why


def test_heal_atr_risk_pct_uses_displayed_cent_last():
    """SLV ``€37.59`` / ``€36.81`` cannot sit beside unrounded ``(-2.06%)``."""
    assert displayed_scan_last(37.585) == 37.59
    assert displayed_scan_last(True) is None
    archived = (
        "stop swing €36.81 (-2.06%) · research tgt +20% · research R:R 9.7 (ok)"
    )
    got = heal_atr_risk_pct(
        archived,
        entry=37.585,
        risk_pct=2.061992816283088,
        symbol="SLV",
    )
    assert "(-2.08%)" in got
    assert "(-2.06%)" not in got
    assert "research R:R 9.6 (ok)" in got
    assert "research R:R 9.7" not in got
    assert "vs live TP +8% R:R 3.9 (ok)" in got
    assert got.endswith("inside live SL -5%")
    assert (
        heal_atr_risk_pct(
            got,
            entry=37.585,
            risk_pct=2.061992816283088,
            symbol="SLV",
        )
        == got
    )
    report = heal_scan_report_atr_risk_pct(
        "SLV        silver           €     37.59     -0.36%    -65.78%     "
        "26.6  stop swing €36.81 (-2.06%) · research tgt +20% · "
        "research R:R 9.7 (ok)\n"
    )
    assert "(-2.08%)" in report
    assert "research R:R 9.6 (ok)" in report
    generated = risk_reward_note(
        entry=37.585, atr=None, swing_low=37.56122448979592
    )
    assert generated["stop"] == 36.81
    assert generated["risk_pct"] == pytest.approx(
        (37.59 - 36.81) / 37.59 * 100.0
    )
    assert generated["rr"] == pytest.approx(20.0 / generated["risk_pct"])
    assert "(-2.08%)" in str(generated["summary"])
    assert "research R:R 9.6" in str(generated["summary"])
    assert speak_research_rr_from_risk(archived, 2.075019952114927).endswith(
        "research R:R 9.6 (ok)"
    )


def test_heal_scan_report_atr_risk_pct_from_line_last():
    old = (
        "2      DIS          stock      breakout         39.7  €    136.27  "
        "STRONG breakout, -0.27% from 52w high · stop atr €133.50 (−2.0%)\n"
    )
    got = heal_scan_report_atr_risk_pct(old)
    assert "(-2.03%)" in got
    assert "−2.03%" not in got
    assert "−2.0%" not in got


def test_ascii_stop_risk_sign_matches_from_high():
    """Live from-high ``-4.12%`` cannot sit beside stop ``−2.95%``."""
    archived = "MMM · -4.12% from high · stop atr €183.22 (−2.95%)"
    got = ascii_stop_risk_sign(archived)
    assert "(-2.95%)" in got
    assert "−2.95%" not in got
    assert ascii_stop_risk_sign(got) == got
    assert ascii_stop_risk_sign("risk n/a (stop ≥ entry)") == (
        "risk n/a (stop ≥ entry)"
    )
    doc = ascii_scan_doc_stop_signs(
        {
            "recommendations": [
                {
                    "symbol": "ETH-USD",
                    "reasoning": "stop atr €1,474.99 (−6.52%)",
                    "risk_note": "stop atr €1,474.99 (−6.52%)",
                }
            ]
        }
    )
    rec = doc["recommendations"][0]
    assert rec["reasoning"] == "stop atr €1,474.99 (-6.52%)"
    assert rec["risk_note"] == "stop atr €1,474.99 (-6.52%)"


def test_heal_atr_stop_thousands_rewrites_archived_ungrouped_euros():
    archived = "stop atr €47277.76 (−5.2%) · tgt +20% · R:R 3.9 (ok)"
    got = heal_atr_stop_thousands(archived)
    assert got == "stop atr €47,277.76 (−5.2%) · tgt +20% · R:R 3.9 (ok)"
    assert heal_atr_stop_thousands(got) == got
    assert heal_atr_stop_thousands("stop atr €469.40 (−2.7%)") == (
        "stop atr €469.40 (−2.7%)"
    )
    assert heal_atr_stop_thousands(None) == ""
    assert heal_atr_stop_thousands("") == ""


def test_note_from_day_range_and_ohlc():
    day = note_from_day_range(entry=50.0, day_high=52.0, day_low=48.0)
    assert day["stop"] is not None
    assert "stop" in day["summary"]

    rows = [
        {"high": 11, "low": 9, "close": 10},
        {"high": 12, "low": 9.5, "close": 11},
    ] + [{"high": 12, "low": 10, "close": 11}] * 14
    ohlc = note_from_ohlc_rows(rows, entry=11.0)
    assert ohlc["entry"] == 11.0


def test_note_from_day_range_entry_outside_range_unavailable():
    """Day-range ATR proxy must not invent vol when entry is outside OHLC."""
    bad = note_from_day_range(entry=60.0, day_high=52.0, day_low=48.0)
    assert bad["stop"] is None
    assert bad["summary"] == "risk n/a"
    assert "stop ≥ entry" not in str(bad["summary"])


def test_note_from_ohlc_rows_refuses_bad_bar_without_compress():
    """Do not drop inverted/out-of-range bars into a shorter ATR window."""
    rows = [{"high": 11, "low": 9, "close": 10}] * 16
    rows[4] = {"high": 8, "low": 10, "close": 9}  # inverted
    note = note_from_ohlc_rows(rows, entry=10.0)
    assert note["stop"] is None
    assert str(note["summary"]).startswith("risk n/a")


def test_note_from_ohlc_rows_refuses_bool_bar_and_entry():
    """Bool OHLC/entry must not invent a Wilder ATR R:R note."""
    rows = [{"high": 11, "low": 9, "close": 10}] * 16
    rows[2] = {"high": True, "low": 9, "close": 10}
    assert str(note_from_ohlc_rows(rows, entry=10.0)["summary"]).startswith("risk n/a")

    clean = [{"high": 11, "low": 9, "close": 10}] * 16
    assert str(note_from_ohlc_rows(clean, entry=True)["summary"]).startswith("risk n/a")  # type: ignore[arg-type]


def test_note_from_day_range_refuses_bool_marks():
    bad = note_from_day_range(entry=True, day_high=52.0, day_low=48.0)  # type: ignore[arg-type]
    assert bad["stop"] is None
    bad_hi = note_from_day_range(entry=50.0, day_high=True, day_low=48.0)  # type: ignore[arg-type]
    assert bad_hi["stop"] is None


def test_missing_atr_is_risk_na_not_stop_at_entry():
    """A missing day range is not a computed stop sitting at entry."""
    missing = risk_reward_note(entry=100.0, atr=None, swing_low=None)
    assert missing["stop"] is None
    assert missing["summary"] == "risk n/a"
    assert "stop ≥ entry" not in str(missing["summary"])

    no_range = note_from_day_range(entry=749.64)
    assert no_range["summary"] == "risk n/a"

    day = note_from_day_range(entry=100.0, day_high=101.0, day_low=99.0)
    assert str(day["summary"]).startswith("stop ")
    assert "risk n/a" not in str(day["summary"])


def test_computed_stop_at_entry_still_speaks_stop_ge_entry():
    """A rounded stop that lands on entry stays the genuine n/a print."""
    note = risk_reward_note(entry=100.0, atr=0.001)
    assert note["stop"] is None
    assert note["summary"] == "risk n/a (stop ≥ entry)"


def test_risk_note_has_vol_and_coverage():
    assert risk_note_has_vol("stop atr €100.00 (−4.8%) · tgt +20%") is True
    assert risk_note_has_vol("risk n/a") is False
    assert risk_note_has_vol("risk n/a (stop ≥ entry)") is False
    assert risk_note_has_vol("") is False
    assert risk_note_has_vol(None) is False

    cov = atr_vol_coverage(
        [
            {"risk_note": "stop atr €10 (−5%) · tgt +20% · R:R 4.0 (ok)"},
            {"risk_note": "risk n/a"},
            {"risk_note": ""},
            {"symbol": "SKIP"},  # no risk_note / summary → ignore
        ]
    )
    assert cov["total"] == 3
    assert cov["with_vol"] == 1
    assert cov["missing"] == 2
    assert cov["coverage_pct"] == round(100.0 / 3, 1)
    assert atr_vol_coverage(None)["total"] == 0
    assert atr_vol_coverage([])["coverage_pct"] is None
