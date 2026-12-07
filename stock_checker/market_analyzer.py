#!/usr/bin/env python3

from __future__ import annotations

from typing import Dict, List, Mapping, Optional
from datetime import datetime

from stock_checker.secret_redact import safe_exc_text
from stock_checker.technical_indicators import (
    _finite_signed,
    _valid_close,
    _valid_volume,
    coerce_high_low_pair,
    coerce_nonneg,
    coerce_nonneg_int,
    daily_pct_change,
)
from stock_checker.market_regime import calendar_day_key, closes_from_yfinance_frame
from stock_checker.yfinance_history import fetch_yfinance_history, fetch_yfinance_info


def daily_hist_dict_from_frame(hist: object, *, last_n: int = 30) -> dict:
    """Calendar-day last-wins Yahoo frame → ``{YYYY-MM-DD: row}`` (tail ``last_n``).

    xang1234 align_closes peer after closes/vol already last-wins: raw
    ``hist.tail(N).to_dict(orient="index")`` kept mixed-tz / duplicate
    same-day stamps as phantom daily bars in BTC ``historical_data``.
    Unreadable stamps keep a unique fallback slot (no silent drop).
    ``last_n`` ≤0 returns the full collapsed series.
    """
    if hist is None or getattr(hist, "empty", True):
        return {}
    try:
        iterator = hist.iterrows()
    except (TypeError, AttributeError, ValueError):
        return {}
    by_day: dict = {}
    for i, (idx, row) in enumerate(iterator):
        day = calendar_day_key(idx)
        if day is None:
            day = f"_{i}"
        by_day[day] = row.to_dict() if hasattr(row, "to_dict") else dict(row)
    keys = sorted(by_day)
    n = coerce_nonneg_int(last_n)
    if n is not None and n > 0:
        keys = keys[-n:]
    return {d: by_day[d] for d in keys}


DEFAULT_TOP_MOVERS_LIMIT = 10


def _coerce_movers_limit(value: object, default: int = DEFAULT_TOP_MOVERS_LIMIT) -> int:
    """Positive movers strip length, or ``default`` when bool/gap.

    tradermonty #700/#655 + xang1234/portfolio AI: ``int(True)→1`` /
    ``[:True]→1-row`` must not invent a one-name CLI/monitor movers strip after
    CMC/Binance strip knobs already refused thin packaging.
    """
    n = coerce_nonneg_int(value)
    if n is None or n < 1:
        return int(default)
    return n


def abs_change_pct_sort_key(row: Mapping[str, object]) -> float:
    """Readable ``|change_pct|`` first; bool/gap/NaN sort last (never invent True→1%).

    S&P movers used to bare-sort ``abs(x["change_pct"])`` — ``True`` ranks as
    1% magnitude and steals the top strip from honest flat 0 / quiet names
    (parity with ``pct_from_high_sort_key`` / score coerce). xang1234 screener
    + portfolio AI claim honesty: unreadable → last, not invented.
    """
    if not isinstance(row, Mapping):
        return float("-inf")
    raw = row.get("change_pct")
    if not _finite_signed(raw):
        return float("-inf")
    return abs(float(raw))  # type: ignore[arg-type]


def _info_money(raw: object) -> Optional[float]:
    """Yahoo info volume/cap, or None when bool/gap (never ``True→1``)."""
    if not _finite_signed(raw):
        return None
    value = float(raw)  # type: ignore[arg-type]
    if value < 0:
        return None
    return value


def _info_volume(raw: object) -> Optional[float]:
    if not _valid_volume(raw):
        return None
    return float(raw)  # type: ignore[arg-type]


def period_pct_change_contiguous(closes: object) -> Optional[float]:
    """First→last period %, or None when any close is bool/gap/zero/NaN.

    Contiguous window only — endpoints-only used to stitch across Yahoo
    mid-series holes and invent a calm period return (fetcher hist
    ``price_change`` / BTC vol refuse-any-gap peer). Display/ops honesty
    only — not a new entry gate.
    """
    if not isinstance(closes, (list, tuple)) or len(closes) < 2:
        return None
    if any(not _valid_close(raw) for raw in closes):
        return None
    return daily_pct_change(closes[-1], closes[0])


def return_stdev_pct_adjacent(
    closes: object,
) -> Optional[float]:
    """Sample stdev of daily returns ×100 from a contiguous usable series.

    Bool/gap/zero/NaN anywhere refuses the **whole** window (promote
    ``bars_from_closes`` refuse-to-shorten / regime SMA peer). Adjacent-pair
    skip used to pool returns from fragmented segments after a Yahoo hole
    and invent a single-regime vol. Returns None when any slot is unusable
    or fewer than one adjacent pair remains. Display/ops honesty only —
    not a new entry gate.
    """
    if not isinstance(closes, (list, tuple)):
        return None
    if any(not _valid_close(raw) for raw in closes):
        return None
    rets: List[float] = []
    prev: Optional[float] = None
    for raw in closes:
        cur = float(raw)  # type: ignore[arg-type]
        if prev is not None and prev != 0.0:
            rets.append((cur - prev) / prev)
        prev = cur
    if not rets:
        return None
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / len(rets)
    vol_raw = (var**0.5) * 100.0
    if not _finite_signed(vol_raw):
        return None
    return float(vol_raw)


