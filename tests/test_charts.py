#!/usr/bin/env python3
"""Offline tests for desk chart series."""

import json
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

from openbb_backend.charts import build_equity_curve, load_chart_payload


def _seed(data: Path) -> None:
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 80000,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 100},
                "total_fees_paid": 1,
            }
        )
    )
    (data / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-07-20 10:00:00",
                "type": "BUY",
                "symbol": "AAPL",
                "quantity": 10,
                "price": 100,
                "commission": 1,
                "cash_remaining": 89999,
            }
        )
        + "\n"
    )
    (data / "archive").mkdir(parents=True, exist_ok=True)
    (data / "archive" / "opportunities_latest.json").write_text("{}")


def test_equity_curve_from_fills(tmp_path: Path, monkeypatch):
    _seed(tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    pts = build_equity_curve(tmp_path)
    assert len(pts) >= 2
    assert pts[0]["equity"] == 100000
    assert pts[1]["label"].startswith("BUY")


def test_equity_curve_refuses_missing_initial(tmp_path: Path):
    """xang1234 refuse-shadow: missing/bool start must not invent €0 equity path.

    Overview ret_pct peer — empty curve (Charts empty copy), never a calm
    wiped-book start at €0 when initial_cash is absent or bool.
    """
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "cash": 80000,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 100},
            }
        )
    )
    (tmp_path / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-07-20 10:00:00",
                "type": "BUY",
                "symbol": "AAPL",
                "quantity": 10,
                "price": 100,
                "commission": 1,
                "cash_remaining": 89999,
            }
        )
        + "\n"
    )
    assert build_equity_curve(tmp_path) == []

    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": True,
                "cash": 80000,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 100},
            }
        )
    )
    assert build_equity_curve(tmp_path) == []


def test_equity_curve_allows_honest_zero_initial(tmp_path: Path):
    """Real initial_cash=0 still charts — refuse missing/bool, not zero."""
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 0,
                "cash": 0,
                "holdings": {},
                "avg_buy_price": {},
            }
        )
    )
    (tmp_path / "trades.jsonl").write_text("")
    pts = build_equity_curve(tmp_path)
    assert len(pts) == 1
    assert pts[0]["equity"] == 0.0
    assert pts[0]["label"] == "start"


def test_allocation_refuses_invalid_holdings_values(tmp_path: Path, monkeypatch):
    """Bool/gap allocation must not invent €1 pie slices or a calm €0 CASH sleeve."""
    from openbb_backend.charts import build_allocation

    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": True,  # refuse invent €1 / calm €0 cash sleeve
                "holdings": {"AAPL": 10, "BAD": True},
                "avg_buy_price": {"AAPL": 100, "BAD": 50},
                "total_fees_paid": 0,
            }
        )
    )
    (tmp_path / "trades.jsonl").write_text("")
    (tmp_path / "archive").mkdir(parents=True, exist_ok=True)
    (tmp_path / "archive" / "opportunities_latest.json").write_text("{}")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    rows = build_allocation(tmp_path)
    by_sym = {r["symbol"]: r for r in rows}
    assert "BAD" not in by_sym
    assert by_sym["AAPL"]["value"] == 1000.0
    # Bool cash → omit CASH; absolute € stays; never invent 100% of book.
    assert "CASH" not in by_sym
    assert by_sym["AAPL"]["weight_pct"] is None
    assert by_sym["AAPL"]["weight_bit"] is None


def test_allocation_honest_zero_cash_still_charts(tmp_path: Path, monkeypatch):
    """Honest cash=0 still speaks a CASH sleeve — unreadable ≠ empty wallet."""
    from openbb_backend.charts import build_allocation

    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 0,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 100},
                "total_fees_paid": 0,
            }
        )
    )
    (tmp_path / "trades.jsonl").write_text("")
    (tmp_path / "archive").mkdir(parents=True, exist_ok=True)
    (tmp_path / "archive" / "opportunities_latest.json").write_text("{}")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    rows = build_allocation(tmp_path)
    by_sym = {r["symbol"]: r for r in rows}
    assert by_sym["CASH"]["value"] == 0.0
    assert by_sym["CASH"]["weight_pct"] == 0.0
    assert by_sym["CASH"]["weight_bit"] == "0.0%"
    assert abs(by_sym["AAPL"]["weight_pct"] - 100.0) < 1e-6
    assert by_sym["AAPL"]["weight_bit"] == "100.0%"
    # Cost-shadow → move n/a (never invent calm ±€0 beside weight).
    assert by_sym["AAPL"]["unrealized"] is None
    assert by_sym["AAPL"]["unrealized_move"] == "n/a"
    assert by_sym["AAPL"]["live_rr_bit"] == ""
    assert by_sym["CASH"]["unrealized_move"] == "n/a"
    assert by_sym["CASH"]["live_rr_bit"] == ""


def test_allocation_weight_matches_book_one_decimal(tmp_path: Path, monkeypatch):
    """Charts allocation weights must speak Book / Conc one decimal.

    A ``1100`` sleeve of ``81100`` is ``1.4%`` on Book while two-decimal
    Charts JSON printed ``1.36``. Tiny sleeves keep extra digits so a
    nonzero share cannot print ``0.0%``.
    """
    from openbb_backend.charts import build_allocation

    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 80000,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 100.0},
                "total_fees_paid": 0,
            }
        )
    )
    (tmp_path / "trades.jsonl").write_text("")
    (tmp_path / "archive").mkdir(parents=True, exist_ok=True)
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps({"stock_breakouts": [{"symbol": "AAPL", "price": 110.0}]})
    )
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    rows = build_allocation(tmp_path)
    by_sym = {r["symbol"]: r for r in rows}
    assert by_sym["AAPL"]["market_value"] == 1100.0
    raw = 1100.0 / 81100.0 * 100.0
    assert round(raw, 2) == 1.36
    assert by_sym["AAPL"]["weight_pct"] == 1.4
    assert by_sym["AAPL"]["weight_bit"] == "1.4%"
    assert by_sym["AAPL"]["weight_pct"] != 1.36
    assert by_sym["CASH"]["weight_bit"] == "98.6%"

    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 99960.0,
                "holdings": {"TINY": 1},
                "avg_buy_price": {"TINY": 40.0},
                "total_fees_paid": 0,
            }
        )
    )
    (tmp_path / "archive" / "opportunities_latest.json").write_text("{}")
    tiny = {r["symbol"]: r for r in build_allocation(tmp_path)}
    assert tiny["TINY"]["weight_pct"] == 0.04
    assert tiny["TINY"]["weight_bit"] == "0.04%"
    assert tiny["TINY"]["weight_bit"] != "0.0%"


def test_allocation_speaks_unrealized_euro_beside_pct(tmp_path: Path, monkeypatch):
    """Marked sleeves carry € · % so Charts legend is not weight-only."""
    from openbb_backend.charts import build_allocation

    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 50_000,
                "holdings": {"AAPL": 10, "MSFT": 100},
                "avg_buy_price": {"AAPL": 100.0, "MSFT": 200.0},
                "total_fees_paid": 0,
            }
        )
    )
    (tmp_path / "trades.jsonl").write_text("")
    (tmp_path / "archive").mkdir(parents=True, exist_ok=True)
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "stock_breakouts": [
                    {"symbol": "AAPL", "price": 110.0, "score": 50},
                    {"symbol": "MSFT", "price": 196.0, "score": 40},
                ],
            }
        )
    )
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    rows = build_allocation(tmp_path)
    by_sym = {r["symbol"]: r for r in rows}
    # Fat mild MSFT (−€400 / −2%) must speak beside weight, not % alone.
    assert by_sym["MSFT"]["unrealized"] == -400.0
    assert by_sym["MSFT"]["unrealized_pct"] == -2.0
    assert by_sym["MSFT"]["unrealized_move"] == "€-400 · -2.0%"
    assert by_sym["AAPL"]["unrealized_move"] == "€100 · +10.0%"
    assert by_sym["AAPL"]["live_rr_bit"] == "live RR hit"
    assert by_sym["MSFT"]["live_rr_bit"] == "live RR ok"
    assert by_sym["CASH"]["unrealized"] is None
    assert by_sym["CASH"]["unrealized_move"] == "n/a"
    assert by_sym["CASH"]["live_rr_bit"] == ""


def test_allocation_open_pnl_eur_sums_and_refuses_bool() -> None:
    """Book open € = sum of readable marked sleeves; bool/cash/cost-shadow out."""
    from openbb_backend.charts import (
        allocation_open_pnl_bit,
        allocation_open_pnl_eur,
        allocation_open_pnl_pair,
        allocation_open_pnl_pct,
    )

    assert allocation_open_pnl_eur(None) is None
    assert allocation_open_pnl_eur([]) is None
    assert allocation_open_pnl_pct(None) is None
    # Cost-shadow + cash never invent calm €0 book open.
    assert (
        allocation_open_pnl_eur(
            [
                {
                    "symbol": "AAPL",
                    "marked": False,
                    "unrealized": 0.0,
                },
                {
                    "symbol": "CASH",
                    "marked": True,
                    "unrealized": None,
                },
            ]
        )
        is None
    )
    assert allocation_open_pnl_bit(None) == ""
    # Fat mild + tiny deep — book total speaks −€300 (not sleeve % alone).
    rows = [
        {
            "symbol": "MSFT",
            "marked": True,
            "unrealized": -400.0,
            "cost_basis": 20_000.0,
        },
        {
            "symbol": "AAPL",
            "marked": True,
            "unrealized": 100.0,
            "cost_basis": 1_000.0,
        },
        {
            "symbol": "CASH",
            "marked": True,
            "unrealized": None,
        },
        {
            "symbol": "BAD",
            "marked": True,
            "unrealized": True,  # bool invent refuse
        },
    ]
    total, pct = allocation_open_pnl_pair(rows)
    assert total == -300.0
    # −€300 / €21k cost → ≈ −1.4286%
    assert pct is not None and abs(pct - (-300.0 / 21_000.0 * 100)) < 1e-9
    assert allocation_open_pnl_bit(total, pct) == "€-300.00 · -1.43%"
    # € alone still ok when cost missing (never invent ±0%).
    assert allocation_open_pnl_bit(-90.0) == "€-90.00"
    assert allocation_open_pnl_pct(
        [{"symbol": "X", "marked": True, "unrealized": -90.0}]
    ) is None


def test_allocation_open_pnl_from_build(tmp_path: Path, monkeypatch):
    """build_allocation rows feed open-book € · % (Charts pie center peer)."""
    from openbb_backend.charts import (
        allocation_open_pnl_bit,
        allocation_open_pnl_eur,
        allocation_open_pnl_pair,
        build_allocation,
    )

    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 50_000,
                "holdings": {"AAPL": 10, "MSFT": 100},
                "avg_buy_price": {"AAPL": 100.0, "MSFT": 200.0},
                "total_fees_paid": 0,
            }
        )
    )
    (tmp_path / "trades.jsonl").write_text("")
    (tmp_path / "archive").mkdir(parents=True, exist_ok=True)
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "stock_breakouts": [
                    {"symbol": "AAPL", "price": 110.0, "score": 50},
                    {"symbol": "MSFT", "price": 196.0, "score": 40},
                ],
            }
        )
    )
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    rows = build_allocation(tmp_path)
    # AAPL +€100 · MSFT −€400 → book open −€300 (stuck total € peer).
    # Cost €1k + €20k → −1.4% (Overview unrealized_pct peer).
    eur, pct = allocation_open_pnl_pair(rows)
    assert eur == -300.0
    assert allocation_open_pnl_eur(rows) == -300.0
    assert pct is not None and abs(pct - (-300.0 / 21_000.0 * 100)) < 1e-9
    assert allocation_open_pnl_bit(eur, pct) == "€-300.00 · -1.43%"
    assert rows[0].get("cost_basis") is not None or any(
        r.get("symbol") == "AAPL" and r.get("cost_basis") == 1000.0 for r in rows
    )


def test_unrealized_now_bit_speaks_euro_beside_pct() -> None:
    """Newest readable path point → € · %; bool/gap / empty stay silent."""
    from openbb_backend.charts import unrealized_now_bit

    assert unrealized_now_bit(None) == ""
    assert unrealized_now_bit([]) == ""
    # Cost-shadow / bool never invent calm ±€0 / ±0%.
    assert (
        unrealized_now_bit(
            [
                {"unrealized": None, "unrealized_pct": None},
                {"unrealized": True, "unrealized_pct": True},
            ]
        )
        == ""
    )
    # Walk newest→oldest — trailing gap still yields prior marked.
    assert (
        unrealized_now_bit(
            [
                {"unrealized": 50.0, "unrealized_pct": 1.0},
                {"unrealized": -2400.0, "unrealized_pct": -2.0},
                {"unrealized": None, "unrealized_pct": None},
            ]
        )
        == "€-2,400.00 · -2.00%"
    )
    assert unrealized_now_bit([{"unrealized": -90.0}]) == "€-90.00"
    assert unrealized_now_bit([{"unrealized_pct": -3.2}]) == "-3.20%"
    # Live Overview hero cents; holdings chips now keep the same cents.
    assert (
        unrealized_now_bit(
            [{"unrealized": -23.29, "unrealized_pct": -0.0594}]
        )
        == "€-23.29 · -0.06%"
    )


def test_chart_finite_refuses_bool_invent():
    """tradermonty #700/#655: True→1.0 must not invent closes/qty/cash/marks."""
    import math

    from openbb_backend.charts import _finite

    assert _finite(True) == 0.0
    assert _finite(False) == 0.0
    assert math.isnan(_finite(True, default=float("nan")))
    assert _finite(100) == 100.0
    assert _finite("12.5") == 12.5
    assert _finite(None) == 0.0
    assert math.isnan(_finite("nope", default=float("nan")))


def test_chart_next_buy_and_book_risk_refuse_bool_cash(tmp_path: Path):
    """Charts next-buy / book-risk helpers must not invent €1 via _finite(True)."""
    from openbb_backend.charts import (
        _book_risk_report_from_portfolio,
        _next_buy_glance_from_portfolio,
    )

    # Pure bool junk — before refuse this invented cash=€0 → calm cash 0%.
    portfolio = {
        "cash": True,
        "holdings": {"BAD": True},
        "avg_buy_price": {"BAD": True},
    }
    (tmp_path / "trader_config.json").write_text("{}")
    risk = _book_risk_report_from_portfolio(tmp_path, portfolio)
    # Bool cash → unreadable (never invent calm empty-wallet cash 0% /
    # holdings-only 100% largest — xang1234 #772 incomplete-denom).
    assert risk.get("cash_eur") is None
    assert risk.get("cash_pct") is None
    assert risk.get("cash_bit") == ""
    assert risk.get("largest_pct") is None
    assert risk.get("largest_eur") is None
    assert risk.get("largest_bit") == ""
    assert risk.get("largest_symbol") == ""
    assert "cash n/a" in str(risk.get("note") or "")
    next_buy = _next_buy_glance_from_portfolio(tmp_path, portfolio)
    assert float(next_buy.get("eur") or 0) == 0.0
    # Bool cash → unreadable (never invent calm €0 → "no cash").
    assert next_buy.get("capped_by") == "unreadable"
    assert str(next_buy.get("line") or "") == "Next buy n/a · cash unreadable"


def test_chart_mark_coverage_refuses_bool_qty(tmp_path: Path):
    """Bool qty must not invent an open lot into price-coverage 0/1."""
    from openbb_backend.charts import _mark_coverage_from_data

    portfolio = {
        "cash": 10_000.0,
        "holdings": {"BAD": True, "AAPL": 10},
        "avg_buy_price": {"BAD": True, "AAPL": 100.0},
    }
    # No scan archive → AAPL unmarked; BAD bool qty must not count.
    cov = _mark_coverage_from_data(tmp_path, portfolio)
    assert cov.get("ready") is True
    assert cov.get("open") == 1
    assert cov.get("marked") == 0
    assert cov.get("severity") == "none"
    assert cov.get("line") == "price coverage none · 0/1"


def test_chart_mark_coverage_refuses_bool_avg(tmp_path: Path):
    """Bool/gap avg must not invent an open lot into price-coverage 0/2.

    xang1234 refuse-shadow + tradermonty #655/#916: qty-only mark coverage
    previously counted BAD with avg=True beside AAPL (price-panel /
    crypto-policy / open-slot already reuse _usable_open_symbols).
    """
    from openbb_backend.charts import _mark_coverage_from_data

    portfolio = {
        "cash": 10_000.0,
        "holdings": {"BAD": 1, "AAPL": 10},
        "avg_buy_price": {"BAD": True, "AAPL": 100.0},
    }
    cov = _mark_coverage_from_data(tmp_path, portfolio)
    assert cov.get("ready") is True
    assert cov.get("open") == 1
    assert cov.get("marked") == 0
    assert cov.get("severity") == "none"
    assert cov.get("line") == "price coverage none · 0/1"


def test_chart_from_buy_and_unrealized_refuse_bool_lot(tmp_path: Path, monkeypatch):
    """Bool qty·avg must not invent from-buy panels or unrealized lots."""
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    from openbb_backend.charts import build_from_buy_panels, build_unrealized_curve

    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "cash": 10_000.0,
                "initial_cash": 10_000.0,
                "holdings": {"BAD": True, "GAP": 5},
                "avg_buy_price": {"BAD": 100.0, "GAP": True},
            }
        )
    )
    (tmp_path / "entry_times.json").write_text("{}")
    assert build_from_buy_panels(tmp_path, live=False) == []
    assert build_unrealized_curve(tmp_path, live=False) == []


def test_equity_curve_now_refuses_bool_only_holdings(tmp_path: Path):
    """Bool/gap-only holdings must not invent an equity-curve ``now`` tip.

    xang1234 refuse-shadow + tradermonty #655/#916: bare ``if holdings``
    previously appended ``now`` when every lot was unusable (empty book has
    no tip; from-buy / mark-coverage / open-slot already usable-first).
    """
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10_000.0,
                "cash": 10_000.0,
                "holdings": {"BAD": True, "GAP": 5},
                "avg_buy_price": {"BAD": 100.0, "GAP": True},
            }
        )
    )
    (tmp_path / "trades.jsonl").write_text("")
    pts = build_equity_curve(tmp_path)
    assert pts
    assert pts[0]["label"] == "start"
    assert not any(p.get("label") == "now" for p in pts)

    # Usable lot still gets a now tip (cost MV).
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10_000.0,
                "cash": 9_000.0,
                "holdings": {"BAD": True, "AAPL": 10},
                "avg_buy_price": {"BAD": 100.0, "AAPL": 100.0},
            }
        )
    )
    pts = build_equity_curve(tmp_path)
    now = next(p for p in pts if p.get("label") == "now")
    assert now["invested"] == 1000.0
    assert now["equity"] == 10_000.0


def test_equity_curve_now_uses_scan_mark_not_avg_cost(tmp_path: Path):
    """Charts equity ``now`` tip must follow scan MTM, not a quieter cost basis."""
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10_000.0,
                "cash": 9_000.0,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 100.0},
            }
        )
    )
    (tmp_path / "trades.jsonl").write_text("")
    (tmp_path / "archive").mkdir()
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {"recommendations": [{"symbol": "AAPL", "price": 150.0, "score": 40}]}
        )
    )
    pts = build_equity_curve(tmp_path)
    now = next(p for p in pts if p.get("label") == "now")
    assert now["invested"] == 1500.0
    assert now["equity"] == 10_500.0
    assert now["invested"] != 1000.0


def test_equity_curve_now_refuses_bool_scan_mark(tmp_path: Path):
    """Bool scan price must not invent True→€1 into the equity ``now`` tip."""
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10_000.0,
                "cash": 9_000.0,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 100.0},
            }
        )
    )
    (tmp_path / "trades.jsonl").write_text("")
    (tmp_path / "archive").mkdir()
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps({"recommendations": [{"symbol": "AAPL", "price": True}]})
    )
    pts = build_equity_curve(tmp_path)
    now = next(p for p in pts if p.get("label") == "now")
    assert now["invested"] == 1000.0
    assert now["equity"] == 10_000.0
    assert now["invested"] != 10.0


def test_equity_curve_now_mode_a_uses_shared_scan_marks(tmp_path: Path):
    """Mode A equity ``now`` tip reads scan marks from the shared root."""
    ledger = tmp_path / "accounts" / "anna"
    ledger.mkdir(parents=True)
    (ledger / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10_000.0,
                "cash": 9_000.0,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 100.0},
            }
        )
    )
    (ledger / "trades.jsonl").write_text("")
    (tmp_path / "archive").mkdir()
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {"recommendations": [{"symbol": "AAPL", "price": 150.0, "score": 40}]}
        )
    )
    pts = build_equity_curve(ledger, shared_dir=tmp_path)
    now = next(p for p in pts if p.get("label") == "now")
    assert now["invested"] == 1500.0
    # Ledger-only lookup has no archive — fall back to fill cost.
    cost_pts = build_equity_curve(ledger)
    cost_now = next(p for p in cost_pts if p.get("label") == "now")
    assert cost_now["invested"] == 1000.0


def test_chart_from_buy_cap_skips_bool_lots(tmp_path: Path, monkeypatch):
    """Bool/gap lots must not consume from-buy symbol cap over real opens.

    xang1234 refuse-shadow + tradermonty #655/#916: holdings.keys()[:cap]
    previously burned the panel budget on junk before usable qty·avg peers
    (price-panel / mark-coverage / open-slot already usable-first).
    """
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    from openbb_backend.charts import FROM_BUY_PANEL_SYMBOLS_CAP, build_from_buy_panels

    junk = {f"J{i}": True for i in range(FROM_BUY_PANEL_SYMBOLS_CAP)}
    junk_avg = {f"J{i}": 10.0 for i in range(FROM_BUY_PANEL_SYMBOLS_CAP)}
    holdings = {**junk, "AAPL": 10}
    avg = {**junk_avg, "AAPL": 100.0}
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "cash": 10_000.0,
                "initial_cash": 10_000.0,
                "holdings": holdings,
                "avg_buy_price": avg,
            }
        )
    )
    (tmp_path / "entry_times.json").write_text("{}")
    (tmp_path / "opportunities_latest.json").write_text("{}")

    def _fake_hist(sym, *_a, **_k):
        if sym != "AAPL":
            return []
        return [
            {"t": "2026-11-01T00:00:00Z", "close": 100.0},
            {"t": "2026-11-02T00:00:00Z", "close": 110.0},
        ]

    monkeypatch.setattr(
        "openbb_backend.charts.fetch_price_history", _fake_hist
    )
    panels = build_from_buy_panels(tmp_path, live=False)
    assert len(panels) == 1
    assert panels[0]["symbol"] == "AAPL"
    assert panels[0]["change_pct"] == 10.0


def test_chart_book_risk_readable_cash_still_speaks_pct(tmp_path: Path):
    """Honest cash=0 + open lot still speaks cash 0% (not unreadable)."""
    from openbb_backend.charts import _book_risk_report_from_portfolio

    portfolio = {
        "cash": 0.0,
        "holdings": {"AAPL": 10},
        "avg_buy_price": {"AAPL": 100.0},
    }
    (tmp_path / "trader_config.json").write_text(json.dumps({"max_positions": 5}))
    risk = _book_risk_report_from_portfolio(tmp_path, portfolio)
    assert risk.get("cash_eur") == 0.0
    assert risk.get("cash_pct") == 0.0
    assert risk.get("cash_bit") == "€0 · 0%"
    assert risk.get("open_positions") == 1
    assert risk.get("largest_symbol") == "AAPL"
    assert risk.get("largest_eur") == 1000.0
    assert risk.get("largest_pct") == 100.0
    assert risk.get("largest_bit") == "AAPL €1,000 · 100%"
    assert risk.get("equity_eur") == 1000.0
    assert risk.get("crypto_eur") == 0.0
    assert risk.get("mix_bit") == "eq €1,000 · 100% / cr €0 · 0%"


def test_chart_book_risk_uses_scan_mark_not_avg_cost(tmp_path: Path):
    """Charts Book risk / Conc must follow scan MTM, not a quieter cost basis."""
    from openbb_backend.charts import (
        _book_risk_glance_from_portfolio,
        _book_risk_report_from_portfolio,
        _concentration_glance_from_portfolio,
        _next_buy_glance_from_portfolio,
    )

    portfolio = {
        "cash": 10_000.0,
        "holdings": {"AAPL": 10},
        "avg_buy_price": {"AAPL": 100.0},
    }
    (tmp_path / "trader_config.json").write_text(json.dumps({"max_positions": 5}))
    (tmp_path / "archive").mkdir()
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "recommendations": [
                    {"symbol": "AAPL", "price": 150.0, "score": 40}
                ]
            }
        )
    )
    risk = _book_risk_report_from_portfolio(tmp_path, portfolio)
    assert risk.get("largest_symbol") == "AAPL"
    assert risk.get("largest_eur") == 1500.0
    assert risk.get("equity_eur") == 1500.0
    assert risk.get("book_eur") == 11500.0
    conc = _concentration_glance_from_portfolio(tmp_path, portfolio)
    assert conc.get("largest_eur") == 1500.0
    # +50% vs avg is already past stock TP +8% → live RR hit.
    assert "live RR hit" in str(conc.get("line") or "")
    book_risk = _book_risk_glance_from_portfolio(tmp_path, portfolio)
    assert "live RR hit" in str(book_risk.get("line") or "")
    next_buy = _next_buy_glance_from_portfolio(tmp_path, portfolio)
    # 10% of €10,000 cash; marked equity must not fall back to €11,000 cost.
    assert float(next_buy.get("eur") or 0) == 1000.0


def test_chart_min_hold_lock_uses_scan_mark_not_avg_cost(
    tmp_path: Path, monkeypatch
):
    """Charts Hold lock free € must follow scan MTM, not a quieter cost basis."""
    import time

    from openbb_backend.charts import _min_hold_lock_glance_from_data

    now = 1_700_000_000.0
    monkeypatch.setattr(time, "time", lambda: now)
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "cash": 10_000.0,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 100.0},
            }
        )
    )
    (tmp_path / "entry_times.json").write_text(json.dumps({"AAPL": now - 100_000}))
    (tmp_path / "trader_config.json").write_text(json.dumps({"min_hold_hours": 24}))
    (tmp_path / "archive").mkdir()
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "recommendations": [
                    {"symbol": "AAPL", "price": 150.0, "score": 40}
                ]
            }
        )
    )
    lock = _min_hold_lock_glance_from_data(tmp_path)
    assert lock.get("ready") is True
    assert lock.get("free_eur") == 1500.0
    assert "€1,500" in (lock.get("line") or "")
    assert "€1,000" not in (lock.get("line") or "")


def test_chart_min_hold_lock_refuses_bool_scan_mark(tmp_path: Path, monkeypatch):
    """Bool scan price must not invent True→€1 into Charts Hold lock."""
    import time

    from openbb_backend.charts import _min_hold_lock_glance_from_data

    now = 1_700_000_000.0
    monkeypatch.setattr(time, "time", lambda: now)
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "cash": 10_000.0,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 100.0},
            }
        )
    )
    (tmp_path / "entry_times.json").write_text(json.dumps({"AAPL": now - 100_000}))
    (tmp_path / "trader_config.json").write_text(json.dumps({"min_hold_hours": 24}))
    (tmp_path / "archive").mkdir()
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps({"recommendations": [{"symbol": "AAPL", "price": True}]})
    )
    lock = _min_hold_lock_glance_from_data(tmp_path)
    assert lock.get("free_eur") == 1000.0
    assert "€1,000" in (lock.get("line") or "")
    assert "€10" not in (lock.get("line") or "")


