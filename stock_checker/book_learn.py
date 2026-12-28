"""Measured paper-book learning from the ledger (GitHub #8/#9; display only).

Friends asked how to learn from months of paper fills after a thin vs-start
print. This module names leftover after fees, Window A net, tagged stop
damage, cash idle, and good vs bad closes. It does not add a buy gate and
does not claim an edge.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

from stock_checker.crypto_policy import is_crypto_symbol
from stock_checker.promote_ab import (
    WINDOW_A_START_UTC,
    summarize_window_trades,
)
from stock_checker.risk_halts import (
    format_plus_signed_euro_ascii,
    format_pp,
    format_vs_start_pct,
)
from stock_checker.technical_indicators import _finite_signed
from stock_checker.trade_postmortem import closed_rounds

LEARN_LINE_CHARS = 140
LAYA_LESSON_CHARS = 220
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_TAGGED_EXITS = frozenset({"tp", "sl", "rotation", "trim"})


def _finite_money(value: object) -> float | None:
    """Finite euro amount, or None when bool/gap/NaN (never True→€1)."""
    if value is None or not _finite_signed(value):
        return None
    return float(value)  # type: ignore[arg-type]


def _eur(amount: float, *, signed: bool = False) -> str:
    """Unsigned fees stay ``€1,901.83``. Signed leftover / Window A / SL /
    close P&L speak Overview Realized, last-exit, and Book fills
    (``€+2,200.03`` / ``€-1,018.41``). ``+€298.20`` / ``−€156.93`` hid that
    print beside Overview ``€+2,200.03``.
    """
    if signed:
        return f"€{amount:+,.2f}"
    if amount < 0:
        return f"€-{abs(amount):,.2f}"
    return f"€{amount:,.2f}"


def _clip(text: str, ceiling: int = LEARN_LINE_CHARS) -> str:
    if len(text) <= ceiling:
        return text
    if ceiling <= 1:
        return "…"[:ceiling]
    return text[: ceiling - 1] + "…"


def _pct_vs_start(equity: object, initial: object) -> float | None:
    eq = _finite_money(equity)
    start = _finite_money(initial)
    if eq is None or start is None or start <= 0:
        return None
    return (eq - start) / start * 100.0


def _eur_vs_start(equity: object, initial: object) -> float | None:
    eq = _finite_money(equity)
    start = _finite_money(initial)
    if eq is None or start is None or start <= 0:
        return None
    return eq - start


def _vs_start_bit(equity: object, initial: object) -> str:
    """Learn vs-start — Overview hero euro when both readable.

    Overview already prints ``€+716.68 · +0.72% vs start`` while Learn
    still stamped percent-only ``+0.72% vs start``. Cost-only / bool
    equity stays ``vs start n/a``.
    """
    ret_pct = _pct_vs_start(equity, initial)
    if ret_pct is None:
        return "vs start n/a"
    ret_eur = _eur_vs_start(equity, initial)
    pct = format_vs_start_pct(ret_pct)
    if ret_eur is None:
        return f"{pct} vs start"
    return f"{format_plus_signed_euro_ascii(ret_eur)} · {pct} vs start"


def _trade_list(trades: Iterable[Mapping[str, Any]] | None) -> list[dict[str, Any]]:
    if not trades:
        return []
    out: list[dict[str, Any]] = []
    for row in trades:
        if isinstance(row, Mapping):
            out.append(dict(row))
    return out


def _exit_buckets(trades: list[dict[str, Any]]) -> dict[str, Any]:
    rounds = closed_rounds(trades, limit=0)
    tagged: dict[str, dict[str, float | int]] = {
        name: {"n": 0, "pnl": 0.0} for name in sorted(_TAGGED_EXITS)
    }
    untagged_n = 0
    untagged_pnl = 0.0
    skipped_n = 0
    crypto_pnl = 0.0
    stock_pnl = 0.0
    crypto_n = 0
    stock_n = 0
    wins_n = 0
    losses_n = 0
    win_pnl = 0.0
    loss_pnl = 0.0
    best_symbol = ""
    best_pnl: float | None = None
    worst_symbol = ""
    worst_pnl: float | None = None
    for row in rounds:
        reason = str(row.get("exit_reason") or "").strip().lower()
        pnl = _finite_money(row.get("profit_loss"))
        skipped = str(row.get("accounting") or "") == "skipped" or reason in {
            "unmatched",
            "unobserved",
        }
        if skipped or pnl is None:
            skipped_n += 1
            continue
        if reason in tagged:
            tagged[reason]["n"] = int(tagged[reason]["n"]) + 1
            tagged[reason]["pnl"] = float(tagged[reason]["pnl"]) + pnl
        else:
            untagged_n += 1
            untagged_pnl += pnl
        symbol = str(row.get("symbol") or "").strip()
        if is_crypto_symbol(symbol):
            crypto_n += 1
            crypto_pnl += pnl
        else:
            stock_n += 1
            stock_pnl += pnl
        if pnl > 0:
            wins_n += 1
            win_pnl += pnl
        elif pnl < 0:
            losses_n += 1
            loss_pnl += pnl
        if best_pnl is None or pnl > best_pnl:
            best_pnl = pnl
            best_symbol = symbol
        if worst_pnl is None or pnl < worst_pnl:
            worst_pnl = pnl
            worst_symbol = symbol
    return {
        "tagged": tagged,
        "untagged_n": untagged_n,
        "untagged_pnl": untagged_pnl,
        "skipped_n": skipped_n,
        "crypto_n": crypto_n,
        "crypto_pnl": crypto_pnl,
        "stock_n": stock_n,
        "stock_pnl": stock_pnl,
        "closes": crypto_n + stock_n,
        "wins_n": wins_n,
        "losses_n": losses_n,
        "win_pnl": win_pnl,
        "loss_pnl": loss_pnl,
        "best_symbol": best_symbol,
        "best_pnl": best_pnl,
        "worst_symbol": worst_symbol,
        "worst_pnl": worst_pnl,
    }


def _first_trade_day(trades: list[dict[str, Any]]) -> str:
    """YYYY-MM-DD of the first ledger fill, or empty."""
    for row in trades:
        stamp = str(row.get("timestamp") or "").strip()
        if len(stamp) >= 10 and stamp[4] == "-" and stamp[7] == "-":
            return stamp[:10]
    return ""


def _cash_share_pct(cash: object, equity: object) -> float | None:
    cash_v = _finite_money(cash)
    eq = _finite_money(equity)
    if cash_v is None or eq is None or eq <= 0:
        return None
    return cash_v / eq * 100.0


def _open_fund_marks(
    holdings: Iterable[Mapping[str, Any]] | None,
) -> tuple[int, float | None]:
    """Marked listed-fund open P&L. Unmarked lots stay out."""
    from stock_checker.listed_funds import is_listed_fund

    if not holdings:
        return 0, None
    n = 0
    pnl = 0.0
    for row in holdings:
        if not isinstance(row, Mapping):
            continue
        if not is_listed_fund(str(row.get("symbol") or "")):
            continue
        mark = _finite_money(row.get("unrealized"))
        if mark is None:
            continue
        n += 1
        pnl += mark
    if n <= 0:
        return 0, None
    return n, pnl


def build_book_learn_summary(
    trades: Iterable[Mapping[str, Any]] | None,
    *,
    equity: object = None,
    initial: object = None,
    cash: object = None,
    holdings: Iterable[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Fee leftover, Window A net, and tagged exits from the paper ledger."""
    rows = _trade_list(trades)
    empty = {
        "ready": False,
        "trades": 0,
        "fees": 0.0,
        "realized": 0.0,
        "leftover": 0.0,
        "window_a_net": None,
        "window_a_fees": None,
        "ret_pct": None,
        "ret_eur": None,
        "equity": _finite_money(equity),
        "initial": _finite_money(initial),
        "cash": _finite_money(cash),
        "cash_pct": None,
        "sl_n": 0,
        "sl_pnl": 0.0,
        "tp_n": 0,
        "tp_pnl": 0.0,
        "untagged_n": 0,
        "crypto_pnl": 0.0,
        "stock_pnl": 0.0,
        "wins_n": 0,
        "losses_n": 0,
        "win_pnl": 0.0,
        "loss_pnl": 0.0,
        "best_symbol": "",
        "best_pnl": None,
        "worst_symbol": "",
        "worst_pnl": None,
        "fund_n": 0,
        "fund_pnl": None,
        "line": "",
        "lessons": "",
        "laya_lesson": "",
        "tone": "flat",
    }
    if not rows:
        return empty

    full = summarize_window_trades(rows, start=_EPOCH)
    window_a = summarize_window_trades(rows, start=WINDOW_A_START_UTC)
    buckets = _exit_buckets(rows)
    leftover = float(full["net_after_all_fees"])
    fees = float(full["fees"])
    realized = float(full["realized_pnl"])
    window_a_net = float(window_a["net_after_all_fees"]) if window_a["trades"] else None
    ret_pct = _pct_vs_start(equity, initial)
    ret_eur = _eur_vs_start(equity, initial)
    cash_pct = _cash_share_pct(cash, equity)
    fund_n, fund_pnl = _open_fund_marks(holdings)
    sl = buckets["tagged"]["sl"]
    tp = buckets["tagged"]["tp"]

    parts: list[str] = [_vs_start_bit(equity, initial)]
    parts.append(f"leftover {_eur(leftover, signed=True)}")
    parts.append(f"fees {_eur(fees)}")
    if window_a_net is None:
        parts.append("Window A n/a")
    else:
        parts.append(f"Window A {_eur(window_a_net, signed=True)}")
    if int(sl["n"]) > 0:
        parts.append(f"SL {_eur(float(sl['pnl']), signed=True)}")
    elif int(buckets["untagged_n"]) > 0:
        parts.append(f"{int(buckets['untagged_n'])} untagged exits")
    if cash_pct is not None:
        parts.append(f"cash {format_pp(cash_pct)}%")
    if int(buckets["wins_n"]) or int(buckets["losses_n"]):
        parts.append(f"{int(buckets['wins_n'])}W/{int(buckets['losses_n'])}L")
    line = _clip(" · ".join(parts))

    lessons: list[str] = [
        (
            f"Gross realized {_eur(realized, signed=True)} minus fees {_eur(fees)} "
            f"leaves {_eur(leftover, signed=True)}."
        )
    ]
    if ret_pct is not None:
        marked = _vs_start_bit(equity, initial)
        lessons.append(
            f"Marked book is {marked} after fees and open marks."
        )
    first_day = _first_trade_day(rows)
    if first_day:
        lessons.append(
            f"Paper fills start {first_day}. A listed-fund YTD print is not "
            "this paper window."
        )
    lessons.append(
        "Five slots at 10% of remaining cash leave about 59% idle. Deployed "
        "near 40% is that leftover, not a target allocation. Stay with this "
        "cash. Investing more is a live buy-path change. A 30% "
        "cap on one name cannot park that cash; held listed funds together "
        "can still have room. Parking cash today pays a buy fee and does "
        "not reprint past fund gains. A 24h-hold idle-cash replay is not "
        "a live buy rule."
    )
    if cash_pct is not None:
        lessons.append(
            f"Cash is {format_pp(cash_pct)}% of the marked book. Idle cash does not "
            "track a fully invested listed-fund sleeve."
        )
    if window_a_net is not None:
        lessons.append(
            f"Window A (promote off) net {_eur(window_a_net, signed=True)} after "
            f"fees {_eur(float(window_a['fees']))}."
        )
    if int(buckets["wins_n"]) or int(buckets["losses_n"]):
        lessons.append(
            f"Closed rounds {int(buckets['wins_n'])} wins · "
            f"{_eur(float(buckets['win_pnl']), signed=True)}; "
            f"{int(buckets['losses_n'])} losses · "
            f"{_eur(float(buckets['loss_pnl']), signed=True)}."
        )
    if buckets["best_symbol"] and buckets["best_pnl"] is not None:
        lessons.append(
            f"Best close {buckets['best_symbol']} "
            f"{_eur(float(buckets['best_pnl']), signed=True)}; "
            f"worst {buckets['worst_symbol']} "
            f"{_eur(float(buckets['worst_pnl']), signed=True)}."
        )
    if int(sl["n"]) > 0 or int(tp["n"]) > 0:
        lessons.append(
            f"Tagged stops {int(sl['n'])} · {_eur(float(sl['pnl']), signed=True)}; "
            f"tagged takes {int(tp['n'])} · {_eur(float(tp['pnl']), signed=True)}."
        )
    if int(buckets["untagged_n"]) > 0:
        lessons.append(
            f"{int(buckets['untagged_n'])} older closes have no exit tag, so they "
            "cannot teach current exit_policy."
        )
    if buckets["closes"]:
        lessons.append(
            f"Close P&L crypto {_eur(float(buckets['crypto_pnl']), signed=True)} · "
            f"stock {_eur(float(buckets['stock_pnl']), signed=True)}."
        )
    if fund_n and fund_pnl is not None:
        lessons.append(
            f"Open listed funds {fund_n} · {_eur(fund_pnl, signed=True)} from buy. "
            "A late fund entry cannot reprint a year the book sat elsewhere."
        )
    lessons.append(
        "Keep 24h hold and Revolut-like fees. Measure this sample before any "
        "new buy rule. Finish promote A/B before claiming an edge."
    )

    tone = "quiet"
    if leftover <= 0 or (window_a_net is not None and window_a_net < 0):
        tone = "warn"
    elif ret_pct is not None and ret_pct < 0:
        tone = "warn"
    elif cash_pct is not None and cash_pct >= 50.0:
        tone = "warn"

    summary = {
        "ready": True,
        "trades": int(full["trades"]),
        "fees": fees,
        "realized": realized,
        "leftover": leftover,
        "window_a_net": window_a_net,
        "window_a_fees": float(window_a["fees"]) if window_a["trades"] else None,
        "ret_pct": ret_pct,
        "ret_eur": ret_eur,
        "equity": _finite_money(equity),
        "initial": _finite_money(initial),
        "cash": _finite_money(cash),
        "cash_pct": cash_pct,
        "sl_n": int(sl["n"]),
        "sl_pnl": float(sl["pnl"]),
        "tp_n": int(tp["n"]),
        "tp_pnl": float(tp["pnl"]),
        "untagged_n": int(buckets["untagged_n"]),
        "crypto_pnl": float(buckets["crypto_pnl"]),
        "stock_pnl": float(buckets["stock_pnl"]),
        "wins_n": int(buckets["wins_n"]),
        "losses_n": int(buckets["losses_n"]),
        "win_pnl": float(buckets["win_pnl"]),
        "loss_pnl": float(buckets["loss_pnl"]),
        "best_symbol": str(buckets["best_symbol"] or ""),
        "best_pnl": buckets["best_pnl"],
        "worst_symbol": str(buckets["worst_symbol"] or ""),
        "worst_pnl": buckets["worst_pnl"],
        "fund_n": fund_n,
        "fund_pnl": fund_pnl,
        "line": line,
        "lessons": " ".join(lessons),
        "laya_lesson": "",
        "tone": tone,
    }
    summary["laya_lesson"] = build_laya_ledger_lesson(summary)
    return summary


