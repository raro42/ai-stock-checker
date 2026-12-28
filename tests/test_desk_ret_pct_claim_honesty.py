"""Overview ret_pct must not invent calm +0.00% when start capital is missing."""

from __future__ import annotations

import json
from pathlib import Path

from openbb_backend.desk import load_desk_snapshot, ret_vs_start_bit


def _write_book(tmp: Path, portfolio: dict) -> None:
    (tmp / "portfolio.json").write_text(json.dumps(portfolio))
    (tmp / "trades.jsonl").write_text("")


def test_ret_vs_start_bit_euro_beside_pct() -> None:
    """Unrealized already prints ``€+389.72``; unsigned vs-start hid that print."""
    assert ret_vs_start_bit(10_000.0, 10.0) == "€+10,000 · +10.00% vs start"
    assert ret_vs_start_bit(-48_500.0, -48.5) == "€-48,500 · -48.50% vs start"
    assert ret_vs_start_bit(250.0) == "€+250 vs start"
    assert ret_vs_start_bit(None, -3.2) == "-3.20% vs start"
    assert ret_vs_start_bit(744.15, 0.74415) == "€+744.15 · +0.74% vs start"
    assert ret_vs_start_bit(720.44, 0.72044) == "€+720.44 · +0.72% vs start"
    assert "€720 ·" not in ret_vs_start_bit(720.44, 0.72044)
    assert "€720.44 ·" not in ret_vs_start_bit(720.44, 0.72044)
    assert ret_vs_start_bit(0.35) == "€+0.35 vs start"
    assert ret_vs_start_bit(-48_500.12, -48.50012) == "€-48,500.12 · -48.50% vs start"
    assert ret_vs_start_bit(None, -0.00374) == "-0.004% vs start"
    assert ret_vs_start_bit(None, None) == ""
    assert ret_vs_start_bit(True, True) == ""  # type: ignore[arg-type]


def test_ret_pct_none_when_initial_missing(tmp_path: Path) -> None:
    _write_book(
        tmp_path,
        {"cash": 100_000, "holdings": {}, "avg_buy_price": {}, "total_fees_paid": 0},
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["initial"] is None
    assert snap["ret_pct"] is None
    assert snap["ret_eur"] is None
    assert snap["ret_vs_start_bit"] == ""
    assert snap["equity"] == 100_000.0


def test_ret_pct_none_when_initial_bool(tmp_path: Path) -> None:
    _write_book(
        tmp_path,
        {
            "cash": 50_000,
            "initial_cash": True,
            "holdings": {},
            "avg_buy_price": {},
            "total_fees_paid": 0,
        },
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["initial"] is None
    assert snap["ret_pct"] is None
    assert snap["ret_eur"] is None
    assert snap["ret_vs_start_bit"] == ""


def test_ret_pct_computes_when_initial_ok(tmp_path: Path) -> None:
    _write_book(
        tmp_path,
        {
            "cash": 110_000,
            "initial_cash": 100_000,
            "holdings": {},
            "avg_buy_price": {},
            "total_fees_paid": 0,
        },
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["initial"] == 100_000.0
    assert snap["ret_pct"] is not None
    assert abs(float(snap["ret_pct"]) - 10.0) < 1e-9
    assert snap["ret_eur"] == 10_000.0
    assert snap["ret_vs_start_bit"] == "€+10,000 · +10.00% vs start"


def test_ret_pct_none_when_all_cost_shadow(tmp_path: Path) -> None:
    """Open lots + no scan/live marks → n/a vs start, not calm +0.00% from cost.

    cash+cost ≈ initial invents flat MTM beside unrealized n/a (xang1234 refuse-shadow).
    """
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
    assert snap["holdings"]
    assert snap["holdings"][0]["marked"] is False
    assert snap["unrealized_pct"] is None
    assert snap["ret_pct"] is None
    assert snap["ret_eur"] is None
    assert snap["ret_vs_start_bit"] == ""


def test_ret_pct_computes_when_scan_marked(tmp_path: Path) -> None:
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "cash": 50_000,
                "initial_cash": 100_000,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 100.0},
                "total_fees_paid": 0,
            }
        )
    )
    (tmp_path / "trades.jsonl").write_text("")
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "stock_breakouts": [
                    {"symbol": "AAPL", "price": 150.0, "score": 50},
                ],
            }
        )
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["holdings"][0]["marked"] is True
    # equity = 50k cash + 10*150 = 51500 → −48.5% / −€48.5k vs 100k
    assert snap["ret_pct"] is not None
    assert abs(float(snap["ret_pct"]) - ((51_500 / 100_000) - 1) * 100) < 1e-9
    assert snap["ret_eur"] == -48_500.0
    assert snap["ret_vs_start_bit"] == "€-48,500 · -48.50% vs start"
