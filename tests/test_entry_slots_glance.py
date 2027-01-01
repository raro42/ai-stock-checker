"""Entry score band + interleave honesty glance (A11; display only)."""

from __future__ import annotations

from openbb_backend.charts import load_chart_payload
from openbb_backend.desk import (
    ENTRY_SLOTS_LINE_CHARS,
    _clip_entry_slots_line,
    _coerce_entry_slots_line_chars,
    build_entry_slots_glance,
    load_desk_snapshot,
)
from stock_checker.entry_slots import (
    DEFAULT_MAX_CRYPTO_SLOTS,
    DEFAULT_MAX_STOCK_SLOTS,
    STOCK_BREAKOUT_SCORE_BASE,
)


def test_coerce_entry_slots_line_chars_refuses_bool() -> None:
    """True→1 must not invent a one-char Slots strip; False must not wipe."""
    assert _coerce_entry_slots_line_chars(True) == ENTRY_SLOTS_LINE_CHARS
    assert _coerce_entry_slots_line_chars(False) == ENTRY_SLOTS_LINE_CHARS
    assert _coerce_entry_slots_line_chars(0) == ENTRY_SLOTS_LINE_CHARS
    assert _coerce_entry_slots_line_chars(None) == ENTRY_SLOTS_LINE_CHARS
    assert _coerce_entry_slots_line_chars(40) == 40


def test_clip_entry_slots_line_refuses_bool_ceiling() -> None:
    """True→1 must not invent line[:True]; False must not wipe via [:False]."""
    long = "x" * 120
    assert len(long) > ENTRY_SLOTS_LINE_CHARS
    default = _clip_entry_slots_line(long)
    assert len(default) == ENTRY_SLOTS_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: ENTRY_SLOTS_LINE_CHARS - 1] + "…"
    assert _clip_entry_slots_line(long, True) == default
    assert _clip_entry_slots_line(long, False) == default
    assert _clip_entry_slots_line(long, 0) == default
    thin = _clip_entry_slots_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12


def test_entry_slots_glance_refuses_bool_line_ceiling() -> None:
    """line_n=True must not invent a one-char strip; False must not wipe."""
    g = build_entry_slots_glance()
    g_bool = build_entry_slots_glance(line_n=True)
    g_false = build_entry_slots_glance(line_n=False)
    assert g_bool["line"] == g["line"]
    assert g_false["line"] == g["line"]
    assert len(g["line"]) <= ENTRY_SLOTS_LINE_CHARS
    g_short = build_entry_slots_glance(line_n=12)
    assert len(g_short["line"]) == 12
    assert g_short["line"].endswith("…")
    assert g_short["line"].startswith("TP/SL live")


def test_entry_slots_glance_ready() -> None:
    g = build_entry_slots_glance()
    assert g["ready"] is True
    assert g["tone"] == "slots"
    assert g["pure_global_sort"] is False
    assert g["score_base"] == float(STOCK_BREAKOUT_SCORE_BASE)
    assert g["max_crypto_slots"] == int(DEFAULT_MAX_CRYPTO_SLOTS)
    assert g["max_stock_slots"] == int(DEFAULT_MAX_STOCK_SLOTS)
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert g["line"].count("TP/SL live") == 1
    assert "pct_from_high" in g["line"]
    assert "interleave" in g["line"]
    assert "not pure sort" in g["line"]
    assert f"{STOCK_BREAKOUT_SCORE_BASE:g}+" in g["line"]
    assert len(g["line"]) <= ENTRY_SLOTS_LINE_CHARS


def test_entry_slots_glance_in_snapshot(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    g = snap["entry_slots_glance"]
    assert g["ready"] is True
    assert g["pure_global_sort"] is False
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert "interleave" in g["line"]


def test_entry_slots_glance_in_chart_payload(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    g = load_chart_payload(tmp_path)["entry_slots_glance"]
    assert g["ready"] is True
    assert g["pure_global_sort"] is False
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert "pct_from_high" in g["line"]


def test_entry_slots_glance_parity_templates() -> None:
    """Screener / Ideas / Book / Breadth / scan-log / Charts must show the glance."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "openbb_backend" / "templates"
    for name in (
        "desk_screener.html",
        "desk_ideas.html",
        "desk_book.html",
        "desk_breadth.html",
        "desk_scan_log.html",
        "desk_charts.html",
        "desk_overview.html",
        "desk_ops.html",
    ):
        text = (root / name).read_text(encoding="utf-8")
        assert "entry_slots_glance" in text, name
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert "renderEntrySlotsGlance" in charts_js
    assert "entry_slots_glance" in charts_js
    assert 'document.querySelector("section.entry-slots-glance")' in charts_js


def test_entry_slots_glance_preserve_defensive() -> None:
    """Ranking/interleave ≠ freeze — speak TP/SL live (tradermonty peer)."""
    g = build_entry_slots_glance()
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert "TP/SL live" in g["line"]
    assert g["line"].count("TP/SL live") == 1
    # Thin clip still keeps the preserve-defensive bit early.
    thin = build_entry_slots_glance(line_n=20)
    assert thin["defensive_exits_live"] is True
    assert thin["line"].startswith("TP/SL live")
    assert len(thin["line"]) == 20
