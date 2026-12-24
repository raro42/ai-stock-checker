"""Fee-aware listed-fund buy-and-hold marks (GitHub #9).

YTD fund prints are not the paper-start window. This helper marks an
all-in buy after Revolut-like fees. It does not change the live buy path
and does not claim an edge.
"""

from __future__ import annotations

from typing import Any

from stock_checker.fees import calc_commission, rates_for_preset
from stock_checker.technical_indicators import _finite_signed


def _finite_pos(value: object) -> float | None:
    """Positive finite number, or None when bool/gap/NaN."""
    if value is None or not _finite_signed(value):
        return None
    amount = float(value)  # type: ignore[arg-type]
    if amount <= 0:
        return None
    return amount


def _all_in_notional(
    capital: float, *, rate: float, min_eur: float
) -> tuple[float, float] | None:
    """Spend ``capital`` on notional + one buy fee. None if the fee eats it."""
    if capital <= 0 or rate < 0 or min_eur < 0:
        return None
    # Prefer the percent fee when it clears the floor.
    pct_notional = capital / (1.0 + rate) if rate > 0 else capital
    pct_fee = calc_commission(pct_notional, rate=rate, min_eur=0.0)
    if pct_fee + 1e-12 >= min_eur:
        fee = pct_fee
        notional = capital - fee
    else:
        fee = min_eur
        notional = capital - fee
    if notional <= 0 or fee < 0:
        return None
    return notional, fee


def fee_aware_buy_hold_mark(
    capital: object,
    start_px: object,
    end_px: object,
    *,
    rate: object = None,
    min_eur: object = None,
    preset: str = "revolut_standard",
) -> dict[str, Any] | None:
    """Mark an all-in buy-and-hold after one buy fee.

    Bool / gap / non-positive prices stay silent. Sell fee is omitted so the
    mark matches an open paper lot.
    """
    cap = _finite_pos(capital)
    start = _finite_pos(start_px)
    end = _finite_pos(end_px)
    if cap is None or start is None or end is None:
        return None
    if rate is None or min_eur is None:
        preset_rate, preset_min = rates_for_preset(preset)
        if rate is None:
            rate = preset_rate
        if min_eur is None:
            min_eur = preset_min
    rate_v = 0.0 if rate is None else rate
    min_v = 0.0 if min_eur is None else min_eur
    if not _finite_signed(rate_v) or not _finite_signed(min_v):
        return None
    rate_f = float(rate_v)  # type: ignore[arg-type]
    min_f = float(min_v)  # type: ignore[arg-type]
    if rate_f < 0 or min_f < 0:
        return None
    sized = _all_in_notional(cap, rate=rate_f, min_eur=min_f)
    if sized is None:
        return None
    notional, fee = sized
    shares = notional / start
    mark = shares * end
    return {
        "capital": cap,
        "start_px": start,
        "end_px": end,
        "buy_fee": fee,
        "shares": shares,
        "mark": mark,
        "ret_pct": (mark - cap) / cap * 100.0,
    }
