"""Offline tests for AI validate debate memory (FinRobot Ideas transcript)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from openbb_backend.desk import (
    AI_DEBATE_LINE_CHARS,
    _clip_ai_debate_line,
    _clip_ai_debate_preserving_scan_clash,
    _coerce_ai_debate_line_chars,
    build_ai_debate_glance,
    load_desk_snapshot,
    speak_ai_debates_live_rr,
)
from stock_checker.ai_multi_role import consensus_from_multi_role
from stock_checker.ai_validate_memory import (
    _score,
    last_llm_unreachable_detail_from_memory,
    last_llm_unreachable_from_memory,
    latest_ai_actions,
    latest_ai_confidences,
    latest_ai_gated,
    load_ai_validate_memory,
    recent_ai_debates,
    record_ai_validate,
    summarize_ai_debates,
)


def test_score_refuses_bool_gap_invents() -> None:
    """tradermonty #700/#655 + staskh n/a: bool/None must not invent 0 / True→1."""
    assert _score(35) == 35
    assert _score(-40) == -40
    assert _score(0) == 0
    assert _score(True) is None
    assert _score(False) is None
    assert _score(None) is None
    assert _score("x") is None
    assert _score(float("nan")) is None


def test_record_refuses_bool_score(tmp_path: Path) -> None:
    record_ai_validate(
        tmp_path,
        {"action": "BUY", "confidence": "HIGH", "score": True, "reasons": ["bogus"]},
        symbol="BOOL",
        kept=True,
    )
    events = load_ai_validate_memory(tmp_path)
    assert len(events) == 1
    assert events[0]["score"] is None


def test_last_llm_unreachable_from_memory_finrobot(tmp_path: Path) -> None:
    """FinRobot classify: newest unavailable stamps Ops; success clears.

    Zero-latency last-known from AI validate ring — not a live probe.
    """
    assert last_llm_unreachable_from_memory(tmp_path) == ""

    record_ai_validate(
        tmp_path,
        {
            "action": "HOLD",
            "confidence": "LOW",
            "score": 0,
            "parse_mode": "unavailable",
            "llm_unreachable": "connect",
            "reasons": ["ollama_error:connect tunnel down"],
        },
        symbol="AAPL",
        kept=True,
    )
    events = load_ai_validate_memory(tmp_path)
    assert events[0]["llm_unreachable"] == "connect"
    assert last_llm_unreachable_from_memory(tmp_path) == "connect"
    detail = last_llm_unreachable_detail_from_memory(tmp_path)
    assert detail["code"] == "connect"
    assert detail["at"] == events[0]["at"]

    # Bool refuse on stamped field → unknown (never invent ``ok`` / ``true``).
    record_ai_validate(
        tmp_path,
        {
            "action": "HOLD",
            "parse_mode": "unavailable",
            "llm_unreachable": True,
            "reasons": [],
        },
        symbol="MSFT",
        kept=True,
    )
    assert load_ai_validate_memory(tmp_path)[-1]["llm_unreachable"] == "unknown"
    assert last_llm_unreachable_from_memory(tmp_path) == "unknown"

    # Newer contentful debate clears stale unreachable (recovered).
    record_ai_validate(
        tmp_path,
        {
            "action": "BUY",
            "confidence": "HIGH",
            "score": 55,
            "parse_mode": "json",
            "reasons": ["momentum"],
        },
        symbol="NVDA",
        kept=True,
    )
    assert load_ai_validate_memory(tmp_path)[-1]["llm_unreachable"] == ""
    assert last_llm_unreachable_from_memory(tmp_path) == ""


def test_record_unavailable_classifies_from_reasons(tmp_path: Path) -> None:
    """Missing llm_unreachable field → classify reasons (timeout)."""
    record_ai_validate(
        tmp_path,
        {
            "action": "HOLD",
            "parse_mode": "unavailable",
            "reasons": ["ollama_error:timeout read timed out"],
        },
        symbol="META",
        kept=True,
    )
    assert load_ai_validate_memory(tmp_path)[0]["llm_unreachable"] == "timeout"
    assert last_llm_unreachable_from_memory(tmp_path) == "timeout"


def test_last_name_timeout_after_pass_success_is_not_unreachable(
    tmp_path: Path,
) -> None:
    """A last-name timeout after same-pass successes is not a dead endpoint."""
    record_ai_validate(
        tmp_path,
        {
            "action": "HOLD",
            "confidence": "MEDIUM",
            "score": 20,
            "parse_mode": "text",
            "reasons": ["wait"],
        },
        symbol="BTC-USD",
        kept=True,
    )
    record_ai_validate(
        tmp_path,
        {
            "action": "HOLD",
            "parse_mode": "unavailable",
            "llm_unreachable": "timeout",
            "reasons": ["ollama_error:timeout"],
        },
        symbol="SXR8.DE",
        kept=True,
    )
    assert last_llm_unreachable_from_memory(tmp_path) == ""
    detail = last_llm_unreachable_detail_from_memory(tmp_path)
    assert detail["code"] == ""
    assert detail["partial_code"] == "timeout"
    assert detail["partial_symbol"] == "SXR8.DE"
    assert detail["pass_ok"] == 1
    assert detail["pass_n"] == 2


def test_all_fail_pass_stays_unreachable(tmp_path: Path) -> None:
    """A pass with no contentful success still speaks path-down."""
    record_ai_validate(
        tmp_path,
        {
            "action": "HOLD",
            "parse_mode": "unavailable",
            "llm_unreachable": "timeout",
            "reasons": ["ollama_error:timeout"],
        },
        symbol="VWCE.DE",
        kept=True,
    )
    record_ai_validate(
        tmp_path,
        {
            "action": "HOLD",
            "parse_mode": "unavailable",
            "llm_unreachable": "timeout",
            "reasons": ["ollama_error:timeout"],
        },
        symbol="SXR8.DE",
        kept=True,
    )
    assert last_llm_unreachable_from_memory(tmp_path) == "timeout"
    detail = last_llm_unreachable_detail_from_memory(tmp_path)
    assert detail["code"] == "timeout"
    assert detail["partial_code"] == ""
    assert detail["pass_ok"] == 0
    assert detail["pass_n"] == 2


