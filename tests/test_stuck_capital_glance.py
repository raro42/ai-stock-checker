"""Stuck-capital glance (A15 / portfolio AI; display only)."""

from __future__ import annotations

from datetime import datetime, timezone

from openbb_backend.desk import (
    STUCK_CAPITAL_GLANCE_BIT_CAP,
    STUCK_CAPITAL_GLANCE_SYMBOLS_CAP,
    STUCK_CAPITAL_LINE_CHARS,
    _clip_stuck_capital_line,
    _coerce_stuck_capital_line_chars,
    _coerce_stuck_capital_name_cap,
    _stuck_capital_bit,
    _stuck_capital_list_chip,
    build_scan_log_stuck_capital_glance,
    build_stuck_capital_glance,
    build_stuck_capital_note,
    stuck_capital_sort_key,
    stuck_capital_total_eur,
)


def test_stuck_capital_glance_empty() -> None:
    empty = build_stuck_capital_glance(None)
    assert empty["ready"] is False
    assert empty["defensive_exits_live"] is False
    assert build_stuck_capital_glance([])["ready"] is False
    assert build_stuck_capital_glance([{"unrealized_pct": -1}])["ready"] is False
    assert "TP/SL" not in empty["line"]


def test_stuck_capital_glance_one() -> None:
    g = build_stuck_capital_glance(
        [
            {
                "symbol": "EXPE",
                "unrealized": -420.0,
                "unrealized_pct": -3.2,
                "held": "1.2d",
            }
        ]
    )
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["count"] == 1
    assert g["symbols"] == ["EXPE"]
    assert g["total_eur"] == -420.0
    assert g["defensive_exits_live"] is True
    assert "1 past min-hold underwater · TP/SL live · €-420" in g["line"]
    assert g["line"].count("TP/SL live") == 1
    assert "EXPE €-420 · -3.2%" in g["line"]
    assert "live RR" not in g["line"]


def test_stuck_capital_bit_keeps_tiny_nonzero_pct() -> None:
    """Overview stuck ETH ``€-3 · -0.0%`` hid a real mark behind one decimal."""
    assert (
        _stuck_capital_bit(
            {
                "symbol": "ETH-USD",
                "unrealized": -3.21,
                "unrealized_pct": -0.0472,
            }
        )
        == "ETH-USD €-3.21 · -0.05%"
    )


def test_stuck_capital_bit_keeps_live_cents() -> None:
    """Market value already keeps cents; stuck cannot round ``-222.65`` to ``€-223``."""
    assert (
        _stuck_capital_bit(
            {
                "symbol": "4GLD.DE",
                "unrealized": -222.65288679966125,
                "unrealized_pct": -3.291886573038742,
            }
        )
        == "4GLD.DE €-222.65 · -3.3%"
    )
    note = build_stuck_capital_note(
        [
            {
                "symbol": "4GLD.DE",
                "unrealized": -222.65288679966125,
                "unrealized_pct": -3.291886573038742,
                "held": "16.3d",
            }
        ]
    )
    assert "€-222.65" in note
    assert "€-223" not in note


def test_stuck_capital_bit_speaks_live_rr_when_marked() -> None:
    """Top holdings already print live RR; stuck chips cannot hide that band."""
    marked = {
        "symbol": "4GLD.DE",
        "unrealized": -260.77,
        "unrealized_pct": -3.8554432417926483,
        "marked": True,
        "kind": "stock",
    }
    assert _stuck_capital_bit(marked) == "4GLD.DE €-260.77 · -3.9% · live RR ok"
    silent = dict(marked)
    silent.pop("marked")
    assert _stuck_capital_bit(silent) == "4GLD.DE €-260.77 · -3.9%"
    unmarked = dict(marked)
    unmarked["marked"] = False
    assert "live RR" not in _stuck_capital_bit(unmarked)
    g = build_stuck_capital_glance([marked])
    assert "live RR ok" in g["line"]
    assert "4GLD.DE" in g["line"]
    chip = _stuck_capital_list_chip({**marked, "held": "19.3d"})
    assert chip.endswith(" · live RR ok (19.3d)")


