"""OpenBB /health honesty lines for host ops + morning briefing (stdlib).

Covers ledger FAIL, thin trades/holdings (+ skipped vs usable lean +
share Δ / lean vs Δ / Δ lead / Δ lead size) / shards, LLM, Debate
(+ unavailable lean / share Δ / lean vs Δ / Δ lead / Δ lead size),
realized (+ unreadable lean / share Δ / lean vs Δ / Δ lead / Δ lead
size), Book live RR thin. Used by healthcheck, watchdog, Connections,
desk smoke, morning briefing, overnight keep-alive.
"""

from __future__ import annotations

from stock_checker.openbb_health_honesty import (
    append_debate_honesty_cascade,
    append_realized_honesty_cascade,
    debate_honesty_cascade_parts,
    format_openbb_health_honesty,
    realized_honesty_cascade_parts,
)


def test_quiet_ok_health_stays_silent() -> None:
    assert format_openbb_health_honesty(
        {
            "ok": True,
            "ledger_status": "ok",
            "trades_status": "ok",
            "holdings_status": "ok",
            "thin_shards": "",
            "thin_shards_warn": False,
            "ai_mode": "validate",
            "llm_unreachable": "",
            "debate": "2 BUY · 1 HOLD",
            "debate_unavailable": 0,
            "realized_status": "ok",
            "realized": "",
        }
    ) == []


def test_damaged_ledger_fails() -> None:
    lines = format_openbb_health_honesty({"ledger_status": "damaged"})
    assert lines == [("FAIL", "openbb ledger_status=damaged")]


def test_missing_trades_warns() -> None:
    lines = format_openbb_health_honesty(
        {"ledger_status": "ok", "trades_status": "missing"}
    )
    assert lines == [("WARN", "openbb trades_status=missing")]


def test_thin_trades_warns() -> None:
    lines = format_openbb_health_honesty(
        {"ledger_status": "ok", "trades_status": "thin"}
    )
    assert lines == [("WARN", "openbb trades_status=thin")]


def test_thin_holdings_warns_with_skipped_sides() -> None:
    lines = format_openbb_health_honesty(
        {
            "ledger_status": "ok",
            "holdings_status": "thin",
            "holdings_skipped": 3,
            "holdings_skipped_share_severity": "hot",
            "holdings_skipped_share_pct": 75.0,
            "holdings_usable": 1,
            "holdings_usable_share_severity": "thin",
            "holdings_usable_share_pct": 25.0,
            "holdings_skipped_vs_usable_lean": (
                "skipped vs usable align · hot|thin"
            ),
            "holdings_skipped_vs_usable_delta_pp": 50,
            "holdings_skipped_vs_usable_delta_severity": "wide",
            "holdings_skipped_vs_usable_lean_vs_delta": "align · wide",
            "holdings_skipped_vs_usable_delta_lead": "skipped",
            "holdings_skipped_vs_usable_delta_lead_size": 3.0,
            "holdings_skipped_vs_usable_delta_lead_size_louder_pct": 75.0,
            "holdings_skipped_vs_usable_delta_lead_size_quieter_pct": 25.0,
        }
    )
    assert len(lines) == 1
    assert lines[0][0] == "WARN"
    assert "holdings_status=thin" in lines[0][1]
    assert "3 skipped" in lines[0][1]
    assert "hot · 75%" in lines[0][1]
    assert "vs 1 usable · thin · 25%" in lines[0][1]
    assert "skipped vs usable align · hot|thin" in lines[0][1]
    assert "Δ wide · +50pp" in lines[0][1]
    assert "lean vs Δ align · wide" in lines[0][1]
    assert "Δ lead · skipped" in lines[0][1]
    assert "Δ lead size · 3×" in lines[0][1]
    assert "sides skipped 75%" in lines[0][1]
    assert "usable 25%" in lines[0][1]


def test_thin_holdings_skipped_share_keeps_tenth() -> None:
    """2/3 skipped cannot print whole 67% on the health honesty clip."""
    lines = format_openbb_health_honesty(
        {
            "ledger_status": "ok",
            "holdings_status": "thin",
            "holdings_skipped": 2,
            "holdings_skipped_share_severity": "hot",
            "holdings_skipped_share_pct": 66.7,
            "holdings_usable": 1,
            "holdings_usable_share_severity": "thin",
            "holdings_usable_share_pct": 33.3,
            "holdings_skipped_vs_usable_lean": (
                "skipped vs usable align · hot|thin"
            ),
            "holdings_skipped_vs_usable_delta_pp": 33.4,
            "holdings_skipped_vs_usable_delta_severity": "wide",
            "holdings_skipped_vs_usable_lean_vs_delta": "align · wide",
            "holdings_skipped_vs_usable_delta_lead": "skipped",
            "holdings_skipped_vs_usable_delta_lead_size": 2.0,
            "holdings_skipped_vs_usable_delta_lead_size_louder_pct": 66.7,
            "holdings_skipped_vs_usable_delta_lead_size_quieter_pct": 33.3,
        }
    )
    assert len(lines) == 1
    assert "hot · 66.7%" in lines[0][1]
    assert "vs 1 usable · thin · 33.3%" in lines[0][1]
    assert "Δ wide · +33.4pp" in lines[0][1]
    assert "sides skipped 66.7%" in lines[0][1]
    assert "usable 33.3%" in lines[0][1]
    assert "67%" not in lines[0][1]


