#!/usr/bin/env python3
"""
Technical indicators for market analysis.
Implements RSI, MACD, Bollinger Bands, and volume analysis.
"""

from __future__ import annotations

import math
import numbers
from typing import List, Dict, Optional

import numpy as np


def _valid_close(price: object) -> bool:
    """tradermonty #655/#754: close must be a real finite positive number (never bool)."""
    if isinstance(price, bool) or not isinstance(price, numbers.Real):
        return False
    value = float(price)
    return math.isfinite(value) and value > 0.0


def daily_pct_change(price: object, prev: object) -> Optional[float]:
    """Daily % change, or None when either print is bool/gap/NaN/non-positive.

    tradermonty #798/#655: missing/invalid marks are unavailable — never invent
    a flat ``+0.00`` (or ``True→1.0``) for AI prompts.
    """
    if not (_valid_close(price) and _valid_close(prev)):
        return None
    p, q = float(price), float(prev)
    return ((p - q) / q) * 100.0


def week_range_position(
    price: object, high_52w: object, low_52w: object
) -> Optional[tuple[float, float, float, float]]:
    """Return ``(price, high, low, pct_of_range)`` in ``[0, 100]``, or None.

    tradermonty #936 + xang1234/portfolio AI after ``breakout_from_high`` heal:
    a print above the claimed 52w high (or below the claimed low) is a stale
    range — never invent ``>100%`` / ``<0% of range`` for AI prompts. Heal the
    bound to the print so High/Low stay consistent with position.
    """
    if not (
        _valid_close(price) and _valid_close(high_52w) and _valid_close(low_52w)
    ):
        return None
    px, hi, lo = float(price), float(high_52w), float(low_52w)
    if px > hi:
        hi = px
    if px < lo:
        lo = px
    if lo > hi:
        return None
    span = hi - lo
    if span <= 0:
        return px, hi, lo, 100.0
    return px, hi, lo, ((px - lo) / span) * 100.0


