"""Screener ATR display-only honesty glance (not live stops)."""

from __future__ import annotations

import json

from openbb_backend.charts import load_chart_payload
from datetime import datetime, timezone

from openbb_backend.desk import (
    ATR_DISPLAY_LINE_CHARS,
    _clip_atr_display_line,
    _coerce_atr_display_line_chars,
    build_atr_display_glance,
    build_scan_log_atr_display_glance,
    load_desk_snapshot,
)
from stock_checker.atr_risk import DEFAULT_ATR_MULT
from stock_checker.exit_policy import DEFAULT_STOP_LOSS_PCT, DEFAULT_TAKE_PROFIT_PCT


def test_coerce_atr_display_line_chars_refuses_bool() -> None:
    """True→1 must not invent a one-char ATR strip; False must not wipe."""
    assert _coerce_atr_display_line_chars(True) == ATR_DISPLAY_LINE_CHARS
    assert _coerce_atr_display_line_chars(False) == ATR_DISPLAY_LINE_CHARS
    assert _coerce_atr_display_line_chars(0) == ATR_DISPLAY_LINE_CHARS
    assert _coerce_atr_display_line_chars(None) == ATR_DISPLAY_LINE_CHARS
    assert _coerce_atr_display_line_chars(40) == 40


def test_clip_atr_display_line_refuses_bool_ceiling() -> None:
    """True→1 must not invent line[:True]; False must not wipe via [:False]."""
    long = "x" * 120
    assert len(long) > ATR_DISPLAY_LINE_CHARS
    default = _clip_atr_display_line(long)
    assert len(default) == ATR_DISPLAY_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: ATR_DISPLAY_LINE_CHARS - 1] + "…"
    assert _clip_atr_display_line(long, True) == default
    assert _clip_atr_display_line(long, False) == default
    assert _clip_atr_display_line(long, 0) == default
    thin = _clip_atr_display_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12


def test_atr_display_glance_refuses_bool_line_ceiling() -> None:
    """line_n=True must not invent a one-char strip; False must not wipe."""
    g = build_atr_display_glance()
    g_bool = build_atr_display_glance(line_n=True)
    g_false = build_atr_display_glance(line_n=False)
    assert g_bool["line"] == g["line"]
    assert g_false["line"] == g["line"]
    assert len(g["line"]) <= ATR_DISPLAY_LINE_CHARS
    g_short = build_atr_display_glance(line_n=12)
    assert len(g_short["line"]) == 12
    assert g_short["line"].endswith("…")
    assert g_short["line"].startswith("TP/SL live")


def test_atr_display_glance_ready() -> None:
    g = build_atr_display_glance()
    assert g["ready"] is True
    assert g["tone"] == "display"
    assert g["live_atr_stops"] is False
    assert g["vol_total"] == 0
    assert g["vol_missing"] == 0
    assert g["atr_mult"] == float(DEFAULT_ATR_MULT)
    assert g["take_profit_pct"] == float(DEFAULT_TAKE_PROFIT_PCT)
    assert g["stop_loss_pct"] == float(DEFAULT_STOP_LOSS_PCT)
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert g["line"].count("TP/SL live") == 1
    assert "display only" in g["line"]
    assert "not ATR" in g["line"]
    assert f"~{DEFAULT_ATR_MULT:g}×" in g["line"]
    assert f"+{DEFAULT_TAKE_PROFIT_PCT:g}%" in g["line"]
    assert f"-{DEFAULT_STOP_LOSS_PCT:g}%" in g["line"]
    assert f"−{DEFAULT_STOP_LOSS_PCT:g}%" not in g["line"]