def test_thin_holdings_vs_usable_lean_clash() -> None:
    lines = format_openbb_health_honesty(
        {
            "holdings_status": "thin",
            "holdings_skipped": 1,
            "holdings_skipped_share_severity": "hot",
            "holdings_skipped_share_pct": 50.0,
            "holdings_usable": 1,
            "holdings_usable_share_pct": 50.0,
            "holdings_skipped_vs_usable_lean": (
                "skipped vs usable clash · skipped hot · usable ok"
            ),
            "holdings_skipped_vs_usable_delta_pp": 0,
            "holdings_skipped_vs_usable_delta_severity": "thin",
            "holdings_skipped_vs_usable_lean_vs_delta": "align · thin",
        }
    )
    assert len(lines) == 1
    assert "clash · skipped hot · usable ok" in lines[0][1]
    assert "Δ thin · 0pp" in lines[0][1]
    assert "lean vs Δ align · thin" in lines[0][1]


def test_thin_holdings_vs_usable_delta_mid_clash() -> None:
    lines = format_openbb_health_honesty(
        {
            "holdings_status": "thin",
            "holdings_skipped": 1,
            "holdings_skipped_share_severity": "hot",
            "holdings_skipped_share_pct": 55.0,
            "holdings_usable": 1,
            "holdings_usable_share_pct": 45.0,
            "holdings_skipped_vs_usable_lean": (
                "skipped vs usable align · hot|thin"
            ),
            "holdings_skipped_vs_usable_delta_pp": 10,
            "holdings_skipped_vs_usable_delta_severity": "",
            "holdings_skipped_vs_usable_lean_vs_delta": (
                "clash · lean · Δ mid"
            ),
            # Mid clash must not invent Δ lead even if stamped.
            "holdings_skipped_vs_usable_delta_lead": "skipped",
        }
    )
    assert len(lines) == 1
    assert "Δ wide" not in lines[0][1]
    assert "Δ thin" not in lines[0][1]
    assert "lean vs Δ clash · lean · Δ mid" in lines[0][1]
    assert "Δ lead" not in lines[0][1]


def test_thin_holdings_vs_usable_delta_lead_usable() -> None:
    lines = format_openbb_health_honesty(
        {
            "holdings_status": "thin",
            "holdings_skipped": 1,
            "holdings_skipped_share_severity": "quiet",
            "holdings_skipped_share_pct": 25.0,
            "holdings_usable": 3,
            "holdings_usable_share_severity": "strong",
            "holdings_usable_share_pct": 75.0,
            "holdings_skipped_vs_usable_lean": (
                "skipped vs usable align · quiet|strong"
            ),
            "holdings_skipped_vs_usable_delta_pp": -50,
            "holdings_skipped_vs_usable_delta_severity": "wide",
            "holdings_skipped_vs_usable_lean_vs_delta": "align · wide",
            "holdings_skipped_vs_usable_delta_lead": "usable",
            "holdings_skipped_vs_usable_delta_lead_size": 3.0,
            "holdings_skipped_vs_usable_delta_lead_size_louder_pct": 75.0,
            "holdings_skipped_vs_usable_delta_lead_size_quieter_pct": 25.0,
        }
    )
    assert len(lines) == 1
    assert "Δ wide · -50pp" in lines[0][1]
    assert "Δ lead · usable" in lines[0][1]
    assert "Δ lead size · 3×" in lines[0][1]
    assert "sides usable 75%" in lines[0][1]


def test_bool_holdings_delta_lead_refused() -> None:
    lines = format_openbb_health_honesty(
        {
            "holdings_status": "thin",
            "holdings_skipped": 3,
            "holdings_skipped_share_severity": "hot",
            "holdings_skipped_share_pct": 75.0,
            "holdings_usable": 1,
            "holdings_usable_share_severity": "thin",
            "holdings_usable_share_pct": 25.0,
            "holdings_skipped_vs_usable_lean": (
                "skipped vs usable align · hot|thin"
            ),
            "holdings_skipped_vs_usable_delta_pp": 50,
            "holdings_skipped_vs_usable_delta_severity": "wide",
            "holdings_skipped_vs_usable_lean_vs_delta": "align · wide",
            "holdings_skipped_vs_usable_delta_lead": True,
            "holdings_skipped_vs_usable_delta_lead_size": 3.0,
        }
    )
    assert len(lines) == 1
    assert "Δ wide · +50pp" in lines[0][1]
    assert "lean vs Δ align · wide" in lines[0][1]
    assert "Δ lead" not in lines[0][1]
    assert "Δ lead size" not in lines[0][1]


def test_bool_holdings_delta_lead_size_refused() -> None:
    lines = format_openbb_health_honesty(
        {
            "holdings_status": "thin",
            "holdings_skipped": 3,
            "holdings_skipped_share_severity": "hot",
            "holdings_skipped_share_pct": 75.0,
            "holdings_usable": 1,
            "holdings_usable_share_severity": "thin",
            "holdings_usable_share_pct": 25.0,
            "holdings_skipped_vs_usable_lean": (
                "skipped vs usable align · hot|thin"
            ),
            "holdings_skipped_vs_usable_delta_pp": 50,
            "holdings_skipped_vs_usable_delta_severity": "wide",
            "holdings_skipped_vs_usable_lean_vs_delta": "align · wide",
            "holdings_skipped_vs_usable_delta_lead": "skipped",
            "holdings_skipped_vs_usable_delta_lead_size": True,
            "holdings_skipped_vs_usable_delta_lead_size_louder_pct": 75.0,
            "holdings_skipped_vs_usable_delta_lead_size_quieter_pct": 25.0,
        }
    )
    assert len(lines) == 1
    assert "Δ lead · skipped" in lines[0][1]
    assert "Δ lead size" not in lines[0][1]
    assert "sides skipped 75%" in lines[0][1]