class MarketAnalyzer:
    """Analyze market trends and identify top movers."""

    def __init__(self):
        self.sp500_ticker = "^GSPC"

    def get_sp500_components(self) -> List[str]:
        """
        Get S&P 500 component symbols.
        Using a curated list of major S&P 500 stocks for analysis.
        """
        # Top liquid S&P 500 stocks for demonstration
        # In production, you'd fetch the full list from Wikipedia or other sources
        major_sp500 = [
            "AAPL", "MSFT", "GOOGL", "AMZN", "NVDA", "META", "TSLA", "BRK-B",
            "UNH", "JNJ", "XOM", "V", "JPM", "WMT", "PG", "MA", "CVX", "HD",
            "LLY", "MRK", "ABBV", "PEP", "KO", "AVGO", "COST", "MCD", "TMO",
            "CSCO", "ABT", "ACN", "DHR", "VZ", "NKE", "ADBE", "CRM", "TXN",
            "NEE", "CMCSA", "DIS", "PM", "ORCL", "INTC", "WFC", "BMY", "UPS",
            "AMD", "HON", "COP", "RTX", "UNP", "LOW", "MS", "QCOM", "IBM",
            "CAT", "AMGN", "T", "GS", "BA", "BLK", "LMT", "PLD", "SPGI",
            "GILD", "DE", "AXP", "INTU", "ISRG", "C", "SBUX", "SYK", "BKNG",
            "MDLZ", "ADI", "TJX", "MMC", "PFE", "NOW", "REGN", "ZTS", "TMUS",
            "CVS", "CB", "CI", "MO", "SO", "DUK", "PGR", "EL", "BDX", "SLB",
            "ITW", "BSX", "AON", "HUM", "EOG", "MU", "FIS", "APD", "GE", "USB"
        ]
        return major_sp500

    def get_top_movers(
        self, period: str = "1d", limit: object = DEFAULT_TOP_MOVERS_LIMIT
    ) -> List[Dict]:
        """
        Get top gaining and losing stocks from S&P 500.

        Args:
            period: Time period for comparison (1d, 5d, 1mo)
            limit: Number of top movers to return

        Returns:
            List of dicts with stock info and price changes
        """
        limit = _coerce_movers_limit(limit, DEFAULT_TOP_MOVERS_LIMIT)
        symbols = self.get_sp500_components()
        movers = []

        print(f"Analyzing {len(symbols)} S&P 500 stocks...")

        for symbol in symbols:
            try:
                # Join-bounded — hung Yahoo ≠ calm skip forever (tradermonty #904/#905).
                hist = fetch_yfinance_history(symbol, period=period)
                if hist is None or getattr(hist, "empty", True):
                    continue

                # Calendar-day last-wins — mixed-tz / duplicate Yahoo stamps
                # must not invent phantom daily bars (xang1234 align_closes).
                raw_closes = closes_from_yfinance_frame(hist)
                if len(raw_closes) < 2:
                    continue
                # Contiguous window only — endpoints-only stitched mid-series
                # Yahoo holes into a calm mover % (hist price_change peer).
                change_pct = period_pct_change_contiguous(raw_closes)
                if change_pct is None:
                    continue
                start_price = float(raw_closes[0])
                end_price = float(raw_closes[-1])

                # Join-bounded quote — hung Yahoo ≠ calm mover forever (#904/#905).
                info = fetch_yfinance_info(symbol)
                vol = _info_volume(info.get("volume"))
                if vol is None:
                    vol = _info_volume(info.get("regularMarketVolume"))
                movers.append({
                    "symbol": symbol,
                    "name": info.get("longName", symbol),
                    "start_price": round(start_price, 2),
                    "current_price": round(end_price, 2),
                    "change": round(end_price - start_price, 2),
                    "change_pct": round(change_pct, 2),
                    "volume": vol,
                    "market_cap": _info_money(info.get("marketCap")),
                })
            except Exception:
                # Skip stocks that fail to fetch (incl. history timeout)
                continue

        # Sort by |change_pct| — coerce key (parity with breakout near-high /
        # score sorts). Never bare abs(x["change_pct"]): True→1% invents top.
        movers.sort(key=abs_change_pct_sort_key, reverse=True)

        return movers[:limit]

    def get_bitcoin_data(self) -> Dict:
        """Get Bitcoin price data using BTC-USD ticker."""
        try:
            # Join-bounded — hung Yahoo ≠ calm BTC hang (tradermonty #904/#905).
            hist = fetch_yfinance_history("BTC-USD", period="1mo")
            if hist is None or getattr(hist, "empty", True):
                raise ValueError("No Bitcoin data available")

            # Calendar-day last-wins — mixed-tz / duplicate Yahoo stamps
            # must not invent phantom daily bars (xang1234 align_closes).
            raw_closes = closes_from_yfinance_frame(hist)
            # Contiguous window only — endpoints-only stitched mid-series
            # Yahoo holes into a calm 30d % after vol already refuse-any-gap
            # (fetcher hist price_change peer).
            change_pct = period_pct_change_contiguous(raw_closes)
            if change_pct is None:
                raise ValueError("No usable Bitcoin 30d change available")
            current_price = float(raw_closes[-1])

            # Contiguous window only — any Yahoo hole refuses vol (promote
            # bars_from_closes refuse-to-shorten peer). Adjacent-pair skip
            # still pooled fragmented segments into one regime invent.
            volatility = return_stdev_pct_adjacent(raw_closes)

            # Join-bounded quote — hung Yahoo ≠ calm BTC hang (#904/#905).
            info = fetch_yfinance_info("BTC-USD")
            vol_24h = _info_volume(info.get("volume24Hr"))
            if vol_24h is None:
                vol_24h = _info_volume(info.get("regularMarketVolume"))

            out = {
                "symbol": "BTC-USD",
                "name": "Bitcoin",
                "current_price": round(current_price, 2),
                "24h_volume": vol_24h,
                "market_cap": _info_money(info.get("marketCap")),
                "change_1d": self._get_period_change("BTC-USD", "1d"),
                "change_7d": self._get_period_change("BTC-USD", "7d"),
                "change_30d": round(change_pct, 2),
                "volatility_30d": (
                    round(volatility, 2) if volatility is not None else None
                ),
                # Calendar-day last-wins (not raw tail rows) — mixed-tz /
                # duplicate stamps must not invent phantom daily bars.
                "historical_data": daily_hist_dict_from_frame(hist, last_n=30),
            }
            w_hi, w_lo = coerce_high_low_pair(
                info.get("fiftyTwoWeekHigh"), info.get("fiftyTwoWeekLow")
            )
            out["52_week_high"] = w_hi
            out["52_week_low"] = w_lo
            return out
        except Exception as e:
            raise ValueError(
                f"Failed to fetch Bitcoin data: {safe_exc_text(e)}"
            ) from e

    def _get_period_change(self, symbol: str, period: str) -> Optional[float]:
        """Period % change, or None when unavailable (never invent flat ``0.0``).

        Contiguous window only — endpoints-only used to stitch across Yahoo
        mid-series gaps (fetcher hist ``price_change`` refuse-any-gap peer).
        """
        try:
            hist = fetch_yfinance_history(symbol, period=period)
            if hist is None or getattr(hist, "empty", True):
                return None
            # Calendar-day last-wins before contiguous check — two same-day
            # stamps must not invent a 1-bar period % (align_closes peer).
            closes = closes_from_yfinance_frame(hist)
            if len(closes) < 2:
                return None
            change = period_pct_change_contiguous(closes)
            if change is None:
                return None
            return round(change, 2)
        except Exception:
            return None

    def analyze_bitcoin_for_investment(self) -> Dict:
        """
        Analyze Bitcoin with investment-relevant metrics.

        Returns comprehensive analysis including price trends, volatility,
        and momentum indicators.
        """
        btc_data = self.get_bitcoin_data()

        # Simple momentum analysis — missing %/vol stay unavailable (not flat 0).
        # Negative vol must not invent Low risk / Strong Uptrend-Low Vol.
        change_30d = btc_data.get("change_30d")
        volatility = coerce_nonneg(btc_data.get("volatility_30d"))
        change_ok = _finite_signed(change_30d)
        vol_ok = volatility is not None

        if not change_ok:
            momentum = "Unavailable"
        elif vol_ok and float(change_30d) > 10 and volatility < 5:
            momentum = "Strong Uptrend - Low Volatility"
        elif float(change_30d) > 5:
            momentum = "Moderate Uptrend"
        elif float(change_30d) < -10:
            momentum = "Strong Downtrend"
        elif float(change_30d) < -5:
            momentum = "Moderate Downtrend"
        else:
            momentum = "Sideways/Consolidation"

        if not vol_ok:
            risk_level = "Unavailable"
        elif volatility > 10:
            risk_level = "High"
        elif volatility > 5:
            risk_level = "Moderate"
        else:
            risk_level = "Low"

        return {
            **btc_data,
            "momentum": momentum,
            "risk_level": risk_level,
            "analysis_timestamp": datetime.now().isoformat(),
        }
