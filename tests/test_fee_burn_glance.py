"""Fee-burn glance (display only)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from openbb_backend.desk import (
    FEE_BURN_LINE_CHARS,
    _clip_fee_burn_line,
    _coerce_fee_burn_line_chars,
    build_fee_burn_glance,
    build_scan_log_fee_burn_glance,
)


def test_fee_burn_parity_templates() -> None:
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
        assert "fee_burn_glance" in text, name
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert "renderFeeBurnGlance" in charts_js
    assert "fee_burn_glance" in charts_js
    assert 'document.querySelector("section.fee-burn-glance")' in charts_js
    charts_html = (root / "desk_charts.html").read_text(encoding="utf-8")
    assert '"charts-fee-burn-h"' in charts_html


def test_fee_burn_glance_empty() -> None:
    empty = build_fee_burn_glance(None, None)
    assert empty["ready"] is False
    assert empty["defensive_exits_live"] is False
    assert build_fee_burn_glance(0, 10_000)["ready"] is False
    assert build_fee_burn_glance(-1, 10_000)["ready"] is False
    # Known fees + bad start → warn start n/a (not silent empty).
    g0 = build_fee_burn_glance(50, 0)
    assert g0["ready"] is True
    assert g0["tone"] == "warn"
    assert g0["defensive_exits_live"] is False
    assert "start n/a" in g0["line"]
    assert "TP/SL" not in g0["line"]


def test_fee_burn_glance_warn_when_fees_unreadable() -> None:
    """None fees + known start → warn n/a (never invent calm €0 / 0% start)."""
    g = build_fee_burn_glance(None, 10_000.0)
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["fees"] is None
    assert g["high"] is False
    assert "n/a" in g["line"]
    assert "unreadable" in g["line"]
    assert "€0.00" not in g["line"]
    assert "0.0%" not in g["line"]
    assert "quiet" not in g["line"]


def test_fee_burn_glance_warn_when_start_unreadable() -> None:
    """Known fees + None/bool start → warn start n/a (never invent calm empty)."""
    g = build_fee_burn_glance(50.0, None)
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["fees"] == 50.0
    assert g["initial"] is None
    assert g["high"] is False
    assert g["line"] == "start n/a · unreadable"
    assert "quiet" not in g["line"]
    assert "0.0%" not in g["line"]
    # Bool start with known fees — speak warn (never True→€1 seed %).
    g2 = build_fee_burn_glance(50.0, True)  # type: ignore[arg-type]
    assert g2["ready"] is True
    assert g2["tone"] == "warn"
    assert "start n/a" in g2["line"]
    assert g2["initial"] is None


def test_fee_burn_glance_refuses_bool_fees_capital_realized() -> None:
    """tradermonty #700/#655: True→€1 fees / €1 start / €1 P&L must not invent."""
    assert build_fee_burn_glance(True, 10_000.0)["ready"] is False  # type: ignore[arg-type]
    assert build_fee_burn_glance(False, 10_000.0)["ready"] is False  # type: ignore[arg-type]
    # Damaged realized stays silent (no invent fees>P&L from True→€1).
    g = build_fee_burn_glance(50.0, 10_000.0, realized_pnl=True)  # type: ignore[arg-type]
    assert g["ready"] is True
    assert g["realized"] is None
    assert g["fees_gt_realized"] is False
    assert "P&L" not in g["line"]
    # Damaged threshold falls back to 2% (not invent "off" from False).
    g2 = build_fee_burn_glance(50.0, 10_000.0, threshold=False)  # type: ignore[arg-type]
    assert g2["ready"] is True
    assert g2["tone"] == "quiet"
    assert g2["high"] is False
    # True→100% must not clear a real 3% burn (shared _coerce_fee_burn_pct).
    g3 = build_fee_burn_glance(300.0, 10_000.0, threshold=True)  # type: ignore[arg-type]
    assert g3["ready"] is True
    assert g3["high"] is True
    assert g3["tone"] == "warn"
    assert g3["defensive_exits_live"] is True
    assert "TP/SL live" in g3["line"]


