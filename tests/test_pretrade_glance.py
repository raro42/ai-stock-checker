"""Pre-trade PASS/WARN/FAIL glance (display only)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from openbb_backend.desk import (
    PRETRADE_NOTES_CHARS,
    _clip_pretrade_notes,
    _coerce_pretrade_notes_chars,
    build_pretrade_glance,
    build_scan_log_pretrade_glance,
)

NOW = datetime(2026, 12, 22, 3, 40, tzinfo=timezone.utc)


def test_pretrade_glance_empty() -> None:
    g = build_pretrade_glance(None, None)
    assert g["ready"] is False
    assert g["defensive_exits_live"] is False
    assert build_pretrade_glance("", [])["ready"] is False
    assert build_pretrade_glance("maybe", ["ok"])["ready"] is False


def test_pretrade_glance_pass() -> None:
    g = build_pretrade_glance("pass", ["ok"])
    assert g["ready"] is True
    assert g["level"] == "PASS"
    assert g["tone"] == "pass"
    assert g["line"] == "PASS · ok"
    assert g["notes"] == ["ok"]
    assert g["defensive_exits_live"] is False
    assert "TP/SL" not in g["line"]


def test_pretrade_glance_warn_joins_notes() -> None:
    g = build_pretrade_glance(
        "WARN",
        ["UTC day realized €-12.00", "fee burn high vs PnL"],
    )
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert "WARN ·" in g["line"]
    assert "fee burn" in g["line"]
    assert g["defensive_exits_live"] is False
    assert "TP/SL" not in g["line"]


def test_pretrade_glance_fail_preserve_defensive() -> None:
    """Pretrade FAIL ≠ freeze — speak TP/SL live (tradermonty peer)."""
    g = build_pretrade_glance("FAIL", ["daily loss halt"])
    assert g["ready"] is True
    assert g["tone"] == "fail"
    assert g["defensive_exits_live"] is True
    assert "TP/SL live" in g["line"]
    assert g["line"].count("TP/SL live") == 1
    assert g["notes"][-1] == "TP/SL live"
    calm = build_pretrade_glance("PASS", ["ok"])
    assert calm["defensive_exits_live"] is False
    assert "TP/SL" not in calm["line"]


def test_coerce_pretrade_notes_chars_refuses_bool() -> None:
    """True→1 must not invent a one-char pretrade strip; False must not wipe."""
    assert _coerce_pretrade_notes_chars(True) == PRETRADE_NOTES_CHARS
    assert _coerce_pretrade_notes_chars(False) == PRETRADE_NOTES_CHARS
    assert _coerce_pretrade_notes_chars(0) == PRETRADE_NOTES_CHARS
    assert _coerce_pretrade_notes_chars(None) == PRETRADE_NOTES_CHARS
    assert _coerce_pretrade_notes_chars(40) == 40


def test_clip_pretrade_notes_refuses_bool_ceiling() -> None:
    """True→1 must not invent joined[:True]; False must not wipe via [:False]."""
    long = "x" * 120
    assert len(long) > PRETRADE_NOTES_CHARS
    default = _clip_pretrade_notes(long)
    assert len(default) == PRETRADE_NOTES_CHARS
    assert default.endswith("…")
    assert default == long[: PRETRADE_NOTES_CHARS - 1] + "…"
    assert _clip_pretrade_notes(long, True) == default
    assert _clip_pretrade_notes(long, False) == default
    assert _clip_pretrade_notes(long, 0) == default
    thin = _clip_pretrade_notes(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12
    assert _clip_pretrade_notes("short") == "short"
    assert _clip_pretrade_notes("") == ""
    assert _clip_pretrade_notes(None) == ""


def test_pretrade_glance_fail_truncates() -> None:
    long = "x" * 120
    g = build_pretrade_glance("FAIL", [long])
    assert g["ready"] is True
    assert g["tone"] == "fail"
    assert g["defensive_exits_live"] is True
    assert "TP/SL live" in g["line"]
    assert g["line"].endswith("TP/SL live")
    reserve = len(" · TP/SL live")
    clipped = long[: PRETRADE_NOTES_CHARS - reserve - 1] + "…"
    assert g["line"] == f"FAIL · {clipped} · TP/SL live"
    assert len(g["line"]) <= len("FAIL · ") + PRETRADE_NOTES_CHARS


def test_pretrade_glance_refuses_bool_notes_ceiling() -> None:
    """True→1 must not invent a one-char FAIL strip via joined[:True]."""
    long = "x" * 120
    reserve = len(" · TP/SL live")
    clipped = long[: PRETRADE_NOTES_CHARS - reserve - 1] + "…"
    expect = f"FAIL · {clipped} · TP/SL live"
    g_true = build_pretrade_glance("FAIL", [long], notes_n=True)
    assert g_true["line"] == expect
    assert g_true["defensive_exits_live"] is True
    g_false = build_pretrade_glance("FAIL", [long], notes_n=False)
    assert g_false["line"] == expect
    # Thin ceiling still keeps TP/SL after a short notes clip.
    g_short = build_pretrade_glance("FAIL", [long], notes_n=8)
    assert "TP/SL live" in g_short["line"]
    assert g_short["line"].startswith("FAIL · ")
    assert g_short["line"].endswith(" · TP/SL live")
    assert g_short["defensive_exits_live"] is True


def _write_dec16_pretrade_book(root: Path) -> None:
    """16 Dec realized a loss; later days were quiet so live PASS is today's."""
    (root / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 10}',
        encoding="utf-8",
    )
    rows = [
        {
            "type": "SELL",
            "timestamp": "2026-12-16 15:04:54",
            "symbol": "ETH-USD",
            "quantity": 1,
            "price": 10,
            "commission": 1,
            "profit_loss": -778.24,
            "exit_reason": "sl",
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-19 01:15:20",
            "symbol": "ETH-USD",
            "quantity": 1,
            "price": 11,
            "commission": 2500,
        },
    ]
    (root / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )


