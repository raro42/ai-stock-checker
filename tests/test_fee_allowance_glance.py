"""Fee allowance honesty glance (portfolio AI / Revolut free legs; display only)."""

from __future__ import annotations

from openbb_backend.charts import load_chart_payload
from openbb_backend.desk import (
    FEE_ALLOWANCE_LINE_CHARS,
    _clip_fee_allowance_line,
    _coerce_fee_allowance_line_chars,
    build_fee_allowance_glance,
    load_desk_snapshot,
)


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
