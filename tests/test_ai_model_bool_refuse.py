"""Ops/env AI_MODEL must refuse bool/boolish invent as a model tag."""

from __future__ import annotations

from stock_checker.trader_config import (
    DEFAULT_AI_MODEL,
    _coerce_ai_model,
    normalize_config,
)


def test_coerce_ai_model_refuses_bool_and_boolish() -> None:
    assert _coerce_ai_model(True) == DEFAULT_AI_MODEL
    assert _coerce_ai_model(False) == DEFAULT_AI_MODEL
    assert _coerce_ai_model(1) == DEFAULT_AI_MODEL
    assert _coerce_ai_model(0) == DEFAULT_AI_MODEL
    assert _coerce_ai_model(None) == DEFAULT_AI_MODEL
    assert _coerce_ai_model([]) == DEFAULT_AI_MODEL
    assert _coerce_ai_model("true") == DEFAULT_AI_MODEL
    assert _coerce_ai_model("True") == DEFAULT_AI_MODEL
    assert _coerce_ai_model("1") == DEFAULT_AI_MODEL
    assert _coerce_ai_model("yes") == DEFAULT_AI_MODEL
    assert _coerce_ai_model("") == DEFAULT_AI_MODEL
    assert _coerce_ai_model("qwen2.5-coder:latest") == DEFAULT_AI_MODEL
    assert _coerce_ai_model("gemma4:latest") == "gemma4:latest"
    assert _coerce_ai_model("qwen3.5:9b", "gemma4:latest") == "qwen3.5:9b"


def test_normalize_ai_model_refuses_bool_invent() -> None:
    """JSON ``ai_model: true`` must not become model tag ``True``."""
    base = {
        "ai_mode": "off",
        "ai_model": "gemma4:latest",
        "fee_preset": "revolut_standard",
        "commission_rate": 0.0025,
        "commission_min_eur": 1.0,
    }
    assert normalize_config({"ai_model": True}, base=base)["ai_model"] == (
        "gemma4:latest"
    )
    assert normalize_config({"ai_model": 1}, base=base)["ai_model"] == (
        "gemma4:latest"
    )
    assert normalize_config({"ai_model": "true"}, base=base)["ai_model"] == (
        "gemma4:latest"
    )
    assert normalize_config({"ai_model": "qwen3.5:9b"}, base=base)[
        "ai_model"
    ] == "qwen3.5:9b"


def test_env_ai_model_boolish_keeps_default(monkeypatch) -> None:
    from stock_checker.trader_config import _env_defaults

    monkeypatch.setenv("AI_MODEL", "true")
    assert _env_defaults()["ai_model"] == DEFAULT_AI_MODEL
    monkeypatch.setenv("AI_MODEL", "True")
    assert _env_defaults()["ai_model"] == DEFAULT_AI_MODEL
    monkeypatch.setenv("AI_MODEL", "1")
    assert _env_defaults()["ai_model"] == DEFAULT_AI_MODEL
    monkeypatch.setenv("AI_MODEL", "qwen3.5:9b")
    assert _env_defaults()["ai_model"] == "qwen3.5:9b"
