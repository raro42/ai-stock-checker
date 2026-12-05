#!/usr/bin/env python3
"""Unit tests for technical indicators (no network)."""

import math

import pytest

from stock_checker.technical_indicators import (
    TechnicalIndicators,
    coerce_correlation,
    coerce_dividend_yield,
    coerce_nonneg,
    coerce_pe,
    coerce_range_pct,
    coerce_rsi,
    coerce_volume_ratio,
    daily_pct_change,
    week_range_position,
)


def test_daily_pct_change_healthy():
    assert daily_pct_change(110.0, 100.0) == pytest.approx(10.0)
    assert daily_pct_change(99.0, 100.0) == pytest.approx(-1.0)


@pytest.mark.parametrize(
    "price,prev",
    [
        (None, 100.0),
        (100.0, None),
        (True, 100.0),
        (100.0, True),
        (True, True),
        (0, 100.0),
        (100.0, 0),
        (float("nan"), 100.0),
        (100.0, float("nan")),
        ("100", 100.0),
        (100.0, "100"),
    ],
)
def test_daily_pct_change_invalid_is_unavailable(price, prev):
    """tradermonty #798/#655: bad marks ≠ invented flat +0.00."""
    assert daily_pct_change(price, prev) is None


def test_coerce_pe_requires_positive():
    """tradermonty #950/#655: non-positive PE must not invent cheap valuation."""
    assert coerce_pe(22.5) == 22.5
    assert coerce_pe(0.01) == 0.01
    assert coerce_pe(0.0) is None
    assert coerce_pe(-5.0) is None
    assert coerce_pe(True) is None
    assert coerce_pe(False) is None
    assert coerce_pe(math.nan) is None
    assert coerce_pe(None) is None
    assert coerce_pe("22") is None


def test_coerce_dividend_yield_fraction_band():
    """tradermonty #950/#655: yield fraction outside [0,1] must not invent income."""
    assert coerce_dividend_yield(0.0) == 0.0
    assert coerce_dividend_yield(0.015) == 0.015
    assert coerce_dividend_yield(1.0) == 1.0
    assert coerce_dividend_yield(1.01) is None
    assert coerce_dividend_yield(1.5) is None
    assert coerce_dividend_yield(15.0) is None
    assert coerce_dividend_yield(-0.01) is None
    assert coerce_dividend_yield(True) is None
    assert coerce_dividend_yield(False) is None
    assert coerce_dividend_yield(math.nan) is None
    assert coerce_dividend_yield(None) is None
    assert coerce_dividend_yield("0.02") is None


def test_coerce_rsi_and_range_pct_band():
    """tradermonty #655/#936/#950: oscillators outside [0,100] are unavailable."""
    assert coerce_rsi(25.0) == 25.0
    assert coerce_rsi(0.0) == 0.0
    assert coerce_rsi(100.0) == 100.0
    assert coerce_rsi(-0.1) is None
    assert coerce_rsi(100.1) is None
    assert coerce_rsi(True) is None
    assert coerce_rsi(math.nan) is None
    assert coerce_range_pct(50.0) == 50.0
    assert coerce_range_pct(-1.0) is None
    assert coerce_range_pct(101.0) is None
    assert coerce_range_pct(False) is None


def test_coerce_nonneg_and_volume_ratio_refuses_negative():
    """tradermonty #655/#896/#950: negative ≥0 meters must not invent soft marks."""
    assert coerce_nonneg(1.5) == 1.5
    assert coerce_nonneg(0.0) == 0.0
    assert coerce_nonneg(-0.1) is None
    assert coerce_nonneg(True) is None
    assert coerce_nonneg(False) is None
    assert coerce_nonneg(math.nan) is None
    assert coerce_nonneg(None) is None
    assert coerce_volume_ratio(1.5) == 1.5
    assert coerce_volume_ratio(0.0) == 0.0
    assert coerce_volume_ratio(-0.1) is None
    assert coerce_volume_ratio(True) is None
    assert coerce_volume_ratio(False) is None
    assert coerce_volume_ratio(math.nan) is None
    assert coerce_volume_ratio(None) is None