def test_bool_holdings_delta_refused() -> None:
    lines = format_openbb_health_honesty(
        {
            "holdings_status": "thin",
            "holdings_skipped": 2,
            "holdings_skipped_share_pct": 100.0,
            "holdings_usable": 0,
            "holdings_usable_share_severity": "thin",
            "holdings_usable_share_pct": 0.0,
            "holdings_skipped_vs_usable_lean": (
                "skipped vs usable align · hot|thin"
            ),
            "holdings_skipped_vs_usable_delta_pp": True,
            "holdings_skipped_vs_usable_delta_severity": True,
            "holdings_skipped_vs_usable_lean_vs_delta": True,
            "holdings_skipped_vs_usable_lean_vs_delta_warn": True,
        }
    )
    assert len(lines) == 1
    assert "Δ " not in lines[0][1]
    assert "lean vs Δ" not in lines[0][1]


def test_bool_holdings_lean_refused() -> None:
    lines = format_openbb_health_honesty(
        {
            "holdings_status": "thin",
            "holdings_skipped": 2,
            "holdings_skipped_share_pct": 100.0,
            "holdings_usable": 0,
            "holdings_usable_share_severity": "thin",
            "holdings_usable_share_pct": 0.0,
            "holdings_skipped_vs_usable_lean": True,
            "holdings_skipped_vs_usable_lean_warn": True,
            "holdings_skipped_vs_usable_delta_pp": 100,
            "holdings_skipped_vs_usable_delta_severity": "wide",
            "holdings_skipped_vs_usable_lean_vs_delta": "align · wide",
        }
    )
    assert len(lines) == 1
    assert "vs 0 usable · thin · 0%" in lines[0][1]
    assert "skipped vs usable" not in lines[0][1]
    assert "Δ wide" not in lines[0][1]


def test_thin_holdings_vs_usable_all_skipped() -> None:
    lines = format_openbb_health_honesty(
        {
            "holdings_status": "thin",
            "holdings_skipped": 2,
            "holdings_skipped_share_severity": "hot",
            "holdings_skipped_share_pct": 100.0,
            "holdings_usable": 0,
            "holdings_usable_share_severity": "thin",
            "holdings_usable_share_pct": 0.0,
        }
    )
    assert len(lines) == 1
    assert "vs 0 usable · thin · 0%" in lines[0][1]


def test_bool_holdings_usable_refused() -> None:
    lines = format_openbb_health_honesty(
        {
            "holdings_status": "thin",
            "holdings_skipped": 2,
            "holdings_skipped_share_pct": 100.0,
            "holdings_usable": True,
            "holdings_usable_share_pct": 0.0,
            "holdings_usable_share_severity": "thin",
        }
    )
    assert len(lines) == 1
    assert "vs 0 usable · thin · 0%" in lines[0][1]
    assert "vs 1 usable" not in lines[0][1]


def test_bool_holdings_skipped_refused() -> None:
    assert (
        format_openbb_health_honesty(
            {"holdings_status": "ok", "holdings_skipped": True}
        )
        == []
    )
    lines = format_openbb_health_honesty(
        {"holdings_status": "thin", "holdings_skipped": True}
    )
    assert lines == [("WARN", "openbb holdings_status=thin")]


def test_thin_shards_warn_speaks_mood() -> None:
    lines = format_openbb_health_honesty(
        {
            "thin_shards": "thin shards align · both thin · hot · 2/2",
            "thin_shards_warn": True,
            "thin_shards_vs_ok_lean": "thin vs ok align · hot|thin",
            "thin_shards_vs_ok_delta_pp": 100,
            "thin_shards_vs_ok_delta_severity": "wide",
            "thin_shards_vs_ok_lean_vs_delta": "align · wide",
            "thin_shards_vs_ok_delta_lead": "thin",
        }
    )
    assert len(lines) == 1
    assert lines[0][0] == "WARN"
    assert "both thin" in lines[0][1]
    assert "thin vs ok align · hot|thin" in lines[0][1]
    assert "Δ wide · +100pp" in lines[0][1]
    assert "lean vs Δ align · wide" in lines[0][1]
    assert "Δ lead · thin" in lines[0][1]
    assert (
        format_openbb_health_honesty(
            {
                "thin_shards": "thin shards align · both thin",
                "thin_shards_warn": 1,
            }
        )
        == []
    )


def test_thin_shards_mood_already_has_cascade_no_dup() -> None:
    mood = (
        "thin shards clash · trades thin · holdings ok · hot · 1/2"
        " · vs 1 ok · strong · 50% · thin vs ok clash · thin hot · ok strong"
        " · Δ wide · +50pp · lean vs Δ align · wide · Δ lead · thin"
    )
    lines = format_openbb_health_honesty(
        {
            "thin_shards": mood,
            "thin_shards_warn": True,
            "thin_shards_vs_ok_lean": "thin vs ok clash · thin hot · ok strong",
            "thin_shards_vs_ok_delta_pp": 50,
            "thin_shards_vs_ok_delta_severity": "wide",
            "thin_shards_vs_ok_lean_vs_delta": "align · wide",
            "thin_shards_vs_ok_delta_lead": "thin",
        }
    )
    assert len(lines) == 1
    assert lines[0][1].count("Δ lead · thin") == 1
    assert lines[0][1].count("Δ wide · +50pp") == 1