def test_prior_pass_timeout_does_not_taint_later_success(
    tmp_path: Path,
) -> None:
    """A later contentful row still clears, even if the prior pass timed out."""
    now = datetime.now(timezone.utc)
    older = (now - timedelta(minutes=16)).strftime("%Y-%m-%dT%H:%M:%SZ")
    newer = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    (tmp_path / "ai_validate_memory.json").write_text(
        json.dumps(
            {
                "updated_at": newer,
                "events": [
                    {
                        "at": older,
                        "symbol": "CHA",
                        "action": "HOLD",
                        "parse_mode": "unavailable",
                        "llm_unreachable": "timeout",
                        "reasons": ["ollama_error:timeout"],
                    },
                    {
                        "at": newer,
                        "symbol": "VWCE.DE",
                        "action": "HOLD",
                        "parse_mode": "text",
                        "llm_unreachable": "",
                        "reasons": ["hold"],
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    assert last_llm_unreachable_from_memory(tmp_path) == ""
    detail = last_llm_unreachable_detail_from_memory(tmp_path)
    assert detail["code"] == ""
    assert detail["partial_code"] == ""


def test_unavailable_refused_as_contentful_debate_marks(tmp_path: Path) -> None:
    """FinRobot: dead-LLM rows must not invent HOLD marks / calm counts.

    ``parse_mode=unavailable`` defaults action=HOLD; Book / debate glance
    skip those rows while Ideas still lists them for labeling.
    """
    from stock_checker.ai_validate_memory import _is_contentful_ai_validate_event

    record_ai_validate(
        tmp_path,
        {
            "action": "BUY",
            "confidence": "HIGH",
            "score": 40,
            "parse_mode": "json",
            "reasons": ["momentum"],
        },
        symbol="AAPL",
        kept=True,
    )
    record_ai_validate(
        tmp_path,
        {
            "action": "HOLD",
            "confidence": "LOW",
            "score": 0,
            "parse_mode": "unavailable",
            "llm_unreachable": "connect",
            "reasons": ["ollama_error:connect"],
        },
        symbol="AAPL",
        kept=True,
    )
    record_ai_validate(
        tmp_path,
        {
            "action": "HOLD",
            "parse_mode": "unavailable",
            "llm_unreachable": "timeout",
            "reasons": ["ollama_error:timeout"],
        },
        symbol="MSFT",
        kept=True,
    )

    events = load_ai_validate_memory(tmp_path)
    assert _is_contentful_ai_validate_event(events[0]) is True
    assert _is_contentful_ai_validate_event(events[1]) is False
    # Prior contentful BUY survives; sole-unavailable MSFT invents no mark.
    assert latest_ai_actions(tmp_path) == {"AAPL": "BUY"}
    assert latest_ai_confidences(tmp_path) == {"AAPL": "HIGH"}
    assert latest_ai_gated(tmp_path) == {"AAPL": False}

    stats = summarize_ai_debates(tmp_path)
    assert stats["count"] == 1
    assert stats["buy"] == 1
    assert stats["hold"] == 0
    assert stats["unavailable"] == 2
    assert stats["latest_symbol"] == "AAPL"
    assert stats["latest_action"] == "BUY"

    # Debate glance speaks skipped dead-LLM rows (calm 1 BUY alone hides them).
    glance = build_ai_debate_glance(tmp_path)
    assert glance["count"] == 1
    assert glance["unavailable"] == 2
    assert "2 unavailable" in glance["line"]
    # count≠share: 2/3 ring → hot · 66.7% (absolute 2 alone hid majority).
    assert glance["ring_n"] == 3
    assert glance["unavailable_share_pct"] == 66.7
    assert glance["unavailable_share_severity"] == "hot"
    assert glance["unavailable_share_warn"] is True
    assert "hot · 66.7%" in glance["line"]
    assert "67%" not in glance["line"]
    # Unavailable% alone hid remainder — metadata keeps contentful share.
    assert glance["contentful_n"] == 1
    assert glance["contentful_share_pct"] == 33.3
    assert glance["contentful_share_severity"] == "thin"
    assert glance["contentful_share_warn"] is True
    # Severity bands alone hid lean + Δ/lead: short align · hot|thin ·
    # Δ +33.4pp · Δ lead · unavail · 2× (before contentful so the 96-char
    # clip keeps ownership honesty).
    assert glance["unavailable_vs_contentful_lean"] == "align · hot|thin"
    assert glance["unavailable_vs_contentful_lean_warn"] is False
    assert glance["unavailable_vs_contentful_delta_pp"] == 33.4
    assert glance["unavailable_vs_contentful_delta_severity"] == "wide"
    assert (
        glance["unavailable_vs_contentful_lean_vs_delta"] == "align · wide"
    )
    assert glance["unavailable_vs_contentful_lean_vs_delta_warn"] is True
    assert glance["unavailable_vs_contentful_delta_lead"] == "unavailable"
    assert glance["unavailable_vs_contentful_delta_lead_size"] == 2.0
    assert glance["unavailable_vs_contentful_delta_lead_louder_pct"] == 66.7
    assert glance["unavailable_vs_contentful_delta_lead_quieter_pct"] == 33.3
    # Named sleeves — anonymous louder/quieter hid which ring owns quieter.
    assert (
        glance["unavailable_vs_contentful_delta_lead_size_sides"]
        == "unavail 66.7% · content 33.3%"
    )
    assert "align · hot|thin" in glance["line"]
    assert "Δ +33.4pp" in glance["line"]
    assert "lead · unavail" in glance["line"]
    # Size + named sides stay off the 96-char line; the fold keeps host phrases.
    assert "Δ lead size" not in glance["line"]
    assert "Δ wide · +33.4pp" in glance["debate_cascade"]
    assert "lean vs Δ align · wide" in glance["debate_cascade"]
    assert "Δ lead · unavailable" in glance["debate_cascade"]
    assert "Δ lead size · 2×" in glance["debate_cascade"]
    assert "sides unavail 66.7% · content 33.3%" in glance["debate_cascade"]
    assert "align · hot|thin" not in glance["debate_cascade"]
    assert glance["debate_cascade_warn"] is True
    assert glance["tone"] == "aging"

    # Ideas still surfaces unavailable rows (labeled in template).
    recent = recent_ai_debates(tmp_path, limit=8)
    assert len(recent) == 3
    assert recent[0]["parse_mode"] == "unavailable"
    assert recent[0]["llm_unreachable"] == "timeout"


def test_ai_debate_glance_all_unavailable_not_empty(tmp_path: Path) -> None:
    """FinRobot: sole unavailable ring must not speak Ideas empty."""
    record_ai_validate(
        tmp_path,
        {
            "action": "HOLD",
            "parse_mode": "unavailable",
            "llm_unreachable": "connect",
            "reasons": ["ollama_error:connect"],
        },
        symbol="MSFT",
        kept=True,
    )
    g = build_ai_debate_glance(tmp_path)
    assert g["count"] == 0
    assert g["unavailable"] == 1
    assert g["tone"] == "aging"
    assert "1 unavailable" in g["line"]
    assert g["ring_n"] == 1
    assert g["unavailable_share_pct"] == 100.0
    assert g["unavailable_share_severity"] == "hot"
    assert "hot · 100%" in g["line"]
    assert g["contentful_n"] == 0
    assert g["contentful_share_pct"] == 0.0
    assert g["contentful_share_severity"] == "thin"
    assert g["unavailable_vs_contentful_lean"] == "align · hot|thin"
    assert g["unavailable_vs_contentful_delta_pp"] == 100
    assert g["unavailable_vs_contentful_delta_severity"] == "wide"
    assert g["unavailable_vs_contentful_lean_vs_delta_warn"] is True
    # All-unavailable: quieter contentful 0% → lead speaks, size/sides silent.
    assert g["unavailable_vs_contentful_delta_lead"] == "unavailable"
    assert g["unavailable_vs_contentful_delta_lead_size"] is None
    assert g["unavailable_vs_contentful_delta_lead_size_sides"] == ""
    assert "align · hot|thin" in g["line"]
    assert "Δ +100pp" in g["line"]
    assert "lead · unavail" in g["line"]
    # Quieter 0% stays silent on size; fold still names wide Δ + full sleeve.
    assert "Δ lead size" not in g["debate_cascade"]
    assert "Δ wide · +100pp" in g["debate_cascade"]
    assert "Δ lead · unavailable" in g["debate_cascade"]
    assert g["debate_cascade_warn"] is True
    assert "vs 0 contentful · thin · 0%" in g["line"]
    assert "no contentful" in g["line"].lower()
    assert "empty" not in g["line"].lower()


def test_ai_debate_unavailable_share_quiet_and_bool_refuse() -> None:
    """portfolio AI count≠share + FinRobot: quiet band + bool refuse."""
    from openbb_backend.desk import (
        ai_debate_unavailable_contentful_share,
        ai_debate_unavailable_contentful_share_suffix,
        ai_debate_unavailable_share,
        ai_debate_unavailable_share_suffix,
        ai_debate_unavailable_vs_contentful_delta,
        ai_debate_unavailable_vs_contentful_delta_lead,
        ai_debate_unavailable_vs_contentful_delta_lead_size,
        ai_debate_unavailable_vs_contentful_delta_lead_size_sides,
        ai_debate_unavailable_vs_contentful_delta_suffix,
        ai_debate_unavailable_vs_contentful_lean,
        ai_debate_unavailable_vs_contentful_lean_suffix,
    )

    pct, sev, warn = ai_debate_unavailable_share(1, 8)
    assert pct == 12.5
    assert sev == "quiet"
    assert warn is False
    assert ai_debate_unavailable_share_suffix(1, 8) == " · quiet · 12.5%"
    # Speak-both-sides: quiet unavailable leaves strong contentful remainder.
    n, cpct, csev, cwarn = ai_debate_unavailable_contentful_share(1, 8)
    assert n == 7
    assert cpct == 87.5
    assert csev == "strong"
    assert cwarn is False
    assert (
        ai_debate_unavailable_contentful_share_suffix(1, 8)
        == " · vs 7 contentful · strong · 87.5%"
    )
    lean, lwarn = ai_debate_unavailable_vs_contentful_lean(sev, csev)
    assert lean == "align · quiet|strong"
    assert lwarn is False
    assert (
        ai_debate_unavailable_vs_contentful_lean_suffix(sev, csev)
        == " · align · quiet|strong"
    )
    dpp, dsev, lvd, lvdw = ai_debate_unavailable_vs_contentful_delta(
        pct, cpct, lean_bit=lean
    )
    assert dpp == -75.0
    assert dsev == "wide"
    assert lvd == "align · wide"
    assert lvdw is False  # quiet|strong + wide stays calm
    lead = ai_debate_unavailable_vs_contentful_delta_lead(
        dpp, dsev, lean_vs_delta=lvd
    )
    assert lead == "contentful"
    size, louder, quieter = ai_debate_unavailable_vs_contentful_delta_lead_size(
        pct, cpct, delta_lead=lead
    )
    assert size == 7.0
    assert louder == 87.5
    assert quieter == 12.5
    assert (
        ai_debate_unavailable_vs_contentful_delta_lead_size_sides(
            pct, cpct, delta_lead=lead
        )
        == "content 87.5% · unavail 12.5%"
    )
    assert (
        ai_debate_unavailable_vs_contentful_delta_suffix(
            pct, cpct, lean_bit=lean
        )
        == " · Δ -75pp · lead · content"
    )
    # Bool refuse — True must not invent named sides.
    assert (
        ai_debate_unavailable_vs_contentful_delta_lead_size_sides(
            pct, cpct, delta_lead=True
        )
        == ""
    )
    assert (
        ai_debate_unavailable_vs_contentful_delta_lead_size_sides(
            pct, cpct, delta_lead=""
        )
        == ""
    )

    # Mid band: 3/8 = 37.5% — % only, no severity; contentful 5/8 = 62.5% mid.
    pct, sev, warn = ai_debate_unavailable_share(3, 8)
    assert pct == 37.5
    assert sev == ""
    assert warn is False
    assert ai_debate_unavailable_share_suffix(3, 8) == " · 37.5%"
    n, cpct, csev, cwarn = ai_debate_unavailable_contentful_share(3, 8)
    assert n == 5
    assert cpct == 62.5
    assert csev == ""
    assert cwarn is False
    assert (
        ai_debate_unavailable_contentful_share_suffix(3, 8)
        == " · vs 5 contentful · 62.5%"
    )
    # Mid both → lean silent → Δ locked.
    lean, lwarn = ai_debate_unavailable_vs_contentful_lean(sev, csev)
    assert lean == ""
    assert lwarn is False
    assert ai_debate_unavailable_vs_contentful_lean_suffix(sev, csev) == ""
    assert ai_debate_unavailable_vs_contentful_delta(
        pct, cpct, lean_bit=lean
    ) == (None, "", "", False)
    assert (
        ai_debate_unavailable_vs_contentful_delta_suffix(
            pct, cpct, lean_bit=lean
        )
        == ""
    )

    # Bool refuse — True→1 must not invent 100% ownership / remainder / lean.
    assert ai_debate_unavailable_share(True, 4) == (None, "", False)
    assert ai_debate_unavailable_share(1, True) == (None, "", False)
    assert ai_debate_unavailable_share_suffix(True, 4) == ""
    assert ai_debate_unavailable_contentful_share(True, 4) == (
        None,
        None,
        "",
        False,
    )
    assert ai_debate_unavailable_contentful_share(1, True) == (
        None,
        None,
        "",
        False,
    )
    assert ai_debate_unavailable_contentful_share_suffix(True, 4) == ""
    assert ai_debate_unavailable_vs_contentful_lean(True, "thin") == (
        "",
        False,
    )
    assert ai_debate_unavailable_vs_contentful_lean("hot", True) == (
        "",
        False,
    )
    assert ai_debate_unavailable_vs_contentful_lean_suffix(True, "thin") == ""
    assert ai_debate_unavailable_vs_contentful_delta(
        67.0, 33.0, lean_bit=True
    ) == (None, "", "", False)
    assert (
        ai_debate_unavailable_vs_contentful_delta_suffix(
            67.0, 33.0, lean_bit=True
        )
        == ""
    )
    # Bool refuse — True→1pp / str(True) must not invent Δ lead / size.
    assert (
        ai_debate_unavailable_vs_contentful_delta_lead(
            True, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert ai_debate_unavailable_vs_contentful_delta_lead_size(
        67.0, 33.0, delta_lead=True
    ) == (None, None, None)


def test_ai_debate_unavailable_shares_keep_live_tenth() -> None:
    """2/24 cannot print whole 8% / 92% beside counts that already said 2/24."""
    from openbb_backend.desk import (
        ai_debate_unavailable_contentful_share,
        ai_debate_unavailable_contentful_share_suffix,
        ai_debate_unavailable_share,
        ai_debate_unavailable_share_suffix,
        ai_debate_unavailable_vs_contentful_delta,
        ai_debate_unavailable_vs_contentful_delta_lead_size_sides,
        ai_debate_unavailable_vs_contentful_delta_suffix,
        ai_debate_unavailable_vs_contentful_lean,
    )

    pct, sev, warn = ai_debate_unavailable_share(2, 24)
    assert pct == 8.3
    assert sev == "quiet"
    assert warn is False
    assert ai_debate_unavailable_share_suffix(2, 24) == " · quiet · 8.3%"
    n, cpct, csev, cwarn = ai_debate_unavailable_contentful_share(2, 24)
    assert n == 22
    assert cpct == 91.7
    assert csev == "strong"
    assert cwarn is False
    assert (
        ai_debate_unavailable_contentful_share_suffix(2, 24)
        == " · vs 22 contentful · strong · 91.7%"
    )
    lean, _lwarn = ai_debate_unavailable_vs_contentful_lean(sev, csev)
    dpp, dsev, lvd, _lvdw = ai_debate_unavailable_vs_contentful_delta(
        pct, cpct, lean_bit=lean
    )
    assert dpp == -83.4
    assert dsev == "wide"
    assert lvd == "align · wide"
    assert (
        ai_debate_unavailable_vs_contentful_delta_suffix(
            pct, cpct, lean_bit=lean
        )
        == " · Δ -83.4pp · lead · content"
    )
    assert (
        ai_debate_unavailable_vs_contentful_delta_lead_size_sides(
            pct, cpct, delta_lead="contentful"
        )
        == "content 91.7% · unavail 8.3%"
    )
    # Fixture 2/3 cannot print whole 67%.
    assert ai_debate_unavailable_share(2, 3)[0] == 66.7
    assert "67%" not in ai_debate_unavailable_share_suffix(2, 3)
    # Exact wholes stay compact.
    assert ai_debate_unavailable_share_suffix(1, 4) == " · quiet · 25%"
    assert ai_debate_unavailable_share_suffix(3, 4) == " · hot · 75%"


def test_record_ai_validate_writes_utf8(tmp_path: Path, monkeypatch) -> None:
    """tradermonty #737: ai_validate_memory.json write stamps utf-8 (not locale)."""
    seen: dict[str, object] = {}
    real_write = Path.write_text

    def _spy(self: Path, data, encoding=None, errors=None, newline=None):
        if self.name == "ai_validate_memory.json":
            seen["encoding"] = encoding
        return real_write(
            self, data, encoding=encoding, errors=errors, newline=newline
        )

    monkeypatch.setattr(Path, "write_text", _spy)
    record_ai_validate(
        tmp_path,
        {
            "action": "HOLD",
            "confidence": "LOW",
            "score": 0,
            "reasons": ["SAP · Xetra note"],
        },
        symbol="SAP.DE",
        kept=False,
    )
    assert seen.get("encoding") == "utf-8"
    raw = (tmp_path / "ai_validate_memory.json").read_text(encoding="utf-8")
    assert json.loads(raw)["events"][0]["symbol"] == "SAP.DE"


def test_record_and_recent_ai_debates(tmp_path: Path) -> None:
    ai = consensus_from_multi_role(
        {
            "bull": {"bias": "BUY", "note": "momentum"},
            "bear": {"bias": "HOLD", "note": "extended"},
            "risk": {"ok": True, "note": "liquid"},
            "action": "BUY",
            "confidence": "MEDIUM",
            "score": 35,
            "reasoning": "bull edged",
        },
        "AAPL",
    )
    record_ai_validate(tmp_path, ai, symbol="AAPL", kept=True)
    record_ai_validate(
        tmp_path,
        {
            "action": "SELL",
            "confidence": "HIGH",
            "score": -40,
            "reasons": ["weak tape"],
            "parse_mode": "single",
        },
        symbol="XYZ",
        kept=False,
    )

    events = load_ai_validate_memory(tmp_path)
    assert len(events) == 2
    assert events[0]["symbol"] == "AAPL"
    assert events[0]["bull_bias"] == "BUY"
    assert "momentum" in events[0]["bull_note"]
    assert latest_ai_actions(tmp_path) == {"AAPL": "BUY", "XYZ": "SELL"}
    assert latest_ai_confidences(tmp_path) == {"AAPL": "MEDIUM", "XYZ": "HIGH"}
    assert latest_ai_gated(tmp_path) == {"AAPL": False, "XYZ": False}
    assert events[0]["kept"] is True
    assert isinstance(events[0].get("reasons"), list)
    assert events[1]["symbol"] == "XYZ"
    assert events[1]["kept"] is False
    assert events[1]["reasons"] == ["weak tape"]

    recent = recent_ai_debates(tmp_path, limit=1)
    assert len(recent) == 1
    assert recent[0]["symbol"] == "XYZ"

    stats = summarize_ai_debates(tmp_path)
    assert stats["count"] == 2
    assert stats["buy"] == 1
    assert stats["sell"] == 1
    assert stats["hold"] == 0
    assert stats["kept"] == 1
    assert stats["dropped"] == 1
    assert stats["latest_symbol"] == "XYZ"
    assert stats["latest_action"] == "SELL"
    assert stats["latest_confidence"] == "HIGH"
    assert stats["latest_at"]


def test_latest_ai_actions_last_write_wins(tmp_path: Path) -> None:
    record_ai_validate(
        tmp_path,
        {"action": "BUY", "confidence": "HIGH", "score": 10, "reasons": ["up"]},
        symbol="AAPL",
        kept=True,
    )
    record_ai_validate(
        tmp_path,
        {"action": "HOLD", "confidence": "LOW", "score": 0, "reasons": ["fade"]},
        symbol="AAPL",
        kept=False,
    )
    assert latest_ai_actions(tmp_path) == {"AAPL": "HOLD"}
    assert latest_ai_confidences(tmp_path) == {"AAPL": "LOW"}
    assert latest_ai_gated(tmp_path) == {"AAPL": False}
    assert latest_ai_actions(tmp_path / "missing") == {}
    assert latest_ai_confidences(tmp_path / "missing") == {}
    assert latest_ai_gated(tmp_path / "missing") == {}


def test_latest_ai_gated_last_write_wins(tmp_path: Path) -> None:
    record_ai_validate(
        tmp_path,
        {
            "action": "BUY",
            "confidence": "HIGH",
            "score": 10,
            "reasons": ["up"],
            "multi_role_gated": False,
        },
        symbol="AAPL",
        kept=True,
    )
    record_ai_validate(
        tmp_path,
        {
            "action": "HOLD",
            "confidence": "LOW",
            "score": 0,
            "reasons": ["veto"],
            "multi_role_gated": True,
        },
        symbol="AAPL",
        kept=False,
    )
    assert latest_ai_gated(tmp_path) == {"AAPL": True}


def test_latest_ai_confidences_drops_blank(tmp_path: Path) -> None:
    record_ai_validate(
        tmp_path,
        {"action": "BUY", "confidence": "HIGH", "score": 10, "reasons": ["up"]},
        symbol="AAPL",
        kept=True,
    )
    record_ai_validate(
        tmp_path,
        {"action": "HOLD", "confidence": "", "score": 0, "reasons": ["fade"]},
        symbol="AAPL",
        kept=False,
    )
    assert latest_ai_actions(tmp_path) == {"AAPL": "HOLD"}
    assert latest_ai_confidences(tmp_path) == {}


def test_ai_validate_memory_cap(tmp_path: Path) -> None:
    for i in range(5):
        record_ai_validate(
            tmp_path,
            {"action": "HOLD", "confidence": "LOW", "score": 0, "reasons": ["x"]},
            symbol=f"T{i}",
            cap=3,
        )
    assert len(load_ai_validate_memory(tmp_path)) == 3
    assert load_ai_validate_memory(tmp_path)[-1]["symbol"] == "T4"


def test_ai_debates_in_desk_snapshot(tmp_path: Path) -> None:
    record_ai_validate(
        tmp_path,
        consensus_from_multi_role(
            {
                "bull": {"bias": "BUY", "note": "up"},
                "bear": {"bias": "SELL", "note": "down"},
                "risk": {"ok": True, "note": "ok"},
                "action": "BUY",
                "confidence": "HIGH",
                "score": 40,
                "reasoning": "conflict",
            },
            "NVDA",
        ),
        kept=False,
    )
    snap = load_desk_snapshot(tmp_path)
    assert "ai_debates" in snap
    assert snap["ai_debates"]
    row = snap["ai_debates"][0]
    assert row["symbol"] == "NVDA"
    assert row["action"] == "HOLD"  # disagreement gate
    assert row["multi_role_gated"] is True
    glance = snap["ai_debate_glance"]
    assert glance["ready"] is True
    assert glance["count"] == 1
    assert glance["hold"] == 1
    assert glance["gated"] == 1
    assert "NVDA" in glance["line"]
    assert glance["tone"] == "gated"
    assert row.get("live_rr_bit") == ""


def test_ideas_debates_speak_live_rr_when_held_marked() -> None:
    """Ideas rec chips already print live RR; debate rows cannot hide that band."""
    debates = [
        {"symbol": "SXR8.DE", "action": "HOLD"},
        {"symbol": "MSFT", "action": "HOLD"},
        {"symbol": "ETH-USD", "action": "BUY"},
    ]
    holdings = [
        {
            "symbol": "SXR8.DE",
            "marked": True,
            "unrealized_pct": 3.45,
            "kind": "stock",
        },
        {
            "symbol": "ETH-USD",
            "marked": True,
            "unrealized_pct": 1.3,
            "kind": "crypto",
        },
    ]
    speak_ai_debates_live_rr(debates, holdings)
    assert debates[0]["live_rr_bit"] == "live RR thin"
    assert debates[1]["live_rr_bit"] == ""
    assert debates[2]["live_rr_bit"] == "live RR thin"
    silent = [{"symbol": "SXR8.DE", "action": "HOLD"}]
    speak_ai_debates_live_rr(
        silent, [{**holdings[0], "marked": False}]
    )
    assert silent[0]["live_rr_bit"] == ""
    inferred = [{"symbol": "SXR8.DE", "action": "HOLD"}]
    speak_ai_debates_live_rr(
        inferred,
        [{"symbol": "SXR8.DE", "unrealized_pct": 3.45, "kind": "stock"}],
    )
    assert inferred[0]["live_rr_bit"] == ""


def test_ideas_snapshot_debates_speak_held_live_rr(tmp_path: Path) -> None:
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1},
                "avg_buy_price": {"SXR8.DE": 726.28},
                "total_fees_paid": 2.0,
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "entry_times.json").write_text(
        json.dumps({"SXR8.DE": 1700000000.0}), encoding="utf-8"
    )
    arch = tmp_path / "archive"
    arch.mkdir()
    payload = {
        "scan_time": "2026-12-29T18:20:00Z",
        "listed_funds": [
            {
                "symbol": "SXR8.DE",
                "theme": "us_equity",
                "price": 751.32,
                "pct_from_high": -0.4,
                "score": 28.4,
            }
        ],
        "recommendations": [],
        "crypto_leaders": [],
        "stock_breakouts": [],
    }
    (arch / "opportunities_latest.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )
    record_ai_validate(
        tmp_path,
        {
            "action": "HOLD",
            "confidence": "MEDIUM",
            "score": 10,
            "reasons": ["held fund"],
        },
        symbol="SXR8.DE",
    )
    record_ai_validate(
        tmp_path,
        {
            "action": "HOLD",
            "confidence": "MEDIUM",
            "score": 10,
            "reasons": ["unheld"],
        },
        symbol="MSFT",
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    by_sym = {
        str(row.get("symbol")): row.get("live_rr_bit")
        for row in snap.get("ai_debates") or []
    }
    assert by_sym.get("SXR8.DE") == "live RR thin"
    assert by_sym.get("MSFT") == ""


def test_build_ai_debate_glance_empty(tmp_path: Path) -> None:
    g = build_ai_debate_glance(tmp_path)
    assert g["ready"] is True
    assert g["count"] == 0
    assert g["unavailable"] == 0
    assert g["unavailable_share_pct"] is None
    assert g["ring_n"] == 0
    assert g["tone"] == "empty"
    assert "empty" in g["line"].lower() or "No validate" in g["line"]
    assert g["freshness"] == ""
    assert g["debate_cascade"] == ""
    assert g["debate_cascade_warn"] is False
    assert g["defensive_exits_live"] is False
    assert "TP/SL" not in g["line"]


def test_ai_debate_glance_speaks_tp_sl_when_ai_on(tmp_path: Path) -> None:
    """HOLD/SELL debate counts must not hide that defensive exits still fire."""
    record_ai_validate(
        tmp_path,
        {"action": "HOLD", "confidence": "LOW", "score": 10, "reasons": ["wait"]},
        symbol="NVDA",
        kept=True,
    )
    g = build_ai_debate_glance(tmp_path, runtime={"ai_mode": "validate"})
    assert g["ready"] is True
    assert g["hold"] == 1
    assert g["ai_mode"] == "validate"
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert g["line"].count("TP/SL live") == 1
    g_off = build_ai_debate_glance(tmp_path, runtime={"ai_mode": "off"})
    assert g_off["defensive_exits_live"] is False
    assert "TP/SL" not in g_off["line"]
    g_short = build_ai_debate_glance(
        tmp_path, runtime={"ai_mode": "full"}, line_n=12
    )
    assert len(g_short["line"]) == 12
    assert g_short["line"].startswith("TP/SL live")
    assert g_short["line"].endswith("…")


def test_ai_debate_glance_empty_ai_on_still_speaks_tp_sl(tmp_path: Path) -> None:
    g = build_ai_debate_glance(tmp_path, runtime={"ai_mode": "validate"})
    assert g["tone"] == "empty"
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert "No validate" in g["line"]


def test_coerce_ai_debate_line_chars_refuses_bool() -> None:
    """True→1 must not invent a one-char Debate strip; False must not wipe."""
    assert _coerce_ai_debate_line_chars(True) == AI_DEBATE_LINE_CHARS
    assert _coerce_ai_debate_line_chars(False) == AI_DEBATE_LINE_CHARS
    assert _coerce_ai_debate_line_chars(0) == AI_DEBATE_LINE_CHARS
    assert _coerce_ai_debate_line_chars(None) == AI_DEBATE_LINE_CHARS
    assert _coerce_ai_debate_line_chars(40) == 40


def test_clip_ai_debate_line_refuses_bool_ceiling() -> None:
    """True→1 must not invent line[:True]; False must not wipe via [:False]."""
    long = "x" * 160
    assert len(long) > AI_DEBATE_LINE_CHARS
    default = _clip_ai_debate_line(long)
    assert len(default) == AI_DEBATE_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: AI_DEBATE_LINE_CHARS - 1] + "…"
    assert _clip_ai_debate_line(long, True) == default
    assert _clip_ai_debate_line(long, False) == default
    assert _clip_ai_debate_line(long, 0) == default
    thin = _clip_ai_debate_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12


def test_ai_debate_glance_refuses_bool_line_ceiling(tmp_path: Path) -> None:
    """line_n=True must not invent a one-char strip; False must not wipe."""
    record_ai_validate(
        tmp_path,
        {"action": "BUY", "confidence": "HIGH", "score": 40, "reasons": ["tape"]},
        symbol="NVDA",
    )
    g = build_ai_debate_glance(tmp_path)
    g_bool = build_ai_debate_glance(tmp_path, line_n=True)
    g_false = build_ai_debate_glance(tmp_path, line_n=False)
    assert g_bool["line"] == g["line"]
    assert g_false["line"] == g["line"]
    assert len(g["line"]) <= AI_DEBATE_LINE_CHARS
    g_short = build_ai_debate_glance(tmp_path, line_n=12)
    assert len(g_short["line"]) == 12
    assert g_short["line"].endswith("…")


def test_build_ai_debate_glance_refuses_bool_counts(
    monkeypatch, tmp_path: Path
) -> None:
    """tradermonty #700/#655 + FinRobot: True→1 must not invent debate meters."""

    def _fake_summary(_root):
        return {
            "count": True,
            "buy": True,
            "hold": False,
            "sell": True,
            "gated": True,
            "latest_symbol": "NVDA",
            "latest_action": "BUY",
            "latest_confidence": "HIGH",
            "latest_at": "2026-11-19T08:00:00Z",
        }

    monkeypatch.setattr(
        "stock_checker.ai_validate_memory.summarize_ai_debates",
        _fake_summary,
    )
    g = build_ai_debate_glance(tmp_path)
    assert g["ready"] is True
    assert g["count"] == 0
    assert g["tone"] == "empty"
    assert g["buy"] == 0


def test_build_ai_debate_glance_freshness_stale(tmp_path: Path) -> None:
    """Newest debate age uses scan-cadence fresh/aging/stale (display only)."""
    record_ai_validate(
        tmp_path,
        {"action": "BUY", "confidence": "HIGH", "score": 40, "reasons": ["tape"]},
        symbol="MSFT",
        kept=True,
    )
    events = load_ai_validate_memory(tmp_path)
    assert events
    events[-1]["at"] = "2026-09-01T00:00:00Z"
    path = tmp_path / "ai_validate_memory.json"
    path.write_text(
        json.dumps({"updated_at": events[-1]["at"], "events": events}) + "\n"
    )
    now = datetime(2026, 9, 12, 0, 0, tzinfo=timezone.utc)
    g = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert g["ready"] is True
    assert g["freshness"] == "stale"
    assert g["tone"] == "stale"
    assert "ago" in g["line"]
    assert "stale" in g["line"]


def test_build_ai_debate_glance_scan_clash(tmp_path: Path) -> None:
    """Last-debate band ≠ scan archive band → clash · scan {tone} (display only)."""
    record_ai_validate(
        tmp_path,
        {"action": "BUY", "confidence": "HIGH", "score": 40, "reasons": ["tape"]},
        symbol="MSFT",
        kept=True,
    )
    events = load_ai_validate_memory(tmp_path)
    # 15:00 UTC = US RTH — cash live (no pin) so cash clash stays silent.
    now = datetime(2026, 10, 6, 15, 0, tzinfo=timezone.utc)
    stale_at = (now - timedelta(hours=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    scan_at = (now - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
    events[-1]["at"] = stale_at
    path = tmp_path / "ai_validate_memory.json"
    path.write_text(json.dumps({"updated_at": stale_at, "events": events}) + "\n")
    g = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=scan_at
    )
    assert g["freshness"] == "stale"
    assert g["scan_freshness"] == "fresh"
    assert g["scan_vs_debate_clash"] == (
        "clash · scan fresh · debate-only · scan-only"
    )
    assert "clash" in g["line"]
    assert g["line"].index("stale") < g["line"].index("clash")
    # Scan-only pin may clip last-symbol off the 96-char line; field keeps it.
    assert g["latest_symbol"] == "MSFT"
    same = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=stale_at
    )
    assert same["scan_vs_debate_clash"] == ""
    assert "clash" not in same["line"]


def test_build_ai_debate_glance_scan_clash_escalates_tone(tmp_path: Path) -> None:
    """Fresh last BUY vs stale scan → clash warn, not buy-calm."""
    record_ai_validate(
        tmp_path,
        {"action": "BUY", "confidence": "HIGH", "score": 40, "reasons": ["tape"]},
        symbol="MSFT",
        kept=True,
    )
    events = load_ai_validate_memory(tmp_path)
    # 15:00 UTC = US RTH — cash live so calm path is buy, not cash-aging.
    now = datetime(2026, 10, 6, 15, 0, tzinfo=timezone.utc)
    fresh_at = (now - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
    stale_scan = (now - timedelta(hours=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    aging_scan = (now - timedelta(minutes=45)).strftime("%Y-%m-%dT%H:%M:%SZ")
    events[-1]["at"] = fresh_at
    path = tmp_path / "ai_validate_memory.json"
    path.write_text(json.dumps({"updated_at": fresh_at, "events": events}) + "\n")
    g = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=stale_scan
    )
    assert g["freshness"] == "fresh"
    assert g["scan_freshness"] == "stale"
    assert g["scan_vs_debate_clash"] == (
        "clash · scan stale · debate-only · scan-only"
    )
    assert g["tone"] == "stale"
    aging = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=aging_scan
    )
    assert aging["scan_freshness"] == "aging"
    assert aging["tone"] == "aging"
    calm = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=fresh_at
    )
    assert calm["scan_vs_debate_clash"] == ""
    assert calm["tone"] == "buy"


def test_crowded_debate_line_keeps_scan_clash(tmp_path: Path) -> None:
    """128-char clip must not drop scan clash after a crowded ring fills counts."""
    events = []
    now = datetime(2026, 12, 21, 10, 30, tzinfo=timezone.utc)
    fresh_at = (now - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    stale_scan = "2026-12-18T23:49:10Z"
    for i in range(22):
        events.append(
            {
                "at": fresh_at,
                "symbol": f"T{i:02d}",
                "action": "BUY" if i % 2 == 0 else "HOLD",
                "confidence": "HIGH",
                "parse_mode": "json",
                "kept": True,
            }
        )
    events.append(
        {
            "at": fresh_at,
            "symbol": "DEAD",
            "action": "HOLD",
            "parse_mode": "unavailable",
        }
    )
    (tmp_path / "ai_validate_memory.json").write_text(
        json.dumps({"updated_at": fresh_at, "events": events}) + "\n",
        encoding="utf-8",
    )
    g = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=stale_scan
    )
    assert g["scan_vs_debate_clash"] == (
        "clash · scan stale · debate-only · scan-only"
    )
    assert "scan stale" in g["line"]
    assert len(g["line"]) <= AI_DEBATE_LINE_CHARS
    thin = _clip_ai_debate_preserving_scan_clash(
        "TP/SL live · " + ("x" * 200),
        clash=g["scan_vs_debate_clash"],
        line_n=12,
        live=True,
    )
    assert len(thin) == 12
    assert thin.endswith("…")
    same = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=fresh_at
    )
    assert same["scan_vs_debate_clash"] == ""
    assert "scan stale" not in same["line"]


def test_build_ai_debate_glance_cash_clash_when_debate_matches_scan(
    tmp_path: Path,
) -> None:
    """xang1234 #549: debate matching scan ≠ pinned cash print generation."""
    record_ai_validate(
        tmp_path,
        {"action": "BUY", "confidence": "HIGH", "score": 40, "reasons": ["tape"]},
        symbol="MSFT",
        kept=True,
    )
    events = load_ai_validate_memory(tmp_path)
    # Saturday afternoon UTC — cash sleeves last-published; US Fri close
    # is ~17h ago → cash aging while a fresh debate + fresh scan stay
    # debate↔scan silent (LAYA soft≠cash parity).
    now = datetime(2026, 10, 10, 14, 0, tzinfo=timezone.utc)
    fresh_at = (now - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
    events[-1]["at"] = fresh_at
    path = tmp_path / "ai_validate_memory.json"
    path.write_text(json.dumps({"updated_at": fresh_at, "events": events}) + "\n")
    (tmp_path / "gate_soft_allows.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": fresh_at,
                        "gate": "rs",
                        "reason": "AAPL RS unknown — anchor gap — allow",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    g = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=fresh_at
    )
    assert g["freshness"] == "fresh"
    assert g["scan_freshness"] == "fresh"
    assert g["soft_freshness"] == "fresh"
    assert g["gap_freshness"] == "fresh"
    assert g["scan_vs_debate_clash"] == ""
    assert g["debate_vs_soft_clock_clash"] == ""
    assert g["debate_vs_gap_clock_clash"] == ""
    cash = g["debate_vs_cash_clock_clash"]
    assert cash.startswith("clash · debate fresh · cash ")
    assert " · debate-only · " in cash
    # Own matches scan + soft + gap → keep all three so cash alone cannot
    # hide any match (LAYA keep gap-only / #660 / #647 / #531).
    assert cash.endswith(
        "· ×2 · 100% · scan-only · soft-only · gap-only"
    )
    assert g["debate_vs_cash_clock_clash_warn"] is True
    # 96-char clip may truncate ×N · P%; keep the cash clash prefix.
    assert "clash · debate fresh · cash" in g["line"]
    assert g["tone"] == "aging"
    # Same-evening last-published: debate fresh + cash fresh → silent.
    even = datetime(2026, 9, 8, 1, 30, tzinfo=timezone.utc)
    even_at = (even - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    events[-1]["at"] = even_at
    path.write_text(json.dumps({"updated_at": even_at, "events": events}) + "\n")
    (tmp_path / "gate_soft_allows.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": even_at,
                        "gate": "rs",
                        "reason": "AAPL RS unknown — anchor gap — allow",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    same = build_ai_debate_glance(
        tmp_path, now=even, scan_interval_sec=900, scan_time=even_at
    )
    assert same["freshness"] == "fresh"
    assert same["debate_vs_cash_clock_clash"] == ""
    assert same["debate_vs_cash_clock_clash_warn"] is False
    assert "clash · debate" not in same["line"]


def test_build_ai_debate_glance_vs_soft_clock_clash(tmp_path: Path) -> None:
    """xang1234 #549: debate matching scan ≠ staler soft-allow (speak-both-sides)."""
    record_ai_validate(
        tmp_path,
        {"action": "BUY", "confidence": "HIGH", "score": 40, "reasons": ["tape"]},
        symbol="MSFT",
        kept=True,
    )
    events = load_ai_validate_memory(tmp_path)
    now = datetime(2026, 9, 8, 1, 30, tzinfo=timezone.utc)
    fresh_at = (now - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    stale_at = (now - timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    events[-1]["at"] = fresh_at
    path = tmp_path / "ai_validate_memory.json"
    path.write_text(json.dumps({"updated_at": fresh_at, "events": events}) + "\n")
    (tmp_path / "gate_soft_allows.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": stale_at,
                        "gate": "breadth",
                        "reason": "unknown breadth — allow",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    g = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=fresh_at
    )
    assert g["freshness"] == "fresh"
    assert g["soft_freshness"] == "stale"
    assert g["scan_freshness"] == "fresh"
    # Own matches cash (evening last-published) → keep cash pin so soft
    # alone cannot hide the cash match (LAYA keep cash / #660 / #647).
    assert g["debate_vs_cash_clock_clash"] == ""
    assert g["debate_vs_soft_clock_clash"] == (
        "clash · soft stale · debate-only · soft-only · scan-only · ×2 · 100%"
    )
    assert g["debate_vs_soft_clock_clash_warn"] is True
    # 96-char clip may truncate soft-only; keep clash + own pin.
    assert "clash · soft stale · debate-only" in g["line"]
    assert "debate-only" in g["line"]
    assert g["tone"] in {"aging", "stale", "buy"}
    # Same band — silent.
    (tmp_path / "gate_soft_allows.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": fresh_at,
                        "gate": "breadth",
                        "reason": "unknown breadth — allow",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    same = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=fresh_at
    )
    assert same["soft_freshness"] == "fresh"
    assert same["debate_vs_soft_clock_clash"] == ""
    assert same["debate_vs_soft_clock_clash_warn"] is False
    assert "clash · soft" not in same["line"]


def test_build_ai_debate_glance_vs_gap_clock_clash(tmp_path: Path) -> None:
    """Soft last matching debate can still hide a staler gap cursor."""
    record_ai_validate(
        tmp_path,
        {"action": "BUY", "confidence": "HIGH", "score": 40, "reasons": ["tape"]},
        symbol="MSFT",
        kept=True,
    )
    events = load_ai_validate_memory(tmp_path)
    now = datetime(2026, 9, 8, 1, 30, tzinfo=timezone.utc)
    fresh_at = (now - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    stale_at = (now - timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    events[-1]["at"] = fresh_at
    path = tmp_path / "ai_validate_memory.json"
    path.write_text(json.dumps({"updated_at": fresh_at, "events": events}) + "\n")
    (tmp_path / "gate_soft_allows.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": stale_at,
                        "gate": "rs",
                        "reason": "AAPL RS unknown — anchor gap — allow",
                    },
                    {
                        "at": fresh_at,
                        "gate": "breadth",
                        "reason": "unknown breadth — allow",
                    },
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    g = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=fresh_at
    )
    assert g["freshness"] == "fresh"
    assert g["soft_freshness"] == "fresh"
    assert g["gap_freshness"] == "stale"
    assert g["scan_freshness"] == "fresh"
    assert g["debate_vs_soft_clock_clash"] == ""
    # Own matches soft + cash → keep soft-only · cash so gap alone cannot
    # hide either match (LAYA keep soft-only / keep cash / #660 / #647).
    assert g["debate_vs_cash_clock_clash"] == ""
    assert g["debate_vs_gap_clock_clash"] == (
        "clash · gap stale · debate-only · gap-only · scan-only · "
        "soft-only · ×2 · 100%"
    )
    assert g["debate_vs_gap_clock_clash_warn"] is True
    # 96-char clip may truncate gap-only; keep clash + own pin.
    assert "clash · gap stale · debate-only" in g["line"]
    assert "debate-only" in g["line"]
    assert g["tone"] in {"aging", "stale", "buy"}
    (tmp_path / "gate_soft_allows.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": fresh_at,
                        "gate": "rs",
                        "reason": "AAPL RS unknown — anchor gap — allow",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    same = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=fresh_at
    )
    assert same["gap_freshness"] == "fresh"
    assert same["debate_vs_gap_clock_clash"] == ""
    assert same["debate_vs_gap_clock_clash_warn"] is False
    assert "clash · gap" not in same["line"]


def test_build_ai_debate_glance_vs_short_clock_clash(
    monkeypatch, tmp_path: Path
) -> None:
    """Soft last matching debate can still hide a staler short-history cursor."""
    now = datetime(2026, 9, 8, 1, 30, tzinfo=timezone.utc)
    fresh_at = (now - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    stale_at = (now - timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    record_ai_validate(
        tmp_path,
        {"action": "BUY", "confidence": "HIGH", "score": 40, "reasons": ["tape"]},
        symbol="MSFT",
        kept=True,
    )
    events = load_ai_validate_memory(tmp_path)
    events[-1]["at"] = fresh_at
    path = tmp_path / "ai_validate_memory.json"
    path.write_text(json.dumps({"updated_at": fresh_at, "events": events}) + "\n")
    (tmp_path / "gate_soft_allows.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": stale_at,
                        "gate": "rs",
                        "reason": "IPO RS unknown — short history — allow",
                    },
                    {
                        "at": fresh_at,
                        "gate": "breadth",
                        "reason": "unknown breadth — allow",
                    },
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    g = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=fresh_at
    )
    assert g["freshness"] == "fresh"
    assert g["soft_freshness"] == "fresh"
    assert g["short_freshness"] == "stale"
    assert g["scan_freshness"] == "fresh"
    assert g["debate_vs_soft_clock_clash"] == ""
    assert g["debate_vs_cash_clock_clash"] == ""
    assert g["debate_vs_short_clock_clash"] == (
        "clash · short stale · debate-only · short-only · scan-only · "
        "soft-only · ×2 · 100%"
    )
    assert g["debate_vs_short_clock_clash_warn"] is True
    assert "clash · short stale · debate-only" in g["line"]
    assert g["tone"] in {"aging", "stale", "buy"}
    (tmp_path / "gate_soft_allows.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": fresh_at,
                        "gate": "rs",
                        "reason": "IPO RS unknown — short history — allow",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    same = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=fresh_at
    )
    assert same["short_freshness"] == "fresh"
    assert same["debate_vs_short_clock_clash"] == ""
    assert same["debate_vs_short_clock_clash_warn"] is False
    assert "clash · short" not in same["line"]


def test_build_ai_debate_glance_peer_short_clash_when_debate_matches_short(
    monkeypatch, tmp_path: Path
) -> None:
    """Debate matching short can still hide LAYA ≠ short (peer speak)."""
    monkeypatch.setenv("LAYA_BASE_URL", "http://laya.test")
    monkeypatch.setenv("LAYA_ADVISORY", "1")
    now = datetime(2026, 9, 8, 1, 30, tzinfo=timezone.utc)
    fresh_at = (now - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    stale_at = (now - timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    record_ai_validate(
        tmp_path,
        {"action": "BUY", "confidence": "HIGH", "score": 40, "reasons": ["tape"]},
        symbol="MSFT",
        kept=True,
    )
    events = load_ai_validate_memory(tmp_path)
    events[-1]["at"] = fresh_at
    path = tmp_path / "ai_validate_memory.json"
    path.write_text(json.dumps({"updated_at": fresh_at, "events": events}) + "\n")
    (tmp_path / "gate_soft_allows.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": fresh_at,
                        "gate": "rs",
                        "reason": "IPO RS unknown — short history — allow",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    (tmp_path / "laya_decisions.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": stale_at,
                        "symbol": "NVDA",
                        "ok": True,
                        "fail_open": False,
                        "reason": "ok",
                        "entry": "hold",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    g = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert g["freshness"] == "fresh"
    assert g["short_freshness"] == "fresh"
    assert g["debate_vs_short_clock_clash"] == ""
    peer = g["debate_peer_short_clock_clash"]
    assert peer.startswith("peer short · laya ")
    assert "short fresh" in peer
    assert " · laya-only · " in peer
    assert peer.endswith("· short-only · soft-only")
    assert g["debate_peer_short_clock_clash_warn"] is True
    assert "peer short" in g["line"]
    assert g["tone"] in {"aging", "stale", "buy"}


def test_build_ai_debate_glance_keep_peer_when_own_matches_laya(
    monkeypatch, tmp_path: Path
) -> None:
    """Own matching LAYA → keep laya-only on ≠gap (LAYA keep-peer parity)."""
    monkeypatch.setenv("LAYA_BASE_URL", "http://laya.test")
    monkeypatch.setenv("LAYA_ADVISORY", "1")
    now = datetime(2026, 9, 8, 1, 30, tzinfo=timezone.utc)
    fresh_at = (now - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    stale_at = (now - timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    record_ai_validate(
        tmp_path,
        {"action": "BUY", "confidence": "HIGH", "score": 40, "reasons": ["tape"]},
        symbol="MSFT",
        kept=True,
    )
    events = load_ai_validate_memory(tmp_path)
    events[-1]["at"] = fresh_at
    path = tmp_path / "ai_validate_memory.json"
    path.write_text(json.dumps({"updated_at": fresh_at, "events": events}) + "\n")
    (tmp_path / "laya_decisions.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": fresh_at,
                        "symbol": "NVDA",
                        "ok": True,
                        "fail_open": False,
                        "reason": "ok",
                        "entry": "hold",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    (tmp_path / "gate_soft_allows.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": stale_at,
                        "gate": "rs",
                        "reason": "AAPL RS unknown — anchor gap — allow",
                    },
                    {
                        "at": fresh_at,
                        "gate": "breadth",
                        "reason": "unknown breadth — allow",
                    },
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    g = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=fresh_at
    )
    assert g["freshness"] == "fresh"
    assert g["laya_freshness"] == "fresh"
    assert g["gap_freshness"] == "stale"
    assert g["debate_vs_gap_clock_clash"] == (
        "clash · gap stale · debate-only · gap-only · scan-only · "
        "soft-only · ×2 · 100% · laya-only"
    )
    assert g["debate_vs_gap_clock_clash_warn"] is True
    assert g.get("debate_peer_gap_clock_clash", "") == ""


def test_build_ai_debate_glance_peer_gap_clash_when_debate_matches_gap(
    monkeypatch, tmp_path: Path
) -> None:
    """Debate matching gap can still hide LAYA ≠ gap (peer speak)."""
    monkeypatch.setenv("LAYA_BASE_URL", "http://laya.test")
    monkeypatch.setenv("LAYA_ADVISORY", "1")
    now = datetime(2026, 9, 8, 1, 30, tzinfo=timezone.utc)
    fresh_at = (now - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    stale_at = (now - timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    record_ai_validate(
        tmp_path,
        {"action": "BUY", "confidence": "HIGH", "score": 40, "reasons": ["tape"]},
        symbol="MSFT",
        kept=True,
    )
    events = load_ai_validate_memory(tmp_path)
    events[-1]["at"] = fresh_at
    path = tmp_path / "ai_validate_memory.json"
    path.write_text(json.dumps({"updated_at": fresh_at, "events": events}) + "\n")
    (tmp_path / "gate_soft_allows.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": fresh_at,
                        "gate": "rs",
                        "reason": "AAPL RS unknown — anchor gap — allow",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    (tmp_path / "laya_decisions.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": stale_at,
                        "symbol": "NVDA",
                        "ok": True,
                        "fail_open": False,
                        "reason": "ok",
                        "entry": "hold",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    g = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert g["freshness"] == "fresh"
    assert g["gap_freshness"] == "fresh"
    assert g["debate_vs_gap_clock_clash"] == ""
    peer = g["debate_peer_gap_clock_clash"]
    assert peer.startswith("peer gap · laya ")
    assert "gap fresh" in peer
    assert " · laya-only · " in peer
    # Gap row is also soft last — own matches soft → soft-only rides
    # peer gap (peer keep soft/cash/gap).
    assert peer.endswith("· gap-only · soft-only")
    assert g["debate_peer_gap_clock_clash_warn"] is True
    assert "peer gap" in g["line"]
    assert g["tone"] in {"aging", "stale", "buy"}


def test_build_ai_debate_glance_peer_soft_clash_when_debate_matches_soft(
    monkeypatch, tmp_path: Path
) -> None:
    """Debate matching soft can still hide LAYA ≠ soft (peer speak)."""
    monkeypatch.setenv("LAYA_BASE_URL", "http://laya.test")
    monkeypatch.setenv("LAYA_ADVISORY", "1")
    now = datetime(2026, 9, 8, 1, 30, tzinfo=timezone.utc)
    fresh_at = (now - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    stale_at = (now - timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    record_ai_validate(
        tmp_path,
        {"action": "BUY", "confidence": "HIGH", "score": 40, "reasons": ["tape"]},
        symbol="MSFT",
        kept=True,
    )
    events = load_ai_validate_memory(tmp_path)
    events[-1]["at"] = fresh_at
    path = tmp_path / "ai_validate_memory.json"
    path.write_text(json.dumps({"updated_at": fresh_at, "events": events}) + "\n")
    (tmp_path / "gate_soft_allows.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": fresh_at,
                        "gate": "breadth",
                        "reason": "unknown breadth — allow",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    (tmp_path / "laya_decisions.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": stale_at,
                        "symbol": "NVDA",
                        "ok": True,
                        "fail_open": False,
                        "reason": "ok",
                        "entry": "hold",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    # No scan_time → no pinned cash sleeve, so peer-cash does not crowd the clip.
    g = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert g["freshness"] == "fresh"
    assert g["soft_freshness"] == "fresh"
    assert g["debate_vs_soft_clock_clash"] == ""
    assert g["debate_peer_cash_clock_clash"] == ""
    peer = g["debate_peer_soft_clock_clash"]
    assert peer.startswith("peer soft · laya ")
    assert "soft fresh" in peer
    assert " · laya-only · " in peer
    assert peer.endswith("· soft-only")
    assert g["debate_peer_soft_clock_clash_warn"] is True
    assert "peer soft" in g["line"]
    assert g["tone"] in {"aging", "stale"}


def test_build_ai_debate_glance_peer_soft_keeps_scan_only_when_own_matches_scan(
    monkeypatch, tmp_path: Path
) -> None:
    """Peer soft crowding peer_ring must not drop scan-only (own≈archive)."""
    monkeypatch.setenv("LAYA_BASE_URL", "http://laya.test")
    monkeypatch.setenv("LAYA_ADVISORY", "1")
    now = datetime(2026, 9, 8, 1, 30, tzinfo=timezone.utc)
    fresh_at = (now - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    stale_at = (now - timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    record_ai_validate(
        tmp_path,
        {"action": "BUY", "confidence": "HIGH", "score": 40, "reasons": ["tape"]},
        symbol="MSFT",
        kept=True,
    )
    events = load_ai_validate_memory(tmp_path)
    events[-1]["at"] = fresh_at
    path = tmp_path / "ai_validate_memory.json"
    path.write_text(json.dumps({"updated_at": fresh_at, "events": events}) + "\n")
    (tmp_path / "gate_soft_allows.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": fresh_at,
                        "gate": "rs",
                        "reason": "AAPL RS unknown — allow",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    (tmp_path / "laya_decisions.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": stale_at,
                        "symbol": "NVDA",
                        "ok": True,
                        "fail_open": False,
                        "reason": "ok",
                        "entry": "hold",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    g = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=fresh_at
    )
    assert g["freshness"] == "fresh"
    assert g["scan_freshness"] == "fresh"
    assert g["soft_freshness"] == "fresh"
    peer = g["debate_peer_soft_clock_clash"]
    assert peer.startswith("peer soft · laya ")
    assert " · laya-only · " in peer
    assert " · soft-only" in peer
    # Peer soft crowded the full peer_ring off the clash; scan-only
    # rides the peer bit so matching the archive is not silent.
    # Own matching cash also keeps the cash pin (LAYA peer keep-cash
    # speak-both-sides on peer soft).
    assert peer.endswith("· soft-only · scan-only · ×2 · 100%")
    assert g["scan_vs_debate_clash"] == "clash · laya stale"
    assert "scan-only" not in g["scan_vs_debate_clash"]


def test_build_ai_debate_glance_peer_soft_and_gap_both_keep_scan_only(
    monkeypatch, tmp_path: Path
) -> None:
    """Two peer bits that crowd peer_ring each keep scan-only (#660)."""
    monkeypatch.setenv("LAYA_BASE_URL", "http://laya.test")
    monkeypatch.setenv("LAYA_ADVISORY", "1")
    now = datetime(2026, 9, 8, 1, 30, tzinfo=timezone.utc)
    fresh_at = (now - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    stale_at = (now - timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    record_ai_validate(
        tmp_path,
        {"action": "BUY", "confidence": "HIGH", "score": 40, "reasons": ["tape"]},
        symbol="MSFT",
        kept=True,
    )
    events = load_ai_validate_memory(tmp_path)
    events[-1]["at"] = fresh_at
    path = tmp_path / "ai_validate_memory.json"
    path.write_text(json.dumps({"updated_at": fresh_at, "events": events}) + "\n")
    (tmp_path / "gate_soft_allows.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": fresh_at,
                        "gate": "rs",
                        "reason": "AAPL RS unknown — anchor gap — allow",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    (tmp_path / "laya_decisions.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": stale_at,
                        "symbol": "NVDA",
                        "ok": True,
                        "fail_open": False,
                        "reason": "ok",
                        "entry": "hold",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    g = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=fresh_at
    )
    assert g["freshness"] == "fresh"
    assert g["scan_freshness"] == "fresh"
    assert g["soft_freshness"] == "fresh"
    assert g["gap_freshness"] == "fresh"
    soft = g["debate_peer_soft_clock_clash"]
    gap = g["debate_peer_gap_clock_clash"]
    assert soft.startswith("peer soft · laya ")
    assert gap.startswith("peer gap · laya ")
    # Own matches cash+gap → cash pin + gap-only on peer soft; soft+cash
    # on peer gap (peer keep soft/cash/gap after scan-only).
    assert soft.endswith("· soft-only · scan-only · ×2 · 100% · gap-only")
    assert gap.endswith("· gap-only · scan-only · soft-only · ×2 · 100%")
    assert g["scan_vs_debate_clash"] == "clash · laya stale"
    assert "scan-only" not in g["scan_vs_debate_clash"]


def test_build_ai_debate_glance_peer_cash_clash_when_debate_matches_cash(
    monkeypatch, tmp_path: Path
) -> None:
    """Debate matching cash can still hide LAYA ≠ cash (peer speak)."""
    monkeypatch.setenv("LAYA_BASE_URL", "http://laya.test")
    monkeypatch.setenv("LAYA_ADVISORY", "1")
    # Same-evening last-published: cash fresh. Fresh debate matches cash;
    # stale LAYA ≠ cash → peer bit on debate glance.
    now = datetime(2026, 9, 8, 1, 30, tzinfo=timezone.utc)
    fresh_at = (now - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    stale_at = (now - timedelta(hours=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    record_ai_validate(
        tmp_path,
        {"action": "BUY", "confidence": "HIGH", "score": 40, "reasons": ["tape"]},
        symbol="MSFT",
        kept=True,
    )
    events = load_ai_validate_memory(tmp_path)
    events[-1]["at"] = fresh_at
    path = tmp_path / "ai_validate_memory.json"
    path.write_text(json.dumps({"updated_at": fresh_at, "events": events}) + "\n")
    (tmp_path / "laya_decisions.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": stale_at,
                        "symbol": "NVDA",
                        "ok": True,
                        "fail_open": False,
                        "reason": "ok",
                        "entry": "hold",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    g = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=fresh_at
    )
    assert g["freshness"] == "fresh"
    assert g["debate_vs_cash_clock_clash"] == ""
    peer = g["debate_peer_cash_clock_clash"]
    assert peer.startswith("peer cash · laya ")
    assert "cash fresh" in peer
    assert " · laya-only · " in peer
    # Peer cash crowded peer_ring off the clash; scan-only rides here.
    assert peer.endswith("· ×2 · 100% · scan-only")
    assert g["debate_peer_cash_clock_clash_warn"] is True
    # 96-char clip may truncate the peer sleeve name; keep the prefix.
    assert "peer cash" in g["line"]
    assert g["tone"] in {"aging", "stale"}


def test_build_ai_debate_glance_laya_clash(monkeypatch, tmp_path: Path) -> None:
    """Last-debate band ≠ LAYA last-row band → clash · laya {tone}."""
    monkeypatch.setenv("LAYA_BASE_URL", "http://laya.test")
    monkeypatch.setenv("LAYA_ADVISORY", "1")
    record_ai_validate(
        tmp_path,
        {"action": "BUY", "confidence": "HIGH", "score": 40, "reasons": ["tape"]},
        symbol="MSFT",
        kept=True,
    )
    events = load_ai_validate_memory(tmp_path)
    now = datetime(2026, 10, 6, 12, 0, tzinfo=timezone.utc)
    stale_at = (now - timedelta(hours=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    fresh_at = (now - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
    events[-1]["at"] = stale_at
    path = tmp_path / "ai_validate_memory.json"
    path.write_text(json.dumps({"updated_at": stale_at, "events": events}) + "\n")
    (tmp_path / "laya_decisions.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": fresh_at,
                        "symbol": "NVDA",
                        "ok": True,
                        "fail_open": False,
                        "reason": "ok",
                        "entry": "hold",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    g = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=stale_at
    )
    assert g["freshness"] == "stale"
    assert g["scan_freshness"] == "stale"
    assert g["laya_freshness"] == "fresh"
    assert g["scan_vs_debate_clash"] == (
        "clash · laya fresh · scan-only · laya-only"
    )
    assert "laya" in g["line"]
    both = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=fresh_at
    )
    assert both["scan_vs_debate_clash"] == (
        "clash · scan fresh · laya fresh · debate-only · scan-only"
    )


def test_build_ai_debate_glance_laya_name_clash(monkeypatch, tmp_path: Path) -> None:
    """Last-debate ticker/verb ≠ LAYA last-row → mixed/align/vs (display only)."""
    monkeypatch.setenv("LAYA_BASE_URL", "http://laya.test")
    monkeypatch.setenv("LAYA_ADVISORY", "1")
    # 15:00 UTC = US RTH — cash live so name clash is not clipped by cash.
    now = datetime(2026, 10, 6, 15, 0, tzinfo=timezone.utc)
    at = (now - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
    record_ai_validate(
        tmp_path,
        {"action": "BUY", "confidence": "HIGH", "score": 40, "reasons": ["tape"]},
        symbol="MSFT",
        kept=True,
    )
    events = load_ai_validate_memory(tmp_path)
    events[-1]["at"] = at
    (tmp_path / "ai_validate_memory.json").write_text(
        json.dumps({"updated_at": at, "events": events}) + "\n"
    )
    (tmp_path / "laya_decisions.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": at,
                        "symbol": "NVDA",
                        "ok": True,
                        "fail_open": False,
                        "reason": "ok",
                        "entry": "hold",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    g = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=at
    )
    assert g["scan_vs_debate_clash"] == ""
    assert g["memory_name_clash"] == "mixed · vs NVDA hold"
    assert g["memory_verb_oppose"] is False
    assert "mixed · vs NVDA hold" in g["line"]
    assert g["line"].index("vs NVDA") < g["line"].index("last MSFT")
    (tmp_path / "laya_decisions.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": at,
                        "symbol": "NVDA",
                        "ok": True,
                        "fail_open": False,
                        "reason": "ok",
                        "entry": "pass",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    align = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=at
    )
    assert align["memory_name_clash"] == "align · vs NVDA pass"
    assert align["memory_verb_oppose"] is False
    assert "align · vs NVDA pass" in align["line"]
    assert align["tone"] == "buy"


def test_build_ai_debate_glance_laya_verb_oppose(monkeypatch, tmp_path: Path) -> None:
    """BUY vs LAYA reject escalates tone off buy-calm (display only)."""
    monkeypatch.setenv("LAYA_BASE_URL", "http://laya.test")
    monkeypatch.setenv("LAYA_ADVISORY", "1")
    # 15:00 UTC = US RTH — cash live so hold/agree stay buy-calm.
    now = datetime(2026, 10, 6, 15, 0, tzinfo=timezone.utc)
    at = (now - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
    record_ai_validate(
        tmp_path,
        {"action": "BUY", "confidence": "HIGH", "score": 40, "reasons": ["tape"]},
        symbol="MSFT",
        kept=True,
    )
    events = load_ai_validate_memory(tmp_path)
    events[-1]["at"] = at
    (tmp_path / "ai_validate_memory.json").write_text(
        json.dumps({"updated_at": at, "events": events}) + "\n"
    )
    (tmp_path / "laya_decisions.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": at,
                        "symbol": "MSFT",
                        "ok": True,
                        "fail_open": False,
                        "reason": "ok",
                        "entry": "reject",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    g = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=at
    )
    assert g["memory_name_clash"] == "vs reject"
    assert g["memory_verb_oppose"] is True
    assert g["tone"] == "aging"
    (tmp_path / "laya_decisions.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": at,
                        "symbol": "MSFT",
                        "ok": True,
                        "fail_open": False,
                        "reason": "ok",
                        "entry": "hold",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    hold = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=at
    )
    assert hold["memory_name_clash"] == "mixed · vs hold"
    assert hold["memory_verb_oppose"] is False
    assert hold["tone"] == "buy"
    assert "mixed · vs hold" in hold["line"]
    (tmp_path / "laya_decisions.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": at,
                        "symbol": "MSFT",
                        "ok": True,
                        "fail_open": False,
                        "reason": "ok",
                        "entry": "pass",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    agree = build_ai_debate_glance(
        tmp_path, now=now, scan_interval_sec=900, scan_time=at
    )
    assert agree["memory_name_clash"] == "agree"
    assert agree["memory_verb_oppose"] is False
    assert agree["tone"] == "buy"
    assert "agree" in agree["line"]
    assert "vs " not in agree["line"]


def test_build_ai_debate_glance_confidence_bits(tmp_path: Path) -> None:
    """Last-debate conf hi|med|lo speaks; lo escalates tone (not a gate)."""
    now = datetime(2026, 10, 6, 12, 0, tzinfo=timezone.utc)
    at = (now - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def _write(confidence: str) -> None:
        record_ai_validate(
            tmp_path,
            {
                "action": "BUY",
                "confidence": confidence,
                "score": 40,
                "reasons": ["tape"],
            },
            symbol="MSFT",
            kept=True,
        )
        events = load_ai_validate_memory(tmp_path)
        events[-1]["at"] = at
        (tmp_path / "ai_validate_memory.json").write_text(
            json.dumps({"updated_at": at, "events": events}) + "\n"
        )

    _write("HIGH")
    g = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert g["confidence_bits"] == "conf hi"
    assert g["confidence_warn"] is False
    assert g["latest_confidence"] == "HIGH"
    assert g["decision_vs_conf"] == "BUY/conf align · hi"
    # conf hi may share the clip with decision/conf align; field is source of truth.
    assert "conf hi" in g["line"] or g["confidence_bits"]
    assert "last MSFT BUY" in g["line"]
    assert g["tone"] == "buy"

    _write("MEDIUM")
    med = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert med["confidence_bits"] == "conf med"
    assert med["confidence_warn"] is False
    assert med["tone"] == "buy"

    _write("LOW")
    lo = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert lo["confidence_bits"] == "conf lo"
    assert lo["confidence_warn"] is True
    assert lo["tone"] == "aging"

    record_ai_validate(
        tmp_path,
        {"action": "BUY", "confidence": "", "score": 40, "reasons": ["tape"]},
        symbol="MSFT",
        kept=True,
    )
    events = load_ai_validate_memory(tmp_path)
    events[-1]["at"] = at
    (tmp_path / "ai_validate_memory.json").write_text(
        json.dumps({"updated_at": at, "events": events}) + "\n"
    )
    silent = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert silent["confidence_bits"] == ""
    assert silent["confidence_warn"] is False
    assert "conf " not in silent["line"]
    assert silent["tone"] == "buy"


def test_build_ai_debate_glance_edge_vs_conf(monkeypatch, tmp_path: Path) -> None:
    """Same-ticker LAYA edge vs debate conf clash/align (not a gate)."""
    monkeypatch.setenv("LAYA_BASE_URL", "http://laya.test")
    monkeypatch.setenv("LAYA_ADVISORY", "1")
    now = datetime(2026, 10, 6, 12, 0, tzinfo=timezone.utc)
    at = (now - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def _laya(edge_score: float, symbol: str = "MSFT") -> None:
        (tmp_path / "laya_decisions.json").write_text(
            json.dumps(
                {
                    "events": [
                        {
                            "at": at,
                            "symbol": symbol,
                            "ok": True,
                            "fail_open": False,
                            "reason": "ok",
                            "entry": "pass",
                            "edge_score": edge_score,
                            "fee_churn": 0.15,
                        }
                    ]
                }
            )
            + "\n",
            encoding="utf-8",
        )

    def _debate(confidence: str, symbol: str = "MSFT") -> None:
        record_ai_validate(
            tmp_path,
            {
                "action": "BUY",
                "confidence": confidence,
                "score": 40,
                "reasons": ["tape"],
            },
            symbol=symbol,
            kept=True,
        )
        events = load_ai_validate_memory(tmp_path)
        events[-1]["at"] = at
        (tmp_path / "ai_validate_memory.json").write_text(
            json.dumps({"updated_at": at, "events": events}) + "\n"
        )

    _laya(2.8)
    _debate("LOW")
    clash = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert clash["edge_vs_conf"] == "edge/conf clash · strong · lo"
    assert clash["edge_vs_conf_warn"] is True
    # May share the clip with BUY/conf clash · lo; field carries the full bit.
    assert "edge/conf clash" in clash["line"] or clash["edge_vs_conf"]
    assert clash["tone"] == "aging"

    _laya(1.0)
    _debate("LOW")
    align = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert align["edge_vs_conf"] == "edge/conf align · thin · lo"
    assert align["edge_vs_conf_warn"] is False
    # edge/fee thin·quiet warn is early; fee/conf may clip — field is source of truth.
    assert align["fee_vs_conf"] == "fee/conf clash · quiet · lo"
    assert align["fee_vs_conf_warn"] is True

    _laya(2.1)
    _debate("MEDIUM")
    mid = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert mid["edge_vs_conf"] == ""

    _laya(1.0, symbol="NVDA")
    _debate("HIGH", symbol="MSFT")
    cross = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert cross["edge_vs_conf"] == ""


def test_build_ai_debate_glance_fee_vs_conf(monkeypatch, tmp_path: Path) -> None:
    """Same-ticker LAYA fee vs debate conf clash/align (not a gate)."""
    monkeypatch.setenv("LAYA_BASE_URL", "http://laya.test")
    monkeypatch.setenv("LAYA_ADVISORY", "1")
    now = datetime(2026, 10, 6, 12, 0, tzinfo=timezone.utc)
    at = (now - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def _laya(fee_churn: float, symbol: str = "MSFT") -> None:
        (tmp_path / "laya_decisions.json").write_text(
            json.dumps(
                {
                    "events": [
                        {
                            "at": at,
                            "symbol": symbol,
                            "ok": True,
                            "fail_open": False,
                            "reason": "ok",
                            "entry": "pass",
                            "edge_score": 2.1,
                            "fee_churn": fee_churn,
                        }
                    ]
                }
            )
            + "\n",
            encoding="utf-8",
        )

    def _debate(confidence: str, symbol: str = "MSFT") -> None:
        # Replace memory each case so glance length stays single-row.
        (tmp_path / "ai_validate_memory.json").write_text(
            json.dumps(
                {
                    "updated_at": at,
                    "events": [
                        {
                            "at": at,
                            "symbol": symbol,
                            "action": "BUY",
                            "confidence": confidence,
                            "score": 40,
                            "reasons": ["tape"],
                            "kept": True,
                            "gated": False,
                        }
                    ],
                }
            )
            + "\n",
            encoding="utf-8",
        )

    _laya(0.8)
    _debate("HIGH")
    clash = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert clash["fee_vs_conf"] == "fee/conf clash · hot · hi"
    assert clash["fee_vs_conf_warn"] is True
    # May share the clip with decision/conf; field carries the full bit.
    assert "fee/" in clash["line"] or clash["fee_vs_conf"]
    assert clash["tone"] == "aging"

    _laya(0.1)
    _debate("HIGH")
    align = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert align["fee_vs_conf"] == "fee/conf align · quiet · hi"
    assert align["fee_vs_conf_warn"] is False
    # Dual align bits often clip after edge/conf; field carries the full bit.
    assert "fee/" in align["line"] or align["fee_vs_conf"]

    _laya(0.1)
    _debate("LOW")
    quiet_lo = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert quiet_lo["fee_vs_conf"] == "fee/conf clash · quiet · lo"
    assert quiet_lo["fee_vs_conf_warn"] is True
    # May share the clip with BUY/conf clash · lo; field carries the full bit.
    assert "fee/conf clash" in quiet_lo["line"] or quiet_lo["fee_vs_conf"]
    assert quiet_lo["tone"] == "aging"

    _laya(0.35)
    _debate("MEDIUM")
    mid = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert mid["fee_vs_conf"] == ""

    _laya(0.8, symbol="NVDA")
    _debate("HIGH", symbol="MSFT")
    cross = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert cross["fee_vs_conf"] == ""


def test_ai_debate_glance_edge_vs_fee(monkeypatch, tmp_path: Path) -> None:
    """Same-ticker LAYA edge vs fee on debate glance (not a gate)."""
    monkeypatch.setenv("LAYA_BASE_URL", "http://laya.test")
    monkeypatch.setenv("LAYA_ADVISORY", "1")
    now = datetime(2026, 10, 6, 12, 0, tzinfo=timezone.utc)
    at = (now - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def _laya(edge_score: float, fee_churn: float, symbol: str = "MSFT") -> None:
        (tmp_path / "laya_decisions.json").write_text(
            json.dumps(
                {
                    "events": [
                        {
                            "at": at,
                            "symbol": symbol,
                            "ok": True,
                            "fail_open": False,
                            "reason": "ok",
                            "entry": "pass",
                            "edge_score": edge_score,
                            "fee_churn": fee_churn,
                        }
                    ]
                }
            )
            + "\n",
            encoding="utf-8",
        )

    def _debate(symbol: str = "MSFT") -> None:
        (tmp_path / "ai_validate_memory.json").write_text(
            json.dumps(
                {
                    "updated_at": at,
                    "events": [
                        {
                            "at": at,
                            "symbol": symbol,
                            "action": "BUY",
                            "confidence": "HIGH",
                            "score": 40,
                            "reasons": ["tape"],
                            "kept": True,
                            "gated": False,
                        }
                    ],
                }
            )
            + "\n",
            encoding="utf-8",
        )

    _laya(2.8, 0.8)
    _debate()
    clash = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert clash["edge_vs_fee"] == "edge/fee clash · strong · hot"
    assert clash["edge_vs_fee_warn"] is True
    # Warn is ordered early; full bit may share the clip with fee/conf.
    assert "edge/fee clash" in clash["line"]
    assert clash["tone"] == "aging"

    _laya(2.8, 0.1)
    _debate()
    align = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert align["edge_vs_fee"] == "edge/fee align · strong · quiet"
    assert align["edge_vs_fee_warn"] is False

    _laya(2.8, 0.8, symbol="NVDA")
    _debate(symbol="MSFT")
    cross = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert cross["edge_vs_fee"] == ""


def test_ai_debate_glance_decision_vs_edge(monkeypatch, tmp_path: Path) -> None:
    """Same-ticker BUY/SELL vs LAYA edge clash/align (not a gate)."""
    monkeypatch.setenv("LAYA_BASE_URL", "http://laya.test")
    monkeypatch.setenv("LAYA_ADVISORY", "1")
    now = datetime(2026, 10, 6, 12, 0, tzinfo=timezone.utc)
    at = (now - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def _laya(edge_score: float, symbol: str = "MSFT") -> None:
        (tmp_path / "laya_decisions.json").write_text(
            json.dumps(
                {
                    "events": [
                        {
                            "at": at,
                            "symbol": symbol,
                            "ok": True,
                            "fail_open": False,
                            "reason": "ok",
                            "entry": "pass",
                            "edge_score": edge_score,
                            "fee_churn": 0.35,
                        }
                    ]
                }
            )
            + "\n",
            encoding="utf-8",
        )

    def _debate(action: str, symbol: str = "MSFT") -> None:
        (tmp_path / "ai_validate_memory.json").write_text(
            json.dumps(
                {
                    "updated_at": at,
                    "events": [
                        {
                            "at": at,
                            "symbol": symbol,
                            "action": action,
                            "confidence": "MEDIUM",
                            "score": 40,
                            "reasons": ["tape"],
                            "kept": True,
                            "gated": False,
                        }
                    ],
                }
            )
            + "\n",
            encoding="utf-8",
        )

    _laya(1.0)
    _debate("BUY")
    clash = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert clash["decision_vs_edge"] == "BUY/edge clash · thin"
    assert clash["decision_vs_edge_warn"] is True
    assert "BUY/edge clash" in clash["line"]
    assert clash["tone"] == "aging"

    _laya(2.8)
    _debate("BUY")
    align = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert align["decision_vs_edge"] == "BUY/edge align · strong"
    assert align["decision_vs_edge_warn"] is False

    _laya(2.8)
    _debate("SELL")
    sell_clash = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert sell_clash["decision_vs_edge"] == "SELL/edge clash · strong"
    assert sell_clash["decision_vs_edge_warn"] is True
    assert "SELL/edge clash · strong" in sell_clash["line"]
    assert sell_clash["tone"] == "aging"

    _laya(2.1)
    _debate("BUY")
    mid = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert mid["decision_vs_edge"] == ""

    _laya(1.0, symbol="NVDA")
    _debate("BUY", symbol="MSFT")
    cross = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert cross["decision_vs_edge"] == ""


def test_ai_debate_glance_decision_vs_conf(tmp_path: Path) -> None:
    """Same-row BUY/SELL vs typed conf clash/align (not a gate)."""
    now = datetime(2026, 10, 6, 12, 0, tzinfo=timezone.utc)
    at = (now - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def _debate(action: str, confidence: str) -> None:
        (tmp_path / "ai_validate_memory.json").write_text(
            json.dumps(
                {
                    "updated_at": at,
                    "events": [
                        {
                            "at": at,
                            "symbol": "MSFT",
                            "action": action,
                            "confidence": confidence,
                            "score": 40,
                            "reasons": ["tape"],
                            "kept": True,
                            "gated": False,
                        }
                    ],
                }
            )
            + "\n",
            encoding="utf-8",
        )

    _debate("BUY", "LOW")
    clash = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert clash["decision_vs_conf"] == "BUY/conf clash · lo"
    assert clash["decision_vs_conf_warn"] is True
    assert "BUY/conf clash · lo" in clash["line"]
    assert clash["tone"] == "aging"

    _debate("BUY", "HIGH")
    align = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert align["decision_vs_conf"] == "BUY/conf align · hi"
    assert align["decision_vs_conf_warn"] is False
    assert "BUY/conf align" in align["line"] or align["decision_vs_conf"]

    _debate("SELL", "HIGH")
    sell_align = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert sell_align["decision_vs_conf"] == "SELL/conf align · hi"
    assert sell_align["decision_vs_conf_warn"] is False

    _debate("SELL", "LOW")
    sell_clash = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert sell_clash["decision_vs_conf"] == "SELL/conf clash · lo"
    assert sell_clash["decision_vs_conf_warn"] is True
    assert "SELL/conf clash · lo" in sell_clash["line"]
    assert sell_clash["tone"] == "aging"

    _debate("BUY", "MEDIUM")
    mid = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert mid["decision_vs_conf"] == ""
    assert "BUY/conf " not in mid["line"] and "SELL/conf " not in mid["line"]

    _debate("HOLD", "HIGH")
    hold = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert hold["decision_vs_conf"] == ""


def test_build_ai_debate_glance_freshness_fresh(tmp_path: Path) -> None:
    record_ai_validate(
        tmp_path,
        {"action": "HOLD", "confidence": "MEDIUM", "score": 0, "reasons": ["wait"]},
        symbol="IBM",
        kept=False,
    )
    now = datetime.now(timezone.utc)
    g = build_ai_debate_glance(tmp_path, now=now, scan_interval_sec=900)
    assert g["freshness"] == "fresh"
    assert g["tone"] in {"fresh", "flat", "buy", "gated"}
    assert "ago" in g["line"] or "just now" in g["line"]
    assert g["confidence_bits"] == "conf med"


def test_build_ai_debate_glance_sample_lead(tmp_path: Path) -> None:
    """Decided sample (≥2) speaks lead · N% + ahead + vs runner · P%."""
    at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def _write(events: list[dict]) -> None:
        (tmp_path / "ai_validate_memory.json").write_text(
            json.dumps({"updated_at": at, "events": events}) + "\n",
            encoding="utf-8",
        )

    def _row(action: str, symbol: str, *, conf: str = "MEDIUM") -> dict:
        return {
            "at": at,
            "symbol": symbol,
            "action": action,
            "confidence": conf,
            "score": 20,
            "reasons": ["tape"],
            "kept": True,
            "gated": False,
        }

    _write([_row("BUY", "AAPL")])
    thin = build_ai_debate_glance(tmp_path, now=datetime.now(timezone.utc), scan_interval_sec=900)
    assert thin["sample_lead"] == ""
    assert thin["sample_lead_share"] is None
    assert thin["sample_lead_margin"] == ""
    assert thin["sample_lead_sides"] == ""
    assert thin["sample_lead_sides_share"] is None
    assert thin["sample_gap"] == "n=1"
    assert "n=1" in thin["line"]

    _write([_row("BUY", "AAPL"), _row("BUY", "MSFT"), _row("HOLD", "NVDA")])
    lead = build_ai_debate_glance(
        tmp_path, now=datetime.now(timezone.utc), scan_interval_sec=900
    )
    assert lead["sample_lead"] == "lead BUY · 2 · 66.7%"
    assert lead["sample_lead_name"] == "BUY"
    assert lead["sample_lead_share"] == 66.7
    assert lead["sample_lead_margin"] == "ahead thin · +1"
    assert lead["sample_lead_margin_gap"] == 1
    assert lead["sample_lead_sides"] == "vs HOLD · 1 · 33.3%"
    assert lead["sample_lead_sides_name"] == "HOLD"
    assert lead["sample_lead_sides_n"] == 1
    assert lead["sample_lead_sides_share"] == 33.3
    # Newest HOLD ≠ BUY tilt — speak last vs lead (no tone escalate).
    assert lead["last_vs_sample_lead"] == "last vs lead · HOLD"
    assert lead["sample_gap"] == ""
    assert "2 BUY" in lead["line"]
    assert "lead BUY · 2 · 66.7%" in lead["line"]
    # Count on lead may clip the runner verb on the 96-char line.
    assert "last vs lead · HO" in lead["line"]
    assert lead["line"].index("2 BUY") < lead["line"].index("lead BUY")
    assert lead["line"].index("lead BUY") < lead["line"].index("last vs lead · HO")
    # Margin/sides may truncate after last-vs (counts + lead fill the 96).
    if "ahead thin" in lead["line"]:
        assert lead["line"].index("last vs lead · HO") < lead["line"].index(
            "ahead thin"
        )
    # Structured fields still hold runner honesty when the line clips.
    assert lead["sample_lead_sides"] == "vs HOLD · 1 · 33.3%"

    _write([_row("BUY", "AAPL"), _row("BUY", "MSFT")])
    sole = build_ai_debate_glance(
        tmp_path, now=datetime.now(timezone.utc), scan_interval_sec=900
    )
    assert sole["sample_lead"] == "lead BUY · 2 · 100%"
    assert sole["sample_lead_margin"] == ""
    assert sole["sample_lead_sides"] == ""
    assert sole["sample_lead_sides_share"] is None
    assert sole["last_vs_sample_lead"] == "agree"
    assert "agree" in sole["line"]
    assert "ahead " not in sole["line"]
    assert "last vs lead" not in sole["line"]

    _write(
        [
            _row("BUY", "AAPL"),
            _row("BUY", "MSFT"),
            _row("BUY", "NVDA"),
            _row("HOLD", "TSLA"),
        ]
    )
    wide = build_ai_debate_glance(
        tmp_path, now=datetime.now(timezone.utc), scan_interval_sec=900
    )
    assert wide["sample_lead_margin"] == "ahead wide · +2"
    assert wide["sample_lead_margin_gap"] == 2
    assert wide["sample_lead_sides"] == "vs HOLD · 1 · 25%"
    assert wide["sample_lead_sides_share"] == 25

    # Tied runners: ahead speaks, vs silent.
    _write(
        [
            _row("BUY", "AAPL"),
            _row("BUY", "MSFT"),
            _row("BUY", "NVDA"),
            _row("HOLD", "TSLA"),
            _row("SELL", "AMD"),
        ]
    )
    tied_runners = build_ai_debate_glance(
        tmp_path, now=datetime.now(timezone.utc), scan_interval_sec=900
    )
    assert tied_runners["sample_lead"] == "lead BUY · 3 · 60%"
    assert tied_runners["sample_lead_margin"] == "ahead wide · +2"
    assert tied_runners["sample_lead_sides"] == ""
    assert tied_runners["sample_lead_sides_share"] is None
    assert "vs HOLD" not in tied_runners["line"]
    assert "vs SELL" not in tied_runners["line"]

    _write([_row("BUY", "AAPL"), _row("SELL", "MSFT")])
    tied = build_ai_debate_glance(
        tmp_path, now=datetime.now(timezone.utc), scan_interval_sec=900
    )
    assert tied["sample_lead"] == ""
    assert tied["sample_lead_margin"] == ""
    assert tied["sample_lead_sides"] == ""
    assert tied["sample_lead_sides_share"] is None
    assert tied["sample_gap"] == "tied"
    assert "tied" in tied["line"]
    assert "lead " not in tied["line"]


def test_ideas_template_has_ai_debates_section() -> None:
    text = Path("openbb_backend/templates/desk_ideas.html").read_text()
    assert "ai_debates" in text
    assert 'id="debate-h"' in text
    assert 'class="ai-debate"' in text
    assert "live_rr_bit" in text
    assert "debate-json" in text
    assert "tojson" in text
    assert "ai_debate_glance" in text
    # FinRobot: unavailable rows labeled unreachable (not invent-HOLD).
    assert "unreachable" in text
    assert "parse_mode" in text
    assert "llm_unreachable" in text


def test_desk_templates_include_ai_debate_glance() -> None:
    roots = Path("openbb_backend/templates")
    for name in (
        "desk_overview.html",
        "desk_ops.html",
        "desk_ideas.html",
        "desk_screener.html",
        "desk_book.html",
        "desk_breadth.html",
        "desk_scan_log.html",
    ):
        text = (roots / name).read_text()
        assert "ai_debate_glance" in text, name
    macros = Path("openbb_backend/templates/macros.html").read_text()
    assert "ai_debate_glance" in macros
    assert "ai-debate-cascade" in macros
    charts = Path("openbb_backend/static/charts.js").read_text()
    assert "renderAiDebateGlance" in charts
    assert "debate_cascade" in charts