def test_coerce_correlation_band():
    """tradermonty #655/#900/#950: |corr| > 1 must not invent volume soft marks."""
    assert coerce_correlation(0.0) == 0.0
    assert coerce_correlation(1.0) == 1.0
    assert coerce_correlation(-1.0) == -1.0
    assert coerce_correlation(0.5) == 0.5
    assert coerce_correlation(1.01) is None
    assert coerce_correlation(-1.01) is None
    assert coerce_correlation(True) is None
    assert coerce_correlation(False) is None
    assert coerce_correlation(math.nan) is None
    assert coerce_correlation(None) is None


def test_signal_score_refuses_out_of_band_correlation():
    """Damaged bag corr outside [-1,1] ≠ invent ±15 high-volume soft marks."""
    # High volume alone (no usable corr) still contributes a sleeve count
    # but must not add the ±15 bullish/bearish confirmation.
    signals = {
        "volume": {"volume_ratio": 2.0, "price_volume_correlation": 2.0},
    }
    score = TechnicalIndicators._calculate_signal_score(signals)
    assert score == pytest.approx(0.0)

    signals_ok = {
        "volume": {"volume_ratio": 2.0, "price_volume_correlation": 0.8},
    }
    assert TechnicalIndicators._calculate_signal_score(signals_ok) == pytest.approx(15.0)

    signals_bear = {
        "volume": {"volume_ratio": 2.0, "price_volume_correlation": -0.8},
    }
    assert TechnicalIndicators._calculate_signal_score(signals_bear) == pytest.approx(-15.0)


def test_signal_score_refuses_bool_nan_macd_histogram():
    """tradermonty #655/#900 + xang1234: bool/NaN MACD ≠ clip-invent ±score."""
    # True*10 → +10 clipped; False*10 → 0 still counted as a calm sleeve.
    assert (
        TechnicalIndicators._calculate_signal_score(
            {"macd": {"histogram": True}}
        )
        is None
    )
    assert (
        TechnicalIndicators._calculate_signal_score(
            {"macd": {"histogram": False}}
        )
        is None
    )
    assert (
        TechnicalIndicators._calculate_signal_score(
            {"macd": {"histogram": math.nan}}
        )
        is None
    )
    assert (
        TechnicalIndicators._calculate_signal_score({"macd": "junk"}) is None
    )
    # Real histogram still scores (clipped ±30).
    assert TechnicalIndicators._calculate_signal_score(
        {"macd": {"histogram": 0.5}}
    ) == pytest.approx(5.0)
    assert TechnicalIndicators._calculate_signal_score(
        {"macd": {"histogram": 10.0}}
    ) == pytest.approx(30.0)
    # Bool sibling must not wipe a readable RSI sleeve.
    mixed = TechnicalIndicators._calculate_signal_score(
        {"rsi": 25.0, "macd": {"histogram": True}}
    )
    assert mixed == pytest.approx(30.0)


def test_signal_score_refuses_bool_nan_bb_position():
    """tradermonty #655/#950 + xang1234: bool/NaN BB ≠ invent ±20 soft marks."""
    # False→0.0 oversold (+20); True→1.0 overbought (−20).
    assert (
        TechnicalIndicators._calculate_signal_score(
            {"bollinger": {"position": False}}
        )
        is None
    )
    assert (
        TechnicalIndicators._calculate_signal_score(
            {"bollinger": {"position": True}}
        )
        is None
    )
    assert (
        TechnicalIndicators._calculate_signal_score(
            {"bollinger": {"position": math.nan}}
        )
        is None
    )
    assert (
        TechnicalIndicators._calculate_signal_score({"bollinger": "junk"})
        is None
    )
    # Real band position still scores; outside [0,1] is a real outside-band print.
    assert TechnicalIndicators._calculate_signal_score(
        {"bollinger": {"position": 0.1}}
    ) == pytest.approx(20.0)
    assert TechnicalIndicators._calculate_signal_score(
        {"bollinger": {"position": 0.9}}
    ) == pytest.approx(-20.0)
    assert TechnicalIndicators._calculate_signal_score(
        {"bollinger": {"position": -0.2}}
    ) == pytest.approx(20.0)
    assert TechnicalIndicators._calculate_signal_score(
        {"bollinger": {"position": 0.5}}
    ) == pytest.approx(0.0)
    mixed = TechnicalIndicators._calculate_signal_score(
        {"rsi": 25.0, "bollinger": {"position": True}}
    )
    assert mixed == pytest.approx(30.0)


