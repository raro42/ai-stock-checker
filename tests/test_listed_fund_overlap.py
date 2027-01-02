"""Same-theme ETF/ETC doubles on the open book (display only)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from stock_checker.listed_funds import (
    group_listed_fund_themes,
    listed_fund_theme,
    listed_fund_theme_overlaps,
)
from openbb_backend.desk import (
    LISTED_FUND_OVERLAP_LINE_CHARS,
    LISTED_FUND_OVERLAP_NAME_CAP,
    _clip_listed_fund_overlap_line,
    _coerce_listed_fund_overlap_line_chars,
    _coerce_listed_fund_overlap_name_cap,
    attach_concentration_funds_lean,
    build_listed_fund_overlap_glance,
    build_scan_log_listed_fund_overlap_glance,
    concentration_funds_lean_meta,
    listed_fund_overlap_lean_meta,
    listed_fund_overlap_vs_conc,
    listed_fund_overlap_vs_other_lead,
    listed_fund_overlap_vs_other_sample_gap,
    load_desk_snapshot,
)


def test_listed_fund_themes() -> None:
    assert listed_fund_theme("GLD") == "gold"
    assert listed_fund_theme("4gld.de") == "gold"
    assert listed_fund_theme("SPY") == "us_equity"
    assert listed_fund_theme("SXR8.DE") == "us_equity"
    assert listed_fund_theme("VWCE.DE") == "world_equity"
    assert listed_fund_theme("AAPL") == ""


def test_listed_fund_theme_overlaps() -> None:
    assert listed_fund_theme_overlaps(["GLD", "AAPL"]) == []
    assert listed_fund_theme_overlaps(["GLD", "4GLD.DE"]) == [
        ("gold", ["GLD", "4GLD.DE"])
    ]
    groups = group_listed_fund_themes(["SPY", "SXR8.DE", "GLD", "4GLD.DE"])
    assert set(groups) == {"us_equity", "gold"}
    overlaps = listed_fund_theme_overlaps(
        ["SPY", "SXR8.DE", "GLD", "4GLD.DE", "VWCE.DE"]
    )
    assert overlaps[0][0] in {"us_equity", "gold"}
    assert len(overlaps) == 2


def test_listed_fund_overlap_glance_silent() -> None:
    assert build_listed_fund_overlap_glance(None)["ready"] is False
    assert build_listed_fund_overlap_glance([])["ready"] is False
    assert build_listed_fund_overlap_glance(
        [{"symbol": "GLD"}, {"symbol": "AAPL"}]
    )["ready"] is False
    assert build_listed_fund_overlap_glance(
        [{"symbol": "SPY"}, {"symbol": "VWCE.DE"}]
    )["ready"] is False


def test_listed_fund_overlap_parity_templates() -> None:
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
        assert "listed_fund_overlap_glance" in text, name
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert "renderListedFundOverlapGlance" in charts_js
    assert "listed_fund_overlap_glance" in charts_js
    assert 'document.querySelector("section.listed-fund-overlap-glance")' in charts_js
    charts_html = (root / "desk_charts.html").read_text(encoding="utf-8")
    assert '"charts-funds-h"' in charts_html


def test_listed_fund_overlap_vs_other_lead_helpers() -> None:
    bit, name, pct = listed_fund_overlap_vs_other_lead(2, 3)
    assert bit == "lead other · 60%"
    assert name == "other"
    assert pct == 60
    assert listed_fund_overlap_vs_other_sample_gap(2, 3) == ""
    bit, name, pct = listed_fund_overlap_vs_other_lead(2, 1)
    assert bit == "lead overlap · 66.7%"
    assert name == "overlap"
    assert pct == 66.7
    bit, name, pct = listed_fund_overlap_vs_other_lead(3, 2)
    assert bit == "lead overlap · 60%"
    assert name == "overlap"
    assert pct == 60
    assert listed_fund_overlap_vs_other_lead(2, 2) == ("", "", None)
    assert listed_fund_overlap_vs_other_sample_gap(2, 2) == "overlap/other tied"
    assert listed_fund_overlap_vs_other_lead(2, 0) == ("", "", None)
    assert listed_fund_overlap_vs_other_sample_gap(2, 0) == ""


def test_listed_fund_overlap_vs_conc() -> None:
    bit, warn = listed_fund_overlap_vs_conc("hot", False)
    assert bit == "clash · funds hot · Conc clear"
    assert warn is True
    bit, warn = listed_fund_overlap_vs_conc("hot", True)
    assert bit == "align · funds hot · Conc warn"
    assert warn is False
    bit, warn = listed_fund_overlap_vs_conc("quiet", True)
    assert bit == "clash · funds quiet · Conc warn"
    assert warn is True
    bit, warn = listed_fund_overlap_vs_conc("quiet", False)
    assert bit == "align · funds quiet · Conc clear"
    assert warn is False
    assert listed_fund_overlap_vs_conc("", False) == ("", False)
    assert listed_fund_overlap_vs_conc("hot", None) == ("", False)
    assert listed_fund_overlap_vs_conc("mid", False) == ("", False)


def test_listed_fund_overlap_lean_meta() -> None:
    assert listed_fund_overlap_lean_meta("") == "quiet"
    quiet = listed_fund_overlap_lean_meta(
        "vs 3 other · 60% · lead other · 60%"
    )
    assert quiet.startswith("quiet")
    assert "vs other" in quiet
    assert "other" in quiet
    warn = listed_fund_overlap_lean_meta(
        "vs 0 other · thin · 0%", warn=True
    )
    assert warn.startswith("warn")
    assert "vs other" in warn
    conc = listed_fund_overlap_lean_meta(
        "clash · funds hot · Conc clear", warn=True
    )
    assert conc.startswith("warn")
    assert "Conc" in conc


def test_concentration_funds_lean_meta() -> None:
    assert concentration_funds_lean_meta("") == "quiet"
    quiet = concentration_funds_lean_meta(
        "align · funds hot · Conc warn"
    )
    assert quiet.startswith("quiet")
    assert "Funds" in quiet
    warn = concentration_funds_lean_meta(
        "clash · funds hot · Conc clear", warn=True
    )
    assert warn.startswith("warn")
    assert "Funds" in warn


def test_attach_concentration_funds_lean() -> None:
    silent = attach_concentration_funds_lean(
        {"ready": True, "tone": "clear", "line": "AAPL 10% · cap 30%", "warn": False},
        {"ready": True, "vs_conc": "", "vs_conc_warn": False},
    )
    assert silent["lean"] == ""
    assert silent["lean_meta"] == "quiet"
    clash = attach_concentration_funds_lean(
        {"ready": True, "tone": "clear", "line": "GLD 5% · cap 30%", "warn": False},
        {
            "ready": True,
            "vs_conc": "clash · funds hot · Conc clear",
            "vs_conc_warn": True,
        },
    )
    assert clash["lean"] == "clash · funds hot · Conc clear"
    assert clash["vs_funds"] == clash["lean"]
    assert clash["lean_warn"] is True
    assert clash["lean_meta"].startswith("warn")
    assert "Funds" in clash["lean_meta"]
    # Primary Conc line stays single-name headroom.
    assert "funds hot" not in clash["line"]
    align = attach_concentration_funds_lean(
        {"ready": True, "tone": "warn", "line": "WARN · JPM 40%", "warn": True},
        {
            "ready": True,
            "vs_conc": "align · funds hot · Conc warn",
            "vs_conc_warn": False,
        },
    )
    assert align["lean"] == "align · funds hot · Conc warn"
    assert align["lean_warn"] is False
    assert align["lean_meta"].startswith("quiet")
    assert attach_concentration_funds_lean({"ready": False}, None)["lean"] == ""


def test_listed_fund_overlap_glance_warn() -> None:
    g = build_listed_fund_overlap_glance(
        [
            {"symbol": "gld"},
            {"symbol": "4GLD.DE"},
            {"symbol": "AAPL"},
            {"symbol": "MSFT"},
            {"symbol": "NVDA"},
        ]
    )
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["warn"] is True
    assert g["theme"] == "gold"
    assert g["count"] == 2
    assert "2 gold" in g["line"]
    assert "GLD" in g["line"]
    assert "4GLD.DE" in g["line"]
    # 2 of 5 names → mid band shows % only (count ≠ share).
    assert g["n_book"] == 5
    assert g["n_overlap"] == 2
    assert g["share_pct"] == 40
    assert g["share_severity"] == ""
    assert "40%" in g["line"]
    assert "live RR" not in g["line"]
    # Strip keeps theme + share; vs-other / lead sit in lean fold.
    assert "vs 3 other" not in g["line"]
    assert g["bit_core"] == g["line"]
    assert g["n_other"] == 3
    assert g["other_share_pct"] == 60
    assert g["other_share_severity"] == ""
    assert "vs 3 other · 60%" in g["lean"]
    assert g["vs_other_lead"] == "lead other · 60%"
    assert g["vs_other_lead_name"] == "other"
    assert g["vs_other_lead_pct"] == 60
    assert g["vs_other_sample_gap"] == ""
    assert "lead other · 60%" in g["lean"]
    assert "vs 3 other · 60% · lead other · 60%" in g["bit"]
    assert g["lean_warn"] is True
    assert g["lean_meta"].startswith("warn")


def test_listed_fund_overlap_shares_keep_live_tenth() -> None:
    """2/3 must print 66.7%, not whole 67%."""
    g = build_listed_fund_overlap_glance(["GLD", "4GLD.DE", "AAPL"])
    assert g["ready"] is True
    assert g["n_book"] == 3
    assert g["n_overlap"] == 2
    assert g["share_pct"] == 66.7
    assert g["share_severity"] == "hot"
    assert "hot · 66.7%" in g["line"]
    assert "67%" not in g["line"]
    assert g["other_share_pct"] == 33.3
    assert "vs 1 other · thin · 33.3%" in g["lean"]
    assert g["vs_other_lead"] == "lead overlap · 66.7%"
    assert g["vs_other_lead_pct"] == 66.7


def test_listed_fund_overlap_shares_keep_tiny_nonzero() -> None:
    """A real 2/5000 overlap share must not print quiet · 0%."""
    book = ["GLD", "4GLD.DE"] + [f"N{i}" for i in range(4998)]
    g = build_listed_fund_overlap_glance(book)
    assert g["ready"] is True
    assert g["n_book"] == 5000
    assert g["share_pct"] == 0.04
    assert g["share_severity"] == "quiet"
    assert "quiet · 0.04%" in g["line"]
    assert "0%" not in g["line"].replace("0.04%", "")


def test_listed_fund_overlap_glance_refuses_bool_name_cap() -> None:
    """True→1 must not invent a one-name theme strip via syms[:True]."""
    assert (
        _coerce_listed_fund_overlap_name_cap(True)
        == LISTED_FUND_OVERLAP_NAME_CAP
    )
    assert (
        _coerce_listed_fund_overlap_name_cap(False)
        == LISTED_FUND_OVERLAP_NAME_CAP
    )
    assert (
        _coerce_listed_fund_overlap_name_cap(0)
        == LISTED_FUND_OVERLAP_NAME_CAP
    )
    assert (
        _coerce_listed_fund_overlap_name_cap(None)
        == LISTED_FUND_OVERLAP_NAME_CAP
    )
    assert _coerce_listed_fund_overlap_name_cap(2) == 2

    # Curated gold theme has two names — bool ceilings must not collapse to 1.
    holdings = [
        {"symbol": "GLD"},
        {"symbol": "4GLD.DE"},
        {"symbol": "AAPL"},
        {"symbol": "MSFT"},
        {"symbol": "NVDA"},
    ]
    g_true = build_listed_fund_overlap_glance(holdings, symbols_n=True)
    assert g_true["ready"] is True
    assert g_true["count"] == 2
    assert g_true["n_overlap"] == 2
    assert "2 gold" in g_true["line"]
    assert "GLD" in g_true["line"]
    assert "4GLD.DE" in g_true["line"]
    assert "+1" not in g_true["line"]

    g_false = build_listed_fund_overlap_glance(holdings, symbols_n=False)
    assert "2 gold" in g_false["line"]
    assert "GLD" in g_false["line"]
    assert "4GLD.DE" in g_false["line"]

    g_short = build_listed_fund_overlap_glance(holdings, symbols_n=1)
    assert "2 gold" in g_short["line"]
    assert "GLD" in g_short["line"]
    assert "4GLD.DE" not in g_short["line"]
    assert "+1" in g_short["line"]
    # Absolute theme count stays full holdings, not the bit cap.
    assert g_short["count"] == 2
    assert g_short["n_overlap"] == 2


def test_coerce_listed_fund_overlap_line_chars_refuses_bool() -> None:
    """True→1 must not invent a one-char Funds strip; False must not wipe."""
    assert (
        _coerce_listed_fund_overlap_line_chars(True)
        == LISTED_FUND_OVERLAP_LINE_CHARS
    )
    assert (
        _coerce_listed_fund_overlap_line_chars(False)
        == LISTED_FUND_OVERLAP_LINE_CHARS
    )
    assert (
        _coerce_listed_fund_overlap_line_chars(0)
        == LISTED_FUND_OVERLAP_LINE_CHARS
    )
    assert (
        _coerce_listed_fund_overlap_line_chars(None)
        == LISTED_FUND_OVERLAP_LINE_CHARS
    )
    assert _coerce_listed_fund_overlap_line_chars(40) == 40


def test_clip_listed_fund_overlap_line_refuses_bool_ceiling() -> None:
    """True→1 must not invent bit_core[:True]; False must not wipe via [:False]."""
    long = "x" * 160
    assert len(long) > LISTED_FUND_OVERLAP_LINE_CHARS
    default = _clip_listed_fund_overlap_line(long)
    assert len(default) == LISTED_FUND_OVERLAP_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: LISTED_FUND_OVERLAP_LINE_CHARS - 1] + "…"
    assert _clip_listed_fund_overlap_line(long, True) == default
    assert _clip_listed_fund_overlap_line(long, False) == default
    assert _clip_listed_fund_overlap_line(long, 0) == default
    thin = _clip_listed_fund_overlap_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12
    assert _clip_listed_fund_overlap_line("short") == "short"
    assert _clip_listed_fund_overlap_line("") == ""
    assert _clip_listed_fund_overlap_line(None) == ""


def test_listed_fund_overlap_glance_refuses_bool_line_ceiling() -> None:
    """True→1 must not invent a one-char Funds strip via bit_core[:True]."""
    holdings = ["GLD", "4GLD.DE"]
    default = build_listed_fund_overlap_glance(holdings)
    assert default["ready"] is True
    clipped = default["line"]
    assert len(clipped) <= LISTED_FUND_OVERLAP_LINE_CHARS
    g_true = build_listed_fund_overlap_glance(holdings, line_n=True)
    assert g_true["line"] == clipped
    g_false = build_listed_fund_overlap_glance(holdings, line_n=False)
    assert g_false["line"] == clipped
    g_short = build_listed_fund_overlap_glance(holdings, line_n=8)
    assert g_short["line"].endswith("…")
    assert len(g_short["line"]) == 8
    # Absolute overlap count stays full holdings, not the line ceiling.
    assert g_short["count"] == 2
    assert g_short["n_overlap"] == 2


def test_listed_fund_overlap_glance_share_hot() -> None:
    g = build_listed_fund_overlap_glance(["GLD", "4GLD.DE"])
    assert g["ready"] is True
    assert g["share_pct"] == 100
    assert g["share_severity"] == "hot"
    assert "hot · 100%" in g["line"]
    assert g["n_other"] == 0
    assert g["other_share_pct"] == 0
    assert g["other_share_severity"] == "thin"
    assert "vs 0 other · thin · 0%" in g["lean"]
    assert "vs 0 other" not in g["line"]
    # Sole-side (all overlap) stays silent on ownership lead.
    assert g["vs_other_lead"] == ""
    assert g["vs_other_sample_gap"] == ""
    # Unknown Conc stays silent.
    assert g["vs_conc"] == ""
    assert g["concentration_warn"] is None


def test_listed_fund_overlap_glance_vs_conc_clash() -> None:
    g = build_listed_fund_overlap_glance(
        ["GLD", "4GLD.DE"], concentration_warn=False
    )
    assert g["ready"] is True
    assert g["share_severity"] == "hot"
    assert g["vs_conc"] == "clash · funds hot · Conc clear"
    assert g["vs_conc_warn"] is True
    assert "clash · funds hot · Conc clear" in g["lean"]
    assert "Conc clear" not in g["line"]
    assert "Conc" in g["lean_meta"]
    align = build_listed_fund_overlap_glance(
        ["GLD", "4GLD.DE"], concentration_warn=True
    )
    assert align["vs_conc"] == "align · funds hot · Conc warn"
    assert align["vs_conc_warn"] is False
    # Mid share stays silent on Conc even when Conc is known.
    mid = build_listed_fund_overlap_glance(
        [
            {"symbol": "GLD"},
            {"symbol": "4GLD.DE"},
            {"symbol": "AAPL"},
            {"symbol": "MSFT"},
            {"symbol": "NVDA"},
        ],
        concentration_warn=False,
    )
    assert mid["share_severity"] == ""
    assert mid["vs_conc"] == ""


def test_listed_fund_overlap_glance_share_quiet() -> None:
    book = ["GLD", "4GLD.DE", "AAPL", "MSFT", "NVDA", "META", "AMZN", "TSLA"]
    g = build_listed_fund_overlap_glance(book)
    assert g["ready"] is True
    assert g["n_book"] == 8
    assert g["n_overlap"] == 2
    assert g["share_pct"] == 25
    assert g["share_severity"] == "quiet"
    assert "quiet · 25%" in g["line"]
    assert g["n_other"] == 6
    assert g["other_share_pct"] == 75
    assert g["other_share_severity"] == "strong"
    assert "vs 6 other · strong · 75%" in g["lean"]
    assert g["vs_other_lead"] == "lead other · 75%"
    assert g["vs_other_lead_name"] == "other"
    assert "lead other · 75%" in g["lean"]
    assert "lead other" not in g["line"]


def test_listed_fund_overlap_glance_vs_other_tied() -> None:
    g = build_listed_fund_overlap_glance(
        ["GLD", "4GLD.DE", "AAPL", "MSFT"]
    )
    assert g["ready"] is True
    assert g["n_overlap"] == 2
    assert g["n_other"] == 2
    assert g["vs_other_lead"] == ""
    assert g["vs_other_sample_gap"] == "overlap/other tied"
    assert "overlap/other tied" in g["lean"]
    assert "overlap/other tied" not in g["line"]


def test_listed_fund_overlap_glance_multi_theme() -> None:
    g = build_listed_fund_overlap_glance(
        ["SPY", "SXR8.DE", "GLD", "4GLD.DE"]
    )
    assert g["ready"] is True
    assert "US equity" in g["line"]
    assert "gold" in g["line"]
    assert set(g["themes"]) == {"us_equity", "gold"}
    assert g["n_overlap"] == 4
    assert g["share_pct"] == 100
    assert g["share_severity"] == "hot"
    assert "hot · 100%" in g["line"]
    assert g["n_other"] == 0
    assert g["other_share_severity"] == "thin"
    assert "vs 0 other · thin · 0%" in g["lean"]
    assert g["vs_other_lead"] == ""
    assert g["vs_other_sample_gap"] == ""


def test_listed_fund_overlap_glance_speaks_live_rr_when_marked() -> None:
    """Holdings already print live RR; Funds cannot hide that band."""
    marked = [
        {
            "symbol": "SPY",
            "marked": True,
            "unrealized_pct": 1.8,
            "kind": "stock",
        },
        {
            "symbol": "SXR8.DE",
            "marked": True,
            "unrealized_pct": 2.8,
            "kind": "stock",
        },
        {"symbol": "VWCE.DE", "marked": True, "unrealized_pct": 2.8, "kind": "stock"},
        {"symbol": "4GLD.DE", "marked": True, "unrealized_pct": -3.9, "kind": "stock"},
        {"symbol": "ETH-USD", "marked": True, "unrealized_pct": -0.4, "kind": "crypto"},
    ]
    g = build_listed_fund_overlap_glance(marked)
    assert g["ready"] is True
    assert "SXR8.DE · live RR thin" in g["line"]
    assert "SPY · live RR thin" in g["line"]
    assert len(g["line"]) <= LISTED_FUND_OVERLAP_LINE_CHARS
    silent = build_listed_fund_overlap_glance(
        [{"symbol": "SPY"}, {"symbol": "SXR8.DE"}, {"symbol": "VWCE.DE"}]
    )
    assert "live RR" not in silent["line"]
    unmarked = build_listed_fund_overlap_glance(
        [{**row, "marked": False} for row in marked]
    )
    assert "live RR" not in unmarked["line"]
    inferred = build_listed_fund_overlap_glance(
        [
            {"symbol": "SPY", "unrealized_pct": 1.8, "kind": "stock"},
            {"symbol": "SXR8.DE", "unrealized_pct": 2.8, "kind": "stock"},
        ]
    )
    assert "live RR" not in inferred["line"]


def test_listed_fund_overlap_live_marks_speak_on_desk_and_charts(
    tmp_path: Path,
) -> None:
    """Scan-marked SPY/SXR8 Funds glance must speak Book live RR."""
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "cash": 5000,
                "initial_cash": 10000,
                "holdings": {"SPY": 1, "SXR8.DE": 1, "VWCE.DE": 1},
                "avg_buy_price": {"SPY": 723.6, "SXR8.DE": 726.28, "VWCE.DE": 167.46},
                "total_fees_paid": 0,
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    arch = tmp_path / "archive"
    arch.mkdir()
    payload = {
        "scan_time": "2026-12-30T02:00:00Z",
        "listed_funds": [
            {"symbol": "SPY", "price": 736.27, "theme": "us_equity"},
            {"symbol": "SXR8.DE", "price": 751.32, "theme": "us_equity"},
            {"symbol": "VWCE.DE", "price": 172.16, "theme": "world_equity"},
        ],
        "recommendations": [],
        "crypto_leaders": [],
        "stock_breakouts": [],
    }
    (arch / "opportunities_latest.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    g = snap["listed_fund_overlap_glance"]
    assert g["ready"] is True
    assert "SPY · live RR thin" in g["line"]
    assert "SXR8.DE · live RR thin" in g["line"]
    from openbb_backend.charts import load_chart_payload

    charts = load_chart_payload(tmp_path)["listed_fund_overlap_glance"]
    assert "SPY · live RR thin" in charts["line"]
    assert "SXR8.DE · live RR thin" in charts["line"]


def test_listed_fund_overlap_in_snapshot(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 50000, "initial_cash": 100000, "holdings": '
        '{"GLD": 10, "4GLD.DE": 5}, "avg_buy_price": {"GLD": 180, '
        '"4GLD.DE": 50}, "total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    g = snap["listed_fund_overlap_glance"]
    assert g["ready"] is True
    assert g["theme"] == "gold"
    assert "GLD" in g["line"]
    # Cost-only snapshot has no scan mark — do not invent live RR.
    assert "live RR" not in g["line"]
    # Hot theme share + Conc clear (small lots vs cash) → clash under lean.
    assert g["share_severity"] == "hot"
    conc = snap["concentration_glance"]
    assert conc["warn"] is False
    assert g["vs_conc"] == "clash · funds hot · Conc clear"
    assert "clash · funds hot · Conc clear" in g["lean"]
    # Conc lean speak-both-sides: same clash under Conc (primary line quiet).
    assert conc["vs_funds"] == "clash · funds hot · Conc clear"
    assert conc["lean"] == conc["vs_funds"]
    assert conc["lean_warn"] is True
    assert "Funds" in conc["lean_meta"]
    assert "funds hot" not in conc["line"]


def test_listed_fund_overlap_in_chart_payload(tmp_path) -> None:
    from openbb_backend.charts import load_chart_payload

    (tmp_path / "portfolio.json").write_text(
        '{"cash": 50000, "initial_cash": 100000, "holdings": '
        '{"SPY": 1, "SXR8.DE": 1}, "avg_buy_price": {"SPY": 400, '
        '"SXR8.DE": 500}, "total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    payload = load_chart_payload(tmp_path)
    g = payload["listed_fund_overlap_glance"]
    assert g["ready"] is True
    assert g["theme"] == "us_equity"
    assert "US equity" in g["line"]
    assert "live RR" not in g["line"]
    assert g["share_severity"] == "hot"
    conc = payload["concentration_glance"]
    assert conc["warn"] is False
    assert g["vs_conc"] == "clash · funds hot · Conc clear"
    assert conc["lean"] == "clash · funds hot · Conc clear"
    assert conc["lean_warn"] is True


NOW = datetime(2026, 12, 22, 5, 0, tzinfo=timezone.utc)


def _write_dec16_fund_overlap_book(root: Path) -> None:
    """16 Dec book still held SPY+SXR8.DE; later sold SXR8.DE."""
    rows = [
        {
            "type": "BUY",
            "timestamp": "2026-11-30 14:34:21",
            "symbol": "VWCE.DE",
            "quantity": 54.57,
            "price": 167.46,
        },
        {
            "type": "BUY",
            "timestamp": "2026-11-30 14:34:21",
            "symbol": "SXR8.DE",
            "quantity": 11.32,
            "price": 726.28,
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
            "timestamp": "2026-12-16 21:37:09",
            "symbol": "BTC-USD",
            "quantity": 0.15,
            "price": 44028.73,
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-19 01:08:18",
            "symbol": "SXR8.DE",
            "quantity": 11.32,
            "price": 730.0,
        },
    ]
    (root / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )


def test_scan_log_fund_overlap_uses_that_scan_book_not_live(
    tmp_path: Path,
) -> None:
    """A 16 Dec archive must not inherit today's silent Funds strip."""
    _write_dec16_fund_overlap_book(tmp_path)
    live = build_listed_fund_overlap_glance(
        [{"symbol": "VWCE.DE"}, {"symbol": "SPY"}, {"symbol": "4GLD.DE"}]
    )
    day = build_scan_log_listed_fund_overlap_glance(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
    )
    assert live["ready"] is False
    assert day["ready"] is True
    assert day["theme"] == "us_equity"
    assert "SPY" in str(day.get("line") or "")
    assert "SXR8.DE" in str(day.get("line") or "")
    assert "US equity" in str(day.get("line") or "")
    assert "live RR" not in str(day.get("line") or "")