def test_scan_log_pretrade_uses_that_day_not_live_pass(tmp_path: Path) -> None:
    """A 16 Dec archive must not inherit today's PASS · ok after a later quiet day."""
    _write_dec16_pretrade_book(tmp_path)
    live = build_pretrade_glance("PASS", ["ok"])
    day = build_scan_log_pretrade_glance(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T23:46:39Z",
        initial=100_000.0,
        live_glance=live,
        now=NOW,
    )
    assert live["level"] == "PASS"
    assert day["ready"] is True
    assert day["level"] == "WARN"
    assert any("UTC day realized" in n for n in day["notes"])
    assert "778.24" in day["line"]
    assert "PASS" not in day["line"]
    # Later €2,500 commission must not stamp that Friday as high fee burn.
    assert not any("High fee burn" in n for n in day["notes"])


def test_scan_log_pretrade_keeps_live_glance_on_today(tmp_path: Path) -> None:
    live = {
        "ready": True,
        "tone": "pass",
        "level": "PASS",
        "line": "PASS · ok",
        "notes": ["ok"],
        "defensive_exits_live": False,
    }
    got = build_scan_log_pretrade_glance(
        tmp_path,
        "2026-12-22",
        scan_time="2026-12-22T03:28:31Z",
        initial=100_000.0,
        live_glance=live,
        now=NOW,
    )
    assert got["line"] == live["line"]
    assert got["level"] == "PASS"


def test_scan_log_pretrade_missing_clock_does_not_invent_live_pass(
    tmp_path: Path,
) -> None:
    live = build_pretrade_glance("PASS", ["ok"])
    got = build_scan_log_pretrade_glance(
        tmp_path,
        "2026-12-16",
        scan_time=None,
        body="no generated stamp",
        initial=100_000.0,
        live_glance=live,
        now=NOW,
    )
    assert got["ready"] is True
    assert "missing" in str(got.get("line") or "")
    assert "PASS" not in str(got.get("line") or "")
    missing_day = build_scan_log_pretrade_glance(
        tmp_path,
        True,
        scan_time="2026-12-16T23:46:39Z",
        initial=100_000.0,
        live_glance=live,
        now=NOW,
    )
    assert "missing" in str(missing_day.get("line") or "")
    assert "PASS" not in str(missing_day.get("line") or "")
