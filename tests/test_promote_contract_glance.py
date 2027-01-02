"""Promote entry-veto contract glance (A18; display only)."""

from __future__ import annotations

from openbb_backend.charts import load_chart_payload
from openbb_backend.desk import (
    PROMOTE_CONTRACT_LINE_CHARS,
    PROMOTE_EDGE_CLAIM,
    _clip_promote_contract_line,
    _coerce_promote_contract_line_chars,
    build_promote_contract_glance,
    load_desk_snapshot,
)


def test_coerce_promote_contract_line_chars_refuses_bool() -> None:
    """True→1 must not invent a one-char promote strip; False must not wipe."""
    assert (
        _coerce_promote_contract_line_chars(True) == PROMOTE_CONTRACT_LINE_CHARS
    )
    assert (
        _coerce_promote_contract_line_chars(False) == PROMOTE_CONTRACT_LINE_CHARS
    )
    assert (
        _coerce_promote_contract_line_chars(0) == PROMOTE_CONTRACT_LINE_CHARS
    )
    assert (
        _coerce_promote_contract_line_chars(None) == PROMOTE_CONTRACT_LINE_CHARS
    )
    assert _coerce_promote_contract_line_chars(40) == 40


def test_clip_promote_contract_line_refuses_bool_ceiling() -> None:
    """True→1 must not invent line[:True]; False must not wipe via [:False]."""
    long = "x" * (PROMOTE_CONTRACT_LINE_CHARS + 20)
    assert len(long) > PROMOTE_CONTRACT_LINE_CHARS
    default = _clip_promote_contract_line(long)
    assert len(default) == PROMOTE_CONTRACT_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: PROMOTE_CONTRACT_LINE_CHARS - 1] + "…"
    assert _clip_promote_contract_line(long, True) == default
    assert _clip_promote_contract_line(long, False) == default
    assert _clip_promote_contract_line(long, 0) == default
    thin = _clip_promote_contract_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12


def test_promote_contract_glance_refuses_bool_line_ceiling() -> None:
    """line_n=True must not invent a one-char strip; False must not wipe."""
    rt = {"promote_experiment_strategy": True}
    g = build_promote_contract_glance(rt)
    g_bool = build_promote_contract_glance(rt, line_n=True)
    g_false = build_promote_contract_glance(rt, line_n=False)
    assert g_bool["line"] == g["line"]
    assert g_false["line"] == g["line"]
    assert len(g["line"]) <= PROMOTE_CONTRACT_LINE_CHARS
    g_short = build_promote_contract_glance(rt, line_n=12)
    assert len(g_short["line"]) == 12
    assert g_short["line"].endswith("…")


def test_promote_contract_glance_off() -> None:
    g = build_promote_contract_glance({"promote_experiment_strategy": False})
    assert g["ready"] is True
    assert g["tone"] == "off"
    assert g["promote_on"] is False
    assert g["entry_veto_only"] is True
    assert g["exits_via_champion"] is False
    assert g["defensive_exits_live"] is False
    assert "entry veto only" in g["line"]
    assert "exit_policy" in g["line"]
    assert "TP/SL" not in g["line"]
    assert g["source"] == "experiment_strategy"
    assert g["edge_claim"] == PROMOTE_EDGE_CLAIM
    assert g["deflated_sharpe"] is False
    assert "not Deflated Sharpe" in g["line"]


def test_promote_contract_glance_on() -> None:
    g = build_promote_contract_glance({"promote_experiment_strategy": True})
    assert g["ready"] is True
    assert g["tone"] == "on"
    assert g["promote_on"] is True
    assert g["entry_veto_only"] is True
    assert g["exits_via_champion"] is False
    assert g["defensive_exits_live"] is True
    assert "SELL ≠ buy" in g["line"]
    assert "exit_policy" in g["line"]
    assert "TP/SL live" in g["line"]
    assert g["line"].count("TP/SL live") == 1
    assert g["line"].startswith("on · TP/SL live")
    assert g["edge_claim"] == PROMOTE_EDGE_CLAIM
    assert g["deflated_sharpe"] is False
    # Prefer claim when it fits; thin ceiling keeps early TP/SL live.
    assert "not Deflated Sharpe" in g["line"]
    thin = build_promote_contract_glance(
        {"promote_experiment_strategy": True}, line_n=40
    )
    assert thin["edge_claim"] == PROMOTE_EDGE_CLAIM
    assert thin["deflated_sharpe"] is False
    assert thin["defensive_exits_live"] is True
    assert len(thin["line"]) == 40
    assert "TP/SL live" in thin["line"]
    assert thin["line"].startswith("on · TP/SL live")


def test_promote_contract_glance_on_preserve_defensive() -> None:
    """Promote entry veto ≠ freeze — speak TP/SL live (tradermonty peer)."""
    g = build_promote_contract_glance({"promote_experiment_strategy": True})
    assert g["defensive_exits_live"] is True
    assert "TP/SL live" in g["line"]
    calm = build_promote_contract_glance({"promote_experiment_strategy": False})
    assert calm["defensive_exits_live"] is False
    assert "TP/SL" not in calm["line"]
    empty = build_promote_contract_glance(None)
    assert empty["defensive_exits_live"] is False


def test_promote_contract_glance_empty_runtime() -> None:
    g = build_promote_contract_glance(None)
    assert g["ready"] is False
    assert g["line"] == ""
    assert g["edge_claim"] == ""
    assert g["deflated_sharpe"] is False
    assert g["defensive_exits_live"] is False


def test_promote_contract_glance_in_snapshot(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    g = snap["promote_contract_glance"]
    assert g["ready"] is True
    assert g["entry_veto_only"] is True
    assert "entry veto" in g["line"]


def test_promote_contract_glance_in_chart_payload(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    g = load_chart_payload(tmp_path)["promote_contract_glance"]
    assert g["ready"] is True
    assert g["exits_via_champion"] is False
    assert "exit_policy" in g["line"]


def test_promote_contract_glance_parity_templates() -> None:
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
        assert "promote_contract_glance" in text, name
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert "renderPromoteContractGlance" in charts_js
    assert "promote_contract_glance" in charts_js
    assert 'document.querySelector("section.promote-contract-glance")' in charts_js