def test_week_range_position_heals_stale_high_low():
    """tradermonty #936 + xang1234: never invent >100% / <0% of range."""
    assert week_range_position(110.0, 120.0, 80.0) == (
        110.0,
        120.0,
        80.0,
        pytest.approx(75.0),
    )
    assert week_range_position(130.0, 120.0, 80.0) == (
        130.0,
        130.0,
        80.0,
        pytest.approx(100.0),
    )
    assert week_range_position(70.0, 120.0, 80.0) == (
        70.0,
        120.0,
        70.0,
        pytest.approx(0.0),
    )
    assert week_range_position(True, 120.0, 80.0) is None
    assert week_range_position(100.0, True, 80.0) is None
    assert week_range_position(100.0, 120.0, math.nan) is None


def test_rsi_insufficient_data_returns_none():
    assert TechnicalIndicators.calculate_rsi([1, 2, 3], period=14) is None


def test_rsi_all_gains_near_100():
    # Strictly increasing series → RSI should be high
    prices = [float(i) for i in range(1, 40)]
    rsi = TechnicalIndicators.calculate_rsi(prices, period=14)
    assert rsi is not None
    assert rsi > 70


def test_rsi_flat_window_is_unavailable():
    """tradermonty #896/#655: flat closes must not invent RSI=100."""
    prices = [100.0] * 30
    assert TechnicalIndicators.calculate_rsi(prices, period=14) is None


def test_rsi_all_losses_near_0():
    prices = [float(i) for i in range(40, 0, -1)]
    rsi = TechnicalIndicators.calculate_rsi(prices, period=14)
    assert rsi is not None
    assert rsi < 30


def test_rsi_wilder_differs_from_naive_mean_on_mixed_series():
    """Wilder RSI should be defined and in 0-100 for a mixed series."""
    prices = [
        44, 44.34, 44.09, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08,
        45.89, 46.03, 45.61, 46.28, 46.28, 46.00, 46.03, 46.41, 46.22, 45.64,
        46.21, 46.25, 45.71, 46.45, 45.78, 45.35, 44.03, 44.18, 44.22, 44.57,
        43.42, 42.66, 43.13,
    ]
    rsi = TechnicalIndicators.calculate_rsi([float(x) for x in prices], period=14)
    assert rsi is not None
    assert 0 < rsi < 100


@pytest.mark.parametrize(
    "bad",
    [None, True, "100", 0, 0.0, -1, float("nan"), float("inf"), -float("inf")],
)
def test_rsi_invalid_close_is_unavailable(bad):
    """tradermonty #655/#754: gap/zero/NaN closes ≠ a real RSI score."""
    prices = [float(i) for i in range(1, 31)]
    prices[15] = bad
    assert TechnicalIndicators.calculate_rsi(prices, period=14) is None


def test_rsi_clean_history_still_scores():
    """Valid positive finite closes keep Wilder RSI (not unavailable)."""
    prices = [float(i) for i in range(1, 31)]
    rsi = TechnicalIndicators.calculate_rsi(prices, period=14)
    assert rsi is not None
    assert math.isfinite(rsi)
    assert 0.0 <= rsi <= 100.0


def test_indicator_period_bool_refuse_true_to_one_bar():
    """tradermonty #700/#655 + xang1234/portfolio AI: True→1-bar invent refused."""
    prices = [float(i) for i in range(1, 40)]
    volumes = [1000.0 + i for i in range(len(prices))]
    highs = [p + 0.5 for p in prices]
    lows = [p - 0.5 for p in prices]
    # Bool period must not invent RSI(1) / MACD EMA(1) / BB(1) / ATR(1) / vol(1).
    assert TechnicalIndicators.calculate_rsi(prices, period=True) is None  # type: ignore[arg-type]
    assert TechnicalIndicators.calculate_rsi(prices, period=False) is None  # type: ignore[arg-type]
    assert TechnicalIndicators.calculate_macd(prices, fast_period=True) is None  # type: ignore[arg-type]
    assert TechnicalIndicators.calculate_macd(prices, slow_period=True) is None  # type: ignore[arg-type]
    assert TechnicalIndicators.calculate_macd(prices, signal_period=True) is None  # type: ignore[arg-type]
    assert TechnicalIndicators.calculate_bollinger_bands(prices, period=True) is None  # type: ignore[arg-type]
    assert TechnicalIndicators.calculate_bollinger_bands(prices, std_dev=True) is None  # type: ignore[arg-type]
    assert TechnicalIndicators.calculate_atr(highs, lows, prices, period=True) is None  # type: ignore[arg-type]
    assert TechnicalIndicators.analyze_volume(volumes, prices, period=True) is None  # type: ignore[arg-type]
    # Real windows still score.
    assert TechnicalIndicators.calculate_rsi(prices, period=14) is not None
    assert TechnicalIndicators.calculate_macd(prices) is not None
    assert TechnicalIndicators.calculate_bollinger_bands(prices, period=20) is not None
    assert TechnicalIndicators.calculate_atr(highs, lows, prices, period=14) is not None
    assert TechnicalIndicators.analyze_volume(volumes, prices, period=20) is not None


