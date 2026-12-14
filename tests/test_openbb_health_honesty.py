"""OpenBB /health honesty lines for host ops + morning briefing (stdlib).

Covers ledger FAIL, thin trades/holdings (+ skipped vs usable lean) /
shards, LLM, Debate, realized. Used by healthcheck, watchdog,
Connections, desk smoke, morning briefing, overnight keep-alive.
"""

from __future__ import annotations

from stock_checker.openbb_health_honesty import format_openbb_health_honesty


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
            "holdings_skipped_vs_usable_delta_lead": "skipped",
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
    assert "skipped 75% · usable 25%" in lines[0][1]


def test_thin_holdings_vs_usable_lean_clash() -> None:
    # Share bands alone hid severity disagreement (Mode A lean peer).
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
        }
    )
    assert len(lines) == 1
    assert "clash · skipped hot · usable ok" in lines[0][1]


def test_bool_holdings_lean_refused() -> None:
    # Truthy lean_warn / non-str lean must not invent a lean clause.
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
        }
    )
    assert len(lines) == 1
    assert "vs 0 usable · thin · 0%" in lines[0][1]
    assert "skipped vs usable" not in lines[0][1]


def test_thin_holdings_vs_usable_all_skipped() -> None:
    # Absolute skipped alone hid empty usable remainder (Mode A vs 0 ready peer).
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
    # True must not invent “vs 1 usable”.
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
    # True must not invent “1 skipped” or unlock thin without status.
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
            "thin_shards_vs_ok_delta_lead": "thin",
        }
    )
    assert len(lines) == 1
    assert lines[0][0] == "WARN"
    assert "both thin" in lines[0][1]
    assert "lead thin" in lines[0][1]
    # Truthy non-True must not invent a warn.
    assert (
        format_openbb_health_honesty(
            {
                "thin_shards": "thin shards align · both thin",
                "thin_shards_warn": 1,
            }
        )
        == []
    )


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


def test_debate_unavailable_warns_with_named_sides() -> None:
    lines = format_openbb_health_honesty(
        {
            "debate": "3 unavailable · hot · 75%",
            "debate_unavailable": 3,
            "debate_unavailable_vs_contentful_delta_lead_size_sides": (
                "unavail 75% · content 25%"
            ),
        }
    )
    assert len(lines) == 1
    assert lines[0][0] == "WARN"
    assert "unavailable" in lines[0][1]
    assert "unavail 75% · content 25%" in lines[0][1]


def test_realized_thin_warns_with_named_sides() -> None:
    lines = format_openbb_health_honesty(
        {
            "realized_status": "thin",
            "realized": "realized · thin · 3 unreadable · hot · 75%",
            "realized_unreadable_vs_readable_delta_lead_size_sides": (
                "unreadable 75% · readable 25%"
            ),
        }
    )
    assert len(lines) == 1
    assert lines[0][0] == "WARN"
    assert "thin · 3 unreadable" in lines[0][1]
    assert "unreadable 75% · readable 25%" in lines[0][1]


def test_bool_debate_unavailable_refused() -> None:
    # True must not invent “1 unavailable”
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
