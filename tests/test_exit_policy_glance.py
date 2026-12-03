"""Stock exit-policy glance (display only)."""

from __future__ import annotations

from openbb_backend.charts import load_chart_payload
from openbb_backend.desk import (
    EXIT_POLICY_LINE_CHARS,
    _clip_exit_policy_line,
    _coerce_exit_policy_line_chars,
    build_exit_policy_glance,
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
    assert "SL −5%" in g["line"] or "SL -5%" in g["line"]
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
    assert "SL −5% · ~€500" in g["line"] or "SL -5% · ~€500" in g["line"]
    assert "designed RR 1.6" in g["line"]
    assert (
        "rotate ≥+5% · ~€500" in g["line"] or "rotate >=+5% · ~€500" in g["line"]
    )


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