def test_atr_display_glance_preserve_defensive() -> None:
    """ATR notes / soft n/a ≠ freeze — speak TP/SL live (tradermonty peer)."""
    g = build_atr_display_glance()
    assert g["defensive_exits_live"] is True
    assert g["live_atr_stops"] is False
    assert g["line"].startswith("TP/SL live")
    assert g["line"].count("TP/SL live") == 1
    missing = build_atr_display_glance(
        [
            {"risk_note": "stop atr €100 (−5%) · tgt +20% · R:R 4.0 (ok)"},
            {"risk_note": "risk n/a"},
        ]
    )
    assert missing["defensive_exits_live"] is True
    assert missing["tone"] == "warn"
    assert missing["line"].startswith("TP/SL live")
    assert "1 soft n/a" in missing["line"]
    assert missing["line"].count("TP/SL live") == 1
    # Thin clip still keeps the preserve-defensive bit early.
    thin = build_atr_display_glance(line_n=20)
    assert thin["defensive_exits_live"] is True
    assert thin["line"].startswith("TP/SL live")
    assert len(thin["line"]) == 20


def test_atr_display_glance_bool_vol_counts_refused(monkeypatch) -> None:
    """tradermonty #700/#655/#812: bool coverage must not invent 1/1 with vol."""
    import stock_checker.atr_risk as atr_mod

    monkeypatch.setattr(
        atr_mod,
        "atr_vol_coverage",
        lambda _rows: {"total": True, "with_vol": True, "missing": False},
    )
    g = build_atr_display_glance([{"risk_note": "x"}])
    assert g["vol_total"] == 0
    assert g["vol_with"] == 0
    assert g["vol_missing"] == 0
    assert g["tone"] == "display"
    assert "with vol" not in g["line"]


def test_atr_display_glance_vol_coverage() -> None:
    g = build_atr_display_glance(
        [
            {"risk_note": "stop atr €100 (−5%) · tgt +20% · R:R 4.0 (ok)"},
            {"risk_note": "risk n/a"},
            {"risk_note": "stop swing €90 (−4%) · tgt +20%"},
        ]
    )
    assert g["vol_total"] == 3
    assert g["vol_with"] == 2
    assert g["vol_missing"] == 1
    assert g["tone"] == "warn"
    assert "2/3 with vol" in g["line"]
    assert "1 soft n/a" in g["line"]
    assert "not ATR" in g["line"]
    assert g["live_atr_stops"] is False
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")

    all_ok = build_atr_display_glance(
        [{"risk_note": "stop atr €10 (−4%) · tgt +20%"}]
    )
    assert all_ok["tone"] == "display"
    assert all_ok["vol_missing"] == 0
    assert "1/1 with vol" in all_ok["line"]
    assert "soft n/a" not in all_ok["line"]


def test_atr_display_glance_in_snapshot(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    arch = tmp_path / "archive"
    arch.mkdir()
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "crypto_leaders": [
                    {"symbol": "BTC-USD", "risk_note": "risk n/a"},
                ],
                "stock_breakouts": [
                    {
                        "symbol": "AAPL",
                        "risk_note": "stop atr €100 (−5%) · tgt +20%",
                    },
                ],
                "recommendations": [],
            }
        ),
        encoding="utf-8",
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    g = snap["atr_display_glance"]
    assert g["ready"] is True
    assert g["live_atr_stops"] is False
    assert g["defensive_exits_live"] is True
    assert g["vol_total"] == 2
    assert g["vol_with"] == 1
    assert g["vol_missing"] == 1
    assert g["line"].startswith("TP/SL live")
    assert "1/2 with vol" in g["line"]