def test_stuck_capital_glance_speaks_tpsl_live() -> None:
    """Capital trap ≠ freeze — speak TP/SL live (tradermonty / min-hold peer)."""
    stuck = build_stuck_capital_glance(
        [
            {
                "symbol": "EXPE",
                "unrealized": -420.0,
                "unrealized_pct": -3.2,
                "held": "1.2d",
            }
        ]
    )
    assert stuck["defensive_exits_live"] is True
    assert "TP/SL live" in stuck["line"]
    thin = build_stuck_capital_glance(
        [
            {
                "symbol": "EXPE",
                "unrealized": -420.0,
                "unrealized_pct": -3.2,
                "held": "1.2d",
            }
        ],
        line_n=40,
    )
    assert "TP/SL live" in thin["line"]
    assert thin["defensive_exits_live"] is True
    quiet = build_stuck_capital_glance([])
    assert quiet["defensive_exits_live"] is False
    assert "TP/SL" not in quiet["line"]


def test_stuck_capital_glance_refuses_bool_pct() -> None:
    """Bool/NaN unrealized must not invent calm ±€0 / ±0.0% on the stuck line."""
    import math

    g = build_stuck_capital_glance(
        [
            {"symbol": "BOOL", "unrealized": True, "unrealized_pct": True, "held": "2d"},
            {
                "symbol": "NAN",
                "unrealized": math.nan,
                "unrealized_pct": math.nan,
                "held": "2d",
            },
            {
                "symbol": "OK",
                "unrealized": -250.0,
                "unrealized_pct": -2.5,
                "held": "2d",
            },
        ]
    )
    assert g["ready"] is True
    assert g["count"] == 3
    # Readable € trap first; bool/NaN n/a last (never True→€1 / True→1% mid-pack).
    assert g["symbols"][0] == "OK"
    assert "OK €-250 · -2.5%" in g["line"]
    assert "BOOL n/a" in g["line"]
    assert "NAN n/a" in g["line"]
    assert "+0.0%" not in g["line"]
    assert "True" not in g["line"]


def test_stuck_capital_sort_euro_before_pct() -> None:
    """portfolio AI count≠€: fat mild −€ beats tiny deep −% on the strip."""
    rows = [
        {
            "symbol": "TINY",
            "unrealized": -15.0,
            "unrealized_pct": -15.0,
        },
        {
            "symbol": "JUNK",
            "unrealized": True,
            "unrealized_pct": True,
        },
        {
            "symbol": "FAT",
            "unrealized": -2400.0,
            "unrealized_pct": -2.0,
        },
        {
            "symbol": "MID",
            "unrealized": -400.0,
            "unrealized_pct": -4.0,
        },
        {
            "symbol": "PCTONLY",
            "unrealized": None,
            "unrealized_pct": -12.0,
        },
        {"symbol": "GAP", "unrealized": None, "unrealized_pct": None},
    ]
    ranked = sorted(rows, key=stuck_capital_sort_key)
    assert [r["symbol"] for r in ranked] == [
        "FAT",
        "MID",
        "TINY",
        "PCTONLY",
        "JUNK",
        "GAP",
    ]
    # Bare % sort would put TINY (−15%) ahead of FAT (−€2400 / −2%).
    invent_pct = sorted(
        rows,
        key=lambda r: float(r.get("unrealized_pct") or 0.0),
    )
    assert invent_pct[0]["symbol"] == "TINY"
    assert invent_pct[1]["symbol"] == "PCTONLY"

    g = build_stuck_capital_glance(rows, bit_n=2, symbols_n=2)
    assert g["symbols"] == ["FAT", "MID"]
    # Book total includes clipped TINY (−€15) — count/+N alone hid trap size.
    assert g["total_eur"] == -2815.0
    assert "6 past min-hold underwater · TP/SL live · €-2,815" in g["line"]
    assert g["defensive_exits_live"] is True
    assert g["line"].count("TP/SL live") == 1
    # 112-char ceiling keeps FAT and MID; TINY still drops behind ``+N more``.
    assert "FAT €-2,400" in g["line"]
    assert "MID €-400" in g["line"]
    assert "TINY" not in g["line"]
    assert "+4 more" in g["line"]


