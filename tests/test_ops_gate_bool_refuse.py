"""Ops/env gate toggles must refuse junk inventing on (incl. promote)."""

from __future__ import annotations

from pathlib import Path

from stock_checker.intelligent_trader import IntelligentTrader
from stock_checker.promoted_strategy import promote_enabled_from_env
from stock_checker.trader_config import _as_bool, normalize_config


def test_as_bool_refuses_junk_invent_on() -> None:
    """xang1234 refuse-shadow: garbage / containers keep default."""
    assert _as_bool(True, False) is True
    assert _as_bool(False, True) is False
    assert _as_bool("yes", False) is True
    assert _as_bool("on", False) is True
    assert _as_bool("1", False) is True
    assert _as_bool(1, False) is True
    assert _as_bool(0, True) is False
    assert _as_bool("off", True) is False
    assert _as_bool("false", True) is False
    assert _as_bool("garbage", False) is False
    assert _as_bool("garbage", True) is True
    assert _as_bool("maybe", False) is False
    assert _as_bool([], False) is False
    assert _as_bool({}, True) is True
    assert _as_bool(2, False) is False
    assert _as_bool(0.5, True) is True
    assert _as_bool(None, True) is True


def test_normalize_gate_junk_keeps_base() -> None:
    """Damaged JSON toggles must not invent regime/RS/breadth/multi/promote on."""
    base = {
        "ai_mode": "off",
        "ai_model": "gemma4:latest",
        "ai_multi_role": True,
        "regime_gate": True,
        "rs_gate": True,
        "breadth_gate": True,
        "fee_preset": "revolut_standard",
        "max_positions": 5,
        "min_hold_hours": 24.0,
        "promote_experiment_strategy": False,
    }
    out = normalize_config(
        {
            "ai_multi_role": "garbage",
            "regime_gate": "maybe",
            "rs_gate": [],
            "breadth_gate": 2,
            "promote_experiment_strategy": "please",
        },
        base=base,
    )
    assert out["ai_multi_role"] is True
    assert out["regime_gate"] is True
    assert out["rs_gate"] is True
    assert out["breadth_gate"] is True
    assert out["promote_experiment_strategy"] is False

    out_off = normalize_config(
        {
            "regime_gate": "off",
            "promote_experiment_strategy": "yes",
        },
        base=base,
    )
    assert out_off["regime_gate"] is False
    assert out_off["promote_experiment_strategy"] is True


def test_promote_enabled_from_env_refuses_junk(monkeypatch) -> None:
    """PROMOTE_EXPERIMENT_STRATEGY=garbage must not invent promote-on (A3)."""
    monkeypatch.delenv("PROMOTE_EXPERIMENT_STRATEGY", raising=False)
    assert promote_enabled_from_env(False) is False

    monkeypatch.setenv("PROMOTE_EXPERIMENT_STRATEGY", "garbage")
    assert promote_enabled_from_env(False) is False

    monkeypatch.setenv("PROMOTE_EXPERIMENT_STRATEGY", "1")
    assert promote_enabled_from_env(False) is True

    monkeypatch.setenv("PROMOTE_EXPERIMENT_STRATEGY", "false")
    assert promote_enabled_from_env(True) is False


def _bare_trader(tmp_path: Path) -> IntelligentTrader:
    t = IntelligentTrader.__new__(IntelligentTrader)
    t.max_positions = 5
    t.min_hold_time = 24 * 3600
    t.promote_experiment_strategy = False
    t.ai_mode = "off"
    t.ai_model = "gemma4:latest"
    t._regime_enabled = True
    t._rs_enabled = True
    t._breadth_enabled = True
    t._rs_lookback = 63
    t.ai_recommender = None

    class _Portfolio:
        commission_rate = 0.0025
        commission_min_eur = 1.0
        fee_preset = "revolut_standard"

        def apply_fee_preset(self, *_a, **_k):  # noqa: ANN001
            return None

    class _Pers:
        data_dir = tmp_path

    t.portfolio = _Portfolio()
    t.persistence = _Pers()
    t._refresh_paper_calm = lambda: None  # type: ignore[method-assign]
    return t


def test_hot_reload_gate_junk_keeps_prior(tmp_path: Path, monkeypatch) -> None:
    """Hot-reload junk toggles keep prior soft gates / promote off."""
    t = _bare_trader(tmp_path)
    t._regime_enabled = False
    t.promote_experiment_strategy = False
    monkeypatch.setattr(
        "stock_checker.trader_config.load_trader_config",
        lambda _d: {
            "ai_mode": "off",
            "ai_model": "gemma4:latest",
            "ai_multi_role": "garbage",
            "regime_gate": "maybe",
            "rs_gate": [],
            "breadth_gate": 2,
            "fee_preset": "revolut_standard",
            "commission_rate": 0.0025,
            "commission_min_eur": 1.0,
            "max_positions": 5,
            "min_hold_hours": 24,
            "promote_experiment_strategy": "please",
        },
    )
    t.apply_runtime_config()
    assert t._regime_enabled is False  # prior kept
    assert t._rs_enabled is True
    assert t._breadth_enabled is True
    assert t.promote_experiment_strategy is False