def _seed_unrealized_scan_book(data: Path, *, price: object = 150.0) -> None:
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10_000.0,
                "cash": 9_000.0,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 100.0},
            }
        )
    )
    (data / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-07-20 10:00:00",
                "type": "BUY",
                "symbol": "AAPL",
                "quantity": 10,
                "price": 100,
                "commission": 1,
                "cash_remaining": 8999,
            }
        )
        + "\n"
    )
    (data / "entry_times.json").write_text(json.dumps({"AAPL": 1721476800}))
    (data / "archive").mkdir(parents=True, exist_ok=True)
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {"recommendations": [{"symbol": "AAPL", "price": price, "score": 40}]}
        )
    )
    cache = data / "chart_bars"
    cache.mkdir(exist_ok=True)
    (cache / "AAPL.json").write_text(
        json.dumps(
            {
                "symbol": "AAPL",
                "fetched_at": 9e12,
                "points": [
                    {"t": "2026-07-20T00:00:00Z", "close": 100},
                    {"t": "2026-07-22T00:00:00Z", "close": 110},
                ],
            }
        )
    )


def test_unrealized_curve_now_uses_scan_mark_not_daily_close(
    tmp_path: Path, monkeypatch
):
    """Charts Unrealized ``now`` must follow scan MTM, not a quieter daily close."""
    from openbb_backend.charts import build_unrealized_curve, unrealized_now_bit

    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    _seed_unrealized_scan_book(tmp_path, price=150.0)
    pts = build_unrealized_curve(tmp_path, live=False)
    now = next(p for p in pts if p.get("label") == "now")
    assert now["unrealized"] == 500.0
    assert abs(float(now["unrealized_pct"]) - 50.0) < 1e-6
    assert pts[-1]["label"] == "now"
    daily = [p for p in pts if p.get("label") != "now"]
    assert daily[-1]["unrealized"] == 100.0
    assert unrealized_now_bit(pts) == "€+500.00 · +50.00%"


def test_unrealized_now_uses_displayed_lot_pnl() -> None:
    """Now tip must match Overview displayed MV minus displayed cost.

    Rounding the unrounded book printed live ``€+356.30`` beside Overview
    ``€+356.31``. One lot ``7.777 × €12.34`` vs cost ``€12`` is the same
    1-cent gap: unrounded ``2.644`` rounds to ``€2.64`` while displayed
    ``€95.97 − €93.32`` is ``€2.65``.
    """
    from openbb_backend.charts import _unrealized_scan_now_point, unrealized_now_bit
    from stock_checker.risk_halts import displayed_lot_unrealized

    qty = 7.777
    px = 12.34
    buy = 12.0
    cost = qty * buy
    mv = qty * px
    assert round(mv - cost, 2) == 2.64
    assert displayed_lot_unrealized(mv, cost) == 2.65
    now = _unrealized_scan_now_point(
        {"AAPL": {"qty": qty, "cost": cost}},
        {"AAPL": px},
    )
    assert now is not None
    assert now["unrealized"] == 2.65
    assert unrealized_now_bit([now]) == "€+2.65 · +2.84%"


def test_unrealized_curve_now_refuses_bool_scan_mark(tmp_path: Path, monkeypatch):
    """Bool scan price must not invent True→€1 into the Unrealized ``now`` tip."""
    from openbb_backend.charts import build_unrealized_curve

    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    _seed_unrealized_scan_book(tmp_path, price=True)
    pts = build_unrealized_curve(tmp_path, live=False)
    assert all(p.get("label") != "now" for p in pts)
    assert pts[-1]["unrealized"] == 100.0
    assert pts[-1]["unrealized"] != -990.0


def test_unrealized_curve_now_mode_a_uses_shared_scan_marks(
    tmp_path: Path, monkeypatch
):
    """Mode A Unrealized ``now`` tip reads scan marks from the shared root."""
    from openbb_backend.charts import build_unrealized_curve

    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    ledger = tmp_path / "accounts" / "anna"
    ledger.mkdir(parents=True)
    _seed_unrealized_scan_book(ledger, price=150.0)
    (ledger / "archive" / "opportunities_latest.json").write_text("{}")
    (tmp_path / "archive").mkdir(exist_ok=True)
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {"recommendations": [{"symbol": "AAPL", "price": 150.0, "score": 40}]}
        )
    )
    cache = tmp_path / "chart_bars"
    cache.mkdir(exist_ok=True)
    (cache / "AAPL.json").write_text((ledger / "chart_bars" / "AAPL.json").read_text())
    pts = build_unrealized_curve(ledger, shared_dir=tmp_path, live=False)
    now = next(p for p in pts if p.get("label") == "now")
    assert now["unrealized"] == 500.0
    # Ledger-only lookup has no archive — fall back to the daily close path.
    cost_pts = build_unrealized_curve(ledger, live=False)
    assert all(p.get("label") != "now" for p in cost_pts)
    assert cost_pts[-1]["unrealized"] == 100.0


def test_chart_book_risk_refuses_bool_scan_mark(tmp_path: Path):
    """Bool scan price must not invent True→€1 into Charts Book risk."""
    from openbb_backend.charts import _book_risk_report_from_portfolio

    portfolio = {
        "cash": 10_000.0,
        "holdings": {"AAPL": 10},
        "avg_buy_price": {"AAPL": 100.0},
    }
    (tmp_path / "trader_config.json").write_text(json.dumps({"max_positions": 5}))
    (tmp_path / "archive").mkdir()
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps({"recommendations": [{"symbol": "AAPL", "price": True}]})
    )
    risk = _book_risk_report_from_portfolio(tmp_path, portfolio)
    assert risk.get("largest_eur") == 1000.0
    assert risk.get("equity_eur") == 1000.0
    assert risk.get("book_eur") == 11000.0


def test_chart_next_buy_refuses_bool_avg_as_open_slot(tmp_path: Path):
    """Readable cash + bool avg must not invent an open slot / €0 cost lot."""
    from openbb_backend.charts import _next_buy_glance_from_portfolio

    portfolio = {
        "cash": 10_000.0,
        "holdings": {"AAPL": 10, "BAD": 5},
        "avg_buy_price": {"AAPL": 100.0, "BAD": True},
    }
    (tmp_path / "trader_config.json").write_text(json.dumps({"max_positions": 5}))
    next_buy = _next_buy_glance_from_portfolio(tmp_path, portfolio)
    assert next_buy.get("ready") is True
    # Only AAPL counts — BAD bool avg dropped (not a 2nd open slot).
    assert next_buy.get("slots_open") == 4
    assert float(next_buy.get("eur") or 0) > 0
    assert next_buy.get("capped_by") != "unreadable"


def test_chart_open_slots_refuse_bool_avg_invent(tmp_path: Path, monkeypatch):
    """Promote A/B · posture · min-hold must not invent open lots from bool avg.

    xang1234 refuse-shadow + tradermonty #655/#916: ``len(holdings)`` /
    qty-only loops previously counted BAD as an open slot (Overview /
    next-buy / book-risk already refuse).
    """
    import time

    from openbb_backend.charts import (
        _book_posture_glance_from_data,
        _min_hold_lock_glance_from_data,
        _promote_ab_glance_from_data,
        _usable_open_symbols,
    )

    now = 1_700_000_000.0
    monkeypatch.setattr(time, "time", lambda: now)
    # Six bool-avg junk names + AAPL → len(holdings)=7 invents "7 open >5".
    junk = {f"J{i}": 1 for i in range(6)}
    holdings = {"AAPL": 10, **junk}
    avg = {"AAPL": 100.0, **{f"J{i}": True for i in range(6)}}
    portfolio = {"cash": 10_000.0, "holdings": holdings, "avg_buy_price": avg}
    assert _usable_open_symbols(portfolio) == ["AAPL"]

    (tmp_path / "portfolio.json").write_text(json.dumps(portfolio))
    stamps = {"AAPL": now - 3600, **{f"J{i}": now - 3600 for i in range(6)}}
    (tmp_path / "entry_times.json").write_text(json.dumps(stamps))
    (tmp_path / "trader_config.json").write_text(
        json.dumps(
            {
                "max_positions": 5,
                "min_hold_hours": 24,
                "promote_experiment_strategy": False,
                "fee_preset": "revolut_standard",
                "regime_gate": True,
                "rs_gate": True,
                "breadth_gate": True,
                "ai_mode": "validate",
                "ai_multi_role": True,
                "scan_interval_min": 15,
                "trade_interval_min": 5,
            }
        )
    )
    promote = _promote_ab_glance_from_data(tmp_path)
    blockers = " ".join(str(b) for b in (promote.get("b_blockers") or []))
    bit = str(promote.get("b_block_bit") or "") + str(promote.get("line") or "")
    assert "7 open" not in blockers
    assert "7 open" not in bit
    posture = _book_posture_glance_from_data(tmp_path)
    assert posture.get("ready") is True
    assert posture.get("open_positions") == 1
    assert "J0" not in (posture.get("line") or "")
    lock = _min_hold_lock_glance_from_data(tmp_path)
    assert "J0" not in (lock.get("line") or "")
    assert "AAPL" in (lock.get("line") or "")


def test_price_panels_refuse_bool_avg_holdings(tmp_path: Path, monkeypatch):
    """Bool/gap qty·avg must not invent a relative-price panel.

    xang1234 refuse-shadow + tradermonty #655/#916: bare holdings.keys()
    previously charted BAD with avg=True beside AAPL (crypto-policy /
    listed-fund / open-slot already reuse _usable_open_symbols).
    """
    from openbb_backend.charts import build_price_panels

    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 90000,
                "holdings": {"AAPL": 5, "BAD": 1},
                "avg_buy_price": {"AAPL": 100.0, "BAD": True},
            }
        )
    )
    (tmp_path / "archive").mkdir(parents=True)
    (tmp_path / "archive" / "opportunities_latest.json").write_text("{}")
    cache = tmp_path / "chart_bars"
    cache.mkdir()
    for sym, closes in (
        ("AAPL", (100.0, 105.0)),
        ("BAD", (10.0, 11.0)),
    ):
        (cache / f"{sym}.json").write_text(
            json.dumps(
                {
                    "symbol": sym,
                    "interval": "1d",
                    "fetched_at": 9e12,
                    "points": [
                        {"t": "2026-10-01T00:00:00Z", "close": closes[0]},
                        {"t": "2026-10-02T00:00:00Z", "close": closes[1]},
                    ],
                }
            )
        )
    panels = build_price_panels(tmp_path, live=False)
    symbols = [p["symbol"] for p in panels]
    assert symbols == ["AAPL"]
    assert "BAD" not in symbols


def test_chart_listed_fund_overlap_refuses_bool_avg(tmp_path: Path):
    """Bool/gap avg must not invent a same-theme fund double.

    xang1234 refuse-shadow + tradermonty #655/#916: qty-only listed-fund
    helper previously counted GLD with avg=True beside 4GLD.DE as gold
    overlap (open-slot / Overview usable rows already refuse).
    """
    from openbb_backend.charts import _listed_fund_overlap_glance_from_portfolio

    # Real gold pair + junk avg on GLD → must stay silent (sole 4GLD.DE).
    portfolio = {
        "cash": 10_000.0,
        "holdings": {"GLD": 2, "4GLD.DE": 3, "AAPL": 10},
        "avg_buy_price": {"GLD": True, "4GLD.DE": 50.0, "AAPL": 100.0},
    }
    glance = _listed_fund_overlap_glance_from_portfolio(portfolio)
    assert glance.get("ready") is False
    line = str(glance.get("line") or "")
    assert "gold" not in line.lower()
    assert "GLD" not in line

    # Readable avg on both gold names → overlap speaks.
    ok = {
        "cash": 10_000.0,
        "holdings": {"GLD": 2, "4GLD.DE": 3},
        "avg_buy_price": {"GLD": 180.0, "4GLD.DE": 50.0},
    }
    spoke = _listed_fund_overlap_glance_from_portfolio(ok)
    assert spoke.get("ready") is True
    spoke_line = str(spoke.get("line") or "")
    assert "gold" in spoke_line.lower()
    assert "GLD" in spoke_line
    assert "4GLD.DE" in spoke_line


def test_chart_adapters_and_bar_lean_refuse_bool(tmp_path: Path):
    """tradermonty #700/#655: Charts must not invent True→1 counts / slots / hours."""
    import json

    from openbb_backend.charts import (
        _book_risk_report_from_portfolio,
        _calm_streak_glance_from_data,
        _fee_allowance_glance_from_data,
        _promote_ab_glance_from_data,
        chart_price_bars_aging_stale_lead,
        chart_price_bars_spoken_vs_fresh_lead,
        chart_price_bars_vs_fresh,
    )

    # Bar lean: bool panels must stay silent (never invent vs 1 fresh).
    assert chart_price_bars_vs_fresh(True, True, True) == ("", None, None, "")
    assert chart_price_bars_spoken_vs_fresh_lead(True, True) == ("", "", None)
    assert chart_price_bars_aging_stale_lead(True, True) == ("", "", None)
    assert chart_price_bars_vs_fresh(2, 1, 3)[0].startswith("vs 1 fresh")

    # Bool Ops knobs — pre-int used to invent 1/1 calm + max pos 1≠5.
    (tmp_path / "paper_calm.json").write_text(
        json.dumps(
            {
                "streak_days": True,
                "required_days": True,
                "ready_for_compose_default": False,
                "detail": "",
            }
        )
    )
    (tmp_path / "trader_config.json").write_text(
        json.dumps(
            {
                "max_positions": True,
                "min_hold_hours": True,
                "scan_interval_min": True,
                "free_legs_per_month": True,
            }
        )
    )
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "cash": 1000.0,
                "holdings": {},
                "free_legs_per_month": True,
                "fee_allowance_used": True,
                "fee_allowance_month": "2099-01",
            }
        )
    )
    calm = _calm_streak_glance_from_data(tmp_path)
    assert calm.get("streak") == 0
    assert calm.get("required") == 30
    promote = _promote_ab_glance_from_data(tmp_path)
    # Bool max_pos/hold skipped as unknown — no fake max pos 1≠5 / hold 1h≠24h.
    line = str(promote.get("line") or "") + str(promote.get("window_b_bit") or "")
    assert "max pos 1" not in line
    assert "hold 1h" not in line
    fee = _fee_allowance_glance_from_data(tmp_path)
    assert fee.get("free_legs") == 0
    assert fee.get("used") == 0
    risk = _book_risk_report_from_portfolio(
        tmp_path,
        {"cash": 1000.0, "holdings": {}, "avg_buy_price": {}},
    )
    # Bool max_positions → default 5 slots (not invent 1).
    assert risk.get("max_positions") == 5
    assert str(risk.get("slots") or "").endswith("/5")


def test_chart_glances_refuse_invalid_cash_fees_qty(tmp_path: Path, monkeypatch):
    """Fee-burn / posture / min-hold must not invent €1 fees or 1-share slots."""
    import time

    from openbb_backend.charts import (
        _book_posture_glance_from_data,
        _fee_burn_glance_from_portfolio,
        _min_hold_lock_glance_from_data,
        _stuck_capital_glance_from_data,
    )

    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    now = 1_700_000_000.0
    monkeypatch.setattr(time, "time", lambda: now)
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": True,  # refuse invent €1 start
                "cash": 5000,
                "holdings": {"AAPL": 10, "BAD": True},
                "avg_buy_price": {"AAPL": 100, "BAD": 50},
                "total_fees_paid": True,  # refuse invent €1 fees
            }
        )
    )
    (tmp_path / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-07-20 12:00:00",
                "type": "SELL",
                "symbol": "MSFT",
                "quantity": 1,
                "price": 100,
                "profit_loss": True,  # refuse invent +€1 P&L
                "commission": 1,
            }
        )
        + "\n"
    )
    (tmp_path / "entry_times.json").write_text(
        json.dumps({"AAPL": now - 48 * 3600, "BAD": now - 48 * 3600})
    )
    (tmp_path / "trader_config.json").write_text(json.dumps({"min_hold_hours": 24}))
    (tmp_path / "archive").mkdir(parents=True, exist_ok=True)
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "stock_breakouts": [
                    {"symbol": "AAPL", "price": 90.0, "pct_from_high": 0.1}
                ]
            }
        )
    )
    portfolio = json.loads((tmp_path / "portfolio.json").read_text())
    fee = _fee_burn_glance_from_portfolio(tmp_path, portfolio)
    assert fee["ready"] is False  # bool fees/start → empty, not €1 invent
    assert fee["realized"] is None  # bool sell P&L skipped → not flat €0
    stuck = _stuck_capital_glance_from_data(tmp_path)
    assert stuck["ready"] is True
    assert stuck["count"] == 1
    assert "AAPL" in stuck["line"]
    assert "BAD" not in stuck["line"]
    posture = _book_posture_glance_from_data(tmp_path)
    assert posture["ready"] is True
    assert "BAD" not in posture["line"]
    lock = _min_hold_lock_glance_from_data(tmp_path)
    # AAPL past min-hold → not locked; BAD qty refused → not a ghost lock row
    assert "BAD" not in (lock.get("line") or "")


def test_equity_curve_refuses_invalid_fills(tmp_path: Path):
    """tradermonty #700/#655: bool/0/gap fills must not invent curve points."""
    import math

    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 100000,
                "holdings": {},
                "avg_buy_price": {},
            }
        )
    )
    junk = [
        {
            "timestamp": "2026-07-20 09:00:00",
            "type": "BUY",
            "symbol": "BAD0",
            "quantity": 10,
            "price": 0,
            "commission": 1,
        },
        {
            "timestamp": "2026-07-20 09:01:00",
            "type": "BUY",
            "symbol": "BADBOOL",
            "quantity": True,
            "price": 50,
            "commission": 1,
        },
        {
            "timestamp": "2026-07-20 09:02:00",
            "type": "BUY",
            "symbol": "BADPX",
            "quantity": 5,
            "price": True,
            "commission": 1,
        },
        {
            "timestamp": "2026-07-20 09:03:00",
            "type": "BUY",
            "symbol": "BADNAN",
            "quantity": 5,
            "price": math.nan,
            "commission": 1,
        },
        {
            "timestamp": "2026-07-20 10:00:00",
            "type": "BUY",
            "symbol": "AAPL",
            "quantity": 10,
            "price": 100,
            "commission": 1,
            "cash_remaining": 89999,
        },
    ]
    (tmp_path / "trades.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in junk)
    )
    pts = build_equity_curve(tmp_path)
    labels = [p["label"] for p in pts]
    assert labels[0] == "start"
    assert "BUY AAPL" in labels
    assert not any("BAD" in lab for lab in labels)
    buy = next(p for p in pts if p["label"] == "BUY AAPL")
    assert buy["cash"] == 89999


def test_chart_payload_mode_a_account_ledger_dual_path(
    tmp_path: Path, monkeypatch
):
    """Mode A: named book series from accounts/<id>/; scan/chart_bars stay root.

    Charts SPA already stamps ?account= onto /desk/api/charts — without dual
    path the payload kept speaking legacy root equity while Overview showed
    the named book (FinRobot task-ownership + desk snapshot peer).
    """
    from stock_checker.paper_accounts import ensure_account_ledger

    _seed(tmp_path)
    # Distinct legacy root so a wrong path cannot look like anna.
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 50000,
                "holdings": {"MSFT": 5},
                "avg_buy_price": {"MSFT": 200},
                "total_fees_paid": 2,
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-07-21 10:00:00",
                "type": "BUY",
                "symbol": "MSFT",
                "quantity": 5,
                "price": 200,
                "commission": 2,
                "cash_remaining": 89998,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    ensure_account_ledger(tmp_path, "anna")
    anna = tmp_path / "accounts" / "anna"
    (anna / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 90000,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 100},
                "total_fees_paid": 1,
            }
        ),
        encoding="utf-8",
    )
    (anna / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-07-20 10:00:00",
                "type": "BUY",
                "symbol": "AAPL",
                "quantity": 10,
                "price": 100,
                "commission": 1,
                "cash_remaining": 89999,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    # Shared scan breakout only on root — must still color price panels.
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-07-22T12:00:00Z",
                "stock_breakouts": [{"symbol": "NVDA", "score": 80}],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")

    root_payload = load_chart_payload(tmp_path)
    assert root_payload.get("account") == ""
    assert any(p.get("label", "").startswith("BUY MSFT") for p in root_payload["equity"])
    assert not any(
        p.get("label", "").startswith("BUY AAPL") for p in root_payload["equity"]
    )

    anna_payload = load_chart_payload(tmp_path, account="anna")
    assert anna_payload.get("account") == "anna"
    assert any(
        p.get("label", "").startswith("BUY AAPL") for p in anna_payload["equity"]
    )
    assert not any(
        p.get("label", "").startswith("BUY MSFT") for p in anna_payload["equity"]
    )
    # Allocation sleeves follow the named ledger (not legacy MSFT).
    alloc_syms = {r.get("symbol") for r in anna_payload["allocation"]}
    assert "AAPL" in alloc_syms
    assert "MSFT" not in alloc_syms
    # Shared scan archive still feeds Charts (not emptied under accounts/anna/).
    assert anna_payload["scan_freshness"]["ready"] is True


def test_chart_payload_offline(tmp_path: Path, monkeypatch):
    _seed(tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    payload = load_chart_payload(tmp_path)
    assert "equity" in payload and "allocation" in payload
    assert payload.get("account") == ""
    assert "from_buy" in payload
    assert "breadth_glance" in payload
    assert payload["breadth_glance"]["ready"] is False
    assert "scan_freshness" in payload
    assert payload["scan_freshness"]["ready"] is False
    assert "soft_allow_glance" in payload
    assert payload["soft_allow_glance"]["ready"] is False
    assert "book_risk_glance" in payload
    assert payload["book_risk_glance"]["ready"] is True
    assert payload["book_risk_glance"]["posture"] == "open"
    assert "1/5" in payload["book_risk_glance"]["slots"]
    assert "mark_coverage" in payload
    assert payload["mark_coverage"]["ready"] is True
    assert payload["mark_coverage"]["severity"] == "none"
    assert payload["mark_coverage"]["line"] == "price coverage none · 0/1"
    assert "price_bars_glance" in payload
    assert payload["price_bars_glance"]["ready"] is False
    assert payload["ledger_health"]["ready"] is True
    assert payload["ledger_health"]["severity"] == "ok"
    assert payload["ledger_health"]["line"] == "ledger ok"
    assert "pretrade_glance" in payload
    assert payload["pretrade_glance"]["ready"] is True
    assert payload["pretrade_glance"]["level"] == "PASS"
    assert "screener_counts" in payload
    assert str(payload["screener_counts"]["weight_core"]).startswith("nothing current")
    assert payload["screener_counts"]["tone"] == "warn"
    assert "next_buy_glance" in payload
    assert payload["next_buy_glance"]["ready"] is True
    assert payload["next_buy_glance"]["tone"] == "open"
    assert "Next buy" in payload["next_buy_glance"]["line"]
    assert "entry_gates_glance" in payload
    assert payload["entry_gates_glance"]["ready"] is True
    assert payload["entry_gates_glance"]["tone"] == "strict"
    assert "regime on" in payload["entry_gates_glance"]["line"]
    assert "calm_streak_glance" in payload
    assert payload["calm_streak_glance"]["ready"] is True
    assert "0/30" in payload["calm_streak_glance"]["line"]
    assert "promote_ab_glance" in payload
    assert payload["promote_ab_glance"]["ready"] is True
    assert "Window" in payload["promote_ab_glance"]["line"]
    assert "fee_burn_glance" in payload
    assert payload["fee_burn_glance"]["ready"] is True
    assert payload["fee_burn_glance"]["tone"] == "quiet"
    assert payload["fee_burn_glance"]["realized"] is None
    assert "€1.00 fees" in payload["fee_burn_glance"]["line"]
    assert "P&L" not in payload["fee_burn_glance"]["line"]
    assert "postmortem_glance" in payload
    assert payload["postmortem_glance"]["ready"] is False
    assert "book_learn_glance" in payload
    assert payload["book_learn_glance"]["ready"] is True
    assert "leftover" in payload["book_learn_glance"]["line"]
    assert any(a["symbol"] == "CASH" for a in payload["allocation"])
    assert any(a["symbol"] == "AAPL" for a in payload["allocation"])
    # Charts used to omit the chip and fall back to the static category index.
    assert payload["policy_honesty_warn"] is True
    assert payload["policy_honesty_meta"].startswith("warn · ")
    assert "Yahoo stale" in payload["policy_honesty_meta"]
    assert "quiet ·" in payload["policy_honesty_meta"]
    assert payload["policy_honesty_meta"] != "crypto · exits · AI · gates · fees"


def test_chart_payload_entry_gates_glance(tmp_path: Path, monkeypatch):
    _seed(tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    (tmp_path / "trader_config.json").write_text(
        json.dumps(
            {
                "regime_gate": True,
                "rs_gate": False,
                "breadth_gate": True,
                "promote_experiment_strategy": True,
            }
        )
    )
    payload = load_chart_payload(tmp_path)
    glance = payload["entry_gates_glance"]
    assert glance["ready"] is True
    assert glance["tone"] == "mixed"
    assert glance["regime"] is True
    assert glance["rs"] is False
    assert glance["breadth"] is True
    assert glance["promote"] is True
    assert "RS off" in glance["line"]


def test_chart_payload_calm_streak_glance(tmp_path: Path, monkeypatch):
    _seed(tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    (tmp_path / "paper_calm.json").write_text(
        json.dumps(
            {
                "streak_days": 12,
                "required_days": 30,
                "ready_for_compose_default": False,
                "detail": "fee quiet",
            }
        )
    )
    payload = load_chart_payload(tmp_path)
    glance = payload["calm_streak_glance"]
    assert glance["ready"] is True
    assert glance["tone"] == "progress"
    assert glance["streak"] == 12
    assert glance["required"] == 30
    assert "12/30" in glance["line"]
    assert "building" in glance["line"]
    assert "fee quiet" in glance["line"]



def test_chart_payload_promote_ab_glance(tmp_path: Path, monkeypatch):
    _seed(tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    (tmp_path / "trader_config.json").write_text(
        json.dumps({"promote_experiment_strategy": True})
    )
    payload = load_chart_payload(tmp_path)
    glance = payload["promote_ab_glance"]
    assert glance["ready"] is True
    assert glance["promote_on"] is True
    assert glance["protocol_ok"] is False
    assert glance["tone"] == "warn"
    assert "Window A" in glance["line"]
    assert "promote on" in glance["line"]


def test_chart_payload_learn_uses_scan_marks(tmp_path: Path, monkeypatch):
    """Charts Learn vs-start must follow scan MTM, not a quieter fill cost."""
    _seed(tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-07-26T10:00:00Z",
                "recommendations": [
                    {"symbol": "AAPL", "price": 120.0, "rank": 1}
                ],
            }
        ),
        encoding="utf-8",
    )
    payload = load_chart_payload(tmp_path)
    glance = payload["book_learn_glance"]
    assert glance["ready"] is True
    # cash 80000 + 10*120 = 81200 vs start 100000 → -18.8%
    assert glance["ret_pct"] is not None
    assert glance["ret_pct"] < -18.0
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        "{}", encoding="utf-8"
    )
    quiet = load_chart_payload(tmp_path)["book_learn_glance"]
    assert quiet["ret_pct"] is None
    assert "vs start n/a" in quiet["line"]
    bool_book = tmp_path / "boolpx"
    bool_book.mkdir()
    _seed(bool_book)
    (bool_book / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-07-26T10:00:00Z",
                "recommendations": [{"symbol": "AAPL", "price": True, "rank": 1}],
            }
        ),
        encoding="utf-8",
    )
    refused = load_chart_payload(bool_book)["book_learn_glance"]
    assert refused["ret_pct"] is None
    assert "+0.0%" not in refused["line"]


def test_chart_payload_fee_burn_glance(tmp_path: Path, monkeypatch):
    _seed(tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 8000,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 100},
                "total_fees_paid": 250,
            }
        )
    )
    payload = load_chart_payload(tmp_path)
    glance = payload["fee_burn_glance"]
    assert glance["ready"] is True
    assert glance["tone"] == "warn"
    assert glance["high"] is True
    assert glance["limit_eur"] == 200.0
    assert glance["headroom_eur"] == 0.0
    assert "2.5%" in glance["line"]
    assert "≥ €200 · 2%" in glance["line"] or ">= €200 · 2%" in glance["line"]
    assert "high" in glance["line"]


