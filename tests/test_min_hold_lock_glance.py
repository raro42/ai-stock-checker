"""Min-hold lock glance + holding annotation (display only)."""

from __future__ import annotations

from datetime import datetime, timezone

from openbb_backend.desk import (
    MIN_HOLD_LOCK_LINE_CHARS,
    _clip_min_hold_lock_line,
    _coerce_min_hold_lock_line_chars,
    _cooldown_expiring_soon,
    _fmt_cooldown_left,
    _fmt_hold,
    _min_hold_earliest_bit,
    _min_hold_free_eur_bit,
    _min_hold_ghost_sfx,
    _min_hold_locked_eur_bit,
    apply_min_hold_lock_fields,
    breadth_share_pct_print,
    build_min_hold_lock_glance,
    build_scan_log_min_hold_lock_glance,
    min_hold_book_eur,
    min_hold_earliest_eur,
    min_hold_earliest_lock_vs_open_delta,
    min_hold_earliest_lock_vs_open_delta_lead,
    min_hold_earliest_lock_vs_open_delta_lead_size,
    min_hold_earliest_lock_vs_open_lean,
    min_hold_earliest_lock_vs_open_lean_vs_delta,
    min_hold_earliest_of_locked_pct,
    min_hold_earliest_of_open_pct,
    min_hold_earliest_of_open_share_severity,
    min_hold_earliest_share_severity,
    min_hold_free_share_severity,
    min_hold_ghost_vs_lock_delta,
    min_hold_ghost_vs_lock_delta_lead,
    min_hold_ghost_vs_lock_delta_lead_size,
    min_hold_ghost_vs_lock_lean,
    min_hold_ghost_vs_lock_lean_vs_delta,
    min_hold_locked_eur,
    min_hold_locked_share_severity,
    min_hold_locked_vs_free_delta,
    min_hold_locked_vs_free_delta_lead,
    min_hold_locked_vs_free_delta_lead_size,
    min_hold_locked_vs_free_lean,
    min_hold_locked_vs_free_lean_vs_delta,
    min_hold_of_open_pct,
)


def test_min_hold_lock_glance_empty() -> None:
    empty = build_min_hold_lock_glance(None)
    assert empty["ready"] is False
    assert empty["defensive_exits_live"] is False
    assert build_min_hold_lock_glance([])["ready"] is False


def test_min_hold_lock_glance_all_ghost_no_entry() -> None:
    """mphinance order-lifecycle UNKNOWN — open lots without entry stamp speak."""
    g = build_min_hold_lock_glance([{"symbol": "AAPL"}, {"symbol": "MSFT"}])
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["ghost"] == 2
    assert g["ghost_eur"] is None
    assert g["timed"] == 0
    assert g["defensive_exits_live"] is True
    assert "2 no entry" in g["line"]
    assert "hold age unknown" in g["line"]
    assert "TP/SL live" in g["line"]
    assert g["line"].count("TP/SL live") == 1


def test_min_hold_lock_glance_ghost_eur() -> None:
    """portfolio AI count≠€: ghost lot count alone hid fat UNKNOWN capital."""
    assert _min_hold_ghost_sfx(0, 1_000.0) == ""
    assert _min_hold_ghost_sfx(2, None) == " · 2 no entry"
    assert _min_hold_ghost_sfx(2, 12_345.0) == " · 2 no entry · €12,345"
    assert _min_hold_ghost_sfx(2, 12_345.0, 80.0, "hot") == (
        " · 2 no entry · €12,345 · hot · 80%"
    )
    assert _min_hold_ghost_sfx(2, 12_345.0, 40.0) == " · 2 no entry · €12,345 · 40%"
    assert _min_hold_ghost_sfx(1, True) == " · 1 no entry"  # type: ignore[arg-type]
    assert min_hold_book_eur(None, None) is None
    assert min_hold_book_eur(5_000.0, 40_000.0) == 45_000.0
    assert min_hold_book_eur(True, 40_000.0) == 40_000.0  # type: ignore[arg-type]
    assert min_hold_book_eur(5_000.0, False) == 5_000.0  # type: ignore[arg-type]

    g = build_min_hold_lock_glance(
        [
            {"symbol": "AAPL", "market_value": 12_000.0},
            {"symbol": "MSFT", "market_value": 8_450.0},
            {"symbol": "BOOL", "market_value": True},
        ]
    )
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["ghost"] == 3
    assert g["ghost_eur"] == 20_450.0
    assert g["ghost_pct"] == 100.0
    assert g["ghost_share_severity"] == "hot"
    assert g["book_eur"] == 20_450.0
    assert g["defensive_exits_live"] is True
    assert "3 no entry · €20,450 · hot · 100% · hold age unknown" in g["line"]
    assert "TP/SL live" in g["line"]
    assert "True" not in g["line"]

    mixed = build_min_hold_lock_glance(
        [
            {
                "symbol": "LOCK",
                "held_seconds": 600,
                "market_value": 5_000.0,
            },
            {"symbol": "GHOST", "market_value": 40_000.0},
        ],
        min_hold_hours=24,
        line_n=200,  # default 96 clips earliest after ghost €·%
    )
    assert mixed["ghost"] == 1
    assert mixed["ghost_eur"] == 40_000.0
    assert mixed["book_eur"] == 45_000.0
    assert mixed["ghost_pct"] == 100.0 * 40_000.0 / 45_000.0
    assert mixed["ghost_share_severity"] == "hot"
    assert mixed["locked_share_severity"] == "hot"
    # No free sleeve → locked vs free lean/Δ/lean-vs-Δ stay silent
    # (keep earliest/ghost).
    assert mixed["locked_vs_free_lean"] == ""
    assert mixed["locked_vs_free_lean_warn"] is False
    assert mixed["locked_vs_free_delta"] == ""
    assert mixed["locked_vs_free_delta_warn"] is False
    assert mixed["locked_vs_free_lean_vs_delta"] == ""
    assert mixed["locked_vs_free_lean_vs_delta_warn"] is False
    assert mixed["locked_vs_free_delta_lead"] == ""
    assert mixed["locked_vs_free_delta_lead_size"] is None
    assert mixed["ghost_vs_lock_lean"] == "ghost vs lock align · hot"
    assert mixed["ghost_vs_lock_lean_warn"] is False
    assert "1 no entry · €40,000 · hot · 88.9%" in mixed["line"]
    assert "ghost vs lock align · hot" in mixed["line"]
    assert mixed["tone"] == "warn"
    # Default ceiling still keeps ghost €·% before earliest (not count-only).
    clipped = build_min_hold_lock_glance(
        [
            {
                "symbol": "LOCK",
                "held_seconds": 600,
                "market_value": 5_000.0,
            },
            {"symbol": "GHOST", "market_value": 40_000.0},
        ],
        min_hold_hours=24,
    )
    assert "1 no entry" in clipped["line"]
    assert "€40" in clipped["line"]
    assert clipped["ghost_eur"] == 40_000.0
    assert clipped["ghost_pct"] == 100.0 * 40_000.0 / 45_000.0
    assert clipped["ghost_share_severity"] == "hot"
    assert clipped["ghost_vs_lock_lean"] == "ghost vs lock align · hot"


