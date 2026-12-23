#!/usr/bin/env python3
"""Unit tests for market hours helpers (no network)."""

from datetime import date, datetime, timezone
from pathlib import Path

import pytz

from stock_checker.german_universe import GERMAN_XETRA_SEED
from stock_checker.market_hours import (
    PAPER_SCAN_REPORT_HEADING,
    honest_scan_report_body,
    stamp_paper_scan_eur,
    is_equity_session_closed,
    is_german_equity,
    is_us_cash_session_closed,
    is_us_weekend,
    is_xetra_session_closed,
    last_us_cash_session_close,
    last_xetra_session_close,
    parse_scan_report_time,
    resolve_scan_report_clock,
    scan_report_session_line,
    us_session_date,
)
from stock_checker.market_scanner import MarketScanner
from stock_checker.stock_universe_manager import StockUniverseManager


def test_german_equity_suffix():
    assert is_german_equity("SAP.DE")
    assert is_german_equity("vow3.de")
    assert not is_german_equity("SAP")
    assert not is_german_equity("AAPL")


def test_us_session_date_stays_on_new_york_calendar():
    """02:00 UTC is still the prior US session date. Host/UTC midnight is not."""
    now = datetime(2026, 9, 19, 2, 0, tzinfo=timezone.utc)
    assert us_session_date(now=now) == date(2026, 9, 18)


def test_us_weekend_follows_new_york_not_utc():
    """Monday 02:00 UTC is still Sunday evening in New York."""
    monday_utc = datetime(2026, 12, 21, 2, 0, tzinfo=timezone.utc)
    assert is_us_weekend(now=monday_utc) is True
    friday_evening = datetime(2026, 12, 19, 2, 0, tzinfo=timezone.utc)
    assert is_us_weekend(now=friday_evening) is False
    saturday_noon = datetime(2026, 12, 19, 17, 0, tzinfo=timezone.utc)
    assert is_us_weekend(now=saturday_noon) is True


def test_xetra_open_while_us_premarket():
    # Monday 10:00 Europe/Berlin = 04:00 US/Eastern — Xetra open, US closed
    berlin = pytz.timezone("Europe/Berlin")
    now = berlin.localize(datetime(2026, 7, 20, 10, 0))
    assert is_xetra_session_closed(now=now) is False
    assert is_us_cash_session_closed(now=now) is True
    assert is_equity_session_closed("SAP.DE", now=now) is False
    assert is_equity_session_closed("AAPL", now=now) is True


def test_xetra_closed_us_open():
    # Wednesday 15:00 US/Eastern = 21:00 Berlin — US open, Xetra closed
    et = pytz.timezone("US/Eastern")
    now = et.localize(datetime(2026, 7, 22, 15, 0))
    assert is_us_cash_session_closed(now=now) is False
    assert is_xetra_session_closed(now=now) is True
    assert is_equity_session_closed("AAPL", now=now) is False
    assert is_equity_session_closed("SIE.DE", now=now) is True


def test_last_session_close_after_hours():
    et = pytz.timezone("US/Eastern")
    now = et.localize(datetime(2026, 9, 8, 21, 30))
    got = last_us_cash_session_close(now=now)
    want = et.localize(datetime(2026, 9, 8, 16, 0)).astimezone(timezone.utc)
    assert got == want


def test_last_session_close_before_open_uses_prior_weekday():
    berlin = pytz.timezone("Europe/Berlin")
    now = berlin.localize(datetime(2026, 9, 9, 10, 0))
    got = last_us_cash_session_close(now=now)
    et = pytz.timezone("US/Eastern")
    want = et.localize(datetime(2026, 9, 8, 16, 0)).astimezone(timezone.utc)
    assert got == want
    xetra = last_xetra_session_close(now=now)
    want_x = berlin.localize(datetime(2026, 9, 8, 17, 30)).astimezone(timezone.utc)
    assert xetra == want_x


def test_last_session_close_weekend_is_friday():
    et = pytz.timezone("US/Eastern")
    sat = et.localize(datetime(2026, 9, 12, 12, 0))
    got = last_us_cash_session_close(now=sat)
    want = et.localize(datetime(2026, 9, 11, 16, 0)).astimezone(timezone.utc)
    assert got == want


def test_crypto_never_session_closed():
    et = pytz.timezone("US/Eastern")
    sat = et.localize(datetime(2026, 7, 25, 12, 0))
    assert is_equity_session_closed("BTC-USD", now=sat) is False


def test_scanner_us_helpers_delegate():
    scanner = MarketScanner.__new__(MarketScanner)
    assert hasattr(scanner, "is_symbol_session_closed")


