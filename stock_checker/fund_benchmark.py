"""Fee-aware listed-fund buy-and-hold marks (GitHub #9).

YTD fund prints are not the paper-start window. This helper marks an
all-in buy after Revolut-like fees. It also names leftover cash after
the live 10%-of-remaining-cash sizer and room under the 30% name cap.
A ledger replay can park idle cash into held listed funds after 24h
when the book is full. It does not change the live buy path and does
not claim an edge.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from stock_checker.fees import calc_commission, rates_for_preset
from stock_checker.listed_funds import is_listed_fund
from stock_checker.risk_halts import DEFAULT_MAX_NAME_PCT, format_pp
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


# Cash this far below the 10% sizer leftover is no longer that leftover.
SIZER_LEFTOVER_CASH_SLACK_PP = 10.0


def sizer_leftover_bit(
    open_n: object,
    max_positions: object,
    cash_pct: object,
    *,
    initial: object = None,
    frac: object = 0.10,
) -> str:
    """Name leftover cash on a full book after the 10% remaining-cash sizer.

    Deployed near 40% is leftover from five 10% cash fills, not a stay-40%
    target. Silent unless the book is full and cash is still near that
    leftover. Bool / gap inputs stay silent. Display only; not a gate.
    """
    n = _finite_slot_count(open_n)
    cap_n = _finite_slot_count(max_positions)
    if n is None or cap_n is None or n != cap_n:
        return ""
    if cash_pct is None or isinstance(cash_pct, bool) or not _finite_signed(cash_pct):
        return ""
    sized = sequential_cash_sizer(
        100_000.0 if initial is None else initial,
        slots=cap_n,
        frac=frac,
    )
    if sized is None:
        return ""
    expected = float(sized["cash_pct"])
    cash_f = float(cash_pct)  # type: ignore[arg-type]
    if cash_f + 1e-9 < expected - SIZER_LEFTOVER_CASH_SLACK_PP:
        return ""
    return (
        f"sizer leftover · {n}/{cap_n} · "
        f"~{format_pp(expected)}% cash expected"
    )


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


def _parse_trade_ts(value: object) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(text[:19] if "T" in fmt else text[:19], fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text.replace("Z", ""))
    except ValueError:
        return None


def _finite_hours(value: object) -> float | None:
    if value is None or isinstance(value, bool) or not _finite_signed(value):
        return None
    hours = float(value)  # type: ignore[arg-type]
    if hours < 0:
        return None
    return hours


def _close_series(closes: object) -> dict[str, list[tuple[str, float]]] | None:
    if not isinstance(closes, Mapping):
        return None
    out: dict[str, list[tuple[str, float]]] = {}
    for raw_sym, raw_rows in closes.items():
        symbol = str(raw_sym or "").strip()
        if not symbol or not isinstance(raw_rows, Sequence) or isinstance(raw_rows, (str, bytes)):
            continue
        rows: list[tuple[str, float]] = []
        for item in raw_rows:
            if not isinstance(item, Sequence) or isinstance(item, (str, bytes)) or len(item) < 2:
                continue
            day = str(item[0] or "").strip()[:10]
            px = _finite_pos(item[1])
            if len(day) != 10 or px is None:
                continue
            rows.append((day, px))
        rows.sort(key=lambda row: row[0])
        if rows:
            out[symbol] = rows
    return out


def close_on_or_before(
    series: object, day: object
) -> float | None:
    """Last finite close on or before ``day``. Missing series stays silent."""
    stamp = str(day or "").strip()[:10]
    if len(stamp) != 10 or not isinstance(series, Sequence) or isinstance(series, (str, bytes)):
        return None
    last = None
    for item in series:
        if not isinstance(item, Sequence) or isinstance(item, (str, bytes)) or len(item) < 2:
            continue
        row_day = str(item[0] or "").strip()[:10]
        px = _finite_pos(item[1])
        if len(row_day) != 10 or px is None:
            continue
        if row_day <= stamp:
            last = px
        else:
            break
    return last


def last_close(series: object) -> tuple[str, float] | None:
    if not isinstance(series, Sequence) or isinstance(series, (str, bytes)):
        return None
    last: tuple[str, float] | None = None
    for item in series:
        if not isinstance(item, Sequence) or isinstance(item, (str, bytes)) or len(item) < 2:
            continue
        day = str(item[0] or "").strip()[:10]
        px = _finite_pos(item[1])
        if len(day) != 10 or px is None:
            continue
        last = (day, px)
    return last


def _trade_rows(trades: object) -> list[dict[str, Any]] | None:
    if not isinstance(trades, Sequence) or isinstance(trades, (str, bytes)):
        return None
    rows: list[dict[str, Any]] = []
    for item in trades:
        if not isinstance(item, Mapping):
            continue
        ts = _parse_trade_ts(item.get("timestamp"))
        side = str(item.get("type") or "").strip().upper()
        symbol = str(item.get("symbol") or "").strip()
        qty = _finite_pos(item.get("quantity"))
        if ts is None or side not in {"BUY", "SELL"} or not symbol or qty is None:
            continue
        rows.append(dict(item))
    rows.sort(key=lambda row: str(row.get("timestamp") or ""))
    return rows


def _infer_start_cash(trades: list[dict[str, Any]], fallback: float) -> float:
    if not trades:
        return fallback
    first = trades[0]
    remaining = first.get("cash_remaining")
    if remaining is None or isinstance(remaining, bool) or not _finite_signed(remaining):
        return fallback
    cash_after = float(remaining)  # type: ignore[arg-type]
    side = str(first.get("type") or "").strip().upper()
    if side == "BUY":
        spent = first.get("total_cost")
        if spent is None or isinstance(spent, bool) or not _finite_signed(spent):
            return fallback
        return cash_after + float(spent)  # type: ignore[arg-type]
    proceeds = first.get("net_proceeds")
    if proceeds is None or isinstance(proceeds, bool) or not _finite_signed(proceeds):
        return fallback
    return cash_after - float(proceeds)  # type: ignore[arg-type]


def _apply_live_fill(
    cash: float, holdings: dict[str, float], trade: Mapping[str, Any]
) -> float | None:
    side = str(trade.get("type") or "").strip().upper()
    symbol = str(trade.get("symbol") or "").strip()
    qty = _finite_pos(trade.get("quantity"))
    if qty is None or not symbol:
        return None
    if side == "BUY":
        spent = trade.get("total_cost")
        if spent is None or isinstance(spent, bool) or not _finite_signed(spent):
            return None
        cash -= float(spent)  # type: ignore[arg-type]
        holdings[symbol] = holdings.get(symbol, 0.0) + qty
        return cash
    if side == "SELL":
        proceeds = trade.get("net_proceeds")
        if proceeds is None or isinstance(proceeds, bool) or not _finite_signed(proceeds):
            return None
        cash += float(proceeds)  # type: ignore[arg-type]
        left = holdings.get(symbol, 0.0) - qty
        if left <= 1e-12:
            holdings.pop(symbol, None)
        else:
            holdings[symbol] = left
        return cash
    return None


def _marks_on_day(
    holdings: Mapping[str, float],
    closes: Mapping[str, list[tuple[str, float]]],
    day: str,
) -> dict[str, float] | None:
    marks: dict[str, float] = {}
    for symbol, qty in holdings.items():
        if qty <= 1e-12:
            continue
        px = close_on_or_before(closes.get(symbol), day)
        if px is None:
            return None
        marks[symbol] = qty * px
    return marks


def _terminal_marks(
    holdings: Mapping[str, float],
    closes: Mapping[str, list[tuple[str, float]]],
) -> tuple[dict[str, float], dict[str, str]] | None:
    marks: dict[str, float] = {}
    days: dict[str, str] = {}
    for symbol, qty in holdings.items():
        if qty <= 1e-12:
            continue
        last = last_close(closes.get(symbol))
        if last is None:
            return None
        days[symbol] = last[0]
        marks[symbol] = qty * last[1]
    return marks, days


def replay_idle_cash_fund_adds(
    trades: object,
    closes: object,
    *,
    initial_cash: object = 100_000.0,
    max_positions: object = 5,
    hold_hours: object = 24.0,
    cash_buffer_frac: object = 0.15,
    cap_pct: object = None,
    rate: object = None,
    min_eur: object = None,
    preset: str = "revolut_standard",
) -> dict[str, Any] | None:
    """Replay ledger fills, then park idle cash into held listed funds.

    Adds wait ``hold_hours`` after the book first fills, keep a cash buffer
    for the next live fill, stay under the name cap, and pay buy/sell fees.
    Daily closes mark the what-if. This is not a live buy rule.
    """
    rows = _trade_rows(trades)
    series = _close_series(closes)
    start_fallback = _finite_pos(initial_cash)
    slots = _finite_slot_count(max_positions)
    hold = _finite_hours(hold_hours)
    buffer = _finite_pos(cash_buffer_frac)
    fees = _fee_pair(rate, min_eur, preset)
    if (
        rows is None
        or series is None
        or start_fallback is None
        or slots is None
        or hold is None
        or buffer is None
        or fees is None
        or buffer >= 1
    ):
        return None
    rate_f, min_f = fees
    start_cash = _infer_start_cash(rows, start_fallback)
    live_cash = start_cash
    what_cash = start_cash
    live_hold: dict[str, float] = {}
    extra: dict[str, float] = {}
    extra_lots: list[dict[str, Any]] = []
    cap_since: datetime | None = None
    last_add: datetime | None = None
    add_n = 0
    unpark_n = 0
    extra_buy_fees = 0.0
    extra_sell_fees = 0.0
    add_stamps: list[str] = []
    add_notionals: list[float] = []
    blocked = False

    days = sorted({day for rows_s in series.values() for day, _px in rows_s})
    events: list[tuple[datetime, int, str, object]] = []
    for trade in rows:
        ts = _parse_trade_ts(trade.get("timestamp"))
        if ts is not None:
            events.append((ts, 0, "trade", trade))
    for day in days:
        events.append((datetime.strptime(day + " 23:59:59", "%Y-%m-%d %H:%M:%S"), 1, "day", day))
    events.sort(key=lambda item: (item[0], item[1]))

    def _held_with_extra() -> dict[str, float]:
        out = dict(live_hold)
        for symbol, qty in extra.items():
            if qty > 1e-12:
                out[symbol] = out.get(symbol, 0.0) + qty
        return out

    def _try_unpark(need: float, when: datetime, day: str) -> None:
        nonlocal what_cash, extra_sell_fees, unpark_n, blocked
        if what_cash + 1e-9 >= need:
            return
        # Sell oldest extra lots that already cleared min-hold.
        extra_lots.sort(key=lambda lot: lot["ts"])
        for lot in extra_lots:
            if what_cash + 1e-9 >= need:
                break
            if (when - lot["ts"]).total_seconds() + 1e-9 < hold * 3600.0:
                continue
            qty_avail = float(lot["qty"])
            if qty_avail <= 1e-12:
                continue
            px = close_on_or_before(series.get(lot["symbol"]), day)
            if px is None:
                continue
            short = need - what_cash
            # Gross proceeds must cover short + sell fee.
            sell_qty = min(qty_avail, (short + min_f) / px)
            if sell_qty <= 1e-12:
                continue
            notional = sell_qty * px
            fee = calc_commission(notional, rate=rate_f, min_eur=min_f)
            if notional <= fee:
                continue
            lot["qty"] = qty_avail - sell_qty
            extra[lot["symbol"]] = extra.get(lot["symbol"], 0.0) - sell_qty
            if extra[lot["symbol"]] <= 1e-12:
                extra.pop(lot["symbol"], None)
            what_cash += notional - fee
            extra_sell_fees += fee
            unpark_n += 1
        extra_lots[:] = [lot for lot in extra_lots if float(lot["qty"]) > 1e-12]
        if what_cash + 1e-9 < need:
            blocked = True

    def _try_add(when: datetime, day: str) -> None:
        nonlocal what_cash, last_add, add_n, extra_buy_fees, cap_since
        held = _held_with_extra()
        if len(live_hold) >= slots:
            if cap_since is None:
                cap_since = when
        else:
            cap_since = None
            return
        if cap_since is None:
            return
        if (when - cap_since).total_seconds() + 1e-9 < hold * 3600.0:
            return
        if last_add is not None and (when - last_add).total_seconds() + 1e-9 < hold * 3600.0:
            return
        marks = _marks_on_day(held, series, day)
        if marks is None:
            return
        equity = what_cash + sum(marks.values())
        if equity <= 0:
            return
        buffer_cash = equity * buffer
        excess = what_cash - buffer_cash
        # Skip crumb leftovers so a 24h clock does not ticket another park.
        if excess <= max(min_f, equity * 0.02):
            return
        room = held_fund_cap_room(marks, equity, cap_pct=cap_pct)
        if room is None or int(room["fund_n"]) <= 0:
            return
        parked = park_idle_cash_in_held_funds(
            marks,
            excess,
            equity,
            cap_pct=cap_pct,
            rate=rate_f,
            min_eur=min_f,
            preset=preset,
        )
        if parked is None or float(parked["parked_notional"]) <= 0:
            return
        progressed = False
        parked_now = 0.0
        for symbol, notional in parked["adds"].items():
            add_notional = float(notional)
            if add_notional <= 0:
                continue
            px = close_on_or_before(series.get(symbol), day)
            if px is None:
                continue
            fee = calc_commission(add_notional, rate=rate_f, min_eur=min_f)
            spend = add_notional + fee
            if spend > what_cash - buffer_cash + 1e-6:
                continue
            qty = add_notional / px
            extra[symbol] = extra.get(symbol, 0.0) + qty
            extra_lots.append({"symbol": symbol, "qty": qty, "ts": when, "px": px})
            what_cash -= spend
            extra_buy_fees += fee
            parked_now += add_notional
            progressed = True
        if progressed:
            last_add = when
            add_n += 1
            add_stamps.append(when.strftime("%Y-%m-%d %H:%M:%S"))
            add_notionals.append(parked_now)

    for when, _order, kind, payload in events:
        day = when.strftime("%Y-%m-%d")
        if kind == "trade":
            trade = payload  # type: ignore[assignment]
            side = str(trade.get("type") or "").strip().upper()
            if side == "BUY":
                spent = trade.get("total_cost")
                if spent is None or isinstance(spent, bool) or not _finite_signed(spent):
                    return None
                _try_unpark(float(spent), when, day)  # type: ignore[arg-type]
            live_next = _apply_live_fill(live_cash, live_hold, trade)
            if live_next is None:
                return None
            live_cash = live_next
            if side == "BUY":
                what_cash -= float(trade["total_cost"])
            else:
                what_cash += float(trade["net_proceeds"])
            if what_cash < -1e-6:
                blocked = True
            if len(live_hold) >= slots:
                if cap_since is None:
                    cap_since = when
            else:
                cap_since = None
            _try_add(when, day)
        else:
            _try_add(when, day)

    live_term = _terminal_marks(live_hold, series)
    what_hold = _held_with_extra()
    what_term = _terminal_marks(what_hold, series)
    if live_term is None or what_term is None:
        return None
    live_marks, live_days = live_term
    what_marks, what_days = what_term
    live_equity = live_cash + sum(live_marks.values())
    what_equity = what_cash + sum(what_marks.values())
    extra_qty = {sym: qty for sym, qty in extra.items() if qty > 1e-12}
    return {
        "start_cash": start_cash,
        "hold_hours": hold,
        "cash_buffer_frac": buffer,
        "max_positions": slots,
        "live_cash": live_cash,
        "what_cash": what_cash,
        "live_equity": live_equity,
        "what_equity": what_equity,
        "delta": what_equity - live_equity,
        "delta_pct": (what_equity - live_equity) / start_fallback * 100.0,
        "add_n": add_n,
        "add_stamps": add_stamps,
        "add_notionals": add_notionals,
        "unpark_n": unpark_n,
        "extra_buy_fees": extra_buy_fees,
        "extra_sell_fees": extra_sell_fees,
        "extra_qty": extra_qty,
        "blocked": blocked,
        "live_mark_days": live_days,
        "what_mark_days": what_days,
        "cap_since": None if cap_since is None else cap_since.strftime("%Y-%m-%d %H:%M:%S"),
    }
