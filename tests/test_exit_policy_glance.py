"""Stock exit-policy glance (display only)."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from openbb_backend.charts import load_chart_payload
from openbb_backend.desk import (
    EXIT_POLICY_LINE_CHARS,
    _clip_exit_policy_line,
    _coerce_exit_policy_line_chars,
    build_exit_policy_glance,
    glance_next_buy_ref_eur,
    load_desk_snapshot,
    scan_log_policy_glance_without_live_sizer,
)


def test_exit_policy_glance_stock_bands() -> None:
    g = build_exit_policy_glance()
    assert g["ready"] is True
    assert g["tone"] == "stock"
    assert g["take_profit_pct"] == 8.0
    assert g["stop_loss_pct"] == 5.0
    assert g["rotate_min_pct"] == 5.0
    assert g["designed_rr"] == 1.6
    assert g["ref_eur"] is None
    assert g["take_profit_eur"] is None
    assert g["stop_loss_eur"] is None
    assert g["rotate_min_eur"] is None
    assert "TP +8%" in g["line"]
    assert "SL -5%" in g["line"]
    assert "SL −5%" not in g["line"]
    assert "designed RR 1.6" in g["line"]
    assert "rotate ≥+5%" in g["line"] or "rotate >=+5%" in g["line"]
    assert "~€" not in g["line"]


def test_exit_policy_glance_speaks_euro_beside_pct() -> None:
    """Bare TP/SL/rotate % hid ~next-buy euro payoff/risk/hurdle (portfolio AI count≠€)."""
    g = build_exit_policy_glance(ref_eur=10_000)
    assert g["ref_eur"] == 10_000.0
    assert g["take_profit_eur"] == 800.0
    assert g["stop_loss_eur"] == 500.0
    assert g["rotate_min_eur"] == 500.0
    assert "TP +8% · ~€800" in g["line"]
    assert "SL -5% · ~€500" in g["line"]
    assert "SL −5%" not in g["line"]
    assert "designed RR 1.6" in g["line"]
    assert (
        "rotate ≥+5% · ~€500" in g["line"] or "rotate >=+5% · ~€500" in g["line"]
    )
    assert len(g["line"]) <= EXIT_POLICY_LINE_CHARS


def test_exit_policy_glance_keeps_would_sizer_cents() -> None:
    """Would €6,107.87 cannot print whole TP ~€489 / SL ~€305."""
    g = build_exit_policy_glance(ref_eur=6107.87)
    assert g["take_profit_eur"] == 488.63
    assert g["stop_loss_eur"] == 305.39
    assert g["rotate_min_eur"] == 305.39
    assert "TP +8% · ~€488.63" in g["line"]
    assert "SL -5% · ~€305.39" in g["line"]
    assert "SL −5%" not in g["line"]
    assert "~€489" not in g["line"]
    assert "~€305 ·" not in g["line"]
    tiny = build_exit_policy_glance(ref_eur=0.35)
    assert "TP +8% · ~€0.03" in tiny["line"]
    assert "~€0 ·" not in tiny["line"]
    assert len(g["line"]) <= EXIT_POLICY_LINE_CHARS
    assert len(tiny["line"]) <= EXIT_POLICY_LINE_CHARS


def test_glance_next_buy_ref_eur_uses_book_full_would() -> None:
    """Book-full eur=0 must still feed the would sizer next-buy already named."""
    assert glance_next_buy_ref_eur({"eur": 0.0, "would_eur": 6107.87}) == 6107.87
    assert glance_next_buy_ref_eur({"eur": 6107.87, "would_eur": 0.0}) == 6107.87
    assert glance_next_buy_ref_eur({"eur": True, "would_eur": 6107.87}) == 6107.87
    assert glance_next_buy_ref_eur({"eur": 0.0, "would_eur": True}) is None
    assert glance_next_buy_ref_eur({"eur": 0.0, "would_eur": 0.0}) is None
    assert glance_next_buy_ref_eur(None) is None


def test_exit_policy_glance_refuses_bool_ref_eur() -> None:
    """True→€1 must not invent exit euros from a bool next-buy notional."""
    g = build_exit_policy_glance(ref_eur=True)
    assert g["ref_eur"] is None
    assert g["take_profit_eur"] is None
    assert g["stop_loss_eur"] is None
    assert g["rotate_min_eur"] is None
    assert "~€" not in g["line"]
    g0 = build_exit_policy_glance(ref_eur=0)
    assert g0["ref_eur"] is None
    assert g0["rotate_min_eur"] is None
    assert "~€" not in g0["line"]
    g_neg = build_exit_policy_glance(ref_eur=-500)
    assert g_neg["ref_eur"] is None
    assert g_neg["rotate_min_eur"] is None
    assert "~€" not in g_neg["line"]


def test_coerce_exit_policy_line_chars_refuses_bool() -> None:
    """True→1 must not invent a one-char Exits strip; False must not wipe."""
    assert _coerce_exit_policy_line_chars(True) == EXIT_POLICY_LINE_CHARS
    assert _coerce_exit_policy_line_chars(False) == EXIT_POLICY_LINE_CHARS
    assert _coerce_exit_policy_line_chars(0) == EXIT_POLICY_LINE_CHARS
    assert _coerce_exit_policy_line_chars(None) == EXIT_POLICY_LINE_CHARS
    assert _coerce_exit_policy_line_chars(40) == 40


def test_clip_exit_policy_line_refuses_bool_ceiling() -> None:
    """True→1 must not invent line[:True]; False must not wipe via [:False]."""
    long = "x" * 120
    assert len(long) > EXIT_POLICY_LINE_CHARS
    default = _clip_exit_policy_line(long)
    assert len(default) == EXIT_POLICY_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: EXIT_POLICY_LINE_CHARS - 1] + "…"
    assert _clip_exit_policy_line(long, True) == default
    assert _clip_exit_policy_line(long, False) == default
    assert _clip_exit_policy_line(long, 0) == default
    thin = _clip_exit_policy_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12


def test_exit_policy_glance_refuses_bool_line_ceiling() -> None:
    """line_n=True must not invent a one-char strip; False must not wipe."""
    g = build_exit_policy_glance()
    g_bool = build_exit_policy_glance(line_n=True)
    g_false = build_exit_policy_glance(line_n=False)
    assert g_bool["line"] == g["line"]
    assert g_false["line"] == g["line"]
    assert len(g["line"]) <= EXIT_POLICY_LINE_CHARS
    g_short = build_exit_policy_glance(line_n=12)
    assert len(g_short["line"]) == 12
    assert g_short["line"].endswith("…")


def test_exit_policy_glance_in_chart_payload(tmp_path) -> None:
    payload = load_chart_payload(tmp_path)
    g = payload["exit_policy_glance"]
    assert g["ready"] is True
    assert "TP +8%" in g["line"]
    assert "designed RR 1.6" in g["line"]


def _write_full_book(tmp_path) -> None:
    names = ["VWCE.DE", "SPY", "SXR8.DE", "ETH-USD", "4GLD.DE"]
    holdings = {n: 1.0 for n in names}
    avgs = {n: 100.0 for n in names}
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "cash": 61078.71,
                "initial_cash": 100000,
                "holdings": holdings,
                "avg_buy_price": avgs,
                "total_fees_paid": 0,
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")


def test_book_full_snapshot_exit_glances_use_would_sizer(tmp_path) -> None:
    """Book-full next-buy would euros must reach exit / rotate glances."""
    _write_full_book(tmp_path)
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    nxt = snap["next_buy_glance"]
    assert nxt.get("capped_by") == "book_full" or "book full" in str(nxt.get("line") or "")
    would = float(nxt.get("would_eur") or 0.0)
    assert would > 0
    exit_g = snap["exit_policy_glance"]
    crypto_g = snap["crypto_policy_glance"]
    loss_g = snap["loss_rotation_glance"]
    stale_g = snap["stale_rotation_glance"]
    assert exit_g["ref_eur"] == round(would, 2)
    assert crypto_g["ref_eur"] == round(would, 2)
    assert "~€" in exit_g["line"]
    assert "~€" in crypto_g["line"]
    assert "~€" in loss_g["line"]
    assert "~€" in stale_g["line"]
    charts = load_chart_payload(tmp_path)
    assert charts["exit_policy_glance"]["ref_eur"] == round(would, 2)
    assert "~€" in charts["crypto_policy_glance"]["line"]


def test_scan_log_exit_policy_drops_today_sizer_on_older_day() -> None:
    live = build_exit_policy_glance(ref_eur=6107.87)
    now = datetime(2026, 12, 27, 3, 0, tzinfo=timezone.utc)
    older = scan_log_policy_glance_without_live_sizer(
        "2026-12-16", live, build_exit_policy_glance, now=now
    )
    today = scan_log_policy_glance_without_live_sizer(
        "2026-12-27", live, build_exit_policy_glance, now=now
    )
    assert "~€488.63" in live["line"]
    assert older.get("ref_eur") is None
    assert "~€" not in older["line"]
    assert today["line"] == live["line"]
