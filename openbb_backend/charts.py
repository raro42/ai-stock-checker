"""Chart series for the paper desk (equity, allocation, price history)."""

from __future__ import annotations

import json
import math
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from openbb_backend.symbol_names import display_name, resolve_symbol_names

# xang1234 #498: chart cache basenames stay under chart_bars/ (no path escape).
_CHART_CACHE_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._=-]{0,63}$")


def _finite(value: Any, default: float = 0.0) -> float:
    # tradermonty #700/#655 + xang1234/portfolio AI: bool must not invent
    # True→1.0 into closes / qty / cash / marks (float(True) succeeds).
    if isinstance(value, bool):
        return default
    try:
        n = float(value)
    except (TypeError, ValueError):
        return default
    return n if math.isfinite(n) else default


def _chart_count(value: object, default: int = 0) -> int:
    """Non-neg panel/meter count; bool/gap → default (never ``True→1``).

    tradermonty #700/#655 + xang1234/portfolio AI — Charts bar lean helpers
    must not invent a one-panel spoken/fresh/aging/stale sample from bool.
    """
    from stock_checker.technical_indicators import coerce_nonneg_int

    n = coerce_nonneg_int(value)
    return default if n is None else n


def _chart_slots(value: object, default: int = 5) -> int:
    """Book slot cap; bool/≤0 → default (never ``True→1`` slot)."""
    n = _chart_count(value, default=-1)
    return default if n < 1 else n


def _chart_hold_hours(value: object, default: float = 24.0) -> float:
    """Min-hold hours; bool/gap → default (never ``True→1h``)."""
    from stock_checker.technical_indicators import _finite_signed

    if not _finite_signed(value):
        return float(default)
    return float(value)  # type: ignore[arg-type]


def _chart_share(value: object) -> float | None:
    """Finite share % (may be 0), else None — never ``float(True)→1``.

    Book short/long ``_sample_share`` parity: spoken/fresh + aging/stale
    Δ helpers previously accepted bare ``float(True)``.
    """
    from stock_checker.technical_indicators import _finite_signed

    if value is None or not _finite_signed(value):
        return None
    return float(value)  # type: ignore[arg-type]


def _chart_share_pct(n: int, total: int) -> float:
    """Count÷total share — one decimal unless a tiny nonzero would print ``0``."""
    raw = 100.0 * int(n) / int(total)
    if raw == 0.0:
        return 0.0
    tenths = round(raw, 1)
    if tenths == 0.0:
        return raw
    return tenths


def _chart_share_print(share: float) -> str:
    """Share print — tenths so live ``9/13`` cannot print ``69%``."""
    from stock_checker.risk_halts import format_pp

    return f"{format_pp(float(share))}%"


def _chart_tenth_pp(value: float) -> float:
    """Keep one decimal on a pp gap unless a tiny nonzero would print ``0``."""
    if value == 0.0:
        return 0.0
    tenths = round(value, 1)
    if tenths == 0.0:
        return value
    return tenths


def _chart_signed_pp_print(delta: float) -> str:
    """Signed pp print — tenths so ``+38.4`` cannot print ``+38``."""
    from stock_checker.risk_halts import format_pp

    shown = format_pp(float(delta))
    if float(delta) > 0:
        return f"+{shown}"
    return shown


def _chart_delta_pp(value: object) -> float | None:
    """Signed Δ pp, else None — never ``float(True)→1`` inventing a sleeve lead."""
    from stock_checker.technical_indicators import _finite_signed

    if value is None or not _finite_signed(value):
        return None
    return float(value)  # type: ignore[arg-type]


def _chart_shared_dir(data_dir: Path, shared_dir: Path | None) -> Path:
    """Shared root for opportunities / chart_bars / Ops config (Mode A)."""
    return Path(shared_dir) if shared_dir is not None else Path(data_dir)


def _load_json(path: Path, default: Any) -> Any:
    """Parse JSON via desk lean-checked loader (xang1234 #498 / #540)."""
    from openbb_backend.desk import load_json_checked

    doc, _meta = load_json_checked(path, default)
    return doc


def _load_opportunities(data_dir: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """Prefer opportunities_latest; fall back like desk (xang1234 #682/#685).

    Charts used to hard-read ``opportunities_latest.json`` only — a missing,
    dangling, or stale pin hid the newest publish that desk already falls
    back to. Returns ``(opportunities, archive_res)``.
    """
    from openbb_backend.desk import resolve_opportunities_archive

    archive_res = resolve_opportunities_archive(data_dir)
    opp = _load_json(Path(archive_res["path"]), {})
    if not isinstance(opp, dict):
        opp = {}
    from stock_checker.listed_funds import clean_opportunity_sleeves

    cleaned = clean_opportunity_sleeves(opp)
    if isinstance(cleaned, dict):
        opp = cleaned
    return opp, archive_res


def _parse_chart_points(raw: Any) -> list[dict[str, Any]]:
    """Parse advertised chart points — presence alone is not enough.

    xang1234 c6f8650: require a list of point objects with finite closes;
    skip non-dicts and junk closes rather than treating a truthy blob as hit.
    """
    if not isinstance(raw, list):
        return []
    out: list[dict[str, Any]] = []
    for p in raw:
        if not isinstance(p, dict):
            continue
        close = _finite(p.get("close"), default=float("nan"))
        if not math.isfinite(close):
            continue
        out.append({"t": p.get("t"), "close": round(close, 6)})
    return out


def _dedupe_daily_chart_points(
    points: list[dict[str, Any]], *, interval: object = "1d"
) -> list[dict[str, Any]]:
    """Daily chart points: keep **last** close per calendar day.

    xang1234 #847 cache-consistency peer after align_closes live-fetch
    dedupe: stale ``chart_bars`` JSON written before calendar collapse can
    keep phantom same-day bars until TTL — collapse on read. Intraday stays
    untouched (calendar merge would destroy the series).
    """
    from stock_checker.market_regime import (
        calendar_day_key,
        is_daily_yahoo_interval,
    )

    if not points or not is_daily_yahoo_interval(interval):
        return points
    by_day: dict[str, dict[str, Any]] = {}
    for i, p in enumerate(points):
        if not isinstance(p, dict):
            continue
        day = calendar_day_key(p.get("t"))
        if day is None:
            day = f"_{i}"
        by_day[day] = {"t": p.get("t"), "close": p.get("close")}
    return [by_day[d] for d in sorted(by_day)]


def _load_jsonl(path: Path) -> list[dict]:
    from openbb_backend.desk import load_jsonl_checked

    rows, _meta = load_jsonl_checked(path)
    return rows


def _parse_trade_ts(raw: str) -> Optional[datetime]:
    raw = (raw or "").strip()
    if not raw:
        return None
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S.%f",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d",
    ):
        try:
            dt = datetime.strptime(raw[:26], fmt)
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(
            timezone.utc
        )
    except ValueError:
        return None


def _curve_commission(value: Any) -> Optional[float]:
    """Commission may be 0; refuse bool/NaN/negative (``True→€1`` invent)."""
    from stock_checker.technical_indicators import _finite_signed

    if value is None:
        return 0.0
    if not _finite_signed(value):
        return None
    c = float(value)
    if c < 0.0:
        return None
    return c


def _curve_cash(value: Any) -> Optional[float]:
    """Cash / cash_remaining: finite ≥0, never bool."""
    from stock_checker.technical_indicators import _finite_signed

    if not _finite_signed(value):
        return None
    c = float(value)
    if c < 0.0:
        return None
    return c


def _curve_signed(value: Any) -> Optional[float]:
    """Signed P&L may be ≤0; refuse bool/NaN (``True→+€1`` invent)."""
    from stock_checker.technical_indicators import _finite_signed

    if value is None:
        return None
    if not _finite_signed(value):
        return None
    return float(value)


def _usable_open_symbols(portfolio: dict[str, Any]) -> list[str]:
    """Symbols with real qty·avg — never bool/gap invent open slots.

    xang1234 refuse-shadow + tradermonty #655/#916 + portfolio AI: ``len(holdings)``
    / qty-only loops must not count ``True→1`` qty or bool/gap avg as open lots
    (Overview usable peer; next-buy / book-risk already refuse). Canonical helper
    lives on ``stock_checker.portfolio`` (live trader book-cap / calm reuse).
    """
    from stock_checker.portfolio import usable_open_symbols_from_maps

    return usable_open_symbols_from_maps(
        portfolio.get("holdings") or {},
        portfolio.get("avg_buy_price") or {},
    )


def build_equity_curve(
    data_dir: Path, *, shared_dir: Path | None = None
) -> list[dict[str, Any]]:
    """Book equity after each fill (cash + cost basis of open lots).

    The ``now`` tip marks open lots from the latest scan sleeve prices
    so Charts cannot sit a cost-basis tip beside an allocation pie that
    already speaks scan MTM. Fill points stay cash + cost.
    """
    from stock_checker.portfolio import fill_price_ok, long_only_quantity_ok
    from stock_checker.technical_indicators import _valid_close

    portfolio = _load_json(data_dir / "portfolio.json", {})
    trades = _load_jsonl(data_dir / "trades.jsonl")
    # tradermonty #700/#655 + xang1234 refuse-shadow: missing/bool initial must
    # not invent calm €0 start (Overview ret_pct peer — empty curve, not a
    # wiped-book path). Honest `initial_cash=0` still charts.
    initial = _curve_cash(portfolio.get("initial_cash"))
    if initial is None:
        return []
    cash = initial
    lots: dict[str, dict[str, float]] = {}  # symbol -> {qty, cost}
    points: list[dict[str, Any]] = []

    start_ts = None
    if trades:
        start_ts = _parse_trade_ts(str(trades[0].get("timestamp") or ""))
    if start_ts is None and portfolio.get("last_updated"):
        start_ts = _parse_trade_ts(str(portfolio["last_updated"]))
    if start_ts is None:
        start_ts = datetime.now(timezone.utc)

    points.append(
        {
            "t": start_ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "equity": round(initial, 2),
            "cash": round(initial, 2),
            "invested": 0.0,
            "label": "start",
        }
    )

    for trade in trades:
        if not isinstance(trade, dict):
            continue
        side = str(trade.get("type") or "").upper()
        sym = str(trade.get("symbol") or "")
        # tradermonty #700 silent entry_price 0 + #655 True→1.0: skip junk fills
        # rather than invent €0 / 1-share / €1 commission into the curve.
        if not long_only_quantity_ok(trade.get("quantity")):
            continue
        if not fill_price_ok(trade.get("price")):
            continue
        commission = _curve_commission(trade.get("commission"))
        if commission is None:
            continue
        qty = float(trade.get("quantity"))
        price = float(trade.get("price"))
        ts = _parse_trade_ts(str(trade.get("timestamp") or "")) or start_ts

        if side == "BUY":
            total = qty * price + commission
            cash -= total
            lot = lots.setdefault(sym, {"qty": 0.0, "cost": 0.0})
            lot["qty"] += qty
            lot["cost"] += qty * price
            rem = trade.get("cash_remaining")
            if rem is not None:
                rem_ok = _curve_cash(rem)
                if rem_ok is not None:
                    cash = rem_ok
        elif side == "SELL":
            lot = lots.setdefault(sym, {"qty": 0.0, "cost": 0.0})
            avg = (lot["cost"] / lot["qty"]) if lot["qty"] else price
            proceeds = qty * price - commission
            cash += proceeds
            lot["qty"] = max(0.0, lot["qty"] - qty)
            lot["cost"] = max(0.0, lot["qty"] * avg)
            if lot["qty"] <= 1e-12:
                lots.pop(sym, None)
            rem = trade.get("cash_remaining")
            if rem is not None:
                rem_ok = _curve_cash(rem)
                if rem_ok is not None:
                    cash = rem_ok
        else:
            continue

        invested = sum(v["cost"] for v in lots.values())
        # Prefer live portfolio cash if this is the last trade
        equity = cash + invested
        points.append(
            {
                "t": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "equity": round(equity, 2),
                "cash": round(cash, 2),
                "invested": round(invested, 2),
                "label": f"{side} {sym}".strip(),
            }
        )

    # Anchor current book mark when usable qty·avg lots exist.
    # xang1234 refuse-shadow + tradermonty #655/#916: bare ``if holdings``
    # invented a ``now`` tip from bool/gap-only keys (empty book has no tip;
    # from-buy / mark-coverage / open-slot peers already usable-first).
    holdings = portfolio.get("holdings") or {}
    avg = portfolio.get("avg_buy_price") or {}
    usable = _usable_open_symbols(portfolio)
    if usable:
        cash_now = _curve_cash(portfolio.get("cash"))
        if cash_now is None:
            cash_now = cash
        # Mode A: ledger lots + shared scan marks. Fill cost only when
        # that scan has no print; bool scan ≠ €1.
        marks = _chart_scan_marks(_chart_shared_dir(data_dir, shared_dir))
        invested_now = 0.0
        for s in usable:
            q = holdings.get(s) if isinstance(holdings, dict) else None
            cost = avg.get(s) if isinstance(avg, dict) else None
            if not long_only_quantity_ok(q) or not _valid_close(cost):
                continue
            invested_now += float(q) * _chart_lot_mark(
                s, float(cost), marks  # type: ignore[arg-type]
            )
        points.append(
            {
                "t": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "equity": round(cash_now + invested_now, 2),
                "cash": round(cash_now, 2),
                "invested": round(invested_now, 2),
                "label": "now",
            }
        )
    return points


def _allocation_weight_pair(value: float, equity: float) -> tuple[float, str]:
    """Book / Conc one-decimal weight so Charts ``9.22%`` cannot sit beside ``9.2%``."""
    from stock_checker.risk_halts import format_unsigned_pct, mark_pct_decimals

    weight = float(value) / float(equity) * 100.0
    return round(weight, mark_pct_decimals(weight)), format_unsigned_pct(weight)


def build_allocation(
    data_dir: Path, *, account: str | None = None
) -> list[dict[str, Any]]:
    from openbb_backend.desk import load_desk_snapshot
    from stock_checker.paper_accounts import ledger_dir, normalize_account_id

    # Cost/scan marks only — keep chart payload snappy.
    # Mode A: named ``account`` selects ledger; scan marks stay on shared root.
    snap = load_desk_snapshot(
        data_dir,
        account=account,
        live_marks=False,
        price_fetcher=lambda _s: {},
    )
    aid = normalize_account_id(account)
    ledger = ledger_dir(data_dir, aid)
    # Prefer MTM values from snapshot holdings (refuse bool/gap invent).
    # Carry marked so cost-shadow sleeves sort after dual prints (Overview
    # holdings_market_value_sort_key peer — fat unmarked cost ≠ top sleeve).
    # Carry unrealized €/% so Charts legend can speak weight + move (holdings
    # / from-buy €·% peer — weight-only hid fat mild sleeves vs tiny deep %).
    from openbb_backend.desk import (
        _coerce_desk_signed_pct,
        _fill_signed,
        holdings_market_value_sort_key,
        holdings_unrealized_move_bit,
    )

    rows: list[dict[str, Any]] = []
    for h in snap.get("holdings") or []:
        mv = _curve_cash(h.get("market_value"))
        if mv is None:
            continue
        mv_r = round(mv, 2)
        # Marked € only — cost-shadow / bool/gap stay None (never invent ±€0).
        eur = _fill_signed(h.get("unrealized")) if h.get("marked") else None
        pct = (
            _coerce_desk_signed_pct(h.get("unrealized_pct"))
            if h.get("marked")
            else None
        )
        move_src = {"unrealized": eur, "unrealized_pct": pct}
        # Marked cost for open-book % (Overview unrealized_pct peer) —
        # €-only pie center hid book depth vs sleeve €·%.
        cost = (
            _fill_signed(h.get("cost_basis")) if h.get("marked") else None
        )
        rows.append(
            {
                "symbol": h["symbol"],
                "name": h.get("name") or "",
                "value": mv_r,
                "weight_pct": 0.0,  # filled from total below
                "weight_bit": "0.0%",
                "kind": h.get("kind") or "stock",
                "marked": bool(h.get("marked")),
                "market_value": mv_r,
                "cost_basis": cost,
                "unrealized": eur,
                "unrealized_pct": pct,
                "unrealized_move": holdings_unrealized_move_bit(move_src),
                "live_rr_bit": str(h.get("live_rr_bit") or ""),
            }
        )
    # xang1234 refuse-shadow + tradermonty #655/#916: bool/gap cash must not
    # invent a calm €0 CASH sleeve / 0% (book-risk / next-buy peer). Snapshot
    # still maps absent cash → €0 for Overview; Charts reads the ledger.
    # Honest ``cash=0`` still charts. Equity denom needs readable cash —
    # holdings-only ÷ invested invents calm 100% ownership when cash is
    # damaged (xang1234 #772 incomplete-denom / portfolio AI count≠share).
    portfolio = _load_json(ledger / "portfolio.json", {})
    cash = _curve_cash(
        portfolio.get("cash") if isinstance(portfolio, dict) else None
    )
    invested = sum(r["value"] for r in rows)
    if cash is not None:
        cash_r = round(cash, 2)
        # Cash is a real print (not cost-shadow) — marked so it can still
        # lead the allocation strip by €; only unmarked lots sort last.
        rows.append(
            {
                "symbol": "CASH",
                "name": "Cash",
                "value": cash_r,
                "weight_pct": 0.0,
                "weight_bit": "0.0%",
                "kind": "cash",
                "marked": True,
                "market_value": cash_r,
                "cost_basis": None,
                # Cash has no open P&L — weight-only (never invent ±€0 move).
                "unrealized": None,
                "unrealized_pct": None,
                "unrealized_move": "n/a",
                "live_rr_bit": "",
            }
        )
        equity = cash + invested
        if equity > 0.0:
            for r in rows:
                # Overview / Book / Conc already speak one decimal (``9.2%``).
                # Two-decimal ``9.22`` printed a Charts sleeve Book did not name.
                r["weight_pct"], r["weight_bit"] = _allocation_weight_pair(
                    r["value"], equity
                )
        else:
            for r in rows:
                r["weight_pct"] = 0.0
                r["weight_bit"] = "0.0%"
    else:
        # Absolute sleeve € stay; weight_pct stays None (never invent 100%).
        for r in rows:
            r["weight_pct"] = None
            r["weight_bit"] = None
    rows.sort(key=holdings_market_value_sort_key)
    return rows


def allocation_open_pnl_eur(
    rows: list[dict[str, Any]] | list[Any] | None,
) -> float | None:
    """Sum readable marked unrealized € on allocation sleeves.

    Per-sleeve €·% + weight alone hid book-level open P&L when many slices
    shared the legend (stuck-capital total € peer + portfolio AI count≠€).
    Cash / cost-shadow / bool/gap stay out — never invent calm €0. Not a gate.
    """
    eur, _pct = allocation_open_pnl_pair(rows)
    return eur


def allocation_open_pnl_pct(
    rows: list[dict[str, Any]] | list[Any] | None,
) -> float | None:
    """Marked open € ÷ marked cost % (Overview unrealized_pct peer).

    Pie-center € alone hid book depth while sleeves spoke €·%. Not a gate.
    """
    _eur, pct = allocation_open_pnl_pair(rows)
    return pct


def allocation_open_pnl_pair(
    rows: list[dict[str, Any]] | list[Any] | None,
) -> tuple[float | None, float | None]:
    """Marked open € + % of marked cost; bool/cash/cost-shadow out.

    % needs positive readable cost on at least one included sleeve —
    never invent calm ±0% from €-only rows. Not a gate.
    """
    from openbb_backend.desk import _fill_signed

    if not isinstance(rows, list) or not rows:
        return None, None
    total = 0.0
    cost_sum = 0.0
    any_ok = False
    any_cost = False
    for row in rows:
        if not isinstance(row, dict):
            continue
        # Cash / cost-shadow carry None — skip. Marked only.
        if row.get("symbol") == "CASH" or not row.get("marked"):
            continue
        eur = _fill_signed(row.get("unrealized"))
        if eur is None:
            continue
        total += float(eur)
        any_ok = True
        cost = _fill_signed(row.get("cost_basis"))
        if cost is not None and float(cost) > 0.0:
            cost_sum += float(cost)
            any_cost = True
    if not any_ok:
        return None, None
    pct = (total / cost_sum * 100.0) if any_cost else None
    return total, pct


def allocation_open_pnl_bit(
    total: float | None, pct: float | None = None
) -> str:
    """Open-book € · % for Charts pie center; empty when unreadable.

    € alone hid book depth after per-sleeve / unrealized-now €·%
    (portfolio AI count≠€ / speak-both-sides). Never invent calm ±€0 / ±0%.
    """
    from openbb_backend.desk import open_book_unrealized_move_bit

    if total is None and pct is None:
        return ""
    bit = open_book_unrealized_move_bit(
        {"unrealized": total, "unrealized_pct": pct}
    )
    return "" if bit == "n/a" else bit


def unrealized_now_bit(
    points: list[dict[str, Any]] | list[Any] | None,
) -> str:
    """Last readable open-book € · % on the unrealized path (display only).

    Allocation pie speaks book open € at center; the unrealized path was
    hover-tip only so friends comparing charts missed current open P&L
    (portfolio AI count≠€ / speak-both-sides + holdings move peer). Walk
    newest→oldest for a marked point; bool/gap refuse; never invent calm
    ±€0 / ±0%. Not a gate.
    """
    from openbb_backend.desk import (
        _coerce_desk_signed_pct,
        _fill_signed,
        open_book_unrealized_move_bit,
    )

    if not isinstance(points, list) or not points:
        return ""
    for row in reversed(points):
        if not isinstance(row, dict):
            continue
        eur = _fill_signed(row.get("unrealized"))
        pct = _coerce_desk_signed_pct(row.get("unrealized_pct"))
        if eur is None and pct is None:
            continue
        bit = open_book_unrealized_move_bit(
            {"unrealized": eur, "unrealized_pct": pct}
        )
        return "" if bit == "n/a" else bit
    return ""


def _safe_chart_cache_token(raw: str) -> str | None:
    """Basename token for chart_bars — reject empty / escape / junk.

    xang1234 #498 advertised-path containment: slash→underscore keeps
    BTC/USDT-style names; ``..`` and other path junk stay out.
    """
    text = str(raw or "").strip().replace("/", "_").replace("\\", "_")
    if not text or ".." in text or not _CHART_CACHE_TOKEN.match(text):
        return None
    return text


def _normalize_chart_cache_symbol(raw: object) -> str:
    """Share-class alias normalize for chart_bars identity (BRK.B ≡ BRK-B).

    tradermonty #1025 FTD snapshot CSV symbol column: compare after
    upper + ``.``→``-`` so basename/path alone cannot invent another
    name's history. Display only / cache refuse — not a gate.
    """
    return str(raw or "").strip().upper().replace(".", "-")


def _chart_cache_symbol_matches(cached_symbol: object, requested: str) -> bool:
    """True when chart_bars JSON ``symbol`` may serve ``requested``.

    tradermonty #1025: mismatched identity → treat file as missing (do
    not serve ``QQQ`` rows as ``^GSPC`` / ``MSFT`` as ``AAPL``). Blank /
    missing ``symbol`` counts as the requested name (legacy caches +
    #1025 blank CSV cell). Non-string refuse. Dot/dash aliases match.
    """
    if cached_symbol is None:
        return True
    if not isinstance(cached_symbol, str):
        return False
    cell = cached_symbol.strip()
    if not cell:
        return True
    return _normalize_chart_cache_symbol(cell) == _normalize_chart_cache_symbol(
        requested
    )


def _normalize_chart_cache_interval(raw: object) -> str:
    """Normalize chart_bars interval identity (``1d``≡``daily``, ``60m``≡``1h``).

    tradermonty #1025 peer after symbol: path token alone cannot invent
    another cadence's bars. Display / cache refuse — not a gate.
    """
    text = str(raw or "").strip().lower()
    if text in {"1d", "d", "day", "daily"}:
        return "1d"
    if text in {"60m", "1h", "60min", "60mins"}:
        return "60m"
    return text


def _chart_cache_interval_matches(
    cached_interval: object, requested: str
) -> bool:
    """True when chart_bars JSON ``interval`` may serve ``requested``.

    Wrong cadence → treat file as missing (do not empty-live-preserve
    ``1d`` rows under a ``15m`` request or vice versa). Blank / missing
    ``interval`` counts as the requested cadence (legacy daily caches).
    Non-string refuse. Daily / hourly aliases match.
    """
    if cached_interval is None:
        return True
    if not isinstance(cached_interval, str):
        return False
    cell = cached_interval.strip()
    if not cell:
        return True
    return _normalize_chart_cache_interval(
        cell
    ) == _normalize_chart_cache_interval(requested)


def _cache_path(
    data_dir: Path, symbol: str, interval: str = "1d"
) -> Path | None:
    """Resolve a chart cache file under ``chart_bars/`` or None if unsafe.

    xang1234 #498 / 464a0ce: resolved path must stay inside the chart root
    (``is_relative_to``); empty/malformed tokens refuse the cache slot.
    """
    safe = _safe_chart_cache_token(symbol)
    if safe is None:
        return None
    root = (Path(data_dir) / "chart_bars").resolve()
    if interval in {"1d", "d", "day", "daily"}:
        name = f"{safe}.json"
    else:
        safe_iv = _safe_chart_cache_token(interval)
        if safe_iv is None:
            return None
        name = f"{safe}_{safe_iv}.json"
    try:
        path = (root / name).resolve()
    except (OSError, ValueError):
        return None
    if not path.is_relative_to(root):
        return None
    return path


def _coerce_chart_days(value: object, default: int = 90) -> int:
    """Positive history-day window, or ``default`` when bool/gap/≤0.

    tradermonty #700/#655 + xang1234/portfolio AI: ``int(True)→1`` /
    ``True*24→24h`` must not invent a 1-day Yahoo period or a 15m
    from-buy span via ``float(days * 24)``.
    """
    from stock_checker.technical_indicators import coerce_nonneg_int

    n = coerce_nonneg_int(value)
    if n is None or n <= 0:
        return int(default)
    return n


# Explicit Charts strip ceilings — bare ``breakouts[:4]`` / ``symbols[:8]`` /
# ``holdings[:10]`` lied when bool. Default relative-price panels keep every
# published scan sleeve; a positive ``symbols_n`` / ``breakouts_n`` still strips.
PRICE_PANEL_BREAKOUT_CAP = 4
PRICE_PANEL_SYMBOLS_CAP = 8
FROM_BUY_PANEL_SYMBOLS_CAP = 10


