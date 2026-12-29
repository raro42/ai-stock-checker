"""Largest-name vs entry concentration cap glance (display only)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from openbb_backend.desk import (
    CONCENTRATION_LINE_CHARS,
    _clip_concentration_line,
    _coerce_concentration_line_chars,
    build_concentration_glance,
    build_scan_log_concentration_glance,
    load_desk_snapshot,
)

NOW = datetime(2026, 12, 21, 15, 0, tzinfo=timezone.utc)


def test_concentration_glance_empty_input() -> None:
    assert build_concentration_glance(None)["ready"] is False
    assert build_concentration_glance("x")["ready"] is False  # type: ignore[arg-type]


def test_concentration_glance_cap_off() -> None:
    g = build_concentration_glance(
        {"largest_symbol": "AAPL", "largest_pct": 10.0},
        max_name_pct=0,
    )
    assert g["ready"] is True
    assert g["tone"] == "off"
    assert "off" in g["line"]


def test_concentration_glance_no_names() -> None:
    g = build_concentration_glance(
        {
            "largest_symbol": "",
            "largest_pct": 0.0,
            "concentration_warn": False,
            "posture": "open",
            "slots": "0/5",
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "clear"
    assert g["warn"] is False
    assert "no open names" in g["line"]
    assert "30%" in g["line"]
    assert g["headroom_pp"] == 30.0
    assert g["cap_eur"] is None
    # With book_eur — speak entry cap €·% (Largest/Mix peer).
    with_book = build_concentration_glance(
        {
            "largest_symbol": "",
            "largest_pct": 0.0,
            "book_eur": 100_000.0,
            "concentration_warn": False,
            "posture": "open",
            "slots": "0/5",
        }
    )
    assert with_book["cap_eur"] == 30_000.0
    assert with_book["headroom_eur"] == 30_000.0
    assert "entry cap €30,000 · 30%" in with_book["line"]


def test_concentration_glance_headroom() -> None:
    g = build_concentration_glance(
        {
            "largest_symbol": "aapl",
            "largest_pct": 18.0,
            "concentration_warn": False,
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "clear"
    assert g["symbol"] == "AAPL"
    assert g["warn"] is False
    assert g["headroom_pp"] == 12.0
    assert "AAPL" in g["line"]
    assert "12pp headroom" in g["line"]
    # Missing largest_eur → bare % (no invent €0).
    assert g["largest_eur"] is None
    assert "€" not in g["line"]


def test_concentration_glance_speaks_live_rr_when_marked() -> None:
    """Top holdings already print live RR; Conc cannot hide that band."""
    risk = {
        "largest_symbol": "VWCE.DE",
        "largest_eur": 9_395.43,
        "largest_pct": 9.3,
        "book_eur": 100_677.90,
        "concentration_warn": False,
    }
    marked = [
        {
            "symbol": "VWCE.DE",
            "marked": True,
            "unrealized_pct": 2.8,
            "kind": "stock",
        }
    ]
    g = build_concentration_glance(risk, holdings=marked)
    assert "VWCE.DE €9,395.43 · 9.3% · live RR thin" in g["line"]
    assert "live RR thin" in g["line"]
    silent = build_concentration_glance(risk)
    assert "live RR" not in silent["line"]
    unmarked = build_concentration_glance(
        risk,
        holdings=[{**marked[0], "marked": False}],
    )
    assert "live RR" not in unmarked["line"]
    inferred = build_concentration_glance(
        risk,
        holdings=[
            {
                "symbol": "VWCE.DE",
                "unrealized_pct": 2.8,
                "kind": "stock",
            }
        ],
    )
    assert "live RR" not in inferred["line"]


def test_concentration_glance_keeps_live_tenth_and_tiny_headroom() -> None:
    """Live 9.2% / 20.8pp must not print whole 9% / 21pp; 0.4pp must not print 0."""
    live = build_concentration_glance(
        {
            "largest_symbol": "VWCE.DE",
            "largest_eur": 9_297.19,
            "largest_pct": 9.2,
            "book_eur": 100_735.15,
            "concentration_warn": False,
        }
    )
    assert live["largest_pct"] == 9.2
    assert live["headroom_pp"] == 20.8
    assert "VWCE.DE €9,297.19 · 9.2%" in live["line"]
    assert "20.8pp headroom" in live["line"]
    assert "· 9% ·" not in live["line"]
    assert "21pp headroom" not in live["line"]
    assert "€9,297 ·" not in live["line"]
    assert "cap €30,220.54 · 30%" in live["line"]
    assert "€20,952.91 · 20.8pp headroom" in live["line"]
    assert "cap €30,221" not in live["line"]
    assert len(live["line"]) <= CONCENTRATION_LINE_CHARS
    near = build_concentration_glance(
        {
            "largest_symbol": "AAPL",
            "largest_eur": 29_600.0,
            "largest_pct": 29.6,
            "book_eur": 100_000.0,
            "concentration_warn": False,
        }
    )
    assert near["warn"] is False
    assert "AAPL €29,600 · 29.6%" in near["line"]
    assert "0.4pp headroom" in near["line"]
    assert "0pp headroom" not in near["line"]
    tiny = build_concentration_glance(
        {
            "largest_symbol": "AAPL",
            "largest_pct": 29.96,
            "concentration_warn": False,
        }
    )
    assert tiny["warn"] is False
    assert "0.04pp headroom" in tiny["line"]
    assert "0pp headroom" not in tiny["line"]


def test_concentration_glance_euro_beside_pct() -> None:
    """Book largest_bit peer — Conc speaks sleeve € beside % when readable."""
    g = build_concentration_glance(
        {
            "largest_symbol": "aapl",
            "largest_eur": 18_000.0,
            "largest_pct": 18.0,
            "concentration_warn": False,
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "clear"
    assert g["largest_eur"] == 18_000.0
    # Sleeve €+% infer book €100k → cap/headroom €·% (Mix peer).
    assert g["book_eur"] == 100_000.0
    assert g["cap_eur"] == 30_000.0
    assert g["headroom_eur"] == 12_000.0
    assert g["line"] == (
        "AAPL €18,000 · 18% · cap €30,000 · 30% · €12,000 · 12pp headroom"
    )
    # Explicit book_eur wins over sleeve infer.
    pinned = build_concentration_glance(
        {
            "largest_symbol": "AAPL",
            "largest_eur": 18_000.0,
            "largest_pct": 18.0,
            "book_eur": 200_000.0,
            "concentration_warn": False,
        }
    )
    assert pinned["book_eur"] == 200_000.0
    assert pinned["cap_eur"] == 60_000.0
    assert pinned["headroom_eur"] == 24_000.0
    assert "cap €60,000 · 30%" in pinned["line"]
    assert "€24,000 · 12pp headroom" in pinned["line"]
    # Bool/gap eur refused — never invent True→€1; bare % stays (no book infer).
    bare = build_concentration_glance(
        {
            "largest_symbol": "AAPL",
            "largest_eur": True,
            "largest_pct": 18.0,
            "concentration_warn": False,
        }
    )
    assert bare["largest_eur"] is None
    assert bare["book_eur"] is None
    assert bare["cap_eur"] is None
    assert "€" not in bare["line"]
    assert "AAPL 18%" in bare["line"]
    assert "cap 30%" in bare["line"]
    # % missing but € readable — speak absolute sleeve, not bare n/a.
    gap = build_concentration_glance(
        {
            "largest_symbol": "AAPL",
            "largest_eur": 10_000.0,
            "largest_pct": None,
            "open_positions": 1,
            "concentration_warn": False,
        }
    )
    assert gap["tone"] == "warn"
    assert gap["largest_eur"] == 10_000.0
    assert "AAPL €10,000 · n/a" in gap["line"]
    assert "pct unreadable" in gap["line"]


def test_concentration_glance_warn() -> None:
    g = build_concentration_glance(
        {
            "largest_symbol": "JPM",
            "largest_eur": 40_000.0,
            "largest_pct": 40.0,
            "concentration_warn": True,
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["warn"] is True
    assert "WARN" in g["line"]
    assert "JPM €40,000 · 40%" in g["line"]
    assert "≥ €30,000 · 30% entry cap" in g["line"]
    # Soft entry-cap WARN ≠ exits off (tradermonty preserve-defensive peer).
    assert g["defensive_exits_live"] is True
    assert "TP/SL live" in g["line"]
    assert g["line"].count("TP/SL live") == 1
    assert g["largest_eur"] == 40_000.0
    assert g["book_eur"] == 100_000.0
    assert g["cap_eur"] == 30_000.0
    assert g["headroom_pp"] == 0.0
    assert g["headroom_eur"] == 0.0
    # Headroom stays calm — no cap-speak on clear Conc.
    clear = build_concentration_glance(
        {
            "largest_symbol": "AAPL",
            "largest_pct": 18.0,
            "concentration_warn": False,
        }
    )
    assert clear["warn"] is False
    assert clear["defensive_exits_live"] is False
    assert "TP/SL live" not in clear["line"]
    # Unreadable % warn ≠ soft-cap block — no TP/SL claim.
    gap = build_concentration_glance(
        {
            "largest_symbol": "AAPL",
            "largest_pct": None,
            "concentration_warn": False,
        }
    )
    assert gap["warn"] is True
    assert gap["defensive_exits_live"] is False
    assert "TP/SL live" not in gap["line"]


def test_concentration_glance_refuses_bool_and_nan() -> None:
    """Bool/NaN largest_pct must not invent flat 0% / True→1% headroom."""
    import math

    for bad in (True, False, math.nan, "12", -1.0):
        g = build_concentration_glance(
            {"largest_symbol": "AAPL", "largest_pct": bad, "concentration_warn": False}
        )
        assert g["ready"] is True
        assert g["tone"] == "warn"
        assert g["warn"] is True
        assert g["largest_pct"] is None
        assert g["headroom_pp"] is None
        assert "n/a" in g["line"]
        assert "unreadable" in g["line"]
        assert "AAPL" in g["line"]


def test_concentration_glance_refuses_bool_cap_and_open_count() -> None:
    """tradermonty #700/#655: True→1% cap / False→off / True→1 open invent."""
    # Bool cap → default 30% (not invent 1% WARN or off).
    g = build_concentration_glance(
        {"largest_symbol": "AAPL", "largest_pct": 18.0},
        max_name_pct=True,  # type: ignore[arg-type]
    )
    assert g["ready"] is True
    assert g["tone"] == "clear"
    assert g["cap_pct"] == 30.0
    assert "30%" in g["line"]
    g_off = build_concentration_glance(
        {"largest_symbol": "AAPL", "largest_pct": 18.0},
        max_name_pct=False,  # type: ignore[arg-type]
    )
    assert g_off["ready"] is True
    assert g_off["tone"] == "clear"
    assert g_off["cap_pct"] == 30.0
    assert "off" not in g_off["line"]
    # Bool open_positions alone → empty book (not invent mv unreadable).
    g_open = build_concentration_glance(
        {
            "largest_symbol": "",
            "largest_pct": None,
            "open_positions": True,
            "concentration_warn": False,
        }
    )
    assert g_open["ready"] is True
    assert g_open["tone"] == "clear"
    assert "no open names" in g_open["line"]
    assert "mv unreadable" not in g_open["line"]


