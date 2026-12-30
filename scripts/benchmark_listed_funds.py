#!/usr/bin/env python3
"""Print fee-aware listed-fund buy-hold vs a paper start (GitHub #9).

Also prints leftover cash after five 10%-of-remaining-cash fills,
whether held listed funds have 30% room for that idle cash, Book
remaining live RR when lots are marked, and a 24h-hold fee-aware
replay that parks idle cash into held listed funds.

Network: Yahoo daily closes. Offline pytest does not call this.
Does not change the live buy path.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from stock_checker.fund_benchmark import (  # noqa: E402
    fee_aware_buy_hold_mark,
    held_fund_cap_room,
    park_idle_cash_in_held_funds,
    replay_idle_cash_fund_adds,
    sequential_cash_sizer,
)
from stock_checker.promote_ab import load_trades_jsonl  # noqa: E402

DEFAULT_SYMBOLS = ("VWCE.DE", "SXR8.DE", "SPY", "4GLD.DE")


def _shared_scan_root(portfolio: Path) -> Path:
    """Shared scan archive sits on the data root, not a named ledger."""
    ledger = portfolio.resolve().parent
    if ledger.parent.name == "accounts":
        return ledger.parent.parent
    return ledger


def _finite_closes(symbol: str, start: str, end: str) -> list[tuple[str, float]]:
    import yfinance as yf

    hist = yf.Ticker(symbol).history(start=start, end=end, auto_adjust=True)
    out: list[tuple[str, float]] = []
    if hist is None or hist.empty:
        return out
    for idx, row in hist.iterrows():
        close = float(row["Close"])
        if math.isfinite(close) and close > 0:
            out.append((str(idx.date()), close))
    return out


def _first_on_or_after(
    rows: list[tuple[str, float]], day: str
) -> tuple[str, float] | None:
    for stamp, close in rows:
        if stamp >= day:
            return stamp, close
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capital", type=float, default=100_000.0)
    parser.add_argument("--paper-start", default="2026-07-27")
    parser.add_argument("--ytd-start", default="2026-01-02")
    parser.add_argument("--end", default="2026-12-25")
    parser.add_argument("--symbols", nargs="*", default=list(DEFAULT_SYMBOLS))
    parser.add_argument(
        "--portfolio",
        default=str(_ROOT / "data" / "portfolio.json"),
        help="Paper book for cost-mark cap room (offline)",
    )
    parser.add_argument(
        "--trades",
        default=str(_ROOT / "data" / "trades.jsonl"),
        help="Paper ledger for the idle-cash add replay",
    )
    args = parser.parse_args()

    sized = sequential_cash_sizer(args.capital)
    print(
        "Cash sizer leftover after 5 fills at 10% of remaining cash "
        "(live new-trade path; not equal-slot 20%)"
    )
    if sized is None:
        print("  sizer refused")
    else:
        print(
            f"  invested €{sized['invested']:,.2f} · fees €{sized['fees']:,.2f} "
            f"· leftover cash €{sized['cash']:,.2f} ({sized['cash_pct']:.1f}%)"
        )

    port_path = Path(args.portfolio)
    if port_path.is_file():
        try:
            raw = json.loads(port_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = None
        if isinstance(raw, dict):
            cash = raw.get("cash")
            holdings = raw.get("holdings") if isinstance(raw.get("holdings"), dict) else {}
            avgs = (
                raw.get("avg_buy_price")
                if isinstance(raw.get("avg_buy_price"), dict)
                else {}
            )
            marks: dict[str, float] = {}
            equity = float(cash) if isinstance(cash, (int, float)) and not isinstance(cash, bool) else None
            if equity is not None:
                for sym, qty in holdings.items():
                    if isinstance(qty, bool) or isinstance(avgs.get(sym), bool):
                        continue
                    try:
                        marks[str(sym)] = float(qty) * float(avgs[sym])
                    except (KeyError, TypeError, ValueError):
                        continue
                    equity += marks[str(sym)]
                room = held_fund_cap_room(marks, equity)
                parked = park_idle_cash_in_held_funds(marks, cash, equity)
                print("Held listed-fund room under the 30% name cap (cost marks)")
                if room is None or parked is None:
                    print("  cap room refused")
                else:
                    print(
                        f"  funds {room['fund_n']} · combined room €{room['room']:,.2f} "
                        f"· one-name room €{room['max_one_room']:,.2f} · cash €{float(cash):,.2f}"
                    )
                    fit = "yes" if parked["held_funds_fit"] else "no"
                    one = "yes" if parked["one_name_fits"] else "no"
                    print(
                        f"  park idle cash what-if: held funds fit {fit} · "
                        f"one name fits {one} · buy fees €{parked['buy_fees']:,.2f} "
                        f"· cash left €{parked['cash_left']:,.2f}"
                    )
                    print(
                        "  Same-price park pays fees and does not reprint past "
                        "fund gains. Not a live buy rule."
                    )
            from openbb_backend.desk import ledger_file_live_rr_line

            # Live RR is current remaining reward vs scan lasts, not cost marks.
            live_rr = ledger_file_live_rr_line(raw, _shared_scan_root(port_path))
            if live_rr:
                print(f"Live RR: {live_rr}")

    print(
        "Fee-aware listed-fund buy-hold "
        "(open mark after buy fee; not a live buy rule)"
    )
    for label, day in (("paper-start", args.paper_start), ("YTD", args.ytd_start)):
        print(f"{label} from {day}")
        fetch_from = "2026-01-01" if label == "YTD" else "2026-07-24"
        for symbol in args.symbols:
            rows = _finite_closes(symbol, fetch_from, args.end)
            first = _first_on_or_after(rows, day)
            if not rows or first is None:
                print(f"  {symbol}: no finite closes")
                continue
            last_day, last_px = rows[-1]
            marked = fee_aware_buy_hold_mark(args.capital, first[1], last_px)
            if marked is None:
                print(f"  {symbol}: mark refused")
                continue
            gross = (last_px - first[1]) / first[1] * 100.0
            print(
                f"  {symbol} {first[0]} {first[1]:.4f} -> {last_day} {last_px:.4f} "
                f"gross {gross:+.2f}% · fee-aware mark {marked['ret_pct']:+.2f}% "
                f"· €{marked['mark']:,.2f}"
            )

    trades = load_trades_jsonl(args.trades)
    held = []
    port_path = Path(args.portfolio)
    if port_path.is_file():
        try:
            raw = json.loads(port_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = None
        if isinstance(raw, dict) and isinstance(raw.get("holdings"), dict):
            held = [str(sym) for sym in raw["holdings"]]
    traded = [str(row.get("symbol") or "") for row in trades]
    replay_syms = sorted({sym for sym in list(args.symbols) + held + traded if sym})
    closes: dict[str, list[tuple[str, float]]] = {}
    for symbol in replay_syms:
        closes[symbol] = _finite_closes(symbol, "2026-07-24", args.end)
    print(
        "Idle-cash add replay (24h hold, 15% cash buffer, 30% cap; "
        "daily closes; not a live buy rule)"
    )
    replay = replay_idle_cash_fund_adds(trades, closes, initial_cash=args.capital)
    if replay is None:
        print("  replay refused")
    else:
        blocked = "yes" if replay["blocked"] else "no"
        print(
            f"  live €{replay['live_equity']:,.2f} · what-if €{replay['what_equity']:,.2f} "
            f"· Δ €{replay['delta']:,.2f} ({replay['delta_pct']:+.2f}%)"
        )
        print(
            f"  adds {replay['add_n']} · unparks {replay['unpark_n']} · "
            f"extra buy fees €{replay['extra_buy_fees']:,.2f} · "
            f"extra sell fees €{replay['extra_sell_fees']:,.2f} · blocked {blocked}"
        )
        stamps = replay.get("add_stamps") or []
        notionals = replay.get("add_notionals") or []
        if stamps:
            bits = []
            for i, stamp in enumerate(stamps):
                extra = ""
                if i < len(notionals):
                    extra = f" €{float(notionals[i]):,.0f}"
                bits.append(f"{stamp}{extra}")
            print("  add clocks " + " · ".join(bits))
        print(
            "  Daily-close marks are not the scan last. A short full-book "
            "fund window is not the 151-day paper start."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
