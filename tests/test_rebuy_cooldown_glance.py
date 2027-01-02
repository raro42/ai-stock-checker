"""Anti flip-flop rebuy cooldown glance (display only)."""

from __future__ import annotations

import json
from pathlib import Path

from openbb_backend.charts import load_chart_payload
from datetime import datetime, timezone

from openbb_backend.desk import (
    REBUY_COOLDOWN_GLANCE_BIT_CAP,
    REBUY_COOLDOWN_GLANCE_SYMBOLS_CAP,
    REBUY_COOLDOWN_LINE_CHARS,
    _clip_rebuy_cooldown_line,
    _coerce_rebuy_cooldown_line_chars,
    _coerce_rebuy_cooldown_name_cap,
    build_rebuy_cooldown_glance,
    build_scan_log_rebuy_cooldown_glance,
)


def test_rebuy_cooldown_glance_off() -> None:
    g = build_rebuy_cooldown_glance({}, cooldown_seconds=0)
    assert g["ready"] is True
    assert g["tone"] == "off"
    assert "off" in g["line"]


def test_rebuy_cooldown_glance_refuses_bool_knobs() -> None:
    """tradermonty #700/#655: True→1s lock / False→off / True→1970 exit invent."""
    now = 1_000_000.0
    # Bool cooldown → empty (not invent 1s lock or off).
    assert build_rebuy_cooldown_glance({}, cooldown_seconds=True)["ready"] is False  # type: ignore[arg-type]
    assert build_rebuy_cooldown_glance({}, cooldown_seconds=False)["ready"] is False  # type: ignore[arg-type]
    # Bool exit stamp → skip (not invent ~1970 cooling when now is also damaged).
    g = build_rebuy_cooldown_glance(
        {"SCHW": True},  # type: ignore[dict-item]
        cooldown_seconds=86400.0,
        now=True,  # type: ignore[arg-type]
    )
    assert g["ready"] is True
    assert g["cooling"] == 0
    assert g["tone"] == "clear"
    # Bool now falls back to wall clock — synthetic 1970-ish exit stays expired.
    g2 = build_rebuy_cooldown_glance(
        {"SCHW": now - 3600.0},
        cooldown_seconds=86400.0,
        now=True,  # type: ignore[arg-type]
    )
    assert g2["ready"] is True
    assert g2["cooling"] == 0


def test_rebuy_cooldown_glance_clear() -> None:
    g = build_rebuy_cooldown_glance({}, cooldown_seconds=86400, now=1_000_000.0)
    assert g["ready"] is True
    assert g["tone"] == "clear"
    assert g["cooling"] == 0
    assert g["defensive_exits_live"] is False
    assert "clear" in g["line"]
    assert "24h" in g["line"]
    assert "TP/SL" not in g["line"]


def test_rebuy_cooldown_glance_clear_stays_calm_on_exits() -> None:
    """Clear / off stay quiet — no false TP/SL cap-speak."""
    clear = build_rebuy_cooldown_glance({}, cooldown_seconds=86400, now=1_000_000.0)
    assert clear["defensive_exits_live"] is False
    assert "TP/SL" not in clear["line"]
    off = build_rebuy_cooldown_glance({}, cooldown_seconds=0)
    assert off["defensive_exits_live"] is False
    assert "TP/SL" not in off["line"]


def test_rebuy_cooldown_glance_cooling() -> None:
    now = 1_000_000.0
    g = build_rebuy_cooldown_glance(
        {"schw": now - 3600.0},
        cooldown_seconds=86400.0,
        now=now,
    )
    assert g["ready"] is True
    assert g["tone"] == "cooling"
    assert g["cooling"] == 1
    assert g["defensive_exits_live"] is True
    assert "SCHW" in g["line"]
    assert "1 cooling" in g["line"]
    assert "TP/SL live" in g["line"]
    assert g["line"].count("TP/SL live") == 1


def test_rebuy_cooldown_glance_flip_flop_pressure() -> None:
    now = 1_000_000.0
    exits = {
        "AAPL": now - 1000.0,
        "MSFT": now - 2000.0,
        "SCHW": now - 3000.0,
    }
    g = build_rebuy_cooldown_glance(exits, cooldown_seconds=86400.0, now=now)
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["cooling"] == 3
    assert g["defensive_exits_live"] is True
    assert "flip-flop pressure" in g["line"]
    assert "TP/SL live" in g["line"]
    assert g["line"].count("TP/SL live") == 1