def test_concentration_glance_open_lots_mv_unreadable() -> None:
    """Open slots with no readable MV ≠ empty-book 'no open names'."""
    g = build_concentration_glance(
        {
            "largest_symbol": "",
            "largest_pct": None,
            "open_positions": 2,
            "concentration_warn": False,
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["warn"] is True
    assert g["largest_pct"] is None
    assert "mv unreadable" in g["line"]
    assert "no open names" not in g["line"]


def test_coerce_concentration_line_chars_refuses_bool() -> None:
    """True→1 must not invent a one-char Conc strip; False must not wipe."""
    assert _coerce_concentration_line_chars(True) == CONCENTRATION_LINE_CHARS
    assert _coerce_concentration_line_chars(False) == CONCENTRATION_LINE_CHARS
    assert _coerce_concentration_line_chars(0) == CONCENTRATION_LINE_CHARS
    assert _coerce_concentration_line_chars(None) == CONCENTRATION_LINE_CHARS
    assert _coerce_concentration_line_chars(40) == 40


def test_clip_concentration_line_refuses_bool_ceiling() -> None:
    """True→1 must not invent line[:True]; False must not wipe via [:False]."""
    long = "x" * 120
    assert len(long) > CONCENTRATION_LINE_CHARS
    default = _clip_concentration_line(long)
    assert len(default) == CONCENTRATION_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: CONCENTRATION_LINE_CHARS - 1] + "…"
    assert _clip_concentration_line(long, True) == default
    assert _clip_concentration_line(long, False) == default
    assert _clip_concentration_line(long, 0) == default
    thin = _clip_concentration_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12
    assert _clip_concentration_line("short") == "short"
    assert _clip_concentration_line("") == ""
    assert _clip_concentration_line(None) == ""


def test_concentration_glance_truncates_line() -> None:
    long_sym = "X" * 80
    g = build_concentration_glance(
        {
            "largest_symbol": long_sym,
            "largest_pct": 40.0,
            "concentration_warn": True,
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["line"].endswith("…")
    assert len(g["line"]) <= CONCENTRATION_LINE_CHARS


def test_concentration_glance_refuses_bool_line_ceiling() -> None:
    """True→1 must not invent a one-char Conc strip via line[:True]."""
    long_sym = "X" * 80
    risk = {
        "largest_symbol": long_sym,
        "largest_pct": 40.0,
        "concentration_warn": True,
    }
    default = build_concentration_glance(risk)
    clipped = default["line"]
    assert clipped.endswith("…")
    assert len(clipped) == CONCENTRATION_LINE_CHARS
    g_true = build_concentration_glance(risk, line_n=True)
    assert g_true["line"] == clipped
    g_false = build_concentration_glance(risk, line_n=False)
    assert g_false["line"] == clipped
    g_short = build_concentration_glance(risk, line_n=8)
    assert g_short["line"].endswith("…")
    assert len(g_short["line"]) == 8


def test_concentration_glance_in_snapshot(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["book_risk"]["book_eur"] == 100_000.0
    g = snap["concentration_glance"]
    assert g["ready"] is True
    assert g["book_eur"] == 100_000.0
    assert g["cap_eur"] == 30_000.0
    assert "entry cap €30,000 · 30%" in g["line"]


def test_concentration_glance_in_chart_payload(tmp_path) -> None:
    from openbb_backend.charts import load_chart_payload

    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    g = load_chart_payload(tmp_path)["concentration_glance"]
    assert g["ready"] is True
    assert g["cap_eur"] == 30_000.0
    assert "entry cap €30,000 · 30%" in g["line"]


def _write_dec16_conc_book(root: Path) -> None:
    """16 Dec 23:46 book still held BTC; later rotated into ETH."""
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
            "type": "BUY",
            "timestamp": "2026-12-12 10:00:00",
            "symbol": "SXR8.DE",
            "quantity": 20.0,
            "price": 500.0,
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


def test_scan_log_conc_uses_that_scan_book_not_live_eth(tmp_path) -> None:
    """A 16 Dec archive must not inherit today's ETH-USD concentration WARN."""
    _write_dec16_conc_book(tmp_path)
    live = build_concentration_glance(
        {
            "largest_symbol": "ETH-USD",
            "largest_pct": 35.0,
            "largest_eur": 7000.0,
            "book_eur": 20000.0,
            "open_positions": 5,
            "concentration_warn": True,
        }
    )
    day = build_scan_log_concentration_glance(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
    )
    assert "ETH-USD" in str(live.get("line") or "")
    assert day["ready"] is True
    assert day.get("symbol") != "ETH-USD"
    assert "ETH-USD" not in str(day.get("line") or "")
    assert day.get("symbol") in {"VWCE.DE", "SPY", "4GLD.DE", "SXR8.DE", "BTC-USD"}
    # Fixture fills omit cash_remaining — do not invent a book-only percent.
    assert day.get("largest_pct") is None
    assert "pct unreadable" in str(day.get("line") or "")


def test_scan_log_conc_uses_cash_plus_marks_not_book_only_pct(tmp_path) -> None:
    """A 16 Dec archive must not speak marked-book % as if cash were zero."""
    _write_dec16_conc_book(tmp_path)
    rows = []
    for raw in (tmp_path / "trades.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(raw)
        stamp = str(row.get("timestamp") or "")
        row["cash_remaining"] = (
            60_803.73 if stamp.startswith("2026-12-16") else 70_000.0
        )
        rows.append(row)
    (tmp_path / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )
    day = build_scan_log_concentration_glance(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T23:46:39Z",
        now=NOW,
    )
    assert day["ready"] is True
    assert day.get("largest_pct") is not None
    assert float(day["largest_pct"]) < 20.0
    assert "pct unreadable" not in str(day.get("line") or "")
    assert "live RR" not in str(day.get("line") or "")
    assert day.get("book_eur") is not None
    assert float(day["book_eur"]) > 60_803.73


def test_scan_log_conc_keeps_live_glance_on_today(tmp_path) -> None:
    live = {
        "ready": True,
        "tone": "warn",
        "line": "WARN · ETH-USD €7,000 · 35% ≥ €6,000 · 30% entry cap · TP/SL live",
        "symbol": "ETH-USD",
        "warn": True,
    }
    got = build_scan_log_concentration_glance(
        tmp_path,
        "2026-12-21",
        scan_time="2026-12-21T15:45:51Z",
        live_glance=live,
        now=NOW,
    )
    assert got["line"] == live["line"]
    assert got["symbol"] == "ETH-USD"


def test_scan_log_conc_missing_clock_does_not_invent_live_warn(
    tmp_path,
) -> None:
    live = build_concentration_glance(
        {
            "largest_symbol": "ETH-USD",
            "largest_pct": 35.0,
            "largest_eur": 7000.0,
            "open_positions": 5,
            "concentration_warn": True,
        }
    )
    got = build_scan_log_concentration_glance(
        tmp_path,
        "2026-12-16",
        scan_time=None,
        body="no generated stamp",
        live_glance=live,
        now=NOW,
    )
    assert got["ready"] is True
    assert "missing" in str(got.get("line") or "")
    assert "ETH-USD" not in str(got.get("line") or "")
    missing_day = build_scan_log_concentration_glance(
        tmp_path,
        True,
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
    )
    assert "missing" in str(missing_day.get("line") or "")
    assert "ETH-USD" not in str(missing_day.get("line") or "")