def test_thin_shards_mid_clash_no_lead() -> None:
    lines = format_openbb_health_honesty(
        {
            "thin_shards": "thin shards clash · trades thin · holdings ok",
            "thin_shards_warn": True,
            "thin_shards_vs_ok_lean": "thin vs ok clash · thin hot · ok ok",
            "thin_shards_vs_ok_delta_pp": 10,
            "thin_shards_vs_ok_delta_severity": "",
            "thin_shards_vs_ok_lean_vs_delta": "clash · lean · Δ mid",
            "thin_shards_vs_ok_delta_lead": "thin",
        }
    )
    assert len(lines) == 1
    assert "lean vs Δ clash · lean · Δ mid" in lines[0][1]
    assert "Δ lead ·" not in lines[0][1]


def test_bool_thin_shards_lean_refused() -> None:
    lines = format_openbb_health_honesty(
        {
            "thin_shards": "thin shards align · both thin",
            "thin_shards_warn": True,
            "thin_shards_vs_ok_lean": True,
            "thin_shards_vs_ok_delta_pp": 100,
            "thin_shards_vs_ok_delta_severity": "wide",
            "thin_shards_vs_ok_lean_vs_delta": "align · wide",
            "thin_shards_vs_ok_delta_lead": "thin",
        }
    )
    assert len(lines) == 1
    assert "Δ lead ·" not in lines[0][1]
    assert "Δ wide" not in lines[0][1]


def test_bool_thin_shards_delta_lead_refused() -> None:
    lines = format_openbb_health_honesty(
        {
            "thin_shards": "thin shards align · both thin",
            "thin_shards_warn": True,
            "thin_shards_vs_ok_lean": "thin vs ok align · hot|thin",
            "thin_shards_vs_ok_delta_pp": 100,
            "thin_shards_vs_ok_delta_severity": "wide",
            "thin_shards_vs_ok_lean_vs_delta": "align · wide",
            "thin_shards_vs_ok_delta_lead": True,
        }
    )
    assert len(lines) == 1
    assert "thin vs ok align · hot|thin" in lines[0][1]
    assert "Δ wide · +100pp" in lines[0][1]
    assert "Δ lead ·" not in lines[0][1]


def test_thin_shards_delta_lead_ok() -> None:
    lines = format_openbb_health_honesty(
        {
            "thin_shards": "thin shards clash · trades ok · holdings thin",
            "thin_shards_warn": True,
            "thin_shards_vs_ok_lean": "thin vs ok align · quiet|strong",
            "thin_shards_vs_ok_delta_pp": -50,
            "thin_shards_vs_ok_delta_severity": "wide",
            "thin_shards_vs_ok_lean_vs_delta": "align · wide",
            "thin_shards_vs_ok_delta_lead": "ok",
        }
    )
    assert len(lines) == 1
    assert "Δ lead · ok" in lines[0][1]


def test_llm_unreachable_warns_unless_ai_off() -> None:
    warn = format_openbb_health_honesty(
        {
            "ai_mode": "validate",
            "llm_unreachable": "connect",
            "llm_unreachable_freshness": "stale",
        }
    )
    assert warn == [
        ("WARN", "openbb AI unreachable · connect · stale")
    ]
    quiet = format_openbb_health_honesty(
        {
            "ai_mode": "off",
            "llm_unreachable": "connect",
            "llm_unreachable_freshness": "stale",
        }
    )
    assert quiet == []


def test_last_timeout_warns_without_calling_path_unreachable() -> None:
    warn = format_openbb_health_honesty(
        {
            "ai_mode": "validate",
            "llm_unreachable": "",
            "llm_last_timeout": "timeout",
            "llm_last_timeout_freshness": "fresh",
        }
    )
    assert warn == [("WARN", "openbb AI last timeout · fresh")]
    quiet = format_openbb_health_honesty(
        {
            "ai_mode": "off",
            "llm_last_timeout": "timeout",
            "llm_last_timeout_freshness": "fresh",
        }
    )
    assert quiet == []


def test_debate_unavailable_warns_with_named_sides() -> None:
    lines = format_openbb_health_honesty(
        {
            "debate": "3 unavailable · hot · 75%",
            "debate_unavailable": 3,
            "debate_unavailable_vs_contentful_lean": (
                "unavailable vs contentful align · hot|thin"
            ),
            "debate_unavailable_vs_contentful_delta_pp": 50,
            "debate_unavailable_vs_contentful_delta_severity": "wide",
            "debate_unavailable_vs_contentful_lean_vs_delta": "align · wide",
            "debate_unavailable_vs_contentful_delta_lead": "unavailable",
            "debate_unavailable_vs_contentful_delta_lead_size": 3.0,
            "debate_unavailable_vs_contentful_delta_lead_louder_pct": 75.0,
            "debate_unavailable_vs_contentful_delta_lead_quieter_pct": 25.0,
            "debate_unavailable_vs_contentful_delta_lead_size_sides": (
                "unavail 75% · content 25%"
            ),
        }
    )
    assert len(lines) == 1
    assert lines[0][0] == "WARN"
    assert "unavailable" in lines[0][1]
    assert "unavailable vs contentful align · hot|thin" in lines[0][1]
    assert "Δ wide · +50pp" in lines[0][1]
    assert "lean vs Δ align · wide" in lines[0][1]
    assert "Δ lead · unavailable" in lines[0][1]
    assert "Δ lead size · 3×" in lines[0][1]
    assert "unavail 75% · content 25%" in lines[0][1]


