"""Next-buy sizer glance (tradermonty / portfolio AI; display only)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from openbb_backend.desk import (
    NEXT_BUY_LINE_CHARS,
    _clip_next_buy_line,
    _coerce_next_buy_line_chars,
    build_next_buy_glance,
    build_scan_log_next_buy_glance,
)

NOW = datetime(2026, 12, 21, 15, 0, tzinfo=timezone.utc)


def test_next_buy_glance_empty() -> None:
    assert build_next_buy_glance(None)["ready"] is False
    assert build_next_buy_glance({})["ready"] is False
    assert build_next_buy_glance({"eur": 100})["ready"] is False


def test_next_buy_glance_open() -> None:
    g = build_next_buy_glance(
        {
            "eur": 7610.0,
            "cash_frac": 0.1,
            "max_name_pct": 30.0,
            "slots_open": 2,
            "capped_by": "cash_frac",
            "note": "~10% of cash (2 slots open)",
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "open"
    assert g["eur"] == 7610.0
    assert g["cash_frac_pct"] == 10.0
    assert g["slots_open"] == 2
    assert g["defensive_exits_live"] is False
    # Bare € hid cash-share — speak €·% like fee-burn / Conc.
    assert "Next buy ~€7,610 · 10% cash" in g["line"]
    assert "2 slots open" in g["line"]
    # Structured bits replace the free-form note (no ~10% duplicate).
    assert "~10%" not in g["line"]
    assert "TP/SL" not in g["line"]


def test_next_buy_glance_concentration_warn() -> None:
    g = build_next_buy_glance(
        {
            "eur": 500.0,
            "cash_frac": 0.1,
            "max_name_pct": 30.0,
            "slots_open": 1,
            "capped_by": "concentration",
            "note": "~10% cash · capped at 30% equity",
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["cash_frac_pct"] == 10.0
    assert g["max_name_pct"] == 30.0
    assert g["defensive_exits_live"] is False
    assert "Next buy ~€500 · 10% cash" in g["line"]
    assert "cap 30% equity" in g["line"]
    assert "TP/SL" not in g["line"]


def test_next_buy_glance_unreadable_cash_warns() -> None:
    """Unreadable book ≠ empty wallet — warn, never calm no-cash."""
    g = build_next_buy_glance(
        {
            "eur": 0.0,
            "slots_open": 0,
            "capped_by": "unreadable",
            "note": "unreadable book inputs",
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["capped_by"] == "unreadable"
    assert g["defensive_exits_live"] is False
    assert g["line"] == "Next buy n/a · cash unreadable"
    assert not g["line"].startswith("No new buy")
    assert "TP/SL" not in g["line"]


def test_next_buy_glance_book_full() -> None:
    g = build_next_buy_glance(
        {
            "eur": 0.0,
            "slots_open": 0,
            "capped_by": "book_full",
            "note": "book full (5/5)",
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("No new buy")
    assert "book full" in g["line"]
    assert "TP/SL live" in g["line"]
    assert g["line"].count("TP/SL live") == 1


def test_next_buy_glance_no_new_buy_preserve_defensive() -> None:
    """Sizer refuse ≠ freeze — speak TP/SL live (tradermonty / pretrade peer)."""
    g = build_next_buy_glance(
        {
            "eur": 0.0,
            "slots_open": 0,
            "capped_by": "no_cash",
            "note": "no cash",
        }
    )
    assert g["defensive_exits_live"] is True
    assert "No new buy" in g["line"]
    assert "TP/SL live" in g["line"]
    calm = build_next_buy_glance(
        {
            "eur": 7610.0,
            "cash_frac": 0.1,
            "slots_open": 2,
            "capped_by": "cash_frac",
            "note": "ok",
        }
    )
    assert calm["defensive_exits_live"] is False
    assert "TP/SL" not in calm["line"]


def test_next_buy_glance_book_full_preserves_would_size() -> None:
    """tradermonty ea666f9: book-full must not wipe the sizer report."""
    g = build_next_buy_glance(
        {
            "eur": 0.0,
            "would_eur": 5_000.0,
            "cash_frac": 0.1,
            "max_name_pct": 30.0,
            "slots_open": 0,
            "capped_by": "book_full",
            "note": "book full (5/5) · would ~€5,000 · ~10% cash",
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["would_eur"] == 5_000.0
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("No new buy")
    assert "book full" in g["line"]
    assert "would ~€5,000" in g["line"]
    assert "10% cash" in g["line"]
    assert "TP/SL live" in g["line"]
    # Bool would_eur must not invent a preserve bit.
    wiped = build_next_buy_glance(
        {
            "eur": 0.0,
            "would_eur": True,
            "cash_frac": 0.1,
            "slots_open": 0,
            "capped_by": "book_full",
            "note": "book full (5/5)",
        }
    )
    assert wiped["would_eur"] == 0.0
    assert "would ~€" not in wiped["line"]
    assert wiped["defensive_exits_live"] is True
    assert "TP/SL live" in wiped["line"]


def test_next_buy_glance_keeps_live_cents() -> None:
    """Cash already keeps cents; sizer euros cannot round 6107.87 to €6,108."""
    open_g = build_next_buy_glance(
        {
            "eur": 6107.87,
            "cash_frac": 0.1,
            "max_name_pct": 30.0,
            "slots_open": 2,
            "capped_by": "cash_frac",
            "note": "~10% of cash (2 slots open)",
        }
    )
    assert "Next buy ~€6,107.87 · 10% cash" in open_g["line"]
    assert "€6,108" not in open_g["line"]
    full = build_next_buy_glance(
        {
            "eur": 0.0,
            "would_eur": 6107.87,
            "cash_frac": 0.1,
            "max_name_pct": 30.0,
            "slots_open": 0,
            "capped_by": "book_full",
            "note": "book full (5/5)",
        }
    )
    assert "would ~€6,107.87" in full["line"]
    assert "€6,108" not in full["line"]
    tiny = build_next_buy_glance(
        {
            "eur": 0.35,
            "cash_frac": 0.1,
            "slots_open": 1,
            "capped_by": "cash_frac",
            "note": "ok",
        }
    )
    assert "Next buy ~€0.35" in tiny["line"]
    assert "€0 ·" not in tiny["line"]
    assert tiny["line"] != "Next buy ~€0 · 10% cash · 1 slot open"


def test_next_buy_glance_line_cap() -> None:
    # No cash_frac / slots → free-form note still drives the strip (clip test).
    g = build_next_buy_glance(
        {
            "eur": 1.0,
            "slots_open": 0,
            "capped_by": "cash_frac",
            "note": "x" * 120,
        }
    )
    assert g["ready"] is True
    assert len(g["line"]) <= NEXT_BUY_LINE_CHARS
    assert g["line"].endswith("…")


def test_clip_next_buy_line_refuses_bool_ceiling() -> None:
    """True→1 / False→0 must not invent a one-char strip or wipe."""
    long = "x" * 120
    assert len(long) > NEXT_BUY_LINE_CHARS
    default = _clip_next_buy_line(long)
    assert len(default) == NEXT_BUY_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: NEXT_BUY_LINE_CHARS - 1] + "…"
    assert _clip_next_buy_line(long, True) == default
    assert _clip_next_buy_line(long, False) == default
    assert _clip_next_buy_line(long, 0) == default
    assert _coerce_next_buy_line_chars(True) == NEXT_BUY_LINE_CHARS
    assert _coerce_next_buy_line_chars(False) == NEXT_BUY_LINE_CHARS
    thin = _clip_next_buy_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12


def test_next_buy_glance_refuses_bool_line_ceiling() -> None:
    """line_n=True must not invent a one-char strip; False must not wipe."""
    payload = {
        "eur": 1.0,
        "slots_open": 0,
        "capped_by": "cash_frac",
        "note": "x" * 120,
    }
    g = build_next_buy_glance(payload)
    g_bool = build_next_buy_glance(payload, line_n=True)
    g_false = build_next_buy_glance(payload, line_n=False)
    assert g_bool["line"] == g["line"]
    assert g_false["line"] == g["line"]
    assert len(g["line"]) <= NEXT_BUY_LINE_CHARS
    assert g["line"].startswith("Next buy")
    thin = build_next_buy_glance(payload, line_n=12)
    assert len(thin["line"]) == 12
    assert thin["line"].endswith("…")


def test_next_buy_glance_refuses_bool_eur() -> None:
    """tradermonty #700/#655: True→€1 must not invent a next-buy line."""
    g = build_next_buy_glance(
        {
            "eur": True,
            "slots_open": True,
            "capped_by": "cash_frac",
            "note": "~10% of cash",
        }
    )
    assert g["ready"] is True
    assert g["eur"] == 0.0
    assert g["slots_open"] == 0
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("No new buy")
    assert "TP/SL live" in g["line"]