def test_min_hold_ghost_vs_lock_lean() -> None:
    """portfolio AI + xang1234: absolute ghost/lock heat hid UNKNOWN↔trap agree."""
    assert min_hold_ghost_vs_lock_lean("", "hot") == ("", False)
    assert min_hold_ghost_vs_lock_lean("hot", "") == ("", False)
    assert min_hold_ghost_vs_lock_lean("hot", "hot") == (
        "ghost vs lock align · hot",
        False,
    )
    assert min_hold_ghost_vs_lock_lean("quiet", "quiet") == (
        "ghost vs lock align · quiet",
        False,
    )
    assert min_hold_ghost_vs_lock_lean("hot", "quiet") == (
        "ghost vs lock clash · ghost hot · lock quiet",
        True,
    )
    assert min_hold_ghost_vs_lock_lean("quiet", "hot") == (
        "ghost vs lock clash · ghost quiet · lock hot",
        True,
    )
    assert min_hold_ghost_vs_lock_lean(True, "hot") == ("", False)  # type: ignore[arg-type]
    assert min_hold_ghost_vs_lock_lean("hot", True) == ("", False)  # type: ignore[arg-type]
    # Share Δ needs lean already spoken; mid band silent; bool refuse.
    assert min_hold_ghost_vs_lock_delta("", 50.0, 20.0) == (
        "",
        None,
        "",
        False,
    )
    assert min_hold_ghost_vs_lock_delta(
        "ghost vs lock clash · ghost hot · lock quiet", 50.0, 20.0
    ) == ("Δ wide · +30pp", 30.0, "wide", True)
    assert min_hold_ghost_vs_lock_delta(
        "ghost vs lock align · hot", 100.0, 86.0
    ) == ("", None, "", False)  # mid 14pp
    assert min_hold_ghost_vs_lock_delta(
        "ghost vs lock align · hot", 100.0, 70.0
    ) == ("Δ wide · +30pp", 30.0, "wide", True)
    assert min_hold_ghost_vs_lock_delta(
        "ghost vs lock align · quiet", 20.0, 15.0
    ) == ("Δ thin · +5pp", 5.0, "thin", False)
    assert min_hold_ghost_vs_lock_delta(
        "ghost vs lock align · quiet", True, 15.0  # type: ignore[arg-type]
    ) == ("", None, "", False)
    assert min_hold_ghost_vs_lock_delta(True, 50.0, 20.0) == (  # type: ignore[arg-type]
        "",
        None,
        "",
        False,
    )
    # Lean vs Δ needs lean already spoken; Δ mid → clash; bool refuse.
    assert min_hold_ghost_vs_lock_lean_vs_delta("", "wide") == ("", False)
    assert min_hold_ghost_vs_lock_lean_vs_delta(
        "ghost vs lock clash · ghost hot · lock quiet", "wide"
    ) == ("lean vs Δ align · wide", True)
    assert min_hold_ghost_vs_lock_lean_vs_delta(
        "ghost vs lock align · hot", "wide"
    ) == ("lean vs Δ align · wide", True)
    assert min_hold_ghost_vs_lock_lean_vs_delta(
        "ghost vs lock align · quiet", "thin"
    ) == ("lean vs Δ align · thin", False)
    assert min_hold_ghost_vs_lock_lean_vs_delta(
        "ghost vs lock align · hot", ""
    ) == ("lean vs Δ clash · lean · Δ mid", True)
    assert min_hold_ghost_vs_lock_lean_vs_delta(True, "wide") == (  # type: ignore[arg-type]
        "",
        False,
    )
    assert min_hold_ghost_vs_lock_lean_vs_delta(
        "ghost vs lock align · hot", True  # type: ignore[arg-type]
    ) == ("", False)
    # Δ lead needs lean vs Δ align + non-zero wide|thin Δ; mid clash / 0pp /
    # bool refuse stay silent.
    assert min_hold_ghost_vs_lock_delta_lead("", 30.0, "wide") == ""
    assert (
        min_hold_ghost_vs_lock_delta_lead(
            "lean vs Δ clash · lean · Δ mid", 30.0, "wide"
        )
        == ""
    )
    assert (
        min_hold_ghost_vs_lock_delta_lead(
            "lean vs Δ align · wide", 30.0, "wide"
        )
        == "ghost"
    )
    assert (
        min_hold_ghost_vs_lock_delta_lead(
            "lean vs Δ align · thin", -5.0, "thin"
        )
        == "lock"
    )
    assert (
        min_hold_ghost_vs_lock_delta_lead("align · wide", 30.0, "wide")
        == "ghost"
    )  # Mode A short token
    assert (
        min_hold_ghost_vs_lock_delta_lead(
            "lean vs Δ align · wide", 0.0, "wide"
        )
        == ""
    )
    assert (
        min_hold_ghost_vs_lock_delta_lead(
            "lean vs Δ align · wide", True, "wide"  # type: ignore[arg-type]
        )
        == ""
    )
    assert (
        min_hold_ghost_vs_lock_delta_lead(True, 30.0, "wide")  # type: ignore[arg-type]
        == ""
    )
    # Δ lead size needs spoken lead + both shares; quieter≤0 / bool refuse
    # stay silent (Mode A / Screener / opportunity peers).
    assert min_hold_ghost_vs_lock_delta_lead_size(
        50.0, 20.0, delta_lead=""
    ) == (None, None, None)
    assert min_hold_ghost_vs_lock_delta_lead_size(
        50.0, 20.0, delta_lead="ghost"
    ) == (2.5, 50.0, 20.0)
    assert min_hold_ghost_vs_lock_delta_lead_size(
        20.0, 50.0, delta_lead="lock"
    ) == (2.5, 50.0, 20.0)
    assert min_hold_ghost_vs_lock_delta_lead_size(
        50.0, 0.0, delta_lead="ghost"
    ) == (None, None, None)
    assert min_hold_ghost_vs_lock_delta_lead_size(
        True, 20.0, delta_lead="ghost"  # type: ignore[arg-type]
    ) == (None, None, None)
    assert min_hold_ghost_vs_lock_delta_lead_size(
        50.0, 20.0, delta_lead=True  # type: ignore[arg-type]
    ) == (None, None, None)

    # Ghost hot (50% of book) + lock quiet (20% of timed) — absolute bits hid
    # clash; lean alone hid +30pp; ±pp alone hid lean↔Δ agree / which sleeve
    # owns the spread; lead name alone hid 2.5× magnitude.
    clash = build_min_hold_lock_glance(
        [
            {
                "symbol": "LOCK",
                "held_seconds": 600,
                "market_value": 20_000.0,
            },
            {
                "symbol": "FREE",
                "held_seconds": 100_000,
                "market_value": 80_000.0,
            },
            {"symbol": "GHOST", "market_value": 100_000.0},
        ],
        min_hold_hours=24,
        line_n=400,
    )
    assert clash["ghost_pct"] == 50.0
    assert clash["ghost_share_severity"] == "hot"
    assert clash["locked_pct"] == 20.0
    assert clash["locked_share_severity"] == "quiet"
    assert clash["ghost_vs_lock_lean"] == (
        "ghost vs lock clash · ghost hot · lock quiet"
    )
    assert clash["ghost_vs_lock_lean_warn"] is True
    assert clash["ghost_vs_lock_delta"] == "Δ wide · +30pp"
    assert clash["ghost_vs_lock_delta_pp"] == 30.0
    assert clash["ghost_vs_lock_delta_severity"] == "wide"
    assert clash["ghost_vs_lock_delta_warn"] is True
    assert clash["ghost_vs_lock_lean_vs_delta"] == "lean vs Δ align · wide"
    assert clash["ghost_vs_lock_lean_vs_delta_warn"] is True
    assert clash["ghost_vs_lock_delta_lead"] == "ghost"
    assert clash["ghost_vs_lock_delta_lead_size"] == 2.5
    assert clash["ghost_vs_lock_delta_lead_size_louder_pct"] == 50.0
    assert clash["ghost_vs_lock_delta_lead_size_quieter_pct"] == 20.0
    assert clash["tone"] == "warn"
    assert "ghost vs lock clash · ghost hot · lock quiet" in clash["line"]
    assert "Δ wide · +30pp" in clash["line"]
    assert "lean vs Δ align · wide" in clash["line"]
    assert "Δ lead · ghost" in clash["line"]
    assert "Δ lead size · 2.5×" in clash["line"]
    assert "Δ lead size sides · ghost 50% · lock 20%" in clash["line"]
    assert "True" not in clash["line"]

    # Both hot, mid Δ — lean spoke ≠ Δ mid silent; Δ lead stays silent.
    align_mid = build_min_hold_lock_glance(
        [
            {
                "symbol": "LOCK",
                "held_seconds": 600,
                "market_value": 32_000.0,
            },
            {
                "symbol": "FREE",
                "held_seconds": 100_000,
                "market_value": 18_000.0,
            },
            {"symbol": "GHOST", "market_value": 50_000.0},
        ],
        min_hold_hours=24,
        line_n=360,
    )
    assert align_mid["ghost_pct"] == 50.0
    assert align_mid["ghost_share_severity"] == "hot"
    assert align_mid["locked_pct"] == 64.0
    assert align_mid["locked_share_severity"] == "hot"
    assert align_mid["ghost_vs_lock_lean"] == "ghost vs lock align · hot"
    assert align_mid["ghost_vs_lock_lean_warn"] is False
    assert align_mid["ghost_vs_lock_delta"] == ""  # mid −14pp
    assert align_mid["ghost_vs_lock_delta_warn"] is False
    assert align_mid["ghost_vs_lock_lean_vs_delta"] == (
        "lean vs Δ clash · lean · Δ mid"
    )
    assert align_mid["ghost_vs_lock_lean_vs_delta_warn"] is True
    assert align_mid["ghost_vs_lock_delta_lead"] == ""
    assert align_mid["ghost_vs_lock_delta_lead_size"] is None
    assert "ghost vs lock align · hot" in align_mid["line"]
    assert "lean vs Δ clash · lean · Δ mid" in align_mid["line"]
    # Ghost↔lock mid Δ stays field-silent; locked vs free may still speak
    # its own adverse wide Δ + Δ lead + lead size on the line
    # (64%−36%=+28pp → locked · 64÷36≈1.78×).
    assert align_mid["locked_vs_free_delta"] == "Δ wide · +28pp"
    assert align_mid["locked_vs_free_delta_warn"] is True
    assert align_mid["locked_vs_free_delta_lead"] == "locked"
    assert align_mid["locked_vs_free_delta_lead_size"] == round(64.0 / 36.0, 2)
    assert align_mid["locked_vs_free_delta_lead_size_louder_pct"] == 64.0
    assert align_mid["locked_vs_free_delta_lead_size_quieter_pct"] == 36.0
    assert "Δ wide · +28pp" in align_mid["line"]
    assert "Δ lead · locked" in align_mid["line"]
    assert "Δ lead size · 1.78×" in align_mid["line"]
    assert "Δ lead size sides · locked 64% · free 36%" in align_mid["line"]
    # Ghost↔lock Δ lead / lead size stay silent on mid clash (field empty).
    assert align_mid["ghost_vs_lock_delta_lead"] == ""
    assert align_mid["ghost_vs_lock_delta_lead_size"] is None

    # Mid ghost (40%) stays silent → lean needs both severities → Δ / lvd / lead silent.
    mid = build_min_hold_lock_glance(
        [
            {
                "symbol": "LOCK",
                "held_seconds": 600,
                "market_value": 70_000.0,
            },
            {
                "symbol": "FREE",
                "held_seconds": 100_000,
                "market_value": 30_000.0,
            },
            {"symbol": "GHOST", "market_value": 66_667.0},
        ],
        min_hold_hours=24,
        line_n=280,
    )
    assert mid["locked_share_severity"] == "hot"
    assert mid["ghost_share_severity"] == ""  # ~40% mid
    assert mid["ghost_vs_lock_lean"] == ""
    assert mid["ghost_vs_lock_lean_warn"] is False
    assert mid["ghost_vs_lock_delta"] == ""
    assert mid["ghost_vs_lock_delta_warn"] is False
    assert mid["ghost_vs_lock_lean_vs_delta"] == ""
    assert mid["ghost_vs_lock_lean_vs_delta_warn"] is False
    assert mid["ghost_vs_lock_delta_lead"] == ""
    assert mid["ghost_vs_lock_delta_lead_size"] is None
    assert "ghost vs lock" not in mid["line"]
    # Ghost↔lock silent; locked vs free still speaks adverse wide Δ +
    # lean-vs-Δ + Δ lead + lead size (align·hot|thin + wide → locked ·
    # 70÷30≈2.33×) on the line.
    assert mid["locked_vs_free_delta"] == "Δ wide · +40pp"
    assert mid["locked_vs_free_delta_warn"] is True
    assert mid["locked_vs_free_lean_vs_delta"] == "lean vs Δ align · wide"
    assert mid["locked_vs_free_lean_vs_delta_warn"] is True
    assert mid["locked_vs_free_delta_lead"] == "locked"
    assert mid["locked_vs_free_delta_lead_size"] == round(70.0 / 30.0, 2)
    assert mid["locked_vs_free_delta_lead_size_louder_pct"] == 70.0
    assert mid["locked_vs_free_delta_lead_size_quieter_pct"] == 30.0
    assert "Δ wide · +40pp" in mid["line"]
    assert "lean vs Δ align · wide" in mid["line"]
    assert "Δ lead · locked" in mid["line"]
    assert "Δ lead size · 2.33×" in mid["line"]
    assert "Δ lead size sides · locked 70% · free 30%" in mid["line"]


