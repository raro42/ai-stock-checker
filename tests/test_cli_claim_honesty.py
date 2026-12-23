"""CLI + history summary must not invent flat 0 / True→1 marks."""

from __future__ import annotations

import pandas as pd
import pytest

from stock_checker.cli import (
    format_historical_summary,
    format_stock_info,
    _fmt_signed_pct,
    _fmt_signed_money,
    _fmt_volume,
)
from stock_checker.fetcher import StockFetcher


def test_cli_fmt_helpers_refuse_none_bool():
    assert _fmt_signed_pct(None) == "n/a"
    assert _fmt_signed_pct(True) == "n/a"
    assert _fmt_signed_pct(1.5) == "+1.50%"
    assert _fmt_signed_pct(-2.0) == "-2.00%"
    assert _fmt_signed_money(None) == "n/a"
    assert _fmt_signed_money(False) == "n/a"
    assert _fmt_signed_money(-3.2) == "€-3.20"
    assert _fmt_volume(None) == "n/a"
    assert _fmt_volume(True) == "n/a"
    assert _fmt_volume(0) == "0"
    assert _fmt_volume(1_500) == "1,500"


def test_format_historical_summary_speaks_na_on_missing():
    text = format_historical_summary(
        {
            "symbol": "AAPL",
            "period": "1mo",
            "interval": "1d",
            "summary": {
                "start_date": "2026-01-01",
                "end_date": "2026-01-31",
                "num_records": 20,
                "avg_volume": None,
                "price_change": None,
                "price_change_pct": None,
            },
        }
    )
    assert "Avg Volume:       n/a" in text
    assert "Price Change:     n/a" in text
    assert "Change %:         n/a" in text
    assert "+0.00" not in text
    assert "$0.00" not in text


def test_format_stock_info_refuses_bool_marks():
    text = format_stock_info(
        {
            "name": "Apple",
            "symbol": "AAPL",
            "current_price": True,
            "previous_close": False,
            "day_low": True,
            "day_high": True,
            "52_week_low": None,
            "52_week_high": None,
            "volume": True,
            "market_cap": True,
            "pe_ratio": False,
            "dividend_yield": None,
        }
    )
    assert "Current Price:    n/a" in text
    assert "Previous Close:   n/a" in text
    assert "Volume:           n/a" in text
    assert "Market Cap:       n/a" in text
    assert "P/E Ratio:        n/a" in text
    assert "Dividend Yield:   n/a" in text


def test_format_stock_info_pe_refuse_non_positive():
    """tradermonty #950: ≤0 PE speaks n/a — never invent cheap valuation."""
    for pe in (0.0, -4.0):
        text = format_stock_info(
            {
                "name": "X",
                "symbol": "X",
                "current_price": 10.0,
                "pe_ratio": pe,
            }
        )
        assert "P/E Ratio:        n/a" in text
    ok = format_stock_info(
        {
            "name": "X",
            "symbol": "X",
            "current_price": 10.0,
            "pe_ratio": 18.5,
        }
    )
    assert "P/E Ratio:        18.5" in ok
    priced = format_stock_info(
        {
            "name": "X",
            "symbol": "X",
            "current_price": 10.0,
            "market_cap": 1_000_000_000,
        }
    )
    assert "Current Price:    €10.00" in priced
    assert "Market Cap:       $1,000,000,000" in priced


def test_format_stock_info_dividend_refuse_negative_and_absurd():
    """Negative / >100% yield speaks n/a — 0 is a real no-dividend print."""
    text = format_stock_info(
        {
            "name": "X",
            "symbol": "X",
            "current_price": 10.0,
            "dividend_yield": -0.02,
        }
    )
    assert "Dividend Yield:   n/a" in text
    absurd = format_stock_info(
        {
            "name": "X",
            "symbol": "X",
            "current_price": 10.0,
            "dividend_yield": 1.5,
        }
    )
    assert "Dividend Yield:   n/a" in absurd
    zero = format_stock_info(
        {
            "name": "X",
            "symbol": "X",
            "current_price": 10.0,
            "dividend_yield": 0.0,
        }
    )
    assert "Dividend Yield:   0" in zero
    ok = format_stock_info(
        {
            "name": "X",
            "symbol": "X",
            "current_price": 10.0,
            "dividend_yield": 0.015,
        }
    )
    assert "Dividend Yield:   0.015" in ok


