"""Exit path must iterate usable qty·avg lots only (book-cap peer)."""

from __future__ import annotations

from stock_checker.intelligent_trader import IntelligentTrader
from stock_checker.portfolio import Portfolio


class _FakeStockFetcher:
    def get_stock_info(self, symbol):
        return {"current_price": 110.0}


class _FakeBinance:
    def convert_symbol(self, symbol):
        return symbol.replace("-USD", "USDT")

    def get_crypto_price(self, _symbol):
        return {"current_price": 50_000.0}

    def get_technical_indicators(self, _symbol):
        return {}


def test_check_existing_skips_bool_gap_lots(monkeypatch):
    """xang1234 refuse-shadow: bool/gap keys must not enter TP/SL mark loop."""
    t = IntelligentTrader.__new__(IntelligentTrader)
    t.portfolio = Portfolio(
        initial_cash=10_000.0,
        commission_rate=0.0,
        commission_min_eur=0.0,
        fee_preset="binance_like",
        enable_risk_management=False,
    )
    t.portfolio.buy("AAPL", price=100.0, quantity=10, timestamp="t1")
    t.portfolio.holdings["JUNK"] = True
    t.portfolio.avg_buy_price["JUNK"] = 50.0
    t.portfolio.holdings["GAP"] = 5.0
    t.portfolio.avg_buy_price["GAP"] = True
    assert len(t.portfolio.holdings) == 3
    assert t.portfolio.usable_open_symbols() == ["AAPL"]

    t.max_positions = 5
    t.min_hold_time = 24 * 3600
    t.position_entry_times = {"AAPL": 1e12}  # far future → hold age 0
    t._cycle_had_stop_loss = False
    t._buy_block_until = 0.0
    seen: list[str] = []

    def _sell(symbol, *args, **kwargs):
        seen.append(str(symbol))
        return {"success": False, "reason": "test-stop"}

    t._sell_position = _sell  # type: ignore[method-assign]
    t._record_exit = lambda *_a, **_k: None  # type: ignore[method-assign]
    t._arm_post_stop_cooldown = lambda: None  # type: ignore[method-assign]
    t._refresh_paper_calm = lambda: None  # type: ignore[method-assign]
    t._post_stop_cooldown_seconds = lambda: 14400.0  # type: ignore[method-assign]

    # Local imports inside check_existing_positions — patch modules.
    import stock_checker.binance_fetcher as binance_mod
    import stock_checker.fetcher as fetcher_mod

    monkeypatch.setattr(fetcher_mod, "StockFetcher", _FakeStockFetcher)
    monkeypatch.setattr(binance_mod, "BinanceFetcher", _FakeBinance)

    t.check_existing_positions()
    assert "JUNK" not in seen
    assert "GAP" not in seen
    # AAPL mark 110 vs 100 → +10% may hit stock TP; junk must never reach sell.
    assert all(s == "AAPL" for s in seen)