def test_debate_unavailable_clipped_glance_speaks_lean_delta() -> None:
    """Clipped glance alone cannot hide lean / share Δ / lean vs Δ."""
    lines = format_openbb_health_honesty(
        {
            "debate": "3 unavailable · hot · 75%",
            "debate_unavailable": 3,
            "debate_unavailable_vs_contentful_lean": (
                "unavailable vs contentful clash · unavailable hot · contentful strong"
            ),
            "debate_unavailable_vs_contentful_delta_pp": 50,
            "debate_unavailable_vs_contentful_delta_severity": "wide",
            "debate_unavailable_vs_contentful_lean_vs_delta": "align · wide",
            "debate_unavailable_vs_contentful_delta_lead": "unavailable",
            "debate_unavailable_vs_contentful_delta_lead_size": 3.0,
            "debate_unavailable_vs_contentful_delta_lead_quieter_pct": 25.0,
        }
    )
    assert len(lines) == 1
    assert "unavailable vs contentful clash" in lines[0][1]
    assert "Δ wide · +50pp" in lines[0][1]
    assert "lean vs Δ align · wide" in lines[0][1]
    assert "Δ lead · unavailable" in lines[0][1]


def test_append_realized_honesty_cascade_for_widgets() -> None:
    """Shared helper: clipped realized glances get the desk suffix phrases."""
    h = {
        "realized_unreadable_vs_readable_lean": (
            "unreadable vs readable align · hot|thin"
        ),
        "realized_unreadable_vs_readable_delta_pp": 50,
        "realized_unreadable_vs_readable_delta_severity": "wide",
        "realized_unreadable_vs_readable_lean_vs_delta": "align · wide",
        "realized_unreadable_vs_readable_delta_lead": "unreadable",
        "realized_unreadable_vs_readable_delta_lead_size": 3.0,
        "realized_unreadable_vs_readable_delta_lead_size_quieter_pct": 25.0,
        "realized_unreadable_vs_readable_delta_lead_size_sides": (
            "unreadable 75% · readable 25%"
        ),
    }
    bit = append_realized_honesty_cascade(
        "realized · thin · 3 unreadable · hot · 75%", h
    )
    assert "unreadable vs readable align · hot|thin" in bit
    assert "Δ wide · +50pp" in bit
    assert "lean vs Δ align · wide" in bit
    assert "Δ lead · unreadable" in bit
    assert "Δ lead size · 3×" in bit
    assert "Δ lead size sides · unreadable 75% · readable 25%" in bit
    assert bit.count("Δ lead · unreadable") == 1
    full = append_realized_honesty_cascade(bit, h)
    assert full.count("Δ lead size sides · unreadable 75%") == 1
    assert append_realized_honesty_cascade("", h) == ""
    assert realized_honesty_cascade_parts({}) == []
    assert realized_honesty_cascade_parts(
        {"realized_unreadable_vs_readable_delta_lead_size_sides": True}
    ) == []


def test_append_debate_honesty_cascade_for_widgets() -> None:
    """Shared helper: clipped Debate: widgets get the same cascade as host ops."""
    h = {
        "debate_unavailable_vs_contentful_lean": (
            "unavailable vs contentful align · hot|thin"
        ),
        "debate_unavailable_vs_contentful_delta_pp": 50,
        "debate_unavailable_vs_contentful_delta_severity": "wide",
        "debate_unavailable_vs_contentful_lean_vs_delta": "align · wide",
        "debate_unavailable_vs_contentful_delta_lead": "unavailable",
        "debate_unavailable_vs_contentful_delta_lead_size": 3.0,
        "debate_unavailable_vs_contentful_delta_lead_quieter_pct": 25.0,
        "debate_unavailable_vs_contentful_delta_lead_size_sides": (
            "unavail 75% · content 25%"
        ),
    }
    bit = append_debate_honesty_cascade("3 unavailable · hot · 75%", h)
    assert "unavailable vs contentful align · hot|thin" in bit
    assert "Δ wide · +50pp" in bit
    assert "lean vs Δ align · wide" in bit
    assert "Δ lead · unavailable" in bit
    assert "Δ lead size · 3×" in bit
    assert "unavail 75% · content 25%" in bit
    # No-dup when glance already embeds cascade.
    full = append_debate_honesty_cascade(bit, h)
    assert full.count("Δ lead · unavailable") == 1
    assert append_debate_honesty_cascade("", h) == ""
    assert "Δ lead size · 3×" in debate_honesty_cascade_parts(h)
    assert debate_honesty_cascade_parts({}) == []
    assert (
        debate_honesty_cascade_parts(
            {"debate_unavailable_vs_contentful_delta_lead_size_sides": True}
        )
        == []
    )


