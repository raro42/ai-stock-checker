#!/usr/bin/env python3
"""Offline paper-account leaderboard (GitHub #4 Mode A)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from openbb_backend.desk import attach_leaderboard_live_rr  # noqa: E402
from stock_checker.paper_accounts import (  # noqa: E402
    _coerce_ledger_money,
    _coerce_race_count,
    build_leaderboard,
    leaderboard_missing_share,
    shared_desk_pin,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Rank legacy + named paper books by cost-basis equity"
    )
    parser.add_argument("--data-dir", default="data", help="Data directory")
    args = parser.parse_args()
    root = Path(args.data_dir)
    rows = attach_leaderboard_live_rr(build_leaderboard(root), root)
    if not rows:
        print("No paper books found.")
        return
    print(
        "Paper leaderboard (cost-basis equity · fees shown · not live marks"
        " · live RR when marked)"
    )
    pin = shared_desk_pin(root)
    pin_bit = str(pin.get("bit") or "")
    if pin_bit:
        print(pin_bit)
    print(f"{'#':>2}  {'account':<16}  {'equity':>12}  {'cash':>12}  {'fees':>10}  {'pos':>3}  last trade")
    for i, row in enumerate(rows, 1):
        aid = row.get("account_id") or "legacy"
        if row.get("missing"):
            kind = str(row.get("ledger_status") or "missing")
            if kind not in {"missing", "damaged"}:
                kind = "missing"
            print(
                f"{i:>2}  {aid:<16}  "
                f"{kind:>12}  {'—':>12}  {'—':>10}  {'—':>3}  "
                f"{kind} ledger"
            )
            continue
        # Never float(… or 0) / int(… or 0): True→€1 / 1-pos invents race print.
        eq = _coerce_ledger_money(row.get("equity_cost"))
        cash = _coerce_ledger_money(row.get("cash"))
        fees = _coerce_ledger_money(row.get("fees"), missing_ok=True)
        pos = _coerce_race_count(row.get("open_positions"))
        eq_s = f"€{eq:>10,.2f}" if eq is not None else f"{'n/a':>12}"
        cash_s = f"€{cash:>10,.2f}" if cash is not None else f"{'n/a':>12}"
        fees_s = f"€{fees:>8,.2f}" if fees is not None else f"{'n/a':>10}"
        print(
            f"{i:>2}  {aid:<16}  "
            f"{eq_s}  {cash_s}  {fees_s}  "
            f"{pos:>3}  "
            f"{row.get('last_trade_age') or '—'}"
        )
        live_rr = str(row.get("live_rr") or "").strip()
        if row.get("live_rr_ready") is True and live_rr:
            print(f"    {live_rr}")
    share = leaderboard_missing_share(rows)
    bit = str(share.get("bit") or "")
    if bit:
        print(bit)
    lean = str(share.get("lean") or "")
    if lean:
        print(lean)


if __name__ == "__main__":
    main()