def _enough_closes_for_macd(n: int = 50) -> list[float]:
    return [10.0 + (i % 7) * 0.25 for i in range(n)]


@pytest.mark.parametrize(
    "bad",
    [None, True, "100", 0, 0.0, -1, float("nan"), float("inf"), -float("inf")],
)
def test_macd_invalid_close_is_unavailable(bad):
    """Same price-bar gate as RSI: gap/zero/NaN closes ≠ a real MACD histogram."""
    prices = _enough_closes_for_macd()
    prices[20] = bad
    assert TechnicalIndicators.calculate_macd(prices) is None


def test_macd_clean_history_still_scores():
    prices = _enough_closes_for_macd()
    macd = TechnicalIndicators.calculate_macd(prices)
    assert macd is not None
    assert all(math.isfinite(macd[k]) for k in ("macd", "signal", "histogram"))


def test_macd_flat_window_is_unavailable():
    """tradermonty #896/#655: flat closes must not invent macd=signal=hist=0."""
    prices = [100.0] * 50
    assert TechnicalIndicators.calculate_macd(prices) is None


@pytest.mark.parametrize(
    "bad",
    [None, True, "100", 0, 0.0, -1, float("nan"), float("inf"), -float("inf")],
)
def test_bollinger_invalid_close_is_unavailable(bad):
    """Same price-bar gate as RSI: gap/zero/NaN closes ≠ fake band position."""
    prices = [float(i) for i in range(1, 31)]
    prices[10] = bad
    assert TechnicalIndicators.calculate_bollinger_bands(prices, period=20) is None


def test_bollinger_clean_history_still_scores():
    prices = [float(i) for i in range(1, 31)]
    bb = TechnicalIndicators.calculate_bollinger_bands(prices, period=20)
    assert bb is not None
    assert all(math.isfinite(bb[k]) for k in ("upper", "middle", "lower", "position", "bandwidth"))


def test_bollinger_zero_width_flat_window_is_unavailable():
    """tradermonty #896/#655: flat closes must not invent mid position=0.5."""
    prices = [100.0] * 25
    assert TechnicalIndicators.calculate_bollinger_bands(prices, period=20) is None


def test_bollinger_nonpositive_middle_is_unavailable(monkeypatch):
    """tradermonty #900: bandwidth with middle≤0 must not invent calm 0."""
    import numpy as np

    prices = [float(i) for i in range(80, 100)]
    real_mean = np.mean

    def _neg_mean(arr, *args, **kwargs):
        return -abs(float(real_mean(arr, *args, **kwargs)))

    monkeypatch.setattr(
        "stock_checker.technical_indicators.np.mean", _neg_mean
    )
    assert TechnicalIndicators.calculate_bollinger_bands(prices, period=20) is None


@pytest.mark.parametrize(
    "bad",
    [None, True, "100", 0, 0.0, -1, float("nan"), float("inf"), -float("inf")],
)
def test_atr_invalid_ohlc_is_unavailable(bad):
    """tradermonty #655/#754 on ATR: bad high/low/close ≠ real volatility."""
    n = 30
    highs = [11.0 + i * 0.1 for i in range(n)]
    lows = [9.0 + i * 0.1 for i in range(n)]
    closes = [10.0 + i * 0.1 for i in range(n)]
    closes[12] = bad
    assert TechnicalIndicators.calculate_atr(highs, lows, closes, period=14) is None
    highs2 = list(highs)
    highs2[5] = bad
    assert TechnicalIndicators.calculate_atr(highs2, lows, closes, period=14) is None


