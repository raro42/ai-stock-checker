"""Measured paper-book learning from the ledger (GitHub #8; display only).

Friends asked how to learn from months of paper fills after a thin vs-start
print. This module names leftover after fees, Window A net, and tagged stop
damage. It does not add a buy gate and does not claim an edge.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Iterable, Mapping

from stock_checker.crypto_policy import is_crypto_symbol
from stock_checker.promote_ab import (
    WINDOW_A_START_UTC,
    summarize_window_trades,
)
from stock_checker.technical_indicators import _finite_signed
from stock_checker.trade_postmortem import closed_rounds

LEARN_LINE_CHARS = 96
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_TAGGED_EXITS = frozenset({"tp", "sl", "rotation", "trim"})


def _finite_money(value: object) -> float | None:
    """Finite euro amount, or None when bool/gap/NaN (never True→€1)."""
    if value is None or not _finite_signed(value):
        return None
    return float(value)  # type: ignore[arg-type]


def _eur(amount: float, *, signed: bool = False) -> str:
    if signed:
        if amount < 0:
            return f"−€{abs(amount):,.2f}"
        return f"+€{amount:,.2f}"
    if amount < 0:
        return f"−€{abs(amount):,.2f}"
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
        if is_crypto_symbol(str(row.get("symbol") or "")):
            crypto_n += 1
            crypto_pnl += pnl
        else:
            stock_n += 1
            stock_pnl += pnl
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
    }


def build_book_learn_summary(
    trades: Iterable[Mapping[str, Any]] | None,
    *,
    equity: object = None,
    initial: object = None,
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
        "equity": _finite_money(equity),
        "initial": _finite_money(initial),
        "sl_n": 0,
        "sl_pnl": 0.0,
        "tp_n": 0,
        "tp_pnl": 0.0,
        "untagged_n": 0,
        "crypto_pnl": 0.0,
        "stock_pnl": 0.0,
        "line": "",
        "lessons": "",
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
    sl = buckets["tagged"]["sl"]
    tp = buckets["tagged"]["tp"]

    parts: list[str] = []
    if ret_pct is None:
        parts.append("vs start n/a")
    else:
        parts.append(f"{ret_pct:+.1f}% vs start")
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
    line = _clip(" · ".join(parts))

    lessons: list[str] = [
        (
            f"Gross realized {_eur(realized, signed=True)} minus fees {_eur(fees)} "
            f"leaves {_eur(leftover, signed=True)}."
        )
    ]
    if ret_pct is not None:
        lessons.append(
            f"Marked book is {ret_pct:+.1f}% vs start after fees and open marks."
        )
    if window_a_net is not None:
        lessons.append(
            f"Window A (promote off) net {_eur(window_a_net, signed=True)} after "
            f"fees {_eur(float(window_a['fees']))}."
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
    lessons.append(
        "Keep 24h hold and Revolut-like fees. Measure this sample before any "
        "new buy rule. Finish promote A/B before claiming an edge."
    )

    tone = "quiet"
    if leftover <= 0 or (window_a_net is not None and window_a_net < 0):
        tone = "warn"
    elif ret_pct is not None and ret_pct < 0:
        tone = "warn"

    return {
        "ready": True,
        "trades": int(full["trades"]),
        "fees": fees,
        "realized": realized,
        "leftover": leftover,
        "window_a_net": window_a_net,
        "window_a_fees": float(window_a["fees"]) if window_a["trades"] else None,
        "ret_pct": ret_pct,
        "equity": _finite_money(equity),
        "initial": _finite_money(initial),
        "sl_n": int(sl["n"]),
        "sl_pnl": float(sl["pnl"]),
        "tp_n": int(tp["n"]),
        "tp_pnl": float(tp["pnl"]),
        "untagged_n": int(buckets["untagged_n"]),
        "crypto_pnl": float(buckets["crypto_pnl"]),
        "stock_pnl": float(buckets["stock_pnl"]),
        "line": line,
        "lessons": " ".join(lessons),
        "tone": tone,
    }


def build_book_learn_glance(
    trades: Iterable[Mapping[str, Any]] | None,
    *,
    equity: object = None,
    initial: object = None,
) -> dict[str, Any]:
    """Desk Learn glance — measured leftover, not a new entry gate."""
    summary = build_book_learn_summary(trades, equity=equity, initial=initial)
    return {
        "ready": bool(summary["ready"]),
        "tone": summary["tone"] if summary["ready"] else "flat",
        "line": summary["line"],
        "lessons": summary["lessons"],
        "leftover": summary["leftover"] if summary["ready"] else None,
        "window_a_net": summary["window_a_net"],
        "ret_pct": summary["ret_pct"],
        "fees": summary["fees"] if summary["ready"] else None,
        "untagged_n": summary["untagged_n"],
        "sl_n": summary["sl_n"],
    }
