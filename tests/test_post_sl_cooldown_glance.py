"""Post stop-loss buy cooldown glance (display only)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from openbb_backend.charts import load_chart_payload
from openbb_backend.desk import (
    POST_SL_COOLDOWN_LINE_CHARS,
    _clip_post_sl_cooldown_line,
    _coerce_post_sl_cooldown_line_chars,
    build_post_sl_cooldown_glance,
    build_scan_log_post_sl_cooldown_glance,
    load_desk_snapshot,
)
from stock_checker.risk_halts import (
    latest_stop_loss_sell,
    post_sl_buy_block_until,
    pretrade_status,
)


def test_post_sl_cooldown_parity_templates() -> None:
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
        assert "post_sl_cooldown_glance" in text, name
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert "renderPostSlCooldownGlance" in charts_js
    assert "post_sl_cooldown_glance" in charts_js
    assert 'document.querySelector("section.post-sl-cooldown-glance")' in charts_js
    charts_html = (root / "desk_charts.html").read_text(encoding="utf-8")
    assert '"charts-post-sl-h"' in charts_html


def test_post_sl_glance_clear_without_sl() -> None:
    g = build_post_sl_cooldown_glance(None, None, now=1_000_000.0)
    assert g["ready"] is True
    assert g["tone"] == "clear"
    assert g["active"] is False
    assert "no recent SL" in g["line"]
    assert "4h" in g["line"]


def test_post_sl_glance_refuses_bool_epoch_cooldown() -> None:
    """tradermonty #700/#655: True→1970 epoch / True→1s cooldown must not invent."""
    now = 1_000_000.0
    # Bool epoch → treat as no SL (not invent ~1970 clear age).
    g = build_post_sl_cooldown_glance("AAPL", True, now=now)  # type: ignore[arg-type]
    assert g["ready"] is True
    assert g["tone"] == "clear"
    assert g["active"] is False
    assert "no recent SL" in g["line"]
    # Bool cooldown → default 4h (not invent 1s / off from False).
    g2 = build_post_sl_cooldown_glance(
        "EXPE",
        now - 1800.0,
        cooldown_seconds=True,  # type: ignore[arg-type]
        now=now,
    )
    assert g2["ready"] is True
    assert g2["active"] is True
    assert g2["tone"] == "active"
    assert g2["cooldown_hours"] == 4.0
    g3 = build_post_sl_cooldown_glance(
        "EXPE",
        now - 1800.0,
        cooldown_seconds=False,  # type: ignore[arg-type]
        now=now,
    )
    assert g3["ready"] is True
    assert g3["active"] is True
    assert g3["cooldown_hours"] == 4.0


def test_post_sl_glance_off() -> None:
    g = build_post_sl_cooldown_glance("AAPL", 1.0, cooldown_seconds=0)
    assert g["ready"] is True
    assert g["tone"] == "off"
    assert "off" in g["line"]


def test_post_sl_glance_active() -> None:
    now = 1_000_000.0
    g = build_post_sl_cooldown_glance(
        "expe",
        now - 1800.0,
        cooldown_seconds=14_400.0,
        now=now,
    )
    assert g["ready"] is True
    assert g["tone"] == "active"
    assert g["active"] is True
    assert g["defensive_exits_live"] is True
    assert g["symbol"] == "EXPE"
    assert "ACTIVE" in g["line"]
    assert "EXPE" in g["line"]
    assert "buys blocked" in g["line"]
    assert "TP/SL live" in g["line"]
    assert g["line"].count("TP/SL live") == 1


def test_post_sl_glance_expired() -> None:
    now = 1_000_000.0
    g = build_post_sl_cooldown_glance(
        "NTRA",
        now - 20_000.0,
        cooldown_seconds=14_400.0,
        now=now,
    )
    assert g["ready"] is True
    assert g["tone"] == "clear"
    assert g["active"] is False
    assert g["defensive_exits_live"] is False
    assert g["expiring_soon"] is False
    assert "clear" in g["line"]
    assert "NTRA" in g["line"]
    assert "TP/SL" not in g["line"]