def test_fee_burn_glance_keeps_tiny_nonzero_pct() -> None:
    """A real €2 commission must not print as a flat 0.0% of start."""
    g = build_fee_burn_glance(2.0, 100_000.0)
    assert g["ready"] is True
    assert "€2.00 fees" in g["line"]
    assert "0.002% start" in g["line"]
    assert "0.0% start" not in g["line"]
    exact = build_fee_burn_glance(50.0, 10_000.0)
    assert "0.5% start" in exact["line"]


def test_fee_burn_glance_keeps_tiny_nonzero_headroom_pp() -> None:
    """A real €4 remainder must not print as a spent 0pp left."""
    near = build_fee_burn_glance(1_996.0, 100_000.0)
    assert near["ready"] is True
    assert near["high"] is False
    assert "€4" in near["line"]
    assert "0.004pp left" in near["line"]
    assert "0pp left" not in near["line"]
    exact = build_fee_burn_glance(50.0, 10_000.0)
    assert "1.5pp left" in exact["line"]


def test_fee_burn_glance_keeps_remaining_cents() -> None:
    """Live €1,901.83 fees cannot print remaining €98 beside stored 98.17."""
    live = build_fee_burn_glance(
        1_901.83,
        100_000.0,
        realized_pnl=2_200.03,
    )
    assert live["ready"] is True
    assert live["high"] is False
    assert live["headroom_eur"] == 98.17
    assert "€1,901.83 fees" in live["line"]
    assert "€98.17 ·" in live["line"]
    assert "€98 ·" not in live["line"]
    assert "quiet" in live["line"]
    assert not live["line"].endswith("…")
    tiny = build_fee_burn_glance(1_999.65, 100_000.0)
    assert tiny["headroom_eur"] == 0.35
    assert "€0.35 ·" in tiny["line"]
    assert "€0 ·" not in tiny["line"]
    whole = build_fee_burn_glance(50.0, 10_000.0)
    assert "€150 · 1.5pp left" in whole["line"]
    assert "warn €200 · 2%" in whole["line"]


def test_fee_burn_glance_keeps_warn_ceiling_cents() -> None:
    """A cent start cannot print warn €2,000 beside stored 2000.01."""
    start = build_fee_burn_glance(50.0, 10_000.37)
    assert start["limit_eur"] == 200.01
    assert start["headroom_eur"] == 150.01
    assert "warn €200.01 · 2%" in start["line"]
    assert "€150.01 ·" in start["line"]
    assert "warn €200 ·" not in start["line"]
    leftover = build_fee_burn_glance(1_901.83, 99_981.50)
    assert leftover["limit_eur"] == 1999.63
    assert leftover["headroom_eur"] == 97.80
    assert "warn €1,999.63 · 2%" in leftover["line"]
    assert "warn €2,000 ·" not in leftover["line"]
    tiny = build_fee_burn_glance(0.10, 17.50)
    assert tiny["limit_eur"] == 0.35
    assert "warn €0.35 · 2%" in tiny["line"]
    assert "warn €0 ·" not in tiny["line"]
    high = build_fee_burn_glance(250.0, 10_000.37)
    assert high["high"] is True
    assert "≥ €200.01 · 2%" in high["line"] or ">= €200.01 · 2%" in high["line"]
    whole = build_fee_burn_glance(1_901.83, 100_000.0, realized_pnl=2_200.03)
    assert "warn €2,000 · 2%" in whole["line"]
    assert not whole["line"].endswith("…")
    assert len(start["line"]) <= FEE_BURN_LINE_CHARS
    assert len(leftover["line"]) <= FEE_BURN_LINE_CHARS
    assert len(tiny["line"]) <= FEE_BURN_LINE_CHARS
    assert len(high["line"]) <= FEE_BURN_LINE_CHARS


