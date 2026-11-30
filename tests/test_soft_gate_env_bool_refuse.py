"""Soft-gate / advisory env toggles must refuse junk invent-on."""

from __future__ import annotations

from stock_checker.ai_multi_role import multi_role_enabled
from stock_checker.env_bool import as_bool, env_bool
from stock_checker.laya_decision import _env_truthy
from stock_checker.market_regime import regime_gate_enabled
from stock_checker.relative_strength import rs_gate_enabled
from stock_checker.scan_breadth_gate import breadth_gate_enabled


def test_as_bool_token_allowlist() -> None:
    assert as_bool(True, False) is True
    assert as_bool("yes", False) is True
    assert as_bool(0, True) is False
    assert as_bool("garbage", False) is False
    assert as_bool("garbage", True) is True
    assert as_bool("maybe", True) is True
    assert as_bool(2, False) is False
    assert as_bool([], True) is True


def test_soft_gates_junk_keeps_default_on(monkeypatch) -> None:
    """REGIME/RS/BREADTH/MULTI garbage must not invent a flip."""
    for key in ("REGIME_GATE", "RS_GATE", "BREADTH_GATE", "AI_MULTI_ROLE"):
        monkeypatch.setenv(key, "garbage")
    assert regime_gate_enabled() is True
    assert rs_gate_enabled() is True
    assert breadth_gate_enabled() is True
    assert multi_role_enabled() is True

    monkeypatch.setenv("REGIME_GATE", "off")
    monkeypatch.setenv("RS_GATE", "0")
    monkeypatch.setenv("BREADTH_GATE", "false")
    monkeypatch.setenv("AI_MULTI_ROLE", "no")
    assert regime_gate_enabled() is False
    assert rs_gate_enabled() is False
    assert breadth_gate_enabled() is False
    assert multi_role_enabled() is False


def test_laya_advisory_junk_keeps_default_off(monkeypatch) -> None:
    """LAYA_ADVISORY=garbage must not invent advisory-on."""
    monkeypatch.setenv("LAYA_ADVISORY", "garbage")
    assert _env_truthy("LAYA_ADVISORY", default=False) is False
    monkeypatch.setenv("LAYA_ADVISORY", "yes")
    assert _env_truthy("LAYA_ADVISORY", default=False) is True


def test_env_bool_missing_uses_default(monkeypatch) -> None:
    monkeypatch.delenv("ASC_TEST_ENV_BOOL", raising=False)
    assert env_bool("ASC_TEST_ENV_BOOL", True) is True
    assert env_bool("ASC_TEST_ENV_BOOL", False) is False