def test_chart_fee_burn_glance_realized_thin_unreadable(
    tmp_path: Path, monkeypatch
):
    """Partial sell P&L → fee-burn vs bit speaks thin (Overview Realized peer)."""
    from openbb_backend.charts import _fee_burn_glance_from_portfolio

    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 9000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 50,
            }
        )
    )
    (tmp_path / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-12-01 12:00:00",
                "type": "SELL",
                "symbol": "OK",
                "quantity": 1,
                "price": 100,
                "profit_loss": 5.5,
                "commission": 1,
            }
        )
        + "\n"
        + json.dumps(
            {
                "timestamp": "2026-12-01 13:00:00",
                "type": "SELL",
                "symbol": "BAD",
                "quantity": 1,
                "price": 100,
                "profit_loss": True,
                "commission": 1,
            }
        )
        + "\n"
    )
    portfolio = json.loads((tmp_path / "portfolio.json").read_text())
    glance = _fee_burn_glance_from_portfolio(tmp_path, portfolio)
    assert glance["ready"] is True
    assert glance["realized"] == 5.5
    assert glance["realized_unreadable"] == 1
    assert glance["realized_unreadable_share_pct"] == 50.0
    assert glance["realized_unreadable_share_severity"] == "hot"
    assert glance["realized_readable_n"] == 1
    assert glance["realized_readable_share_pct"] == 50.0
    assert (
        glance["realized_unreadable_vs_readable_lean"]
        == "unreadable vs readable clash · unreadable hot · readable ok"
    )
    assert glance["realized_unreadable_vs_readable_lean_warn"] is True
    assert glance["realized_unreadable_vs_readable_delta_pp"] == 0
    assert glance["realized_unreadable_vs_readable_delta_severity"] == "thin"
    assert (
        glance["realized_unreadable_vs_readable_lean_vs_delta"] == "align · thin"
    )
    assert glance["realized_unreadable_vs_readable_delta_lead"] == ""
    assert glance["realized_unreadable_vs_readable_delta_lead_size"] is None
    assert "vs €+5.50 P&L" in glance["line"]
    assert "vs €5.50 P&L" not in glance["line"]
    assert "thin · 1 unreadable" in glance["line"]
    assert "fees>P&L" in glance["line"]
    assert "TP/SL live" in glance["line"]
    assert glance.get("defensive_exits_live") is True
    # Lean/Δ may clip under FEE_BURN_LINE_CHARS — meta still speaks.
    assert glance["line"].endswith("…") or (
        "unreadable vs readable clash" in glance["line"]
    )
    # Charts reads the same fold payload the desk macros use.
    assert "realized_cascade" in glance
    if "unreadable vs readable clash" not in glance["line"]:
        assert "unreadable vs readable clash" in glance["realized_cascade"]
        assert glance["realized_cascade_warn"] is True


def test_chart_payload_stuck_capital_glance(tmp_path: Path, monkeypatch):
    import time

    _seed(tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    now = 1_700_000_000.0
    monkeypatch.setattr(time, "time", lambda: now)
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"EXPE": 10},
                "avg_buy_price": {"EXPE": 100},
                "total_fees_paid": 0,
            }
        )
    )
    (tmp_path / "entry_times.json").write_text(
        json.dumps({"EXPE": now - 48 * 3600})
    )
    (tmp_path / "trader_config.json").write_text(
        json.dumps({"min_hold_hours": 24})
    )
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "stock_breakouts": [
                    {"symbol": "EXPE", "price": 92.0, "pct_from_high": 0.05}
                ]
            }
        )
    )
    payload = load_chart_payload(tmp_path)
    glance = payload["stuck_capital_glance"]
    assert glance["ready"] is True
    assert glance["tone"] == "warn"
    assert glance["count"] == 1
    assert "EXPE" in glance["line"]
    assert "past min-hold underwater" in glance["line"]
    # EXPE 92 vs 100 is -8% — at/past live SL, so Book speaks hit.
    assert "live RR hit" in glance["line"]


def test_chart_payload_min_hold_lock_glance(tmp_path: Path, monkeypatch):
    import time

    _seed(tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    now = 1_700_000_000.0
    monkeypatch.setattr(time, "time", lambda: now)
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"AAPL": 5, "MSFT": 3},
                "avg_buy_price": {"AAPL": 100, "MSFT": 200},
                "total_fees_paid": 0,
            }
        )
    )
    (tmp_path / "entry_times.json").write_text(
        json.dumps(
            {
                "AAPL": now - 3600,
                "MSFT": now - 100_000,
            }
        )
    )
    (tmp_path / "trader_config.json").write_text(
        json.dumps({"min_hold_hours": 24})
    )
    payload = load_chart_payload(tmp_path)
    glance = payload["min_hold_lock_glance"]
    assert glance["ready"] is True
    assert glance["tone"] == "flat"
    assert glance["locked"] == 1
    assert glance["timed"] == 2
    assert glance["earliest_symbol"] == "AAPL"
    assert "1/2 in min-hold lock" in glance["line"]


def test_chart_payload_next_buy_glance(tmp_path: Path, monkeypatch):
    _seed(tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    payload = load_chart_payload(tmp_path)
    glance = payload["next_buy_glance"]
    assert glance["ready"] is True
    assert glance["tone"] == "open"
    assert glance["eur"] > 0
    assert glance["slots_open"] == 4
    assert "Next buy" in glance["line"]


def test_chart_payload_postmortem_glance(tmp_path: Path, monkeypatch):
    _seed(tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    (tmp_path / "trades.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "timestamp": "2026-07-20 10:00:00",
                        "type": "BUY",
                        "symbol": "AAPL",
                        "quantity": 10,
                        "price": 100,
                        "commission": 1,
                        "note": "momentum",
                    }
                ),
                json.dumps(
                    {
                        "timestamp": "2026-07-21 12:00:00",
                        "type": "SELL",
                        "symbol": "AAPL",
                        "quantity": 10,
                        "price": 108,
                        "commission": 1,
                        "exit_reason": "take_profit",
                        "profit_loss": 80,
                    }
                ),
            ]
        )
        + "\n"
    )
    payload = load_chart_payload(tmp_path)
    glance = payload["postmortem_glance"]
    assert glance["ready"] is True
    assert glance["tone"] == "up"
    assert glance["symbol"] == "AAPL"
    assert "Last exit · AAPL" in glance["line"]
    assert "take_profit" in glance["line"]
    assert "held " in glance["line"]
    assert "sold 2026-07-21" in glance["line"]
    assert "€+80.00" in glance["line"]
    assert "+8.0%" in glance["line"]


