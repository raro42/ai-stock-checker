"""RyanJHamby / xang1234 soft-gate params glance (display only)."""

from __future__ import annotations

from pathlib import Path

from openbb_backend.charts import load_chart_payload
from openbb_backend.desk import (
    GATE_PARAMS_LINE_CHARS,
    _clip_gate_params_line,
    _coerce_gate_params_line_chars,
    build_gate_params_glance,
    load_desk_snapshot,
)
from stock_checker.market_regime import (
    CRYPTO_BENCHMARK,
    CRYPTO_BENCHMARK_IDENTITY,
    CRYPTO_BENCHMARK_KIND,
    CRYPTO_BENCHMARK_NOT,
    CRYPTO_SMA_PERIOD,
    STOCK_BENCHMARK,
    STOCK_BENCHMARK_IDENTITY,
    STOCK_BENCHMARK_KIND,
    STOCK_BENCHMARK_NOT,
    STOCK_SMA_PERIOD,
)
from stock_checker.relative_strength import (
    CRYPTO_RS_BENCH_LABEL,
    DEFAULT_RS_LOOKBACK,
    RS_ANCHOR_MAX_MISS,
    RS_DUAL_LADDER_BIT,
    STOCK_RS_CROSS_MARKET_BIT,
)
from stock_checker.scan_breadth_gate import (
    DEFAULT_MIN_ADVANCE_RATIO,
    DEFAULT_MIN_STOCK_LEADERS,
)


def test_coerce_gate_params_line_chars_refuses_bool() -> None:
    """True→1 must not invent a one-char Params strip; False must not wipe."""
    assert _coerce_gate_params_line_chars(True) == GATE_PARAMS_LINE_CHARS
    assert _coerce_gate_params_line_chars(False) == GATE_PARAMS_LINE_CHARS
    assert _coerce_gate_params_line_chars(0) == GATE_PARAMS_LINE_CHARS
    assert _coerce_gate_params_line_chars(None) == GATE_PARAMS_LINE_CHARS
    assert _coerce_gate_params_line_chars(40) == 40


def test_clip_gate_params_line_refuses_bool_ceiling() -> None:
    """True→1 must not invent line[:True]; False must not wipe via [:False]."""
    long = "x" * 160
    assert len(long) > GATE_PARAMS_LINE_CHARS
    default = _clip_gate_params_line(long)
    assert len(default) == GATE_PARAMS_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: GATE_PARAMS_LINE_CHARS - 1] + "…"
    assert _clip_gate_params_line(long, True) == default
    assert _clip_gate_params_line(long, False) == default
    assert _clip_gate_params_line(long, 0) == default
    thin = _clip_gate_params_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12


_SOFT_ON = {"regime_gate": True, "rs_gate": True, "breadth_gate": True}
_SOFT_OFF = {"regime_gate": False, "rs_gate": False, "breadth_gate": False}


def test_gate_params_glance_refuses_bool_line_ceiling() -> None:
    """line_n=True must not invent a one-char strip; False must not wipe."""
    g = build_gate_params_glance()
    g_bool = build_gate_params_glance(line_n=True)
    g_false = build_gate_params_glance(line_n=False)
    assert g_bool["line"] == g["line"]
    assert g_false["line"] == g["line"]
    assert len(g["line"]) <= GATE_PARAMS_LINE_CHARS
    g_short = build_gate_params_glance(line_n=12)
    assert len(g_short["line"]) == 12
    assert g_short["line"].endswith("…")
    g_on = build_gate_params_glance(_SOFT_ON)
    g_on_bool = build_gate_params_glance(_SOFT_ON, line_n=True)
    assert g_on_bool["line"] == g_on["line"]
    assert g_on["line"].startswith("TP/SL live")
    assert len(g_on["line"]) <= GATE_PARAMS_LINE_CHARS