def test_stuck_capital_total_eur_refuses_bool_and_sums() -> None:
    """portfolio AI count≠€: bool/gap never invent €0; readable sleeves sum."""
    assert stuck_capital_total_eur(None) is None
    assert stuck_capital_total_eur([]) is None
    assert (
        stuck_capital_total_eur(
            [
                {"symbol": "BOOL", "unrealized": True},
                {"symbol": "GAP", "unrealized": None},
            ]
        )
        is None
    )
    assert (
        stuck_capital_total_eur(
            [
                {"symbol": "FAT", "unrealized": -2400.0},
                {"symbol": "BOOL", "unrealized": True},
                {"symbol": "MID", "unrealized": -400.0},
            ]
        )
        == -2800.0
    )


def test_stuck_capital_note_speaks_total_eur() -> None:
    """Overview stuck_note speaks book trap € beside name count."""
    assert build_stuck_capital_note(None) == ""
    assert build_stuck_capital_note([]) == ""
    note = build_stuck_capital_note(
        [
            {
                "symbol": "FAT",
                "unrealized": -2400.0,
                "unrealized_pct": -2.0,
                "held": "2d",
            },
            {
                "symbol": "MID",
                "unrealized": -400.0,
                "unrealized_pct": -4.0,
                "held": "1d",
            },
        ]
    )
    assert (
        note
        == "2 name(s) past min-hold and underwater · €-2,800 — capital trapped until TP/SL/trim"
    )
    # All unreadable → count only (never invent €0).
    assert (
        build_stuck_capital_note(
            [{"symbol": "GAP", "unrealized": None, "unrealized_pct": -3.0}]
        )
        == "1 name(s) past min-hold and underwater — capital trapped until TP/SL/trim"
    )


def test_stuck_capital_bit_pct_fallback() -> None:
    """When € is missing, speak % (never invent €0 from gap)."""
    assert (
        _stuck_capital_bit({"symbol": "ONLY", "unrealized_pct": -3.2})
        == "ONLY -3.2%"
    )
    assert _stuck_capital_bit({"symbol": "GAP"}) == "GAP n/a"
    assert (
        _stuck_capital_bit({"symbol": "BOOL", "unrealized": True, "unrealized_pct": True})
        == "BOOL n/a"
    )


def test_stuck_capital_bit_euro_beside_pct() -> None:
    """portfolio AI speak-both-sides: € alone hid sleeve depth (Charts peer)."""
    assert (
        _stuck_capital_bit(
            {"symbol": "FAT", "unrealized": -2400.0, "unrealized_pct": -2.0}
        )
        == "FAT €-2,400 · -2.0%"
    )
    # € without % still speaks euro (pct gap ≠ invent 0%).
    assert (
        _stuck_capital_bit({"symbol": "EURONLY", "unrealized": -90.0})
        == "EURONLY €-90"
    )


