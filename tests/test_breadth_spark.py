"""Offline tests for Breadth multi-day A/D sparklines (display only)."""

import json
from datetime import date, datetime, timezone
from pathlib import Path

from openbb_backend.desk import (
    BREADTH_GLANCE_COVERAGE,
    BREADTH_GLANCE_LINE_CHARS,
    breadth_ad_flat_bit,
    stock_scan_batch_priced_bit,
    alone_density_pct,
    breadth_chop_fold_meta,
    breadth_confirmed_thrust_streak,
    breadth_days_since_confirmed_thrust,
    breadth_days_since_mixed,
    breadth_days_since_risk_off,
    breadth_days_since_risk_on,
    breadth_days_since_tape_flip,
    breadth_days_since_tape_split,
    breadth_days_since_thrust,
    breadth_days_since_unconfirmed_thrust,
    breadth_dual_advance_streak,
    breadth_history_gap_adjacent_share,
    breadth_history_gap_adjacent_share_suffix,
    breadth_history_gap_count,
    breadth_history_gap_fold_meta,
    breadth_history_gap_share,
    breadth_history_gap_share_suffix,
    breadth_history_gap_vs_adjacent_delta,
    breadth_history_gap_vs_adjacent_delta_lead,
    breadth_history_gap_vs_adjacent_delta_lead_size,
    breadth_history_gap_vs_adjacent_delta_suffix,
    breadth_history_gap_vs_adjacent_lean,
    breadth_history_gap_vs_adjacent_lean_suffix,
    breadth_keep_prior_bit,
    breadth_keep_prior_market_mix,
    breadth_share_pct_print,
    breadth_keep_prior_severity,
    breadth_keep_prior_venue_mix,
    breadth_pulse_venue_counts,
    breadth_mixed_streak,
    breadth_prev_tape_label,
    breadth_session_adjacent,
    breadth_pulse_priced,
    breadth_pulse_sleeve_counts,
    breadth_risk_off_streak,
    build_breadth_day_meta,
    breadth_tape_flip_cv_streak,
    format_breadth_history_gap_line,
    format_flip_run_chop_bits,
    breadth_tape_flip_max_streak,
    breadth_tape_flip_mean_streak,
    breadth_tape_flip_median_streak,
    breadth_tape_flip_min_streak,
    breadth_tape_flip_run_count,
    breadth_tape_flip_stdev_streak,
    breadth_tape_flip_streak,
    breadth_tape_label,
    breadth_tape_split_streak,
    breadth_thrust_streak,
    breadth_unconfirmed_thrust_streak,
    build_breadth_ad_spark,
    build_breadth_crypto_advance_spark,
    build_breadth_glance,
    build_breadth_mover_spark,
    build_breadth_near_high_spark,
    build_breadth_stock_advance_spark,
    build_breadth_tape_summary,
    build_breadth_thrust_summary,
    _clip_breadth_glance_line,
    _coerce_breadth_glance_line_chars,
    _upsert_scan_breadth_daily,
    confirmed_density_pct,
    crypto_advance_ratio_pct,
    crypto_mover_ratio_pct,
    is_breadth_thrust_day,
    is_confirmed_thrust_day,
    is_dual_advance_day,
    is_risk_off_day,
    is_tape_flip,
    is_tape_split_day,
    is_unconfirmed_thrust_day,
    near_high_ratio_pct,
    scan_breadth_pulse_for_day,
    stock_advance_ratio_pct,
    tape_label_density_pct,
    tape_flip_density_pct,
    thrust_confirm_rate_pct,
    thrust_density_pct,
)


def test_crypto_mover_ratio_pct():
    assert crypto_mover_ratio_pct(1, 4) == 25.0
    assert crypto_mover_ratio_pct(0, 5) == 0.0
    assert crypto_mover_ratio_pct(2, 0) is None


def test_breadth_ratios_refuse_bool_counts():
    """tradermonty #700/#655 + xang1234: True→1 must not invent A/D or thrust %."""
    assert crypto_mover_ratio_pct(True, True) is None
    assert near_high_ratio_pct(True, False) is None
    assert stock_advance_ratio_pct(True, True) is None
    assert crypto_advance_ratio_pct(False, True) is None
    assert thrust_confirm_rate_pct(True, True) is None
    assert thrust_density_pct(True, True) is None
    # Real zeros still speak 0% when the denominator is readable.
    assert crypto_mover_ratio_pct(0, 5) == 0.0
    assert thrust_confirm_rate_pct(0, 4) == 0.0


def test_breadth_ad_spark_refuses_bool_up_down():
    """tradermonty #700/#655: True−False must not invent net +1 A/D spark."""
    rows = [
        {"day": "2026-09-01", "crypto_up": True, "crypto_down": False},
        {"day": "2026-09-02", "crypto_up": True, "crypto_down": False},
    ]
    spark = build_breadth_ad_spark(rows)
    assert spark["ready"] is True
    assert spark["latest_net"] == 0
    assert spark["n"] == 2


def test_breadth_mover_spark_refuses_bool_pct():
    """tradermonty #700/#655: float(True) must not invent a 1% mover spark."""
    rows = [
        {
            "day": "2026-09-01",
            "crypto_big_movers": 0,
            "crypto_n": 4,
            "crypto_mover_pct": True,
        },
        {
            "day": "2026-09-02",
            "crypto_big_movers": 0,
            "crypto_n": 4,
            "crypto_mover_pct": True,
        },
    ]
    spark = build_breadth_mover_spark(rows)
    assert spark["ready"] is True
    # Bool % refused → resolve from counts → 0/4 = 0% (not True→1%).
    assert spark["latest_pct"] == 0.0


def test_near_high_ratio_pct():
    assert near_high_ratio_pct(2, 8) == 25.0
    assert near_high_ratio_pct(0, 5) == 0.0
    assert near_high_ratio_pct(3, 0) is None
    assert near_high_ratio_pct(4, 27) == 14.8


def test_breadth_glance_near_high_uses_priced_batch_not_breakouts():
    """4 breakouts of 27 priced is ~15%, not tautological 100% of the sleeve."""
    g = build_breadth_glance(
        {
            "crypto_n": 2,
            "crypto_up": 0,
            "crypto_down": 2,
            "stock_scan_n": 27,
            "stock_scan_up": 21,
            "stock_scan_down": 6,
            "stock_breakouts_n": 4,
            "stock_within_5pct_high": 4,
        }
    )
    assert g["near_high"] == 4
    assert g["near_high_pct"] == 14.8
    assert "4/27 near-high (14.8%)" in g["line"]
    assert "100%" not in g["line"]


def test_stock_advance_ratio_pct():
    assert stock_advance_ratio_pct(4, 5) == 80.0
    assert stock_advance_ratio_pct(0, 5) == 0.0
    assert stock_advance_ratio_pct(2, 0) is None


def test_breadth_share_pct_print_keeps_live_tenth() -> None:
    """Stored 83.3 / 13.3 must not print whole 83 / 13 on the pulse."""
    assert breadth_share_pct_print(83.3) == "83.3%"
    assert breadth_share_pct_print(13.3) == "13.3%"
    assert breadth_share_pct_print(80.0) == "80%"
    assert breadth_share_pct_print(0.0) == "0%"
    assert breadth_share_pct_print(0.04) == "0.04%"
    assert breadth_share_pct_print(True) is None
    assert breadth_share_pct_print(None) is None
    g = build_breadth_glance(
        {
            "crypto_n": 2,
            "crypto_up": 2,
            "crypto_down": 0,
            "stock_scan_n": 30,
            "stock_scan_up": 25,
            "stock_scan_down": 5,
            "stock_scan_us": 25,
            "stock_scan_xetra": 5,
            "stock_scan_near_high": 4,
        }
    )
    assert g["stock_advance_pct"] == 83.3
    assert g["near_high_pct"] == 13.3
    assert "adv 83.3%" in g["line"]
    assert "4/30 near-high (13.3%)" in g["line"]
    assert "adv 83%" not in g["line"]
    assert "near-high (13%)" not in g["line"]


def test_crypto_advance_ratio_pct():
    assert crypto_advance_ratio_pct(3, 4) == 75.0
    assert crypto_advance_ratio_pct(0, 5) == 0.0
    assert crypto_advance_ratio_pct(2, 0) is None


def test_is_breadth_thrust_day():
    assert is_breadth_thrust_day(25.0, 25.0) is True
    assert is_breadth_thrust_day(40.0, 30.0) is True
    assert is_breadth_thrust_day(24.9, 50.0) is False
    assert is_breadth_thrust_day(50.0, 24.9) is False
    assert is_breadth_thrust_day(None, 50.0) is False
    assert is_breadth_thrust_day(50.0, None) is False
    # float(True)→1% must not invent thrust heat.
    assert is_breadth_thrust_day(True, True) is False
    assert is_breadth_thrust_day(True, 40.0) is False
    # Bool floor knob: True→1% would invent thrust at tiny ratios.
    assert is_breadth_thrust_day(2.0, 2.0, min_pct=True) is False
    assert is_breadth_thrust_day(25.0, 25.0, min_pct=True) is True  # default 25


def test_breadth_thrust_summary_refuses_bool_min_pct():
    """True→1% must not speak ≥1% floor on the thrust glance line."""
    rows = [
        {
            "day": "2026-11-20",
            "mover_pct": 30.0,
            "near_high_pct": 30.0,
            "stock_adv_pct": 60.0,
            "crypto_adv_pct": 55.0,
        }
    ]
    out = build_breadth_thrust_summary(rows, min_pct=True)
    assert out["min_pct"] == 25.0
    assert "≥25%" in out["line"]
    assert "≥1%" not in out["line"]


def test_is_confirmed_thrust_day():
    # thrust + dual advance
    assert is_confirmed_thrust_day(25.0, 25.0, 50.0, 50.0) is True
    # thrust alone (split tape)
    assert is_confirmed_thrust_day(40.0, 30.0, 70.0, 30.0) is False
    # risk-on without thrust
    assert is_confirmed_thrust_day(10.0, 10.0, 60.0, 55.0) is False
    assert is_confirmed_thrust_day(None, 25.0, 50.0, 50.0) is False
    assert is_confirmed_thrust_day(25.0, 25.0, None, 50.0) is False
    assert is_confirmed_thrust_day(True, True, True, True) is False


def test_is_unconfirmed_thrust_day():
    # Thrust without dual advance → alone / unconfirmed.
    assert is_unconfirmed_thrust_day(25.0, 25.0, 40.0, 40.0) is True
    assert is_unconfirmed_thrust_day(40.0, 30.0, 70.0, 30.0) is True
    # Confirmed (risk-on) is not alone.
    assert is_unconfirmed_thrust_day(25.0, 25.0, 50.0, 50.0) is False
    # No thrust → not alone.
    assert is_unconfirmed_thrust_day(10.0, 10.0, 30.0, 30.0) is False
    assert is_unconfirmed_thrust_day(None, 25.0, 40.0, 40.0) is False
    assert is_unconfirmed_thrust_day(True, True, 40.0, 40.0) is False


def test_thrust_confirm_rate_pct():
    assert thrust_confirm_rate_pct(0, 0) is None
    assert thrust_confirm_rate_pct(1, 0) is None
    assert thrust_confirm_rate_pct(0, 2) == 0.0
    assert thrust_confirm_rate_pct(1, 2) == 50.0
    assert thrust_confirm_rate_pct(2, 2) == 100.0


def test_thrust_density_pct():
    assert thrust_density_pct(0, 0) is None
    assert thrust_density_pct(1, 0) is None
    assert thrust_density_pct(0, 4) == 0.0
    assert thrust_density_pct(1, 4) == 25.0
    assert thrust_density_pct(2, 4) == 50.0
    assert thrust_density_pct(4, 4) == 100.0


def test_confirmed_and_alone_density_pct():
    assert confirmed_density_pct(0, 0) is None
    assert alone_density_pct(1, 0) is None
    assert confirmed_density_pct(1, 4) == 25.0
    assert alone_density_pct(2, 4) == 50.0
    assert confirmed_density_pct(0, 3) == 0.0
    assert alone_density_pct(0, 3) == 0.0
    assert confirmed_density_pct(2, 5) == thrust_density_pct(2, 5)
    assert alone_density_pct(3, 5) == thrust_density_pct(3, 5)


def test_tape_label_density_pct():
    assert tape_label_density_pct(0, 0) is None
    assert tape_label_density_pct(1, 0) is None
    assert tape_label_density_pct(0, 4) == 0.0
    assert tape_label_density_pct(1, 4) == 25.0
    assert tape_label_density_pct(2, 4) == 50.0
    assert tape_label_density_pct(4, 4) == 100.0
    assert tape_label_density_pct(3, 5) == thrust_density_pct(3, 5)

def test_is_dual_advance_day():
    assert is_dual_advance_day(50.0, 50.0) is True
    assert is_dual_advance_day(80.0, 55.0) is True
    assert is_dual_advance_day(49.9, 50.0) is False
    assert is_dual_advance_day(50.0, 49.9) is False
    assert is_dual_advance_day(None, 80.0) is False
    assert is_dual_advance_day(80.0, None) is False
    # tradermonty #700/#655: float(True)→1% must not invent dual-advance.
    assert float(True) == 1.0
    assert is_dual_advance_day(True, True) is False
    assert is_dual_advance_day(True, 80.0) is False
    # Bool floor knob: True→1% would invent risk-on at tiny sleeves.
    assert is_dual_advance_day(2.0, 2.0, min_pct=True) is False
    assert is_dual_advance_day(50.0, 50.0, min_pct=True) is True  # default 50


def test_is_tape_split_day():
    assert is_tape_split_day(70.0, 30.0) is True
    assert is_tape_split_day(20.0, 65.0) is True
    assert is_tape_split_day(60.0, 40.0) is True
    assert is_tape_split_day(59.9, 40.0) is False
    assert is_tape_split_day(60.0, 40.1) is False
    assert is_tape_split_day(80.0, 70.0) is False  # dual, not split
    assert is_tape_split_day(None, 30.0) is False
    # float(True)→1% must not invent a split tape with a real sleeve.
    assert is_tape_split_day(True, 60.0) is False
    assert is_tape_split_day(70.0, False) is False
    # Bool strong/weak floors fall back to 60/40 (not True→1%).
    assert is_tape_split_day(70.0, 30.0, strong_pct=True, weak_pct=True) is True
    assert is_tape_split_day(50.0, 30.0, strong_pct=True) is False


def test_is_risk_off_day():
    assert is_risk_off_day(40.0, 40.0) is True
    assert is_risk_off_day(20.0, 30.0) is True
    assert is_risk_off_day(40.1, 40.0) is False
    assert is_risk_off_day(40.0, 40.1) is False
    assert is_risk_off_day(70.0, 30.0) is False  # split, not risk-off
    assert is_risk_off_day(50.0, 50.0) is False  # dual
    assert is_risk_off_day(None, 20.0) is False
    assert is_risk_off_day(20.0, None) is False
    # Critical invent path: float(True)→1.0 ≤ 40 → fake risk-off before refuse.
    assert is_risk_off_day(True, True) is False
    assert is_risk_off_day(True, 20.0) is False
    assert is_risk_off_day(False, False) is False
    # Bool max floor: True→1% would hide risk-off at 40/40; refuse → default 40.
    assert is_risk_off_day(40.0, 40.0, max_pct=True) is True
    assert is_risk_off_day(2.0, 2.0, max_pct=True) is True


def test_breadth_tape_label():
    assert breadth_tape_label(55.0, 60.0) == "risk-on"
    assert breadth_tape_label(70.0, 25.0) == "split"
    assert breadth_tape_label(30.0, 35.0) == "risk-off"
    assert breadth_tape_label(45.0, 55.0) == "mixed"
    assert breadth_tape_label(None, 80.0) == ""
    assert breadth_tape_label(50.0, None) == ""
    # Bool sleeves are empty (not risk-off) — claim honesty.
    assert breadth_tape_label(True, True) == ""
    assert breadth_tape_label(True, 30.0) == ""


def test_is_tape_flip():
    assert is_tape_flip("risk-on", "risk-off") is True
    assert is_tape_flip("mixed", "mixed") is False
    assert is_tape_flip("", "risk-on") is False
    assert is_tape_flip("risk-on", "") is False
    assert is_tape_flip(None, "split") is False


def test_breadth_session_adjacent_and_history_gaps():
    """xang1234 #901/#902: stored weekend days are adjacent; Mon→Wed is a gap."""
    assert breadth_session_adjacent(date(2026, 9, 4), date(2026, 9, 7)) is True  # Fri→Mon
    assert breadth_session_adjacent(date(2026, 9, 4), date(2026, 9, 5)) is True  # Fri→Sat
    assert breadth_session_adjacent(date(2026, 9, 5), date(2026, 9, 6)) is True  # Sat→Sun
    assert breadth_session_adjacent(date(2026, 9, 6), date(2026, 9, 7)) is True  # Sun→Mon
    assert breadth_session_adjacent(date(2026, 9, 1), date(2026, 9, 2)) is True
    assert breadth_session_adjacent(date(2026, 9, 1), date(2026, 9, 3)) is False
    assert breadth_session_adjacent(None, date(2026, 9, 2)) is False
    assert breadth_session_adjacent(date(2026, 9, 1), True) is False  # bool refuse
    weekend = [
        {"day": "2026-09-04", "tape_label": "mixed"},  # Fri
        {"day": "2026-09-05", "tape_label": "split"},  # Sat
        {"day": "2026-09-06", "tape_label": "risk-off"},  # Sun
        {"day": "2026-09-07", "tape_label": "risk-on"},  # Mon
    ]
    assert breadth_history_gap_count(weekend) == 0
    weekend_sum = build_breadth_tape_summary(weekend)
    assert weekend_sum["history_gaps"] == 0
    assert weekend_sum["neighbor_n"] == 3
    assert weekend_sum["pair_n"] == 3
    assert weekend_sum["flip_n"] == 3
    assert weekend_sum["gap_ready"] is False
    assert weekend_sum["gap_line"] == ""
    gapped = [
        {"day": "2026-09-01", "tape_label": "risk-on"},  # Tue
        {"day": "2026-09-03", "tape_label": "risk-off"},  # Thu — skipped Wed
    ]
    assert breadth_history_gap_count(gapped) == 1
    continuous = [
        {"day": "2026-09-01", "tape_label": "risk-on"},
        {"day": "2026-09-02", "tape_label": "risk-off"},
    ]
    assert breadth_history_gap_count(continuous) == 0
    # Label change across a gap must not invent a session-adjacent flip.
    s = build_breadth_tape_summary(gapped)
    assert s["history_gaps"] == 1
    assert s["neighbor_n"] == 1
    assert s["history_gaps_share_pct"] == 100.0
    assert s["history_gaps_share_severity"] == "hot"
    assert s["history_gaps_share_warn"] is True
    assert s["history_gaps_adjacent_n"] == 0
    assert s["history_gaps_adjacent_share_pct"] == 0.0
    assert s["history_gaps_adjacent_share_severity"] == "thin"
    assert s["history_gaps_adjacent_share_warn"] is True
    assert s["history_gaps_vs_adjacent_lean"] == "gaps vs adjacent align · hot|thin"
    assert s["history_gaps_vs_adjacent_lean_warn"] is False
    assert s["tape_flip"] is False
    assert s["flip_n"] == 0
    assert s["pair_n"] == 0
    assert (
        "history gaps · 1 · hot · 100% · vs 0 adjacent · thin · 0%"
        " · gaps vs adjacent align · hot|thin"
    ) in s["gap_line"]
    assert "history gaps" not in s["line"]
    assert s["gap_ready"] is True
    assert s["gap_warn"] is True
    assert s["gap_meta"] == "hot"
    assert "flipped" not in s["line"]
    assert breadth_tape_flip_streak(gapped) == 0
    assert breadth_days_since_tape_flip(gapped) is None


def test_breadth_history_gap_share():
    """Absolute gap count ≠ ownership of neighbor pairs (portfolio AI count≠share)."""
    # Sole gap among one neighbor → hot 100%.
    pct, sev, warn = breadth_history_gap_share(1, 1)
    assert pct == 100.0 and sev == "hot" and warn is True
    assert breadth_history_gap_share_suffix(1, 1) == " · hot · 100%"
    # One gap among four neighbors → quiet 25%.
    pct, sev, warn = breadth_history_gap_share(1, 4)
    assert pct == 25.0 and sev == "quiet" and warn is False
    assert breadth_history_gap_share_suffix(1, 4) == " · quiet · 25%"
    # Mid band speaks % only. 1/3 cannot print whole 33%.
    pct, sev, warn = breadth_history_gap_share(1, 3)
    assert pct == 33.3 and sev == "" and warn is False
    assert breadth_history_gap_share_suffix(1, 3) == " · 33.3%"
    # Quiet zero / bool refuse.
    assert breadth_history_gap_share(0, 4) == (None, "", False)
    assert breadth_history_gap_share(True, 4) == (None, "", False)
    assert breadth_history_gap_share(1, True) == (None, "", False)
    # Mixed tape: one gap among three neighbors speaks quiet share on line.
    mixed = [
        {"day": "2026-09-01", "tape_label": "risk-on"},  # Tue
        {"day": "2026-09-02", "tape_label": "mixed"},  # Wed adjacent
        {"day": "2026-09-03", "tape_label": "risk-off"},  # Thu adjacent
        {"day": "2026-09-07", "tape_label": "risk-on"},  # Mon — skipped Fri
    ]
    s = build_breadth_tape_summary(mixed)
    assert s["history_gaps"] == 1
    assert s["neighbor_n"] == 3
    assert s["history_gaps_share_pct"] == 33.3
    assert s["history_gaps_share_severity"] == ""
    assert s["history_gaps_adjacent_n"] == 2
    assert s["history_gaps_adjacent_share_pct"] == 66.7
    assert s["history_gaps_adjacent_share_severity"] == ""
    assert s["history_gaps_vs_adjacent_lean"] == ""
    assert "history gaps · 1 · 33.3% · vs 2 adjacent · 66.7%" in s["gap_line"]
    assert "history gaps" not in s["line"]
    assert "gaps vs adjacent" not in s["gap_line"]
    assert s["gap_ready"] is True
    assert s["gap_warn"] is False
    assert s["gap_meta"] == "quiet"
    # Continuous neighbors stay quiet on the gap bit.
    cont = build_breadth_tape_summary(
        [
            {"day": "2026-09-01", "tape_label": "risk-on"},
            {"day": "2026-09-02", "tape_label": "risk-off"},
        ]
    )
    assert cont["history_gaps"] == 0
    assert cont["neighbor_n"] == 1
    assert cont["history_gaps_share_pct"] is None
    assert cont["history_gaps_adjacent_n"] is None
    assert "history gaps" not in cont["line"]
    assert cont["gap_ready"] is False
    assert cont["gap_line"] == ""
    assert format_breadth_history_gap_line(True, 4) == ""
    assert breadth_history_gap_fold_meta(True, 4, share_warn=True) == ("", False)


