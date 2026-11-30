"""Ops hot-reload book limits must refuse bool invent on cfg/attr fallback."""

from __future__ import annotations

from pathlib import Path

from stock_checker.intelligent_trader import (
    IntelligentTrader,
    _DEFAULT_MAX_POSITIONS,
    _DEFAULT_MIN_HOLD_SECONDS,
)


def _bare_trader(tmp_path: Path) -> IntelligentTrader:
    t = IntelligentTrader.__new__(IntelligentTrader)
    t.max_positions = _DEFAULT_MAX_POSITIONS
    t.min_hold_time = _DEFAULT_MIN_HOLD_SECONDS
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


def _cfg(**overrides: object) -> dict:
    base: dict = {
        "ai_mode": "off",
        "ai_model": "gemma4:latest",
        "ai_multi_role": True,
        "regime_gate": True,
        "rs_gate": True,
        "breadth_gate": True,
        "fee_preset": "revolut_standard",
        "commission_rate": 0.0025,
        "commission_min_eur": 1.0,
        "max_positions": 5,
        "min_hold_hours": 24,
        "promote_experiment_strategy": False,
    }
    base.update(overrides)
    return base


def test_hot_reload_bool_cfg_keeps_defaults(tmp_path: Path, monkeypatch) -> None:
    """xang1234 refuse-shadow: True cfg must not invent 1-slot / 4h floor."""
    t = _bare_trader(tmp_path)
    monkeypatch.setattr(
        "stock_checker.trader_config.load_trader_config",
        lambda _d: _cfg(max_positions=True, min_hold_hours=True),
    )
    t.apply_runtime_config()
    assert t.max_positions == _DEFAULT_MAX_POSITIONS
    assert t.min_hold_time == _DEFAULT_MIN_HOLD_SECONDS


def test_hot_reload_bool_attr_fallback_keeps_defaults(
    tmp_path: Path, monkeypatch
) -> None:
    """Corrupted attrs + bad cfg must not invent ``max(1, True)→1`` / 4h hold."""
    t = _bare_trader(tmp_path)
    t.max_positions = True  # type: ignore[assignment]
    t.min_hold_time = True  # type: ignore[assignment]
    monkeypatch.setattr(
        "stock_checker.trader_config.load_trader_config",
        lambda _d: _cfg(max_positions=None, min_hold_hours="bad"),
    )
    t.apply_runtime_config()
    assert t.max_positions == _DEFAULT_MAX_POSITIONS
    assert t.min_hold_time == _DEFAULT_MIN_HOLD_SECONDS


def test_hot_reload_heals_bool_attrs_when_cfg_matches_defaults(
    tmp_path: Path, monkeypatch
) -> None:
    """Quiet cfg still overwrites corrupted attrs (no silent True→1 left behind)."""
    t = _bare_trader(tmp_path)
    t.max_positions = True  # type: ignore[assignment]
    t.min_hold_time = False  # type: ignore[assignment]
    monkeypatch.setattr(
        "stock_checker.trader_config.load_trader_config",
        lambda _d: _cfg(max_positions=5, min_hold_hours=24),
    )
    t.apply_runtime_config()
    assert t.max_positions == 5
    assert t.min_hold_time == 24 * 3600


def test_hot_reload_applies_readable_book_limits(
    tmp_path: Path, monkeypatch
) -> None:
    """Readable Ops knobs still hot-reload (3 slots · 48h)."""
    t = _bare_trader(tmp_path)
    monkeypatch.setattr(
        "stock_checker.trader_config.load_trader_config",
        lambda _d: _cfg(max_positions=3, min_hold_hours=48),
    )
    t.apply_runtime_config()
    assert t.max_positions == 3
    assert t.min_hold_time == 48 * 3600