def test_min_hold_lock_glance_all_unlocked() -> None:
    g = build_min_hold_lock_glance(
        [
            {"symbol": "AAPL", "held_seconds": 90_000},
            {"symbol": "MSFT", "held_seconds": 100_000},
        ],
        min_hold_hours=24,
    )
    assert g["ready"] is True
    assert g["tone"] == "quiet"
    assert g["locked"] == 0
    assert g["timed"] == 2
    assert g["ghost"] == 0
    assert g["defensive_exits_live"] is False
    assert g["free_eur"] is None  # no MV → count-only
    assert "all 2 past min-hold" in g["line"]
    assert "rotate/trim OK" in g["line"]
    assert "TP/SL" not in g["line"]


def test_min_hold_lock_glance_all_unlocked_stays_calm_on_exits() -> None:
    """Quiet all-past stays calm — no false TP/SL cap-speak."""
    g = build_min_hold_lock_glance(
        [
            {"symbol": "AAPL", "held_seconds": 90_000},
            {"symbol": "MSFT", "held_seconds": 100_000},
        ],
        min_hold_hours=24,
    )
    assert g["defensive_exits_live"] is False
    assert "TP/SL" not in g["line"]
    empty = build_min_hold_lock_glance(None)
    assert empty["defensive_exits_live"] is False


def test_min_hold_lock_glance_all_unlocked_free_eur() -> None:
    """portfolio AI speak-both-sides: past-unlock lot count hid free capital."""
    g = build_min_hold_lock_glance(
        [
            {
                "symbol": "AAPL",
                "held_seconds": 90_000,
                "market_value": 12_000.0,
            },
            {
                "symbol": "MSFT",
                "held_seconds": 100_000,
                "market_value": 50_000.0,
            },
        ],
        min_hold_hours=24,
    )
    assert g["ready"] is True
    assert g["tone"] == "quiet"
    assert g["locked"] == 0
    assert g["locked_eur"] is None
    assert g["defensive_exits_live"] is False
    assert g["free_eur"] == 62_000.0
    assert g["open_eur"] == 62_000.0
    assert g["free_pct"] == 100.0
    assert g["free_share_severity"] == "strong"
    assert "€62,000 · strong · 100% free" in g["line"]
    assert "rotate/trim OK" in g["line"]
    assert "TP/SL" not in g["line"]


def test_min_hold_lock_glance_past_plus_ghost() -> None:
    """Past-unlock strip must not claim rotate/trim OK when ghosts remain."""
    g = build_min_hold_lock_glance(
        [
            {"symbol": "AAPL", "held_seconds": 90_000},
            {"symbol": "MSFT"},  # no entry
        ],
        min_hold_hours=24,
    )
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["ghost"] == 1
    assert g["timed"] == 1
    assert g["defensive_exits_live"] is True
    assert "1 no entry" in g["line"]
    assert "rotate/trim OK" not in g["line"]
    assert "TP/SL live" in g["line"]
    assert g["line"].count("TP/SL live") == 1


def test_min_hold_lock_glance_partial_lock() -> None:
    g = build_min_hold_lock_glance(
        [
            {"symbol": "AAPL", "held_seconds": 3_600},
            {"symbol": "MSFT", "held_seconds": 100_000},
            {"symbol": "BTC-USD", "held_seconds": 7_200},
        ],
        min_hold_hours=24,
    )
    assert g["ready"] is True
    assert g["tone"] == "flat"
    assert g["locked"] == 2
    assert g["timed"] == 3
    assert g["defensive_exits_live"] is True
    assert g["earliest_symbol"] == "BTC-USD"
    assert "2/3 in min-hold lock" in g["line"]
    assert "BTC-USD" in g["line"]
    assert "TP/SL live" in g["line"]
    assert g["line"].count("TP/SL live") == 1
    assert g["locked_eur"] is None  # no MV → count-only


def test_min_hold_lock_glance_locked_eur() -> None:
    """portfolio AI count≠€: locked lot count alone hid fat capital in min-hold."""
    g = build_min_hold_lock_glance(
        [
            {
                "symbol": "AAPL",
                "held_seconds": 3_600,
                "market_value": 12_000.0,
            },
            {
                "symbol": "MSFT",
                "held_seconds": 100_000,
                "market_value": 50_000.0,
            },
            {
                "symbol": "BTC-USD",
                "held_seconds": 7_200,
                "market_value": 8_450.0,
            },
        ],
        min_hold_hours=24,
        line_n=160,  # default 96 clips earliest € after locked/free €·%
    )
    assert g["ready"] is True
    assert g["locked"] == 2
    assert g["locked_eur"] == 20_450.0
    assert g["free_eur"] == 50_000.0
    assert g["open_eur"] == 70_450.0
    assert g["locked_pct"] == 100.0 * 20_450.0 / 70_450.0
    assert g["free_pct"] == 100.0 * 50_000.0 / 70_450.0
    # Mid band (29%/71%) stays silent on severity — bare % is enough.
    assert g["locked_share_severity"] == ""
    assert g["free_share_severity"] == ""
    assert "€20,450 · 29% locked" in g["line"]
    assert "€50,000 · 71% free" in g["line"]
    assert "2/3 in min-hold lock" in g["line"]
    # BTC held longer → soonest unlock; of-lock alone hid thin of-open share.
    assert g["earliest_symbol"] == "BTC-USD"
    assert g["earliest_eur"] == 8_450.0
    assert g["earliest_pct"] == 100.0 * 8_450.0 / 20_450.0
    assert g["earliest_of_open_pct"] == 100.0 * 8_450.0 / 70_450.0
    # Mid band (~41.3% of locked / ~12% of open) stays silent on severity.
    assert g["earliest_share_severity"] == ""
    assert g["earliest_of_open_share_severity"] == "quiet"
    assert "earliest BTC-USD · €8,450 · 41.3% of lock · quiet · 12% of open ·" in g[
        "line"
    ]
    # Past-unlock MSFT MV must not enter the locked sum.
    assert "€70" not in g["line"]