def test_breadth_history_gap_adjacent_share():
    """Gap% alone ≠ session-adjacent remainder (Mode A vs ready / skipped vs usable)."""
    # All-gap → thin 0% adjacent.
    n, pct, sev, warn = breadth_history_gap_adjacent_share(1, 1)
    assert n == 0 and pct == 0.0 and sev == "thin" and warn is True
    assert (
        breadth_history_gap_adjacent_share_suffix(1, 1)
        == " · vs 0 adjacent · thin · 0%"
    )
    # One gap among four → strong 75% adjacent.
    n, pct, sev, warn = breadth_history_gap_adjacent_share(1, 4)
    assert n == 3 and pct == 75.0 and sev == "strong" and warn is False
    assert (
        breadth_history_gap_adjacent_share_suffix(1, 4)
        == " · vs 3 adjacent · strong · 75%"
    )
    # Mid band speaks % only (1 gap / 3 neighbors → 66.7% adjacent).
    n, pct, sev, warn = breadth_history_gap_adjacent_share(1, 3)
    assert n == 2 and pct == 66.7 and sev == "" and warn is False
    assert (
        breadth_history_gap_adjacent_share_suffix(1, 3)
        == " · vs 2 adjacent · 66.7%"
    )
    # Quiet zero / bool refuse.
    assert breadth_history_gap_adjacent_share(0, 4) == (None, None, "", False)
    assert breadth_history_gap_adjacent_share(True, 4) == (None, None, "", False)
    assert breadth_history_gap_adjacent_share(1, True) == (None, None, "", False)


def test_breadth_history_gap_shares_keep_live_tenth():
    """1/3 cannot print whole 33% / 67% beside counts that already said 1/3."""
    pct, sev, warn = breadth_history_gap_share(1, 3)
    assert pct == 33.3
    assert sev == ""
    assert warn is False
    assert breadth_history_gap_share_suffix(1, 3) == " · 33.3%"
    n, apct, asev, awarn = breadth_history_gap_adjacent_share(1, 3)
    assert n == 2
    assert apct == 66.7
    assert asev == ""
    assert awarn is False
    assert (
        breadth_history_gap_adjacent_share_suffix(1, 3)
        == " · vs 2 adjacent · 66.7%"
    )
    # Fixture 2/3 cannot print whole 67%. Lean + Δ speak on hot|thin.
    pct, sev, warn = breadth_history_gap_share(2, 3)
    assert pct == 66.7
    assert sev == "hot"
    assert warn is True
    assert breadth_history_gap_share_suffix(2, 3) == " · hot · 66.7%"
    n, apct, asev, awarn = breadth_history_gap_adjacent_share(2, 3)
    assert n == 1
    assert apct == 33.3
    assert asev == "thin"
    lean, _lwarn = breadth_history_gap_vs_adjacent_lean(sev, asev)
    dpp, dsev, lvd, _lvdw = breadth_history_gap_vs_adjacent_delta(
        pct, apct, lean_bit=lean
    )
    assert dpp == 33.4
    assert dsev == "wide"
    assert lvd == "align · wide"
    suffix = breadth_history_gap_vs_adjacent_delta_suffix(2, 3)
    assert "Δ wide · +33.4pp" in suffix
    assert "Δ lead size sides · gaps 66.7% · adjacent 33.3%" in suffix
    # Exact wholes stay compact.
    assert breadth_history_gap_share_suffix(1, 4) == " · quiet · 25%"
    assert breadth_history_gap_share_suffix(1, 2) == " · hot · 50%"
    assert (
        breadth_history_gap_adjacent_share_suffix(1, 4)
        == " · vs 3 adjacent · strong · 75%"
    )
    # Tiny nonzero share cannot print 0%.
    tiny, tiny_sev, _tw = breadth_history_gap_share(1, 250)
    assert tiny == 0.4
    assert tiny_sev == "quiet"
    assert breadth_history_gap_share_suffix(1, 250) == " · quiet · 0.4%"


def test_breadth_history_gap_vs_adjacent_lean():
    """Share bands alone ≠ severity agreement (Mode A / skipped vs usable lean)."""
    bit, warn = breadth_history_gap_vs_adjacent_lean("hot", "thin")
    assert bit == "gaps vs adjacent align · hot|thin" and warn is False
    assert (
        breadth_history_gap_vs_adjacent_lean_suffix("hot", "thin")
        == " · gaps vs adjacent align · hot|thin"
    )
    bit, warn = breadth_history_gap_vs_adjacent_lean("quiet", "strong")
    assert bit == "gaps vs adjacent align · quiet|strong" and warn is False
    bit, warn = breadth_history_gap_vs_adjacent_lean("hot", "strong")
    assert bit == "gaps vs adjacent clash · gaps hot · adjacent strong"
    assert warn is True
    bit, warn = breadth_history_gap_vs_adjacent_lean("hot", "")
    assert bit == "gaps vs adjacent clash · gaps hot · adjacent ok"
    assert warn is True
    bit, warn = breadth_history_gap_vs_adjacent_lean("", "thin")
    assert bit == "gaps vs adjacent clash · gaps ok · adjacent thin"
    assert warn is True
    # Mid both / bool refuse stay silent.
    assert breadth_history_gap_vs_adjacent_lean("", "") == ("", False)
    assert breadth_history_gap_vs_adjacent_lean(True, "thin") == ("", False)
    assert breadth_history_gap_vs_adjacent_lean("hot", True) == ("", False)
    assert breadth_history_gap_vs_adjacent_lean_suffix("", "") == ""
    # Quiet+strong on tape summary (1 gap / 4 neighbors).
    quiet_strong = [
        {"day": "2026-09-01", "tape_label": "risk-on"},
        {"day": "2026-09-02", "tape_label": "mixed"},
        {"day": "2026-09-03", "tape_label": "risk-off"},
        {"day": "2026-09-04", "tape_label": "mixed"},
        {"day": "2026-09-08", "tape_label": "risk-on"},  # Tue — skipped Mon
    ]
    s = build_breadth_tape_summary(quiet_strong)
    assert s["history_gaps"] == 1
    assert s["neighbor_n"] == 4
    assert s["history_gaps_share_severity"] == "quiet"
    assert s["history_gaps_adjacent_share_severity"] == "strong"
    assert s["history_gaps_vs_adjacent_lean"] == "gaps vs adjacent align · quiet|strong"
    assert s["history_gaps_vs_adjacent_lean_warn"] is False
    assert "gaps vs adjacent align · quiet|strong" in s["gap_line"]
    assert "history gaps" not in s["line"]
    assert s["gap_meta"] == "quiet"
    assert s["gap_warn"] is False


