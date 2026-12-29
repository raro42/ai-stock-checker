#!/usr/bin/env python3
"""Unit tests for market hours helpers (no network)."""

from datetime import date, datetime, timezone
from pathlib import Path

import pytz

from stock_checker.german_universe import GERMAN_XETRA_SEED
from stock_checker.market_hours import (
    PAPER_SCAN_REPORT_HEADING,
    heal_scan_report_signed_table_pcts,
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


def test_heal_scan_report_signs_unsigned_table_pcts():
    """Archived tables printed unsigned 24h beside rec ``+1.29%``."""
    old = (
        "PAPER SCAN OPPORTUNITY LIST\n"
        "Generated: 2026-12-27T12:51:37Z\n"
        "TOP RECOMMENDATIONS (Ranked by Opportunity Score)\n"
        "1      ETH-USD      crypto     momentum         12.5  €  1,593.36  +1.29% 24h momentum, 2.4% volatility\n"
        "TOP CRYPTO MOMENTUM LEADERS\n"
        "Symbol       Price           24h%       Volatility   Score\n"
        "ETH-USD      €    1,593.36     1.29%        2.37%     12.5\n"
        "STOCK BREAKOUTS (Near 52-Week Highs)\n"
        "TMO        healthcare          €    500.00       0.00% STRONG\n"
        "LISTED FUNDS (ETF / metal ETC)\n"
        "SXR8.DE    US equity        €    742.70      0.70%     -1.67%     28.4\n"
        "4GLD.DE    gold             €    108.11     -0.04%    -27.50%     27.0\n"
        "End of Report\n"
    )
    got = heal_scan_report_signed_table_pcts(old)
    assert "+1.29% 24h momentum, 2.4% volatility" in got
    crypto = got.split("TOP CRYPTO", 1)[1].split("STOCK BREAKOUTS", 1)[0]
    assert "+1.29%" in crypto
    assert "1.29%" not in crypto.replace("+1.29%", "")
    assert "2.37%" in crypto
    assert "+2.37%" not in crypto
    assert "+0.00% STRONG" in got
    assert "+0.70%" in got.split("LISTED FUNDS", 1)[1]
    assert "-1.67%" in got
    assert "-0.04%" in got
    already = heal_scan_report_signed_table_pcts(got)
    assert already == got
    signed_vol = old.replace("2.37%", "+2.37%")
    unsigned_again = heal_scan_report_signed_table_pcts(signed_vol)
    unsigned_crypto = unsigned_again.split("TOP CRYPTO", 1)[1].split(
        "STOCK BREAKOUTS", 1
    )[0]
    assert "2.37%" in unsigned_crypto
    assert "+2.37%" not in unsigned_crypto
    displayed = honest_scan_report_body(old)
    assert "+1.29%" in displayed.split("TOP CRYPTO", 1)[1]
    assert "+2.37%" not in displayed.split("TOP CRYPTO", 1)[1]
    assert "+0.70%" in displayed.split("LISTED FUNDS", 1)[1]
    live = honest_scan_report_body(
        old,
        scan_doc={
            "crypto_leaders": [
                {
                    "symbol": "ETH-USD",
                    "volatility": 2.372202230559175,
                }
            ]
        },
    )
    live_crypto = live.split("TOP CRYPTO", 1)[1].split("STOCK BREAKOUTS", 1)[0]
    assert "2.37%" in live_crypto
    assert "+2.37%" not in live_crypto
    assert "2.4%" not in live_crypto.replace("2.37%", "")
    assert "+1.29% 24h momentum, 2.37% volatility" in live
    na_chg = heal_scan_report_signed_table_pcts(
        "TOP CRYPTO MOMENTUM LEADERS\n"
        "ETH-USD      €    1,593.36       n/a        2.37%     12.5\n"
        "STOCK BREAKOUTS (Near 52-Week Highs)\n"
    )
    na_crypto = na_chg.split("TOP CRYPTO", 1)[1]
    assert "2.37%" in na_crypto
    assert "+2.37%" not in na_crypto
    assert "n/a" in na_crypto


def test_honest_scan_report_speaks_breakout_24h_from_json():
    """Archived breakout why/table hid MA ``+1.80%`` beside stored JSON."""
    old = (
        "PAPER SCAN OPPORTUNITY LIST\n"
        "Generated: 2026-12-27T21:23:54Z\n"
        "TOP RECOMMENDATIONS (Ranked by Opportunity Score)\n"
        "2      MA           stock      breakout         40.0  €    685.49  "
        "STRONG breakout, +0.00% from 52w high · stop atr €665.88 (−2.86%)\n"
        "STOCK BREAKOUTS (Near 52-Week Highs)\n"
        "Symbol     Sector               Price        From High    Strength\n"
        "MA         payments             €    685.49      +0.00% STRONG\n"
        "End of Report\n"
    )
    live = honest_scan_report_body(
        old,
        scan_doc={
            "recommendations": [
                {
                    "symbol": "MA",
                    "asset_class": "stock",
                    "strategy": "breakout",
                    "change_24h": 1.7999019855354417,
                    "reasoning": (
                        "STRONG breakout, +0.00% from 52w high · "
                        "stop atr €665.88 (−2.86%)"
                    ),
                }
            ],
            "stock_breakouts": [
                {
                    "symbol": "MA",
                    "daily_change_pct": 1.7999019855354417,
                    "pct_from_high": 0.0,
                }
            ],
        },
    )
    recs = live.split("TOP RECOMMENDATIONS", 1)[1].split("STOCK BREAKOUTS", 1)[0]
    stocks = live.split("STOCK BREAKOUTS", 1)[1]
    assert "+0.00% from 52w high · +1.80% 24h" in recs
    assert "24h%" in stocks
    assert "+1.80%" in stocks
    assert "+0.00%" in stocks
    ma_row = next(line for line in stocks.splitlines() if line.startswith("MA"))
    assert "+1.80% +0.00%" not in ma_row
    silent = honest_scan_report_body(old)
    assert "+1.80%" not in silent
    assert "from 52w high · +1.80%" not in silent


def test_honest_scan_report_speaks_breakout_score_from_json():
    """Archived VZ table hid rec ``39.2`` beside stored from-high JSON."""
    old = (
        "PAPER SCAN OPPORTUNITY LIST\n"
        "Generated: 2026-12-28T04:01:33Z\n"
        "TOP RECOMMENDATIONS (Ranked by Opportunity Score)\n"
        "2      VZ           stock      breakout         39.2  €     51.29  "
        "STRONG breakout, -0.75% from 52w high · +0.85% 24h\n"
        "STOCK BREAKOUTS (Near 52-Week Highs)\n"
        "Symbol     Sector               Price        24h%       From High    Strength\n"
        "VZ         telecom              €     51.29     +0.85%      -0.75% STRONG\n"
        "PG         consumer             €    176.49     +0.78%      -0.98% STRONG\n"
        "AMC        yahoo_mover          €      3.91     +3.71%      -1.51% MODERATE\n"
        "End of Report\n"
    )
    live = honest_scan_report_body(
        old,
        scan_doc={
            "recommendations": [
                {
                    "symbol": "VZ",
                    "asset_class": "stock",
                    "strategy": "breakout",
                    "score": 39.2453560371517,
                }
            ],
            "stock_breakouts": [
                {
                    "symbol": "VZ",
                    "pct_from_high": -0.7546439628482983,
                    "daily_change_pct": 0.8454581203303179,
                },
                {
                    "symbol": "PG",
                    "pct_from_high": -0.9818222621184919,
                    "daily_change_pct": 0.7765659795580504,
                    "score": 39.01817773788151,
                },
                {
                    "symbol": "AMC",
                    "pct_from_high": -1.5113350125944598,
                    "daily_change_pct": 3.713527851458889,
                    "score": True,
                },
            ],
        },
    )
    stocks = live.split("STOCK BREAKOUTS", 1)[1]
    assert "Score" in stocks
    vz = next(line for line in stocks.splitlines() if line.startswith("VZ"))
    pg = next(line for line in stocks.splitlines() if line.startswith("PG"))
    amc = next(line for line in stocks.splitlines() if line.startswith("AMC"))
    assert "39.2" in vz
    assert "39.0" in pg
    assert "n/a" in amc
    assert "38.5" not in amc
    silent = honest_scan_report_body(old)
    assert "Score" not in silent.split("STOCK BREAKOUTS", 1)[1]


def test_honest_scan_report_speaks_crypto_atr_from_json():
    """Archived ETH rec why hid the Ideas chip stop beside stored JSON."""
    archived = "stop atr €1,474.99 (−6.52%) · tgt +20% · R:R 3.1 (ok)"
    stop = (
        "stop atr €1,474.99 (-6.52%) · research tgt +20% · "
        "research R:R 3.1 (ok) · vs live TP +10% R:R 1.5 (thin) · "
        "RR 1 · inside live SL -10%"
    )
    old = (
        "PAPER SCAN OPPORTUNITY LIST\n"
        "Generated: 2026-12-27T22:39:56Z\n"
        "TOP RECOMMENDATIONS (Ranked by Opportunity Score)\n"
        "1      ETH-USD      crypto     momentum         12.1  €  1,577.84  "
        "+0.42% 24h momentum, 3.26% volatility\n"
        "TOP CRYPTO MOMENTUM LEADERS\n"
        "ETH-USD      €    1,577.84    +0.42%       3.26%     12.1\n"
        "End of Report\n"
    )
    live = honest_scan_report_body(
        old,
        scan_doc={
            "recommendations": [
                {
                    "symbol": "ETH-USD",
                    "asset_class": "crypto",
                    "strategy": "momentum",
                    "change_24h": 0.4238852327549902,
                    "volatility": 3.2592602047328474,
                    "reasoning": "+0.42% 24h momentum, 3.26% volatility",
                }
            ],
            "crypto_leaders": [
                {
                    "symbol": "ETH-USD",
                    "risk_note": archived,
                    "volatility": 3.2592602047328474,
                }
            ],
        },
    )
    recs = live.split("TOP RECOMMENDATIONS", 1)[1].split("TOP CRYPTO", 1)[0]
    assert "+0.42% 24h momentum, 3.26% volatility · " + stop in recs
    silent = honest_scan_report_body(old)
    assert stop not in silent


def test_honest_scan_report_speaks_listed_fund_risk_from_json():
    """Archived SXR8 rec why hid the Screener ``risk n/a`` beside stored JSON."""
    note = "risk n/a (stop ≥ entry)"
    old = (
        "PAPER SCAN OPPORTUNITY LIST\n"
        "Generated: 2026-12-28T00:39:45Z\n"
        "TOP RECOMMENDATIONS (Ranked by Opportunity Score)\n"
        "5      SXR8.DE      etf        fund             28.4  €    742.70  "
        "US equity fund · +0.70% 24h · -1.67% from 52w high\n"
        "LISTED FUNDS / METALS\n"
        "SXR8.DE    US equity        €    742.70    +0.70%     -1.67%     28.4\n"
        "End of Report\n"
    )
    live = honest_scan_report_body(
        old,
        scan_doc={
            "recommendations": [
                {
                    "symbol": "SXR8.DE",
                    "asset_class": "etf",
                    "strategy": "fund",
                    "reasoning": (
                        "US equity fund · +0.70% 24h · -1.67% from 52w high"
                    ),
                    "risk_note": note,
                }
            ],
            "listed_funds": [
                {
                    "symbol": "SXR8.DE",
                    "risk_note": note,
                }
            ],
        },
    )
    recs = live.split("TOP RECOMMENDATIONS", 1)[1].split("LISTED FUNDS", 1)[0]
    assert (
        "US equity fund · +0.70% 24h · -1.67% from 52w high · risk n/a"
    ) in recs
    assert note not in recs
    silent = honest_scan_report_body(old)
    assert note not in silent
    lying = old.replace(
        "US equity fund · +0.70% 24h · -1.67% from 52w high",
        "US equity fund · +0.70% 24h · -1.67% from 52w high · " + note,
    )
    healed = honest_scan_report_body(
        lying,
        scan_doc={
            "recommendations": [
                {
                    "symbol": "SXR8.DE",
                    "asset_class": "etf",
                    "strategy": "fund",
                    "reasoning": (
                        "US equity fund · +0.70% 24h · -1.67% from 52w high · "
                        + note
                    ),
                    "risk_note": note,
                }
            ],
            "listed_funds": [{"symbol": "SXR8.DE", "risk_note": note}],
        },
    )
    assert "stop ≥ entry" not in healed
    assert "risk n/a" in healed


def test_honest_scan_report_speaks_sleeve_table_risk_from_json():
    """Archived scan tables hid rec/chip stops beside stored JSON."""
    archived_stop = "stop atr €1,474.99 (−6.52%) · tgt +20% · R:R 3.1 (ok)"
    archived_swing = "stop swing €128.73 (−3.38%) · tgt +20% · R:R 5.9 (ok)"
    stop = (
        "stop atr €1,474.99 (-6.52%) · research tgt +20% · "
        "research R:R 3.1 (ok) · vs live TP +10% R:R 1.5 (thin) · "
        "RR 1 · inside live SL -10%"
    )
    swing = (
        "stop swing €128.73 (-3.38%) · research tgt +20% · "
        "research R:R 5.9 (ok) · vs live TP +8% R:R 2.4 (ok) · "
        "designed RR 1.6 · inside live SL -5%"
    )
    fund = "risk n/a (stop ≥ entry)"
    old = (
        "PAPER SCAN OPPORTUNITY LIST\n"
        "Generated: 2026-12-28T06:11:05Z\n"
        "TOP RECOMMENDATIONS (Ranked by Opportunity Score)\n"
        "1      ETH-USD      crypto     momentum         12.1  €  1,577.84  "
        "+0.42% 24h momentum, 3.26% volatility · " + archived_stop + "\n"
        "TOP CRYPTO MOMENTUM LEADERS\n"
        "Symbol       Price           24h%       Volatility   Score\n"
        "ETH-USD      €    1,577.84    +0.42%       3.26%     12.1\n"
        "STOCK BREAKOUTS (Near 52-Week Highs)\n"
        "Symbol     Sector               Price        24h%       From High    Strength     Score\n"
        "CSCO       technology           €    133.23     +1.63%      -0.55% STRONG         39.4\n"
        "LISTED FUNDS (ETF / metal ETC)\n"
        "Symbol     Theme            Price        24h%       From High    Score\n"
        "SXR8.DE    US equity        €    742.70    +0.70%     -1.67%     28.4\n"
        "End of Report\n"
    )
    live = honest_scan_report_body(
        old,
        scan_doc={
            "crypto_leaders": [
                {"symbol": "ETH-USD", "score": 12.1, "risk_note": archived_stop}
            ],
            "stock_breakouts": [
                {
                    "symbol": "CSCO",
                    "score": 39.447637530790466,
                    "risk_note": archived_swing,
                }
            ],
            "listed_funds": [
                {"symbol": "SXR8.DE", "score": 28.4, "risk_note": fund}
            ],
        },
    )
    crypto = live.split("TOP CRYPTO", 1)[1].split("STOCK BREAKOUTS", 1)[0]
    stocks = live.split("STOCK BREAKOUTS", 1)[1].split("LISTED FUNDS", 1)[0]
    funds = live.split("LISTED FUNDS", 1)[1]
    assert stop in crypto
    assert swing in stocks
    assert "risk n/a" in funds
    assert fund not in funds
    assert "39.4" in stocks
    silent = honest_scan_report_body(old)
    assert stop not in silent.split("TOP CRYPTO", 1)[1]
    already = honest_scan_report_body(
        live,
        scan_doc={
            "crypto_leaders": [
                {"symbol": "ETH-USD", "score": 12.1, "risk_note": archived_stop}
            ],
            "stock_breakouts": [
                {
                    "symbol": "CSCO",
                    "score": 39.447637530790466,
                    "risk_note": archived_swing,
                }
            ],
            "listed_funds": [
                {"symbol": "SXR8.DE", "score": 28.4, "risk_note": fund}
            ],
        },
    )
    assert already.count(stop) == live.count(stop)


def test_honest_scan_report_groups_ungrouped_stop_euros():
    """Archived rec stops printed ``€47277.76`` beside scan last ``€49,845.79``."""
    old = (
        "PAPER SCAN OPPORTUNITY LIST\n"
        "Generated: 2026-12-27T15:01:18Z\n"
        "TOP RECOMMENDATIONS (Ranked by Opportunity Score)\n"
        "2      ALV.DE       stock      breakout         39.5  €    482.60  "
        "STRONG breakout, -0.49% from 52w high · stop atr €469.40 (−2.7%)\n"
        "3      BRK.A        stock      breakout         39.4  € 49,845.79  "
        "STRONG breakout · stop atr €47277.76 (−5.2%)\n"
        "End of Report\n"
    )
    got = honest_scan_report_body(old)
    assert "stop atr €47,277.76" in got
    leftover = got.replace("€47,277.76", "")
    assert "€47277.76" not in leftover
    assert "stop atr €469.40" in got
    assert "(-2.74%)" in got
    assert "−2.74%" not in got
    assert "−2.7%" not in got
    assert "(-5.15%)" in got
    assert "−5.15%" not in got
    assert "−5.2%" not in got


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