def test_chart_payload_book_risk_glance(tmp_path: Path, monkeypatch):
    _seed(tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    payload = load_chart_payload(tmp_path)
    glance = payload["book_risk_glance"]
    assert glance["ready"] is True
    assert glance["posture"] == "open"
    assert glance["slots"] == "1/5"
    assert "1/5" in glance["line"]


def test_chart_payload_pretrade_glance(tmp_path: Path, monkeypatch):
    _seed(tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    payload = load_chart_payload(tmp_path)
    glance = payload["pretrade_glance"]
    assert glance["ready"] is True
    assert glance["level"] == "PASS"
    assert glance["tone"] == "pass"


def test_chart_payload_soft_allow_glance(tmp_path: Path, monkeypatch):
    from stock_checker.gate_audit import record_soft_allow

    _seed(tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    record_soft_allow(tmp_path, "rs", "insufficient history")
    payload = load_chart_payload(tmp_path)
    glance = payload["soft_allow_glance"]
    assert glance["ready"] is True
    assert glance["tone"] == "warn"
    assert "[rs]" in glance["line"]
    assert "insufficient history" in glance["line"]


def test_chart_payload_scan_freshness_from_archive(tmp_path: Path, monkeypatch):
    from datetime import datetime, timedelta, timezone

    _seed(tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    scan_when = datetime.now(timezone.utc) - timedelta(minutes=5)
    stamp = scan_when.strftime("%Y-%m-%d %H:%M:%S")
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps({"scan_time": stamp})
    )
    payload = load_chart_payload(tmp_path)
    fresh = payload["scan_freshness"]
    assert fresh["ready"] is True
    assert fresh["tone"] == "fresh"
    assert fresh["scan_time"] == stamp


def test_chart_payload_breadth_glance_from_daily(tmp_path: Path, monkeypatch):
    _seed(tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    (tmp_path / "scan_breadth_daily.json").write_text(
        json.dumps(
            [
                {
                    "day": "2026-09-07",
                    "crypto_n": 4,
                    "crypto_up": 3,
                    "crypto_down": 1,
                    "crypto_big_movers": 1,
                    "stock_scan_n": 10,
                    "stock_scan_up": 6,
                    "stock_scan_down": 4,
                    "stock_within_5pct_high": 2,
                    "stock_breakouts_n": 3,
                }
            ]
        )
    )
    payload = load_chart_payload(tmp_path)
    glance = payload["breadth_glance"]
    assert glance["ready"] is True
    assert glance["tone"] == "up"
    assert "crypto 3/1" in glance["line"]
    assert "stock 6/4" in glance["line"]
    assert "venue unknown" in glance["line"]
    assert glance["pulse_venue"] == "unknown"
    assert "estimate · not full-universe" in glance["line"]
    assert glance["estimate"] is True
    assert glance["full_universe"] is False


def test_chart_payload_breadth_glance_backfills_day_batch(tmp_path: Path, monkeypatch):
    """Charts glance must not hide a no-price skip that daily history omitted."""
    _seed(tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    archive = tmp_path / "archive"
    archive.mkdir(parents=True, exist_ok=True)
    (archive / "opportunities_20261219_234335.json").write_text(
        json.dumps(
            {
                "stock_breakouts": [{"symbol": "ANT"}],
                "stock_scan_pulse": {
                    "stock_scan_n": 99,
                    "stock_scan_batch": 100,
                },
            }
        ),
        encoding="utf-8",
    )
    (archive / "opportunities_20261219_234335.txt").write_text(
        "PAPER SCAN\n", encoding="utf-8"
    )
    (tmp_path / "scan_breadth_daily.json").write_text(
        json.dumps(
            [
                {
                    "day": "2026-12-19",
                    "crypto_n": 2,
                    "crypto_up": 2,
                    "crypto_down": 0,
                    "stock_scan_n": 99,
                    "stock_scan_up": 80,
                    "stock_scan_down": 19,
                    "stock_within_5pct_high": 10,
                    "stock_breakouts_n": 10,
                }
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    glance = load_chart_payload(tmp_path)["breadth_glance"]
    assert "99/100 priced" in glance["line"]


def test_chart_payload_breadth_glance_backfills_day_sleeves(
    tmp_path: Path, monkeypatch
):
    """Charts glance must not hide fund/crypto sleeves that daily history omitted."""
    _seed(tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    archive = tmp_path / "archive"
    archive.mkdir(parents=True, exist_ok=True)
    (archive / "opportunities_20261219_234335.json").write_text(
        json.dumps(
            {
                "listed_funds": [{"symbol": "SPY"}] * 7,
                "crypto_leaders": [{"symbol": "BTC-USD"}, {"symbol": "ETH-USD"}],
                "stock_breakouts": [{"symbol": "ANT"}],
                "stock_scan_pulse": {
                    "stock_scan_n": 99,
                    "stock_scan_batch": 100,
                },
            }
        ),
        encoding="utf-8",
    )
    (archive / "opportunities_20261219_234335.txt").write_text(
        "PAPER SCAN\n", encoding="utf-8"
    )
    (tmp_path / "scan_breadth_daily.json").write_text(
        json.dumps(
            [
                {
                    "day": "2026-12-19",
                    "crypto_n": 2,
                    "crypto_up": 2,
                    "crypto_down": 0,
                    "stock_scan_n": 99,
                    "stock_scan_up": 80,
                    "stock_scan_down": 19,
                    "stock_within_5pct_high": 10,
                    "stock_breakouts_n": 10,
                }
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    glance = load_chart_payload(tmp_path)["breadth_glance"]
    assert "funds 7 · crypto 2" in glance["line"]


def test_chart_payload_breadth_glance_matches_desk_14_day_window(
    tmp_path: Path, monkeypatch
):
    """Charts density must use the same 14-day window as Overview / Breadth."""
    from openbb_backend.charts import _scan_breadth_history_rows
    from openbb_backend.desk import (
        BREADTH_GLANCE_HISTORY_DAYS,
        clip_breadth_glance_history,
    )

    _seed(tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    rows = []
    for i in range(18):
        day = f"2026-12-{i + 1:02d}"
        rows.append(
            {
                "day": day,
                "crypto_n": 2,
                "crypto_up": 0,
                "crypto_down": 2,
                "stock_scan_n": 10,
                "stock_scan_up": 6,
                "stock_scan_down": 4,
                "stock_within_5pct_high": 0,
                "stock_breakouts_n": 0,
            }
        )
    (tmp_path / "scan_breadth_daily.json").write_text(
        json.dumps(rows) + "\n", encoding="utf-8"
    )
    hist = _scan_breadth_history_rows(tmp_path)
    assert len(hist) == BREADTH_GLANCE_HISTORY_DAYS
    assert hist[0]["day"] == "2026-12-05"
    assert hist[-1]["day"] == "2026-12-18"
    glance = load_chart_payload(tmp_path)["breadth_glance"]
    assert "density 0% (0/14)" in glance["line"]
    assert "0/18" not in glance["line"]
    assert clip_breadth_glance_history(True) == []
    assert clip_breadth_glance_history(rows, True)[-1]["day"] == "2026-12-18"
    assert len(clip_breadth_glance_history(rows, True)) == 14
    prior = clip_breadth_glance_history(rows, through_day="2026-12-17")
    assert len(prior) == BREADTH_GLANCE_HISTORY_DAYS
    assert prior[0]["day"] == "2026-12-04"
    assert prior[-1]["day"] == "2026-12-17"
    assert clip_breadth_glance_history(rows, through_day=True)[-1]["day"] == (
        "2026-12-18"
    )


def test_chart_last_bar_meta_fresh_aging_stale():
    """tradermonty #675 display-only: last daily close age band."""
    from datetime import datetime, timezone

    from openbb_backend.charts import chart_last_bar_meta

    now = datetime(2026, 11, 8, 12, 0, tzinfo=timezone.utc)
    fresh = chart_last_bar_meta(
        [{"t": "2026-11-08T10:00:00Z", "close": 100}], now=now
    )
    assert fresh["bar_freshness"] == "fresh"
    assert fresh["last_bar"] == "2026-11-08"
    assert fresh["bar_age_label"]

    aging = chart_last_bar_meta(
        [{"t": "2026-11-07T10:00:00Z", "close": 100}], now=now
    )
    assert aging["bar_freshness"] == "aging"

    stale = chart_last_bar_meta(
        [{"t": "2026-11-01T00:00:00Z", "close": 100}], now=now
    )
    assert stale["bar_freshness"] == "stale"
    assert stale["last_bar"] == "2026-11-01"
    assert chart_last_bar_meta([])["bar_freshness"] == ""
    assert chart_last_bar_meta([{"t": "nope", "close": 1}])["bar_freshness"] == ""


def test_chart_price_bars_glance_share_after_spoken():
    """Book-level aging|stale ownership after per-legend bits (display only)."""
    from openbb_backend.charts import (
        chart_price_bars_aging_stale_delta,
        chart_price_bars_aging_stale_delta_lead,
        chart_price_bars_aging_stale_delta_lead_size,
        chart_price_bars_aging_stale_lead,
        chart_price_bars_aging_stale_lead_size,
        chart_price_bars_aging_stale_lean,
        chart_price_bars_aging_stale_sample_gap,
        chart_price_bars_aging_stale_share_bands,
        chart_price_bars_delta_lead_size_moods,
        chart_price_bars_glance,
        chart_price_bars_lean_meta,
        chart_price_bars_spoken_vs_fresh_delta,
        chart_price_bars_spoken_vs_fresh_delta_lead,
        chart_price_bars_spoken_vs_fresh_delta_lead_size,
        chart_price_bars_spoken_vs_fresh_lead,
        chart_price_bars_spoken_vs_fresh_lead_size,
        chart_price_bars_spoken_vs_fresh_lean,
        chart_price_bars_spoken_vs_fresh_sample_gap,
        chart_price_bars_vs_fresh,
    )

    assert chart_price_bars_glance([])["ready"] is False
    assert chart_price_bars_glance(
        [{"bar_freshness": "fresh"}, {"bar_freshness": "fresh"}]
    )["ready"] is False

    hot = chart_price_bars_glance(
        [
            {"bar_freshness": "stale"},
            {"bar_freshness": "stale"},
            {"bar_freshness": "fresh"},
        ]
    )
    assert hot["ready"] is True
    assert hot["n_stale"] == 2
    assert hot["n_spoken"] == 2
    assert hot["spoken_share_pct"] == 66.7
    assert hot["spoken_share_severity"] == "hot"
    assert hot["tone"] == "warn"
    assert hot["bit_core"] == "2 bars stale · hot · 66.7%"
    assert hot["line"] == hot["bit_core"]
    assert "2 bars stale" in hot["bit"]
    assert "hot · 66.7%" in hot["bit"]
    assert hot["vs_fresh"] == "vs 1 fresh · thin · 33.3%"
    assert hot["vs_fresh_severity"] == "thin"
    assert "vs 1 fresh · thin · 33.3%" in hot["bit"]
    assert "vs 1 fresh · thin · 33.3%" in hot["lean"]
    assert hot["spoken_vs_fresh_lead"] == "lead spoken · 66.7%"
    assert hot["spoken_vs_fresh_lead_name"] == "spoken"
    assert hot["spoken_vs_fresh_lead_share_pct"] == 66.7
    assert "lead spoken · 66.7%" in hot["bit"]
    assert "lead spoken · 67%" not in hot["bit"]
    assert hot["bit"].index("vs 1 fresh") < hot["bit"].index("lead spoken")
    assert hot["spoken_vs_fresh_lead_size"] == 2.0
    assert hot["spoken_vs_fresh_lead_size_louder"] == 2
    assert hot["spoken_vs_fresh_lead_size_quieter"] == 1
    assert "sf size · 2×" in hot["bit"]
    assert "sf size sides · spoken 2 · fresh 1" in hot["bit"]
    assert "louder" not in hot["bit"]
    assert "quieter" not in hot["bit"]
    assert hot["spoken_vs_fresh_lean"] == "spoken vs fresh align · hot|thin"
    assert hot["spoken_vs_fresh_lean_warn"] is False
    assert "spoken vs fresh align · hot|thin" in hot["bit"]
    assert "spoken vs fresh align · hot|thin" in hot["lean"]
    assert hot["bit"].index("sf size") < hot["bit"].index(
        "spoken vs fresh align"
    )
    # spoken 66.7 − fresh 33.3 → +33.4pp wide; adverse hot|thin + wide warns
    assert hot["spoken_vs_fresh_delta_pp"] == 33.4
    assert hot["spoken_vs_fresh_delta_severity"] == "wide"
    assert hot["spoken_vs_fresh_lean_vs_delta"] == "align · wide"
    assert hot["spoken_vs_fresh_lean_vs_delta_warn"] is True
    assert "Δ wide · +33.4pp" in hot["bit"]
    assert "Δ wide · +33pp" not in hot["bit"]
    assert "lean vs Δ align · wide" in hot["bit"]
    assert hot["bit"].index("spoken vs fresh align") < hot["bit"].index(
        "Δ wide"
    )
    assert hot["spoken_vs_fresh_delta_lead"] == "spoken"
    assert "Δ lead · spoken" in hot["bit"]
    assert "Δ lead · spoken" in hot["lean"]
    assert hot["bit"].index("lean vs Δ") < hot["bit"].index("Δ lead · spoken")
    # louder 66.7% ÷ quieter 33.3% → ~2×; named spoken|fresh sides
    assert hot["spoken_vs_fresh_delta_lead_size"] == 2.0
    assert hot["spoken_vs_fresh_delta_lead_size_louder"] == 66.7
    assert hot["spoken_vs_fresh_delta_lead_size_quieter"] == 33.3
    assert "Δ lead size · 2×" in hot["bit"]
    assert "Δ lead size sides · spoken 66.7% · fresh 33.3%" in hot["bit"]
    assert hot["bit"].index("Δ lead · spoken") < hot["bit"].index(
        "Δ lead size · 2×"
    )
    assert hot["aging_stale_lead"] == ""  # sole-side silent
    assert hot["aging_stale_lead_size"] is None
    assert hot["aging_stale_lean"] == ""  # sole-side silent
    assert hot["aging_share_pct"] is None
    assert hot["aging_stale_delta_pp"] is None  # lean silent → no as Δ
    assert hot["aging_stale_delta_severity"] == ""
    assert hot["aging_stale_delta_lead"] == ""
    assert hot["lean_warn"] is True
    assert hot["lean_meta"].startswith("warn ·")
    assert "vs fresh" in hot["lean_meta"]
    assert "spoken" in hot["lean_meta"]
    assert "sf size" in hot["lean_meta"] or "sf sides" in hot["lean_meta"]

    mixed = chart_price_bars_glance(
        [
            {"bar_freshness": "aging"},
            {"bar_freshness": "stale"},
            {"bar_freshness": "fresh"},
            {"bar_freshness": "fresh"},
        ]
    )
    assert mixed["bit"].startswith("1 aging · 1 stale")
    assert mixed["bit_core"].startswith("1 aging · 1 stale")
    assert mixed["spoken_share_pct"] == 50.0
    assert mixed["spoken_share_severity"] == "hot"
    assert mixed["vs_fresh"] == "vs 2 fresh · 50%"
    assert mixed["vs_fresh_severity"] == ""  # mid
    assert mixed["spoken_vs_fresh_sample_gap"] == "spoken/fresh tied"
    assert "spoken/fresh tied" in mixed["bit"]
    assert "spoken/fresh tied" in mixed["lean"]
    assert mixed["spoken_vs_fresh_lead_size"] is None  # tied → no sf size
    # spoken hot + mid fresh → clash (sole lean)
    assert mixed["spoken_vs_fresh_lean"] == (
        "spoken vs fresh clash · spoken hot · fresh ok"
    )
    assert mixed["spoken_vs_fresh_lean_warn"] is True
    assert "spoken vs fresh clash · spoken hot · fresh ok" in mixed["lean"]
    # spoken 50 − fresh 50 → 0pp thin; lean vs Δ align · thin (no adverse warn)
    assert mixed["spoken_vs_fresh_delta_pp"] == 0
    assert mixed["spoken_vs_fresh_delta_severity"] == "thin"
    assert mixed["spoken_vs_fresh_lean_vs_delta"] == "align · thin"
    assert mixed["spoken_vs_fresh_lean_vs_delta_warn"] is False
    assert "Δ thin · 0pp" in mixed["bit"]
    assert "lean vs Δ align · thin" in mixed["bit"]
    assert mixed["spoken_vs_fresh_delta_lead"] == ""  # 0pp silent
    assert "Δ lead ·" not in mixed["bit"]
    assert mixed["spoken_vs_fresh_delta_lead_size"] is None
    assert "Δ lead size" not in mixed["bit"]
    assert mixed["aging_stale_sample_gap"] == "aging/stale tied"
    assert "aging/stale tied" in mixed["bit"]
    assert mixed["bit"].index("spoken/fresh tied") < mixed["bit"].index(
        "aging/stale tied"
    )
    assert mixed["aging_stale_lead_size"] is None  # tied → no size
    # 50/50 → both hot → clash (postmortem skip-reason parity)
    assert mixed["aging_share_pct"] == 50
    assert mixed["stale_share_pct"] == 50
    assert mixed["aging_share_severity"] == "hot"
    assert mixed["stale_share_severity"] == "hot"
    assert mixed["aging_stale_lean"] == (
        "aging vs stale clash · aging hot · stale hot"
    )
    assert mixed["aging_stale_lean_warn"] is True
    assert "aging vs stale clash · aging hot · stale hot" in mixed["lean"]
    assert mixed["bit"].index("aging/stale tied") < mixed["bit"].index(
        "aging vs stale clash"
    )
    # aging 50 − stale 50 → 0pp thin; as Δ distinct from spoken/fresh Δ
    assert mixed["aging_stale_delta_pp"] == 0
    assert mixed["aging_stale_delta_severity"] == "thin"
    assert mixed["aging_stale_lean_vs_delta"] == "align · thin"
    assert mixed["aging_stale_lean_vs_delta_warn"] is False
    assert "as Δ thin · 0pp" in mixed["bit"]
    assert "as lean vs Δ align · thin" in mixed["bit"]
    assert mixed["bit"].index("aging vs stale clash") < mixed["bit"].index(
        "as Δ thin"
    )
    assert mixed["aging_stale_delta_lead"] == ""  # 0pp silent
    assert "as Δ lead ·" not in mixed["bit"]
    assert mixed["lean_warn"] is True
    assert "sf tied" in mixed["lean_meta"]
    # Cap 4 stages → aging/stale tied / as lean / as Δ may clip as +N.
    assert (
        "as tied" in mixed["lean_meta"]
        or "as lean" in mixed["lean_meta"]
        or "as Δ" in mixed["lean_meta"]
        or "+1" in mixed["lean_meta"]
        or "Δ" in mixed["lean_meta"]
    )

    lead = chart_price_bars_glance(
        [
            {"bar_freshness": "aging"},
            {"bar_freshness": "stale"},
            {"bar_freshness": "stale"},
            {"bar_freshness": "fresh"},
        ]
    )
    assert lead["aging_stale_lead"] == "lead stale · 66.7%"
    assert lead["aging_stale_lead_name"] == "stale"
    assert lead["aging_stale_lead_share_pct"] == 66.7
    assert "lead stale · 66.7%" in lead["bit"]
    assert "lead stale · 66.7%" in lead["lean"]
    assert lead["vs_fresh"] == "vs 1 fresh · thin · 25%"
    assert lead["spoken_vs_fresh_lead"] == "lead spoken · 75%"
    assert "lead spoken · 75%" in lead["bit"]
    assert lead["spoken_vs_fresh_lead_size"] == 3.0
    assert lead["spoken_vs_fresh_lead_size_louder"] == 3
    assert lead["spoken_vs_fresh_lead_size_quieter"] == 1
    assert "sf size · 3×" in lead["bit"]
    assert "sf size sides · spoken 3 · fresh 1" in lead["bit"]
    assert lead["bit"].index("lead spoken") < lead["bit"].index("sf size")
    assert lead["spoken_vs_fresh_lean"] == "spoken vs fresh align · hot|thin"
    assert "spoken vs fresh align · hot|thin" in lead["bit"]
    assert lead["bit"].index("sf size") < lead["bit"].index(
        "spoken vs fresh align"
    )
    # spoken 75 − fresh 25 → +50pp wide; adverse hot|thin + wide warns
    assert lead["spoken_vs_fresh_delta_pp"] == 50
    assert lead["spoken_vs_fresh_delta_severity"] == "wide"
    assert lead["spoken_vs_fresh_lean_vs_delta"] == "align · wide"
    assert lead["spoken_vs_fresh_lean_vs_delta_warn"] is True
    assert "Δ wide · +50pp" in lead["bit"]
    assert "lean vs Δ align · wide" in lead["bit"]
    assert lead["bit"].index("spoken vs fresh align") < lead["bit"].index(
        "Δ wide"
    )
    assert lead["spoken_vs_fresh_delta_lead"] == "spoken"
    assert "Δ lead · spoken" in lead["bit"]
    assert lead["bit"].index("lean vs Δ") < lead["bit"].index("Δ lead · spoken")
    # louder 75% ÷ quieter 25% → 3×; named spoken|fresh sides
    assert lead["spoken_vs_fresh_delta_lead_size"] == 3.0
    assert lead["spoken_vs_fresh_delta_lead_size_louder"] == 75.0
    assert lead["spoken_vs_fresh_delta_lead_size_quieter"] == 25.0
    assert "Δ lead size · 3×" in lead["bit"]
    assert "Δ lead size sides · spoken 75% · fresh 25%" in lead["bit"]
    assert lead["bit"].index("Δ lead · spoken") < lead["bit"].index(
        "Δ lead size · 3×"
    )
    assert lead["bit"].index("Δ lead size · 3×") < lead["bit"].index(
        "lead stale"
    )
    assert lead["aging_stale_sample_gap"] == ""
    assert lead["aging_stale_lead_size"] == 2.0
    assert lead["aging_stale_lead_size_louder"] == 2
    assert lead["aging_stale_lead_size_quieter"] == 1
    assert "lead size · 2×" in lead["bit"]
    assert "lead size sides · stale 2 · aging 1" in lead["bit"]
    assert "louder" not in lead["bit"]
    assert "quieter" not in lead["bit"]
    assert "lead size · 2×" in lead["lean"]
    assert "lead size sides · stale 2 · aging 1" in lead["lean"]
    # aging 33.3 mid · stale 66.7 hot → sole hot clash warns
    assert lead["aging_share_pct"] == 33.3
    assert lead["stale_share_pct"] == 66.7
    assert lead["aging_share_severity"] == ""
    assert lead["stale_share_severity"] == "hot"
    assert lead["aging_stale_lean"] == (
        "aging vs stale clash · aging ok · stale hot"
    )
    assert lead["aging_stale_lean_warn"] is True
    assert "aging vs stale clash · aging ok · stale hot" in lead["lean"]
    assert lead["bit"].index("lead size sides") < lead["bit"].index(
        "aging vs stale clash"
    )
    # aging 33.3 − stale 66.7 → −33.4pp wide; complementary calm → no asΔ warn
    assert lead["aging_stale_delta_pp"] == -33.4
    assert lead["aging_stale_delta_severity"] == "wide"
    assert lead["aging_stale_lean_vs_delta"] == "align · wide"
    assert lead["aging_stale_lean_vs_delta_warn"] is False
    assert "as Δ wide · -33.4pp" in lead["bit"]
    assert "as lean vs Δ align · wide" in lead["bit"]
    assert lead["bit"].index("aging vs stale clash") < lead["bit"].index(
        "as Δ wide"
    )
    # aging% − stale% negative → stale owns as Δ; distinct from spoken Δ lead
    assert lead["aging_stale_delta_lead"] == "stale"
    assert "as Δ lead · stale" in lead["bit"]
    assert "as Δ lead · stale" in lead["lean"]
    assert lead["bit"].index("as lean vs Δ") < lead["bit"].index(
        "as Δ lead · stale"
    )
    # quieter aging% > 0 → as Δ lead size + named sides (≠ spoken Δ lead size)
    assert lead["aging_stale_delta_lead_size"] == round(66.7 / 33.3, 2)
    assert lead["aging_stale_delta_lead_size_louder"] == 66.7
    assert lead["aging_stale_delta_lead_size_quieter"] == 33.3
    assert "as Δ lead size · 2×" in lead["bit"]
    assert "as Δ lead size sides · stale 66.7% · aging 33.3%" in lead["bit"]
    assert "quieter" not in lead["bit"]
    assert lead["bit"].index("as Δ lead · stale") < lead["bit"].index(
        "as Δ lead size ·"
    )
    # spoken/fresh 3× vs aging/stale 2× → size moods clash (warn)
    assert lead["delta_lead_size_moods"] == (
        "clash · spoken/fresh 3× · aging/stale 2×"
    )
    assert lead["delta_lead_size_moods_warn"] is True
    assert (
        "Δ size moods clash · spoken/fresh 3× · aging/stale 2×"
        in lead["lean"]
    )
    assert lead["bit"].index("as Δ lead size sides") < lead["bit"].index(
        "Δ size moods"
    )
    assert lead["lean_warn"] is True
    assert lead["lean_meta"].startswith("warn ·")
    # Cap 4 stages → later as Δ size / sides / size moods clipped as +N.
    assert (
        "+1" in lead["lean_meta"]
        or "sf size" in lead["lean_meta"]
        or "as lean" in lead["lean_meta"]
        or "as Δ size" in lead["lean_meta"]
        or "as Δ lead" in lead["lean_meta"]
        or "as Δ" in lead["lean_meta"]
        or "Δ size moods" in lead["lean_meta"]
    )

    # Complementary hot|quiet after lead size (3 stale · 1 aging)
    as_align = chart_price_bars_glance(
        [
            {"bar_freshness": "aging"},
            {"bar_freshness": "stale"},
            {"bar_freshness": "stale"},
            {"bar_freshness": "stale"},
        ]
    )
    assert as_align["aging_share_pct"] == 25
    assert as_align["stale_share_pct"] == 75
    assert as_align["aging_share_severity"] == "quiet"
    assert as_align["stale_share_severity"] == "hot"
    assert as_align["aging_stale_lean"] == "aging vs stale align · quiet|hot"
    assert as_align["aging_stale_lean_warn"] is False
    assert "aging vs stale align · quiet|hot" in as_align["lean"]
    assert as_align["bit"].index("lead size") < as_align["bit"].index(
        "aging vs stale align"
    )
    # aging 25 − stale 75 → −50pp wide; quiet|hot stays calm (no asΔ warn)
    assert as_align["aging_stale_delta_pp"] == -50
    assert as_align["aging_stale_delta_severity"] == "wide"
    assert as_align["aging_stale_lean_vs_delta"] == "align · wide"
    assert as_align["aging_stale_lean_vs_delta_warn"] is False
    assert "as Δ wide · -50pp" in as_align["bit"]
    assert "as lean vs Δ align · wide" in as_align["bit"]
    assert as_align["bit"].index("aging vs stale align") < as_align["bit"].index(
        "as Δ wide"
    )
    assert as_align["aging_stale_delta_lead"] == "stale"
    assert "as Δ lead · stale" in as_align["bit"]
    assert as_align["bit"].index("as lean vs Δ") < as_align["bit"].index(
        "as Δ lead · stale"
    )
    assert as_align["aging_stale_delta_lead_size"] == 3.0
    assert as_align["aging_stale_delta_lead_size_louder"] == 75.0
    assert as_align["aging_stale_delta_lead_size_quieter"] == 25.0
    assert "as Δ lead size · 3×" in as_align["bit"]
    assert "as Δ lead size sides · stale 75% · aging 25%" in as_align["bit"]
    assert as_align["bit"].index("as Δ lead · stale") < as_align["bit"].index(
        "as Δ lead size ·"
    )
    # all-spoken → spoken/fresh Δ lead size silent → size moods silent
    assert as_align["spoken_vs_fresh_delta_lead_size"] is None
    assert as_align["delta_lead_size_moods"] == ""
    assert as_align["delta_lead_size_moods_warn"] is False
    assert "Δ size moods" not in as_align["lean"]

    all_spoken = chart_price_bars_glance(
        [
            {"bar_freshness": "stale"},
            {"bar_freshness": "aging"},
        ]
    )
    assert all_spoken["vs_fresh"] == "vs 0 fresh · thin · 0%"
    assert all_spoken["spoken_vs_fresh_lead"] == ""  # sole-side silent
    assert all_spoken["spoken_vs_fresh_sample_gap"] == ""
    assert all_spoken["spoken_vs_fresh_lead_size"] is None

    assert chart_price_bars_aging_stale_lead(2, 1)[0] == "lead aging · 66.7%"
    # Live Charts 9 aging / 4 stale of 13 is 69.2%, not whole 69%.
    assert chart_price_bars_aging_stale_lead(9, 4) == (
        "lead aging · 69.2%",
        "aging",
        69.2,
    )
    assert chart_price_bars_aging_stale_sample_gap(1, 1) == "aging/stale tied"
    assert chart_price_bars_aging_stale_lead(3, 0)[0] == ""
    assert chart_price_bars_aging_stale_share_bands(1, 3) == (
        25.0,
        "quiet",
        75.0,
        "hot",
    )
    assert chart_price_bars_aging_stale_share_bands(9, 4) == (
        69.2,
        "hot",
        30.8,
        "",
    )
    assert chart_price_bars_aging_stale_share_bands(1, 1) == (
        50.0,
        "hot",
        50.0,
        "hot",
    )
    assert chart_price_bars_aging_stale_share_bands(3, 0) == (
        None,
        "",
        None,
        "",
    )
    assert chart_price_bars_aging_stale_lean("quiet", "hot") == (
        "aging vs stale align · quiet|hot",
        False,
    )
    assert chart_price_bars_aging_stale_lean("hot", "quiet") == (
        "aging vs stale align · hot|quiet",
        False,
    )
    assert chart_price_bars_aging_stale_lean("hot", "hot") == (
        "aging vs stale clash · aging hot · stale hot",
        True,
    )
    assert chart_price_bars_aging_stale_lean("", "hot") == (
        "aging vs stale clash · aging ok · stale hot",
        True,
    )
    assert chart_price_bars_aging_stale_lean("", "") == ("", False)
    assert chart_price_bars_aging_stale_delta(
        25, 75, lean_bit="aging vs stale align · quiet|hot"
    ) == (-50, "wide", "align · wide", False)
    assert chart_price_bars_aging_stale_delta(
        50, 50, lean_bit="aging vs stale clash · aging hot · stale hot"
    ) == (0, "thin", "align · thin", False)
    assert chart_price_bars_aging_stale_delta(
        42, 58, lean_bit="aging vs stale clash · aging ok · stale hot"
    ) == (-16, "", "clash · lean · Δ mid", True)
    assert chart_price_bars_aging_stale_delta(25, 75, lean_bit="") == (
        None,
        "",
        "",
        False,
    )
    assert (
        chart_price_bars_aging_stale_delta_lead(
            -33.4, "wide", lean_vs_delta="align · wide"
        )
        == "stale"
    )
    assert (
        chart_price_bars_aging_stale_delta_lead(
            50, "wide", lean_vs_delta="align · wide"
        )
        == "aging"
    )
    assert (
        chart_price_bars_aging_stale_delta_lead(
            0, "thin", lean_vs_delta="align · thin"
        )
        == ""
    )
    assert (
        chart_price_bars_aging_stale_delta_lead(
            -16, "", lean_vs_delta="clash · lean · Δ mid"
        )
        == ""
    )
    assert (
        chart_price_bars_aging_stale_delta_lead(
            -33.4, "wide", lean_vs_delta=""
        )
        == ""
    )
    assert chart_price_bars_aging_stale_delta_lead_size(
        33.3, 66.7, delta_lead="stale"
    ) == (round(66.7 / 33.3, 2), 66.7, 33.3)
    assert chart_price_bars_aging_stale_delta_lead_size(
        25.0, 75.0, delta_lead="stale"
    ) == (3.0, 75.0, 25.0)
    assert chart_price_bars_aging_stale_delta_lead_size(
        75.0, 25.0, delta_lead="aging"
    ) == (3.0, 75.0, 25.0)
    assert chart_price_bars_aging_stale_delta_lead_size(
        75.0, 25.0, delta_lead=""
    ) == (None, None, None)
    assert chart_price_bars_aging_stale_delta_lead_size(
        100.0, 0.0, delta_lead="aging"
    ) == (None, None, None)
    assert chart_price_bars_delta_lead_size_moods(3.0, 3.0) == (
        "align · both 3×",
        True,
    )
    assert chart_price_bars_delta_lead_size_moods(1.5, 1.5) == (
        "align · both 1.5×",
        False,
    )
    assert chart_price_bars_delta_lead_size_moods(3.0, 2.0) == (
        "clash · spoken/fresh 3× · aging/stale 2×",
        True,
    )
    assert chart_price_bars_delta_lead_size_moods(None, 2.0) == ("", False)
    assert chart_price_bars_delta_lead_size_moods(2.0, None) == ("", False)
    assert chart_price_bars_delta_lead_size_moods(None, None) == ("", False)
    assert chart_price_bars_aging_stale_lead_size(2, 1, lead_name="aging") == (
        2.0,
        2,
        1,
    )
    assert chart_price_bars_aging_stale_lead_size(3, 1, lead_name="aging") == (
        3.0,
        3,
        1,
    )
    assert chart_price_bars_aging_stale_lead_size(1, 1, lead_name="") == (
        None,
        None,
        None,
    )
    assert chart_price_bars_aging_stale_lead_size(2, 0, lead_name="aging") == (
        None,
        None,
        None,
    )
    assert chart_price_bars_spoken_vs_fresh_lead_size(
        2, 1, lead_name="spoken"
    ) == (2.0, 2, 1)
    assert chart_price_bars_spoken_vs_fresh_lead_size(
        1, 3, lead_name="fresh"
    ) == (3.0, 3, 1)
    assert chart_price_bars_spoken_vs_fresh_lead_size(
        1, 1, lead_name=""
    ) == (None, None, None)
    assert chart_price_bars_spoken_vs_fresh_lead_size(
        2, 0, lead_name="spoken"
    ) == (None, None, None)
    assert chart_price_bars_spoken_vs_fresh_lean("hot", "thin") == (
        "spoken vs fresh align · hot|thin",
        False,
    )
    assert chart_price_bars_spoken_vs_fresh_lean("quiet", "strong") == (
        "spoken vs fresh align · quiet|strong",
        False,
    )
    assert chart_price_bars_spoken_vs_fresh_lean("hot", "strong") == (
        "spoken vs fresh clash · spoken hot · fresh strong",
        True,
    )
    assert chart_price_bars_spoken_vs_fresh_lean("hot", "") == (
        "spoken vs fresh clash · spoken hot · fresh ok",
        True,
    )
    assert chart_price_bars_spoken_vs_fresh_lean("", "") == ("", False)
    assert chart_price_bars_spoken_vs_fresh_delta(
        66.7,
        33.3,
        lean_bit="spoken vs fresh align · hot|thin",
    ) == (33.4, "wide", "align · wide", True)
    assert chart_price_bars_spoken_vs_fresh_delta(
        20.0,
        80.0,
        lean_bit="spoken vs fresh align · quiet|strong",
    ) == (-60, "wide", "align · wide", False)
    assert chart_price_bars_spoken_vs_fresh_delta(
        55.0,
        45.0,
        lean_bit="spoken vs fresh align · hot|thin",
    ) == (10, "", "clash · lean · Δ mid", True)
    assert chart_price_bars_spoken_vs_fresh_delta(
        66.7, 33.3, lean_bit=""
    ) == (None, "", "", False)
    # Refuse bool lean — str(True) must not unlock Δ after lean never spoke.
    assert chart_price_bars_spoken_vs_fresh_delta(
        66.7, 33.3, lean_bit=True  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert chart_price_bars_spoken_vs_fresh_delta(
        66.7, 33.3, lean_bit=False  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert (
        chart_price_bars_spoken_vs_fresh_delta_lead(
            33, "wide", lean_vs_delta="align · wide"
        )
        == "spoken"
    )
    assert (
        chart_price_bars_spoken_vs_fresh_delta_lead(
            -60, "wide", lean_vs_delta="align · wide"
        )
        == "fresh"
    )
    assert (
        chart_price_bars_spoken_vs_fresh_delta_lead(
            0, "thin", lean_vs_delta="align · thin"
        )
        == ""
    )
    assert (
        chart_price_bars_spoken_vs_fresh_delta_lead(
            10, "", lean_vs_delta="clash · lean · Δ mid"
        )
        == ""
    )
    assert (
        chart_price_bars_spoken_vs_fresh_delta_lead(
            33, "wide", lean_vs_delta=""
        )
        == ""
    )
    assert chart_price_bars_spoken_vs_fresh_delta_lead_size(
        66.7, 33.3, delta_lead="spoken"
    ) == (2.0, 66.7, 33.3)
    assert chart_price_bars_spoken_vs_fresh_delta_lead_size(
        20.0, 80.0, delta_lead="fresh"
    ) == (4.0, 80.0, 20.0)
    assert chart_price_bars_spoken_vs_fresh_delta_lead_size(
        75.0, 25.0, delta_lead=""
    ) == (None, None, None)
    assert chart_price_bars_spoken_vs_fresh_delta_lead_size(
        100.0, 0.0, delta_lead="spoken"
    ) == (None, None, None)
    # tradermonty #700/#655: True→1pp / 1× must not invent Charts Δ leads
    lean_sf = "spoken vs fresh align · quiet|strong"
    assert chart_price_bars_spoken_vs_fresh_delta(True, 75, lean_bit=lean_sf) == (
        None,
        "",
        "",
        False,
    )
    assert chart_price_bars_spoken_vs_fresh_delta(25, False, lean_bit=lean_sf) == (
        None,
        "",
        "",
        False,
    )
    assert (
        chart_price_bars_spoken_vs_fresh_delta_lead(
            True, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert chart_price_bars_spoken_vs_fresh_delta_lead_size(
        True, 75, delta_lead="fresh"
    ) == (None, None, None)
    assert chart_price_bars_spoken_vs_fresh_delta_lead_size(
        25, False, delta_lead="fresh"
    ) == (None, None, None)
    lean_as = "aging vs stale align · hot|quiet"
    assert chart_price_bars_aging_stale_delta(True, 75, lean_bit=lean_as) == (
        None,
        "",
        "",
        False,
    )
    assert chart_price_bars_aging_stale_delta(25, False, lean_bit=lean_as) == (
        None,
        "",
        "",
        False,
    )
    # Refuse bool lean — str(True) must not unlock Δ after lean never spoke.
    assert chart_price_bars_aging_stale_delta(
        75, 25, lean_bit=True  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert chart_price_bars_aging_stale_delta(
        75, 25, lean_bit=False  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert (
        chart_price_bars_aging_stale_delta_lead(
            True, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert chart_price_bars_aging_stale_delta_lead_size(
        True, 75, delta_lead="stale"
    ) == (None, None, None)
    assert chart_price_bars_aging_stale_delta_lead_size(
        25, False, delta_lead="stale"
    ) == (None, None, None)
    assert chart_price_bars_delta_lead_size_moods(True, 3.0) == ("", False)
    assert chart_price_bars_delta_lead_size_moods(2.0, False) == ("", False)
    assert chart_price_bars_vs_fresh(2, 1, 3) == (
        "vs 1 fresh · thin · 33.3%",
        1,
        33.3,
        "thin",
    )
    assert chart_price_bars_vs_fresh(1, 4, 5)[0] == "vs 4 fresh · strong · 80%"
    assert chart_price_bars_vs_fresh(3, 0, 3) == (
        "vs 0 fresh · thin · 0%",
        0,
        0.0,
        "thin",
    )
    assert chart_price_bars_vs_fresh(0, 2, 2) == ("", None, None, "")
    assert chart_price_bars_spoken_vs_fresh_lead(2, 1)[0] == "lead spoken · 66.7%"
    assert chart_price_bars_spoken_vs_fresh_lead(1, 2)[0] == "lead fresh · 66.7%"
    assert chart_price_bars_spoken_vs_fresh_lead(2, 1)[2] == 66.7
    assert "67%" not in chart_price_bars_spoken_vs_fresh_lead(2, 1)[0]
    assert chart_price_bars_spoken_vs_fresh_sample_gap(1, 1) == (
        "spoken/fresh tied"
    )
    assert chart_price_bars_spoken_vs_fresh_lead(3, 0)[0] == ""
    assert chart_price_bars_lean_meta("") == "quiet"
    assert chart_price_bars_lean_meta(
        "vs 1 fresh · thin · 25% · lead spoken · 75% · lead stale · 66.7% · "
        "lead size · 2× · lead size sides · stale 2 · aging 1",
        warn=True,
    ).startswith("warn ·")

    quiet = chart_price_bars_glance(
        [
            {"bar_freshness": "aging"},
            {"bar_freshness": "fresh"},
            {"bar_freshness": "fresh"},
            {"bar_freshness": "fresh"},
            {"bar_freshness": "fresh"},
        ]
    )
    assert quiet["spoken_share_severity"] == "quiet"
    assert quiet["bit_core"] == "1 bars aging · quiet · 20%"
    assert quiet["line"] == quiet["bit_core"]
    assert "1 bars aging" in quiet["bit"]
    assert "quiet · 20%" in quiet["bit"]
    assert quiet["vs_fresh"] == "vs 4 fresh · strong · 80%"
    assert "vs 4 fresh · strong · 80%" in quiet["bit"]
    assert "vs 4 fresh · strong · 80%" in quiet["lean"]
    assert quiet["spoken_vs_fresh_lead"] == "lead fresh · 80%"
    assert "lead fresh · 80%" in quiet["bit"]
    assert quiet["spoken_vs_fresh_lead_size"] == 4.0
    assert quiet["spoken_vs_fresh_lead_size_louder"] == 4
    assert quiet["spoken_vs_fresh_lead_size_quieter"] == 1
    assert "sf size · 4×" in quiet["bit"]
    assert "sf size sides · fresh 4 · spoken 1" in quiet["bit"]
    assert quiet["spoken_vs_fresh_lean"] == (
        "spoken vs fresh align · quiet|strong"
    )
    assert quiet["spoken_vs_fresh_lean_warn"] is False
    assert "spoken vs fresh align · quiet|strong" in quiet["bit"]
    assert "spoken vs fresh align · quiet|strong" in quiet["lean"]
    # spoken 20 − fresh 80 → −60pp wide; quiet|strong stays calm (no Δ warn)
    assert quiet["spoken_vs_fresh_delta_pp"] == -60
    assert quiet["spoken_vs_fresh_delta_severity"] == "wide"
    assert quiet["spoken_vs_fresh_lean_vs_delta"] == "align · wide"
    assert quiet["spoken_vs_fresh_lean_vs_delta_warn"] is False
    assert "Δ wide · -60pp" in quiet["bit"]
    assert "lean vs Δ align · wide" in quiet["bit"]
    assert quiet["spoken_vs_fresh_delta_lead"] == "fresh"
    assert "Δ lead · fresh" in quiet["bit"]
    assert quiet["spoken_vs_fresh_delta_lead_size"] == 4.0
    assert quiet["spoken_vs_fresh_delta_lead_size_louder"] == 80.0
    assert quiet["spoken_vs_fresh_delta_lead_size_quieter"] == 20.0
    assert "Δ lead size · 4×" in quiet["bit"]
    assert "Δ lead size sides · fresh 80% · spoken 20%" in quiet["bit"]
    assert quiet["bit"].index("Δ lead · fresh") < quiet["bit"].index(
        "Δ lead size · 4×"
    )
    assert quiet["tone"] == "aging"
    assert quiet["lean_warn"] is False
    assert quiet["lean_meta"].startswith("quiet ·")
    assert "fresh lead" in quiet["lean_meta"]
    assert "sf size" in quiet["lean_meta"] or "sf sides" in quiet["lean_meta"]
    assert quiet["aging_stale_lead"] == ""
    assert quiet["aging_stale_lead_size"] is None


def test_charts_js_price_bars_lean_fold() -> None:
    """Charts must fold ownership/lead cascade under bars lean (desk fold parity)."""
    src = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "charts.js"
    ).read_text()
    assert "if (glance.lean)" in src
    assert "glance.lean_warn" in src
    assert "glance.lean_meta" in src
    assert '"price-bars-lean"' in src
    assert '"price-bars-lean-body"' in src
    assert "bars lean " in src
    assert "renderPriceBarsGlance" in src


def test_price_panels_speak_stale_last_bar(tmp_path: Path, monkeypatch):
    """Relative-price panels carry last-bar freshness (display only)."""
    from openbb_backend.charts import build_price_panels

    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 90000,
                "holdings": {"AAPL": 5},
                "avg_buy_price": {"AAPL": 100},
            }
        )
    )
    (tmp_path / "archive").mkdir(parents=True)
    (tmp_path / "archive" / "opportunities_latest.json").write_text("{}")
    cache = tmp_path / "chart_bars"
    cache.mkdir()
    (cache / "AAPL.json").write_text(
        json.dumps(
            {
                "symbol": "AAPL",
                "interval": "1d",
                "fetched_at": 9e12,
                "points": [
                    {"t": "2026-10-01T00:00:00Z", "close": 100},
                    {"t": "2026-10-02T00:00:00Z", "close": 105},
                ],
            }
        )
    )
    panels = build_price_panels(tmp_path, live=False)
    assert len(panels) == 1
    assert panels[0]["last_bar"] == "2026-10-02"
    assert panels[0]["bar_freshness"] == "stale"
    assert panels[0]["bar_age_label"]
    # Missing scan print keeps the daily-close last.
    assert panels[0]["last"] == 105
    # History-only last is not a Book remaining-reward mark.
    assert panels[0]["live_rr_bit"] == ""


def _seed_price_panel_scan_book(data: Path, *, price: object) -> None:
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 90000,
                "holdings": {"AAPL": 5},
                "avg_buy_price": {"AAPL": 100},
            }
        )
    )
    (data / "archive").mkdir(parents=True, exist_ok=True)
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {"recommendations": [{"symbol": "AAPL", "price": price, "score": 40}]}
        )
    )
    cache = data / "chart_bars"
    cache.mkdir(exist_ok=True)
    (cache / "AAPL.json").write_text(
        json.dumps(
            {
                "symbol": "AAPL",
                "interval": "1d",
                "fetched_at": 9e12,
                "points": [
                    {"t": "2026-10-01T00:00:00Z", "close": 100},
                    {"t": "2026-10-02T00:00:00Z", "close": 105},
                ],
            }
        )
    )


def test_price_panels_now_uses_scan_mark_not_daily_close(
    tmp_path: Path, monkeypatch
):
    """Relative last must follow scan MTM, not a quieter daily close."""
    from openbb_backend.charts import build_price_panels

    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    _seed_price_panel_scan_book(tmp_path, price=150.0)
    panels = build_price_panels(tmp_path, live=False)
    assert len(panels) == 1
    panel = panels[0]
    assert panel["last"] == 150.0
    assert panel["change_pct"] == 50.0
    assert panel["points"][-1]["close"] == 150.0
    assert panel["points"][-2]["close"] == 105
    # Scan mark vs avg buy is already past stock TP +8%, so remaining RR hit.
    # Window +50% is not that Book band by itself.
    assert panel["live_rr_bit"] == "live RR hit"
    # Scan tip must not silence last daily-bar aging.
    assert panel["last_bar"] == "2026-10-02"
    assert panel["bar_freshness"] == "stale"


def test_price_panels_now_refuses_bool_scan_mark(tmp_path: Path, monkeypatch):
    """Bool scan price must not invent True→€1 into the relative last."""
    from openbb_backend.charts import build_price_panels

    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    _seed_price_panel_scan_book(tmp_path, price=True)
    panels = build_price_panels(tmp_path, live=False)
    assert panels[0]["last"] == 105
    assert panels[0]["last"] != 1
    assert panels[0]["points"][-1]["close"] == 105


def test_price_panels_now_mode_a_uses_shared_scan_marks(
    tmp_path: Path, monkeypatch
):
    """Mode A relative now tip reads scan marks from the shared root."""
    from openbb_backend.charts import build_price_panels

    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    ledger = tmp_path / "accounts" / "anna"
    ledger.mkdir(parents=True)
    _seed_price_panel_scan_book(ledger, price=150.0)
    (ledger / "archive" / "opportunities_latest.json").write_text("{}")
    (tmp_path / "archive").mkdir(exist_ok=True)
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {"recommendations": [{"symbol": "AAPL", "price": 150.0, "score": 40}]}
        )
    )
    cache = tmp_path / "chart_bars"
    cache.mkdir(exist_ok=True)
    (cache / "AAPL.json").write_text((ledger / "chart_bars" / "AAPL.json").read_text())
    panels = build_price_panels(ledger, shared_dir=tmp_path, live=False)
    assert panels[0]["last"] == 150.0
    # Ledger-only lookup has no archive — fall back to the daily close path.
    cost_panels = build_price_panels(ledger, live=False)
    assert cost_panels[0]["last"] == 105


def test_price_history_skips_nan(tmp_path: Path, monkeypatch):
    from openbb_backend.charts import fetch_price_history

    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    cache = tmp_path / "chart_bars"
    cache.mkdir()
    (cache / "AAPL.json").write_text(
        json.dumps(
            {
                "symbol": "AAPL",
                "fetched_at": 9e12,
                "points": [
                    {"t": "2026-07-01T00:00:00Z", "close": 100},
                    {"t": "2026-07-02T00:00:00Z", "close": float("nan")},
                    {"t": "2026-07-03T00:00:00Z", "close": 110},
                ],
            }
        )
    )
    pts = fetch_price_history("AAPL", tmp_path, live=False)
    assert len(pts) == 2
    assert all(p["close"] == p["close"] for p in pts)  # no NaN


def test_chart_points_from_hist_dedupes_daily_calendar_days():
    """xang1234 align_closes: Charts daily live points keep last same-day close."""
    from datetime import datetime, timedelta, timezone

    import pandas as pd

    from openbb_backend.charts import _chart_points_from_hist

    utc = timezone.utc
    ny = timezone(timedelta(hours=-5))
    frame = pd.DataFrame(
        {"Close": [9.0, 10.0, 10.5, 11.0]},
        index=[
            datetime(2024, 1, 1),
            datetime(2024, 1, 2, tzinfo=utc),
            datetime(2024, 1, 2, tzinfo=ny),
            datetime(2024, 1, 3),
        ],
    )
    daily = _chart_points_from_hist(frame, interval="1d")
    assert len(daily) == 3
    assert [p["close"] for p in daily] == [9.0, 10.5, 11.0]
    # Last same-day stamp wins (NY 2024-01-02 00:00 → 05:00Z).
    assert daily[1]["t"] == "2024-01-02T05:00:00Z"
    # Intraday keeps every finite close (no calendar collapse).
    intra = _chart_points_from_hist(frame, interval="15m")
    assert len(intra) == 4
    assert [p["close"] for p in intra] == [9.0, 10.0, 10.5, 11.0]


def test_dedupe_daily_chart_points_collapses_same_day():
    """xang1234 #847 cache consistency: daily cache points collapse on read."""
    from openbb_backend.charts import _dedupe_daily_chart_points

    raw = [
        {"t": "2024-01-01T00:00:00Z", "close": 9.0},
        {"t": "2024-01-02T00:00:00Z", "close": 10.0},
        {"t": "2024-01-02T05:00:00Z", "close": 10.5},
        {"t": "2024-01-03T00:00:00Z", "close": 11.0},
    ]
    daily = _dedupe_daily_chart_points(raw, interval="1d")
    assert [p["close"] for p in daily] == [9.0, 10.5, 11.0]
    assert daily[1]["t"] == "2024-01-02T05:00:00Z"
    # Intraday must not calendar-collapse.
    assert _dedupe_daily_chart_points(raw, interval="15m") == raw


def test_price_history_cache_hit_dedupes_daily_phantoms(
    tmp_path: Path, monkeypatch
):
    """Stale chart_bars with same-day dupes collapse before serve + rewrite."""
    from openbb_backend.charts import fetch_price_history

    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    cache = tmp_path / "chart_bars"
    cache.mkdir()
    payload = {
        "symbol": "AAPL",
        "interval": "1d",
        "fetched_at": time.time(),
        "points": [
            {"t": "2024-01-01T00:00:00Z", "close": 9.0},
            {"t": "2024-01-02T00:00:00Z", "close": 10.0},
            {"t": "2024-01-02T05:00:00Z", "close": 10.5},
            {"t": "2024-01-03T00:00:00Z", "close": 11.0},
        ],
    }
    path = cache / "AAPL.json"
    path.write_text(json.dumps(payload) + "\n")
    pts = fetch_price_history("AAPL", tmp_path, live=False)
    assert [p["close"] for p in pts] == [9.0, 10.5, 11.0]
    rewritten = json.loads(path.read_text())
    assert len(rewritten["points"]) == 3
    assert [p["close"] for p in rewritten["points"]] == [9.0, 10.5, 11.0]


def test_price_history_empty_live_preserves_cleaned_cache(
    tmp_path: Path, monkeypatch
):
    """xang1234 #847: empty Yahoo live must not wipe usable chart_bars."""
    import pandas as pd

    from openbb_backend.charts import fetch_price_history

    cache = tmp_path / "chart_bars"
    cache.mkdir()
    path = cache / "AAPL.json"
    stale_fetched = time.time() - 7 * 3600
    path.write_text(
        json.dumps(
            {
                "symbol": "AAPL",
                "interval": "1d",
                # Expired so live path runs.
                "fetched_at": stale_fetched,
                "points": [
                    {"t": "2024-01-01T00:00:00Z", "close": 9.0},
                    {"t": "2024-01-02T00:00:00Z", "close": 10.0},
                    {"t": "2024-01-02T05:00:00Z", "close": 10.5},
                ],
            }
        )
        + "\n"
    )

    def _empty_hist(symbol, period="3mo", interval="1d"):
        return pd.DataFrame(
            {"Close": [float("nan")]},
            index=pd.to_datetime(["2024-06-01"]),
        )

    monkeypatch.setattr(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        _empty_hist,
    )
    pts = fetch_price_history("AAPL", tmp_path, live=True)
    assert [p["close"] for p in pts] == [9.0, 10.5]
    # Disk cache must stay (no blank overwrite) + stamp keep-prior.
    on_disk = json.loads(path.read_text())
    assert [p["close"] for p in on_disk["points"]] == [9.0, 10.5]
    assert on_disk["fetched_at"] == stale_fetched
    assert isinstance(on_disk.get("empty_live_kept_at"), str)
    assert on_disk["empty_live_kept_at"]


def test_chart_keep_prior_bit_severity_and_glance():
    """xang1234 #849: stamped panel count speaks keep prior on Charts glance."""
    from openbb_backend.charts import (
        chart_keep_prior_bit,
        chart_keep_prior_book_share,
        chart_keep_prior_kept_count,
        chart_keep_prior_market_mix,
        chart_keep_prior_severity,
        chart_keep_prior_sleeve_counts,
        chart_keep_prior_venue_counts,
        chart_keep_prior_venue_mix,
        chart_keep_prior_vs_book_delta,
        chart_keep_prior_vs_book_delta_lead,
        chart_keep_prior_vs_book_delta_lead_size,
        chart_keep_prior_vs_book_lean,
        chart_price_bars_glance,
    )

    assert chart_keep_prior_severity(0) == "cold"
    assert chart_keep_prior_severity(1) == "thin"
    assert chart_keep_prior_severity(2) == "ok"
    assert chart_keep_prior_bit(0) is None
    assert chart_keep_prior_bit(1) == "keep prior · thin · 1"
    assert chart_keep_prior_bit(3) == "keep prior · ok · 3"

    # xang1234 #860: stock|crypto ownership of kept panels (breadth peer).
    assert chart_keep_prior_sleeve_counts(None) == (0, 0)
    assert chart_keep_prior_sleeve_counts([]) == (0, 0)
    assert chart_keep_prior_sleeve_counts(
        [{"empty_live_kept": True}]  # blank symbol → out
    ) == (0, 0)
    assert chart_keep_prior_kept_count(None) == 0
    assert chart_keep_prior_kept_count([]) == 0
    assert chart_keep_prior_kept_count(
        [{"empty_live_kept": True}, {"empty_live_kept": False}]
    ) == 1
    assert chart_keep_prior_sleeve_counts(
        [
            {"symbol": "BTC-USD", "empty_live_kept": True},
            {"symbol": "SPY", "empty_live_kept": False},
        ]
    ) == (1, 0)
    assert chart_keep_prior_sleeve_counts(
        [
            {"symbol": "BTC-USD", "empty_live_kept": True},
            {"symbol": "SPY", "empty_live_kept": True},
            {"symbol": "VWCE.DE", "empty_live_kept": True},
        ]
    ) == (1, 2)
    assert chart_keep_prior_market_mix(
        [{"symbol": "BTC-USD", "empty_live_kept": True}]
    ) == (" · crypto-only", "crypto-only", 100)
    assert chart_keep_prior_market_mix(
        [
            {"symbol": "SPY", "empty_live_kept": True},
            {"symbol": "VWCE.DE", "empty_live_kept": True},
        ]
    ) == (" · stock-only", "stock-only", 100)
    assert chart_keep_prior_market_mix(
        [
            {"symbol": "BTC-USD", "empty_live_kept": True},
            {"symbol": "SPY", "empty_live_kept": True},
        ]
    ) == (" · stock/crypto tied", "tied", 50)
    assert chart_keep_prior_market_mix(
        [
            {"symbol": "BTC-USD", "empty_live_kept": True},
            {"symbol": "SPY", "empty_live_kept": True},
            {"symbol": "VWCE.DE", "empty_live_kept": True},
        ]
    ) == (" · stock · 66.7%", "stock", 66.7)
    assert "67%" not in chart_keep_prior_market_mix(
        [
            {"symbol": "BTC-USD", "empty_live_kept": True},
            {"symbol": "SPY", "empty_live_kept": True},
            {"symbol": "VWCE.DE", "empty_live_kept": True},
        ]
    )[0]
    # xang1234 #862: blank-symbol stamped panels → market unknown
    # (no silent unlabeled equity bars day).
    assert chart_keep_prior_market_mix(
        [{"empty_live_kept": True}, {"symbol": "  ", "empty_live_kept": True}]
    ) == (" · market unknown", "unknown", None)
    assert chart_keep_prior_market_mix([]) == ("", "", None)
    assert chart_keep_prior_market_mix(
        [{"symbol": "SPY", "empty_live_kept": False}]
    ) == ("", "", None)

    # xang1234 #860: US|Xetra among kept equity panels (crypto/blank out).
    assert chart_keep_prior_venue_counts(None) == (0, 0)
    assert chart_keep_prior_venue_counts([]) == (0, 0)
    assert chart_keep_prior_venue_counts(
        [{"symbol": "BTC-USD", "empty_live_kept": True}]
    ) == (0, 0)
    assert chart_keep_prior_venue_counts(
        [
            {"symbol": "SPY", "empty_live_kept": True},
            {"symbol": "VWCE.DE", "empty_live_kept": True},
            {"symbol": "BTC-USD", "empty_live_kept": True},
            {"symbol": "AAPL", "empty_live_kept": False},
        ]
    ) == (1, 1)
    assert chart_keep_prior_venue_mix(
        [{"symbol": "SPY", "empty_live_kept": True}]
    ) == (" · US-only", "US-only", 100)
    assert chart_keep_prior_venue_mix(
        [{"symbol": "VWCE.DE", "empty_live_kept": True}]
    ) == (" · Xetra-only", "Xetra-only", 100)
    assert chart_keep_prior_venue_mix(
        [
            {"symbol": "SPY", "empty_live_kept": True},
            {"symbol": "VWCE.DE", "empty_live_kept": True},
        ]
    ) == (" · US/Xetra tied", "tied", 50)
    assert chart_keep_prior_venue_mix(
        [
            {"symbol": "SPY", "empty_live_kept": True},
            {"symbol": "AAPL", "empty_live_kept": True},
            {"symbol": "VWCE.DE", "empty_live_kept": True},
        ]
    ) == (" · US · 66.7%", "US", 66.7)
    assert "67%" not in chart_keep_prior_venue_mix(
        [
            {"symbol": "SPY", "empty_live_kept": True},
            {"symbol": "AAPL", "empty_live_kept": True},
            {"symbol": "VWCE.DE", "empty_live_kept": True},
        ]
    )[0]
    assert chart_keep_prior_venue_mix(
        [{"symbol": "BTC-USD", "empty_live_kept": True}]
    ) == ("", "", None)

    assert chart_keep_prior_book_share(0, 10) == ("", None, "", False)
    assert chart_keep_prior_book_share(2, 0) == ("", None, "", False)
    assert chart_keep_prior_book_share(None, 10) == ("", None, "", False)
    assert chart_keep_prior_book_share(2, None) == ("", None, "", False)
    assert chart_keep_prior_book_share(True, 10) == ("", None, "", False)
    assert chart_keep_prior_book_share(2, True) == ("", None, "", False)
    assert chart_keep_prior_book_share(2, 50) == (
        "of book thin · 4%",
        4,
        "thin",
        True,
    )
    assert chart_keep_prior_book_share(2, 10) == (
        "of book ok · 20%",
        20,
        "ok",
        False,
    )
    assert chart_keep_prior_book_share(2, 2) == (
        "of book fat · 100%",
        100,
        "fat",
        True,
    )
    assert chart_keep_prior_book_share(5, 2)[1] == 100
    assert chart_keep_prior_book_share(2, 3) == (
        "of book fat · 66.7%",
        66.7,
        "fat",
        True,
    )
    assert "67%" not in chart_keep_prior_book_share(2, 3)[0]

    assert chart_keep_prior_vs_book_lean("", "thin") == ("", False)
    assert chart_keep_prior_vs_book_lean("cold", "thin") == ("", False)
    assert chart_keep_prior_vs_book_lean("ok", "") == ("", False)
    assert chart_keep_prior_vs_book_lean("ok", "ok") == (
        "keep vs book align · both ok",
        False,
    )
    assert chart_keep_prior_vs_book_lean("thin", "thin") == (
        "keep vs book align · both thin",
        False,
    )
    assert chart_keep_prior_vs_book_lean("ok", "thin") == (
        "keep vs book clash · keep ok · book thin",
        True,
    )
    assert chart_keep_prior_vs_book_lean("ok", "fat") == (
        "keep vs book clash · keep ok · book fat",
        True,
    )
    assert chart_keep_prior_vs_book_lean("thin", "fat") == (
        "keep vs book clash · keep thin · book fat",
        True,
    )
    assert chart_keep_prior_vs_book_lean("thin", "ok") == (
        "keep vs book clash · keep thin · book ok",
        True,
    )
    assert chart_keep_prior_vs_book_lean(" OK ", " Fat") == (
        "keep vs book clash · keep ok · book fat",
        True,
    )

    # Share Δ after lean (Yahoo keep↔book peer): keep%−rest%.
    assert chart_keep_prior_vs_book_delta(67) == (None, "", "", False)
    assert chart_keep_prior_vs_book_delta(67, lean_bit="") == (
        None,
        "",
        "",
        False,
    )
    # Refuse bool lean — str(True) must not unlock Δ after lean never spoke.
    assert chart_keep_prior_vs_book_delta(
        67, lean_bit=True  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert chart_keep_prior_vs_book_delta(
        67, lean_bit=False  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert chart_keep_prior_vs_book_delta(
        True, lean_bit="keep vs book align · both ok"
    ) == (None, "", "", False)
    assert chart_keep_prior_vs_book_delta(
        None, lean_bit="keep vs book align · both ok"
    ) == (None, "", "", False)
    assert chart_keep_prior_vs_book_delta(
        101, lean_bit="keep vs book align · both ok"
    ) == (None, "", "", False)
    # 100% keep → +100pp wide; clash + wide warns.
    assert chart_keep_prior_vs_book_delta(
        100, lean_bit="keep vs book clash · keep ok · book fat"
    ) == (100, "wide", "align · wide", True)
    # both ok + wide stays calm.
    assert chart_keep_prior_vs_book_delta(
        20, lean_bit="keep vs book align · both ok"
    ) == (-60, "wide", "align · wide", False)
    # both thin + wide warns.
    assert chart_keep_prior_vs_book_delta(
        5, lean_bit="keep vs book align · both thin"
    ) == (-90, "wide", "align · wide", True)
    # Mid Δ → clash · lean · Δ mid (warn).
    assert chart_keep_prior_vs_book_delta(
        45, lean_bit="keep vs book align · both ok"
    ) == (-10, "", "clash · lean · Δ mid", True)
    # Thin Δ (<10pp).
    assert chart_keep_prior_vs_book_delta(
        48, lean_bit="keep vs book align · both ok"
    ) == (-4, "thin", "align · thin", False)
    # 2/3 keep → +33.4pp, not whole +33pp.
    assert chart_keep_prior_vs_book_delta(
        66.7, lean_bit="keep vs book clash · keep ok · book fat"
    ) == (33.4, "wide", "align · wide", True)

    # Δ lead after lean vs Δ align (Yahoo keep↔book peer): signed ±pp ownership.
    assert chart_keep_prior_vs_book_delta_lead(34, "wide") == ""
    assert (
        chart_keep_prior_vs_book_delta_lead(
            34, "wide", lean_vs_delta="clash · lean · Δ mid"
        )
        == ""
    )
    assert (
        chart_keep_prior_vs_book_delta_lead(
            34, "", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert (
        chart_keep_prior_vs_book_delta_lead(
            0, "thin", lean_vs_delta="align · thin"
        )
        == ""
    )
    assert (
        chart_keep_prior_vs_book_delta_lead(
            True, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert (
        chart_keep_prior_vs_book_delta_lead(
            None, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert (
        chart_keep_prior_vs_book_delta_lead(
            100, "wide", lean_vs_delta="align · wide"
        )
        == "keep"
    )
    assert (
        chart_keep_prior_vs_book_delta_lead(
            -60, "wide", lean_vs_delta="align · wide"
        )
        == "rest"
    )
    assert (
        chart_keep_prior_vs_book_delta_lead(
            5, "thin", lean_vs_delta="align · thin"
        )
        == "keep"
    )

    # Δ lead size after keep|rest lead (Yahoo keep↔book peer): louder%÷quieter%.
    assert chart_keep_prior_vs_book_delta_lead_size(20) == (
        None,
        None,
        None,
    )
    assert chart_keep_prior_vs_book_delta_lead_size(
        20, delta_lead=""
    ) == (None, None, None)
    assert chart_keep_prior_vs_book_delta_lead_size(
        20, delta_lead="spoken"
    ) == (None, None, None)
    assert chart_keep_prior_vs_book_delta_lead_size(
        True, delta_lead="keep"
    ) == (None, None, None)
    assert chart_keep_prior_vs_book_delta_lead_size(
        None, delta_lead="keep"
    ) == (None, None, None)
    assert chart_keep_prior_vs_book_delta_lead_size(
        101, delta_lead="keep"
    ) == (None, None, None)
    # Sole-sleeve 100%/0% silent (quieter=0).
    assert chart_keep_prior_vs_book_delta_lead_size(
        100, delta_lead="keep"
    ) == (None, None, None)
    assert chart_keep_prior_vs_book_delta_lead_size(
        0, delta_lead="rest"
    ) == (None, None, None)
    # 20% keep → rest owns 4× (80/20).
    assert chart_keep_prior_vs_book_delta_lead_size(
        20, delta_lead="rest"
    ) == (4.0, 80, 20)
    assert chart_keep_prior_vs_book_delta_lead_size(
        20, delta_lead="keep"
    ) == (4.0, 80, 20)
    # 5% keep → rest owns 19×.
    assert chart_keep_prior_vs_book_delta_lead_size(
        5, delta_lead="rest"
    ) == (19.0, 95, 5)
    # 2/3 keep → sides 66.7% / 33.3%, not whole 67% / 33%.
    assert chart_keep_prior_vs_book_delta_lead_size(
        66.7, delta_lead="keep"
    ) == (2.0, 66.7, 33.3)

    # Fresh-looking last bars still speak keep-prior when stamped.
    # 2/2 kept → of book fat (absolute ok·N hid all-preserved book).
    # Keep vs book lean + kb Δ + kb Δ lead under fold — line stays absolute.
    # Sole-sleeve 100% → no kb Δ lead size (quieter=0).
    g_fresh = chart_price_bars_glance(
        [
            {
                "bar_freshness": "fresh",
                "empty_live_kept": True,
            },
            {
                "bar_freshness": "fresh",
                "empty_live_kept": True,
            },
        ]
    )
    assert g_fresh["ready"] is True
    assert g_fresh["keep_prior_bit"] == (
        "keep prior · ok · 2 · market unknown · of book fat · 100%"
    )
    assert g_fresh["line"] == (
        "keep prior · ok · 2 · market unknown · of book fat · 100%"
    )
    assert g_fresh["bit_core"] == g_fresh["line"]
    assert g_fresh["keep_prior_vs_book"] == (
        "keep vs book clash · keep ok · book fat"
    )
    assert g_fresh["keep_prior_vs_book_warn"] is True
    assert g_fresh["keep_prior_vs_book_delta_pp"] == 100
    assert g_fresh["keep_prior_vs_book_delta_severity"] == "wide"
    assert g_fresh["keep_prior_vs_book_lean_vs_delta"] == "align · wide"
    assert g_fresh["keep_prior_vs_book_lean_vs_delta_warn"] is True
    assert g_fresh["keep_prior_vs_book_delta_lead"] == "keep"
    assert g_fresh["keep_prior_vs_book_delta_lead_size"] is None
    assert g_fresh["lean"] == (
        "keep vs book clash · keep ok · book fat · "
        "kb Δ wide · +100pp · kb lean vs Δ align · wide · "
        "kb Δ lead · keep"
    )
    assert g_fresh["lean_warn"] is True
    assert "keep/book" in g_fresh["lean_meta"]
    assert "kb Δ" in g_fresh["lean_meta"]
    assert "kb Δ lead" in g_fresh["lean_meta"]
    assert "kb Δ size" not in g_fresh["lean_meta"]
    assert g_fresh["bit"] == (
        "keep prior · ok · 2 · market unknown · of book fat · 100% · "
        "keep vs book clash · keep ok · book fat · "
        "kb Δ wide · +100pp · kb lean vs Δ align · wide · "
        "kb Δ lead · keep"
    )
    assert g_fresh["tone"] == "warn"
    assert g_fresh["keep_prior_book_pct"] == 100
    assert g_fresh["keep_prior_book_severity"] == "fat"
    assert g_fresh["keep_prior_book_warn"] is True
    # Blank symbols → market unknown (#862); venue stays silent.
    assert g_fresh["keep_prior_market"] == "unknown"
    assert g_fresh["keep_prior_market_pct"] is None
    assert g_fresh["keep_prior_venue"] == ""
    assert g_fresh["keep_prior_venue_pct"] is None

    # Sole-crypto preserve names the market sleeve (breadth #860 peer);
    # venue stays silent (equity-only).
    g_crypto = chart_price_bars_glance(
        [
            {
                "symbol": "BTC-USD",
                "bar_freshness": "fresh",
                "empty_live_kept": True,
            }
        ]
    )
    assert g_crypto["keep_prior_bit"] == (
        "keep prior · thin · 1 · crypto-only · of book fat · 100%"
    )
    assert g_crypto["keep_prior_market"] == "crypto-only"
    assert g_crypto["keep_prior_market_pct"] == 100
    assert g_crypto["keep_prior_venue"] == ""
    assert g_crypto["keep_prior_venue_pct"] is None
    assert g_crypto["tone"] == "warn"

    # Sole-Xetra equity preserve names venue (not a US bars day).
    g_xetra = chart_price_bars_glance(
        [
            {
                "symbol": "VWCE.DE",
                "bar_freshness": "fresh",
                "empty_live_kept": True,
            }
        ]
    )
    assert g_xetra["keep_prior_bit"] == (
        "keep prior · thin · 1 · stock-only · Xetra-only · of book fat · 100%"
    )
    assert g_xetra["keep_prior_market"] == "stock-only"
    assert g_xetra["keep_prior_venue"] == "Xetra-only"
    assert g_xetra["keep_prior_venue_pct"] == 100

    # Mixed keep: stock lead · 66.7% + US/Xetra tied equity before of-book.
    g_mix_mkt = chart_price_bars_glance(
        [
            {
                "symbol": "BTC-USD",
                "bar_freshness": "fresh",
                "empty_live_kept": True,
            },
            {
                "symbol": "SPY",
                "bar_freshness": "fresh",
                "empty_live_kept": True,
            },
            {
                "symbol": "VWCE.DE",
                "bar_freshness": "fresh",
                "empty_live_kept": True,
            },
        ]
    )
    assert g_mix_mkt["keep_prior_bit"] == (
        "keep prior · ok · 3 · stock · 66.7% · US/Xetra tied · of book fat · 100%"
    )
    assert "67%" not in g_mix_mkt["keep_prior_bit"]
    assert g_mix_mkt["keep_prior_market"] == "stock"
    assert g_mix_mkt["keep_prior_market_pct"] == 66.7
    assert g_mix_mkt["keep_prior_venue"] == "tied"
    assert g_mix_mkt["keep_prior_venue_pct"] == 50

    g_thin = chart_price_bars_glance(
        [{"bar_freshness": "fresh", "empty_live_kept": True}]
    )
    assert g_thin["keep_prior_bit"] == (
        "keep prior · thin · 1 · market unknown · of book fat · 100%"
    )
    assert g_thin["keep_prior_market"] == "unknown"
    assert g_thin["lean"].startswith(
        "keep vs book clash · keep thin · book fat"
    )
    assert "kb Δ wide · +100pp" in g_thin["lean"]
    assert "kb Δ lead · keep" in g_thin["lean"]
    assert g_thin["keep_prior_vs_book_delta_lead"] == "keep"
    assert g_thin["tone"] == "warn"
    assert g_thin["keep_prior_warn"] is True

    # Align both ok: 2 kept of 10 = of book ok · 20% · Δ wide −60pp calm · rest.
    g_align = chart_price_bars_glance(
        [
            {"bar_freshness": "fresh", "empty_live_kept": True},
            {"bar_freshness": "fresh", "empty_live_kept": True},
        ]
        + [
            {"bar_freshness": "fresh", "empty_live_kept": False}
            for _ in range(8)
        ]
    )
    assert g_align["keep_prior_bit"] == (
        "keep prior · ok · 2 · market unknown · of book ok · 20%"
    )
    assert g_align["keep_prior_market"] == "unknown"
    assert g_align["lean"] == (
        "keep vs book align · both ok · "
        "kb Δ wide · -60pp · kb lean vs Δ align · wide · "
        "kb Δ lead · rest · kb Δ lead size · 4× · "
        "kb Δ lead size sides · rest 80% · keep 20%"
    )
    assert g_align["keep_prior_vs_book_delta_lead"] == "rest"
    assert g_align["keep_prior_vs_book_delta_lead_size"] == 4.0
    assert g_align["keep_prior_vs_book_delta_lead_size_louder"] == 80
    assert g_align["keep_prior_vs_book_delta_lead_size_quieter"] == 20
    # lean_meta caps named stages at 4 — size/sides land in ``+2``.
    assert "6 folds" in g_align["lean_meta"]
    assert "+2" in g_align["lean_meta"]
    assert g_align["keep_prior_vs_book_warn"] is False
    assert g_align["keep_prior_vs_book_lean_vs_delta_warn"] is False
    assert g_align["tone"] == "ok"

    # Aging/stale book prepends keep-prior + of-book onto the freshness core.
    # 1/2 = 50% hits fat floor (Yahoo of-book peer: ≥50% warns).
    # Keep vs book lean + kb Δ prepend the bars-lean fold; 0pp → no Δ lead.
    g_mix = chart_price_bars_glance(
        [
            {"bar_freshness": "stale", "empty_live_kept": True},
            {"bar_freshness": "fresh", "empty_live_kept": False},
        ]
    )
    assert g_mix["keep_prior_bit"] == (
        "keep prior · thin · 1 · market unknown · of book fat · 50%"
    )
    assert "keep prior · thin · 1 · market unknown · of book fat · 50%" in (
        g_mix["bit_core"]
    )
    assert g_mix["keep_prior_market"] == "unknown"
    assert "1 bars stale" in g_mix["bit_core"]
    assert g_mix["keep_prior_book_pct"] == 50
    assert g_mix["keep_prior_book_severity"] == "fat"
    assert g_mix["keep_prior_vs_book"] == (
        "keep vs book clash · keep thin · book fat"
    )
    assert g_mix["lean"].startswith(
        "keep vs book clash · keep thin · book fat · "
        "kb Δ thin · 0pp · kb lean vs Δ align · thin"
    )
    assert "kb Δ lead" not in g_mix["lean"]
    assert "kb Δ lead size" not in g_mix["lean"]
    assert g_mix["keep_prior_vs_book_delta_pp"] == 0
    assert g_mix["keep_prior_vs_book_delta_severity"] == "thin"
    assert g_mix["keep_prior_vs_book_delta_lead"] == ""
    assert g_mix["keep_prior_vs_book_delta_lead_size"] is None

    # Thin sleeve of a large relative-price book → align both thin + Δ wide warn.
    # Lead rest → kb Δ lead size · 19× (95/5) + named sides.
    g_thin_share = chart_price_bars_glance(
        [{"bar_freshness": "fresh", "empty_live_kept": True}]
        + [
            {"bar_freshness": "fresh", "empty_live_kept": False}
            for _ in range(19)
        ]
    )
    assert g_thin_share["keep_prior_bit"] == (
        "keep prior · thin · 1 · market unknown · of book thin · 5%"
    )
    assert g_thin_share["keep_prior_market"] == "unknown"
    assert g_thin_share["keep_prior_book_severity"] == "thin"
    assert g_thin_share["keep_prior_book_warn"] is True
    assert g_thin_share["lean"] == (
        "keep vs book align · both thin · "
        "kb Δ wide · -90pp · kb lean vs Δ align · wide · "
        "kb Δ lead · rest · kb Δ lead size · 19× · "
        "kb Δ lead size sides · rest 95% · keep 5%"
    )
    assert g_thin_share["keep_prior_vs_book_delta_lead"] == "rest"
    assert g_thin_share["keep_prior_vs_book_delta_lead_size"] == 19.0
    assert g_thin_share["keep_prior_vs_book_delta_lead_size_louder"] == 95
    assert g_thin_share["keep_prior_vs_book_delta_lead_size_quieter"] == 5
    assert g_thin_share["keep_prior_vs_book_warn"] is False
    assert g_thin_share["keep_prior_vs_book_lean_vs_delta_warn"] is True
    assert g_thin_share["tone"] == "warn"

    # No stamp stays quiet on keep-prior.
    g_quiet = chart_price_bars_glance(
        [{"bar_freshness": "fresh", "empty_live_kept": False}]
    )
    assert g_quiet["ready"] is False
    assert g_quiet.get("keep_prior_bit", "") == ""
    assert g_quiet.get("keep_prior_book_pct") is None
    assert g_quiet.get("keep_prior_vs_book", "") == ""
    assert g_quiet.get("keep_prior_vs_book_delta_pp") is None
    assert g_quiet.get("keep_prior_vs_book_delta_lead", "") == ""
    assert g_quiet.get("keep_prior_vs_book_delta_lead_size") is None


def test_price_history_contentful_clears_keep_prior_stamp(
    tmp_path: Path, monkeypatch
):
    """Fresh Yahoo publish clears empty-live keep-prior stamp on chart_bars."""
    import pandas as pd

    from openbb_backend.charts import (
        chart_cache_empty_live_kept,
        fetch_price_history,
    )

    cache = tmp_path / "chart_bars"
    cache.mkdir()
    path = cache / "MSFT.json"
    path.write_text(
        json.dumps(
            {
                "symbol": "MSFT",
                "interval": "1d",
                "fetched_at": time.time() - 7 * 3600,
                "empty_live_kept_at": "2026-12-08T00:00:00Z",
                "points": [
                    {"t": "2024-01-01T00:00:00Z", "close": 1.0},
                    {"t": "2024-01-02T00:00:00Z", "close": 2.0},
                ],
            }
        )
        + "\n"
    )

    def _ok_hist(symbol, period="3mo", interval="1d"):
        return pd.DataFrame(
            {"Close": [10.0, 11.0, 12.0]},
            index=pd.to_datetime(
                ["2024-06-01", "2024-06-02", "2024-06-03"]
            ),
        )

    monkeypatch.setattr(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        _ok_hist,
    )
    pts = fetch_price_history("MSFT", tmp_path, live=True)
    assert len(pts) >= 2
    on_disk = json.loads(path.read_text(encoding="utf-8"))
    assert "empty_live_kept_at" not in on_disk
    assert chart_cache_empty_live_kept(on_disk) is False
    assert on_disk.get("symbol") == "MSFT"
    assert on_disk.get("interval") == "1d"


def test_chart_cache_write_uses_utf8_encoding(tmp_path: Path, monkeypatch):
    """tradermonty #737: contentful chart_bars write stamps utf-8 (not locale)."""
    import pandas as pd

    from openbb_backend.charts import fetch_price_history

    seen: dict[str, object] = {}
    real_write = Path.write_text

    def _spy(self: Path, data, encoding=None, errors=None, newline=None):
        if self.name == "AAPL.json" and self.parent.name == "chart_bars":
            seen["encoding"] = encoding
        return real_write(
            self, data, encoding=encoding, errors=errors, newline=newline
        )

    monkeypatch.setattr(Path, "write_text", _spy)

    def _ok_hist(symbol, period="3mo", interval="1d"):
        return pd.DataFrame(
            {"Close": [10.0, 11.0]},
            index=pd.to_datetime(["2024-06-01", "2024-06-02"]),
        )

    monkeypatch.setattr(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        _ok_hist,
    )
    pts = fetch_price_history("AAPL", tmp_path, live=True)
    assert len(pts) >= 1
    assert seen.get("encoding") == "utf-8"
    raw = (tmp_path / "chart_bars" / "AAPL.json").read_text(encoding="utf-8")
    on_disk = json.loads(raw)
    assert on_disk.get("symbol") == "AAPL"
    assert on_disk.get("interval") == "1d"


def test_price_history_lean_fallback_non_object_cache(tmp_path: Path, monkeypatch):
    """xang1234 #498: parseable non-object chart cache → empty, not crash."""
    from openbb_backend.charts import fetch_price_history

    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    cache = tmp_path / "chart_bars"
    cache.mkdir()
    (cache / "AAPL.json").write_text("[]\n")
    assert fetch_price_history("AAPL", tmp_path, live=False) == []
    (cache / "AAPL.json").write_text("null\n")
    assert fetch_price_history("AAPL", tmp_path, live=False) == []
    (cache / "MSFT.json").write_text('"oops"\n')
    assert fetch_price_history("MSFT", tmp_path, live=False) == []


def test_chart_cache_path_stays_under_chart_bars(tmp_path: Path):
    """xang1234 #498 / 464a0ce: refuse path-escape / junk chart cache tokens."""
    from openbb_backend.charts import _cache_path, fetch_price_history

    root = (tmp_path / "chart_bars").resolve()
    ok = _cache_path(tmp_path, "AAPL")
    assert ok is not None
    assert ok.is_relative_to(root)
    assert ok.name == "AAPL.json"

    slash = _cache_path(tmp_path, "BTC/USDT", interval="15m")
    assert slash is not None
    assert slash.name == "BTC_USDT_15m.json"
    assert slash.is_relative_to(root)

    assert _cache_path(tmp_path, "") is None
    assert _cache_path(tmp_path, "../etc/passwd") is None
    assert _cache_path(tmp_path, "..") is None
    assert _cache_path(tmp_path, "AAPL", interval="../x") is None
    assert fetch_price_history("../evil", tmp_path, live=False) == []
    assert fetch_price_history("", tmp_path, live=False) == []


def test_chart_cache_refuses_wrong_symbol_identity(tmp_path: Path, monkeypatch):
    """tradermonty #1025: AAPL.json holding MSFT rows → treat as missing."""
    from openbb_backend.charts import (
        _chart_cache_symbol_matches,
        _normalize_chart_cache_symbol,
        fetch_price_history,
    )

    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    assert _normalize_chart_cache_symbol("brk.b") == "BRK-B"
    assert _chart_cache_symbol_matches("BRK.B", "BRK-B") is True
    assert _chart_cache_symbol_matches("brk-b", "BRK.B") is True
    assert _chart_cache_symbol_matches("", "AAPL") is True
    assert _chart_cache_symbol_matches(None, "AAPL") is True
    assert _chart_cache_symbol_matches("MSFT", "AAPL") is False
    assert _chart_cache_symbol_matches(True, "AAPL") is False  # type: ignore[arg-type]

    cache = tmp_path / "chart_bars"
    cache.mkdir()
    pts = [{"t": "2026-07-01T00:00:00Z", "close": 100.0}]
    # Basename says AAPL but payload names MSFT — refuse quiet wrong history.
    (cache / "AAPL.json").write_text(
        json.dumps(
            {
                "symbol": "MSFT",
                "interval": "1d",
                "fetched_at": 9e12,
                "points": pts,
            }
        )
    )
    assert fetch_price_history("AAPL", tmp_path, live=False) == []
    # Blank symbol cell still serves (legacy + #1025 blank CSV cell).
    (cache / "AAPL.json").write_text(
        json.dumps(
            {
                "symbol": "  ",
                "interval": "1d",
                "fetched_at": 9e12,
                "points": pts,
            }
        )
    )
    assert fetch_price_history("AAPL", tmp_path, live=False) == pts
    # Dot/dash share-class alias still hits.
    (cache / "BRK-B.json").write_text(
        json.dumps(
            {
                "symbol": "BRK.B",
                "interval": "1d",
                "fetched_at": 9e12,
                "points": pts,
            }
        )
    )
    assert fetch_price_history("BRK-B", tmp_path, live=False) == pts


def test_chart_cache_refuses_wrong_interval_identity(tmp_path: Path, monkeypatch):
    """tradermonty #1025 peer: 15m path holding 1d rows → treat as missing."""
    from openbb_backend.charts import (
        _chart_cache_interval_matches,
        _normalize_chart_cache_interval,
        fetch_price_history,
    )

    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    assert _normalize_chart_cache_interval("daily") == "1d"
    assert _normalize_chart_cache_interval("1H") == "60m"
    assert _chart_cache_interval_matches("1d", "daily") is True
    assert _chart_cache_interval_matches("60m", "1h") is True
    assert _chart_cache_interval_matches("", "15m") is True
    assert _chart_cache_interval_matches(None, "15m") is True
    assert _chart_cache_interval_matches("1d", "15m") is False
    assert _chart_cache_interval_matches(True, "1d") is False  # type: ignore[arg-type]

    cache = tmp_path / "chart_bars"
    cache.mkdir()
    pts = [{"t": "2026-07-01T00:00:00Z", "close": 100.0}]
    # Path says 15m but payload names 1d — refuse quiet wrong cadence.
    (cache / "AAPL_15m.json").write_text(
        json.dumps(
            {
                "symbol": "AAPL",
                "interval": "1d",
                "fetched_at": 9e12,
                "points": pts,
            }
        )
    )
    assert fetch_price_history("AAPL", tmp_path, live=False, interval="15m") == []
    # Blank interval cell still serves (legacy omit / blank).
    (cache / "AAPL_15m.json").write_text(
        json.dumps(
            {
                "symbol": "AAPL",
                "interval": "  ",
                "fetched_at": 9e12,
                "points": pts,
            }
        )
    )
    assert fetch_price_history("AAPL", tmp_path, live=False, interval="15m") == pts
    # Daily alias still hits on the daily path.
    (cache / "AAPL.json").write_text(
        json.dumps(
            {
                "symbol": "AAPL",
                "interval": "daily",
                "fetched_at": 9e12,
                "points": pts,
            }
        )
    )
    assert fetch_price_history("AAPL", tmp_path, live=False, interval="1d") == pts


def _age_chart_cache(path: Path, days: int) -> None:
    ts = (datetime.now() - timedelta(days=days)).timestamp()
    os.utime(path, (ts, ts))


def test_cleanup_old_chart_bars_protects_empty_live(tmp_path: Path):
    """xang1234 #867/#868/#869: age-prune chart_bars; keep empty-live stamps."""
    from openbb_backend.charts import (
        DEFAULT_CHART_BARS_KEEP_DAYS,
        _coerce_chart_bars_keep_days,
        cleanup_old_chart_bars,
    )

    cache = tmp_path / "chart_bars"
    cache.mkdir()
    stale = cache / "OLD.json"
    stale.write_text(
        json.dumps({"symbol": "OLD", "points": [{"t": 1, "c": 1.0}]})
    )
    _age_chart_cache(stale, 40)
    kept = cache / "KEEP.json"
    kept.write_text(
        json.dumps(
            {
                "symbol": "KEEP",
                "empty_live_kept_at": "2026-12-01T00:00:00Z",
                "points": [{"t": 1, "c": 2.0}],
            }
        )
    )
    _age_chart_cache(kept, 40)
    fresh = cache / "NEW.json"
    fresh.write_text(
        json.dumps({"symbol": "NEW", "points": [{"t": 1, "c": 3.0}]})
    )

    dry = cleanup_old_chart_bars(tmp_path, keep_days=14, dry_run=True)
    assert dry == {"removed": 1, "protected": 1, "candidates": 2}
    assert stale.exists() and kept.exists() and fresh.exists()

    applied = cleanup_old_chart_bars(tmp_path, keep_days=14, dry_run=False)
    assert applied == {"removed": 1, "protected": 1, "candidates": 2}
    assert not stale.exists()
    assert kept.exists()
    assert fresh.exists()

    assert _coerce_chart_bars_keep_days(True) == DEFAULT_CHART_BARS_KEEP_DAYS
    assert _coerce_chart_bars_keep_days(False) == DEFAULT_CHART_BARS_KEEP_DAYS
    assert _coerce_chart_bars_keep_days(0) == DEFAULT_CHART_BARS_KEEP_DAYS
    # True→1d must not wipe a 14d cache window.
    again = cleanup_old_chart_bars(tmp_path, keep_days=True, dry_run=False)
    assert again["removed"] == 0
    assert kept.exists()


def test_maybe_cleanup_old_chart_bars_throttles(tmp_path: Path):
    """Charts payload hook skips re-prune inside the interval window."""
    from openbb_backend.charts import (
        CHART_BARS_PRUNE_STAMP,
        maybe_cleanup_old_chart_bars,
        read_chart_bars_prune_stamp,
    )

    cache = tmp_path / "chart_bars"
    cache.mkdir()
    stale = cache / "OLD.json"
    stale.write_text(json.dumps({"symbol": "OLD", "points": []}))
    _age_chart_cache(stale, 40)

    first = maybe_cleanup_old_chart_bars(
        tmp_path, keep_days=14, interval_sec=3600
    )
    assert first is not None
    assert first["removed"] == 1
    assert not stale.exists()
    assert (cache / CHART_BARS_PRUNE_STAMP).is_file()
    assert read_chart_bars_prune_stamp(tmp_path)["removed"] == 1

    (cache / "OLD2.json").write_text(json.dumps({"symbol": "OLD2"}))
    _age_chart_cache(cache / "OLD2.json", 40)
    second = maybe_cleanup_old_chart_bars(
        tmp_path, keep_days=14, interval_sec=3600
    )
    assert second is None
    assert (cache / "OLD2.json").exists()


def test_chart_bars_prune_bit_and_glance_attach():
    """xang1234 #867/#869: Charts glance speaks last bars prune counts."""
    from openbb_backend.charts import (
        CHART_BARS_PRUNE_PROTECT_VS_REMOVED_DELTA_THIN_PP,
        CHART_BARS_PRUNE_PROTECT_VS_REMOVED_DELTA_WIDE_PP,
        attach_chart_bars_prune_to_glance,
        chart_bars_prune_bit,
        chart_bars_prune_protect_share,
        chart_bars_prune_protect_vs_removed_delta,
        chart_bars_prune_protect_vs_removed_delta_lead,
        chart_bars_prune_protect_vs_removed_delta_lead_size,
        chart_bars_prune_protect_vs_removed_lean,
        chart_bars_prune_removed_share,
        chart_price_bars_glance,
    )

    assert chart_bars_prune_bit(0, 0) == ("", False)
    assert chart_bars_prune_bit(True, False) == ("", False)
    assert chart_bars_prune_bit(2, 0) == ("bars prune · 2 removed", False)
    assert chart_bars_prune_bit(0, 1) == ("bars prune · 1 protected", True)
    # Both sleeves → protect + removed share (1/2=50% → both hot; protect warns).
    # Lean stays off the primary bit (fold-only).
    assert chart_bars_prune_bit(1, 1, 2) == (
        "bars prune · 1 removed · 1 protected · protect hot · 50%"
        " · removed hot · 50%",
        True,
    )
    # Mid band (protect 2/5=40% · removed 3/5=60% hot).
    assert chart_bars_prune_bit(3, 2, 5) == (
        "bars prune · 3 removed · 2 protected · protect · 40%"
        " · removed hot · 60%",
        True,
    )
    # Quiet protect / hot removed (1/5=20% · 4/5=80%).
    assert chart_bars_prune_bit(4, 1, 5) == (
        "bars prune · 4 removed · 1 protected · protect quiet · 20%"
        " · removed hot · 80%",
        True,
    )
    # Hot protect / quiet removed (4/5=80% · 1/5=20%) — both warn.
    assert chart_bars_prune_bit(1, 4, 5) == (
        "bars prune · 1 removed · 4 protected · protect hot · 80%"
        " · removed quiet · 20%",
        True,
    )
    # Sole-side → no share (100% implied).
    assert chart_bars_prune_protect_share(2, 0, 2) == ("", False, None, "")
    assert chart_bars_prune_protect_share(0, 2, 2) == ("", False, None, "")
    assert chart_bars_prune_protect_share(True, True, 2) == ("", False, None, "")
    assert chart_bars_prune_removed_share(2, 0, 2) == ("", False, None, "")
    assert chart_bars_prune_removed_share(0, 2, 2) == ("", False, None, "")
    assert chart_bars_prune_removed_share(True, True, 2) == ("", False, None, "")
    # Lean: complementary align / both-hot clash / mid clash.
    assert chart_bars_prune_protect_vs_removed_lean("hot", "quiet") == (
        "protect vs removed align · hot|quiet",
        True,
    )
    assert chart_bars_prune_protect_vs_removed_lean("quiet", "hot") == (
        "protect vs removed align · quiet|hot",
        False,
    )
    assert chart_bars_prune_protect_vs_removed_lean("hot", "hot") == (
        "protect vs removed clash · protect hot · removed hot",
        True,
    )
    assert chart_bars_prune_protect_vs_removed_lean("", "hot") == (
        "protect vs removed clash · protect ok · removed hot",
        False,
    )
    assert chart_bars_prune_protect_vs_removed_lean("", "") == ("", False)
    assert CHART_BARS_PRUNE_PROTECT_VS_REMOVED_DELTA_WIDE_PP == 20.0
    assert CHART_BARS_PRUNE_PROTECT_VS_REMOVED_DELTA_THIN_PP == 10.0
    # Share Δ: lean required; adverse hot|quiet + wide warns; quiet|hot calm.
    assert chart_bars_prune_protect_vs_removed_delta(80, 20) == (
        None,
        "",
        "",
        False,
    )
    pp, sev, lvd, warn = chart_bars_prune_protect_vs_removed_delta(
        80,
        20,
        lean_bit="protect vs removed align · hot|quiet",
    )
    assert (pp, sev, lvd, warn) == (60, "wide", "align · wide", True)
    pp, sev, lvd, warn = chart_bars_prune_protect_vs_removed_delta(
        20,
        80,
        lean_bit="protect vs removed align · quiet|hot",
    )
    assert (pp, sev, lvd, warn) == (-60, "wide", "align · wide", False)
    pp, sev, lvd, warn = chart_bars_prune_protect_vs_removed_delta(
        50,
        50,
        lean_bit="protect vs removed clash · protect hot · removed hot",
    )
    assert (pp, sev, lvd, warn) == (0, "thin", "align · thin", False)
    # Bool refuse — True→1pp / False→0pp cannot invent Δ.
    lean_hq = "protect vs removed align · hot|quiet"
    assert chart_bars_prune_protect_vs_removed_delta(
        True, 20, lean_bit=lean_hq
    ) == (None, "", "", False)
    # Bool lean refuse — str(True) must not unlock Δ without a real lean.
    assert chart_bars_prune_protect_vs_removed_delta(
        80, 20, lean_bit=True  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert chart_bars_prune_protect_vs_removed_delta(
        80, 20, lean_bit=False  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert chart_bars_prune_protect_vs_removed_delta(
        80, False, lean_bit=lean_hq
    ) == (None, "", "", False)
    # Δ lead: non-zero wide|thin after lean vs Δ; 0pp / mid clash silent.
    assert (
        chart_bars_prune_protect_vs_removed_delta_lead(
            60, "wide", lean_vs_delta="align · wide"
        )
        == "protect"
    )
    assert (
        chart_bars_prune_protect_vs_removed_delta_lead(
            -60, "wide", lean_vs_delta="align · wide"
        )
        == "removed"
    )
    assert (
        chart_bars_prune_protect_vs_removed_delta_lead(
            0, "thin", lean_vs_delta="align · thin"
        )
        == ""
    )
    assert (
        chart_bars_prune_protect_vs_removed_delta_lead(
            15, "", lean_vs_delta="clash · lean · Δ mid"
        )
        == ""
    )
    assert chart_bars_prune_protect_vs_removed_delta_lead(60, "wide") == ""
    assert (
        chart_bars_prune_protect_vs_removed_delta_lead(
            True, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    # Δ lead size: louder%÷quieter%; sole sleeve / no lead silent.
    assert chart_bars_prune_protect_vs_removed_delta_lead_size(
        80, 20, delta_lead="protect"
    ) == (4.0, 80.0, 20.0)
    assert chart_bars_prune_protect_vs_removed_delta_lead_size(
        20, 80, delta_lead="removed"
    ) == (4.0, 80.0, 20.0)
    assert chart_bars_prune_protect_vs_removed_delta_lead_size(
        100, 0, delta_lead="protect"
    ) == (None, None, None)
    assert chart_bars_prune_protect_vs_removed_delta_lead_size(
        80, 20, delta_lead=""
    ) == (None, None, None)
    assert chart_bars_prune_protect_vs_removed_delta_lead_size(
        True, 20, delta_lead="protect"
    ) == (None, None, None)

    quiet = attach_chart_bars_prune_to_glance(
        chart_price_bars_glance([]), {"removed": 0, "protected": 0}
    )
    assert quiet.get("ready") is False
    assert quiet.get("prune_bit") == ""

    only_prune = attach_chart_bars_prune_to_glance(
        chart_price_bars_glance([]),
        {"removed": 1, "protected": 1, "candidates": 2},
    )
    assert only_prune["ready"] is True
    assert (
        only_prune["prune_bit"]
        == "bars prune · 1 removed · 1 protected · protect hot · 50%"
        " · removed hot · 50%"
    )
    assert only_prune["line"] == only_prune["prune_bit"]
    assert only_prune["tone"] == "warn"
    assert only_prune["prune_warn"] is True
    assert only_prune["prune_protect_share_severity"] == "hot"
    assert only_prune["prune_protect_share_warn"] is True
    assert only_prune["prune_removed_share_severity"] == "hot"
    assert only_prune["prune_removed_share_warn"] is False
    assert only_prune["prune_candidates"] == 2
    # Lean + Δ under fold — not on primary prune line.
    assert (
        only_prune["prune_protect_vs_removed"]
        == "protect vs removed clash · protect hot · removed hot"
    )
    assert only_prune["prune_protect_vs_removed_warn"] is True
    assert only_prune["prune_protect_vs_removed_delta_pp"] == 0
    assert only_prune["prune_protect_vs_removed_delta_severity"] == "thin"
    assert only_prune["prune_protect_vs_removed_lean_vs_delta"] == (
        "align · thin"
    )
    assert only_prune["prune_protect_vs_removed_lean_vs_delta_warn"] is False
    assert only_prune["prune_protect_vs_removed_delta_lead"] == ""
    assert only_prune["prune_protect_vs_removed_delta_lead_size"] is None
    assert "protect vs removed clash" in only_prune["lean"]
    assert "Δ thin · 0pp" in only_prune["lean"]
    assert "lean vs Δ align · thin" in only_prune["lean"]
    assert "Δ lead" not in only_prune["lean"]
    assert only_prune["lean_warn"] is True

    healthy = attach_chart_bars_prune_to_glance(
        chart_price_bars_glance([]),
        {"removed": 4, "protected": 1, "candidates": 5},
    )
    assert healthy["prune_protect_vs_removed"] == (
        "protect vs removed align · quiet|hot"
    )
    assert healthy["prune_protect_vs_removed_warn"] is False
    assert healthy["prune_protect_vs_removed_delta_pp"] == -60
    assert healthy["prune_protect_vs_removed_delta_severity"] == "wide"
    assert healthy["prune_protect_vs_removed_lean_vs_delta"] == "align · wide"
    assert healthy["prune_protect_vs_removed_lean_vs_delta_warn"] is False
    assert healthy["prune_protect_vs_removed_delta_lead"] == "removed"
    assert healthy["prune_protect_vs_removed_delta_lead_size"] == 4.0
    assert healthy["prune_protect_vs_removed_delta_lead_size_louder"] == 80.0
    assert healthy["prune_protect_vs_removed_delta_lead_size_quieter"] == 20.0
    assert "protect vs removed align · quiet|hot" in healthy["lean"]
    assert "Δ wide · -60pp" in healthy["lean"]
    assert "Δ lead · removed" in healthy["lean"]
    assert "Δ lead size · 4×" in healthy["lean"]
    assert "Δ lead size sides · removed 80% · protect 20%" in healthy["lean"]
    assert "protect vs removed" not in healthy["prune_bit"]

    adverse = attach_chart_bars_prune_to_glance(
        chart_price_bars_glance([]),
        {"removed": 1, "protected": 4, "candidates": 5},
    )
    assert adverse["prune_protect_vs_removed"] == (
        "protect vs removed align · hot|quiet"
    )
    assert adverse["prune_protect_vs_removed_delta_pp"] == 60
    assert adverse["prune_protect_vs_removed_lean_vs_delta_warn"] is True
    assert adverse["prune_protect_vs_removed_delta_lead"] == "protect"
    assert adverse["prune_protect_vs_removed_delta_lead_size"] == 4.0
    assert "Δ wide · +60pp" in adverse["lean"]
    assert "Δ lead · protect" in adverse["lean"]
    assert "Δ lead size · 4×" in adverse["lean"]
    assert "Δ lead size sides · protect 80% · removed 20%" in adverse["lean"]
    assert adverse["lean_warn"] is True
    assert adverse["tone"] == "warn"

    with_keep = attach_chart_bars_prune_to_glance(
        chart_price_bars_glance(
            [
                {
                    "empty_live_kept": True,
                    "symbol": "AAPL",
                    "bar_freshness": "fresh",
                }
            ]
        ),
        {"removed": 2, "protected": 0},
    )
    assert "keep prior" in with_keep["line"]
    assert with_keep["line"].endswith("bars prune · 2 removed")
    assert with_keep["prune_warn"] is False
    assert with_keep["prune_protect_share_bit"] == ""
    assert with_keep["prune_protect_vs_removed"] == ""
    assert with_keep["prune_protect_vs_removed_delta_pp"] is None
    assert with_keep["prune_protect_vs_removed_delta_lead"] == ""


def test_chart_bars_prune_shares_keep_live_tenth() -> None:
    """2/3 must print 66.7%, not whole 67%."""
    from openbb_backend.charts import (
        attach_chart_bars_prune_to_glance,
        chart_bars_prune_bit,
        chart_bars_prune_protect_share,
        chart_bars_prune_protect_vs_removed_delta,
        chart_bars_prune_removed_share,
        chart_price_bars_glance,
    )

    bit, warn = chart_bars_prune_bit(2, 1, 3)
    assert warn is True  # protected empty-live still warns
    assert "protect · 33.3%" in bit
    assert "removed hot · 66.7%" in bit
    assert "33%" not in bit.replace("33.3%", "")
    assert "67%" not in bit.replace("66.7%", "")
    share = chart_bars_prune_protect_share(2, 1, 3)
    assert share[2] == 33.3
    rem = chart_bars_prune_removed_share(2, 1, 3)
    assert rem[2] == 66.7
    glance = attach_chart_bars_prune_to_glance(
        chart_price_bars_glance([]),
        {"removed": 2, "protected": 1, "candidates": 3},
    )
    assert glance["prune_protect_share_pct"] == 33.3
    assert glance["prune_removed_share_pct"] == 66.7
    assert glance["prune_protect_vs_removed_delta_pp"] == -33.4
    assert "Δ wide · -33.4pp" in glance["lean"]
    assert "Δ lead size sides · removed 66.7% · protect 33.3%" in glance["lean"]
    assert "67%" not in glance["lean"].replace("66.7%", "")
    pp, sev, lvd, _warn = chart_bars_prune_protect_vs_removed_delta(
        33.3,
        66.7,
        lean_bit="protect vs removed clash · protect ok · removed hot",
    )
    assert (pp, sev, lvd) == (-33.4, "wide", "align · wide")


def test_chart_bars_prune_shares_keep_tiny_nonzero() -> None:
    """A real 1/5000 protect share must not print quiet · 0%."""
    from openbb_backend.charts import (
        chart_bars_prune_bit,
        chart_bars_prune_protect_share,
    )

    share = chart_bars_prune_protect_share(4999, 1, 5000)
    assert share[0] == "protect quiet · 0.02%"
    assert share[2] == 0.02
    bit, _warn = chart_bars_prune_bit(4999, 1, 5000)
    assert "protect quiet · 0.02%" in bit
    assert "quiet · 0%" not in bit


def test_chart_bars_prune_stamp_legacy_quiet(tmp_path: Path):
    """Legacy bare-epoch stamp must not invent prune counts on glance."""
    from openbb_backend.charts import (
        CHART_BARS_PRUNE_STAMP,
        read_chart_bars_prune_stamp,
        write_chart_bars_prune_stamp,
    )

    cache = tmp_path / "chart_bars"
    cache.mkdir()
    (cache / CHART_BARS_PRUNE_STAMP).write_text("1733700000\n", encoding="utf-8")
    assert read_chart_bars_prune_stamp(tmp_path) == {
        "removed": 0,
        "protected": 0,
        "candidates": 0,
    }
    write_chart_bars_prune_stamp(
        tmp_path, {"removed": 4, "protected": 1, "candidates": 5}, ts=1.0
    )
    assert read_chart_bars_prune_stamp(tmp_path) == {
        "removed": 4,
        "protected": 1,
        "candidates": 5,
    }


def test_price_history_parses_advertised_points(tmp_path: Path, monkeypatch):
    """xang1234 c6f8650: truthy points blob ≠ hit — require list of point objects."""
    from openbb_backend.charts import fetch_price_history, _parse_chart_points

    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    cache = tmp_path / "chart_bars"
    cache.mkdir()
    # Presence-only trap: points is a non-empty string.
    (cache / "AAPL.json").write_text(
        json.dumps(
            {
                "symbol": "AAPL",
                "interval": "1d",
                "fetched_at": 9e12,
                "points": "advertised",
            }
        )
    )
    assert fetch_price_history("AAPL", tmp_path, live=False) == []
    # Mixed junk in an advertised list — keep only real closes.
    (cache / "AAPL.json").write_text(
        json.dumps(
            {
                "symbol": "AAPL",
                "interval": "1d",
                "fetched_at": 9e12,
                "points": [
                    "junk",
                    {"t": "2026-07-01T00:00:00Z", "close": 100},
                    {"t": "2026-07-02T00:00:00Z"},
                    42,
                ],
            }
        )
    )
    pts = fetch_price_history("AAPL", tmp_path, live=False)
    assert pts == [{"t": "2026-07-01T00:00:00Z", "close": 100.0}]
    assert _parse_chart_points(None) == []
    assert _parse_chart_points({"close": 1}) == []


def test_unrealized_replay_refuses_bool_gap_price(tmp_path: Path, monkeypatch):
    """xang1234 refuse-shadow: trade-replay must not invent free lots.

    Empty holdings → unrealized falls back to trades.jsonl. Before refuse,
    ``_finite(True)→0`` + ``price < 0`` miss kept price=0 / bool fills in
    (equity-curve fill refuse peer).
    """
    from openbb_backend.charts import (
        _apply_fill_to_lots,
        build_unrealized_curve,
    )

    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 100000,
                "holdings": {},
                "avg_buy_price": {},
            }
        )
    )
    (tmp_path / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-07-20 10:00:00",
                "type": "BUY",
                "symbol": "AAPL",
                "quantity": 10,
                "price": True,
            }
        )
        + "\n"
        + json.dumps(
            {
                "timestamp": "2026-07-20 11:00:00",
                "type": "BUY",
                "symbol": "MSFT",
                "quantity": 5,
                "price": 0,
            }
        )
        + "\n"
    )
    assert build_unrealized_curve(tmp_path, live=False) == []

    lots: dict = {}
    _apply_fill_to_lots(
        lots,
        {"type": "BUY", "symbol": "AAPL", "quantity": 10, "price": True},
    )
    _apply_fill_to_lots(
        lots,
        {"type": "BUY", "symbol": "MSFT", "quantity": 5, "price": 0},
    )
    _apply_fill_to_lots(
        lots,
        {"type": "BUY", "symbol": "GOOG", "quantity": True, "price": 100},
    )
    assert lots == {}

    _apply_fill_to_lots(
        lots,
        {"type": "BUY", "symbol": "NVDA", "quantity": 2, "price": 50},
    )
    assert lots == {"NVDA": {"qty": 2.0, "cost": 100.0}}


def test_unrealized_curve_offline(tmp_path: Path, monkeypatch):
    from openbb_backend.charts import build_unrealized_curve

    _seed(tmp_path)
    (tmp_path / "entry_times.json").write_text(
        json.dumps({"AAPL": 1721476800})  # 2024-07-20
    )
    cache = tmp_path / "chart_bars"
    cache.mkdir()
    (cache / "AAPL.json").write_text(
        json.dumps(
            {
                "symbol": "AAPL",
                "fetched_at": 9e12,
                "points": [
                    {"t": "2024-07-20T00:00:00Z", "close": 100},
                    {"t": "2024-07-21T00:00:00Z", "close": 105},
                    {"t": "2024-07-22T00:00:00Z", "close": 110},
                ],
            }
        )
    )
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    pts = build_unrealized_curve(tmp_path, live=False)
    assert len(pts) >= 2
    assert pts[-1]["unrealized"] == 100.0  # 10 * (110-100)
    assert abs(pts[-1]["unrealized_pct"] - 10.0) < 1e-6
    payload = load_chart_payload(tmp_path)
    assert "unrealized" in payload


def test_stuck_capital_refuses_cost_shadow_last_from_avg(
    tmp_path: Path, monkeypatch
) -> None:
    """xang1234 refuse-shadow: Charts stuck must not invent last=avg.

    Unmarked past-hold lot → skip (not flat 0% via ``or buy``). Scan underwater
    mark still speaks stuck.
    """
    import time

    from openbb_backend.charts import _stuck_capital_glance_from_data

    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    now = 1_700_000_000.0
    monkeypatch.setattr(time, "time", lambda: now)
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100_000,
                "cash": 50_000,
                "holdings": {"AAPL": 10, "MSFT": 10},
                "avg_buy_price": {"AAPL": 100.0, "MSFT": 100.0},
                "total_fees_paid": 0,
            }
        )
    )
    (tmp_path / "entry_times.json").write_text(
        json.dumps({"AAPL": now - 48 * 3600, "MSFT": now - 48 * 3600})
    )
    (tmp_path / "trader_config.json").write_text(json.dumps({"min_hold_hours": 24}))
    (tmp_path / "archive").mkdir(parents=True, exist_ok=True)
    # No marks → both cost-shadow; inventing last=avg would yield 0% (not stuck).
    # Refuse-shadow: skip unmarked entirely (parity with Overview None %).
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps({"stock_breakouts": []})
    )
    empty = _stuck_capital_glance_from_data(tmp_path)
    assert empty["ready"] is False
    assert "AAPL" not in (empty.get("line") or "")
    assert "MSFT" not in (empty.get("line") or "")

    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "stock_breakouts": [
                    {"symbol": "AAPL", "price": 90.0, "score": 50},
                ]
            }
        )
    )
    stuck = _stuck_capital_glance_from_data(tmp_path)
    assert stuck["ready"] is True
    assert stuck["count"] == 1
    assert "AAPL" in stuck["line"]
    assert "MSFT" not in stuck["line"]


def test_unrealized_curve_cost_shadow_pct_none(tmp_path: Path, monkeypatch):
    """No history bars → cost fallback → n/a %, never invent calm +0.00%."""
    from openbb_backend.charts import build_unrealized_curve

    _seed(tmp_path)
    (tmp_path / "entry_times.json").write_text(
        json.dumps({"AAPL": 1721476800})  # 2024-07-20
    )
    # Empty chart cache → every day uses cost last=avg (shadow, not MTM).
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    pts = build_unrealized_curve(tmp_path, live=False)
    assert pts, "expect at least the buy-day cost-shadow anchor"
    for p in pts:
        assert p["unrealized_pct"] is None
        assert p["unrealized"] is None


def test_unrealized_curve_mixed_shadow_excludes_unmarked(
    tmp_path: Path, monkeypatch
):
    """One marked + one cost-shadow → % over marked cost only (#772 gap drop)."""
    from openbb_backend.charts import build_unrealized_curve

    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 80000,
                "holdings": {"AAPL": 10, "MSFT": 10},
                "avg_buy_price": {"AAPL": 100, "MSFT": 100},
                "total_fees_paid": 1,
            }
        )
    )
    (tmp_path / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2024-07-20 10:00:00",
                "type": "BUY",
                "symbol": "AAPL",
                "quantity": 10,
                "price": 100,
                "commission": 1,
                "cash_remaining": 89999,
            }
        )
        + "\n"
        + json.dumps(
            {
                "timestamp": "2024-07-20 10:05:00",
                "type": "BUY",
                "symbol": "MSFT",
                "quantity": 10,
                "price": 100,
                "commission": 1,
                "cash_remaining": 88998,
            }
        )
        + "\n"
    )
    (tmp_path / "entry_times.json").write_text(
        json.dumps({"AAPL": 1721476800, "MSFT": 1721477100})
    )
    (tmp_path / "archive").mkdir(parents=True, exist_ok=True)
    (tmp_path / "archive" / "opportunities_latest.json").write_text("{}")
    cache = tmp_path / "chart_bars"
    cache.mkdir()
    # AAPL has history; MSFT does not → cost shadow must drop from % denom.
    (cache / "AAPL.json").write_text(
        json.dumps(
            {
                "symbol": "AAPL",
                "fetched_at": 9e12,
                "points": [
                    {"t": "2024-07-20T00:00:00Z", "close": 100},
                    {"t": "2024-07-22T00:00:00Z", "close": 110},
                ],
            }
        )
    )
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    pts = build_unrealized_curve(tmp_path, live=False)
    assert pts
    last = pts[-1]
    assert abs(float(last["unrealized_pct"]) - 10.0) < 1e-6
    # € is marked-only (MSFT cost-shadow drops out); AAPL alone is +100.
    assert abs(float(last["unrealized"]) - 100.0) < 1e-6


def test_from_buy_panel_speaks_book_lot_print_not_rounded_change_pct(
    tmp_path: Path, monkeypatch
) -> None:
    """Book already prints ``+3.2%``; two-decimal ``3.25`` cannot become ``+3.3%``."""
    from openbb_backend.charts import build_from_buy_panels
    from openbb_backend.desk import holdings_unrealized_move_bit

    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 80000,
                "holdings": {"ETH-USD": 4.390240103157186},
                "avg_buy_price": {"ETH-USD": 1546.25},
            }
        )
    )
    (tmp_path / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-12-19 01:15:20",
                "type": "BUY",
                "symbol": "ETH-USD",
                "quantity": 4.390240103157186,
                "price": 1546.25,
                "commission": 16.97,
                "cash_remaining": 80000,
            }
        )
        + "\n"
    )
    (tmp_path / "entry_times.json").write_text(json.dumps({"ETH-USD": 1766106920}))
    (tmp_path / "archive").mkdir(parents=True, exist_ok=True)
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "crypto_leaders": [
                    {"symbol": "ETH-USD", "price": 1596.49, "score": 12.4}
                ]
            }
        )
    )
    cache = tmp_path / "chart_bars"
    cache.mkdir()
    (cache / "ETH-USD.json").write_text(
        json.dumps(
            {
                "symbol": "ETH-USD",
                "fetched_at": 9e12,
                "points": [
                    {"t": "2026-12-19T00:00:00Z", "close": 1546.25},
                    {"t": "2026-12-22T00:00:00Z", "close": 1570.0},
                ],
            }
        )
    )
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    panels = build_from_buy_panels(tmp_path, live=False)
    eth = next(p for p in panels if p["symbol"] == "ETH-USD")
    assert eth["change_pct"] == 3.25
    assert eth["unrealized"] == 220.56
    assert round(float(eth["unrealized_pct"]), 3) == 3.249
    bit = holdings_unrealized_move_bit(eth)
    assert bit == "€220.56 · +3.2%"
    assert eth["unrealized_move"] == bit
    assert "+3.25%" not in eth["unrealized_move"]
    assert "+3.3%" not in eth["unrealized_move"]
    assert eth["live_rr_bit"] == "live RR thin"


