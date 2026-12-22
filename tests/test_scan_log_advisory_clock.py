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
    assert "debate stamp missing" in debate
    assert "3m ago" not in debate
    assert "live debate ring" in page.text


def test_scan_log_page_improve_uses_that_day_tick(
    tmp_path: Path, monkeypatch
) -> None:
    from starlette.testclient import TestClient

    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    (tmp_path / "run_cursor_improve.log").write_text(
        "2026-12-16T23:38Z cursor improve start model=auto\n"
        "2026-12-16T23:40Z cursor improve end rc=0\n"
        f"{now} cursor improve start model=auto\n",
        encoding="utf-8",
    )
    (tmp_path / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "recommendations": [],
            }
        ),
        encoding="utf-8",
    )
    arch = tmp_path / "archive"
    arch.mkdir()
    (arch / "opportunities_20261216_234639.txt").write_text(
        "PAPER SCAN OPPORTUNITY LIST\n"
        "Generated: 2026-12-16T23:46:39Z\n"
        "Session: US closed · Xetra closed · crypto live\n"
        "SUMMARY:\n",
        encoding="utf-8",
    )
    (arch / "opportunities_20261216_234639.json").write_text(
        json.dumps(
            {"scan_time": "2026-12-16T23:46:39Z", "recommendations": []}
        ),
        encoding="utf-8",
    )
    import openbb_backend.main as backend

    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    page = TestClient(backend.app).get("/desk/scan-log/2026-12-16")
    assert page.status_code == 200
    improve = page.text.split('id="scan_log-improve-tick-h"', 1)[1].split(
        "</section>", 1
    )[0]
    assert "ok" in improve
    assert "just now" not in improve
    assert "start only" not in improve
    assert "older logs do not inherit today" in page.text
    assert "just-now strip" in page.text


def _write_debate_ring(root: Path, events: list[dict]) -> None:
    (root / "ai_validate_memory.json").write_text(
        json.dumps({"events": events}),
        encoding="utf-8",
    )


def _write_laya_ring(root: Path, events: list[dict]) -> None:
    (root / "laya_decisions.json").write_text(
        json.dumps({"events": events}),
        encoding="utf-8",
    )


def test_scan_log_debate_uses_that_scan_ring_not_live_fresh(
    tmp_path: Path,
) -> None:
    from openbb_backend.desk import build_scan_log_ai_debate_glance

    _write_debate_ring(
        tmp_path,
        [
            {
                "at": "2026-12-16T23:40:00Z",
                "symbol": "BTC-USD",
                "action": "HOLD",
                "parse_mode": "json",
            },
            {
                "at": "2026-12-22T10:07:00Z",
                "symbol": "SPY",
                "action": "BUY",
                "parse_mode": "json",
            },
        ],
    )
    live_now = datetime(2026, 12, 22, 10, 10, tzinfo=timezone.utc)
    live = build_ai_debate_glance(
        tmp_path, now=live_now, scan_time=LIVE_SCAN, scan_interval_sec=900
    )
    assert "2 debates" in str(live.get("line") or "")
    day = build_scan_log_ai_debate_glance(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=live_now,
    )
    line = str(day.get("line") or "")
    assert "1 debate" in line or "1 debates" in line
    assert "2 debates" not in line
    assert "SPY" not in line


def test_scan_log_debate_rolled_ring_does_not_invent_live_fresh(
    tmp_path: Path,
) -> None:
    from openbb_backend.desk import build_scan_log_ai_debate_glance

    _write_debate_ring(
        tmp_path,
        [
            {
                "at": "2026-12-22T10:07:00Z",
                "symbol": "SPY",
                "action": "BUY",
                "parse_mode": "json",
            }
        ],
    )
    live_now = datetime(2026, 12, 22, 10, 10, tzinfo=timezone.utc)
    live = build_ai_debate_glance(
        tmp_path, now=live_now, scan_time=LIVE_SCAN, scan_interval_sec=900
    )
    assert "fresh" in str(live.get("line") or "")
    day = build_scan_log_ai_debate_glance(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=live_now,
    )
    assert "debate stamp missing" in str(day.get("line") or "")
    assert "fresh" not in str(day.get("line") or "")
    assert "1 debate" not in str(day.get("line") or "")


