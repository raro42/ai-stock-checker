#!/usr/bin/env python3

from __future__ import annotations

from typing import Literal, Optional
import os
import json
from pathlib import Path
from datetime import datetime
from urllib3.exceptions import NewConnectionError
from requests.exceptions import ConnectionError as RequestsConnectionError

# Import yfinance as fallback (availability only — calls go through join-bounded helpers)
try:
    import yfinance  # noqa: F401
    YFINANCE_AVAILABLE = True
except ImportError:
    YFINANCE_AVAILABLE = False
    print("⚠️  yfinance not available")

# Import Finnhub fetcher
try:
    from .finnhub_fetcher import FinnhubFetcher
    FINNHUB_AVAILABLE = True
except ImportError:
    FINNHUB_AVAILABLE = False
    print("⚠️  Finnhub fetcher not available")

from .secret_redact import safe_exc_text
from .technical_indicators import (
    _finite_signed,
    _valid_close,
    _valid_volume,
    coerce_dividend_yield,
    coerce_day_session_marks,
    coerce_high_low_pair,
    coerce_pe,
    daily_pct_change,
)


def _first_valid_close(*candidates: object) -> Optional[float]:
    """First finite positive mark, else None (never keep ``True`` via ``or``)."""
    for raw in candidates:
        if _valid_close(raw):
            return float(raw)  # type: ignore[arg-type]
    return None


def _first_valid_volume(*candidates: object) -> Optional[float]:
    """First non-negative volume, else None (never ``True→1`` via ``or``)."""
    for raw in candidates:
        if _valid_volume(raw):
            return float(raw)  # type: ignore[arg-type]
    return None


def _coerce_signed_metric(raw: object) -> Optional[float]:
    """Finite signed metric, else None — never ``float(True)``.

    Prefer ``coerce_pe`` / ``coerce_dividend_yield`` / ``_valid_close`` for
    PE / yield / market cap so non-positive or absurd valuation invents
    never enter the bag.
    """
    if raw is None or not _finite_signed(raw):
        return None
    return float(raw)  # type: ignore[arg-type]

ProviderType = Literal["finnhub", "yfinance"]


def is_transient_network_error(exception: Exception) -> bool:
    """True for DNS blips, connection drops, and similar retryable fetch failures."""
    error_str = str(exception).lower()
    markers = (
        "could not resolve host",
        "failed to resolve",
        "name or service not known",
        "temporary failure in name resolution",
        "nodename nor servname provided",
        "network is unreachable",
        "failed to establish",
        "max retries exceeded",
        "curl: (6)",
        "curl: (7)",
        "connection reset",
        "connection refused",
        "timed out",
        "timeout",
    )
    if any(m in error_str for m in markers):
        return True
    if isinstance(exception, (NewConnectionError, RequestsConnectionError)):
        return True
    # Loose match for urllib3/requests pool errors (e.g. HTTPSConnectionPool + NameResolutionError)
    if "connection" in error_str and "error" in error_str:
        return True
    return False


