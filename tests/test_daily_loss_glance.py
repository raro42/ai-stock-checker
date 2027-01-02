"""UTC-day daily loss halt glance (display only)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from openbb_backend.charts import load_chart_payload
from openbb_backend.desk import (
    DAILY_LOSS_LINE_CHARS,
    _clip_daily_loss_line,
    _coerce_daily_loss_line_chars,
    build_daily_loss_glance,
    build_scan_log_daily_loss_glance,
    load_desk_snapshot,
)


def test_daily_loss_glance_empty_when_both_unreadable() -> None:
    assert build_daily_loss_glance(None, None)["ready"] is False
    assert build_daily_loss_glance(None, 0.0)["ready"] is False
    assert build_daily_loss_glance(True, 100_000.0)["ready"] is False  # type: ignore[arg-type]
    assert build_daily_loss_glance(False, 100_000.0)["ready"] is False  # type: ignore[arg-type]


def test_daily_loss_glance_warn_when_start_unreadable() -> None:
    """Known day P&L + None/bool/≤0 start → warn start n/a (fee-burn peer)."""
    g = build_daily_loss_glance(0.0, None)
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["pnl"] == 0.0
    assert g["initial"] is None
    assert g["halted"] is False
    assert g["line"] == "start n/a · unreadable"
    assert "clear" not in g["line"]
    assert "halt at" not in g["line"]
    g0 = build_daily_loss_glance(0.0, 0.0)
    assert g0["ready"] is True
    assert g0["tone"] == "warn"
    assert "start n/a" in g0["line"]
    g2 = build_daily_loss_glance(-100.0, True)  # type: ignore[arg-type]
    assert g2["ready"] is True
    assert g2["tone"] == "warn"
    assert g2["pnl"] == -100.0
    assert g2["initial"] is None
    assert "start n/a" in g2["line"]
    assert "clear" not in g2["line"]


def test_daily_loss_glance_refuses_bool_pnl_capital_threshold() -> None:
    """tradermonty #700/#655: True→€1 PnL / €1 start / 1% halt must not invent."""
    assert build_daily_loss_glance(True, 100_000.0)["ready"] is False  # type: ignore[arg-type]
    assert build_daily_loss_glance(False, 100_000.0)["ready"] is False  # type: ignore[arg-type]
    # Damaged threshold falls back to default 2% (not invent "off" from False).
    g = build_daily_loss_glance(50.0, 100_000.0, threshold_pct=False)  # type: ignore[arg-type]
    assert g["ready"] is True
    assert g["tone"] == "clear"
    assert g["threshold_pct"] == 2.0
    assert g["limit_eur"] == 2_000.0
    assert "€-2,000" in g["line"]
    assert "−€2,000" not in g["line"]
    assert "-2%" in g["line"]
    assert "−2%" not in g["line"]


def test_daily_loss_glance_warn_when_pnl_unreadable() -> None:
    """None P&L → warn n/a (never invent calm €0.00 · clear)."""
    g = build_daily_loss_glance(None, 100_000.0)
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["pnl"] is None
    assert g["halted"] is False
    assert g["limit_eur"] is None
    assert "n/a" in g["line"]
    assert "unreadable" in g["line"]
    assert "€0.00" not in g["line"]
    assert "clear" not in g["line"]


