"""Holdings under-MV chip speaks € · % (stuck / from-buy peer; never invent)."""

from __future__ import annotations

import json
from pathlib import Path

from openbb_backend.desk import (
    holdings_unrealized_move_bit,
    load_desk_snapshot,
    open_book_unrealized_move_bit,
)


def test_holdings_unrealized_move_bit_euro_beside_pct() -> None:
    assert (
        holdings_unrealized_move_bit(
            {"unrealized": -2400.0, "unrealized_pct": -2.0}
        )
        == "€-2,400 · -2.0%"
    )
    assert (
        holdings_unrealized_move_bit(
            {"unrealized": 100.0, "unrealized_pct": 10.0}
        )
        == "€100 · +10.0%"
    )


def test_holdings_unrealized_move_bit_keeps_tiny_nonzero_pct() -> None:
    """A live ETH ``€-3.21`` mark must not print as a flat ``-0.0%``."""
    assert (
        holdings_unrealized_move_bit(
            {"unrealized": -3.21, "unrealized_pct": -0.0472}
        )
        == "€-3.21 · -0.05%"
    )
    assert (
        holdings_unrealized_move_bit(
            {"unrealized": 0.4, "unrealized_pct": 0.006}
        )
        == "€0.40 · +0.01%"
    )
    assert holdings_unrealized_move_bit(
        {"unrealized": 0.0, "unrealized_pct": 0.0}
    ) == "€0 · +0.0%"


def test_holdings_unrealized_move_bit_keeps_live_cents() -> None:
    """Market value already keeps cents; chips cannot round ``158.26`` to ``€158``."""
    assert (
        holdings_unrealized_move_bit(
            {"unrealized": 158.26404758549143, "unrealized_pct": 1.7317568374537307}
        )
        == "€158.26 · +1.7%"
    )
    assert (
        holdings_unrealized_move_bit(
            {"unrealized": -222.65288679966125, "unrealized_pct": -3.291886573038742}
        )
        == "€-222.65 · -3.3%"
    )
    assert (
        holdings_unrealized_move_bit({"unrealized": 0.35, "unrealized_pct": 0.01})
        == "€0.35 · +0.01%"
    )


def test_holdings_unrealized_move_bit_fallbacks() -> None:
    assert holdings_unrealized_move_bit({"unrealized": -90.0}) == "€-90"
    assert holdings_unrealized_move_bit({"unrealized_pct": -3.2}) == "-3.2%"
    assert holdings_unrealized_move_bit({}) == "n/a"
    assert holdings_unrealized_move_bit("bad") == "n/a"
    # Refuse bool invent of calm ±€0 / ±0%.
    assert (
        holdings_unrealized_move_bit(
            {"unrealized": True, "unrealized_pct": True}
        )
        == "n/a"
    )


def test_open_book_unrealized_move_bit_matches_overview_cents() -> None:
    # Holdings chips keep euro cents; book-level Charts bits match Overview.
    assert holdings_unrealized_move_bit(
        {"unrealized": -23.29, "unrealized_pct": -0.0594}
    ) == "€-23.29 · -0.1%"
    assert (
        open_book_unrealized_move_bit(
            {"unrealized": -23.29, "unrealized_pct": -0.0594}
        )
        == "€-23.29 · -0.06%"
    )
    assert open_book_unrealized_move_bit({"unrealized": True}) == "n/a"
    assert open_book_unrealized_move_bit("bad") == "n/a"


def _write_book(tmp: Path, portfolio: dict, opportunities: dict | None = None) -> None:
    (tmp / "portfolio.json").write_text(json.dumps(portfolio))
    (tmp / "trades.jsonl").write_text("")
    if opportunities is not None:
        arch = tmp / "archive"
        arch.mkdir(parents=True, exist_ok=True)
        (arch / "opportunities_latest.json").write_text(json.dumps(opportunities))


def test_snapshot_holdings_preformat_move_bit(tmp_path: Path) -> None:
    _write_book(
        tmp_path,
        {
            "cash": 50_000,
            "initial_cash": 100_000,
            "holdings": {"AAPL": 10},
            "avg_buy_price": {"AAPL": 100.0},
            "total_fees_paid": 0,
        },
        opportunities={
            "stock_breakouts": [
                {"symbol": "AAPL", "price": 110.0, "score": 50},
            ],
        },
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    row = snap["holdings"][0]
    assert row["unrealized_move"] == "€100 · +10.0%"


def test_snapshot_lot_chip_matches_displayed_mv_minus_cost(tmp_path: Path) -> None:
    """Chip P&L must equal displayed MV minus displayed cost.

    Live SPY stored unrounded ``190.8845`` which printed ``€190.88`` beside
    market value ``€8,496.60``. Displayed cost ``€8,305.71`` differs by
    ``€190.89``, which Overview Unrealized and ``/portfolio_table`` already add.
    """
    _write_book(
        tmp_path,
        {
            "cash": 50_000,
            "initial_cash": 100_000,
            "holdings": {"SPY": 11.478322717196512},
            "avg_buy_price": {"SPY": 723.6},
            "total_fees_paid": 0,
        },
        opportunities={
            "listed_funds": [
                {"symbol": "SPY", "price": 740.23, "score": 40},
            ],
        },
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    row = snap["holdings"][0]
    assert round(float(row["market_value"]), 2) == 8496.60
    assert round(float(row["cost_basis"]), 2) == 8305.71
    assert row["unrealized"] == 190.89
    assert row["unrealized_move"] == "€190.89 · +2.3%"
    assert snap["unrealized_total"] == 190.89


def test_snapshot_cost_shadow_move_bit_na(tmp_path: Path) -> None:
    _write_book(
        tmp_path,
        {
            "cash": 50_000,
            "initial_cash": 100_000,
            "holdings": {"AAPL": 10},
            "avg_buy_price": {"AAPL": 100.0},
            "total_fees_paid": 0,
        },
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["holdings"][0]["unrealized_move"] == "n/a"