def test_atr_display_glance_in_chart_payload(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    g = load_chart_payload(tmp_path)["atr_display_glance"]
    assert g["ready"] is True
    assert g["live_atr_stops"] is False
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert "not ATR" in g["line"]


def test_atr_display_glance_parity_templates() -> None:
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
        assert "atr_display_glance" in text, name
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert "renderAtrDisplayGlance" in charts_js
    assert "atr_display_glance" in charts_js
    assert 'document.querySelector("section.atr-display-glance")' in charts_js


def test_charts_atr_counts_recommendation_without_risk_note(tmp_path) -> None:
    """A published rec with no note key is soft n/a, not a quieter Charts denom."""
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    arch = tmp_path / "archive"
    arch.mkdir()
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "crypto_leaders": [
                    {
                        "symbol": "BTC-USD",
                        "risk_note": "stop atr €100 (−5%) · tgt +20%",
                    },
                ],
                "stock_breakouts": [
                    {
                        "symbol": "AAPL",
                        "risk_note": "stop atr €10 (−3%) · tgt +20%",
                    },
                ],
                "recommendations": [
                    {"symbol": "BTC-USD", "strategy": "momentum"},
                    {
                        "symbol": "AAPL",
                        "risk_note": "stop atr €10 (−3%) · tgt +20%",
                    },
                ],
                "listed_funds": [
                    {
                        "symbol": "SPY",
                        "risk_note": "risk n/a (stop ≥ entry)",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    chart = load_chart_payload(tmp_path)
    desk_g = snap["atr_display_glance"]
    chart_g = chart["atr_display_glance"]
    assert desk_g["vol_total"] == 5
    assert desk_g["vol_with"] == 3
    assert desk_g["vol_missing"] == 2
    assert "3/5 with vol" in desk_g["line"]
    assert "2 soft n/a" in desk_g["line"]
    assert chart_g["line"] == desk_g["line"]
    assert "3/4 with vol" not in chart_g["line"]


def test_scan_log_atr_glance_hides_later_live_coverage() -> None:
    """A Friday archive must not inherit Monday's live ATR vol coverage."""
    now = datetime(2026, 12, 21, 8, 20, tzinfo=timezone.utc)
    live = build_atr_display_glance(
        [
            {"symbol": "ETH-USD", "risk_note": "stop atr €100 (−5%) · tgt +20%"},
            {"symbol": "BTC-USD", "risk_note": "stop atr €200 (−6%) · tgt +20%"},
            {"symbol": "PG", "risk_note": "stop swing €10 (−3%) · tgt +20%"},
            {"symbol": "NTSK", "risk_note": "stop swing €20 (−4%) · tgt +20%"},
            {"symbol": "SPY", "risk_note": "risk n/a (stop ≥ entry)"},
            {"symbol": "SXR8.DE", "risk_note": "risk n/a (stop ≥ entry)"},
            {"symbol": "VWCE.DE", "risk_note": "risk n/a (stop ≥ entry)"},
            {"symbol": "4GLD.DE", "risk_note": "risk n/a (stop ≥ entry)"},
            {"symbol": "XAD6.DE", "risk_note": "risk n/a (stop ≥ entry)"},
            {"symbol": "GLD", "risk_note": "risk n/a (stop ≥ entry)"},
            {"symbol": "SLV", "risk_note": "risk n/a (stop ≥ entry)"},
            {"symbol": "ETH-USD", "risk_note": ""},
            {"symbol": "AAPL", "risk_note": "stop atr €50 (−2%) · tgt +20%"},
            {"symbol": "MSFT", "risk_note": "stop atr €60 (−2%) · tgt +20%"},
            {"symbol": "SAP.DE", "risk_note": "risk n/a (stop ≥ entry)"},
            {"symbol": "SIE.DE", "risk_note": "risk n/a (stop ≥ entry)"},
        ]
    )
    assert "6/16 with vol" in live["line"]
    assert "10 soft n/a" in live["line"]
    friday_doc = {
        "scan_time": "2026-12-18T23:49:10Z",
        "crypto_leaders": [
            {
                "symbol": "ETH-USD",
                "risk_note": "stop atr €1249 (−17%) · tgt +20%",
            },
            {
                "symbol": "BTC-USD",
                "risk_note": "stop atr €40764 (−11%) · tgt +20%",
            },
        ],
        "stock_breakouts": [
            {
                "symbol": "LFTO",
                "risk_note": "stop swing €30 (−10%) · tgt +20%",
            },
            {
                "symbol": "QIA.DE",
                "risk_note": "stop atr €45 (−0.7%) · tgt +20%",
            },
        ],
        "recommendations": [
            {"symbol": "ETH-USD", "strategy": "momentum", "reasoning": "leader"},
            {
                "symbol": "LFTO",
                "strategy": "breakout",
                "risk_note": "stop swing €30 (−10%) · tgt +20%",
            },
            {
                "symbol": "QIA.DE",
                "strategy": "breakout",
                "risk_note": "stop atr €45 (−0.7%) · tgt +20%",
            },
            {
                "symbol": "SXR8.DE",
                "strategy": "fund",
                "risk_note": "risk n/a (stop ≥ entry)",
            },
            {
                "symbol": "VWCE.DE",
                "strategy": "fund",
                "risk_note": "risk n/a (stop ≥ entry)",
            },
            {
                "symbol": "MSFT",
                "strategy": "breakout",
                "risk_note": "stop atr €60 (−2%) · tgt +20%",
            },
        ],
        "listed_funds": [
            {"symbol": "SXR8.DE", "risk_note": "risk n/a (stop ≥ entry)"},
            {"symbol": "VWCE.DE", "risk_note": "risk n/a (stop ≥ entry)"},
            {"symbol": "SPY", "risk_note": "risk n/a (stop ≥ entry)"},
            {"symbol": "4GLD.DE", "risk_note": "risk n/a (stop ≥ entry)"},
            {"symbol": "XAD6.DE", "risk_note": "risk n/a (stop ≥ entry)"},
            {"symbol": "GLD", "risk_note": "risk n/a (stop ≥ entry)"},
            {"symbol": "SLV", "risk_note": "risk n/a (stop ≥ entry)"},
        ],
    }
    friday = build_scan_log_atr_display_glance(
        friday_doc,
        scan_time="2026-12-18T23:49:10Z",
        now=now,
        live_glance=live,
    )
    assert "7/17 with vol" in friday["line"]
    assert "10 soft n/a" in friday["line"]
    assert "6/16 with vol" not in friday["line"]
    assert friday["line"] != live["line"]
    today = build_scan_log_atr_display_glance(
        friday_doc,
        scan_time="2026-12-21T08:19:11Z",
        now=now,
        live_glance=live,
    )
    assert today["line"] == live["line"]
    body_only = build_scan_log_atr_display_glance(
        None,
        body="Generated: 2026-12-18T23:49:10Z\n",
        now=now,
        live_glance=live,
    )
    assert body_only["line"] == "ATR stamp missing"
    missing = build_scan_log_atr_display_glance(
        friday_doc, scan_time=True, body="no clock", now=now, live_glance=live
    )
    assert missing["line"] == "ATR clock missing"
    assert "6/16" not in missing["line"]


def test_scan_log_page_atr_hides_live_coverage(tmp_path, monkeypatch) -> None:
    """Live ATR vol coverage must not sit beside a Friday archive."""
    from starlette.testclient import TestClient

    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    arch = tmp_path / "archive"
    arch.mkdir()
    today_doc = {
        "scan_time": "2026-12-21T08:19:11Z",
        "crypto_leaders": [
            {
                "symbol": "ETH-USD",
                "risk_note": "stop atr €100 (−5%) · tgt +20%",
            }
        ],
        "stock_breakouts": [],
        "recommendations": [],
        "listed_funds": [
            {
                "symbol": "SPY",
                "risk_note": "risk n/a (stop ≥ entry)",
            }
        ],
    }
    (arch / "opportunities_20261221_081911.json").write_text(
        json.dumps(today_doc), encoding="utf-8"
    )
    (arch / "opportunities_latest.json").write_text(
        json.dumps(today_doc), encoding="utf-8"
    )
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
                "crypto_leaders": [
                    {
                        "symbol": "BTC-USD",
                        "risk_note": "stop atr €200 (−6%) · tgt +20%",
                    }
                ],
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
    atr = page.text.split('id="scan-log-atr-h"', 1)[1].split("</section>", 1)[0]
    body = atr.split("atr-display-glance-body", 1)[1].split("</span>", 1)[0]
    assert "1/1 with vol" in body
    assert "1/2 with vol" not in body
    assert "this day's scan" in page.text
    live = TestClient(backend.app).get("/desk")
    assert live.status_code == 200
    assert "1/2 with vol" in live.text
    assert "1/1 with vol" not in live.text