def test_bool_debate_lean_refused() -> None:
    lines = format_openbb_health_honesty(
        {
            "debate": "3 unavailable · hot · 75%",
            "debate_unavailable": 3,
            "debate_unavailable_vs_contentful_lean": True,
            "debate_unavailable_vs_contentful_delta_pp": 50,
            "debate_unavailable_vs_contentful_delta_severity": "wide",
            "debate_unavailable_vs_contentful_lean_vs_delta": "align · wide",
            "debate_unavailable_vs_contentful_delta_lead": "unavailable",
            "debate_unavailable_vs_contentful_delta_lead_size": 3.0,
            "debate_unavailable_vs_contentful_delta_lead_quieter_pct": 25.0,
        }
    )
    assert len(lines) == 1
    # Bool lean invent refused → no structured Δ; legacy lean_vs_delta
    # still unlocks Δ lead (pre-cascade bodies).
    assert "Δ wide" not in lines[0][1]
    assert "Δ lead · unavailable" in lines[0][1]


def test_debate_unavailable_glance_already_has_cascade_no_dup() -> None:
    glance = (
        "3 unavailable · hot · 75% · vs 1 contentful · thin · 25%"
        " · unavailable vs contentful align · hot|thin"
        " · Δ wide · +50pp · lean vs Δ align · wide · Δ lead · unavailable"
    )
    lines = format_openbb_health_honesty(
        {
            "debate": glance,
            "debate_unavailable": 3,
            "debate_unavailable_vs_contentful_lean": (
                "unavailable vs contentful align · hot|thin"
            ),
            "debate_unavailable_vs_contentful_delta_pp": 50,
            "debate_unavailable_vs_contentful_delta_severity": "wide",
            "debate_unavailable_vs_contentful_lean_vs_delta": "align · wide",
            "debate_unavailable_vs_contentful_delta_lead": "unavailable",
            "debate_unavailable_vs_contentful_delta_lead_size": 3.0,
            "debate_unavailable_vs_contentful_delta_lead_quieter_pct": 25.0,
        }
    )
    assert len(lines) == 1
    assert lines[0][1].count("Δ lead · unavailable") == 1
    assert lines[0][1].count("Δ wide · +50pp") == 1
    assert lines[0][1].count("unavailable vs contentful align · hot|thin") == 1


def test_debate_unavailable_delta_lead_contentful() -> None:
    lines = format_openbb_health_honesty(
        {
            "debate": "1 unavailable · quiet · 25%",
            "debate_unavailable": 1,
            "debate_unavailable_vs_contentful_lean_vs_delta": "align · wide",
            "debate_unavailable_vs_contentful_delta_lead": "contentful",
            "debate_unavailable_vs_contentful_delta_lead_size": 3.0,
            "debate_unavailable_vs_contentful_delta_lead_quieter_pct": 25.0,
            "debate_unavailable_vs_contentful_delta_lead_size_sides": (
                "content 75% · unavail 25%"
            ),
        }
    )
    assert len(lines) == 1
    assert "Δ lead · contentful" in lines[0][1]
    assert "Δ lead size · 3×" in lines[0][1]
    assert "content 75% · unavail 25%" in lines[0][1]


def test_debate_unavailable_mid_clash_no_lead() -> None:
    lines = format_openbb_health_honesty(
        {
            "debate": "2 unavailable · 50%",
            "debate_unavailable": 2,
            "debate_unavailable_vs_contentful_lean": (
                "unavailable vs contentful clash · unavailable hot · contentful ok"
            ),
            "debate_unavailable_vs_contentful_delta_pp": 10,
            "debate_unavailable_vs_contentful_delta_severity": "",
            "debate_unavailable_vs_contentful_lean_vs_delta": (
                "clash · lean · Δ mid"
            ),
            "debate_unavailable_vs_contentful_delta_lead": "unavailable",
            "debate_unavailable_vs_contentful_delta_lead_size": 1.0,
            "debate_unavailable_vs_contentful_delta_lead_size_sides": (
                "unavail 50% · content 50%"
            ),
        }
    )
    assert len(lines) == 1
    assert "unavailable vs contentful clash" in lines[0][1]
    assert "lean vs Δ clash · lean · Δ mid" in lines[0][1]
    assert "Δ lead" not in lines[0][1]
    assert "Δ lead size" not in lines[0][1]
    assert "unavail 50% · content 50%" in lines[0][1]


def test_bool_debate_delta_lead_refused() -> None:
    lines = format_openbb_health_honesty(
        {
            "debate": "3 unavailable · hot · 75%",
            "debate_unavailable": 3,
            "debate_unavailable_vs_contentful_lean_vs_delta": "align · wide",
            "debate_unavailable_vs_contentful_delta_lead": True,
            "debate_unavailable_vs_contentful_delta_lead_size": 3.0,
            "debate_unavailable_vs_contentful_delta_lead_size_sides": (
                "unavail 75% · content 25%"
            ),
        }
    )
    assert len(lines) == 1
    assert "Δ lead" not in lines[0][1]
    assert "Δ lead size" not in lines[0][1]
    assert "unavail 75% · content 25%" in lines[0][1]


def test_bool_debate_delta_lead_size_refused() -> None:
    lines = format_openbb_health_honesty(
        {
            "debate": "3 unavailable · hot · 75%",
            "debate_unavailable": 3,
            "debate_unavailable_vs_contentful_lean_vs_delta": "align · wide",
            "debate_unavailable_vs_contentful_delta_lead": "unavailable",
            "debate_unavailable_vs_contentful_delta_lead_size": True,
            "debate_unavailable_vs_contentful_delta_lead_quieter_pct": 25.0,
            "debate_unavailable_vs_contentful_delta_lead_size_sides": (
                "unavail 75% · content 25%"
            ),
        }
    )
    assert len(lines) == 1
    assert "Δ lead · unavailable" in lines[0][1]
    assert "Δ lead size" not in lines[0][1]
    assert "unavail 75% · content 25%" in lines[0][1]