def _finite_signed(value: object) -> bool:
    """Finite real (may be ≤0); never bool — ``float(True)`` is 1.0."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        return False
    return math.isfinite(float(value))


def coerce_score(value: object) -> Optional[float]:
    """Finite score, or None when bool/gap/NaN/non-numeric.

    tradermonty #700/#655 + xang1234/portfolio AI: never ``float(raw or 0)`` /
    ``True→1.0`` into entry ranking or desk score columns. Zero is a real score.
    """
    if value is None or not _finite_signed(value):
        return None
    return float(value)  # type: ignore[arg-type]


def coerce_pe(value: object) -> Optional[float]:
    """Trailing P/E ``> 0``, or None when bool/gap/NaN/non-positive.

    tradermonty #950/#655 + xang1234/portfolio AI: loss-making / blank→0 PE
    must not invent cheap valuation soft marks or AI/CLI P/E lines
    (parity with recommender ``pe > 0`` and market_cap ``> 0``).
    """
    if not _finite_signed(value):
        return None
    v = float(value)  # type: ignore[arg-type]
    if v <= 0.0:
        return None
    return v


def coerce_dividend_yield(value: object) -> Optional[float]:
    """Yahoo dividend yield fraction in ``[0, 1]``, or None when out of band.

    tradermonty #950/#655 + xang1234/portfolio AI after PE/yield/cap intake:
    Yahoo ``dividendYield`` is a fraction (0.015 = 1.5%). Negative already
    refused via ``coerce_nonneg``; ``> 1`` (``>100%``) / percent-style prints
    (``1.5``, ``15``) must not invent calm income into the quote bag or CLI.
    Zero is a real no-dividend print.
    """
    if not _finite_signed(value):
        return None
    v = float(value)  # type: ignore[arg-type]
    if v < 0.0 or v > 1.0:
        return None
    return v


def coerce_high_low_pair(
    high: object, low: object, *, price: object = None
) -> tuple[Optional[float], Optional[float]]:
    """Positive high/low with ``high ≥ low``, or clear both when inverted/stale.

    tradermonty ATR OHLC integrity (#655/#754) + xang1234/portfolio AI after
    yield-band refuse: positive-but-scrambled ``high < low`` must not invent a
    calm day/52w range into the quote bag, CLI, or AI enrich. One readable side
    alone stays incomplete (not inverted). Equal high==low is a real flat print.

    Optional ``price`` (day last): when the print sits outside ``[low, high]``,
    clear both bounds — Screener ``note_from_day_range`` already refuses entry
    outside the day tape; intake must not keep a calm day range that contradicts
    the last mark. Do **not** pass 52w last here (new highs/lows are real).
    """
    hi = float(high) if _valid_close(high) else None
    lo = float(low) if _valid_close(low) else None
    if hi is None or lo is None:
        return hi, lo
    if hi < lo:
        return None, None
    if price is not None and _valid_close(price):
        px = float(price)  # type: ignore[arg-type]
        if px < lo or px > hi:
            return None, None
    return hi, lo


def coerce_in_high_low(
    price: object, high: object, low: object
) -> Optional[float]:
    """Keep ``price`` only when it sits inside a readable ``[low, high]``.

    tradermonty #655/#754 + xang1234/portfolio AI after day last-vs-tape refuse:
    day open (or any secondary print) outside the day tape must not invent a
    calm OHLC open after close-in-range already gated ATR bars. Incomplete
    high/low keeps a valid price (one-side tape ≠ invent). Inverted high < low
    clears the print.
    """
    if not _valid_close(price):
        return None
    px = float(price)  # type: ignore[arg-type]
    if not (_valid_close(high) and _valid_close(low)):
        return px
    hi, lo = float(high), float(low)  # type: ignore[arg-type]
    if hi < lo:
        return None
    if px < lo or px > hi:
        return None
    return px


def coerce_day_session_marks(
    open_: object,
    high: object,
    low: object,
    *,
    price: object = None,
) -> tuple[Optional[float], Optional[float], Optional[float]]:
    """Day ``(open, high, low)`` with open-vs-tape + last-vs-tape honesty.

    tradermonty #655/#754 + xang1234/portfolio AI after open-vs-tape alone:
    gating open against a *post*-clear ``None, None`` day range looks like an
    incomplete provider tape and keeps the open — so last-outside / inverted
    clears left a calm open from the same contradicted session. Gate open
    against the provider tape first; when a complete readable hi/lo pair is
    cleared (inverted or last outside), clear open too. One-sided / missing
    provider hi/lo still keeps a valid open.
    """
    had_complete = _valid_close(high) and _valid_close(low)
    open_px = coerce_in_high_low(open_, high, low)
    day_hi, day_lo = coerce_high_low_pair(high, low, price=price)
    if had_complete and day_hi is None and day_lo is None:
        open_px = None
    return open_px, day_hi, day_lo


def coerce_rsi(value: object) -> Optional[float]:
    """Wilder RSI in ``[0, 100]``, or None when bool/gap/NaN/out-of-band.

    tradermonty #655/#917/#950 + xang1234/portfolio AI: RSI is a 0–100
    oscillator — negative / ``>100`` must not invent oversold/overbought
    (parity with PE ``> 0`` and ``week_range_position`` ``[0, 100]``).
    """
    if not _finite_signed(value):
        return None
    v = float(value)  # type: ignore[arg-type]
    if v < 0.0 or v > 100.0:
        return None
    return v


def coerce_range_pct(value: object) -> Optional[float]:
    """52-week range position in ``[0, 100]``, or None when out-of-band.

    tradermonty #936/#950 + xang1234/portfolio AI after ``week_range_position``:
    ``<0`` / ``>100`` must not invent cheap/overextended fundamental marks.
    """
    if not _finite_signed(value):
        return None
    v = float(value)  # type: ignore[arg-type]
    if v < 0.0 or v > 100.0:
        return None
    return v


def coerce_nonneg(value: object) -> Optional[float]:
    """Finite ``≥ 0``, or None when bool/gap/NaN/negative.

    tradermonty #655/#900/#950 + xang1234/portfolio AI: shared refuse for
    volume ratio, volatility %, and other non-negative meters — ``True→1`` /
    negative damaged bags must not invent quiet/high soft marks. Zero is a
    real quiet print.
    """
    if not _finite_signed(value):
        return None
    v = float(value)  # type: ignore[arg-type]
    if v < 0.0:
        return None
    return v


def coerce_volume_ratio(value: object) -> Optional[float]:
    """Current÷avg volume ratio ``≥ 0``, or None when bool/gap/NaN/negative.

    tradermonty #655/#896/#950 + xang1234/portfolio AI after RSI/PE/range
    refuse: a negative ratio must not invent thin-volume soft marks
    (``vr < 0.7`` → −3) or BTC volume confirmation from damaged bags.
    Zero is a real quiet print.
    """
    return coerce_nonneg(value)


def coerce_correlation(value: object) -> Optional[float]:
    """Pearson correlation / signed sentiment in ``[-1, 1]``, or None when
    bool/gap/NaN/out-of-band.

    tradermonty #655/#900/#950 + xang1234/portfolio AI after volume_ratio
    refuse: ``|corr| > 1`` / bool must not invent high-volume bullish/bearish
    soft marks from damaged bags. Same band for news/OpenBB sentiment —
    clamp-to-band invents ±soft points; refuse instead. Zero is a real
    uncorrelated / neutral print.
    """
    if not _finite_signed(value):
        return None
    v = float(value)  # type: ignore[arg-type]
    if v < -1.0 or v > 1.0:
        return None
    return v


def coerce_nonneg_int(value: object) -> Optional[int]:
    """Non-negative int, or None when bool/gap/NaN (never ``True→1`` / ``False→0``).

    tradermonty #700/#655 + xang1234/portfolio AI — slot caps, sample meters,
    and book knobs must not invent a one-slot / one-fill count from a bool.
    """
    if value is None or not _finite_signed(value):
        return None
    n = int(value)  # type: ignore[arg-type]
    if n < 0:
        return None
    return n


def _coerce_indicator_period(period: object) -> Optional[int]:
    """Positive indicator window, or None when bool/gap/NaN (never ``True→1``).

    tradermonty #700/#655 + xang1234/portfolio AI after regime SMA / RS lookback
    refuse: ``int(True)`` must not invent RSI/MACD/BB/ATR/volume over a 1-bar
    window.
    """
    n = coerce_nonneg_int(period)
    if n is None or n <= 0:
        return None
    return n


def coerce_unix_ts(value: object) -> Optional[float]:
    """Unix epoch seconds, or None when bool/gap/NaN/non-positive.

    tradermonty #655 / xang1234 / portfolio AI: ``float(True)==1.0`` invents
    ~1970 hold age (past min-hold / cooldown clear). Missing/invalid → unknown.
    """
    if not _finite_signed(value):
        return None
    ts = float(value)  # type: ignore[arg-type]
    if ts <= 0.0:
        return None
    return ts


def _valid_volume(volume: object) -> bool:
    """Volume may be zero (no prints) but never negative / non-finite / non-numeric."""
    if isinstance(volume, bool) or not isinstance(volume, numbers.Real):
        return False
    value = float(volume)
    return math.isfinite(value) and value >= 0.0


def _valid_ohlc_bar(high: object, low: object, close: object) -> bool:
    """Positive finite OHLC with high ≥ low and close inside [low, high]."""
    if not (_valid_close(high) and _valid_close(low) and _valid_close(close)):
        return False
    h, lo, c = float(high), float(low), float(close)
    return h >= lo and lo <= c <= h


def coerce_ohlcv_bar(
    *,
    open_: object,
    high: object,
    low: object,
    close: object,
    volume: object = None,
    date: object = None,
) -> Optional[Dict]:
    """Build one OHLCV bar, or None when any print is bool/gap/inverted.

    tradermonty #700/#655 + xang1234/portfolio AI: never ``float(True)`` /
    ``float(Volume or 0)`` invent ``True→$1`` OHLC or ``True→1`` volume into
    overnight / CLI Yahoo loaders after promote ``bars_from_closes`` refuse.
    Missing volume → 0 (real no-print); bool/NaN volume refuses the bar.
    """
    if not _valid_ohlc_bar(high, low, close):
        return None
    # Open must sit inside [low, high] — close already gated; open-outside
    # used to invent a calm bar after ATR integrity left the open free.
    open_px = coerce_in_high_low(open_, high, low)
    if open_px is None:
        return None
    if volume is None:
        vol = 0.0
    elif not _valid_volume(volume):
        return None
    else:
        vol = float(volume)
    bar: Dict = {
        "open": open_px,
        "high": float(high),  # type: ignore[arg-type]
        "low": float(low),  # type: ignore[arg-type]
        "close": float(close),  # type: ignore[arg-type]
        "volume": vol,
    }
    if date is not None:
        bar["date"] = date
    return bar


class TechnicalIndicators:
    """Calculate technical indicators for trading signals."""

    @staticmethod
    def calculate_rsi(prices: List[float], period: int = 14) -> Optional[float]:
        """
        Calculate Relative Strength Index (RSI) using Wilder smoothing.

        Args:
            prices: List of closing prices (oldest to newest)
            period: RSI period (default 14)

        Returns:
            RSI value between 0-100, or None if insufficient / invalid data
        """
        # tradermonty #700/#655: refuse bool period — True→RSI(1) invent.
        n = _coerce_indicator_period(period)
        if n is None:
            return None
        if len(prices) < n + 1:
            return None
        # Gap/zero/NaN closes must not become a fake oversold/overbought score
        if any(not _valid_close(p) for p in prices):
            return None

        deltas = np.diff(np.asarray(prices, dtype=float))
        gains = np.where(deltas > 0, deltas, 0.0)
        losses = np.where(deltas < 0, -deltas, 0.0)

        # Seed with simple average of first `period` changes
        avg_gain = float(np.mean(gains[:n]))
        avg_loss = float(np.mean(losses[:n]))

        # Wilder exponential smoothing for remaining bars
        for i in range(n, len(gains)):
            avg_gain = ((avg_gain * (n - 1)) + gains[i]) / n
            avg_loss = ((avg_loss * (n - 1)) + losses[i]) / n

        # Flat window (no up or down moves): do not invent RSI=100 as a
        # calm/overbought reading — same claim honesty as BB std=0 → None
        # and analyze_volume mean≤0 → None. Pure gains (loss=0, gain>0) stay 100.
        if avg_gain == 0.0 and avg_loss == 0.0:
            return None
        if avg_loss == 0.0:
            return 100.0

        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        if not math.isfinite(rsi):
            return None
        return float(rsi)

    @staticmethod
    def calculate_macd(
        prices: List[float],
        fast_period: int = 12,
        slow_period: int = 26,
        signal_period: int = 9
    ) -> Optional[Dict[str, float]]:
        """
        Calculate MACD (Moving Average Convergence Divergence).

        Args:
            prices: List of closing prices
            fast_period: Fast EMA period (default 12)
            slow_period: Slow EMA period (default 26)
            signal_period: Signal line period (default 9)

        Returns:
            Dict with macd, signal, histogram, or None if insufficient / invalid data
        """
        # tradermonty #700/#655: refuse bool periods — True→EMA(1) invent.
        fast_n = _coerce_indicator_period(fast_period)
        slow_n = _coerce_indicator_period(slow_period)
        signal_n = _coerce_indicator_period(signal_period)
        if fast_n is None or slow_n is None or signal_n is None:
            return None
        if len(prices) < slow_n + signal_n:
            return None
        # Gap/zero/NaN closes must not become a fake MACD histogram
        if any(not _valid_close(p) for p in prices):
            return None

        prices_array = np.asarray(prices, dtype=float)
        # Flat window: do not invent macd=signal=histogram=0 as a calm
        # bearish/neutral print — generate_signals maps hist≤0 → bearish.
        # Same claim honesty as RSI flat → None and BB std=0 → None.
        if float(np.ptp(prices_array)) == 0.0:
            return None

        # Calculate EMAs
        fast_ema = TechnicalIndicators._calculate_ema(prices_array, fast_n)
        slow_ema = TechnicalIndicators._calculate_ema(prices_array, slow_n)

        # MACD line
        macd_line = fast_ema - slow_ema

        # Signal line (EMA of MACD)
        signal_line = TechnicalIndicators._calculate_ema(macd_line, signal_n)

        # Histogram
        macd_v = float(macd_line[-1])
        signal_v = float(signal_line[-1])
        histogram = macd_v - signal_v
        if not all(math.isfinite(v) for v in (macd_v, signal_v, histogram)):
            return None

        return {
            'macd': macd_v,
            'signal': signal_v,
            'histogram': float(histogram)
        }

    @staticmethod
    def calculate_bollinger_bands(
        prices: List[float],
        period: int = 20,
        std_dev: float = 2.0
    ) -> Optional[Dict[str, float]]:
        """
        Calculate Bollinger Bands.

        Args:
            prices: List of closing prices
            period: Moving average period (default 20)
            std_dev: Standard deviation multiplier (default 2.0)

        Returns:
            Dict with upper, middle, lower bands and current position, or None if invalid
        """
        # tradermonty #700/#655: refuse bool period/std — True→BB(1)/±1σ invent.
        n = _coerce_indicator_period(period)
        if n is None or not _finite_signed(std_dev):
            return None
        k = float(std_dev)  # type: ignore[arg-type]
        if k <= 0.0:
            return None
        if len(prices) < n:
            return None
        # Gap/zero/NaN closes must not become fake band positions
        if any(not _valid_close(p) for p in prices):
            return None

        prices_array = np.asarray(prices[-n:], dtype=float)

        # Middle band (SMA)
        middle = float(np.mean(prices_array))

        # Standard deviation
        std = float(np.std(prices_array))

        # Upper and lower bands
        upper = middle + (k * std)
        lower = middle - (k * std)

        # Zero-width (flat window / std=0): do not invent mid position=0.5 as a
        # calm reading — same claim honesty as analyze_volume mean≤0 → None.
        if upper == lower or std == 0.0:
            return None

        current_price = float(prices[-1])
        # tradermonty #900: non-positive middle makes bandwidth undefined —
        # never invent calm bandwidth=0 (parity with Unavailable hedge sizing).
        if middle <= 0.0:
            return None
        position = (current_price - lower) / (upper - lower)
        bandwidth = (upper - lower) / middle
        if not all(math.isfinite(v) for v in (upper, middle, lower, position, bandwidth)):
            return None

        return {
            'upper': float(upper),
            'middle': float(middle),
            'lower': float(lower),
            'position': float(position),  # 0 = at lower band, 1 = at upper band
            'bandwidth': float(bandwidth)  # Volatility measure
        }

    @staticmethod
    def analyze_volume(
        volumes: List[float],
        prices: List[float],
        period: int = 20
    ) -> Optional[Dict[str, float]]:
        """
        Analyze volume patterns.

        Args:
            volumes: List of volume data
            prices: List of closing prices
            period: Analysis period

        Returns:
            Dict with volume analysis metrics, or None if insufficient / invalid bars
        """
        # tradermonty #700/#655: refuse bool period — True→vol(1) invent.
        n = _coerce_indicator_period(period)
        if n is None:
            return None
        # tradermonty #896/#892 + xang1234 claim honesty: a 1-bar window has no
        # volume_reference — mean==current invents volume_ratio=1.0 and
        # correlation=0.0 as a calm "normal" day (same family as mean≤0 → None).
        if n < 2:
            return None
        if len(volumes) < n or len(prices) < n:
            return None
        if len(volumes) != len(prices):
            return None
        # Gap/zero/NaN closes or bad volume must not become a fake surge/correlation
        if any(not _valid_close(p) for p in prices):
            return None
        if any(not _valid_volume(v) for v in volumes):
            return None

        recent_volumes = np.asarray(volumes[-n:], dtype=float)
        avg_volume = float(np.mean(recent_volumes))
        current_volume = float(volumes[-1])

        # tradermonty #896/#892 + xang1234 claim honesty: a zero-print window is a
        # missing volume reference (data_gap), not a clean "normal" 1.0 ratio.
        # Zero prints on individual bars stay ok when the window mean is > 0.
        if not (math.isfinite(avg_volume) and avg_volume > 0.0):
            return None

        volume_ratio = current_volume / avg_volume

        # Price-volume correlation (n≥2 guaranteed above).
        # tradermonty #900 pair-trade hedge-ratio: refuse invented corr/beta when
        # either series is constant (nunique < 2) — OLS/corrcoef is undefined and
        # must not look like a calm 0.0 reading after flat RSI/MACD/BB refuse.
        recent_prices = np.asarray(prices[-n:], dtype=float)
        if (
            int(np.unique(recent_prices).size) < 2
            or int(np.unique(recent_volumes).size) < 2
        ):
            return None
        correlation = float(np.corrcoef(recent_prices, recent_volumes)[0, 1])

        metrics = {
            'current_volume': current_volume,
            'avg_volume': avg_volume,
            'volume_ratio': float(volume_ratio),
            'price_volume_correlation': correlation,
        }
        if not all(math.isfinite(v) for v in metrics.values()):
            return None
        return metrics

    @staticmethod
    def calculate_atr(
        highs: List[float],
        lows: List[float],
        closes: List[float],
        period: int = 14
    ) -> Optional[float]:
        """
        Calculate Average True Range (ATR) with Wilder smoothing (RMA).

        Seeds with the mean of the first ``period`` true ranges, then
        ``atr = (atr*(period-1) + tr) / period`` — same alpha=1/period as RSI.
        A trailing SMA of the last N TRs (or span-EMA) is not Wilder and
        over-reacts to a single wide bar (xang1234 #749).

        Args:
            highs: List of high prices
            lows: List of low prices
            closes: List of closing prices
            period: ATR period

        Returns:
            ATR value, or None if insufficient / invalid OHLC bars
        """
        # tradermonty #700/#655: refuse bool period — True→ATR(1) invent.
        n = _coerce_indicator_period(period)
        if n is None:
            return None
        if len(highs) < n + 1 or len(lows) < n + 1 or len(closes) < n + 1:
            return None
        if not (len(highs) == len(lows) == len(closes)):
            return None
        # Gap/zero/NaN or inverted OHLC must not become a fake volatility reading
        if any(not _valid_ohlc_bar(h, lo, c) for h, lo, c in zip(highs, lows, closes)):
            return None

        true_ranges: List[float] = []
        for i in range(1, len(closes)):
            high_low = float(highs[i]) - float(lows[i])
            high_close = abs(float(highs[i]) - float(closes[i - 1]))
            low_close = abs(float(lows[i]) - float(closes[i - 1]))
            true_ranges.append(max(high_low, high_close, low_close))

        if len(true_ranges) < n:
            return None

        atr = float(sum(true_ranges[:n]) / float(n))
        for tr in true_ranges[n:]:
            atr = ((atr * (n - 1)) + tr) / float(n)

        # Flat OHLC window (all TR=0): do not invent ATR=0 as calm zero-vol.
        # Same claim honesty as RSI/MACD/BB flat → None; tradermonty ATR must
        # be positive for stops/sizing. Desk notes stay display-only.
        if not math.isfinite(atr) or atr <= 0.0:
            return None
        return atr

    @staticmethod
    def _calculate_ema(data: np.ndarray, period: int) -> np.ndarray:
        """Calculate Exponential Moving Average.

        Caller must pass a positive coerced period (never bool).
        """
        n = int(period)
        ema = np.zeros_like(data)
        multiplier = 2 / (n + 1)

        # Start with SMA
        ema[n - 1] = np.mean(data[:n])

        # Calculate EMA
        for i in range(n, len(data)):
            ema[i] = (data[i] - ema[i - 1]) * multiplier + ema[i - 1]

        return ema

    @staticmethod
    def generate_signals(
        prices: List[float],
        volumes: Optional[List[float]] = None,
        highs: Optional[List[float]] = None,
        lows: Optional[List[float]] = None
    ) -> Dict[str, any]:
        """
        Generate comprehensive trading signals from technical indicators.

        Returns:
            Dict with all indicators and overall signal strength
        """
        signals = {}

        # RSI signals — out-of-band refused (parity with coerce_rsi scorers)
        rsi = coerce_rsi(TechnicalIndicators.calculate_rsi(prices))
        if rsi is not None:
            signals['rsi'] = rsi
            signals['rsi_signal'] = 'oversold' if rsi < 30 else 'overbought' if rsi > 70 else 'neutral'

        # MACD signals
        macd = TechnicalIndicators.calculate_macd(prices)
        if macd:
            signals['macd'] = macd
            signals['macd_signal'] = 'bullish' if macd['histogram'] > 0 else 'bearish'

        # Bollinger Bands signals
        bb = TechnicalIndicators.calculate_bollinger_bands(prices)
        if bb:
            signals['bollinger'] = bb
            if bb['position'] < 0.2:
                signals['bb_signal'] = 'oversold'
            elif bb['position'] > 0.8:
                signals['bb_signal'] = 'overbought'
            else:
                signals['bb_signal'] = 'neutral'

        # Volume analysis
        if volumes:
            vol_analysis = TechnicalIndicators.analyze_volume(volumes, prices)
            if vol_analysis:
                signals['volume'] = vol_analysis
                signals['volume_signal'] = 'high' if vol_analysis['volume_ratio'] > 1.5 else 'normal'

        # ATR for volatility
        if highs and lows:
            atr = TechnicalIndicators.calculate_atr(highs, lows, prices)
            if atr is not None:
                signals['atr'] = atr
                # Never invent calm volatility=0 when the last close is unusable
                # (gap/zero/bool/NaN). Same claim honesty as ATR flat → None.
                last = prices[-1] if prices else None
                if _valid_close(last):
                    signals['volatility'] = atr / float(last)

        # Overall score only when ≥1 indicator contributed — empty ≠ HOLD/0.
        score = TechnicalIndicators._calculate_signal_score(signals)
        signals['overall_score'] = score
        if score is None:
            signals['overall_signal'] = 'unavailable'
        else:
            signals['overall_signal'] = (
                'BUY' if score > 30 else 'SELL' if score < -30 else 'HOLD'
            )

        return signals

    @staticmethod
    def _calculate_signal_score(signals: Dict) -> Optional[float]:
        """Average indicator score, or None when nothing contributed.

        tradermonty #896/#655 + xang1234/portfolio AI: a flat/gap tape that
        refused RSI/MACD/BB/volume must not invent overall_score=0 → HOLD.
        """
        score = 0.0
        count = 0

        # RSI contribution — out-of-band skipped (damaged bag ≠ oversold)
        rsi = coerce_rsi(signals.get("rsi"))
        if rsi is not None:
            if rsi < 30:
                score += 30  # Oversold = bullish
            elif rsi > 70:
                score -= 30  # Overbought = bearish
            else:
                score += (50 - rsi) * 0.6  # Gradual scoring
            count += 1

        # MACD contribution — bool/NaN refuse (True→+10 clip invent;
        # parity with recommender macd_histogram _finite_signed)
        if "macd" in signals:
            macd_bag = signals.get("macd")
            hist_raw = (
                macd_bag.get("histogram") if isinstance(macd_bag, dict) else None
            )
            if _finite_signed(hist_raw):
                hist = float(hist_raw)  # type: ignore[arg-type]
                score += float(np.clip(hist * 10.0, -30.0, 30.0))
                count += 1

        # Bollinger contribution — bool/NaN refuse (False→0 oversold +20 /
        # True→1 overbought −20 invent; position outside [0,1] is a real
        # outside-band print and stays readable)
        if "bollinger" in signals:
            bb_bag = signals.get("bollinger")
            pos_raw = (
                bb_bag.get("position") if isinstance(bb_bag, dict) else None
            )
            if _finite_signed(pos_raw):
                position = float(pos_raw)  # type: ignore[arg-type]
                if position < 0.2:
                    score += 20  # Near lower band = bullish
                elif position > 0.8:
                    score -= 20  # Near upper band = bearish
                count += 1

        # Volume contribution — negative ratio + out-of-band corr refused
        if 'volume' in signals:
            vol_ratio = coerce_volume_ratio(signals['volume'].get('volume_ratio'))
            corr = coerce_correlation(
                signals['volume'].get('price_volume_correlation')
            )
            if vol_ratio is not None and corr is not None:
                if vol_ratio > 1.5 and corr > 0:
                    score += 15  # High volume + positive correlation = bullish
                elif vol_ratio > 1.5 and corr < 0:
                    score -= 15  # High volume + negative correlation = bearish
                count += 1
            elif vol_ratio is not None:
                count += 1

        if count == 0:
            return None
        return score / count