def test_daily_loss_glance_snapshot_warn_when_day_sells_unreadable(
    tmp_path,
) -> None:
    """Snapshot Day loss speaks n/a when every UTC-day sell P&L is bool."""
    import json
    from datetime import datetime, timezone

    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text(
        json.dumps(
            {
                "type": "SELL",
                "timestamp": f"{day} 10:00:00",
                "symbol": "BAD",
                "quantity": 1,
                "price": 10,
                "commission": 1,
                "profit_loss": True,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    g = snap["daily_loss_glance"]
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["pnl"] is None
    assert "unreadable" in g["line"]
    assert "clear" not in g["line"]


def test_daily_loss_glance_clear() -> None:
    g = build_daily_loss_glance(50.0, 100_000.0)
    assert g["ready"] is True
    assert g["tone"] == "clear"
    assert g["halted"] is False
    assert g["limit_eur"] == 2_000.0
    assert g["headroom_eur"] == 2_000.0
    assert g["headroom_pp"] == 2.0
    assert "clear" in g["line"]
    assert "halt €-2,000" in g["line"]
    assert "−€2,000" not in g["line"]
    assert "€2,000 · 2pp left" in g["line"]
    assert "-2%" in g["line"]
    assert "−2%" not in g["line"]


def test_daily_loss_glance_warn_under_halt() -> None:
    g = build_daily_loss_glance(-800.0, 100_000.0)
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["halted"] is False
    assert g["limit_eur"] == 2_000.0
    assert g["headroom_eur"] == 1_200.0
    assert g["headroom_pp"] == 1.2
    assert "UTC day" in g["line"]
    assert "halt" in g["line"]
    assert "halt €-2,000" in g["line"]
    assert "−€2,000" not in g["line"]
    assert "€1,200 · 1.2pp left" in g["line"]
    assert "0.8% of start" in g["line"]


def test_daily_loss_glance_keeps_tiny_nonzero_pct() -> None:
    """A real −€0.37 UTC-day close must not print as a flat 0.0% of start."""
    g = build_daily_loss_glance(-0.37, 100_000.0)
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["halted"] is False
    assert "€-0.37" in g["line"]
    assert "halt €-2,000" in g["line"]
    assert "−€2,000" not in g["line"]
    assert "0.0004% of start" in g["line"]
    assert "0.0% of start" not in g["line"]
    # Remaining already stored 1999.63; whole €2,000 hid the 37-cent close.
    assert g["headroom_eur"] == 1999.63
    assert "€1,999.63" in g["line"]
    near = build_daily_loss_glance(-1_996.0, 100_000.0)
    assert near["halted"] is False
    assert "0.004pp left" in near["line"]
    assert "0pp left" not in near["line"]
    assert len(g["line"]) <= DAILY_LOSS_LINE_CHARS
    assert len(near["line"]) <= DAILY_LOSS_LINE_CHARS


def test_daily_loss_glance_keeps_headroom_cents() -> None:
    """UTC-day cents must not round remaining or a cent start halt to whole euros."""
    lost = build_daily_loss_glance(-778.24, 100_000.0)
    assert lost["headroom_eur"] == 1221.76
    assert "€1,221.76" in lost["line"]
    assert "€1,222" not in lost["line"]
    tiny = build_daily_loss_glance(-1_999.65, 100_000.0)
    assert tiny["halted"] is False
    assert tiny["headroom_eur"] == 0.35
    assert "€0.35" in tiny["line"]
    assert "€0 ·" not in tiny["line"]
    start = build_daily_loss_glance(0.0, 100_000.37)
    assert start["limit_eur"] == 2000.01
    assert start["headroom_eur"] == 2000.01
    assert "€-2,000.01" in start["line"]
    assert "−€2,000.01" not in start["line"]
    assert "€2,000.01 · 2pp left" in start["line"]
    assert "€-2,000 ·" not in start["line"]
    whole = build_daily_loss_glance(0.0, 100_000.0)
    assert "€2,000 · 2pp left" in whole["line"]
    assert len(lost["line"]) <= DAILY_LOSS_LINE_CHARS
    assert len(tiny["line"]) <= DAILY_LOSS_LINE_CHARS
    assert len(start["line"]) <= DAILY_LOSS_LINE_CHARS


def test_daily_loss_glance_halted() -> None:
    g = build_daily_loss_glance(-2_500.0, 100_000.0)
    assert g["ready"] is True
    assert g["tone"] == "halt"
    assert g["halted"] is True
    assert g["defensive_exits_live"] is True
    assert g["limit_eur"] == 2_000.0
    assert g["headroom_eur"] == 0.0
    assert g["headroom_pp"] == 0.0
    assert "HALT" in g["line"]
    assert "buys blocked" in g["line"]
    assert "TP/SL live" in g["line"]
    assert "≤ €-2,000" in g["line"]
    assert "−€2,000" not in g["line"]


def test_daily_loss_glance_clear_stays_calm_on_exits() -> None:
    """Clear / warn under halt stay quiet — no false TP/SL cap-speak."""
    clear = build_daily_loss_glance(50.0, 100_000.0)
    assert clear["halted"] is False
    assert clear["defensive_exits_live"] is False
    assert "TP/SL" not in clear["line"]
    warn = build_daily_loss_glance(-800.0, 100_000.0)
    assert warn["halted"] is False
    assert warn["defensive_exits_live"] is False
    assert "TP/SL" not in warn["line"]


def test_daily_loss_glance_off() -> None:
    g = build_daily_loss_glance(-100.0, 100_000.0, threshold_pct=0)
    assert g["ready"] is True
    assert g["tone"] == "off"
    assert "off" in g["line"]
    assert g["limit_eur"] is None


def test_daily_loss_glance_in_snapshot(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    g = snap["daily_loss_glance"]
    assert g["ready"] is True
    assert g["tone"] == "clear"
    assert "halt" in g["line"]
    assert "€-2,000" in g["line"]
    assert "−€2,000" not in g["line"]
    assert g["limit_eur"] == 2_000.0


def test_daily_loss_glance_in_chart_payload(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    payload = load_chart_payload(tmp_path)
    g = payload["daily_loss_glance"]
    assert g["ready"] is True
    assert g["tone"] == "clear"
    assert "halt" in g["line"]
    assert "€-2,000" in g["line"]
    assert "−€2,000" not in g["line"]


def test_daily_loss_parity_templates() -> None:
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
        assert "daily_loss_glance" in text, name
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert "renderDailyLossGlance" in charts_js
    assert "daily_loss_glance" in charts_js
    assert 'document.querySelector("section.daily-loss-glance")' in charts_js
    charts_html = (root / "desk_charts.html").read_text(encoding="utf-8")
    assert '"charts-day-loss-h"' in charts_html


def test_clip_daily_loss_line_refuses_bool_ceiling() -> None:
    """True→1 must not invent line[:True]; False must not wipe via [:False]."""
    long = "x" * 120
    assert len(long) > DAILY_LOSS_LINE_CHARS
    default = _clip_daily_loss_line(long)
    assert len(default) == DAILY_LOSS_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: DAILY_LOSS_LINE_CHARS - 1] + "…"
    assert _clip_daily_loss_line(long, True) == default
    assert _clip_daily_loss_line(long, False) == default
    assert _clip_daily_loss_line(long, 0) == default
    assert _coerce_daily_loss_line_chars(True) == DAILY_LOSS_LINE_CHARS
    assert _coerce_daily_loss_line_chars(False) == DAILY_LOSS_LINE_CHARS
    thin = _clip_daily_loss_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12


def test_daily_loss_glance_refuses_bool_line_ceiling() -> None:
    """line_n=True must not invent a one-char strip; False must not wipe."""
    g = build_daily_loss_glance(50.0, 100_000.0)
    g_bool = build_daily_loss_glance(50.0, 100_000.0, line_n=True)
    g_false = build_daily_loss_glance(50.0, 100_000.0, line_n=False)
    assert g_bool["line"] == g["line"]
    assert g_false["line"] == g["line"]
    assert len(g["line"]) <= DAILY_LOSS_LINE_CHARS
    g_short = build_daily_loss_glance(50.0, 100_000.0, line_n=12)
    assert len(g_short["line"]) == 12
    assert g_short["line"].endswith("…")


NOW = datetime(2026, 12, 21, 14, 50, tzinfo=timezone.utc)


def _write_day_sell(root: Path, day: str, pnl: float) -> None:
    (root / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (root / "trades.jsonl").write_text(
        json.dumps(
            {
                "type": "SELL",
                "timestamp": f"{day} 15:04:54",
                "symbol": "ETH-USD",
                "quantity": 1,
                "price": 10,
                "commission": 1,
                "profit_loss": pnl,
            }
        )
        + "\n",
        encoding="utf-8",
    )


def test_scan_log_daily_loss_uses_that_utc_day_not_live_today(
    tmp_path: Path,
) -> None:
    """A Friday archive must not inherit today's €0 · clear after a later quiet day."""
    _write_day_sell(tmp_path, "2026-12-16", -778.24)
    live = build_daily_loss_glance(0.0, 100_000.0)
    day = build_scan_log_daily_loss_glance(
        tmp_path,
        "2026-12-16",
        initial=100_000.0,
        live_glance=live,
        now=NOW,
    )
    assert "€0.00" in str(live.get("line") or "")
    assert "clear" in str(live.get("line") or "")
    assert day["ready"] is True
    assert day["tone"] == "warn"
    assert day["pnl"] == -778.24
    assert "€-778.24" in str(day.get("line") or "")
    assert "€1,221.76" in str(day.get("line") or "")
    assert "€1,222" not in str(day.get("line") or "")
    assert "clear" not in str(day.get("line") or "")


def test_scan_log_daily_loss_keeps_live_glance_on_today(tmp_path: Path) -> None:
    live = {
        "ready": True,
        "tone": "clear",
        "line": "UTC day €0.00 · halt €-2,000 · -2% of start · €2,000 · 2pp left · clear",
        "pnl": 0.0,
    }
    got = build_scan_log_daily_loss_glance(
        tmp_path,
        "2026-12-21",
        initial=100_000.0,
        live_glance=live,
        now=NOW,
    )
    assert got["line"] == live["line"]
    assert got["tone"] == "clear"


def test_scan_log_daily_loss_missing_day_does_not_invent_live_clear(
    tmp_path: Path,
) -> None:
    live = build_daily_loss_glance(0.0, 100_000.0)
    for bad in (True, False, "", "Friday", None):
        got = build_scan_log_daily_loss_glance(
            tmp_path,
            bad,
            initial=100_000.0,
            live_glance=live,
            now=NOW,
        )
        assert got["ready"] is True
        assert "missing" in str(got.get("line") or "")
        assert "€0.00" not in str(got.get("line") or "")
        assert "clear" not in str(got.get("line") or "")