def test_from_buy_panel_offline(tmp_path: Path, monkeypatch):
    from openbb_backend.charts import build_from_buy_panels

    _seed(tmp_path)
    (tmp_path / "entry_times.json").write_text(
        json.dumps({"AAPL": 1721476800})
    )
    cache = tmp_path / "chart_bars"
    cache.mkdir()
    (cache / "AAPL.json").write_text(
        json.dumps(
            {
                "symbol": "AAPL",
                "fetched_at": 9e12,
                "points": [
                    {"t": "2024-07-19T00:00:00Z", "close": 90},
                    {"t": "2024-07-21T00:00:00Z", "close": 100},
                    {"t": "2024-07-22T00:00:00Z", "close": 110},
                ],
            }
        )
    )
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    panels = build_from_buy_panels(tmp_path, live=False)
    assert panels
    aapl = next(p for p in panels if p["symbol"] == "AAPL")
    assert aapl["buy_price"] == 100
    assert aapl["points"][0]["rebased"] == 100
    assert aapl["change_pct"] == 10.0
    assert aapl["unrealized_move"] == "€100 · +10.0%"
    assert aapl["first_t"]
    assert aapl["last_t"]
    assert "span_hours" in aapl
    assert aapl["span_hours"] >= 0
    assert aapl["interval"] == "1d"