def test_scan_report_session_is_not_always_premarket():
    """A Sunday noon scan and a Xetra morning are not US pre-market."""
    sunday = datetime(2026, 12, 20, 12, 44, tzinfo=timezone.utc)
    assert scan_report_session_line(now=sunday) == (
        "Session: weekend · stocks paused · crypto live"
    )
    berlin = pytz.timezone("Europe/Berlin")
    xetra_morning = berlin.localize(datetime(2026, 7, 20, 10, 0))
    assert scan_report_session_line(now=xetra_morning) == (
        "Session: US closed · Xetra open · crypto live"
    )
    et = pytz.timezone("US/Eastern")
    us_afternoon = et.localize(datetime(2026, 7, 22, 15, 0))
    assert scan_report_session_line(now=us_afternoon) == (
        "Session: US open · Xetra closed · crypto live"
    )
    both_open = et.localize(datetime(2026, 7, 22, 11, 0))
    assert scan_report_session_line(now=both_open) == (
        "Session: US open · Xetra open · crypto live"
    )
    overnight = et.localize(datetime(2026, 7, 22, 21, 0))
    assert scan_report_session_line(now=overnight) == (
        "Session: US closed · Xetra closed · crypto live"
    )
    assert scan_report_session_line(now=None) == "Session: session clock missing"
    assert parse_scan_report_time(True) is None
    assert parse_scan_report_time("") is None
    json_clock = resolve_scan_report_clock(
        "2026-12-18T23:49:10Z",
        "Generated: 2026-12-21T02:47:28Z\n",
    )
    assert json_clock is not None
    assert json_clock.isoformat().startswith("2026-12-18T23:49:10")
    body_clock = resolve_scan_report_clock(
        None, "Generated: 2026-12-18T23:49:10Z\n"
    )
    assert body_clock is not None
    assert body_clock.isoformat().startswith("2026-12-18T23:49:10")
    assert resolve_scan_report_clock(True, "no clock") is None


def test_honest_scan_report_rewrites_premarket_heading():
    old = (
        "PRE-MARKET OPPORTUNITY LIST\n"
        "Generated: 2026-12-20T12:44:25Z\n"
        "SUMMARY:\n"
    )
    got = honest_scan_report_body(old)
    assert "PRE-MARKET OPPORTUNITY LIST" not in got
    assert PAPER_SCAN_REPORT_HEADING in got
    assert "Session: weekend · stocks paused · crypto live" in got
    already = honest_scan_report_body(got)
    assert already.count("Session: weekend · stocks paused · crypto live") == 1
    # ``Xetra cash`` hid whether the venue was open; display rewrites from the clock.
    stale = (
        "PAPER SCAN OPPORTUNITY LIST\n"
        "Generated: 2026-12-21T13:34:56Z\n"
        "Session: US closed · Xetra cash\n"
        "SUMMARY:\n"
    )
    rewritten = honest_scan_report_body(stale)
    assert "Session: US closed · Xetra open · crypto live" in rewritten
    assert "Xetra cash" not in rewritten
    missing = honest_scan_report_body(
        "PAPER SCAN OPPORTUNITY LIST\nSession: US closed · Xetra cash\n",
        scan_time=True,
    )
    assert "Session: US closed · Xetra cash" in missing
    assert "session clock missing" not in missing
    dollars = honest_scan_report_body(
        "PAPER SCAN OPPORTUNITY LIST\n"
        "Generated: 2026-12-23T11:02:18Z\n"
        "BTC-USD      $   47,220.62\n"
        "SXR8.DE      $    741.94\n"
        "stop swing €189.24\n"
        "min volume $25M\n"
    )
    assert "€   47,220.62" in dollars
    assert "€    741.94" in dollars
    assert "$   47,220.62" not in dollars
    assert "€189.24" in dollars
    assert "$25M" in dollars
    assert stamp_paper_scan_eur(True) == ""


def test_scanner_report_heading_follows_scan_clock() -> None:
    scanner = object.__new__(MarketScanner)
    report = scanner._format_opportunities_report(
        {
            "scan_time": "2026-12-20T12:44:25Z",
            "crypto_leaders": [],
            "stock_breakouts": [],
            "recommendations": [],
            "listed_funds": [],
        }
    )
    assert PAPER_SCAN_REPORT_HEADING in report
    assert "PRE-MARKET OPPORTUNITY LIST" not in report
    assert "Session: weekend · stocks paused · crypto live" in report


def test_ensure_curated_seed_adds_german(tmp_path: Path):
    mgr = StockUniverseManager(data_dir=str(tmp_path))
    mgr.universe = {
        "last_updated": "",
        "total_stocks": 1,
        "stocks": {"AAPL": {"sector": "technology", "exchange": "NASDAQ", "added": "x"}},
        "sectors": {"technology": ["AAPL"]},
        "exchanges": {"NASDAQ": ["AAPL"]},
    }
    mgr._save_universe()
    added = mgr.ensure_curated_seed()
    assert "SAP.DE" in mgr.universe["stocks"]
    assert "BMW.DE" in mgr.universe["stocks"]
    assert added >= 30
    assert all(s.endswith(".DE") for s in GERMAN_XETRA_SEED)