def test_fee_burn_glance_quiet() -> None:
    g = build_fee_burn_glance(50.0, 10_000.0)
    assert g["ready"] is True
    assert g["tone"] == "quiet"
    assert g["high"] is False
    assert g["defensive_exits_live"] is False
    assert g["fees_gt_realized"] is False
    assert g["limit_eur"] == 200.0
    assert g["headroom_eur"] == 150.0
    assert g["headroom_pp"] == 1.5
    assert g["threshold_pct"] == 2.0
    assert "€50.00" in g["line"]
    assert "0.5%" in g["line"]
    assert "warn €200 · 2%" in g["line"]
    assert "€150 · 1.5pp left" in g["line"]
    assert "quiet" in g["line"]
    assert "P&L" not in g["line"]
    assert "TP/SL" not in g["line"]


def test_fee_burn_glance_warn() -> None:
    g = build_fee_burn_glance(250.0, 10_000.0)
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["high"] is True
    assert g["defensive_exits_live"] is True
    assert g["limit_eur"] == 200.0
    assert g["headroom_eur"] == 0.0
    assert g["headroom_pp"] == 0.0
    assert "2.5%" in g["line"]
    assert "≥ €200 · 2%" in g["line"] or ">= €200 · 2%" in g["line"]
    assert g["line"].startswith("€250.00 fees · high · TP/SL live")
    assert "TP/SL live" in g["line"]
    assert g["line"].count("TP/SL live") == 1


def test_fee_burn_glance_high_preserve_defensive() -> None:
    """Fee-drag high ≠ freeze — speak TP/SL live (tradermonty / Conc peer)."""
    g = build_fee_burn_glance(250.0, 10_000.0)
    assert g["defensive_exits_live"] is True
    assert "TP/SL live" in g["line"]
    calm = build_fee_burn_glance(50.0, 10_000.0)
    assert calm["defensive_exits_live"] is False
    assert "TP/SL" not in calm["line"]
    na = build_fee_burn_glance(None, 10_000.0)
    assert na["defensive_exits_live"] is False
    assert "TP/SL" not in na["line"]


def test_fee_burn_glance_high_clip_keeps_tp_sl() -> None:
    """Thin / 96-char ceilings must keep early status + TP/SL live."""
    g = build_fee_burn_glance(250.0, 10_000.0, line_n=40)
    assert g["defensive_exits_live"] is True
    assert "high" in g["line"]
    assert "TP/SL live" in g["line"]
    assert g["line"].startswith("€250.00 fees · high · TP/SL live")
    assert len(g["line"]) <= 40


def test_fee_burn_glance_threshold_edge() -> None:
    g = build_fee_burn_glance(200.0, 10_000.0, threshold=0.02)
    assert g["ready"] is True
    assert g["high"] is True
    assert g["tone"] == "warn"
    assert g["defensive_exits_live"] is True
    assert "TP/SL live" in g["line"]
    assert g["limit_eur"] == 200.0
    assert g["headroom_eur"] == 0.0


def test_fee_burn_glance_vs_realized_quiet() -> None:
    g = build_fee_burn_glance(50.0, 10_000.0, realized_pnl=120.0)
    assert g["ready"] is True
    assert g["tone"] == "quiet"
    assert g["high"] is False
    assert g["defensive_exits_live"] is False
    assert g["fees_gt_realized"] is False
    assert g["realized"] == 120.0
    assert g["headroom_eur"] == 150.0
    assert "vs €+120.00 P&L" in g["line"]
    assert "vs €120.00 P&L" not in g["line"]
    assert "warn €200 · 2%" in g["line"]
    assert "quiet" in g["line"]
    assert "TP/SL" not in g["line"]


def test_fee_burn_glance_fees_eat_realized() -> None:
    """Portfolio AI / summarize_trades: fees > realized → warn even under 2% start."""
    g = build_fee_burn_glance(80.0, 10_000.0, realized_pnl=40.0)
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["high"] is True
    assert g["defensive_exits_live"] is True
    assert g["fees_gt_realized"] is True
    assert g["limit_eur"] == 200.0
    assert g["headroom_eur"] == 120.0
    assert g["headroom_pp"] == 1.2
    assert "fees>P&L" in g["line"]
    assert "vs €+40.00 P&L" in g["line"]
    assert "vs €40.00 P&L" not in g["line"]
    assert "warn €200 · 2%" in g["line"]
    assert "€120" in g["line"]
    assert g["line"].startswith("€80.00 fees · fees>P&L · TP/SL live")
    assert "TP/SL live" in g["line"]
    # Headroom pp may clip under FEE_BURN_LINE_CHARS after early TP/SL.
    assert g["headroom_pp"] == 1.2
    assert g["headroom_eur"] == 120.0