def test_rebuy_cooldown_glance_refuses_bool_name_cap() -> None:
    """True→1 must not invent a one-name flip-flop strip via cooling[:True]."""
    assert (
        _coerce_rebuy_cooldown_name_cap(True) == REBUY_COOLDOWN_GLANCE_BIT_CAP
    )
    assert (
        _coerce_rebuy_cooldown_name_cap(False) == REBUY_COOLDOWN_GLANCE_BIT_CAP
    )
    assert _coerce_rebuy_cooldown_name_cap(0) == REBUY_COOLDOWN_GLANCE_BIT_CAP
    assert _coerce_rebuy_cooldown_name_cap(None) == REBUY_COOLDOWN_GLANCE_BIT_CAP
    assert _coerce_rebuy_cooldown_name_cap(2) == 2
    assert (
        _coerce_rebuy_cooldown_name_cap(
            True, default=REBUY_COOLDOWN_GLANCE_SYMBOLS_CAP
        )
        == REBUY_COOLDOWN_GLANCE_SYMBOLS_CAP
    )

    now = 1_000_000.0
    exits = {f"S{i}": now - float(1000 * (i + 1)) for i in range(5)}
    g_true = build_rebuy_cooldown_glance(
        exits, cooldown_seconds=86400.0, now=now, bit_n=True, symbols_n=True
    )
    assert g_true["ready"] is True
    assert g_true["cooling"] == 5
    assert len(g_true["symbols"]) == REBUY_COOLDOWN_GLANCE_SYMBOLS_CAP
    # Soonest clear first → highest age first → S4, S3, S2 on the bit strip.
    assert "S4" in g_true["line"]
    assert "S3" in g_true["line"]
    assert "S2" in g_true["line"]
    assert "S1" not in g_true["line"]
    assert "S0" not in g_true["line"]
    assert "flip-flop pressure" in g_true["line"]
    assert "TP/SL live" in g_true["line"]
    # Without refuse, bit_n=True → cooling[:1] only (one name on the strip).
    # Count name tokens only — ignore the S in ``TP/SL live``.
    bit_true = g_true["line"].split(" · TP/SL", 1)[0]
    assert bit_true.count("S") == REBUY_COOLDOWN_GLANCE_BIT_CAP

    g_false = build_rebuy_cooldown_glance(
        exits, cooldown_seconds=86400.0, now=now, bit_n=False, symbols_n=False
    )
    assert len(g_false["symbols"]) == REBUY_COOLDOWN_GLANCE_SYMBOLS_CAP
    assert "S4" in g_false["line"]
    assert "S2" in g_false["line"]
    bit_false = g_false["line"].split(" · TP/SL", 1)[0]
    assert bit_false.count("S") == REBUY_COOLDOWN_GLANCE_BIT_CAP

    g_short = build_rebuy_cooldown_glance(
        exits, cooldown_seconds=86400.0, now=now, bit_n=2, symbols_n=2
    )
    assert g_short["symbols"] == ["S4", "S3"]
    assert "S4" in g_short["line"]
    assert "S3" in g_short["line"]
    assert "S2" not in g_short["line"]
    bit_short = g_short["line"].split(" · TP/SL", 1)[0]
    assert bit_short.count("S") == 2
    # Absolute pressure floor still fires at 5 cooling even when bit_n=2.
    assert "flip-flop pressure" in g_short["line"]
    assert "TP/SL live" in g_short["line"]


def test_clip_rebuy_cooldown_line_refuses_bool_ceiling() -> None:
    """True→1 must not invent line[:True]; False must not wipe via [:False]."""
    long = "x" * 120
    assert len(long) > REBUY_COOLDOWN_LINE_CHARS
    default = _clip_rebuy_cooldown_line(long)
    assert len(default) == REBUY_COOLDOWN_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: REBUY_COOLDOWN_LINE_CHARS - 1] + "…"
    assert _clip_rebuy_cooldown_line(long, True) == default
    assert _clip_rebuy_cooldown_line(long, False) == default
    assert _clip_rebuy_cooldown_line(long, 0) == default
    assert _coerce_rebuy_cooldown_line_chars(True) == REBUY_COOLDOWN_LINE_CHARS
    assert _coerce_rebuy_cooldown_line_chars(False) == REBUY_COOLDOWN_LINE_CHARS
    thin = _clip_rebuy_cooldown_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12


def test_rebuy_cooldown_glance_refuses_bool_line_ceiling() -> None:
    """line_n=True must not invent a one-char strip; False must not wipe."""
    now = 1_000_000.0
    exits = {
        "AAPL": now - 1000.0,
        "MSFT": now - 2000.0,
        "SCHW": now - 3000.0,
        "NVDA": now - 4000.0,
        "META": now - 5000.0,
    }
    g = build_rebuy_cooldown_glance(exits, cooldown_seconds=86400.0, now=now)
    g_bool = build_rebuy_cooldown_glance(
        exits, cooldown_seconds=86400.0, now=now, line_n=True
    )
    g_false = build_rebuy_cooldown_glance(
        exits, cooldown_seconds=86400.0, now=now, line_n=False
    )
    assert g_bool["line"] == g["line"]
    assert g_false["line"] == g["line"]
    assert len(g["line"]) <= REBUY_COOLDOWN_LINE_CHARS
    g_short = build_rebuy_cooldown_glance(
        exits, cooldown_seconds=86400.0, now=now, line_n=12
    )
    assert len(g_short["line"]) == 12
    assert g_short["line"].endswith("…")