def test_realized_thin_warns_with_named_sides() -> None:
    lines = format_openbb_health_honesty(
        {
            "realized_status": "thin",
            "realized": "realized · thin · 3 unreadable · hot · 75%",
            "realized_unreadable_vs_readable_lean": (
                "unreadable vs readable align · hot|thin"
            ),
            "realized_unreadable_vs_readable_delta_pp": 50,
            "realized_unreadable_vs_readable_delta_severity": "wide",
            "realized_unreadable_vs_readable_lean_vs_delta": "align · wide",
            "realized_unreadable_vs_readable_delta_lead": "unreadable",
            "realized_unreadable_vs_readable_delta_lead_size": 3.0,
            "realized_unreadable_vs_readable_delta_lead_size_quieter_pct": 25.0,
            "realized_unreadable_vs_readable_delta_lead_size_sides": (
                "unreadable 75% · readable 25%"
            ),
        }
    )
    assert len(lines) == 1
    assert lines[0][0] == "WARN"
    assert "thin · 3 unreadable" in lines[0][1]
    assert "unreadable vs readable align · hot|thin" in lines[0][1]
    assert "Δ wide · +50pp" in lines[0][1]
    assert "lean vs Δ align · wide" in lines[0][1]
    assert "Δ lead · unreadable" in lines[0][1]
    assert "Δ lead size · 3×" in lines[0][1]
    assert "unreadable 75% · readable 25%" in lines[0][1]


def test_realized_thin_clipped_glance_speaks_lean_delta() -> None:
    """Glance alone cannot hide lean / share Δ / lean vs Δ."""
    lines = format_openbb_health_honesty(
        {
            "realized_status": "thin",
            "realized": "realized · thin · 3 unreadable · hot · 75%",
            "realized_unreadable_vs_readable_lean": (
                "unreadable vs readable clash · unreadable hot · readable strong"
            ),
            "realized_unreadable_vs_readable_delta_pp": 50,
            "realized_unreadable_vs_readable_delta_severity": "wide",
            "realized_unreadable_vs_readable_lean_vs_delta": "align · wide",
            "realized_unreadable_vs_readable_delta_lead": "unreadable",
            "realized_unreadable_vs_readable_delta_lead_size": 3.0,
            "realized_unreadable_vs_readable_delta_lead_size_quieter_pct": 25.0,
        }
    )
    assert len(lines) == 1
    assert "unreadable vs readable clash" in lines[0][1]
    assert "Δ wide · +50pp" in lines[0][1]
    assert "lean vs Δ align · wide" in lines[0][1]
    assert "Δ lead · unreadable" in lines[0][1]


def test_bool_realized_lean_refused() -> None:
    lines = format_openbb_health_honesty(
        {
            "realized_status": "thin",
            "realized": "realized · thin · 3 unreadable · hot · 75%",
            "realized_unreadable_vs_readable_lean": True,
            "realized_unreadable_vs_readable_delta_pp": 50,
            "realized_unreadable_vs_readable_delta_severity": "wide",
            "realized_unreadable_vs_readable_lean_vs_delta": "align · wide",
            "realized_unreadable_vs_readable_delta_lead": "unreadable",
            "realized_unreadable_vs_readable_delta_lead_size": 3.0,
            "realized_unreadable_vs_readable_delta_lead_size_quieter_pct": 25.0,
        }
    )
    assert len(lines) == 1
    # Bool lean invent refused → no structured Δ; legacy lean_vs_delta
    # still unlocks Δ lead (pre-cascade bodies).
    assert "Δ wide" not in lines[0][1]
    assert "Δ lead · unreadable" in lines[0][1]


def test_realized_thin_glance_already_has_cascade_no_dup() -> None:
    glance = (
        "realized · thin · 3 unreadable · hot · 75% · vs 1 readable · thin · 25%"
        " · unreadable vs readable align · hot|thin"
        " · Δ wide · +50pp · lean vs Δ align · wide · Δ lead · unreadable"
    )
    lines = format_openbb_health_honesty(
        {
            "realized_status": "thin",
            "realized": glance,
            "realized_unreadable_vs_readable_lean": (
                "unreadable vs readable align · hot|thin"
            ),
            "realized_unreadable_vs_readable_delta_pp": 50,
            "realized_unreadable_vs_readable_delta_severity": "wide",
            "realized_unreadable_vs_readable_lean_vs_delta": "align · wide",
            "realized_unreadable_vs_readable_delta_lead": "unreadable",
            "realized_unreadable_vs_readable_delta_lead_size": 3.0,
            "realized_unreadable_vs_readable_delta_lead_size_quieter_pct": 25.0,
        }
    )
    assert len(lines) == 1
    assert lines[0][1].count("Δ lead · unreadable") == 1
    assert lines[0][1].count("Δ wide · +50pp") == 1
    assert lines[0][1].count("unreadable vs readable align · hot|thin") == 1