def test_fee_burn_glance_fees_vs_zero_realized_after_sells() -> None:
    """Closed sells with €0 net still compare — fees eating flat P&L."""
    g = build_fee_burn_glance(50.0, 10_000.0, realized_pnl=0.0)
    assert g["fees_gt_realized"] is True
    assert g["tone"] == "warn"
    assert g["defensive_exits_live"] is True
    assert "fees>P&L" in g["line"]
    assert "TP/SL live" in g["line"]
    assert g["headroom_eur"] == 150.0
    assert "vs €+0.00 P&L" in g["line"]


def test_fee_burn_glance_vs_realized_speaks_overview_euro() -> None:
    """Overview Realized ``€+2,200.03`` cannot sit beside unsigned ``vs €2,200.03``."""
    live = build_fee_burn_glance(1_901.83, 100_000.0, realized_pnl=2_200.03)
    assert "vs €+2,200.03 P&L" in live["line"]
    assert "vs €2,200.03 P&L" not in live["line"]
    assert not live["line"].endswith("…")
    assert len(live["line"]) <= FEE_BURN_LINE_CHARS
    loss = build_fee_burn_glance(50.0, 10_000.0, realized_pnl=-40.0)
    assert "vs €-40.00 P&L" in loss["line"]
    assert "fees>P&L" in loss["line"]