def test_min_hold_earliest_eur() -> None:
    """portfolio AI count≠€: earliest symbol+clock hid fat vs tiny unlock sleeves."""
    assert min_hold_earliest_eur(None) is None
    assert min_hold_earliest_eur({}) is None
    assert min_hold_earliest_eur({"market_value": True}) is None
    assert min_hold_earliest_eur({"market_value": 12_345.0}) == 12_345.0
    assert min_hold_earliest_of_locked_pct(None, 100.0) is None
    assert min_hold_earliest_of_locked_pct(50.0, None) is None
    assert min_hold_earliest_of_locked_pct(True, 100.0) is None  # type: ignore[arg-type]
    assert min_hold_earliest_of_locked_pct(40_000.0, 40_500.0) == (
        100.0 * 40_000.0 / 40_500.0
    )
    assert min_hold_earliest_of_open_pct(None, 100.0) is None
    assert min_hold_earliest_of_open_pct(50.0, None) is None
    assert min_hold_earliest_of_open_pct(True, 100.0) is None  # type: ignore[arg-type]
    assert min_hold_earliest_of_open_pct(8_450.0, 70_450.0) == (
        100.0 * 8_450.0 / 70_450.0
    )
    assert min_hold_earliest_share_severity(None) == ""
    assert min_hold_earliest_share_severity(True) == ""  # type: ignore[arg-type]
    assert min_hold_earliest_share_severity(50.0) == "hot"
    assert min_hold_earliest_share_severity(25.0) == "quiet"
    assert min_hold_earliest_share_severity(40.0) == ""
    assert min_hold_earliest_of_open_share_severity(12.0) == "quiet"
    assert min_hold_earliest_of_open_share_severity(50.0) == "hot"
    assert _min_hold_earliest_bit("BTC-USD", "10m") == "earliest BTC-USD 10m"
    assert _min_hold_earliest_bit("BTC-USD", "10m", 8_450.0) == (
        "earliest BTC-USD · €8,450 · 10m"
    )
    assert _min_hold_earliest_bit("BTC-USD", "10m", 8_450.0, 41.0) == (
        "earliest BTC-USD · €8,450 · 41% of lock · 10m"
    )
    assert _min_hold_earliest_bit("BTC-USD", "10m", 8_450.0, 98.0, "hot") == (
        "earliest BTC-USD · €8,450 · hot · 98% of lock · 10m"
    )
    assert _min_hold_earliest_bit(
        "BTC-USD", "10m", 8_450.0, 41.0, "", 12.0, "quiet"
    ) == ("earliest BTC-USD · €8,450 · 41% of lock · quiet · 12% of open · 10m")
    assert _min_hold_earliest_bit(
        "BTC-USD",
        "10m",
        8_450.0,
        100.0,
        "hot",
        12.0,
        "quiet",
        "lock vs open clash · of-lock hot · of-open quiet",
        "Δ wide · +88pp",
        "lean vs Δ align · wide",
        "of-lock",
    ) == (
        "earliest BTC-USD · €8,450 · hot · 100% of lock · quiet · 12% of open · "
        "lock vs open clash · of-lock hot · of-open quiet · Δ wide · +88pp · "
        "lean vs Δ align · wide · Δ lead · of-lock · 10m"
    )
    assert _min_hold_earliest_bit("BTC-USD", "10m", True) == (  # type: ignore[arg-type]
        "earliest BTC-USD 10m"
    )
    assert min_hold_earliest_lock_vs_open_lean("", "quiet") == ("", False)
    assert min_hold_earliest_lock_vs_open_lean("hot", "") == ("", False)
    assert min_hold_earliest_lock_vs_open_lean("hot", "hot") == (
        "lock vs open align · hot",
        False,
    )
    assert min_hold_earliest_lock_vs_open_lean("quiet", "quiet") == (
        "lock vs open align · quiet",
        False,
    )
    assert min_hold_earliest_lock_vs_open_lean("hot", "quiet") == (
        "lock vs open clash · of-lock hot · of-open quiet",
        True,
    )
    assert min_hold_earliest_lock_vs_open_lean(True, "quiet") == (  # type: ignore[arg-type]
        "",
        False,
    )
    # Share Δ needs lean already spoken; mid band silent; bool refuse.
    assert min_hold_earliest_lock_vs_open_delta("", 100.0, 20.0) == (
        "",
        None,
        "",
        False,
    )
    assert min_hold_earliest_lock_vs_open_delta(
        "lock vs open clash · of-lock hot · of-open quiet", 100.0, 20.0
    ) == ("Δ wide · +80pp", 80.0, "wide", True)
    assert min_hold_earliest_lock_vs_open_delta(
        "lock vs open align · hot", 100.0, 86.0
    ) == ("", None, "", False)  # mid 14pp
    assert min_hold_earliest_lock_vs_open_delta(
        "lock vs open align · hot", 100.0, 70.0
    ) == ("Δ wide · +30pp", 30.0, "wide", True)
    assert min_hold_earliest_lock_vs_open_delta(
        "lock vs open align · quiet", 20.0, 15.0
    ) == ("Δ thin · +5pp", 5.0, "thin", False)
    assert min_hold_earliest_lock_vs_open_delta(
        "lock vs open align · quiet", True, 15.0  # type: ignore[arg-type]
    ) == ("", None, "", False)
    assert min_hold_earliest_lock_vs_open_delta(True, 100.0, 20.0) == (  # type: ignore[arg-type]
        "",
        None,
        "",
        False,
    )
    # Lean vs Δ needs lean already spoken; Δ mid → clash; bool refuse.
    assert min_hold_earliest_lock_vs_open_lean_vs_delta("", "wide") == (
        "",
        False,
    )
    assert min_hold_earliest_lock_vs_open_lean_vs_delta(
        "lock vs open clash · of-lock hot · of-open quiet", "wide"
    ) == ("lean vs Δ align · wide", True)
    assert min_hold_earliest_lock_vs_open_lean_vs_delta(
        "lock vs open align · hot", "wide"
    ) == ("lean vs Δ align · wide", True)
    assert min_hold_earliest_lock_vs_open_lean_vs_delta(
        "lock vs open align · quiet", "thin"
    ) == ("lean vs Δ align · thin", False)
    assert min_hold_earliest_lock_vs_open_lean_vs_delta(
        "lock vs open align · hot", ""
    ) == ("lean vs Δ clash · lean · Δ mid", True)
    assert min_hold_earliest_lock_vs_open_lean_vs_delta(True, "wide") == (  # type: ignore[arg-type]
        "",
        False,
    )
    assert min_hold_earliest_lock_vs_open_lean_vs_delta(
        "lock vs open align · hot", True  # type: ignore[arg-type]
    ) == ("", False)
    # Δ lead needs lean vs Δ align + non-zero wide|thin Δ; mid clash / 0pp /
    # bool refuse stay silent (ghost↔lock / Mode A / Screener peers).
    assert min_hold_earliest_lock_vs_open_delta_lead("", 30.0, "wide") == ""
    assert (
        min_hold_earliest_lock_vs_open_delta_lead(
            "lean vs Δ clash · lean · Δ mid", 30.0, "wide"
        )
        == ""
    )
    assert (
        min_hold_earliest_lock_vs_open_delta_lead(
            "lean vs Δ align · wide", 30.0, "wide"
        )
        == "of-lock"
    )
    assert (
        min_hold_earliest_lock_vs_open_delta_lead(
            "lean vs Δ align · thin", -5.0, "thin"
        )
        == "of-open"
    )
    assert (
        min_hold_earliest_lock_vs_open_delta_lead(
            "align · wide", 30.0, "wide"
        )
        == "of-lock"
    )  # Mode A short token
    assert (
        min_hold_earliest_lock_vs_open_delta_lead(
            "lean vs Δ align · wide", 0.0, "wide"
        )
        == ""
    )
    assert (
        min_hold_earliest_lock_vs_open_delta_lead(
            "lean vs Δ align · wide", True, "wide"  # type: ignore[arg-type]
        )
        == ""
    )
    assert (
        min_hold_earliest_lock_vs_open_delta_lead(
            True, 30.0, "wide"  # type: ignore[arg-type]
        )
        == ""
    )
    # Δ lead size needs spoken lead + both shares; quieter≤0 / bool refuse
    # stay silent (ghost↔lock / Mode A / Screener peers).
    assert min_hold_earliest_lock_vs_open_delta_lead_size(
        100.0, 20.0, delta_lead=""
    ) == (None, None, None)
    assert min_hold_earliest_lock_vs_open_delta_lead_size(
        100.0, 20.0, delta_lead="of-lock"
    ) == (5.0, 100.0, 20.0)
    assert min_hold_earliest_lock_vs_open_delta_lead_size(
        20.0, 50.0, delta_lead="of-open"
    ) == (2.5, 50.0, 20.0)
    assert min_hold_earliest_lock_vs_open_delta_lead_size(
        100.0, 0.0, delta_lead="of-lock"
    ) == (None, None, None)
    assert min_hold_earliest_lock_vs_open_delta_lead_size(
        True, 20.0, delta_lead="of-lock"  # type: ignore[arg-type]
    ) == (None, None, None)
    assert min_hold_earliest_lock_vs_open_delta_lead_size(
        100.0, 20.0, delta_lead=True  # type: ignore[arg-type]
    ) == (None, None, None)

    # Fat earliest vs tiny deeper lock — clock alone looked equal;
    # bare € hid that unlock soon frees nearly all of the trap.
    # All locked → of-open stays silent (open≡lock; no free dilution).
    g = build_min_hold_lock_glance(
        [
            {
                "symbol": "FAT",
                "held_seconds": 20 * 3600,
                "market_value": 40_000.0,
            },
            {
                "symbol": "TINY",
                "held_seconds": 1_200,
                "market_value": 500.0,
            },
        ],
        min_hold_hours=24,
        line_n=160,
    )
    assert g["earliest_symbol"] == "FAT"
    assert g["earliest_eur"] == 40_000.0
    assert g["locked_eur"] == 40_500.0
    assert g["earliest_pct"] == 100.0 * 40_000.0 / 40_500.0
    assert g["earliest_share_severity"] == "hot"
    assert g["earliest_of_open_pct"] is None
    assert g["earliest_of_open_share_severity"] == ""
    assert g["earliest_lock_vs_open_lean"] == ""
    assert g["earliest_lock_vs_open_lean_warn"] is False
    assert g["earliest_lock_vs_open_delta"] == ""
    assert g["earliest_lock_vs_open_delta_pp"] is None
    assert g["earliest_lock_vs_open_delta_severity"] == ""
    assert g["earliest_lock_vs_open_delta_warn"] is False
    assert g["earliest_lock_vs_open_lean_vs_delta"] == ""
    assert g["earliest_lock_vs_open_lean_vs_delta_warn"] is False
    assert g["earliest_lock_vs_open_delta_lead"] == ""
    assert g["earliest_lock_vs_open_delta_lead_size"] is None
    assert "earliest FAT · €40,000 · hot · 98.8% of lock ·" in g["line"]
    assert "% of open" not in g["line"]
    assert "True" not in g["line"]

    # Of-lock heat with free capital — of-lock alone hid thin of-open share.
    # Mid of-open (40%) stays silent → lean needs both severities.
    diluted = build_min_hold_lock_glance(
        [
            {
                "symbol": "LOCK",
                "held_seconds": 20 * 3600,
                "market_value": 40_000.0,
            },
            {
                "symbol": "FREE",
                "held_seconds": 100_000,
                "market_value": 60_000.0,
            },
        ],
        min_hold_hours=24,
        line_n=160,
    )
    assert diluted["earliest_symbol"] == "LOCK"
    assert diluted["earliest_eur"] == 40_000.0
    assert diluted["earliest_pct"] == 100.0
    assert diluted["earliest_share_severity"] == "hot"
    assert diluted["earliest_of_open_pct"] == 40.0
    assert diluted["earliest_of_open_share_severity"] == ""
    assert diluted["earliest_lock_vs_open_lean"] == ""
    assert diluted["earliest_lock_vs_open_delta"] == ""
    assert diluted["earliest_lock_vs_open_lean_vs_delta"] == ""
    assert diluted["earliest_lock_vs_open_delta_lead"] == ""
    assert diluted["earliest_lock_vs_open_delta_lead_size"] is None
    assert (
        "earliest LOCK · €40,000 · hot · 100% of lock · 40% of open ·"
        in diluted["line"]
    )

    # Of-lock hot + of-open quiet — heat hid thin book share (lean clash + Δ);
    # lead name alone hid 5× magnitude (100%÷20%).
    clash = build_min_hold_lock_glance(
        [
            {
                "symbol": "LOCK",
                "held_seconds": 20 * 3600,
                "market_value": 20_000.0,
            },
            {
                "symbol": "FREE",
                "held_seconds": 100_000,
                "market_value": 80_000.0,
            },
        ],
        min_hold_hours=24,
        line_n=400,
    )
    assert clash["earliest_share_severity"] == "hot"
    assert clash["earliest_of_open_pct"] == 20.0
    assert clash["earliest_of_open_share_severity"] == "quiet"
    assert clash["earliest_lock_vs_open_lean"] == (
        "lock vs open clash · of-lock hot · of-open quiet"
    )
    assert clash["earliest_lock_vs_open_lean_warn"] is True
    assert clash["earliest_lock_vs_open_delta"] == "Δ wide · +80pp"
    assert clash["earliest_lock_vs_open_delta_pp"] == 80.0
    assert clash["earliest_lock_vs_open_delta_severity"] == "wide"
    assert clash["earliest_lock_vs_open_delta_warn"] is True
    assert clash["earliest_lock_vs_open_lean_vs_delta"] == (
        "lean vs Δ align · wide"
    )
    assert clash["earliest_lock_vs_open_lean_vs_delta_warn"] is True
    assert clash["earliest_lock_vs_open_delta_lead"] == "of-lock"
    assert clash["earliest_lock_vs_open_delta_lead_size"] == 5.0
    assert clash["earliest_lock_vs_open_delta_lead_size_louder_pct"] == 100.0
    assert clash["earliest_lock_vs_open_delta_lead_size_quieter_pct"] == 20.0
    assert "hot · 100% of lock · quiet · 20% of open" in clash["line"]
    assert "lock vs open clash · of-lock hot · of-open quiet" in clash["line"]
    assert "Δ wide · +80pp" in clash["line"]
    assert "lean vs Δ align · wide" in clash["line"]
    assert "Δ lead · of-lock" in clash["line"]
    assert "Δ lead size · 5×" in clash["line"]
    assert "Δ lead size sides · of-lock 100% · of-open 20%" in clash["line"]

    # Both hot, mid Δ — unlock frees most of trap and open; lean alone ≠ Δ.
    align = build_min_hold_lock_glance(
        [
            {
                "symbol": "LOCK",
                "held_seconds": 20 * 3600,
                "market_value": 60_000.0,
            },
            {
                "symbol": "FREE",
                "held_seconds": 100_000,
                "market_value": 10_000.0,
            },
        ],
        min_hold_hours=24,
        line_n=360,
    )
    assert align["earliest_share_severity"] == "hot"
    assert align["earliest_of_open_pct"] == 100.0 * 60_000.0 / 70_000.0
    assert align["earliest_of_open_share_severity"] == "hot"
    assert align["earliest_lock_vs_open_lean"] == "lock vs open align · hot"
    assert align["earliest_lock_vs_open_lean_warn"] is False
    assert align["earliest_lock_vs_open_delta"] == ""  # mid ~14pp
    assert align["earliest_lock_vs_open_delta_warn"] is False
    assert align["earliest_lock_vs_open_lean_vs_delta"] == (
        "lean vs Δ clash · lean · Δ mid"
    )
    assert align["earliest_lock_vs_open_lean_vs_delta_warn"] is True
    assert align["earliest_lock_vs_open_delta_lead"] == ""
    assert align["earliest_lock_vs_open_delta_lead_size"] is None
    assert "hot · 100% of lock · hot · 85.7% of open" in align["line"]
    assert "lock vs open align · hot" in align["line"]
    assert "lean vs Δ clash · lean · Δ mid" in align["line"]
    # Earliest lock↔open mid Δ stays field-silent; locked vs free may still
    # speak its own adverse wide Δ + Δ lead + lead size
    # (~85.7%−14.3%=+71.4pp → locked · ~6×).
    assert align["locked_vs_free_delta"] == "Δ wide · +71.4pp"
    assert align["locked_vs_free_delta_warn"] is True
    assert align["locked_vs_free_delta_lead"] == "locked"
    locked_p = float(align["locked_pct"])
    free_p = float(align["free_pct"])
    assert align["locked_vs_free_delta_lead_size"] == round(
        locked_p / free_p, 2
    )
    assert align["locked_vs_free_delta_lead_size_louder_pct"] == locked_p
    assert align["locked_vs_free_delta_lead_size_quieter_pct"] == free_p
    assert "Δ wide · +71.4pp" in align["line"]
    assert "Δ lead · locked" in align["line"]
    assert (
        f"Δ lead size · {align['locked_vs_free_delta_lead_size']:g}×"
        in align["line"]
    )
    assert (
        "Δ lead size sides · locked "
        f"{breadth_share_pct_print(locked_p)} · free "
        f"{breadth_share_pct_print(free_p)}"
        in align["line"]
    )
    # Earliest lock↔open Δ lead / lead size stay silent on mid clash.
    assert "Δ lead · of-lock" not in align["line"]
    assert "Δ lead · of-open" not in align["line"]
    assert align["earliest_lock_vs_open_delta_lead_size"] is None

    # Both hot + wide Δ — lean hid how far free capital still dilutes;
    # lead name alone hid ~1.43× magnitude (100%÷70%).
    align_wide = build_min_hold_lock_glance(
        [
            {
                "symbol": "LOCK",
                "held_seconds": 20 * 3600,
                "market_value": 70_000.0,
            },
            {
                "symbol": "FREE",
                "held_seconds": 100_000,
                "market_value": 30_000.0,
            },
        ],
        min_hold_hours=24,
        line_n=520,
    )
    assert align_wide["earliest_share_severity"] == "hot"
    assert align_wide["earliest_of_open_pct"] == 70.0
    assert align_wide["earliest_of_open_share_severity"] == "hot"
    assert align_wide["earliest_lock_vs_open_lean"] == "lock vs open align · hot"
    assert align_wide["earliest_lock_vs_open_delta"] == "Δ wide · +30pp"
    assert align_wide["earliest_lock_vs_open_delta_pp"] == 30.0
    assert align_wide["earliest_lock_vs_open_delta_severity"] == "wide"
    assert align_wide["earliest_lock_vs_open_delta_warn"] is True
    assert align_wide["earliest_lock_vs_open_lean_vs_delta"] == (
        "lean vs Δ align · wide"
    )
    assert align_wide["earliest_lock_vs_open_lean_vs_delta_warn"] is True
    assert align_wide["earliest_lock_vs_open_delta_lead"] == "of-lock"
    assert align_wide["earliest_lock_vs_open_delta_lead_size"] == round(
        100.0 / 70.0, 2
    )
    assert align_wide["earliest_lock_vs_open_delta_lead_size_louder_pct"] == 100.0
    assert align_wide["earliest_lock_vs_open_delta_lead_size_quieter_pct"] == 70.0
    assert "hot · 100% of lock · hot · 70% of open" in align_wide["line"]
    assert (
        "lock vs open align · hot · Δ wide · +30pp · lean vs Δ align · wide · "
        "Δ lead · of-lock · Δ lead size · 1.43× · "
        "Δ lead size sides · of-lock 100% · of-open 70%"
        in align_wide["line"]
    )

    bool_earliest = build_min_hold_lock_glance(
        [
            {
                "symbol": "BOOL",
                "held_seconds": 20 * 3600,
                "market_value": True,
            },
            {
                "symbol": "OK",
                "held_seconds": 1_200,
                "market_value": 9_999.0,
            },
        ],
        min_hold_hours=24,
        line_n=160,
    )
    assert bool_earliest["earliest_symbol"] == "BOOL"
    assert bool_earliest["earliest_eur"] is None
    assert bool_earliest["earliest_pct"] is None
    assert bool_earliest["earliest_share_severity"] == ""
    assert bool_earliest["earliest_of_open_pct"] is None
    assert "earliest BOOL" in bool_earliest["line"]
    # Bool MV must not invent True→€1 / True→1% on the soonest clock.
    assert "earliest BOOL · €" not in bool_earliest["line"]
    assert "% of lock" not in bool_earliest["line"]
    assert "% of open" not in bool_earliest["line"]
    assert "True" not in bool_earliest["line"]


