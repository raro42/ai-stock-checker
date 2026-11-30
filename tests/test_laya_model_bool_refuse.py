"""LAYA/JEV model env must refuse boolish invent as an advisory tag."""

from __future__ import annotations

from stock_checker.laya_decision import (
    DEFAULT_LAYA_MODEL,
    coerce_laya_model,
    laya_model,
)


def test_coerce_laya_model_refuses_bool_and_junk() -> None:
    assert coerce_laya_model(True) == DEFAULT_LAYA_MODEL
    assert coerce_laya_model(False) == DEFAULT_LAYA_MODEL
    assert coerce_laya_model(1) == DEFAULT_LAYA_MODEL
    assert coerce_laya_model(0) == DEFAULT_LAYA_MODEL
    assert coerce_laya_model(None) == DEFAULT_LAYA_MODEL
    assert coerce_laya_model([]) == DEFAULT_LAYA_MODEL
    assert coerce_laya_model("true") == DEFAULT_LAYA_MODEL
    assert coerce_laya_model("True") == DEFAULT_LAYA_MODEL
    assert coerce_laya_model("1") == DEFAULT_LAYA_MODEL
    assert coerce_laya_model("yes") == DEFAULT_LAYA_MODEL
    assert coerce_laya_model("") == DEFAULT_LAYA_MODEL
    assert coerce_laya_model("systemone-v2") == "systemone-v2"
    # Non-boolish strings stay usable tags (no model allowlist — AI_MODEL peer).
    assert coerce_laya_model("custom-laya") == "custom-laya"
    assert coerce_laya_model(True, "custom-laya") == "custom-laya"


def test_laya_model_env_boolish_keeps_default(monkeypatch) -> None:
    monkeypatch.setenv("LAYA_MODEL", "true")
    monkeypatch.delenv("JEV_MODEL", raising=False)
    assert laya_model() == DEFAULT_LAYA_MODEL
    monkeypatch.setenv("LAYA_MODEL", "True")
    assert laya_model() == DEFAULT_LAYA_MODEL
    monkeypatch.setenv("LAYA_MODEL", "1")
    assert laya_model() == DEFAULT_LAYA_MODEL
    monkeypatch.delenv("LAYA_MODEL", raising=False)
    monkeypatch.setenv("JEV_MODEL", "yes")
    assert laya_model() == DEFAULT_LAYA_MODEL
    monkeypatch.setenv("LAYA_MODEL", "systemone-prod")
    assert laya_model() == "systemone-prod"