def test_fee_burn_glance_realized_thin_unreadable() -> None:
    """Partial readable closes → vs € · thin + share + vs readable + lean + Δ."""
    g = build_fee_burn_glance(
        50.0,
        10_000.0,
        realized_pnl=5.5,
        n_sells=2,
        n_readable=1,
    )
    assert g["ready"] is True
    assert g["realized"] == 5.5
    assert g["realized_unreadable"] == 1
    assert g["realized_unreadable_share_pct"] == 50.0
    assert g["realized_unreadable_share_severity"] == "hot"
    assert g["realized_unreadable_share_warn"] is True
    assert g["realized_readable_n"] == 1
    assert g["realized_readable_share_pct"] == 50.0
    assert g["realized_readable_share_severity"] == ""
    assert g["realized_readable_share_warn"] is False
    # Sole hot vs mid readable → clash warn (share labels ≠ severity agree).
    assert (
        g["realized_unreadable_vs_readable_lean"]
        == "unreadable vs readable clash · unreadable hot · readable ok"
    )
    assert g["realized_unreadable_vs_readable_lean_warn"] is True
    # 50%−50% → thin Δ 0pp (lean alone ≠ spread distance).
    assert g["realized_unreadable_vs_readable_delta_pp"] == 0
    assert g["realized_unreadable_vs_readable_delta_severity"] == "thin"
    assert (
        g["realized_unreadable_vs_readable_lean_vs_delta"] == "align · thin"
    )
    assert g["realized_unreadable_vs_readable_lean_vs_delta_warn"] is False
    assert g["realized_unreadable_vs_readable_delta_lead"] == ""
    # 0pp thin → no lead → size silent (lead name ≠ invent magnitude).
    assert g["realized_unreadable_vs_readable_delta_lead_size"] is None
    assert g["realized_unreadable_vs_readable_delta_lead_size_louder_pct"] is None
    assert (
        g["realized_unreadable_vs_readable_delta_lead_size_quieter_pct"] is None
    )
    assert "vs €+5.50 P&L" in g["line"]
    assert "vs €5.50 P&L" not in g["line"]
    assert "thin · 1 unreadable" in g["line"]
    assert g["defensive_exits_live"] is True
    assert "fees>P&L" in g["line"]
    assert "TP/SL live" in g["line"]
    # Lean/Δ may clip under FEE_BURN_LINE_CHARS — meta still speaks.
    assert g["line"].endswith("…") or "unreadable vs readable clash" in g["line"]
    # Quiet unreadable + strong readable (1 of 5 = 20% / 80%).
    qshare = build_fee_burn_glance(
        50.0,
        10_000.0,
        realized_pnl=5.5,
        n_sells=5,
        n_readable=4,
    )
    assert qshare["realized_unreadable"] == 1
    assert qshare["realized_unreadable_share_pct"] == 20.0
    assert qshare["realized_unreadable_share_severity"] == "quiet"
    assert qshare["realized_unreadable_share_warn"] is False
    assert qshare["realized_readable_n"] == 4
    assert qshare["realized_readable_share_pct"] == 80.0
    assert qshare["realized_readable_share_severity"] == "strong"
    assert (
        qshare["realized_unreadable_vs_readable_lean"]
        == "unreadable vs readable align · quiet|strong"
    )
    assert qshare["realized_unreadable_vs_readable_lean_warn"] is False
    assert qshare["realized_unreadable_vs_readable_delta_pp"] == -60
    assert qshare["realized_unreadable_vs_readable_delta_severity"] == "wide"
    assert (
        qshare["realized_unreadable_vs_readable_lean_vs_delta"] == "align · wide"
    )
    # quiet|strong + wide stays calm (adverse warn is hot|thin only).
    assert qshare["realized_unreadable_vs_readable_lean_vs_delta_warn"] is False
    assert qshare["realized_unreadable_vs_readable_delta_lead"] == "readable"
    # Lead name ≠ magnitude — 80÷20 = 4× + named sides.
    assert qshare["realized_unreadable_vs_readable_delta_lead_size"] == 4.0
    assert (
        qshare["realized_unreadable_vs_readable_delta_lead_size_louder_pct"]
        == 80.0
    )
    assert (
        qshare["realized_unreadable_vs_readable_delta_lead_size_quieter_pct"]
        == 20.0
    )
    # Line may clip under FEE_BURN_LINE_CHARS after early TP/SL — meta speaks.
    assert "thin · 1 unreadable" in qshare["line"]
    assert "fees>P&L" in qshare["line"]
    assert "TP/SL live" in qshare["line"]
    assert qshare["defensive_exits_live"] is True
    assert qshare["line"].endswith("…") or "quiet · 20%" in qshare["line"]
    # Adverse align · hot|thin + wide Δ warns.
    hot = build_fee_burn_glance(
        50.0,
        10_000.0,
        realized_pnl=5.5,
        n_sells=4,
        n_readable=1,
    )
    assert hot["realized_unreadable_vs_readable_delta_pp"] == 50
    assert hot["realized_unreadable_vs_readable_delta_severity"] == "wide"
    assert hot["realized_unreadable_vs_readable_lean_vs_delta_warn"] is True
    assert hot["realized_unreadable_vs_readable_delta_lead"] == "unreadable"
    # 75÷25 = 3× + named unreadable|readable sides.
    assert hot["realized_unreadable_vs_readable_delta_lead_size"] == 3.0
    assert hot["realized_unreadable_vs_readable_delta_lead_size_louder_pct"] == 75.0
    assert (
        hot["realized_unreadable_vs_readable_delta_lead_size_quieter_pct"] == 25.0
    )
    assert (
        hot["realized_unreadable_vs_readable_delta_lead_size_sides"]
        == "unreadable 75% · readable 25%"
    )
    # 96-char line drops lead/size/sides — fold keeps them; hot|thin opens.
    assert "Δ lead · unreadable" not in hot["line"] or hot["line"].endswith("…")
    assert "Δ lead · unreadable" in hot["realized_cascade"]
    assert "Δ lead size · 3×" in hot["realized_cascade"]
    assert (
        "Δ lead size sides · unreadable 75% · readable 25%"
        in hot["realized_cascade"]
    )
    assert hot["realized_cascade_warn"] is True
    # Unclipped line already speaks the cascade — fold stays empty.
    full = build_fee_burn_glance(
        50.0,
        10_000.0,
        realized_pnl=5.5,
        n_sells=4,
        n_readable=1,
        line_n=400,
    )
    assert "Δ lead size sides · unreadable 75% · readable 25%" in full["line"]
    assert full["realized_cascade"] == ""
    assert full["realized_cascade_warn"] is False
    # All-readable stays silent on thin.
    quiet = build_fee_burn_glance(
        50.0, 10_000.0, realized_pnl=5.5, n_sells=1, n_readable=1
    )
    assert quiet["realized_unreadable"] == 0
    assert quiet["realized_unreadable_share_pct"] is None
    assert quiet["realized_readable_n"] is None
    assert quiet["realized_unreadable_vs_readable_lean"] == ""
    assert quiet["realized_unreadable_vs_readable_delta_pp"] is None
    assert quiet["realized_unreadable_vs_readable_delta_lead"] == ""
    assert quiet["realized_unreadable_vs_readable_delta_lead_size"] is None
    assert "thin" not in quiet["line"]
    assert "readable" not in quiet["line"]
    assert quiet["realized_cascade"] == ""
    assert quiet["realized_cascade_warn"] is False
    # Bool refuse → no invent thin.
    bad = build_fee_burn_glance(
        50.0,
        10_000.0,
        realized_pnl=5.5,
        n_sells=True,  # type: ignore[arg-type]
        n_readable=1,
    )
    assert bad["realized_unreadable"] == 0
    assert bad["realized_unreadable_share_pct"] is None
    assert bad["realized_readable_n"] is None
    assert bad["realized_unreadable_vs_readable_lean"] == ""
    assert bad["realized_unreadable_vs_readable_delta_pp"] is None
    assert bad["realized_unreadable_vs_readable_delta_lead"] == ""
    assert bad["realized_unreadable_vs_readable_delta_lead_size"] is None
    assert "thin" not in bad["line"]
    # 2/3 unreadable cannot print whole 67% beside counts that already said 2/3.
    tenth = build_fee_burn_glance(
        50.0,
        10_000.0,
        realized_pnl=5.5,
        n_sells=3,
        n_readable=1,
    )
    assert tenth["realized_unreadable"] == 2
    assert tenth["realized_unreadable_share_pct"] == 66.7
    assert tenth["realized_readable_share_pct"] == 33.3
    assert tenth["realized_unreadable_vs_readable_delta_pp"] == 33.4
    assert (
        tenth["realized_unreadable_vs_readable_delta_lead_size_sides"]
        == "unreadable 66.7% · readable 33.3%"
    )
    assert "67%" not in tenth["realized_cascade"]
    assert "67%" not in tenth["line"]


