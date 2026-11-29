"""Listed-fund sleeve helpers stay offline-friendly."""

from __future__ import annotations

from stock_checker.entry_guards import ai_entry_allows
from stock_checker.entry_slots import _is_crypto
from stock_checker.listed_funds import LISTED_FUND_SEED, is_listed_fund


def test_metals_and_etfs_seeded() -> None:
    assert is_listed_fund("GLD")
    assert is_listed_fund("4GLD.DE")
    assert is_listed_fund("SPY")
    assert "bond" not in " ".join(
        str(v.get("sector")) for v in LISTED_FUND_SEED.values()
    ).lower()


def test_fund_strategy_not_breakout_ai_buy() -> None:
    ok, why = ai_entry_allows("HOLD", "MEDIUM", strategy="fund")
    assert ok is True
    assert why == "AI ok"


def test_fund_asset_not_crypto_slot() -> None:
    assert _is_crypto({"symbol": "GLD", "asset_class": "metal"}) is False
    assert _is_crypto({"symbol": "VWCE.DE", "asset_class": "etf"}) is False
