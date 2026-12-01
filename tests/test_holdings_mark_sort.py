"""Marked MTM must rank above cost-shadow MV (xang1234 refuse-shadow)."""

from __future__ import annotations

import json
from pathlib import Path

from openbb_backend.charts import build_allocation
from openbb_backend.desk import (
    holdings_market_value_sort_key,
    load_desk_snapshot,
)


def _write_book(
    tmp: Path, portfolio: dict, opportunities: dict | None = None
) -> None:
    (tmp / "portfolio.json").write_text(json.dumps(portfolio))
    (tmp / "trades.jsonl").write_text("")
    if opportunities is not None:
        arch = tmp / "archive"
        arch.mkdir(parents=True, exist_ok=True)
        (arch / "opportunities_latest.json").write_text(json.dumps(opportunities))


def test_holdings_sort_key_marked_before_unmarked() -> None:
    marked_small = {"marked": True, "market_value": 500.0}
    unmarked_fat = {"marked": False, "market_value": 50_000.0}
    assert holdings_market_value_sort_key(marked_small) < holdings_market_value_sort_key(
        unmarked_fat
    )
    # Within marked, larger € first (tuple compares -mv).
    marked_fat = {"marked": True, "market_value": 5_000.0}
    assert holdings_market_value_sort_key(marked_fat) < holdings_market_value_sort_key(
        marked_small
    )
    # Bool/gap MV → with missing peers, never invent €1 mid-pack.
    assert holdings_market_value_sort_key({"marked": True, "market_value": True})[0] == 0
    assert holdings_market_value_sort_key({"marked": True, "market_value": True})[1] == 0.0
    assert holdings_market_value_sort_key("bad") == (1, 0.0)


def test_overview_marked_mtm_ranks_above_fat_cost_shadow(tmp_path: Path) -> None:
    """Fat unmarked cost must not steal the book strip from smaller marked MTM."""
    _write_book(
        tmp_path,
        {
            "cash": 50_000,
            "initial_cash": 100_000,
            "holdings": {"AAPL": 10, "MSFT": 100},
            "avg_buy_price": {"AAPL": 100.0, "MSFT": 200.0},
            "total_fees_paid": 0,
        },
        opportunities={
            "stock_breakouts": [
                {"symbol": "AAPL", "price": 110.0, "score": 50},
            ],
        },
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    rows = snap["holdings"]
    assert len(rows) == 2
    by_sym = {r["symbol"]: r for r in rows}
    assert by_sym["AAPL"]["marked"] is True
    assert by_sym["MSFT"]["marked"] is False
    # MSFT cost-shadow €20k > AAPL MTM €1.1k — bare sort put MSFT first.
    assert float(by_sym["MSFT"]["market_value"]) > float(by_sym["AAPL"]["market_value"])
    assert rows[0]["symbol"] == "AAPL"
    assert rows[1]["symbol"] == "MSFT"


def test_charts_allocation_marked_before_cost_shadow(tmp_path: Path) -> None:
    _write_book(
        tmp_path,
        {
            "cash": 1_000,
            "initial_cash": 100_000,
            "holdings": {"AAPL": 10, "MSFT": 100},
            "avg_buy_price": {"AAPL": 100.0, "MSFT": 200.0},
            "total_fees_paid": 0,
        },
        opportunities={
            "stock_breakouts": [
                {"symbol": "AAPL", "price": 110.0, "score": 50},
            ],
        },
    )
    rows = build_allocation(tmp_path)
    lots = [r for r in rows if r.get("kind") != "cash"]
    assert [r["symbol"] for r in lots] == ["AAPL", "MSFT"]
    # Small cash stays among marked sleeves by € (after AAPL €1.1k).
    cash = next(r for r in rows if r["symbol"] == "CASH")
    assert cash["marked"] is True