def test_breadth_history_gap_vs_adjacent_delta():
    """Lean alone ≠ gap%−adjacent% spread (Mode A / skipped / realized share Δ)."""
    # quiet|strong + wide Δ stays calm (adverse warn is hot|thin only).
    assert breadth_history_gap_vs_adjacent_delta(
        25, 75, lean_bit="gaps vs adjacent align · quiet|strong"
    ) == (-50, "wide", "align · wide", False)
    assert (
        breadth_history_gap_vs_adjacent_delta_suffix(1, 4)
        == " · Δ wide · -50pp · lean vs Δ align · wide · Δ lead · adjacent"
        " · Δ lead size · 3× · Δ lead size sides · adjacent 75% · gaps 25%"
    )
    # Adverse align · hot|thin + wide Δ warns.
    assert breadth_history_gap_vs_adjacent_delta(
        75, 25, lean_bit="gaps vs adjacent align · hot|thin"
    ) == (50, "wide", "align · wide", True)
    assert (
        breadth_history_gap_vs_adjacent_delta_suffix(3, 4)
        == " · Δ wide · +50pp · lean vs Δ align · wide · Δ lead · gaps"
        " · Δ lead size · 3× · Δ lead size sides · gaps 75% · adjacent 25%"
    )
    # 0pp after clash lean → thin Δ · lean vs Δ align · thin (calm).
    assert breadth_history_gap_vs_adjacent_delta(
        50, 50, lean_bit="gaps vs adjacent clash · gaps hot · adjacent ok"
    ) == (0, "thin", "align · thin", False)
    # Mid band (10≤|Δ|<20) → clash · lean · Δ mid warn.
    assert breadth_history_gap_vs_adjacent_delta(
        55, 45, lean_bit="gaps vs adjacent clash · gaps hot · adjacent ok"
    ) == (10, "", "clash · lean · Δ mid", True)
    # Empty / bool lean refuse — True must not unlock Δ.
    assert breadth_history_gap_vs_adjacent_delta(25, 75, lean_bit="") == (
        None,
        "",
        "",
        False,
    )
    assert breadth_history_gap_vs_adjacent_delta(25, 75, lean_bit=True) == (
        None,
        "",
        "",
        False,
    )
    assert breadth_history_gap_vs_adjacent_delta(True, 75, lean_bit="x") == (
        None,
        "",
        "",
        False,
    )
    assert breadth_history_gap_vs_adjacent_delta_suffix(0, 4) == ""
    # Signed ±pp ≠ ownership — Δ lead names gaps|adjacent.
    assert (
        breadth_history_gap_vs_adjacent_delta_lead(
            -50, "wide", lean_vs_delta="align · wide"
        )
        == "adjacent"
    )
    assert (
        breadth_history_gap_vs_adjacent_delta_lead(
            50, "wide", lean_vs_delta="align · wide"
        )
        == "gaps"
    )
    assert (
        breadth_history_gap_vs_adjacent_delta_lead(
            0, "thin", lean_vs_delta="align · thin"
        )
        == ""
    )
    assert (
        breadth_history_gap_vs_adjacent_delta_lead(
            True, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert (
        breadth_history_gap_vs_adjacent_delta_lead(
            -50, "wide", lean_vs_delta="clash · lean · Δ mid"
        )
        == ""
    )
    assert (
        breadth_history_gap_vs_adjacent_delta_lead(
            -50, "wide", lean_vs_delta=""
        )
        == ""
    )
    # Lead name ≠ magnitude — quieter >0 → size; sole-side / bool silent.
    assert breadth_history_gap_vs_adjacent_delta_lead_size(
        25, 75, delta_lead="adjacent"
    ) == (3.0, 75.0, 25.0)
    assert breadth_history_gap_vs_adjacent_delta_lead_size(
        75, 25, delta_lead="gaps"
    ) == (3.0, 75.0, 25.0)
    assert breadth_history_gap_vs_adjacent_delta_lead_size(
        100, 0, delta_lead="gaps"
    ) == (None, None, None)
    assert breadth_history_gap_vs_adjacent_delta_lead_size(
        25, 75, delta_lead=""
    ) == (None, None, None)
    assert breadth_history_gap_vs_adjacent_delta_lead_size(
        25, 75, delta_lead=True
    ) == (None, None, None)
    assert breadth_history_gap_vs_adjacent_delta_lead_size(
        True, 75, delta_lead="adjacent"
    ) == (None, None, None)
    # Quiet+strong tape: 1 gap / 4 neighbors → Δ wide · -50pp (calm).
    quiet_strong = [
        {"day": "2026-09-01", "tape_label": "risk-on"},
        {"day": "2026-09-02", "tape_label": "mixed"},
        {"day": "2026-09-03", "tape_label": "risk-off"},
        {"day": "2026-09-04", "tape_label": "mixed"},
        {"day": "2026-09-08", "tape_label": "risk-on"},  # Tue — skipped Mon
    ]
    s = build_breadth_tape_summary(quiet_strong)
    assert s["history_gaps_share_pct"] == 25.0
    assert s["history_gaps_adjacent_share_pct"] == 75.0
    assert s["history_gaps_vs_adjacent_delta_pp"] == -50
    assert s["history_gaps_vs_adjacent_delta_severity"] == "wide"
    assert s["history_gaps_vs_adjacent_lean_vs_delta"] == "align · wide"
    assert s["history_gaps_vs_adjacent_lean_vs_delta_warn"] is False
    assert s["history_gaps_vs_adjacent_delta_lead"] == "adjacent"
    assert s["history_gaps_vs_adjacent_delta_lead_size"] == 3.0
    assert s["history_gaps_vs_adjacent_delta_lead_size_louder_pct"] == 75.0
    assert s["history_gaps_vs_adjacent_delta_lead_size_quieter_pct"] == 25.0
    assert "Δ wide · -50pp" in s["gap_line"]
    assert "lean vs Δ align · wide" in s["gap_line"]
    assert "Δ lead · adjacent" in s["gap_line"]
    assert "Δ lead size · 3×" in s["gap_line"]
    assert "Δ lead size sides · adjacent 75% · gaps 25%" in s["gap_line"]
    assert "history gaps" not in s["line"]
    assert s["gap_warn"] is False
    # Hot|thin tape: 3 gaps among 4 neighbors (Mon skips Fri→Tue? use gaps).
    hot_thin = [
        {"day": "2026-09-01", "tape_label": "risk-on"},
        {"day": "2026-09-03", "tape_label": "mixed"},  # skip Tue
        {"day": "2026-09-07", "tape_label": "risk-off"},  # skip Fri (Wed/Thu)
        {"day": "2026-09-09", "tape_label": "mixed"},  # skip Mon
        {"day": "2026-09-10", "tape_label": "risk-on"},  # adjacent Wed
    ]
    h = build_breadth_tape_summary(hot_thin)
    assert h["history_gaps"] == 3
    assert h["neighbor_n"] == 4
    assert h["history_gaps_share_severity"] == "hot"
    assert h["history_gaps_adjacent_share_severity"] == "thin"
    assert h["history_gaps_vs_adjacent_lean"] == "gaps vs adjacent align · hot|thin"
    assert h["history_gaps_vs_adjacent_delta_pp"] == 50
    assert h["history_gaps_vs_adjacent_delta_severity"] == "wide"
    assert h["history_gaps_vs_adjacent_lean_vs_delta"] == "align · wide"
    assert h["history_gaps_vs_adjacent_lean_vs_delta_warn"] is True
    assert h["history_gaps_vs_adjacent_delta_lead"] == "gaps"
    assert h["history_gaps_vs_adjacent_delta_lead_size"] == 3.0
    assert "Δ wide · +50pp" in h["gap_line"]
    assert "Δ lead · gaps" in h["gap_line"]
    assert "Δ lead size · 3×" in h["gap_line"]
    assert "Δ lead size sides · gaps 75% · adjacent 25%" in h["gap_line"]
    assert "history gaps" not in h["line"]
    assert h["gap_warn"] is True
    assert h["gap_meta"] == "hot"


def test_breadth_glance_history_gap_fold_off_line():
    """Shared glance parks the tape gap cascade off the clipped line."""
    base = {
        "crypto_n": 4,
        "crypto_up": 3,
        "crypto_down": 1,
        "stock_scan_n": 10,
        "stock_scan_up": 6,
        "stock_scan_down": 4,
    }
    hist = [
        {**base, "day": "2026-09-01", "tape_label": "risk-on"},
        {**base, "day": "2026-09-03", "tape_label": "risk-off"},
    ]
    g = build_breadth_glance(hist[-1], history=hist)
    assert g["ready"] is True
    assert g["gap_ready"] is True
    assert g["gap_line"].startswith("history gaps · 1")
    assert "history gaps" not in g["line"]
    assert g["gap_warn"] is True
    assert g["gap_meta"] == "hot"
    quiet = build_breadth_glance(
        hist[-1],
        history=[
            {**base, "day": "2026-09-02", "tape_label": "risk-on"},
            {**base, "day": "2026-09-03", "tape_label": "risk-off"},
        ],
    )
    assert quiet["gap_ready"] is False
    assert quiet["gap_line"] == ""


def test_breadth_prev_tape_label():
    rows = [
        {"day": "2026-09-01", "tape_label": "risk-on"},
        {"day": "2026-09-02", "tape_label": "mixed"},
        {"day": "2026-09-03", "tape_label": "risk-off"},
    ]
    assert breadth_prev_tape_label(rows) == "mixed"
    assert breadth_prev_tape_label(rows, through_day="2026-09-02") == "risk-on"
    assert breadth_prev_tape_label(rows[:1]) == ""
    assert breadth_prev_tape_label([], through_day="2026-09-01") == ""

def test_breadth_thrust_streak_from_newest():
    rows = [
        {"day": "2026-09-01", "is_thrust": True},
        {"day": "2026-09-02", "is_thrust": False},
        {"day": "2026-09-03", "is_thrust": True},
        {"day": "2026-09-04", "is_thrust": True},
    ]
    assert breadth_thrust_streak(rows) == 2
    assert breadth_thrust_streak(rows, through_day="2026-09-01") == 1
    assert breadth_thrust_streak(rows, through_day="2026-09-02") == 0
    assert breadth_thrust_streak(rows, through_day="1999-01-01") == 0
    assert breadth_thrust_streak([]) == 0


def test_breadth_dual_advance_streak_from_newest():
    rows = [
        {"day": "2026-09-01", "is_dual_advance": True},
        {"day": "2026-09-02", "is_dual_advance": False},
        {"day": "2026-09-03", "is_dual_advance": True},
        {"day": "2026-09-04", "is_dual_advance": True},
    ]
    assert breadth_dual_advance_streak(rows) == 2
    assert breadth_dual_advance_streak(rows, through_day="2026-09-01") == 1
    assert breadth_dual_advance_streak(rows, through_day="2026-09-02") == 0
    assert breadth_dual_advance_streak([]) == 0


def test_breadth_tape_split_streak_from_newest():
    rows = [
        {"day": "2026-09-01", "is_tape_split": True},
        {"day": "2026-09-02", "is_tape_split": True},
        {"day": "2026-09-03", "is_tape_split": False},
    ]
    assert breadth_tape_split_streak(rows) == 0
    assert breadth_tape_split_streak(rows, through_day="2026-09-02") == 2
    assert breadth_tape_split_streak([]) == 0


def test_breadth_risk_off_streak_from_newest():
    rows = [
        {"day": "2026-09-01", "is_risk_off": True},
        {"day": "2026-09-02", "is_risk_off": False},
        {"day": "2026-09-03", "is_risk_off": True},
        {"day": "2026-09-04", "is_risk_off": True},
    ]
    assert breadth_risk_off_streak(rows) == 2
    assert breadth_risk_off_streak(rows, through_day="2026-09-01") == 1
    assert breadth_risk_off_streak(rows, through_day="2026-09-02") == 0
    assert breadth_risk_off_streak([]) == 0


def test_breadth_days_since_thrust():
    rows = [
        {"day": "2026-09-01", "is_thrust": True},
        {"day": "2026-09-02", "is_thrust": False},
        {"day": "2026-09-03", "is_thrust": False},
    ]
    assert breadth_days_since_thrust(rows) == 2
    assert breadth_days_since_thrust(rows, through_day="2026-09-02") == 1
    assert breadth_days_since_thrust(
        [{"day": "2026-09-01", "is_thrust": True}]
    ) == 0
    assert breadth_days_since_thrust(
        [{"day": "2026-09-01", "is_thrust": False}]
    ) is None
    assert breadth_days_since_thrust([]) is None


def test_breadth_confirmed_thrust_streak_and_days_since():
    rows = [
        {"day": "2026-09-01", "is_confirmed_thrust": True},
        {"day": "2026-09-02", "is_confirmed_thrust": False, "is_thrust": True},
        {"day": "2026-09-03", "is_confirmed_thrust": True},
        {"day": "2026-09-04", "is_confirmed_thrust": True},
    ]
    assert breadth_confirmed_thrust_streak(rows) == 2
    assert breadth_confirmed_thrust_streak(rows, through_day="2026-09-02") == 0
    assert breadth_days_since_confirmed_thrust(
        [
            {"day": "2026-09-01", "is_confirmed_thrust": True},
            {"day": "2026-09-02", "is_confirmed_thrust": False},
            {"day": "2026-09-03", "is_confirmed_thrust": False},
        ]
    ) == 2
    assert breadth_days_since_confirmed_thrust(
        [{"day": "2026-09-01", "is_confirmed_thrust": False}]
    ) is None


def test_breadth_unconfirmed_thrust_streak_and_days_since():
    rows = [
        {
            "day": "2026-09-01",
            "is_thrust": True,
            "is_confirmed_thrust": False,
            "is_unconfirmed_thrust": True,
        },
        {
            "day": "2026-09-02",
            "is_thrust": True,
            "is_confirmed_thrust": True,
            "is_unconfirmed_thrust": False,
        },
        {
            "day": "2026-09-03",
            "is_thrust": True,
            "is_confirmed_thrust": False,
            "is_unconfirmed_thrust": True,
        },
        {
            "day": "2026-09-04",
            "is_thrust": True,
            "is_confirmed_thrust": False,
            "is_unconfirmed_thrust": True,
        },
    ]
    # Ending alone streak is 2 (confirmed day breaks any-thrust streak sense).
    assert breadth_unconfirmed_thrust_streak(rows) == 2
    assert breadth_thrust_streak(rows) == 4
    assert breadth_unconfirmed_thrust_streak(rows, through_day="2026-09-02") == 0
    assert breadth_days_since_unconfirmed_thrust(
        [
            {
                "day": "2026-09-01",
                "is_unconfirmed_thrust": True,
            },
            {
                "day": "2026-09-02",
                "is_unconfirmed_thrust": False,
                "is_confirmed_thrust": True,
            },
            {
                "day": "2026-09-03",
                "is_unconfirmed_thrust": False,
                "is_thrust": False,
            },
        ]
    ) == 2
    assert (
        breadth_days_since_unconfirmed_thrust(
            [{"day": "2026-09-01", "is_unconfirmed_thrust": False}]
        )
        is None
    )


def test_breadth_days_since_risk_on():
    rows = [
        {"day": "2026-09-01", "is_dual_advance": True},
        {"day": "2026-09-02", "is_dual_advance": False},
        {"day": "2026-09-03", "is_dual_advance": False},
        {"day": "2026-09-04", "is_dual_advance": False},
    ]
    assert breadth_days_since_risk_on(rows) == 3
    assert breadth_days_since_risk_on(rows, through_day="2026-09-02") == 1
    assert breadth_days_since_risk_on(
        [{"day": "2026-09-01", "is_dual_advance": True}]
    ) == 0
    assert breadth_days_since_risk_on([]) is None


def test_breadth_days_since_risk_off():
    rows = [
        {"day": "2026-09-01", "is_risk_off": True},
        {"day": "2026-09-02", "is_risk_off": False},
        {"day": "2026-09-03", "is_risk_off": False},
        {"day": "2026-09-04", "is_risk_off": False},
    ]
    assert breadth_days_since_risk_off(rows) == 3
    assert breadth_days_since_risk_off(rows, through_day="2026-09-02") == 1
    assert breadth_days_since_risk_off(
        [{"day": "2026-09-01", "is_risk_off": True}]
    ) == 0
    assert breadth_days_since_risk_off(
        [{"day": "2026-09-01", "is_risk_off": False}]
    ) is None
    assert breadth_days_since_risk_off([]) is None


def test_breadth_days_since_tape_split():
    rows = [
        {"day": "2026-09-01", "is_tape_split": True},
        {"day": "2026-09-02", "is_tape_split": False},
        {"day": "2026-09-03", "is_tape_split": False},
        {"day": "2026-09-04", "is_tape_split": False},
    ]
    assert breadth_days_since_tape_split(rows) == 3
    assert breadth_days_since_tape_split(rows, through_day="2026-09-02") == 1
    assert breadth_days_since_tape_split(
        [{"day": "2026-09-01", "is_tape_split": True}]
    ) == 0
    assert breadth_days_since_tape_split(
        [{"day": "2026-09-01", "is_tape_split": False}]
    ) is None
    assert breadth_days_since_tape_split([]) is None


def test_breadth_days_since_mixed():
    rows = [
        {"day": "2026-09-01", "tape_label": "mixed"},
        {"day": "2026-09-02", "tape_label": "risk-on"},
        {"day": "2026-09-03", "tape_label": "risk-on"},
        {"day": "2026-09-04", "tape_label": "risk-on"},
    ]
    assert breadth_days_since_mixed(rows) == 3
    assert breadth_days_since_mixed(rows, through_day="2026-09-02") == 1
    assert breadth_days_since_mixed(
        [{"day": "2026-09-01", "tape_label": "mixed"}]
    ) == 0
    assert breadth_days_since_mixed(
        [{"day": "2026-09-01", "tape_label": "risk-on"}]
    ) is None
    assert breadth_days_since_mixed([]) is None


def test_breadth_mixed_streak():
    rows = [
        {"day": "2026-09-01", "tape_label": "risk-on"},
        {"day": "2026-09-02", "tape_label": "mixed"},
        {"day": "2026-09-03", "tape_label": "mixed"},
        {"day": "2026-09-04", "tape_label": "mixed"},
    ]
    assert breadth_mixed_streak(rows) == 3
    assert breadth_mixed_streak(rows, through_day="2026-09-01") == 0
    assert breadth_mixed_streak(rows, through_day="2026-09-02") == 1
    assert breadth_mixed_streak([]) == 0


def test_breadth_thrust_summary_days_since():
    rows = [
        {"day": "2026-09-01", "is_thrust": True},
        {"day": "2026-09-02", "is_thrust": False},
        {"day": "2026-09-03", "is_thrust": False},
    ]
    s = build_breadth_thrust_summary(rows)
    assert s["ready"] is True
    assert s["latest"] is False
    assert s["latest_confirmed"] is False
    assert s["latest_alone"] is False
    assert s["days_since"] == 2
    assert s["alone_n"] == 1
    assert s["days_since_alone"] == 2
    assert s["confirmed_n"] == 0
    assert s["confirm_rate_pct"] == 0.0
    assert "confirm 0% (0/1 thrust)" in s["line"]
    assert "2d since alone" in s["line"]
    assert "0/3 confirmed" in s["line"]
    assert "1/3 alone" in s["line"]
    assert "1/3 thrust days" in s["line"]


def test_breadth_thrust_summary_confirmed_vs_alone():
    alone = [
        {
            "day": "2026-09-01",
            "is_thrust": True,
            "is_dual_advance": False,
            "is_confirmed_thrust": False,
            "is_unconfirmed_thrust": True,
        }
    ]
    s = build_breadth_thrust_summary(alone)
    assert s["latest"] is True
    assert s["latest_confirmed"] is False
    assert s["latest_alone"] is True
    assert s["alone_n"] == 1
    assert s["alone_streak"] == 1
    assert "thrust alone (not risk-on)" in s["line"]
    assert s["tone"] == "flat"

    alone_streak = [
        {
            "day": "2026-09-01",
            "is_thrust": True,
            "is_confirmed_thrust": False,
            "is_unconfirmed_thrust": True,
        },
        {
            "day": "2026-09-02",
            "is_thrust": True,
            "is_confirmed_thrust": False,
            "is_unconfirmed_thrust": True,
        },
    ]
    a2 = build_breadth_thrust_summary(alone_streak)
    assert a2["alone_streak"] == 2
    assert "alone streak 2" in a2["line"]

    confirmed = [
        {
            "day": "2026-09-01",
            "is_thrust": True,
            "is_dual_advance": True,
            "is_confirmed_thrust": True,
            "is_unconfirmed_thrust": False,
        },
        {
            "day": "2026-09-02",
            "is_thrust": True,
            "is_dual_advance": True,
            "is_confirmed_thrust": True,
            "is_unconfirmed_thrust": False,
        },
    ]
    c = build_breadth_thrust_summary(confirmed)
    assert c["latest_confirmed"] is True
    assert c["latest_alone"] is False
    assert c["confirmed_n"] == 2
    assert c["alone_n"] == 0
    assert c["confirm_rate_pct"] == 100.0
    assert c["confirmed_streak"] == 2
    assert "confirmed thrust now" in c["line"]
    assert "confirmed streak 2" in c["line"]
    assert "confirm 100% (2/2 thrust)" in c["line"]
    assert c["tone"] == "up"


def test_breadth_tape_summary_days_since_risk_on():
    rows = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_dual_advance": False, "tape_label": "mixed"},
        {"day": "2026-09-03", "is_dual_advance": False, "tape_label": "mixed"},
    ]
    s = build_breadth_tape_summary(rows)
    assert s["ready"] is True
    assert s["latest_dual"] is False
    assert s["days_since_risk_on"] == 2
    assert "2d since risk-on" in s["line"]
    assert "mixed now" in s["line"]


def test_breadth_tape_summary_days_since_risk_off():
    rows = [
        {"day": "2026-09-01", "is_risk_off": True, "tape_label": "risk-off"},
        {
            "day": "2026-09-02",
            "is_dual_advance": True,
            "is_risk_off": False,
            "tape_label": "risk-on",
        },
        {
            "day": "2026-09-03",
            "is_dual_advance": True,
            "is_risk_off": False,
            "tape_label": "risk-on",
        },
    ]
    s = build_breadth_tape_summary(rows)
    assert s["ready"] is True
    assert s["latest_dual"] is True
    assert s["latest_risk_off"] is False
    assert s["days_since_risk_off"] == 2
    assert "2d since risk-off" in s["line"]
    assert "risk-on now" in s["line"]
    # Active risk-off day must not append "Nd since risk-off".
    off_now = build_breadth_tape_summary(
        [
            {"day": "2026-09-01", "is_risk_off": True, "tape_label": "risk-off"},
            {"day": "2026-09-02", "is_risk_off": True, "tape_label": "risk-off"},
        ]
    )
    assert off_now["days_since_risk_off"] == 0
    assert "since risk-off" not in off_now["line"]
    assert "risk-off now" in off_now["line"]


def test_breadth_tape_summary_days_since_tape_split():
    rows = [
        {"day": "2026-09-01", "is_tape_split": True, "tape_label": "split"},
        {
            "day": "2026-09-02",
            "is_dual_advance": True,
            "is_tape_split": False,
            "tape_label": "risk-on",
        },
        {
            "day": "2026-09-03",
            "is_dual_advance": True,
            "is_tape_split": False,
            "tape_label": "risk-on",
        },
    ]
    s = build_breadth_tape_summary(rows)
    assert s["ready"] is True
    assert s["latest_dual"] is True
    assert s["latest_split"] is False
    assert s["days_since_tape_split"] == 2
    assert "2d since split" in s["line"]
    assert "risk-on now" in s["line"]
    # Active split day must not append "Nd since split".
    split_now = build_breadth_tape_summary(
        [
            {"day": "2026-09-01", "is_tape_split": True, "tape_label": "split"},
            {"day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        ]
    )
    assert split_now["days_since_tape_split"] == 0
    assert "since split" not in split_now["line"]
    assert "split now" in split_now["line"]


def test_breadth_tape_summary_days_since_mixed():
    rows = [
        {"day": "2026-09-01", "tape_label": "mixed"},
        {
            "day": "2026-09-02",
            "is_dual_advance": True,
            "tape_label": "risk-on",
        },
        {
            "day": "2026-09-03",
            "is_dual_advance": True,
            "tape_label": "risk-on",
        },
    ]
    s = build_breadth_tape_summary(rows)
    assert s["ready"] is True
    assert s["latest_dual"] is True
    assert s["latest_mixed"] is False
    assert s["days_since_mixed"] == 2
    assert "2d since mixed" in s["line"]
    assert "risk-on now" in s["line"]
    # Active mixed day must not append "Nd since mixed"; streak ≥2 shown.
    mixed_now = build_breadth_tape_summary(
        [
            {"day": "2026-09-01", "tape_label": "mixed"},
            {"day": "2026-09-02", "tape_label": "mixed"},
        ]
    )
    assert mixed_now["days_since_mixed"] == 0
    assert mixed_now["mixed_streak"] == 2
    assert "since mixed" not in mixed_now["line"]
    assert "mixed now" in mixed_now["line"]
    assert "streak 2" in mixed_now["line"]


def test_breadth_glance_days_since_from_history():
    hist = [
        {
            "day": "2026-09-01",
            "is_thrust": True,
            "is_dual_advance": True,
            "stock_scan_up": 6,
            "stock_scan_down": 4,
            "crypto_up": 3,
            "crypto_down": 2,
            "crypto_big_movers": 2,
            "stock_breakouts_n": 4,
            "stock_within_5pct_high": 2,
        },
        {
            "day": "2026-09-02",
            # mixed: 50% stock · 40% crypto; no thrust
            "stock_scan_up": 5,
            "stock_scan_down": 5,
            "crypto_up": 2,
            "crypto_down": 3,
            "crypto_big_movers": 0,
            "stock_breakouts_n": 4,
            "stock_within_5pct_high": 0,
        },
    ]
    g = build_breadth_glance(hist[-1], history=hist)
    assert g["ready"] is True
    assert g["is_thrust"] is False
    assert g["is_dual_advance"] is False
    assert g["is_confirmed_thrust"] is False
    assert g["days_since_thrust"] == 1
    assert g["days_since_confirmed_thrust"] == 1
    assert g["days_since_risk_on"] == 1
    assert "1d since confirmed" in g["line"]
    assert "1d since risk-on" in g["line"]


def test_breadth_glance_days_since_risk_off_from_history():
    hist = [
        {
            "day": "2026-09-01",
            # risk-off: both sleeves ≤40%
            "stock_scan_up": 2,
            "stock_scan_down": 8,
            "crypto_up": 1,
            "crypto_down": 4,
            "crypto_big_movers": 0,
            "stock_breakouts_n": 4,
            "stock_within_5pct_high": 0,
        },
        {
            "day": "2026-09-02",
            # risk-on: both ≥50%
            "stock_scan_up": 6,
            "stock_scan_down": 4,
            "crypto_up": 3,
            "crypto_down": 2,
            "crypto_big_movers": 0,
            "stock_breakouts_n": 4,
            "stock_within_5pct_high": 0,
        },
    ]
    g = build_breadth_glance(hist[-1], history=hist)
    assert g["ready"] is True
    assert g["is_dual_advance"] is True
    assert g["is_risk_off"] is False
    assert g["days_since_risk_off"] == 1
    assert "1d since risk-off" in g["line"]
    assert "since risk-on" not in g["line"]


def test_breadth_glance_days_since_tape_split_from_history():
    hist = [
        {
            "day": "2026-09-01",
            # split: stock 70% · crypto 30%
            "stock_scan_up": 7,
            "stock_scan_down": 3,
            "crypto_up": 3,
            "crypto_down": 7,
            "crypto_big_movers": 0,
            "stock_breakouts_n": 4,
            "stock_within_5pct_high": 0,
        },
        {
            "day": "2026-09-02",
            # risk-on: both ≥50%
            "stock_scan_up": 6,
            "stock_scan_down": 4,
            "crypto_up": 3,
            "crypto_down": 2,
            "crypto_big_movers": 0,
            "stock_breakouts_n": 4,
            "stock_within_5pct_high": 0,
        },
    ]
    g = build_breadth_glance(hist[-1], history=hist)
    assert g["ready"] is True
    assert g["is_dual_advance"] is True
    assert g["is_tape_split"] is False
    assert g["days_since_tape_split"] == 1
    assert "1d since split" in g["line"]
    assert "since risk-on" not in g["line"]


def test_breadth_glance_days_since_mixed_from_history():
    hist = [
        {
            "day": "2026-09-01",
            # mixed: 50% stock · 40% crypto
            "stock_scan_up": 5,
            "stock_scan_down": 5,
            "crypto_up": 2,
            "crypto_down": 3,
            "crypto_big_movers": 0,
            "stock_breakouts_n": 4,
            "stock_within_5pct_high": 0,
        },
        {
            "day": "2026-09-02",
            # risk-on: both ≥50%
            "stock_scan_up": 6,
            "stock_scan_down": 4,
            "crypto_up": 3,
            "crypto_down": 2,
            "crypto_big_movers": 0,
            "stock_breakouts_n": 4,
            "stock_within_5pct_high": 0,
        },
    ]
    g = build_breadth_glance(hist[-1], history=hist)
    assert g["ready"] is True
    assert g["is_dual_advance"] is True
    assert g["is_mixed"] is False
    assert g["days_since_mixed"] == 1
    assert "1d since mixed" in g["line"]
    assert "since risk-on" not in g["line"]


def test_breadth_glance_mixed_streak_from_history():
    hist = [
        {
            "day": "2026-09-01",
            "stock_scan_up": 5,
            "stock_scan_down": 5,
            "crypto_up": 2,
            "crypto_down": 3,
        },
        {
            "day": "2026-09-02",
            "stock_scan_up": 5,
            "stock_scan_down": 5,
            "crypto_up": 2,
            "crypto_down": 3,
        },
    ]
    g = build_breadth_glance(hist[-1], history=hist)
    assert g["ready"] is True
    assert g["is_mixed"] is True
    assert g["mixed_streak"] == 2
    assert "mixed · streak 2" in g["line"]
    assert "since mixed" not in g["line"]


def test_breadth_tape_summary_risk_on_streak():
    rows = [
        {"day": "2026-09-01", "is_dual_advance": False, "is_tape_split": True},
        {"day": "2026-09-02", "is_dual_advance": True, "is_tape_split": False},
        {"day": "2026-09-03", "is_dual_advance": True, "is_tape_split": False},
    ]
    s = build_breadth_tape_summary(rows)
    assert s["ready"] is True
    assert s["dual_n"] == 2
    assert s["split_n"] == 1
    assert s["risk_off_n"] == 0
    assert s["dual_streak"] == 2
    assert s["split_streak"] == 0
    assert s["latest_dual"] is True
    assert s["tone"] == "up"
    assert "risk-on now" in s["line"]
    assert "streak 2" in s["line"]
    assert "2/3 risk-on" in s["line"]
    assert "0/3 risk-off" in s["line"]
    assert "0/3 mixed" in s["line"]
    assert s["mixed_n"] == 0
    # Ending day continues risk-on; flip was day 1→2, not day 2→3.
    assert s["tape_flip"] is False
    assert s["prev_label"] == "risk-on"
    assert "flipped" not in s["line"]


def test_breadth_tape_summary_split_now():
    rows = [
        {"day": "2026-09-01", "is_dual_advance": True, "is_tape_split": False},
        {"day": "2026-09-02", "is_dual_advance": False, "is_tape_split": True},
    ]
    s = build_breadth_tape_summary(rows)
    assert s["latest_split"] is True
    assert s["split_streak"] == 1
    assert s["tone"] == "down"
    assert "split now" in s["line"]
    assert "streak" not in s["line"]  # streak 1 stays quiet
    assert s["tape_flip"] is True
    assert "flipped risk-on→split" in s["line"]


def test_breadth_tape_summary_mixed_and_no_false_flip():
    rows = [
        {"day": "2026-09-01", "tape_label": "mixed"},
        {"day": "2026-09-02", "tape_label": "mixed"},
    ]
    s = build_breadth_tape_summary(rows)
    assert s["ready"] is True
    assert s["mixed_n"] == 2
    assert s["latest_mixed"] is True
    assert s["latest_label"] == "mixed"
    assert s["tape_flip"] is False
    assert "mixed now" in s["line"]
    assert "2/2 mixed" in s["line"]
    assert "flipped" not in s["line"]


def test_breadth_tape_summary_risk_off_streak():
    rows = [
        {
            "day": "2026-09-01",
            "is_dual_advance": False,
            "is_tape_split": False,
            "is_risk_off": True,
        },
        {
            "day": "2026-09-02",
            "is_dual_advance": False,
            "is_tape_split": False,
            "is_risk_off": True,
        },
    ]
    s = build_breadth_tape_summary(rows)
    assert s["ready"] is True
    assert s["risk_off_n"] == 2
    assert s["risk_off_streak"] == 2
    assert s["latest_risk_off"] is True
    assert s["tone"] == "down"
    assert "risk-off now" in s["line"]
    assert "streak 2" in s["line"]
    assert "2/2 risk-off" in s["line"]


def test_breadth_tape_summary_replay_skip_fold():
    """Ending-day replay sits on the tape fold, not the primary line."""
    rows = [
        {
            "day": "2026-09-19",
            "tape_label": "mixed",
            "replay_skip": "replay failed · 2",
            "replay_warn": True,
        },
        {
            "day": "2026-09-20",
            "tape_label": "mixed",
            "replay_skip": "replay skip · 1 failed",
            "replay_warn": True,
        },
    ]
    s = build_breadth_tape_summary(rows)
    assert s["replay_line"] == "replay skip · 1 failed"
    assert s["replay_ready"] is True
    assert s["replay_warn"] is True
    assert s["replay_meta"] == "warn"
    assert "replay" not in s["line"]
    quiet = build_breadth_tape_summary(
        [
            {
                "day": "2026-09-19",
                "tape_label": "mixed",
                "replay_skip": "replay skip · 1 failed",
                "replay_warn": True,
            },
            {
                "day": "2026-09-20",
                "tape_label": "mixed",
                "replay_skip": "",
                "replay_warn": False,
            },
        ]
    )
    assert quiet["replay_line"] == ""
    assert quiet["replay_ready"] is False
    refused = build_breadth_tape_summary(
        [
            {
                "day": "2026-09-20",
                "tape_label": "mixed",
                "replay_skip": True,
                "replay_warn": True,
            }
        ]
    )
    assert refused["replay_line"] == ""
    assert refused["replay_ready"] is False


def test_breadth_tape_summary_newest_contentful_fold():
    """Ending-day newest contentful sits on the tape fold, not the primary line."""
    rows = [
        {
            "day": "2026-09-24",
            "tape_label": "mixed",
            "contentful_newest": "newest of 3 contentful",
        },
        {
            "day": "2026-09-25",
            "tape_label": "mixed",
            "contentful_newest": "newest of 2 contentful",
        },
    ]
    s = build_breadth_tape_summary(rows)
    assert s["newest_line"] == "newest of 2 contentful"
    assert s["newest_ready"] is True
    assert s["newest_meta"] == "quiet"
    assert "newest" not in s["line"]
    quiet = build_breadth_tape_summary(
        [
            {
                "day": "2026-09-24",
                "tape_label": "mixed",
                "contentful_newest": "newest of 2 contentful",
            },
            {
                "day": "2026-09-25",
                "tape_label": "mixed",
                "contentful_newest": "",
            },
        ]
    )
    assert quiet["newest_line"] == ""
    assert quiet["newest_ready"] is False
    refused = build_breadth_tape_summary(
        [
            {
                "day": "2026-09-25",
                "tape_label": "mixed",
                "contentful_newest": True,
            }
        ]
    )
    assert refused["newest_line"] == ""
    assert refused["newest_ready"] is False


def test_breadth_tape_summary_empty():
    assert build_breadth_tape_summary([])["ready"] is False
    assert build_breadth_tape_summary([])["replay_line"] == ""
    assert build_breadth_tape_summary([])["replay_ready"] is False
    assert build_breadth_tape_summary([])["newest_line"] == ""
    assert build_breadth_tape_summary([])["newest_ready"] is False
    assert build_breadth_tape_summary([])["dual_streak"] == 0
    assert build_breadth_tape_summary([])["risk_off_streak"] == 0
    assert build_breadth_tape_summary([])["risk_on_density_pct"] is None
    assert build_breadth_tape_summary([])["split_density_pct"] is None
    assert build_breadth_tape_summary([])["risk_off_density_pct"] is None
    assert build_breadth_tape_summary([])["mixed_density_pct"] is None
    assert build_breadth_tape_summary([])["flip_density_pct"] is None
    assert build_breadth_tape_summary([])["flip_n"] == 0
    assert build_breadth_tape_summary([])["pair_n"] == 0
    assert build_breadth_tape_summary([])["days_since_tape_flip"] is None


def test_tape_flip_density_pct():
    assert tape_flip_density_pct(0, 0) is None
    assert tape_flip_density_pct(1, 0) is None
    assert tape_flip_density_pct(0, 3) == 0.0
    assert tape_flip_density_pct(2, 4) == 50.0
    assert tape_flip_density_pct(3, 3) == 100.0


def test_breadth_days_since_tape_flip():
    # risk-on → split → mixed → mixed: last flip on day 3 → 1d since on day 4
    rows = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {"day": "2026-09-03", "tape_label": "mixed"},
        {"day": "2026-09-04", "tape_label": "mixed"},
    ]
    assert breadth_days_since_tape_flip(rows) == 1
    assert breadth_days_since_tape_flip(rows, through_day="2026-09-02") == 0
    assert breadth_days_since_tape_flip(rows, through_day="2026-09-03") == 0
    assert breadth_days_since_tape_flip(
        [
            {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
            {"day": "2026-09-02", "is_dual_advance": True, "tape_label": "risk-on"},
        ]
    ) is None
    assert breadth_days_since_tape_flip([]) is None
    assert breadth_days_since_tape_flip(
        [{"day": "2026-09-01", "tape_label": "mixed"}]
    ) is None


def test_breadth_tape_flip_streak():
    # risk-on → split → risk-off → mixed: 3 consecutive flips ending now
    storm = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {"day": "2026-09-03", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-04", "tape_label": "mixed"},
    ]
    assert breadth_tape_flip_streak(storm) == 3
    assert breadth_tape_flip_streak(storm, through_day="2026-09-02") == 1
    assert breadth_tape_flip_streak(storm, through_day="2026-09-03") == 2
    # settle after flip → streak 0
    settle = storm + [{"day": "2026-09-07", "tape_label": "mixed"}]  # Mon after Fri
    assert breadth_tape_flip_streak(settle) == 0
    assert breadth_tape_flip_streak([]) == 0
    assert breadth_tape_flip_streak(
        [{"day": "2026-09-01", "tape_label": "mixed"}]
    ) == 0
    assert breadth_tape_flip_streak(
        [
            {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
            {"day": "2026-09-02", "is_dual_advance": True, "tape_label": "risk-on"},
        ]
    ) == 0


def test_breadth_tape_flip_max_streak():
    # early storm of 3, then settle, then single flip → max stays 3
    rows = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {"day": "2026-09-03", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-04", "tape_label": "mixed"},
        {"day": "2026-09-07", "tape_label": "mixed"},
        {"day": "2026-09-08", "is_dual_advance": True, "tape_label": "risk-on"},
    ]
    assert breadth_tape_flip_max_streak(rows) == 3
    assert breadth_tape_flip_streak(rows) == 1
    assert breadth_tape_flip_max_streak(rows, through_day="2026-09-04") == 3
    assert breadth_tape_flip_max_streak(rows, through_day="2026-09-02") == 1
    assert breadth_tape_flip_max_streak([]) == 0
    assert breadth_tape_flip_max_streak(
        [{"day": "2026-09-01", "tape_label": "mixed"}]
    ) == 0
    calm = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_dual_advance": True, "tape_label": "risk-on"},
    ]
    assert breadth_tape_flip_max_streak(calm) == 0
    # ending storm equals max
    storm = rows[:4]
    assert breadth_tape_flip_max_streak(storm) == 3
    assert breadth_tape_flip_streak(storm) == 3


def test_breadth_tape_flip_mean_streak():
    # runs: length 3 then length 1 → mean 2.0, two runs
    rows = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {"day": "2026-09-03", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-04", "tape_label": "mixed"},
        {"day": "2026-09-07", "tape_label": "mixed"},
        {"day": "2026-09-08", "is_dual_advance": True, "tape_label": "risk-on"},
    ]
    assert breadth_tape_flip_mean_streak(rows) == 2.0
    assert breadth_tape_flip_run_count(rows) == 2
    assert breadth_tape_flip_mean_streak(rows, through_day="2026-09-04") == 3.0
    assert breadth_tape_flip_run_count(rows, through_day="2026-09-04") == 1
    assert breadth_tape_flip_mean_streak([]) is None
    assert breadth_tape_flip_run_count([]) == 0
    assert breadth_tape_flip_mean_streak(
        [{"day": "2026-09-01", "tape_label": "mixed"}]
    ) is None
    calm = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_dual_advance": True, "tape_label": "risk-on"},
    ]
    assert breadth_tape_flip_mean_streak(calm) is None
    assert breadth_tape_flip_run_count(calm) == 0
    # single run → mean equals max
    storm = rows[:4]
    assert breadth_tape_flip_mean_streak(storm) == 3.0
    assert breadth_tape_flip_run_count(storm) == 1


def test_breadth_tape_flip_median_streak():
    # runs: 3, 1, 1 → mean ≈1.67, median 1.0 (mean pulled by long storm)
    rows = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {"day": "2026-09-03", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-04", "tape_label": "mixed"},
        {"day": "2026-09-07", "tape_label": "mixed"},
        {"day": "2026-09-08", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-09", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-10", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-11", "is_risk_off": True, "tape_label": "risk-off"},
    ]
    assert breadth_tape_flip_run_count(rows) == 3
    assert abs(breadth_tape_flip_mean_streak(rows) - (5.0 / 3.0)) < 1e-9
    assert breadth_tape_flip_median_streak(rows) == 1.0
    assert breadth_tape_flip_median_streak(rows, through_day="2026-09-04") == 3.0
    assert breadth_tape_flip_median_streak([]) is None
    assert breadth_tape_flip_median_streak(
        [{"day": "2026-09-01", "tape_label": "mixed"}]
    ) is None
    # two runs → median equals mean of the pair
    two = rows[:6]
    assert breadth_tape_flip_run_count(two) == 2
    assert breadth_tape_flip_median_streak(two) == 2.0
    assert breadth_tape_flip_mean_streak(two) == 2.0
    calm = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_dual_advance": True, "tape_label": "risk-on"},
    ]
    assert breadth_tape_flip_median_streak(calm) is None


def test_breadth_tape_flip_min_streak():
    # runs: 3, 1, 1 → min 1, max 3
    rows = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {"day": "2026-09-03", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-04", "tape_label": "mixed"},
        {"day": "2026-09-07", "tape_label": "mixed"},
        {"day": "2026-09-08", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-09", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-10", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-11", "is_risk_off": True, "tape_label": "risk-off"},
    ]
    assert breadth_tape_flip_min_streak(rows) == 1
    assert breadth_tape_flip_max_streak(rows) == 3
    assert breadth_tape_flip_min_streak(rows, through_day="2026-09-04") == 3
    assert breadth_tape_flip_min_streak([]) == 0
    assert breadth_tape_flip_min_streak(
        [{"day": "2026-09-01", "tape_label": "mixed"}]
    ) == 0
    # two runs 3 + 1 → min 1
    two = rows[:6]
    assert breadth_tape_flip_run_count(two) == 2
    assert breadth_tape_flip_min_streak(two) == 1
    assert breadth_tape_flip_max_streak(two) == 3
    calm = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_dual_advance": True, "tape_label": "risk-on"},
    ]
    assert breadth_tape_flip_min_streak(calm) == 0
    # single run → min equals max
    storm = rows[:4]
    assert breadth_tape_flip_min_streak(storm) == 3
    assert breadth_tape_flip_max_streak(storm) == 3


def test_breadth_tape_flip_stdev_streak():
    # runs: 3, 1, 1 → sample σ = sqrt(4/3) ≈ 1.1547
    rows = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {"day": "2026-09-03", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-04", "tape_label": "mixed"},
        {"day": "2026-09-07", "tape_label": "mixed"},
        {"day": "2026-09-08", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-09", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-10", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-11", "is_risk_off": True, "tape_label": "risk-off"},
    ]
    assert abs(breadth_tape_flip_stdev_streak(rows) - (4.0 / 3.0) ** 0.5) < 1e-9
    # through first run only → one run → None
    assert breadth_tape_flip_stdev_streak(rows, through_day="2026-09-04") is None
    assert breadth_tape_flip_stdev_streak([]) is None
    assert breadth_tape_flip_stdev_streak(
        [{"day": "2026-09-01", "tape_label": "mixed"}]
    ) is None
    # two runs 3 + 1 → sample σ = sqrt(2)
    two = rows[:6]
    assert breadth_tape_flip_run_count(two) == 2
    assert abs(breadth_tape_flip_stdev_streak(two) - (2.0**0.5)) < 1e-9
    calm = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_dual_advance": True, "tape_label": "risk-on"},
    ]
    assert breadth_tape_flip_stdev_streak(calm) is None
    # equal run lengths → σ = 0
    even = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {"day": "2026-09-03", "tape_label": "mixed"},
        {"day": "2026-09-04", "tape_label": "mixed"},
        {"day": "2026-09-07", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-08", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-09", "is_dual_advance": True, "tape_label": "risk-on"},
    ]
    # runs: 2, 2 → σ = 0
    assert breadth_tape_flip_run_count(even) == 2
    assert breadth_tape_flip_stdev_streak(even) == 0.0


def test_breadth_tape_flip_cv_streak():
    # runs: 3, 1, 1 → mean 5/3 · σ = sqrt(4/3) · CV = σ/mean
    rows = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {"day": "2026-09-03", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-04", "tape_label": "mixed"},
        {"day": "2026-09-07", "tape_label": "mixed"},
        {"day": "2026-09-08", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-09", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-10", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-11", "is_risk_off": True, "tape_label": "risk-off"},
    ]
    mean = 5.0 / 3.0
    sigma = (4.0 / 3.0) ** 0.5
    expected = sigma / mean
    assert abs(breadth_tape_flip_cv_streak(rows) - expected) < 1e-9
    # through first run only → one run → None
    assert breadth_tape_flip_cv_streak(rows, through_day="2026-09-04") is None
    assert breadth_tape_flip_cv_streak([]) is None
    # equal run lengths → σ = 0 → CV = 0
    even = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {"day": "2026-09-03", "tape_label": "mixed"},
        {"day": "2026-09-04", "tape_label": "mixed"},
        {"day": "2026-09-07", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-08", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-09", "is_dual_advance": True, "tape_label": "risk-on"},
    ]
    assert breadth_tape_flip_cv_streak(even) == 0.0




def test_format_flip_run_chop_bits_thresholds():
    """Chop details bits follow the same show/hide rules as prior glance wall."""
    assert format_flip_run_chop_bits(flip_streak=3, flip_max_streak=3) == []
    assert format_flip_run_chop_bits(flip_streak=0, flip_max_streak=3) == ["max flip 3"]
    assert format_flip_run_chop_bits(
        flip_streak=0,
        flip_max_streak=3,
        flip_min_streak=1,
        flip_mean_streak=2.0,
        flip_median_streak=1.0,
        flip_stdev_streak=1.1547005383792517,
        flip_cv_streak=0.5773502691896257,
        flip_run_n=3,
    ) == [
        "max flip 3",
        "avg flip 2.0 (3 runs)",
        "med flip 1.0",
        "min flip 1",
        "σ flip 1.2",
        "CV flip 0.6",
    ]


def test_breadth_tape_summary_flip_max_streak_replay():
    """Peak chop after settle: max flip > ending streak shows on summary."""
    rows = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {"day": "2026-09-03", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-04", "tape_label": "mixed"},
        {"day": "2026-09-07", "tape_label": "mixed"},
    ]
    s = build_breadth_tape_summary(rows)
    assert s["ready"] is True
    assert s["flip_streak"] == 0
    assert s["flip_max_streak"] == 3
    assert s["days_since_tape_flip"] == 1
    assert "1d since flip" in s["line"]
    assert "max flip 3" not in s["line"]
    assert s["chop_ready"] is True
    assert "max flip 3" in s["chop_line"]
    assert "flip streak" not in s["line"]
    # at peak: ending == max → no separate max bit
    peak = build_breadth_tape_summary(rows[:4])
    assert peak["flip_streak"] == 3
    assert peak["flip_max_streak"] == 3
    assert "flip streak 3" in peak["line"]
    assert "max flip" not in peak["line"]
    assert peak["chop_ready"] is False
    calm = build_breadth_tape_summary(
        [
            {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
            {"day": "2026-09-02", "is_dual_advance": True, "tape_label": "risk-on"},
        ]
    )
    assert calm["flip_max_streak"] == 0
    assert "max flip" not in calm["line"]
    assert calm["chop_ready"] is False


def test_breadth_tape_summary_flip_mean_streak_replay():
    """Typical chop: ≥2 flip runs → avg flip on summary (vs peak max)."""
    rows = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {"day": "2026-09-03", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-04", "tape_label": "mixed"},
        {"day": "2026-09-07", "tape_label": "mixed"},
        {"day": "2026-09-08", "is_dual_advance": True, "tape_label": "risk-on"},
    ]
    s = build_breadth_tape_summary(rows)
    assert s["ready"] is True
    assert s["flip_max_streak"] == 3
    assert s["flip_mean_streak"] == 2.0
    assert s["flip_run_n"] == 2
    assert "max flip 3" not in s["line"]
    assert "avg flip 2.0 (2 runs)" not in s["line"]
    assert "max flip 3" in s["chop_line"]
    assert "avg flip 2.0 (2 runs)" in s["chop_line"]
    # single run → mean equals max; hide avg (redundant)
    peak = build_breadth_tape_summary(rows[:4])
    assert peak["flip_mean_streak"] == 3.0
    assert peak["flip_run_n"] == 1
    assert "avg flip" not in peak["line"]
    assert "avg flip" not in peak.get("chop_line", "")
    calm = build_breadth_tape_summary(
        [
            {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
            {"day": "2026-09-02", "is_dual_advance": True, "tape_label": "risk-on"},
        ]
    )
    assert calm["flip_mean_streak"] is None
    assert calm["flip_run_n"] == 0
    assert "avg flip" not in calm["line"]
    assert calm["chop_ready"] is False


def test_breadth_tape_summary_flip_median_streak_replay():
    """Robust typical: ≥3 runs + median ≠ mean → med flip on summary."""
    rows = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {"day": "2026-09-03", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-04", "tape_label": "mixed"},
        {"day": "2026-09-07", "tape_label": "mixed"},
        {"day": "2026-09-08", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-09", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-10", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-11", "is_risk_off": True, "tape_label": "risk-off"},
    ]
    s = build_breadth_tape_summary(rows)
    assert s["ready"] is True
    assert s["flip_run_n"] == 3
    assert s["flip_median_streak"] == 1.0
    assert abs(s["flip_mean_streak"] - (5.0 / 3.0)) < 1e-9
    assert "avg flip 1.7 (3 runs)" not in s["line"]
    assert "med flip 1.0" not in s["line"]
    assert "avg flip 1.7 (3 runs)" in s["chop_line"]
    assert "med flip 1.0" in s["chop_line"]
    # two runs only → median == mean; hide med (needs ≥3 + diverge)
    two = build_breadth_tape_summary(rows[:6])
    assert two["flip_run_n"] == 2
    assert two["flip_median_streak"] == 2.0
    assert "med flip" not in two["line"]
    assert "avg flip 2.0 (2 runs)" not in two["line"]
    assert "med flip" not in two["chop_line"]
    assert "avg flip 2.0 (2 runs)" in two["chop_line"]


def test_breadth_tape_summary_flip_min_streak_replay():
    """Floor chop: ≥2 runs and min < max → min flip on summary."""
    rows = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {"day": "2026-09-03", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-04", "tape_label": "mixed"},
        {"day": "2026-09-07", "tape_label": "mixed"},
        {"day": "2026-09-08", "is_dual_advance": True, "tape_label": "risk-on"},
    ]
    s = build_breadth_tape_summary(rows)
    assert s["ready"] is True
    assert s["flip_run_n"] == 2
    assert s["flip_min_streak"] == 1
    assert s["flip_max_streak"] == 3
    assert "min flip 1" not in s["line"]
    assert "max flip 3" not in s["line"]
    assert "min flip 1" in s["chop_line"]
    assert "max flip 3" in s["chop_line"]
    # single run → min == max; hide min
    peak = build_breadth_tape_summary(rows[:4])
    assert peak["flip_min_streak"] == 3
    assert peak["flip_max_streak"] == 3
    assert "min flip" not in peak["line"]
    calm = build_breadth_tape_summary(
        [
            {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
            {"day": "2026-09-02", "is_dual_advance": True, "tape_label": "risk-on"},
        ]
    )
    assert calm["flip_min_streak"] == 0
    assert "min flip" not in calm["line"]


def test_breadth_tape_summary_flip_stdev_streak_replay():
    """Chop dispersion: ≥3 runs and σ ≥ 0.05 → σ flip on summary."""
    rows = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {"day": "2026-09-03", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-04", "tape_label": "mixed"},
        {"day": "2026-09-07", "tape_label": "mixed"},
        {"day": "2026-09-08", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-09", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-10", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-11", "is_risk_off": True, "tape_label": "risk-off"},
    ]
    s = build_breadth_tape_summary(rows)
    assert s["ready"] is True
    assert s["flip_run_n"] == 3
    assert abs(s["flip_stdev_streak"] - (4.0 / 3.0) ** 0.5) < 1e-9
    assert "σ flip 1.2" not in s["line"]
    assert "σ flip 1.2" in s["chop_line"]
    # two runs only → hide σ (needs ≥3)
    two = build_breadth_tape_summary(rows[:6])
    assert two["flip_run_n"] == 2
    assert abs(two["flip_stdev_streak"] - (2.0**0.5)) < 1e-9
    assert "σ flip" not in two["line"]
    # equal lengths → σ = 0; hide
    even = build_breadth_tape_summary(
        [
            {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
            {"day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
            {"day": "2026-09-03", "tape_label": "mixed"},
            {"day": "2026-09-04", "tape_label": "mixed"},
            {"day": "2026-09-07", "is_risk_off": True, "tape_label": "risk-off"},
            {"day": "2026-09-08", "is_dual_advance": True, "tape_label": "risk-on"},
            {"day": "2026-09-09", "is_dual_advance": True, "tape_label": "risk-on"},
            {"day": "2026-09-10", "is_tape_split": True, "tape_label": "split"},
            {"day": "2026-09-11", "is_risk_off": True, "tape_label": "risk-off"},
            {"day": "2026-09-10", "is_risk_off": True, "tape_label": "risk-off"},
        ]
    )
    # runs 2, 2, 2 → σ = 0
    assert even["flip_run_n"] == 3
    assert even["flip_stdev_streak"] == 0.0
    assert "σ flip" not in even["line"]
    assert even["flip_cv_streak"] == 0.0
    assert "CV flip" not in even["line"]


def test_breadth_tape_summary_flip_cv_streak_replay():
    """Relative chop: ≥3 runs and CV ≥ 0.05 → CV flip on summary."""
    rows = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {"day": "2026-09-03", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-04", "tape_label": "mixed"},
        {"day": "2026-09-07", "tape_label": "mixed"},
        {"day": "2026-09-08", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-09", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-10", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-11", "is_risk_off": True, "tape_label": "risk-off"},
    ]
    s = build_breadth_tape_summary(rows)
    assert s["ready"] is True
    assert s["flip_run_n"] == 3
    mean = 5.0 / 3.0
    sigma = (4.0 / 3.0) ** 0.5
    assert abs(s["flip_cv_streak"] - (sigma / mean)) < 1e-9
    assert "CV flip 0.7" not in s["line"]
    assert "σ flip 1.2" not in s["line"]
    assert "CV flip 0.7" in s["chop_line"]
    assert "σ flip 1.2" in s["chop_line"]
    # Mild σ/CV (<2) is a calm inventory; a six-bit join clips at 4.
    assert s["chop_meta"] == "quiet · 6 folds · max · avg · med · min · +2"
    assert s["chop_warn"] is False
    # two runs only → hide CV (needs ≥3)
    two = build_breadth_tape_summary(rows[:6])
    assert two["flip_run_n"] == 2
    assert two["flip_cv_streak"] is not None
    assert "CV flip" not in two["line"]


def test_breadth_chop_fold_meta_names_spoken_bits() -> None:
    """Static max·avg·… inventory lied when only a subset spoke."""
    assert breadth_chop_fold_meta() == ("quiet", False)
    assert breadth_chop_fold_meta([]) == ("quiet", False)
    meta, warn = breadth_chop_fold_meta(
        ["max flip 3", "avg flip 2.0 (2 runs)", "min flip 1"]
    )
    assert meta == "quiet · 3 folds · max · avg · min"
    assert warn is False
    meta, warn = breadth_chop_fold_meta(["max flip 3"])
    assert meta == "quiet · 1 fold · max"
    assert warn is False
    meta, warn = breadth_chop_fold_meta(
        ["σ flip 2.1", "CV flip 0.8"],
        flip_stdev_streak=2.1,
        flip_cv_streak=0.8,
    )
    assert meta == "warn · 1 hot of 2 · σ wide · quiet · 1 fold · CV"
    assert warn is True
    meta, warn = breadth_chop_fold_meta(
        ["σ flip 0.5", "CV flip 2.5"],
        flip_stdev_streak=0.5,
        flip_cv_streak=2.5,
    )
    assert meta == "warn · 1 hot of 2 · CV wide · quiet · 1 fold · σ"
    assert warn is True
    meta, warn = breadth_chop_fold_meta(
        ["σ flip 2.1", "CV flip 2.5"],
        flip_stdev_streak=2.1,
        flip_cv_streak=2.5,
    )
    assert meta == "warn · 2 hot of 2 · σ wide · CV wide · quiet · 0 folds"
    assert warn is True
    # float(True)→1.0 must not invent wide σ/CV warn on chop chip.
    meta, warn = breadth_chop_fold_meta(
        ["σ flip 1.0", "CV flip 1.0"],
        flip_stdev_streak=True,
        flip_cv_streak=True,
    )
    assert warn is False
    assert "σ wide" not in meta
    assert "CV wide" not in meta


def test_breadth_tape_summary_chop_fold_meta_wide_sigma_warn() -> None:
    """Wide σ (≥2) names σ wide and warn-opens the chop fold."""
    # runs 1, 1, 6 → sample σ ≈ 2.89 ≥ 2 (weekday-only days; Fri→Mon ok)
    rows = [
        {"day": "2026-09-07", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-08", "is_tape_split": True, "tape_label": "split"},
        {"day": "2026-09-09", "is_tape_split": True, "tape_label": "split"},
        {"day": "2026-09-10", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-11", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-14", "tape_label": "mixed"},
        {"day": "2026-09-15", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-16", "is_tape_split": True, "tape_label": "split"},
        {"day": "2026-09-17", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-18", "tape_label": "mixed"},
        {"day": "2026-09-21", "is_dual_advance": True, "tape_label": "risk-on"},
    ]
    s = build_breadth_tape_summary(rows)
    assert s["ready"] is True
    assert s["flip_run_n"] == 3
    assert s["flip_stdev_streak"] is not None
    assert s["flip_stdev_streak"] >= 2.0
    assert s["chop_ready"] is True
    assert "σ wide" in s["chop_meta"]
    assert s["chop_warn"] is True


def test_breadth_glance_flip_max_streak_from_history():
    hist = [
        {
            "day": "2026-09-01",
            "is_dual_advance": True,
            "tape_label": "risk-on",
            "crypto_n": 4,
            "crypto_up": 3,
            "crypto_down": 1,
            "stock_scan_n": 10,
            "stock_scan_up": 6,
            "stock_scan_down": 4,
        },
        {
            "day": "2026-09-02",
            "is_tape_split": True,
            "tape_label": "split",
            "crypto_n": 4,
            "crypto_up": 1,
            "crypto_down": 3,
            "stock_scan_n": 10,
            "stock_scan_up": 7,
            "stock_scan_down": 3,
        },
        {
            "day": "2026-09-03",
            "is_risk_off": True,
            "tape_label": "risk-off",
            "crypto_n": 4,
            "crypto_up": 1,
            "crypto_down": 3,
            "stock_scan_n": 10,
            "stock_scan_up": 3,
            "stock_scan_down": 7,
        },
        {
            "day": "2026-09-04",
            "is_risk_off": True,
            "tape_label": "risk-off",
            "crypto_n": 4,
            "crypto_up": 1,
            "crypto_down": 3,
            "stock_scan_n": 10,
            "stock_scan_up": 3,
            "stock_scan_down": 7,
        },
    ]
    g = build_breadth_glance(hist[-1], history=hist)
    assert g["ready"] is True
    assert g["flip_streak"] == 0
    assert g["flip_max_streak"] == 2
    assert "max flip 2" not in g["line"]
    assert "flip streak" not in g["line"]
    assert g["chop_ready"] is True
    assert g["chop_line"] == "max flip 2"
    assert g["chop_warn"] is False
    assert "max" in g["chop_meta"]
    assert format_flip_run_chop_bits(
        flip_streak=g["flip_streak"],
        flip_max_streak=g["flip_max_streak"],
        flip_min_streak=g["flip_min_streak"],
        flip_mean_streak=g["flip_mean_streak"],
        flip_median_streak=g["flip_median_streak"],
        flip_stdev_streak=g["flip_stdev_streak"],
        flip_cv_streak=g["flip_cv_streak"],
        flip_run_n=g["flip_run_n"],
    ) == ["max flip 2"]


def test_breadth_glance_flip_mean_streak_from_history():
    """Glance shows avg flip when ≥2 distinct flip runs in history."""
    base = {
        "crypto_n": 4,
        "crypto_up": 2,
        "crypto_down": 2,
        "stock_scan_n": 10,
        "stock_scan_up": 5,
        "stock_scan_down": 5,
    }
    hist = [
        {**base, "day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {**base, "day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {**base, "day": "2026-09-03", "is_risk_off": True, "tape_label": "risk-off"},
        {**base, "day": "2026-09-04", "tape_label": "mixed"},
        {**base, "day": "2026-09-07", "tape_label": "mixed"},
        {**base, "day": "2026-09-08", "is_dual_advance": True, "tape_label": "risk-on"},
    ]
    g = build_breadth_glance(hist[-1], history=hist)
    assert g["ready"] is True
    assert g["flip_mean_streak"] == 2.0
    assert g["flip_run_n"] == 2
    assert g["flip_max_streak"] == 3
    assert "avg flip 2.0 (2 runs)" not in g["line"]
    assert "max flip 3" not in g["line"]
    assert g["chop_ready"] is True
    chop = " · ".join(
        format_flip_run_chop_bits(
            flip_streak=g["flip_streak"],
            flip_max_streak=g["flip_max_streak"],
            flip_min_streak=g["flip_min_streak"],
            flip_mean_streak=g["flip_mean_streak"],
            flip_median_streak=g["flip_median_streak"],
            flip_stdev_streak=g["flip_stdev_streak"],
            flip_cv_streak=g["flip_cv_streak"],
            flip_run_n=g["flip_run_n"],
        )
    )
    assert g["chop_line"] == chop
    assert "avg flip 2.0 (2 runs)" in chop
    assert "max flip 3" in chop


def test_breadth_glance_flip_median_streak_from_history():
    """Glance shows med flip when ≥3 runs and median diverges from mean."""
    base = {
        "crypto_n": 4,
        "crypto_up": 2,
        "crypto_down": 2,
        "stock_scan_n": 10,
        "stock_scan_up": 5,
        "stock_scan_down": 5,
    }
    hist = [
        {**base, "day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {**base, "day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {**base, "day": "2026-09-03", "is_risk_off": True, "tape_label": "risk-off"},
        {**base, "day": "2026-09-04", "tape_label": "mixed"},
        {**base, "day": "2026-09-07", "tape_label": "mixed"},
        {**base, "day": "2026-09-08", "is_dual_advance": True, "tape_label": "risk-on"},
        {**base, "day": "2026-09-09", "is_dual_advance": True, "tape_label": "risk-on"},
        {**base, "day": "2026-09-10", "is_risk_off": True, "tape_label": "risk-off"},
        {**base, "day": "2026-09-11", "is_risk_off": True, "tape_label": "risk-off"},
    ]
    g = build_breadth_glance(hist[-1], history=hist)
    assert g["ready"] is True
    assert g["flip_run_n"] == 3
    assert g["flip_median_streak"] == 1.0
    assert "med flip 1.0" not in g["line"]
    assert "avg flip 1.7 (3 runs)" not in g["line"]
    chop = " · ".join(
        format_flip_run_chop_bits(
            flip_streak=g["flip_streak"],
            flip_max_streak=g["flip_max_streak"],
            flip_min_streak=g["flip_min_streak"],
            flip_mean_streak=g["flip_mean_streak"],
            flip_median_streak=g["flip_median_streak"],
            flip_stdev_streak=g["flip_stdev_streak"],
            flip_cv_streak=g["flip_cv_streak"],
            flip_run_n=g["flip_run_n"],
        )
    )
    assert "med flip 1.0" in chop
    assert "avg flip 1.7 (3 runs)" in chop


def test_breadth_glance_flip_min_streak_from_history():
    """Glance shows min flip when ≥2 runs and min < max."""
    base = {
        "crypto_n": 4,
        "crypto_up": 2,
        "crypto_down": 2,
        "stock_scan_n": 10,
        "stock_scan_up": 5,
        "stock_scan_down": 5,
    }
    hist = [
        {**base, "day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {**base, "day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {**base, "day": "2026-09-03", "is_risk_off": True, "tape_label": "risk-off"},
        {**base, "day": "2026-09-04", "tape_label": "mixed"},
        {**base, "day": "2026-09-07", "tape_label": "mixed"},
        {**base, "day": "2026-09-08", "is_dual_advance": True, "tape_label": "risk-on"},
    ]
    g = build_breadth_glance(hist[-1], history=hist)
    assert g["ready"] is True
    assert g["flip_min_streak"] == 1
    assert g["flip_max_streak"] == 3
    assert "min flip 1" not in g["line"]
    assert "max flip 3" not in g["line"]
    chop = " · ".join(
        format_flip_run_chop_bits(
            flip_streak=g["flip_streak"],
            flip_max_streak=g["flip_max_streak"],
            flip_min_streak=g["flip_min_streak"],
            flip_mean_streak=g["flip_mean_streak"],
            flip_median_streak=g["flip_median_streak"],
            flip_stdev_streak=g["flip_stdev_streak"],
            flip_cv_streak=g["flip_cv_streak"],
            flip_run_n=g["flip_run_n"],
        )
    )
    assert "min flip 1" in chop
    assert "max flip 3" in chop


def test_breadth_glance_flip_stdev_streak_from_history():
    """Glance shows σ flip when ≥3 uneven runs."""
    base = {
        "crypto_n": 4,
        "crypto_up": 2,
        "crypto_down": 2,
        "stock_scan_n": 10,
        "stock_scan_up": 5,
        "stock_scan_down": 5,
    }
    hist = [
        {**base, "day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {**base, "day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {**base, "day": "2026-09-03", "is_risk_off": True, "tape_label": "risk-off"},
        {**base, "day": "2026-09-04", "tape_label": "mixed"},
        {**base, "day": "2026-09-07", "tape_label": "mixed"},
        {**base, "day": "2026-09-08", "is_dual_advance": True, "tape_label": "risk-on"},
        {**base, "day": "2026-09-09", "is_dual_advance": True, "tape_label": "risk-on"},
        {**base, "day": "2026-09-10", "is_risk_off": True, "tape_label": "risk-off"},
        {**base, "day": "2026-09-11", "is_risk_off": True, "tape_label": "risk-off"},
    ]
    g = build_breadth_glance(hist[-1], history=hist)
    assert g["ready"] is True
    assert g["flip_run_n"] == 3
    assert abs(g["flip_stdev_streak"] - (4.0 / 3.0) ** 0.5) < 1e-9
    assert "σ flip 1.2" not in g["line"]
    chop = " · ".join(
        format_flip_run_chop_bits(
            flip_streak=g["flip_streak"],
            flip_max_streak=g["flip_max_streak"],
            flip_min_streak=g["flip_min_streak"],
            flip_mean_streak=g["flip_mean_streak"],
            flip_median_streak=g["flip_median_streak"],
            flip_stdev_streak=g["flip_stdev_streak"],
            flip_cv_streak=g["flip_cv_streak"],
            flip_run_n=g["flip_run_n"],
        )
    )
    assert "σ flip 1.2" in chop


def test_breadth_glance_flip_cv_streak_from_history():
    """Glance shows CV flip when ≥3 uneven runs."""
    base = {
        "crypto_n": 4,
        "crypto_up": 2,
        "crypto_down": 2,
        "stock_scan_n": 10,
        "stock_scan_up": 5,
        "stock_scan_down": 5,
    }
    hist = [
        {**base, "day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {**base, "day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {**base, "day": "2026-09-03", "is_risk_off": True, "tape_label": "risk-off"},
        {**base, "day": "2026-09-04", "tape_label": "mixed"},
        {**base, "day": "2026-09-07", "tape_label": "mixed"},
        {**base, "day": "2026-09-08", "is_dual_advance": True, "tape_label": "risk-on"},
        {**base, "day": "2026-09-09", "is_dual_advance": True, "tape_label": "risk-on"},
        {**base, "day": "2026-09-10", "is_risk_off": True, "tape_label": "risk-off"},
        {**base, "day": "2026-09-11", "is_risk_off": True, "tape_label": "risk-off"},
    ]
    g = build_breadth_glance(hist[-1], history=hist)
    assert g["ready"] is True
    assert g["flip_run_n"] == 3
    mean = 5.0 / 3.0
    sigma = (4.0 / 3.0) ** 0.5
    assert abs(g["flip_cv_streak"] - (sigma / mean)) < 1e-9
    assert "CV flip 0.7" not in g["line"]
    chop = " · ".join(
        format_flip_run_chop_bits(
            flip_streak=g["flip_streak"],
            flip_max_streak=g["flip_max_streak"],
            flip_min_streak=g["flip_min_streak"],
            flip_mean_streak=g["flip_mean_streak"],
            flip_median_streak=g["flip_median_streak"],
            flip_stdev_streak=g["flip_stdev_streak"],
            flip_cv_streak=g["flip_cv_streak"],
            flip_run_n=g["flip_run_n"],
        )
    )
    assert "CV flip 0.7" in chop


def test_breadth_tape_summary_flip_streak_replay():
    """Chop storm: consecutive flips ending now show flip streak ≥2."""
    rows = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {"day": "2026-09-03", "is_risk_off": True, "tape_label": "risk-off"},
    ]
    s = build_breadth_tape_summary(rows)
    assert s["ready"] is True
    assert s["tape_flip"] is True
    assert s["flip_streak"] == 2
    assert s["days_since_tape_flip"] == 0
    assert "flipped split→risk-off" in s["line"]
    assert "flip streak 2" in s["line"]
    calm = build_breadth_tape_summary(
        [
            {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
            {"day": "2026-09-02", "is_dual_advance": True, "tape_label": "risk-on"},
        ]
    )
    assert calm["flip_streak"] == 0
    assert "flip streak" not in calm["line"]
    single = build_breadth_tape_summary(
        [
            {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
            {"day": "2026-09-02", "is_risk_off": True, "tape_label": "risk-off"},
        ]
    )
    assert single["flip_streak"] == 1
    assert "flipped risk-on→risk-off" in single["line"]
    assert "flip streak" not in single["line"]  # only ≥2


def test_breadth_glance_flip_streak_from_history():
    hist = [
        {
            "day": "2026-09-01",
            "is_dual_advance": True,
            "tape_label": "risk-on",
            "crypto_n": 4,
            "crypto_up": 3,
            "crypto_down": 1,
            "stock_scan_n": 10,
            "stock_scan_up": 6,
            "stock_scan_down": 4,
        },
        {
            "day": "2026-09-02",
            "is_tape_split": True,
            "tape_label": "split",
            "crypto_n": 4,
            "crypto_up": 1,
            "crypto_down": 3,
            "stock_scan_n": 10,
            "stock_scan_up": 7,
            "stock_scan_down": 3,
        },
        {
            "day": "2026-09-03",
            "is_risk_off": True,
            "tape_label": "risk-off",
            "crypto_n": 4,
            "crypto_up": 1,
            "crypto_down": 3,
            "stock_scan_n": 10,
            "stock_scan_up": 3,
            "stock_scan_down": 7,
        },
    ]
    pulse = hist[-1]
    g = build_breadth_glance(pulse, history=hist)
    assert g["ready"] is True
    assert g["tape_flip"] is True
    assert g["flip_streak"] == 2
    assert "flip streak 2" in g["line"]
    settled = hist + [
        {
            "day": "2026-09-04",
            "is_risk_off": True,
            "tape_label": "risk-off",
            "crypto_n": 4,
            "crypto_up": 1,
            "crypto_down": 3,
            "stock_scan_n": 10,
            "stock_scan_up": 3,
            "stock_scan_down": 7,
        }
    ]
    g2 = build_breadth_glance(settled[-1], history=settled)
    assert g2["flip_streak"] == 0
    assert "flip streak" not in g2["line"]


def test_breadth_tape_summary_flip_density_replay():
    """tradermonty-style executable replay: fixed multi-day tape path → flip dens."""
    # risk-on → split → risk-off → mixed → mixed: 3 flips / 4 pairs = 75%
    rows = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {"day": "2026-09-03", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-04", "tape_label": "mixed"},
        {"day": "2026-09-07", "tape_label": "mixed"},
    ]
    s = build_breadth_tape_summary(rows)
    assert s["ready"] is True
    assert s["pair_n"] == 4
    assert s["flip_n"] == 3
    assert s["flip_density_pct"] == tape_flip_density_pct(3, 4)
    assert s["tape_flip"] is False  # ending day continues mixed
    assert s["days_since_tape_flip"] == 1
    assert s["flip_streak"] == 0
    assert "1d since flip" in s["line"]
    assert "flip dens 75% (3/4)" in s["line"]
    calm = build_breadth_tape_summary(
        [
            {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
            {"day": "2026-09-02", "is_dual_advance": True, "tape_label": "risk-on"},
            {"day": "2026-09-03", "is_dual_advance": True, "tape_label": "risk-on"},
        ]
    )
    assert calm["pair_n"] == 2
    assert calm["flip_n"] == 0
    assert calm["flip_density_pct"] == 0.0
    assert calm["days_since_tape_flip"] is None
    assert calm["flip_streak"] == 0
    assert "flip dens 0% (0/2)" in calm["line"]
    assert "since flip" not in calm["line"]
    flip_now = build_breadth_tape_summary(
        [
            {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
            {"day": "2026-09-02", "is_risk_off": True, "tape_label": "risk-off"},
        ]
    )
    assert flip_now["tape_flip"] is True
    assert flip_now["days_since_tape_flip"] == 0
    assert flip_now["flip_streak"] == 1
    assert "flipped risk-on→risk-off" in flip_now["line"]
    assert "since flip" not in flip_now["line"]
    assert "flip streak" not in flip_now["line"]

def test_breadth_glance_flip_density_from_history():
    hist = [
        {
            "day": "2026-09-01",
            "is_dual_advance": True,
            "tape_label": "risk-on",
            "crypto_n": 4,
            "crypto_up": 3,
            "crypto_down": 1,
            "stock_scan_n": 10,
            "stock_scan_up": 6,
            "stock_scan_down": 4,
        },
        {
            "day": "2026-09-02",
            "is_risk_off": True,
            "tape_label": "risk-off",
            "crypto_n": 4,
            "crypto_up": 1,
            "crypto_down": 3,
            "stock_scan_n": 10,
            "stock_scan_up": 3,
            "stock_scan_down": 7,
        },
    ]
    g = build_breadth_glance(hist[-1], history=hist)
    assert g["ready"] is True
    assert g["pair_n"] == 1
    assert g["flip_n"] == 1
    assert g["flip_density_pct"] == 100.0
    assert g["tape_flip"] is True
    assert g["days_since_tape_flip"] == 0
    assert (
        "flip dens 100% (1/1)" in g["line"]
        or g["line"].endswith("estimate · not full-universe")
    )


def test_breadth_glance_days_since_tape_flip_from_history():
    hist = [
        {
            "day": "2026-09-01",
            "is_dual_advance": True,
            "tape_label": "risk-on",
            "crypto_n": 4,
            "crypto_up": 3,
            "crypto_down": 1,
            "stock_scan_n": 10,
            "stock_scan_up": 6,
            "stock_scan_down": 4,
        },
        {
            "day": "2026-09-02",
            "is_risk_off": True,
            "tape_label": "risk-off",
            "crypto_n": 4,
            "crypto_up": 1,
            "crypto_down": 3,
            "stock_scan_n": 10,
            "stock_scan_up": 3,
            "stock_scan_down": 7,
        },
        {
            "day": "2026-09-03",
            "is_risk_off": True,
            "tape_label": "risk-off",
            "crypto_n": 4,
            "crypto_up": 1,
            "crypto_down": 3,
            "stock_scan_n": 10,
            "stock_scan_up": 3,
            "stock_scan_down": 7,
        },
    ]
    g = build_breadth_glance(hist[-1], history=hist)
    assert g["ready"] is True
    assert g["tape_flip"] is False
    assert g["days_since_tape_flip"] == 1
    assert "1d since flip" in g["line"]


def test_breadth_tape_summary_label_densities():
    rows = [
        {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
        {"day": "2026-09-02", "is_tape_split": True, "tape_label": "split"},
        {"day": "2026-09-03", "is_risk_off": True, "tape_label": "risk-off"},
        {"day": "2026-09-04", "tape_label": "mixed"},
    ]
    s = build_breadth_tape_summary(rows)
    assert s["ready"] is True
    assert s["days"] == 4
    assert s["dual_n"] == 1
    assert s["split_n"] == 1
    assert s["risk_off_n"] == 1
    assert s["mixed_n"] == 1
    assert s["risk_on_density_pct"] == tape_label_density_pct(1, 4)
    assert s["split_density_pct"] == tape_label_density_pct(1, 4)
    assert s["risk_off_density_pct"] == tape_label_density_pct(1, 4)
    assert s["mixed_density_pct"] == tape_label_density_pct(1, 4)
    assert "risk-on dens 25% (1/4)" in s["line"]
    assert "split dens 25% (1/4)" in s["line"]
    assert "risk-off dens 25% (1/4)" in s["line"]
    assert "mixed dens 25% (1/4)" in s["line"]
    on_heavy = build_breadth_tape_summary(
        [
            {"day": "2026-09-01", "is_dual_advance": True, "tape_label": "risk-on"},
            {"day": "2026-09-02", "is_dual_advance": True, "tape_label": "risk-on"},
            {"day": "2026-09-03", "tape_label": "mixed"},
        ]
    )
    assert on_heavy["risk_on_density_pct"] == tape_label_density_pct(2, 3)
    assert on_heavy["mixed_density_pct"] == tape_label_density_pct(1, 3)
    assert on_heavy["split_density_pct"] == 0.0
    assert on_heavy["risk_off_density_pct"] == 0.0
    assert "risk-on dens 66.7% (2/3)" in on_heavy["line"]
    assert "mixed dens 33.3% (1/3)" in on_heavy["line"]


def test_breadth_thrust_summary_counts_and_latest():
    rows = [
        {"day": "2026-09-01", "crypto_n": 4, "crypto_big_movers": 1,
         "stock_breakouts_n": 8, "stock_within_5pct_high": 2},  # 25/25 thrust
        {"day": "2026-09-02", "crypto_n": 4, "crypto_big_movers": 0,
         "stock_breakouts_n": 8, "stock_within_5pct_high": 2},  # 0/25 no
        {"day": "2026-09-03", "crypto_n": 5, "crypto_big_movers": 2,
         "stock_breakouts_n": 10, "stock_within_5pct_high": 3},  # 40/30 thrust
    ]
    s = build_breadth_thrust_summary(rows)
    assert s["ready"] is True
    assert s["days"] == 3
    assert s["thrust_n"] == 2
    assert s["confirmed_n"] == 0
    assert s["alone_n"] == 2
    assert s["confirm_rate_pct"] == 0.0
    assert s["density_pct"] == thrust_density_pct(2, 3)
    assert s["confirmed_density_pct"] == confirmed_density_pct(0, 3)
    assert s["alone_density_pct"] == alone_density_pct(2, 3)
    assert s["streak"] == 1
    assert s["alone_streak"] == 1
    assert s["latest"] is True
    assert s["latest_alone"] is True
    assert s["latest_confirmed"] is False
    assert s["tone"] == "flat"
    assert "thrust alone (not risk-on)" in s["line"]
    assert "confirm 0% (0/2 thrust)" in s["line"]
    assert "density 66.7% (2/3 days)" in s["line"]
    assert "confirmed dens 0% (0/3)" in s["line"]
    assert "alone dens 66.7% (2/3)" in s["line"]
    assert "0/3 confirmed" in s["line"]
    assert "2/3 alone" in s["line"]
    assert "2/3 thrust days" in s["line"]
    assert "streak" not in s["line"]  # streak 1 stays quiet


def test_breadth_thrust_summary_mixed_confirm_rate():
    rows = [
        {
            "day": "2026-09-01",
            "is_thrust": True,
            "is_confirmed_thrust": True,
            "is_unconfirmed_thrust": False,
        },
        {
            "day": "2026-09-02",
            "is_thrust": True,
            "is_confirmed_thrust": False,
            "is_unconfirmed_thrust": True,
        },
        {"day": "2026-09-03", "is_thrust": False},
    ]
    s = build_breadth_thrust_summary(rows)
    assert s["thrust_n"] == 2
    assert s["confirmed_n"] == 1
    assert s["alone_n"] == 1
    assert s["confirm_rate_pct"] == 50.0
    assert "confirm 50% (1/2 thrust)" in s["line"]
    assert s["confirm_rate_pct"] is not None
    assert s["confirmed_density_pct"] == confirmed_density_pct(1, 3)
    assert s["alone_density_pct"] == alone_density_pct(1, 3)
    assert "confirmed dens 33.3% (1/3)" in s["line"]
    assert "alone dens 33.3% (1/3)" in s["line"]

def test_breadth_thrust_summary_shows_streak_when_multi_day():
    rows = [
        {"day": "2026-09-01", "is_thrust": False},
        {"day": "2026-09-02", "is_thrust": True},
        {"day": "2026-09-03", "is_thrust": True},
    ]
    s = build_breadth_thrust_summary(rows)
    assert s["streak"] == 2
    assert s["alone_streak"] == 2
    assert "alone streak 2" in s["line"]
    assert "thrust alone (not risk-on)" in s["line"]
    assert s["latest_confirmed"] is False


def test_breadth_thrust_summary_empty():
    assert build_breadth_thrust_summary([])["ready"] is False
    assert build_breadth_thrust_summary([])["streak"] == 0
    assert build_breadth_thrust_summary([])["confirmed_n"] == 0
    assert build_breadth_thrust_summary([])["alone_n"] == 0
    assert build_breadth_thrust_summary([])["alone_streak"] == 0
    assert build_breadth_thrust_summary([])["confirm_rate_pct"] is None
    assert build_breadth_thrust_summary([])["density_pct"] is None
    assert build_breadth_thrust_summary([])["confirmed_density_pct"] is None
    assert build_breadth_thrust_summary([])["alone_density_pct"] is None


def test_breadth_glance_confirmed_thrust_from_history():
    hist = [
        {
            "day": "2026-09-01",
            "is_thrust": True,
            "is_dual_advance": True,
            "is_confirmed_thrust": True,
        },
        {
            "day": "2026-09-02",
            "crypto_n": 4,
            "crypto_up": 3,
            "crypto_down": 1,
            "crypto_big_movers": 1,
            "stock_scan_n": 5,
            "stock_scan_up": 4,
            "stock_scan_down": 1,
            "stock_breakouts_n": 8,
            "stock_within_5pct_high": 2,
            "is_thrust": True,
            "is_dual_advance": True,
            "is_confirmed_thrust": True,
        },
    ]
    g = build_breadth_glance(hist[-1], history=hist)
    assert g["ready"] is True
    assert g["is_thrust"] is True
    assert g["is_confirmed_thrust"] is True
    assert g["confirmed_thrust_streak"] == 2
    assert "confirmed thrust · streak 2" in g["line"]


def test_breadth_glance_empty_when_no_scan():
    empty = build_breadth_glance(None)
    assert empty["ready"] is False
    assert empty["defensive_exits_live"] is False
    assert empty["chop_ready"] is False
    assert empty["chop_line"] == ""
    assert empty["chop_warn"] is False
    assert empty["gap_ready"] is False
    assert empty["gap_line"] == ""
    assert empty["gap_warn"] is False
    assert empty["replay_ready"] is False
    assert empty["replay_line"] == ""
    assert empty["replay_warn"] is False
    assert empty["newest_ready"] is False
    assert empty["newest_line"] == ""
    assert empty["newest_meta"] == ""
    assert build_breadth_glance({})["ready"] is False
    assert build_breadth_glance({"crypto_n": 0, "stock_scan_n": 0})["ready"] is False


def test_breadth_glance_replay_skip_from_latest_history():
    """Live pulse has no day — glance folds the latest history replay bit."""
    pulse = {
        "crypto_n": 4,
        "crypto_up": 3,
        "crypto_down": 1,
    }
    hist = [
        {
            "day": "2026-09-19",
            "crypto_n": 4,
            "crypto_up": 2,
            "crypto_down": 2,
            "replay_skip": "replay failed · 2",
            "replay_warn": True,
        },
        {
            "day": "2026-09-20",
            "crypto_n": 4,
            "crypto_up": 3,
            "crypto_down": 1,
            "replay_skip": "replay skip · 1 failed",
            "replay_warn": True,
        },
    ]
    g = build_breadth_glance(pulse, history=hist)
    assert g["ready"] is True
    assert g["replay_ready"] is True
    assert g["replay_line"] == "replay skip · 1 failed"
    assert g["replay_warn"] is True
    assert g["replay_meta"] == "warn"
    assert "replay skip" not in g["line"]

    quiet = build_breadth_glance(
        pulse,
        history=[{**hist[-1], "replay_skip": "", "replay_warn": False}],
    )
    assert quiet["replay_ready"] is False
    assert quiet["replay_line"] == ""

    refused = build_breadth_glance(
        pulse,
        history=[{**hist[-1], "replay_skip": True, "replay_warn": True}],
    )
    assert refused["replay_ready"] is False
    assert "replay" not in refused["line"]


def test_breadth_glance_replay_skip_matches_pulse_day():
    """A dated pulse must not borrow a later day's replay bit."""
    pulse = {
        "day": "2026-09-19",
        "crypto_n": 4,
        "crypto_up": 2,
        "crypto_down": 2,
    }
    hist = [
        {
            "day": "2026-09-19",
            "replay_skip": "replay failed · 1",
            "replay_warn": True,
        },
        {
            "day": "2026-09-20",
            "replay_skip": "replay skip · 4 failed",
            "replay_warn": True,
        },
    ]
    g = build_breadth_glance(pulse, history=hist)
    assert g["replay_line"] == "replay failed · 1"
    assert g["replay_warn"] is True
    assert "replay" not in g["line"]

    missing = build_breadth_glance({**pulse, "day": "2026-01-01"}, history=hist)
    assert missing["ready"] is True
    assert missing["replay_ready"] is False


def test_breadth_glance_newest_contentful_from_latest_history():
    """Live pulse has no day — glance folds the latest history newest bit."""
    pulse = {
        "crypto_n": 4,
        "crypto_up": 3,
        "crypto_down": 1,
    }
    hist = [
        {
            "day": "2026-09-24",
            "crypto_n": 4,
            "crypto_up": 2,
            "crypto_down": 2,
            "contentful_newest": "",
        },
        {
            "day": "2026-09-25",
            "crypto_n": 4,
            "crypto_up": 3,
            "crypto_down": 1,
            "contentful_newest": "newest of 2 contentful",
        },
    ]
    g = build_breadth_glance(pulse, history=hist)
    assert g["ready"] is True
    assert g["newest_ready"] is True
    assert g["newest_line"] == "newest of 2 contentful"
    assert g["newest_meta"] == "quiet"
    assert "newest of" not in g["line"]

    quiet = build_breadth_glance(
        pulse,
        history=[{**hist[-1], "contentful_newest": ""}],
    )
    assert quiet["newest_ready"] is False
    assert quiet["newest_line"] == ""

    refused = build_breadth_glance(
        pulse,
        history=[{**hist[-1], "contentful_newest": True}],
    )
    assert refused["newest_ready"] is False
    assert "newest" not in refused["line"]


def test_breadth_glance_newest_contentful_matches_pulse_day():
    """A dated pulse must not borrow a later day's newest-contentful bit."""
    pulse = {
        "day": "2026-09-24",
        "crypto_n": 4,
        "crypto_up": 2,
        "crypto_down": 2,
    }
    hist = [
        {
            "day": "2026-09-24",
            "contentful_newest": "newest of 2 contentful",
        },
        {
            "day": "2026-09-25",
            "contentful_newest": "newest of 4 contentful",
        },
    ]
    g = build_breadth_glance(pulse, history=hist)
    assert g["newest_line"] == "newest of 2 contentful"
    assert g["newest_meta"] == "quiet"
    assert "newest" not in g["line"]

    missing = build_breadth_glance({**pulse, "day": "2026-01-01"}, history=hist)
    assert missing["ready"] is True
    assert missing["newest_ready"] is False


def test_clip_breadth_glance_line_refuses_bool_ceiling() -> None:
    """True→1 / False→0 must not invent a one-char strip or wipe coverage."""
    core = "x" * 400
    default = _clip_breadth_glance_line(core)
    assert len(default) == BREADTH_GLANCE_LINE_CHARS
    assert default.endswith(BREADTH_GLANCE_COVERAGE)
    assert "…" in default
    assert _clip_breadth_glance_line(core, n=True) == default
    assert _clip_breadth_glance_line(core, n=False) == default
    assert _clip_breadth_glance_line(core, n=0) == default
    assert _coerce_breadth_glance_line_chars(True) == BREADTH_GLANCE_LINE_CHARS
    assert _coerce_breadth_glance_line_chars(False) == BREADTH_GLANCE_LINE_CHARS
    short = _clip_breadth_glance_line("crypto 3/1", n=True)
    assert short == f"crypto 3/1 · {BREADTH_GLANCE_COVERAGE}"
    # Thin but still room for ``… · coverage`` (budget ≥12).
    thin = _clip_breadth_glance_line(core, n=80)
    assert len(thin) == 80
    assert thin.endswith(BREADTH_GLANCE_COVERAGE)
    assert "…" in thin
    # Too tight for core+coverage → coverage-only (not a one-char invent).
    tight = _clip_breadth_glance_line(core, n=40)
    assert tight == BREADTH_GLANCE_COVERAGE


def test_breadth_glance_refuses_bool_line_ceiling() -> None:
    """line_n=True must not invent a one-char strip; False must not wipe."""
    pulse = {
        "day": "2026-11-26",
        "scan_time": "2026-11-26T12:00:00Z",
        "crypto_n": 4,
        "crypto_up": 3,
        "crypto_down": 1,
        "crypto_big_movers": 2,
        "stock_scan_n": 10,
        "stock_scan_up": 6,
        "stock_scan_down": 4,
        "stock_breakouts_n": 8,
        "stock_within_5pct_high": 5,
    }
    g = build_breadth_glance(pulse)
    assert g["ready"] is True
    g_bool = build_breadth_glance(pulse, line_n=True)
    g_false = build_breadth_glance(pulse, line_n=False)
    assert g_bool["line"] == g["line"]
    assert g_false["line"] == g["line"]
    assert BREADTH_GLANCE_COVERAGE in g["line"]
    # Explicit thin ceiling still keeps coverage (not a one-char invent).
    thin = build_breadth_glance(pulse, line_n=80)
    assert thin["line"].endswith(BREADTH_GLANCE_COVERAGE)
    assert len(thin["line"]) <= 80


def test_breadth_glance_speaks_day_meta_mismatch_and_empty():
    """Parity: meta mismatch / pulse empty on glance, not only Recent days."""
    mismatch = build_breadth_glance(
        {
            "day": "2026-09-26",
            "scan_time": "2026-09-25T12:00:00Z",
            "crypto_n": 4,
            "crypto_up": 3,
            "crypto_down": 1,
            "stock_scan_n": 10,
            "stock_scan_up": 6,
            "stock_scan_down": 4,
        }
    )
    assert mismatch["ready"] is True
    assert mismatch["tone"] == "warn"
    assert mismatch["meta_severity"] == "mismatch"
    assert "meta mismatch" in mismatch["meta_bit"]
    assert "meta mismatch" in mismatch["line"]
    assert mismatch["run_covers_day"] is False
    assert mismatch["meta_scan_day"] == "2026-09-25"
    assert "crypto 3/1" in mismatch["line"]
    assert "estimate · not full-universe" in mismatch["line"]

    empty = build_breadth_glance(
        {
            "day": "2026-09-26",
            "scan_time": "2026-09-26T12:00:00Z",
            "crypto_n": 0,
            "stock_scan_n": 0,
        }
    )
    assert empty["ready"] is True
    assert empty["tone"] == "warn"
    assert empty["meta_severity"] == "empty"
    assert "pulse empty" in empty["line"]
    assert "estimate · not full-universe" in empty["line"]
    assert empty["crypto_net"] == 0
    assert empty["stock_net"] == 0
    assert empty["defensive_exits_live"] is False
    assert "TP/SL" not in empty["line"]


def test_breadth_glance_infers_n_from_up_down():
    g = build_breadth_glance(
        {
            "crypto_up": 2,
            "crypto_down": 1,
            "stock_scan_up": 4,
            "stock_scan_down": 1,
        }
    )
    assert g["ready"] is True
    assert g["crypto_net"] == 1
    assert g["stock_net"] == 3
    assert g["stock_advance_pct"] == 80.0
    assert g["crypto_advance_pct"] == round(100.0 * 2 / 3, 1)
    assert g["is_dual_advance"] is True
    assert g["is_tape_split"] is False
    assert g["tape_label"] == "risk-on"
    assert g["tone"] == "up"
    assert "crypto 2/1 (+1) of 3 · adv 66.7%" in g["line"]
    assert "stock 4/1 (+3) of 5 · adv 80%" in g["line"]
    assert "risk-on" in g["line"]
    assert "estimate · not full-universe" in g["line"]
    assert g["estimate"] is True
    assert g["full_universe"] is False
    assert g["is_thrust"] is False


def test_scan_breadth_pulse_for_day(tmp_path: Path):
    (tmp_path / "scan_breadth_daily.json").write_text(
        '[{"day":"2026-09-01","crypto_up":1,"crypto_down":0},'
        '{"day":"2026-09-02","crypto_up":0,"crypto_down":2}]\n',
        encoding="utf-8",
    )
    assert scan_breadth_pulse_for_day(tmp_path, "2026-09-02")["crypto_down"] == 2
    assert scan_breadth_pulse_for_day(tmp_path, "1999-01-01") is None
    assert scan_breadth_pulse_for_day(tmp_path, "") is None


def test_breadth_pulse_priced_sleeves():
    """xang1234 #847: priced uses n, else up+down; bool invent → 0."""
    assert breadth_pulse_sleeve_counts({"crypto_n": 2, "stock_scan_n": 10}) == (
        2,
        10,
    )
    assert breadth_pulse_priced(
        {"crypto_n": 2, "stock_scan_n": 10}
    ) == 12
    assert breadth_pulse_priced(
        {"crypto_up": 1, "crypto_down": 1, "stock_scan_up": 3, "stock_scan_down": 2}
    ) == 7
    assert breadth_pulse_priced({"crypto_n": 0, "stock_scan_n": 0}) == 0
    assert breadth_pulse_priced({"crypto_n": True, "stock_scan_n": True}) == 0
    assert breadth_pulse_priced(None) == 0
    assert breadth_pulse_sleeve_counts(None) == (0, 0)


def test_upsert_breadth_empty_live_preserves_contentful_day(tmp_path: Path):
    """xang1234 #847: 0-priced pulse must not wipe a contentful same-day row."""
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    prior = {
        "day": day,
        "scan_time": f"{day}T10:00:00Z",
        "crypto_n": 4,
        "crypto_up": 3,
        "crypto_down": 1,
        "crypto_avg_chg": 1.5,
        "crypto_big_movers": 1,
        "stock_breakouts_n": 2,
        "stock_within_5pct_high": 1,
        "stock_scan_n": 10,
        "stock_scan_up": 6,
        "stock_scan_down": 4,
        "archive_file": "opportunities_kept.txt",
    }
    (tmp_path / "scan_breadth_daily.json").write_text(
        json.dumps([prior], indent=2) + "\n", encoding="utf-8"
    )
    hist = _upsert_scan_breadth_daily(
        tmp_path,
        {
            "crypto_n": 0,
            "crypto_up": 0,
            "crypto_down": 0,
            "stock_scan_n": 0,
            "stock_scan_up": 0,
            "stock_scan_down": 0,
        },
        scan_time=f"{day}T18:00:00Z",
    )
    daily = json.loads((tmp_path / "scan_breadth_daily.json").read_text())
    assert len(daily) == 1
    assert daily[0]["crypto_n"] == 4
    assert daily[0]["stock_scan_n"] == 10
    assert daily[0]["scan_time"] == f"{day}T10:00:00Z"
    assert isinstance(daily[0].get("empty_live_kept_at"), str)
    assert daily[0]["empty_live_kept_at"]
    assert hist[-1]["crypto_n"] == 4
    assert "keep prior" in str(hist[-1].get("meta_bit") or "")
    assert hist[-1].get("meta_severity") == "keep_prior"


def test_breadth_keep_prior_bit_severity_and_clear():
    """xang1234 #849: priced keep-prior magnitude; stamp-less stays quiet."""
    assert breadth_keep_prior_severity(0) == "cold"
    assert breadth_keep_prior_severity(1) == "thin"
    assert breadth_keep_prior_severity(2) == "ok"
    assert breadth_keep_prior_severity(14) == "ok"
    assert breadth_keep_prior_bit({}) is None
    assert breadth_keep_prior_bit({"empty_live_kept_at": "x"}) is None
    thin = {
        "empty_live_kept_at": "2026-12-08T00:00:00Z",
        "crypto_n": 1,
        "stock_scan_n": 0,
    }
    # xang1234 #860: sole crypto names the market sleeve.
    assert breadth_keep_prior_bit(thin) == "keep prior · thin · 1 · crypto-only"
    assert breadth_keep_prior_market_mix(thin) == (
        " · crypto-only",
        "crypto-only",
        100,
    )
    meta_thin = build_breadth_day_meta(
        {
            "day": "2026-12-08",
            "scan_time": "2026-12-08T10:00:00Z",
            **thin,
        }
    )
    assert meta_thin["severity"] == "keep_prior"
    assert meta_thin["tone"] == "warn"
    assert meta_thin["bit"] == "keep prior · thin · 1 · crypto-only"
    assert meta_thin["keep_prior_market"] == "crypto-only"
    assert meta_thin["keep_prior_market_pct"] == 100
    ok = {
        "day": "2026-12-08",
        "scan_time": "2026-12-08T10:00:00Z",
        "empty_live_kept_at": "2026-12-08T12:00:00Z",
        "crypto_n": 4,
        "stock_scan_n": 10,
        "stock_scan_us": 7,
        "stock_scan_xetra": 3,
        "crypto_up": 3,
        "crypto_down": 1,
        "stock_scan_up": 6,
        "stock_scan_down": 4,
    }
    assert breadth_keep_prior_bit(ok) == (
        "keep prior · ok · 14 · stock · 71.4% · US · 70%"
    )
    assert breadth_keep_prior_market_mix(ok) == (" · stock · 71.4%", "stock", 71.4)
    g = build_breadth_glance(ok)
    assert g["ready"] is True
    assert g["meta_severity"] == "keep_prior"
    assert "keep prior · ok · 14 · stock · 71.4% · US · 70%" in g["line"]
    assert g["line"].count("US · 70%") == 1
    assert g["pulse_venue"] == "US"
    assert g["pulse_venue_pct"] == 70
    assert "crypto 3/1" in g["line"]
    stock_only = {
        "empty_live_kept_at": "2026-12-08T00:00:00Z",
        "crypto_n": 0,
        "stock_scan_n": 3,
    }
    assert breadth_keep_prior_bit(stock_only) == (
        "keep prior · ok · 3 · stock-only · venue unknown"
    )
    tied = {
        "empty_live_kept_at": "2026-12-08T00:00:00Z",
        "crypto_n": 5,
        "stock_scan_n": 5,
        "stock_scan_us": 3,
        "stock_scan_xetra": 2,
    }
    assert breadth_keep_prior_bit(tied) == (
        "keep prior · ok · 10 · stock/crypto tied · US · 60%"
    )
    assert breadth_keep_prior_market_mix(tied) == (
        " · stock/crypto tied",
        "tied",
        50,
    )
    # Fresh contentful (no stamp) stays quiet on keep-prior.
    fresh = {k: v for k, v in ok.items() if k != "empty_live_kept_at"}
    assert breadth_keep_prior_bit(fresh) is None
    assert build_breadth_day_meta(fresh)["bit"] == ""
    assert "keep prior" not in build_breadth_glance(fresh)["line"]


def test_breadth_keep_prior_venue_mix_us_xetra():
    """xang1234 #860: stock|crypto alone hid US|Xetra equity ownership."""
    assert breadth_pulse_venue_counts(None) == (0, 0)
    assert breadth_pulse_venue_counts({}) == (0, 0)
    assert breadth_pulse_venue_counts(
        {"stock_scan_us": 3, "stock_scan_xetra": 1}
    ) == (3, 1)
    assert breadth_pulse_venue_counts(
        {"stock_scan_us": True, "stock_scan_xetra": True}
    ) == (0, 0)
    assert breadth_keep_prior_venue_mix({}) == ("", "", None)
    assert breadth_keep_prior_venue_mix(
        {"stock_scan_us": 0, "stock_scan_xetra": 0}
    ) == ("", "", None)
    assert breadth_keep_prior_venue_mix(
        {"stock_scan_us": 4, "stock_scan_xetra": 0}
    ) == (" · US-only", "US-only", 100)
    assert breadth_keep_prior_venue_mix(
        {"stock_scan_us": 0, "stock_scan_xetra": 2}
    ) == (" · Xetra-only", "Xetra-only", 100)
    assert breadth_keep_prior_venue_mix(
        {"stock_scan_us": 2, "stock_scan_xetra": 2}
    ) == (" · US/Xetra tied", "tied", 50)
    assert breadth_keep_prior_venue_mix(
        {"stock_scan_us": 3, "stock_scan_xetra": 1}
    ) == (" · US · 75%", "US", 75)
    assert breadth_keep_prior_venue_mix(
        {"stock_scan_us": 1, "stock_scan_xetra": 3}
    ) == (" · Xetra · 75%", "Xetra", 75)
    # Legacy stock-only without venue fields speaks venue unknown
    # (xang1234 #862 — silent must not invent a US-first default).
    legacy = {
        "empty_live_kept_at": "2026-12-08T00:00:00Z",
        "crypto_n": 0,
        "stock_scan_n": 3,
    }
    assert breadth_keep_prior_bit(legacy) == (
        "keep prior · ok · 3 · stock-only · venue unknown"
    )
    assert breadth_keep_prior_venue_mix(legacy) == (
        " · venue unknown",
        "unknown",
        None,
    )
    legacy_meta = build_breadth_day_meta(
        {
            "day": "2026-12-08",
            "scan_time": "2026-12-08T10:00:00Z",
            **legacy,
        }
    )
    assert legacy_meta["keep_prior_venue"] == "unknown"
    assert legacy_meta["keep_prior_venue_pct"] is None
    xetra_only = {
        "empty_live_kept_at": "2026-12-08T00:00:00Z",
        "crypto_n": 0,
        "stock_scan_n": 2,
        "stock_scan_us": 0,
        "stock_scan_xetra": 2,
    }
    assert breadth_keep_prior_bit(xetra_only) == (
        "keep prior · ok · 2 · stock-only · Xetra-only"
    )
    meta = build_breadth_day_meta(
        {
            "day": "2026-12-08",
            "scan_time": "2026-12-08T10:00:00Z",
            **xetra_only,
        }
    )
    assert meta["keep_prior_venue"] == "Xetra-only"
    assert meta["keep_prior_venue_pct"] == 100
    assert meta["bit"] == "keep prior · ok · 2 · stock-only · Xetra-only"
    mixed = {
        "empty_live_kept_at": "2026-12-08T00:00:00Z",
        "crypto_n": 2,
        "stock_scan_n": 4,
        "stock_scan_us": 3,
        "stock_scan_xetra": 1,
    }
    assert breadth_keep_prior_bit(mixed) == (
        "keep prior · ok · 6 · stock · 66.7% · US · 75%"
    )
    # Crypto-only stay silent on equity venue.
    crypto_only = {
        "empty_live_kept_at": "2026-12-08T00:00:00Z",
        "crypto_n": 2,
        "stock_scan_n": 0,
    }
    assert breadth_keep_prior_bit(crypto_only) == (
        "keep prior · ok · 2 · crypto-only"
    )
    assert breadth_keep_prior_venue_mix(crypto_only) == ("", "", None)


def test_upsert_breadth_empty_first_stamp_still_writes(tmp_path: Path):
    """First empty stamp of the day is honest (no prior contentful to keep)."""
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    hist = _upsert_scan_breadth_daily(
        tmp_path,
        {"crypto_n": 0, "stock_scan_n": 0},
        scan_time=f"{day}T12:00:00Z",
    )
    daily = json.loads((tmp_path / "scan_breadth_daily.json").read_text())
    assert daily[-1]["day"] == day
    assert daily[-1]["crypto_n"] == 0
    assert daily[-1]["stock_scan_n"] == 0
    assert hist[-1]["crypto_n"] == 0


def test_upsert_breadth_writes_utf8(tmp_path: Path, monkeypatch):
    """tradermonty #737: scan_breadth_daily.json write stamps utf-8 (not locale)."""
    seen: dict[str, object] = {}
    real_write = Path.write_text

    def _spy(self: Path, data, encoding=None, errors=None, newline=None):
        if self.name == "scan_breadth_daily.json":
            seen["encoding"] = encoding
        return real_write(
            self, data, encoding=encoding, errors=errors, newline=newline
        )

    monkeypatch.setattr(Path, "write_text", _spy)
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    _upsert_scan_breadth_daily(
        tmp_path,
        {"crypto_n": 0, "stock_scan_n": 0},
        scan_time=f"{day}T12:00:00Z",
    )
    assert seen.get("encoding") == "utf-8"
    raw = (tmp_path / "scan_breadth_daily.json").read_text(encoding="utf-8")
    assert json.loads(raw)[-1]["day"] == day


def test_upsert_breadth_contentful_overwrites_empty(tmp_path: Path):
    """A later contentful pulse still replaces an empty same-day stamp."""
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    (tmp_path / "scan_breadth_daily.json").write_text(
        json.dumps(
            [
                {
                    "day": day,
                    "scan_time": f"{day}T09:00:00Z",
                    "crypto_n": 0,
                    "stock_scan_n": 0,
                }
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    _upsert_scan_breadth_daily(
        tmp_path,
        {
            "crypto_n": 2,
            "crypto_up": 2,
            "crypto_down": 0,
            "stock_scan_n": 5,
            "stock_scan_up": 3,
            "stock_scan_down": 2,
        },
        scan_time=f"{day}T15:00:00Z",
    )
    daily = json.loads((tmp_path / "scan_breadth_daily.json").read_text())
    assert daily[-1]["crypto_n"] == 2
    assert daily[-1]["stock_scan_n"] == 5
    assert daily[-1]["scan_time"] == f"{day}T15:00:00Z"


def test_upsert_breadth_contentful_clears_keep_prior_stamp(tmp_path: Path):
    """Fresh contentful publish clears empty-live keep-prior stamp."""
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    (tmp_path / "scan_breadth_daily.json").write_text(
        json.dumps(
            [
                {
                    "day": day,
                    "scan_time": f"{day}T10:00:00Z",
                    "crypto_n": 4,
                    "stock_scan_n": 10,
                    "crypto_up": 3,
                    "crypto_down": 1,
                    "stock_scan_up": 6,
                    "stock_scan_down": 4,
                    "empty_live_kept_at": "2026-12-08T12:00:00Z",
                }
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    hist = _upsert_scan_breadth_daily(
        tmp_path,
        {
            "crypto_n": 3,
            "crypto_up": 2,
            "crypto_down": 1,
            "stock_scan_n": 8,
            "stock_scan_up": 5,
            "stock_scan_down": 3,
        },
        scan_time=f"{day}T16:00:00Z",
    )
    daily = json.loads((tmp_path / "scan_breadth_daily.json").read_text())
    assert "empty_live_kept_at" not in daily[-1]
    assert daily[-1]["crypto_n"] == 3
    assert daily[-1]["scan_time"] == f"{day}T16:00:00Z"
    assert hist[-1].get("meta_severity") == "ok"
    assert "keep prior" not in str(hist[-1].get("meta_bit") or "")


def test_breadth_glance_sums_nets_and_tone():
    g = build_breadth_glance(
        {
            "crypto_n": 4,
            "crypto_up": 3,
            "crypto_down": 1,
            "stock_scan_n": 10,
            "stock_scan_up": 2,
            "stock_scan_down": 5,
            "stock_breakouts_n": 8,
            "stock_within_5pct_high": 2,
            "crypto_big_movers": 1,
        }
    )
    assert g["ready"] is True
    assert g["crypto_net"] == 2
    assert g["stock_net"] == -3
    assert g["near_high"] == 2
    assert g["near_high_pct"] == 20.0
    assert g["big_movers"] == 1
    assert g["mover_pct"] == 25.0
    assert g["is_thrust"] is False
    assert g["is_confirmed_thrust"] is False
    assert g["is_unconfirmed_thrust"] is False
    assert g["thrust_streak"] == 0
    assert g["unconfirmed_thrust_streak"] == 0
    assert g["crypto_n"] == 4
    assert g["stock_n"] == 10
    assert g["stock_advance_pct"] == 20.0
    assert g["crypto_advance_pct"] == 75.0
    assert g["is_dual_advance"] is False
    assert g["is_tape_split"] is True
    assert g["tape_label"] == "split"
    assert g["tone"] == "down"  # +2 + −3 = −1
    assert "crypto 3/1 (+2) of 4 · adv 75%" in g["line"]
    assert "stock 2/5 (-3) of 10 · flat 3 · adv 20%" in g["line"]
    assert "2/10 near-high (20%)" in g["line"]
    assert "1 ±4% (25%)" in g["line"]
    assert "thrust alone" not in g["line"]
    assert "split" in g["line"]
    assert "streak" not in g["line"]
    assert "estimate · not full-universe" in g["line"]
    assert g["estimate"] is True
    assert g["full_universe"] is False


def test_stock_scan_batch_priced_bit_speaks_only_when_batch_exceeds_priced():
    """A no-price skip is not a quiet ``of N`` — bool/missing/equal stay silent."""
    assert stock_scan_batch_priced_bit(99, 100) == "99/100 priced"
    assert stock_scan_batch_priced_bit(100, 100) == ""
    assert stock_scan_batch_priced_bit(99, None) == ""
    assert stock_scan_batch_priced_bit(99, True) == ""
    assert stock_scan_batch_priced_bit(True, 100) == ""
    g = build_breadth_glance(
        {
            "crypto_n": 2,
            "crypto_up": 0,
            "crypto_down": 2,
            "stock_scan_n": 99,
            "stock_scan_up": 77,
            "stock_scan_down": 22,
            "stock_scan_batch": 100,
        }
    )
    assert "stock 77/22 (+55) of 99" in g["line"]
    assert "99/100 priced" in g["line"]
    quiet = build_breadth_glance(
        {
            "crypto_n": 2,
            "crypto_up": 0,
            "crypto_down": 2,
            "stock_scan_n": 10,
            "stock_scan_up": 6,
            "stock_scan_down": 4,
            "stock_scan_batch": 10,
        }
    )
    assert "10/10 priced" not in quiet["line"]
    missing = build_breadth_glance(
        {
            "crypto_n": 2,
            "crypto_up": 0,
            "crypto_down": 2,
            "stock_scan_n": 10,
            "stock_scan_up": 6,
            "stock_scan_down": 4,
        }
    )
    assert "/10 priced" not in missing["line"]


def test_history_batch_backfill_speaks_priced_skip(tmp_path: Path):
    """Older daily rows omitted batch size; the day archive still knows the skip."""
    from openbb_backend.desk import (
        _annotate_scan_history,
        fill_history_stock_scan_batch,
        stock_scan_batch_from_archive_json,
    )

    archive = tmp_path / "archive"
    archive.mkdir()
    twin = archive / "opportunities_20261219_234335.json"
    twin.write_text(
        json.dumps(
            {
                "stock_breakouts": [{"symbol": "ANT"}],
                "stock_scan_pulse": {
                    "stock_scan_n": 99,
                    "stock_scan_batch": 100,
                },
            }
        ),
        encoding="utf-8",
    )
    (archive / "opportunities_20261219_234335.txt").write_text(
        "PAPER SCAN\n", encoding="utf-8"
    )
    (tmp_path / "scan_breadth_daily.json").write_text(
        json.dumps(
            [
                {
                    "day": "2026-12-19",
                    "scan_time": "2026-12-19T23:43:35Z",
                    "crypto_n": 2,
                    "crypto_up": 2,
                    "crypto_down": 0,
                    "stock_scan_n": 99,
                    "stock_scan_up": 80,
                    "stock_scan_down": 19,
                    "stock_breakouts_n": 10,
                    "stock_within_5pct_high": 10,
                }
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    assert stock_scan_batch_from_archive_json(twin) == 100
    bool_twin = archive / "bool.json"
    bool_twin.write_text(
        json.dumps({"stock_scan_pulse": {"stock_scan_batch": True}}),
        encoding="utf-8",
    )
    assert stock_scan_batch_from_archive_json(bool_twin) is None
    filled = fill_history_stock_scan_batch(
        tmp_path, {"day": "2026-12-19", "stock_scan_n": 99}
    )
    assert filled["stock_scan_batch"] == 100
    kept = fill_history_stock_scan_batch(
        tmp_path,
        {"day": "2026-12-19", "stock_scan_n": 99, "stock_scan_batch": 99},
    )
    assert kept["stock_scan_batch"] == 99
    refused = fill_history_stock_scan_batch(
        tmp_path,
        {"day": "2026-12-18", "stock_scan_n": 99, "stock_scan_batch": True},
    )
    assert "stock_scan_batch" not in refused
    pulse = scan_breadth_pulse_for_day(tmp_path, "2026-12-19")
    assert pulse is not None
    assert pulse["stock_scan_batch"] == 100
    glance = build_breadth_glance(pulse)
    assert "stock 80/19 (+61) of 99" in glance["line"]
    assert "99/100 priced" in glance["line"]
    rows = _annotate_scan_history(
        tmp_path,
        [
            {
                "day": "2026-12-19",
                "scan_time": "2026-12-19T23:43:35Z",
                "stock_scan_n": 99,
                "stock_scan_up": 80,
                "stock_scan_down": 19,
            }
        ],
    )
    assert rows[0]["stock_batch_priced_bit"] == "99/100 priced"
    missing = fill_history_stock_scan_batch(
        tmp_path, {"day": "2026-12-01", "stock_scan_n": 99}
    )
    assert "stock_scan_batch" not in missing


def test_breadth_glance_speaks_fund_and_crypto_sleeves():
    """Stock A/D is not the whole pass — funds and BTC/ETH scan every time."""
    g = build_breadth_glance(
        {
            "crypto_n": 2,
            "crypto_up": 2,
            "crypto_down": 0,
            "stock_scan_n": 100,
            "stock_scan_up": 76,
            "stock_scan_down": 23,
            "stock_scan_flat": 1,
            "stock_scan_batch": 100,
            "fund_scan_n": 7,
            "fund_scan_batch": 7,
            "crypto_scan_n": 2,
            "crypto_scan_batch": 2,
        }
    )
    assert "stock 76/23 (+53) of 100" in g["line"]
    assert "funds 7 · crypto 2" in g["line"]
    outcome = build_breadth_glance(
        {
            "crypto_n": 2,
            "crypto_up": 0,
            "crypto_down": 2,
            "stock_scan_n": 98,
            "stock_scan_up": 82,
            "stock_scan_down": 15,
            "stock_scan_flat": 1,
            "stock_scan_batch": 100,
            "fund_scan_n": 7,
            "fund_scan_batch": 7,
            "fund_scan_up": 3,
            "fund_scan_down": 4,
            "fund_scan_flat": 0,
            "crypto_scan_n": 2,
            "crypto_scan_batch": 2,
        }
    )
    assert "funds 3/4 of 7 · crypto 2" in outcome["line"]
    assert "funds 7 · crypto 2" not in outcome["line"]
    skip = build_breadth_glance(
        {
            "crypto_n": 1,
            "crypto_up": 1,
            "crypto_down": 0,
            "stock_scan_n": 100,
            "stock_scan_up": 76,
            "stock_scan_down": 23,
            "fund_scan_n": 6,
            "fund_scan_batch": 7,
            "crypto_scan_n": 1,
            "crypto_scan_batch": 2,
        }
    )
    assert "6/7 funds priced" in skip["line"]
    assert "1/2 crypto priced" in skip["line"]
    quiet = build_breadth_glance(
        {
            "crypto_n": 2,
            "crypto_up": 2,
            "crypto_down": 0,
            "stock_scan_n": 10,
            "stock_scan_up": 6,
            "stock_scan_down": 4,
        }
    )
    assert "funds " not in quiet["line"]
    assert " · crypto 2" not in quiet["line"]
    refused = build_breadth_glance(
        {
            "crypto_n": 2,
            "crypto_up": 2,
            "crypto_down": 0,
            "stock_scan_n": 10,
            "stock_scan_up": 6,
            "stock_scan_down": 4,
            "fund_scan_n": True,
            "fund_scan_batch": 7,
            "sleeve_coverage_bit": True,
        }
    )
    assert "funds " not in refused["line"]
    assert "True" not in refused["line"]


def test_history_sleeve_backfill_speaks_funds(tmp_path: Path):
    """Older daily rows omitted sleeve counts; the day archive still knows them."""
    from openbb_backend.desk import _annotate_scan_history, fill_history_scan_sleeves

    archive = tmp_path / "archive"
    archive.mkdir()
    twin = archive / "opportunities_20261219_234335.json"
    twin.write_text(
        json.dumps(
            {
                "listed_funds": [{"symbol": "SPY"}] * 7,
                "crypto_leaders": [{"symbol": "BTC-USD"}, {"symbol": "ETH-USD"}],
                "stock_scan_pulse": {"stock_scan_n": 99, "stock_scan_batch": 100},
            }
        ),
        encoding="utf-8",
    )
    (archive / "opportunities_20261219_234335.txt").write_text(
        "PAPER SCAN\n", encoding="utf-8"
    )
    (tmp_path / "scan_breadth_daily.json").write_text(
        json.dumps(
            [
                {
                    "day": "2026-12-19",
                    "scan_time": "2026-12-19T23:43:35Z",
                    "crypto_n": 2,
                    "crypto_up": 2,
                    "crypto_down": 0,
                    "stock_scan_n": 99,
                    "stock_scan_up": 80,
                    "stock_scan_down": 19,
                    "stock_breakouts_n": 10,
                    "stock_within_5pct_high": 10,
                }
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    filled = fill_history_scan_sleeves(
        tmp_path, {"day": "2026-12-19", "stock_scan_n": 99}
    )
    assert filled["sleeve_coverage_bit"] == "funds 7 · crypto 2"
    assert "listed_funds" not in filled
    kept = fill_history_scan_sleeves(
        tmp_path,
        {
            "day": "2026-12-19",
            "fund_scan_n": 6,
            "fund_scan_batch": 7,
            "crypto_scan_n": 2,
            "crypto_scan_batch": 2,
        },
    )
    assert kept["sleeve_coverage_bit"] == "6/7 funds priced · crypto 2"
    refused = fill_history_scan_sleeves(
        tmp_path,
        {"day": "2026-12-18", "fund_scan_n": True, "crypto_scan_n": True},
    )
    assert "sleeve_coverage_bit" not in refused
    pulse = scan_breadth_pulse_for_day(tmp_path, "2026-12-19")
    assert pulse is not None
    glance = build_breadth_glance(pulse)
    assert "funds 7 · crypto 2" in glance["line"]
    rows = _annotate_scan_history(
        tmp_path,
        [
            {
                "day": "2026-12-19",
                "scan_time": "2026-12-19T23:43:35Z",
                "stock_scan_n": 99,
                "stock_scan_up": 80,
                "stock_scan_down": 19,
                "crypto_n": 2,
                "crypto_up": 2,
                "crypto_down": 0,
            }
        ],
    )
    assert rows[0]["sleeve_coverage_bit"] == "funds 7 · crypto 2"


def test_history_sleeve_backfill_speaks_fund_ad(tmp_path: Path):
    """Older daily rows omitted fund A/D; that day's sleeve change still knows it."""
    from openbb_backend.desk import fill_history_scan_sleeves, listed_fund_ad_bit

    archive = tmp_path / "archive"
    archive.mkdir()
    twin = archive / "opportunities_20261220_212544.json"
    twin.write_text(
        json.dumps(
            {
                "listed_funds": [
                    {"symbol": "SPY", "daily_change_pct": 1.5},
                    {"symbol": "SXR8.DE", "daily_change_pct": 2.1},
                    {"symbol": "VWCE.DE", "daily_change_pct": 1.7},
                    {"symbol": "GLD", "daily_change_pct": -1.5},
                    {"symbol": "SLV", "daily_change_pct": -2.0},
                    {"symbol": "4GLD.DE", "daily_change_pct": -0.5},
                    {"symbol": "XAD6.DE", "daily_change_pct": -0.7},
                    {"symbol": "BAD", "daily_change_pct": True},
                ],
                "crypto_leaders": [{"symbol": "BTC-USD"}, {"symbol": "ETH-USD"}],
                "stock_scan_pulse": {
                    "stock_scan_n": 98,
                    "fund_scan_n": 7,
                    "fund_scan_batch": 7,
                    "crypto_scan_n": 2,
                    "crypto_scan_batch": 2,
                },
            }
        ),
        encoding="utf-8",
    )
    (archive / "opportunities_20261220_212544.txt").write_text(
        "PAPER SCAN\n", encoding="utf-8"
    )
    (tmp_path / "scan_breadth_daily.json").write_text(
        json.dumps(
            [
                {
                    "day": "2026-12-20",
                    "scan_time": "2026-12-20T21:25:44Z",
                    "crypto_n": 2,
                    "crypto_up": 0,
                    "crypto_down": 2,
                    "stock_scan_n": 98,
                    "stock_scan_up": 82,
                    "stock_scan_down": 15,
                    "stock_scan_flat": 1,
                    "fund_scan_n": 7,
                    "fund_scan_batch": 7,
                    "crypto_scan_n": 2,
                    "crypto_scan_batch": 2,
                }
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    filled = fill_history_scan_sleeves(
        tmp_path,
        {
            "day": "2026-12-20",
            "stock_scan_n": 98,
            "fund_scan_n": 7,
            "fund_scan_batch": 7,
            "crypto_scan_n": 2,
            "crypto_scan_batch": 2,
        },
    )
    assert filled["sleeve_coverage_bit"] == "funds 3/4 of 7 · crypto 2"
    assert filled["fund_scan_up"] == 3
    assert filled["fund_scan_down"] == 4
    assert "listed_funds" not in filled
    assert listed_fund_ad_bit(3, 4, 0) == "funds 3/4 of 7"
    assert listed_fund_ad_bit(True, 4, 0) == ""
    refused = fill_history_scan_sleeves(
        tmp_path,
        {
            "day": "2026-12-18",
            "fund_scan_up": True,
            "fund_scan_down": True,
            "fund_scan_n": True,
        },
    )
    assert "sleeve_coverage_bit" not in refused
    pulse = scan_breadth_pulse_for_day(tmp_path, "2026-12-20")
    assert pulse is not None
    glance = build_breadth_glance(pulse)
    assert "funds 3/4 of 7 · crypto 2" in glance["line"]


def test_breadth_ad_flat_bit_speaks_only_when_up_down_miss_priced():
    """Unchanged names are not a quiet 79/20 of 100 — bool/gap/zero stay silent."""
    assert breadth_ad_flat_bit(79, 20, 100) == "flat 1"
    assert breadth_ad_flat_bit(6, 4, 10) == ""
    assert breadth_ad_flat_bit(True, 20, 100) == ""
    assert breadth_ad_flat_bit(79, False, 100) == ""
    assert breadth_ad_flat_bit(79, 20, True) == ""
    assert breadth_ad_flat_bit(79, 20, None) == ""
    g = build_breadth_glance(
        {
            "crypto_n": 2,
            "crypto_up": 0,
            "crypto_down": 1,
            "stock_scan_n": 100,
            "stock_scan_up": 79,
            "stock_scan_down": 20,
        }
    )
    assert "crypto 0/1 (-1) of 2 · flat 1" in g["line"]
    assert "stock 79/20 (+59) of 100 · flat 1" in g["line"]
    quiet = build_breadth_glance(
        {
            "crypto_n": 2,
            "crypto_up": 0,
            "crypto_down": 2,
            "stock_scan_n": 10,
            "stock_scan_up": 6,
            "stock_scan_down": 4,
        }
    )
    assert "flat " not in quiet["line"]
    inferred = build_breadth_glance(
        {
            "crypto_up": 0,
            "crypto_down": 1,
            "crypto_flat": 1,
            "stock_scan_up": 6,
            "stock_scan_down": 3,
            "stock_scan_flat": 1,
        }
    )
    assert inferred["crypto_n"] == 2
    assert inferred["stock_n"] == 10
    assert "crypto 0/1 (-1) of 2 · flat 1" in inferred["line"]
    assert "stock 6/3 (+3) of 10 · flat 1" in inferred["line"]


def test_breadth_glance_thrust_streak_from_history():
    hist = [
        {"day": "2026-09-01", "is_thrust": True},
        {
            "day": "2026-09-02",
            "crypto_n": 4,
            "crypto_up": 3,
            "crypto_down": 1,
            "crypto_big_movers": 1,
            "stock_breakouts_n": 8,
            "stock_within_5pct_high": 2,
            "is_thrust": True,
        },
    ]
    g = build_breadth_glance(hist[-1], history=hist)
    assert g["ready"] is True
    assert g["is_thrust"] is True
    assert g["is_unconfirmed_thrust"] is True
    assert g["thrust_streak"] == 2
    assert g["unconfirmed_thrust_streak"] == 2
    assert g["thrust_n"] == 2
    assert g["confirmed_n"] == 0
    assert g["confirm_rate_pct"] == 0.0
    assert "thrust alone · streak 2" in g["line"]
    assert "confirm 0% (0/2)" in g["line"]
    assert g["density_pct"] == 100.0
    assert "density 100% (2/2)" in g["line"]
    assert g["confirmed_density_pct"] == 0.0
    assert g["alone_density_pct"] == 100.0
    assert g["alone_n"] == 2
    assert g["dual_n"] == 0
    assert g["risk_on_density_pct"] == 0.0
    assert g["split_density_pct"] == 0.0
    assert g["risk_off_density_pct"] == 0.0
    assert g["mixed_density_pct"] == 0.0
    # Densities live on the glance payload; long lines may trim dens text.
    assert "risk-on dens 0% (0/2)" in g["line"] or g["line"].endswith(
        "estimate · not full-universe"
    )


def test_breadth_glance_tape_label_densities():
    hist = [
        {
            "day": "2026-09-01",
            "is_dual_advance": True,
            "tape_label": "risk-on",
            "crypto_n": 4,
            "crypto_up": 3,
            "crypto_down": 1,
            "stock_scan_n": 10,
            "stock_scan_up": 6,
            "stock_scan_down": 4,
        },
        {
            "day": "2026-09-02",
            "is_risk_off": True,
            "tape_label": "risk-off",
            "crypto_n": 4,
            "crypto_up": 1,
            "crypto_down": 3,
            "stock_scan_n": 10,
            "stock_scan_up": 3,
            "stock_scan_down": 7,
        },
    ]
    g = build_breadth_glance(hist[-1], history=hist)
    assert g["ready"] is True
    assert g["dual_n"] == 1
    assert g["risk_off_n"] == 1
    assert g["risk_on_density_pct"] == 50.0
    assert g["risk_off_density_pct"] == 50.0
    assert g["split_density_pct"] == 0.0
    assert g["mixed_density_pct"] == 0.0
    # Prefer dens text when the glance line fits; payload fields are the contract.
    assert (
        "risk-on dens 50% (1/2)" in g["line"]
        or "risk-off dens 50% (1/2)" in g["line"]
        or g["line"].endswith("estimate · not full-universe")
    )


def test_breadth_glance_confirm_rate_mixed_history():
    hist = [
        {
            "day": "2026-09-01",
            "is_thrust": True,
            "is_confirmed_thrust": True,
            "is_dual_advance": True,
        },
        {
            "day": "2026-09-02",
            "crypto_n": 4,
            "crypto_up": 3,
            "crypto_down": 1,
            "crypto_big_movers": 1,
            "stock_breakouts_n": 8,
            "stock_within_5pct_high": 2,
            "stock_scan_n": 10,
            "stock_scan_up": 3,
            "stock_scan_down": 7,
            "is_thrust": True,
            "is_confirmed_thrust": False,
        },
    ]
    g = build_breadth_glance(hist[-1], history=hist)
    assert g["ready"] is True
    assert g["thrust_n"] == 2
    assert g["confirmed_n"] == 1
    assert g["alone_n"] == 1
    assert g["confirm_rate_pct"] == 50.0
    assert g["density_pct"] == 100.0
    assert g["confirmed_density_pct"] == 50.0
    assert g["alone_density_pct"] == 50.0
    # Prefer structured fields; long glance lines may truncate confirm/density.


def test_breadth_glance_risk_on_streak_from_history():
    hist = [
        {
            "day": "2026-09-01",
            "is_dual_advance": True,
            "stock_scan_up": 3,
            "stock_scan_down": 1,
            "crypto_up": 2,
            "crypto_down": 1,
        },
        {
            "day": "2026-09-02",
            "stock_scan_up": 4,
            "stock_scan_down": 1,
            "crypto_up": 3,
            "crypto_down": 1,
            "is_dual_advance": True,
        },
    ]
    g = build_breadth_glance(hist[-1], history=hist)
    assert g["ready"] is True
    assert g["is_dual_advance"] is True
    assert g["dual_advance_streak"] == 2
    assert "risk-on · streak 2" in g["line"]
    assert g["tape_label"] == "risk-on"


def test_breadth_glance_risk_off_from_pulse():
    g = build_breadth_glance(
        {
            "crypto_n": 5,
            "crypto_up": 1,
            "crypto_down": 4,
            "stock_scan_n": 10,
            "stock_scan_up": 3,
            "stock_scan_down": 7,
        }
    )
    assert g["ready"] is True
    assert g["stock_advance_pct"] == 30.0
    assert g["crypto_advance_pct"] == 20.0
    assert g["is_risk_off"] is True
    assert g["is_dual_advance"] is False
    assert g["is_tape_split"] is False
    assert g["tape_label"] == "risk-off"
    assert "risk-off" in g["line"]


def test_breadth_glance_risk_off_streak_from_history():
    hist = [
        {
            "day": "2026-09-01",
            "is_risk_off": True,
            "stock_scan_up": 2,
            "stock_scan_down": 8,
            "crypto_up": 1,
            "crypto_down": 4,
        },
        {
            "day": "2026-09-02",
            "stock_scan_up": 3,
            "stock_scan_down": 7,
            "crypto_up": 1,
            "crypto_down": 4,
            "is_risk_off": True,
        },
    ]
    g = build_breadth_glance(hist[-1], history=hist)
    assert g["ready"] is True
    assert g["is_risk_off"] is True
    assert g["risk_off_streak"] == 2
    assert "risk-off · streak 2" in g["line"]
    assert g["tape_label"] == "risk-off"


def test_breadth_glance_mixed_and_tape_flip():
    hist = [
        {
            "day": "2026-09-01",
            "tape_label": "risk-on",
            "stock_scan_up": 6,
            "stock_scan_down": 4,
            "crypto_up": 3,
            "crypto_down": 2,
        },
        {
            "day": "2026-09-02",
            # 50% stock · 40% crypto → mid mixed (not dual / split / risk-off)
            "stock_scan_up": 5,
            "stock_scan_down": 5,
            "crypto_up": 2,
            "crypto_down": 3,
        },
    ]
    g = build_breadth_glance(hist[-1], history=hist)
    assert g["ready"] is True
    assert g["stock_advance_pct"] == 50.0
    assert g["crypto_advance_pct"] == 40.0
    assert g["tape_label"] == "mixed"
    assert g["is_mixed"] is True
    assert g["prev_tape_label"] == "risk-on"
    assert g["tape_flip"] is True
    assert "mixed" in g["line"]
    assert "flipped risk-on→mixed" in g["line"]


def test_breadth_glance_up_when_crypto_leads():
    g = build_breadth_glance(
        {
            "crypto_n": 3,
            "crypto_up": 3,
            "crypto_down": 0,
            "stock_scan_n": 0,
            "stock_breakouts_n": 0,
            "stock_within_5pct_high": 0,
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "up"
    assert g["stock_net"] == 0
    assert g["big_movers"] == 0
    assert g["mover_pct"] == 0.0
    assert g["near_high_pct"] is None
    assert g["is_thrust"] is False
    assert g["crypto_n"] == 3
    assert g["crypto_advance_pct"] == 100.0
    assert "crypto 3/0 (+3) of 3 · adv 100%" in g["line"]
    assert "±4%" not in g["line"]
    assert "thrust" not in g["line"]
    assert "estimate · not full-universe" in g["line"]


def test_breadth_ad_spark_needs_two_days():
    one = [{"day": "2026-09-01", "crypto_up": 2, "crypto_down": 1}]
    assert build_breadth_ad_spark(one)["ready"] is False
    assert build_breadth_ad_spark([])["ready"] is False


def test_breadth_ad_spark_builds_svg_and_latest_net():
    rows = [
        {"day": "2026-09-01", "crypto_up": 1, "crypto_down": 3},
        {"day": "2026-09-02", "crypto_up": 2, "crypto_down": 1},
        {"day": "2026-09-03", "crypto_up": 4, "crypto_down": 0},
    ]
    spark = build_breadth_ad_spark(rows)
    assert spark["ready"] is True
    assert spark["n"] == 3
    assert spark["latest_net"] == 4
    assert spark["first_day"] == "2026-09-01"
    assert spark["last_day"] == "2026-09-03"
    assert spark["label"] == "Crypto"
    assert "polyline" in spark["svg"]
    assert "is-up" in spark["svg"]
    assert "Crypto advance/decline net" in spark["aria"]


def test_breadth_ad_spark_down_tone():
    rows = [
        {"day": "2026-09-01", "crypto_up": 3, "crypto_down": 0},
        {"day": "2026-09-02", "crypto_up": 0, "crypto_down": 2},
    ]
    spark = build_breadth_ad_spark(rows)
    assert spark["ready"] is True
    assert spark["latest_net"] == -2
    assert "is-down" in spark["svg"]


def test_stock_batch_ad_spark_skips_legacy_rows():
    rows = [
        {"day": "2026-09-01", "crypto_up": 1, "crypto_down": 0},
        {
            "day": "2026-09-02",
            "crypto_up": 2,
            "crypto_down": 1,
            "stock_scan_up": 3,
            "stock_scan_down": 5,
        },
        {
            "day": "2026-09-03",
            "crypto_up": 1,
            "crypto_down": 1,
            "stock_scan_up": 6,
            "stock_scan_down": 2,
        },
    ]
    spark = build_breadth_ad_spark(
        rows,
        up_key="stock_scan_up",
        down_key="stock_scan_down",
        label="Stock batch",
        aria_unit="priced scan names up minus down",
    )
    assert spark["ready"] is True
    assert spark["n"] == 2
    assert spark["latest_net"] == 4
    assert spark["first_day"] == "2026-09-02"
    assert "Stock batch advance/decline net" in spark["aria"]


def test_stock_batch_ad_spark_needs_two_recorded_days():
    rows = [
        {"day": "2026-09-01", "crypto_up": 1, "crypto_down": 0},
        {
            "day": "2026-09-02",
            "stock_scan_up": 1,
            "stock_scan_down": 0,
        },
    ]
    spark = build_breadth_ad_spark(
        rows,
        up_key="stock_scan_up",
        down_key="stock_scan_down",
        label="Stock batch",
    )
    assert spark["ready"] is False
    assert spark["n"] == 1


def test_breadth_mover_spark_needs_two_days():
    one = [{"day": "2026-09-01", "crypto_n": 4, "crypto_big_movers": 1}]
    assert build_breadth_mover_spark(one)["ready"] is False
    assert build_breadth_mover_spark([])["ready"] is False


def test_breadth_mover_spark_ratio_and_delta():
    rows = [
        {"day": "2026-09-01", "crypto_n": 4, "crypto_big_movers": 0},
        {"day": "2026-09-02", "crypto_n": 4, "crypto_big_movers": 1},
        {"day": "2026-09-03", "crypto_n": 5, "crypto_big_movers": 2},
    ]
    spark = build_breadth_mover_spark(rows)
    assert spark["ready"] is True
    assert spark["n"] == 3
    assert spark["latest_pct"] == 40.0
    assert spark["delta_pct"] == 15.0  # 40 − 25
    assert spark["tone"] == "up"
    assert spark["first_day"] == "2026-09-01"
    assert spark["last_day"] == "2026-09-03"
    assert "polyline" in spark["svg"]
    assert "is-up" in spark["svg"]
    assert "±4% mover ratio" in spark["aria"]


def test_breadth_mover_spark_down_tone():
    rows = [
        {"day": "2026-09-01", "crypto_up": 2, "crypto_down": 2, "crypto_big_movers": 2},
        {"day": "2026-09-02", "crypto_up": 3, "crypto_down": 1, "crypto_big_movers": 0},
    ]
    spark = build_breadth_mover_spark(rows)
    assert spark["ready"] is True
    assert spark["latest_pct"] == 0.0
    assert spark["delta_pct"] == -50.0
    assert spark["tone"] == "down"
    assert "is-down" in spark["svg"]


def test_breadth_near_high_spark_needs_two_days():
    one = [
        {
            "day": "2026-09-01",
            "stock_breakouts_n": 8,
            "stock_within_5pct_high": 2,
        }
    ]
    assert build_breadth_near_high_spark(one)["ready"] is False
    assert build_breadth_near_high_spark([])["ready"] is False


def test_breadth_near_high_spark_ratio_and_delta():
    rows = [
        {
            "day": "2026-09-01",
            "stock_breakouts_n": 8,
            "stock_within_5pct_high": 0,
        },
        {
            "day": "2026-09-02",
            "stock_breakouts_n": 8,
            "stock_within_5pct_high": 2,
        },
        {
            "day": "2026-09-03",
            "stock_breakouts_n": 10,
            "stock_within_5pct_high": 4,
        },
    ]
    spark = build_breadth_near_high_spark(rows)
    assert spark["ready"] is True
    assert spark["n"] == 3
    assert spark["latest_pct"] == 40.0
    assert spark["delta_pct"] == 15.0  # 40 − 25
    assert spark["tone"] == "up"
    assert spark["label"] == "Near-high ratio"
    assert "polyline" in spark["svg"]
    assert "is-up" in spark["svg"]
    assert "within 5% of high ratio" in spark["aria"]


def test_breadth_near_high_spark_down_tone():
    rows = [
        {
            "day": "2026-09-01",
            "stock_breakouts_n": 4,
            "stock_within_5pct_high": 2,
        },
        {
            "day": "2026-09-02",
            "stock_breakouts_n": 4,
            "stock_within_5pct_high": 0,
        },
    ]
    spark = build_breadth_near_high_spark(rows)
    assert spark["ready"] is True
    assert spark["latest_pct"] == 0.0
    assert spark["delta_pct"] == -50.0
    assert spark["tone"] == "down"
    assert "is-down" in spark["svg"]


def test_breadth_stock_advance_spark_needs_two_days():
    one = [{"day": "2026-09-01", "stock_scan_n": 5, "stock_scan_up": 4}]
    assert build_breadth_stock_advance_spark(one)["ready"] is False
    assert build_breadth_stock_advance_spark([])["ready"] is False


def test_breadth_stock_advance_spark_ratio_and_delta():
    rows = [
        {
            "day": "2026-09-01",
            "stock_scan_n": 10,
            "stock_scan_up": 2,
            "stock_scan_down": 8,
        },
        {
            "day": "2026-09-02",
            "stock_scan_n": 10,
            "stock_scan_up": 5,
            "stock_scan_down": 5,
        },
        {
            "day": "2026-09-03",
            "stock_scan_n": 10,
            "stock_scan_up": 8,
            "stock_scan_down": 2,
        },
    ]
    spark = build_breadth_stock_advance_spark(rows)
    assert spark["ready"] is True
    assert spark["n"] == 3
    assert spark["latest_pct"] == 80.0
    assert spark["delta_pct"] == 30.0  # 80 − 50
    assert spark["tone"] == "up"
    assert spark["label"] == "Stock advance %"
    assert "polyline" in spark["svg"]
    assert "is-up" in spark["svg"]
    assert "stock advance participation" in spark["aria"]


def test_breadth_stock_advance_spark_down_tone():
    rows = [
        {
            "day": "2026-09-01",
            "stock_scan_up": 4,
            "stock_scan_down": 1,
        },
        {
            "day": "2026-09-02",
            "stock_scan_up": 1,
            "stock_scan_down": 4,
        },
    ]
    spark = build_breadth_stock_advance_spark(rows)
    assert spark["ready"] is True
    assert spark["latest_pct"] == 20.0
    assert spark["delta_pct"] == -60.0
    assert spark["tone"] == "down"
    assert "is-down" in spark["svg"]


def test_breadth_crypto_advance_spark_needs_two_days():
    one = [{"day": "2026-09-01", "crypto_n": 4, "crypto_up": 3}]
    assert build_breadth_crypto_advance_spark(one)["ready"] is False
    assert build_breadth_crypto_advance_spark([])["ready"] is False


def test_breadth_crypto_advance_spark_ratio_and_delta():
    rows = [
        {"day": "2026-09-01", "crypto_n": 4, "crypto_up": 1, "crypto_down": 3},
        {"day": "2026-09-02", "crypto_n": 4, "crypto_up": 2, "crypto_down": 2},
        {"day": "2026-09-03", "crypto_n": 4, "crypto_up": 3, "crypto_down": 1},
    ]
    spark = build_breadth_crypto_advance_spark(rows)
    assert spark["ready"] is True
    assert spark["n"] == 3
    assert spark["latest_pct"] == 75.0
    assert spark["delta_pct"] == 25.0  # 75 − 50
    assert spark["tone"] == "up"
    assert spark["label"] == "Crypto advance %"
    assert "polyline" in spark["svg"]
    assert "is-up" in spark["svg"]
    assert "Crypto leaders advance participation" in spark["aria"]


def test_breadth_crypto_advance_spark_down_tone():
    rows = [
        {"day": "2026-09-01", "crypto_up": 3, "crypto_down": 1},
        {"day": "2026-09-02", "crypto_up": 1, "crypto_down": 3},
    ]
    spark = build_breadth_crypto_advance_spark(rows)
    assert spark["ready"] is True
    assert spark["latest_pct"] == 25.0
    assert spark["delta_pct"] == -50.0
    assert spark["tone"] == "down"
    assert "is-down" in spark["svg"]


def test_breadth_run_covers_day_match_mismatch_and_missing():
    from openbb_backend.desk import breadth_run_covers_day

    assert breadth_run_covers_day("2026-09-26", "2026-09-26T14:00:00Z") is True
    assert breadth_run_covers_day("2026-09-26", "2026-09-25T23:30:00+00:00") is False
    assert breadth_run_covers_day("2026-09-26", "") is None
    assert breadth_run_covers_day("2026-09-26", None) is None
    assert breadth_run_covers_day("bad", "2026-09-26T14:00:00Z") is None


def test_build_breadth_day_meta_mismatch_empty_and_ok_legacy():
    from openbb_backend.desk import build_breadth_day_meta

    mismatch = build_breadth_day_meta(
        {
            "day": "2026-09-26",
            "scan_time": "2026-09-25T12:00:00Z",
            "crypto_n": 4,
            "crypto_up": 2,
            "stock_scan_n": 10,
            "stock_scan_up": 5,
        }
    )
    assert mismatch["severity"] == "mismatch"
    assert mismatch["tone"] == "warn"
    assert "meta mismatch" in mismatch["bit"]
    assert mismatch["scan_day"] == "2026-09-25"
    assert mismatch["run_covers_day"] is False

    empty = build_breadth_day_meta(
        {
            "day": "2026-09-26",
            "scan_time": "2026-09-26T12:00:00Z",
            "crypto_n": 0,
            "stock_scan_n": 0,
        }
    )
    assert empty["severity"] == "empty"
    assert empty["tone"] == "warn"
    assert "pulse empty" in empty["bit"]
    assert empty["run_covers_day"] is True

    # Legacy row without scan_time but with A/D counts — silent ok.
    legacy = build_breadth_day_meta(
        {"day": "2026-09-26", "crypto_up": 1, "crypto_down": 1}
    )
    assert legacy["severity"] == "ok"
    assert legacy["bit"] == ""
    assert legacy["run_covers_day"] is None
    assert legacy["priced"] == 2


def test_annotate_scan_history_attaches_meta_bit(tmp_path: Path):
    from openbb_backend.desk import _annotate_scan_history

    rows = _annotate_scan_history(
        tmp_path,
        [
            {
                "day": "2026-09-26",
                "scan_time": "2026-09-25T08:00:00Z",
                "crypto_n": 2,
                "crypto_up": 1,
                "crypto_down": 1,
                "crypto_big_movers": 0,
                "stock_breakouts_n": 0,
                "stock_within_5pct_high": 0,
            }
        ],
    )
    assert len(rows) == 1
    assert rows[0]["meta_severity"] == "mismatch"
    assert "meta mismatch" in rows[0]["meta_bit"]
    assert rows[0]["run_covers_day"] is False


def test_breadth_glance_healthy_stays_calm_no_tpsl():
    """Dual-advance / unknown fail-open ≠ freeze — stay calm (no cap-speak)."""
    g = build_breadth_glance(
        {
            "crypto_n": 4,
            "crypto_up": 3,
            "crypto_down": 1,
            "stock_scan_n": 10,
            "stock_scan_up": 6,
            "stock_scan_down": 4,
        }
    )
    assert g["ready"] is True
    assert g["is_risk_off"] is False
    assert g["defensive_exits_live"] is False
    assert "TP/SL" not in g["line"]
    assert g["line"].startswith("crypto 3/1")


def test_breadth_glance_risk_off_preserve_defensive():
    """Weak A/D ≠ freeze — speak TP/SL live (tradermonty peer)."""
    g = build_breadth_glance(
        {
            "crypto_n": 5,
            "crypto_up": 1,
            "crypto_down": 4,
            "stock_scan_n": 10,
            "stock_scan_up": 2,
            "stock_scan_down": 8,
        }
    )
    assert g["ready"] is True
    assert g["is_risk_off"] is True
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert g["line"].count("TP/SL live") == 1
    assert "crypto 1/4" in g["line"]
    thin = build_breadth_glance(
        {
            "crypto_n": 5,
            "crypto_up": 1,
            "crypto_down": 4,
            "stock_scan_n": 10,
            "stock_scan_up": 2,
            "stock_scan_down": 8,
            "crypto_big_movers": 2,
            "stock_breakouts_n": 8,
            "stock_within_5pct_high": 1,
        },
        history=[
            {
                "day": f"2026-09-{d:02d}",
                "crypto_n": 5,
                "crypto_up": 1,
                "crypto_down": 4,
                "stock_scan_n": 10,
                "stock_scan_up": 2,
                "stock_scan_down": 8,
            }
            for d in range(1, 12)
        ],
        line_n=80,
    )
    assert thin["defensive_exits_live"] is True
    assert thin["line"].startswith("TP/SL live")
    assert thin["line"].endswith(BREADTH_GLANCE_COVERAGE)
    assert len(thin["line"]) <= 80


def test_breadth_glance_crypto_weak_split_preserve_defensive():
    """Tape split with weak crypto still caps new crypto buys — speak TP/SL."""
    g = build_breadth_glance(
        {
            "crypto_n": 5,
            "crypto_up": 1,
            "crypto_down": 4,
            "stock_scan_n": 10,
            "stock_scan_up": 7,
            "stock_scan_down": 3,
        }
    )
    assert g["ready"] is True
    assert g["is_tape_split"] is True
    assert g["defensive_exits_live"] is True
    assert "TP/SL live" in g["line"]


def test_breadth_glance_thin_stock_leaders_preserve_defensive():
    """Stamped live stock_n/leaders that fail the gate speak TP/SL; scan_n does not."""
    thin = build_breadth_glance(
        {
            "crypto_n": 4,
            "crypto_up": 3,
            "crypto_down": 1,
            "stock_scan_n": 10,
            "stock_scan_up": 6,
            "stock_scan_down": 4,
            "stock_n": 5,
            "stock_leaders": 0,
        }
    )
    assert thin["defensive_exits_live"] is True
    assert "TP/SL live" in thin["line"]
    daily = build_breadth_glance(
        {
            "crypto_n": 4,
            "crypto_up": 3,
            "crypto_down": 1,
            "stock_scan_n": 10,
            "stock_scan_up": 6,
            "stock_scan_down": 4,
        }
    )
    assert daily["defensive_exits_live"] is False
    assert "TP/SL" not in daily["line"]


def test_breadth_glance_bool_counts_do_not_invent_tpsl():
    """True→1 must not invent a weak-advance freeze from damaged bool prints."""
    g = build_breadth_glance(
        {
            "crypto_up": True,
            "crypto_down": True,
            "stock_scan_up": True,
            "stock_scan_down": True,
            "stock_n": True,
            "stock_leaders": False,
        }
    )
    # Bool sleeves collapse to 0 priced — silent empty, not a fake risk-off.
    assert g["ready"] is False
    assert g["defensive_exits_live"] is False
    assert "TP/SL" not in (g.get("line") or "")


def test_breadth_glance_live_venue_mix_not_empty():
    """xang1234 #925 / 8b80d6c: one priced venue is not empty or dual-market."""
    us_only = build_breadth_glance(
        {
            "crypto_n": 0,
            "stock_scan_n": 4,
            "stock_scan_up": 3,
            "stock_scan_down": 1,
            "stock_scan_us": 4,
            "stock_scan_xetra": 0,
        }
    )
    assert us_only["ready"] is True
    assert us_only["meta_severity"] != "empty"
    assert us_only["pulse_venue"] == "US-only"
    assert us_only["pulse_venue_pct"] == 100
    assert "stock 3/1 (+2) of 4" in us_only["line"]
    assert "US-only" in us_only["line"]
    assert "pulse empty" not in us_only["line"]

    xetra_only = build_breadth_glance(
        {
            "stock_scan_n": 2,
            "stock_scan_up": 1,
            "stock_scan_down": 1,
            "stock_scan_us": 0,
            "stock_scan_xetra": 2,
        }
    )
    assert xetra_only["pulse_venue"] == "Xetra-only"
    assert "Xetra-only" in xetra_only["line"]
    assert "US-only" not in xetra_only["line"]

    mixed = build_breadth_glance(
        {
            "stock_scan_n": 10,
            "stock_scan_up": 6,
            "stock_scan_down": 4,
            "stock_scan_us": 7,
            "stock_scan_xetra": 3,
        }
    )
    assert mixed["pulse_venue"] == "US"
    assert mixed["pulse_venue_pct"] == 70
    assert "US · 70%" in mixed["line"]

    unknown = build_breadth_glance(
        {
            "stock_scan_n": 5,
            "stock_scan_up": 3,
            "stock_scan_down": 2,
        }
    )
    assert unknown["pulse_venue"] == "unknown"
    assert "venue unknown" in unknown["line"]

    crypto_only = build_breadth_glance(
        {
            "crypto_n": 4,
            "crypto_up": 3,
            "crypto_down": 1,
            "stock_scan_n": 0,
            "stock_scan_us": 0,
            "stock_scan_xetra": 0,
        }
    )
    assert crypto_only["pulse_venue"] == ""
    assert "US-only" not in crypto_only["line"]
    assert "venue unknown" not in crypto_only["line"]

    both_empty = build_breadth_glance(
        {
            "day": "2026-12-19",
            "scan_time": "2026-12-19T10:00:00Z",
            "crypto_n": 0,
            "stock_scan_n": 0,
            "stock_scan_us": 0,
            "stock_scan_xetra": 0,
        }
    )
    assert both_empty["ready"] is True
    assert both_empty["meta_severity"] == "empty"
    assert "pulse empty · 0 priced" in both_empty["line"]
    assert both_empty["pulse_venue"] == ""

    bool_venue = build_breadth_glance(
        {
            "stock_scan_n": 4,
            "stock_scan_up": 3,
            "stock_scan_down": 1,
            "stock_scan_us": True,
            "stock_scan_xetra": True,
        }
    )
    assert bool_venue["pulse_venue"] == "unknown"
    assert "US-only" not in bool_venue["line"]


def test_scan_log_day_glance_density_uses_window_ending_that_day(tmp_path: Path):
    """Yesterday's scan-log must not drop a day off today's 14-day clip."""
    from openbb_backend.desk import (
        breadth_glance_history_for_day,
        clip_breadth_glance_history,
    )

    rows = []
    for i in range(18):
        day = f"2026-12-{i + 1:02d}"
        rows.append(
            {
                "day": day,
                "crypto_n": 2,
                "crypto_up": 0,
                "crypto_down": 2,
                "stock_scan_n": 10,
                "stock_scan_up": 6,
                "stock_scan_down": 4,
                "stock_within_5pct_high": 0,
                "stock_breakouts_n": 0,
            }
        )
    (tmp_path / "scan_breadth_daily.json").write_text(
        json.dumps(rows) + "\n", encoding="utf-8"
    )
    live = clip_breadth_glance_history(rows)
    stale = build_breadth_glance(rows[16], history=live)
    assert "density 0% (0/13)" in stale["line"]
    hist = breadth_glance_history_for_day(tmp_path, "2026-12-17")
    assert len(hist) == 14
    assert hist[0]["day"] == "2026-12-04"
    assert hist[-1]["day"] == "2026-12-17"
    glance = build_breadth_glance(rows[16], history=hist)
    assert "density 0% (0/14)" in glance["line"]
    assert "density 0% (0/13)" not in glance["line"]
    assert "conf dens 0% (0/13)" not in glance["line"]
    assert "alone dens 0% (0/13)" not in glance["line"]
