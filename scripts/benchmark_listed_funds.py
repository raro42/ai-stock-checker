#!/usr/bin/env python3
"""Print fee-aware listed-fund buy-hold vs a paper start (GitHub #9).

Network: Yahoo daily closes. Offline pytest does not call this.
Does not change the live buy path.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from stock_checker.fund_benchmark import fee_aware_buy_hold_mark  # noqa: E402

DEFAULT_SYMBOLS = ("VWCE.DE", "SXR8.DE", "SPY", "4GLD.DE")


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
    args = parser.parse_args()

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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