def build_laya_ledger_lesson(summary: Mapping[str, Any] | None) -> str:
    """Compact paper-ledger lesson for LAYA state. Advisory only."""
    if not summary or not summary.get("ready"):
        return ""
    bits: list[str] = []
    wins = int(summary.get("wins_n") or 0)
    losses = int(summary.get("losses_n") or 0)
    if wins or losses:
        bits.append(f"{wins}W/{losses}L")
    crypto = _finite_money(summary.get("crypto_pnl"))
    stock = _finite_money(summary.get("stock_pnl"))
    if crypto is not None and stock is not None and (wins or losses):
        bits.append(f"crypto {_eur(crypto, signed=True)}")
        bits.append(f"stock {_eur(stock, signed=True)}")
    sl_n = int(summary.get("sl_n") or 0)
    sl_pnl = _finite_money(summary.get("sl_pnl"))
    if sl_n and sl_pnl is not None:
        bits.append(f"SL {_eur(sl_pnl, signed=True)}")
    cash_pct = summary.get("cash_pct")
    if cash_pct is not None and _finite_signed(cash_pct):
        bits.append(f"cash {format_pp(float(cash_pct))}%")
    worst = str(summary.get("worst_symbol") or "").strip()
    worst_pnl = _finite_money(summary.get("worst_pnl"))
    if worst and worst_pnl is not None and worst_pnl < 0:
        bits.append(f"worst {worst} {_eur(worst_pnl, signed=True)}")
    if not bits:
        return ""
    text = (
        "Ledger lesson (paper, not a gate): "
        + " · ".join(bits)
        + ". YTD ≠ paper start. 10% cash sizer. "
        "Prefer HOLD on weak chase after fees."
    )
    return _clip(text, LAYA_LESSON_CHARS)