def test_post_sl_glance_clear_stays_calm_on_exits() -> None:
    """Clear / off / no-SL stay quiet — no false TP/SL cap-speak."""
    clear = build_post_sl_cooldown_glance(None, None, now=1_000_000.0)
    assert clear["active"] is False
    assert clear["defensive_exits_live"] is False
    assert "TP/SL" not in clear["line"]
    off = build_post_sl_cooldown_glance("AAPL", 1.0, cooldown_seconds=0)
    assert off["defensive_exits_live"] is False
    assert "TP/SL" not in off["line"]


def test_post_sl_glance_expiring_soon() -> None:
    """tradermonty #398 — warn before post-SL buy block clears."""
    now = 1_000_000.0
    # 4h cooldown; SL ~3h 50m ago → ~10m left
    g = build_post_sl_cooldown_glance(
        "EXPE",
        now - (14_400.0 - 600.0),
        cooldown_seconds=14_400.0,
        now=now,
    )
    assert g["ready"] is True
    assert g["active"] is True
    assert g["defensive_exits_live"] is True
    assert g["expiring_soon"] is True
    assert g["tone"] == "expiring"
    assert "EXPIRING" in g["line"]
    assert "unlock soon" in g["line"]
    assert "TP/SL live" in g["line"]


def test_latest_stop_loss_sell_and_pretrade(tmp_path) -> None:
    ts = datetime(2026, 9, 9, 10, 0, tzinfo=timezone.utc).isoformat()
    (tmp_path / "trades.jsonl").write_text(
        '{"type":"SELL","symbol":"EXPE","exit_reason":"sl",'
        f'"timestamp":"{ts}","profit_loss":-50}}\n',
        encoding="utf-8",
    )
    hit = latest_stop_loss_sell(tmp_path)
    assert hit is not None
    assert hit[0] == "EXPE"
    until = post_sl_buy_block_until(tmp_path)
    assert until == hit[1] + 14_400.0
    # Still inside cooldown window relative to SL timestamp.
    level, notes = pretrade_status(
        tmp_path,
        initial_cash=100_000.0,
        now=hit[1] + 60.0,
    )
    assert level == "WARN"
    assert any("post-SL" in n for n in notes)