def test_gate_params_glance_line() -> None:
    g = build_gate_params_glance()
    assert g["ready"] is True
    assert g["tone"] == "params"
    assert g["fail_open"] is True
    assert g["defensive_exits_live"] is False
    assert "TP/SL" not in g["line"]
    assert g["stock_benchmark"] == STOCK_BENCHMARK
    assert g["stock_benchmark_kind"] == STOCK_BENCHMARK_KIND
    assert g["stock_benchmark_not"] == STOCK_BENCHMARK_NOT
    assert g["stock_benchmark_identity"] == STOCK_BENCHMARK_IDENTITY
    assert g["stock_sma"] == STOCK_SMA_PERIOD
    assert g["crypto_benchmark"] == CRYPTO_BENCHMARK
    assert g["crypto_benchmark_kind"] == CRYPTO_BENCHMARK_KIND
    assert g["crypto_benchmark_not"] == CRYPTO_BENCHMARK_NOT
    assert g["crypto_benchmark_identity"] == CRYPTO_BENCHMARK_IDENTITY
    assert g["crypto_sma"] == CRYPTO_SMA_PERIOD
    assert g["rs_lookback"] == DEFAULT_RS_LOOKBACK
    assert g["rs_anchor_max_miss"] == RS_ANCHOR_MAX_MISS
    assert g["rs_anchor_max_miss_env"] is False
    assert g["min_advance_ratio"] == DEFAULT_MIN_ADVANCE_RATIO
    assert g["min_stock_leaders"] == DEFAULT_MIN_STOCK_LEADERS
    assert f"{STOCK_BENCHMARK}·ETF≥SMA{STOCK_SMA_PERIOD}" in g["line"]
    assert f"{CRYPTO_BENCHMARK}·BN≥SMA{CRYPTO_SMA_PERIOD}" in g["line"]
    assert f"{RS_DUAL_LADDER_BIT} {DEFAULT_RS_LOOKBACK}d" in g["line"]
    assert "RS≥SPY×/BTC" in g["line"]
    assert "RS≥bench" not in g["line"]
    # Equity-only RS≥SPY× (no /BTC) must not hide the crypto ladder.
    assert "RS≥SPY× " not in g["line"]
    assert g["rs_equity_cross_market"] is True
    assert g["rs_equity_cross_market_bit"] == STOCK_RS_CROSS_MARKET_BIT
    assert g["rs_crypto_bench_label"] == CRYPTO_RS_BENCH_LABEL
    assert g["rs_dual_ladder_bit"] == RS_DUAL_LADDER_BIT
    assert f"gap≤{RS_ANCHOR_MAX_MISS * 100:.0f}%" in g["line"]
    assert "gap≤25% · env" not in g["line"]
    assert "fail-open" in g["line"]


def test_gate_params_glance_preserve_defensive() -> None:
    """Soft knob floors ≠ freeze — speak TP/SL live (gate-roles peer). Off stays calm."""
    on = build_gate_params_glance(_SOFT_ON)
    assert on["defensive_exits_live"] is True
    assert on["line"].startswith("TP/SL live")
    assert on["line"].count("TP/SL live") == 1
    assert f"{STOCK_BENCHMARK}·ETF≥SMA{STOCK_SMA_PERIOD}" in on["line"]
    assert "fail-open" in on["line"]
    thin = build_gate_params_glance(_SOFT_ON, line_n=20)
    assert thin["defensive_exits_live"] is True
    assert thin["line"].startswith("TP/SL live")
    assert len(thin["line"]) == 20
    mixed = build_gate_params_glance(
        {"regime_gate": False, "rs_gate": False, "breadth_gate": True}
    )
    assert mixed["defensive_exits_live"] is True
    assert mixed["line"].startswith("TP/SL live")
    off = build_gate_params_glance(_SOFT_OFF)
    assert off["defensive_exits_live"] is False
    assert "TP/SL" not in off["line"]
    missing = build_gate_params_glance(None)
    assert missing["defensive_exits_live"] is False
    assert "TP/SL" not in missing["line"]


def test_gate_params_glance_gap_env_override(monkeypatch) -> None:
    """Non-default RS_ANCHOR_MAX_MISS speaks gap≤N% · env (xang1234 #539)."""
    monkeypatch.setenv("RS_ANCHOR_MAX_MISS", "0.4")
    g = build_gate_params_glance()
    assert g["rs_anchor_max_miss"] == 0.4
    assert g["rs_anchor_max_miss_env"] is True
    assert "gap≤40% · env" in g["line"]
    monkeypatch.setenv("RS_ANCHOR_MAX_MISS", "50%")  # typo → default
    bad = build_gate_params_glance()
    assert bad["rs_anchor_max_miss"] == RS_ANCHOR_MAX_MISS
    assert bad["rs_anchor_max_miss_env"] is False
    assert "gap≤25% · env" not in bad["line"]


def test_gate_params_glance_in_snapshot(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    g = snap["gate_params_glance"]
    assert g["ready"] is True
    assert g["tone"] == "params"
    assert "SMA200" in g["line"]
    assert "fail-open" in g["line"]
    roles = snap["gate_roles_glance"]
    if roles.get("regime") or roles.get("rs") or roles.get("breadth"):
        assert g["defensive_exits_live"] is True
        assert g["line"].startswith("TP/SL live")
    else:
        assert g["defensive_exits_live"] is False
        assert "TP/SL" not in g["line"]


def test_gate_params_glance_in_chart_payload(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    payload = load_chart_payload(tmp_path)
    g = payload["gate_params_glance"]
    assert g["ready"] is True
    assert g["rs_lookback"] == DEFAULT_RS_LOOKBACK
    assert "A/D≥" in g["line"]
    roles = payload["gate_roles_glance"]
    if roles.get("regime") or roles.get("rs") or roles.get("breadth"):
        assert g["defensive_exits_live"] is True
        assert g["line"].startswith("TP/SL live")
    else:
        assert g["defensive_exits_live"] is False
        assert "TP/SL" not in g["line"]


def test_gate_params_parity_templates() -> None:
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
        assert "gate_params_glance" in text, name
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert "renderGateParamsGlance" in charts_js
    assert "gate_params_glance" in charts_js
    assert 'document.querySelector("section.gate-params-glance")' in charts_js
    charts_html = (root / "desk_charts.html").read_text(encoding="utf-8")
    assert '"charts-gate-params-h"' in charts_html
