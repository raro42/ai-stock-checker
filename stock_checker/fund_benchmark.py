"""Fee-aware listed-fund buy-and-hold marks (GitHub #9).

YTD fund prints are not the paper-start window. This helper marks an
all-in buy after Revolut-like fees. It also names leftover cash after
the live 10%-of-remaining-cash sizer and room under the 30% name cap.
It does not change the live buy path and does not claim an edge.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from stock_checker.fees import calc_commission, rates_for_preset
from stock_checker.listed_funds import is_listed_fund
from stock_checker.risk_halts import DEFAULT_MAX_NAME_PCT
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
    fees = _fee_pair(rate, min_eur, preset)
    if fees is None:
        return None
    rate_f, min_f = fees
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


def _fee_pair(
    rate: object, min_eur: object, preset: str
) -> tuple[float, float] | None:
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
    return rate_f, min_f


def _finite_slot_count(value: object) -> int | None:
    if value is None or isinstance(value, bool) or not _finite_signed(value):
        return None
    n = int(value)  # type: ignore[arg-type]
    if n <= 0 or float(value) != n:  # type: ignore[arg-type]
        return None
    return n


def sequential_cash_sizer(
    capital: object,
    *,
    slots: object = 5,
    frac: object = 0.10,
    rate: object = None,
    min_eur: object = None,
    preset: str = "revolut_standard",
) -> dict[str, Any] | None:
    """Fill ``slots`` at ``frac`` of remaining cash, fee on each notional.

    Matches the live new-trade sizer. Five 10% cash fills leave most of
    the book idle. Bool / gap inputs stay silent.
    """
    cap = _finite_pos(capital)
    n = _finite_slot_count(slots)
    frac_v = _finite_pos(frac)
    fees = _fee_pair(rate, min_eur, preset)
    if cap is None or n is None or frac_v is None or fees is None:
        return None
    if frac_v > 1:
        return None
    rate_f, min_f = fees
    cash = cap
    fills: list[dict[str, float]] = []
    spent_fees = 0.0
    for _ in range(n):
        notional = cash * frac_v
        fee = calc_commission(notional, rate=rate_f, min_eur=min_f)
        total = notional + fee
        if notional <= 0 or total > cash + 1e-12:
            break
        cash -= total
        spent_fees += fee
        fills.append({"notional": notional, "fee": fee})
    return {
        "capital": cap,
        "slots": len(fills),
        "frac": frac_v,
        "fills": fills,
        "fees": spent_fees,
        "cash": cash,
        "cash_pct": cash / cap * 100.0,
        "invested": cap - cash,
    }


def _mark_map(marks: object) -> dict[str, float] | None:
    if not isinstance(marks, Mapping):
        return None
    out: dict[str, float] = {}
    for raw_sym, raw_mv in marks.items():
        symbol = str(raw_sym or "").strip()
        mv = _finite_pos(raw_mv)
        if not symbol or mv is None:
            continue
        out[symbol] = mv
    return out


def held_fund_cap_room(
    marks: object,
    equity: object,
    *,
    cap_pct: object = None,
) -> dict[str, Any] | None:
    """Room under the name cap for held listed funds. Crypto stays out."""
    eq = _finite_pos(equity)
    book = _mark_map(marks)
    cap_v = DEFAULT_MAX_NAME_PCT if cap_pct is None else cap_pct
    if eq is None or book is None or not _finite_signed(cap_v):
        return None
    cap_f = abs(float(cap_v))  # type: ignore[arg-type]
    if cap_f <= 0:
        return None
    cap_eur = eq * cap_f / 100.0
    funds: dict[str, dict[str, float]] = {}
    room_sum = 0.0
    max_one = 0.0
    for symbol, mv in book.items():
        if not is_listed_fund(symbol):
            continue
        room = max(0.0, cap_eur - mv)
        funds[symbol] = {"mark": mv, "room": room}
        room_sum += room
        if room > max_one:
            max_one = room
    return {
        "equity": eq,
        "cap_pct": cap_f,
        "cap_eur": cap_eur,
        "funds": funds,
        "fund_n": len(funds),
        "room": room_sum,
        "max_one_room": max_one,
    }


def park_idle_cash_in_held_funds(
    marks: object,
    cash: object,
    equity: object,
    *,
    cap_pct: object = None,
    rate: object = None,
    min_eur: object = None,
    preset: str = "revolut_standard",
) -> dict[str, Any] | None:
    """Fee-aware park of idle cash into held listed funds under the name cap.

    Same-price marks: equity falls by the buy fees. This is a what-if, not
    a live add-to-held rule and not a past-return reprint.
    """
    cash_v = _finite_pos(cash)
    room = held_fund_cap_room(marks, equity, cap_pct=cap_pct)
    fees = _fee_pair(rate, min_eur, preset)
    book = _mark_map(marks)
    if cash_v is None or room is None or fees is None or book is None:
        return None
    rate_f, min_f = fees
    mvs = dict(book)
    cash_left = cash_v
    parked = 0.0
    spent_fees = 0.0
    adds: dict[str, float] = {sym: 0.0 for sym in room["funds"]}
    cap_eur = float(room["cap_eur"])
    for _ in range(24):
        open_names = [
            sym
            for sym in adds
            if cap_eur - mvs.get(sym, 0.0) > 0.01 and cash_left > 1.0
        ]
        if not open_names:
            break
        slice_cash = cash_left / len(open_names)
        progressed = False
        for sym in open_names:
            room_left = cap_eur - mvs.get(sym, 0.0)
            if room_left <= 0.01 or cash_left <= 1.0:
                continue
            # Room is mark euros; spend covers notional + fee.
            spend = min(slice_cash, cash_left, room_left * (1.0 + rate_f) + min_f)
            sized = _all_in_notional(spend, rate=rate_f, min_eur=min_f)
            if sized is None:
                continue
            notional, fee = sized
            if notional > room_left:
                notional = room_left
                fee = calc_commission(notional, rate=rate_f, min_eur=min_f)
                if notional + fee > cash_left + 1e-12:
                    continue
            mvs[sym] = mvs.get(sym, 0.0) + notional
            cash_left -= notional + fee
            parked += notional
            spent_fees += fee
            adds[sym] += notional
            progressed = True
        if not progressed:
            break
    parked_cash = cash_v - cash_left
    return {
        "cash": cash_v,
        "equity": float(room["equity"]),
        "parked_notional": parked,
        "buy_fees": spent_fees,
        "cash_left": cash_left,
        "cash_spent": parked_cash,
        "adds": adds,
        "fund_n": int(room["fund_n"]),
        "room": float(room["room"]),
        "max_one_room": float(room["max_one_room"]),
        "one_name_fits": float(room["max_one_room"]) + 1e-9 >= cash_v,
        "held_funds_fit": float(room["room"]) + 1e-9 >= cash_v,
    }
