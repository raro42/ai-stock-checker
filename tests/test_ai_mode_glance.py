"""AI mode + multi-role policy glance (display only)."""

from __future__ import annotations

from openbb_backend.charts import load_chart_payload
from openbb_backend.desk import (
    AI_MODE_GLANCE_MODEL_MAX,
    AI_MODE_LINE_CHARS,
    _clip_ai_mode_glance_model,
    _clip_ai_mode_line,
    _coerce_ai_mode_line_chars,
    build_ai_mode_glance,
    load_desk_snapshot,
)


def test_ai_mode_glance_empty_input() -> None:
    empty = build_ai_mode_glance(None)
    assert empty["ready"] is False
    assert empty["defensive_exits_live"] is False
    assert build_ai_mode_glance("x")["ready"] is False  # type: ignore[arg-type]


def test_ai_mode_glance_off() -> None:
    g = build_ai_mode_glance(
        {"ai_mode": "off", "ai_model": "gemma4:latest", "ai_multi_role": True}
    )
    assert g["ready"] is True
    assert g["tone"] == "off"
    assert g["ai_mode"] == "off"
    assert "rules only" in g["line"]
    assert "multi-role on" in g["line"]
    assert g["defensive_exits_live"] is False
    assert "TP/SL" not in g["line"]