def test_atr_clean_history_still_scores():
    n = 30
    highs = [11.0 + i * 0.1 for i in range(n)]
    lows = [9.0 + i * 0.1 for i in range(n)]
    closes = [10.0 + i * 0.1 for i in range(n)]
    atr = TechnicalIndicators.calculate_atr(highs, lows, closes, period=14)
    assert atr is not None
    assert math.isfinite(atr)
    assert atr > 0


def test_atr_flat_ohlc_window_is_unavailable():
    """tradermonty #896/#655: flat OHLC must not invent ATR=0 as calm zero-vol."""
    n = 30
    highs = [100.0] * n
    lows = [100.0] * n
    closes = [100.0] * n
    assert TechnicalIndicators.calculate_atr(highs, lows, closes, period=14) is None


def _ohlc_with_early_wide_bar(n: int = 30, period: int = 14):
    """Quiet bars then one early spike so Wilder ≠ trailing SMA of last N TRs."""
    highs = [10.5] * n
    lows = [9.5] * n
    closes = [10.0] * n
    # First TR window index 1..period — spike at bar period//2 so it seeds Wilder
    # but falls outside a trailing SMA of the last `period` TRs on long history.
    spike = period // 2
    highs[spike] = 20.0
    lows[spike] = 9.5
    closes[spike] = 15.0
    return highs, lows, closes


def _trailing_sma_atr(highs, lows, closes, period: int = 14) -> float:
    trs = []
    for i in range(1, len(closes)):
        trs.append(
            max(
                highs[i] - lows[i],
                abs(highs[i] - closes[i - 1]),
                abs(lows[i] - closes[i - 1]),
            )
        )
    return sum(trs[-period:]) / float(period)


def _wilder_atr_reference(highs, lows, closes, period: int = 14) -> float:
    trs = []
    for i in range(1, len(closes)):
        trs.append(
            max(
                highs[i] - lows[i],
                abs(highs[i] - closes[i - 1]),
                abs(lows[i] - closes[i - 1]),
            )
        )
    atr = sum(trs[:period]) / float(period)
    for tr in trs[period:]:
        atr = ((atr * (period - 1)) + tr) / float(period)
    return atr


def test_atr_uses_wilder_not_trailing_sma():
    """xang1234 #749: ATR must be Wilder RMA, not mean of last N true ranges."""
    highs, lows, closes = _ohlc_with_early_wide_bar()
    atr = TechnicalIndicators.calculate_atr(highs, lows, closes, period=14)
    assert atr is not None
    assert atr == pytest.approx(_wilder_atr_reference(highs, lows, closes), rel=1e-9)
    sma = _trailing_sma_atr(highs, lows, closes, period=14)
    assert atr != pytest.approx(sma, rel=1e-6)


def test_atr_wilder_seed_on_short_history():
    """Exactly period+1 bars → ATR equals seed mean of first period TRs."""
    n = 15  # period 14 → 14 true ranges
    highs = [10.5 + (i % 3) * 0.1 for i in range(n)]
    lows = [9.5 + (i % 3) * 0.05 for i in range(n)]
    closes = [10.0 + (i % 3) * 0.08 for i in range(n)]
    # Keep close inside [low, high]
    for i in range(n):
        closes[i] = min(max(closes[i], lows[i]), highs[i])
    atr = TechnicalIndicators.calculate_atr(highs, lows, closes, period=14)
    assert atr is not None
    assert atr == pytest.approx(_wilder_atr_reference(highs, lows, closes), rel=1e-9)
    # On exact seed length, Wilder seed == trailing SMA of all TRs
    assert atr == pytest.approx(_trailing_sma_atr(highs, lows, closes), rel=1e-9)


