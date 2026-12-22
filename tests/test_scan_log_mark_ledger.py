"""Scan-log mark coverage + ledger health follow that day's book."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from openbb_backend.desk import (
    build_ledger_health,
    build_mark_coverage,
    build_scan_log_ledger_health,
    build_scan_log_mark_coverage,
)
from stock_checker.risk_halts import trades_parse_health_as_of

NOW = datetime(2026, 12, 21, 15, 0, tzinfo=timezone.utc)


def _write_dec16_book(root: Path) -> None:
    """16 Dec 23:46 book was 5 names; later sells + ETH fill shrink today's book."""
    rows = [
        {
            "type": "BUY",
            "timestamp": "2026-11-30 14:34:21",
            "symbol": "VWCE.DE",
            "quantity": 54.57,
            "price": 120.0,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-07 14:34:21",
            "symbol": "SPY",
            "quantity": 11.48,
            "price": 723.6,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-10 16:29:46",
            "symbol": "4GLD.DE",
            "quantity": 60.5,
            "price": 111.79,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-12 10:00:00",
            "symbol": "SXR8.DE",
            "quantity": 20.0,
            "price": 500.0,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-16 21:37:09",
            "symbol": "BTC-USD",
            "quantity": 0.15,
            "price": 44028.73,
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-19 01:08:18",
            "symbol": "BTC-USD",
            "quantity": 0.15,
            "price": 45000.0,
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-19 12:00:00",
            "symbol": "SXR8.DE",
            "quantity": 20.0,
            "price": 510.0,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-19 01:15:20",
            "symbol": "ETH-USD",
            "quantity": 4.39,
            "price": 1546.25,
        },
    ]
    (root / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )


def _archive_marks() -> dict:
    # listed_funds + crypto survive sleeve clean (ETFs leave breakouts).
    return {
        "listed_funds": [
            {"symbol": "VWCE.DE", "price": 125.0},
            {"symbol": "4GLD.DE", "price": 112.0},
            {"symbol": "SPY", "price": 730.0},
            {"symbol": "SXR8.DE", "price": 505.0},
        ],
        "crypto_leaders": [{"symbol": "BTC-USD", "price": 44100.0}],
    }


def test_trades_parse_health_as_of_ignores_later_bad_lines(tmp_path: Path) -> None:
    rows = [
        json.dumps(
            {
                "type": "BUY",
                "timestamp": "2026-12-16 21:37:09",
                "symbol": "BTC-USD",
                "quantity": 0.1,
                "price": 1.0,
            }
        ),
        "not-json",
        json.dumps(
            {
                "type": "BUY",
                "timestamp": "2026-12-19 01:15:20",
                "symbol": "ETH-USD",
                "quantity": 1.0,
                "price": 1.0,
            }
        ),
    ]
    (tmp_path / "trades.jsonl").write_text("\n".join(rows) + "\n", encoding="utf-8")
    # Bad line sits after the 16 Dec fill — later damage must not thin Friday.
    as_of = datetime(2026, 12, 16, 23, 46, tzinfo=timezone.utc).timestamp()
    got = trades_parse_health_as_of(tmp_path, as_of)
    assert got["state"] == "ok"
    assert got["good"] == 1
    assert got["bad"] == 0


def test_trades_parse_health_as_of_keeps_bad_before_last_as_of_fill(
    tmp_path: Path,
) -> None:
    rows = [
        json.dumps(
            {
                "type": "BUY",
                "timestamp": "2026-12-16 10:00:00",
                "symbol": "SPY",
                "quantity": 1.0,
                "price": 1.0,
            }
        ),
        "not-json",
        json.dumps(
            {
                "type": "BUY",
                "timestamp": "2026-12-16 21:00:00",
                "symbol": "BTC-USD",
                "quantity": 0.1,
                "price": 1.0,
            }
        ),
    ]
    (tmp_path / "trades.jsonl").write_text("\n".join(rows) + "\n", encoding="utf-8")
    as_of = datetime(2026, 12, 16, 23, 46, tzinfo=timezone.utc).timestamp()
    got = trades_parse_health_as_of(tmp_path, as_of)
    assert got["state"] == "thin"
    assert got["good"] == 2
    assert got["bad"] == 1


