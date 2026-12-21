"""Scan-log advisory clash uses that day's scan clock (display only)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from openbb_backend.desk import (
    apply_scan_log_advisory_scan_clock,
    build_ai_debate_glance,
    build_improve_tick_glance,
    build_soft_allow_glance,
    scan_log_archive_scan_stamp,
)


NOW = datetime(2026, 12, 21, 10, 30, tzinfo=timezone.utc)
FRIDAY = "2026-12-18T23:49:10Z"
LIVE_SCAN = "2026-12-21T10:26:00Z"


def _seed_debate(root: Path) -> None:
    events = [
        {
            "at": "2026-12-21T10:28:00Z",
            "symbol": f"T{i:02d}",
            "action": "BUY" if i % 2 == 0 else "HOLD",
            "parse_mode": "json",
        }
        for i in range(22)
    ]
    events.append(
        {
            "at": "2026-12-21T10:28:00Z",
            "symbol": "ETH-USD",
            "action": "HOLD",
            "parse_mode": "unavailable",
        }
    )
    (root / "ai_validate_memory.json").write_text(
        json.dumps({"events": events}),
        encoding="utf-8",
    )


def test_scan_log_archive_scan_stamp_prefers_json_then_body() -> None:
    assert scan_log_archive_scan_stamp(scan_time=FRIDAY) == "2026-12-18T23:49:10Z"
    assert (
        scan_log_archive_scan_stamp(
            scan_time=True, body="Generated: 2026-12-18T23:49:10Z\n"
        )
        == "2026-12-18T23:49:10Z"
    )
    assert scan_log_archive_scan_stamp(scan_time=True, body="no clock") == ""


def test_scan_log_debate_clash_uses_friday_clock_not_live_scan(
    tmp_path: Path,
) -> None:
    _seed_debate(tmp_path)
    live = build_ai_debate_glance(
        tmp_path, now=NOW, scan_time=LIVE_SCAN, scan_interval_sec=900
    )
    snap = {
        "runtime": {"scan_interval_min": 15},
        "soft_allows": [],
        "ai_debate_glance": live,
    }
    apply_scan_log_advisory_scan_clock(
        snap, tmp_path, scan_time=FRIDAY, now=NOW
    )
    day = snap["ai_debate_glance"]
    assert live.get("ready")
    assert "scan stale" not in str(live.get("line") or "")
    assert "scan stale" in str(day.get("line") or "")


def test_scan_log_missing_clock_does_not_invent_live_scan(
    tmp_path: Path,
) -> None:
    _seed_debate(tmp_path)
    live = build_ai_debate_glance(
        tmp_path, now=NOW, scan_time=LIVE_SCAN, scan_interval_sec=900
    )
    snap = {
        "runtime": {"scan_interval_min": 15},
        "soft_allows": [],
        "ai_debate_glance": live,
    }
    apply_scan_log_advisory_scan_clock(
        snap, tmp_path, scan_time=True, body="no clock", now=NOW
    )
    day = snap["ai_debate_glance"]
    assert "scan fresh" not in str(day.get("line") or "")
    assert "scan stale" not in str(day.get("line") or "")
    assert "scan aging" not in str(day.get("line") or "")


def test_scan_log_improve_and_soft_allow_clash_use_friday_clock(
    tmp_path: Path,
) -> None:
    (tmp_path / "run_cursor_improve.log").write_text(
        "2026-12-21T10:28Z cursor improve end rc=0\n",
        encoding="utf-8",
    )
    soft_rows = [
        {
            "at": "2026-12-21T10:28:00Z",
            "gate": "rs",
            "reason": "RS unknown — allow",
            "symbol": "ANT",
        }
    ]
    live_improve = build_improve_tick_glance(
        tmp_path, now=NOW, scan_time=LIVE_SCAN, scan_interval_sec=900
    )
    live_soft = build_soft_allow_glance(
        soft_rows, now=NOW, scan_time=LIVE_SCAN, scan_interval_sec=900
    )
    snap = {
        "runtime": {"scan_interval_min": 15},
        "soft_allows": soft_rows,
        "improve_tick_glance": live_improve,
        "soft_allow_glance": live_soft,
    }
    apply_scan_log_advisory_scan_clock(
        snap, tmp_path, scan_time=FRIDAY, now=NOW
    )
    assert "scan stale" not in str(live_improve.get("line") or "")
    assert "scan stale" in str(snap["improve_tick_glance"].get("line") or "")
    live_soft_line = str(live_soft.get("line") or "") + str(
        live_soft.get("scan_vs_soft_allow_clash") or ""
    )
    day_soft = snap["soft_allow_glance"]
    day_soft_line = str(day_soft.get("line") or "") + str(
        day_soft.get("scan_vs_soft_allow_clash") or ""
    )
    assert "scan stale" not in live_soft_line
    assert "scan stale" in day_soft_line or "scan stale" in str(
        day_soft.get("lean") or ""
    )


def test_scan_log_page_debate_clash_follows_day_clock(
    tmp_path: Path, monkeypatch
) -> None:
    from starlette.testclient import TestClient

    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    events = [
        {
            "at": now,
            "symbol": f"T{i:02d}",
            "action": "BUY" if i % 2 == 0 else "HOLD",
            "parse_mode": "json",
        }
        for i in range(22)
    ]
    events.append(
        {
            "at": now,
            "symbol": "ETH-USD",
            "action": "HOLD",
            "parse_mode": "unavailable",
        }
    )
    (tmp_path / "ai_validate_memory.json").write_text(
        json.dumps({"events": events}),
        encoding="utf-8",
    )
    (tmp_path / "opportunities_latest.json").write_text(
        json.dumps({"scan_time": now, "recommendations": []}),
        encoding="utf-8",
    )
    arch = tmp_path / "archive"
    arch.mkdir()
    (arch / "opportunities_20261218_234910.txt").write_text(
        "PAPER SCAN OPPORTUNITY LIST\n"
        "Generated: 2026-12-18T23:49:10Z\n"
        "Session: US closed · Xetra closed · crypto live\n"
        "SUMMARY:\n",
        encoding="utf-8",
    )
    (arch / "opportunities_20261218_234910.json").write_text(
        json.dumps({"scan_time": FRIDAY, "recommendations": []}),
        encoding="utf-8",
    )
    import openbb_backend.main as backend

    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    page = TestClient(backend.app).get("/desk/scan-log/2026-12-18")
    assert page.status_code == 200
    debate = page.text.split('id="scanlog-ai-debate-h"', 1)[1].split(
        "</section>", 1
    )[0]
    assert "scan stale" in debate
    assert "this day's scan clock" in page.text