def test_min_hold_lock_glance_share_severity() -> None:
    """portfolio AI + xang1234: bare locked/free % hid trap heat vs free remainder."""
    assert min_hold_locked_share_severity(None) == ""
    assert min_hold_locked_share_severity(True) == ""  # type: ignore[arg-type]
    assert min_hold_locked_share_severity(50.0) == "hot"
    assert min_hold_locked_share_severity(25.0) == "quiet"
    assert min_hold_locked_share_severity(40.0) == ""
    assert min_hold_free_share_severity(None) == ""
    assert min_hold_free_share_severity(True) == ""  # type: ignore[arg-type]
    assert min_hold_free_share_severity(75.0) == "strong"
    assert min_hold_free_share_severity(49.0) == "thin"
    assert min_hold_free_share_severity(60.0) == ""
    assert _min_hold_locked_eur_bit(1000.0, 70.0, "hot") == "€1,000 · hot · 70% locked"
    assert _min_hold_free_eur_bit(1000.0, 30.0, "thin") == "€1,000 · thin · 30% free"
    assert _min_hold_locked_eur_bit(2000.0, 66.666, "hot") == (
        "€2,000 · hot · 66.7% locked"
    )
    assert _min_hold_free_eur_bit(1000.0, 33.333, "") == "€1,000 · 33.3% free"
    # Mode A missing↔ready / Screener unique↔dup lean peer — severity agree.
    assert min_hold_locked_vs_free_lean("", "") == ("", False)
    assert min_hold_locked_vs_free_lean("", "thin") == (
        "locked vs free clash · locked ok · free thin",
        True,
    )
    assert min_hold_locked_vs_free_lean("hot", "") == (
        "locked vs free clash · locked hot · free ok",
        True,
    )
    assert min_hold_locked_vs_free_lean("hot", "thin") == (
        "locked vs free align · hot|thin",
        False,
    )
    assert min_hold_locked_vs_free_lean("quiet", "strong") == (
        "locked vs free align · quiet|strong",
        False,
    )
    assert min_hold_locked_vs_free_lean("hot", "strong") == (
        "locked vs free clash · locked hot · free strong",
        True,
    )
    assert min_hold_locked_vs_free_lean(True, "thin") == (  # type: ignore[arg-type]
        "",
        False,
    )
    # Share Δ after lean — lean labels ≠ how wide locked%−free% sits
    # (60/40 wide ≠ 52/48 thin even though shares sum to 100%).
    assert min_hold_locked_vs_free_delta("", 70.0, 30.0) == (
        "",
        None,
        "",
        False,
    )
    assert min_hold_locked_vs_free_delta(
        "locked vs free align · hot|thin", 70.0, 30.0
    ) == ("Δ wide · +40pp", 40.0, "wide", True)
    assert min_hold_locked_vs_free_delta(
        "locked vs free align · quiet|strong", 20.0, 80.0
    ) == ("Δ wide · -60pp", -60.0, "wide", False)
    assert min_hold_locked_vs_free_delta(
        "locked vs free clash · locked hot · free ok", 50.0, 50.0
    ) == ("Δ thin · 0pp", 0.0, "thin", False)
    assert min_hold_locked_vs_free_delta(
        "locked vs free align · hot|thin", 55.0, 45.0
    ) == ("", None, "", False)  # mid 10pp
    assert min_hold_locked_vs_free_delta(
        "locked vs free clash · locked hot · free ok", 80.0, 20.0
    ) == ("Δ wide · +60pp", 60.0, "wide", True)
    assert min_hold_locked_vs_free_delta(True, 70.0, 30.0) == (  # type: ignore[arg-type]
        "",
        None,
        "",
        False,
    )
    assert min_hold_locked_vs_free_delta(
        "locked vs free align · hot|thin", True, 30.0  # type: ignore[arg-type]
    ) == ("", None, "", False)
    # Lean vs Δ after share Δ — absolute ±pp alone hid whether lean and
    # Δ relationships agree (ghost↔lock / earliest lock-vs-open peer).
    assert min_hold_locked_vs_free_lean_vs_delta("", "wide") == ("", False)
    assert min_hold_locked_vs_free_lean_vs_delta(
        "locked vs free align · hot|thin", "wide"
    ) == ("lean vs Δ align · wide", True)
    assert min_hold_locked_vs_free_lean_vs_delta(
        "locked vs free align · quiet|strong", "wide"
    ) == ("lean vs Δ align · wide", False)
    assert min_hold_locked_vs_free_lean_vs_delta(
        "locked vs free clash · locked hot · free ok", "wide"
    ) == ("lean vs Δ align · wide", True)
    assert min_hold_locked_vs_free_lean_vs_delta(
        "locked vs free align · hot|thin", "thin"
    ) == ("lean vs Δ align · thin", False)
    assert min_hold_locked_vs_free_lean_vs_delta(
        "locked vs free align · hot|thin", ""
    ) == ("lean vs Δ clash · lean · Δ mid", True)
    assert min_hold_locked_vs_free_lean_vs_delta(True, "wide") == (  # type: ignore[arg-type]
        "",
        False,
    )
    assert min_hold_locked_vs_free_lean_vs_delta(
        "locked vs free align · hot|thin", True  # type: ignore[arg-type]
    ) == ("", False)
    # Δ lead needs lean vs Δ align + non-zero wide|thin Δ; mid clash / 0pp /
    # bool refuse stay silent (ghost↔lock / earliest lock-vs-open peer).
    assert min_hold_locked_vs_free_delta_lead("", 40.0, "wide") == ""
    assert (
        min_hold_locked_vs_free_delta_lead(
            "lean vs Δ clash · lean · Δ mid", 40.0, "wide"
        )
        == ""
    )
    assert (
        min_hold_locked_vs_free_delta_lead(
            "lean vs Δ align · wide", 40.0, "wide"
        )
        == "locked"
    )
    assert (
        min_hold_locked_vs_free_delta_lead(
            "lean vs Δ align · thin", -5.0, "thin"
        )
        == "free"
    )
    assert (
        min_hold_locked_vs_free_delta_lead("align · wide", 40.0, "wide")
        == "locked"
    )  # Mode A short token
    assert (
        min_hold_locked_vs_free_delta_lead(
            "lean vs Δ align · wide", 0.0, "wide"
        )
        == ""
    )
    assert (
        min_hold_locked_vs_free_delta_lead(
            "lean vs Δ align · wide", True, "wide"  # type: ignore[arg-type]
        )
        == ""
    )
    assert (
        min_hold_locked_vs_free_delta_lead(True, 40.0, "wide")  # type: ignore[arg-type]
        == ""
    )
    # Δ lead size needs spoken lead + both shares; quieter≤0 / bool refuse
    # stay silent (ghost↔lock / earliest lock-vs-open peer).
    assert min_hold_locked_vs_free_delta_lead_size(
        70.0, 30.0, delta_lead=""
    ) == (None, None, None)
    assert min_hold_locked_vs_free_delta_lead_size(
        70.0, 30.0, delta_lead="locked"
    ) == (round(70.0 / 30.0, 2), 70.0, 30.0)
    assert min_hold_locked_vs_free_delta_lead_size(
        30.0, 70.0, delta_lead="free"
    ) == (round(70.0 / 30.0, 2), 70.0, 30.0)
    assert min_hold_locked_vs_free_delta_lead_size(
        100.0, 0.0, delta_lead="locked"
    ) == (None, None, None)
    assert min_hold_locked_vs_free_delta_lead_size(
        True, 30.0, delta_lead="locked"  # type: ignore[arg-type]
    ) == (None, None, None)
    assert min_hold_locked_vs_free_delta_lead_size(
        70.0, 30.0, delta_lead=True  # type: ignore[arg-type]
    ) == (None, None, None)

    g = build_min_hold_lock_glance(
        [
            {
                "symbol": "LOCK",
                "held_seconds": 600,
                "market_value": 70_000.0,
            },
            {
                "symbol": "FREE",
                "held_seconds": 100_000,
                "market_value": 30_000.0,
            },
        ],
        min_hold_hours=24,
        line_n=280,
    )
    assert g["locked_pct"] == 70.0
    assert g["free_pct"] == 30.0
    assert g["locked_share_severity"] == "hot"
    assert g["free_share_severity"] == "thin"
    assert g["locked_vs_free_lean"] == "locked vs free align · hot|thin"
    assert g["locked_vs_free_lean_warn"] is False
    assert g["locked_vs_free_delta"] == "Δ wide · +40pp"
    assert g["locked_vs_free_delta_pp"] == 40.0
    assert g["locked_vs_free_delta_severity"] == "wide"
    assert g["locked_vs_free_delta_warn"] is True
    assert g["locked_vs_free_lean_vs_delta"] == "lean vs Δ align · wide"
    assert g["locked_vs_free_lean_vs_delta_warn"] is True
    assert g["locked_vs_free_delta_lead"] == "locked"
    assert g["locked_vs_free_delta_lead_size"] == round(70.0 / 30.0, 2)
    assert g["locked_vs_free_delta_lead_size_louder_pct"] == 70.0
    assert g["locked_vs_free_delta_lead_size_quieter_pct"] == 30.0
    assert "€70,000 · hot · 70% locked" in g["line"]
    assert "€30,000 · thin · 30% free" in g["line"]
    # Align stays in fields only — €·% bits already speak hot|thin.
    assert "locked vs free align" not in g["line"]
    # Adverse align·hot|thin + wide Δ / lean-vs-Δ warn on the glance line;
    # ±pp alone hid which sleeve owns the spread → Δ lead · locked;
    # lead name alone hid 70÷30≈2.33× magnitude.
    assert "Δ wide · +40pp" in g["line"]
    assert "lean vs Δ align · wide" in g["line"]
    assert "Δ lead · locked" in g["line"]
    assert "Δ lead size · 2.33×" in g["line"]
    assert "Δ lead size sides · locked 70% · free 30%" in g["line"]
    assert g["tone"] == "warn"

    # Mid Δ (55/45) — lean spoke + Δ mid → lean vs Δ clash on the line;
    # Δ lead / lead size stay silent (needs align + spoken Δ).
    mid = build_min_hold_lock_glance(
        [
            {
                "symbol": "LOCK",
                "held_seconds": 600,
                "market_value": 55_000.0,
            },
            {
                "symbol": "FREE",
                "held_seconds": 100_000,
                "market_value": 45_000.0,
            },
        ],
        min_hold_hours=24,
        line_n=200,
    )
    assert mid["locked_share_severity"] == "hot"
    assert mid["free_share_severity"] == "thin"
    assert mid["locked_vs_free_lean"] == "locked vs free align · hot|thin"
    assert mid["locked_vs_free_delta"] == ""
    assert mid["locked_vs_free_delta_severity"] == ""
    assert mid["locked_vs_free_lean_vs_delta"] == (
        "lean vs Δ clash · lean · Δ mid"
    )
    assert mid["locked_vs_free_lean_vs_delta_warn"] is True
    assert mid["locked_vs_free_delta_lead"] == ""
    assert mid["locked_vs_free_delta_lead_size"] is None
    assert "lean vs Δ clash · lean · Δ mid" in mid["line"]
    assert "Δ lead ·" not in mid["line"]
    assert "Δ lead size" not in mid["line"]
    assert mid["tone"] == "warn"

    # 50/50: locked hot · free mid → one-side clash on the glance line.
    half = build_min_hold_lock_glance(
        [
            {
                "symbol": "LOCK",
                "held_seconds": 600,
                "market_value": 50_000.0,
            },
            {
                "symbol": "FREE",
                "held_seconds": 100_000,
                "market_value": 50_000.0,
            },
        ],
        min_hold_hours=24,
        line_n=160,
    )
    assert half["locked_share_severity"] == "hot"
    assert half["free_share_severity"] == ""
    assert half["locked_vs_free_lean"] == (
        "locked vs free clash · locked hot · free ok"
    )
    assert half["locked_vs_free_lean_warn"] is True
    assert half["locked_vs_free_delta"] == "Δ thin · 0pp"
    assert half["locked_vs_free_delta_pp"] == 0.0
    assert half["locked_vs_free_delta_severity"] == "thin"
    assert half["locked_vs_free_delta_warn"] is False
    assert half["locked_vs_free_lean_vs_delta"] == "lean vs Δ align · thin"
    assert half["locked_vs_free_lean_vs_delta_warn"] is False
    # 0pp Δ lead stays silent → lead size silent; calm thin stays field-only.
    assert half["locked_vs_free_delta_lead"] == ""
    assert half["locked_vs_free_delta_lead_size"] is None
    assert half["tone"] == "warn"
    assert "locked vs free clash · locked hot · free ok" in half["line"]
    # Thin Δ / calm lean-vs-Δ / calm lead size stay field-only.
    assert "Δ thin" not in half["line"]
    assert "lean vs Δ" not in half["line"]
    assert "Δ lead" not in half["line"]


