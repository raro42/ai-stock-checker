"""Universe / Yahoo movers discovery glance (display only; cache age)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from openbb_backend.charts import load_chart_payload
from openbb_backend.desk import (
    UNIVERSE_DISCOVERY_FAIL_LINE_CHARS,
    UNIVERSE_DISCOVERY_LINE_CHARS,
    _clip_universe_discovery_fail_line,
    _clip_universe_discovery_line,
    _coerce_universe_discovery_fail_line_chars,
    _coerce_universe_discovery_line_chars,
    build_scan_log_universe_discovery_glance,
    build_universe_discovery_glance,
    load_desk_snapshot,
)
from stock_checker.yahoo_universe_discovery import (
    DEFAULT_MOVER_COUNT,
    DEFAULT_YAHOO_DISCOVERY_MAX_AGE_HOURS,
)


def test_coerce_universe_discovery_line_chars_refuses_bool() -> None:
    """True→1 must not invent a one-char Yahoo strip; False must not wipe."""
    assert (
        _coerce_universe_discovery_line_chars(True)
        == UNIVERSE_DISCOVERY_LINE_CHARS
    )
    assert (
        _coerce_universe_discovery_line_chars(False)
        == UNIVERSE_DISCOVERY_LINE_CHARS
    )
    assert (
        _coerce_universe_discovery_line_chars(0) == UNIVERSE_DISCOVERY_LINE_CHARS
    )
    assert (
        _coerce_universe_discovery_line_chars(None)
        == UNIVERSE_DISCOVERY_LINE_CHARS
    )
    assert _coerce_universe_discovery_line_chars(40) == 40


def test_coerce_universe_discovery_fail_line_chars_refuses_bool() -> None:
    """True→1 must not invent a one-char Yahoo-fail strip; False must not wipe."""
    assert (
        _coerce_universe_discovery_fail_line_chars(True)
        == UNIVERSE_DISCOVERY_FAIL_LINE_CHARS
    )
    assert (
        _coerce_universe_discovery_fail_line_chars(False)
        == UNIVERSE_DISCOVERY_FAIL_LINE_CHARS
    )
    assert (
        _coerce_universe_discovery_fail_line_chars(0)
        == UNIVERSE_DISCOVERY_FAIL_LINE_CHARS
    )
    assert (
        _coerce_universe_discovery_fail_line_chars(None)
        == UNIVERSE_DISCOVERY_FAIL_LINE_CHARS
    )
    assert _coerce_universe_discovery_fail_line_chars(40) == 40


def test_clip_universe_discovery_line_refuses_bool_ceiling() -> None:
    """True→1 must not invent line[:True]; False must not wipe via [:False]."""
    long = "x" * 200
    assert len(long) > UNIVERSE_DISCOVERY_LINE_CHARS
    default = _clip_universe_discovery_line(long)
    assert len(default) == UNIVERSE_DISCOVERY_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: UNIVERSE_DISCOVERY_LINE_CHARS - 1] + "…"
    assert _clip_universe_discovery_line(long, True) == default
    assert _clip_universe_discovery_line(long, False) == default
    assert _clip_universe_discovery_line(long, 0) == default
    thin = _clip_universe_discovery_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12


def test_clip_universe_discovery_fail_line_refuses_bool_ceiling() -> None:
    """True→1 must not invent fail line[:True]; False must not wipe."""
    long = "x" * 200
    assert len(long) > UNIVERSE_DISCOVERY_FAIL_LINE_CHARS
    default = _clip_universe_discovery_fail_line(long)
    assert len(default) == UNIVERSE_DISCOVERY_FAIL_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: UNIVERSE_DISCOVERY_FAIL_LINE_CHARS - 1] + "…"
    assert _clip_universe_discovery_fail_line(long, True) == default
    assert _clip_universe_discovery_fail_line(long, False) == default
    assert _clip_universe_discovery_fail_line(long, 0) == default
    thin = _clip_universe_discovery_fail_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12


def test_universe_discovery_glance_refuses_bool_line_ceiling(tmp_path) -> None:
    """line_n=True must not invent a one-char strip; False must not wipe."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps({"stocks": {}, "meta": {"last_yahoo_discovery": last}}),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    g_bool = build_universe_discovery_glance(tmp_path, now=now, line_n=True)
    g_false = build_universe_discovery_glance(tmp_path, now=now, line_n=False)
    assert g_bool["line"] == g["line"]
    assert g_false["line"] == g["line"]
    assert len(g["line"]) <= UNIVERSE_DISCOVERY_LINE_CHARS
    g_short = build_universe_discovery_glance(tmp_path, now=now, line_n=12)
    assert len(g_short["line"]) == 12
    assert g_short["line"].endswith("…")


def test_universe_discovery_glance_refuses_bool_fail_line_ceiling(
    tmp_path,
) -> None:
    """fail_line_n=True must not invent a one-char fail strip; False must not wipe."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {"AAPL": {}},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_discovery_status": "failed",
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    g_bool = build_universe_discovery_glance(
        tmp_path, now=now, fail_line_n=True
    )
    g_false = build_universe_discovery_glance(
        tmp_path, now=now, fail_line_n=False
    )
    assert "Yahoo fail" in (g.get("line") or "")
    assert g_bool["line"] == g["line"]
    assert g_false["line"] == g["line"]
    assert len(g["line"]) <= UNIVERSE_DISCOVERY_FAIL_LINE_CHARS
    g_short = build_universe_discovery_glance(
        tmp_path, now=now, fail_line_n=12
    )
    assert len(g_short["line"]) == 12
    assert g_short["line"].endswith("…")


def test_universe_discovery_glance_refuses_bool_meta_counts(tmp_path) -> None:
    """tradermonty #700/#655 + xang1234: True→1 must not invent +1 / 1 fail."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_added": True,
                    "last_yahoo_dropped": False,
                    "last_yahoo_screens_ok": True,
                    "last_yahoo_screens_failed": True,
                    "last_yahoo_claim_drops": True,
                    "last_yahoo_claim_live": True,
                    "yahoo_discovery_fail_streak": True,
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["last_yahoo_added"] is None
    assert g["last_yahoo_dropped"] is None
    assert g["last_yahoo_screens_ok"] is None
    assert g["last_yahoo_screens_failed"] is None
    assert g["last_yahoo_claim_drops"] == 0
    assert g["last_yahoo_claim_live"] == 0
    assert g["yahoo_fail_streak"] == 0
    # No invented +1 added / 1× streak / 1 claim on the primary clip.
    assert "+1" not in (g.get("line") or "")
    assert "1×" not in (g.get("line") or "")
    assert "1 claim" not in (g.get("line") or "")


