"""Stuck-capital glance (A15 / portfolio AI; display only)."""

from __future__ import annotations

from openbb_backend.desk import (
    STUCK_CAPITAL_GLANCE_BIT_CAP,
    STUCK_CAPITAL_GLANCE_SYMBOLS_CAP,
    STUCK_CAPITAL_LINE_CHARS,
    _clip_stuck_capital_line,
    _coerce_stuck_capital_line_chars,
    _coerce_stuck_capital_name_cap,
    build_stuck_capital_glance,
    stuck_capital_sort_key,
)


def test_stuck_capital_glance_empty() -> None:
    assert build_stuck_capital_glance(None)["ready"] is False
    assert build_stuck_capital_glance([])["ready"] is False
    assert build_stuck_capital_glance([{"unrealized_pct": -1}])["ready"] is False


def test_stuck_capital_glance_one() -> None:
    g = build_stuck_capital_glance(
        [{"symbol": "EXPE", "unrealized_pct": -3.2, "held": "1.2d"}]
    )
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["count"] == 1
    assert g["symbols"] == ["EXPE"]
    assert "1 past min-hold underwater" in g["line"]
    assert "EXPE -3.2%" in g["line"]


def test_stuck_capital_glance_refuses_bool_pct() -> None:
    """Bool/NaN unrealized_pct must not invent flat ±0.0% on the stuck line."""
    import math

    g = build_stuck_capital_glance(
        [
            {"symbol": "BOOL", "unrealized_pct": True, "held": "2d"},
            {"symbol": "NAN", "unrealized_pct": math.nan, "held": "2d"},
            {"symbol": "OK", "unrealized_pct": -2.5, "held": "2d"},
        ]
    )
    assert g["ready"] is True
    assert g["count"] == 3
    # Readable underwater first; bool/NaN n/a last (never True→1% mid-pack).
    assert g["symbols"][0] == "OK"
    assert "OK -2.5%" in g["line"]
    assert "BOOL n/a" in g["line"]
    assert "NAN n/a" in g["line"]
    assert "+0.0%" not in g["line"]
    assert "True" not in g["line"]


def test_stuck_capital_sort_worst_first() -> None:
    """xang1234 + portfolio AI: deep traps before mild / bool invent."""
    rows = [
        {"symbol": "MILD", "unrealized_pct": -0.5},
        {"symbol": "JUNK", "unrealized_pct": True},
        {"symbol": "DEEP", "unrealized_pct": -15.0},
        {"symbol": "MID", "unrealized_pct": -4.0},
        {"symbol": "GAP", "unrealized_pct": None},
    ]
    ranked = sorted(rows, key=stuck_capital_sort_key)
    assert [r["symbol"] for r in ranked] == [
        "DEEP",
        "MID",
        "MILD",
        "JUNK",
        "GAP",
    ]
    # Bare float(or 0) would rank True→1 ahead of honest underwater.
    invent = sorted(
        rows, key=lambda r: float(r.get("unrealized_pct") or 0.0)
    )
    assert invent[0]["symbol"] == "DEEP"
    assert invent[-1]["symbol"] == "JUNK"

    g = build_stuck_capital_glance(rows, bit_n=2, symbols_n=2)
    assert g["symbols"] == ["DEEP", "MID"]
    assert "DEEP -15.0%" in g["line"]
    assert "MID -4.0%" in g["line"]
    assert "MILD" not in g["line"]
    assert "+3 more" in g["line"]