def test_min_hold_of_open_pct_refuses_bool() -> None:
    """True→1% must not invent lock share of open book."""
    assert min_hold_of_open_pct(None, 100.0) is None
    assert min_hold_of_open_pct(50.0, None) is None
    assert min_hold_of_open_pct(50.0, 0.0) is None
    assert min_hold_of_open_pct(True, 100.0) is None
    assert min_hold_of_open_pct(50.0, True) is None
    assert min_hold_of_open_pct(25.0, 100.0) == 25.0


def test_min_hold_locked_eur_refuses_bool() -> None:
    """True→€1 must not invent locked capital; all-bool stays None."""
    assert min_hold_locked_eur(None) is None
    assert min_hold_locked_eur([]) is None
    assert (
        min_hold_locked_eur([{"market_value": True}, {"market_value": False}])
        is None
    )
    assert min_hold_locked_eur([{"market_value": 100.0}, {"market_value": True}]) == 100.0
    assert _min_hold_locked_eur_bit(None) == ""
    assert _min_hold_locked_eur_bit(1234.5) == "€1,234.50 locked"
    assert _min_hold_locked_eur_bit(1234.5, 40.0) == "€1,234.50 · 40% locked"
    assert _min_hold_free_eur_bit(None) == ""
    assert _min_hold_free_eur_bit(1234.5) == "€1,234.50 free"
    assert _min_hold_free_eur_bit(1234.5, 60.0) == "€1,234.50 · 60% free"

    g = build_min_hold_lock_glance(
        [
            {
                "symbol": "BOOL",
                "held_seconds": 600,
                "market_value": True,
            },
            {
                "symbol": "OK",
                "held_seconds": 1_200,
                "market_value": 9_999.0,
            },
            {
                "symbol": "FREEBOOL",
                "held_seconds": 100_000,
                "market_value": True,
            },
            {
                "symbol": "FREE",
                "held_seconds": 100_000,
                "market_value": 4_321.0,
            },
        ],
        min_hold_hours=24,
    )
    assert g["locked"] == 2
    assert g["locked_eur"] == 9_999.0
    assert g["free_eur"] == 4_321.0
    assert g["open_eur"] == 14_320.0
    assert g["locked_share_severity"] == "hot"
    assert g["free_share_severity"] == "thin"
    assert "€9,999 · hot · 69.8% locked" in g["line"]
    assert "€4,321 · thin · 30.2% free" in g["line"]
    assert "True" not in g["line"]


