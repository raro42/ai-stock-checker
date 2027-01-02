"""Fee allowance honesty glance (portfolio AI / Revolut free legs; display only)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from openbb_backend.charts import load_chart_payload
from openbb_backend.desk import (
    FEE_ALLOWANCE_LINE_CHARS,
    _clip_fee_allowance_line,
    _coerce_fee_allowance_line_chars,
    build_fee_allowance_glance,
    build_scan_log_fee_allowance_glance,
    load_desk_snapshot,
)


def test_fee_allowance_parity_templates() -> None:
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
        assert "fee_allowance_glance" in text, name
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert "renderFeeAllowanceGlance" in charts_js
    assert "fee_allowance_glance" in charts_js
    assert 'document.querySelector("section.fee-allowance-glance")' in charts_js
    charts_html = (root / "desk_charts.html").read_text(encoding="utf-8")
    assert '"charts-fee-allowance-h"' in charts_html


def test_fee_allowance_glance_empty() -> None:
    missing = build_fee_allowance_glance(None)
    assert missing["ready"] is False
    assert missing["defensive_exits_live"] is False
    g = build_fee_allowance_glance({})
    assert g["ready"] is True
    assert g["tone"] == "none"
    assert g["crypto_modeled"] is False
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert "crypto fees not modeled" in g["line"]
    # Empty runtime still defaults Revolut Std paid schedule (coerce_fee_preset).
    assert g["paid_min_eur"] == 1.0
    assert g["paid_rate_pct"] == 0.25
    assert "≥€1 · 0.25%" in g["line"]


def test_fee_allowance_glance_refuses_bool_counts() -> None:
    """tradermonty #700/#655: int(True)→1 free leg / used must not invent quota."""
    g = build_fee_allowance_glance(
        {
            "fee_preset": "revolut_standard",
            "free_legs_per_month": True,
            "fee_allowance_remaining": True,
            "fee_allowance_used": False,
            "fee_allowance_month": "2026-11",
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "none"
    assert g["free_legs"] == 0
    assert g["remaining"] == 0
    assert g["used"] == 0
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert "no free legs" in g["line"]
    assert "≥€1 · 0.25%" in g["line"]


def test_fee_allowance_glance_open() -> None:
    g = build_fee_allowance_glance(
        {
            "fee_preset": "revolut_standard",
            "free_legs_per_month": 1,
            "fee_allowance_remaining": 1,
            "fee_allowance_used": 0,
            "fee_allowance_month": "2026-09",
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "open"
    assert g["remaining"] == 1
    assert g["free_legs"] == 1
    assert g["paid_min_eur"] == 1.0
    assert g["paid_rate_pct"] == 0.25
    assert g["defensive_exits_live"] is False
    assert "TP/SL" not in g["line"]
    assert "1/1 free left" in g["line"]
    assert "2026-09" in g["line"]
    assert "then ≥€1 · 0.25%" in g["line"]
    assert "Revolut Std" in g["line"]
    assert "crypto not modeled" in g["line"]


def test_fee_allowance_glance_spent() -> None:
    g = build_fee_allowance_glance(
        {
            "fee_preset": "revolut_plus",
            "free_legs_per_month": 3,
            "fee_allowance_remaining": 0,
            "fee_allowance_used": 3,
            "fee_allowance_month": "2026-09",
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "spent"
    assert g["remaining"] == 0
    assert g["paid_min_eur"] == 1.0
    assert g["paid_rate_pct"] == 0.25
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert g["line"].count("TP/SL live") == 1
    assert "0/3 free left" in g["line"]
    # Spent must speak paid €·% — bare "paid legs" hid the schedule.
    assert "then paid ≥€1 · 0.25%" in g["line"]
    assert "paid legs" not in g["line"]
    assert "crypto fees not modeled" in g["line"]


def test_fee_allowance_glance_ultra_paid_rate() -> None:
    g = build_fee_allowance_glance(
        {
            "fee_preset": "revolut_ultra",
            "free_legs_per_month": 10,
            "fee_allowance_remaining": 0,
            "fee_allowance_used": 10,
            "fee_allowance_month": "2026-09",
        }
    )
    assert g["tone"] == "spent"
    assert g["paid_rate_pct"] == 0.12
    assert g["paid_min_eur"] == 1.0
    assert "then paid ≥€1 · 0.12%" in g["line"]


def test_fee_allowance_glance_spot_like_no_floor() -> None:
    g = build_fee_allowance_glance(
        {
            "fee_preset": "binance_like",
            "free_legs_per_month": 0,
            "fee_allowance_used": 0,
        }
    )
    assert g["tone"] == "none"
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert g["paid_min_eur"] == 0.0
    assert g["paid_rate_pct"] == 0.1
    assert "≥€" not in g["line"]
    assert "0.1%" in g["line"]
    assert "Spot-like" in g["line"]


def test_fee_allowance_glance_custom_paid_schedule() -> None:
    g = build_fee_allowance_glance(
        {
            "fee_preset": "custom",
            "commission_rate": 0.002,
            "commission_min_eur": 2.0,
            "free_legs_per_month": 1,
            "fee_allowance_remaining": 0,
            "fee_allowance_used": 1,
            "fee_allowance_month": "2026-09",
        }
    )
    assert g["tone"] == "spent"
    assert g["paid_rate_pct"] == 0.2
    assert g["paid_min_eur"] == 2.0
    assert "then paid ≥€2 · 0.2%" in g["line"]


def test_fee_allowance_glance_custom_refuses_bool_rates() -> None:
    """True→€1 / True→100% must not invent a custom paid schedule."""
    g = build_fee_allowance_glance(
        {
            "fee_preset": "custom",
            "commission_rate": True,
            "commission_min_eur": True,
            "free_legs_per_month": 0,
        }
    )
    assert g["tone"] == "none"
    assert g["paid_rate"] is None
    assert g["paid_min_eur"] is None
    assert "≥€" not in g["line"]
    assert "Custom" in g["line"]


def test_fee_allowance_glance_derives_remaining() -> None:
    g = build_fee_allowance_glance(
        {
            "fee_preset": "revolut_ultra",
            "free_legs_per_month": 10,
            "fee_allowance_used": 2,
            "fee_allowance_month": "2026-09",
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "open"
    assert g["remaining"] == 8
    assert g["defensive_exits_live"] is False
    assert "TP/SL" not in g["line"]
    assert "8/10 free left" in g["line"]
    assert "then ≥€1 · 0.12%" in g["line"]


def test_fee_allowance_glance_in_snapshot(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0, "free_legs_per_month": 1, '
        '"fee_allowance_used": 0, "fee_allowance_month": "2026-09"}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    g = snap["fee_allowance_glance"]
    assert g["ready"] is True
    assert g["crypto_modeled"] is False
    assert "free" in g["line"].lower() or "no free" in g["line"].lower()


def test_fee_allowance_glance_in_chart_payload(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0, "free_legs_per_month": 1, '
        '"fee_allowance_used": 0, "fee_allowance_month": "2026-09"}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    g = load_chart_payload(tmp_path)["fee_allowance_glance"]
    assert g["ready"] is True
    assert g["crypto_modeled"] is False
    assert "free" in g["line"].lower() or "no free" in g["line"].lower()


def test_clip_fee_allowance_line_refuses_bool_ceiling() -> None:
    """True→1 must not invent line[:True]; False must not wipe via [:False]."""
    long = "x" * 120
    assert len(long) > FEE_ALLOWANCE_LINE_CHARS
    default = _clip_fee_allowance_line(long)
    assert len(default) == FEE_ALLOWANCE_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: FEE_ALLOWANCE_LINE_CHARS - 1] + "…"
    assert _clip_fee_allowance_line(long, True) == default
    assert _clip_fee_allowance_line(long, False) == default
    assert _clip_fee_allowance_line(long, 0) == default
    assert _coerce_fee_allowance_line_chars(True) == FEE_ALLOWANCE_LINE_CHARS
    assert _coerce_fee_allowance_line_chars(False) == FEE_ALLOWANCE_LINE_CHARS
    thin = _clip_fee_allowance_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12


def test_fee_allowance_glance_refuses_bool_line_ceiling() -> None:
    """line_n=True must not invent a one-char strip; False must not wipe."""
    runtime = {
        "fee_preset": "revolut_standard",
        "free_legs_per_month": 1,
        "fee_allowance_remaining": 1,
        "fee_allowance_used": 0,
        "fee_allowance_month": "2026-09",
    }
    g = build_fee_allowance_glance(runtime)
    g_bool = build_fee_allowance_glance(runtime, line_n=True)
    g_false = build_fee_allowance_glance(runtime, line_n=False)
    assert g_bool["line"] == g["line"]
    assert g_false["line"] == g["line"]
    assert len(g["line"]) <= FEE_ALLOWANCE_LINE_CHARS
    assert "1/1 free left" in g["line"]
    assert g["defensive_exits_live"] is False


def test_fee_allowance_glance_preserve_defensive() -> None:
    """Quota gone ≠ freeze — speak TP/SL live (fee-burn peer). Open stays calm."""
    spent = build_fee_allowance_glance(
        {
            "fee_preset": "revolut_standard",
            "free_legs_per_month": 3,
            "fee_allowance_remaining": 0,
            "fee_allowance_used": 3,
            "fee_allowance_month": "2026-09",
        }
    )
    assert spent["defensive_exits_live"] is True
    assert spent["line"].startswith("TP/SL live")
    assert spent["line"].count("TP/SL live") == 1
    assert "0/3 free left" in spent["line"]
    assert len(spent["line"]) <= FEE_ALLOWANCE_LINE_CHARS
    thin = build_fee_allowance_glance(
        {
            "fee_preset": "revolut_standard",
            "free_legs_per_month": 3,
            "fee_allowance_remaining": 0,
            "fee_allowance_used": 3,
            "fee_allowance_month": "2026-09",
        },
        line_n=20,
    )
    assert thin["defensive_exits_live"] is True
    assert thin["line"].startswith("TP/SL live")
    assert len(thin["line"]) == 20
    none = build_fee_allowance_glance(
        {
            "fee_preset": "revolut_standard",
            "free_legs_per_month": 0,
            "fee_allowance_used": 0,
        }
    )
    assert none["defensive_exits_live"] is True
    assert none["line"].startswith("TP/SL live")
    assert "no free legs" in none["line"]
    open_g = build_fee_allowance_glance(
        {
            "fee_preset": "revolut_standard",
            "free_legs_per_month": 1,
            "fee_allowance_remaining": 1,
            "fee_allowance_used": 0,
            "fee_allowance_month": "2026-09",
        }
    )
    assert open_g["defensive_exits_live"] is False
    assert "TP/SL" not in open_g["line"]


_FEE_RUNTIME = {
    "fee_preset": "revolut_standard",
    "commission_rate": 0.0025,
    "commission_min_eur": 1.0,
    "free_legs_per_month": 1,
    "fee_allowance_used": 1,
    "fee_allowance_remaining": 0,
    "fee_allowance_month": "2027-01",
}


def _write_dec_allowance_book(root: Path) -> None:
    rows = [
        {
            "type": "SELL",
            "timestamp": "2026-12-03 11:10:52",
            "symbol": "BTC-USD",
            "quantity": 0.17,
            "price": 52905.5,
            "commission": 0.0,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-16 21:37:09",
            "symbol": "BTC-USD",
            "quantity": 0.15,
            "price": 44000.0,
            "commission": 16.5,
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-19 01:08:18",
            "symbol": "BTC-USD",
            "quantity": 0.15,
            "price": 45000.0,
            "commission": 16.9,
        },
        {
            "type": "BUY",
            "timestamp": "2027-01-02 12:00:00",
            "symbol": "ETH-USD",
            "quantity": 1.0,
            "price": 1500.0,
            "commission": 0.0,
        },
    ]
    (root / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )


def test_scan_log_fee_allowance_uses_that_month_fills_not_live(
    tmp_path: Path,
) -> None:
    """A 2 Dec archive must not inherit later fills' spent quota or a later month."""
    _write_dec_allowance_book(tmp_path)
    live = build_fee_allowance_glance(
        {
            **_FEE_RUNTIME,
            "fee_allowance_used": 0,
            "fee_allowance_remaining": 1,
            "fee_allowance_month": "2027-01",
        }
    )
    assert live["ready"] is True
    assert "1/1 free left" in live["line"]
    assert "2027-01" in live["line"]
    early = build_scan_log_fee_allowance_glance(
        tmp_path,
        "2026-12-02",
        scan_time="2026-12-02T23:46:39Z",
        live_glance=live,
        runtime=_FEE_RUNTIME,
        now=datetime(2027, 1, 3, 1, 0, 0, tzinfo=timezone.utc),
    )
    assert early["ready"] is True
    assert early["month"] == "2026-12"
    assert early["used"] == 0
    assert early["remaining"] == 1
    assert "1/1 free left" in early["line"]
    assert "2026-12" in early["line"]
    assert "2027-01" not in early["line"]
    later = build_scan_log_fee_allowance_glance(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        runtime=_FEE_RUNTIME,
        now=datetime(2027, 1, 3, 1, 0, 0, tzinfo=timezone.utc),
    )
    assert later["month"] == "2026-12"
    assert later["used"] == 2
    assert later["remaining"] == 0
    assert "0/1 free left" in later["line"]
    assert "2026-12" in later["line"]
    assert "2027-01" not in later["line"]
    assert "1/1 free left" not in later["line"]


def test_scan_log_fee_allowance_today_keeps_live(tmp_path: Path) -> None:
    """Today's UTC scan-log keeps the live fee-allowance glance."""
    _write_dec_allowance_book(tmp_path)
    live = build_fee_allowance_glance(_FEE_RUNTIME)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    got = build_scan_log_fee_allowance_glance(
        tmp_path,
        today,
        scan_time=f"{today}T12:00:00Z",
        live_glance=live,
        runtime=_FEE_RUNTIME,
    )
    assert got == live


def test_scan_log_fee_allowance_missing_clock(tmp_path: Path) -> None:
    """Missing archive clock speaks missing — does not invent today's quota."""
    _write_dec_allowance_book(tmp_path)
    live = build_fee_allowance_glance(_FEE_RUNTIME)
    got = build_scan_log_fee_allowance_glance(
        tmp_path,
        "2026-12-16",
        scan_time=None,
        body="",
        live_glance=live,
        runtime=_FEE_RUNTIME,
        now=datetime(2026, 12, 22, 1, 0, 0, tzinfo=timezone.utc),
    )
    assert got["ready"] is True
    assert got["tone"] == "unknown"
    assert "fee-allowance clock missing" in got["line"]
    assert "0/1 free left" not in got["line"]
    assert "2027-01" not in got["line"]


def test_scan_log_fee_allowance_missing_day(tmp_path: Path) -> None:
    live = build_fee_allowance_glance(_FEE_RUNTIME)
    missing_day = build_scan_log_fee_allowance_glance(
        tmp_path,
        True,  # type: ignore[arg-type]
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        runtime=_FEE_RUNTIME,
    )
    assert "fee-allowance day missing" in missing_day["line"]
    bad = build_scan_log_fee_allowance_glance(
        tmp_path,
        "not-a-day",
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        runtime=_FEE_RUNTIME,
    )
    assert "fee-allowance day missing" in bad["line"]