def test_post_sl_glance_in_snapshot(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    g = snap["post_sl_cooldown_glance"]
    assert g["ready"] is True
    assert "SL" in g["line"] or "sl" in g["line"].lower()


def test_post_sl_glance_in_chart_payload(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    payload = load_chart_payload(tmp_path)
    g = payload["post_sl_cooldown_glance"]
    assert g["ready"] is True
    assert g["tone"] == "clear"


NOW = datetime(2026, 12, 21, 16, 50, tzinfo=timezone.utc)


def _write_eth_stop(root, extra_sl: str | None = None) -> None:
    rows = [
        {
            "type": "SELL",
            "timestamp": "2026-12-16 15:04:54",
            "symbol": "ETH-USD",
            "exit_reason": "sl",
        }
    ]
    if extra_sl:
        rows.append(
            {
                "type": "SELL",
                "timestamp": extra_sl,
                "symbol": "BTC-USD",
                "exit_reason": "sl",
            }
        )
    (root / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )


def test_scan_log_post_sl_uses_that_scan_clock_not_live_age(tmp_path) -> None:
    """A Friday archive must not inherit today's last-SL age or a later stop."""
    _write_eth_stop(tmp_path, extra_sl="2026-12-19 01:08:18")
    live_hit_epoch = datetime(2026, 12, 19, 1, 8, 18, tzinfo=timezone.utc).timestamp()
    live = build_post_sl_cooldown_glance(
        "BTC-USD", live_hit_epoch, now=NOW.timestamp()
    )
    day = build_scan_log_post_sl_cooldown_glance(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
    )
    assert "BTC-USD" in str(live.get("line") or "")
    assert day["ready"] is True
    assert day["symbol"] == "ETH-USD"
    assert "ETH-USD" in str(day.get("line") or "")
    assert "BTC-USD" not in str(day.get("line") or "")
    assert "8.7h" in str(day.get("line") or "")
    assert day["active"] is False


def test_scan_log_post_sl_keeps_active_inside_that_scan_window(tmp_path) -> None:
    _write_eth_stop(tmp_path, extra_sl="2026-12-19 01:08:18")
    live = build_post_sl_cooldown_glance(
        "BTC-USD",
        datetime(2026, 12, 19, 1, 8, 18, tzinfo=timezone.utc).timestamp(),
        now=NOW.timestamp(),
    )
    day = build_scan_log_post_sl_cooldown_glance(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T16:00:00Z",
        live_glance=live,
        now=NOW,
    )
    assert live["active"] is False
    assert day["active"] is True
    assert day["tone"] == "active"
    assert "ETH-USD" in str(day.get("line") or "")
    assert "TP/SL live" in str(day.get("line") or "")


def test_scan_log_post_sl_keeps_live_glance_on_today(tmp_path) -> None:
    live = {
        "ready": True,
        "tone": "clear",
        "line": "clear · last SL ETH-USD 123h ago · ≥4h block",
        "symbol": "ETH-USD",
        "active": False,
        "cooldown_hours": 4.0,
    }
    got = build_scan_log_post_sl_cooldown_glance(
        tmp_path,
        "2026-12-21",
        scan_time="2026-12-21T15:45:51Z",
        live_glance=live,
        now=NOW,
    )
    assert got["line"] == live["line"]
    assert got["tone"] == "clear"


def test_scan_log_post_sl_missing_clock_does_not_invent_live_clear(tmp_path) -> None:
    live = build_post_sl_cooldown_glance(
        "ETH-USD",
        datetime(2026, 12, 16, 15, 4, 54, tzinfo=timezone.utc).timestamp(),
        now=NOW.timestamp(),
    )
    got = build_scan_log_post_sl_cooldown_glance(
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
    missing_day = build_scan_log_post_sl_cooldown_glance(
        tmp_path,
        True,
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
    )
    assert "missing" in str(missing_day.get("line") or "")
    assert "clear" not in str(missing_day.get("line") or "")


def test_clip_post_sl_cooldown_line_refuses_bool_ceiling() -> None:
    """True→1 must not invent line[:True]; False must not wipe via [:False]."""
    long = "x" * 120
    assert len(long) > POST_SL_COOLDOWN_LINE_CHARS
    default = _clip_post_sl_cooldown_line(long)
    assert len(default) == POST_SL_COOLDOWN_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: POST_SL_COOLDOWN_LINE_CHARS - 1] + "…"
    assert _clip_post_sl_cooldown_line(long, True) == default
    assert _clip_post_sl_cooldown_line(long, False) == default
    assert _clip_post_sl_cooldown_line(long, 0) == default
    assert _coerce_post_sl_cooldown_line_chars(True) == POST_SL_COOLDOWN_LINE_CHARS
    assert _coerce_post_sl_cooldown_line_chars(False) == POST_SL_COOLDOWN_LINE_CHARS
    thin = _clip_post_sl_cooldown_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12


def test_post_sl_glance_refuses_bool_line_ceiling() -> None:
    """line_n=True must not invent a one-char strip; False must not wipe."""
    now = 1_000_000.0
    g = build_post_sl_cooldown_glance(
        "EXPE", now - 1800.0, cooldown_seconds=14_400.0, now=now
    )
    g_bool = build_post_sl_cooldown_glance(
        "EXPE", now - 1800.0, cooldown_seconds=14_400.0, now=now, line_n=True
    )
    g_false = build_post_sl_cooldown_glance(
        "EXPE", now - 1800.0, cooldown_seconds=14_400.0, now=now, line_n=False
    )
    assert g_bool["line"] == g["line"]
    assert g_false["line"] == g["line"]
    assert len(g["line"]) <= POST_SL_COOLDOWN_LINE_CHARS
    g_short = build_post_sl_cooldown_glance(
        "EXPE", now - 1800.0, cooldown_seconds=14_400.0, now=now, line_n=12
    )
    assert len(g_short["line"]) == 12
    assert g_short["line"].endswith("…")