def test_stuck_capital_list_chip_includes_held() -> None:
    """Overview header chips reuse move bit + held (not %-only format)."""
    assert (
        _stuck_capital_list_chip(
            {
                "symbol": "EXPE",
                "unrealized": -420.0,
                "unrealized_pct": -3.2,
                "held": "1.2d",
            }
        )
        == "EXPE €-420 · -3.2% (1.2d)"
    )
    assert (
        _stuck_capital_list_chip(
            {"symbol": "ONLY", "unrealized_pct": -3.2, "held": "2d"}
        )
        == "ONLY -3.2% (2d)"
    )
    assert (
        _stuck_capital_list_chip({"symbol": "GAP", "held": ""}) == "GAP n/a (?)"
    )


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

    # Larger € loss as i grows — S4 −€500 before S0 −€100.
    stuck = [
        {
            "symbol": f"S{i}",
            "unrealized": -100.0 * (i + 1),
            "unrealized_pct": -1.0 * (i + 1),
        }
        for i in range(5)
    ]
    g_true = build_stuck_capital_glance(stuck, bit_n=True, symbols_n=True)
    assert g_true["ready"] is True
    assert g_true["count"] == 5
    assert len(g_true["symbols"]) == STUCK_CAPITAL_GLANCE_SYMBOLS_CAP
    assert g_true["symbols"] == ["S4", "S3", "S2", "S1", "S0"][
        : STUCK_CAPITAL_GLANCE_SYMBOLS_CAP
    ]
    assert g_true["total_eur"] == -1500.0
    assert "TP/SL live" in g_true["line"]
    assert "€-1,500" in g_true["line"]
    assert "S4 €-500" in g_true["line"]
    # 112-char ceiling keeps the second name; S2 still drops behind ``+N more``.
    assert "S3 €-400" in g_true["line"]
    assert "S2 €-300" not in g_true["line"]
    assert "+3 more" in g_true["line"]
    assert "S0" not in g_true["line"]
    # Without refuse, bit_n=True → rows[:1] alone — still not a one-chip wipe.
    assert "+5 more" not in g_true["line"]

    g_false = build_stuck_capital_glance(stuck, bit_n=False, symbols_n=False)
    assert len(g_false["symbols"]) == STUCK_CAPITAL_GLANCE_SYMBOLS_CAP
    assert "S4 €-500" in g_false["line"]
    assert "+3 more" in g_false["line"]

    g_short = build_stuck_capital_glance(stuck, bit_n=2, symbols_n=2)
    assert g_short["symbols"] == ["S4", "S3"]
    assert "TP/SL live" in g_short["line"]
    assert "S4 €-500" in g_short["line"]
    assert "S3 €-400" in g_short["line"]
    assert "S2" not in g_short["line"]
    assert "+3 more" in g_short["line"]


def test_stuck_capital_glance_truncates_extra() -> None:
    stuck = [
        {
            "symbol": f"S{i}",
            "unrealized": -100.0 * (i + 1),
            "unrealized_pct": -1.0 * (i + 1),
        }
        for i in range(5)
    ]
    g = build_stuck_capital_glance(stuck)
    assert g["ready"] is True
    assert g["count"] == 5
    assert g["total_eur"] == -1500.0
    assert g["defensive_exits_live"] is True
    assert "TP/SL live" in g["line"]
    assert "€-1,500" in g["line"]
    assert "S4 €-500" in g["line"]
    # 112-char ceiling keeps S3; S2 still drops behind ``+N more``.
    assert "S3 €-400" in g["line"]
    assert "S2 €-300" not in g["line"]
    assert "+3 more" in g["line"]
    assert "S0" not in g["line"]
    assert len(g["line"]) <= STUCK_CAPITAL_LINE_CHARS