def test_min_hold_lock_glance_keeps_live_cents() -> None:
    """Deployed already keeps cents; Hold lock cannot round 39648.36 to €39,648."""
    assert _min_hold_locked_eur_bit(39_648.36, 100.0, "strong") == (
        "€39,648.36 · strong · 100% locked"
    )
    assert _min_hold_free_eur_bit(39_648.36, 100.0, "strong") == (
        "€39,648.36 · strong · 100% free"
    )
    assert _min_hold_ghost_sfx(1, 0.35, 100.0, "hot") == (
        " · 1 no entry · €0.35 · hot · 100%"
    )
    assert _min_hold_earliest_bit("BTC-USD", "10m", 8_450.50, 41.3) == (
        "earliest BTC-USD · €8,450.50 · 41.3% of lock · 10m"
    )
    live = build_min_hold_lock_glance(
        [
            {
                "symbol": "VWCE.DE",
                "held_seconds": 100_000,
                "market_value": 9_297.19,
            },
            {
                "symbol": "SXR8.DE",
                "held_seconds": 100_000,
                "market_value": 8_000.00,
            },
            {
                "symbol": "4GLD.DE",
                "held_seconds": 100_000,
                "market_value": 7_000.11,
            },
            {
                "symbol": "BTC-USD",
                "held_seconds": 100_000,
                "market_value": 6_936.62,
            },
            {
                "symbol": "ETH-USD",
                "held_seconds": 100_000,
                "market_value": 8_414.44,
            },
        ],
        min_hold_hours=24,
        line_n=160,
    )
    assert live["free_eur"] == 39_648.36
    assert "€39,648.36 · strong · 100% free" in live["line"]
    assert "€39,648 ·" not in live["line"]
    whole = build_min_hold_lock_glance(
        [
            {
                "symbol": "AAPL",
                "held_seconds": 100_000,
                "market_value": 62_000.0,
            }
        ],
        min_hold_hours=24,
    )
    assert "€62,000 · strong · 100% free" in whole["line"]


def test_min_hold_lock_glance_lock_plus_ghost() -> None:
    g = build_min_hold_lock_glance(
        [
            {"symbol": "AAPL", "held_seconds": 3_600},
            {"symbol": "GHOST"},
        ],
        min_hold_hours=24,
    )
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["ghost"] == 1
    assert g["locked"] == 1
    assert "1 no entry" in g["line"]


def test_min_hold_lock_glance_all_locked() -> None:
    g = build_min_hold_lock_glance(
        [{"symbol": "AAPL", "held_seconds": 600}],
        min_hold_hours=24,
    )
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["locked"] == 1
    assert g["earliest_symbol"] == "AAPL"
    assert g["expiring_soon"] is False


def test_min_hold_lock_glance_expiring_soon() -> None:
    """tradermonty #398 — warn before earliest lot unlocks."""
    # 24h hold; held 23h 50m → ~10m left
    g = build_min_hold_lock_glance(
        [{"symbol": "AAPL", "held_seconds": 24 * 3600 - 600}],
        min_hold_hours=24,
    )
    assert g["ready"] is True
    assert g["locked"] == 1
    assert g["expiring_soon"] is True
    assert g["tone"] == "expiring"
    assert "unlocks soon" in g["line"]


def test_apply_min_hold_lock_fields_locked() -> None:
    row = {"symbol": "AAPL", "held_seconds": 3600.0}
    out = apply_min_hold_lock_fields(row, 24 * 3600)
    assert out["past_min_hold"] is False
    assert out["min_hold_left_seconds"] == 23 * 3600
    assert out["min_hold_note"].startswith("unlock")