def test_scan_log_fund_overlap_keeps_live_glance_on_today(
    tmp_path: Path,
) -> None:
    live = {
        "ready": True,
        "tone": "warn",
        "line": "2 US equity · SPY · SXR8.DE · 40%",
        "theme": "us_equity",
        "warn": True,
    }
    got = build_scan_log_listed_fund_overlap_glance(
        tmp_path,
        "2026-12-22",
        scan_time="2026-12-22T03:28:31Z",
        live_glance=live,
        now=NOW,
    )
    assert got["line"] == live["line"]
    assert got["theme"] == "us_equity"


def test_scan_log_fund_overlap_missing_clock_does_not_invent_live(
    tmp_path: Path,
) -> None:
    live = build_listed_fund_overlap_glance(
        [{"symbol": "SPY"}, {"symbol": "SXR8.DE"}]
    )
    got = build_scan_log_listed_fund_overlap_glance(
        tmp_path,
        "2026-12-16",
        scan_time=None,
        body="no generated stamp",
        live_glance=live,
        now=NOW,
    )
    assert got["ready"] is True
    assert "missing" in str(got.get("line") or "")
    assert "SPY" not in str(got.get("line") or "")
    missing_day = build_scan_log_listed_fund_overlap_glance(
        tmp_path,
        True,
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
    )
    assert "missing" in str(missing_day.get("line") or "")
    assert "SXR8.DE" not in str(missing_day.get("line") or "")