def test_next_buy_glance_no_new_buy_keeps_tpsl_under_thin_clip() -> None:
    """Thin / 96-char ceilings must keep TP/SL live after reserve clip."""
    long_note = "x" * 120
    g = build_next_buy_glance(
        {
            "eur": 0.0,
            "slots_open": 0,
            "capped_by": "book_full",
            "note": long_note,
        }
    )
    assert g["defensive_exits_live"] is True
    assert g["line"].endswith(" · TP/SL live")
    assert "TP/SL live" in g["line"]
    assert len(g["line"]) <= NEXT_BUY_LINE_CHARS
    g_short = build_next_buy_glance(
        {
            "eur": 0.0,
            "slots_open": 0,
            "capped_by": "book_full",
            "note": long_note,
        },
        line_n=20,
    )
    assert g_short["defensive_exits_live"] is True
    assert "TP/SL live" in g_short["line"]
    assert g_short["line"].endswith(" · TP/SL live")
    assert len(g_short["line"]) <= 20


def test_next_buy_glance_refuses_bool_cash_frac() -> None:
    """True→100% cash / True→€1 cap must not invent sizer €·%."""
    g = build_next_buy_glance(
        {
            "eur": 1000.0,
            "cash_frac": True,
            "max_name_pct": True,
            "slots_open": 1,
            "capped_by": "cash_frac",
            "note": "fallback note",
        }
    )
    assert g["ready"] is True
    assert g["eur"] == 1000.0
    assert g["cash_frac"] is None
    assert g["cash_frac_pct"] is None
    assert g["max_name_pct"] is None
    assert g["line"] == "Next buy ~€1,000 · 1 slot open"
    assert "%" not in g["line"]