def test_clip_fee_burn_line_refuses_bool_ceiling() -> None:
    """True→1 must not invent line[:True]; False must not wipe via [:False]."""
    long = "x" * 120
    assert len(long) > FEE_BURN_LINE_CHARS
    default = _clip_fee_burn_line(long)
    assert len(default) == FEE_BURN_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: FEE_BURN_LINE_CHARS - 1] + "…"
    assert _clip_fee_burn_line(long, True) == default
    assert _clip_fee_burn_line(long, False) == default
    assert _clip_fee_burn_line(long, 0) == default
    assert _coerce_fee_burn_line_chars(True) == FEE_BURN_LINE_CHARS
    assert _coerce_fee_burn_line_chars(False) == FEE_BURN_LINE_CHARS
    thin = _clip_fee_burn_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12


def test_fee_burn_glance_refuses_bool_line_ceiling() -> None:
    """line_n=True must not invent a one-char strip; False must not wipe."""
    g = build_fee_burn_glance(50.0, 10_000.0)
    g_bool = build_fee_burn_glance(50.0, 10_000.0, line_n=True)
    g_false = build_fee_burn_glance(50.0, 10_000.0, line_n=False)
    assert g_bool["line"] == g["line"]
    assert g_false["line"] == g["line"]
    assert len(g["line"]) <= FEE_BURN_LINE_CHARS
    assert "€50.00" in g["line"]


