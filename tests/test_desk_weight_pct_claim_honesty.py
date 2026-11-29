"""Overview/Book weight% must not invent 100% of book when cash is unreadable."""

from __future__ import annotations

import json
from pathlib import Path

from openbb_backend.desk import load_desk_snapshot


def _write_book(tmp: Path, portfolio: dict) -> None:
    (tmp / "portfolio.json").write_text(json.dumps(portfolio))
    (tmp / "trades.jsonl").write_text("")


def test_weight_pct_none_when_cash_bool(tmp_path: Path) -> None:
    """Bool cash → strip still €0, but never invent 100% of book / deployed."""
    _write_book(
        tmp_path,
        {
            "cash": True,
            "initial_cash": 100_000,
            "holdings": {"AAPL": 10},
            "avg_buy_price": {"AAPL": 100.0},
            "total_fees_paid": 0,
        },
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["cash"] == 0.0
    assert snap["deployed_pct"] is None
    assert snap["holdings"]
    row = snap["holdings"][0]
    assert row["symbol"] == "AAPL"
    assert row["weight_pct"] is None
    assert row["weight_bar_pct"] is None
    # Absolute sleeve € still speaks.
    assert row["market_value"] == 1000.0


def test_weight_pct_computes_when_cash_zero_readable(tmp_path: Path) -> None:
    """Honest cash=0 still weights — unreadable ≠ empty wallet."""
    _write_book(
        tmp_path,
        {
            "cash": 0,
            "initial_cash": 100_000,
            "holdings": {"AAPL": 10},
            "avg_buy_price": {"AAPL": 100.0},
            "total_fees_paid": 0,
        },
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["cash"] == 0.0
    assert snap["deployed_pct"] is not None
    assert abs(float(snap["deployed_pct"]) - 100.0) < 1e-6
    row = snap["holdings"][0]
    assert abs(float(row["weight_pct"]) - 100.0) < 1e-6
    assert abs(float(row["weight_bar_pct"]) - 100.0) < 1e-6


def test_weight_pct_split_when_cash_and_holding(tmp_path: Path) -> None:
    _write_book(
        tmp_path,
        {
            "cash": 50_000,
            "initial_cash": 100_000,
            "holdings": {"AAPL": 10},
            "avg_buy_price": {"AAPL": 5000.0},
            "total_fees_paid": 0,
        },
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert abs(float(snap["deployed_pct"]) - 50.0) < 1e-6
    row = snap["holdings"][0]
    assert abs(float(row["weight_pct"]) - 50.0) < 1e-6