def _load_json_object(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def laya_lesson_from_data_dir(data_dir: object) -> str:
    """Read the paper ledger and return a LAYA lesson, or empty."""
    from stock_checker.promote_ab import load_trades_jsonl

    root = Path(str(data_dir or "data"))
    trades = load_trades_jsonl(root / "trades.jsonl")
    if not trades:
        return ""
    port = _load_json_object(root / "portfolio.json")
    cash = _finite_money(port.get("cash"))
    initial = _finite_money(port.get("initial_cash"))
    equity = None
    holdings_rows: list[dict[str, Any]] = []
    raw_holdings = port.get("holdings")
    avgs = port.get("avg_buy_price") if isinstance(port.get("avg_buy_price"), dict) else {}
    if cash is not None and isinstance(raw_holdings, dict):
        equity = cash
        for sym, qty in raw_holdings.items():
            q = _finite_money(qty)
            px = _finite_money(avgs.get(sym) if isinstance(avgs, dict) else None)
            if q is None or px is None:
                equity = None
                holdings_rows = []
                break
            equity += q * px
            holdings_rows.append({"symbol": str(sym), "unrealized": None})
    summary = build_book_learn_summary(
        trades,
        equity=equity,
        initial=initial,
        cash=cash,
        holdings=holdings_rows,
    )
    return str(summary.get("laya_lesson") or "")


def build_book_learn_glance(
    trades: Iterable[Mapping[str, Any]] | None,
    *,
    equity: object = None,
    initial: object = None,
    cash: object = None,
    holdings: Iterable[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Desk Learn glance — measured leftover, not a new entry gate."""
    summary = build_book_learn_summary(
        trades,
        equity=equity,
        initial=initial,
        cash=cash,
        holdings=holdings,
    )
    return {
        "ready": bool(summary["ready"]),
        "tone": summary["tone"] if summary["ready"] else "flat",
        "line": summary["line"],
        "lessons": summary["lessons"],
        "leftover": summary["leftover"] if summary["ready"] else None,
        "window_a_net": summary["window_a_net"],
        "ret_pct": summary["ret_pct"],
        "ret_eur": summary["ret_eur"],
        "fees": summary["fees"] if summary["ready"] else None,
        "untagged_n": summary["untagged_n"],
        "sl_n": summary["sl_n"],
        "cash_pct": summary["cash_pct"],
        "wins_n": summary["wins_n"],
        "losses_n": summary["losses_n"],
    }


def _scan_mark(marks: Mapping[str, Any] | None, symbol: object) -> float | None:
    """Readable scan last only. Bool/gap scan ≠ €1 and ≠ fill-cost P&L."""
    if not isinstance(marks, Mapping):
        return None
    raw = marks.get(symbol)  # type: ignore[arg-type]
    if raw is None:
        raw = marks.get(str(symbol).upper())
    last = _finite_money(raw)
    if last is None or last <= 0.0:
        return None
    return last


def build_book_learn_from_open_book(
    trades: Iterable[Mapping[str, Any]] | None,
    *,
    cash: object = None,
    initial: object = None,
    holdings: Mapping[str, Any] | None = None,
    avg_buy: Mapping[str, Any] | None = None,
    marks: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Charts / OpenBB Learn glance from ledger lots and scan marks.

    Overview already names leftover after fees. Sibling screens must not
    hide that strip. Vs-start uses scan-marked equity when any lot has a
    print; a cost-only open book stays vs-start silent. Display only.
    """
    from stock_checker.portfolio import fill_price_ok, long_only_quantity_ok

    cash_v = _finite_money(cash)
    start = _finite_money(initial)
    lots: list[dict[str, Any]] = []
    book = 0.0
    n_marked = 0
    n_pos = 0
    hold_map = holdings if isinstance(holdings, Mapping) else {}
    avg_map = avg_buy if isinstance(avg_buy, Mapping) else {}
    for sym, qty in hold_map.items():
        if not long_only_quantity_ok(qty):
            continue
        buy_raw = avg_map.get(sym)
        if buy_raw is None:
            buy_raw = avg_map.get(str(sym).upper())
        if not fill_price_ok(buy_raw):
            continue
        q = float(qty)  # type: ignore[arg-type]
        buy = float(buy_raw)  # type: ignore[arg-type]
        n_pos += 1
        last = _scan_mark(marks, sym)
        hold: dict[str, Any] = {"symbol": str(sym), "unrealized": None}
        if last is not None:
            book += q * last
            n_marked += 1
            hold["unrealized"] = q * (last - buy)
        else:
            book += q * buy
        lots.append(hold)

    equity: float | None = None
    vs_equity: float | None = None
    if cash_v is not None:
        equity = cash_v + book
        if n_pos > 0 and n_marked == 0:
            vs_equity = None
        else:
            vs_equity = equity
    glance = build_book_learn_glance(
        trades,
        equity=vs_equity,
        initial=start,
        cash=cash_v,
        holdings=lots,
    )
    # Cost-only vs-start stays n/a, but cash share still uses the cost book.
    if (
        glance.get("ready")
        and glance.get("cash_pct") is None
        and cash_v is not None
        and equity is not None
        and equity > 0.0
    ):
        cash_pct = cash_v / equity * 100.0
        glance = dict(glance)
        glance["cash_pct"] = cash_pct
        line = str(glance.get("line") or "")
        bit = f"cash {format_pp(cash_pct)}%"
        if bit not in line and line:
            glance["line"] = _clip(f"{line} · {bit}")
    return glance