def test_realized_thin_delta_lead_readable() -> None:
    lines = format_openbb_health_honesty(
        {
            "realized_status": "thin",
            "realized": "realized · thin · 1 unreadable · quiet · 25%",
            "realized_unreadable_vs_readable_lean_vs_delta": "align · wide",
            "realized_unreadable_vs_readable_delta_lead": "readable",
            "realized_unreadable_vs_readable_delta_lead_size": 3.0,
            "realized_unreadable_vs_readable_delta_lead_size_quieter_pct": 25.0,
            "realized_unreadable_vs_readable_delta_lead_size_sides": (
                "readable 75% · unreadable 25%"
            ),
        }
    )
    assert len(lines) == 1
    assert "Δ lead · readable" in lines[0][1]
    assert "Δ lead size · 3×" in lines[0][1]
    assert "readable 75% · unreadable 25%" in lines[0][1]


def test_realized_thin_mid_clash_no_lead() -> None:
    lines = format_openbb_health_honesty(
        {
            "realized_status": "thin",
            "realized": "realized · thin · 2 unreadable · 50%",
            "realized_unreadable_vs_readable_lean": (
                "unreadable vs readable clash · unreadable hot · readable ok"
            ),
            "realized_unreadable_vs_readable_delta_pp": 10,
            "realized_unreadable_vs_readable_delta_severity": "",
            "realized_unreadable_vs_readable_lean_vs_delta": (
                "clash · lean · Δ mid"
            ),
            "realized_unreadable_vs_readable_delta_lead": "unreadable",
            "realized_unreadable_vs_readable_delta_lead_size": 1.0,
            "realized_unreadable_vs_readable_delta_lead_size_sides": (
                "unreadable 50% · readable 50%"
            ),
        }
    )
    assert len(lines) == 1
    assert "unreadable vs readable clash" in lines[0][1]
    assert "lean vs Δ clash · lean · Δ mid" in lines[0][1]
    # ``Δ lead size sides`` still speaks; lead / size magnitudes stay silent.
    assert "Δ lead ·" not in lines[0][1]
    assert "Δ lead size ·" not in lines[0][1]
    assert "unreadable 50% · readable 50%" in lines[0][1]


def test_bool_realized_delta_lead_refused() -> None:
    lines = format_openbb_health_honesty(
        {
            "realized_status": "thin",
            "realized": "realized · thin · 3 unreadable · hot · 75%",
            "realized_unreadable_vs_readable_lean_vs_delta": "align · wide",
            "realized_unreadable_vs_readable_delta_lead": True,
            "realized_unreadable_vs_readable_delta_lead_size": 3.0,
            "realized_unreadable_vs_readable_delta_lead_size_sides": (
                "unreadable 75% · readable 25%"
            ),
        }
    )
    assert len(lines) == 1
    assert "Δ lead ·" not in lines[0][1]
    assert "Δ lead size ·" not in lines[0][1]
    assert "unreadable 75% · readable 25%" in lines[0][1]


def test_bool_realized_delta_lead_size_refused() -> None:
    lines = format_openbb_health_honesty(
        {
            "realized_status": "thin",
            "realized": "realized · thin · 3 unreadable · hot · 75%",
            "realized_unreadable_vs_readable_lean_vs_delta": "align · wide",
            "realized_unreadable_vs_readable_delta_lead": "unreadable",
            "realized_unreadable_vs_readable_delta_lead_size": True,
            "realized_unreadable_vs_readable_delta_lead_size_quieter_pct": 25.0,
            "realized_unreadable_vs_readable_delta_lead_size_sides": (
                "unreadable 75% · readable 25%"
            ),
        }
    )
    assert len(lines) == 1
    assert "Δ lead · unreadable" in lines[0][1]
    assert "Δ lead size ·" not in lines[0][1]
    assert "unreadable 75% · readable 25%" in lines[0][1]


def test_bool_debate_unavailable_refused() -> None:
    assert (
        format_openbb_health_honesty(
            {"debate": "2 BUY", "debate_unavailable": True}
        )
        == []
    )


def test_non_dict_body_warns() -> None:
    assert format_openbb_health_honesty(None) == [
        ("WARN", "openbb /health body unreadable")
    ]


def test_live_rr_thin_warns() -> None:
    """/health already named live RR thin. Host honesty cannot print quiet."""
    lines = format_openbb_health_honesty(
        {
            "ok": True,
            "ledger_status": "ok",
            "trades_status": "ok",
            "holdings_status": "ok",
            "live_rr_ready": True,
            "live_rr": "SXR8.DE · live RR thin · 4GLD.DE · live RR ok",
        }
    )
    assert lines == [
        ("WARN", "openbb SXR8.DE · live RR thin · 4GLD.DE · live RR ok")
    ]


def test_live_rr_ok_or_unmarked_stays_quiet() -> None:
    assert (
        format_openbb_health_honesty(
            {
                "ledger_status": "ok",
                "live_rr_ready": True,
                "live_rr": "4GLD.DE · live RR ok · ETH-USD · live RR hit",
            }
        )
        == []
    )
    assert (
        format_openbb_health_honesty(
            {
                "ledger_status": "ok",
                "live_rr_ready": False,
                "live_rr": "",
            }
        )
        == []
    )


def test_bool_live_rr_ready_refused() -> None:
    assert (
        format_openbb_health_honesty(
            {
                "ledger_status": "ok",
                "live_rr_ready": 1,
                "live_rr": "SXR8.DE · live RR thin",
            }
        )
        == []
    )
    assert (
        format_openbb_health_honesty(
            {
                "ledger_status": "ok",
                "live_rr_ready": True,
                "live_rr": True,
            }
        )
        == []
    )