def test_historical_summary_refuses_bool_closes(monkeypatch):
    """tradermonty #655/#798: bool closes must not invent $1 / flat %."""
    idx = pd.to_datetime(["2026-01-01", "2026-01-02"])
    hist = pd.DataFrame(
        {
            "Close": [True, False],
            "Volume": [True, False],
        },
        index=idx,
    )
    monkeypatch.setattr(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        lambda *_a, **_k: hist,
    )
    out = StockFetcher().get_historical_data("AAPL", period="5d")
    summary = out["summary"]
    assert summary["avg_volume"] is None
    assert summary["price_change"] is None
    assert summary["price_change_pct"] is None


def test_historical_summary_keeps_real_flat_zero(monkeypatch):
    """Real flat closes still speak 0 change (not unavailable)."""
    idx = pd.to_datetime(["2026-01-01", "2026-01-02"])
    hist = pd.DataFrame(
        {
            "Close": [100.0, 100.0],
            "Volume": [0.0, 0.0],
        },
        index=idx,
    )
    monkeypatch.setattr(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        lambda *_a, **_k: hist,
    )
    out = StockFetcher().get_historical_data("AAPL", period="5d")
    summary = out["summary"]
    assert summary["avg_volume"] == 0.0
    assert summary["price_change"] == 0.0
    assert summary["price_change_pct"] == 0.0
    text = format_historical_summary(out)
    assert "Avg Volume:       0" in text
    assert "Price Change:     €+0.00" in text
    assert "Change %:         0.00%" in text


def test_historical_data_dedupes_mixed_tz_same_day(monkeypatch):
    """xang1234 align_closes: daily payload num_records is calendar days."""
    from datetime import datetime, timedelta, timezone

    utc = timezone.utc
    ny = timezone(timedelta(hours=-5))
    hist = pd.DataFrame(
        {
            "Close": [9.0, 10.0, 10.5, 11.0],
            "Volume": [100.0, 200.0, 250.0, 300.0],
        },
        index=[
            datetime(2024, 1, 1),
            datetime(2024, 1, 2, tzinfo=utc),
            datetime(2024, 1, 2, tzinfo=ny),
            datetime(2024, 1, 3),
        ],
    )
    monkeypatch.setattr(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        lambda *_a, **_k: hist,
    )
    out = StockFetcher().get_historical_data("AAPL", period="5d", interval="1d")
    assert out["summary"]["num_records"] == 3
    assert len(out["data"]) == 3
    # Last same-day stamp wins Close.
    assert out["data"]["2024-01-02"]["Close"] == 10.5


def test_historical_avg_volume_refuses_gap_stitch(monkeypatch):
    """tradermonty #655/#754 + xang1234: volume holes must not invent avg.

    Silent filter-then-mean used to stitch across Yahoo gaps (BTC vol /
    Sharpe equity refuse-any-gap peer). Contiguous clean window still speaks.
    """
    idx = pd.to_datetime(["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"])
    clean = pd.DataFrame(
        {
            "Close": [100.0, 101.0, 102.0, 103.0],
            "Volume": [1_000.0, 1_200.0, 1_100.0, 1_300.0],
        },
        index=idx,
    )
    monkeypatch.setattr(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        lambda *_a, **_k: clean,
    )
    clean_avg = StockFetcher().get_historical_data("AAPL", period="5d")["summary"][
        "avg_volume"
    ]
    assert clean_avg == pytest.approx(1_150.0)

    gappy = pd.DataFrame(
        {
            "Close": [100.0, 101.0, 102.0, 103.0],
            "Volume": [1_000.0, float("nan"), 1_100.0, 1_300.0],
        },
        index=idx,
    )
    monkeypatch.setattr(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        lambda *_a, **_k: gappy,
    )
    assert (
        StockFetcher().get_historical_data("AAPL", period="5d")["summary"]["avg_volume"]
        is None
    )

    # Drop-stitch would still speak mean([1000, 1100, 1300]) = 1133.3…
    stitch = pd.DataFrame(
        {
            "Close": [100.0, 101.0, 102.0],
            "Volume": [1_000.0, 1_100.0, 1_300.0],
        },
        index=idx[:3],
    )
    monkeypatch.setattr(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        lambda *_a, **_k: stitch,
    )
    stitch_avg = StockFetcher().get_historical_data("AAPL", period="5d")["summary"][
        "avg_volume"
    ]
    assert stitch_avg == pytest.approx(1_133.333333, rel=1e-6)

    bool_hole = pd.DataFrame(
        {
            "Close": [100.0, 101.0, 102.0],
            "Volume": [1_000.0, True, 1_300.0],
        },
        index=idx[:3],
    )
    monkeypatch.setattr(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        lambda *_a, **_k: bool_hole,
    )
    assert (
        StockFetcher().get_historical_data("AAPL", period="5d")["summary"]["avg_volume"]
        is None
    )


