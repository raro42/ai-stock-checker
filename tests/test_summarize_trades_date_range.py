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


def _write_marked_book(root: Path, *, account: str = "") -> Path:
    import json

    ledger = root if not account else root / "accounts" / account
    ledger.mkdir(parents=True, exist_ok=True)
    holdings = (
        {"4GLD.DE": 1}
        if account
        else {"SXR8.DE": 1, "4GLD.DE": 1, "MSFT": 1}
    )
    avgs = (
        {"4GLD.DE": 111.79}
        if account
        else {"SXR8.DE": 726.28, "4GLD.DE": 111.79, "MSFT": 400.0}
    )
    (ledger / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": holdings,
                "avg_buy_price": avgs,
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        ),
        encoding="utf-8",
    )
    (ledger / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-12-19T12:00:00Z",
                "action": "BUY",
                "symbol": "4GLD.DE" if account else "SXR8.DE",
                "quantity": 1,
                "price": 111.79 if account else 726.28,
                "fee": 1.0,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    return ledger


def test_summarize_trades_speaks_book_live_rr(tmp_path: Path) -> None:
    """Leaderboard already printed live RR thin. Summarize cannot stay silent."""
    import json
    import os
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[1]
    data = tmp_path / "book"
    _write_marked_book(data)
    _write_marked_book(data, account="anna")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "listed_funds": [
                    {"symbol": "SXR8.DE", "price": 751.32, "score": 28.4},
                    {"symbol": "4GLD.DE", "price": 107.48, "score": 22.1},
                ],
                "stock_breakouts": [],
                "recommendations": [],
            }
        ),
        encoding="utf-8",
    )
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    marked = subprocess.run(
        [
            sys.executable,
            "scripts/summarize_trades.py",
            "--data-dir",
            str(data),
        ],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert marked.returncode == 0, marked.stderr
    assert "Live RR: SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in marked.stdout
    assert "MSFT · live RR" not in marked.stdout
    named = subprocess.run(
        [
            sys.executable,
            "scripts/summarize_trades.py",
            "--data-dir",
            str(data),
            "--account",
            "anna",
        ],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert named.returncode == 0, named.stderr
    assert "Live RR: 4GLD.DE · live RR ok" in named.stdout
    assert "SXR8.DE · live RR" not in named.stdout
    clipped = subprocess.run(
        [
            sys.executable,
            "scripts/summarize_trades.py",
            "--data-dir",
            str(data),
            "--since",
            "2026-12-30",
        ],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert clipped.returncode == 0, clipped.stderr
    assert "Live RR: SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in clipped.stdout
    (data / "archive" / "opportunities_latest.json").write_text("{}", encoding="utf-8")
    cost = subprocess.run(
        [
            sys.executable,
            "scripts/summarize_trades.py",
            "--data-dir",
            str(data),
        ],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert cost.returncode == 0, cost.stderr
    assert "Live RR:" not in cost.stdout
    assert "live RR thin" not in cost.stdout
