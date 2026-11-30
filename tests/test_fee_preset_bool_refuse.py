"""Ops/env fee_preset must refuse bool/junk invent as a schedule label."""

from __future__ import annotations

from stock_checker.fees import DEFAULT_FEE_PRESET, coerce_fee_preset, rates_for_preset
from stock_checker.trader_config import normalize_config


def test_coerce_fee_preset_refuses_bool_and_junk() -> None:
    assert coerce_fee_preset(True) == DEFAULT_FEE_PRESET
    assert coerce_fee_preset(False) == DEFAULT_FEE_PRESET
    assert coerce_fee_preset(1) == DEFAULT_FEE_PRESET
    assert coerce_fee_preset(0) == DEFAULT_FEE_PRESET
    assert coerce_fee_preset(None) == DEFAULT_FEE_PRESET
    assert coerce_fee_preset([]) == DEFAULT_FEE_PRESET
    assert coerce_fee_preset("true") == DEFAULT_FEE_PRESET
    assert coerce_fee_preset("True") == DEFAULT_FEE_PRESET
    assert coerce_fee_preset("garbage") == DEFAULT_FEE_PRESET
    assert coerce_fee_preset("") == DEFAULT_FEE_PRESET
    assert coerce_fee_preset("revolut_ultra") == "revolut_ultra"
    assert coerce_fee_preset("CUSTOM") == "custom"
    assert coerce_fee_preset("junk", "revolut_plus") == "revolut_plus"


def test_rates_for_preset_refuses_bool_label() -> None:
    """True must not invent a spoken schedule while rates still fall open."""
    r, m = rates_for_preset(True)
    assert abs(r - 0.0025) < 1e-9 and abs(m - 1.0) < 1e-9
    r2, m2 = rates_for_preset("revolut_ultra")
    assert abs(r2 - 0.0012) < 1e-9 and abs(m2 - 1.0) < 1e-9


def test_normalize_fee_preset_refuses_bool_invent() -> None:
    """JSON ``fee_preset: true`` must keep prior schedule, not label ``True``."""
    base = {
        "ai_mode": "off",
        "ai_model": "gemma4:latest",
        "fee_preset": "revolut_ultra",
        "commission_rate": 0.0012,
        "commission_min_eur": 1.0,
    }
    assert normalize_config({"fee_preset": True}, base=base)[
        "fee_preset"
    ] == "revolut_ultra"
    assert normalize_config({"fee_preset": 1}, base=base)[
        "fee_preset"
    ] == "revolut_ultra"
    assert normalize_config({"fee_preset": "true"}, base=base)[
        "fee_preset"
    ] == "revolut_ultra"
    out = normalize_config({"fee_preset": "binance_like"}, base=base)
    assert out["fee_preset"] == "binance_like"
    assert abs(out["commission_rate"] - 0.001) < 1e-9


def test_env_fee_preset_boolish_keeps_default(monkeypatch) -> None:
    from stock_checker.trader_config import _env_defaults

    monkeypatch.setenv("FEE_PRESET", "true")
    assert _env_defaults()["fee_preset"] == DEFAULT_FEE_PRESET
    monkeypatch.setenv("FEE_PRESET", "True")
    assert _env_defaults()["fee_preset"] == DEFAULT_FEE_PRESET
    monkeypatch.setenv("FEE_PRESET", "garbage")
    assert _env_defaults()["fee_preset"] == DEFAULT_FEE_PRESET
    monkeypatch.setenv("FEE_PRESET", "revolut_plus")
    assert _env_defaults()["fee_preset"] == "revolut_plus"
