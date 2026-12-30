"""Book risk glance (display only)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from openbb_backend.desk import (
    BOOK_RISK_LINE_CHARS,
    _clip_book_risk_line,
    _coerce_book_risk_line_chars,
    build_book_risk_glance,
    build_scan_log_book_risk_glance,
    speak_book_risk_strip_live_rr,
)

NOW = datetime(2026, 12, 21, 15, 0, tzinfo=timezone.utc)


def test_book_risk_glance_empty() -> None:
    assert build_book_risk_glance(None)["ready"] is False
    assert build_book_risk_glance({})["ready"] is False
    assert build_book_risk_glance({"posture": "open"})["ready"] is False


def test_book_risk_glance_open() -> None:
    g = build_book_risk_glance(
        {
            "slots": "2/5",
            "posture": "open",
            "note": "2/5 slots · open · cash 40%",
            "concentration_warn": False,
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "open"
    assert g["posture"] == "open"
    assert g["slots"] == "2/5"
    assert "2/5 slots" in g["line"]
    assert g["concentration_warn"] is False


def test_book_risk_glance_overweight() -> None:
    g = build_book_risk_glance(
        {
            "slots": "6/5",
            "posture": "overweight",
            "note": "6/5 slots · overweight · largest AAPL 35%",
            "concentration_warn": True,
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "overweight"
    assert g["posture"] == "overweight"
    assert g["concentration_warn"] is True
    # Cap ≠ freeze: note without TP/SL still speaks exits-live (posture peer).
    assert g["defensive_exits_live"] is True
    assert "TP/SL live" in g["line"]


def test_book_risk_glance_at_cap_speaks_tp_sl_live() -> None:
    """Bare at_cap note must not hide defensive exits (tradermonty capping)."""
    g = build_book_risk_glance(
        {
            "slots": "5/5",
            "posture": "at_cap",
            "note": "5/5 slots · at_cap · cash 10%",
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "at_cap"
    assert g["defensive_exits_live"] is True
    assert "TP/SL live" in g["line"]
    # Already-spoken bit must not double-speak.
    spoken = build_book_risk_glance(
        {
            "slots": "5/5",
            "posture": "at_cap",
            "note": "5/5 slots · at_cap · TP/SL live · cash 10%",
        }
    )
    assert spoken["line"].count("TP/SL live") == 1


def test_book_risk_glance_speaks_live_rr_when_marked() -> None:
    """Conc already prints live RR; Book risk cannot hide that band."""
    risk = {
        "slots": "5/5",
        "posture": "at_cap",
        "note": (
            "5/5 slots · at_cap · TP/SL live · largest VWCE.DE €9,395.43 · "
            "9.3% · cash €61,078.71 · 60.7% · deployed €39,609.24 · 39.3%"
        ),
        "largest_symbol": "VWCE.DE",
        "largest_bit": "VWCE.DE €9,395.43 · 9.3%",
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
    g = build_book_risk_glance(risk, holdings=marked)
    assert "largest VWCE.DE €9,395.43 · 9.3% · live RR thin" in g["line"]
    assert "live RR thin" in g["line"]
    assert len(g["line"]) <= BOOK_RISK_LINE_CHARS
    silent = build_book_risk_glance(risk)
    assert "live RR" not in silent["line"]
    unmarked = build_book_risk_glance(
        risk,
        holdings=[{**marked[0], "marked": False}],
    )
    assert "live RR" not in unmarked["line"]
    inferred = build_book_risk_glance(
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


def test_book_risk_strip_speaks_live_rr_when_marked() -> None:
    """Overview glance already prints live RR; Book Largest cannot hide it."""
    risk = {
        "largest_symbol": "VWCE.DE",
        "largest_bit": "VWCE.DE €9,395.43 · 9.3%",
        "note": (
            "5/5 slots · at_cap · TP/SL live · largest VWCE.DE €9,395.43 · "
            "9.3% · cash €61,078.71 · 60.7%"
        ),
    }
    marked = [
        {
            "symbol": "VWCE.DE",
            "marked": True,
            "unrealized_pct": 2.8,
            "kind": "stock",
        }
    ]
    speak_book_risk_strip_live_rr(risk, marked)
    assert risk["largest_bit"] == "VWCE.DE €9,395.43 · 9.3% · live RR thin"
    assert "largest VWCE.DE €9,395.43 · 9.3% · live RR thin" in risk["note"]
    silent = {
        "largest_symbol": "VWCE.DE",
        "largest_bit": "VWCE.DE €9,395.43 · 9.3%",
        "note": "largest VWCE.DE €9,395.43 · 9.3%",
    }
    speak_book_risk_strip_live_rr(silent, [{**marked[0], "marked": False}])
    assert silent["largest_bit"] == "VWCE.DE €9,395.43 · 9.3%"
    assert "live RR" not in silent["note"]
    inferred = {
        "largest_symbol": "VWCE.DE",
        "largest_bit": "VWCE.DE €9,395.43 · 9.3%",
        "note": "largest VWCE.DE €9,395.43 · 9.3%",
    }
    speak_book_risk_strip_live_rr(
        inferred,
        [{"symbol": "VWCE.DE", "unrealized_pct": 2.8, "kind": "stock"}],
    )
    assert "live RR" not in inferred["largest_bit"]


def test_book_leader_strip_speaks_live_rr_when_marked() -> None:
    """Largest already prints live RR; Book Leader cannot hide that band."""
    marked = [
        {
            "symbol": "VWCE.DE",
            "marked": True,
            "unrealized_pct": 2.8,
            "kind": "stock",
        }
    ]
    risk = {
        "largest_symbol": "VWCE.DE",
        "largest_bit": "VWCE.DE €9,395.43 · 9.3%",
        "note": "largest VWCE.DE €9,395.43 · 9.3%",
        "leader_symbol": "VWCE.DE",
        "leader_mark_label": "+2.8%×1",
    }
    speak_book_risk_strip_live_rr(risk, marked)
    assert risk["leader_live_rr_bit"] == "live RR thin"
    silent = {
        "largest_symbol": "VWCE.DE",
        "largest_bit": "VWCE.DE €9,395.43 · 9.3%",
        "note": "largest VWCE.DE €9,395.43 · 9.3%",
        "leader_symbol": "VWCE.DE",
    }
    speak_book_risk_strip_live_rr(silent, [{**marked[0], "marked": False}])
    assert silent.get("leader_live_rr_bit") == ""
    inferred = {
        "largest_symbol": "VWCE.DE",
        "largest_bit": "VWCE.DE €9,395.43 · 9.3%",
        "note": "largest VWCE.DE €9,395.43 · 9.3%",
        "leader_symbol": "VWCE.DE",
    }
    speak_book_risk_strip_live_rr(
        inferred,
        [{"symbol": "VWCE.DE", "unrealized_pct": 2.8, "kind": "stock"}],
    )
    assert inferred.get("leader_live_rr_bit") == ""


def test_book_risk_glance_open_stays_calm_on_exits() -> None:
    g = build_book_risk_glance(
        {
            "slots": "2/5",
            "posture": "open",
            "note": "2/5 slots · open · cash 40%",
        }
    )
    assert g["defensive_exits_live"] is True
    assert "TP/SL live" not in g["line"]


def test_coerce_book_risk_line_chars_refuses_bool() -> None:
    """True→1 must not invent a one-char risk strip; False must not wipe."""
    assert _coerce_book_risk_line_chars(True) == BOOK_RISK_LINE_CHARS
    assert _coerce_book_risk_line_chars(False) == BOOK_RISK_LINE_CHARS
    assert _coerce_book_risk_line_chars(0) == BOOK_RISK_LINE_CHARS
    assert _coerce_book_risk_line_chars(None) == BOOK_RISK_LINE_CHARS
    assert _coerce_book_risk_line_chars(40) == 40


def test_clip_book_risk_line_refuses_bool_ceiling() -> None:
    """True→1 must not invent line[:True]; False must not wipe via [:False]."""
    long = "x" * 120
    assert len(long) > BOOK_RISK_LINE_CHARS
    default = _clip_book_risk_line(long)
    assert len(default) == BOOK_RISK_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: BOOK_RISK_LINE_CHARS - 1] + "…"
    assert _clip_book_risk_line(long, True) == default
    assert _clip_book_risk_line(long, False) == default
    assert _clip_book_risk_line(long, 0) == default
    thin = _clip_book_risk_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12
    assert _clip_book_risk_line("short") == "short"
    assert _clip_book_risk_line("") == ""
    assert _clip_book_risk_line(None) == ""


def test_book_risk_glance_truncates_note() -> None:
    long = "x" * 120
    g = build_book_risk_glance(
        {"slots": "1/5", "posture": "at_cap", "note": long}
    )
    assert g["ready"] is True
    assert g["tone"] == "at_cap"
    assert g["line"].endswith("…")
    assert len(g["line"]) <= BOOK_RISK_LINE_CHARS
    clipped = long[: BOOK_RISK_LINE_CHARS - 1] + "…"
    assert g["line"] == clipped


def test_book_risk_glance_refuses_bool_line_ceiling() -> None:
    """True→1 must not invent a one-char at_cap strip via line[:True]."""
    long = "x" * 120
    clipped = long[: BOOK_RISK_LINE_CHARS - 1] + "…"
    risk = {"slots": "1/5", "posture": "at_cap", "note": long}
    g_true = build_book_risk_glance(risk, line_n=True)
    assert g_true["line"] == clipped
    g_false = build_book_risk_glance(risk, line_n=False)
    assert g_false["line"] == clipped
    g_short = build_book_risk_glance(risk, line_n=8)
    assert g_short["line"] == long[:7] + "…"
    assert g_short["line"].endswith("…")
    assert len(g_short["line"]) == 8


def _write_dec16_book_risk_book(root: Path) -> None:
    """16 Dec 23:46 book was at_cap 5/5; later sells opened slots + ETH fill."""
    rows = [
        {
            "type": "BUY",
            "timestamp": "2026-11-30 14:34:21",
            "symbol": "VWCE.DE",
            "quantity": 54.57,
            "price": 120.0,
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
            "type": "SELL",
            "timestamp": "2026-12-19 12:00:00",
            "symbol": "SXR8.DE",
            "quantity": 20.0,
            "price": 510.0,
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


def test_scan_log_book_risk_uses_that_scan_book_not_live_open(
    tmp_path: Path,
) -> None:
    """A 16 Dec archive must not inherit today's open slots after later sells."""
    _write_dec16_book_risk_book(tmp_path)
    live = build_book_risk_glance(
        {
            "slots": "3/5",
            "posture": "open",
            "note": "3/5 slots · open · cash €40,000 · 40%",
            "concentration_warn": False,
        }
    )
    day = build_scan_log_book_risk_glance(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
        max_positions=5,
    )
    assert live["posture"] == "open"
    assert "cash" in str(live.get("line") or "").lower()
    assert day["ready"] is True
    assert day["posture"] == "at_cap"
    assert day["slots"] == "5/5"
    assert "at_cap" in str(day.get("line") or "")
    assert "TP/SL live" in str(day.get("line") or "")
    # Do not invent today's idle cash % onto a reconstructed Friday book.
    assert "40%" not in str(day.get("line") or "")
    assert "€40,000" not in str(day.get("line") or "")
    # Fixture fills omit cash_remaining — cash stays n/a, never today's wallet.
    assert "cash n/a" in str(day.get("line") or "")
    assert "live RR" not in str(day.get("line") or "")