def test_charts_fee_burn_renders_realized_cascade() -> None:
    """Charts fee-burn uses the same fold the desk macros already show."""
    js = Path("openbb_backend/static/charts.js").read_text(encoding="utf-8")
    start = js.index("function renderFeeBurnGlance")
    block = js[start : js.index("function renderStuckCapitalGlance")]
    assert "realized_cascade" in block
    assert "fee-burn-realized-lean" in block
    assert "realized lean " in block
    macros = Path("openbb_backend/templates/macros.html").read_text(
        encoding="utf-8"
    )
    assert "fee-burn-realized-lean" in macros


def _write_dec16_fee_book(root: Path) -> None:
    """16 Dec 23:46 had only the BTC buy fee; later rotation added more."""
    rows = [
        {
            "type": "BUY",
            "timestamp": "2026-12-16 21:37:09",
            "symbol": "BTC-USD",
            "quantity": 0.15,
            "price": 44028.73,
            "commission": 16.51,
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-19 01:08:18",
            "symbol": "BTC-USD",
            "quantity": 0.15,
            "price": 45000.0,
            "commission": 16.88,
            "profit_loss": 129.0,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-19 01:15:20",
            "symbol": "ETH-USD",
            "quantity": 4.39,
            "price": 1546.25,
            "commission": 16.96,
        },
    ]
    (root / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )


def test_scan_log_fee_burn_uses_that_scan_fees_not_live(tmp_path: Path) -> None:
    """A 16 Dec archive must not inherit later fills' cumulative fee burn."""
    _write_dec16_fee_book(tmp_path)
    live = build_fee_burn_glance(50.35, 100_000.0, realized_pnl=129.0)
    assert live["ready"] is True
    assert "€50.35" in live["line"]
    day = build_scan_log_fee_burn_glance(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T23:46:39Z",
        initial=100_000.0,
        live_glance=live,
        now=datetime(2026, 12, 22, 1, 0, 0, tzinfo=timezone.utc),
    )
    assert day["ready"] is True
    assert day["fees"] == 16.51
    assert "€16.51" in day["line"]
    assert "€50.35" not in day["line"]
    # No sells yet at that clock — do not invent the later rotation P&L.
    assert day["realized"] is None
    assert "P&L" not in day["line"]


def test_scan_log_fee_burn_today_keeps_live(tmp_path: Path) -> None:
    """Today's UTC scan-log keeps the live fee-burn glance."""
    _write_dec16_fee_book(tmp_path)
    live = build_fee_burn_glance(50.35, 100_000.0, realized_pnl=129.0)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    got = build_scan_log_fee_burn_glance(
        tmp_path,
        today,
        scan_time=f"{today}T12:00:00Z",
        initial=100_000.0,
        live_glance=live,
    )
    assert got == live


def test_scan_log_fee_burn_missing_clock(tmp_path: Path) -> None:
    """Missing archive clock speaks missing — does not invent today's burn."""
    _write_dec16_fee_book(tmp_path)
    live = build_fee_burn_glance(50.35, 100_000.0)
    got = build_scan_log_fee_burn_glance(
        tmp_path,
        "2026-12-16",
        scan_time=None,
        body="",
        initial=100_000.0,
        live_glance=live,
        now=datetime(2026, 12, 22, 1, 0, 0, tzinfo=timezone.utc),
    )
    assert got["ready"] is True
    assert got["tone"] == "unknown"
    assert "fee-burn clock missing" in got["line"]
    assert "€50.35" not in got["line"]


def test_scan_log_fee_burn_missing_day(tmp_path: Path) -> None:
    live = build_fee_burn_glance(50.35, 100_000.0)
    missing_day = build_scan_log_fee_burn_glance(
        tmp_path,
        True,  # type: ignore[arg-type]
        scan_time="2026-12-16T23:46:39Z",
        initial=100_000.0,
        live_glance=live,
    )
    assert "fee-burn day missing" in missing_day["line"]
    bad = build_scan_log_fee_burn_glance(
        tmp_path,
        "not-a-day",
        scan_time="2026-12-16T23:46:39Z",
        initial=100_000.0,
        live_glance=live,
    )
    assert "fee-burn day missing" in bad["line"]
