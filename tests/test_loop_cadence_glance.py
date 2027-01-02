"""Loop cadence honesty glance (scan/trade floors; display only)."""

from __future__ import annotations

from pathlib import Path

from openbb_backend.charts import load_chart_payload
from openbb_backend.desk import (
    LOOP_CADENCE_LINE_CHARS,
    LOOP_CADENCE_SCAN_FLOOR_MIN,
    LOOP_CADENCE_TRADE_FLOOR_MIN,
    _clip_loop_cadence_line,
    _coerce_loop_cadence_line_chars,
    build_loop_cadence_glance,
    load_desk_snapshot,
)


def test_loop_cadence_parity_templates() -> None:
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
        assert "loop_cadence_glance" in text, name
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert "renderLoopCadenceGlance" in charts_js
    assert "loop_cadence_glance" in charts_js
    assert 'document.querySelector("section.loop-cadence-glance")' in charts_js
    charts_html = (root / "desk_charts.html").read_text(encoding="utf-8")
    assert '"charts-loop-cadence-h"' in charts_html


def test_loop_cadence_glance_empty() -> None:
    empty = build_loop_cadence_glance(None)
    assert empty["ready"] is False
    assert empty["defensive_exits_live"] is False
    assert build_loop_cadence_glance({})["ready"] is False
    assert build_loop_cadence_glance({})["defensive_exits_live"] is False
    assert build_loop_cadence_glance({"scan_interval_min": 15})["ready"] is False
    assert (
        build_loop_cadence_glance({"scan_interval_min": 15})["defensive_exits_live"]
        is False
    )


def test_loop_cadence_glance_refuses_bool_intervals() -> None:
    """tradermonty #700/#655: True→1m must not invent a live scan/trade cadence."""
    assert (
        build_loop_cadence_glance(
            {"scan_interval_min": True, "trade_interval_min": 5}
        )["ready"]
        is False
    )
    assert (
        build_loop_cadence_glance(
            {"scan_interval_min": 15, "trade_interval_min": True}
        )["ready"]
        is False
    )
    assert (
        build_loop_cadence_glance(
            {"scan_interval_min": False, "trade_interval_min": False}
        )["ready"]
        is False
    )


def test_loop_cadence_glance_ok() -> None:
    g = build_loop_cadence_glance(
        {"scan_interval_min": 15, "trade_interval_min": 5}
    )
    assert g["ready"] is True
    assert g["tone"] == "ok"
    assert g["below_floor"] is False
    assert g["scan_min"] == 15
    assert g["trade_min"] == 5
    assert g["scan_floor_min"] == LOOP_CADENCE_SCAN_FLOOR_MIN
    assert g["trade_floor_min"] == LOOP_CADENCE_TRADE_FLOOR_MIN
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert g["line"].count("TP/SL live") == 1
    assert "scan 15m" in g["line"]
    assert "trade 5m" in g["line"]
    assert "floors ≥15m/≥5m" in g["line"]
    assert "below" not in g["line"]
    assert len(g["line"]) <= LOOP_CADENCE_LINE_CHARS


def test_loop_cadence_glance_below_scan_floor() -> None:
    g = build_loop_cadence_glance(
        {"scan_interval_min": 5, "trade_interval_min": 5}
    )
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["below_floor"] is True
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert "below floors" in g["line"]


def test_loop_cadence_glance_below_trade_floor() -> None:
    g = build_loop_cadence_glance(
        {"scan_interval_min": 15, "trade_interval_min": 1}
    )
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["below_floor"] is True
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert "trade 1m" in g["line"]


def test_loop_cadence_glance_in_snapshot(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    g = snap["loop_cadence_glance"]
    assert g["ready"] is True
    assert g["tone"] == "ok"
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert "scan 15m" in g["line"]
    assert "trade 5m" in g["line"]


def test_loop_cadence_glance_in_chart_payload(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    g = load_chart_payload(tmp_path)["loop_cadence_glance"]
    assert g["ready"] is True
    assert g["tone"] == "ok"
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert "scan 15m" in g["line"]
    assert "trade 5m" in g["line"]


def test_clip_loop_cadence_line_refuses_bool_ceiling() -> None:
    """True→1 must not invent line[:True]; False must not wipe via [:False]."""
    long = "x" * 120
    assert len(long) > LOOP_CADENCE_LINE_CHARS
    default = _clip_loop_cadence_line(long)
    assert len(default) == LOOP_CADENCE_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: LOOP_CADENCE_LINE_CHARS - 1] + "…"
    assert _clip_loop_cadence_line(long, True) == default
    assert _clip_loop_cadence_line(long, False) == default
    assert _clip_loop_cadence_line(long, 0) == default
    assert _coerce_loop_cadence_line_chars(True) == LOOP_CADENCE_LINE_CHARS
    assert _coerce_loop_cadence_line_chars(False) == LOOP_CADENCE_LINE_CHARS
    thin = _clip_loop_cadence_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12


def test_loop_cadence_glance_refuses_bool_line_ceiling() -> None:
    """line_n=True must not invent a one-char strip; False must not wipe."""
    rt = {"scan_interval_min": 15, "trade_interval_min": 5}
    g = build_loop_cadence_glance(rt)
    g_bool = build_loop_cadence_glance(rt, line_n=True)
    g_false = build_loop_cadence_glance(rt, line_n=False)
    assert g_bool["line"] == g["line"]
    assert g_false["line"] == g["line"]
    assert len(g["line"]) <= LOOP_CADENCE_LINE_CHARS
    assert g["line"].startswith("TP/SL live")
    assert "scan 15m" in g["line"]
    g_short = build_loop_cadence_glance(rt, line_n=20)
    assert len(g_short["line"]) == 20
    assert g_short["line"].endswith("…")
    assert g_short["line"].startswith("TP/SL live")


def test_loop_cadence_glance_preserve_defensive() -> None:
    """Scan/trade sleep ≠ freeze — speak TP/SL live (tradermonty peer)."""
    rt = {"scan_interval_min": 15, "trade_interval_min": 5}
    g = build_loop_cadence_glance(rt)
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert "TP/SL live" in g["line"]
    assert g["line"].count("TP/SL live") == 1
    thin = build_loop_cadence_glance(rt, line_n=20)
    assert thin["defensive_exits_live"] is True
    assert thin["line"].startswith("TP/SL live")
    assert len(thin["line"]) == 20