def test_universe_discovery_glance_refuses_bool_max_age_hours(tmp_path) -> None:
    """int(True)→1 must not invent a 1h Universe rediscovery band."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    # 6h age is fresh under the real 24h throttle; under True→1h it would be stale.
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps({"stocks": {}, "meta": {"last_yahoo_discovery": last}}),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now, max_age_hours=True)
    assert g["max_age_hours"] == int(DEFAULT_YAHOO_DISCOVERY_MAX_AGE_HOURS)
    assert g["tone"] == "fresh"
    assert "stale" not in (g.get("line") or "")
    g_false = build_universe_discovery_glance(
        tmp_path, now=now, max_age_hours=False
    )
    assert g_false["max_age_hours"] == int(DEFAULT_YAHOO_DISCOVERY_MAX_AGE_HOURS)
    assert g_false["tone"] == "fresh"
    g_ok = build_universe_discovery_glance(tmp_path, now=now, max_age_hours=12)
    assert g_ok["max_age_hours"] == 12
    assert g_ok["tone"] == "fresh"


def test_universe_discovery_glance_never_run(tmp_path) -> None:
    g = build_universe_discovery_glance(tmp_path)
    assert g["ready"] is True
    assert g["tone"] == "stale"
    assert g["seed_freshness"] == "never"
    assert g["discovery_only"] is True
    assert g["auto_buy"] is False
    assert g["mover_count"] == int(DEFAULT_MOVER_COUNT)
    assert g["max_age_hours"] == int(DEFAULT_YAHOO_DISCOVERY_MAX_AGE_HOURS)
    assert g["age_label"] == "never"
    assert "cache never" in g["line"]
    assert "discovery-only" in g["line"]
    assert f"≤{DEFAULT_MOVER_COUNT}" in g["line"]
    assert g["defensive_exits_live"] is False
    assert "TP/SL live" not in g["line"]


def test_universe_discovery_glance_fresh_cache(tmp_path) -> None:
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {},
                "meta": {"last_yahoo_discovery": last, "last_yahoo_added": 2},
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["tone"] == "fresh"
    assert g["last_yahoo_added"] == 2
    assert g["last_yahoo_dropped"] is None
    assert "dropped" not in g["line"]
    assert g["age_sec"] == 6 * 3600
    assert g["yahoo_retry_due"] is False
    assert "cache 6h ago" in g["line"]
    assert "fresh" in g["line"]
    assert "retry due" not in g["line"]
    assert g["defensive_exits_live"] is False
    assert "TP/SL live" not in g["line"]


def test_universe_discovery_glance_aging_and_stale(tmp_path) -> None:
    now = datetime(2026, 9, 11, 12, 0, tzinfo=timezone.utc)
    aging_last = (now - timedelta(hours=30)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps({"meta": {"last_yahoo_discovery": aging_last}}),
        encoding="utf-8",
    )
    aging = build_universe_discovery_glance(tmp_path, now=now)
    assert aging["tone"] == "aging"
    assert "aging" in aging["line"]

    stale_last = (now - timedelta(hours=50)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps({"meta": {"last_yahoo_discovery": stale_last}}),
        encoding="utf-8",
    )
    stale = build_universe_discovery_glance(tmp_path, now=now)
    assert stale["tone"] == "stale"
    assert "stale" in stale["line"]


def test_universe_discovery_glance_yahoo_fail_reuses_seed(tmp_path) -> None:
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {"AAPL": {}},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_added": 2,
                    "last_yahoo_discovery_status": "failed",
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["tone"] == "warn"
    assert g["yahoo_failed"] is True
    assert g["yahoo_retry_due"] is True
    assert g["yahoo_fail_streak"] == 0
    assert g["age_label"]
    assert g["seed_freshness"] == "fresh"
    assert "Yahoo fail" in g["line"]
    assert "seed 6h ago · fresh" in g["line"]
    assert "retry due" in g["line"]
    assert "discovery-only" not in g["line"]
    assert g["last_yahoo_added"] == 2
    assert g["screens_bit"] == ""
    # First fail / missing streak: no N× chip (xang1234 #639).
    assert "×" not in g["line"]


def test_universe_discovery_glance_yahoo_fail_plan_retry_held(tmp_path) -> None:
    """FinRobot #119: plan → retry held · plan; due stays False (no auto-retry)."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    # Fail stamp older than default 1h backoff — plan still not due.
    fail = (now - timedelta(hours=2)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {"AAPL": {}},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_discovery_status": "failed",
                    "last_yahoo_discovery_fail": fail,
                    "last_yahoo_discovery_error": "plan",
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["yahoo_fail_error"] == "plan"
    assert g["yahoo_retry_due"] is False
    assert g["yahoo_retry_held_plan"] is True
    assert "retry held · plan" in g["line"]
    assert "retry held · plan" in g["line_core"]
    assert "retry due" not in g["line"]
    assert "retry due" not in g["line_core"]
    assert "retry in" not in g["line_core"]
    # Cooling plan also speaks held (not retry in …).
    cool_fail = (now - timedelta(minutes=15)).replace(tzinfo=None).isoformat()
    meta = json.loads((tmp_path / "stock_universe.json").read_text(encoding="utf-8"))
    meta["meta"]["last_yahoo_discovery_fail"] = cool_fail
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    cool = build_universe_discovery_glance(tmp_path, now=now)
    assert cool["yahoo_retry_held_plan"] is True
    assert "retry held · plan" in cool["line_core"]
    assert "retry in" not in cool["line_core"]
    # Non-plan fail still speaks retry due after backoff.
    meta["meta"]["last_yahoo_discovery_error"] = "http"
    meta["meta"]["last_yahoo_discovery_fail"] = fail
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    http = build_universe_discovery_glance(tmp_path, now=now)
    assert http["yahoo_fail_error"] == "http"
    assert http["yahoo_retry_due"] is True
    assert http["yahoo_retry_held_plan"] is False
    assert "retry due" in http["line_core"]
    assert "retry held · plan" not in http["line_core"]


def test_universe_discovery_glance_yahoo_fail_rate_auto_retries(tmp_path) -> None:
    """tradermonty #888: rate speaks rate and retries after backoff (≠ plan held)."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    fail = (now - timedelta(hours=2)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {"AAPL": {}},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_discovery_status": "failed",
                    "last_yahoo_discovery_fail": fail,
                    "last_yahoo_discovery_error": "rate",
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["yahoo_fail_error"] == "rate"
    assert g["yahoo_retry_due"] is True
    assert g["yahoo_retry_held_plan"] is False
    assert " · rate" in g["line_core"] or g["line_core"].endswith("rate")
    assert "retry due" in g["line_core"]
    assert "retry held · plan" not in g["line_core"]
    # Cooling rate still speaks remaining backoff (not plan-held).
    cool_fail = (now - timedelta(minutes=15)).replace(tzinfo=None).isoformat()
    meta = json.loads((tmp_path / "stock_universe.json").read_text(encoding="utf-8"))
    meta["meta"]["last_yahoo_discovery_fail"] = cool_fail
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    cool = build_universe_discovery_glance(tmp_path, now=now)
    assert cool["yahoo_fail_error"] == "rate"
    assert cool["yahoo_retry_held_plan"] is False
    assert cool["yahoo_retry_due"] is False
    assert "retry in" in cool["line_core"]
    assert "retry held · plan" not in cool["line_core"]


def test_universe_discovery_glance_yahoo_fail_error_class(tmp_path) -> None:
    """xang1234 #639: last-error class on core line (why ≠ N× alone)."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    fail = (now - timedelta(minutes=10)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {"AAPL": {}},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_discovery_status": "failed",
                    "last_yahoo_discovery_fail": fail,
                    "last_yahoo_discovery_error": "empty",
                    "yahoo_discovery_fail_streak": 2,
                    "last_yahoo_screens_ok": 0,
                    "last_yahoo_screens_failed": 3,
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["yahoo_fail_error"] == "empty"
    assert "Yahoo fail · empty · 0/3 · 2×" in g["line_core"]
    assert g["line_core"].index("empty") < g["line_core"].index("0/3")
    assert g["line_core"].index("0/3") < g["line_core"].index("2×")
    # N× owns streak/seed + streak/fail — error/* stays off the line.
    assert g["yahoo_fail_error_vs_seed"] == ""
    assert g["yahoo_fail_error_vs_fail"] == ""
    assert g["yahoo_fail_error_seed_vs_fail"] == ""
    assert g["yahoo_fail_error_vs_budget"] == ""
    assert g["yahoo_fail_error_seed_fail_vs_budget"] == ""
    assert "error/seed" not in g["line_core"]
    assert "error/fail" not in g["line_core"]
    assert "error seed/fail" not in g["line_core"]
    assert "error/budget" not in g["line_core"]
    # Junk class stays silent (allowlist).
    meta = json.loads((tmp_path / "stock_universe.json").read_text(encoding="utf-8"))
    meta["meta"]["last_yahoo_discovery_error"] = "DROP TABLE;"
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    junk = build_universe_discovery_glance(tmp_path, now=now)
    assert junk["yahoo_fail_error"] == ""
    assert "DROP" not in junk["line_core"]
    meta["meta"]["last_yahoo_discovery_error"] = "inflight"
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    held = build_universe_discovery_glance(tmp_path, now=now)
    assert held["yahoo_fail_error"] == "inflight"
    assert held["yahoo_fail_error_also"] == ""
    assert "Yahoo fail · inflight · 0/3 · 2×" in held["line_core"]


def test_universe_discovery_glance_empty_survivors_skip_fail_backoff(
    tmp_path,
) -> None:
    """xang1234 #847/#848: empty status ≠ Yahoo fail / fail-backoff remain."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    # Fresh success-age + recent preserved fail stamp (empty survivors).
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    fail = (now - timedelta(minutes=10)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {
                    "AAPL": {"sector": "yahoo_mover", "exchange": "US"},
                    "MSFT": {"sector": "yahoo_mover", "exchange": "US"},
                    "SAP.DE": {"sector": "curated", "exchange": "XETRA"},
                },
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_discovery_status": "empty",
                    "last_yahoo_discovery_fail": fail,
                    "last_yahoo_discovery_error": "empty",
                    "last_yahoo_prune_skipped": True,
                    "yahoo_discovery_fail_streak": 0,
                    "last_yahoo_screens_ok": 3,
                    "last_yahoo_screens_failed": 0,
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["yahoo_empty_survivors"] is True
    assert g["yahoo_failed"] is False
    assert g["yahoo_fail_error"] == ""
    assert g["yahoo_retry_due"] is False
    assert g["yahoo_retry_remain_sec"] is None
    assert g["yahoo_prior_movers"] == 2
    assert g["yahoo_prior_severity"] == "ok"
    assert g["yahoo_prior_warn"] is False
    # AAPL+MSFT movers → US-only (#860 market mix; absolute N hid venue).
    assert g["yahoo_prior_market"] == "US-only"
    assert g["yahoo_prior_market_pct"] == 100
    # 2 movers / 3 named → of book fat · 66.7% (absolute ok hid stale-heavy book).
    assert g["yahoo_universe_named"] == 3
    assert g["yahoo_prior_book_pct"] == 66.7
    assert g["yahoo_prior_book_severity"] == "fat"
    assert g["yahoo_prior_book_warn"] is True
    # Absolute ok hid of-book fat → keep vs book clash + Δ wide (fold; not line_core).
    # 66.7% keep − 33.3% rest → +33.4pp wide; clash + wide warns; Δ lead · keep;
    # size 66.7÷33.3 = 2× + named sides (lead name ≠ magnitude).
    assert g["yahoo_prior_vs_book"] == (
        "keep vs book clash · keep ok · book fat"
        " · Δ wide · +33.4pp · lean vs Δ align · wide"
        " · Δ lead · keep"
        " · Δ lead size · 2×"
        " · Δ lead size sides · keep 66.7% · rest 33.3%"
    )
    assert g["yahoo_prior_vs_book_delta_pp"] == 33.4
    assert g["yahoo_prior_vs_book_delta_severity"] == "wide"
    assert g["yahoo_prior_vs_book_lean_vs_delta"] == "align · wide"
    assert g["yahoo_prior_vs_book_lean_vs_delta_warn"] is True
    assert g["yahoo_prior_vs_book_delta_lead"] == "keep"
    assert g["yahoo_prior_vs_book_delta_lead_size"] == 2.0
    assert g["yahoo_prior_vs_book_delta_lead_size_louder_pct"] == 66.7
    assert g["yahoo_prior_vs_book_delta_lead_size_quieter_pct"] == 33.3
    assert g["yahoo_prior_vs_book_warn"] is True
    assert g["tone"] == "warn"
    assert "Yahoo fail" not in g["line_core"]
    assert g["yahoo_empty_coverage"] == "quiet"
    assert g["yahoo_empty_missing"] is None
    assert g["yahoo_empty_missing_n"] == 0
    assert g["yahoo_empty_missing_share_pct"] is None
    assert g["yahoo_empty_missing_share_severity"] is None
    assert g["yahoo_empty_missing_share_warn"] is False
    assert (
        "empty · 3/3 · keep prior · ok · 2 · US-only · of book fat · 66.7%"
        in g["line_core"]
    )
    assert "67%" not in g["line_core"]
    assert "keep vs book" not in g["line_core"]
    assert "Δ wide" not in g["line_core"]
    assert g["yahoo_prior_vs_book"] in g["line"]
    assert "partial · skip prune" not in g["line_core"]
    assert "retry in" not in g["line_core"]
    assert "retry due" not in g["line_core"]
    assert "held · not spent" not in g["line_core"]
    assert g["yahoo_fail_error_vs_budget"] == ""
    assert g["yahoo_fail_streak_vs_budget"] == ""
    # Stale success-age still speaks retry due (not fail-backoff remain).
    stale = (now - timedelta(hours=30)).replace(tzinfo=None).isoformat()
    meta = json.loads((tmp_path / "stock_universe.json").read_text(encoding="utf-8"))
    meta["meta"]["last_yahoo_discovery"] = stale
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    due = build_universe_discovery_glance(tmp_path, now=now)
    assert due["yahoo_empty_survivors"] is True
    assert due["yahoo_failed"] is False
    assert due["yahoo_fail_error"] == ""
    assert due["yahoo_retry_due"] is True
    assert due["yahoo_retry_remain_sec"] is None
    assert due["yahoo_prior_movers"] == 2
    assert due["yahoo_prior_severity"] == "ok"
    assert due["yahoo_empty_coverage"] == "quiet"
    assert due["yahoo_prior_vs_book"] == (
        "keep vs book clash · keep ok · book fat"
        " · Δ wide · +33.4pp · lean vs Δ align · wide"
        " · Δ lead · keep"
        " · Δ lead size · 2×"
        " · Δ lead size sides · keep 66.7% · rest 33.3%"
    )
    assert due["yahoo_prior_vs_book_delta_lead"] == "keep"
    assert due["yahoo_prior_vs_book_delta_lead_size"] == 2.0
    assert "Yahoo fail" not in due["line_core"]
    assert (
        "empty · 3/3 · keep prior · ok · 2 · US-only · of book fat · 66.7%"
        in due["line_core"]
    )
    assert due["yahoo_prior_vs_book"] in due["line"]
    assert "retry due" in due["line_core"]
    assert "retry in" not in due["line_core"]
    # Legacy disks stamped failed+empty+prune_skipped still leave the fail path.
    meta["meta"]["last_yahoo_discovery_status"] = "failed"
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    legacy = build_universe_discovery_glance(tmp_path, now=now)
    assert legacy["yahoo_empty_survivors"] is True
    assert legacy["yahoo_failed"] is False
    assert legacy["yahoo_empty_coverage"] == "quiet"
    assert "Yahoo fail" not in legacy["line_core"]
    assert (
        "empty · 3/3 · keep prior · ok · 2 · US-only · of book fat · 66.7%"
        in legacy["line_core"]
    )
    assert legacy["yahoo_prior_vs_book"] in legacy["line"]
    # Missing screens meta → incomplete (tradermonty #1012 / Screener peer);
    # never invent 0/0 as a quiet measured empty.
    del meta["meta"]["last_yahoo_screens_ok"]
    del meta["meta"]["last_yahoo_screens_failed"]
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    bare = build_universe_discovery_glance(tmp_path, now=now)
    assert bare["yahoo_empty_survivors"] is True
    assert bare["yahoo_empty_coverage"] == "incomplete"
    assert bare["yahoo_empty_missing"] == "ok · fail"
    assert bare["yahoo_empty_missing_n"] == 2
    assert bare["yahoo_empty_missing_share_pct"] == 100.0
    assert bare["yahoo_empty_missing_share_severity"] == "hot"
    assert bare["yahoo_empty_missing_share_warn"] is True
    # Screener / Mode A vs-present: both missing → 0 present · thin.
    assert bare["yahoo_empty_present_n"] == 0
    assert bare["yahoo_empty_present_share_pct"] == 0.0
    assert bare["yahoo_empty_present_share_severity"] == "thin"
    assert bare["yahoo_empty_present_share_warn"] is True
    assert bare["yahoo_empty_missing_vs_present"] == (
        "missing vs present align · hot|thin"
        " · Δ wide · +100pp · lean vs Δ align · wide"
        " · Δ lead · missing"
    )
    # Adverse align · hot|thin + Δ wide warns (lean alone stayed calm).
    assert bare["yahoo_empty_missing_vs_present_warn"] is True
    assert bare["yahoo_empty_missing_vs_present_delta_pp"] == 100.0
    assert bare["yahoo_empty_missing_vs_present_delta_severity"] == "wide"
    assert bare["yahoo_empty_missing_vs_present_lean_vs_delta"] == "align · wide"
    assert bare["yahoo_empty_missing_vs_present_lean_vs_delta_warn"] is True
    assert bare["yahoo_empty_missing_vs_present_delta_lead"] == "missing"
    assert bare["yahoo_prior_movers"] == 2
    assert bare["yahoo_prior_severity"] == "ok"
    assert bare["yahoo_prior_market"] == "US-only"
    assert bare["tone"] == "warn"
    # line_core clips ~128c; missing + vs-present must speak (keep prior /
    # of-book live in fields when the absolute strip is truncated).
    assert (
        "empty · incomplete · missing ok · fail · hot · 2/2"
        " · vs 0 present · thin · 0%"
        in bare["line_core"]
    )
    assert bare["yahoo_prior_movers"] == 2
    assert bare["yahoo_prior_vs_book"] in bare["line"]
    assert bare["yahoo_empty_missing_vs_present"] in bare["line"]
    assert "empty · 0/" not in bare["line_core"]
    assert "empty · 3/3" not in bare["line_core"]
    assert "empty · quiet" not in bare["line_core"]
    # Cold curated-only book speaks keep prior · cold · 0 (warn; not silent invent).
    meta["stocks"] = {"SAP.DE": {"sector": "curated", "exchange": "XETRA"}}
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    cold = build_universe_discovery_glance(tmp_path, now=now)
    assert cold["yahoo_empty_survivors"] is True
    assert cold["yahoo_empty_coverage"] == "incomplete"
    assert cold["yahoo_empty_present_n"] == 0
    assert cold["yahoo_empty_present_share_severity"] == "thin"
    assert cold["yahoo_empty_missing_vs_present"] == (
        "missing vs present align · hot|thin"
        " · Δ wide · +100pp · lean vs Δ align · wide"
        " · Δ lead · missing"
    )
    assert cold["yahoo_empty_missing_vs_present_delta_pp"] == 100.0
    assert cold["yahoo_empty_missing_vs_present_delta_lead"] == "missing"
    assert cold["yahoo_empty_missing_vs_present_warn"] is True
    assert cold["yahoo_prior_movers"] == 0
    assert cold["yahoo_prior_severity"] == "cold"
    assert cold["yahoo_prior_warn"] is True
    assert cold["yahoo_prior_market"] is None
    assert cold["yahoo_prior_book_pct"] is None
    assert cold["yahoo_prior_vs_book"] is None
    assert cold["yahoo_prior_vs_book_delta_pp"] is None
    assert cold["tone"] == "warn"
    assert (
        "empty · incomplete · missing ok · fail · hot · 2/2"
        " · vs 0 present · thin · 0%"
        in cold["line_core"]
    )
    assert cold["yahoo_prior_severity"] == "cold"
    assert cold["yahoo_prior_movers"] == 0
    assert "US-only" not in cold["line_core"]
    assert "of book" not in cold["line_core"]
    assert "keep vs book" not in cold["line"]
    assert cold["yahoo_empty_missing_vs_present"] in cold["line"]
    # Single-name preserve speaks thin · 1 + US-only + of book fat · 50% (1/2).
    meta["stocks"] = {
        "AAPL": {"sector": "yahoo_mover", "exchange": "US"},
        "SAP.DE": {"sector": "curated", "exchange": "XETRA"},
    }
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    thin = build_universe_discovery_glance(tmp_path, now=now)
    assert thin["yahoo_empty_survivors"] is True
    assert thin["yahoo_empty_coverage"] == "incomplete"
    assert thin["yahoo_empty_present_n"] == 0
    assert thin["yahoo_empty_present_share_severity"] == "thin"
    assert thin["yahoo_empty_missing_vs_present"] == (
        "missing vs present align · hot|thin"
        " · Δ wide · +100pp · lean vs Δ align · wide"
        " · Δ lead · missing"
    )
    assert thin["yahoo_empty_missing_vs_present_delta_lead"] == "missing"
    assert thin["yahoo_empty_missing_vs_present_delta_pp"] == 100.0
    assert thin["yahoo_empty_missing_vs_present_warn"] is True
    assert thin["yahoo_prior_movers"] == 1
    assert thin["yahoo_prior_severity"] == "thin"
    assert thin["yahoo_prior_warn"] is True
    assert thin["yahoo_prior_market"] == "US-only"
    assert thin["yahoo_prior_book_pct"] == 50
    assert thin["yahoo_prior_book_severity"] == "fat"
    assert thin["yahoo_prior_vs_book"] == (
        "keep vs book clash · keep thin · book fat"
        " · Δ thin · 0pp · lean vs Δ align · thin"
    )
    assert thin["yahoo_prior_vs_book_delta_pp"] == 0
    assert thin["yahoo_prior_vs_book_delta_severity"] == "thin"
    # 0pp Δ stays silent on lead (no invent keep|rest from a tied share).
    assert thin["yahoo_prior_vs_book_delta_lead"] is None
    assert thin["yahoo_prior_vs_book_delta_lead_size"] is None
    assert thin["yahoo_prior_vs_book_warn"] is True
    assert thin["tone"] == "warn"
    assert (
        "empty · incomplete · missing ok · fail · hot · 2/2"
        " · vs 0 present · thin · 0%"
        in thin["line_core"]
    )
    assert thin["yahoo_prior_severity"] == "thin"
    assert thin["yahoo_prior_movers"] == 1
    assert thin["yahoo_prior_vs_book"] in thin["line"]
    assert thin["yahoo_empty_missing_vs_present"] in thin["line"]
    assert "keep vs book" not in thin["line_core"]
    # Sole-Xetra preserve names Xetra-only (not a silent US movers day).
    meta["stocks"] = {
        "SAP.DE": {"sector": "yahoo_mover", "exchange": "XETRA"},
        "AAPL": {"sector": "curated", "exchange": "US"},
    }
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    xetra_only = build_universe_discovery_glance(tmp_path, now=now)
    assert xetra_only["yahoo_prior_movers"] == 1
    assert xetra_only["yahoo_empty_coverage"] == "incomplete"
    assert xetra_only["yahoo_empty_missing_share_severity"] == "hot"
    assert xetra_only["yahoo_prior_severity"] == "thin"
    assert xetra_only["yahoo_prior_market"] == "Xetra-only"
    assert xetra_only["yahoo_prior_market_pct"] == 100
    # 128-char clip may trim Xetra-only / keep prior; missing + vs-present speak.
    assert (
        "empty · incomplete · missing ok · fail · hot · 2/2"
        " · vs 0 present · thin · 0%"
        in xetra_only["line_core"]
    )
    assert xetra_only["yahoo_prior_severity"] == "thin"
    assert xetra_only["yahoo_prior_movers"] == 1
    assert "Xetra-only" in (
        xetra_only["line_core"] + " " + (xetra_only.get("yahoo_prior_market") or "")
    )
    # Mixed US+Xetra movers speak lead % (absolute N hid venue ownership).
    meta["stocks"] = {
        "AAPL": {"sector": "yahoo_mover", "exchange": "US"},
        "MSFT": {"sector": "yahoo_mover", "exchange": "US"},
        "SAP.DE": {"sector": "yahoo_mover", "exchange": "XETRA"},
    }
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    mixed = build_universe_discovery_glance(tmp_path, now=now)
    assert mixed["yahoo_prior_movers"] == 3
    assert mixed["yahoo_prior_severity"] == "ok"
    assert mixed["yahoo_prior_market"] == "US"
    assert mixed["yahoo_prior_market_pct"] == 66.7
    # 128-char clip may trim keep prior / venue %; missing + vs-present speak.
    assert (
        "empty · incomplete · missing ok · fail · hot · 2/2"
        " · vs 0 present · thin · 0%"
        in mixed["line_core"]
    )
    assert mixed["yahoo_prior_movers"] == 3
    assert mixed["yahoo_prior_market_pct"] == 66.7
    # Blank-key movers speak venue unknown (#862; no invent US-first).
    meta["stocks"] = {
        "": {"sector": "yahoo_mover", "exchange": "US"},
        "  ": {"sector": "yahoo_mover", "exchange": "US"},
        "AAPL": {"sector": "curated", "exchange": "US"},
    }
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    unknown = build_universe_discovery_glance(tmp_path, now=now)
    assert unknown["yahoo_prior_movers"] == 2
    assert unknown["yahoo_prior_severity"] == "ok"
    assert unknown["yahoo_prior_market"] == "unknown"
    assert unknown["yahoo_prior_market_pct"] is None
    assert unknown["yahoo_empty_missing_share_severity"] == "hot"
    # 128-char clip may trim venue unknown / keep prior; missing + vs-present speak.
    assert (
        "empty · incomplete · missing ok · fail · hot · 2/2"
        " · vs 0 present · thin · 0%"
        in unknown["line_core"]
    )
    assert unknown["yahoo_prior_severity"] == "ok"
    assert unknown["yahoo_prior_movers"] == 2
    assert "venue unknown" in unknown["line_core"] or (
        unknown["yahoo_prior_market"] == "unknown"
    )
    # Absolute ok · 2 of a large curated book speaks of book thin · 4% + clash + Δ wide.
    meta["stocks"] = {
        "AAPL": {"sector": "yahoo_mover", "exchange": "US"},
        "MSFT": {"sector": "yahoo_mover", "exchange": "US"},
        **{
            f"C{i}": {"sector": "curated", "exchange": "US"}
            for i in range(48)
        },
    }
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    thin_share = build_universe_discovery_glance(tmp_path, now=now)
    assert thin_share["yahoo_prior_movers"] == 2
    assert thin_share["yahoo_prior_severity"] == "ok"
    assert thin_share["yahoo_prior_market"] == "US-only"
    assert thin_share["yahoo_universe_named"] == 50
    assert thin_share["yahoo_prior_book_pct"] == 4
    assert thin_share["yahoo_prior_book_severity"] == "thin"
    assert thin_share["yahoo_prior_book_warn"] is True
    assert thin_share["yahoo_prior_vs_book"] == (
        "keep vs book clash · keep ok · book thin"
        " · Δ wide · -92pp · lean vs Δ align · wide"
        " · Δ lead · rest"
        " · Δ lead size · 24×"
        " · Δ lead size sides · rest 96% · keep 4%"
    )
    assert thin_share["yahoo_prior_vs_book_delta_pp"] == -92
    assert thin_share["yahoo_prior_vs_book_delta_severity"] == "wide"
    assert thin_share["yahoo_prior_vs_book_lean_vs_delta_warn"] is True
    assert thin_share["yahoo_prior_vs_book_delta_lead"] == "rest"
    assert thin_share["yahoo_prior_vs_book_delta_lead_size"] == 24.0
    assert thin_share["yahoo_prior_vs_book_delta_lead_size_louder_pct"] == 96
    assert thin_share["yahoo_prior_vs_book_delta_lead_size_quieter_pct"] == 4
    assert thin_share["yahoo_prior_vs_book_warn"] is True
    assert thin_share["tone"] == "warn"
    assert (
        "empty · incomplete · missing ok · fail · hot · 2/2"
        " · vs 0 present · thin · 0%"
        in thin_share["line_core"]
    )
    assert thin_share["yahoo_prior_vs_book"] in thin_share["line"]
    # Matched ok|ok speaks align · both ok + Δ wide (calm; share still mid).
    # Incomplete screens meta still warns even when keep vs book is calm.
    meta["stocks"] = {
        "AAPL": {"sector": "yahoo_mover", "exchange": "US"},
        "MSFT": {"sector": "yahoo_mover", "exchange": "US"},
        **{
            f"C{i}": {"sector": "curated", "exchange": "US"}
            for i in range(8)
        },
    }
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    aligned = build_universe_discovery_glance(tmp_path, now=now)
    assert aligned["yahoo_prior_movers"] == 2
    assert aligned["yahoo_prior_severity"] == "ok"
    assert aligned["yahoo_prior_market"] == "US-only"
    assert aligned["yahoo_universe_named"] == 10
    assert aligned["yahoo_prior_book_pct"] == 20
    assert aligned["yahoo_prior_book_severity"] == "ok"
    assert aligned["yahoo_prior_book_warn"] is False
    assert aligned["yahoo_prior_vs_book"] == (
        "keep vs book align · both ok"
        " · Δ wide · -60pp · lean vs Δ align · wide"
        " · Δ lead · rest"
        " · Δ lead size · 4×"
        " · Δ lead size sides · rest 80% · keep 20%"
    )
    assert aligned["yahoo_prior_vs_book_delta_pp"] == -60
    assert aligned["yahoo_prior_vs_book_delta_severity"] == "wide"
    assert aligned["yahoo_prior_vs_book_lean_vs_delta_warn"] is False
    assert aligned["yahoo_prior_vs_book_delta_lead"] == "rest"
    assert aligned["yahoo_prior_vs_book_delta_lead_size"] == 4.0
    assert aligned["yahoo_prior_vs_book_delta_lead_size_louder_pct"] == 80
    assert aligned["yahoo_prior_vs_book_delta_lead_size_quieter_pct"] == 20
    assert aligned["yahoo_prior_vs_book_warn"] is False
    assert aligned["yahoo_empty_coverage"] == "incomplete"
    assert aligned["yahoo_empty_missing"] == "ok · fail"
    assert aligned["yahoo_empty_missing_n"] == 2
    assert aligned["yahoo_empty_missing_share_severity"] == "hot"
    assert aligned["yahoo_empty_present_n"] == 0
    assert aligned["yahoo_empty_present_share_severity"] == "thin"
    assert aligned["yahoo_empty_missing_vs_present"] == (
        "missing vs present align · hot|thin"
        " · Δ wide · +100pp · lean vs Δ align · wide"
        " · Δ lead · missing"
    )
    assert aligned["yahoo_empty_missing_vs_present_delta_pp"] == 100.0
    assert aligned["yahoo_empty_missing_vs_present_delta_lead"] == "missing"
    assert aligned["yahoo_empty_missing_vs_present_warn"] is True
    assert aligned["tone"] == "warn"
    assert (
        "empty · incomplete · missing ok · fail · hot · 2/2"
        " · vs 0 present · thin · 0%"
        in aligned["line_core"]
    )
    assert aligned["yahoo_prior_vs_book"] in aligned["line"]
    assert aligned["yahoo_empty_missing_vs_present"] in aligned["line"]
    assert "keep vs book" not in aligned["line_core"]
    # Sole missing screens_failed names fail only (ok known).
    meta["meta"]["last_yahoo_screens_ok"] = 0
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    sole_fail = build_universe_discovery_glance(tmp_path, now=now)
    assert sole_fail["yahoo_empty_coverage"] == "incomplete"
    assert sole_fail["yahoo_empty_missing"] == "fail"
    assert sole_fail["yahoo_empty_missing_n"] == 1
    assert sole_fail["yahoo_empty_missing_share_pct"] == 50.0
    assert sole_fail["yahoo_empty_missing_share_severity"] == "hot"
    assert sole_fail["yahoo_empty_missing_share_warn"] is True
    # 1 missing → vs 1 present · 50% mid; lean clash · missing hot · present ok.
    assert sole_fail["yahoo_empty_present_n"] == 1
    assert sole_fail["yahoo_empty_present_share_pct"] == 50.0
    assert sole_fail["yahoo_empty_present_share_severity"] is None
    assert sole_fail["yahoo_empty_present_share_warn"] is False
    assert sole_fail["yahoo_empty_missing_vs_present"] == (
        "missing vs present clash · missing hot · present ok"
        " · Δ thin · 0pp · lean vs Δ align · thin"
    )
    assert sole_fail["yahoo_empty_missing_vs_present_warn"] is True
    assert sole_fail["yahoo_empty_missing_vs_present_delta_pp"] == 0.0
    assert sole_fail["yahoo_empty_missing_vs_present_delta_severity"] == "thin"
    assert sole_fail["yahoo_empty_missing_vs_present_lean_vs_delta"] == (
        "align · thin"
    )
    assert sole_fail["yahoo_empty_missing_vs_present_lean_vs_delta_warn"] is False
    # 0pp Δ stays silent on ownership lead (signed spread has no sleeve).
    assert sole_fail["yahoo_empty_missing_vs_present_delta_lead"] is None
    assert "Δ lead ·" not in sole_fail["yahoo_empty_missing_vs_present"]
    assert (
        "empty · incomplete · missing fail · hot · 1/2"
        " · vs 1 present · 50%"
        in sole_fail["line_core"]
    )
    assert sole_fail["yahoo_empty_missing_vs_present"] in sole_fail["line"]
    assert "missing ok · fail" not in sole_fail["line_core"]


def test_universe_discovery_glance_yahoo_fail_error_also_mix(tmp_path) -> None:
    """timeout↔inflight both failed → glance speaks the hidden spend side."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    fail = (now - timedelta(minutes=10)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {"AAPL": {}},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_discovery_status": "failed",
                    "last_yahoo_discovery_fail": fail,
                    "last_yahoo_screens_ok": 0,
                    "last_yahoo_screens_failed": 3,
                    "last_yahoo_discovery_error": "inflight",
                    "last_yahoo_timeout_fails": 1,
                    "last_yahoo_inflight_fails": 2,
                    "yahoo_discovery_fail_streak": 2,
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["yahoo_fail_error"] == "inflight"
    assert g["yahoo_fail_error_also"] == "+timeout"
    assert g["yahoo_fail_error_also_counts"] == "1 timeout · 2 held"
    assert g["yahoo_fail_error_also_share"] == "33.3%"
    assert g["yahoo_fail_error_also_share_pct"] == 33.3
    assert g["yahoo_fail_error_also_share_severity"] == "ok"
    assert g["yahoo_fail_error_also_vs"] == "vs inflight · 66.7%"
    assert g["yahoo_fail_error_also_vs_pct"] == 66.7
    assert "67%" not in g["line"]
    assert g["yahoo_fail_error_also_vs_severity"] == "ok"
    assert g["yahoo_fail_error_also_vs_lean"] == ""
    assert g["yahoo_fail_error_also_vs_lean_warn"] is False
    assert g["yahoo_fail_error_also_vs_delta"] == ""
    assert g["yahoo_fail_error_also_vs_delta_pp"] is None
    assert g["yahoo_fail_timeout_fails"] == 1
    assert g["yahoo_fail_inflight_fails"] == 2
    assert "Yahoo fail · inflight · 0/3 · 2×" in g["line_core"]
    assert "+timeout" not in g["line_core"]
    assert g["mix_lean"] == (
        "+timeout · 1 timeout · 2 held · 33.3% · vs inflight · 66.7%"
    )
    assert g["mix_lean_warn"] is False
    assert g["mix_lean_meta"] == (
        "quiet · 4 folds · +timeout · counts · share · vs"
    )
    assert (
        "+timeout · 1 timeout · 2 held · 33.3% · vs inflight · 66.7%"
    ) in g["line"]

    meta = json.loads((tmp_path / "stock_universe.json").read_text(encoding="utf-8"))
    meta["meta"]["last_yahoo_discovery_error"] = "timeout"
    meta["meta"]["last_yahoo_timeout_fails"] = 2
    meta["meta"]["last_yahoo_inflight_fails"] = 1
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    timed = build_universe_discovery_glance(tmp_path, now=now)
    assert timed["yahoo_fail_error"] == "timeout"
    assert timed["yahoo_fail_error_also"] == "+held"
    assert timed["yahoo_fail_error_also_share"] == "33.3%"
    assert timed["yahoo_fail_error_also_vs"] == "vs timeout · 66.7%"
    assert "Yahoo fail · timeout · 0/3 · 2×" in timed["line_core"]
    assert "+held" not in timed["line_core"]
    assert timed["yahoo_fail_error_also_counts"] == "2 timeout · 1 held"
    assert timed["mix_lean"] == (
        "+held · 2 timeout · 1 held · 33.3% · vs timeout · 66.7%"
    )
    assert timed["yahoo_fail_error_also_vs_lean"] == ""

    meta["meta"]["last_yahoo_timeout_fails"] = 1
    meta["meta"]["last_yahoo_inflight_fails"] = 1
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    half = build_universe_discovery_glance(tmp_path, now=now)
    assert half["yahoo_fail_error_also_share_severity"] == "hot"
    assert half["yahoo_fail_error_also_vs_severity"] == "ok"
    assert half["yahoo_fail_error_also_vs_lean"] == (
        "clash · hidden hot · winner ok"
    )
    assert half["yahoo_fail_error_also_vs_lean_warn"] is True
    assert half["yahoo_fail_error_also_vs_delta"] == "Δ thin · 0pp"
    assert half["yahoo_fail_error_also_vs_delta_pp"] == 0
    assert half["yahoo_fail_error_also_vs_delta_severity"] == "thin"
    assert half["yahoo_fail_error_also_vs_lean_vs_delta"] == "align · thin"
    assert half["yahoo_fail_error_also_vs_lean_vs_delta_warn"] is False
    assert half["yahoo_fail_error_also_vs_delta_lead"] == ""
    assert half["yahoo_fail_error_also_vs_delta_lead_size"] == ""
    assert half["yahoo_fail_error_also_vs_delta_lead_size_x"] is None
    assert half["yahoo_fail_error_also_vs_delta_lead_size_sides"] == ""
    assert half["yahoo_fail_error_also_vs_delta_lead_size_louder_pct"] is None
    assert "33%" not in half["line_core"]
    assert "+held" not in half["line_core"]
    assert half["yahoo_fail_error_also_counts"] == "1 timeout · 1 held"
    assert half["mix_lean_meta"] == "clash · +held · counts · lean · Δ · +1"
    assert half["mix_lean"] == (
        "+held · 1 timeout · 1 held · clash · hidden hot · winner ok"
        " · Δ thin · 0pp · lean vs Δ align · thin"
    )
    assert half["mix_lean_warn"] is True
    assert (
        "Yahoo fail · timeout · +held · 1 timeout · 1 held"
        " · clash · hidden hot · winner ok · Δ thin · 0pp"
        " · lean vs Δ align · thin · 0/3 · 2×"
    ) in half["line"]

    meta["meta"]["last_yahoo_discovery_error"] = "timeout"
    # 5 vs 6 rounds to a 10pp mid gap; tenths keep 9.0pp thin. 4 vs 5 is
    # 11.2pp and stays mid after the tenth print.
    meta["meta"]["last_yahoo_timeout_fails"] = 4
    meta["meta"]["last_yahoo_inflight_fails"] = 5
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    mid = build_universe_discovery_glance(tmp_path, now=now)
    assert mid["yahoo_fail_error_also_vs_lean"] == (
        "clash · hidden hot · winner ok"
    )
    assert mid["yahoo_fail_error_also_vs_delta"] == ""
    assert mid["yahoo_fail_error_also_vs_delta_severity"] == ""
    assert mid["yahoo_fail_error_also_vs_lean_vs_delta"] == (
        "clash · lean · Δ mid"
    )
    assert mid["yahoo_fail_error_also_vs_lean_vs_delta_warn"] is True
    assert mid["yahoo_fail_error_also_vs_delta_lead"] == ""
    assert "lean vs Δ clash · lean · Δ mid" in mid["mix_lean"]
    assert "Δ thin" not in mid["mix_lean"] and "Δ wide" not in mid["mix_lean"]

    meta["meta"]["last_yahoo_discovery_error"] = "inflight"
    meta["meta"]["last_yahoo_timeout_fails"] = 1
    meta["meta"]["last_yahoo_inflight_fails"] = 3
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    owned = build_universe_discovery_glance(tmp_path, now=now)
    assert owned["yahoo_fail_error_also_vs_lean"] == "align · quiet|strong"
    assert owned["yahoo_fail_error_also_vs_lean_warn"] is False
    assert owned["yahoo_fail_error_also_vs_delta"] == "Δ wide · -50pp"
    assert owned["yahoo_fail_error_also_vs_delta_pp"] == -50
    assert owned["yahoo_fail_error_also_vs_delta_severity"] == "wide"
    assert owned["yahoo_fail_error_also_vs_lean_vs_delta"] == "align · wide"
    assert owned["yahoo_fail_error_also_vs_lean_vs_delta_warn"] is False
    assert owned["yahoo_fail_error_also_vs_delta_lead"] == "Δ lead · held"
    assert owned["yahoo_fail_error_also_vs_delta_lead_size"] == "Δ lead size · 3×"
    assert owned["yahoo_fail_error_also_vs_delta_lead_size_x"] == 3.0
    assert owned["yahoo_fail_error_also_vs_delta_lead_size_sides"] == (
        "Δ lead size sides · held 3 · timeout 1"
    )
    assert owned["yahoo_fail_error_also_vs_delta_lead_size_louder_pct"] is None
    assert owned["yahoo_fail_error_also_vs_delta_lead_size_quieter_pct"] is None
    assert owned["yahoo_fail_error_also_vs_delta_lead_size_louder_n"] == 3
    assert owned["yahoo_fail_error_also_vs_delta_lead_size_quieter_n"] == 1
    assert owned["yahoo_fail_error_also_vs_delta_lead_size_sides_delta"] == (
        "Δ lead size sides Δ wide · 2 screens"
    )
    assert owned["yahoo_fail_error_also_vs_delta_lead_size_sides_delta_n"] == 2
    assert (
        owned["yahoo_fail_error_also_vs_delta_lead_size_sides_delta_severity"]
        == "wide"
    )
    assert "+timeout" not in owned["line_core"]
    assert owned["yahoo_fail_error_also_counts"] == "1 timeout · 3 held"
    assert owned["yahoo_fail_error_also_vs_delta_lead_size_sides_share"] == (
        "Δ lead size sides share · held 75% · timeout 25%"
    )
    assert owned["yahoo_fail_error_also_vs_delta_lead_size_sides_share_louder_pct"] == 75
    assert (
        owned["yahoo_fail_error_also_vs_delta_lead_size_sides_share_quieter_pct"]
        == 25
    )
    assert owned["yahoo_fail_error_also_vs_delta_lead_size_sides_share_delta"] == (
        "Δ lead size sides share Δ wide · +50pp"
    )
    assert owned["yahoo_fail_error_also_vs_delta_lead_size_sides_share_delta_pp"] == 50
    assert (
        owned["yahoo_fail_error_also_vs_delta_lead_size_sides_share_delta_severity"]
        == "wide"
    )
    assert owned["yahoo_fail_error_also_vs_delta_lead_size_sides_share_vs_gap"] == (
        "Δ lead size sides share vs gap align · wide"
    )
    assert (
        owned["yahoo_fail_error_also_vs_delta_lead_size_sides_share_vs_gap_verb"]
        == "align"
    )
    assert (
        owned["yahoo_fail_error_also_vs_delta_lead_size_sides_share_vs_gap_warn"]
        is True
    )
    assert owned["mix_lean"] == (
        "+timeout · 1 timeout · 3 held · align · quiet|strong · Δ wide · -50pp"
        " · lean vs Δ align · wide · Δ lead · held · Δ lead size · 3×"
        " · Δ lead size sides · held 3 · timeout 1"
        " · Δ lead size sides Δ wide · 2 screens"
        " · Δ lead size sides share · held 75% · timeout 25%"
        " · Δ lead size sides share Δ wide · +50pp"
        " · Δ lead size sides share vs gap align · wide"
    )
    assert owned["mix_lean_warn"] is True
    assert owned["mix_lean_meta"] == (
        "align · wide · +timeout · counts · lean · Δ · +8"
    )
    assert (
        "Yahoo fail · inflight · +timeout · 1 timeout · 3 held"
        " · align · quiet|strong · Δ wide · -50pp · lean vs Δ align · wide"
        " · Δ lead · held"
    ) in owned["line"]
    assert owned["line"].endswith("…")

    meta["meta"]["last_yahoo_timeout_fails"] = 1
    meta["meta"]["last_yahoo_inflight_fails"] = 7
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    counted = build_universe_discovery_glance(tmp_path, now=now)
    assert counted["yahoo_fail_error_also_share_pct"] == 12.5
    assert counted["yahoo_fail_error_also_vs_pct"] == 87.5
    assert counted["yahoo_fail_error_also_vs_delta_lead_size"] == (
        "Δ lead size · 7×"
    )
    assert counted["yahoo_fail_error_also_vs_delta_lead_size_x"] == 7.0
    assert "Δ lead size · 7×" in counted["mix_lean"]
    assert "6.77×" not in counted["mix_lean"]
    assert counted["yahoo_fail_error_also_vs_delta_lead_size_sides"] == (
        "Δ lead size sides · held 7 · timeout 1"
    )
    assert "Δ lead size sides · held 7 · timeout 1" in counted["mix_lean"]
    assert counted["yahoo_fail_error_also_vs_delta_lead_size_sides_share"] == (
        "Δ lead size sides share · held 87.5% · timeout 12.5%"
    )
    assert "Δ lead size sides share · held 87.5% · timeout 12.5%" in counted["mix_lean"]
    assert counted["yahoo_fail_error_also_vs_delta_lead_size_sides_share_delta"] == (
        "Δ lead size sides share Δ wide · +75pp"
    )
    assert (
        "Δ lead size sides share Δ wide · +75pp" in counted["mix_lean"]
    )
    assert "88%" not in counted["mix_lean"]
    assert "6.77×" not in counted["mix_lean"]
    assert counted["yahoo_fail_error_also_vs_delta_lead_size_sides_share_vs_gap"] == (
        "Δ lead size sides share vs gap align · wide"
    )
    assert (
        "Δ lead size sides share vs gap align · wide" in counted["mix_lean"]
    )
    assert counted["yahoo_fail_error_also_vs_delta_lead_size_sides_delta"] == (
        "Δ lead size sides Δ wide · 6 screens"
    )
    assert "Δ lead size sides Δ wide · 6 screens" in counted["mix_lean"]
    assert half["yahoo_fail_error_also_vs_delta_lead_size_sides_delta"] == ""
    assert half["yahoo_fail_error_also_vs_delta_lead_size_sides_share"] == ""
    assert half["yahoo_fail_error_also_vs_delta_lead_size_sides_share_delta"] == ""
    assert half["yahoo_fail_error_also_vs_delta_lead_size_sides_share_vs_gap"] == ""


def test_universe_discovery_glance_yahoo_fail_error_vs_seed_first_fail(
    tmp_path,
) -> None:
    """Typed first-fail vs fresh seed — N× silent, error/seed speaks clash."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    fail = (now - timedelta(minutes=10)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {"AAPL": {}},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_discovery_status": "failed",
                    "last_yahoo_discovery_fail": fail,
                    "last_yahoo_discovery_error": "timeout",
                    "yahoo_discovery_fail_streak": 1,
                    "last_yahoo_screens_ok": 0,
                    "last_yahoo_screens_failed": 3,
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["yahoo_fail_error"] == "timeout"
    assert g["yahoo_fail_error_vs_seed"] == "clash · fresh"
    assert g["yahoo_fail_error_vs_fail"] == "align · fresh"
    assert g["yahoo_fail_error_seed_vs_fail"] == (
        "clash · seed clash · fail align"
    )
    assert g["yahoo_fail_error_seed_vs_fail_warn"] is True
    # Fail 10m ago → still inside 1h backoff → first-fail budget held.
    assert g["yahoo_fail_error_vs_budget"] == "clash · held · not spent"
    # seed/fail clash + budget clash → error sf/budget align · both clash.
    assert g["yahoo_fail_error_seed_fail_vs_budget"] == "align · both clash"
    assert g["yahoo_fail_error_seed_fail_vs_budget_warn"] is True
    assert g["error_lean_warn"] is True
    assert g["error_lean_meta"] == "align · both clash · seed · sf/budget"
    assert "Yahoo fail · timeout · 0/3" in g["line_core"]
    assert "error/" not in g["line_core"]
    assert "error/seed clash · fresh" in g["error_lean"]
    assert "error sf/budget align · both clash" in g["error_lean"]
    # seed/fail + budget stay in fields; relationship owns the fold.
    assert "error seed/fail" not in g["error_lean"]
    assert "error seed/fail" not in g["line"]
    assert "error/budget" not in g["error_lean"]
    assert "error/budget" not in g["line"]
    assert "error/fail" not in g["error_lean"]
    assert "error sf/budget align · both clash" in g["line"]
    assert "1×" not in g["line_core"]
    assert "streak/seed" not in g["line"]
    assert "streak/fail" not in g["line"]
    # Stale seed aligns (typed death + old list; stale ≥ 2×24h throttle).
    last_stale = (now - timedelta(hours=50)).replace(tzinfo=None).isoformat()
    meta = json.loads((tmp_path / "stock_universe.json").read_text(encoding="utf-8"))
    meta["meta"]["last_yahoo_discovery"] = last_stale
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    stale = build_universe_discovery_glance(tmp_path, now=now)
    assert stale["yahoo_fail_error_vs_seed"] == "align · stale"
    assert stale["yahoo_fail_error_vs_fail"] == "align · fresh"
    assert stale["yahoo_fail_error_seed_vs_fail"] == "align · both align"
    assert stale["yahoo_fail_error_seed_vs_fail_warn"] is False
    assert stale["yahoo_fail_error_vs_budget"] == "clash · held · not spent"
    assert stale["yahoo_fail_error_seed_fail_vs_budget"] == (
        "clash · seed/fail align · budget clash"
    )
    assert stale["yahoo_fail_error_seed_fail_vs_budget_warn"] is True
    assert stale["error_lean_warn"] is True
    # sf/budget clash body also names seed/fail · budget (inventory keeps both).
    assert stale["error_lean_meta"] == "clash · seed · sf/budget · seed/fail"
    assert "error/" not in stale["line_core"]
    assert "error/seed align · stale" in stale["error_lean"]
    assert "error sf/budget clash · seed/fail align · budget clash" in stale[
        "error_lean"
    ]
    assert "error seed/fail" not in stale["error_lean"]
    assert "error/budget" not in stale["error_lean"]
    assert "error/fail" not in stale["error_lean"]
    # Stale fail stamp clashes (typed death without a live death clock).
    fail_stale = (now - timedelta(hours=50)).replace(tzinfo=None).isoformat()
    meta = json.loads((tmp_path / "stock_universe.json").read_text(encoding="utf-8"))
    meta["meta"]["last_yahoo_discovery_fail"] = fail_stale
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    fail_stale_g = build_universe_discovery_glance(tmp_path, now=now)
    assert fail_stale_g["yahoo_fail_error_vs_fail"] == "clash · stale"
    assert fail_stale_g["yahoo_fail_error_seed_vs_fail"] == (
        "clash · seed align · fail clash"
    )
    assert fail_stale_g["yahoo_fail_error_seed_vs_fail_warn"] is True
    # Fail 50h ago → backoff elapsed → first-fail budget about to spend.
    assert fail_stale_g["yahoo_fail_error_vs_budget"] == "align · due"
    assert fail_stale_g["yahoo_fail_error_seed_fail_vs_budget"] == (
        "clash · seed/fail clash · budget align"
    )
    assert fail_stale_g["yahoo_fail_error_seed_fail_vs_budget_warn"] is True
    assert "error/" not in fail_stale_g["line_core"]
    assert "retry due" in fail_stale_g["line_core"]
    assert "error sf/budget clash · seed/fail clash · budget align" in fail_stale_g[
        "error_lean"
    ]
    assert "error/budget" not in fail_stale_g["error_lean"]
    assert "error/fail" not in fail_stale_g["error_lean"]
    # Fresh seed + stale fail → both clash under retry-due (about to spend).
    meta = json.loads((tmp_path / "stock_universe.json").read_text(encoding="utf-8"))
    meta["meta"]["last_yahoo_discovery"] = last
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    due_clash = build_universe_discovery_glance(tmp_path, now=now)
    assert due_clash["yahoo_fail_error_seed_vs_fail"] == "align · both clash"
    assert due_clash["yahoo_fail_error_vs_budget"] == "align · due"
    assert due_clash["yahoo_fail_error_seed_fail_vs_budget"] == "align · both align"
    assert due_clash["yahoo_fail_error_seed_fail_vs_budget_warn"] is True
    assert "error/" not in due_clash["line_core"]
    assert "error sf/budget align · both align" in due_clash["error_lean"]
    assert due_clash["error_lean_warn"] is True
    assert "retry due" in due_clash["line_core"]


def test_universe_discovery_glance_yahoo_fail_streak_speaks(tmp_path) -> None:
    """xang1234 #639: repeated fails speak N× (chronic dead ≠ quiet seed)."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    fail = (now - timedelta(minutes=10)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {"AAPL": {}},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_discovery_status": "failed",
                    "last_yahoo_discovery_fail": fail,
                    "yahoo_discovery_fail_streak": 3,
                    "last_yahoo_screens_ok": 0,
                    "last_yahoo_screens_failed": 3,
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["yahoo_failed"] is True
    assert g["yahoo_fail_streak"] == 3
    assert g["yahoo_fail_error"] == ""
    assert g["yahoo_fail_streak_vs_seed"] == "clash · fresh"
    assert g["yahoo_fail_streak_vs_fail"] == "align · fresh"
    # Crossed seed clash / fail align → seed/fail meta (drops streak/fail on line).
    assert g["yahoo_fail_streak_seed_vs_fail"] == (
        "clash · seed clash · fail align"
    )
    assert g["yahoo_fail_streak_seed_vs_fail_warn"] is True
    # Fail 10m ago → still inside 1h backoff → budget held (xang1234 #640).
    assert g["yahoo_fail_streak_vs_budget"] == "clash · held · not spent"
    # seed/fail clash + budget clash → sf/budget align · both clash.
    assert g["yahoo_fail_streak_seed_fail_vs_budget"] == "align · both clash"
    assert g["yahoo_fail_streak_seed_fail_vs_budget_warn"] is True
    assert "streak/seed clash · fresh" in g["line"]
    assert "seed/fail clash · seed clash · fail align" in g["line"]
    assert "streak/fail" not in g["line"]  # dropped when meta spoke; stays in fields
    assert "sf/budget align · both clash" in g["line"]
    assert "streak/budget" not in g["line"]  # dropped when sf/budget spoke
    assert g["line"].index("3×") < g["line"].index("streak/seed")
    assert g["line"].index("streak/seed") < g["line"].index("seed/fail")
    assert g["line"].index("seed/fail") < g["line"].index("sf/budget")
    assert g["line"].index("sf/budget") < g["line"].index("retry")
    # MonsterDeveloper fold: primary keeps fail · N× · retry; lean owns cascade.
    assert "3×" in g["line_core"]
    assert "retry" in g["line_core"]
    assert "streak/seed" not in g["line_core"]
    assert "sf/budget" not in g["line_core"]
    assert "streak/seed clash · fresh" in g["streak_lean"]
    assert "sf/budget align · both clash" in g["streak_lean"]
    assert g["streak_lean_warn"] is True
    assert g["streak_lean_meta"] == (
        "align · both clash · seed · seed/fail · sf/budget"
    )


def test_universe_discovery_glance_yahoo_fail_lean_quiet_inventory(
    tmp_path,
) -> None:
    """Calm error/streak folds name spoken stages (not a static cascade)."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {"AAPL": {}},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_discovery_status": "failed",
                    "last_yahoo_discovery_error": "timeout",
                    "yahoo_discovery_fail_streak": 1,
                    "last_yahoo_screens_ok": 0,
                    "last_yahoo_screens_failed": 3,
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["error_lean_warn"] is False
    assert "error/seed clash · fresh" in g["error_lean"]
    assert "error/budget align · due" in g["error_lean"]
    assert g["error_lean_meta"] == "quiet · 2 folds · seed · budget"
    meta = json.loads((tmp_path / "stock_universe.json").read_text(encoding="utf-8"))
    meta["meta"]["yahoo_discovery_fail_streak"] = 3
    meta["meta"].pop("last_yahoo_discovery_error", None)
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(meta), encoding="utf-8"
    )
    streak = build_universe_discovery_glance(tmp_path, now=now)
    assert streak["streak_lean_warn"] is False
    assert "streak/seed clash · fresh" in streak["streak_lean"]
    assert "streak/budget align · due" in streak["streak_lean"]
    assert streak["streak_lean_meta"] == "quiet · 2 folds · seed · budget"


def test_universe_discovery_glance_yahoo_fail_streak_vs_seed_stale(
    tmp_path,
) -> None:
    """Hot streak + stale seed speaks align (both adverse)."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    # >48h with 24h throttle → stale
    last = (now - timedelta(hours=50)).replace(tzinfo=None).isoformat()
    fail = (now - timedelta(minutes=10)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {"AAPL": {}},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_discovery_status": "failed",
                    "last_yahoo_discovery_fail": fail,
                    "yahoo_discovery_fail_streak": 4,
                    "last_yahoo_screens_ok": 0,
                    "last_yahoo_screens_failed": 3,
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["seed_freshness"] == "stale"
    assert g["yahoo_fail_streak_vs_seed"] == "align · stale"
    assert g["yahoo_fail_streak_vs_fail"] == "align · fresh"
    assert g["yahoo_fail_streak_seed_vs_fail"] == "align · both align"
    assert g["yahoo_fail_streak_seed_vs_fail_warn"] is False
    # Fail 10m ago → budget held; seed/fail both-align vs budget clash → crossed.
    assert g["yahoo_fail_streak_vs_budget"] == "clash · held · not spent"
    assert g["yahoo_fail_streak_seed_fail_vs_budget"] == (
        "clash · seed/fail align · budget clash"
    )
    assert g["yahoo_fail_streak_seed_fail_vs_budget_warn"] is True
    assert "streak/seed align · stale" in g["line"]
    assert "seed/fail align · both align" in g["line"]
    assert "streak/fail" not in g["line"]
    assert "sf/budget clash · seed/fail align · budget clash" in g["line"]
    assert "streak/budget" not in g["line"]
    assert "streak/seed" not in g["line_core"]
    assert "sf/budget clash · seed/fail align · budget clash" in g["streak_lean"]
    assert g["streak_lean_warn"] is True


def test_universe_discovery_glance_yahoo_fail_streak_vs_fail_stale(
    tmp_path,
) -> None:
    """Hot streak + stale fail stamp speaks clash (counter ≠ live death)."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    # >48h with 24h throttle → stale fail stamp
    fail = (now - timedelta(hours=50)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {"AAPL": {}},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_discovery_status": "failed",
                    "last_yahoo_discovery_fail": fail,
                    "yahoo_discovery_fail_streak": 5,
                    "last_yahoo_screens_ok": 0,
                    "last_yahoo_screens_failed": 3,
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["fail_freshness"] == "stale"
    assert g["yahoo_fail_streak_vs_seed"] == "clash · fresh"
    assert g["yahoo_fail_streak_vs_fail"] == "clash · stale"
    assert g["yahoo_fail_streak_seed_vs_fail"] == "align · both clash"
    assert g["yahoo_fail_streak_seed_vs_fail_warn"] is True
    # Fail 50h ago → backoff elapsed → budget about to spend (xang1234 #640).
    assert g["yahoo_fail_streak_vs_budget"] == "align · due"
    # Outer both-align but seed/fail dual-clash under due → warn
    # (soft-allow both-clash parity; about-to-spend ≠ quiet confirm).
    assert g["yahoo_fail_streak_seed_fail_vs_budget"] == "align · both align"
    assert g["yahoo_fail_streak_seed_fail_vs_budget_warn"] is True
    assert "seed/fail align · both clash" in g["line"]
    assert "streak/fail" not in g["line"]
    assert "sf/budget align · both align" in g["line"]
    assert "streak/budget" not in g["line"]
    assert g["line"].index("seed/fail") < g["line"].index("sf/budget")
    assert g["line"].index("sf/budget") < g["line"].index("retry")
    assert "retry due" in g["line_core"]
    assert "seed/fail" not in g["line_core"]
    assert "seed/fail align · both clash" in g["streak_lean"]
    assert "sf/budget align · both align" in g["streak_lean"]
    assert g["streak_lean_warn"] is True


def test_universe_discovery_glance_yahoo_fail_shows_screen_fraction(tmp_path) -> None:
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {"AAPL": {}},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_added": 2,
                    "last_yahoo_discovery_status": "failed",
                    "last_yahoo_screens_ok": 1,
                    "last_yahoo_screens_failed": 2,
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["tone"] == "warn"
    assert g["screens_bit"] == "1/3"
    assert g["seed_freshness"] == "fresh"
    assert "Yahoo fail · 1/3" in g["line"]
    assert "seed 6h ago · fresh" in g["line"]
    assert "retry due" in g["line"]
    assert g["yahoo_retry_due"] is True


def test_universe_discovery_glance_yahoo_fail_stale_seed(tmp_path) -> None:
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=50)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {"AAPL": {}},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_discovery_status": "failed",
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["tone"] == "warn"
    assert g["seed_freshness"] == "stale"
    assert g["yahoo_retry_due"] is True
    assert "seed 2d ago · stale" in g["line"]
    assert "retry due" in g["line"]
    assert g["fail_freshness"] == "never"
    assert g["seed_vs_fail"] == ""
    assert "fail fresh" not in g["line"]
    assert "fail aging" not in g["line"]
    assert "fail stale" not in g["line"]
    assert "seed lags" not in g["line"]
    assert "fail lags" not in g["line"]


def test_universe_discovery_glance_yahoo_fail_age_bands(tmp_path) -> None:
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    seed = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()

    def _write(fail_hours: float) -> None:
        fail = (now - timedelta(hours=fail_hours)).replace(tzinfo=None).isoformat()
        (tmp_path / "stock_universe.json").write_text(
            json.dumps(
                {
                    "stocks": {"AAPL": {}},
                    "meta": {
                        "last_yahoo_discovery": seed,
                        "last_yahoo_discovery_status": "failed",
                        "last_yahoo_discovery_fail": fail,
                    },
                }
            ),
            encoding="utf-8",
        )

    _write(6)
    fresh = build_universe_discovery_glance(tmp_path, now=now)
    assert fresh["fail_freshness"] == "fresh"
    assert fresh["fail_age_sec"] == 6 * 3600
    assert fresh["fail_age_label"] == "6h ago"
    assert "fail 6h ago · fresh" in fresh["line"]
    assert "seed 6h ago · fresh" in fresh["line"]
    assert "retry due" in fresh["line"]

    _write(30)
    aging = build_universe_discovery_glance(tmp_path, now=now)
    assert aging["fail_freshness"] == "aging"
    assert aging["fail_age_label"] == "30h ago"
    assert "fail 30h ago · aging" in aging["line"]
    assert "seed 6h ago · fresh" in aging["line"]
    assert aging["seed_vs_fail"] == "fail lags"
    assert "fail lags" in aging["line"]
    # |30h−6h| = 24h → wide (≥ throttle)
    assert aging["seed_vs_fail_delta_sec"] == 24 * 3600
    assert aging["seed_vs_fail_delta_label"] == "24h"
    assert aging["seed_vs_fail_delta_severity"] == "wide"
    assert aging["seed_vs_fail_lean_vs_delta"] == "align"
    assert "Δ wide · 24h" in aging["line"]
    assert " · align" in aging["line"]
    assert aging["tone"] == "warn"

    _write(50)
    stale = build_universe_discovery_glance(tmp_path, now=now)
    assert stale["fail_freshness"] == "stale"
    assert stale["fail_age_label"] == "2d ago"
    assert "fail 2d ago · stale" in stale["line"]
    assert "seed 6h ago · fresh" in stale["line"]
    # seed fresh + fail stale → fail is the older band
    assert stale["seed_vs_fail"] == "fail lags"
    assert "fail lags" in stale["line"]
    assert "seed lags" not in stale["line"]
    # |50h−6h| = 44h → wide · 1d
    assert stale["seed_vs_fail_delta_sec"] == 44 * 3600
    assert stale["seed_vs_fail_delta_label"] == "1d"
    assert stale["seed_vs_fail_delta_severity"] == "wide"
    assert stale["seed_vs_fail_lean_vs_delta"] == "align"
    assert "Δ wide · 1d" in stale["line"]
    assert " · align" in stale["line"]

    _write(6)
    aligned = build_universe_discovery_glance(tmp_path, now=now)
    assert aligned["seed_vs_fail"] == ""
    assert aligned["seed_vs_fail_delta_severity"] == ""
    assert aligned["seed_vs_fail_lean_vs_delta"] == ""
    assert "seed lags" not in aligned["line"]
    assert "fail lags" not in aligned["line"]
    assert "Δ wide" not in aligned["line"]
    assert "Δ thin" not in aligned["line"]
    assert "lean vs Δ clash" not in aligned["line"]
    assert " · align" not in aligned["line"]


def test_universe_discovery_glance_yahoo_fail_seed_lags(tmp_path) -> None:
    """Seed older than fail → seed lags (speak-both-sides; display only)."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    seed = (now - timedelta(hours=50)).replace(tzinfo=None).isoformat()
    fail = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {"AAPL": {}},
                "meta": {
                    "last_yahoo_discovery": seed,
                    "last_yahoo_discovery_status": "failed",
                    "last_yahoo_discovery_fail": fail,
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["seed_freshness"] == "stale"
    assert g["fail_freshness"] == "fresh"
    assert g["seed_vs_fail"] == "seed lags"
    assert "seed 2d ago · stale" in g["line"]
    assert "fail 6h ago · fresh" in g["line"]
    assert "seed lags" in g["line"]
    assert "fail lags" not in g["line"]
    assert g["seed_vs_fail_delta_severity"] == "wide"
    assert g["seed_vs_fail_delta_label"] == "1d"
    assert g["seed_vs_fail_lean_vs_delta"] == "align"
    assert "Δ wide · 1d" in g["line"]
    assert " · align" in g["line"]
    assert "retry due" in g["line"]


def test_universe_discovery_glance_yahoo_fail_retry_backoff(tmp_path) -> None:
    """Fail backoff: speak retry in Nm while cooling (xang1234 dfb6a86)."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    seed = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    fail = (now - timedelta(minutes=15)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {"AAPL": {}},
                "meta": {
                    "last_yahoo_discovery": seed,
                    "last_yahoo_discovery_status": "failed",
                    "last_yahoo_discovery_fail": fail,
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["yahoo_failed"] is True
    assert g["yahoo_retry_due"] is False
    assert g["yahoo_retry_remain_sec"] == 45 * 60
    assert g["yahoo_fail_backoff_hours"] == 1
    assert "retry in 45m" in g["line"]
    assert "retry due" not in g["line"]
    assert "seed 6h ago · fresh" in g["line"]
    assert "fail 15m ago · fresh" in g["line"]
    # Retry before seed ages — thrash-calm bit is not last.
    assert g["line"].index("retry in 45m") < g["line"].index("seed 6h ago")


def test_universe_discovery_glance_yahoo_fail_retry_survives_long_lag(
    tmp_path,
) -> None:
    """Long seed/fail lag must not clip retry due (xang1234 never-partial)."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    seed = (now - timedelta(hours=23)).replace(tzinfo=None).isoformat()
    fail = (now - timedelta(hours=40)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {"AAPL": {}},
                "meta": {
                    "last_yahoo_discovery": seed,
                    "last_yahoo_discovery_status": "failed",
                    "last_yahoo_discovery_fail": fail,
                    "last_yahoo_screens_ok": 1,
                    "last_yahoo_screens_failed": 2,
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["yahoo_failed"] is True
    assert g["yahoo_retry_due"] is True
    assert "retry due" in g["line"]
    assert not g["line"].endswith("…")
    assert "Yahoo fail · 1/3 · retry due" in g["line"]
    # Lag still speaks when the fail-path budget fits.
    assert "lean vs Δ clash · mid · 17h" in g["line"]
    assert g["line"].index("retry due") < g["line"].index("fail lags")


def test_universe_discovery_glance_yahoo_fail_lag_delta_thin_mid(tmp_path) -> None:
    """Lag Δ thin near band edge; mid gap speaks lean vs Δ clash (display only)."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)

    def _write(seed_h: float, fail_h: float) -> dict:
        seed = (now - timedelta(hours=seed_h)).replace(tzinfo=None).isoformat()
        fail = (now - timedelta(hours=fail_h)).replace(tzinfo=None).isoformat()
        (tmp_path / "stock_universe.json").write_text(
            json.dumps(
                {
                    "stocks": {"AAPL": {}},
                    "meta": {
                        "last_yahoo_discovery": seed,
                        "last_yahoo_discovery_status": "failed",
                        "last_yahoo_discovery_fail": fail,
                    },
                }
            ),
            encoding="utf-8",
        )
        return build_universe_discovery_glance(tmp_path, now=now)

    # seed 23h fresh · fail 25h aging → lag · Δ thin · 2h (< ½ throttle)
    thin = _write(23, 25)
    assert thin["seed_freshness"] == "fresh"
    assert thin["fail_freshness"] == "aging"
    assert thin["seed_vs_fail"] == "fail lags"
    assert thin["seed_vs_fail_delta_sec"] == 2 * 3600
    assert thin["seed_vs_fail_delta_label"] == "2h"
    assert thin["seed_vs_fail_delta_severity"] == "thin"
    assert thin["seed_vs_fail_lean_vs_delta"] == "align"
    assert "fail lags" in thin["line"]
    assert "Δ thin · 2h" in thin["line"]
    assert " · align" in thin["line"]
    assert "lean vs Δ clash" not in thin["line"]

    # seed 23h fresh · fail 40h aging → lag · gap 17h mid → lean vs Δ clash
    # (still speak 17h — never-partial mid gap; severity stays silent)
    mid = _write(23, 40)
    assert mid["seed_freshness"] == "fresh"
    assert mid["fail_freshness"] == "aging"
    assert mid["seed_vs_fail"] == "fail lags"
    assert mid["seed_vs_fail_delta_sec"] == 17 * 3600
    assert mid["seed_vs_fail_delta_label"] == "17h"
    assert mid["seed_vs_fail_delta_severity"] == ""
    assert mid["seed_vs_fail_lean_vs_delta"] == "clash"
    assert "fail lags" in mid["line"]
    assert "lean vs Δ clash · mid · 17h" in mid["line"]
    assert "Δ wide" not in mid["line"]
    assert "Δ thin" not in mid["line"]
    assert " · align" not in mid["line"]


def test_universe_discovery_glance_in_snapshot(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    last = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps({"meta": {"last_yahoo_discovery": last, "last_yahoo_added": 0}}),
        encoding="utf-8",
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    g = snap["universe_discovery_glance"]
    assert g["ready"] is True
    assert g["tone"] == "fresh"
    assert "cache" in g["line"]
    assert g["auto_buy"] is False


def test_universe_discovery_glance_in_chart_payload(tmp_path) -> None:
    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    g = load_chart_payload(tmp_path)["universe_discovery_glance"]
    assert g["ready"] is True
    assert g["tone"] == "stale"
    assert "cache never" in g["line"]


def test_universe_discovery_glance_parity_templates() -> None:
    """Screener / Ideas / Book / Breadth / scan-log / Charts must show the glance."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "openbb_backend" / "templates"
    for name in (
        "desk_screener.html",
        "desk_ideas.html",
        "desk_book.html",
        "desk_breadth.html",
        "desk_scan_log.html",
        "desk_charts.html",
        "desk_overview.html",
        "desk_ops.html",
    ):
        text = (root / name).read_text(encoding="utf-8")
        assert "universe_discovery_glance" in text, name
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert "renderUniverseDiscoveryGlance" in charts_js
    assert "universe_discovery_glance" in charts_js
    assert 'document.querySelector("section.universe-discovery-glance")' in charts_js


def test_universe_discovery_glance_dropped_movers_on_success(tmp_path) -> None:
    """xang1234 #702: drop count without venue evidence must not fabricate US."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_added": 1,
                    "last_yahoo_dropped": 4,
                    "last_yahoo_discovery_status": "ok",
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["last_yahoo_dropped"] == 4
    assert g["last_yahoo_dropped_venue"] is None
    assert "dropped 4 · venue missing" in g["line"]
    assert "dropped 4 · US" not in g["line"]
    # Missing venue evidence escalates fresh → aging (do not claim verified US).
    assert g["tone"] == "aging"
    assert g["last_yahoo_claim_drops"] == 0
    assert "claim drop" not in g["line"]


def test_universe_discovery_glance_claim_drop_on_success(tmp_path) -> None:
    """xang1234 #726 + portfolio AI: count + hot share; lean folds vs-kept."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_added": 1,
                    "last_yahoo_claim_drops": 2,
                    "last_yahoo_claim_drops_dead": 1,
                    "last_yahoo_claim_drops_stale": 1,
                    "last_yahoo_discovery_status": "ok",
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["last_yahoo_claim_drops"] == 2
    assert g["last_yahoo_claim_drop_share_pct"] == 66.7
    assert g["last_yahoo_claim_drop_share_severity"] == "hot"
    assert g["last_yahoo_claim_drop_kept_n"] == 1
    assert g["last_yahoo_claim_drop_kept_pct"] == 33.3
    assert g["last_yahoo_claim_drop_kept_severity"] == "thin"
    assert g["last_yahoo_claim_drop_dead"] == 1
    assert g["last_yahoo_claim_drop_stale"] == 1
    assert g["last_yahoo_claim_drop_reason_lead"] is None
    assert g["last_yahoo_claim_drop_reason_sample_gap"] == "tied"
    # Severity lean spoke → vs-kept leaves the primary clip for claim_lean;
    # share Δ + lean vs Δ follow (66.7%−33.3%=+33.4pp wide; hot|thin + wide warns).
    assert "2 claim drop · hot · 66.7% · tied" in g["line"]
    assert "67%" not in g["line"]
    assert "vs 1 kept" not in g["line"]
    assert g["last_yahoo_claim_drop_vs_kept_lean"] == (
        "drop vs kept align · hot|thin"
    )
    assert g["last_yahoo_claim_drop_vs_kept_lean_warn"] is False
    assert g["last_yahoo_claim_drop_vs_kept_delta_pp"] == 33.4
    assert g["last_yahoo_claim_drop_vs_kept_delta_severity"] == "wide"
    assert g["last_yahoo_claim_drop_vs_kept_lean_vs_delta"] == "align · wide"
    assert g["last_yahoo_claim_drop_vs_kept_lean_vs_delta_warn"] is True
    assert g["last_yahoo_claim_drop_vs_kept_delta_lead"] == "drop"
    assert g["last_yahoo_claim_drop_vs_kept_delta_lead_size"] == 2.0
    assert g["last_yahoo_claim_drop_vs_kept_delta_lead_size_louder_pct"] == 66.7
    assert g["last_yahoo_claim_drop_vs_kept_delta_lead_size_quieter_pct"] == 33.3
    assert g["claim_lean"] == (
        "vs 1 kept · thin · 33.3% · drop vs kept align · hot|thin"
        " · Δ wide · +33.4pp · lean vs Δ align · wide · Δ lead · drop"
        " · Δ lead size · 2× · Δ lead size sides · drop 66.7% · kept 33.3%"
    )
    assert g["claim_lean_warn"] is True
    assert g["claim_lean_meta"] == "warn · not thin · drop vs kept · lean/Δ"
    assert g["claim_lean_open"] is True
    assert "1 dead · 1 stale" not in g["line"]
    assert g["line"].index("2 claim drop") < g["line"].index("discovery-only")
    # Hot claim share escalates a fresh cache tone.
    assert g["tone"] == "aging"


def test_universe_discovery_glance_claim_drop_on_fail(tmp_path) -> None:
    """xang1234 #726: claim drop after fail class, before screen fraction."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    fail = (now - timedelta(minutes=10)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {"AAPL": {}},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_discovery_status": "failed",
                    "last_yahoo_discovery_fail": fail,
                    "last_yahoo_discovery_error": "empty",
                    "last_yahoo_claim_drops": 1,
                    "last_yahoo_claim_drops_dead": 0,
                    "last_yahoo_claim_drops_stale": 1,
                    "last_yahoo_screens_ok": 0,
                    "last_yahoo_screens_failed": 3,
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["last_yahoo_claim_drops"] == 1
    assert g["last_yahoo_claim_drop_share_pct"] == 33.3
    assert g["last_yahoo_claim_drop_share_severity"] == "ok"
    assert g["last_yahoo_claim_drop_kept_n"] == 2
    assert g["last_yahoo_claim_drop_kept_pct"] == 66.7
    assert g["last_yahoo_claim_drop_kept_severity"] == "ok"
    assert g["last_yahoo_claim_drop_dead"] == 0
    assert g["last_yahoo_claim_drop_stale"] == 1
    assert g["last_yahoo_claim_drop_reason_lead"] is None
    assert g["last_yahoo_claim_drop_reason_sample_gap"] is None
    # Mid/mid severities → lean silent; vs-kept stays on the primary clip.
    assert g["last_yahoo_claim_drop_vs_kept_lean"] is None
    assert g["claim_lean"] == ""
    assert "1 claim drop · 33.3% · vs 2 kept · 66.7% · stale" in g["line_core"]
    assert "67%" not in g["line_core"]
    assert "lead" not in g["line_core"].split("stale", 1)[-1]
    assert g["line_core"].index("empty") < g["line_core"].index("1 claim drop")
    assert g["line_core"].index("1 claim drop") < g["line_core"].index("0/3")


def test_universe_discovery_glance_claim_drop_reason_lead(tmp_path) -> None:
    """xang1234 multi-meter: strict dead/stale lead after reason sides."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_added": 1,
                    "last_yahoo_claim_drops": 3,
                    "last_yahoo_claim_drops_dead": 1,
                    "last_yahoo_claim_drops_stale": 2,
                    "last_yahoo_discovery_status": "ok",
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["last_yahoo_claim_drop_dead"] == 1
    assert g["last_yahoo_claim_drop_stale"] == 2
    assert g["last_yahoo_claim_drop_reason_lead"] == "stale"
    assert g["last_yahoo_claim_drop_reason_lead_pct"] == 66.7
    assert g["last_yahoo_claim_drop_reason_sample_gap"] is None
    assert "lead stale · 66.7%" in g["line"]
    assert "67%" not in g["line"]
    assert "1 dead · 2 stale" not in g["line"]
    # Stale side still escalates a fresh cache tone.
    assert g["tone"] == "aging"
    assert g["last_yahoo_claim_live"] == 0
    assert "claim live" not in g["line"]


def test_universe_discovery_glance_claim_live_stuck(tmp_path) -> None:
    """xang1234 stuck-asset: hung claim still held after peers go green."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_added": 1,
                    "last_yahoo_claim_live": 1,
                    "last_yahoo_claim_live_screens": ["day_gainers"],
                    "last_yahoo_discovery_status": "ok",
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["last_yahoo_claim_live"] == 1
    assert g["last_yahoo_claim_live_screens"] == ["gainers"]
    assert g["last_yahoo_claim_live_screen_sample_gap"] is None
    assert g["last_yahoo_claim_live_share_pct"] == 33.3
    assert g["last_yahoo_claim_live_share_severity"] == "ok"
    assert g["last_yahoo_claim_live_free_n"] == 2
    assert g["last_yahoo_claim_live_free_pct"] == 66.7
    assert g["last_yahoo_claim_live_free_severity"] == "ok"
    # Mid/mid severities → lean silent; vs-free stays on the primary clip.
    assert g["last_yahoo_claim_live_vs_free_lean"] is None
    assert g["claim_lean"] == ""
    assert (
        "1 claim live · last gainers · 33.3% · vs 2 free · 66.7%" in g["line"]
    )
    assert "67%" not in g["line"]
    assert "tied" not in g["line"]
    assert g["line"].index("1 claim live") < g["line"].index("last gainers")
    assert g["line"].index("last gainers") < g["line"].index("33.3%")
    assert g["line"].index("1 claim live") < g["line"].index("discovery-only")
    # Live hung claim escalates a fresh cache tone.
    assert g["tone"] == "aging"


def test_universe_discovery_glance_claim_live_share_hot(tmp_path) -> None:
    """portfolio AI count≠share: 2/3 live hot; lean folds vs-free."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_added": 1,
                    "last_yahoo_claim_live": 2,
                    "last_yahoo_claim_live_screens": [
                        "day_gainers",
                        "day_losers",
                    ],
                    "last_yahoo_discovery_status": "ok",
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["last_yahoo_claim_live"] == 2
    assert g["last_yahoo_claim_live_screens"] == ["gainers", "losers"]
    assert g["last_yahoo_claim_live_screen_sample_gap"] == "tied"
    assert g["last_yahoo_claim_live_share_pct"] == 66.7
    assert g["last_yahoo_claim_live_share_severity"] == "hot"
    assert g["last_yahoo_claim_live_free_n"] == 1
    assert g["last_yahoo_claim_live_free_pct"] == 33.3
    assert g["last_yahoo_claim_live_free_severity"] == "thin"
    # Severity lean spoke → vs-free leaves the primary clip for claim_lean.
    assert (
        "2 claim live · in gainers · losers · tied · hot · 66.7%" in g["line"]
    )
    assert "67%" not in g["line"]
    assert "vs 1 free" not in g["line"]
    assert g["last_yahoo_claim_live_vs_free_lean"] == (
        "live vs free align · hot|thin"
    )
    assert g["last_yahoo_claim_live_vs_free_lean_warn"] is False
    assert g["last_yahoo_claim_live_vs_free_delta_pp"] == 33.4
    assert g["last_yahoo_claim_live_vs_free_delta_severity"] == "wide"
    assert g["last_yahoo_claim_live_vs_free_lean_vs_delta"] == "align · wide"
    assert g["last_yahoo_claim_live_vs_free_lean_vs_delta_warn"] is True
    assert g["last_yahoo_claim_live_vs_free_delta_lead"] == "live"
    assert g["last_yahoo_claim_live_vs_free_delta_lead_size"] == 2.0
    assert g["last_yahoo_claim_live_vs_free_delta_lead_size_louder_pct"] == 66.7
    assert g["last_yahoo_claim_live_vs_free_delta_lead_size_quieter_pct"] == 33.3
    assert g["last_yahoo_claim_hung_vs_live_free"] == (
        "clash · hung vs live-free · live-free align"
    )
    assert g["last_yahoo_claim_hung_vs_live_free_warn"] is True
    assert g["claim_lean"] == (
        "vs 1 free · thin · 33.3% · live vs free align · hot|thin"
        " · Δ wide · +33.4pp · lean vs Δ align · wide · Δ lead · live"
        " · Δ lead size · 2× · Δ lead size sides · live 66.7% · free 33.3%"
        " · hung band · hot"
        " · clash · hung vs live-free · live-free align"
    )
    assert g["claim_lean_warn"] is True
    assert g["claim_lean_meta"] == (
        "warn · hung · not thin · hung vs live-free · lean/Δ"
        " · live vs free · hung band"
    )
    assert g["claim_lean_open"] is True
    assert g["line"].index("in gainers · losers") < g["line"].index("tied")
    assert g["line"].index("tied") < g["line"].index("hot · 66.7%")
    assert "hung vs live-free" not in g["line"]
    assert g["tone"] == "aging"


def test_universe_discovery_glance_claim_drop_kept_vs_live_free(
    tmp_path,
) -> None:
    """Both claim leans spoke → mood agreement under claim_lean fold."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_added": 1,
                    "last_yahoo_claim_drops": 2,
                    "last_yahoo_claim_drops_dead": 2,
                    "last_yahoo_claim_drops_stale": 0,
                    "last_yahoo_claim_live": 2,
                    "last_yahoo_claim_live_screens": [
                        "day_gainers",
                        "day_losers",
                    ],
                    "last_yahoo_discovery_status": "ok",
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["last_yahoo_claim_drop_vs_kept_lean"] == (
        "drop vs kept align · hot|thin"
    )
    assert g["last_yahoo_claim_drop_vs_kept_delta_pp"] == 33.4
    assert g["last_yahoo_claim_drop_vs_kept_delta_severity"] == "wide"
    assert g["last_yahoo_claim_drop_vs_kept_lean_vs_delta"] == "align · wide"
    assert g["last_yahoo_claim_drop_vs_kept_lean_vs_delta_warn"] is True
    assert g["last_yahoo_claim_drop_vs_kept_delta_lead"] == "drop"
    assert g["last_yahoo_claim_drop_vs_kept_delta_lead_size"] == 2.0
    assert (
        "Δ wide · +33.4pp · lean vs Δ align · wide · Δ lead · drop"
        " · Δ lead size · 2× · Δ lead size sides · drop 66.7% · kept 33.3%"
    ) in g["claim_lean"]
    assert g["last_yahoo_claim_live_vs_free_lean"] == (
        "live vs free align · hot|thin"
    )
    assert g["last_yahoo_claim_live_vs_free_delta_pp"] == 33.4
    assert g["last_yahoo_claim_live_vs_free_delta_severity"] == "wide"
    assert g["last_yahoo_claim_live_vs_free_lean_vs_delta"] == "align · wide"
    assert g["last_yahoo_claim_live_vs_free_lean_vs_delta_warn"] is True
    assert g["last_yahoo_claim_live_vs_free_delta_lead"] == "live"
    assert g["last_yahoo_claim_live_vs_free_delta_lead_size"] == 2.0
    assert (
        "Δ wide · +33.4pp · lean vs Δ align · wide · Δ lead · live"
        " · Δ lead size · 2× · Δ lead size sides · live 66.7% · free 33.3%"
    ) in g["claim_lean"]
    assert g["claim_lean"].count("Δ wide · +33.4pp · lean vs Δ align · wide") == 2
    assert g["claim_lean"].count("Δ lead size · 2×") == 2
    assert "67%" not in g["claim_lean"]
    assert g["last_yahoo_claim_drop_kept_vs_live_free"] == (
        "drop-kept vs live-free align · both align"
    )
    assert g["last_yahoo_claim_drop_kept_vs_live_free_warn"] is False
    assert "drop-kept vs live-free align · both align" in g["claim_lean"]
    assert "hung band · hot" in g["claim_lean"]
    assert g["last_yahoo_claim_hung_vs_live_free"] == (
        "clash · hung vs live-free · live-free align"
    )
    assert g["last_yahoo_claim_hung_vs_live_free_warn"] is True
    assert "clash · hung vs live-free · live-free align" in g["claim_lean"]
    assert g["last_yahoo_claim_hung_vs_drop_kept"] == (
        "clash · hung vs drop-kept · drop-kept align"
    )
    assert g["last_yahoo_claim_hung_vs_drop_kept_warn"] is True
    assert "clash · hung vs drop-kept · drop-kept align" in g["claim_lean"]
    assert g["last_yahoo_claim_hung_lf_vs_hung_dk"] == (
        "hung lf vs hung dk align · both clash"
    )
    assert g["last_yahoo_claim_hung_lf_vs_hung_dk_warn"] is True
    assert "hung lf vs hung dk align · both clash" in g["claim_lean"]
    assert g["last_yahoo_claim_hung_meta_vs_dk_lf"] == (
        "clash · hung↔ vs dk/lf · hung clash · dk/lf align"
    )
    assert g["last_yahoo_claim_hung_meta_vs_dk_lf_warn"] is True
    assert "clash · hung↔ vs dk/lf · hung clash · dk/lf align" in g["claim_lean"]
    assert g["claim_lean_warn"] is True
    assert g["claim_lean_meta"] == (
        "warn · hung · not thin · hung↔ vs dk/lf · hung lf vs hung dk"
        " · hung vs drop-kept · hung vs live-free · drop-kept vs live-free"
        " · drop vs kept · lean/Δ · live vs free · hung band"
    )
    assert g["claim_lean_open"] is True
    # Cross meter stays under the fold — primary clip keeps drop/live lead.
    assert "drop-kept vs live-free" not in g["line"]
    assert "hung vs live-free" not in g["line"]
    assert "hung vs drop-kept" not in g["line"]
    assert "hung lf vs hung dk" not in g["line"]
    assert "hung↔ vs dk/lf" not in g["line"]
    assert "hung band" not in g["line"]


def test_universe_discovery_glance_claim_live_legacy_silent_screens(
    tmp_path,
) -> None:
    """Count-only meta (no screen list) stays silent on last/in names."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_added": 1,
                    "last_yahoo_claim_live": 1,
                    "last_yahoo_discovery_status": "ok",
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["last_yahoo_claim_live"] == 1
    assert g["last_yahoo_claim_live_screens"] == []
    assert "1 claim live · 33.3% · vs 2 free · 66.7%" in g["line"]
    assert "67%" not in g["line"]
    assert "last " not in g["line"]
    assert " in " not in g["line"]
    assert g["last_yahoo_claim_drop_vs_live_lead"] is None
    assert "drop/live" not in g["line"]
    assert "lead drop" not in g["line"]
    assert "lead live" not in g["line"]


def test_universe_discovery_glance_claim_drop_vs_live_lead(tmp_path) -> None:
    """xang1234 multi-meter: drop vs live lead after both claim bits."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_added": 1,
                    "last_yahoo_claim_drops": 2,
                    "last_yahoo_claim_drops_dead": 2,
                    "last_yahoo_claim_drops_stale": 0,
                    "last_yahoo_claim_live": 1,
                    "last_yahoo_claim_live_screens": ["day_gainers"],
                    "last_yahoo_discovery_status": "ok",
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["last_yahoo_claim_drops"] == 2
    assert g["last_yahoo_claim_live"] == 1
    assert g["last_yahoo_claim_drop_vs_live_lead"] == "drop"
    assert g["last_yahoo_claim_drop_vs_live_lead_pct"] == 66.7
    assert g["last_yahoo_claim_drop_vs_live_sample_gap"] is None
    # Fields keep share nests; line omits them so lead survives the 128 clip.
    assert g["last_yahoo_claim_drop_share_pct"] == 66.7
    assert g["last_yahoo_claim_live_share_pct"] == 33.3
    assert "hot · 66.7%" not in g["line"]
    assert "vs 1 kept" not in g["line"]
    assert "vs 2 free" not in g["line"]
    assert (
        "2 claim drop · dead · 1 claim live · last gainers · lead drop · 66.7%"
        in g["line"]
    )
    assert "67%" not in g["line"]
    assert g["line"].index("claim live") < g["line"].index("lead drop")
    assert g["line"].index("lead drop") < g["line"].index("discovery-only")
    assert "drop/live tied" not in g["line"]
    assert g["tone"] == "aging"


def test_universe_discovery_glance_claim_drop_vs_live_tied(tmp_path) -> None:
    """Equal drop+live speaks drop/live tied (distinct from screen tied)."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_added": 1,
                    "last_yahoo_claim_drops": 1,
                    "last_yahoo_claim_drops_dead": 0,
                    "last_yahoo_claim_drops_stale": 1,
                    "last_yahoo_claim_live": 1,
                    "last_yahoo_claim_live_screens": ["day_losers"],
                    "last_yahoo_discovery_status": "ok",
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["last_yahoo_claim_drop_vs_live_lead"] is None
    assert g["last_yahoo_claim_drop_vs_live_sample_gap"] == "drop/live tied"
    assert g["last_yahoo_claim_drop_share_pct"] == 33.3
    assert g["last_yahoo_claim_live_free_n"] == 2
    assert "vs 2 kept" not in g["line"]
    assert "vs 2 free" not in g["line"]
    assert (
        "1 claim drop · stale · 1 claim live · last losers · drop/live tied"
        in g["line"]
    )
    assert g["line"].index("claim live") < g["line"].index("drop/live tied")
    assert "lead drop" not in g["line"]
    assert "lead live" not in g["line"]


def test_universe_discovery_glance_dropped_movers_speaks_venue(tmp_path) -> None:
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_added": 1,
                    "last_yahoo_dropped": 2,
                    "last_yahoo_dropped_venue": "US",
                    "last_yahoo_discovery_status": "ok",
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["last_yahoo_dropped_venue"] == "US"
    assert "dropped 2 · US" in g["line"]


def test_universe_discovery_glance_partial_skip_prune(tmp_path) -> None:
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_added": 1,
                    "last_yahoo_dropped": 0,
                    "last_yahoo_prune_skipped": True,
                    "last_yahoo_screens_ok": 2,
                    "last_yahoo_screens_failed": 1,
                    "last_yahoo_discovery_status": "ok",
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["last_yahoo_prune_skipped"] is True
    assert g["tone"] == "fresh"
    assert "partial · skip prune" in g["line"]
    assert "dropped" not in g["line"]
    assert "discovery-only" in g["line"]


def test_universe_discovery_glance_fail_path_hides_dropped(tmp_path) -> None:
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {"AAPL": {}},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_discovery_status": "failed",
                    "last_yahoo_discovery_fail": last,
                    "last_yahoo_dropped": 4,
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["yahoo_failed"] is True
    assert g["last_yahoo_dropped"] == 4
    assert "dropped 4" not in g["line"]
    assert "Yahoo fail" in g["line"]


def test_universe_discovery_glance_yahoo_fail_preserve_defensive(tmp_path) -> None:
    """Yahoo fail ≠ freeze — speak TP/SL live (tradermonty peer)."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {"AAPL": {}},
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_discovery_status": "failed",
                },
            }
        ),
        encoding="utf-8",
    )
    g = build_universe_discovery_glance(tmp_path, now=now)
    assert g["yahoo_failed"] is True
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert g["line_core"].startswith("TP/SL live")
    assert g["line"].count("TP/SL live") == 1
    assert "Yahoo fail" in g["line"]
    assert "retry due" in g["line"]
    thin = build_universe_discovery_glance(tmp_path, now=now, fail_line_n=20)
    assert thin["defensive_exits_live"] is True
    assert thin["line"].startswith("TP/SL live")
    assert thin["line"].endswith("…")


def test_universe_discovery_glance_empty_preserve_defensive(tmp_path) -> None:
    """Empty survivors ≠ freeze — speak TP/SL live; healthy cache stays calm."""
    now = datetime(2026, 9, 11, 10, 0, tzinfo=timezone.utc)
    last = (now - timedelta(hours=6)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {
                    "AAPL": {"sector": "yahoo_mover", "exchange": "US"},
                    "SAP.DE": {"sector": "curated", "exchange": "XETRA"},
                },
                "meta": {
                    "last_yahoo_discovery": last,
                    "last_yahoo_discovery_status": "empty",
                    "last_yahoo_screens_ok": 3,
                    "last_yahoo_screens_failed": 0,
                },
            }
        ),
        encoding="utf-8",
    )
    empty = build_universe_discovery_glance(tmp_path, now=now)
    assert empty["yahoo_empty_survivors"] is True
    assert empty["defensive_exits_live"] is True
    assert empty["line_core"].startswith("TP/SL live")
    assert empty["line_core"].count("TP/SL live") == 1
    assert "empty" in empty["line_core"]
    thin = build_universe_discovery_glance(tmp_path, now=now, line_n=20)
    assert thin["line_core"].startswith("TP/SL live")

    (tmp_path / "stock_universe.json").write_text(
        json.dumps({"stocks": {}, "meta": {"last_yahoo_discovery": last}}),
        encoding="utf-8",
    )
    fresh = build_universe_discovery_glance(tmp_path, now=now)
    assert fresh["tone"] == "fresh"
    assert fresh["defensive_exits_live"] is False
    assert "TP/SL live" not in fresh["line"]

    never = build_universe_discovery_glance(tmp_path / "missing")
    assert never["age_label"] == "never"
    assert never["defensive_exits_live"] is False
    assert "TP/SL live" not in never["line"]


def test_scan_log_universe_glance_hides_later_yahoo_cache(tmp_path) -> None:
    """A Friday archive must not inherit Monday's fresh Yahoo cache age."""
    now = datetime(2026, 12, 21, 7, 20, tzinfo=timezone.utc)
    last = (now - timedelta(minutes=55)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps({"meta": {"last_yahoo_discovery": last}}),
        encoding="utf-8",
    )
    live = build_universe_discovery_glance(tmp_path, now=now)
    assert "cache 55m ago" in live["line"]
    assert "fresh" in live["line"]
    friday = build_scan_log_universe_discovery_glance(
        tmp_path,
        scan_time="2026-12-18T23:49:10Z",
        now=now,
    )
    assert friday["line"] == "universe stamp missing"
    assert "cache" not in friday["line"]
    assert "fresh" not in friday["line"]
    today = build_scan_log_universe_discovery_glance(
        tmp_path,
        scan_time="2026-12-21T07:13:30Z",
        now=now,
    )
    assert "cache 55m ago" in today["line"]
    body_only = build_scan_log_universe_discovery_glance(
        tmp_path,
        body="Generated: 2026-12-18T23:49:10Z\n",
        now=now,
    )
    assert body_only["line"] == "universe stamp missing"
    missing = build_scan_log_universe_discovery_glance(
        tmp_path, scan_time=True, body="no clock", now=now
    )
    assert missing["line"] == "universe clock missing"
    assert "fresh" not in missing["line"]


def test_scan_log_page_universe_hides_live_yahoo_cache(tmp_path, monkeypatch) -> None:
    """Live Yahoo cache age must not sit beside a Friday archive."""
    from starlette.testclient import TestClient

    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    now = datetime.now(timezone.utc)
    last = (now - timedelta(minutes=12)).replace(tzinfo=None).isoformat()
    (tmp_path / "stock_universe.json").write_text(
        json.dumps({"meta": {"last_yahoo_discovery": last}}),
        encoding="utf-8",
    )
    arch = tmp_path / "archive"
    arch.mkdir()
    (arch / "opportunities_20261218_234910.txt").write_text(
        "PAPER SCAN OPPORTUNITY LIST\n"
        "Generated: 2026-12-18T23:49:10Z\n"
        "Session: US closed · Xetra closed · crypto live\n"
        "SUMMARY:\n",
        encoding="utf-8",
    )
    (arch / "opportunities_20261218_234910.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-18T23:49:10Z",
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        ),
        encoding="utf-8",
    )
    import openbb_backend.main as backend

    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    page = TestClient(backend.app).get("/desk/scan-log/2026-12-18")
    assert page.status_code == 200
    universe = page.text.split('id="scan-log-universe-h"', 1)[1].split(
        "</section>", 1
    )[0]
    body = universe.split("universe-discovery-glance-body", 1)[1].split(
        "</span>", 1
    )[0]
    assert "universe stamp missing" in body
    assert "cache" not in body
    assert "fresh" not in body
    assert "Yahoo cache for this UTC day" in page.text
    live = TestClient(backend.app).get("/desk")
    assert live.status_code == 200
    assert "discovery-only" in live.text
    assert "universe stamp missing" not in live.text