class ProviderSemaphore:
    """Manage provider selection semaphore to track which data provider to use first."""

    def __init__(self, data_dir: str = "/data"):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.semaphore_file = self.data_dir / "provider_semaphore.json"

    def get_primary_provider(self) -> ProviderType:
        """Get the current primary provider from semaphore file."""
        if not self.semaphore_file.exists():
            # Default to yfinance if semaphore doesn't exist (since finnhub is blocked)
            return "yfinance"

        try:
            with open(self.semaphore_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                provider = data.get("primary_provider", "yfinance")
                if provider not in ["finnhub", "yfinance"]:
                    return "yfinance"
                return provider
        except (json.JSONDecodeError, IOError, UnicodeDecodeError):
            return "yfinance"

    def switch_provider(self, new_provider: ProviderType):
        """Switch the primary provider and update semaphore file."""
        data = {
            "primary_provider": new_provider,
            "last_switch_time": datetime.now().isoformat(),
            "last_switch_reason": "provider_failure"
        }
        with open(self.semaphore_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        print(f"🔄 Switched primary provider to: {new_provider}")


class StockFetcher:
    """Enhanced stock data fetcher with intelligent provider switching."""

    def __init__(self, data_dir: str = "/data"):
        self.finnhub = None
        self.yfinance_fallback = YFINANCE_AVAILABLE
        self.semaphore = ProviderSemaphore(data_dir)

        # Try to initialize Finnhub if available
        if FINNHUB_AVAILABLE and os.getenv("FINNHUB_API_KEY"):
            try:
                self.finnhub = FinnhubFetcher()
            except Exception as e:
                print(f"⚠️  Finnhub unavailable ({safe_exc_text(e)}), using yfinance only")

        if not self.finnhub and not YFINANCE_AVAILABLE:
            raise ValueError("No stock data sources available - need either Finnhub API key or yfinance")

    def _is_network_error(self, exception: Exception) -> bool:
        """Check if exception is a network connection error."""
        return is_transient_network_error(exception)

    def get_stock_info(self, symbol: str) -> dict:
        """Get current stock information with intelligent provider switching."""
        primary_provider = self.semaphore.get_primary_provider()

        # Try primary provider first
        if primary_provider == "finnhub" and self.finnhub:
            try:
                result = self.finnhub.get_stock_info(symbol)
                return result
            except Exception as e:
                detail = safe_exc_text(e)
                if self._is_network_error(e):
                    print(
                        f"⚠️  Finnhub network error for {symbol}, "
                        f"switching to yfinance: {detail}"
                    )
                    self.semaphore.switch_provider("yfinance")
                else:
                    print(
                        f"⚠️  Finnhub failed for {symbol}, "
                        f"falling back to yfinance: {detail}"
                    )

        # Try yfinance (either as primary or fallback)
        if self.yfinance_fallback:
            try:
                from .yfinance_history import fetch_yfinance_info

                # tradermonty #904/#905: join-bounded info so hung Yahoo
                # raises (not a quiet forever stall that looks calm).
                info = fetch_yfinance_info(symbol)

                # tradermonty #700/#655 + xang1234/portfolio AI: never keep
                # ``True`` via ``a or b`` (truthy bool short-circuits) or pass
                # bool/gap marks through for callers to ``float(True)→$1``.
                current_price = _first_valid_close(
                    info.get("currentPrice"),
                    info.get("regularMarketPrice"),
                )
                # Price/open already use regularMarket* alts; prev must too —
                # a missing previousClose alone must not blank Daily% when
                # regularMarketPreviousClose is readable (xang1234 #843
                # never-priced / incomplete coverage adapted as usable alt).
                prev_close = _first_valid_close(
                    info.get("previousClose"),
                    info.get("regularMarketPreviousClose"),
                )

                # Day + 52w: inverted high < low is not a range. Day also
                # refuses last outside [low, high] (Screener day-range peer)
                # and clears open with that contradicted session; 52w keeps
                # new highs/lows — do not pass price there.
                day_open, day_hi, day_lo = coerce_day_session_marks(
                    _first_valid_close(
                        info.get("open"), info.get("regularMarketOpen")
                    ),
                    _first_valid_close(
                        info.get("dayHigh"), info.get("regularMarketDayHigh")
                    ),
                    _first_valid_close(
                        info.get("dayLow"), info.get("regularMarketDayLow")
                    ),
                    price=current_price,
                )
                # Prefer prev→last; when both prev keys miss, open→last is the
                # session move (Binance open_24h→change peer). Do not label
                # open as previous_close.
                daily_change = daily_pct_change(current_price, prev_close)
                if daily_change is None and day_open is not None:
                    daily_change = daily_pct_change(current_price, day_open)
                result = {
                    "symbol": symbol.upper(),
                    "name": info.get("longName", "N/A"),
                    "current_price": current_price,
                    "previous_close": prev_close,
                    "daily_change_pct": daily_change,
                    "open": day_open,
                    "volume": _first_valid_volume(
                        info.get("volume"), info.get("regularMarketVolume")
                    ),
                    # Cap/PE must be >0; yield fraction in [0, 1] (0 = none).
                    # Never store loss-making PE / absurd|negative yield / cap.
                    "market_cap": _first_valid_close(info.get("marketCap")),
                    "pe_ratio": coerce_pe(info.get("trailingPE")),
                    "dividend_yield": coerce_dividend_yield(
                        info.get("dividendYield")
                    ),
                    "day_high": day_hi,
                    "day_low": day_lo,
                    "source": "yfinance"
                }
                w_hi, w_lo = coerce_high_low_pair(
                    _first_valid_close(info.get("fiftyTwoWeekHigh")),
                    _first_valid_close(info.get("fiftyTwoWeekLow")),
                )
                result["52_week_high"] = w_hi
                result["52_week_low"] = w_lo

                # If we were using finnhub as primary and yfinance worked, switch to yfinance
                if primary_provider == "finnhub":
                    self.semaphore.switch_provider("yfinance")

                return result
            except Exception as e:
                # If yfinance fails and we have finnhub, try switching back to finnhub
                if self.finnhub and primary_provider == "yfinance":
                    print(
                        f"⚠️  yfinance failed for {symbol}, "
                        f"switching to finnhub: {safe_exc_text(e)}"
                    )
                    self.semaphore.switch_provider("finnhub")
                    # Try finnhub one more time
                    try:
                        return self.finnhub.get_stock_info(symbol)
                    except Exception as finnhub_error:
                        raise ValueError(
                            f"All data sources failed for {symbol}: "
                            f"yfinance={safe_exc_text(e)}, "
                            f"finnhub={safe_exc_text(finnhub_error)}"
                        ) from finnhub_error
                raise ValueError(
                    f"All data sources failed for {symbol}: {safe_exc_text(e)}"
                ) from e

        raise ValueError(f"No data sources available for {symbol}")

    def get_historical_data(self, symbol: str, period: str = "1mo", interval: str = "1d") -> dict:
        """Get historical data (yfinance only - Finnhub requires different approach).

        tradermonty #904/#905: join-bounded history so hung Yahoo raises
        (not a quiet forever stall that looks like a calm empty book).
        """
        from .yfinance_history import fetch_yfinance_history

        try:
            hist = fetch_yfinance_history(symbol, period=period, interval=interval)

            if hist is None or getattr(hist, "empty", True):
                raise ValueError(f"No historical data found for {symbol}")

            # Calendar-day last-wins then contiguous refuse — mixed-tz /
            # duplicate Yahoo stamps must not invent phantom daily bars into
            # summary % / avg / payload (xang1234 align_closes; MarketAnalyzer
            # peer). Daily intervals also rebuild ``data`` from full-bar
            # last-wins so CLI/regime consumers are not left with raw dups.
            from .market_regime import (
                calendar_day_key,
                closes_from_yfinance_frame,
                is_daily_yahoo_interval,
                volumes_from_yfinance_frame,
            )

            price_change = None
            price_change_pct = None
            raw_closes = closes_from_yfinance_frame(hist)
            if raw_closes and not any(not _valid_close(c) for c in raw_closes):
                c0, c1 = float(raw_closes[0]), float(raw_closes[-1])
                price_change = c1 - c0
                pct = daily_pct_change(c1, c0)
                if pct is not None:
                    price_change_pct = float(pct)

            # Contiguous window only — any Yahoo volume hole refuses avg
            # (BTC vol / promote bars / Sharpe equity refuse-any-gap peer).
            # Silent filter-then-mean used to stitch across gaps and invent
            # a calm average from the remaining prints.
            avg_volume = None
            if "Volume" in getattr(hist, "columns", ()):
                raw_vols = volumes_from_yfinance_frame(hist)
                if raw_vols and not any(not _valid_volume(v) for v in raw_vols):
                    vols = [float(v) for v in raw_vols]
                    if vols:
                        mean_vol = sum(vols) / len(vols)
                        if _finite_signed(mean_vol):
                            avg_volume = float(mean_vol)

            daily = is_daily_yahoo_interval(interval)
            if daily:
                # Full-row last-wins (keep Close-only frames); do not drop
                # days that fail OHLC coerce — backtest uses ohlcv helper.
                by_day: dict = {}
                for i, (idx, row) in enumerate(hist.iterrows()):
                    day = calendar_day_key(idx)
                    if day is None:
                        day = f"_{i}"
                    by_day[day] = row.to_dict() if hasattr(row, "to_dict") else dict(row)
                data = {d: by_day[d] for d in sorted(by_day)}
                keys = list(data.keys())
                start_date = keys[0] if keys else str(hist.index[0])
                end_date = keys[-1] if keys else str(hist.index[-1])
                num_records = len(data)
            else:
                data = hist.to_dict(orient="index")
                start_date = str(hist.index[0])
                end_date = str(hist.index[-1])
                num_records = len(hist)

            return {
                "symbol": symbol.upper(),
                "period": period,
                "interval": interval,
                "data": data,
                "summary": {
                    "start_date": start_date,
                    "end_date": end_date,
                    "num_records": num_records,
                    "avg_volume": avg_volume,
                    "price_change": price_change,
                    "price_change_pct": price_change_pct,
                },
            }
        except Exception as e:
            # tradermonty #778: never echo raw provider URLs / token= in raises.
            raise ValueError(
                f"Failed to fetch historical data for {symbol}: {safe_exc_text(e)}"
            ) from e