def test_rebuy_cooldown_glance_ignores_expired() -> None:
    now = 1_000_000.0
    g = build_rebuy_cooldown_glance(
        {"OLD": now - 200_000.0, "NEW": now - 100.0},
        cooldown_seconds=86400.0,
        now=now,
    )
    assert g["cooling"] == 1
    assert g["symbols"] == ["NEW"]
    assert g["expiring_soon"] is False


def test_rebuy_cooldown_glance_expiring_soon() -> None:
    """tradermonty #398 — warn before lock clears (within one scan)."""
    now = 1_000_000.0
    # 24h cooldown; exited ~23h 50m ago → ~10m left
    g = build_rebuy_cooldown_glance(
        {"SCHW": now - (86400.0 - 600.0)},
        cooldown_seconds=86400.0,
        now=now,
    )
    assert g["ready"] is True
    assert g["cooling"] == 1
    assert g["defensive_exits_live"] is True
    assert g["expiring_soon"] is True
    assert g["tone"] == "expiring"
    assert "unlocks soon" in g["line"]
    assert "TP/SL live" in g["line"]


def test_rebuy_cooldown_glance_in_chart_payload(tmp_path) -> None:
    (tmp_path / "exit_times.json").write_text(
        json.dumps({"SCHW": 1.0}), encoding="utf-8"
    )
    payload = load_chart_payload(tmp_path)
    g = payload["rebuy_cooldown_glance"]
    assert g["ready"] is True
    assert "rebuy" in g["line"].lower() or "cooling" in g["line"] or "clear" in g["line"]


def test_rebuy_cooldown_parity_templates() -> None:
    """Overview / Ops / Screener / Ideas / Book / Breadth / scan-log + Charts."""
    root = Path(__file__).resolve().parents[1] / "openbb_backend" / "templates"
    for name in (
        "desk_overview.html",
        "desk_ops.html",
        "desk_screener.html",
        "desk_ideas.html",
        "desk_book.html",
        "desk_breadth.html",
        "desk_scan_log.html",
        "desk_charts.html",
    ):
        text = (root / name).read_text(encoding="utf-8")
        assert "rebuy_cooldown_glance" in text, name
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert "renderRebuyCooldownGlance" in charts_js
    assert "rebuy_cooldown_glance" in charts_js
    assert 'document.querySelector("section.rebuy-cooldown-glance")' in charts_js
    charts_html = (root / "desk_charts.html").read_text(encoding="utf-8")
    assert '"charts-rebuy-h"' in charts_html


NOW = datetime(2026, 12, 21, 16, 50, tzinfo=timezone.utc)


def _write_eth_stop(root, extra_sell: str | None = None) -> None:
    rows = [
        {
            "type": "SELL",
            "timestamp": "2026-12-16 15:04:54",
            "symbol": "ETH-USD",
            "exit_reason": "sl",
        }
    ]
    if extra_sell:
        rows.append(
            {
                "type": "SELL",
                "timestamp": extra_sell,
                "symbol": "BTC-USD",
                "exit_reason": "rotation",
            }
        )
    (root / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )


def test_scan_log_rebuy_uses_that_scan_clock_not_live_clear(tmp_path) -> None:
    """A Friday archive must not inherit today's clear after the lock expired."""
    _write_eth_stop(tmp_path, extra_sell="2026-12-19 01:08:18")
    live = build_rebuy_cooldown_glance({}, cooldown_seconds=86400.0, now=NOW.timestamp())
    day = build_scan_log_rebuy_cooldown_glance(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
        cooldown_seconds=86400.0,
    )
    assert "clear" in str(live.get("line") or "")
    assert day["ready"] is True
    assert day["cooling"] == 1
    assert "ETH-USD" in str(day.get("line") or "")
    assert "clear" not in str(day.get("line") or "")
    assert "BTC-USD" not in str(day.get("line") or "")


def test_scan_log_rebuy_keeps_live_glance_on_today(tmp_path) -> None:
    live = {
        "ready": True,
        "tone": "clear",
        "line": "clear · ≥24h rebuy lock",
        "cooling": 0,
        "cooldown_hours": 24.0,
    }
    got = build_scan_log_rebuy_cooldown_glance(
        tmp_path,
        "2026-12-21",
        scan_time="2026-12-21T15:45:51Z",
        live_glance=live,
        now=NOW,
    )
    assert got["line"] == live["line"]
    assert got["tone"] == "clear"


def test_scan_log_rebuy_missing_clock_does_not_invent_live_clear(tmp_path) -> None:
    live = build_rebuy_cooldown_glance({}, cooldown_seconds=86400.0, now=NOW.timestamp())
    got = build_scan_log_rebuy_cooldown_glance(
        tmp_path,
        "2026-12-16",
        scan_time=None,
        body="no generated stamp",
        live_glance=live,
        now=NOW,
    )
    assert got["ready"] is True
    assert "missing" in str(got.get("line") or "")
    assert "clear" not in str(got.get("line") or "")
    missing_day = build_scan_log_rebuy_cooldown_glance(
        tmp_path,
        True,
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
    )
    assert "missing" in str(missing_day.get("line") or "")
    assert "clear" not in str(missing_day.get("line") or "")