def test_from_buy_panel_refuses_cost_shadow_change_pct(
    tmp_path: Path, monkeypatch
) -> None:
    """xang1234 refuse-shadow: cost→cost stub must not invent +0.00% vs buy.

    No history bars + no scan mark → buy-anchor + now=cost only → change_pct
    None (n/a) and last None (not last=buy live print).
    """
    from openbb_backend.charts import build_from_buy_panels

    _seed(tmp_path)
    (tmp_path / "entry_times.json").write_text(
        json.dumps({"AAPL": 1721476800})
    )
    # Empty chart cache + empty archive → no history close, no scan mark.
    (tmp_path / "chart_bars").mkdir(exist_ok=True)
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    panels = build_from_buy_panels(tmp_path, live=False)
    assert panels
    aapl = next(p for p in panels if p["symbol"] == "AAPL")
    assert aapl["buy_price"] == 100
    assert len(aapl["points"]) >= 1
    assert aapl["change_pct"] is None
    assert aapl["last"] is None
    assert aapl["live_rr_bit"] == ""
    assert aapl["unrealized"] is None
    assert aapl["unrealized_pct"] is None
    assert aapl["unrealized_move"] == "n/a"


def test_from_buy_panel_sort_refuses_bool_and_cost_shadow() -> None:
    """xang1234 + portfolio AI: from-buy strip never bare abs(change_pct).

    Bool invent True→1% must not steal rank from honest flat 0 / quiet marks;
    cost-shadow None sorts last (holdings mark-sort refuse-shadow peer).
    """
    from openbb_backend.charts import from_buy_move_sort_key

    rows = [
        {"symbol": "JUNK", "change_pct": True},
        {"symbol": "SHADOW", "change_pct": None},
        {"symbol": "FLAT", "change_pct": 0.0},
        {"symbol": "HOT", "change_pct": -4.5},
        {"symbol": "BAD", "change_pct": False},
    ]
    ranked = sorted(rows, key=from_buy_move_sort_key)
    assert [r["symbol"] for r in ranked] == [
        "HOT",
        "FLAT",
        "JUNK",
        "SHADOW",
        "BAD",
    ]
    # Bare abs(or 0) would put JUNK/BAD ahead of FLAT via True→1 / False→0.
    invent = sorted(
        rows, key=lambda x: abs(x["change_pct"] or 0.0), reverse=True
    )
    assert invent[0]["symbol"] == "HOT"
    assert invent[1]["symbol"] == "JUNK"