def _coerce_chart_symbol_cap(
    value: object, default: int = PRICE_PANEL_SYMBOLS_CAP
) -> int:
    """Positive Charts panel symbol ceiling, or ``default`` when bool/gap/≤0.

    tradermonty #700/#655 + xang1234/portfolio AI: ``True→1`` must not invent
    a one-panel strip via ``breakouts[:True]`` / ``symbols[:True]``;
    ``False→0`` must not wipe (listed-fund / short-refuse name-cap peers —
    Charts still sliced bare ``[:4]`` / ``[:8]`` / ``[:10]``).
    """
    return _coerce_chart_days(value, default=default)


def _optional_price_panel_cap(value: object) -> int | None:
    """Positive explicit panel strip, or ``None`` to keep every published row.

    Bool/gap/≤0 must not invent a one-name strip or fall back to the old
    first-eight clip that hid later funds and breakouts.
    """
    if isinstance(value, bool) or value is None:
        return None
    from stock_checker.technical_indicators import coerce_nonneg_int

    n = coerce_nonneg_int(value)
    if n is None or n <= 0:
        return None
    return n


def _coerce_chart_span_hours(value: object) -> float | None:
    """Non-negative hold span hours, or None when bool/gap/NaN.

    ``float(True)→1`` / ``True≤36`` must not invent a 15m bar size.
    """
    from stock_checker.technical_indicators import _finite_signed

    if value is None or not _finite_signed(value):
        return None
    hours = float(value)  # type: ignore[arg-type]
    if hours < 0.0:
        return None
    return hours


def _coerce_chart_fetched_at(value: object) -> float | None:
    """Finite epoch seconds for chart cache TTL, else None.

    ``float(True or 0)→1`` / ``False→0`` must not invent a near-epoch
    "fresh" hit or a cleared miss that looks intentional.
    """
    from stock_checker.technical_indicators import _finite_signed

    if value is None or not _finite_signed(value):
        return None
    stamp = float(value)  # type: ignore[arg-type]
    if stamp <= 0.0:
        return None
    return stamp


def _yf_period_for(days: object, interval: str) -> str:
    """yfinance period hints by bar size (intraday windows are short).

    Bool/gap days fall back to 90 — never invent ``5d`` from ``True``.
    """
    n = _coerce_chart_days(days, default=90)
    if interval in {"15m", "5m", "2m", "1m"}:
        return "5d" if n <= 5 else "7d"
    if interval in {"60m", "1h", "90m"}:
        if n <= 7:
            return "7d"
        if n <= 30:
            return "1mo"
        return "3mo"
    return "3mo" if n <= 100 else "6mo"


def hold_chart_interval(span_hours: object, *, is_crypto: bool = False) -> str:
    """
    Pick bar size so short holds (esp. weekend crypto) are not a 2-point line.

    Daily bars often have zero points between a morning fill and “now”.
    Bool/gap span → ``1d`` — never invent ``15m`` from ``True≤36``.
    """
    hours = _coerce_chart_span_hours(span_hours)
    if hours is None:
        return "1d"
    if hours <= 36:
        return "15m"
    if hours <= 72 or (is_crypto and hours <= 14 * 24):
        return "1h"
    return "1d"


# Daily chart last-bar age (display only). Same bands as desk cash_print:
# fresh <12h · aging <36h · else stale (weekend / missed session).
# tradermonty #675 rejects stale daily bars before scoring — we speak only.
CHART_BAR_FRESH_HOURS = 12
CHART_BAR_AGING_HOURS = 36
# Book-level aging|stale ownership of relative-price panels (display only).
# Same hot/quiet bands as Screener junk share / Yahoo claim-drop share.
CHART_BARS_SPOKEN_SHARE_HOT = 50.0
CHART_BARS_SPOKEN_SHARE_QUIET = 25.0
# Remaining fresh after spoken share (display only) — Screener ok / claim
# vs-kept bands: strong ≥75% · thin <50%.
CHART_BARS_FRESH_SHARE_STRONG = 75.0
CHART_BARS_FRESH_SHARE_THIN = 50.0
# spoken% − fresh% after severity lean (Mode A / short-refuse share Δ).
CHART_SPOKEN_VS_FRESH_DELTA_WIDE_PP = 20.0
CHART_SPOKEN_VS_FRESH_DELTA_THIN_PP = 10.0
# aging% − stale% after severity lean (spoken/fresh share Δ parity; ``as Δ`` prefix).
CHART_AGING_STALE_DELTA_WIDE_PP = 20.0
CHART_AGING_STALE_DELTA_THIN_PP = 10.0
# xang1234 #847/#849 empty-live keep-prior magnitude (breadth/regime peer):
# stamped panels kept when Yahoo returns empty → cold 0 · thin 1 · ok ≥2.
CHART_KEEP_PRIOR_OK_MIN = 2
# Of-book share: keep panels ÷ relative-price panels (Yahoo of-book peer).
CHART_KEEP_PRIOR_BOOK_THIN_MAX_PCT = 10
CHART_KEEP_PRIOR_BOOK_FAT_MIN_PCT = 50
# Share Δ after keep vs book lean (Yahoo keep↔book / Mode A / Screener peer).
CHART_KEEP_PRIOR_VS_BOOK_DELTA_WIDE_PP = 20
CHART_KEEP_PRIOR_VS_BOOK_DELTA_THIN_PP = 10


def chart_keep_prior_severity(n: object) -> str:
    """cold|thin|ok for preserved chart panel count (display only)."""
    count = _chart_count(n, default=0)
    if count <= 0:
        return "cold"
    if count < CHART_KEEP_PRIOR_OK_MIN:
        return "thin"
    return "ok"


def chart_keep_prior_bit(n: object) -> str | None:
    """Speak when empty-live stamped relative-price panels.

    xang1234 #847/#849 + portfolio AI + breadth/regime peer: bare preserved
    ``chart_bars`` looked freshly live after empty Yahoo; stamp + panel count
    so friends see ``keep prior · thin|ok · N`` (cold/thin warn; display only).
    Market mix (stock|crypto) is appended by ``chart_price_bars_glance``
    when panel symbols are known (breadth #860 peer).
    """
    count = _chart_count(n, default=0)
    if count <= 0:
        return None
    sev = chart_keep_prior_severity(count)
    return f"keep prior · {sev} · {count}"


def chart_keep_prior_sleeve_counts(
    panels: list[dict[str, Any]] | None,
) -> tuple[int, int]:
    """``(crypto_n, stock_n)`` among empty-live kept relative-price panels.

    xang1234 #860 market-scoped digests peer (breadth keep-prior mix): only
    stamped preserves count toward sleeve ownership. Missing/blank symbol
    stays out (no invent). Not a gate.
    """
    from stock_checker.crypto_policy import is_crypto_symbol

    if not isinstance(panels, list):
        return 0, 0
    crypto_n = stock_n = 0
    for p in panels:
        if not isinstance(p, dict) or not p.get("empty_live_kept"):
            continue
        sym = str(p.get("symbol") or "").strip()
        if not sym:
            continue
        if is_crypto_symbol(sym):
            crypto_n += 1
        else:
            stock_n += 1
    return crypto_n, stock_n


def chart_keep_prior_kept_count(panels: list[dict[str, Any]] | None) -> int:
    """Count empty-live stamped relative-price panels (display magnitude).

    Preserve magnitude ≠ classifiable stock|crypto sleeves — blank-symbol
    stamped panels still count (xang1234 #862 / Yahoo blank-mover peer).
    """
    if not isinstance(panels, list):
        return 0
    return sum(
        1
        for p in panels
        if isinstance(p, dict) and p.get("empty_live_kept")
    )


def chart_keep_prior_market_mix(
    panels: list[dict[str, Any]] | None,
) -> tuple[str, str, float | None]:
    """Name stock|crypto ownership of preserved chart panels (display only).

    xang1234 #860 multi-market digest profiles + breadth keep-prior peer:
    absolute ``keep prior · ok · N`` hid whether the preserve was
    stock-only, crypto-only, or mixed (cash pin ``US-only`` peer).

    Returns ``(sfx, kind, lead_pct)``:
    - sole → `` · stock-only`` / `` · crypto-only``
    - dual lead → `` · stock · N%`` / `` · crypto · N%``
    - tied → `` · stock/crypto tied`` (pct 50)
    - stamped panels present but no classifiable symbols →
      `` · market unknown`` (xang1234 #862 / Yahoo·breadth·opportunities
      venue-unknown peer: blank-symbol preserve must not look like a
      quiet unlabeled equity bars day)

    Silent when no stamped keep panels. Not a gate.
    """
    crypto_n, stock_n = chart_keep_prior_sleeve_counts(panels)
    total = crypto_n + stock_n
    if total <= 0:
        if chart_keep_prior_kept_count(panels) > 0:
            return " · market unknown", "unknown", None
        return "", "", None
    if stock_n > 0 and crypto_n <= 0:
        return " · stock-only", "stock-only", 100
    if crypto_n > 0 and stock_n <= 0:
        return " · crypto-only", "crypto-only", 100
    if stock_n == crypto_n:
        return " · stock/crypto tied", "tied", 50.0
    if stock_n > crypto_n:
        pct = _chart_share_pct(stock_n, total)
        return f" · stock · {_chart_share_print(pct)}", "stock", pct
    pct = _chart_share_pct(crypto_n, total)
    return f" · crypto · {_chart_share_print(pct)}", "crypto", pct


def chart_keep_prior_venue_counts(
    panels: list[dict[str, Any]] | None,
) -> tuple[int, int]:
    """``(us_n, xetra_n)`` among empty-live kept equity panels.

    xang1234 #860 multi-market digest + Yahoo/opportunities keep-prior
    US|Xetra peer: stock|crypto mix alone hid whether preserved equity
    bars were US-only, Xetra-only, or mixed. Crypto + blank symbols stay
    out (no invent). Display only — not a gate.
    """
    from stock_checker.crypto_policy import is_crypto_symbol
    from stock_checker.relative_strength import is_xetra_equity_symbol

    if not isinstance(panels, list):
        return 0, 0
    us_n = xetra_n = 0
    for p in panels:
        if not isinstance(p, dict) or not p.get("empty_live_kept"):
            continue
        sym = str(p.get("symbol") or "").strip()
        if not sym or is_crypto_symbol(sym):
            continue
        if is_xetra_equity_symbol(sym):
            xetra_n += 1
        else:
            us_n += 1
    return us_n, xetra_n


def chart_keep_prior_venue_mix(
    panels: list[dict[str, Any]] | None,
) -> tuple[str, str, float | None]:
    """Name US|Xetra ownership of preserved equity chart panels (display).

    xang1234 #860 multi-market digest profiles + Yahoo/opportunities
    keep-prior venue peer + portfolio AI claim honesty: absolute
    ``ok · N`` / stock-only hid a sole-Xetra preserve as a US bars day.

    Returns ``(sfx, kind, lead_pct)``:
    - sole → `` · US-only`` / `` · Xetra-only``
    - dual lead → `` · US · N%`` / `` · Xetra · N%``
    - tied → `` · US/Xetra tied`` (pct 50)

    Silent when no classifiable equity symbols (crypto-only / blank).
    Not a gate.
    """
    us_n, xetra_n = chart_keep_prior_venue_counts(panels)
    total = us_n + xetra_n
    if total <= 0:
        return "", "", None
    if us_n > 0 and xetra_n <= 0:
        return " · US-only", "US-only", 100
    if xetra_n > 0 and us_n <= 0:
        return " · Xetra-only", "Xetra-only", 100
    if us_n == xetra_n:
        return " · US/Xetra tied", "tied", 50.0
    if us_n > xetra_n:
        pct = _chart_share_pct(us_n, total)
        return f" · US · {_chart_share_print(pct)}", "US", pct
    pct = _chart_share_pct(xetra_n, total)
    return f" · Xetra · {_chart_share_print(pct)}", "Xetra", pct


def chart_keep_prior_book_share(
    prior: object,
    total: object,
    *,
    thin_max_pct: int = CHART_KEEP_PRIOR_BOOK_THIN_MAX_PCT,
    fat_min_pct: int = CHART_KEEP_PRIOR_BOOK_FAT_MIN_PCT,
) -> tuple[str, float | None, str, bool]:
    """Of-book share for Charts empty-live keep-prior magnitude.

    Returns ``(speak, pct, severity, warn)``. Silent when prior ≤0 (cold
    already covers) or total missing/0 (no invent 0% / True→1%). Speak
    ``of book thin|ok|fat · N%`` — absolute ok·N hid a thin sleeve of a
    large relative-price book or a fat all-preserved book after empty
    Yahoo (Yahoo #849 of-book + opportunities of-archive + portfolio AI
    count≠share). Thin (<thin_max) and fat (≥fat_min) warn; mid ok calm.
    """
    from stock_checker.technical_indicators import coerce_nonneg_int

    n = coerce_nonneg_int(prior)
    book = coerce_nonneg_int(total)
    if n is None or n <= 0 or book is None or book <= 0:
        return "", None, "", False
    if n > book:
        n = book
    pct = _chart_share_pct(n, book)
    shown = _chart_share_print(pct)
    thin_ceil = coerce_nonneg_int(thin_max_pct)
    if thin_ceil is None:
        thin_ceil = CHART_KEEP_PRIOR_BOOK_THIN_MAX_PCT
    fat_floor = coerce_nonneg_int(fat_min_pct)
    if fat_floor is None or fat_floor < 1:
        fat_floor = CHART_KEEP_PRIOR_BOOK_FAT_MIN_PCT
    if thin_ceil >= fat_floor:
        thin_ceil = CHART_KEEP_PRIOR_BOOK_THIN_MAX_PCT
        fat_floor = CHART_KEEP_PRIOR_BOOK_FAT_MIN_PCT
    if pct < thin_ceil:
        return f"of book thin · {shown}", pct, "thin", True
    if pct >= fat_floor:
        return f"of book fat · {shown}", pct, "fat", True
    return f"of book ok · {shown}", pct, "ok", False


def chart_keep_prior_vs_book_lean(
    prior_severity: str,
    book_severity: str,
) -> tuple[str, bool]:
    """Lean agreement of keep-prior vs of-book share bands (display only).

    Absolute ``ok · N`` + ``of book thin|fat`` hid whether count severity and
    share severity agree (Yahoo keep↔book lean / Mode A missing↔ready /
    Screener unique↔dup + portfolio AI speak-both-sides + xang1234 after
    Charts of-book share). Requires both bands already spoke (cold prior is
    silent — no of-book bit). Align when both ok or both thin; clash when
    flavors disagree (ok↔thin, ok↔fat, thin↔fat). Adverse clash warns.
    Missing / cold / mid-only silent. Not a new entry gate.
    """
    prior = str(prior_severity or "").strip().casefold()
    book = str(book_severity or "").strip().casefold()
    if prior not in {"thin", "ok"} or book not in {"thin", "ok", "fat"}:
        return "", False
    if prior == book == "ok":
        return "keep vs book align · both ok", False
    if prior == book == "thin":
        return "keep vs book align · both thin", False
    warn = prior == "thin" or book in {"thin", "fat"}
    return f"keep vs book clash · keep {prior} · book {book}", warn


def chart_keep_prior_vs_book_delta(
    book_pct: object,
    *,
    lean_bit: str = "",
    wide_pp: float = CHART_KEEP_PRIOR_VS_BOOK_DELTA_WIDE_PP,
    thin_pp: float = CHART_KEEP_PRIOR_VS_BOOK_DELTA_THIN_PP,
) -> tuple[float | None, str, str, bool]:
    """Share Δ after keep-prior vs of-book lean (display only).

    Lean alone hid how far ``keep% − rest%`` sits (``rest = 100 − of book``;
    Yahoo keep↔book share Δ / Mode A missing↔ready / Screener unique↔dup +
    portfolio AI count≠spread + xang1234). Requires lean already spoke.
    Wide ≥``wide_pp`` · thin <``thin_pp`` · mid → ``clash · lean · Δ mid``
    (warn). Adverse ``clash`` / ``align · both thin`` + Δ wide warns; calm
    ``align · both ok`` stays calm even on wide.

    Returns ``(delta_pp, delta_severity, lean_vs_delta, lean_vs_delta_warn)``.
    Refuse bool lean — ``str(True)`` cannot unlock Δ after lean never spoke
    (Screener unique↔dup / Mode A / prune lean refuse peers). Not a new
    entry gate.
    """
    from stock_checker.technical_indicators import coerce_nonneg_int

    # Refuse bool lean — str(True)→"True" must not unlock Δ without a real lean.
    if isinstance(lean_bit, bool):
        return None, "", "", False
    if not str(lean_bit or "").strip():
        return None, "", "", False
    keep = _chart_share(book_pct)
    if keep is None or keep < 0 or keep > 100:
        return None, "", "", False
    rest = 100.0 - keep
    raw = _chart_tenth_pp(keep - rest)
    abs_delta = abs(raw)
    try:
        wide_floor = float(wide_pp)
    except (TypeError, ValueError):
        wide_floor = float(CHART_KEEP_PRIOR_VS_BOOK_DELTA_WIDE_PP)
    try:
        thin_ceil = float(thin_pp)
    except (TypeError, ValueError):
        thin_ceil = float(CHART_KEEP_PRIOR_VS_BOOK_DELTA_THIN_PP)
    if thin_ceil < 0:
        thin_ceil = float(CHART_KEEP_PRIOR_VS_BOOK_DELTA_THIN_PP)
    if wide_floor <= thin_ceil:
        wide_floor = float(CHART_KEEP_PRIOR_VS_BOOK_DELTA_WIDE_PP)
        thin_ceil = float(CHART_KEEP_PRIOR_VS_BOOK_DELTA_THIN_PP)
    delta_sev = ""
    if abs_delta >= wide_floor:
        delta_sev = "wide"
    elif abs_delta < thin_ceil:
        delta_sev = "thin"
    lean = str(lean_bit).strip()
    if delta_sev:
        lean_vs_delta = f"align · {delta_sev}"
        lean_vs_delta_warn = delta_sev == "wide" and (
            lean.startswith("keep vs book clash")
            or lean.startswith("keep vs book align · both thin")
        )
        return raw, delta_sev, lean_vs_delta, lean_vs_delta_warn
    return raw, "", "clash · lean · Δ mid", True


def chart_keep_prior_vs_book_delta_lead(
    delta_pp: object,
    delta_severity: str,
    *,
    lean_vs_delta: str = "",
) -> str:
    """Name which sleeve owns a spoken keep vs book Δ (display only).

    When lean vs Δ already spoke with a Δ (wide|thin) and ±pp ≠ 0,
    positive ``keep% − rest%`` → ``keep``; negative → ``rest``. Mid-Δ
    clash / 0pp stay silent. Signed pp alone hid which of-book sleeve
    owns the spread (Yahoo keep↔book Δ lead / Mode A missing↔ready /
    Screener unique↔dup / opportunities keep↔archive + portfolio AI
    speak-both-sides + xang1234 after Charts keep vs book share Δ).
    Returns ``keep|rest`` / ``\"\"``. Refuse bool — ``True→1pp`` cannot
    invent Δ lead. Not a new entry gate.
    """
    from stock_checker.technical_indicators import _finite_signed

    if not str(lean_vs_delta or "").startswith("align ·"):
        return ""
    if str(delta_severity or "").strip().casefold() not in {"wide", "thin"}:
        return ""
    if isinstance(delta_pp, bool) or not _finite_signed(delta_pp):
        return ""
    pp = float(delta_pp)  # type: ignore[arg-type]
    if pp == 0:
        return ""
    return "keep" if pp > 0 else "rest"


def chart_keep_prior_vs_book_delta_lead_size(
    book_pct: object,
    *,
    delta_lead: str = "",
) -> tuple[float | None, float | None, float | None]:
    """How many times louder owns quieter after keep|rest Δ lead.

    When ``delta_lead`` already spoke (``keep|rest``) and of-book % is
    known, ``kb Δ lead size · N×`` is louder%÷quieter% (``rest = 100 −
    keep``); zero quieter (all keep / all rest) stays silent. Lead name ≠
    magnitude (Yahoo keep↔book / Mode A missing↔ready / Screener
    unique↔dup / opportunities keep↔archive Δ lead size + portfolio AI
    count≠share + xang1234 after Charts keep vs book Δ lead). Returns
    ``(size, louder_pct, quieter_pct)`` or ``(None, None, None)``. Refuse
    bool — ``True→1%`` cannot invent ``kb Δ lead size · 1×``. Not a new
    entry gate.
    """
    lead = str(delta_lead or "").strip().casefold()
    if lead not in {"keep", "rest"}:
        return None, None, None
    keep = _chart_share(book_pct)
    if keep is None or keep < 0 or keep > 100:
        return None, None, None
    rest = 100.0 - keep
    louder = max(keep, rest)
    quieter = min(keep, rest)
    if quieter <= 0:
        return None, None, None
    return round(louder / quieter, 2), louder, quieter


def chart_cache_empty_live_kept(cached: object) -> bool:
    """True when chart_bars JSON carries a non-empty empty-live stamp."""
    if not isinstance(cached, dict):
        return False
    kept_at = cached.get("empty_live_kept_at")
    return isinstance(kept_at, str) and bool(kept_at.strip())


# xang1234 #867/#868/#869 guarded GC / run retention peer (opportunity
# archive keep_days): age-prune chart_bars without wiping empty-live
# preserve pointers. Bool keep_days must not invent a 1-day wipe.
DEFAULT_CHART_BARS_KEEP_DAYS = 14
CHART_BARS_PRUNE_STAMP = ".last_prune"
CHART_BARS_PRUNE_INTERVAL_SEC = 6 * 3600
# Protected share of aged candidates (count≠share after absolute prune).
CHART_BARS_PRUNE_PROTECT_SHARE_HOT_PCT = 50.0
CHART_BARS_PRUNE_PROTECT_SHARE_QUIET_PCT = 25.0
# Share Δ after protect vs removed lean (Mode A MISSING_VS_READY_DELTA_* /
# Screener incomplete missing vs present Δ peer).
CHART_BARS_PRUNE_PROTECT_VS_REMOVED_DELTA_WIDE_PP = 20.0
CHART_BARS_PRUNE_PROTECT_VS_REMOVED_DELTA_THIN_PP = 10.0


def _coerce_chart_bars_keep_days(
    value: object, default: int = DEFAULT_CHART_BARS_KEEP_DAYS
) -> int:
    """Chart cache retention days, or ``default`` when bool/gap.

    tradermonty #700/#655 + xang1234/portfolio AI: ``True→1d`` must not
    invent a thin wipe of the two-week price-panel cache.
    """
    from stock_checker.technical_indicators import coerce_nonneg_int

    n = coerce_nonneg_int(value)
    if n is None or n < 1:
        return int(default)
    return n