def test_apply_min_hold_lock_fields_past() -> None:
    row = {"symbol": "AAPL", "held_seconds": 100_000.0}
    out = apply_min_hold_lock_fields(row, 24 * 3600)
    assert out["past_min_hold"] is True
    assert out["min_hold_left_seconds"] == 0.0
    assert out["min_hold_note"] == "past min-hold"
    assert out["min_hold_left"] == ""


def test_apply_min_hold_lock_fields_missing_entry() -> None:
    row = {"symbol": "AAPL", "held_seconds": None}
    out = apply_min_hold_lock_fields(row, 24 * 3600)
    assert out["past_min_hold"] is False
    assert out["min_hold_note"] == "no entry"


def test_min_hold_refuses_bool_hours() -> None:
    """tradermonty #700/#655: True→1h must not invent unlock window."""
    g = build_min_hold_lock_glance(
        [{"symbol": "AAPL", "held_seconds": 3_600}],
        min_hold_hours=True,  # type: ignore[arg-type]
    )
    # Falls back to 0 → no lock window spoken as 0h (not invent 1h).
    assert g["min_hold_hours"] == 0.0
    row = apply_min_hold_lock_fields(
        {"symbol": "AAPL", "held_seconds": 3_600.0},
        True,  # type: ignore[arg-type]
    )
    # Bool lock seconds → 0 → past unlock (fail-open display; not invent 1s).
    assert row["past_min_hold"] is True
    assert row["min_hold_note"] == "past min-hold"


def test_cooldown_expiry_refuses_bool() -> None:
    """tradermonty #700/#655: True→1s left / True→1s warn must not invent soon."""
    assert _cooldown_expiring_soon(True, warn_seconds=900) is False  # type: ignore[arg-type]
    assert _cooldown_expiring_soon(100, warn_seconds=True) is False  # type: ignore[arg-type]
    assert _cooldown_expiring_soon(False, warn_seconds=900) is False  # type: ignore[arg-type]
    assert _cooldown_expiring_soon(600, warn_seconds=900) is True
    assert _fmt_cooldown_left(True) == "—"  # type: ignore[arg-type]
    assert _fmt_hold(True) == "—"  # type: ignore[arg-type]


def test_min_hold_lock_glance_refuses_bool_expiry_warn() -> None:
    """Bool expiry warn falls back to 15m default — not invent True→1s window."""
    # 24h hold; held 23h 50m → ~10m left (inside default 15m warn).
    g = build_min_hold_lock_glance(
        [{"symbol": "AAPL", "held_seconds": 24 * 3600 - 600}],
        min_hold_hours=24,
        expiry_warn_seconds=True,  # type: ignore[arg-type]
    )
    assert g["ready"] is True
    assert g["expiring_soon"] is True
    assert g["tone"] == "expiring"
    assert "unlocks soon" in g["line"]

    g2 = build_min_hold_lock_glance(
        [{"symbol": "AAPL", "held_seconds": 24 * 3600 - 600}],
        min_hold_hours=24,
        expiry_warn_seconds=False,  # type: ignore[arg-type]
    )
    assert g2["expiring_soon"] is True  # default 15m, not False→0 off


def test_clip_min_hold_lock_line_refuses_bool_ceiling() -> None:
    """True→1 must not invent line[:True]; False must not wipe via [:False]."""
    long = "x" * 120
    assert len(long) > MIN_HOLD_LOCK_LINE_CHARS
    default = _clip_min_hold_lock_line(long)
    assert len(default) == MIN_HOLD_LOCK_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: MIN_HOLD_LOCK_LINE_CHARS - 1] + "…"
    assert _clip_min_hold_lock_line(long, True) == default
    assert _clip_min_hold_lock_line(long, False) == default
    assert _clip_min_hold_lock_line(long, 0) == default
    assert _coerce_min_hold_lock_line_chars(True) == MIN_HOLD_LOCK_LINE_CHARS
    assert _coerce_min_hold_lock_line_chars(False) == MIN_HOLD_LOCK_LINE_CHARS
    thin = _clip_min_hold_lock_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12


def test_min_hold_lock_glance_refuses_bool_line_ceiling() -> None:
    """line_n=True must not invent a one-char strip; False must not wipe."""
    holdings = [
        {"symbol": "VERYLONGSYMBOLNAME", "held_seconds": 600},
        {"symbol": "ANOTHERLONGNAME", "held_seconds": 1_200},
        {"symbol": "GHOSTLOT"},
    ]
    g = build_min_hold_lock_glance(holdings, min_hold_hours=24)
    g_bool = build_min_hold_lock_glance(holdings, min_hold_hours=24, line_n=True)
    g_false = build_min_hold_lock_glance(holdings, min_hold_hours=24, line_n=False)
    assert g_bool["line"] == g["line"]
    assert g_false["line"] == g["line"]
    assert len(g["line"]) <= MIN_HOLD_LOCK_LINE_CHARS
    assert "min-hold lock" in g["line"]
    thin = build_min_hold_lock_glance(holdings, min_hold_hours=24, line_n=12)
    assert len(thin["line"]) == 12
    assert thin["line"].endswith("…")


NOW = datetime(2026, 12, 21, 16, 50, tzinfo=timezone.utc)


def _write_dec16_book(root) -> None:
    import json

    rows = [
        {
            "type": "BUY",
            "timestamp": "2026-11-30 14:34:21",
            "symbol": "VWCE.DE",
            "quantity": 54.57,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-10 16:29:46",
            "symbol": "4GLD.DE",
            "quantity": 60.5,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-10 02:19:20",
            "symbol": "ETH-USD",
            "quantity": 5.06,
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-16 15:04:54",
            "symbol": "ETH-USD",
            "quantity": 5.06,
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
            "type": "BUY",
            "timestamp": "2026-12-19 01:15:20",
            "symbol": "ETH-USD",
            "quantity": 4.39,
        },
    ]
    (root / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )


def test_scan_log_min_hold_uses_that_scan_clock_not_live_unlock(tmp_path) -> None:
    """A 16 Dec archive must not inherit today's all-past rotate/trim OK."""
    _write_dec16_book(tmp_path)
    live = build_min_hold_lock_glance(
        [
            {"symbol": "VWCE.DE", "held_seconds": 2_000_000},
            {"symbol": "4GLD.DE", "held_seconds": 900_000},
            {"symbol": "ETH-USD", "held_seconds": 200_000},
        ],
        min_hold_hours=24,
    )
    day = build_scan_log_min_hold_lock_glance(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
        min_hold_hours=24,
    )
    assert "rotate/trim OK" in str(live.get("line") or "")
    assert day["ready"] is True
    assert day["locked"] == 1
    assert "BTC-USD" in str(day.get("line") or "")
    assert "rotate/trim OK" not in str(day.get("line") or "")
    assert "ETH-USD" not in str(day.get("line") or "")


def test_scan_log_min_hold_keeps_live_glance_on_today(tmp_path) -> None:
    live = {
        "ready": True,
        "tone": "quiet",
        "line": "all 5 past min-hold (24h) · rotate/trim OK",
        "locked": 0,
        "timed": 5,
    }
    got = build_scan_log_min_hold_lock_glance(
        tmp_path,
        "2026-12-21",
        scan_time="2026-12-21T15:45:51Z",
        live_glance=live,
        now=NOW,
    )
    assert got["line"] == live["line"]
    assert got["tone"] == "quiet"


def test_scan_log_min_hold_missing_clock_does_not_invent_live_unlock(tmp_path) -> None:
    live = build_min_hold_lock_glance(
        [{"symbol": "VWCE.DE", "held_seconds": 2_000_000}],
        min_hold_hours=24,
    )
    got = build_scan_log_min_hold_lock_glance(
        tmp_path,
        "2026-12-16",
        scan_time=None,
        body="no generated stamp",
        live_glance=live,
        now=NOW,
    )
    assert got["ready"] is True
    assert "missing" in str(got.get("line") or "")
    assert "rotate/trim OK" not in str(got.get("line") or "")
    missing_day = build_scan_log_min_hold_lock_glance(
        tmp_path,
        True,
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
    )
    assert "missing" in str(missing_day.get("line") or "")
    assert "rotate/trim OK" not in str(missing_day.get("line") or "")


def test_min_hold_lock_share_tenths() -> None:
    """xang1234 sibling print: stored 66.7 cannot print whole 67%."""
    g = build_min_hold_lock_glance(
        [
            {
                "symbol": "LOCK",
                "held_seconds": 600,
                "market_value": 20_000.0,
            },
            {
                "symbol": "FREE",
                "held_seconds": 100_000,
                "market_value": 10_000.0,
            },
        ],
        min_hold_hours=24,
        line_n=160,
    )
    assert g["locked_pct"] == 100.0 * 20_000.0 / 30_000.0
    assert g["free_pct"] == 100.0 * 10_000.0 / 30_000.0
    assert "€20,000 · hot · 66.7% locked" in g["line"]
    assert "€10,000 · thin · 33.3% free" in g["line"]
    assert "67% locked" not in g["line"]
    tiny = build_min_hold_lock_glance(
        [
            {
                "symbol": "TINY",
                "held_seconds": 600,
                "market_value": 4.0,
            },
            {
                "symbol": "FREE",
                "held_seconds": 100_000,
                "market_value": 9_996.0,
            },
        ],
        min_hold_hours=24,
        line_n=160,
    )
    assert tiny["locked_pct"] == 0.04
    assert "0% locked" not in tiny["line"]
    assert "0.04% locked" in tiny["line"]