def test_coerce_high_low_pair_refuses_inverted():
    """Day/52w high < low must not invent a calm range (ATR OHLC peer)."""
    from stock_checker.technical_indicators import (
        coerce_high_low_pair,
        coerce_in_high_low,
    )

    assert coerce_high_low_pair(120.0, 80.0) == (120.0, 80.0)
    assert coerce_high_low_pair(100.0, 100.0) == (100.0, 100.0)  # flat ok
    assert coerce_high_low_pair(80.0, 120.0) == (None, None)
    assert coerce_high_low_pair(120.0, None) == (120.0, None)
    assert coerce_high_low_pair(None, 80.0) == (None, 80.0)
    assert coerce_high_low_pair(True, 80.0) == (None, 80.0)
    assert coerce_high_low_pair(120.0, False) == (120.0, None)
    # Last outside day tape → clear (Screener note_from_day_range peer).
    assert coerce_high_low_pair(112.0, 108.0, price=110.0) == (112.0, 108.0)
    assert coerce_high_low_pair(112.0, 108.0, price=112.0) == (112.0, 108.0)
    assert coerce_high_low_pair(112.0, 108.0, price=107.0) == (None, None)
    assert coerce_high_low_pair(112.0, 108.0, price=113.0) == (None, None)
    assert coerce_high_low_pair(112.0, 108.0, price=True) == (112.0, 108.0)
    assert coerce_high_low_pair(112.0, 108.0, price=None) == (112.0, 108.0)

    # Day open outside tape → clear; incomplete tape keeps a valid open.
    assert coerce_in_high_low(110.0, 112.0, 108.0) == 110.0
    assert coerce_in_high_low(112.0, 112.0, 108.0) == 112.0
    assert coerce_in_high_low(107.0, 112.0, 108.0) is None
    assert coerce_in_high_low(113.0, 112.0, 108.0) is None
    assert coerce_in_high_low(110.0, 112.0, None) == 110.0
    assert coerce_in_high_low(110.0, None, 108.0) == 110.0
    assert coerce_in_high_low(110.0, 100.0, 120.0) is None  # inverted
    assert coerce_in_high_low(True, 112.0, 108.0) is None
    assert coerce_in_high_low(None, 112.0, 108.0) is None

    from stock_checker.technical_indicators import coerce_day_session_marks

    assert coerce_day_session_marks(109.0, 112.0, 108.0, price=110.0) == (
        109.0,
        112.0,
        108.0,
    )
    assert coerce_day_session_marks(115.0, 112.0, 108.0, price=110.0) == (
        None,
        112.0,
        108.0,
    )
    # Last outside a complete tape → clear open too (not “incomplete keep”).
    assert coerce_day_session_marks(109.0, 112.0, 108.0, price=120.0) == (
        None,
        None,
        None,
    )
    # Inverted complete tape → clear open + bounds.
    assert coerce_day_session_marks(110.0, 100.0, 120.0, price=110.0) == (
        None,
        None,
        None,
    )
    # Missing provider tape keeps a valid open.
    assert coerce_day_session_marks(109.0, None, None, price=110.0) == (
        109.0,
        None,
        None,
    )


def test_atr_inverted_high_low_is_unavailable():
    """high < low is not a real bar — refuse ATR (xang1234 claim honesty)."""
    n = 30
    highs = [11.0 + i * 0.1 for i in range(n)]
    lows = [9.0 + i * 0.1 for i in range(n)]
    closes = [10.0 + i * 0.1 for i in range(n)]
    highs[10], lows[10] = lows[10], highs[10]
    assert TechnicalIndicators.calculate_atr(highs, lows, closes, period=14) is None


def test_atr_close_outside_range_is_unavailable():
    """Close above high or below low ≠ usable OHLC for volatility."""
    n = 30
    highs = [11.0 + i * 0.1 for i in range(n)]
    lows = [9.0 + i * 0.1 for i in range(n)]
    closes = [10.0 + i * 0.1 for i in range(n)]
    closes[8] = highs[8] + 1.0
    assert TechnicalIndicators.calculate_atr(highs, lows, closes, period=14) is None
    closes[8] = 10.0 + 8 * 0.1
    closes[9] = lows[9] - 1.0
    assert TechnicalIndicators.calculate_atr(highs, lows, closes, period=14) is None


def _enough_volume_bars(n: int = 25) -> tuple[list[float], list[float]]:
    prices = [10.0 + (i % 5) * 0.2 for i in range(n)]
    volumes = [1000.0 + (i % 7) * 50.0 for i in range(n)]
    return volumes, prices


@pytest.mark.parametrize(
    "bad",
    [None, True, "100", 0, 0.0, -1, float("nan"), float("inf"), -float("inf")],
)
def test_analyze_volume_invalid_close_is_unavailable(bad):
    """tradermonty #655/#754 lineage: gap/zero/NaN closes ≠ fake volume surge."""
    volumes, prices = _enough_volume_bars()
    prices[10] = bad
    assert TechnicalIndicators.analyze_volume(volumes, prices, period=20) is None


