"""tradermonty #927 + xang1234/portfolio AI: entry/exit unix-ts load honesty."""

from __future__ import annotations

import json
from pathlib import Path

from stock_checker.persistence import DataPersistence, _load_unix_ts_map


def test_load_unix_ts_map_missing(tmp_path: Path) -> None:
    assert _load_unix_ts_map(tmp_path / "missing.json") == {}


def test_load_unix_ts_map_keeps_valid(tmp_path: Path) -> None:
    path = tmp_path / "entry_times.json"
    path.write_text(json.dumps({"AAPL": 1_700_000_000.0, "VWCE.DE": 1_700_000_100}), encoding="utf-8")
    assert _load_unix_ts_map(path) == {
        "AAPL": 1_700_000_000.0,
        "VWCE.DE": 1_700_000_100.0,
    }


def test_load_unix_ts_map_refuses_bool_and_gap(tmp_path: Path) -> None:
    """True→1.0 (~1970) must not invent past-min-hold / cleared cooldown."""
    path = tmp_path / "entry_times.json"
    path.write_text(
        json.dumps(
            {
                "GOOD": 1_700_000_000.0,
                "BOOL": True,
                "NEG": -1,
                "ZERO": 0,
                "NAN": float("nan"),
                "STR": "nope",
                "": 1_700_000_000.0,
            }
        ),
        encoding="utf-8",
    )
    assert _load_unix_ts_map(path) == {"GOOD": 1_700_000_000.0}


def test_load_unix_ts_map_refuses_wrong_container(tmp_path: Path) -> None:
    """List/null must not look like a calm empty hold/cooldown map."""
    path = tmp_path / "entry_times.json"
    path.write_text("[]", encoding="utf-8")
    assert _load_unix_ts_map(path) == {}
    path.write_text("null", encoding="utf-8")
    assert _load_unix_ts_map(path) == {}
    path.write_text("{not-json", encoding="utf-8")
    assert _load_unix_ts_map(path) == {}


def test_persistence_entry_and_exit_share_loader(tmp_path: Path) -> None:
    p = DataPersistence(str(tmp_path))
    (tmp_path / "entry_times.json").write_text(
        json.dumps(["AAPL", 1]), encoding="utf-8"
    )
    (tmp_path / "exit_times.json").write_text(
        json.dumps({"MSFT": True, "OK": 1_700_000_050.0}), encoding="utf-8"
    )
    assert p.load_entry_times() == {}
    assert p.load_exit_times() == {"OK": 1_700_000_050.0}
