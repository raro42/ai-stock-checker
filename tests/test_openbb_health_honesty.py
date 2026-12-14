"""OpenBB /health honesty lines for host healthcheck + watchdog (stdlib)."""

from __future__ import annotations

from stock_checker.openbb_health_honesty import format_openbb_health_honesty


def test_quiet_ok_health_stays_silent() -> None:
    assert format_openbb_health_honesty(
        {
            "ok": True,
            "ledger_status": "ok",
            "trades_status": "ok",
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