def test_historical_price_change_refuses_gap_stitch(monkeypatch):
    """tradermonty #655/#754 + xang1234: close holes must not invent period %.

    Endpoints-only first→last used to stitch across Yahoo mid-series gaps
    (avg_volume / BTC vol / Sharpe equity refuse-any-gap peer). Contiguous
    clean window still speaks.
    """
    idx = pd.to_datetime(["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"])
    clean = pd.DataFrame(
        {
            "Close": [100.0, 101.0, 102.0, 110.0],
            "Volume": [1_000.0, 1_200.0, 1_100.0, 1_300.0],
        },
        index=idx,
    )
    monkeypatch.setattr(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        lambda *_a, **_k: clean,
    )
    clean_sum = StockFetcher().get_historical_data("AAPL", period="5d")["summary"]
    assert clean_sum["price_change"] == pytest.approx(10.0)
    assert clean_sum["price_change_pct"] == pytest.approx(10.0)

    gappy = pd.DataFrame(
        {
            "Close": [100.0, float("nan"), 102.0, 110.0],
            "Volume": [1_000.0, 1_200.0, 1_100.0, 1_300.0],
        },
        index=idx,
    )
    monkeypatch.setattr(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        lambda *_a, **_k: gappy,
    )
    gap_sum = StockFetcher().get_historical_data("AAPL", period="5d")["summary"]
    assert gap_sum["price_change"] is None
    assert gap_sum["price_change_pct"] is None
    # Volume window still clean — avg stays honest independently.
    assert gap_sum["avg_volume"] == pytest.approx(1_150.0)

    bool_hole = pd.DataFrame(
        {
            "Close": [100.0, True, 110.0],
            "Volume": [1_000.0, 1_100.0, 1_300.0],
        },
        index=idx[:3],
    )
    monkeypatch.setattr(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        lambda *_a, **_k: bool_hole,
    )
    bool_sum = StockFetcher().get_historical_data("AAPL", period="5d")["summary"]
    assert bool_sum["price_change"] is None
    assert bool_sum["price_change_pct"] is None

    zero_hole = pd.DataFrame(
        {
            "Close": [100.0, 0.0, 110.0],
            "Volume": [1_000.0, 1_100.0, 1_300.0],
        },
        index=idx[:3],
    )
    monkeypatch.setattr(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        lambda *_a, **_k: zero_hole,
    )
    zero_sum = StockFetcher().get_historical_data("AAPL", period="5d")["summary"]
    assert zero_sum["price_change"] is None
    assert zero_sum["price_change_pct"] is None


def test_historical_summary_dedupes_mixed_tz_same_day(monkeypatch):
    """xang1234 align_closes: summary % / avg use calendar-day last-wins.

    Two same-day stamps must not invent a phantom daily bar into period
    change or volume mean (MarketAnalyzer / promote frame peer).
    """
    from datetime import datetime, timedelta, timezone

    utc = timezone.utc
    ny = timezone(timedelta(hours=-5))
    frame = pd.DataFrame(
        {
            "Close": [100.0, 105.0, 110.0, 120.0],
            "Volume": [1_000.0, 1_100.0, 1_300.0, 1_200.0],
        },
        index=[
            datetime(2024, 1, 1),
            datetime(2024, 1, 2, tzinfo=utc),
            datetime(2024, 1, 2, tzinfo=ny),  # same day wins → 110 / 1300
            datetime(2024, 1, 3),
        ],
    )
    monkeypatch.setattr(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        lambda *_a, **_k: frame,
    )
    summary = StockFetcher().get_historical_data("AAPL", period="5d")["summary"]
    # Deduped closes: 100 → 110 → 120 (not 100→120 across four phantom bars).
    assert summary["price_change"] == pytest.approx(20.0)
    assert summary["price_change_pct"] == pytest.approx(20.0)
    assert summary["avg_volume"] == pytest.approx((1000.0 + 1300.0 + 1200.0) / 3.0)
