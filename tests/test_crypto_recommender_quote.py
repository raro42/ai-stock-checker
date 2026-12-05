"""tradermonty #896/#655: crypto rebalance quote must not invent 52w / prev from %."""

from __future__ import annotations

import pytest

from stock_checker.intelligent_trader import _crypto_recommender_quote_from_binance


def test_crypto_quote_prefers_open_24h_as_previous_close() -> None:
    row = _crypto_recommender_quote_from_binance(
        "BTC-USD",
        {
            "open_24h": 100_000.0,
            "change_24h": 10.0,
            "high_24h": 120_000.0,
            "low_24h": 100_000.0,
        },
        price=110_000.0,
    )
    assert row["symbol"] == "BTC-USD"
    assert row["current_price"] == 110_000.0
    assert row["daily_change"] == 10.0
    assert row["previous_close"] == pytest.approx(100_000.0)
    # Day tape must not masquerade as a year range.
    assert row["52_week_high"] is None
    assert row["52_week_low"] is None
    assert row["source"] == "binance"


def test_crypto_quote_refuses_prev_invent_from_change_without_open() -> None:
    """After open_24h refuse / missing, do not back-solve calm prev from %."""
    row = _crypto_recommender_quote_from_binance(
        "BTC-USD",
        {
            "change_24h": 10.0,
            "high_24h": 120_000.0,
            "low_24h": 100_000.0,
        },
        price=110_000.0,
    )
    assert row["daily_change"] == 10.0
    assert row["previous_close"] is None
    assert row["52_week_high"] is None
    assert row["52_week_low"] is None


def test_crypto_quote_refuses_bool_open_even_with_readable_change() -> None:
    row = _crypto_recommender_quote_from_binance(
        "ETH-USD",
        {
            "open_24h": True,
            "change_24h": 5.0,
            "high_24h": 4_000.0,
            "low_24h": 3_000.0,
        },
        price=3_500.0,
    )
    assert row["previous_close"] is None
    assert row["daily_change"] == 5.0


def test_crypto_quote_prefers_open_to_last_over_contradicting_change() -> None:
    """API change_24h must not invent calm daily% against kept open_24h."""
    row = _crypto_recommender_quote_from_binance(
        "BTC-USD",
        {
            "open_24h": 100_000.0,
            "change_24h": -50.0,  # contradicts open→last (+10%)
            "high_24h": 120_000.0,
            "low_24h": 95_000.0,
        },
        price=110_000.0,
    )
    assert row["previous_close"] == pytest.approx(100_000.0)
    assert row["daily_change"] == pytest.approx(10.0)


def test_crypto_quote_daily_from_open_when_change_missing() -> None:
    row = _crypto_recommender_quote_from_binance(
        "BTC-USD",
        {"open_24h": 100.0, "high_24h": 110.0, "low_24h": 95.0},
        price=110.0,
    )
    assert row["previous_close"] == pytest.approx(100.0)
    assert row["daily_change"] == pytest.approx(10.0)


def test_crypto_quote_refuses_bool_gap_change_and_keeps_52w_none() -> None:
    for junk in (True, False, None, "up", float("nan")):
        row = _crypto_recommender_quote_from_binance(
            "ETH-USD",
            {"change_24h": junk, "high_24h": 4_000.0, "low_24h": 3_000.0},
            price=3_500.0,
        )
        assert row["previous_close"] is None
        assert row["daily_change"] is None
        assert row["52_week_high"] is None
        assert row["52_week_low"] is None


def test_crypto_quote_tolerates_bad_binance_shape() -> None:
    row = _crypto_recommender_quote_from_binance("BTC-USD", None, price=100.0)
    assert row["previous_close"] is None
    assert row["daily_change"] is None
    assert row["52_week_high"] is None