def test_from_buy_panel_sort_euro_before_pct() -> None:
    """portfolio AI count≠€: fat mild −€ beats tiny deep −% on from-buy.

    Stuck-capital €-worst peer — % alone hid fat mild sleeves past the panel
    cap. Bool/gap qty·last·buy must not invent True→€1 mid-pack.
    """
    from openbb_backend.charts import (
        from_buy_move_sort_key,
        from_buy_unrealized_eur,
    )

    rows = [
        {
            "symbol": "TINY",
            "quantity": 1.0,
            "buy_price": 100.0,
            "last": 85.0,
            "change_pct": -15.0,
        },
        {
            "symbol": "JUNK",
            "quantity": True,
            "buy_price": 100.0,
            "last": True,
            "change_pct": True,
        },
        {
            "symbol": "FAT",
            "quantity": 1200.0,
            "buy_price": 100.0,
            "last": 98.0,
            "change_pct": -2.0,
        },
        {
            "symbol": "MID",
            "quantity": 100.0,
            "buy_price": 100.0,
            "last": 96.0,
            "change_pct": -4.0,
        },
        {
            "symbol": "PCTONLY",
            "quantity": None,
            "buy_price": 100.0,
            "last": None,
            "change_pct": -12.0,
        },
        {
            "symbol": "SHADOW",
            "quantity": 50.0,
            "buy_price": 100.0,
            "last": None,
            "change_pct": None,
        },
    ]
    for r in rows:
        r["unrealized"] = from_buy_unrealized_eur(r)

    assert rows[0]["unrealized"] == -15.0
    assert rows[2]["unrealized"] == -2400.0
    assert rows[3]["unrealized"] == -400.0
    spy = from_buy_unrealized_eur(
        {
            "quantity": 11.478322717196512,
            "buy_price": 723.6,
            "last": 740.23,
        }
    )
    assert spy == 190.89
    assert rows[1]["unrealized"] is None
    assert rows[4]["unrealized"] is None
    assert rows[5]["unrealized"] is None

    ranked = sorted(rows, key=from_buy_move_sort_key)
    assert [r["symbol"] for r in ranked] == [
        "FAT",
        "MID",
        "TINY",
        "PCTONLY",
        "JUNK",
        "SHADOW",
    ]
    # Bare |%| sort would put TINY (−15%) ahead of FAT (−€2400 / −2%).
    invent_pct = sorted(
        rows,
        key=lambda r: abs(r["change_pct"] or 0.0),
        reverse=True,
    )
    assert invent_pct[0]["symbol"] == "TINY"
    assert invent_pct[1]["symbol"] == "PCTONLY"


def test_charts_js_equity_hover_cash_keeps_cents() -> None:
    """Hover cash/invested must not round Overview cents to whole euros.

    Live now tip stores cash 61078.71 while ,.0f printed cash €61,079.
    Exact whole euros stay compact. Axis ticks keep leftover cents too.
    """
    src = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text()
    assert "function fmtChartUnsignedEuro(value)" in src
    assert "function fmtChartAxisEuro(value)" in src
    assert "fmtChartUnsignedEuro(d.cash)" in src
    assert "fmtChartUnsignedEuro(d.invested)" in src
    assert 'd3.format(",.0f")(d.cash)' not in src
    assert 'd3.format(",.0f")(d.invested)' not in src
    assert ".tickFormat(fmtChartAxisEuro)" in src
    assert 'return "€" + d3.format(",.0f")(v);' not in src


def test_charts_js_allocation_weight_matches_book_one_decimal() -> None:
    """Allocation legend must not print two-decimal ``9.22%`` beside Book ``9.2%``."""
    src = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text()
    assert "function allocWeightLabel(rowOrValue)" in src
    assert "function allocLiveRrLabel(row)" in src
    assert "row.live_rr_bit" in src
    assert "relative-price legends" in src
    assert "rowOrValue.weight_bit" in src
    assert "allocWeightLabel(d.data)" in src
    assert "allocWeightLabel(d)" in src
    assert "return n + \"%\";" not in src
    assert "n.toFixed(digits) + \"%\"" in src


def test_charts_js_from_buy_move_label_speaks_euro() -> None:
    """Legend / hold-spark must speak €·% after €-magnitude sort (count≠€).

    % alone on the strip hid fat mild sleeves that already own sort order.
    Relative-price panels (no unrealized) stay two-decimal pctLabel so JSON
    ``2.35`` cannot print ``+2.4%`` beside hover ``+2.35%``.
    """
    src = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text()
    assert "function fromBuyMoveLabel(panel)" in src
    assert "function lotPctLabel(value)" in src
    assert "function bookLotEuroLabel(value)" in src
    assert "panel.unrealized_move" in src
    assert "bookLotEuroLabel(eur) + \" · \" + pct" in src
    assert "fromBuyMoveLabel(p)" in src
    assert "fromBuyMoveLabel(panel)" in src
    assert "var liveRr = allocLiveRrLabel(panel);" in src
    assert '(liveRr ? " · " + escapeHtml(liveRr) : "")' in src
    assert "The now tip marks the latest scan last." in src
    assert "return pctLabel(panel && panel.change_pct);" in src
    assert "JSON ``2.35`` cannot print ``+2.4%``" in src
    # Must not leave legend / spark titles on bare pctLabel alone for from-buy.
    assert 'label.textContent = p.symbol + " " + pctLabel(p.change_pct)' not in src
    assert "pctLabel(panel.change_pct) +\n          \" vs avg cost (100)\"" not in src
    assert "euroLabel(eur) + \" · \" + pct" not in src
    assert 'pctLabel(tipPct) +\n            " vs buy"' not in src


def test_charts_js_unrealized_hover_speaks_overview_hero_euro() -> None:
    """Unrealized hover / spark must speak Overview ``€+364.38``.

    The now tip and allocation pie already printed ``€+364.38`` while
    ``euroLabel`` still stamped ``+€364.38`` on hover and the Overview spark.
    """
    src = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text()
    assert "function euroLabel(value)" in src
    assert 'return "€" + d3.format("+,.2f")(n);' in src
    assert '(n >= 0 ? "+" : "") + "€"' not in src
    assert "euroLabel(d.unrealized)" in src
    assert "Unrealized \" + euroLabel(last.v)" in src
    assert "Overview Unrealized hero: ``€+364.38``" in src


def test_from_buy_panel_scan_mark_still_computes_change_pct(
    tmp_path: Path, monkeypatch
) -> None:
    """Scan mark on the right edge is authoritative — still compute % / last."""
    from openbb_backend.charts import build_from_buy_panels

    _seed(tmp_path)
    (tmp_path / "entry_times.json").write_text(
        json.dumps({"AAPL": 1721476800})
    )
    (tmp_path / "chart_bars").mkdir(exist_ok=True)
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "stock_breakouts": [
                    {"symbol": "AAPL", "price": 110.0, "pct_from_high": 2.0}
                ]
            }
        )
    )
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    panels = build_from_buy_panels(tmp_path, live=False)
    assert panels
    aapl = next(p for p in panels if p["symbol"] == "AAPL")
    assert aapl["change_pct"] == 10.0
    assert aapl["last"] == 110.0


def test_hold_chart_interval_short_vs_long():
    from openbb_backend.charts import (
        _coerce_chart_days,
        _coerce_chart_fetched_at,
        _coerce_chart_span_hours,
        _yf_period_for,
        hold_chart_interval,
    )

    assert hold_chart_interval(7.0, is_crypto=True) == "15m"
    assert hold_chart_interval(48.0, is_crypto=True) == "1h"
    assert hold_chart_interval(200.0, is_crypto=False) == "1d"
    # tradermonty #700/#655: True≤36 / True*24 must not invent 15m / 5d.
    assert hold_chart_interval(True) == "1d"
    assert hold_chart_interval(False) == "1d"
    assert hold_chart_interval(None) == "1d"
    assert _coerce_chart_span_hours(True) is None
    assert _coerce_chart_span_hours(7.0) == 7.0
    assert _coerce_chart_days(True, default=90) == 90
    assert _coerce_chart_days(False, default=180) == 180
    assert _coerce_chart_days(30) == 30
    assert _yf_period_for(True, "15m") == "7d"  # default 90 → not 5d
    assert _yf_period_for(3, "15m") == "5d"
    assert _coerce_chart_fetched_at(True) is None
    assert _coerce_chart_fetched_at(False) is None
    assert _coerce_chart_fetched_at(0) is None
    assert _coerce_chart_fetched_at(1_700_000_000.0) == 1_700_000_000.0


def test_chart_panel_symbol_caps_refuse_bool(tmp_path: Path, monkeypatch):
    """True→1 must not invent a one-panel strip via symbols[:True]."""
    from openbb_backend.charts import (
        FROM_BUY_PANEL_SYMBOLS_CAP,
        PRICE_PANEL_BREAKOUT_CAP,
        PRICE_PANEL_SYMBOLS_CAP,
        _coerce_chart_symbol_cap,
        build_from_buy_panels,
        build_price_panels,
    )

    assert (
        _coerce_chart_symbol_cap(True, PRICE_PANEL_SYMBOLS_CAP)
        == PRICE_PANEL_SYMBOLS_CAP
    )
    assert (
        _coerce_chart_symbol_cap(False, PRICE_PANEL_BREAKOUT_CAP)
        == PRICE_PANEL_BREAKOUT_CAP
    )
    assert (
        _coerce_chart_symbol_cap(0, FROM_BUY_PANEL_SYMBOLS_CAP)
        == FROM_BUY_PANEL_SYMBOLS_CAP
    )
    assert (
        _coerce_chart_symbol_cap(None, PRICE_PANEL_SYMBOLS_CAP)
        == PRICE_PANEL_SYMBOLS_CAP
    )
    assert _coerce_chart_symbol_cap(2) == 2

    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    holds = {sym: 1.0 for sym in ("AAPL", "MSFT", "NVDA")}
    avg = {sym: 100.0 for sym in holds}
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 90000,
                "holdings": holds,
                "avg_buy_price": avg,
            }
        )
    )
    (tmp_path / "entry_times.json").write_text("{}")
    (tmp_path / "archive").mkdir(parents=True)
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "stock_breakouts": [
                    {"symbol": "AMD"},
                    {"symbol": "GOOG"},
                    {"symbol": "META"},
                    {"symbol": "TSLA"},
                    {"symbol": "ORCL"},
                ]
            }
        )
    )
    cache = tmp_path / "chart_bars"
    cache.mkdir()
    for sym in (*holds, "AMD", "GOOG", "META", "TSLA", "ORCL"):
        (cache / f"{sym}.json").write_text(
            json.dumps(
                {
                    "symbol": sym,
                    "interval": "1d",
                    "fetched_at": 9e12,
                    "points": [
                        {"t": "2026-10-01T00:00:00Z", "close": 100},
                        {"t": "2026-10-02T00:00:00Z", "close": 105},
                    ],
                }
            )
        )

    # Bool ceilings keep every published extra — not one-panel invent / wipe.
    price_true = build_price_panels(tmp_path, live=False, symbols_n=True)
    assert len(price_true) >= 3
    price_false = build_price_panels(tmp_path, live=False, symbols_n=False)
    assert len(price_false) >= 3
    price_short = build_price_panels(tmp_path, live=False, symbols_n=2)
    assert len(price_short) == 2
    # Breakout bool must not collapse extras to a single scan name.
    brk_true = build_price_panels(
        tmp_path, live=False, breakouts_n=True, symbols_n=8
    )
    brk_syms = {p["symbol"] for p in brk_true}
    assert "AAPL" in brk_syms
    assert len(brk_syms & {"AMD", "GOOG", "META", "TSLA"}) >= 2

    buy_true = build_from_buy_panels(tmp_path, live=False, symbols_n=True)
    assert len(buy_true) == 3
    buy_false = build_from_buy_panels(tmp_path, live=False, symbols_n=False)
    assert len(buy_false) == 3
    buy_short = build_from_buy_panels(tmp_path, live=False, symbols_n=1)
    assert len(buy_short) == 1


