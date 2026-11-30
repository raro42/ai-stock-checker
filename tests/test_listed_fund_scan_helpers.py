"""Listed-fund sleeve helpers stay offline-friendly."""

from __future__ import annotations

from stock_checker.entry_guards import ai_entry_allows
from stock_checker.entry_slots import _is_crypto, score_sort_key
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


def test_listed_fund_score_sort_refuses_bool_gap_invent() -> None:
    """tradermonty #655 + xang1234: fund sleeve never float(score or 0).

    True→1.0 / None→0 mid-pack invent used to outrank a real flat 0 or
    displace honest ETF/metal rows in the top-2 sleeve.
    """
    rows = [
        {"symbol": "JUNK", "score": True},
        {"symbol": "GAP", "score": None},
        {"symbol": "FLAT", "score": 0.0},
        {"symbol": "GLD", "score": 28.5},
        {"symbol": "BAD", "score": False},
    ]
    ranked = sorted(rows, key=score_sort_key, reverse=True)
    assert [r["symbol"] for r in ranked[:2]] == ["GLD", "FLAT"]
    assert ranked[1]["symbol"] == "FLAT"
    # Bare float(or 0) invents True→1 ahead of honest flat 0.
    invent = sorted(rows, key=lambda r: float(r.get("score") or 0.0), reverse=True)
    assert invent[1]["symbol"] == "JUNK"
    invent_syms = [r["symbol"] for r in invent]
    assert invent_syms.index("JUNK") < invent_syms.index("FLAT")
