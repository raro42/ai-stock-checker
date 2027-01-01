"""US session / weekend policy glance (display only)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from openbb_backend.charts import load_chart_payload
from openbb_backend.desk import (
    SESSION_LINE_CHARS,
    _clip_session_line,
    _coerce_session_line_chars,
    build_scan_log_session_glance,
    build_session_glance,
    load_desk_snapshot,
)


def test_session_glance_weekday_explicit() -> None:
    g = build_session_glance(weekend=False)
    assert g["ready"] is True
    assert g["tone"] == "weekday"
    assert g["weekend_mode"] is False
    assert g["defensive_exits_live"] is False
    assert "weekday" in g["line"]
    assert "stocks + crypto" in g["line"]
    assert "TP/SL" not in g["line"]


def test_session_glance_weekend_explicit() -> None:
    g = build_session_glance(weekend=True)
    assert g["ready"] is True
    assert g["tone"] == "weekend"
    assert g["weekend_mode"] is True
    assert g["defensive_exits_live"] is True
    assert "crypto-only" in g["line"]
    assert "stocks paused" in g["line"]
    assert "TP/SL live" in g["line"]
    assert g["line"].count("TP/SL live") == 1


def test_session_glance_weekend_preserve_defensive() -> None:
    """Weekend stock pause ≠ freeze — speak TP/SL live (tradermonty peer)."""
    g = build_session_glance(weekend=True)
    assert g["defensive_exits_live"] is True
    assert "TP/SL live" in g["line"]
    calm = build_session_glance(weekend=False)
    assert calm["defensive_exits_live"] is False
    assert "TP/SL" not in calm["line"]


def test_coerce_session_line_chars_refuses_bool() -> None:
    """True→1 must not invent a one-char Session strip; False must not wipe."""
    assert _coerce_session_line_chars(True) == SESSION_LINE_CHARS
    assert _coerce_session_line_chars(False) == SESSION_LINE_CHARS
    assert _coerce_session_line_chars(0) == SESSION_LINE_CHARS
    assert _coerce_session_line_chars(None) == SESSION_LINE_CHARS
    assert _coerce_session_line_chars(40) == 40


def test_clip_session_line_refuses_bool_ceiling() -> None:
    """True→1 must not invent line[:True]; False must not wipe via [:False]."""
    long = "x" * 120
    assert len(long) > SESSION_LINE_CHARS
    default = _clip_session_line(long)
    assert len(default) == SESSION_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: SESSION_LINE_CHARS - 1] + "…"
    assert _clip_session_line(long, True) == default
    assert _clip_session_line(long, False) == default
    assert _clip_session_line(long, 0) == default
    thin = _clip_session_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12


def test_session_glance_refuses_bool_line_ceiling() -> None:
    """line_n=True must not invent a one-char strip; False must not wipe."""
    g = build_session_glance(weekend=False)
    g_bool = build_session_glance(weekend=False, line_n=True)
    g_false = build_session_glance(weekend=False, line_n=False)
    assert g_bool["line"] == g["line"]
    assert g_false["line"] == g["line"]
    assert len(g["line"]) <= SESSION_LINE_CHARS
    g_short = build_session_glance(weekend=False, line_n=12)
    assert len(g_short["line"]) == 12
    assert g_short["line"].endswith("…")


def test_session_glance_from_utc_saturday() -> None:
    sat = datetime(2026, 9, 12, 12, 0, tzinfo=timezone.utc)  # Saturday
    g = build_session_glance(now=sat)
    assert g["weekend_mode"] is True
    assert g["tone"] == "weekend"


def test_session_glance_from_utc_wednesday() -> None:
    wed = datetime(2026, 9, 9, 12, 0, tzinfo=timezone.utc)  # Wednesday
    g = build_session_glance(now=wed)
    assert g["weekend_mode"] is False
    assert g["tone"] == "weekday"


def test_session_glance_monday_utc_still_sunday_in_new_york() -> None:
    """UTC Monday 02:00 is Sunday evening in New York — stocks stay paused."""
    monday_utc = datetime(2026, 12, 21, 2, 0, tzinfo=timezone.utc)
    g = build_session_glance(now=monday_utc)
    assert g["weekend_mode"] is True
    assert g["tone"] == "weekend"
    assert "stocks paused" in g["line"]
    friday_evening_utc = datetime(2026, 12, 19, 2, 0, tzinfo=timezone.utc)
    friday = build_session_glance(now=friday_evening_utc)
    assert friday["weekend_mode"] is False
    assert friday["tone"] == "weekday"


def test_scan_log_session_glance_uses_archive_clock() -> None:
    """A Friday archive must not inherit a live New York weekend pause."""
    friday = build_scan_log_session_glance(
        scan_time="2026-12-18T23:49:10Z",
        body="Generated: 2026-12-21T02:47:28Z\n",
    )
    assert friday["weekend_mode"] is False
    assert friday["tone"] == "weekday"
    assert "stocks + crypto" in friday["line"]
    sunday_utc_monday = build_scan_log_session_glance(
        scan_time="2026-12-21T02:47:28Z"
    )
    assert sunday_utc_monday["weekend_mode"] is True
    assert "stocks paused" in sunday_utc_monday["line"]
    body_only = build_scan_log_session_glance(
        body="Generated: 2026-12-18T23:49:10Z\n"
    )
    assert body_only["tone"] == "weekday"
    missing = build_scan_log_session_glance(scan_time=True, body="no clock")
    assert missing["line"] == "session clock missing"
    assert missing["weekend_mode"] is False
    assert "stocks paused" not in missing["line"]


def test_scan_log_page_session_follows_day_clock(tmp_path, monkeypatch) -> None:
    """Live weekend session must not sit beside a Friday weekday report."""
    import json

    from starlette.testclient import TestClient

    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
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
        json.dumps(
            {
                "scan_time": "2026-12-18T23:49:10Z",
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        ),
        encoding="utf-8",
    )
    import openbb_backend.main as backend

    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    page = TestClient(backend.app).get("/desk/scan-log/2026-12-18")
    assert page.status_code == 200
    session = page.text.split('id="scan-log-session-h"', 1)[1].split(
        "</section>", 1
    )[0]
    assert "weekday · stocks + crypto" in session
    assert "stocks paused" not in session
    assert "scan clock for this day" in page.text
    live = TestClient(backend.app).get("/desk")
    # Overview stays on the live clock; only the archive glance is day-scoped.
    assert live.status_code == 200


def test_session_glance_in_snapshot(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    g = snap["session_glance"]
    assert g["ready"] is True
    assert g["tone"] in {"weekday", "weekend"}
    assert g["weekend_mode"] is bool(snap["weekend_mode"])
    assert g["line"]


def test_session_glance_in_chart_payload(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    g = load_chart_payload(tmp_path)["session_glance"]
    assert g["ready"] is True
    assert g["tone"] in {"weekday", "weekend"}
    assert g["line"]


def test_session_glance_parity_templates() -> None:
    """Screener / Ideas / Book / Breadth / scan-log / Charts must show the glance."""
    root = Path(__file__).resolve().parents[1] / "openbb_backend" / "templates"
    for name in (
        "desk_screener.html",
        "desk_ideas.html",
        "desk_book.html",
        "desk_breadth.html",
        "desk_scan_log.html",
        "desk_charts.html",
    ):
        text = (root / name).read_text(encoding="utf-8")
        assert "session_glance" in text, name
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert "renderSessionGlance" in charts_js
    assert "session_glance" in charts_js
    assert 'document.querySelector("section.session-glance")' in charts_js
