"""Offline tests for Mode B personality paths + seed."""

from __future__ import annotations

import json
from pathlib import Path

from stock_checker.trader_personalities import (
    PERSONALITY_IDS,
    load_shared_scan_results,
    personality_config,
    resolve_trader_paths,
    seed_personality_ledgers,
)


def test_personality_config_momentum_loose() -> None:
    cfg = personality_config("momentum")
    assert cfg["regime_gate"] is False
    assert cfg["ai_multi_role"] is False
    assert cfg["rs_gate"] is False


def test_personality_config_defensive_strict() -> None:
    cfg = personality_config("defensive")
    assert cfg["regime_gate"] is True
    assert cfg["ai_multi_role"] is True
    assert cfg["breadth_gate"] is True


def test_resolve_paths_control_root(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("ASC_ACCOUNT", raising=False)
    monkeypatch.delenv("ASC_FOLLOW_SCAN", raising=False)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    paths = resolve_trader_paths()
    assert paths.account_id == ""
    assert paths.personality == "control"
    assert paths.ledger_dir == tmp_path
    assert paths.follow_scan is False


def test_resolve_paths_follower(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ASC_ACCOUNT", "momentum")
    monkeypatch.setenv("ASC_SHARED_DATA", str(tmp_path))
    monkeypatch.setenv("ASC_FOLLOW_SCAN", "1")
    paths = resolve_trader_paths()
    assert paths.account_id == "momentum"
    assert paths.follow_scan is True
    assert paths.ledger_dir == tmp_path / "accounts" / "momentum"
    assert paths.shared_dir == tmp_path


def test_seed_and_load_shared_scan(tmp_path: Path) -> None:
    created = seed_personality_ledgers(tmp_path, capital=50_000.0)
    assert len(created) == len(PERSONALITY_IDS)
    mom = tmp_path / "accounts" / "momentum"
    assert (mom / "portfolio.json").is_file()
    cfg = json.loads((mom / "trader_config.json").read_text(encoding="utf-8"))
    assert cfg.get("ai_multi_role") is False

    archive = tmp_path / "archive"
    archive.mkdir()
    (archive / "opportunities_latest.json").write_text(
        json.dumps({"recommendations": [{"symbol": "BTC-USD"}]}),
        encoding="utf-8",
    )
    doc = load_shared_scan_results(tmp_path)
    assert doc is not None
    assert doc["recommendations"][0]["symbol"] == "BTC-USD"