def test_price_panels_interleave_crypto_and_listed_funds(
    tmp_path: Path, monkeypatch
):
    """Unheld BTC / SPY must chart beside breakouts — not breakouts-only extras."""
    from openbb_backend.charts import build_price_panels

    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 90000,
                "holdings": {"AAPL": 5},
                "avg_buy_price": {"AAPL": 100.0},
            }
        )
    )
    (tmp_path / "archive").mkdir(parents=True)
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "stock_breakouts": [
                    {"symbol": "AMD"},
                    {"symbol": "GOOG"},
                    {"symbol": "META"},
                ],
                "crypto_leaders": [{"symbol": "BTC-USD"}, {"symbol": "ETH-USD"}],
                "listed_funds": [
                    {
                        "symbol": "SPY",
                        "asset_class": "etf",
                        "theme": "us_equity",
                    },
                    {
                        "symbol": "GLD",
                        "asset_class": "etf",
                        "theme": "gold",
                    },
                ],
            }
        )
    )
    cache = tmp_path / "chart_bars"
    cache.mkdir()
    for sym in ("AAPL", "AMD", "GOOG", "META", "BTC-USD", "ETH-USD", "SPY", "GLD"):
        (cache / f"{sym}.json").write_text(
            json.dumps(
                {
                    "symbol": sym,
                    "interval": "1d",
                    "fetched_at": 9e12,
                    "points": [
                        {"t": "2026-10-01T00:00:00Z", "close": 100},
                        {"t": "2026-10-02T00:00:00Z", "close": 105},
                    ],
                }
            )
        )

    panels = build_price_panels(tmp_path, live=False)
    symbols = [p["symbol"] for p in panels]
    assert symbols[0] == "AAPL"
    assert "AMD" in symbols
    assert "BTC-USD" in symbols
    assert "SPY" in symbols
    # Interleave: first extra of each sleeve before the second breakout.
    assert symbols.index("BTC-USD") < symbols.index("GOOG")
    assert symbols.index("SPY") < symbols.index("GOOG")
    # Held fund is not duplicated when it also sits on the sleeve.
    held = json.loads((tmp_path / "portfolio.json").read_text())
    held["holdings"]["SPY"] = 2
    held["avg_buy_price"]["SPY"] = 500.0
    (tmp_path / "portfolio.json").write_text(json.dumps(held))
    held_panels = [p["symbol"] for p in build_price_panels(tmp_path, live=False)]
    assert held_panels.count("SPY") == 1
    assert held_panels[0] == "AAPL"
    assert "SPY" in held_panels[:2]
    # First fund-cap rows all held must not hide a later unheld metal.
    held["holdings"].update({"GLD": 1, "SLV": 1, "SXR8.DE": 1})
    held["avg_buy_price"].update({"GLD": 300.0, "SLV": 30.0, "SXR8.DE": 700.0})
    (tmp_path / "portfolio.json").write_text(json.dumps(held))
    opp = json.loads(
        (tmp_path / "archive" / "opportunities_latest.json").read_text()
    )
    opp["listed_funds"] = [
        {"symbol": "SPY", "asset_class": "etf", "theme": "us_equity"},
        {"symbol": "GLD", "asset_class": "etf", "theme": "gold"},
        {"symbol": "SLV", "asset_class": "etf", "theme": "silver"},
        {"symbol": "SXR8.DE", "asset_class": "etf", "theme": "us_equity"},
        {"symbol": "XAD6.DE", "asset_class": "etf", "theme": "silver"},
    ]
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps(opp)
    )
    for sym in ("SLV", "SXR8.DE", "XAD6.DE"):
        (cache / f"{sym}.json").write_text(
            json.dumps(
                {
                    "symbol": sym,
                    "interval": "1d",
                    "fetched_at": 9e12,
                    "points": [
                        {"t": "2026-10-01T00:00:00Z", "close": 100},
                        {"t": "2026-10-02T00:00:00Z", "close": 105},
                    ],
                }
            )
        )
    later = [p["symbol"] for p in build_price_panels(tmp_path, live=False)]
    assert "XAD6.DE" in later


def test_price_panels_keep_later_published_sleeves(tmp_path: Path, monkeypatch):
    """An eight-series clip hid later metals and breakouts Screener already named."""
    from openbb_backend.charts import build_price_panels

    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    holds = {
        "VWCE.DE": 1.0,
        "SXR8.DE": 1.0,
        "SPY": 1.0,
        "4GLD.DE": 1.0,
        "ETH-USD": 0.1,
    }
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 90000,
                "holdings": holds,
                "avg_buy_price": {sym: 100.0 for sym in holds},
            }
        )
    )
    breakouts = [
        "ANT",
        "ATEN",
        "S",
        "AMGN",
        "VZ",
        "PANW",
        "ALV.DE",
        "SRT3.DE",
        "DHR",
        "MA",
        "PLTR",
        "QIA.DE",
        "RWE.DE",
    ]
    funds = ["SXR8.DE", "VWCE.DE", "SPY", "4GLD.DE", "XAD6.DE", "GLD", "SLV"]
    (tmp_path / "archive").mkdir(parents=True)
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "stock_breakouts": [{"symbol": sym} for sym in breakouts],
                "crypto_leaders": [{"symbol": "BTC-USD"}, {"symbol": "ETH-USD"}],
                "listed_funds": [
                    {"symbol": sym, "asset_class": "etf"} for sym in funds
                ],
            }
        )
    )
    cache = tmp_path / "chart_bars"
    cache.mkdir()
    for sym in (*holds, *breakouts, "BTC-USD", *funds):
        (cache / f"{sym}.json").write_text(
            json.dumps(
                {
                    "symbol": sym,
                    "interval": "1d",
                    "fetched_at": 9e12,
                    "points": [
                        {"t": "2026-10-01T00:00:00Z", "close": 100},
                        {"t": "2026-10-02T00:00:00Z", "close": 105},
                    ],
                }
            )
        )

    symbols = [p["symbol"] for p in build_price_panels(tmp_path, live=False)]
    assert symbols[:5] == list(holds)
    assert "GLD" in symbols
    assert "SLV" in symbols
    assert "RWE.DE" in symbols
    assert "PLTR" in symbols
    assert "BTC-USD" in symbols
    clipped = [
        p["symbol"]
        for p in build_price_panels(tmp_path, live=False, symbols_n=8)
    ]
    assert clipped == symbols[:8]
    assert "GLD" not in clipped
    bool_keep = [
        p["symbol"]
        for p in build_price_panels(tmp_path, live=False, symbols_n=True)
    ]
    assert bool_keep == symbols


def test_from_buy_short_crypto_uses_intraday_cache(tmp_path: Path, monkeypatch):
    """Short holds must not collapse to buy→now when only daily bars exist."""
    import time
    from datetime import datetime, timedelta, timezone

    from openbb_backend.charts import build_from_buy_panels

    buy_ts = time.time() - 7 * 3600
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 90000,
                "holdings": {"BTC-USD": 0.1},
                "avg_buy_price": {"BTC-USD": 64000},
                "total_fees_paid": 1,
            }
        )
    )
    (tmp_path / "trades.jsonl").write_text("")
    (tmp_path / "entry_times.json").write_text(json.dumps({"BTC-USD": buy_ts}))
    (tmp_path / "archive").mkdir(parents=True, exist_ok=True)
    (tmp_path / "archive" / "opportunities_latest.json").write_text("{}")
    cache = tmp_path / "chart_bars"
    cache.mkdir()
    t0 = datetime.fromtimestamp(buy_ts, tz=timezone.utc)
    pts = []
    for i in range(0, 8 * 4):
        ts = t0 + timedelta(minutes=15 * i)
        pts.append(
            {
                "t": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "close": 64000 + (i % 5) * 40 - 20,
            }
        )
    (cache / "BTC-USD_15m.json").write_text(
        json.dumps(
            {
                "symbol": "BTC-USD",
                "interval": "15m",
                "fetched_at": 9e12,
                "points": pts,
            }
        )
    )
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    panels = build_from_buy_panels(tmp_path, live=False)
    btc = next(p for p in panels if p["symbol"] == "BTC-USD")
    assert btc["interval"] == "15m"
    assert len(btc["points"]) > 5


def test_charts_js_mark_coverage_out_mix_lean_fold() -> None:
    """Charts Marks line must fold never-priced vs dormant lean the desk already shows."""
    js = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "charts.js"
    ).read_text(encoding="utf-8")
    start = js.index("function renderMarkCoverageGlance")
    block = js[start : js.index("function renderPriceBarsGlance")]
    assert "glance.bit_core" in block
    assert 'typeof glance.out_mix_lean_line === "string"' in block
    assert "glance.out_mix_lean_fold_warn" in block
    assert "glance.out_mix_lean_meta" in block
    assert "mark-coverage-out-mix-lean" in block
    assert "out mix lean " in block
    macros = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "templates"
        / "macros.html"
    ).read_text(encoding="utf-8")
    assert 'class="mark-coverage-out-mix-lean' in macros


def test_charts_js_ledger_lean_fold() -> None:
    """Charts ledger line must fold short/skipped lean the desk macros already show."""
    js = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "charts.js"
    ).read_text(encoding="utf-8")
    start = js.index("function renderLedgerHealthGlance")
    block = js[start : js.index("function renderPromoteAbGlance")]
    assert "typeof glance.lean === \"string\"" in block
    assert "glance.lean_warn" in block
    assert "glance.lean_meta" in block
    assert "ledger-short-lean" in block
    assert "ledger lean " in block
    macros = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "templates"
        / "macros.html"
    ).read_text(encoding="utf-8")
    assert 'class="ledger-short-lean' in macros


def test_charts_js_universe_mix_lean_fold() -> None:
    """Charts must fold timeout↔inflight mix the same way the desk template does."""
    src = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "charts.js"
    ).read_text()
    assert "glance.mix_lean" in src
    assert "glance.mix_lean_warn" in src
    assert "glance.mix_lean_meta" in src
    assert "glance.error_lean_meta" in src
    assert "glance.streak_lean_meta" in src
    assert '"universe-mix-lean"' in src
    assert '"universe-mix-lean-body"' in src
    assert "glance.claim_lean" in src
    assert "glance.claim_lean_open" in src
    assert "glance.yahoo_prior_vs_book" in src
    assert "glance.yahoo_empty_missing_vs_present" in src
    assert "typeof text !== \"string\"" in src
    mix_at = src.find('"universe-mix-lean"')
    claim_at = src.find('"universe-claim-lean"')
    prior_at = src.find('"universe-prior-lean"')
    empty_at = src.find('"universe-empty-lean"')
    error_at = src.find('"universe-error-lean"')
    streak_at = src.find('"universe-streak-lean"')
    assert 0 < mix_at < claim_at < prior_at < empty_at < error_at < streak_at
    css = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "desk.css"
    ).read_text(encoding="utf-8")
    assert ".universe-discovery-glance .universe-empty-lean" in css
    assert ".universe-discovery-glance .universe-claim-lean" in css
    assert ".universe-discovery-glance .universe-prior-lean" in css


def test_charts_js_scan_freshness_snapshot_and_pin_lean() -> None:
    """Charts age strip must speak snapshot + pin core and fold pin lean."""
    js = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "charts.js"
    ).read_text(encoding="utf-8")
    start = js.index("function renderScanFreshness")
    block = js[start : js.index("function renderBreadthGlance")]
    assert 'typeof fresh.snapshot_bit === "string"' in block
    assert "scan-fresh-snapshot" in block
    assert "fresh.snapshot === true" in block
    assert 'typeof fresh.archive_pin_bit_core === "string"' in block
    assert 'typeof fresh.archive_pin_bit === "string"' in block
    assert '"scan-fresh-pin"' in block
    assert "fresh.archive_pin_warn === true" in block
    assert 'typeof fresh.archive_pin_lean === "string"' in block
    assert "fresh.archive_pin_lean_warn === true" in block
    assert "fresh.archive_pin_lean_meta" in block
    assert "scan-fresh-pin-lean" in block
    assert "pin lean " in block
    assert block.index("scan-fresh-snapshot") < block.index("scan-fresh-body")
    assert block.index('"scan-fresh-pin"') < block.index("scan-fresh-prov")
    assert block.index("appendGlance(p)") < block.index("scan-fresh-pin-lean")
    macros = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "templates"
        / "macros.html"
    ).read_text(encoding="utf-8")
    assert "snapshot_bit" in macros
    assert 'class="scan-fresh-pin-lean' in macros


def test_charts_js_concentration_and_listed_fund_lean_folds() -> None:
    """Charts Conc + Funds must fold the lean the desk macros already show."""
    js = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "charts.js"
    ).read_text(encoding="utf-8")
    conc = js.index("function renderConcentrationGlance")
    funds = js.index("function renderListedFundOverlapGlance")
    post = js.index("function renderPostSlCooldownGlance")
    conc_block = js[conc:funds]
    funds_block = js[funds:post]
    assert 'typeof glance.lean === "string"' in conc_block
    assert "glance.lean_warn" in conc_block
    assert "glance.lean_meta" in conc_block
    assert "concentration-funds-lean" in conc_block
    assert "conc lean " in conc_block
    assert 'typeof glance.line === "string"' in funds_block
    assert "glance.bit_core" in funds_block
    assert 'typeof glance.lean === "string"' in funds_block
    assert "listed-fund-overlap-lean" in funds_block
    assert "funds lean " in funds_block
    page = js.index("function renderChartsPage")
    order = js[page:]
    assert order.index("renderConcentrationGlance") < order.index(
        "renderListedFundOverlapGlance"
    )
    macros = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "templates"
        / "macros.html"
    ).read_text(encoding="utf-8")
    assert 'class="concentration-funds-lean' in macros
    assert 'class="listed-fund-overlap-lean' in macros


def test_charts_js_improve_tick_lean_fold() -> None:
    """Charts Improve line must fold status/age lean the desk macros already show."""
    js = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "charts.js"
    ).read_text(encoding="utf-8")
    start = js.index("function renderImproveTickGlance")
    block = js[start : js.index("function renderFeeAllowanceGlance")]
    assert 'typeof glance.lean === "string"' in block
    assert "glance.lean_warn === true" in block
    assert "glance.lean_open === true" in block
    assert "glance.lean_meta" in block
    assert "improve-tick-lean" in block
    assert "improve lean " in block
    assert block.index("improve-tick-glance-line") < block.index("improve-tick-lean")
    assert block.index("improve-tick-lean") < block.index('sub.className = "sub"')
    macros = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "templates"
        / "macros.html"
    ).read_text(encoding="utf-8")
    assert 'class="improve-tick-lean' in macros
    css = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "desk.css"
    ).read_text(encoding="utf-8")
    assert ".improve-tick-glance .improve-tick-lean" in css


def test_chart_payload_screener_counts_overlap_lean(tmp_path: Path, monkeypatch):
    """Charts payload carries the Screener weight_lean the Total chip already folds."""
    _seed(tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "recommendations": [
                    {"symbol": "AAA"},
                    {"symbol": "BBB"},
                    {"symbol": "CCC"},
                ],
                "crypto_leaders": [{"symbol": "AAA"}],
                "stock_breakouts": [],
            }
        ),
        encoding="utf-8",
    )
    counts = load_chart_payload(tmp_path)["screener_counts"]
    assert "unique" in counts["weight_core"]
    assert "dup" in counts["weight_core"]
    assert "unique vs dup" in counts["weight_lean"]
    assert counts["weight"] == (
        f"{counts['weight_core']} · {counts['weight_lean']}"
    )


def test_charts_js_screener_weight_lean_fold() -> None:
    """Charts Total line must fold weight lean the Screener strip already shows."""
    js = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "charts.js"
    ).read_text(encoding="utf-8")
    start = js.index("function renderScreenerCountsGlance")
    block = js[start : js.index("function renderPretradeGlance")]
    assert 'document.querySelector("section.screener-counts-glance")' in block
    assert 'typeof counts.weight_core === "string"' in block
    assert 'typeof counts.weight_lean === "string"' in block
    assert 'counts.tone === "warn"' in block
    assert 'core === "row slots"' in block
    assert "screener-weight-lean" in block
    assert "weight lean " in block
    assert "String(counts.weight_lean)" not in block
    assert block.index("screener-counts-glance-line") < block.index(
        "screener-weight-lean"
    )
    assert block.index("screener-weight-lean") < block.index('sub.className = "sub"')
    page = js.index("function renderChartsPage")
    order = js[page:]
    assert order.index("renderScanFreshness") < order.index(
        "renderScreenerCountsGlance"
    )
    assert order.index("renderScreenerCountsGlance") < order.index(
        "renderPretradeGlance"
    )
    screener = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "templates"
        / "desk_screener.html"
    ).read_text(encoding="utf-8")
    assert 'class="screener-weight-lean' in screener
    css = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "desk.css"
    ).read_text(encoding="utf-8")
    assert ".screener-counts-glance .screener-weight-lean" in css
    assert ".screener-counts-glance .screener-weight-lean-body" in css


def test_charts_js_breadth_chop_fold() -> None:
    """Charts breadth line must fold flip-run chop the Breadth tape already shows."""
    js = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "charts.js"
    ).read_text(encoding="utf-8")
    start = js.index("function renderBreadthGlance")
    block = js[start : js.index("function renderScreenerCountsGlance")]
    assert 'typeof glance.chop_line === "string"' in block
    assert "glance.chop_ready === true" in block
    assert "glance.chop_warn === true" in block
    assert "chop-honesty" in block
    assert "Flip-run chop " in block
    assert "String(glance.chop_line)" not in block
    assert block.index("breadth-glance-line") < block.index("chop-honesty")
    assert block.index("chop-honesty") < block.index('sub.className = "sub"')
    macros = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "templates"
        / "macros.html"
    ).read_text(encoding="utf-8")
    macro = macros.index("{% macro breadth_glance")
    macro_block = macros[macro : macros.index("{%- endmacro %}", macro)]
    assert 'class="chop-honesty' in macro_block
    assert "Flip-run chop" in macro_block


def test_charts_js_breadth_history_gap_fold() -> None:
    """Charts breadth line must fold history gaps the Breadth tape already shows."""
    js = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "charts.js"
    ).read_text(encoding="utf-8")
    start = js.index("function renderBreadthGlance")
    block = js[start : js.index("function renderScreenerCountsGlance")]
    assert 'typeof glance.gap_line === "string"' in block
    assert "glance.gap_ready === true" in block
    assert "glance.gap_warn === true" in block
    assert "gap-honesty" in block
    assert "History gaps " in block
    assert "String(glance.gap_line)" not in block
    assert block.index("chop-honesty") < block.index("gap-honesty")
    assert block.index("gap-honesty") < block.index('sub.className = "sub"')
    macros = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "templates"
        / "macros.html"
    ).read_text(encoding="utf-8")
    macro = macros.index("{% macro breadth_glance")
    macro_block = macros[macro : macros.index("{%- endmacro %}", macro)]
    assert 'class="gap-honesty' in macro_block
    assert "History gaps" in macro_block
    breadth = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "templates"
        / "desk_breadth.html"
    ).read_text(encoding="utf-8")
    assert 'class="gap-honesty' in breadth
    assert 'id="gap-honesty"' in breadth
    assert 'class="replay-honesty' in breadth
    assert 'id="replay-honesty"' in breadth
    css = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "desk.css"
    ).read_text(encoding="utf-8")
    assert ".gap-honesty" in css
    assert ".gap-honesty.warn" in css


def test_charts_js_breadth_replay_fold() -> None:
    """Charts breadth line must fold the replay bit Recent days already show."""
    js = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "charts.js"
    ).read_text(encoding="utf-8")
    start = js.index("function renderBreadthGlance")
    block = js[start : js.index("function renderScreenerCountsGlance")]
    assert 'typeof glance.replay_line === "string"' in block
    assert "glance.replay_ready === true" in block
    assert "glance.replay_warn === true" in block
    assert "replay-honesty" in block
    assert "Replay skip " in block
    assert "String(glance.replay_line)" not in block
    assert block.index("gap-honesty") < block.index("replay-honesty")
    assert block.index("replay-honesty") < block.index('sub.className = "sub"')
    macros = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "templates"
        / "macros.html"
    ).read_text(encoding="utf-8")
    macro = macros.index("{% macro breadth_glance")
    macro_block = macros[macro : macros.index("{%- endmacro %}", macro)]
    assert 'class="replay-honesty' in macro_block
    assert "Replay skip" in macro_block
    css = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "desk.css"
    ).read_text(encoding="utf-8")
    assert ".replay-honesty" in css
    assert ".replay-honesty.warn" in css


def test_charts_js_breadth_newest_fold() -> None:
    """Charts breadth line must fold the newest-contentful bit Recent days show."""
    js = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "charts.js"
    ).read_text(encoding="utf-8")
    start = js.index("function renderBreadthGlance")
    block = js[start : js.index("function renderScreenerCountsGlance")]
    assert 'typeof glance.newest_line === "string"' in block
    assert "glance.newest_ready === true" in block
    assert "glance.newest_warn === true" in block
    assert "newest-honesty" in block
    assert "Newest contentful " in block
    assert "stamp missing" in block
    assert "String(glance.newest_line)" not in block
    assert block.index("replay-honesty") < block.index("newest-honesty")
    assert block.index("newest-honesty") < block.index('sub.className = "sub"')
    macros = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "templates"
        / "macros.html"
    ).read_text(encoding="utf-8")
    macro = macros.index("{% macro breadth_glance")
    macro_block = macros[macro : macros.index("{%- endmacro %}", macro)]
    assert 'class="newest-honesty' in macro_block
    assert "newest_warn" in macro_block
    assert "Newest contentful" in macro_block
    assert "stamp missing" in macro_block
    css = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "desk.css"
    ).read_text(encoding="utf-8")
    assert ".newest-honesty" in css
    assert ".newest-honesty.warn" in css
    assert ".newest-honesty > summary" in css


def test_charts_js_postmortem_unmatched_lean_fold() -> None:
    """Charts Exit line must fold unmatched lean the desk macros already show."""
    js = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "charts.js"
    ).read_text(encoding="utf-8")
    start = js.index("function renderPostmortemGlance")
    block = js[start : js.index("function renderNextBuyGlance")]
    assert 'typeof glance.lean === "string"' in block
    assert "glance.lean_warn === true" in block
    assert "glance.lean_meta" in block
    assert "postmortem-unmatched-lean" in block
    assert "exit lean " in block
    assert "glance.lean_open" not in block
    assert block.index("postmortem-glance-line") < block.index(
        "postmortem-unmatched-lean"
    )
    assert block.index("postmortem-unmatched-lean") < block.index(
        'sub.className = "sub"'
    )
    macros = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "templates"
        / "macros.html"
    ).read_text(encoding="utf-8")
    assert 'class="postmortem-unmatched-lean' in macros
    css = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "desk.css"
    ).read_text(encoding="utf-8")
    assert ".postmortem-glance .postmortem-unmatched-lean" in css


def test_charts_js_equity_hours_inactive_fold_meta() -> None:
    """Charts must name why the Hours inactive fold opened (desk macros parity)."""
    src = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "charts.js"
    ).read_text()
    assert "glance.inactive_meta" in src
    assert "glance.inactive_warn" in src
    assert "equity-hours-inactive-body" in src
    macro = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "templates"
        / "macros.html"
    ).read_text()
    assert "inactive_meta" in macro
    assert "equity-hours-inactive-body" in macro


def test_charts_js_escapes_tip_free_text() -> None:
    """tradermonty #440 — tip.innerHTML must escape symbol/name/label."""
    src = (Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "charts.js").read_text()
    assert "function escapeHtml(s)" in src
    assert "escapeHtml(d.label)" in src
    assert "escapeHtml(panel.symbol)" in src
    assert "escapeHtml(panel.name)" in src
    # Relative tip must not concatenate raw panel fields into tip HTML.
    assert 'panel.symbol +\n        "</strong>"' not in src
    assert "panel.name + \"</span>\"" not in src
    assert 'panel.name + "</span>"' not in src

    def escape_html(s: object) -> str:
        return (
            str("" if s is None else s)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
            .replace("'", "&#39;")
        )

    assert escape_html('<img src=x onerror=alert(1)>') == (
        "&lt;img src=x onerror=alert(1)&gt;"
    )
    assert escape_html("ACME & Co \"A\"") == "ACME &amp; Co &quot;A&quot;"


def test_chart_payload_falls_back_when_latest_missing(tmp_path: Path, monkeypatch):
    """Charts keep-newest parity with desk (xang1234 #682/#685)."""
    from openbb_backend.charts import _load_opportunities

    _seed(tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    arch = tmp_path / "archive"
    (arch / "opportunities_latest.json").unlink()
    (arch / "opportunities_20260201_120000.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-10-25T11:00:00+00:00",
                "stock_breakouts": [{"symbol": "NVDA", "price": 100.0}],
            }
        )
    )

    opp, pin = _load_opportunities(tmp_path)
    assert pin["pin"] == "missing"
    assert pin["fallback"] is True
    assert pin["healed"] is True
    assert "latest missing · healed" in pin["bit"]
    assert opp.get("scan_time") == "2026-10-25T11:00:00+00:00"
    assert opp["stock_breakouts"][0]["symbol"] == "NVDA"
    # Resolve heals the pin — next Charts open is quiet for hard-readers.
    payload = load_chart_payload(tmp_path)
    sf = payload["scan_freshness"]
    assert sf["archive_pin"] == "latest"
    assert sf.get("archive_pin_bit") in ("", None)


def test_chart_payload_falls_back_when_latest_stale(tmp_path: Path, monkeypatch):
    """Live latest behind a newer publish → Charts reads newest + heals pin."""
    from openbb_backend.charts import _load_opportunities

    _seed(tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    arch = tmp_path / "archive"
    # Both publishes contentful — empty pin over ideas is #847 empty path.
    pinned = arch / "opportunities_20260101_120000.json"
    pinned.write_text(
        json.dumps(
            {
                "scan_time": "2026-01-01T12:00:00+00:00",
                "stock_breakouts": [{"symbol": "AAPL", "price": 150.0}],
            }
        )
    )
    (arch / "opportunities_20260201_120000.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-10-25T11:30:00+00:00",
                "stock_breakouts": [{"symbol": "MSFT", "price": 400.0}],
            }
        )
    )
    (arch / "opportunities_latest.json").unlink()
    (arch / "opportunities_latest.json").symlink_to(pinned.name)

    opp, pin = _load_opportunities(tmp_path)
    assert pin["pin"] == "stale"
    assert pin["behind"] == 1
    assert pin["healed"] is True
    assert opp["stock_breakouts"][0]["symbol"] == "MSFT"
    assert (
        "latest stale · 1 behind · hot · 50% · vs 1 pin · 50% · "
        "behind vs pin clash · behind hot · pin ok · Δ thin · 0pp · "
        "lean vs Δ align · thin · lag 31d · stale · "
        "lag/share clash · stale · hot · "
        "lag/share vs lean align · both clash · "
        "lag/share↔lean vs lean↔Δ align · both align · healed"
    ) in pin["bit"]

    # After heal, payload resolve is keep-newest clean.
    payload = load_chart_payload(tmp_path)
    sf = payload["scan_freshness"]
    assert sf["archive_pin"] == "latest"
    assert opp["stock_breakouts"][0]["symbol"] == "MSFT"