def _write_dec16_next_buy_book(root: Path) -> None:
    """16 Dec 23:46 book was full 5/5; later sells opened next-buy room."""
    rows = [
        {
            "type": "BUY",
            "timestamp": "2026-11-30 14:34:21",
            "symbol": "VWCE.DE",
            "quantity": 54.57,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-07 14:34:21",
            "symbol": "SPY",
            "quantity": 11.48,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-10 16:29:46",
            "symbol": "4GLD.DE",
            "quantity": 60.5,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-12 10:00:00",
            "symbol": "SXR8.DE",
            "quantity": 20.0,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-16 21:37:09",
            "symbol": "BTC-USD",
            "quantity": 0.15,
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-19 01:08:18",
            "symbol": "BTC-USD",
            "quantity": 0.15,
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-19 12:00:00",
            "symbol": "SXR8.DE",
            "quantity": 20.0,
        },
    ]
    (root / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )


def test_scan_log_next_buy_uses_that_scan_book_not_live_euros(
    tmp_path,
) -> None:
    """A 16 Dec archive must not inherit today's next-buy € after later sells."""
    _write_dec16_next_buy_book(tmp_path)
    live = build_next_buy_glance(
        {
            "eur": 8000.0,
            "cash_frac": 0.10,
            "max_name_pct": 30.0,
            "slots_open": 2,
            "capped_by": "cash_frac",
            "note": "~10% of cash (2 slots open)",
        }
    )
    day = build_scan_log_next_buy_glance(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
        max_positions=5,
    )
    assert "Next buy ~€8,000" in str(live.get("line") or "")
    assert day["ready"] is True
    assert day["capped_by"] == "book_full"
    assert "book full" in str(day.get("line") or "")
    assert "€8,000" not in str(day.get("line") or "")
    assert day.get("would_eur") == 0.0
    assert "~€" not in str(day.get("line") or "")


def test_scan_log_next_buy_sizes_from_that_fill_cash(tmp_path) -> None:
    """Open slots on an older day size from that clock's cash, not today's €."""
    rows = [
        {
            "type": "BUY",
            "timestamp": "2026-12-16 10:00:00",
            "symbol": "VWCE.DE",
            "quantity": 10.0,
            "price": 100.0,
            "cash_remaining": 50_000.0,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-19 01:15:20",
            "symbol": "ETH-USD",
            "quantity": 4.0,
            "price": 1500.0,
            "cash_remaining": 10_000.0,
        },
    ]
    (tmp_path / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )
    live = build_next_buy_glance(
        {
            "eur": 8000.0,
            "cash_frac": 0.10,
            "max_name_pct": 30.0,
            "slots_open": 2,
            "capped_by": "cash_frac",
            "note": "~10% of cash (2 slots open)",
        }
    )
    day = build_scan_log_next_buy_glance(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
        max_positions=5,
    )
    line = str(day.get("line") or "")
    assert day["ready"] is True
    assert "cash missing" not in line
    assert "€8,000" not in line
    assert day.get("eur") == 5_000.0
    # Same book without a readable cash stamp stays cash missing.
    bare = [
        {k: v for k, v in row.items() if k != "cash_remaining"} for row in rows
    ]
    (tmp_path / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in bare) + "\n",
        encoding="utf-8",
    )
    gap = build_scan_log_next_buy_glance(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
        max_positions=5,
    )
    assert "cash missing" in str(gap.get("line") or "")


def test_scan_log_next_buy_keeps_live_glance_on_today(tmp_path) -> None:
    live = {
        "ready": True,
        "tone": "open",
        "line": "Next buy ~€8,000 · 10% cash · 2 slots open",
        "eur": 8000.0,
        "slots_open": 2,
    }
    got = build_scan_log_next_buy_glance(
        tmp_path,
        "2026-12-21",
        scan_time="2026-12-21T15:45:51Z",
        live_glance=live,
        now=NOW,
    )
    assert got["line"] == live["line"]
    assert got["eur"] == 8000.0


def test_scan_log_next_buy_missing_clock_does_not_invent_live_euros(
    tmp_path,
) -> None:
    live = build_next_buy_glance(
        {
            "eur": 8000.0,
            "cash_frac": 0.10,
            "slots_open": 2,
            "capped_by": "cash_frac",
            "note": "open",
        }
    )
    got = build_scan_log_next_buy_glance(
        tmp_path,
        "2026-12-16",
        scan_time=None,
        body="no generated stamp",
        live_glance=live,
        now=NOW,
    )
    assert got["ready"] is True
    assert "missing" in str(got.get("line") or "")
    assert "€8,000" not in str(got.get("line") or "")
    missing_day = build_scan_log_next_buy_glance(
        tmp_path,
        True,
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
    )
    assert "missing" in str(missing_day.get("line") or "")