def test_scan_log_debate_today_keeps_live(tmp_path: Path) -> None:
    from openbb_backend.desk import build_scan_log_ai_debate_glance

    live = {
        "ready": True,
        "tone": "flat",
        "line": "24 debates · 3m ago · fresh",
    }
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    got = build_scan_log_ai_debate_glance(
        tmp_path,
        today,
        scan_time=f"{today}T12:00:00Z",
        live_glance=live,
    )
    assert got == live


def test_scan_log_debate_missing_clock_does_not_invent_live(
    tmp_path: Path,
) -> None:
    from openbb_backend.desk import build_scan_log_ai_debate_glance

    live = {"ready": True, "line": "24 debates · 3m ago · fresh"}
    got = build_scan_log_ai_debate_glance(
        tmp_path,
        "2026-12-16",
        scan_time=None,
        body="no generated stamp",
        live_glance=live,
        now=datetime(2026, 12, 22, 10, 10, tzinfo=timezone.utc),
    )
    assert "debate clock missing" in str(got.get("line") or "")
    assert "fresh" not in str(got.get("line") or "")


def test_scan_log_laya_rolled_ring_does_not_invent_live_fresh(
    tmp_path: Path, monkeypatch
) -> None:
    from openbb_backend.desk import build_laya_glance, build_scan_log_laya_glance

    monkeypatch.setenv("LAYA_BASE_URL", "http://laya.test")
    monkeypatch.setenv("LAYA_ADVISORY", "1")
    _write_laya_ring(
        tmp_path,
        [
            {
                "at": "2026-12-22T10:07:00Z",
                "symbol": "SPY",
                "ok": True,
                "fail_open": False,
                "entry": "reject",
            }
        ],
    )
    live_now = datetime(2026, 12, 22, 10, 10, tzinfo=timezone.utc)
    live = build_laya_glance(
        tmp_path, now=live_now, scan_time=LIVE_SCAN, scan_interval_sec=900
    )
    assert "fresh" in str(live.get("line") or "")
    day = build_scan_log_laya_glance(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=live_now,
    )
    assert "laya stamp missing" in str(day.get("line") or "")
    assert "fresh" not in str(day.get("line") or "")


def test_scan_log_laya_uses_that_scan_ring_not_later_reject(
    tmp_path: Path, monkeypatch
) -> None:
    from openbb_backend.desk import build_laya_glance, build_scan_log_laya_glance

    monkeypatch.setenv("LAYA_BASE_URL", "http://laya.test")
    monkeypatch.setenv("LAYA_ADVISORY", "1")
    _write_laya_ring(
        tmp_path,
        [
            {
                "at": "2026-12-16T23:40:00Z",
                "symbol": "BTC-USD",
                "ok": True,
                "fail_open": False,
                "entry": "pass",
            },
            {
                "at": "2026-12-22T10:07:00Z",
                "symbol": "SPY",
                "ok": True,
                "fail_open": False,
                "entry": "reject",
            },
        ],
    )
    live_now = datetime(2026, 12, 22, 10, 10, tzinfo=timezone.utc)
    live = build_laya_glance(
        tmp_path, now=live_now, scan_time=LIVE_SCAN, scan_interval_sec=900
    )
    live_line = str(live.get("line") or "")
    assert "fresh" in live_line
    day = build_scan_log_laya_glance(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=live_now,
    )
    line = str(day.get("line") or "")
    assert "laya stamp missing" not in line
    assert "SPY" not in line
    assert line != live_line
    assert "advisory on" in line