def test_scan_log_book_risk_uses_that_fill_cash_not_live_wallet(
    tmp_path: Path,
) -> None:
    """A 16 Dec archive speaks that day's last-fill cash, not today's wallet."""
    _write_dec16_book_risk_book(tmp_path)
    rows = []
    for raw in (tmp_path / "trades.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(raw)
        stamp = str(row.get("timestamp") or "")
        if stamp.startswith("2026-12-16"):
            row["cash_remaining"] = 60_803.73
        elif stamp.startswith("2026-12-19"):
            row["cash_remaining"] = 61_078.71
        else:
            row["cash_remaining"] = 70_000.0
        rows.append(row)
    (tmp_path / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )
    live = build_book_risk_glance(
        {
            "slots": "5/5",
            "posture": "at_cap",
            "note": "5/5 slots · at_cap · cash €61,079 · 61%",
            "concentration_warn": False,
        }
    )
    day = build_scan_log_book_risk_glance(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
        max_positions=5,
    )
    line = str(day.get("line") or "")
    assert day["ready"] is True
    assert "€60,804" in line or "€60,803" in line
    assert "€61,079" not in line
    assert "cash n/a" not in line
    assert "live RR" not in line


def test_scan_log_book_risk_keeps_live_glance_on_today(tmp_path: Path) -> None:
    live = {
        "ready": True,
        "tone": "open",
        "line": "3/5 slots · open · cash €40,000 · 40%",
        "posture": "open",
        "slots": "3/5",
        "concentration_warn": False,
        "defensive_exits_live": True,
    }
    got = build_scan_log_book_risk_glance(
        tmp_path,
        "2026-12-21",
        scan_time="2026-12-21T15:45:51Z",
        live_glance=live,
        now=NOW,
    )
    assert got["line"] == live["line"]
    assert got["posture"] == "open"


def test_scan_log_book_risk_missing_clock_does_not_invent_live(
    tmp_path: Path,
) -> None:
    live = build_book_risk_glance(
        {
            "slots": "3/5",
            "posture": "open",
            "note": "3/5 slots · open · cash 40%",
        }
    )
    got = build_scan_log_book_risk_glance(
        tmp_path,
        "2026-12-16",
        scan_time=None,
        body="no generated stamp",
        live_glance=live,
        now=NOW,
    )
    assert got["ready"] is True
    assert "missing" in str(got.get("line") or "")
    assert "3/5" not in str(got.get("line") or "")
    assert "40%" not in str(got.get("line") or "")
    missing_day = build_scan_log_book_risk_glance(
        tmp_path,
        True,
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
    )
    assert "missing" in str(missing_day.get("line") or "")
    assert "3/5" not in str(missing_day.get("line") or "")