def test_stuck_capital_glance_refuses_bool_name_cap() -> None:
    """True→1 must not invent a one-name A15 strip via rows[:True]."""
    assert (
        _coerce_stuck_capital_name_cap(True) == STUCK_CAPITAL_GLANCE_BIT_CAP
    )
    assert (
        _coerce_stuck_capital_name_cap(False) == STUCK_CAPITAL_GLANCE_BIT_CAP
    )
    assert _coerce_stuck_capital_name_cap(0) == STUCK_CAPITAL_GLANCE_BIT_CAP
    assert _coerce_stuck_capital_name_cap(None) == STUCK_CAPITAL_GLANCE_BIT_CAP
    assert _coerce_stuck_capital_name_cap(2) == 2
    assert (
        _coerce_stuck_capital_name_cap(
            True, default=STUCK_CAPITAL_GLANCE_SYMBOLS_CAP
        )
        == STUCK_CAPITAL_GLANCE_SYMBOLS_CAP
    )

    stuck = [
        {"symbol": f"S{i}", "unrealized_pct": -1.0 * (i + 1)} for i in range(5)
    ]
    g_true = build_stuck_capital_glance(stuck, bit_n=True, symbols_n=True)
    assert g_true["ready"] is True
    assert g_true["count"] == 5
    assert len(g_true["symbols"]) == STUCK_CAPITAL_GLANCE_SYMBOLS_CAP
    # Worst-first: S4 −5% · S3 −4% · S2 −3% (not mild S0 first).
    assert g_true["symbols"] == ["S4", "S3", "S2", "S1", "S0"][
        : STUCK_CAPITAL_GLANCE_SYMBOLS_CAP
    ]
    assert "S4 -5.0%" in g_true["line"]
    assert "S3 -4.0%" in g_true["line"]
    assert "S2 -3.0%" in g_true["line"]
    assert "+2 more" in g_true["line"]
    assert "S0" not in g_true["line"]
    # Without refuse, bit_n=True → rows[:1] + "+4 more".
    assert "+4 more" not in g_true["line"]

    g_false = build_stuck_capital_glance(stuck, bit_n=False, symbols_n=False)
    assert len(g_false["symbols"]) == STUCK_CAPITAL_GLANCE_SYMBOLS_CAP
    assert "S4 -5.0%" in g_false["line"]
    assert "+2 more" in g_false["line"]

    g_short = build_stuck_capital_glance(stuck, bit_n=2, symbols_n=2)
    assert g_short["symbols"] == ["S4", "S3"]
    assert "S4 -5.0%" in g_short["line"]
    assert "S3 -4.0%" in g_short["line"]
    assert "S2" not in g_short["line"]
    assert "+3 more" in g_short["line"]


def test_stuck_capital_glance_truncates_extra() -> None:
    stuck = [
        {"symbol": f"S{i}", "unrealized_pct": -1.0 * (i + 1)} for i in range(5)
    ]
    g = build_stuck_capital_glance(stuck)
    assert g["ready"] is True
    assert g["count"] == 5
    assert "S4 -5.0%" in g["line"]
    assert "S3 -4.0%" in g["line"]
    assert "S2 -3.0%" in g["line"]
    assert "+2 more" in g["line"]
    assert "S0" not in g["line"]
    assert len(g["line"]) <= 96


def test_stuck_capital_glance_line_cap() -> None:
    stuck = [
        {
            "symbol": "VERYLONGSYMBOLNAME",
            "unrealized_pct": -12.345,
        }
        for _ in range(4)
    ]
    g = build_stuck_capital_glance(stuck)
    assert g["ready"] is True
    assert len(g["line"]) <= STUCK_CAPITAL_LINE_CHARS
    assert g["line"].endswith("…") or len(g["line"]) < STUCK_CAPITAL_LINE_CHARS


def test_clip_stuck_capital_line_refuses_bool_ceiling() -> None:
    """True→1 must not invent line[:True]; False must not wipe via [:False]."""
    long = "x" * 120
    assert len(long) > STUCK_CAPITAL_LINE_CHARS
    default = _clip_stuck_capital_line(long)
    assert len(default) == STUCK_CAPITAL_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: STUCK_CAPITAL_LINE_CHARS - 1] + "…"
    assert _clip_stuck_capital_line(long, True) == default
    assert _clip_stuck_capital_line(long, False) == default
    assert _clip_stuck_capital_line(long, 0) == default
    assert _coerce_stuck_capital_line_chars(True) == STUCK_CAPITAL_LINE_CHARS
    assert _coerce_stuck_capital_line_chars(False) == STUCK_CAPITAL_LINE_CHARS
    thin = _clip_stuck_capital_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12


def test_stuck_capital_glance_refuses_bool_line_ceiling() -> None:
    """line_n=True must not invent a one-char strip; False must not wipe."""
    stuck = [
        {
            "symbol": "VERYLONGSYMBOLNAME",
            "unrealized_pct": -12.345,
        }
        for _ in range(4)
    ]
    g = build_stuck_capital_glance(stuck)
    g_bool = build_stuck_capital_glance(stuck, line_n=True)
    g_false = build_stuck_capital_glance(stuck, line_n=False)
    assert g_bool["line"] == g["line"]
    assert g_false["line"] == g["line"]
    assert len(g["line"]) <= STUCK_CAPITAL_LINE_CHARS
    assert "past min-hold underwater" in g["line"]
