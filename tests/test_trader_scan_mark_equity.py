"""Live trader book equity must follow scan marks, not a quieter fill cost."""

from __future__ import annotations

import json
from pathlib import Path

from stock_checker.intelligent_trader import (
    IntelligentTrader,
    scan_equity_summary_line,
    scan_mark_prices,
)
from stock_checker.portfolio import Portfolio


def _book() -> Portfolio:
    p = Portfolio(
        initial_cash=10_000.0,
        commission_rate=0.0,
        commission_min_eur=0.0,
        fee_preset="binance_like",
        enable_risk_management=False,
    )
    p.buy("AAPL", price=100.0, quantity=10, timestamp="t1")
    return p


def _trader(portfolio: Portfolio | None = None) -> IntelligentTrader:
    t = IntelligentTrader.__new__(IntelligentTrader)
    t.portfolio = portfolio or _book()
    t._last_scan_results = {}
    t.shared_dir = ""
    return t


def test_scan_mark_prices_reads_sleeves_and_refuses_bool() -> None:
    """xang1234 refuse-shadow: True→€1 must not invent a scan last."""
    prices = scan_mark_prices(
        {
            "listed_funds": [{"symbol": "VWCE.DE", "price": 169.22}],
            "recommendations": [
                {"symbol": "AAPL", "price": True},
                {"symbol": "MSFT", "price": 410.5},
            ],
            "crypto_leaders": [{"symbol": "ETH-USD", "price": 1546.25}],
            "stock_breakouts": "nope",
        }
    )
    assert prices["VWCE.DE"] == 169.22
    assert prices["MSFT"] == 410.5
    assert prices["ETH-USD"] == 1546.25
    assert "AAPL" not in prices


def test_marked_book_equity_uses_scan_last_not_cost() -> None:
    t = _trader()
    t._last_scan_results = {
        "recommendations": [{"symbol": "AAPL", "price": 50.0}]
    }
    marked, cost, used = t._marked_book_equity()
    # cash 9,000 + 10×50 = 9,500; cost book stays 10,000.
    assert used is True
    assert abs(marked - 9_500.0) < 1e-6
    assert abs(cost - 10_000.0) < 1e-6


def test_marked_book_equity_keeps_cost_when_scan_missing() -> None:
    t = _trader()
    marked, cost, used = t._marked_book_equity()
    assert used is False
    assert abs(marked - cost) < 1e-6
    assert abs(cost - 10_000.0) < 1e-6


def test_marked_book_equity_archive_fallback(tmp_path: Path) -> None:
    archive = tmp_path / "archive"
    archive.mkdir()
    (archive / "opportunities_latest.json").write_text(
        json.dumps(
            {"listed_funds": [{"symbol": "AAPL", "price": 110.0}]}
        ),
        encoding="utf-8",
    )
    t = _trader()
    t.shared_dir = str(tmp_path)
    marked, cost, used = t._marked_book_equity()
    assert used is True
    assert abs(marked - 10_100.0) < 1e-6
    assert abs(cost - 10_000.0) < 1e-6


def test_concentration_uses_scan_mark_equity_not_cost() -> None:
    """30% cap denom is marked equity — cost €10,000 would still allow €2,900."""
    t = _trader()
    t._last_scan_results = {
        "recommendations": [{"symbol": "AAPL", "price": 50.0}]
    }
    ok_costish, _ = t._concentration_ok(notional=2_900.0)
    assert ok_costish is False
    t._last_scan_results = {}
    ok_cost, _ = t._concentration_ok(notional=2_900.0)
    assert ok_cost is True


def test_scan_equity_summary_names_live_clock_when_totals_differ() -> None:
    """xang1234 speak-both-sides: live tape ≠ scan last must not share one unlabeled total."""
    line = scan_equity_summary_line(
        marked=True,
        portfolio_value=100_454.39,
        cost_equity=100_298.20,
        live_equity=100_412.73,
    )
    assert "Total Value (scan marks): €100,454.39" in line
    assert "cost €100,298.20" in line
    assert "live €100,412.73" in line


def test_scan_equity_summary_hides_live_when_clocks_agree() -> None:
    line = scan_equity_summary_line(
        marked=True,
        portfolio_value=100_454.39,
        cost_equity=100_298.20,
        live_equity=100_454.39,
    )
    assert "scan marks" in line
    assert "live €" not in line


class _FakeStockFetcher:
    def get_stock_info(self, symbol):
        prices = {"SXR8.DE": 760.0, "4GLD.DE": 108.0, "MSFT": 410.0}
        return {"current_price": prices.get(symbol, 100.0)}


def test_trader_positions_table_speaks_book_live_rr(monkeypatch, capsys) -> None:
    """Summary already printed live RR thin. Positions table cannot stay silent."""
    monkeypatch.setattr("stock_checker.fetcher.StockFetcher", _FakeStockFetcher)
    p = Portfolio(
        initial_cash=10_000.0,
        commission_rate=0.0,
        commission_min_eur=0.0,
        fee_preset="binance_like",
        enable_risk_management=False,
    )
    p.buy("SXR8.DE", price=726.28, quantity=1, timestamp="t1")
    p.buy("4GLD.DE", price=111.79, quantity=1, timestamp="t2")
    p.buy("MSFT", price=400.0, quantity=1, timestamp="t3")
    t = _trader(p)
    t.position_entry_times = {}
    t._last_scan_results = {
        "listed_funds": [
            {"symbol": "SXR8.DE", "price": 751.32},
            {"symbol": "4GLD.DE", "price": 107.48},
        ]
    }
    t.display_position_details()
    out = capsys.readouterr().out
    assert "Live RR (scan marks): SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in out
    assert "MSFT · live RR" not in out
    t._last_scan_results = {}
    t.display_position_details()
    quiet = capsys.readouterr().out
    assert "Live RR" not in quiet


def test_trader_summary_speaks_book_live_rr() -> None:
    """/health already printed live RR thin. Trader summary cannot stay silent."""
    p = Portfolio(
        initial_cash=10_000.0,
        commission_rate=0.0,
        commission_min_eur=0.0,
        fee_preset="binance_like",
        enable_risk_management=False,
    )
    p.buy("SXR8.DE", price=726.28, quantity=1, timestamp="t1")
    p.buy("4GLD.DE", price=111.79, quantity=1, timestamp="t2")
    p.buy("MSFT", price=400.0, quantity=1, timestamp="t3")
    t = _trader(p)
    t._last_scan_results = {
        "listed_funds": [
            {"symbol": "SXR8.DE", "price": 751.32},
            {"symbol": "4GLD.DE", "price": 107.48},
        ]
    }
    line = t._book_live_rr_line()
    assert line == "SXR8.DE · live RR thin · 4GLD.DE · live RR ok"
    assert "MSFT · live RR" not in line
    t._last_scan_results = {}
    assert t._book_live_rr_line() == ""


def test_scan_equity_summary_refuses_bool_live_equity() -> None:
    line = scan_equity_summary_line(
        marked=True,
        portfolio_value=9_500.0,
        cost_equity=10_000.0,
        live_equity=True,
    )
    assert "live €" not in line
    assert "€1.00" not in line
