"""tradermonty #809: summarize_trades refuses inverted / invalid date ranges."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "summarize_trades.py"
_SPEC = spec_from_file_location("summarize_trades_under_test", _SCRIPT)
assert _SPEC and _SPEC.loader
_MOD = module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)


def test_parse_since_window_a_alias() -> None:
    from stock_checker.promote_ab import WINDOW_A_START_UTC

    assert _MOD._parse_since("window-a") == WINDOW_A_START_UTC


def test_parse_since_iso_date() -> None:
    got = _MOD._parse_since("2026-11-17")
    assert got == datetime(2026, 11, 17, tzinfo=timezone.utc)


def test_parse_since_invalid_exits_message() -> None:
    with pytest.raises(ValueError, match="invalid date"):
        _MOD._parse_since("not-a-date")
    with pytest.raises(ValueError, match="invalid date"):
        _MOD._parse_since("2026-13-40")


def test_require_ordered_range_same_day_ok() -> None:
    day = datetime(2026, 11, 17, tzinfo=timezone.utc)
    _MOD._require_ordered_range(day, day)


def test_require_ordered_range_inverted() -> None:
    start = datetime(2026, 11, 18, tzinfo=timezone.utc)
    end = datetime(2026, 11, 17, tzinfo=timezone.utc)
    with pytest.raises(ValueError, match="later than"):
        _MOD._require_ordered_range(start, end)


def test_require_ordered_range_partial_ok() -> None:
    day = datetime(2026, 11, 17, tzinfo=timezone.utc)
    _MOD._require_ordered_range(day, None)
    _MOD._require_ordered_range(None, day)
    _MOD._require_ordered_range(None, None)


def test_documented_scripts_run_without_pythonpath() -> None:
    """FRIENDS / MULTI_ACCOUNT run these as scripts; cwd is not on sys.path."""
    import os
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    for script in (
        "scripts/summarize_trades.py",
        "scripts/paper_leaderboard.py",
        "scripts/seed_trader_personalities.py",
        "scripts/reset_paper_portfolio.py",
        "scripts/run_experiment.py",
        "scripts/benchmark_buy_hold.py",
    ):
        proc = subprocess.run(
            [sys.executable, script, "--help"],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
        assert "ModuleNotFoundError" not in proc.stderr
        if script.endswith(("run_experiment.py", "benchmark_buy_hold.py")):
            # Sibling CLIs already print usage; these two used to start a run.
            # Help text may quote the metric names; a real run prints a number.
            assert "usage:" in proc.stdout.lower()
            assert not re.search(r"^val_score:\s+[0-9.-]", proc.stdout, re.M)
            assert "--- benchmark ---" not in proc.stdout
            unknown = subprocess.run(
                [sys.executable, script, "--not-a-harness-flag"],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            assert unknown.returncode != 0
            assert not re.search(r"^val_score:\s+[0-9.-]", unknown.stdout, re.M)
            assert "--- benchmark ---" not in unknown.stdout