def _chart_bars_file_protected(path: Path) -> bool:
    """True when cache JSON has an empty-live keep stamp (do not age-prune)."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return False
    try:
        doc = json.loads(text)
    except json.JSONDecodeError:
        return False
    return chart_cache_empty_live_kept(doc)


def cleanup_old_chart_bars(
    data_dir: Path | str,
    *,
    keep_days: object = DEFAULT_CHART_BARS_KEEP_DAYS,
    dry_run: bool = False,
    now: float | None = None,
) -> dict[str, int]:
    """Age-prune ``chart_bars/*.json`` older than keep_days.

    xang1234 #867 guarded GC + #868/#869 run retention adapted to desk
    chart caches (no Postgres prune CLI): protect empty_live_kept_at
    files so provider-outage preserve cannot be wiped by mtime age;
    ``dry_run`` counts the same predicates without unlink; bool/gap
    ``keep_days`` falls back to ``DEFAULT_CHART_BARS_KEEP_DAYS``.

    Returns ``removed`` / ``protected`` / ``candidates`` counts.
    Dotfiles (prune stamp) stay out of the candidate set. Not a gate.
    """
    root = Path(data_dir) / "chart_bars"
    out = {"removed": 0, "protected": 0, "candidates": 0}
    if not root.is_dir():
        return out
    keep = _coerce_chart_bars_keep_days(keep_days)
    cutoff = (time.time() if now is None else float(now)) - (keep * 86400)
    try:
        root_resolved = root.resolve()
    except OSError:
        root_resolved = root

    for path in root.glob("*.json"):
        if path.name.startswith("."):
            continue
        try:
            resolved = path.resolve()
        except OSError:
            continue
        try:
            if resolved.parent != root_resolved:
                continue
            mtime = resolved.stat().st_mtime
        except OSError:
            continue
        if mtime >= cutoff:
            continue
        out["candidates"] += 1
        if _chart_bars_file_protected(resolved):
            out["protected"] += 1
            continue
        out["removed"] += 1
        if dry_run:
            continue
        try:
            resolved.unlink()
        except OSError:
            out["removed"] -= 1
    return out


def chart_bars_prune_protect_share(
    removed: object = 0,
    protected: object = 0,
    candidates: object = 0,
    *,
    hot_pct: float = CHART_BARS_PRUNE_PROTECT_SHARE_HOT_PCT,
    quiet_pct: float = CHART_BARS_PRUNE_PROTECT_SHARE_QUIET_PCT,
) -> tuple[str, bool, float | None, str]:
    """Protected sleeve ownership of aged chart_bars candidates (display only).

    Absolute ``N removed · M protected`` hid whether empty-live preserve
    dominated the GC set (portfolio AI count≠share + xang1234 after prune
    glance). Sole-side (only removed or only protected) stays silent —
    100% is already implied. Bool counts refuse. Not a gate.

    Returns ``(bit, warn, protect_pct, severity)``.
    """
    rem = _chart_count(removed, 0)
    prot = _chart_count(protected, 0)
    cand = _chart_count(candidates, 0)
    if cand <= 0:
        cand = rem + prot
    if rem <= 0 or prot <= 0 or cand <= 0:
        return "", False, None, ""
    pct = _chart_share_pct(prot, cand)
    shown = _chart_share_print(pct)
    try:
        hot_floor = float(hot_pct)
    except (TypeError, ValueError):
        hot_floor = float(CHART_BARS_PRUNE_PROTECT_SHARE_HOT_PCT)
    try:
        quiet_ceil = float(quiet_pct)
    except (TypeError, ValueError):
        quiet_ceil = float(CHART_BARS_PRUNE_PROTECT_SHARE_QUIET_PCT)
    if pct >= hot_floor:
        return f"protect hot · {shown}", True, pct, "hot"
    if pct <= quiet_ceil:
        return f"protect quiet · {shown}", False, pct, "quiet"
    return f"protect · {shown}", False, pct, ""


def chart_bars_prune_removed_share(
    removed: object = 0,
    protected: object = 0,
    candidates: object = 0,
    *,
    hot_pct: float = CHART_BARS_PRUNE_PROTECT_SHARE_HOT_PCT,
    quiet_pct: float = CHART_BARS_PRUNE_PROTECT_SHARE_QUIET_PCT,
) -> tuple[str, bool, float | None, str]:
    """Removed sleeve ownership of aged chart_bars candidates (display only).

    Protect-% alone hid the dropped sleeve (Screener unique↔dup + portfolio
    AI speak-both-sides + xang1234 after protect share). Sole-side silent;
    bool counts refuse. ``removed quiet`` warns (GC starved); ``removed hot``
    speaks calm (age prune working). Not a gate.

    Returns ``(bit, warn, removed_pct, severity)``.
    """
    rem = _chart_count(removed, 0)
    prot = _chart_count(protected, 0)
    cand = _chart_count(candidates, 0)
    if cand <= 0:
        cand = rem + prot
    if rem <= 0 or prot <= 0 or cand <= 0:
        return "", False, None, ""
    pct = _chart_share_pct(rem, cand)
    shown = _chart_share_print(pct)
    try:
        hot_floor = float(hot_pct)
    except (TypeError, ValueError):
        hot_floor = float(CHART_BARS_PRUNE_PROTECT_SHARE_HOT_PCT)
    try:
        quiet_ceil = float(quiet_pct)
    except (TypeError, ValueError):
        quiet_ceil = float(CHART_BARS_PRUNE_PROTECT_SHARE_QUIET_PCT)
    if pct >= hot_floor:
        return f"removed hot · {shown}", False, pct, "hot"
    if pct <= quiet_ceil:
        return f"removed quiet · {shown}", True, pct, "quiet"
    return f"removed · {shown}", False, pct, ""


def chart_bars_prune_protect_vs_removed_lean(
    protect_severity: str,
    removed_severity: str,
) -> tuple[str, bool]:
    """Lean agreement of protect vs removed share bands (display only).

    Absolute ``protect hot|quiet · N%`` + ``removed hot|quiet · M%`` hid
    whether the two severity bands agree (Screener unique↔dup lean / Mode A
    missing↔ready + portfolio AI speak-both-sides + xang1234 after prune
    removed share). Align when ``hot|quiet`` (empty-live dominate) or
    ``quiet|hot`` (GC healthy); clash when flavors disagree or exactly one
    lean spoke. Adverse ``hot|quiet`` align and adverse clash warn. Mid both
    silent. Lives under the Charts bars lean fold — primary prune line stays
    absolute+share. Not a new entry gate.
    """
    prot = str(protect_severity or "").strip().casefold()
    rem = str(removed_severity or "").strip().casefold()
    prot_lean = prot in {"hot", "quiet"}
    rem_lean = rem in {"hot", "quiet"}
    if prot_lean and rem_lean:
        matched = (prot == "hot" and rem == "quiet") or (
            prot == "quiet" and rem == "hot"
        )
        if matched:
            return (
                f"protect vs removed align · {prot}|{rem}",
                prot == "hot",
            )
        return (
            f"protect vs removed clash · protect {prot} · removed {rem}",
            True,
        )
    if prot_lean != rem_lean:
        prot_label = prot if prot_lean else (prot or "ok")
        rem_label = rem if rem_lean else (rem or "ok")
        warn = prot == "hot" or rem == "quiet"
        return (
            f"protect vs removed clash · protect {prot_label} · "
            f"removed {rem_label}",
            warn,
        )
    return "", False


def chart_bars_prune_protect_vs_removed_delta(
    protect_share_pct: float | int | None,
    removed_share_pct: float | int | None,
    *,
    lean_bit: str = "",
    wide_pp: float = CHART_BARS_PRUNE_PROTECT_VS_REMOVED_DELTA_WIDE_PP,
    thin_pp: float = CHART_BARS_PRUNE_PROTECT_VS_REMOVED_DELTA_THIN_PP,
) -> tuple[float | None, str, str, bool]:
    """Share Δ after prune protect vs removed severity lean (display only).

    Lean alone hid how far ``protect% − removed%`` sits (Mode A missing vs
    ready share Δ / Screener incomplete missing vs present Δ / archive +
    experiment prune Δ + portfolio AI count≠spread + xang1234). Requires
    lean already spoke. Wide ≥``wide_pp`` · thin <``thin_pp`` · mid →
    ``lean vs Δ clash · lean · Δ mid`` (warn). Adverse
    ``align · hot|quiet`` + Δ wide warns; ``quiet|hot`` stays calm.
    Refuse bool — ``True→1pp`` cannot invent Δ; bool ``lean_bit`` cannot
    invent Δ via ``str(True)`` after lean never spoke (min-hold lean
    refuse peer). Δ keeps one decimal so ``33.3 − 66.7`` cannot print
    whole ``-33pp``. Returns
    ``(delta_pp, delta_severity, lean_vs_delta, lean_vs_delta_warn)``.
    Not a new entry gate.
    """
    # Refuse bool lean — str(True)→"True" must not unlock Δ without a real lean.
    if isinstance(lean_bit, bool):
        return None, "", "", False
    if not str(lean_bit or "").strip():
        return None, "", "", False
    # Refuse bool — float(True)→1.0 cannot invent ±1pp after Δ lead size refuse.
    if isinstance(protect_share_pct, bool) or isinstance(
        removed_share_pct, bool
    ):
        return None, "", "", False
    try:
        prot = float(protect_share_pct)  # type: ignore[arg-type]
        rem = float(removed_share_pct)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None, "", "", False
    if prot != prot or rem != rem:  # NaN
        return None, "", "", False
    raw = _chart_tenth_pp(prot - rem)
    abs_delta = abs(raw)
    delta_sev = ""
    if abs_delta >= wide_pp:
        delta_sev = "wide"
    elif abs_delta < thin_pp:
        delta_sev = "thin"
    if delta_sev:
        lean_vs_delta = f"align · {delta_sev}"
        lean_vs_delta_warn = delta_sev == "wide" and str(lean_bit).startswith(
            "protect vs removed align · hot|quiet"
        )
        return raw, delta_sev, lean_vs_delta, lean_vs_delta_warn
    return raw, "", "clash · lean · Δ mid", True


def chart_bars_prune_protect_vs_removed_delta_lead(
    delta_pp: float | int | None,
    delta_severity: str,
    *,
    lean_vs_delta: str = "",
) -> str:
    """Name which sleeve owns a spoken prune protect vs removed Δ.

    When lean vs Δ already spoke with a Δ (wide|thin) and ±pp ≠ 0,
    positive ``protect% − removed%`` → ``protect``; negative → ``removed``.
    Mid-Δ clash / 0pp stay silent. Signed pp alone hid which empty-live
    GC sleeve owns the spread (Mode A missing vs ready Δ lead / Screener
    incomplete missing vs present Δ lead / archive + experiment prune Δ
    lead + portfolio AI speak-both-sides + xang1234). Refuse bool —
    ``True→1pp`` cannot invent lead. Returns ``protect|removed`` /
    ``\"\"``. Display only — not a gate.
    """
    if not str(lean_vs_delta or "").startswith("align ·"):
        return ""
    if str(delta_severity or "").strip().casefold() not in {"wide", "thin"}:
        return ""
    # Refuse bool — float(True)→1.0 cannot invent Δ lead · protect.
    if isinstance(delta_pp, bool):
        return ""
    try:
        pp = float(delta_pp)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return ""
    if pp != pp or pp == 0:  # NaN or zero
        return ""
    return "protect" if pp > 0 else "removed"


def chart_bars_prune_protect_vs_removed_delta_lead_size(
    protect_share_pct: float | int | None,
    removed_share_pct: float | int | None,
    *,
    delta_lead: str = "",
) -> tuple[float | None, float | None, float | None]:
    """How many times louder owns quieter after prune protect vs removed Δ lead.

    When ``delta_lead`` already spoke (``protect|removed``) and both shares
    are known, ``Δ lead size · N×`` is louder%÷quieter%; zero quieter
    (sole sleeve) stays silent. Lead name ≠ magnitude (Mode A missing vs
    ready / Screener incomplete missing vs present / archive + experiment
    prune Δ lead size + portfolio AI count≠share + xang1234). Returns
    ``(size, louder_pct, quieter_pct)`` or ``(None, None, None)``. Refuse
    bool — ``True→1%`` cannot invent size. Display only — not a gate.
    """
    if str(delta_lead or "").strip().casefold() not in {"protect", "removed"}:
        return None, None, None
    if isinstance(protect_share_pct, bool) or isinstance(
        removed_share_pct, bool
    ):
        return None, None, None
    try:
        prot = float(protect_share_pct)  # type: ignore[arg-type]
        rem = float(removed_share_pct)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None, None, None
    if prot != prot or rem != rem:  # NaN
        return None, None, None
    louder = max(prot, rem)
    quieter = min(prot, rem)
    if quieter <= 0:
        return None, None, None
    return round(louder / quieter, 2), louder, quieter


def chart_bars_prune_bit(
    removed: object = 0,
    protected: object = 0,
    candidates: object = 0,
) -> tuple[str, bool]:
    """Speak last chart_bars age prune (display only).

    xang1234 #867/#868/#869 storage prune CLI / run retention adapted as
    Charts glance honesty after silent GC: ``bars prune · N removed`` and/or
    ``M protected`` so friends see what age prune did (and that empty-live
    stamps survived). When both sleeves spoke, also ``protect [hot|quiet] · N%``
    and ``removed [hot|quiet] · N%`` of candidates (count≠share +
    speak-both-sides). Quiet when both counts are 0/unrefusable;
    ``protected`` / protect-hot / removed-quiet warn. Bool counts refuse
    (never ``True→1 removed``). Not a gate.
    """
    rem = _chart_count(removed, 0)
    prot = _chart_count(protected, 0)
    if rem <= 0 and prot <= 0:
        return "", False
    parts = ["bars prune"]
    if rem > 0:
        parts.append(f"{rem} removed")
    if prot > 0:
        parts.append(f"{prot} protected")
    share_bit, share_warn, _, _ = chart_bars_prune_protect_share(
        rem, prot, candidates
    )
    if share_bit:
        parts.append(share_bit)
    rem_bit, rem_warn, _, _ = chart_bars_prune_removed_share(
        rem, prot, candidates
    )
    if rem_bit:
        parts.append(rem_bit)
    return " · ".join(parts), prot > 0 or share_warn or rem_warn


def write_chart_bars_prune_stamp(
    data_dir: Path | str,
    result: dict[str, int],
    *,
    ts: float | None = None,
) -> None:
    """Persist last prune counts under ``chart_bars/.last_prune`` (JSON)."""
    root = Path(data_dir) / "chart_bars"
    stamp = root / CHART_BARS_PRUNE_STAMP
    when = time.time() if ts is None else float(ts)
    payload = {
        "ts": when,
        "removed": int(result.get("removed") or 0),
        "protected": int(result.get("protected") or 0),
        "candidates": int(result.get("candidates") or 0),
    }
    try:
        root.mkdir(parents=True, exist_ok=True)
        stamp.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    except OSError:
        pass


def read_chart_bars_prune_stamp(
    data_dir: Path | str,
) -> dict[str, int]:
    """Last prune counts from stamp, or zeros when missing/legacy/malformed.

    Legacy stamps were a bare unix epoch line (no counts) — treat as quiet
    so an old throttle file cannot invent ``1 removed``.
    """
    empty = {"removed": 0, "protected": 0, "candidates": 0}
    stamp = Path(data_dir) / "chart_bars" / CHART_BARS_PRUNE_STAMP
    try:
        text = stamp.read_text(encoding="utf-8").strip()
    except OSError:
        return dict(empty)
    if not text:
        return dict(empty)
    try:
        doc = json.loads(text)
    except json.JSONDecodeError:
        return dict(empty)
    if not isinstance(doc, dict):
        return dict(empty)
    return {
        "removed": _chart_count(doc.get("removed"), 0),
        "protected": _chart_count(doc.get("protected"), 0),
        "candidates": _chart_count(doc.get("candidates"), 0),
    }


def attach_chart_bars_prune_to_glance(
    glance: dict[str, Any] | None,
    prune: dict[str, int] | None,
) -> dict[str, Any]:
    """Merge last bars-prune speak into ``price_bars_glance`` (display only).

    Appends ``bars prune · …`` after freshness / keep-prior meters so existing
    prefixes stay stable; prune-only (empty panels) still makes the glance
    ready. Protected empty-live counts / protect-hot share escalate tone to
    warn.
    """
    base: dict[str, Any] = dict(glance) if isinstance(glance, dict) else {}
    rem = _chart_count((prune or {}).get("removed"), 0) if prune else 0
    prot = _chart_count((prune or {}).get("protected"), 0) if prune else 0
    cand = _chart_count((prune or {}).get("candidates"), 0) if prune else 0
    bit, warn = chart_bars_prune_bit(rem, prot, cand)
    share_bit, share_warn, protect_pct, protect_sev = chart_bars_prune_protect_share(
        rem, prot, cand
    )
    rem_bit, rem_warn, rem_pct, rem_sev = chart_bars_prune_removed_share(
        rem, prot, cand
    )
    lean_bit, lean_warn = chart_bars_prune_protect_vs_removed_lean(
        protect_sev, rem_sev
    )
    delta_pp, delta_sev, lean_vs_delta, lean_vs_delta_warn = (
        chart_bars_prune_protect_vs_removed_delta(
            protect_pct, rem_pct, lean_bit=lean_bit
        )
    )
    delta_lead = chart_bars_prune_protect_vs_removed_delta_lead(
        delta_pp, delta_sev, lean_vs_delta=lean_vs_delta
    )
    delta_lead_size, delta_lead_louder, delta_lead_quieter = (
        chart_bars_prune_protect_vs_removed_delta_lead_size(
            protect_pct, rem_pct, delta_lead=delta_lead
        )
    )
    base["prune_bit"] = bit
    base["prune_warn"] = warn
    base["prune_removed"] = rem
    base["prune_protected"] = prot
    base["prune_candidates"] = cand
    base["prune_protect_share_bit"] = share_bit
    base["prune_protect_share_pct"] = protect_pct
    base["prune_protect_share_severity"] = protect_sev
    base["prune_protect_share_warn"] = share_warn
    base["prune_removed_share_bit"] = rem_bit
    base["prune_removed_share_pct"] = rem_pct
    base["prune_removed_share_severity"] = rem_sev
    base["prune_removed_share_warn"] = rem_warn
    base["prune_protect_vs_removed"] = lean_bit
    base["prune_protect_vs_removed_warn"] = lean_warn
    base["prune_protect_vs_removed_delta_pp"] = delta_pp
    base["prune_protect_vs_removed_delta_severity"] = delta_sev
    base["prune_protect_vs_removed_lean_vs_delta"] = lean_vs_delta
    base["prune_protect_vs_removed_lean_vs_delta_warn"] = lean_vs_delta_warn
    base["prune_protect_vs_removed_delta_lead"] = delta_lead
    base["prune_protect_vs_removed_delta_lead_size"] = delta_lead_size
    base["prune_protect_vs_removed_delta_lead_size_louder"] = delta_lead_louder
    base["prune_protect_vs_removed_delta_lead_size_quieter"] = (
        delta_lead_quieter
    )
    # Fold-only: absolute+share stay on the primary prune line.
    if lean_bit:
        fold_parts = [lean_bit]
        if delta_sev and delta_pp is not None:
            fold_parts.append(
                f"Δ {delta_sev} · {_chart_signed_pp_print(delta_pp)}pp"
            )
            if lean_vs_delta:
                fold_parts.append(f"lean vs Δ {lean_vs_delta}")
            if delta_lead:
                fold_parts.append(f"Δ lead · {delta_lead}")
            if delta_lead_size is not None:
                fold_parts.append(f"Δ lead size · {delta_lead_size:g}×")
            if (
                delta_lead_louder is not None
                and delta_lead_quieter is not None
                and delta_lead in {"protect", "removed"}
            ):
                d_other = "removed" if delta_lead == "protect" else "protect"
                fold_parts.append(
                    f"Δ lead size sides · {delta_lead} "
                    f"{_chart_share_print(delta_lead_louder)} · {d_other} "
                    f"{_chart_share_print(delta_lead_quieter)}"
                )
        elif lean_vs_delta:
            fold_parts.append(f"lean vs Δ {lean_vs_delta}")
        fold_lean = " · ".join(fold_parts)
        prior_lean = str(base.get("lean") or "").strip()
        joined_lean = (
            f"{prior_lean} · {fold_lean}" if prior_lean else fold_lean
        )
        fold_warn = (
            bool(base.get("lean_warn"))
            or lean_warn
            or lean_vs_delta_warn
        )
        base["lean"] = joined_lean
        base["lean_warn"] = fold_warn
        base["lean_meta"] = chart_price_bars_lean_meta(
            joined_lean, warn=fold_warn
        )
    if not bit:
        return base
    line = str(base.get("line") or base.get("bit_core") or base.get("bit") or "")
    bit_core = str(base.get("bit_core") or line)
    full_bit = str(base.get("bit") or bit_core)
    joined_line = f"{line} · {bit}" if line else bit
    joined_core = f"{bit_core} · {bit}" if bit_core else bit
    joined_full = f"{full_bit} · {bit}" if full_bit else bit
    tone = str(base.get("tone") or "flat")
    if (warn or lean_warn or lean_vs_delta_warn) and tone != "warn":
        tone = "warn"
    return {
        **base,
        "ready": True,
        "line": joined_line,
        "bit_core": joined_core,
        "bit": joined_full,
        "tone": tone,
    }


def maybe_cleanup_old_chart_bars(
    data_dir: Path | str,
    *,
    keep_days: object = DEFAULT_CHART_BARS_KEEP_DAYS,
    interval_sec: float = CHART_BARS_PRUNE_INTERVAL_SEC,
    now: float | None = None,
) -> dict[str, int] | None:
    """Throttle-apply chart_bars age prune (Charts payload hook).

    Writes ``chart_bars/.last_prune`` (JSON counts) after a real attempt so
    desk reloads do not seq-scan hundreds of cache files every request and
    Charts glance can speak the last GC. Returns the cleanup counts, or
    ``None`` when the interval is not due.
    """
    root = Path(data_dir) / "chart_bars"
    stamp = root / CHART_BARS_PRUNE_STAMP
    ts = time.time() if now is None else float(now)
    try:
        if stamp.is_file() and (ts - stamp.stat().st_mtime) < float(interval_sec):
            return None
    except OSError:
        pass
    result = cleanup_old_chart_bars(
        data_dir, keep_days=keep_days, dry_run=False, now=ts
    )
    write_chart_bars_prune_stamp(data_dir, result, ts=ts)
    return result


def chart_price_bars_vs_fresh(
    n_spoken: int,
    n_fresh: int,
    n_panels: int,
) -> tuple[str, int | None, float | None, str]:
    """Remaining fresh panels when spoken share already spoke (display only).

    Spoken% alone hid usable fresh peers (Screener junk vs ok / Yahoo
    claim-drop vs kept + portfolio AI speak-both-sides). Returns
    ``(bit, fresh_n, fresh_pct, severity)``. Zero spoken → silent.
    All-spoken → ``vs 0 fresh · thin · 0%``. ``strong`` ≥75% · ``thin``
    <50% · mid shows the percent only.
    """
    spoken = _chart_count(n_spoken)
    fresh = _chart_count(n_fresh)
    panels = _chart_count(n_panels)
    if spoken <= 0 or panels <= 0:
        return "", None, None, ""
    fresh = min(fresh, panels)
    fresh_pct = round(100.0 * fresh / panels, 1)
    if fresh_pct >= CHART_BARS_FRESH_SHARE_STRONG:
        severity = "strong"
        sev_bit = f"strong · {fresh_pct:g}%"
    elif fresh_pct < CHART_BARS_FRESH_SHARE_THIN:
        severity = "thin"
        sev_bit = f"thin · {fresh_pct:g}%"
    else:
        severity = ""
        sev_bit = f"{fresh_pct:g}%"
    return f"vs {fresh} fresh · {sev_bit}", fresh, fresh_pct, severity


def chart_price_bars_spoken_vs_fresh_lead(
    n_spoken: int,
    n_fresh: int,
) -> tuple[str, str, float | None]:
    """Strict lead among spoken vs fresh panel counts (display only).

    Absolute ``N bars aging|stale`` beside ``vs M fresh`` hid which slot
    owns the book (opportunity damaged vs ok lead / Yahoo claim-drop vs
    live + portfolio AI count≠share + xang1234 multi-meter). Both sides
    must be >0 and total ≥2; strict lead → ``lead spoken · N%`` /
    ``lead fresh · N%``; ties / sole-side → silent (use
    ``chart_price_bars_spoken_vs_fresh_sample_gap`` for ``spoken/fresh tied``).
    Share keeps one decimal so ``2/3`` cannot print whole ``67%``.
    """
    spoken = _chart_count(n_spoken)
    fresh = _chart_count(n_fresh)
    total = spoken + fresh
    if total < 2 or spoken <= 0 or fresh <= 0 or spoken == fresh:
        return "", "", None
    if spoken > fresh:
        name, n = "spoken", spoken
    else:
        name, n = "fresh", fresh
    share = _chart_share_pct(n, total)
    return f"lead {name} · {_chart_share_print(share)}", name, share


def chart_price_bars_spoken_vs_fresh_lead_size(
    n_spoken: int,
    n_fresh: int,
    *,
    lead_name: str = "",
) -> tuple[float | None, int | None, int | None]:
    """How many times louder owns quieter after spoken/fresh lead (display only).

    When ``lead_name`` already spoke (``spoken|fresh``) and both counts are
    >0, ``sf size · N×`` is louder÷quieter; zero quieter stays silent. Desk
    names sides ``spoken|fresh N · fresh|spoken M`` (louder first; anonymous
    louder/quieter dropped — Mode A / aging-stale named-sides parity). Prefixed
    ``sf`` so aging/stale ``lead size`` stays unambiguous on the same lean.
    Lead name/% ≠ magnitude (aging/stale lead size + portfolio AI count≠share).
    Returns ``(size, louder_n, quieter_n)`` or all-None.
    """
    if str(lead_name or "").strip().casefold() not in {"spoken", "fresh"}:
        return None, None, None
    spoken = _chart_count(n_spoken)
    fresh = _chart_count(n_fresh)
    quieter = min(spoken, fresh)
    louder = max(spoken, fresh)
    if quieter <= 0:
        return None, None, None
    return round(louder / quieter, 2), louder, quieter


def chart_price_bars_spoken_vs_fresh_lean(
    spoken_severity: str,
    fresh_severity: str,
) -> tuple[str, bool]:
    """Lean agreement of spoken vs fresh share bands (display only).

    Absolute ``vs N fresh · strong|thin`` + ownership lead + sf size hid
    whether the two *severity* bands agree (Mode A missing vs ready lean /
    Screener junk vs ok / short-refuse vs long + portfolio AI
    speak-both-sides + xang1234 severity). Align when ``hot|thin`` or
    ``quiet|strong``; clash when exactly one lean spoke or the pair
    disagrees. Adverse clash (spoken hot / fresh thin mismatch, or sole
    hot/thin) warns. Mid both silent. Lives under the Charts bars lean
    fold. Not a new entry gate.
    """
    spoken = str(spoken_severity or "").strip().casefold()
    fresh = str(fresh_severity or "").strip().casefold()
    spoken_lean = spoken in {"hot", "quiet"}
    fresh_lean = fresh in {"strong", "thin"}
    if spoken_lean and fresh_lean:
        matched = (spoken == "hot" and fresh == "thin") or (
            spoken == "quiet" and fresh == "strong"
        )
        if matched:
            return f"spoken vs fresh align · {spoken}|{fresh}", False
        return (
            f"spoken vs fresh clash · spoken {spoken} · fresh {fresh}",
            True,
        )
    if spoken_lean != fresh_lean:
        spoken_label = spoken if spoken_lean else (spoken or "ok")
        fresh_label = fresh if fresh_lean else (fresh or "ok")
        warn = spoken == "hot" or fresh == "thin"
        return (
            f"spoken vs fresh clash · spoken {spoken_label} · "
            f"fresh {fresh_label}",
            warn,
        )
    return "", False


def chart_price_bars_spoken_vs_fresh_delta(
    spoken_share_pct: float | int | None,
    fresh_share_pct: float | int | None,
    *,
    lean_bit: str = "",
    wide_pp: float = CHART_SPOKEN_VS_FRESH_DELTA_WIDE_PP,
    thin_pp: float = CHART_SPOKEN_VS_FRESH_DELTA_THIN_PP,
) -> tuple[float | None, str, str, bool]:
    """Share Δ after spoken vs fresh severity lean (display only).

    Lean alone hid how far ``spoken% − fresh%`` sits (Mode A missing vs
    ready / short-refuse vs long / Screener junk vs ok share Δ + portfolio
    AI count≠spread + xang1234 severity). Requires lean already spoke.
    Wide ≥``wide_pp`` · thin <``thin_pp`` · mid → ``lean vs Δ clash · lean
    · Δ mid`` (warn). Adverse ``align · hot|thin`` + Δ wide warns;
    ``quiet|strong`` stays calm. Refuse bool lean — ``str(True)`` cannot
    unlock Δ after lean never spoke (keep-prior / prune / desk lean refuse
    peers). Δ keeps one decimal so ``66.7 − 33.3`` cannot print whole
    ``+33pp``.

    Returns ``(delta_pp, delta_severity, lean_vs_delta, lean_vs_delta_warn)``.
    Not a new entry gate.
    """
    # Refuse bool lean — str(True)→"True" must not unlock Δ without a real lean.
    if isinstance(lean_bit, bool):
        return None, "", "", False
    if not str(lean_bit or "").strip():
        return None, "", "", False
    spoken = _chart_share(spoken_share_pct)
    fresh = _chart_share(fresh_share_pct)
    if spoken is None or fresh is None:
        return None, "", "", False
    raw = _chart_tenth_pp(spoken - fresh)
    abs_delta = abs(raw)
    delta_sev = ""
    if abs_delta >= wide_pp:
        delta_sev = "wide"
    elif abs_delta < thin_pp:
        delta_sev = "thin"
    if delta_sev:
        lean_vs_delta = f"align · {delta_sev}"
        lean_vs_delta_warn = delta_sev == "wide" and str(lean_bit).startswith(
            "spoken vs fresh align · hot|thin"
        )
        return raw, delta_sev, lean_vs_delta, lean_vs_delta_warn
    return raw, "", "clash · lean · Δ mid", True


def chart_price_bars_spoken_vs_fresh_delta_lead(
    delta_pp: float | int | None,
    delta_severity: str,
    *,
    lean_vs_delta: str = "",
) -> str:
    """Name which slot owns a spoken vs fresh Δ (display only).

    When lean vs Δ already spoke with a Δ (wide|thin) and ±pp ≠ 0,
    positive ``spoken% − fresh%`` → ``spoken``; negative → ``fresh``.
    Mid-Δ clash / 0pp stay silent. Signed pp alone hid which Charts
    sleeve owns the spread (Mode A missing vs ready / short-refuse vs
    long / Screener junk vs ok / opportunity damaged vs ok Δ lead +
    portfolio AI speak-both-sides + xang1234). Returns ``spoken|fresh``
    / ``\"\"``. Not a new entry gate.
    """
    if not str(lean_vs_delta or "").startswith("align ·"):
        return ""
    if str(delta_severity or "").strip().casefold() not in {"wide", "thin"}:
        return ""
    pp = _chart_delta_pp(delta_pp)
    if pp is None or pp == 0:
        return ""
    return "spoken" if pp > 0 else "fresh"


def chart_price_bars_spoken_vs_fresh_delta_lead_size(
    spoken_share_pct: float | int | None,
    fresh_share_pct: float | int | None,
    *,
    delta_lead: str = "",
) -> tuple[float | None, float | None, float | None]:
    """How many times louder owns quieter after spoken/fresh Δ lead.

    When ``delta_lead`` already spoke (``spoken|fresh``) and both shares
    are known, ``Δ lead size · N×`` is louder%÷quieter%; zero quieter
    stays silent. Desk names sides ``spoken|fresh N% · fresh|spoken M%``
    (louder first). Lead name ≠ magnitude (Mode A missing vs ready /
    short-refuse / Screener / opportunity Δ lead size + portfolio AI
    count≠share + xang1234). Returns ``(size, louder_pct, quieter_pct)``
    or ``(None, None, None)``. Display only; not a new entry gate.
    """
    if str(delta_lead or "").strip().casefold() not in {"spoken", "fresh"}:
        return None, None, None
    spoken = _chart_share(spoken_share_pct)
    fresh = _chart_share(fresh_share_pct)
    if spoken is None or fresh is None:
        return None, None, None
    louder = max(spoken, fresh)
    quieter = min(spoken, fresh)
    if quieter <= 0:
        return None, None, None
    return round(louder / quieter, 2), louder, quieter


def chart_price_bars_spoken_vs_fresh_sample_gap(
    n_spoken: int,
    n_fresh: int,
) -> str:
    """Speak ``spoken/fresh tied`` when both sides spoke with no strict lead.

    Prefixed so the bit stays distinct from ``aging/stale tied``. Lead /
    sole-side / zero stay silent. Display only.
    """
    spoken = _chart_count(n_spoken)
    fresh = _chart_count(n_fresh)
    if spoken <= 0 or fresh <= 0:
        return ""
    lead_bit, _name, _share = chart_price_bars_spoken_vs_fresh_lead(
        spoken, fresh
    )
    if lead_bit:
        return ""
    return "spoken/fresh tied"


def chart_last_bar_meta(
    points: list[dict[str, Any]],
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Last daily close age band for chart honesty (display only).

    Scan/Yahoo cache age ≠ whether the plotted close is a completed session.
    Missing/unparseable stamps stay silent.
    """
    empty: dict[str, Any] = {
        "last_bar": "",
        "bar_age_sec": None,
        "bar_freshness": "",
        "bar_age_label": "",
    }
    if not points:
        return empty
    ts = _parse_trade_ts(str(points[-1].get("t") or ""))
    if ts is None:
        return empty
    clock = now or datetime.now(timezone.utc)
    age = max(0.0, (clock - ts).total_seconds())
    if age < CHART_BAR_FRESH_HOURS * 3600:
        band = "fresh"
    elif age < CHART_BAR_AGING_HOURS * 3600:
        band = "aging"
    else:
        band = "stale"
    if age < 3600:
        label = f"{int(age // 60)}m ago"
    elif age < 36 * 3600:
        label = f"{int(age // 3600)}h ago"
    else:
        label = f"{int(age // 86400)}d ago"
    return {
        "last_bar": ts.strftime("%Y-%m-%d"),
        "bar_age_sec": int(age),
        "bar_freshness": band,
        "bar_age_label": label,
    }


def chart_price_bars_aging_stale_lead(
    n_aging: int,
    n_stale: int,
) -> tuple[str, str, float | None]:
    """Strict lead among aging vs stale spoken bars (display only).

    Absolute ``N aging · M stale`` hid which band owns the spoken set
    (Yahoo claim-drop dead/stale lead + portfolio AI count≠share +
    xang1234 multi-meter). Both sides must be >0 and total ≥2; strict lead
    → ``lead stale · N%`` / ``lead aging · N%``; ties / sole-side → silent
    (use ``chart_price_bars_aging_stale_sample_gap`` for ``aging/stale tied``).
    Share keeps one decimal so live ``9/13`` cannot print whole ``69%``.
    """
    aging = _chart_count(n_aging)
    stale = _chart_count(n_stale)
    total = aging + stale
    if total < 2 or aging <= 0 or stale <= 0 or aging == stale:
        return "", "", None
    if stale > aging:
        name, n = "stale", stale
    else:
        name, n = "aging", aging
    share = _chart_share_pct(n, total)
    return f"lead {name} · {_chart_share_print(share)}", name, share


def chart_price_bars_aging_stale_sample_gap(
    n_aging: int,
    n_stale: int,
) -> str:
    """Speak ``aging/stale tied`` when both bands spoke with no strict lead.

    Prefixed so the bit stays distinct from other glance ``tied`` chips.
    Lead / sole-side / zero stay silent. Display only.
    """
    aging = _chart_count(n_aging)
    stale = _chart_count(n_stale)
    if aging <= 0 or stale <= 0:
        return ""
    lead_bit, _name, _share = chart_price_bars_aging_stale_lead(aging, stale)
    if lead_bit:
        return ""
    return "aging/stale tied"


def chart_price_bars_aging_stale_lead_size(
    n_aging: int,
    n_stale: int,
    *,
    lead_name: str = "",
) -> tuple[float | None, int | None, int | None]:
    """How many times louder owns quieter after aging/stale lead (display only).

    When ``lead_name`` already spoke (``aging|stale``) and both counts are
    >0, ``lead size · N×`` is louder÷quieter; zero quieter stays silent.
    Desk names sides ``aging|stale N · stale|aging M`` (louder first;
    anonymous louder/quieter dropped — Mode A / Screener / opportunity
    named-sides parity). Lead name/% ≠ magnitude (opportunity / Screener
    Δ lead size + portfolio AI count≠share). Returns
    ``(size, louder_n, quieter_n)`` or all-None.
    """
    if str(lead_name or "").strip().casefold() not in {"aging", "stale"}:
        return None, None, None
    aging = _chart_count(n_aging)
    stale = _chart_count(n_stale)
    quieter = min(aging, stale)
    louder = max(aging, stale)
    if quieter <= 0:
        return None, None, None
    return round(louder / quieter, 2), louder, quieter


def chart_price_bars_aging_stale_share_bands(
    n_aging: int,
    n_stale: int,
    *,
    hot: float = CHART_BARS_SPOKEN_SHARE_HOT,
    quiet: float = CHART_BARS_SPOKEN_SHARE_QUIET,
) -> tuple[float | None, str, float | None, str]:
    """Per-band ownership of spoken aging|stale bars (display only).

    Absolute sides + lead + size hid whether aging vs stale *share* of
    spoken is extreme (postmortem skip-reason share bands / Screener junk
    share + portfolio AI count≠share + xang1234). Both sides must be >0;
    sole-side / zero → silent. Returns
    ``(aging_pct, aging_sev, stale_pct, stale_sev)`` with ``hot|quiet|\"\"``.
    Not a new entry gate.
    """
    aging = _chart_count(n_aging)
    stale = _chart_count(n_stale)
    total = aging + stale
    if total <= 0 or aging <= 0 or stale <= 0:
        return None, "", None, ""
    aging_pct = _chart_share_pct(aging, total)
    stale_pct = _chart_share_pct(stale, total)

    def _sev(pct: float) -> str:
        if pct >= hot:
            return "hot"
        if pct <= quiet:
            return "quiet"
        return ""

    return aging_pct, _sev(aging_pct), stale_pct, _sev(stale_pct)


def chart_price_bars_aging_stale_lean(
    aging_severity: str,
    stale_severity: str,
) -> tuple[str, bool]:
    """Lean agreement of aging vs stale spoken-share bands (display only).

    Absolute sides + ownership lead + lead size hid whether the two
    *severity* bands agree (postmortem skip-reason lean / Screener junk vs
    ok lean + portfolio AI speak-both-sides + xang1234 severity). Both
    sides use ``hot|quiet`` of spoken. Align when complementary
    ``hot|quiet`` / ``quiet|hot``; clash when exactly one lean spoke or
    both hot (e.g. 50/50). Adverse clash (any ``hot``) warns. Mid both
    silent. Lives under the Charts bars lean fold. Not a new entry gate.
    """
    a = str(aging_severity or "").strip().casefold()
    s = str(stale_severity or "").strip().casefold()
    a_lean = a in {"hot", "quiet"}
    s_lean = s in {"hot", "quiet"}
    if a_lean and s_lean:
        complementary = (a == "hot" and s == "quiet") or (
            a == "quiet" and s == "hot"
        )
        if complementary:
            return f"aging vs stale align · {a}|{s}", False
        return (
            f"aging vs stale clash · aging {a} · stale {s}",
            True,
        )
    if a_lean != s_lean:
        a_label = a if a_lean else (a or "ok")
        s_label = s if s_lean else (s or "ok")
        warn = a == "hot" or s == "hot"
        return (
            f"aging vs stale clash · aging {a_label} · stale {s_label}",
            warn,
        )
    return "", False


def chart_price_bars_aging_stale_delta(
    aging_share_pct: float | int | None,
    stale_share_pct: float | int | None,
    *,
    lean_bit: str = "",
    wide_pp: float = CHART_AGING_STALE_DELTA_WIDE_PP,
    thin_pp: float = CHART_AGING_STALE_DELTA_THIN_PP,
) -> tuple[float | None, str, str, bool]:
    """Share Δ after aging vs stale severity lean (display only).

    Lean alone hid how far ``aging% − stale%`` sits (spoken vs fresh /
    Mode A missing vs ready / Screener junk vs ok share Δ + portfolio AI
    count≠spread + xang1234 severity). Requires lean already spoke.
    Wide ≥``wide_pp`` · thin <``thin_pp`` · mid → ``clash · lean · Δ mid``
    (warn). Complementary ``align · hot|quiet`` / ``quiet|hot`` stay calm
    even when Δ is wide (no adverse hot|thin band pair on this sleeve).
    Desk bits use ``as Δ`` / ``as lean vs Δ`` so spoken/fresh ``Δ`` /
    ``lean vs Δ`` on the same Charts fold stay unambiguous. Refuse bool
    lean — ``str(True)`` cannot unlock Δ after lean never spoke
    (spoken↔fresh / keep-prior / prune / desk lean refuse peers).
    Δ keeps one decimal so ``69.2 − 30.8`` cannot print whole ``+38pp``.

    Returns ``(delta_pp, delta_severity, lean_vs_delta, lean_vs_delta_warn)``.
    Not a new entry gate.
    """
    # Refuse bool lean — str(True)→"True" must not unlock Δ without a real lean.
    if isinstance(lean_bit, bool):
        return None, "", "", False
    if not str(lean_bit or "").strip():
        return None, "", "", False
    aging = _chart_share(aging_share_pct)
    stale = _chart_share(stale_share_pct)
    if aging is None or stale is None:
        return None, "", "", False
    raw = _chart_tenth_pp(aging - stale)
    abs_delta = abs(raw)
    delta_sev = ""
    if abs_delta >= wide_pp:
        delta_sev = "wide"
    elif abs_delta < thin_pp:
        delta_sev = "thin"
    if delta_sev:
        # Complementary hot|quiet stays calm; mid-Δ clash is the only warn.
        return raw, delta_sev, f"align · {delta_sev}", False
    return raw, "", "clash · lean · Δ mid", True


def chart_price_bars_aging_stale_delta_lead(
    delta_pp: float | int | None,
    delta_severity: str,
    *,
    lean_vs_delta: str = "",
) -> str:
    """Name which slot owns an aging vs stale Δ (display only).

    When ``as lean vs Δ`` already spoke with a Δ (wide|thin) and ±pp ≠ 0,
    positive ``aging% − stale%`` → ``aging``; negative → ``stale``.
    Mid-Δ clash / 0pp stay silent. Desk bits use ``as Δ lead · aging|stale``
    so spoken/fresh ``Δ lead`` on the same Charts fold stays unambiguous.
    Signed pp alone hid which spoken-band sleeve owns the spread (spoken
    vs fresh / Mode A missing vs ready / Screener junk vs ok Δ lead +
    portfolio AI speak-both-sides + xang1234). Returns ``aging|stale`` /
    ``\"\"``. Not a new entry gate.
    """
    if not str(lean_vs_delta or "").startswith("align ·"):
        return ""
    if str(delta_severity or "").strip().casefold() not in {"wide", "thin"}:
        return ""
    pp = _chart_delta_pp(delta_pp)
    if pp is None or pp == 0:
        return ""
    return "aging" if pp > 0 else "stale"


def chart_price_bars_aging_stale_delta_lead_size(
    aging_share_pct: float | int | None,
    stale_share_pct: float | int | None,
    *,
    delta_lead: str = "",
) -> tuple[float | None, float | None, float | None]:
    """How many times louder owns quieter after aging/stale Δ lead.

    When ``delta_lead`` already spoke (``aging|stale``) and both shares
    are known, ``as Δ lead size · N×`` is louder%÷quieter%; zero quieter
    stays silent. Desk names sides ``aging|stale N% · stale|aging M%``
    (louder first; ``as`` prefix keeps spoken/fresh ``Δ lead size``
    unambiguous). Lead name ≠ magnitude (spoken vs fresh / Mode A /
    Screener / opportunity Δ lead size + portfolio AI count≠share +
    xang1234). Returns ``(size, louder_pct, quieter_pct)`` or
    ``(None, None, None)``. Display only; not a new entry gate.
    """
    if str(delta_lead or "").strip().casefold() not in {"aging", "stale"}:
        return None, None, None
    aging = _chart_share(aging_share_pct)
    stale = _chart_share(stale_share_pct)
    if aging is None or stale is None:
        return None, None, None
    louder = max(aging, stale)
    quieter = min(aging, stale)
    if quieter <= 0:
        return None, None, None
    return round(louder / quieter, 2), louder, quieter


def chart_price_bars_delta_lead_size_moods(
    spoken_fresh_size: float | int | None,
    aging_stale_size: float | int | None,
) -> tuple[str, bool]:
    """Spoken/fresh vs aging/stale Δ lead size mood (display only).

    When both ``Δ lead size · N×`` (spoken|fresh) and ``as Δ lead size ·
    M×`` (aging|stale) already spoke: same → ``align · both N×``;
    crossed → ``clash · spoken/fresh N× · aging/stale M×``. Missing
    either silent. Dual fat (≥2×) + clash warn; equal thin calm. Side-
    by-side magnitudes alone hid whether ownership spreads agree
    (Mode A race vs mix / soft-allow short / Screener junk/unique /
    Window A fill vs close Δ lead size moods + portfolio AI count≠share
    + xang1234). Prefixed ``Δ size moods`` in the lean fold so ``Δ size``
    + ``as Δ size`` stay distinct. Not a new entry gate.
    """
    sf_f = _chart_share(spoken_fresh_size)
    as_f = _chart_share(aging_stale_size)
    if sf_f is None or as_f is None:
        return "", False
    sf_s = f"{sf_f:g}"
    as_s = f"{as_f:g}"
    if abs(sf_f - as_f) < 1e-9:
        return f"align · both {sf_s}×", sf_f >= 2.0
    return (
        f"clash · spoken/fresh {sf_s}× · aging/stale {as_s}×",
        True,
    )


# Quiet price-bars lean chip names spoken stages (Screener / pin lean inventory).
# Longer prefixes first so ``sf size sides`` ≠ ``sf size`` / ``Δ lead size sides``
# ≠ ``Δ lead size`` ≠ ``Δ lead`` / ``Δ size moods`` ≠ ``Δ`` /
# ``lead size sides`` ≠ ``lead size`` / ``as lean vs Δ`` ≠ ``aging vs stale`` /
# ``as Δ lead size sides`` ≠ ``as Δ lead size`` ≠ ``as Δ lead`` ≠ ``as Δ`` /
# ``aging vs stale`` ≠ ``aging/stale tied``.
_PRICE_BARS_LEAN_NAME_CAP = 4
_PRICE_BARS_LEAN_STAGE_RES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"^protect vs removed align\b"), "prune lean"),
    (re.compile(r"^protect vs removed clash\b"), "prune lean"),
    (re.compile(r"^keep vs book align\b"), "keep/book"),
    (re.compile(r"^keep vs book clash\b"), "keep/book"),
    (re.compile(r"^kb lean vs Δ\b"), "kb lean/Δ"),
    # ``kb Δ lead size sides`` / ``kb Δ lead size`` before ``kb Δ lead``
    # before ``kb Δ`` so magnitude ≠ ownership ≠ bare share Δ.
    (re.compile(r"^kb Δ lead size sides\b"), "kb Δ sides"),
    (re.compile(r"^kb Δ lead size\b"), "kb Δ size"),
    (re.compile(r"^kb Δ lead\b"), "kb Δ lead"),
    (re.compile(r"^kb Δ\b"), "kb Δ"),
    (re.compile(r"^vs \d+ fresh\b"), "vs fresh"),
    (re.compile(r"^spoken/fresh tied\b"), "sf tied"),
    (re.compile(r"^sf size sides\b"), "sf sides"),
    (re.compile(r"^sf size\b"), "sf size"),
    (re.compile(r"^spoken vs fresh align\b"), "sf lean"),
    (re.compile(r"^spoken vs fresh clash\b"), "sf lean"),
    (re.compile(r"^lean vs Δ\b"), "lean"),
    (re.compile(r"^Δ lead size sides\b"), "Δ sides"),
    (re.compile(r"^Δ lead size\b"), "Δ size"),
    (re.compile(r"^Δ lead\b"), "Δ lead"),
    (re.compile(r"^Δ size moods\b"), "Δ size moods"),
    (re.compile(r"^Δ (?:wide|thin)\b"), "Δ"),
    (re.compile(r"^lead spoken\b"), "spoken"),
    (re.compile(r"^lead fresh\b"), "fresh lead"),
    (re.compile(r"^as lean vs Δ\b"), "as lean/Δ"),
    (re.compile(r"^as Δ lead size sides\b"), "as Δ sides"),
    (re.compile(r"^as Δ lead size\b"), "as Δ size"),
    (re.compile(r"^as Δ lead\b"), "as Δ lead"),
    (re.compile(r"^as Δ\b"), "as Δ"),
    (re.compile(r"^aging vs stale align\b"), "as lean"),
    (re.compile(r"^aging vs stale clash\b"), "as lean"),
    (re.compile(r"^aging/stale tied\b"), "as tied"),
    (re.compile(r"^lead size sides\b"), "sides"),
    (re.compile(r"^lead size\b"), "size"),
    (re.compile(r"^lead stale\b"), "stale"),
    (re.compile(r"^lead aging\b"), "aging"),
)


def chart_price_bars_lean_meta(lean: str, *, warn: bool = False) -> str:
    """Summary chip for Charts price-bars lean fold (display only).

    Quiet names stages that spoke (``quiet · N folds · vs fresh · spoken ·
    size``) so bare ``quiet`` does not claim lead/size when those bits are
    absent — Screener weight / opportunity pin lean meta + MonsterDeveloper
    fold inventory after ownership cascade hid the ladder. Warned folds speak
    ``warn`` and append the clipped stages. Not a gate.
    """
    from stock_checker.yahoo_universe_discovery import _quiet_inventory_chip

    text = str(lean or "").strip()
    if not text:
        return "quiet"
    if warn:
        stage_tail = _quiet_inventory_chip(
            text,
            _PRICE_BARS_LEAN_STAGE_RES,
            cap=_PRICE_BARS_LEAN_NAME_CAP,
            quiet=False,
        )
        if stage_tail:
            return f"warn · {stage_tail}"
        return "warn"
    return _quiet_inventory_chip(
        text, _PRICE_BARS_LEAN_STAGE_RES, cap=_PRICE_BARS_LEAN_NAME_CAP
    )


def chart_price_bars_glance(
    panels: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """Book-level last-bar aging|stale after per-legend bits (display only).

    Absolute ``N bars stale`` alone hid one hung panel vs most of the relative
    book — speak ownership share (portfolio AI count≠share + xang1234 multi-meter).
    When spoken share already spoke, also speak ``vs N fresh · [strong|thin] ·
    P%`` so spoken% ≠ silent empty fresh peers (Screener junk vs ok / Yahoo
    claim-drop vs kept). When vs-fresh already spoke and both spoken + fresh
    counts are >0, also speak ``lead spoken|fresh · N%`` or
    ``spoken/fresh tied`` so absolute sides ≠ silent book ownership.
    Spoken/fresh lead keeps one decimal so ``2/3`` cannot print whole
    ``67%``. After a strict spoken/fresh lead, also speak ``sf size · N×``
    + named
    ``sf size sides · spoken|fresh N · fresh|spoken M`` (louder first; ``sf``
    prefix keeps aging/stale ``lead size`` unambiguous) so name/% ≠ magnitude.
    When spoken + fresh share severity bands already spoke, also speak
    ``spoken vs fresh align · hot|thin`` / ``quiet|strong`` or clash so
    sides/lead/size alone do not hide severity agreement (Mode A / Screener
    / short-refuse lean parity). When lean already spoke, also speak
    ``Δ wide|thin · ±Npp`` + ``lean vs Δ align · wide|thin`` /
    ``clash · lean · Δ mid`` so lean alone does not hide spoken%−fresh%
    spread (Mode A / short-refuse share Δ). Spoken/fresh Δ keeps one
    decimal so ``66.7 − 33.3`` cannot print whole ``+33pp``. When lean vs Δ
    already spoke with a non-zero wide|thin Δ, also speak
    ``Δ lead · spoken|fresh`` so
    signed ±pp alone does not hide which Charts sleeve owns the spread
    (Mode A / short-refuse / Screener / opportunity Δ lead). When Δ lead
    already spoke and quieter% > 0, also speak ``Δ lead size · N×`` +
    named ``Δ lead size sides · spoken|fresh N% · fresh|spoken M%``
    (louder first) so lead name alone does not hide magnitude (Mode A /
    short-refuse / Screener / opportunity Δ lead size). When both aging
    and stale spoke, also speak ``lead stale|aging · N%`` or
    ``aging/stale tied`` so absolute sides ≠ silent ownership. After a
    strict aging/stale lead, also speak ``lead size · N×`` + named
    ``lead size sides · aging|stale N · stale|aging M`` (louder first) so
    name/% ≠ magnitude and anonymous louder/quieter does not hide which
    spoken-band sleeve owns quieter. When aging + stale share severity
    bands already spoke, also speak ``aging vs stale align · hot|quiet``
    / clash so sides/lead/size alone do not hide severity agreement
    (postmortem skip-reason lean / Screener junk vs ok + portfolio AI
    speak-both-sides + xang1234). When aging vs stale lean already spoke,
    also speak ``as Δ wide|thin · ±Npp`` + ``as lean vs Δ align · wide|thin``
    / ``clash · lean · Δ mid`` so lean alone does not hide aging%−stale%
    spread (``as`` prefix keeps spoken/fresh ``Δ`` unambiguous on the same
    fold — Mode A / spoken vs fresh share Δ parity). When as lean vs Δ
    already spoke with a non-zero wide|thin Δ, also speak
    ``as Δ lead · aging|stale`` so signed ±pp alone does not hide which
    spoken-band sleeve owns the spread.     When as Δ lead already spoke and
    quieter% > 0, also speak ``as Δ lead size · N×`` + named
    ``as Δ lead size sides · aging|stale N% · stale|aging M%`` (louder
    first; ``as`` prefix keeps spoken/fresh ``Δ lead size`` unambiguous)
    so lead name alone does not hide magnitude (spoken vs fresh / Mode A /
    Screener / opportunity Δ lead size). When both spoken/fresh + aging/
    stale Δ lead sizes already spoke, also speak ``Δ size moods align ·
    both N×`` / ``clash · spoken/fresh N× · aging/stale M×`` so matching
    Δ lead polarity cannot hide 3× vs 2× ownership spreads across the two
    Charts meters (Mode A race vs mix / soft-allow short / Screener /
    Window A fill vs close Δ lead size moods + portfolio AI count≠share
    + xang1234). Ownership/lead cascade sits in ``lean`` under a Charts
    fold (MonsterDeveloper weight/sleeve lean parity — share alone hid
    vs-fresh / lead / size); ``lean_meta`` names spoken stages. Full
    ``bit`` stays joined for tests. Zero spoken stays silent. Not a
    scoring veto / not a new entry gate.
    """
    empty: dict[str, Any] = {
        "ready": False,
        "bit": "",
        "bit_core": "",
        "line": "",
        "lean": "",
        "lean_warn": False,
        "lean_meta": "quiet",
        "tone": "flat",
        "n_panels": 0,
        "n_fresh": 0,
        "n_aging": 0,
        "n_stale": 0,
        "n_spoken": 0,
        "spoken_share_pct": None,
        "spoken_share_severity": "",
        "vs_fresh": "",
        "vs_fresh_n": None,
        "vs_fresh_share_pct": None,
        "vs_fresh_severity": "",
        "spoken_vs_fresh_lead": "",
        "spoken_vs_fresh_lead_name": "",
        "spoken_vs_fresh_lead_share_pct": None,
        "spoken_vs_fresh_sample_gap": "",
        "spoken_vs_fresh_lead_size": None,
        "spoken_vs_fresh_lead_size_louder": None,
        "spoken_vs_fresh_lead_size_quieter": None,
        "spoken_vs_fresh_lean": "",
        "spoken_vs_fresh_lean_warn": False,
        "spoken_vs_fresh_delta_pp": None,
        "spoken_vs_fresh_delta_severity": "",
        "spoken_vs_fresh_lean_vs_delta": "",
        "spoken_vs_fresh_lean_vs_delta_warn": False,
        "spoken_vs_fresh_delta_lead": "",
        "spoken_vs_fresh_delta_lead_size": None,
        "spoken_vs_fresh_delta_lead_size_louder": None,
        "spoken_vs_fresh_delta_lead_size_quieter": None,
        "aging_stale_lead": "",
        "aging_stale_lead_name": "",
        "aging_stale_lead_share_pct": None,
        "aging_stale_sample_gap": "",
        "aging_stale_lead_size": None,
        "aging_stale_lead_size_louder": None,
        "aging_stale_lead_size_quieter": None,
        "aging_share_pct": None,
        "aging_share_severity": "",
        "stale_share_pct": None,
        "stale_share_severity": "",
        "aging_stale_lean": "",
        "aging_stale_lean_warn": False,
        "aging_stale_delta_pp": None,
        "aging_stale_delta_severity": "",
        "aging_stale_lean_vs_delta": "",
        "aging_stale_lean_vs_delta_warn": False,
        "aging_stale_delta_lead": "",
        "aging_stale_delta_lead_size": None,
        "aging_stale_delta_lead_size_louder": None,
        "aging_stale_delta_lead_size_quieter": None,
        "delta_lead_size_moods": "",
        "delta_lead_size_moods_warn": False,
        "keep_prior_bit": "",
        "keep_prior_n": 0,
        "keep_prior_severity": "",
        "keep_prior_warn": False,
        "keep_prior_market": "",
        "keep_prior_market_pct": None,
        "keep_prior_venue": "",
        "keep_prior_venue_pct": None,
        "keep_prior_book_pct": None,
        "keep_prior_book_severity": "",
        "keep_prior_book_warn": False,
        "keep_prior_vs_book": "",
        "keep_prior_vs_book_warn": False,
        "keep_prior_vs_book_delta_pp": None,
        "keep_prior_vs_book_delta_severity": "",
        "keep_prior_vs_book_lean_vs_delta": "",
        "keep_prior_vs_book_lean_vs_delta_warn": False,
        "keep_prior_vs_book_delta_lead": "",
        "keep_prior_vs_book_delta_lead_size": None,
        "keep_prior_vs_book_delta_lead_size_louder": None,
        "keep_prior_vs_book_delta_lead_size_quieter": None,
    }
    if not isinstance(panels, list) or not panels:
        return empty
    n_fresh = n_aging = n_stale = n_keep = n_total = 0
    for p in panels:
        if not isinstance(p, dict):
            continue
        n_total += 1
        if p.get("empty_live_kept"):
            n_keep += 1
        band = str(p.get("bar_freshness") or "")
        if band == "fresh":
            n_fresh += 1
        elif band == "aging":
            n_aging += 1
        elif band == "stale":
            n_stale += 1
    n_panels = n_fresh + n_aging + n_stale
    n_spoken = n_aging + n_stale
    keep_bit = chart_keep_prior_bit(n_keep)
    keep_sev = chart_keep_prior_severity(n_keep) if n_keep else ""
    # xang1234 #860/#862: name stock|crypto of kept panels before of-book
    # share so absolute N cannot hide a sole-crypto preserve as equity bars;
    # blank-symbol stamped panels speak market unknown (no silent unlabeled
    # equity day). Venue mix: stock|crypto alone hid sole-Xetra as US bars.
    mix_sfx, mix_kind, mix_pct = chart_keep_prior_market_mix(panels)
    venue_sfx, venue_kind, venue_pct = chart_keep_prior_venue_mix(panels)
    if keep_bit and mix_sfx:
        keep_bit = f"{keep_bit}{mix_sfx}"
    if keep_bit and venue_sfx:
        keep_bit = f"{keep_bit}{venue_sfx}"
    book_speak, book_pct, book_sev, book_warn = chart_keep_prior_book_share(
        n_keep, n_total
    )
    if keep_bit and book_speak:
        keep_bit = f"{keep_bit} · {book_speak}"
    vs_book_lean, vs_book_warn = chart_keep_prior_vs_book_lean(
        keep_sev, book_sev
    )
    (
        vs_book_delta_pp,
        vs_book_delta_sev,
        vs_book_lean_vs_delta,
        vs_book_lean_vs_delta_warn,
    ) = chart_keep_prior_vs_book_delta(
        book_pct, lean_bit=vs_book_lean
    )
    vs_book_delta_lead = (
        chart_keep_prior_vs_book_delta_lead(
            vs_book_delta_pp,
            vs_book_delta_sev,
            lean_vs_delta=vs_book_lean_vs_delta,
        )
        if vs_book_lean_vs_delta
        else ""
    )
    vs_book_d_size, vs_book_d_louder, vs_book_d_quieter = (
        chart_keep_prior_vs_book_delta_lead_size(
            book_pct, delta_lead=vs_book_delta_lead
        )
        if vs_book_delta_lead
        else (None, None, None)
    )
    keep_warn = (
        keep_sev in {"cold", "thin"}
        or book_warn
        or vs_book_warn
        or vs_book_lean_vs_delta_warn
    )
    if n_panels <= 0 or n_spoken <= 0:
        # Empty-live keep-prior still speaks when all last-bars look fresh
        # (preserve stamp ≠ bar-age band — breadth/regime peer).
        # Keep vs book lean + share Δ + Δ lead + Δ lead size sit under
        # bars-lean fold (line/bit_core keep absolute ok·N + of book; full
        # ``bit`` joins lean for tests).
        if keep_bit:
            lean_parts: list[str] = []
            if vs_book_lean:
                lean_parts.append(vs_book_lean)
                if vs_book_delta_sev and vs_book_delta_pp is not None:
                    # ``kb Δ`` — Charts spoken/fresh already owns bare ``Δ``.
                    lean_parts.append(
                        f"kb Δ {vs_book_delta_sev} · "
                        f"{_chart_signed_pp_print(vs_book_delta_pp)}pp"
                    )
                if vs_book_lean_vs_delta:
                    lean_parts.append(
                        f"kb lean vs Δ {vs_book_lean_vs_delta}"
                    )
                if vs_book_delta_lead:
                    lean_parts.append(f"kb Δ lead · {vs_book_delta_lead}")
                if (
                    vs_book_d_size is not None
                    and vs_book_d_louder is not None
                    and vs_book_d_quieter is not None
                    and vs_book_delta_lead
                ):
                    kb_other = (
                        "rest" if vs_book_delta_lead == "keep" else "keep"
                    )
                    lean_parts.append(
                        f"kb Δ lead size · {vs_book_d_size:g}×"
                    )
                    lean_parts.append(
                        f"kb Δ lead size sides · {vs_book_delta_lead} "
                        f"{_chart_share_print(vs_book_d_louder)} · {kb_other} "
                        f"{_chart_share_print(vs_book_d_quieter)}"
                    )
            lean = " · ".join(lean_parts)
            lean_warn = vs_book_warn or vs_book_lean_vs_delta_warn
            bit = f"{keep_bit} · {lean}" if lean else keep_bit
            return {
                **empty,
                "ready": True,
                "bit": bit,
                "bit_core": keep_bit,
                "line": keep_bit,
                "lean": lean,
                "lean_warn": lean_warn,
                "lean_meta": chart_price_bars_lean_meta(
                    lean, warn=lean_warn
                ),
                "tone": "warn" if keep_warn else "ok",
                "n_panels": n_panels,
                "n_fresh": n_fresh,
                "keep_prior_bit": keep_bit,
                "keep_prior_n": n_keep,
                "keep_prior_severity": keep_sev,
                "keep_prior_warn": keep_warn,
                "keep_prior_market": mix_kind if keep_bit else "",
                "keep_prior_market_pct": mix_pct if keep_bit else None,
                "keep_prior_venue": venue_kind if keep_bit else "",
                "keep_prior_venue_pct": venue_pct if keep_bit else None,
                "keep_prior_book_pct": book_pct,
                "keep_prior_book_severity": book_sev,
                "keep_prior_book_warn": book_warn,
                "keep_prior_vs_book": vs_book_lean,
                "keep_prior_vs_book_warn": vs_book_warn,
                "keep_prior_vs_book_delta_pp": vs_book_delta_pp,
                "keep_prior_vs_book_delta_severity": vs_book_delta_sev,
                "keep_prior_vs_book_lean_vs_delta": vs_book_lean_vs_delta,
                "keep_prior_vs_book_lean_vs_delta_warn": (
                    vs_book_lean_vs_delta_warn
                ),
                "keep_prior_vs_book_delta_lead": vs_book_delta_lead,
                "keep_prior_vs_book_delta_lead_size": vs_book_d_size,
                "keep_prior_vs_book_delta_lead_size_louder": vs_book_d_louder,
                "keep_prior_vs_book_delta_lead_size_quieter": (
                    vs_book_d_quieter
                ),
            }
        return {**empty, "n_panels": n_panels, "n_fresh": n_fresh}
    if n_aging and n_stale:
        count_bit = f"{n_aging} aging · {n_stale} stale"
    elif n_stale:
        count_bit = f"{n_stale} bars stale"
    else:
        count_bit = f"{n_aging} bars aging"
    if keep_bit:
        count_bit = f"{keep_bit} · {count_bit}"
    spoken_share_pct = round(100.0 * n_spoken / n_panels, 1)
    if spoken_share_pct >= CHART_BARS_SPOKEN_SHARE_HOT:
        spoken_share_severity = "hot"
        share_bit = f"hot · {spoken_share_pct:g}%"
    elif spoken_share_pct <= CHART_BARS_SPOKEN_SHARE_QUIET:
        spoken_share_severity = "quiet"
        share_bit = f"quiet · {spoken_share_pct:g}%"
    else:
        spoken_share_severity = ""
        share_bit = f"{spoken_share_pct:g}%"
    vs_fresh_bit, vs_fresh_n, vs_fresh_pct, vs_fresh_sev = (
        chart_price_bars_vs_fresh(n_spoken, n_fresh, n_panels)
    )
    sf_lead_bit, sf_lead_name, sf_lead_share = (
        chart_price_bars_spoken_vs_fresh_lead(n_spoken, n_fresh)
        if vs_fresh_bit
        else ("", "", None)
    )
    sf_sample_gap = (
        chart_price_bars_spoken_vs_fresh_sample_gap(n_spoken, n_fresh)
        if vs_fresh_bit
        else ""
    )
    sf_size, sf_louder_n, sf_quieter_n = (
        chart_price_bars_spoken_vs_fresh_lead_size(
            n_spoken, n_fresh, lead_name=sf_lead_name
        )
        if sf_lead_bit
        else (None, None, None)
    )
    sf_lean_bit, sf_lean_warn = chart_price_bars_spoken_vs_fresh_lean(
        spoken_share_severity, vs_fresh_sev
    )
    (
        sf_delta_pp,
        sf_delta_sev,
        sf_lean_vs_delta,
        sf_lean_vs_delta_warn,
    ) = (
        chart_price_bars_spoken_vs_fresh_delta(
            spoken_share_pct,
            vs_fresh_pct,
            lean_bit=sf_lean_bit,
        )
        if sf_lean_bit
        else (None, "", "", False)
    )
    sf_delta_lead = (
        chart_price_bars_spoken_vs_fresh_delta_lead(
            sf_delta_pp,
            sf_delta_sev,
            lean_vs_delta=sf_lean_vs_delta,
        )
        if sf_lean_vs_delta
        else ""
    )
    sf_d_size, sf_d_louder, sf_d_quieter = (
        chart_price_bars_spoken_vs_fresh_delta_lead_size(
            spoken_share_pct,
            vs_fresh_pct,
            delta_lead=sf_delta_lead,
        )
        if sf_delta_lead
        else (None, None, None)
    )
    lead_bit, lead_name, lead_share = chart_price_bars_aging_stale_lead(
        n_aging, n_stale
    )
    sample_gap = chart_price_bars_aging_stale_sample_gap(n_aging, n_stale)
    size, louder_n, quieter_n = chart_price_bars_aging_stale_lead_size(
        n_aging, n_stale, lead_name=lead_name
    )
    (
        aging_share_pct,
        aging_share_sev,
        stale_share_pct,
        stale_share_sev,
    ) = chart_price_bars_aging_stale_share_bands(n_aging, n_stale)
    as_lean_bit, as_lean_warn = chart_price_bars_aging_stale_lean(
        aging_share_sev, stale_share_sev
    )
    (
        as_delta_pp,
        as_delta_sev,
        as_lean_vs_delta,
        as_lean_vs_delta_warn,
    ) = chart_price_bars_aging_stale_delta(
        aging_share_pct,
        stale_share_pct,
        lean_bit=as_lean_bit,
    )
    as_delta_lead = (
        chart_price_bars_aging_stale_delta_lead(
            as_delta_pp,
            as_delta_sev,
            lean_vs_delta=as_lean_vs_delta,
        )
        if as_lean_vs_delta
        else ""
    )
    as_d_size, as_d_louder, as_d_quieter = (
        chart_price_bars_aging_stale_delta_lead_size(
            aging_share_pct,
            stale_share_pct,
            delta_lead=as_delta_lead,
        )
        if as_delta_lead
        else (None, None, None)
    )
    size_moods, size_moods_warn = chart_price_bars_delta_lead_size_moods(
        sf_d_size, as_d_size
    )
    own_bit = lead_bit or sample_gap
    sf_own = sf_lead_bit or sf_sample_gap
    bit_core = f"{count_bit} · {share_bit}"
    lean_parts: list[str] = []
    # Keep vs book lean + share Δ before spoken/fresh cascade so absolute
    # ok·N + of book thin|fat cannot hide count↔share disagreement or how
    # far keep%−rest% sits (Yahoo keep↔book peer).
    if vs_book_lean:
        lean_parts.append(vs_book_lean)
        if vs_book_delta_sev and vs_book_delta_pp is not None:
            # ``kb Δ`` — spoken/fresh bare ``Δ`` / aging ``as Δ`` already
            # own those prefixes on this fold.
            lean_parts.append(
                f"kb Δ {vs_book_delta_sev} · "
                f"{_chart_signed_pp_print(vs_book_delta_pp)}pp"
            )
        if vs_book_lean_vs_delta:
            lean_parts.append(f"kb lean vs Δ {vs_book_lean_vs_delta}")
        if vs_book_delta_lead:
            lean_parts.append(f"kb Δ lead · {vs_book_delta_lead}")
        if (
            vs_book_d_size is not None
            and vs_book_d_louder is not None
            and vs_book_d_quieter is not None
            and vs_book_delta_lead
        ):
            kb_other = "rest" if vs_book_delta_lead == "keep" else "keep"
            lean_parts.append(f"kb Δ lead size · {vs_book_d_size:g}×")
            lean_parts.append(
                f"kb Δ lead size sides · {vs_book_delta_lead} "
                f"{_chart_share_print(vs_book_d_louder)} · {kb_other} "
                f"{_chart_share_print(vs_book_d_quieter)}"
            )
    if vs_fresh_bit:
        lean_parts.append(vs_fresh_bit)
    if sf_own:
        lean_parts.append(sf_own)
    if (
        sf_size is not None
        and sf_louder_n is not None
        and sf_quieter_n is not None
        and sf_lead_name
    ):
        sf_other = "fresh" if sf_lead_name == "spoken" else "spoken"
        lean_parts.append(f"sf size · {sf_size:g}×")
        lean_parts.append(
            f"sf size sides · {sf_lead_name} {sf_louder_n} · "
            f"{sf_other} {sf_quieter_n}"
        )
    if sf_lean_bit:
        lean_parts.append(sf_lean_bit)
    if sf_delta_sev and sf_delta_pp is not None:
        lean_parts.append(
            f"Δ {sf_delta_sev} · {_chart_signed_pp_print(sf_delta_pp)}pp"
        )
    if sf_lean_vs_delta:
        lean_parts.append(f"lean vs Δ {sf_lean_vs_delta}")
    if sf_delta_lead:
        lean_parts.append(f"Δ lead · {sf_delta_lead}")
    if (
        sf_d_size is not None
        and sf_d_louder is not None
        and sf_d_quieter is not None
        and sf_delta_lead
    ):
        sf_d_other = "fresh" if sf_delta_lead == "spoken" else "spoken"
        lean_parts.append(f"Δ lead size · {sf_d_size:g}×")
        lean_parts.append(
            f"Δ lead size sides · {sf_delta_lead} {sf_d_louder:g}% · "
            f"{sf_d_other} {sf_d_quieter:g}%"
        )
    if own_bit:
        lean_parts.append(own_bit)
    if size is not None and louder_n is not None and quieter_n is not None:
        other = "stale" if lead_name == "aging" else "aging"
        lean_parts.append(f"lead size · {size:g}×")
        lean_parts.append(
            f"lead size sides · {lead_name} {louder_n} · {other} {quieter_n}"
        )
    if as_lean_bit:
        lean_parts.append(as_lean_bit)
    if as_delta_sev and as_delta_pp is not None:
        lean_parts.append(
            f"as Δ {as_delta_sev} · {_chart_signed_pp_print(as_delta_pp)}pp"
        )
    if as_lean_vs_delta:
        lean_parts.append(f"as lean vs Δ {as_lean_vs_delta}")
    if as_delta_lead:
        lean_parts.append(f"as Δ lead · {as_delta_lead}")
    if (
        as_d_size is not None
        and as_d_louder is not None
        and as_d_quieter is not None
        and as_delta_lead
    ):
        as_d_other = "stale" if as_delta_lead == "aging" else "aging"
        lean_parts.append(f"as Δ lead size · {as_d_size:g}×")
        lean_parts.append(
            f"as Δ lead size sides · {as_delta_lead} "
            f"{_chart_share_print(as_d_louder)} · "
            f"{as_d_other} {_chart_share_print(as_d_quieter)}"
        )
    if size_moods:
        lean_parts.append(f"Δ size moods {size_moods}")
    lean = " · ".join(lean_parts)
    bit = f"{bit_core} · {lean}" if lean else bit_core
    tone = "flat"
    if n_stale or spoken_share_severity == "hot" or keep_warn:
        tone = "warn"
    elif n_aging:
        tone = "aging"
    # Thin fresh remainder escalates warn when share was already hot/aging.
    if vs_fresh_sev == "thin" and tone == "flat":
        tone = "aging"
    if sf_lean_warn and tone == "flat":
        tone = "aging"
    if sf_lean_vs_delta_warn and tone == "flat":
        tone = "aging"
    if as_lean_warn and tone == "flat":
        tone = "aging"
    if as_lean_vs_delta_warn and tone == "flat":
        tone = "aging"
    if vs_book_lean_vs_delta_warn and tone == "flat":
        tone = "aging"
    if size_moods_warn and tone == "flat":
        tone = "aging"
    lean_warn = (
        tone == "warn"
        or sf_lean_warn
        or sf_lean_vs_delta_warn
        or as_lean_warn
        or as_lean_vs_delta_warn
        or size_moods_warn
        or keep_warn
        or vs_book_warn
        or vs_book_lean_vs_delta_warn
    )
    return {
        "ready": True,
        "bit": bit,
        "bit_core": bit_core,
        "line": bit_core,
        "lean": lean,
        "lean_warn": lean_warn,
        "lean_meta": chart_price_bars_lean_meta(lean, warn=lean_warn),
        "tone": tone,
        "n_panels": n_panels,
        "n_fresh": n_fresh,
        "n_aging": n_aging,
        "n_stale": n_stale,
        "n_spoken": n_spoken,
        "spoken_share_pct": spoken_share_pct,
        "spoken_share_severity": spoken_share_severity,
        "vs_fresh": vs_fresh_bit,
        "vs_fresh_n": vs_fresh_n,
        "vs_fresh_share_pct": vs_fresh_pct,
        "vs_fresh_severity": vs_fresh_sev,
        "spoken_vs_fresh_lead": sf_lead_bit,
        "spoken_vs_fresh_lead_name": sf_lead_name,
        "spoken_vs_fresh_lead_share_pct": sf_lead_share,
        "spoken_vs_fresh_sample_gap": sf_sample_gap,
        "spoken_vs_fresh_lead_size": sf_size,
        "spoken_vs_fresh_lead_size_louder": sf_louder_n,
        "spoken_vs_fresh_lead_size_quieter": sf_quieter_n,
        "spoken_vs_fresh_lean": sf_lean_bit,
        "spoken_vs_fresh_lean_warn": sf_lean_warn,
        "spoken_vs_fresh_delta_pp": sf_delta_pp,
        "spoken_vs_fresh_delta_severity": sf_delta_sev,
        "spoken_vs_fresh_lean_vs_delta": sf_lean_vs_delta,
        "spoken_vs_fresh_lean_vs_delta_warn": sf_lean_vs_delta_warn,
        "spoken_vs_fresh_delta_lead": sf_delta_lead,
        "spoken_vs_fresh_delta_lead_size": sf_d_size,
        "spoken_vs_fresh_delta_lead_size_louder": sf_d_louder,
        "spoken_vs_fresh_delta_lead_size_quieter": sf_d_quieter,
        "aging_stale_lead": lead_bit,
        "aging_stale_lead_name": lead_name,
        "aging_stale_lead_share_pct": lead_share,
        "aging_stale_sample_gap": sample_gap,
        "aging_stale_lead_size": size,
        "aging_stale_lead_size_louder": louder_n,
        "aging_stale_lead_size_quieter": quieter_n,
        "aging_share_pct": aging_share_pct,
        "aging_share_severity": aging_share_sev,
        "stale_share_pct": stale_share_pct,
        "stale_share_severity": stale_share_sev,
        "aging_stale_lean": as_lean_bit,
        "aging_stale_lean_warn": as_lean_warn,
        "aging_stale_delta_pp": as_delta_pp,
        "aging_stale_delta_severity": as_delta_sev,
        "aging_stale_lean_vs_delta": as_lean_vs_delta,
        "aging_stale_lean_vs_delta_warn": as_lean_vs_delta_warn,
        "aging_stale_delta_lead": as_delta_lead,
        "aging_stale_delta_lead_size": as_d_size,
        "aging_stale_delta_lead_size_louder": as_d_louder,
        "aging_stale_delta_lead_size_quieter": as_d_quieter,
        "delta_lead_size_moods": size_moods,
        "delta_lead_size_moods_warn": size_moods_warn,
        "keep_prior_bit": keep_bit or "",
        "keep_prior_n": n_keep,
        "keep_prior_severity": keep_sev,
        "keep_prior_warn": keep_warn,
        "keep_prior_market": mix_kind if keep_bit else "",
        "keep_prior_market_pct": mix_pct if keep_bit else None,
        "keep_prior_venue": venue_kind if keep_bit else "",
        "keep_prior_venue_pct": venue_pct if keep_bit else None,
        "keep_prior_book_pct": book_pct,
        "keep_prior_book_severity": book_sev,
        "keep_prior_book_warn": book_warn,
        "keep_prior_vs_book": vs_book_lean,
        "keep_prior_vs_book_warn": vs_book_warn,
        "keep_prior_vs_book_delta_pp": vs_book_delta_pp,
        "keep_prior_vs_book_delta_severity": vs_book_delta_sev,
        "keep_prior_vs_book_lean_vs_delta": vs_book_lean_vs_delta,
        "keep_prior_vs_book_lean_vs_delta_warn": vs_book_lean_vs_delta_warn,
        "keep_prior_vs_book_delta_lead": vs_book_delta_lead,
        "keep_prior_vs_book_delta_lead_size": vs_book_d_size,
        "keep_prior_vs_book_delta_lead_size_louder": vs_book_d_louder,
        "keep_prior_vs_book_delta_lead_size_quieter": vs_book_d_quieter,
    }


def _chart_point_ts(idx: object) -> datetime:
    """UTC timestamp for a Yahoo hist index (fallback: now UTC)."""
    try:
        to_py = getattr(idx, "to_pydatetime", None)
        raw = to_py() if callable(to_py) else idx
        if isinstance(raw, datetime):
            if raw.tzinfo is None:
                return raw.replace(tzinfo=timezone.utc)
            return raw.astimezone(timezone.utc)
    except Exception:
        pass
    return datetime.now(timezone.utc)


def _chart_points_from_hist(
    hist: Any, *, interval: object = "1d"
) -> list[dict[str, Any]]:
    """Build chart close points from a Yahoo history frame.

    Daily intervals (`1d`): same calendar day keeps the **last** finite close
    — xang1234 align_closes peer after CLI/fetcher OHLCV left Charts
    ``iterrows`` open to mixed-tz / duplicate phantom days. Intraday keeps
    every finite close (calendar collapse would destroy the series).
    """
    from stock_checker.market_regime import (
        calendar_day_key,
        is_daily_yahoo_interval,
    )

    if hist is None or getattr(hist, "empty", True):
        return []
    try:
        iterator = hist.iterrows()
    except (TypeError, AttributeError, ValueError):
        return []

    daily = is_daily_yahoo_interval(interval)
    by_day: dict[str, dict[str, Any]] = {}
    ordered: list[dict[str, Any]] = []

    for i, (idx, row) in enumerate(iterator):
        get = row.get if hasattr(row, "get") else None
        if get is None:
            continue
        close = _finite(get("Close"), default=float("nan"))
        if not math.isfinite(close):
            continue
        point = {
            "t": _chart_point_ts(idx).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "close": round(close, 6),
        }
        if not daily:
            ordered.append(point)
            continue
        day = calendar_day_key(idx)
        if day is None:
            day = f"_{i}"
        by_day[day] = point

    if daily:
        return [by_day[d] for d in sorted(by_day)]
    return ordered


def fetch_price_history(
    symbol: str,
    data_dir: Path,
    *,
    days: object = 90,
    live: bool = True,
    interval: str = "1d",
) -> list[dict[str, Any]]:
    """OHLC closes for symbol; cached under data/chart_bars/ (per interval)."""
    path = _cache_path(data_dir, symbol, interval=interval)
    if path is None:
        # Unsafe token — do not touch disk outside chart_bars (xang1234 #498).
        return []
    days_n = _coerce_chart_days(days, default=90)
    cached = _load_json(path, {})
    # Intraday moves faster — shorter cache TTL.
    max_age = 45 * 60 if interval != "1d" else 6 * 3600
    # tradermonty #1025: basename alone ≠ identity — refuse wrong-symbol
    # / wrong-interval JSON (serve as missing, not as the requested
    # name's history or another cadence's bars via empty-live preserve).
    cached_sym = cached.get("symbol") if isinstance(cached, dict) else None
    cached_iv = cached.get("interval") if isinstance(cached, dict) else None
    symbol_ok = _chart_cache_symbol_matches(cached_sym, symbol)
    interval_ok = _chart_cache_interval_matches(cached_iv, interval)
    identity_ok = symbol_ok and interval_ok
    if identity_ok:
        parsed = _parse_chart_points(cached.get("points"))
        cleaned = _dedupe_daily_chart_points(parsed, interval=interval)
        fetched_at = _coerce_chart_fetched_at(cached.get("fetched_at"))
    else:
        parsed = []
        cleaned = []
        fetched_at = None

    def _write_cache(
        points: list[dict[str, Any]],
        *,
        fetched_at_val: float,
        empty_live_kept_at: str | None = None,
    ) -> None:
        payload: dict[str, Any] = {
            "symbol": symbol,
            "interval": interval,
            "fetched_at": fetched_at_val,
            "points": points,
        }
        if empty_live_kept_at:
            payload["empty_live_kept_at"] = empty_live_kept_at
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            # tradermonty #737: match utf-8 reads (load_json_checked /
            # _chart_bars_file_protected) — locale write must not leave a
            # file the desk cannot re-open after identity stamps.
            path.write_text(json.dumps(payload) + "\n", encoding="utf-8")
        except OSError:
            return

    def _rewrite_collapsed_cache(points: list[dict[str, Any]]) -> None:
        # Persist honest series when read-side collapse dropped phantoms
        # (xang1234 #847 keep cache keys consistent after repair).
        # Keep any empty-live stamp already on disk (TTL hit ≠ new preserve).
        # Never rewrite under a mismatched identity (treat as missing).
        if not identity_ok or len(points) >= len(parsed) or fetched_at is None:
            return
        kept = cached.get("empty_live_kept_at") if isinstance(cached, dict) else None
        kept_s = (
            str(kept).strip()
            if isinstance(kept, str) and kept.strip()
            else None
        )
        _write_cache(points, fetched_at_val=fetched_at, empty_live_kept_at=kept_s)

    def _stamp_empty_live_keep(points: list[dict[str, Any]]) -> None:
        # xang1234 #847/#849: stamp keep-prior without bumping fetched_at so
        # Charts cannot read a preserved series as a fresh Yahoo publish
        # (breadth/regime empty-live peer).
        if not points or fetched_at is None:
            return
        kept_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        _write_cache(
            points, fetched_at_val=fetched_at, empty_live_kept_at=kept_at
        )

    if (
        identity_ok
        and cleaned
        and fetched_at is not None
        and (time.time() - fetched_at) < max_age
    ):
        _rewrite_collapsed_cache(cleaned)
        return cleaned

    if not live:
        _rewrite_collapsed_cache(cleaned)
        return cleaned

    try:
        from stock_checker.yfinance_history import fetch_yfinance_history

        period = _yf_period_for(days_n, interval)
        # Bound history join (tradermonty #904/#905) — hung Yahoo ≠ calm empty.
        hist = fetch_yfinance_history(
            symbol, period=period, interval=interval
        )
        points = _chart_points_from_hist(hist, interval=interval)
        if points:
            # Contentful live write clears empty-live stamp (fresh publish).
            _write_cache(points, fetched_at_val=time.time())
            return points
        # xang1234 #847: incomplete/empty live must not wipe a usable
        # cache (fundamentals preserve-existing peer — blank Yahoo ≠
        # invent a calm empty chart when collapsed points remain).
        if cleaned:
            _stamp_empty_live_keep(cleaned)
        return cleaned
    except Exception:
        if cleaned:
            _stamp_empty_live_keep(cleaned)
        return cleaned


def _price_panel_sleeve_symbols(
    raw: object, cap: int | None = None, *, skip: set[str] | None = None
) -> list[str]:
    """Usable scan-row symbols, optionally capped after junk and held names drop.

    Cap after ``skip`` so a sleeve whose first rows are already held cannot
    hide later unheld funds / crypto behind the ceiling. ``None`` keeps the
    full published sleeve.
    """
    from openbb_backend.desk import scan_list_rows

    held = skip or set()
    out: list[str] = []
    for row in scan_list_rows(raw):
        if cap is not None and len(out) >= cap:
            break
        sym = row.get("symbol")
        if not isinstance(sym, str):
            continue
        token = sym.strip()
        if token and token not in held and token not in out:
            out.append(token)
    return out


def _interleave_price_panel_extras(*sleeves: list[str]) -> list[str]:
    """Round-robin scan sleeves so the first list cannot own every extra slot.

    xang1234: check every sleeve, not just stock breakouts. Holdings stay
    ahead of this list in ``build_price_panels``.
    """
    from itertools import zip_longest

    out: list[str] = []
    for group in zip_longest(*sleeves):
        for sym in group:
            if isinstance(sym, str) and sym and sym not in out:
                out.append(sym)
    return out


def build_price_panels(
    data_dir: Path,
    *,
    shared_dir: Path | None = None,
    days: object = 90,
    live: Optional[bool] = None,
    breakouts_n: object = None,
    symbols_n: object = None,
) -> list[dict[str, Any]]:
    if live is None:
        live = os.getenv("DESK_CHART_LIVE", "1").strip() not in {
            "0",
            "false",
            "False",
            "no",
        }
    days_n = _coerce_chart_days(days, default=90)
    # True→1 must not invent a one-panel strip via breakouts[:True] / symbols[:True]
    # (listed-fund / short-refuse name-cap peers — Charts was bare [:4] / [:8]).
    # Default / bool keep every published extra after holdings.
    brk_cap = _optional_price_panel_cap(breakouts_n)
    sym_cap = _optional_price_panel_cap(symbols_n)
    # Mode A: ledger holdings + shared opportunities / chart_bars.
    shared = _chart_shared_dir(data_dir, shared_dir)
    portfolio = _load_json(data_dir / "portfolio.json", {})
    # Usable qty·avg only — bare holdings keys invent relative-price panels
    # from bool/gap lots (crypto-policy / listed-fund / open-slot peers).
    holdings = _usable_open_symbols(portfolio)
    # Holdings first, then scan extras from every sleeve (not breakouts only).
    opp, _pin = _load_opportunities(shared)
    held = {str(s) for s in holdings if s}
    extras = _interleave_price_panel_extras(
        _price_panel_sleeve_symbols(
            opp.get("stock_breakouts"), brk_cap, skip=held
        ),
        _price_panel_sleeve_symbols(opp.get("crypto_leaders"), skip=held),
        _price_panel_sleeve_symbols(opp.get("listed_funds"), skip=held),
    )
    symbols: list[str] = []
    for s in holdings + extras:
        if s and s not in symbols:
            symbols.append(str(s))
    if sym_cap is not None:
        symbols = symbols[:sym_cap]
    names = resolve_symbol_names(symbols, shared, live=False)
    # Mode A: scan marks stay on the shared root (from-buy / allocation peer).
    marks = _chart_scan_marks(shared)
    avg_map = (
        portfolio.get("avg_buy_price") if isinstance(portfolio, dict) else {}
    )
    panels = []
    for sym in symbols:
        pts = fetch_price_history(
            sym, shared, days=days_n, live=live, interval="1d"
        )
        if len(pts) < 2:
            continue
        base = _finite(pts[0]["close"])
        if base <= 0:
            continue
        indexed = []
        for p in pts:
            close = _finite(p["close"], default=float("nan"))
            if not math.isfinite(close):
                continue
            indexed.append(
                {
                    "t": p["t"],
                    "close": close,
                    "rebased": round(close / base * 100, 4),
                }
            )
        if len(indexed) < 2:
            continue
        # Daily closes stay the path and the bars-aging clock. The right
        # edge / legend last follow the scan print so relative prices
        # cannot sit a quieter daily close beside from-buy / Overview.
        bar_meta = chart_last_bar_meta(indexed)
        scan_mark = _chart_scan_mark(sym, marks)
        indexed = _attach_price_panel_scan_now(
            indexed, scan_mark, base=base
        )
        last = indexed[-1]
        # xang1234 #847/#849: empty-live stamp on chart_bars → panel flag
        # for book-level keep-prior glance (breadth/regime peer).
        cache_path = _cache_path(shared, sym, interval="1d")
        kept = False
        if cache_path is not None:
            kept = chart_cache_empty_live_kept(_load_json(cache_path, {}))
        panels.append(
            {
                "symbol": sym,
                "name": display_name(sym, names) or sym,
                "points": indexed,
                "last": last["close"],
                "change_pct": round(last["rebased"] - 100, 2),
                "empty_live_kept": kept,
                **bar_meta,
                # Window % is not remaining live RR. Held lots speak the
                # Book band from the scan mark vs avg buy (from-buy peer).
                "live_rr_bit": _held_price_panel_live_rr_bit(
                    sym, held=held, avg_map=avg_map, mark=scan_mark
                ),
            }
        )
    return panels


def _attach_price_panel_scan_now(
    indexed: list[dict[str, Any]],
    mark: float | None,
    *,
    base: float,
) -> list[dict[str, Any]]:
    """Right-edge relative last follows scan last, not a later daily close."""
    if mark is None or base <= 0.0 or not indexed:
        return indexed
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    kept = [p for p in indexed if str(p.get("t") or "") < now_iso]
    if not kept:
        return indexed
    kept.append(
        {
            "t": now_iso,
            "close": float(mark),
            "rebased": round(float(mark) / base * 100, 4),
        }
    )
    return kept


def from_buy_unrealized_eur(row: object) -> float | None:
    """Signed € vs avg buy when qty·last·buy are readable; else None.

    portfolio AI count≠€ after % sort: never invent ``True→€1`` via
    ``float(True)`` on qty/last/buy. Cost-shadow ``last=None`` stays None.
    """
    from stock_checker.portfolio import fill_price_ok, long_only_quantity_ok

    if not isinstance(row, dict):
        return None
    qty = row.get("quantity")
    last = row.get("last")
    buy = row.get("buy_price")
    if not long_only_quantity_ok(qty):
        return None
    if not fill_price_ok(last) or not fill_price_ok(buy):
        return None
    from stock_checker.risk_halts import displayed_lot_unrealized

    return displayed_lot_unrealized(
        float(qty) * float(last),  # type: ignore[arg-type]
        float(qty) * float(buy),  # type: ignore[arg-type]
    )


def from_buy_unrealized_pct(row: object) -> float | None:
    """Unrounded since-buy % matching Book holdings chips.

    Chart ``change_pct`` rounds to two decimals, so live ETH ``3.249``
    stored ``3.25``. A one-decimal Charts print of that rounded figure
    would stamp ``+3.3%`` beside Book ``+3.2%``. Cost-shadow / bool/gap
    stays None. Not a gate.
    """
    from stock_checker.portfolio import fill_price_ok

    if not isinstance(row, dict):
        return None
    last = row.get("last")
    buy = row.get("buy_price")
    if not fill_price_ok(last) or not fill_price_ok(buy):
        return None
    buy_f = float(buy)  # type: ignore[arg-type]
    if buy_f <= 0.0:
        return None
    return ((float(last) - buy_f) / buy_f) * 100.0  # type: ignore[arg-type]


def from_buy_move_sort_key(
    row: object,
) -> tuple[int, float, float]:
    """Largest |€| move first; % fallback; cost-shadow / bool last.

    % alone let a tiny −15% sleeve own the Charts from-buy strip while a
    mild −2% fat book (€−thousands) hid past the panel cap (stuck-capital
    €-worst peer + portfolio AI count≠€). Never invent ``True→€1`` /
    ``True→1%`` mid-pack. Not a gate.
    """
    from openbb_backend.desk import _coerce_desk_signed_pct

    if not isinstance(row, dict):
        return (2, 0.0, 0.0)
    eur = from_buy_unrealized_eur(row)
    if eur is None:
        # Panel may already carry signed € (tests / Overview peers).
        from openbb_backend.desk import _fill_signed

        eur = _fill_signed(row.get("unrealized"))
    pct = _coerce_desk_signed_pct(row.get("change_pct"))
    if eur is not None:
        return (
            0,
            -abs(float(eur)),
            -abs(float(pct)) if pct is not None else 0.0,
        )
    if pct is not None:
        return (1, -abs(float(pct)), 0.0)
    return (2, 0.0, 0.0)


def build_from_buy_panels(
    data_dir: Path,
    *,
    shared_dir: Path | None = None,
    days: object = 180,
    live: Optional[bool] = None,
    symbols_n: object = None,
) -> list[dict[str, Any]]:
    """Open lots rebased to avg buy (=100). Honest path since entry — no forecast."""
    if live is None:
        live = os.getenv("DESK_CHART_LIVE", "1").strip() not in {
            "0",
            "false",
            "False",
            "no",
        }
    days_n = _coerce_chart_days(days, default=180)
    # True→1 must not invent a one-panel strip via holdings[:True]
    # (price-panel / listed-fund name-cap peers — from-buy was bare [:10]).
    sym_cap = _coerce_chart_symbol_cap(
        FROM_BUY_PANEL_SYMBOLS_CAP if symbols_n is None else symbols_n,
        FROM_BUY_PANEL_SYMBOLS_CAP,
    )
    # Mode A: ledger lots + shared scan marks / chart_bars.
    shared = _chart_shared_dir(data_dir, shared_dir)
    portfolio = _load_json(data_dir / "portfolio.json", {})
    holdings = portfolio.get("holdings") or {}
    avg = portfolio.get("avg_buy_price") or {}
    entry_times = _load_json(data_dir / "entry_times.json", {})
    opportunities, _pin = _load_opportunities(shared)
    from openbb_backend.desk import _coerce_entry_ts, _prices_from_scan

    marks = _prices_from_scan(opportunities)
    # Usable qty·avg first — bare holdings.keys()[:cap] let bool/gap lots
    # consume the panel budget and hide real open names (price-panel /
    # mark-coverage / open-slot peers).
    symbols = _usable_open_symbols(portfolio)[:sym_cap]
    names = resolve_symbol_names(symbols, shared, live=False)
    from openbb_backend.desk import holdings_unrealized_move_bit

    panels: list[dict[str, Any]] = []

    for sym in symbols:
        qty_raw = holdings.get(sym) if isinstance(holdings, dict) else None
        buy_raw = avg.get(sym) if isinstance(avg, dict) else None
        # Already filtered by _usable_open_symbols; re-read for typed floats.
        buy_price = float(buy_raw)  # type: ignore[arg-type]
        qty = float(qty_raw)  # type: ignore[arg-type]
        entry_ts = _coerce_entry_ts(entry_times.get(sym)) or 0.0
        buy_dt: Optional[datetime] = None
        if entry_ts > 0:
            buy_dt = datetime.fromtimestamp(entry_ts, tz=timezone.utc)

        now = datetime.now(timezone.utc)
        span_hours_est = (
            max(0.0, (now - buy_dt).total_seconds() / 3600.0)
            if buy_dt
            else float(days_n * 24)
        )
        is_crypto = "-USD" in sym.upper() or sym.upper().endswith("USDT")
        interval = hold_chart_interval(span_hours_est, is_crypto=is_crypto)
        hist_days = max(2, min(days_n, int(span_hours_est / 24) + 2))
        if interval != "1d":
            hist_days = min(hist_days, 7 if interval == "15m" else 30)

        hist = fetch_price_history(
            sym, shared, days=hist_days, live=live, interval=interval
        )
        # Fall back to daily if intraday empty (offline / provider gap).
        if len(hist) < 2 and interval != "1d":
            hist = fetch_price_history(
                sym, shared, days=days_n, live=live, interval="1d"
            )
            interval = "1d"

        pts: list[dict[str, Any]] = []
        # xang1234 refuse-shadow: history/scan closes are authoritative MTM;
        # cost-only buy→buy stubs must not invent calm +0.00% vs avg buy.
        had_history_close = False
        for p in hist:
            ts = _parse_trade_ts(str(p.get("t") or ""))
            if ts is None:
                continue
            if buy_dt and ts < buy_dt:
                continue
            close = _finite(p.get("close"), default=float("nan"))
            if not math.isfinite(close) or close <= 0:
                continue
            pts.append({"t": ts.strftime("%Y-%m-%dT%H:%M:%SZ"), "close": close})
            had_history_close = True

        # Always anchor at the fill so short holds still chart.
        buy_iso = (
            buy_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
            if buy_dt
            else (pts[0]["t"] if pts else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        )
        if not pts or pts[0]["t"] > buy_iso:
            pts = [{"t": buy_iso, "close": buy_price}] + pts
        elif abs(pts[0]["close"] - buy_price) / buy_price > 0.02:
            # Prefer cost basis as the day-0 mark when history starts mid-hold.
            pts = [{"t": buy_iso, "close": buy_price}] + [
                p for p in pts if p["t"] > buy_iso
            ]

        # Prefer current scan mark as the right edge so short holds aren't a
        # flat cost→cost stub when the book already shows a different last.
        mark = _finite(marks.get(sym))
        had_scan_mark = mark > 0
        now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        if had_scan_mark:
            pts = [p for p in pts if p["t"] < now_iso]
            pts.append({"t": now_iso, "close": mark})
        elif len(pts) < 2:
            last_close = pts[0]["close"] if pts else buy_price
            if not pts:
                pts = [{"t": buy_iso, "close": buy_price}]
            if pts[-1]["t"] != now_iso:
                pts.append({"t": now_iso, "close": last_close})

        indexed = []
        for p in pts:
            close = _finite(p["close"])
            indexed.append(
                {
                    "t": p["t"],
                    "close": close,
                    "rebased": round(close / buy_price * 100, 4),
                }
            )
        last = indexed[-1]
        first_t = indexed[0]["t"]
        last_t = last["t"]
        span_hours = 0.0
        try:
            t0 = datetime.fromisoformat(first_t.replace("Z", "+00:00"))
            t1 = datetime.fromisoformat(last_t.replace("Z", "+00:00"))
            span_hours = max(0.0, (t1 - t0).total_seconds() / 3600.0)
        except ValueError:
            span_hours = 0.0
        # Cost→cost stub (no history close, no scan mark) → n/a % / last,
        # not +0.00 or last=buy as a live print (Overview last refuse parity).
        marked = had_history_close or had_scan_mark
        change_pct: float | None = (
            round(last["rebased"] - 100, 2) if marked else None
        )
        last_close = last["close"] if marked else None
        panel = {
            "symbol": sym,
            "name": display_name(sym, names) or sym,
            "buy_price": round(buy_price, 6),
            "bought_at": buy_iso,
            "quantity": qty,
            "points": indexed,
            "interval": interval,
            "last": last_close,
            "first_t": first_t,
            "last_t": last_t,
            "span_hours": round(span_hours, 2),
            "change_pct": change_pct,
            "note": "Rebased to your avg buy (100). No forecast.",
        }
        # Signed € when marked — sort authority (count≠€); cost-shadow None.
        panel["unrealized"] = from_buy_unrealized_eur(panel)
        # Book chip % is unrounded last/buy, not two-decimal change_pct.
        panel["unrealized_pct"] = from_buy_unrealized_pct(panel)
        panel["unrealized_move"] = holdings_unrealized_move_bit(panel)
        # Book live RR follows the scan mark, not a history-only last.
        if had_scan_mark and buy_price:
            from openbb_backend.desk import widget_holding_live_rr_bit

            panel["live_rr_bit"] = widget_holding_live_rr_bit(
                symbol=sym,
                marked=True,
                unrealized_pct=((mark - buy_price) / buy_price) * 100.0,
            )
        else:
            panel["live_rr_bit"] = ""
        panels.append(panel)
    # Largest |€| first; % fallback; cost-shadow / bool last (stuck €-worst
    # peer). Bare abs(change_pct) hid fat mild sleeves past the panel cap.
    panels.sort(key=from_buy_move_sort_key)
    return panels


def _apply_fill_to_lots(
    lots: dict[str, dict[str, float]], trade: dict[str, Any]
) -> None:
    """Replay one fill into open lots (unrealized curve fallback).

    tradermonty #700/#655 + xang1234 refuse-shadow: bool/gap/≤0 qty·price must
    not invent free lots via ``_finite(True)→0`` then ``price < 0`` miss
    (equity-curve fill refuse peer — ``price=0`` / ``True`` stayed in).
    """
    from stock_checker.portfolio import fill_price_ok, long_only_quantity_ok

    side = str(trade.get("type") or "").upper()
    sym = str(trade.get("symbol") or "")
    if not sym:
        return
    if not long_only_quantity_ok(trade.get("quantity")):
        return
    if not fill_price_ok(trade.get("price")):
        return
    qty = float(trade.get("quantity"))
    price = float(trade.get("price"))
    if side == "BUY":
        lot = lots.setdefault(sym, {"qty": 0.0, "cost": 0.0})
        lot["qty"] += qty
        lot["cost"] += qty * price
    elif side == "SELL":
        lot = lots.setdefault(sym, {"qty": 0.0, "cost": 0.0})
        avg = (lot["cost"] / lot["qty"]) if lot["qty"] else price
        lot["qty"] = max(0.0, lot["qty"] - qty)
        lot["cost"] = max(0.0, lot["qty"] * avg)
        if lot["qty"] <= 1e-12:
            lots.pop(sym, None)


def _lots_asof(
    timeline: list[tuple[datetime, dict[str, dict[str, float]]]], when: datetime
) -> dict[str, dict[str, float]]:
    state: dict[str, dict[str, float]] = {}
    for ts, snap in timeline:
        if ts <= when:
            state = snap
        else:
            break
    return {s: dict(v) for s, v in state.items()}


def _close_on_or_before(
    series: list[tuple[datetime, float]], when: datetime
) -> Optional[float]:
    px: Optional[float] = None
    for ts, close in series:
        if ts.date() <= when.date():
            px = close
        else:
            break
    return px


def build_unrealized_curve(
    data_dir: Path,
    *,
    shared_dir: Path | None = None,
    days: object = 180,
    live: Optional[bool] = None,
) -> list[dict[str, Any]]:
    """Open-book unrealized € / % vs cost. Daily closes stay the path.

    The ``now`` tip follows the latest scan last so Charts Unrealized,
    Overview spark, and the allocation pie speak the same open P&L.
    No forecast.
    """
    if live is None:
        live = os.getenv("DESK_CHART_LIVE", "1").strip() not in {
            "0",
            "false",
            "False",
            "no",
        }
    days_n = _coerce_chart_days(days, default=180)
    from openbb_backend.desk import _coerce_entry_ts

    # Mode A: ledger lots + shared chart_bars.
    shared = _chart_shared_dir(data_dir, shared_dir)
    portfolio = _load_json(data_dir / "portfolio.json", {})
    holdings = portfolio.get("holdings") or {}
    avg = portfolio.get("avg_buy_price") or {}
    entry_times = _load_json(data_dir / "entry_times.json", {})
    from stock_checker.portfolio import fill_price_ok, long_only_quantity_ok

    lots: dict[str, dict[str, float]] = {}
    start_ts: Optional[datetime] = None
    for sym, qty in holdings.items():
        # xang1234 refuse-shadow + tradermonty #655/#916: bool/gap qty·avg
        # must not invent unrealized lots via _finite(True)→€1 / 1 share
        # (from-buy / mark-coverage / book-risk open-lot peers).
        buy_raw = avg.get(sym)
        if not long_only_quantity_ok(qty) or not fill_price_ok(buy_raw):
            continue
        q = float(qty)
        buy = float(buy_raw)  # type: ignore[arg-type]
        lots[str(sym)] = {"qty": q, "cost": q * buy}
        entry_ts = _coerce_entry_ts(entry_times.get(sym)) or 0.0
        if entry_ts > 0:
            dt = datetime.fromtimestamp(entry_ts, tz=timezone.utc)
            if start_ts is None or dt < start_ts:
                start_ts = dt

    # Fall back to trade replay when entry_times are missing.
    if not lots:
        trades = _load_jsonl(data_dir / "trades.jsonl")
        replay: dict[str, dict[str, float]] = {}
        for trade in trades:
            ts = _parse_trade_ts(str(trade.get("timestamp") or ""))
            if ts is None:
                continue
            _apply_fill_to_lots(replay, trade)
            if start_ts is None or ts < start_ts:
                start_ts = ts
        lots = replay

    if not lots:
        return []
    if start_ts is None:
        start_ts = datetime.now(timezone.utc)

    price_by_sym: dict[str, list[tuple[datetime, float]]] = {}
    day_set: set = set()
    for sym in lots:
        hist = fetch_price_history(
            sym, shared, days=max(days_n, 120), live=live
        )
        series: list[tuple[datetime, float]] = []
        for p in hist:
            ts = _parse_trade_ts(str(p.get("t") or ""))
            close = _finite(p.get("close"), default=float("nan"))
            if ts is None or not math.isfinite(close) or close <= 0:
                continue
            series.append((ts, close))
            day_set.add(ts.date())
        series.sort(key=lambda x: x[0])
        price_by_sym[sym] = series

    start_day = start_ts.date()
    days_sorted = sorted(d for d in day_set if d >= start_day)
    # Anchor at buy day even if bars start later.
    if start_day not in days_sorted:
        days_sorted = [start_day] + days_sorted

    points: list[dict[str, Any]] = []
    for day in days_sorted:
        when = datetime(day.year, day.month, day.day, 23, 59, 59, tzinfo=timezone.utc)
        cost = 0.0
        market_value = 0.0
        active = 0
        # xang1234 refuse-shadow: cost fallback ≠ authoritative MTM.
        # #772 off-high gap: unmarked lots drop out of the % denominator —
        # never dilute marked closes with cost-shadow flat 0%.
        marked_cost = 0.0
        marked_unreal = 0.0
        for sym, v in lots.items():
            entry_ts = _coerce_entry_ts(entry_times.get(sym)) or 0.0
            if entry_ts > 0:
                bought = datetime.fromtimestamp(entry_ts, tz=timezone.utc).date()
                if day < bought:
                    continue
            active += 1
            cost += v["cost"]
            px = _close_on_or_before(price_by_sym.get(sym) or [], when)
            if px is None:
                px = (v["cost"] / v["qty"]) if v["qty"] else 0.0
            else:
                marked_cost += v["cost"]
                marked_unreal += v["qty"] * px - v["cost"]
            market_value += v["qty"] * px
        if active == 0 or cost <= 0:
            continue
        # Open lots with only cost-shadow marks → None €/% (never invent calm
        # +€0.00 / +0.00% when history closes never arrived).
        unreal: float | None
        unreal_pct: float | None
        if marked_cost > 0:
            unreal = round(marked_unreal, 2)
            unreal_pct = round((marked_unreal / marked_cost) * 100, 4)
        else:
            unreal = None
            unreal_pct = None
        points.append(
            {
                "t": when.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "unrealized": unreal,
                "unrealized_pct": unreal_pct,
                "cost": round(cost, 2),
                "market_value": round(market_value, 2),
            }
        )

    by_day: dict[str, dict[str, Any]] = {}
    for p in points:
        by_day[p["t"][:10]] = p
    return _attach_unrealized_scan_now(
        [by_day[k] for k in sorted(by_day)],
        lots,
        shared_dir=shared,
    )


def _latest_scan_breadth_pulse(data_dir: Path) -> dict[str, Any] | None:
    """Latest UTC-day scan-list pulse from Breadth history (display only)."""
    rows = _scan_breadth_history_rows(data_dir)
    if not rows:
        return None
    last = rows[-1]
    return last if isinstance(last, dict) else None


def _stamp_latest_scan_replay(
    data_dir: Path, rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Attach the latest day's replay and newest-contentful bits.

    Only the last row is stamped. Older days stay untouched. A string
    already on the row is kept; a bool is not a count and is replaced.
    Charts history has no desk annotation, so the glance would otherwise
    stay silent on ``newest of N contentful``.
    """
    if not rows or not isinstance(rows[-1], dict):
        return rows
    last = rows[-1]
    replay_ok = isinstance(last.get("replay_skip"), str)
    newest_ok = isinstance(last.get("contentful_newest"), str)
    mid_ok = isinstance(last.get("contentful_mid_stamps"), str)
    end_ok = isinstance(last.get("contentful_end_stamps"), str)
    if replay_ok and newest_ok and mid_ok and end_ok:
        return rows
    day = str(last.get("day") or "").strip()
    bit = last.get("replay_skip") if replay_ok else ""
    newest = last.get("contentful_newest") if newest_ok else ""
    mid = last.get("contentful_mid_stamps") if mid_ok else ""
    mid_warn = last.get("mid_stamps_warn") is True if mid_ok else False
    mid_meta = last.get("mid_stamps_meta") if mid_ok else ""
    end = last.get("contentful_end_stamps") if end_ok else ""
    end_warn = last.get("end_stamps_warn") is True if end_ok else False
    end_meta = last.get("end_stamps_meta") if end_ok else ""
    warn = last.get("replay_warn") is True if replay_ok else False
    if len(day) == 10:
        from openbb_backend.desk import scan_log_replay_coalesce

        coalesced = scan_log_replay_coalesce(data_dir, day)
        if not replay_ok:
            raw = coalesced.get("bit")
            bit = raw if isinstance(raw, str) else ""
            warn = coalesced.get("warn") is True and bool(bit)
        if not newest_ok:
            raw_n = coalesced.get("newest_bit")
            newest = raw_n if isinstance(raw_n, str) else ""
        if not mid_ok:
            raw_m = coalesced.get("mid_stamps_bit")
            mid = raw_m if isinstance(raw_m, str) else ""
            mid_warn = coalesced.get("mid_stamps_warn") is True and bool(mid)
            raw_meta = coalesced.get("mid_stamps_meta")
            mid_meta = raw_meta if isinstance(raw_meta, str) else ""
        if not end_ok:
            raw_e = coalesced.get("end_stamps_bit")
            end = raw_e if isinstance(raw_e, str) else ""
            end_warn = coalesced.get("end_stamps_warn") is True and bool(end)
            raw_em = coalesced.get("end_stamps_meta")
            end_meta = raw_em if isinstance(raw_em, str) else ""
    elif not replay_ok:
        bit = ""
        warn = False
        newest = "" if not newest_ok else newest
        mid = "" if not mid_ok else mid
        mid_warn = False if not mid_ok else mid_warn
        mid_meta = "" if not mid_ok else mid_meta
        end = "" if not end_ok else end
        end_warn = False if not end_ok else end_warn
        end_meta = "" if not end_ok else end_meta
    stamped = dict(last)
    stamped["replay_skip"] = bit if isinstance(bit, str) else ""
    if replay_ok:
        stamped["replay_warn"] = last.get("replay_warn") is True
    else:
        stamped["replay_warn"] = bool(warn) and bool(stamped["replay_skip"])
    stamped["contentful_newest"] = newest if isinstance(newest, str) else ""
    stamped["contentful_mid_stamps"] = mid if isinstance(mid, str) else ""
    if mid_ok:
        stamped["mid_stamps_warn"] = last.get("mid_stamps_warn") is True
        stamped["mid_stamps_meta"] = (
            mid_meta if isinstance(mid_meta, str) else ""
        )
    else:
        stamped["mid_stamps_warn"] = bool(mid_warn) and bool(
            stamped["contentful_mid_stamps"]
        )
        stamped["mid_stamps_meta"] = mid_meta if isinstance(mid_meta, str) else ""
    stamped["contentful_end_stamps"] = end if isinstance(end, str) else ""
    if end_ok:
        stamped["end_stamps_warn"] = last.get("end_stamps_warn") is True
        stamped["end_stamps_meta"] = (
            end_meta if isinstance(end_meta, str) else ""
        )
    else:
        stamped["end_stamps_warn"] = bool(end_warn) and bool(
            stamped["contentful_end_stamps"]
        )
        stamped["end_stamps_meta"] = end_meta if isinstance(end_meta, str) else ""
    return [*rows[:-1], stamped]


def _scan_breadth_history_rows(data_dir: Path) -> list[dict[str, Any]]:
    """Chronological scan-list daily pulse rows (display only)."""
    rows = _load_json(data_dir / "scan_breadth_daily.json", [])
    if not isinstance(rows, list):
        return []
    from openbb_backend.desk import (
        fill_history_scan_sleeves,
        fill_history_stock_scan_batch,
    )

    from openbb_backend.desk import clip_breadth_glance_history

    kept = [
        fill_history_scan_sleeves(
            data_dir, fill_history_stock_scan_batch(data_dir, dict(r))
        )
        for r in rows
        if isinstance(r, dict)
    ]
    kept.sort(key=lambda r: str(r.get("day") or ""))
    # Same 14-day window as Overview / Breadth Recent days. The daily
    # file keeps 30; Charts density ``0/18`` beside desk ``0/14`` lied.
    return _stamp_latest_scan_replay(
        data_dir, clip_breadth_glance_history(kept)
    )

def _chart_scan_marks(data_dir: Path) -> dict[str, float]:
    """Latest scan sleeve prices for Charts book glances (no live Yahoo)."""
    from openbb_backend.desk import _prices_from_scan

    opp, _pin = _load_opportunities(data_dir)
    return _prices_from_scan(opp if isinstance(opp, dict) else {})


def _chart_lot_mark(sym: object, avg_px: float, marks: dict[str, float]) -> float:
    """Scan mark when readable; otherwise fill cost. Bool/gap scan ≠ €1."""
    from openbb_backend.desk import _coerce_desk_mark

    key = str(sym)
    mark = _coerce_desk_mark(marks.get(key) if isinstance(marks, dict) else None)
    if mark is None and isinstance(marks, dict):
        mark = _coerce_desk_mark(marks.get(key.upper()))
    return float(mark) if mark is not None else float(avg_px)


def _chart_scan_mark(sym: object, marks: dict[str, float]) -> float | None:
    """Readable scan last only. Bool/gap scan ≠ €1 and ≠ fill-cost P&L."""
    from openbb_backend.desk import _coerce_desk_mark

    if not isinstance(marks, dict):
        return None
    key = str(sym)
    mark = _coerce_desk_mark(marks.get(key))
    if mark is None:
        mark = _coerce_desk_mark(marks.get(key.upper()))
    return float(mark) if mark is not None else None


def _held_price_panel_live_rr_bit(
    sym: object,
    *,
    held: set[str],
    avg_map: object,
    mark: float | None,
) -> str:
    """Book remaining live RR for a held relative-price legend.

    Allocation and since-buy already speak this band. Window ``+2.95%`` is
    not that since-buy remaining reward. Unheld extras, missing scan marks,
    and bool/gap avg stay silent.
    """
    from stock_checker.portfolio import fill_price_ok
    from openbb_backend.desk import widget_holding_live_rr_bit

    key = str(sym or "")
    if key not in held or mark is None:
        return ""
    buy_raw: object = None
    if isinstance(avg_map, dict):
        buy_raw = avg_map.get(key)
        if buy_raw is None:
            buy_raw = avg_map.get(key.upper())
    if not fill_price_ok(buy_raw):
        return ""
    buy = float(buy_raw)  # type: ignore[arg-type]
    return widget_holding_live_rr_bit(
        symbol=key,
        marked=True,
        unrealized_pct=((float(mark) - buy) / buy) * 100.0,
    )


def _unrealized_scan_now_point(
    lots: dict[str, dict[str, float]],
    marks: dict[str, float],
) -> dict[str, Any] | None:
    """Scan-mark open P&L tip. Unmarked lots drop; never invent calm €0.

    Lot € equals displayed market value minus displayed cost so Charts
    ``now`` cannot print ``€+356.30`` beside Overview ``€+356.31``.
    """
    from stock_checker.risk_halts import displayed_lot_unrealized

    if not lots:
        return None
    cost = 0.0
    market_value = 0.0
    marked_cost = 0.0
    marked_unreal = 0.0
    for sym, lot in lots.items():
        qty = float(lot.get("qty") or 0.0)
        basis = float(lot.get("cost") or 0.0)
        if qty <= 0.0 or basis <= 0.0:
            continue
        cost += basis
        px = _chart_scan_mark(sym, marks)
        if px is None:
            market_value += basis
            continue
        marked_cost += basis
        mv = qty * px
        marked_unreal += displayed_lot_unrealized(mv, basis)
        market_value += mv
    if marked_cost <= 0.0:
        return None
    return {
        "t": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "unrealized": round(marked_unreal, 2),
        "unrealized_pct": round((marked_unreal / marked_cost) * 100, 4),
        "cost": round(cost, 2),
        "market_value": round(market_value, 2),
        "label": "now",
    }


def _attach_unrealized_scan_now(
    rows: list[dict[str, Any]],
    lots: dict[str, dict[str, float]],
    *,
    shared_dir: Path,
) -> list[dict[str, Any]]:
    """Right-edge Unrealized ``now`` follows scan last, not a later daily close."""
    now_pt = _unrealized_scan_now_point(lots, _chart_scan_marks(shared_dir))
    if now_pt is None:
        return rows
    now_dt = _parse_trade_ts(str(now_pt.get("t") or ""))
    kept = rows
    if now_dt is not None:
        kept = []
        for point in rows:
            ts = _parse_trade_ts(str(point.get("t") or ""))
            # Today's daily bar is stamped 23:59 — drop it so ``now`` is last.
            if ts is not None and ts > now_dt:
                continue
            kept.append(point)
    kept.append(now_pt)
    return kept


def _book_risk_glance_from_portfolio(data_dir: Path, portfolio: dict[str, Any]) -> dict[str, Any]:
    """Slots/posture glance from scan marks (display only; Book has full strip)."""
    from openbb_backend.desk import build_book_risk_glance

    return build_book_risk_glance(
        _book_risk_report_from_portfolio(data_dir, portfolio),
        holdings=_chart_concentration_holdings(data_dir, portfolio),
    )


def _mark_coverage_from_data(
    data_dir: Path, portfolio: dict[str, Any]
) -> dict[str, Any]:
    """Scan-price coverage (display only). Charts skip live quotes."""
    from openbb_backend.desk import _prices_from_scan, build_mark_coverage

    # Usable qty·avg only — qty-only previously invented coverage 0/1 from
    # bool/gap avg (price-panel / crypto-policy / open-slot peers).
    opp, _pin = _load_opportunities(data_dir)
    prices = _prices_from_scan(opp)
    rows: list[dict[str, Any]] = []
    for sym in _usable_open_symbols(portfolio):
        px = prices.get(sym)
        marked = px is not None and px > 0
        # xang1234 #843: Charts is scan-only — absent print = never-priced
        # (no stored scan row); ≤10% may leave denom. Overview cost-fallback
        # uses dormant (≤5%) instead.
        rows.append({"marked": marked, "never_priced": not marked})
    return build_mark_coverage(rows)


def _ledger_health_from_data(data_dir: Path) -> dict[str, Any]:
    from openbb_backend.desk import build_ledger_health

    return build_ledger_health(data_dir)


def _chart_concentration_holdings(
    data_dir: Path, portfolio: dict[str, Any]
) -> list[dict[str, Any]]:
    """Marked lots for Conc live RR. Cost fallback is unmarked — stay silent."""
    from stock_checker.portfolio import fill_price_ok, long_only_quantity_ok

    holdings_raw = portfolio.get("holdings") or {}
    avg = portfolio.get("avg_buy_price") or {}
    marks = _chart_scan_marks(data_dir)
    rows: list[dict[str, Any]] = []
    if not isinstance(holdings_raw, dict):
        return rows
    for sym, qty in holdings_raw.items():
        if not long_only_quantity_ok(qty):
            continue
        px_raw = avg.get(sym) if isinstance(avg, dict) else None
        if not fill_price_ok(px_raw):
            continue
        buy = float(px_raw)  # type: ignore[arg-type]
        mark = _chart_scan_mark(sym, marks)
        marked = mark is not None and mark > 0 and buy > 0
        pct = ((float(mark) - buy) / buy) * 100.0 if marked else None
        rows.append(
            {
                "symbol": str(sym),
                "marked": marked,
                "unrealized_pct": pct,
                "kind": "crypto" if "-USD" in str(sym) else "stock",
            }
        )
    return rows


def _concentration_glance_from_portfolio(
    data_dir: Path, portfolio: dict[str, Any]
) -> dict[str, Any]:
    """Largest-name vs 30% entry cap from scan marks (display only)."""
    from openbb_backend.desk import build_concentration_glance

    return build_concentration_glance(
        _book_risk_report_from_portfolio(data_dir, portfolio),
        holdings=_chart_concentration_holdings(data_dir, portfolio),
    )


def _listed_fund_overlap_glance_from_portfolio(
    portfolio: dict[str, Any],
    *,
    concentration_glance: dict[str, Any] | None = None,
    data_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Same-theme ETF/ETC doubles from open holdings (display only).

    Marked scan lots also speak Book live RR so Charts cannot stamp a silent
    ``SXR8.DE · SPY`` while allocation already printed ``live RR thin``.
    """
    from openbb_backend.desk import build_listed_fund_overlap_glance

    from stock_checker.portfolio import fill_price_ok, long_only_quantity_ok

    holdings_raw = portfolio.get("holdings") or {}
    symbols: list[str] = []
    if isinstance(holdings_raw, dict):
        # Usable qty·avg only — bool/gap avg must not invent a theme-double
        # name (open-slot / mark-coverage / Overview rows peer).
        symbols = _usable_open_symbols(portfolio)
    elif isinstance(holdings_raw, list):
        for row in holdings_raw:
            if isinstance(row, dict):
                sym = str(row.get("symbol") or "").strip()
                if not sym:
                    continue
                if "quantity" in row or "qty" in row:
                    qty = row.get("quantity", row.get("qty"))
                    if not long_only_quantity_ok(qty):
                        continue
                # Avg/price when present — bool must not invent a fund name.
                for key in ("avg_buy_price", "avg", "price", "cost"):
                    if key in row and not fill_price_ok(row.get(key)):
                        break
                else:
                    symbols.append(sym)
            else:
                sym = str(row or "").strip()
                if sym:
                    symbols.append(sym)
    conc = concentration_glance if isinstance(concentration_glance, dict) else {}
    conc_tone = str(conc.get("tone") or "")
    conc_warn: bool | None = (
        bool(conc.get("warn"))
        if conc.get("ready") and conc_tone in {"clear", "warn"}
        else None
    )
    holdings_arg: list[Any] = list(symbols)
    if data_dir is not None:
        marked = {
            str(row.get("symbol") or "").strip().upper(): row
            for row in _chart_concentration_holdings(Path(data_dir), portfolio)
            if isinstance(row, dict)
        }
        holdings_arg = [
            marked.get(str(sym).strip().upper(), {"symbol": str(sym)})
            for sym in symbols
        ]
    return build_listed_fund_overlap_glance(
        holdings_arg, concentration_warn=conc_warn
    )


def _book_risk_report_from_portfolio(
    data_dir: Path, portfolio: dict[str, Any]
) -> dict[str, Any]:
    """Shared book_risk_report from scan marks, cost fallback (display only).

    Allocation already speaks snapshot MTM. Cost-only Book risk / Conc
    invented a quieter largest € beside that pie (xang1234 claim honesty).
    """
    from stock_checker.portfolio import fill_price_ok, long_only_quantity_ok
    from stock_checker.risk_halts import book_risk_report
    from stock_checker.trader_config import load_trader_config

    # xang1234 refuse-shadow + tradermonty #655/#916: bool/gap cash must not
    # invent calm cash 0% via _finite(True)→€0 (next-buy unreadable peer).
    # Junk qty·avg must not invent open MV / empty-wallet equity.
    cash = _curve_cash(portfolio.get("cash"))
    holdings_raw = portfolio.get("holdings") or {}
    avg = portfolio.get("avg_buy_price") or {}
    marks = _chart_scan_marks(data_dir)
    rows: list[dict[str, Any]] = []
    marked = 0.0
    if isinstance(holdings_raw, dict):
        for sym, qty in holdings_raw.items():
            if not long_only_quantity_ok(qty):
                continue
            px_raw = avg.get(sym) if isinstance(avg, dict) else None
            if not fill_price_ok(px_raw):
                continue
            q = float(qty)
            px = _chart_lot_mark(sym, float(px_raw), marks)  # type: ignore[arg-type]
            mv = q * px
            marked += mv
            rows.append({"symbol": str(sym), "market_value": mv})
    cfg = load_trader_config(data_dir)
    # Pass slots via refuse helper — int(True)→1 must not invent a 1-slot book.
    if cash is None:
        return book_risk_report(
            cash=None,  # type: ignore[arg-type]
            equity=None,  # type: ignore[arg-type]
            holdings=rows,
            max_positions=_chart_slots(cfg.get("max_positions")),
        )
    equity = cash + marked
    return book_risk_report(
        cash=cash,
        equity=equity,
        holdings=rows,
        max_positions=_chart_slots(cfg.get("max_positions")),
    )



def _next_buy_glance_from_portfolio(data_dir: Path, portfolio: dict[str, Any]) -> dict[str, Any]:
    """Suggested next-buy € from scan-mark equity (display only)."""
    from openbb_backend.desk import build_next_buy_glance
    from stock_checker.risk_halts import suggest_entry_notional
    from stock_checker.trader_config import load_trader_config

    # Same marked book as Charts Book risk / Conc — cost equity must not
    # shrink the 30% cap beside a scan-marked allocation pie.
    risk = _book_risk_report_from_portfolio(data_dir, portfolio)
    cash = _curve_cash(portfolio.get("cash"))
    open_n = risk.get("open_positions")
    if isinstance(open_n, bool) or not isinstance(open_n, int):
        open_n = 0
    # book_eur is cash + marked lots; equity_eur is holdings MV only.
    equity_raw = risk.get("book_eur")
    equity: float | None
    if cash is None:
        equity = None
    elif isinstance(equity_raw, bool) or equity_raw is None:
        equity = cash
    else:
        try:
            equity = float(equity_raw)
        except (TypeError, ValueError):
            equity = cash
    cfg = load_trader_config(data_dir)
    return build_next_buy_glance(
        suggest_entry_notional(
            cash=cash,  # type: ignore[arg-type]
            equity=equity,  # type: ignore[arg-type]
            open_positions=open_n,
            max_positions=_chart_slots(cfg.get("max_positions")),
            position_size=0.10,
        )
    )


def _soft_gate_runtime_from_config(data_dir: Path) -> dict[str, Any]:
    """Ops soft-gate toggles for soft-allow lead↔config provenance."""
    from stock_checker.trader_config import load_trader_config

    cfg = load_trader_config(data_dir)
    return {
        "regime_gate": bool(cfg.get("regime_gate", True)),
        "rs_gate": bool(cfg.get("rs_gate", True)),
        "breadth_gate": bool(cfg.get("breadth_gate", True)),
        "promote_experiment_strategy": bool(
            cfg.get("promote_experiment_strategy", False)
        ),
    }


def _entry_gates_glance_from_config(data_dir: Path) -> dict[str, Any]:
    """Regime/RS/breadth/promote on/off from Ops file (display only)."""
    from openbb_backend.desk import build_entry_gates_glance

    return build_entry_gates_glance(_soft_gate_runtime_from_config(data_dir))


def _soft_allow_glance_from_data(
    data_dir: Path,
    *,
    scan_time: str = "",
    laya_freshness: str = "",
    debate_freshness: str = "",
) -> dict[str, Any]:
    """Soft-allow glance with Ops toggles for lead↔config clash."""
    from openbb_backend.desk import build_soft_allow_glance
    from stock_checker.gate_audit import enrich_soft_allows, recent_soft_allows

    return build_soft_allow_glance(
        enrich_soft_allows(recent_soft_allows(data_dir, limit=12)),
        scan_time=scan_time,
        laya_freshness=laya_freshness,
        debate_freshness=debate_freshness,
        runtime=_soft_gate_runtime_from_config(data_dir),
    )


def _calm_streak_glance_from_data(data_dir: Path) -> dict[str, Any]:
    """Paper-calm promote-unlock line from paper_calm.json (display only)."""
    from openbb_backend.desk import build_calm_streak_glance

    calm = _load_json(data_dir / "paper_calm.json", {})
    if not isinstance(calm, dict):
        calm = {}
    # Pass raw streak/required — pre-int(True) bypassed desk bool refuse.
    return build_calm_streak_glance(
        {
            "calm_streak_days": calm.get("streak_days"),
            "calm_required_days": calm.get("required_days"),
            "calm_ready": bool(calm.get("ready_for_compose_default")),
            "calm_detail": str(calm.get("detail") or ""),
        },
        data_dir=data_dir,
    )


def _promote_ab_glance_from_data(data_dir: Path) -> dict[str, Any]:
    """Promote A/B window line from trader_config + trades (display only)."""
    from openbb_backend.desk import build_promote_ab_glance
    from stock_checker.trader_config import load_trader_config

    cfg = load_trader_config(data_dir)
    portfolio = _load_json(data_dir / "portfolio.json", {})
    if not isinstance(portfolio, dict):
        portfolio = {}
    # Usable qty·avg only — len(holdings) invents open slots from bool/gap lots.
    open_n = len(_usable_open_symbols(portfolio))
    # Raw knobs — desk/window_b already refuse bool (True→1 slot / 1h hold).
    return build_promote_ab_glance(
        {
            "promote_experiment_strategy": bool(
                cfg.get("promote_experiment_strategy", False)
            ),
            "max_positions": cfg.get("max_positions"),
            "min_hold_hours": cfg.get("min_hold_hours"),
            "fee_preset": str(cfg.get("fee_preset") or "revolut_standard"),
            "regime_gate": bool(cfg.get("regime_gate", True)),
            "rs_gate": bool(cfg.get("rs_gate", True)),
            "breadth_gate": bool(cfg.get("breadth_gate", True)),
            "ai_mode": str(cfg.get("ai_mode") or "off"),
            "ai_multi_role": bool(cfg.get("ai_multi_role", True)),
            "open_positions": open_n,
        },
        data_dir=data_dir,
        open_positions=open_n,
    )


def _promote_contract_glance_from_config(data_dir: Path) -> dict[str, Any]:
    """Promote entry-veto contract from Ops file (display only)."""
    from openbb_backend.desk import build_promote_contract_glance
    from stock_checker.trader_config import load_trader_config

    cfg = load_trader_config(data_dir)
    return build_promote_contract_glance(
        {
            "promote_experiment_strategy": bool(
                cfg.get("promote_experiment_strategy", False)
            ),
        }
    )


def _gate_roles_glance_from_config(data_dir: Path) -> dict[str, Any]:
    """Regime vs RS vs breadth role map from Ops file (A14; display only)."""
    from openbb_backend.desk import build_gate_roles_glance
    from stock_checker.trader_config import load_trader_config

    cfg = load_trader_config(data_dir)
    return build_gate_roles_glance(
        {
            "regime_gate": bool(cfg.get("regime_gate", True)),
            "rs_gate": bool(cfg.get("rs_gate", True)),
            "breadth_gate": bool(cfg.get("breadth_gate", True)),
        }
    )


def _gate_params_glance_from_config(data_dir: Path) -> dict[str, Any]:
    """Soft-gate numeric knobs from Ops file (gate-roles peer; display only)."""
    from openbb_backend.desk import build_gate_params_glance
    from stock_checker.trader_config import load_trader_config

    cfg = load_trader_config(data_dir)
    return build_gate_params_glance(
        {
            "regime_gate": bool(cfg.get("regime_gate", True)),
            "rs_gate": bool(cfg.get("rs_gate", True)),
            "breadth_gate": bool(cfg.get("breadth_gate", True)),
        }
    )


def _crypto_policy_glance_from_portfolio(
    portfolio: dict[str, Any],
    *,
    ref_eur: object = None,
    data_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Live crypto slot line from portfolio holdings (display only).

    Marked scan lots also speak Book live RR so Charts cannot stamp a silent
    ``ETH-USD`` while allocation already printed ``live RR thin``.
    """
    from openbb_backend.desk import build_crypto_policy_glance

    # Usable qty·avg only — bare keys invent crypto slot full from bool/gap
    # lots (open-slot / listed-fund / Overview peer).
    symbols = _usable_open_symbols(portfolio)
    holdings_arg: list[Any] = [{"symbol": sym} for sym in symbols]
    if data_dir is not None:
        marked = {
            str(row.get("symbol") or "").strip().upper(): row
            for row in _chart_concentration_holdings(Path(data_dir), portfolio)
            if isinstance(row, dict)
        }
        holdings_arg = [
            marked.get(str(sym).strip().upper(), {"symbol": str(sym)})
            for sym in symbols
        ]
    return build_crypto_policy_glance(holdings_arg, ref_eur=ref_eur)


def _book_limits_glance_from_config(data_dir: Path) -> dict[str, Any]:
    """Slots · min hold · fee preset from Ops file (display only)."""
    from openbb_backend.desk import build_book_limits_glance
    from stock_checker.trader_config import load_trader_config

    cfg = load_trader_config(data_dir)
    return build_book_limits_glance(
        {
            "max_positions": cfg.get("max_positions"),
            "min_hold_hours": cfg.get("min_hold_hours"),
            "fee_preset": cfg.get("fee_preset"),
        }
    )


def _loop_cadence_glance_from_config(_data_dir: Path) -> dict[str, Any]:
    """Scan / trade loop floors — match desk compose display defaults."""
    from openbb_backend.desk import build_loop_cadence_glance

    return build_loop_cadence_glance(
        {"scan_interval_min": 15, "trade_interval_min": 5}
    )


def _improve_tick_glance_from_data(
    data_dir: Path, *, scan_time: str = ""
) -> dict[str, Any]:
    """Last Cursor improve tick age — match desk overnight honesty."""
    from openbb_backend.desk import (
        _coerce_scan_interval_min_to_sec,
        build_improve_tick_glance,
    )
    from stock_checker.trader_config import load_trader_config

    cfg = load_trader_config(data_dir)
    # Refuse bool scan_interval_min — True→1m invents a fake improve/scan clash.
    return build_improve_tick_glance(
        data_dir,
        scan_time=scan_time,
        scan_interval_sec=_coerce_scan_interval_min_to_sec(
            cfg.get("scan_interval_min")
        ),
    )


def _ai_mode_glance_from_config(data_dir: Path) -> dict[str, Any]:
    """AI mode · model · multi-role + FinRobot last-known LLM class.

    Shared host ``data_dir`` (Mode A ledger does not fork AI memory).
    Same last-known unreachable as desk Ops / OpenBB ``/health`` /
    ``/portfolio_markdown`` — no live multi-candidate probe. ``ai_mode=off``
    stays quiet. Display only — not a gate.
    """
    from openbb_backend.desk import build_ai_mode_glance
    from stock_checker.ai_validate_memory import (
        ai_mode_llm_runtime_fields,
        last_llm_unreachable_detail_from_memory,
    )
    from stock_checker.trader_config import load_trader_config

    cfg = load_trader_config(data_dir)
    ai_mode = str(cfg.get("ai_mode") or "off")
    detail = (
        last_llm_unreachable_detail_from_memory(data_dir)
        if ai_mode != "off"
        else {"code": "", "at": ""}
    )
    return build_ai_mode_glance(
        {
            "ai_mode": ai_mode,
            "ai_model": cfg.get("ai_model"),
            "ai_multi_role": cfg.get("ai_multi_role", True),
            **ai_mode_llm_runtime_fields(detail),
        }
    )


def _ai_validate_scope_glance_from_config(data_dir: Path) -> dict[str, Any]:
    """AI top-N validate scope from Ops file (display only)."""
    from openbb_backend.desk import build_ai_validate_scope_glance
    from stock_checker.trader_config import load_trader_config

    cfg = load_trader_config(data_dir)
    return build_ai_validate_scope_glance({"ai_mode": cfg.get("ai_mode")})


def _ai_roles_glance_from_config(data_dir: Path) -> dict[str, Any]:
    """FinRobot multi-role contract from Ops file (display only)."""
    from openbb_backend.desk import build_ai_roles_glance
    from stock_checker.trader_config import load_trader_config

    cfg = load_trader_config(data_dir)
    return build_ai_roles_glance(
        {
            "ai_mode": cfg.get("ai_mode"),
            "ai_multi_role": cfg.get("ai_multi_role", True),
        }
    )


def _rebuy_cooldown_glance_from_data(
    data_dir: Path, *, shared_dir: Path | None = None
) -> dict[str, Any]:
    """Anti flip-flop rebuy cooldown from exit_times.json (display only)."""
    from openbb_backend.desk import build_rebuy_cooldown_glance
    from stock_checker.trader_config import load_trader_config

    # Mode A: exit_times on ledger; Ops hold floor on shared root.
    shared = _chart_shared_dir(data_dir, shared_dir)
    cfg = load_trader_config(shared)
    exit_times = _load_json(data_dir / "exit_times.json", {})
    if not isinstance(exit_times, dict):
        exit_times = {}
    # Refuse bool min_hold — True→1h invents a 1h rebuy lock.
    hold_h = _chart_hold_hours(cfg.get("min_hold_hours"))
    return build_rebuy_cooldown_glance(
        exit_times,
        cooldown_seconds=max(0.0, hold_h) * 3600.0,
    )


def _daily_loss_glance_from_data(
    data_dir: Path, portfolio: dict[str, Any]
) -> dict[str, Any]:
    """UTC-day realized vs −2% soft halt from trades.jsonl (display only)."""
    from openbb_backend.desk import build_daily_loss_glance
    from stock_checker.risk_halts import realized_pnl_for_utc_day

    # tradermonty #700/#655 / xang1234: bool/gap start must not invent €1
    # capital. Missing/bool start → None (daily-loss speaks start n/a when
    # day P&L is known — never invent calm clear / halt-% of €0 seed).
    initial = _curve_cash(portfolio.get("initial_cash"))
    return build_daily_loss_glance(realized_pnl_for_utc_day(data_dir), initial)


def _post_sl_cooldown_glance_from_data(data_dir: Path) -> dict[str, Any]:
    """Post-SL buy cooldown from last stop-loss sell (display only)."""
    from openbb_backend.desk import build_post_sl_cooldown_glance
    from stock_checker.risk_halts import latest_stop_loss_sell

    hit = latest_stop_loss_sell(data_dir)
    if hit is None:
        return build_post_sl_cooldown_glance(None, None)
    return build_post_sl_cooldown_glance(hit[0], hit[1])


def _fee_burn_glance_from_portfolio(
    data_dir: Path, portfolio: dict[str, Any]
) -> dict[str, Any]:
    """Fee-drag % of start + vs realized sell P&L (display only)."""
    from openbb_backend.desk import build_fee_burn_glance

    # tradermonty #700/#655 / xang1234: bool/gap fees·start must not invent €0
    # quiet burn (desk fees_readable=False → None fees → warn n/a). Absent
    # fees field → honest 0.0 (no drag). Missing/bool start → None (fee-burn
    # speaks start n/a when fees known — never invent calm empty / 0% seed).
    raw_fees = portfolio.get("total_fees_paid")
    if raw_fees is None:
        fees: float | None = 0.0
    else:
        fees = _curve_cash(raw_fees)
    initial = _curve_cash(portfolio.get("initial_cash"))
    trades = _load_jsonl(data_dir / "trades.jsonl")
    sells = [
        t
        for t in trades
        if isinstance(t, dict) and str(t.get("type") or "").upper() == "SELL"
    ]
    realized: float | None = None
    n_readable: int | None = None
    if sells:
        parts = [_curve_signed(t.get("profit_loss")) for t in sells]
        readable = [p for p in parts if p is not None]
        n_readable = len(readable)
        # All sells unreadable → None (do not invent flat €0 vs fees).
        # Partial readable → sum + thin · K unreadable on vs bit
        # (Overview Realized / OpenBB markdown peer).
        realized = sum(readable) if readable else None
    return build_fee_burn_glance(
        fees,
        initial,
        realized_pnl=realized,
        n_sells=len(sells),
        n_readable=n_readable,
    )


def _fee_allowance_glance_from_data(
    data_dir: Path, *, shared_dir: Path | None = None
) -> dict[str, Any]:
    """Free monthly legs left from portfolio + Ops fee preset (display only)."""
    from openbb_backend.desk import build_fee_allowance_glance
    from stock_checker.trader_config import load_trader_config

    # Mode A: allowance counters on ledger; fee preset on shared Ops.
    shared = _chart_shared_dir(data_dir, shared_dir)
    portfolio = _load_json(data_dir / "portfolio.json", {})
    if not isinstance(portfolio, dict):
        portfolio = {}
    cfg = load_trader_config(shared)
    allowance_month = str(portfolio.get("fee_allowance_month") or "")
    current_month = datetime.now(timezone.utc).strftime("%Y-%m")
    used_raw = portfolio.get("fee_allowance_used")
    if allowance_month != current_month:
        used_raw = 0
    # Raw free/used — desk _fee_allowance_int refuses bool (True→1 free leg).
    free_raw = portfolio.get("free_legs_per_month")
    if free_raw is None:
        free_raw = cfg.get("free_legs_per_month")
    return build_fee_allowance_glance(
        {
            "fee_preset": cfg.get("fee_preset") or "revolut_standard",
            "commission_rate": cfg.get("commission_rate"),
            "commission_min_eur": cfg.get("commission_min_eur"),
            "free_legs_per_month": free_raw,
            "fee_allowance_used": used_raw,
            "fee_allowance_month": current_month,
        }
    )


def _stuck_capital_glance_from_data(
    data_dir: Path, *, shared_dir: Path | None = None
) -> dict[str, Any]:
    """A15 min-hold underwater glance from portfolio + scan marks (display only)."""
    import time

    from openbb_backend.desk import (
        _coerce_entry_ts,
        _coerce_desk_mark,
        _fmt_hold,
        _prices_from_scan,
        build_stuck_capital_glance,
    )
    from stock_checker.trader_config import load_trader_config

    # Mode A: ledger lots + shared scan marks / Ops hold floor.
    shared = _chart_shared_dir(data_dir, shared_dir)
    portfolio = _load_json(data_dir / "portfolio.json", {})
    if not isinstance(portfolio, dict):
        portfolio = {}
    entry_times = _load_json(data_dir / "entry_times.json", {})
    if not isinstance(entry_times, dict):
        entry_times = {}
    opp, _pin = _load_opportunities(shared)
    cfg = load_trader_config(shared)
    # Refuse bool min_hold — True→1h invents early stuck unlock.
    min_hold_s = max(4.0, _chart_hold_hours(cfg.get("min_hold_hours"))) * 3600.0
    holdings = portfolio.get("holdings") or {}
    avg = portfolio.get("avg_buy_price") or {}
    if not isinstance(holdings, dict) or not isinstance(avg, dict):
        return build_stuck_capital_glance([])
    from stock_checker.portfolio import fill_price_ok, long_only_quantity_ok

    marks = _prices_from_scan(opp)
    now = time.time()
    stuck: list[dict[str, Any]] = []
    for sym, qty in holdings.items():
        # Bool/0/gap qty·avg must not invent 1-share / €1 stuck rows.
        if not long_only_quantity_ok(qty):
            continue
        buy_raw = avg.get(sym)
        if not fill_price_ok(buy_raw):
            continue
        q = float(qty)
        buy = float(buy_raw)
        # xang1234 refuse-shadow: cost ≠ authoritative mark. Never invent last
        # from avg (`or buy`) — unmarked lots stay out of stuck (Overview peer).
        last = _coerce_desk_mark(marks.get(str(sym)))
        if last is None or buy <= 0:
            continue
        from stock_checker.risk_halts import displayed_lot_unrealized

        basis = q * buy
        unreal = displayed_lot_unrealized(q * last, basis)
        unreal_pct = ((last - buy) / buy) * 100.0
        entry_ts = _coerce_entry_ts(entry_times.get(sym))
        if not entry_ts:
            continue
        held_s = now - entry_ts
        if held_s >= min_hold_s and unreal_pct < 0:
            stuck.append(
                {
                    "symbol": str(sym),
                    "unrealized": unreal,
                    "unrealized_pct": unreal_pct,
                    "held": _fmt_hold(held_s),
                    "held_seconds": held_s,
                    "marked": True,
                    "kind": "crypto" if "-USD" in str(sym) else "stock",
                }
            )
    return build_stuck_capital_glance(stuck)



def _book_posture_glance_from_data(
    data_dir: Path, *, shared_dir: Path | None = None
) -> dict[str, Any]:
    """Live posture slots from portfolio (no cost-flat trim guess; display only)."""
    from openbb_backend.desk import build_book_posture_glance
    from stock_checker.trader_config import load_trader_config

    # Mode A: ledger open lots + shared Ops slot/hold knobs.
    shared = _chart_shared_dir(data_dir, shared_dir)
    portfolio = _load_json(data_dir / "portfolio.json", {})
    if not isinstance(portfolio, dict):
        portfolio = {}
    cfg = load_trader_config(shared)
    # Usable qty·avg only — bool/gap avg must not invent a posture slot
    # (next-buy / book-risk / Overview peer).
    rows = [
        {"symbol": sym, "held_seconds": 0.0}
        for sym in _usable_open_symbols(portfolio)
    ]
    # Raw/slots helpers — desk posture refuse bool True→1 slot / 1h hold.
    return build_book_posture_glance(
        rows,
        max_positions=_chart_slots(cfg.get("max_positions")),
        min_hold_hours=_chart_hold_hours(cfg.get("min_hold_hours")),
        suggest_trim=False,
    )


def _min_hold_lock_glance_from_data(
    data_dir: Path, *, shared_dir: Path | None = None
) -> dict[str, Any]:
    """Open lots still inside min-hold (display only; pairs with stuck-capital)."""
    import time

    from openbb_backend.desk import _coerce_entry_ts, build_min_hold_lock_glance
    from stock_checker.portfolio import fill_price_ok, long_only_quantity_ok
    from stock_checker.trader_config import load_trader_config

    # Mode A: ledger lots + shared scan marks / Ops hold floor.
    shared = _chart_shared_dir(data_dir, shared_dir)
    portfolio = _load_json(data_dir / "portfolio.json", {})
    if not isinstance(portfolio, dict):
        portfolio = {}
    entry_times = _load_json(data_dir / "entry_times.json", {})
    if not isinstance(entry_times, dict):
        entry_times = {}
    cfg = load_trader_config(shared)
    min_hold_h = _chart_hold_hours(cfg.get("min_hold_hours"))
    # Usable qty·avg only — bool/gap avg must not invent a lock row
    # (promote A/B open count / book-posture / Overview peer).
    usable = _usable_open_symbols(portfolio)
    if not usable:
        return build_min_hold_lock_glance([], min_hold_hours=min_hold_h)
    holdings_raw = portfolio.get("holdings") or {}
    avg = portfolio.get("avg_buy_price") or {}
    marks = _chart_scan_marks(shared)
    now = time.time()
    rows: list[dict[str, Any]] = []
    for sym in usable:
        entry_ts = _coerce_entry_ts(entry_times.get(sym))
        # Missing/invalid stamp → held_seconds None (ghost / UNKNOWN hold age);
        # do not skip — bool True→1.0 must not invent ~1970 past-min-hold.
        held_s = max(0.0, now - entry_ts) if entry_ts else None
        # Scan-mark MV so free € matches the allocation pie (book-risk peer).
        # Fill cost only when that scan has no print; bool scan ≠ €1.
        mv = None
        if isinstance(holdings_raw, dict) and isinstance(avg, dict):
            qty = holdings_raw.get(sym)
            px = avg.get(sym)
            if long_only_quantity_ok(qty) and fill_price_ok(px):
                mark = _chart_lot_mark(sym, float(px), marks)  # type: ignore[arg-type]
                mv = float(qty) * mark  # type: ignore[arg-type]
        rows.append(
            {
                "symbol": sym,
                "held_seconds": held_s,
                "market_value": mv,
            }
        )
    return build_min_hold_lock_glance(rows, min_hold_hours=min_hold_h)


def _postmortem_glance_from_data(data_dir: Path) -> dict[str, Any]:
    """Newest closed-round glance from trades.jsonl (display only)."""
    from openbb_backend.desk import build_postmortem_glance
    from stock_checker.trade_postmortem import DEFAULT_LIMIT as POSTMORTEM_LIMIT
    from stock_checker.trade_postmortem import closed_rounds

    trades = _load_jsonl(data_dir / "trades.jsonl")
    return build_postmortem_glance(closed_rounds(trades, limit=POSTMORTEM_LIMIT))


def _book_learn_glance_from_data(
    data_dir: Path,
    portfolio: dict[str, Any],
    *,
    shared_dir: Path | None = None,
) -> dict[str, Any]:
    """Learn glance beside charts — leftover after fees, not a buy gate."""
    from openbb_backend.desk import _prices_from_scan
    from stock_checker.book_learn import build_book_learn_from_open_book

    # Mode A: named ledger fills + shared scan marks (Overview Learn peer).
    shared = _chart_shared_dir(data_dir, shared_dir)
    opp, _pin = _load_opportunities(shared)
    marks = _prices_from_scan(opp if isinstance(opp, dict) else {})
    trades = _load_jsonl(data_dir / "trades.jsonl")
    holdings = portfolio.get("holdings") or {}
    avg = portfolio.get("avg_buy_price") or {}
    return build_book_learn_from_open_book(
        trades,
        cash=_curve_cash(portfolio.get("cash")),
        initial=_curve_cash(portfolio.get("initial_cash")),
        holdings=holdings if isinstance(holdings, dict) else {},
        avg_buy=avg if isinstance(avg, dict) else {},
        marks=marks,
    )


def load_cached_price_bars_glance(
    data_dir: Path | str, *, account: str | None = None
) -> dict[str, Any]:
    """Relative-price bar freshness from ``chart_bars`` cache (display only).

    Charts HTML first paint must not wait on live Yahoo. Missing cache stays
    quiet (``ready`` False) so a blank book cannot look like a stale-bar warn.
    Later ``/desk/api/charts`` still refreshes series. Not a scoring veto.
    """
    from stock_checker.paper_accounts import ledger_dir, normalize_account_id

    root = Path(data_dir)
    ledger = ledger_dir(root, normalize_account_id(account))
    panels = build_price_panels(ledger, shared_dir=root, live=False)
    return attach_chart_bars_prune_to_glance(
        chart_price_bars_glance(panels),
        read_chart_bars_prune_stamp(root),
    )


def load_chart_payload(
    data_dir: Path, *, account: str | None = None
) -> dict[str, Any]:
    # Local import keeps charts free of desk module load at import time.
    from openbb_backend.desk import (
        build_breadth_glance,
        build_breakout_guard_glance,
        build_earnings_blackout_glance,
        build_equity_hours_glance,
        build_exit_policy_glance,
        glance_next_buy_ref_eur,
        build_junk_filter_glance,
        build_loss_rotation_glance,
        build_stale_rotation_glance,
        build_laya_glance,
        build_ai_debate_glance,
        build_universe_discovery_glance,
        build_atr_display_glance,
        scan_atr_census_rows,
        build_entry_slots_glance,
        build_pretrade_glance,
        build_scan_freshness,
        build_screener_opportunity_counts,
        build_session_glance,
        policy_honesty_fold_meta,
        memory_advisory_clock_tones,
    )
    from stock_checker.paper_accounts import ledger_dir, normalize_account_id
    from stock_checker.risk_halts import pretrade_status

    # Mode A dual-path (FinRobot task-ownership + desk snapshot peer):
    # ledger = portfolio/trades/entry_times; root = opp/chart_bars/Ops.
    root = Path(data_dir)
    aid = normalize_account_id(account)
    ledger = ledger_dir(root, aid)

    # xang1234 #867/#868/#869: throttled chart_bars run retention (protect
    # empty-live stamps). Desk reloads share one prune window via stamp;
    # glance speaks last removed/protected counts (silent GC ≠ honesty).
    maybe_cleanup_old_chart_bars(root)
    bars_prune = read_chart_bars_prune_stamp(root)

    opp, archive_res = _load_opportunities(root)
    scan_time = str(opp.get("scan_time") or "")
    portfolio = _load_json(ledger / "portfolio.json", {})
    if not isinstance(portfolio, dict):
        portfolio = {}
    # tradermonty #700/#655: bool/gap start must not invent €1 pretrade capital.
    initial = _curve_cash(portfolio.get("initial_cash"))
    if initial is None:
        initial = 0.0
    # Pretrade / fee-burn / day-loss read ledger trades+fees.
    pretrade_level, pretrade_notes = pretrade_status(ledger, initial_cash=initial)
    laya_tone, debate_tone = memory_advisory_clock_tones(root)
    price_panels = build_price_panels(ledger, shared_dir=root)
    # Concentration / next-buy / book-risk: portfolio from ledger, Ops on root.
    concentration_glance = _concentration_glance_from_portfolio(root, portfolio)
    listed_fund_overlap_glance = _listed_fund_overlap_glance_from_portfolio(
        portfolio, concentration_glance=concentration_glance, data_dir=root
    )
    from openbb_backend.desk import attach_concentration_funds_lean

    concentration_glance = attach_concentration_funds_lean(
        concentration_glance, listed_fund_overlap_glance
    )

    from stock_checker.stock_universe_manager import scan_coverage_from_data_dir

    coverage_pack = scan_coverage_from_data_dir(
        root,
        pulse=opp.get("stock_scan_pulse") if isinstance(opp, dict) else None,
        opportunities=opp if isinstance(opp, dict) else None,
    )

    allocation_rows = build_allocation(root, account=aid)
    allocation_open, allocation_open_pct = allocation_open_pnl_pair(
        allocation_rows
    )
    unrealized_rows = build_unrealized_curve(ledger, shared_dir=root)
    next_buy_g = _next_buy_glance_from_portfolio(root, portfolio)
    exit_ref_eur = glance_next_buy_ref_eur(next_buy_g)
    payload = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "account": aid,
        "equity": build_equity_curve(ledger, shared_dir=root),
        "unrealized": unrealized_rows,
        # Path tip alone hid current open €·% vs Allocation pie center
        # (holdings / stuck / allocation open-book peers).
        "unrealized_now_bit": unrealized_now_bit(unrealized_rows),
        "allocation": allocation_rows,
        # Book open P&L beside slice count — weight + per-sleeve €·% still hid
        # aggregate trap size (stuck-capital total € peer). € alone hid
        # book depth vs sleeve / unrealized-now €·% (speak-both-sides).
        "allocation_open_pnl": allocation_open,
        "allocation_open_pnl_pct": allocation_open_pct,
        "allocation_open_pnl_bit": allocation_open_pnl_bit(
            allocation_open, allocation_open_pct
        ),
        "prices": price_panels,
        "price_bars_glance": attach_chart_bars_prune_to_glance(
            chart_price_bars_glance(price_panels), bars_prune
        ),
        "from_buy": build_from_buy_panels(ledger, shared_dir=root),
        "breadth_glance": build_breadth_glance(
            _latest_scan_breadth_pulse(root),
            history=_scan_breadth_history_rows(root),
        ),
        # Screener Total chip already splits weight_core / weight_lean.
        # Charts had no list-count strip, so junk/dup/incomplete stayed off-page.
        "screener_counts": build_screener_opportunity_counts(opp),
        "scan_coverage_line": str(coverage_pack.get("scan_coverage_line") or ""),
        "scan_cycle_line": str(coverage_pack.get("scan_cycle_line") or ""),
        "scan_report_coverage": str(
            coverage_pack.get("scan_report_coverage") or ""
        ),
        "scan_freshness": build_scan_freshness(
            scan_time,
            archive_pin=str(archive_res.get("pin") or ""),
            archive_pin_bit=str(archive_res.get("bit") or ""),
            archive_pin_bit_core=str(
                archive_res.get("bit_core") or archive_res.get("bit") or ""
            ),
            archive_pin_lean=str(archive_res.get("pin_lean") or ""),
            archive_pin_lean_warn=bool(archive_res.get("pin_lean_warn")),
            archive_pin_warn=bool(archive_res.get("warn")),
        ),
        "pretrade_glance": build_pretrade_glance(pretrade_level, pretrade_notes),
        "next_buy_glance": next_buy_g,
        "soft_allow_glance": _soft_allow_glance_from_data(
            root,
            scan_time=scan_time,
            laya_freshness=laya_tone,
            debate_freshness=debate_tone,
        ),
        "entry_gates_glance": _entry_gates_glance_from_config(root),
        "calm_streak_glance": _calm_streak_glance_from_data(root),
        "promote_ab_glance": _promote_ab_glance_from_data(root),
        "crypto_policy_glance": _crypto_policy_glance_from_portfolio(
            portfolio,
            ref_eur=exit_ref_eur,
            data_dir=data_dir,
        ),
        "exit_policy_glance": build_exit_policy_glance(ref_eur=exit_ref_eur),
        "earnings_blackout_glance": build_earnings_blackout_glance(),
        "ai_mode_glance": _ai_mode_glance_from_config(root),
        "ai_roles_glance": _ai_roles_glance_from_config(root),
        "laya_glance": build_laya_glance(root, scan_time=scan_time),
        "ai_debate_glance": build_ai_debate_glance(root, scan_time=scan_time),
        "ai_validate_scope_glance": _ai_validate_scope_glance_from_config(root),
        "session_glance": build_session_glance(),
        "equity_hours_glance": build_equity_hours_glance(),
        "breakout_guard_glance": build_breakout_guard_glance(),
        "loss_rotation_glance": build_loss_rotation_glance(ref_eur=exit_ref_eur),
        "stale_rotation_glance": build_stale_rotation_glance(ref_eur=exit_ref_eur),
        "book_posture_glance": _book_posture_glance_from_data(
            ledger, shared_dir=root
        ),
        "junk_filter_glance": build_junk_filter_glance(),
        "universe_discovery_glance": build_universe_discovery_glance(root),
        "atr_display_glance": build_atr_display_glance(
            scan_atr_census_rows(opp)
        ),
        "entry_slots_glance": build_entry_slots_glance(),
        "promote_contract_glance": _promote_contract_glance_from_config(root),
        "gate_roles_glance": _gate_roles_glance_from_config(root),
        "gate_params_glance": _gate_params_glance_from_config(root),
        "book_limits_glance": _book_limits_glance_from_config(root),
        "rebuy_cooldown_glance": _rebuy_cooldown_glance_from_data(
            ledger, shared_dir=root
        ),
        "daily_loss_glance": _daily_loss_glance_from_data(ledger, portfolio),
        "concentration_glance": concentration_glance,
        "listed_fund_overlap_glance": listed_fund_overlap_glance,
        "post_sl_cooldown_glance": _post_sl_cooldown_glance_from_data(ledger),
        "loop_cadence_glance": _loop_cadence_glance_from_config(root),
        "improve_tick_glance": _improve_tick_glance_from_data(
            root, scan_time=scan_time
        ),
        "fee_allowance_glance": _fee_allowance_glance_from_data(
            ledger, shared_dir=root
        ),
        "fee_burn_glance": _fee_burn_glance_from_portfolio(ledger, portfolio),
        "stuck_capital_glance": _stuck_capital_glance_from_data(
            ledger, shared_dir=root
        ),
        "min_hold_lock_glance": _min_hold_lock_glance_from_data(
            ledger, shared_dir=root
        ),
        "postmortem_glance": _postmortem_glance_from_data(ledger),
        "book_learn_glance": _book_learn_glance_from_data(
            ledger, portfolio, shared_dir=root
        ),
        "book_risk_glance": _book_risk_glance_from_portfolio(root, portfolio),
        "mark_coverage": _mark_coverage_from_data(root, portfolio),
        "ledger_health": _ledger_health_from_data(ledger),
    }
    # Charts JS reads these; a missing key fell back to the static category
    # index and hid a hot fee / stale Yahoo glance inside the fold.
    meta, warn = policy_honesty_fold_meta(payload)
    payload["policy_honesty_meta"] = meta
    payload["policy_honesty_warn"] = warn
    # /desk/api already speaks this Book line. Charts JSON cannot stay silent
    # beside allocation live_rr_bit or /health live RR thin.
    from openbb_backend.desk import desk_holdings_live_rr_line

    live_rr = desk_holdings_live_rr_line(allocation_rows)
    payload["live_rr"] = live_rr
    payload["live_rr_ready"] = bool(live_rr)
    return payload
