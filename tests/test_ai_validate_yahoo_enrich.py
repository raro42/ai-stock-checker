"""tradermonty #896/#655: AI-validate Yahoo enrich must not invent tape."""

from __future__ import annotations

from stock_checker.intelligent_trader import _ai_validate_apply_yahoo_info


def test_ai_validate_apply_yahoo_info_refuses_bool_and_fills_readable() -> None:
    row = {
        "volume": None,
        "pe_ratio": None,
        "52_week_high": None,
        "52_week_low": None,
        "previous_close": None,
    }
    _ai_validate_apply_yahoo_info(
        row,
        {
            "volume": True,
            "regularMarketVolume": 12_500_000.0,
            "trailingPE": False,
            "forwardPE": 18.5,
            "fiftyTwoWeekHigh": True,
            "fiftyTwoWeekLow": 90.0,
            "previousClose": 100.0,
        },
    )
    assert row["volume"] == 12_500_000.0
    assert row["pe_ratio"] == 18.5
    assert row["52_week_high"] is None  # bool refused; no invent
    assert row["52_week_low"] == 90.0
    assert row["previous_close"] == 100.0


def test_ai_validate_apply_yahoo_info_does_not_overwrite_present() -> None:
    row = {
        "volume": 1_000.0,
        "pe_ratio": 22.0,
        "52_week_high": 200.0,
        "52_week_low": 80.0,
        "previous_close": 150.0,
    }
    _ai_validate_apply_yahoo_info(
        row,
        {
            "volume": 99.0,
            "trailingPE": 1.0,
            "fiftyTwoWeekHigh": 999.0,
            "fiftyTwoWeekLow": 1.0,
            "previousClose": 2.0,
        },
    )
    assert row["volume"] == 1_000.0
    assert row["pe_ratio"] == 22.0
    assert row["52_week_high"] == 200.0
    assert row["52_week_low"] == 80.0
    assert row["previous_close"] == 150.0


def test_ai_validate_apply_yahoo_info_regular_market_previous_close_alt() -> None:
    """xang1234 #843 / fetcher peer: regularMarketPreviousClose fills prev."""
    row = {"previous_close": None}
    _ai_validate_apply_yahoo_info(
        row,
        {"previousClose": True, "regularMarketPreviousClose": 101.5},
    )
    assert row["previous_close"] == 101.5


def test_ai_validate_apply_yahoo_info_keeps_gaps_when_info_junk() -> None:
    row = {
        "volume": None,
        "pe_ratio": None,
        "52_week_high": None,
        "52_week_low": None,
        "previous_close": None,
    }
    _ai_validate_apply_yahoo_info(
        row,
        {
            "volume": True,
            "regularMarketVolume": False,
            "trailingPE": True,
            "forwardPE": None,
            "fiftyTwoWeekHigh": 0,
            "fiftyTwoWeekLow": -1,
            "previousClose": True,
            "regularMarketPreviousClose": False,
        },
    )
    assert row["volume"] is None
    assert row["pe_ratio"] is None
    assert row["52_week_high"] is None
    assert row["52_week_low"] is None
    assert row["previous_close"] is None


def test_ai_validate_apply_yahoo_info_ignores_bad_shapes() -> None:
    row = {"volume": None}
    _ai_validate_apply_yahoo_info(row, None)  # type: ignore[arg-type]
    _ai_validate_apply_yahoo_info("x", {"volume": 1.0})  # type: ignore[arg-type]
    assert row["volume"] is None


def test_ai_validate_apply_yahoo_info_pe_refuse_non_positive() -> None:
    """tradermonty #950: ≤0 trailing/forward PE must not invent cheap bag PE."""
    row = {"pe_ratio": None}
    _ai_validate_apply_yahoo_info(
        row,
        {"trailingPE": 0.0, "forwardPE": -4.0},
    )
    assert row["pe_ratio"] is None

    # Loss-making trailing falls through to readable forward.
    row2 = {"pe_ratio": None}
    _ai_validate_apply_yahoo_info(
        row2,
        {"trailingPE": 0.0, "forwardPE": 19.2},
    )
    assert row2["pe_ratio"] == 19.2


def test_ai_validate_apply_yahoo_info_refuses_inverted_52w() -> None:
    """ATR OHLC peer: scrambled high < low must not invent a calm 52w range."""
    row = {"52_week_high": None, "52_week_low": None}
    _ai_validate_apply_yahoo_info(
        row,
        {"fiftyTwoWeekHigh": 80.0, "fiftyTwoWeekLow": 200.0},
    )
    assert row["52_week_high"] is None
    assert row["52_week_low"] is None

    # Filling a low that inverts an existing high clears both.
    row2 = {"52_week_high": 90.0, "52_week_low": None}
    _ai_validate_apply_yahoo_info(
        row2,
        {"fiftyTwoWeekLow": 150.0},
    )
    assert row2["52_week_high"] is None
    assert row2["52_week_low"] is None
