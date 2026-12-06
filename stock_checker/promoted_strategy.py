"""
Promoted champion adapter — live entry filter for experiment_strategy rules.

Overnight autoresearch still edits only experiment_strategy.py.
This module is the deliberate promote path: when enabled, scanner opportunities
must also pass the champion BUY filter (exits stay in exit_policy).

Default: off. Enable via PROMOTE_EXPERIMENT_STRATEGY=1 or trader_config.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

from stock_checker.experiment_strategy import generate_signals as champion_signals
from stock_checker.technical_indicators import coerce_score, _valid_close, _valid_volume

# Stable name for docs / Ops — always the current experiment champion file.
PROMOTED_SOURCE = "stock_checker.experiment_strategy"


def promote_enabled_from_env(default: bool = False) -> bool:
    """Env promote toggle; junk keeps ``default`` (never invent on).

    xang1234 refuse-shadow + portfolio AI: ``PROMOTE_EXPERIMENT_STRATEGY=garbage``
    must not invent compose-adjacent promote-on (A3 stays off until unlock).
    """
    from stock_checker.env_bool import env_bool

    return env_bool("PROMOTE_EXPERIMENT_STRATEGY", default)


def bars_from_closes(
    closes: List[float],
    *,
    start: Optional[datetime] = None,
    volumes: Optional[List[float]] = None,
) -> List[Dict[str, Any]]:
    """Build minimal OHLCV bars for champion generate_signals.

    Bool/gap/zero/NaN closes refuse the **whole** series (empty →
    ``champion_wants_buy`` fail-opens as skip_no_bars). Silent shorten used
    to invent champion continuity across Yahoo holes — same claim-honesty
    as regime ``simple_sma`` refuse-to-strip / ``closes_from_yfinance_hist``
    nan slots (tradermonty #655/#754 + xang1234/portfolio AI). No
    ``True→1.0`` invent on a kept bar either.
    """
    if not closes:
        return []
    if any(not _valid_close(close) for close in closes):
        return []
    day0 = start or datetime(2020, 1, 1)
    bars: List[Dict[str, Any]] = []
    for i, close in enumerate(closes):
        px = float(close)
        raw_vol = volumes[i] if volumes and i < len(volumes) else None
        vol = float(raw_vol) if raw_vol is not None and _valid_volume(raw_vol) else 1_000_000.0
        bars.append(
            {
                "date": day0 + timedelta(days=i),
                "open": px,
                "high": px,
                "low": px,
                "close": px,
                "volume": vol,
            }
        )
    return bars


def champion_wants_buy(
    bars_by_symbol: Dict[str, List[Dict[str, Any]]],
    symbol: str,
    *,
    signal_fn: Callable = champion_signals,
) -> Optional[bool]:
    """
    True if champion emits BUY for symbol on the last bar.
    None if insufficient data / error (caller should not veto).
    """
    if symbol not in bars_by_symbol:
        return None
    bars = bars_by_symbol[symbol]
    if len(bars) < 60:
        return None
    # Include SPY when present so REQUIRE_SPY_UPTREND can evaluate.
    portfolio = {"cash": 0.0, "positions": {}}
    index = len(bars) - 1
    # Align: use min length across provided series
    min_len = min(len(b) for b in bars_by_symbol.values())
    if min_len < 60:
        return None
    index = min_len - 1
    try:
        signals = signal_fn(bars_by_symbol, index, portfolio) or {}
    except Exception:
        return None
    action = str(signals.get(symbol) or "").upper()
    return action == "BUY"


def filter_opportunities(
    opportunities: List[Dict[str, Any]],
    bars_by_symbol: Dict[str, List[Dict[str, Any]]],
    *,
    signal_fn: Callable = champion_signals,
) -> List[Dict[str, Any]]:
    """
    Keep opportunities the champion would BUY; drop clear non-BUYs.
    If bars missing for a symbol, keep the opportunity (no false veto).
    """
    if not opportunities:
        return opportunities
    kept: List[Dict[str, Any]] = []
    for opp in opportunities:
        symbol = str(opp.get("symbol") or "")
        if not symbol:
            continue
        verdict = champion_wants_buy(bars_by_symbol, symbol, signal_fn=signal_fn)
        if verdict is False:
            opp = dict(opp)
            opp["promoted_filter"] = "reject"
            continue
        opp = dict(opp)
        if verdict is True:
            opp["promoted_filter"] = "buy"
            # Mild boost so champion-confirmed names rank ahead of unknowns
            # (refuse bool/gap — never invent True→1.0 / None→0 into boost).
            base = coerce_score(opp.get("score"))
            if base is not None:
                opp["score"] = base * 1.15
        else:
            opp["promoted_filter"] = "skip_no_bars"
        kept.append(opp)
    def _rank_key(row: Dict[str, Any]) -> float:
        score = coerce_score(row.get("score"))
        return score if score is not None else float("-inf")

    kept.sort(key=_rank_key, reverse=True)
    for i, rec in enumerate(kept, 1):
        rec["rank"] = i
    return kept


def load_daily_closes_yfinance(symbol: str, *, period: str = "1y") -> List[float]:
    """Best-effort daily closes; empty on failure (offline-safe).

    Bool/gap/zero/NaN closes keep a ``nan`` slot (do not drop bars) so
    ``bars_from_closes`` can refuse silent shorten — regime
    ``closes_from_yfinance_hist`` peer. Same calendar day (mixed tz /
    duplicate Yahoo stamps) keeps the **last** close — xang1234
    align_closes normalize + dedupe. tradermonty #904/#905: history join
    is bounded — hung Yahoo fails open as ``[]`` (not a forever stall).
    """
    try:
        from stock_checker.yfinance_history import fetch_yfinance_history
        from stock_checker.market_regime import calendar_day_key
    except ImportError:
        return []
    try:
        hist = fetch_yfinance_history(symbol, period=period, interval="1d")
        if hist is None or getattr(hist, "empty", True):
            return []
        by_day: Dict[str, float] = {}
        closes = hist["Close"].tolist()
        for i, x in enumerate(closes):
            try:
                key = hist.index[i]
            except (IndexError, KeyError, TypeError):
                key = i
            day = calendar_day_key(key)
            if day is None:
                day = f"_{i}"
            if _valid_close(x):
                by_day[day] = float(x)
            else:
                by_day[day] = float("nan")
        return [by_day[d] for d in sorted(by_day)]
    except Exception:
        return []


def build_bars_for_symbols(symbols: List[str]) -> Dict[str, List[Dict[str, Any]]]:
    """Fetch daily bars for candidates + SPY (for trend filter)."""
    needed = list(dict.fromkeys([*symbols, "SPY"]))
    out: Dict[str, List[Dict[str, Any]]] = {}
    for sym in needed:
        closes = load_daily_closes_yfinance(sym)
        bars = bars_from_closes(closes)
        if len(bars) >= 60:
            out[sym] = bars
    return out