@pytest.mark.parametrize(
    "bad",
    [None, True, "100", -1, float("nan"), float("inf"), -float("inf")],
)
def test_analyze_volume_invalid_volume_is_unavailable(bad):
    """Negative / non-finite / non-numeric volume ≠ a real ratio/correlation."""
    volumes, prices = _enough_volume_bars()
    volumes[8] = bad
    assert TechnicalIndicators.analyze_volume(volumes, prices, period=20) is None


def test_analyze_volume_length_mismatch_is_unavailable():
    volumes, prices = _enough_volume_bars()
    assert TechnicalIndicators.analyze_volume(volumes[:-1], prices, period=20) is None


def test_analyze_volume_clean_history_still_scores():
    volumes, prices = _enough_volume_bars()
    # Zero prints are allowed (no trades that bar)
    volumes[3] = 0.0
    out = TechnicalIndicators.analyze_volume(volumes, prices, period=20)
    assert out is not None
    assert all(
        math.isfinite(out[k])
        for k in ("current_volume", "avg_volume", "volume_ratio", "price_volume_correlation")
    )
    assert out["current_volume"] >= 0.0
    assert out["avg_volume"] > 0.0


def test_analyze_volume_zero_print_window_is_unavailable():
    """tradermonty #896/#892: empty volume reference ≠ invent normal 1.0 ratio."""
    volumes, prices = _enough_volume_bars()
    volumes = [0.0] * len(volumes)
    assert TechnicalIndicators.analyze_volume(volumes, prices, period=20) is None


def test_analyze_volume_one_bar_window_is_unavailable():
    """tradermonty #896/#892: 1-bar window has no volume_reference (self=mean)."""
    volumes = [1_000_000.0]
    prices = [100.0]
    # period=1 would invent volume_ratio=1.0 and correlation=0.0 as calm.
    assert TechnicalIndicators.analyze_volume(volumes, prices, period=1) is None
    # Two bars with a real reference window still score.
    volumes2 = [800_000.0, 1_000_000.0]
    prices2 = [99.0, 100.0]
    out = TechnicalIndicators.analyze_volume(volumes2, prices2, period=2)
    assert out is not None
    assert out["volume_ratio"] == pytest.approx(1_000_000.0 / ((800_000.0 + 1_000_000.0) / 2.0))


def test_analyze_volume_constant_series_is_unavailable():
    """tradermonty #900 hedge-ratio: constant price/volume ≠ invent corr 0.0."""
    volumes, prices = _enough_volume_bars()
    flat_prices = [100.0] * len(prices)
    assert TechnicalIndicators.analyze_volume(volumes, flat_prices, period=20) is None
    flat_volumes = [1_000_000.0] * len(volumes)
    assert TechnicalIndicators.analyze_volume(flat_volumes, prices, period=20) is None


def test_generate_signals_flat_tape_score_unavailable():
    """Empty indicator set ≠ invent overall_score=0 / HOLD (claim honesty)."""
    prices = [100.0] * 40
    highs = [100.0] * 40
    lows = [100.0] * 40
    volumes = [0.0] * 40
    out = TechnicalIndicators.generate_signals(
        prices, volumes=volumes, highs=highs, lows=lows
    )
    # Flat closes refuse RSI/MACD/BB; zero volume refuses volume; flat ATR None.
    assert "rsi" not in out
    assert "macd" not in out
    assert "bollinger" not in out
    assert "volume" not in out
    assert "atr" not in out
    assert "volatility" not in out
    assert out["overall_score"] is None
    assert out["overall_signal"] == "unavailable"


def test_generate_signals_moving_tape_still_scores():
    """Mixed closes still produce a real overall score (not unavailable)."""
    prices = [100.0 + (i % 7) * 0.5 - 1.0 for i in range(40)]
    highs = [p + 0.3 for p in prices]
    lows = [p - 0.3 for p in prices]
    volumes = [1_000.0 + (i % 5) * 100.0 for i in range(40)]
    out = TechnicalIndicators.generate_signals(
        prices, volumes=volumes, highs=highs, lows=lows
    )
    assert out["overall_score"] is not None
    assert math.isfinite(out["overall_score"])
    assert out["overall_signal"] in ("BUY", "SELL", "HOLD")
    assert "atr" in out
    assert "volatility" in out
    assert out["volatility"] > 0.0