def test_scan_log_mark_coverage_uses_that_scan_book_not_live(
    tmp_path: Path,
) -> None:
    _write_dec16_book(tmp_path)
    live = build_mark_coverage(
        [{"marked": True}, {"marked": True}, {"marked": True}]
    )
    assert live["bit"] == "price coverage ok · 3/3"
    day = build_scan_log_mark_coverage(
        tmp_path,
        "2026-12-16",
        json_doc=_archive_marks(),
        scan_time="2026-12-16T23:46:39Z",
        live_coverage=live,
        now=NOW,
    )
    assert day["ready"] is True
    assert day["open"] == 5
    assert day["marked"] == 5
    assert "5/5" in str(day.get("bit") or "")
    assert "3/3" not in str(day.get("bit") or "")


def test_scan_log_mark_coverage_keeps_live_on_today(tmp_path: Path) -> None:
    live = {
        "ready": True,
        "tone": "ok",
        "severity": "ok",
        "bit": "price coverage ok · 3/3",
        "bit_core": "price coverage ok · 3/3",
        "line": "price coverage ok · 3/3",
        "marked": 3,
        "open": 3,
    }
    got = build_scan_log_mark_coverage(
        tmp_path,
        "2026-12-21",
        scan_time="2026-12-21T15:45:51Z",
        live_coverage=live,
        now=NOW,
    )
    assert got["bit"] == live["bit"]


def test_scan_log_mark_coverage_missing_clock_does_not_invent_live(
    tmp_path: Path,
) -> None:
    live = build_mark_coverage([{"marked": True}, {"marked": True}])
    got = build_scan_log_mark_coverage(
        tmp_path,
        "2026-12-16",
        scan_time=None,
        body="no generated stamp",
        live_coverage=live,
        now=NOW,
    )
    assert got["ready"] is True
    assert "missing" in str(got.get("bit") or "")
    assert "2/2" not in str(got.get("bit") or "")


def test_scan_log_ledger_health_uses_that_scan_fills_not_live_thin(
    tmp_path: Path,
) -> None:
    _write_dec16_book(tmp_path)
    # Later damage after Dec 16 fills — live strip warns thin.
    with (tmp_path / "trades.jsonl").open("a", encoding="utf-8") as fh:
        fh.write("not-json-later\n")
    (tmp_path / "portfolio.json").write_text("{}", encoding="utf-8")
    live = build_ledger_health(tmp_path)
    assert live["severity"] == "thin"
    assert live["bad_lines"] >= 1
    day = build_scan_log_ledger_health(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T23:46:39Z",
        live_health=live,
        now=NOW,
    )
    assert day["ready"] is True
    assert day["severity"] == "ok"
    assert day["line"] == "ledger ok"
    assert day["bad_lines"] == 0
    assert "thin" not in str(day.get("line") or "")


def test_scan_log_ledger_health_keeps_live_on_today(tmp_path: Path) -> None:
    live = {
        "ready": True,
        "tone": "warn",
        "severity": "thin",
        "bit": "ledger thin · 1 bad line",
        "line": "ledger thin · 1 bad line",
        "lean": "",
        "lean_warn": False,
        "bad_lines": 1,
        "good_lines": 8,
    }
    got = build_scan_log_ledger_health(
        tmp_path,
        "2026-12-21",
        scan_time="2026-12-21T15:45:51Z",
        live_health=live,
        now=NOW,
    )
    assert got["line"] == live["line"]
    assert got["severity"] == "thin"


def test_scan_log_ledger_health_missing_clock_does_not_invent_live(
    tmp_path: Path,
) -> None:
    live = {
        "ready": True,
        "tone": "warn",
        "severity": "thin",
        "bit": "ledger thin · 3 bad lines",
        "line": "ledger thin · 3 bad lines",
        "lean": "",
        "lean_warn": False,
        "bad_lines": 3,
        "good_lines": 10,
    }
    got = build_scan_log_ledger_health(
        tmp_path,
        "2026-12-16",
        scan_time=None,
        body="no generated stamp",
        live_health=live,
        now=NOW,
    )
    assert got["ready"] is True
    assert "missing" in str(got.get("line") or "")
    assert "thin" not in str(got.get("line") or "")
    assert "3 bad" not in str(got.get("line") or "")