def test_ai_mode_glance_unreachable_finrobot_class() -> None:
    """FinRobot llm_probe: validate + dead endpoint speaks unreachable · connect.

    Bare class also speaks ``last known`` so memory cannot look like a live
    probe; with ``llm_unreachable_at`` also age + fresh|aging|stale.
    """
    g = build_ai_mode_glance(
        {
            "ai_mode": "validate",
            "ai_model": "gemma4:latest",
            "ai_multi_role": True,
            "llm_unreachable": "connect",
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert "unreachable · connect" in g["line"]
    assert "last known" in g["line"]
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert g["llm_unreachable"] == "connect"
    assert g["llm_unreachable_freshness"] == ""
    # Stamp age → RyanJHamby fresh/aging/stale (scan freshness peer).
    from datetime import datetime, timezone

    at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    g_at = build_ai_mode_glance(
        {
            "ai_mode": "validate",
            "ai_model": "gemma4:latest",
            "ai_multi_role": True,
            "llm_unreachable": "timeout",
            "llm_unreachable_at": at,
        }
    )
    assert "unreachable · timeout" in g_at["line"]
    assert "last known" in g_at["line"]
    assert g_at["llm_unreachable_at"] == at
    assert g_at["llm_unreachable_freshness"] == "fresh"
    assert g_at["llm_unreachable_age_label"]
    # Bool refuse — True must not invent unreachable · true
    g_bool = build_ai_mode_glance(
        {
            "ai_mode": "validate",
            "ai_model": "gemma4:latest",
            "llm_unreachable": True,
        }
    )
    assert "unreachable" not in g_bool["line"]
    g_partial = build_ai_mode_glance(
        {
            "ai_mode": "validate",
            "ai_model": "gemma4:latest",
            "ai_multi_role": False,
            "llm_last_timeout": "timeout",
            "llm_last_timeout_at": at,
            "llm_pass_ok": 4,
            "llm_pass_n": 5,
        }
    )
    assert g_partial["tone"] == "warn"
    assert "last timeout · 4/5 ok" in g_partial["line"]
    assert "unreachable" not in g_partial["line"]
    assert g_partial["llm_unreachable"] == ""
    assert g_partial["llm_last_timeout"] == "timeout"
    g_partial_bool = build_ai_mode_glance(
        {
            "ai_mode": "validate",
            "llm_last_timeout": True,
            "llm_pass_ok": True,
            "llm_pass_n": True,
        }
    )
    assert "last timeout" not in g_partial_bool["line"]
    assert "unreachable" not in g_partial_bool["line"]
    # off stays quiet even with a stale probe code
    g_off = build_ai_mode_glance(
        {"ai_mode": "off", "llm_unreachable": "connect"}
    )
    assert "unreachable" not in g_off["line"]
    assert g_off["defensive_exits_live"] is False
    assert "TP/SL" not in g_off["line"]


def test_ai_mode_glance_validate() -> None:
    g = build_ai_mode_glance(
        {
            "ai_mode": "validate",
            "ai_model": "qwen3.5:9b",
            "ai_multi_role": False,
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "validate"
    assert "validate" in g["line"]
    assert "qwen3.5:9b" in g["line"]
    assert "multi-role off" in g["line"]
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert g["line"].count("TP/SL live") == 1


def test_ai_mode_glance_full() -> None:
    g = build_ai_mode_glance(
        {"ai_mode": "full", "ai_model": "gemma4:latest", "ai_multi_role": True}
    )
    assert g["ready"] is True
    assert g["tone"] == "full"
    assert "full" in g["line"]
    assert "gemma4:latest" in g["line"]
    assert g["ai_multi_role"] is True
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert g["line"].count("TP/SL live") == 1


def test_ai_mode_glance_preserve_defensive() -> None:
    """LLM path ≠ freeze — speak TP/SL live (tradermonty peer). Off stays calm."""
    validate = build_ai_mode_glance(
        {"ai_mode": "validate", "ai_model": "gemma4:latest", "ai_multi_role": True}
    )
    assert validate["defensive_exits_live"] is True
    assert validate["line"].startswith("TP/SL live")
    thin = build_ai_mode_glance(
        {"ai_mode": "validate", "ai_model": "gemma4:latest"}, line_n=20
    )
    assert thin["defensive_exits_live"] is True
    assert thin["line"].startswith("TP/SL live")
    assert len(thin["line"]) == 20
    full = build_ai_mode_glance({"ai_mode": "full", "ai_model": "gemma4:latest"})
    assert full["defensive_exits_live"] is True
    assert full["line"].startswith("TP/SL live")
    off = build_ai_mode_glance({"ai_mode": "off"})
    assert off["defensive_exits_live"] is False
    assert "TP/SL" not in off["line"]


def test_ai_mode_glance_keeps_last_known_with_tp_sl() -> None:
    """Prefix must not clip last-known freshness off the default strip."""
    from datetime import datetime, timezone

    at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    g = build_ai_mode_glance(
        {
            "ai_mode": "validate",
            "ai_model": "gemma4:latest",
            "ai_multi_role": True,
            "llm_unreachable": "not_found",
            "llm_unreachable_at": at,
        }
    )
    assert g["line"].startswith("TP/SL live")
    assert "unreachable · not_found" in g["line"]
    assert "last known" in g["line"]
    assert g["llm_unreachable_freshness"] == "fresh"
    assert "fresh" in g["line"]
    assert "…" not in g["line"]
    assert len(g["line"]) <= AI_MODE_LINE_CHARS


def test_ai_mode_glance_refuses_bool_model_ceiling() -> None:
    """True→1 must not invent a one-char model strip via model[:True]."""
    long = "org/ai_mode_model_" + ("m" * 40)
    basename = long.split("/")[-1]
    clipped = basename[: AI_MODE_GLANCE_MODEL_MAX - 1] + "…"
    assert _clip_ai_mode_glance_model(long, True) == clipped
    assert _clip_ai_mode_glance_model(long, False) == clipped
    assert clipped != "a…"
    assert _clip_ai_mode_glance_model(long, 8) == basename[:7] + "…"

    runtime = {
        "ai_mode": "validate",
        "ai_model": long,
        "ai_multi_role": True,
    }
    g_true = build_ai_mode_glance(runtime, model_n=True)
    assert g_true["ready"] is True
    assert g_true["model_short"] == clipped
    assert clipped in g_true["line"]
    g_false = build_ai_mode_glance(runtime, model_n=False)
    assert g_false["model_short"] == clipped
    g_short = build_ai_mode_glance(runtime, model_n=8)
    assert g_short["model_short"] == basename[:7] + "…"
    assert len(g_short["model_short"]) == 8


def test_coerce_ai_mode_line_chars_refuses_bool() -> None:
    """True→1 must not invent a one-char AI-mode strip; False must not wipe."""
    assert _coerce_ai_mode_line_chars(True) == AI_MODE_LINE_CHARS
    assert _coerce_ai_mode_line_chars(False) == AI_MODE_LINE_CHARS
    assert _coerce_ai_mode_line_chars(0) == AI_MODE_LINE_CHARS
    assert _coerce_ai_mode_line_chars(None) == AI_MODE_LINE_CHARS
    assert _coerce_ai_mode_line_chars(40) == 40


def test_clip_ai_mode_line_refuses_bool_ceiling() -> None:
    """True→1 must not invent line[:True]; False must not wipe via [:False]."""
    long = "x" * 160
    assert len(long) > AI_MODE_LINE_CHARS
    default = _clip_ai_mode_line(long)
    assert len(default) == AI_MODE_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: AI_MODE_LINE_CHARS - 1] + "…"
    assert _clip_ai_mode_line(long, True) == default
    assert _clip_ai_mode_line(long, False) == default
    assert _clip_ai_mode_line(long, 0) == default
    thin = _clip_ai_mode_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12


def test_ai_mode_glance_refuses_bool_line_ceiling() -> None:
    """line_n=True must not invent a one-char strip; False must not wipe."""
    runtime = {
        "ai_mode": "validate",
        "ai_model": "gemma4:latest",
        "ai_multi_role": True,
    }
    g = build_ai_mode_glance(runtime)
    g_bool = build_ai_mode_glance(runtime, line_n=True)
    g_false = build_ai_mode_glance(runtime, line_n=False)
    assert g_bool["line"] == g["line"]
    assert g_false["line"] == g["line"]
    assert len(g["line"]) <= AI_MODE_LINE_CHARS
    g_short = build_ai_mode_glance(runtime, line_n=12)
    assert len(g_short["line"]) == 12
    assert g_short["line"].endswith("…")
    assert g_short["line"].startswith("TP/SL live")


def test_ai_mode_glance_in_snapshot(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    g = snap["ai_mode_glance"]
    assert g["ready"] is True
    assert g["ai_mode"] in {"off", "validate", "full"}
    assert "multi-role" in g["line"]


def test_ai_mode_glance_snapshot_last_known_unreachable(
    tmp_path, monkeypatch
) -> None:
    """FinRobot: Ops runtime stamps last-known classify from AI memory.

    No live probe — validate memory unavailable → glance ``unreachable ·
    connect``; ai_mode=off stays quiet. Runtime view reads ``DATA_DIR``.
    """
    import json

    from stock_checker.ai_validate_memory import record_ai_validate

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    (tmp_path / "trader_config.json").write_text(
        json.dumps({"ai_mode": "validate", "ai_model": "gemma4:latest"}),
        encoding="utf-8",
    )
    record_ai_validate(
        tmp_path,
        {
            "action": "HOLD",
            "parse_mode": "unavailable",
            "llm_unreachable": "connect",
            "reasons": ["ollama_error:connect"],
        },
        symbol="AAPL",
        kept=True,
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["runtime"]["llm_unreachable"] == "connect"
    assert snap["runtime"]["llm_unreachable_at"]
    g = snap["ai_mode_glance"]
    assert g["tone"] == "warn"
    assert "unreachable · connect" in g["line"]
    assert "last known" in g["line"]
    assert g["llm_unreachable_freshness"] in {"fresh", "aging", "stale"}

    # Off mode must not surface last-known (rules-only path).
    (tmp_path / "trader_config.json").write_text(
        json.dumps({"ai_mode": "off"}),
        encoding="utf-8",
    )
    snap_off = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap_off["runtime"]["llm_unreachable"] == ""
    assert snap_off["runtime"]["llm_unreachable_at"] == ""
    assert "unreachable" not in snap_off["ai_mode_glance"]["line"]


def test_ai_mode_glance_snapshot_last_name_timeout_not_unreachable(
    tmp_path, monkeypatch
) -> None:
    """Same-pass successes keep Ops from calling a last timeout unreachable."""
    import json

    from stock_checker.ai_validate_memory import record_ai_validate

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    (tmp_path / "trader_config.json").write_text(
        json.dumps({"ai_mode": "validate", "ai_model": "gemma4:latest"}),
        encoding="utf-8",
    )
    record_ai_validate(
        tmp_path,
        {
            "action": "HOLD",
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
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["runtime"]["llm_unreachable"] == ""
    assert snap["runtime"]["llm_last_timeout"] == "timeout"
    assert snap["runtime"]["llm_pass_ok"] == 1
    assert snap["runtime"]["llm_pass_n"] == 2
    g = snap["ai_mode_glance"]
    assert "last timeout · 1/2 ok" in g["line"]
    assert "unreachable" not in g["line"]


def test_ai_mode_glance_in_chart_payload(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    g = load_chart_payload(tmp_path)["ai_mode_glance"]
    assert g["ready"] is True
    assert g["ai_mode"] in {"off", "validate", "full"}
    assert "multi-role" in g["line"]


def test_ai_mode_glance_chart_payload_last_known_unreachable(
    tmp_path, monkeypatch
) -> None:
    """FinRobot: Charts speaks last-known LLM class (Ops/health peer).

    Config-only Charts glance hid a dead Ollama while desk Ops /
    ``/health`` / ``/portfolio_markdown`` already named unreachable.
    Shared root memory only — Mode A ``?account=`` does not fork AI.
    ``ai_mode=off`` stays quiet. Display only — not a gate.
    """
    import json

    from stock_checker.ai_validate_memory import record_ai_validate

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    (tmp_path / "trader_config.json").write_text(
        json.dumps({"ai_mode": "validate", "ai_model": "gemma4:latest"}),
        encoding="utf-8",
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
    g = load_chart_payload(tmp_path)["ai_mode_glance"]
    assert g["tone"] == "warn"
    assert "unreachable · timeout" in g["line"]
    assert "last known" in g["line"]
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert g["llm_unreachable"] == "timeout"
    assert g["llm_unreachable_freshness"] in {"fresh", "aging", "stale"}

    (tmp_path / "trader_config.json").write_text(
        json.dumps({"ai_mode": "off"}),
        encoding="utf-8",
    )
    g_off = load_chart_payload(tmp_path)["ai_mode_glance"]
    assert "unreachable" not in g_off["line"]
    assert g_off.get("llm_unreachable") in {"", None}