def test_stuck_capital_glance_line_cap() -> None:
    stuck = [
        {
            "symbol": "VERYLONGSYMBOLNAME",
            "unrealized": -12345.0,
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
            "unrealized": -12345.0,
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


NOW = datetime(2026, 12, 21, 16, 50, tzinfo=timezone.utc)


def _write_dec16_stuck_book(root) -> None:
    import json

    rows = [
        {
            "type": "BUY",
            "timestamp": "2026-11-30 14:34:21",
            "symbol": "VWCE.DE",
            "quantity": 54.57,
            "price": 167.46,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-07 14:34:21",
            "symbol": "SPY",
            "quantity": 11.48,
            "price": 723.6,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-10 16:29:46",
            "symbol": "4GLD.DE",
            "quantity": 60.5,
            "price": 111.79,
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-16 15:04:54",
            "symbol": "ETH-USD",
            "quantity": 5.06,
            "price": 1350.0,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-16 21:37:09",
            "symbol": "BTC-USD",
            "quantity": 0.15,
            "price": 44028.73,
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-19 01:08:18",
            "symbol": "BTC-USD",
            "quantity": 0.15,
            "price": 45000.0,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-19 01:15:20",
            "symbol": "ETH-USD",
            "quantity": 4.39,
            "price": 1546.25,
        },
    ]
    (root / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )


def _dec16_marks(*, drop_gold: bool = False) -> dict:
    funds = [
        {"symbol": "VWCE.DE", "price": 161.68},
        {"symbol": "SPY", "price": 696.15},
    ]
    if not drop_gold:
        funds.append({"symbol": "4GLD.DE", "price": 108.88})
    return {
        "listed_funds": funds,
        "crypto_leaders": [{"symbol": "BTC-USD", "price": 43993.48}],
        "stock_breakouts": [],
        "recommendations": [],
    }


def test_scan_log_stuck_uses_that_scan_clock_not_live_eth(tmp_path) -> None:
    """A 16 Dec archive must not inherit today's ETH-USD underwater trap."""
    _write_dec16_stuck_book(tmp_path)
    live = build_stuck_capital_glance(
        [
            {
                "symbol": "ETH-USD",
                "unrealized": -307.0,
                "unrealized_pct": -4.5,
            },
            {
                "symbol": "4GLD.DE",
                "unrealized": -171.0,
                "unrealized_pct": -2.5,
            },
        ]
    )
    day = build_scan_log_stuck_capital_glance(
        tmp_path,
        "2026-12-16",
        json_doc=_dec16_marks(),
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
        min_hold_hours=24,
    )
    assert "ETH-USD" in str(live.get("line") or "")
    assert day["ready"] is True
    assert day["count"] == 3
    assert "4GLD.DE" in (day.get("symbols") or [])
    assert "VWCE.DE" in (day.get("symbols") or [])
    assert "SPY" in (day.get("symbols") or [])
    assert "ETH-USD" not in (day.get("symbols") or [])
    assert "BTC-USD" not in (day.get("symbols") or [])
    assert "ETH-USD" not in str(day.get("line") or "")
    assert "past min-hold underwater" in str(day.get("line") or "")
    assert "live RR" not in str(day.get("line") or "")


def test_scan_log_stuck_keeps_live_glance_on_today(tmp_path) -> None:
    live = {
        "ready": True,
        "tone": "warn",
        "line": "2 past min-hold underwater · TP/SL live · €-478 · ETH-USD",
        "count": 2,
        "symbols": ["ETH-USD", "4GLD.DE"],
    }
    got = build_scan_log_stuck_capital_glance(
        tmp_path,
        "2026-12-21",
        json_doc=_dec16_marks(),
        scan_time="2026-12-21T15:45:51Z",
        live_glance=live,
        now=NOW,
    )
    assert got["line"] == live["line"]
    assert got["tone"] == "warn"


def test_scan_log_stuck_missing_clock_does_not_invent_live_trap(tmp_path) -> None:
    live = build_stuck_capital_glance(
        [{"symbol": "ETH-USD", "unrealized": -307.0, "unrealized_pct": -4.5}]
    )
    got = build_scan_log_stuck_capital_glance(
        tmp_path,
        "2026-12-16",
        json_doc=_dec16_marks(),
        scan_time=None,
        body="no generated stamp",
        live_glance=live,
        now=NOW,
    )
    assert got["ready"] is True
    assert "missing" in str(got.get("line") or "")
    assert "ETH-USD" not in str(got.get("line") or "")
    missing_day = build_scan_log_stuck_capital_glance(
        tmp_path,
        True,
        json_doc=_dec16_marks(),
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
    )
    assert "missing" in str(missing_day.get("line") or "")
    assert "ETH-USD" not in str(missing_day.get("line") or "")


def test_scan_log_stuck_missing_archive_mark_does_not_use_live_last(
    tmp_path,
) -> None:
    _write_dec16_stuck_book(tmp_path)
    live = build_stuck_capital_glance(
        [{"symbol": "ETH-USD", "unrealized": -307.0, "unrealized_pct": -4.5}]
    )
    got = build_scan_log_stuck_capital_glance(
        tmp_path,
        "2026-12-16",
        json_doc=_dec16_marks(drop_gold=True),
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
        min_hold_hours=24,
    )
    assert got["ready"] is True
    assert "marks missing" in str(got.get("line") or "")
    assert "ETH-USD" not in str(got.get("line") or "")
    assert "4GLD.DE" not in str(got.get("line") or "")
