"""Offline tests for Yahoo movers → universe discovery helpers."""

from stock_checker.yahoo_universe_discovery import (
    YahooScreenEmptyError,
    _quotes_from_screen_payload,
    bump_yahoo_fail_streak,
    classify_yahoo_discovery_error,
    clear_yahoo_discovery_error,
    clear_yahoo_fail_streak,
    discover_yahoo_mover_report,
    discover_yahoo_mover_symbols,
    screen_payload_failed,
    screens_bundle_failed,
    yahoo_discovery_lease_wait_only,
    screens_bundle_partial,
    set_yahoo_discovery_error,
    yahoo_discovery_claim_drop_reasons,
    yahoo_discovery_claim_drop_share,
    yahoo_discovery_claim_drops,
    yahoo_discovery_claim_drop_vs_kept,
    yahoo_discovery_claim_drop_vs_kept_delta,
    yahoo_discovery_claim_drop_vs_kept_delta_lead,
    yahoo_discovery_claim_drop_vs_kept_delta_lead_size,
    yahoo_discovery_claim_drop_vs_kept_lean,
    yahoo_discovery_claim_drop_kept_vs_live_free,
    yahoo_discovery_claim_hung_band,
    yahoo_discovery_claim_hung_lf_vs_hung_dk,
    yahoo_discovery_claim_hung_meta_vs_dk_lf,
    yahoo_discovery_claim_hung_vs_drop_kept,
    yahoo_discovery_claim_hung_vs_live_free,
    yahoo_discovery_claim_lean_meta,
    yahoo_discovery_claim_lean_open,
    yahoo_discovery_claim_live,
    yahoo_discovery_claim_live_share,
    yahoo_discovery_claim_live_vs_free,
    yahoo_discovery_claim_live_vs_free_delta,
    yahoo_discovery_claim_live_vs_free_delta_lead,
    yahoo_discovery_claim_live_vs_free_delta_lead_size,
    yahoo_discovery_claim_live_vs_free_lean,
    yahoo_discovery_error_class,
    yahoo_discovery_error_sides,
    yahoo_fail_error_also_bit,
    yahoo_fail_error_also_counts,
    yahoo_fail_error_also_share,
    yahoo_fail_error_also_vs_delta,
    yahoo_fail_error_also_vs_delta_lead,
    yahoo_fail_error_also_vs_delta_lead_size,
    yahoo_fail_error_also_vs_delta_lead_size_sides,
    yahoo_fail_error_also_vs_delta_lead_size_sides_delta,
    yahoo_fail_error_also_vs_delta_lead_size_sides_share,
    yahoo_fail_error_also_vs_delta_lead_size_sides_share_delta,
    yahoo_fail_error_also_vs_delta_lead_size_sides_share_vs_gap,
    yahoo_fail_mix_lean_meta,
    yahoo_fail_cascade_lean_meta,
    yahoo_fail_error_also_vs_lean,
    yahoo_fail_error_also_vs_lean_vs_delta,
    yahoo_fail_error_also_vs_winner,
    yahoo_fail_error_seed_fail_vs_budget,
    yahoo_fail_error_seed_vs_fail,
    yahoo_fail_error_vs_budget,
    yahoo_fail_error_vs_fail,
    yahoo_fail_error_vs_seed,
    yahoo_fail_plan_held,
    yahoo_fail_streak,
    yahoo_fail_streak_seed_fail_vs_budget,
    yahoo_fail_streak_seed_vs_fail,
    yahoo_fail_streak_vs_budget,
    yahoo_fail_streak_vs_fail,
    yahoo_fail_streak_vs_seed,
)


def test_classify_yahoo_discovery_error_bundle_and_exc():
    """xang1234 #639: dead movers named by kind (empty/thin/timeout/http)."""
    assert (
        classify_yahoo_discovery_error(screens_ok=0, screens_failed=3) == "empty"
    )
    assert (
        classify_yahoo_discovery_error(screens_ok=1, screens_failed=2) == "thin"
    )
    assert (
        classify_yahoo_discovery_error(
            screens_ok=0, screens_failed=3, timeout_fails=3
        )
        == "timeout"
    )
    assert (
        classify_yahoo_discovery_error(
            screens_ok=0, screens_failed=3, timeout_fails=2
        )
        == "timeout"
    )
    assert (
        classify_yahoo_discovery_error(
            screens_ok=0, screens_failed=3, timeout_fails=1
        )
        == "empty"
    )
    assert (
        classify_yahoo_discovery_error(
            screens_ok=0, screens_failed=3, inflight_fails=3
        )
        == "inflight"
    )
    assert (
        classify_yahoo_discovery_error(
            screens_ok=0, screens_failed=3, timeout_fails=1, inflight_fails=2
        )
        == "inflight"
    )
    assert (
        classify_yahoo_discovery_error(
            screens_ok=0, screens_failed=3, timeout_fails=2, inflight_fails=1
        )
        == "timeout"
    )
    assert classify_yahoo_discovery_error(TimeoutError("timed out")) == "timeout"
    assert (
        classify_yahoo_discovery_error(
            TimeoutError("yahoo screen day_gainers still in flight — timed out")
        )
        == "inflight"
    )
    assert classify_yahoo_discovery_error(RuntimeError("HTTP 403")) == "http"
    # tradermonty #707: bare 403 stays http; entitlement marker → plan.
    assert (
        classify_yahoo_discovery_error(
            RuntimeError("HTTP 403 Forbidden: Restricted Endpoint")
        )
        == "plan"
    )
    assert (
        classify_yahoo_discovery_error(
            RuntimeError("HTTP Error 403: Premium Query Parameter")
        )
        == "plan"
    )
    # Marker alone (no 402/403) must not invent a plan wall.
    assert (
        classify_yahoo_discovery_error(RuntimeError("Restricted Endpoint"))
        == "error"
    )
    # FinRobot #119: 402 / payment-required is plan entitlement, not http flake.
    assert classify_yahoo_discovery_error(RuntimeError("HTTP 402")) == "plan"
    assert (
        classify_yahoo_discovery_error(
            RuntimeError("HTTP Error 402: Payment Required")
        )
        == "plan"
    )
    assert (
        classify_yahoo_discovery_error(
            RuntimeError("FMP account payment/plan access required")
        )
        == "plan"
    )
    # tradermonty #888: 429 / rate-limit is not generic http (and not plan).
    assert classify_yahoo_discovery_error(RuntimeError("HTTP 429")) == "rate"
    assert (
        classify_yahoo_discovery_error(
            RuntimeError("HTTP Error 429: Too Many Requests")
        )
        == "rate"
    )
    assert (
        classify_yahoo_discovery_error(RuntimeError("Yahoo rate limit exceeded"))
        == "rate"
    )

    class _StatusExc(Exception):
        """Stub with `.code` — name must not contain ``http`` (that alone → http)."""

        def __init__(self, code: object, msg: str = "provider failed") -> None:
            super().__init__(msg)
            self.code = code

    # Opaque body still classifies via HTTP status (urllib/requests-style).
    assert classify_yahoo_discovery_error(_StatusExc(429)) == "rate"
    assert classify_yahoo_discovery_error(_StatusExc(402)) == "plan"
    # tradermonty #707: code=403 + entitlement body → plan; bare 403 → http.
    assert (
        classify_yahoo_discovery_error(
            _StatusExc(403, "Restricted Endpoint")
        )
        == "plan"
    )
    assert classify_yahoo_discovery_error(_StatusExc(403)) == "http"
    # Refuse bool — True must not invent plan/rate via code=True.
    assert classify_yahoo_discovery_error(_StatusExc(True)) == "error"
    assert classify_yahoo_discovery_error(_StatusExc(False)) == "error"
    assert classify_yahoo_discovery_error(YahooScreenEmptyError("empty")) == "empty"
    assert classify_yahoo_discovery_error(RuntimeError("boom")) == "error"
    # requests-style status_code (no urllib .code).
    class _StatusCodeExc(Exception):
        def __init__(self, status_code: object) -> None:
            super().__init__("provider failed")
            self.status_code = status_code

    assert classify_yahoo_discovery_error(_StatusCodeExc(429)) == "rate"
    assert classify_yahoo_discovery_error(_StatusCodeExc(402)) == "plan"
    # YahooScreenEmptyError-from-HTTP: cause hop (live fetch wraps yf errors).
    wrapped_429 = YahooScreenEmptyError("day_gainers")
    wrapped_429.__cause__ = _StatusExc(429)
    assert classify_yahoo_discovery_error(wrapped_429) == "rate"
    wrapped_402 = YahooScreenEmptyError("day_losers")
    wrapped_402.__cause__ = _StatusExc(402)
    assert classify_yahoo_discovery_error(wrapped_402) == "plan"
    wrapped_403 = YahooScreenEmptyError("most_actives")
    wrapped_403.__cause__ = RuntimeError("HTTP 403")
    assert classify_yahoo_discovery_error(wrapped_403) == "http"
    wrapped_403_plan = YahooScreenEmptyError("most_actives")
    wrapped_403_plan.__cause__ = RuntimeError(
        "HTTP 403 Forbidden: Restricted Endpoint"
    )
    assert classify_yahoo_discovery_error(wrapped_403_plan) == "plan"
    # Bundle path: rate/plan counts beat silent empty when they own fails.
    assert (
        classify_yahoo_discovery_error(
            screens_ok=0, screens_failed=3, rate_fails=3
        )
        == "rate"
    )
    assert (
        classify_yahoo_discovery_error(
            screens_ok=0, screens_failed=3, plan_fails=2, rate_fails=1
        )
        == "plan"
    )
    assert (
        classify_yahoo_discovery_error(
            screens_ok=0, screens_failed=3, http_fails=3
        )
        == "http"
    )
    # True empty (no typed HTTP sides) stays empty.
    assert (
        classify_yahoo_discovery_error(
            screens_ok=0, screens_failed=2, rate_fails=0
        )
        == "empty"
    )


def test_set_yahoo_discovery_error_allows_plan():
    """plan is allowlisted so desk can speak it (not coerced to error)."""
    meta: dict = {}
    assert set_yahoo_discovery_error(meta, "plan") == "plan"
    assert meta["last_yahoo_discovery_error"] == "plan"
    assert yahoo_discovery_error_class(meta) == "plan"


def test_set_yahoo_discovery_error_allows_rate():
    """rate is allowlisted so desk can speak 429 (not coerced to error)."""
    meta: dict = {}
    assert set_yahoo_discovery_error(meta, "rate") == "rate"
    assert meta["last_yahoo_discovery_error"] == "rate"
    assert yahoo_discovery_error_class(meta) == "rate"
    # Rate stays in the auto-retry circuit (unlike plan).
    assert not yahoo_fail_plan_held(
        {"last_yahoo_discovery_status": "failed", "last_yahoo_discovery_error": "rate"}
    )


def test_yahoo_fail_error_also_bit_timeout_inflight_mix():
    """Winning class alone hid the other spend side (xang1234 #639)."""
    assert (
        yahoo_fail_error_also_bit(
            "inflight", timeout_fails=1, inflight_fails=2
        )
        == "+timeout"
    )
    assert (
        yahoo_fail_error_also_bit(
            "timeout", timeout_fails=2, inflight_fails=1
        )
        == "+held"
    )
    assert (
        yahoo_fail_error_also_bit(
            "inflight", timeout_fails=0, inflight_fails=3
        )
        == ""
    )
    assert (
        yahoo_fail_error_also_bit(
            "timeout", timeout_fails=3, inflight_fails=0
        )
        == ""
    )
    assert (
        yahoo_fail_error_also_bit("empty", timeout_fails=1, inflight_fails=1)
        == ""
    )


def test_yahoo_fail_error_also_share_hidden_side():
    """+timeout / +held alone hid whether the other spend is half or a sliver."""
    assert yahoo_fail_error_also_share(
        "inflight", timeout_fails=1, inflight_fails=1
    ) == ("hot · 50%", 50, "hot")
    assert yahoo_fail_error_also_share(
        "timeout", timeout_fails=3, inflight_fails=1
    ) == ("quiet · 25%", 25, "quiet")
    assert yahoo_fail_error_also_share(
        "timeout", timeout_fails=2, inflight_fails=1
    ) == ("33.3%", 33.3, "ok")
    assert "67%" not in yahoo_fail_error_also_share(
        "inflight", timeout_fails=1, inflight_fails=2
    )[0]
    assert yahoo_fail_error_also_share(
        "inflight", timeout_fails=0, inflight_fails=3
    ) == ("", None, "")
    assert yahoo_fail_error_also_share(
        "empty", timeout_fails=1, inflight_fails=1
    ) == ("", None, "")
    assert yahoo_fail_error_also_share("timeout", timeout_fails="x", inflight_fails=1) == (
        "",
        None,
        "",
    )


def test_yahoo_fail_error_also_vs_winner_named_share():
    """Hidden % alone hid the named class's ownership of the mix."""
    assert yahoo_fail_error_also_vs_winner(
        "inflight", timeout_fails=1, inflight_fails=2
    ) == ("vs inflight · 66.7%", 66.7, "ok")
    assert "67%" not in yahoo_fail_error_also_vs_winner(
        "inflight", timeout_fails=1, inflight_fails=2
    )[0]
    assert yahoo_fail_error_also_vs_winner(
        "timeout", timeout_fails=3, inflight_fails=1
    ) == ("vs timeout · strong · 75%", 75, "strong")
    assert yahoo_fail_error_also_vs_winner(
        "inflight", timeout_fails=1, inflight_fails=1
    ) == ("vs inflight · 50%", 50, "ok")
    assert yahoo_fail_error_also_vs_winner(
        "inflight", timeout_fails=0, inflight_fails=3
    ) == ("", None, "")
    assert yahoo_fail_error_also_vs_winner(
        "empty", timeout_fails=1, inflight_fails=1
    ) == ("", None, "")
    assert yahoo_fail_error_also_vs_winner(
        "timeout", timeout_fails="x", inflight_fails=1
    ) == ("", None, "")


def test_yahoo_fail_error_also_counts_scale():
    """Mix % hid one hung screen versus a wide timeout/inflight outage."""
    assert (
        yahoo_fail_error_also_counts(
            "inflight", timeout_fails=1, inflight_fails=2
        )
        == "1 timeout · 2 held"
    )
    assert (
        yahoo_fail_error_also_counts(
            "timeout", timeout_fails=8, inflight_fails=8
        )
        == "8 timeout · 8 held"
    )
    assert (
        yahoo_fail_error_also_counts("timeout", timeout_fails=2, inflight_fails=0)
        == ""
    )
    assert (
        yahoo_fail_error_also_counts("empty", timeout_fails=1, inflight_fails=1)
        == ""
    )
    assert (
        yahoo_fail_error_also_counts("timeout", timeout_fails="x", inflight_fails=1)
        == ""
    )


def test_yahoo_fail_error_also_vs_lean_extremes():
    """Hidden % beside winner % hid quiet-agrees-strong and a 50/50 overclaim."""
    assert yahoo_fail_error_also_vs_lean("quiet", "strong") == (
        "align · quiet|strong",
        False,
    )
    assert yahoo_fail_error_also_vs_lean("hot", "ok") == (
        "clash · hidden hot · winner ok",
        True,
    )
    assert yahoo_fail_error_also_vs_lean("ok", "ok") == ("", False)
    assert yahoo_fail_error_also_vs_lean("", "strong") == ("", False)
    assert yahoo_fail_error_also_vs_lean("quiet", "ok") == (
        "clash · hidden quiet · winner ok",
        False,
    )


def test_yahoo_fail_error_also_vs_delta_spread():
    """Lean labels hid a wide quiet|strong gap and a 50/50 that sits together."""
    assert yahoo_fail_error_also_vs_delta(25, 75) == (
        "Δ wide · -50pp",
        -50,
        "wide",
    )
    assert yahoo_fail_error_also_vs_delta(50, 50) == ("Δ thin · 0pp", 0, "thin")
    assert yahoo_fail_error_also_vs_delta(60, 40) == (
        "Δ wide · +20pp",
        20,
        "wide",
    )
    assert yahoo_fail_error_also_vs_delta(55, 45) == ("", None, "")
    assert yahoo_fail_error_also_vs_delta(None, 75) == ("", None, "")
    # 33.3 − 66.7 → -33.4pp, not whole -34pp.
    assert yahoo_fail_error_also_vs_delta(33.3, 66.7) == (
        "Δ wide · -33.4pp",
        -33.4,
        "wide",
    )


def test_yahoo_fail_error_also_vs_lean_vs_delta():
    """Lean spoke ≠ Δ mid silent; confirm when both spoke (Mode A / Screener peer)."""
    assert yahoo_fail_error_also_vs_lean_vs_delta(
        "align · quiet|strong", "wide"
    ) == ("align · wide", False)
    assert yahoo_fail_error_also_vs_lean_vs_delta(
        "clash · hidden hot · winner ok", "thin"
    ) == ("align · thin", False)
    assert yahoo_fail_error_also_vs_lean_vs_delta(
        "clash · hidden hot · winner ok", "wide"
    ) == ("align · wide", True)
    assert yahoo_fail_error_also_vs_lean_vs_delta(
        "clash · hidden hot · winner ok", ""
    ) == ("clash · lean · Δ mid", True)
    assert yahoo_fail_error_also_vs_lean_vs_delta("", "wide") == ("", False)
    # Refuse bool lean — str(True) must not unlock lean-vs-Δ after lean never spoke.
    assert yahoo_fail_error_also_vs_lean_vs_delta(True, "wide") == ("", False)
    assert yahoo_fail_error_also_vs_lean_vs_delta(False, "thin") == ("", False)
    assert yahoo_fail_error_also_vs_lean_vs_delta(
        "align · quiet|strong", True
    ) == ("", False)


def test_yahoo_fail_error_also_vs_delta_lead_names_louder_side():
    """Signed Δ hid whether timeout or held owns the spread."""
    assert yahoo_fail_error_also_vs_delta_lead("inflight", -50, "wide") == (
        "Δ lead · held"
    )
    assert yahoo_fail_error_also_vs_delta_lead("timeout", 20, "wide") == (
        "Δ lead · held"
    )
    assert yahoo_fail_error_also_vs_delta_lead("timeout", -50, "wide") == (
        "Δ lead · timeout"
    )
    assert yahoo_fail_error_also_vs_delta_lead("timeout", 0, "thin") == ""
    assert yahoo_fail_error_also_vs_delta_lead("timeout", 15, "") == ""
    assert yahoo_fail_error_also_vs_delta_lead("empty", -50, "wide") == ""
    # True→1pp must not invent Δ lead · held
    assert yahoo_fail_error_also_vs_delta_lead("inflight", True, "wide") == ""
    assert yahoo_fail_error_also_vs_delta_lead("inflight", False, "thin") == ""


def test_yahoo_fail_error_also_vs_delta_refuses_bool_share_pct():
    """tradermonty #700/#655: True→1pp / False→0pp must not invent Δ thin · +1pp."""
    assert yahoo_fail_error_also_vs_delta(True, False) == ("", None, "")
    assert yahoo_fail_error_also_vs_delta(False, True) == ("", None, "")
    assert yahoo_fail_error_also_vs_delta(True, 50) == ("", None, "")
    assert yahoo_fail_error_also_vs_delta(25, 75) == (
        "Δ wide · -50pp",
        -50,
        "wide",
    )


def test_yahoo_fail_error_also_vs_delta_lead_size_ratio():
    """Lead name hid a 3× ownership gap versus a near tie."""
    assert yahoo_fail_error_also_vs_delta_lead_size(
        "Δ lead · held", 25, 75
    ) == ("Δ lead size · 3×", 3.0)
    assert yahoo_fail_error_also_vs_delta_lead_size(
        "Δ lead · timeout", 40, 60
    ) == ("Δ lead size · 1.5×", 1.5)
    assert yahoo_fail_error_also_vs_delta_lead_size("", 25, 75) == ("", None)
    assert yahoo_fail_error_also_vs_delta_lead_size(
        "Δ lead · held", 0, 100
    ) == ("", None)
    assert yahoo_fail_error_also_vs_delta_lead_size(
        "Δ lead · held", None, 75
    ) == ("", None)
    # 1 and 7 are 12.5% and 87.5% → 7×; counts are also 7×.
    assert yahoo_fail_error_also_vs_delta_lead_size(
        "Δ lead · held", 12.5, 87.5, timeout_fails=1, inflight_fails=7
    ) == ("Δ lead size · 7×", 7.0)
    assert yahoo_fail_error_also_vs_delta_lead_size(
        "Δ lead · held", 12.5, 87.5, timeout_fails=0, inflight_fails=0
    ) == ("Δ lead size · 7×", 7.0)
    # 2/3 tenths 66.7 / 33.3 → 2×, not 2.03× from whole 67 / 33.
    assert yahoo_fail_error_also_vs_delta_lead_size(
        "Δ lead · held", 33.3, 66.7
    ) == ("Δ lead size · 2×", 2.0)
    # True→1pp / True→1× must not invent a ownership size speak
    assert yahoo_fail_error_also_vs_delta_lead_size(
        "Δ lead · held", True, True
    ) == ("", None)
    assert yahoo_fail_error_also_vs_delta_lead_size(
        "Δ lead · held", True, 75
    ) == ("", None)


def test_yahoo_fail_error_also_vs_delta_lead_size_sides_both_shares():
    """A 3× ratio hid the two spend sides; counts beat rounded percents."""
    assert yahoo_fail_error_also_vs_delta_lead_size_sides(
        3.0, "inflight", 25, 75
    ) == (
        "Δ lead size sides · held 75% · timeout 25%",
        75,
        25,
    )
    assert yahoo_fail_error_also_vs_delta_lead_size_sides(
        2.0, "inflight", 33.3, 66.7
    ) == (
        "Δ lead size sides · held 66.7% · timeout 33.3%",
        66.7,
        33.3,
    )
    assert yahoo_fail_error_also_vs_delta_lead_size_sides(
        7.0,
        "inflight",
        12,
        88,
        timeout_fails=1,
        inflight_fails=7,
    ) == (
        "Δ lead size sides · held 7 · timeout 1",
        7,
        1,
    )
    assert yahoo_fail_error_also_vs_delta_lead_size_sides(
        3.0,
        "inflight",
        25,
        75,
        timeout_fails=1,
        inflight_fails=3,
    ) == (
        "Δ lead size sides · held 3 · timeout 1",
        3,
        1,
    )
    assert yahoo_fail_error_also_vs_delta_lead_size_sides(
        1.5, "timeout", 40, 60
    ) == (
        "Δ lead size sides · timeout 60% · held 40%",
        60,
        40,
    )
    assert yahoo_fail_error_also_vs_delta_lead_size_sides(
        None, "inflight", 25, 75
    ) == (
        "",
        None,
        None,
    )
    assert yahoo_fail_error_also_vs_delta_lead_size_sides(
        3.0, "inflight", 0, 100
    ) == (
        "",
        None,
        None,
    )
    assert yahoo_fail_error_also_vs_delta_lead_size_sides(
        3.0, "empty", 25, 75
    ) == (
        "",
        None,
        None,
    )
    # True→1.0 size / True→1pp must not invent named sides
    assert yahoo_fail_error_also_vs_delta_lead_size_sides(
        True, "inflight", 25, 75  # type: ignore[arg-type]
    ) == ("", None, None)
    assert yahoo_fail_error_also_vs_delta_lead_size_sides(
        3.0, "inflight", True, True  # type: ignore[arg-type]
    ) == ("", None, None)


def test_yahoo_fail_error_also_vs_delta_lead_size_sides_delta_count_gap():
    """Rounded pp width hid a one-screen gap; percent sides stay silent."""
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_delta(
        "Δ lead size sides · held 3 · timeout 2", 3, 2
    ) == (
        "Δ lead size sides Δ thin · 1 screen",
        1,
        "thin",
    )
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_delta(
        "Δ lead size sides · held 7 · timeout 1", 7, 1
    ) == (
        "Δ lead size sides Δ wide · 6 screens",
        6,
        "wide",
    )
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_delta(
        "Δ lead size sides · held 75% · timeout 25%", 75, 25
    ) == ("", None, "")
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_delta("", 7, 1) == (
        "",
        None,
        "",
    )
    # True→1 / False→0 must not invent thin · 1 screen.
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_delta(
        "Δ lead size sides · held 1 · timeout 0", True, False
    ) == ("", None, "")
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_delta(
        "Δ lead size sides · held 2 · timeout 1", True, 1
    ) == ("", None, "")


def test_yahoo_fail_error_also_vs_delta_lead_size_sides_share_count_pair():
    """Same screen gap can be a concentrated mix or a mild one."""
    wide = "Δ lead size sides Δ wide · 6 screens"
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_share(
        wide, "Δ lead size sides · held 7 · timeout 1", 7, 1
    ) == (
        "Δ lead size sides share · held 87.5% · timeout 12.5%",
        87.5,
        12.5,
    )
    assert "88%" not in yahoo_fail_error_also_vs_delta_lead_size_sides_share(
        wide, "Δ lead size sides · held 7 · timeout 1", 7, 1
    )[0]
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_share(
        wide, "Δ lead size sides · timeout 20 · held 14", 20, 14
    ) == (
        "Δ lead size sides share · timeout 58.8% · held 41.2%",
        58.8,
        41.2,
    )
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_share(
        "Δ lead size sides Δ thin · 1 screen",
        "Δ lead size sides · held 75% · timeout 25%",
        75,
        25,
    ) == ("", None, None)
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_share(
        "", "Δ lead size sides · held 7 · timeout 1", 7, 1
    ) == ("", None, None)
    # True→1 invents a fake 50/50 ownership pair.
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_share(
        wide, "Δ lead size sides · held 1 · timeout 1", True, True
    ) == ("", None, None)
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_share(
        wide, "Δ lead size sides · held 7 · timeout 1", True, 1
    ) == ("", None, None)


def test_yahoo_fail_error_also_vs_delta_lead_size_sides_share_delta_spread():
    """Named % alone hid a lopsided pair vs a near-even mix."""
    wide_share = "Δ lead size sides share · held 87.5% · timeout 12.5%"
    mild_share = "Δ lead size sides share · timeout 58.8% · held 41.2%"
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_share_delta(
        wide_share, 87.5, 12.5
    ) == (
        "Δ lead size sides share Δ wide · +75pp",
        75,
        "wide",
    )
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_share_delta(
        mild_share, 58.8, 41.2
    ) == ("", None, "")
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_share_delta(
        "Δ lead size sides share · held 52% · timeout 48%", 52, 48
    ) == (
        "Δ lead size sides share Δ thin · +4pp",
        4,
        "thin",
    )
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_share_delta(
        "", 88, 12
    ) == ("", None, "")
    # True→1pp / False→0pp must not invent thin · +1pp.
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_share_delta(
        wide_share, True, False
    ) == ("", None, "")
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_share_delta(
        mild_share, True, 41
    ) == ("", None, "")


def test_yahoo_fail_error_also_vs_delta_lead_size_sides_share_vs_gap():
    """Screen-gap severity ≠ ownership-spread severity.

    Wide agreement warns (lopsided outage confirmed). Thin agreement stays calm.
    """
    share_wide = "Δ lead size sides share Δ wide · +75pp"
    share_thin = "Δ lead size sides share Δ thin · +4pp"
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_share_vs_gap(
        share_wide, "wide", "wide"
    ) == (
        "align",
        "Δ lead size sides share vs gap align · wide",
        True,
    )
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_share_vs_gap(
        share_thin, "thin", "thin"
    ) == (
        "align",
        "Δ lead size sides share vs gap align · thin",
        False,
    )
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_share_vs_gap(
        share_wide, "wide", "thin"
    ) == (
        "clash",
        "Δ lead size sides share vs gap clash · screens thin · % wide",
        True,
    )
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_share_vs_gap(
        share_thin, "thin", "wide"
    ) == (
        "clash",
        "Δ lead size sides share vs gap clash · screens wide · % thin",
        True,
    )
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_share_vs_gap(
        "", "wide", "wide"
    ) == ("", "", False)
    assert yahoo_fail_error_also_vs_delta_lead_size_sides_share_vs_gap(
        share_wide, "mid", "wide"
    ) == ("", "", False)


def test_yahoo_fail_mix_lean_meta_names_the_open():
    """Quiet chip names spoken stages; a warned open names align or clash."""
    wide = "Δ lead size sides share vs gap align · wide"
    clash = "Δ lead size sides share vs gap clash · screens thin · % wide"
    assert yahoo_fail_mix_lean_meta(
        share_vs_gap="",
        share_vs_gap_verb="",
        share_vs_gap_warn=False,
        lean_warn=False,
    ) == "quiet"
    body = "+timeout · 1 timeout · 2 held · 33.3% · vs inflight · 66.7%"
    assert yahoo_fail_mix_lean_meta(
        share_vs_gap="",
        share_vs_gap_verb="",
        share_vs_gap_warn=False,
        lean_warn=False,
        mix_lean=body,
    ) == "quiet · 4 folds · +timeout · counts · share · vs"
    long_body = (
        "+held · 7 timeout · 1 held · clash · hidden hot · winner ok"
        " · Δ wide · -76pp · Δ lead · held · Δ lead size · 7×"
        " · Δ lead size sides · held 7 · timeout 1"
    )
    assert yahoo_fail_mix_lean_meta(
        share_vs_gap="",
        share_vs_gap_verb="",
        share_vs_gap_warn=False,
        lean_warn=False,
        mix_lean=long_body,
    ) == "quiet · 7 folds · +held · counts · lean · Δ · +3"
    # Hot lean without spoken stages stays lean-only.
    assert yahoo_fail_mix_lean_meta(
        share_vs_gap="",
        share_vs_gap_verb="",
        share_vs_gap_warn=False,
        lean_warn=True,
    ) == "clash"
    # Hot lean appends spoken stages (Screener weight hot inventory).
    assert yahoo_fail_mix_lean_meta(
        share_vs_gap="",
        share_vs_gap_verb="",
        share_vs_gap_warn=False,
        lean_warn=True,
        mix_lean=body,
    ) == "clash · +timeout · counts · share · vs"
    assert yahoo_fail_mix_lean_meta(
        share_vs_gap=wide,
        share_vs_gap_verb="align",
        share_vs_gap_warn=True,
        lean_warn=True,
        mix_lean=body,
    ) == "align · wide · +timeout · counts · share · vs"
    assert yahoo_fail_mix_lean_meta(
        share_vs_gap=clash,
        share_vs_gap_verb="clash",
        share_vs_gap_warn=True,
        lean_warn=False,
        mix_lean=long_body,
    ) == "clash · +held · counts · lean · Δ · +3"
    assert yahoo_fail_mix_lean_meta(
        share_vs_gap=clash,
        share_vs_gap_verb="clash",
        share_vs_gap_warn=True,
        lean_warn=False,
    ) == "clash"
    assert yahoo_fail_mix_lean_meta(
        share_vs_gap="Δ lead size sides share vs gap align · thin",
        share_vs_gap_verb="align",
        share_vs_gap_warn=False,
        lean_warn=False,
        mix_lean=body,
    ) == "quiet · 4 folds · +timeout · counts · share · vs"


def test_yahoo_fail_cascade_lean_meta_names_the_open():
    """Quiet chip names spoken stages; warned sf/budget or seed/fail names why."""
    assert yahoo_fail_cascade_lean_meta() == "quiet"
    assert yahoo_fail_cascade_lean_meta(
        lean="error/seed clash · fresh · error/budget align · due"
    ) == "quiet · 2 folds · seed · budget"
    assert yahoo_fail_cascade_lean_meta(
        lean="streak/seed align · stale"
    ) == "quiet · 1 fold · seed"
    assert yahoo_fail_cascade_lean_meta(
        lean=(
            "error/seed align · stale · error/fail align · fresh"
            " · error seed/fail align · both align"
            " · error/budget clash · held · not spent"
            " · error sf/budget align · both align"
        )
    ) == "quiet · 5 folds · seed · fail · seed/fail · budget · +1"
    # Hot lean without spoken stages stays lean-only.
    assert (
        yahoo_fail_cascade_lean_meta(
            outer_bit="align · both clash",
            outer_warn=True,
        )
        == "align · both clash"
    )
    assert (
        yahoo_fail_cascade_lean_meta(
            outer_bit="align · both align",
            outer_warn=True,
        )
        == "align · both align"
    )
    assert (
        yahoo_fail_cascade_lean_meta(
            outer_bit="clash · seed/fail align · budget clash",
            outer_warn=True,
        )
        == "clash"
    )
    # Hot cascade appends spoken stages (mix / Screener weight hot inventory).
    cascade_body = (
        "error/seed align · stale · error/fail align · fresh"
        " · error seed/fail align · both align"
        " · error/budget clash · held · not spent"
        " · error sf/budget align · both clash"
    )
    assert (
        yahoo_fail_cascade_lean_meta(
            outer_bit="align · both clash",
            outer_warn=True,
            lean=cascade_body,
        )
        == "align · both clash · seed · fail · seed/fail · budget · +1"
    )
    assert (
        yahoo_fail_cascade_lean_meta(
            outer_bit="clash · seed/fail align · budget clash",
            outer_warn=True,
            lean="streak/seed align · stale · streak/budget clash · held · not spent",
        )
        == "clash · seed · budget"
    )
    # Outer warn wins over inner.
    assert (
        yahoo_fail_cascade_lean_meta(
            outer_bit="align · both clash",
            outer_warn=True,
            inner_bit="clash · seed clash · fail align",
            inner_warn=True,
            lean="streak/seed align · stale",
        )
        == "align · both clash · seed"
    )
    # Inner alone when outer quiet.
    assert (
        yahoo_fail_cascade_lean_meta(
            outer_bit="",
            outer_warn=False,
            inner_bit="clash · seed clash · fail align",
            inner_warn=True,
        )
        == "clash"
    )
    assert (
        yahoo_fail_cascade_lean_meta(
            outer_bit="",
            outer_warn=False,
            inner_bit="clash · seed clash · fail align",
            inner_warn=True,
            lean="streak/seed clash · fresh · seed/fail clash · seed clash · fail align",
        )
        == "clash · seed · seed/fail"
    )
    # Non-warn outer does not open the chip; the body names what spoke.
    assert (
        yahoo_fail_cascade_lean_meta(
            outer_bit="align · both align",
            outer_warn=False,
            inner_bit="",
            inner_warn=False,
            lean="streak/seed align · stale · seed/fail align · both align",
        )
        == "quiet · 2 folds · seed · seed/fail"
    )


def test_yahoo_discovery_error_meta_allowlist():
    """Only allowlisted classes persist; junk meta stays silent on glance."""
    meta: dict = {}
    assert set_yahoo_discovery_error(meta, "empty") == "empty"
    assert yahoo_discovery_error_class(meta) == "empty"
    assert set_yahoo_discovery_error(meta, "DROP TABLE;") == "error"
    assert yahoo_discovery_error_class(meta) == "error"
    clear_yahoo_discovery_error(meta)
    assert yahoo_discovery_error_class(meta) == ""
    assert yahoo_discovery_error_class({"last_yahoo_discovery_error": "nope"}) == ""


def test_yahoo_fail_streak_bump_and_clear():
    """xang1234 #639: consecutive fails are counted; success resets."""
    assert yahoo_fail_streak(None) == 0
    assert yahoo_fail_streak({}) == 0
    assert yahoo_fail_streak({"yahoo_discovery_fail_streak": "nope"}) == 0
    meta: dict = {}
    assert bump_yahoo_fail_streak(meta) == 1
    assert bump_yahoo_fail_streak(meta) == 2
    assert yahoo_fail_streak(meta) == 2
    clear_yahoo_fail_streak(meta)
    assert yahoo_fail_streak(meta) == 0


def test_yahoo_discovery_meta_counts_refuse_bool():
    """tradermonty #700/#655 + xang1234: True→1 must not invent claim/fail meters."""
    junk = {
        "yahoo_discovery_fail_streak": True,
        "last_yahoo_claim_drops": True,
        "last_yahoo_claim_live": False,
        "last_yahoo_claim_drops_dead": True,
        "last_yahoo_claim_drops_stale": True,
        "last_yahoo_timeout_fails": True,
        "last_yahoo_inflight_fails": False,
    }
    assert yahoo_fail_streak(junk) == 0
    assert yahoo_discovery_claim_drops(junk) == 0
    assert yahoo_discovery_claim_live(junk) == 0
    bit, dead, stale = yahoo_discovery_claim_drop_reasons(junk)
    assert bit == ""
    assert dead == 0 and stale == 0
    assert yahoo_discovery_error_sides(junk) == (0, 0)

    ok = {
        "yahoo_discovery_fail_streak": 3,
        "last_yahoo_claim_drops": 2,
        "last_yahoo_claim_live": 1,
        "last_yahoo_claim_drops_dead": 1,
        "last_yahoo_claim_drops_stale": 1,
        "last_yahoo_timeout_fails": 2,
        "last_yahoo_inflight_fails": 1,
    }
    assert yahoo_fail_streak(ok) == 3
    assert yahoo_discovery_claim_drops(ok) == 2
    assert yahoo_discovery_claim_live(ok) == 1
    bit2, dead2, stale2 = yahoo_discovery_claim_drop_reasons(ok)
    assert "dead" in bit2 and "stale" in bit2
    assert dead2 == 1 and stale2 == 1
    assert yahoo_discovery_error_sides(ok) == (2, 1)


def test_yahoo_discovery_writers_refuse_bool():
    """tradermonty #700/#655: True→1 must not invent write/classify meters."""
    from stock_checker.yahoo_universe_discovery import (
        set_yahoo_discovery_claim_drops,
        set_yahoo_discovery_claim_live,
        set_yahoo_discovery_error_sides,
        yahoo_cache_freshness,
    )

    # Bundle: bool cannot invent a live screen or a fail majority.
    assert screens_bundle_failed(True, False) is True
    assert screens_bundle_failed(2, True) is False
    assert screens_bundle_partial(2, True) is False
    assert screens_bundle_partial(2, 1) is True

    # Classify: bool timeout/inflight cannot invent hang/held class.
    assert (
        classify_yahoo_discovery_error(
            screens_ok=0, screens_failed=3, timeout_fails=True
        )
        == "empty"
    )
    assert (
        classify_yahoo_discovery_error(
            screens_ok=True, screens_failed=True, timeout_fails=True
        )
        == "empty"
    )

    meta: dict = {}
    set_yahoo_discovery_error_sides(
        meta, timeout_fails=True, inflight_fails=False
    )
    assert meta["last_yahoo_timeout_fails"] == 0
    assert meta["last_yahoo_inflight_fails"] == 0
    set_yahoo_discovery_error_sides(meta, timeout_fails=2, inflight_fails=1)
    assert meta["last_yahoo_timeout_fails"] == 2
    assert meta["last_yahoo_inflight_fails"] == 1

    assert set_yahoo_discovery_claim_drops(meta, True, dead=True, stale=False) == 0
    assert yahoo_discovery_claim_drops(meta) == 0
    assert set_yahoo_discovery_claim_drops(meta, 2, dead=1, stale=1) == 2
    assert yahoo_discovery_claim_drops(meta) == 2

    assert set_yahoo_discovery_claim_live(meta, True) == 0
    assert yahoo_discovery_claim_live(meta) == 0
    assert set_yahoo_discovery_claim_live(meta, 1) == 1

    assert yahoo_fail_error_also_bit(
        "timeout", timeout_fails=True, inflight_fails=True
    ) == ""
    assert yahoo_fail_error_also_bit(
        "timeout", timeout_fails=2, inflight_fails=1
    ) == "+held"

    # Expected bool → failed screen (no True→1 quote floor).
    assert (
        screen_payload_failed({"quotes": [{"symbol": "A"}]}, expected=True)
        is True
    )
    assert (
        screen_payload_failed(
            {"quotes": [{"symbol": f"S{i}"} for i in range(25)]},
            expected=25,
        )
        is False
    )

    # Age bool / hours bool → unknown / default band (no True→1s / True→1h).
    assert yahoo_cache_freshness(True, max_age_hours=24) == "unknown"
    assert yahoo_cache_freshness(100.0, max_age_hours=True) == "fresh"


def test_yahoo_fail_error_vs_seed_extremes():
    """Typed last-error vs seed: fresh clash / stale align (first-fail honesty)."""
    assert yahoo_fail_error_vs_seed("timeout", "fresh") == "clash · fresh"
    assert yahoo_fail_error_vs_seed("empty", "stale") == "align · stale"
    assert yahoo_fail_error_vs_seed("http", "aging") == ""
    assert yahoo_fail_error_vs_seed("thin", "never") == ""
    assert yahoo_fail_error_vs_seed("", "fresh") == ""
    assert yahoo_fail_error_vs_seed("DROP TABLE;", "fresh") == ""
    assert yahoo_fail_error_vs_seed("error", "unknown") == ""


def test_yahoo_fail_error_vs_fail_extremes():
    """Typed last-error vs fail stamp: fresh align / stale clash (first-fail)."""
    assert yahoo_fail_error_vs_fail("timeout", "fresh") == "align · fresh"
    assert yahoo_fail_error_vs_fail("empty", "stale") == "clash · stale"
    assert yahoo_fail_error_vs_fail("http", "aging") == ""
    assert yahoo_fail_error_vs_fail("thin", "never") == ""
    assert yahoo_fail_error_vs_fail("", "fresh") == ""
    assert yahoo_fail_error_vs_fail("DROP TABLE;", "fresh") == ""
    assert yahoo_fail_error_vs_fail("error", "unknown") == ""


def test_yahoo_fail_error_seed_vs_fail_extremes():
    """error seed/fail meta reuses streak helper (same verb grammar)."""
    bit, warn = yahoo_fail_error_seed_vs_fail("clash · fresh", "align · fresh")
    assert bit == "clash · seed clash · fail align"
    assert warn is True
    bit, warn = yahoo_fail_error_seed_vs_fail("align · stale", "align · fresh")
    assert bit == "align · both align"
    assert warn is False
    bit, warn = yahoo_fail_error_seed_vs_fail("clash · fresh", "clash · stale")
    assert bit == "align · both clash"
    assert warn is True
    assert yahoo_fail_error_seed_vs_fail("", "align · fresh") == ("", False)
    assert yahoo_fail_error_seed_vs_fail("clash · fresh", "") == ("", False)


def test_yahoo_fail_streak_vs_seed_extremes():
    """N× vs seed: fresh clash / stale align; mid aging silent."""
    assert yahoo_fail_streak_vs_seed(1, "fresh") == ""
    assert yahoo_fail_streak_vs_seed(3, "fresh") == "clash · fresh"
    assert yahoo_fail_streak_vs_seed(3, "stale") == "align · stale"
    assert yahoo_fail_streak_vs_seed(3, "aging") == ""
    assert yahoo_fail_streak_vs_seed(3, "never") == ""
    assert yahoo_fail_streak_vs_seed("nope", "fresh") == ""
    # True→1 must not look like a usable streak count.
    assert yahoo_fail_streak_vs_seed(True, "fresh") == ""
    assert yahoo_fail_streak_vs_seed(False, "stale") == ""


def test_yahoo_fail_streak_vs_fail_extremes():
    """N× vs fail stamp: fresh align / stale clash (inverted vs seed)."""
    assert yahoo_fail_streak_vs_fail(1, "fresh") == ""
    assert yahoo_fail_streak_vs_fail(3, "fresh") == "align · fresh"
    assert yahoo_fail_streak_vs_fail(3, "stale") == "clash · stale"
    assert yahoo_fail_streak_vs_fail(3, "aging") == ""
    assert yahoo_fail_streak_vs_fail(3, "never") == ""
    assert yahoo_fail_streak_vs_fail("nope", "fresh") == ""
    # True→1 must not look like a usable streak count.
    assert yahoo_fail_streak_vs_fail(True, "fresh") == ""
    assert yahoo_fail_streak_vs_fail(False, "stale") == ""


def test_yahoo_fail_error_seed_fail_vs_budget_extremes():
    """error sf/budget reuses streak helper (same verb + both-clash-due warn)."""
    bit, warn = yahoo_fail_error_seed_fail_vs_budget(
        "align · both clash", "align · due"
    )
    assert bit == "align · both align"
    assert warn is True
    bit, warn = yahoo_fail_error_seed_fail_vs_budget(
        "clash · seed clash · fail align", "clash · held · not spent"
    )
    assert bit == "align · both clash"
    assert warn is True
    assert yahoo_fail_error_seed_fail_vs_budget("", "align · due") == ("", False)
    assert yahoo_fail_error_seed_fail_vs_budget("align · both align", "") == (
        "",
        False,
    )


def test_yahoo_fail_error_vs_budget_extremes():
    """First-fail typed death vs fetch budget (streak/budget stays silent)."""
    held = dict(retry_due=False, retry_remain_sec=1800)
    due = dict(retry_due=True, retry_remain_sec=0)
    assert yahoo_fail_error_vs_budget("timeout", **held) == (
        "clash · held · not spent"
    )
    assert yahoo_fail_error_vs_budget("empty", **due) == "align · due"
    assert yahoo_fail_error_vs_budget("", **held) == ""
    assert yahoo_fail_error_vs_budget("DROP TABLE;", **due) == ""
    assert (
        yahoo_fail_error_vs_budget("http", retry_due=False, retry_remain_sec=None)
        == ""
    )
    assert (
        yahoo_fail_error_vs_budget("error", retry_due=False, retry_remain_sec=0)
        == ""
    )
    # FinRobot #119: plan stays held even when remain is 0 / retry_due True.
    assert (
        yahoo_fail_error_vs_budget("plan", retry_due=True, retry_remain_sec=0)
        == "clash · held · not spent"
    )
    # True→1s must not invent held · not spent on first-fail budget.
    assert (
        yahoo_fail_error_vs_budget("timeout", retry_due=False, retry_remain_sec=True)
        == ""
    )
    assert (
        yahoo_fail_error_vs_budget("empty", retry_due=False, retry_remain_sec=False)
        == ""
    )


def test_yahoo_fail_streak_vs_budget_extremes():
    """N× vs fetch budget: cooling held clash / retry-due align (xang1234 #640)."""
    assert (
        yahoo_fail_streak_vs_budget(1, retry_due=False, retry_remain_sec=1800) == ""
    )
    assert (
        yahoo_fail_streak_vs_budget(3, retry_due=False, retry_remain_sec=1800)
        == "clash · held · not spent"
    )
    assert (
        yahoo_fail_streak_vs_budget(3, retry_due=True, retry_remain_sec=0)
        == "align · due"
    )
    assert (
        yahoo_fail_streak_vs_budget(3, retry_due=True, retry_remain_sec=None)
        == "align · due"
    )
    assert (
        yahoo_fail_streak_vs_budget(3, retry_due=False, retry_remain_sec=None) == ""
    )
    assert (
        yahoo_fail_streak_vs_budget(3, retry_due=False, retry_remain_sec=0) == ""
    )
    assert (
        yahoo_fail_streak_vs_budget("nope", retry_due=False, retry_remain_sec=1800)
        == ""
    )
    # True→1 streak / remain must not invent budget hold or N× speak.
    assert (
        yahoo_fail_streak_vs_budget(True, retry_due=False, retry_remain_sec=1800)
        == ""
    )
    assert (
        yahoo_fail_streak_vs_budget(3, retry_due=False, retry_remain_sec=True) == ""
    )
    assert (
        yahoo_fail_streak_vs_budget(False, retry_due=True, retry_remain_sec=0) == ""
    )


def test_yahoo_fail_streak_seed_vs_fail_extremes():
    """seed/fail meta: same verb align · both; crossed clash; missing silent."""
    bit, warn = yahoo_fail_streak_seed_vs_fail("clash · fresh", "align · fresh")
    assert bit == "clash · seed clash · fail align"
    assert warn is True
    bit, warn = yahoo_fail_streak_seed_vs_fail("align · stale", "align · fresh")
    assert bit == "align · both align"
    assert warn is False
    bit, warn = yahoo_fail_streak_seed_vs_fail("clash · fresh", "clash · stale")
    assert bit == "align · both clash"
    assert warn is True
    assert yahoo_fail_streak_seed_vs_fail("", "align · fresh") == ("", False)
    assert yahoo_fail_streak_seed_vs_fail("clash · fresh", "") == ("", False)
    assert yahoo_fail_streak_seed_vs_fail("aging · fresh", "align · fresh") == (
        "",
        False,
    )


def test_yahoo_fail_streak_seed_fail_vs_budget_extremes():
    """sf/budget meta: same outer verb align · both; crossed clash; missing silent."""
    # Outer verbs both clash → dual-clash warn.
    bit, warn = yahoo_fail_streak_seed_fail_vs_budget(
        "clash · seed clash · fail align", "clash · held"
    )
    assert bit == "align · both clash"
    assert warn is True
    # Outer both-align + calm seed/fail stays calm.
    bit, warn = yahoo_fail_streak_seed_fail_vs_budget(
        "align · both align", "align · due"
    )
    assert bit == "align · both align"
    assert warn is False
    # Outer both-align with seed/fail dual-clash under due → warn
    # (soft-allow both-clash warn parity; about-to-spend ≠ quiet confirm).
    bit, warn = yahoo_fail_streak_seed_fail_vs_budget(
        "align · both clash", "align · due"
    )
    assert bit == "align · both align"
    assert warn is True
    # Crossed outer verbs warn.
    bit, warn = yahoo_fail_streak_seed_fail_vs_budget(
        "align · both clash", "clash · held"
    )
    assert bit == "clash · seed/fail align · budget clash"
    assert warn is True
    bit, warn = yahoo_fail_streak_seed_fail_vs_budget(
        "clash · seed clash · fail align", "align · due"
    )
    assert bit == "clash · seed/fail clash · budget align"
    assert warn is True
    assert yahoo_fail_streak_seed_fail_vs_budget("", "clash · held") == (
        "",
        False,
    )
    assert yahoo_fail_streak_seed_fail_vs_budget(
        "align · both align", ""
    ) == ("", False)
    assert yahoo_fail_streak_seed_fail_vs_budget(
        "aging · both", "align · due"
    ) == ("", False)


def test_quotes_from_screen_payload():
    assert _quotes_from_screen_payload(None) == []
    assert _quotes_from_screen_payload({"quotes": [{"symbol": "AAPL"}]})[0]["symbol"] == "AAPL"


def test_screen_payload_failed_empty_or_thin():
    assert screen_payload_failed(None, expected=25) is True
    assert screen_payload_failed({"quotes": []}, expected=25) is True
    assert screen_payload_failed(
        {"quotes": [{"symbol": "AAPL"}, {"symbol": "MSFT"}]}, expected=25
    ) is True
    fat = {"quotes": [{"symbol": f"S{i}"} for i in range(10)]}
    assert screen_payload_failed(fat, expected=25) is False


def test_discover_yahoo_mover_symbols_mocked(monkeypatch):
    def fake_fetch(screen: str, *, count: int = 25, timeout_sec=None):
        if screen == "day_gainers":
            return ["AAPL", "USDT"]  # USDT filtered by is_tradeable
        if screen == "day_losers":
            return ["MSFT", "AAPL"]
        return ["NVDA"]

    monkeypatch.setattr(
        "stock_checker.yahoo_universe_discovery.fetch_yahoo_screen_symbols",
        fake_fetch,
    )
    syms = discover_yahoo_mover_symbols(
        screens=("day_gainers", "day_losers", "most_actives"), per_screen=5
    )
    assert syms == ["AAPL", "MSFT", "NVDA"]


def test_discover_yahoo_mover_report_all_empty_is_failed(monkeypatch):
    def boom(screen: str, *, count: int = 25, timeout_sec=None):
        raise YahooScreenEmptyError(screen)

    monkeypatch.setattr(
        "stock_checker.yahoo_universe_discovery.fetch_yahoo_screen_symbols",
        boom,
    )
    report = discover_yahoo_mover_report(
        screens=("day_gainers", "day_losers"), per_screen=5
    )
    symbols, ok, failed, timeouts, inflight, drops, dead, stale, live = report[:9]
    rate_fails, plan_fails, http_fails = report[9:12]
    assert symbols == []
    assert ok == 0
    assert failed == 2
    assert timeouts == 0
    assert inflight == 0
    assert drops == 0
    assert dead == 0
    assert stale == 0
    assert live == 0
    assert rate_fails == 0
    assert plan_fails == 0
    assert http_fails == 0
    assert screens_bundle_failed(ok, failed) is True


def test_discover_yahoo_mover_report_counts_rate_from_cause(monkeypatch):
    """tradermonty #888: yf 429 wrapped as empty still counts rate_fails."""

    class _StatusExc(Exception):
        def __init__(self, code: int) -> None:
            super().__init__("provider failed")
            self.code = code

    def boom(screen: str, *, count: int = 25, timeout_sec=None):
        raise YahooScreenEmptyError(screen) from _StatusExc(429)

    monkeypatch.setattr(
        "stock_checker.yahoo_universe_discovery.fetch_yahoo_screen_symbols",
        boom,
    )
    report = discover_yahoo_mover_report(
        screens=("day_gainers", "day_losers", "most_actives"), per_screen=5
    )
    ok, failed = report[1], report[2]
    rate_fails, plan_fails, http_fails = report[9:12]
    assert ok == 0
    assert failed == 3
    assert rate_fails == 3
    assert plan_fails == 0
    assert http_fails == 0
    assert (
        classify_yahoo_discovery_error(
            screens_ok=ok,
            screens_failed=failed,
            rate_fails=rate_fails,
        )
        == "rate"
    )


def test_discover_yahoo_mover_report_counts_timeouts(monkeypatch):
    """xang1234 #639: hung screens count as timeout_fails (not quiet empty)."""

    def hang(screen: str, *, count: int = 25, timeout_sec=None):
        raise TimeoutError(f"yahoo screen {screen} timed out")

    monkeypatch.setattr(
        "stock_checker.yahoo_universe_discovery.fetch_yahoo_screen_symbols",
        hang,
    )
    report = discover_yahoo_mover_report(
        screens=("day_gainers", "day_losers"), per_screen=5
    )
    symbols, ok, failed, timeouts, inflight, drops, dead, stale, live = report[:9]
    assert symbols == []
    assert ok == 0
    assert failed == 2
    assert timeouts == 2
    assert inflight == 0
    assert drops == 0
    assert dead == 0
    assert stale == 0
    assert live == 0
    assert (
        classify_yahoo_discovery_error(
            screens_ok=ok, screens_failed=failed, timeout_fails=timeouts
        )
        == "timeout"
    )


def test_screens_bundle_failed_majority_or_empty():
    assert screens_bundle_failed(0, 3) is True
    assert screens_bundle_failed(1, 2) is True
    assert screens_bundle_failed(2, 1) is False
    assert screens_bundle_failed(3, 0) is False


def test_yahoo_discovery_lease_wait_only():
    """xang1234 #848: only pure held-claim fails are lease waits."""
    assert yahoo_discovery_lease_wait_only(
        screens_failed=3, inflight_fails=3
    )
    assert not yahoo_discovery_lease_wait_only(
        screens_failed=3, inflight_fails=2
    )
    assert not yahoo_discovery_lease_wait_only(
        screens_failed=3, inflight_fails=3, timeout_fails=1
    )
    assert not yahoo_discovery_lease_wait_only(
        screens_failed=3, inflight_fails=3, rate_fails=1
    )
    assert not yahoo_discovery_lease_wait_only(
        screens_failed=0, inflight_fails=0
    )
    assert not yahoo_discovery_lease_wait_only(
        screens_failed=True, inflight_fails=True
    )


def test_screens_bundle_partial_minority_fail():
    from stock_checker.yahoo_universe_discovery import screens_bundle_partial

    assert screens_bundle_partial(2, 1) is True
    assert screens_bundle_partial(3, 0) is False
    assert screens_bundle_partial(1, 2) is False
    assert screens_bundle_partial(0, 3) is False


def test_yahoo_cache_freshness_seed_age_bands():
    from stock_checker.yahoo_universe_discovery import yahoo_cache_freshness

    assert yahoo_cache_freshness(None) == "never"
    assert yahoo_cache_freshness(0, parsed=False) == "unknown"
    assert yahoo_cache_freshness(6 * 3600) == "fresh"
    assert yahoo_cache_freshness(30 * 3600) == "aging"
    assert yahoo_cache_freshness(50 * 3600) == "stale"


def test_yahoo_discovery_due_from_meta_failed_skips_throttle():
    from datetime import datetime, timezone

    from stock_checker.yahoo_universe_discovery import (
        yahoo_discovery_due_from_meta,
        yahoo_fail_retry_remaining_sec,
    )

    now = datetime(2026, 10, 4, 12, 0, tzinfo=timezone.utc)
    fresh = "2026-10-04T06:00:00"
    assert yahoo_discovery_due_from_meta(
        {"last_yahoo_discovery": fresh, "last_yahoo_discovery_status": "ok"},
        now=now,
        max_age_hours=24,
    ) is False
    # Failed without fail stamp → retry immediately (cannot apply backoff).
    assert yahoo_discovery_due_from_meta(
        {"last_yahoo_discovery": fresh, "last_yahoo_discovery_status": "failed"},
        now=now,
        max_age_hours=24,
    ) is True
    assert yahoo_fail_retry_remaining_sec(
        {"last_yahoo_discovery_status": "failed"},
        now=now,
    ) is None
    assert yahoo_discovery_due_from_meta(None, now=now) is True
    assert yahoo_discovery_due_from_meta({}, now=now) is True


def test_yahoo_stamp_utc_iso_and_cross_zone_age():
    """xang1234 #743/#744: UTC stamps; naive local now must not skew age."""
    from datetime import datetime, timedelta, timezone

    from stock_checker.yahoo_universe_discovery import (
        yahoo_clock_utc_naive,
        yahoo_discovery_due_from_meta,
        yahoo_fail_retry_remaining_sec,
        yahoo_stamp_utc_iso,
    )

    utc_now = datetime(2026, 11, 10, 12, 0, tzinfo=timezone.utc)
    stamp = yahoo_stamp_utc_iso(utc_now)
    assert stamp.endswith("Z")
    assert stamp.startswith("2026-11-10T12:00")
    # Aware non-UTC → still written as UTC Z.
    cet = datetime(2026, 11, 10, 13, 0, tzinfo=timezone(timedelta(hours=1)))
    assert yahoo_stamp_utc_iso(cet) == "2026-11-10T12:00:00Z"
    assert yahoo_clock_utc_naive(cet) == datetime(2026, 11, 10, 12, 0)

    # Fresh Z fail stamp stays inside backoff even if a caller passes a
    # "local wall" that is five hours ahead of the UTC stamp (NY vs UTC).
    fail = yahoo_stamp_utc_iso(utc_now - timedelta(minutes=15))
    meta = {
        "last_yahoo_discovery": "2026-11-09T12:00:00Z",
        "last_yahoo_discovery_status": "failed",
        "last_yahoo_discovery_fail": fail,
    }
    ny_ahead = datetime(2026, 11, 10, 17, 0)  # naive local-looking wall
    # Without UTC normalize, age would look ~5h and backoff would expire.
    assert yahoo_fail_retry_remaining_sec(meta, now=utc_now) == 45 * 60
    assert yahoo_discovery_due_from_meta(meta, now=utc_now) is False
    # Explicit UTC clock still wins when now is aware.
    assert yahoo_discovery_due_from_meta(meta, now=utc_now) is False
    # Naive wall passed as now is treated as UTC (legacy contract) — not local.
    assert yahoo_clock_utc_naive(ny_ahead) == ny_ahead.replace(tzinfo=None)


def test_yahoo_discovery_due_from_meta_fail_backoff():
    """xang1234 dfb6a86: do not refetch empty/dead Yahoo every scan."""
    from datetime import datetime, timezone

    from stock_checker.yahoo_universe_discovery import (
        yahoo_discovery_due_from_meta,
        yahoo_fail_retry_remaining_sec,
    )

    now = datetime(2026, 10, 4, 12, 0, tzinfo=timezone.utc)
    seed = "2026-10-04T06:00:00"
    # Fail 15m ago → still inside 1h backoff.
    recent_fail = "2026-10-04T11:45:00"
    meta_cooling = {
        "last_yahoo_discovery": seed,
        "last_yahoo_discovery_status": "failed",
        "last_yahoo_discovery_fail": recent_fail,
    }
    assert yahoo_discovery_due_from_meta(meta_cooling, now=now) is False
    remain = yahoo_fail_retry_remaining_sec(meta_cooling, now=now)
    assert remain == 45 * 60
    # Fail 90m ago → backoff elapsed → retry due.
    old_fail = "2026-10-04T10:30:00"
    meta_due = {
        "last_yahoo_discovery": seed,
        "last_yahoo_discovery_status": "failed",
        "last_yahoo_discovery_fail": old_fail,
    }
    assert yahoo_discovery_due_from_meta(meta_due, now=now) is True
    assert yahoo_fail_retry_remaining_sec(meta_due, now=now) == 0


def test_yahoo_discovery_due_from_meta_plan_held():
    """FinRobot #119: plan fail never auto-due after backoff."""
    from datetime import datetime, timezone

    from stock_checker.yahoo_universe_discovery import (
        yahoo_discovery_due_from_meta,
        yahoo_fail_plan_held,
        yahoo_fail_retry_remaining_sec,
    )

    now = datetime(2026, 10, 4, 12, 0, tzinfo=timezone.utc)
    seed = "2026-10-04T06:00:00"
    old_fail = "2026-10-04T10:30:00"
    meta_plan = {
        "last_yahoo_discovery": seed,
        "last_yahoo_discovery_status": "failed",
        "last_yahoo_discovery_fail": old_fail,
        "last_yahoo_discovery_error": "plan",
    }
    assert yahoo_fail_plan_held(meta_plan) is True
    assert yahoo_fail_retry_remaining_sec(meta_plan, now=now) == 0
    assert yahoo_discovery_due_from_meta(meta_plan, now=now) is False
    # http after the same stamp still becomes due.
    meta_http = dict(meta_plan)
    meta_http["last_yahoo_discovery_error"] = "http"
    assert yahoo_fail_plan_held(meta_http) is False
    assert yahoo_discovery_due_from_meta(meta_http, now=now) is True


def test_yahoo_discovery_due_from_meta_empty_survivors_uses_success_age():
    """xang1234 #847/#848: empty survivors ≠ fail backoff / immediate-due."""
    from datetime import datetime, timezone

    from stock_checker.yahoo_universe_discovery import (
        yahoo_discovery_due_from_meta,
        yahoo_empty_survivors,
        yahoo_fail_retry_remaining_sec,
    )

    now = datetime(2026, 10, 4, 12, 0, tzinfo=timezone.utc)
    fresh = "2026-10-04T06:00:00"
    # Fresh success + empty speak must not inherit a recent preserved fail stamp.
    recent_fail = "2026-10-04T11:45:00"
    meta_fresh_empty = {
        "last_yahoo_discovery": fresh,
        "last_yahoo_discovery_status": "empty",
        "last_yahoo_discovery_fail": recent_fail,
        "last_yahoo_discovery_error": "empty",
        "last_yahoo_prune_skipped": True,
    }
    assert yahoo_empty_survivors(meta_fresh_empty) is True
    assert yahoo_discovery_due_from_meta(
        meta_fresh_empty, now=now, max_age_hours=24
    ) is False
    # Remain must stay None so movers spend cannot invent fail-backoff hold.
    assert yahoo_fail_retry_remaining_sec(meta_fresh_empty, now=now) is None
    # Missing fail stamp must not invent immediate-due over a fresh success.
    meta_no_fail_stamp = {
        "last_yahoo_discovery": fresh,
        "last_yahoo_discovery_status": "empty",
        "last_yahoo_discovery_error": "empty",
        "last_yahoo_prune_skipped": True,
    }
    assert yahoo_discovery_due_from_meta(
        meta_no_fail_stamp, now=now, max_age_hours=24
    ) is False
    assert yahoo_fail_retry_remaining_sec(meta_no_fail_stamp, now=now) is None
    # Stale success still due (success-age throttle, not fail backoff).
    stale = "2026-10-02T06:00:00"
    meta_stale_empty = {
        "last_yahoo_discovery": stale,
        "last_yahoo_discovery_status": "empty",
        "last_yahoo_discovery_fail": recent_fail,
        "last_yahoo_discovery_error": "empty",
        "last_yahoo_prune_skipped": True,
    }
    assert yahoo_discovery_due_from_meta(
        meta_stale_empty, now=now, max_age_hours=24
    ) is True
    # Stale empty survivors are due and must not be held by preserved fail cooloff.
    assert yahoo_fail_retry_remaining_sec(meta_stale_empty, now=now) is None
    # Legacy failed+empty+prune_skipped still uses success-age.
    meta_legacy = {
        "last_yahoo_discovery": fresh,
        "last_yahoo_discovery_status": "failed",
        "last_yahoo_discovery_fail": recent_fail,
        "last_yahoo_discovery_error": "empty",
        "last_yahoo_prune_skipped": True,
    }
    assert yahoo_empty_survivors(meta_legacy) is True
    assert yahoo_discovery_due_from_meta(
        meta_legacy, now=now, max_age_hours=24
    ) is False
    assert yahoo_fail_retry_remaining_sec(meta_legacy, now=now) is None
    # Majority-blocked empty (prune not skipped) still cools off.
    meta_blocked_empty = {
        "last_yahoo_discovery_status": "failed",
        "last_yahoo_discovery_fail": recent_fail,
        "last_yahoo_discovery_error": "empty",
        "last_yahoo_prune_skipped": False,
    }
    assert yahoo_empty_survivors(meta_blocked_empty) is False
    assert yahoo_fail_retry_remaining_sec(meta_blocked_empty, now=now) == 45 * 60
    # Real provider-death fail still speaks cooloff remain.
    meta_timeout = {
        "last_yahoo_discovery_status": "failed",
        "last_yahoo_discovery_fail": recent_fail,
        "last_yahoo_discovery_error": "timeout",
    }
    assert yahoo_fail_retry_remaining_sec(meta_timeout, now=now) == 45 * 60


def test_yahoo_empty_survivors_coverage_quiet_vs_incomplete():
    """tradermonty #1012 / #969: missing screens meta ≠ measured quiet empty."""
    from stock_checker.yahoo_universe_discovery import (
        YAHOO_EMPTY_MISSING_VS_PRESENT_DELTA_THIN_PP,
        YAHOO_EMPTY_MISSING_VS_PRESENT_DELTA_WIDE_PP,
        yahoo_empty_survivors_coverage,
        yahoo_empty_survivors_missing_screens,
        yahoo_empty_survivors_missing_share,
        yahoo_empty_survivors_missing_vs_present_delta,
        yahoo_empty_survivors_missing_vs_present_delta_lead,
        yahoo_empty_survivors_missing_vs_present_lean,
        yahoo_empty_survivors_present_share,
    )

    assert yahoo_empty_survivors_coverage(3, 0) == "quiet"
    assert yahoo_empty_survivors_coverage(0, 0) == "quiet"
    assert yahoo_empty_survivors_coverage(None, 0) == "incomplete"
    assert yahoo_empty_survivors_coverage(3, None) == "incomplete"
    assert yahoo_empty_survivors_coverage(None, None) == "incomplete"
    # Bool refuse — True must not invent quiet via int(True)→1.
    assert yahoo_empty_survivors_coverage(True, 0) == "incomplete"
    assert yahoo_empty_survivors_coverage(0, True) == "incomplete"
    assert yahoo_empty_survivors_coverage(False, False) == "incomplete"
    # Screener incomplete sleeve pointer peer: name which meta is undetermined.
    assert yahoo_empty_survivors_missing_screens(3, 0) == ""
    assert yahoo_empty_survivors_missing_screens(0, 0) == ""
    assert yahoo_empty_survivors_missing_screens(None, 0) == "ok"
    assert yahoo_empty_survivors_missing_screens(3, None) == "fail"
    assert yahoo_empty_survivors_missing_screens(None, None) == "ok · fail"
    assert yahoo_empty_survivors_missing_screens(True, 0) == "ok"
    assert yahoo_empty_survivors_missing_screens(0, True) == "fail"
    assert yahoo_empty_survivors_missing_screens(False, False) == "ok · fail"
    # Screener incomplete missing share peer: absolute names ≠ N/2 ownership.
    assert yahoo_empty_survivors_missing_share("") == (0, None, "", False)
    assert yahoo_empty_survivors_missing_share("ok") == (1, 50.0, "hot", True)
    assert yahoo_empty_survivors_missing_share("fail") == (1, 50.0, "hot", True)
    assert yahoo_empty_survivors_missing_share("ok · fail") == (
        2,
        100.0,
        "hot",
        True,
    )
    # Screener / Mode A vs-present: missing% alone ≠ known screens remainder.
    assert yahoo_empty_survivors_present_share(0) == (0, None, "", False)
    assert yahoo_empty_survivors_present_share(-1) == (0, None, "", False)
    assert yahoo_empty_survivors_present_share("bad") == (0, None, "", False)
    # Bool refuse — int(True)→1 cannot invent vs 1 present · mid.
    assert yahoo_empty_survivors_present_share(True) == (0, None, "", False)
    assert yahoo_empty_survivors_present_share(False) == (0, None, "", False)
    # 2 missing → 0 present · thin · 0%.
    assert yahoo_empty_survivors_present_share(2) == (0, 0.0, "thin", True)
    # 1 missing → 1 present · mid 50% (no strong/thin).
    assert yahoo_empty_survivors_present_share(1) == (1, 50.0, "", False)
    # Clamp over-total missing to all-missing present.
    assert yahoo_empty_survivors_present_share(99) == (0, 0.0, "thin", True)
    # Screener incomplete lean peer: share labels ≠ severity agreement.
    bit, warn = yahoo_empty_survivors_missing_vs_present_lean("hot", "thin")
    assert bit == "missing vs present align · hot|thin"
    assert warn is False
    bit, warn = yahoo_empty_survivors_missing_vs_present_lean("quiet", "strong")
    assert bit == "missing vs present align · quiet|strong"
    assert warn is False
    bit, warn = yahoo_empty_survivors_missing_vs_present_lean("hot", "strong")
    assert bit == "missing vs present clash · missing hot · present strong"
    assert warn is True
    bit, warn = yahoo_empty_survivors_missing_vs_present_lean("hot", "")
    assert bit == "missing vs present clash · missing hot · present ok"
    assert warn is True
    bit, warn = yahoo_empty_survivors_missing_vs_present_lean("", "thin")
    assert bit == "missing vs present clash · missing ok · present thin"
    assert warn is True
    assert yahoo_empty_survivors_missing_vs_present_lean("", "") == ("", False)
    # Screener / Mode A share Δ: lean alone ≠ missing%−present% spread.
    assert YAHOO_EMPTY_MISSING_VS_PRESENT_DELTA_WIDE_PP == 20.0
    assert YAHOO_EMPTY_MISSING_VS_PRESENT_DELTA_THIN_PP == 10.0
    lean_hot_thin = "missing vs present align · hot|thin"
    pp, sev, lvd, lvd_warn = yahoo_empty_survivors_missing_vs_present_delta(
        100.0, 0.0, lean_bit=lean_hot_thin
    )
    assert pp == 100.0
    assert sev == "wide"
    assert lvd == "align · wide"
    assert lvd_warn is True
    pp, sev, lvd, lvd_warn = yahoo_empty_survivors_missing_vs_present_delta(
        50.0, 50.0, lean_bit="missing vs present clash · missing hot · present ok"
    )
    assert pp == 0.0
    assert sev == "thin"
    assert lvd == "align · thin"
    assert lvd_warn is False
    # Mid band (10–20pp exclusive of wide floor): lean spoke ≠ Δ silent.
    pp, sev, lvd, lvd_warn = yahoo_empty_survivors_missing_vs_present_delta(
        60.0, 45.0, lean_bit=lean_hot_thin
    )
    assert pp == 15.0
    assert sev == ""
    assert lvd == "clash · lean · Δ mid"
    assert lvd_warn is True
    # Quiet|strong align + wide stays calm (adverse warn is hot|thin only).
    pp, sev, lvd, lvd_warn = yahoo_empty_survivors_missing_vs_present_delta(
        0.0, 100.0, lean_bit="missing vs present align · quiet|strong"
    )
    assert pp == -100.0
    assert sev == "wide"
    assert lvd == "align · wide"
    assert lvd_warn is False
    # No lean → silent; bool refuse.
    assert yahoo_empty_survivors_missing_vs_present_delta(
        100.0, 0.0, lean_bit=""
    ) == (None, "", "", False)
    assert yahoo_empty_survivors_missing_vs_present_delta(
        100.0, 0.0, lean_bit=True
    ) == (None, "", "", False)
    assert yahoo_empty_survivors_missing_vs_present_delta(
        True, 0.0, lean_bit=lean_hot_thin
    ) == (None, "", "", False)
    assert yahoo_empty_survivors_missing_vs_present_delta(
        100.0, False, lean_bit=lean_hot_thin
    ) == (None, "", "", False)
    # Screener / Mode A Δ lead: signed ±pp ≠ which sleeve owns the spread.
    assert (
        yahoo_empty_survivors_missing_vs_present_delta_lead(
            100.0, "wide", lean_vs_delta="align · wide"
        )
        == "missing"
    )
    assert (
        yahoo_empty_survivors_missing_vs_present_delta_lead(
            -100.0, "wide", lean_vs_delta="align · wide"
        )
        == "present"
    )
    assert (
        yahoo_empty_survivors_missing_vs_present_delta_lead(
            0.0, "thin", lean_vs_delta="align · thin"
        )
        == ""
    )
    assert (
        yahoo_empty_survivors_missing_vs_present_delta_lead(
            15.0, "", lean_vs_delta="clash · lean · Δ mid"
        )
        == ""
    )
    # Bool refuse — True→1pp cannot invent Δ lead · missing.
    assert (
        yahoo_empty_survivors_missing_vs_present_delta_lead(
            True, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert (
        yahoo_empty_survivors_missing_vs_present_delta_lead(
            100.0, "wide", lean_vs_delta=""
        )
        == ""
    )


def test_yahoo_keep_prior_severity_cold_thin_ok():
    """xang1234 #849: bare count hid cold 0 / thin 1 vs contentful preserve."""
    from stock_checker.yahoo_universe_discovery import yahoo_keep_prior_severity

    assert yahoo_keep_prior_severity(0) == ("cold · 0", "cold", True)
    assert yahoo_keep_prior_severity(None) == ("cold · 0", "cold", True)
    assert yahoo_keep_prior_severity(True) == ("cold · 0", "cold", True)
    assert yahoo_keep_prior_severity(-1) == ("cold · 0", "cold", True)
    assert yahoo_keep_prior_severity(1) == ("thin · 1", "thin", True)
    assert yahoo_keep_prior_severity(2) == ("ok · 2", "ok", False)
    assert yahoo_keep_prior_severity(3) == ("ok · 3", "ok", False)
    # Bad ok_min floor falls back to default (≥2), not invent ok on 1.
    assert yahoo_keep_prior_severity(1, ok_min=0) == ("thin · 1", "thin", True)
    assert yahoo_keep_prior_severity(1, ok_min=True) == ("thin · 1", "thin", True)


def test_yahoo_keep_prior_book_share_thin_ok_fat():
    """xang1234 #849: absolute ok·N hid thin/fat of-book share."""
    from stock_checker.yahoo_universe_discovery import (
        count_universe_named_stocks,
        yahoo_keep_prior_book_share,
    )

    assert yahoo_keep_prior_book_share(0, 10) == ("", None, "", False)
    assert yahoo_keep_prior_book_share(2, 0) == ("", None, "", False)
    assert yahoo_keep_prior_book_share(None, 10) == ("", None, "", False)
    assert yahoo_keep_prior_book_share(2, None) == ("", None, "", False)
    assert yahoo_keep_prior_book_share(True, 10) == ("", None, "", False)
    assert yahoo_keep_prior_book_share(2, True) == ("", None, "", False)
    # 2/50 = 4% → thin warn (absolute ok hid tiny sleeve).
    assert yahoo_keep_prior_book_share(2, 50) == (
        "of book thin · 4%",
        4,
        "thin",
        True,
    )
    # 2/10 = 20% → ok calm.
    assert yahoo_keep_prior_book_share(2, 10) == (
        "of book ok · 20%",
        20,
        "ok",
        False,
    )
    # 2/2 = 100% → fat warn (stale movers dominate after empty screens).
    assert yahoo_keep_prior_book_share(2, 2) == (
        "of book fat · 100%",
        100,
        "fat",
        True,
    )
    # 2/3 keep → 66.7%, not whole 67%.
    assert yahoo_keep_prior_book_share(2, 3) == (
        "of book fat · 66.7%",
        66.7,
        "fat",
        True,
    )
    assert "67%" not in yahoo_keep_prior_book_share(2, 3)[0]
    # Prior capped to book when damaged tags overcount.
    assert yahoo_keep_prior_book_share(5, 2)[1] == 100
    assert count_universe_named_stocks(None) == 0
    assert count_universe_named_stocks("junk") == 0
    assert (
        count_universe_named_stocks(
            {
                "AAPL": {"sector": "yahoo_mover"},
                "SAP.DE": {"sector": "curated"},
                "BAD": "not-a-dict",
            }
        )
        == 2
    )


def test_yahoo_keep_prior_vs_book_lean_align_clash():
    """xang1234 #849: absolute ok + of book thin|fat hid count↔share lean."""
    from stock_checker.yahoo_universe_discovery import yahoo_keep_prior_vs_book_lean

    assert yahoo_keep_prior_vs_book_lean("", "thin") == ("", False)
    assert yahoo_keep_prior_vs_book_lean("cold", "thin") == ("", False)
    assert yahoo_keep_prior_vs_book_lean("ok", "") == ("", False)
    assert yahoo_keep_prior_vs_book_lean("ok", "ok") == (
        "keep vs book align · both ok",
        False,
    )
    assert yahoo_keep_prior_vs_book_lean("thin", "thin") == (
        "keep vs book align · both thin",
        False,
    )
    assert yahoo_keep_prior_vs_book_lean("ok", "thin") == (
        "keep vs book clash · keep ok · book thin",
        True,
    )
    assert yahoo_keep_prior_vs_book_lean("ok", "fat") == (
        "keep vs book clash · keep ok · book fat",
        True,
    )
    assert yahoo_keep_prior_vs_book_lean("thin", "fat") == (
        "keep vs book clash · keep thin · book fat",
        True,
    )
    assert yahoo_keep_prior_vs_book_lean("thin", "ok") == (
        "keep vs book clash · keep thin · book ok",
        True,
    )
    # Case / whitespace normalize.
    assert yahoo_keep_prior_vs_book_lean(" OK ", " Fat") == (
        "keep vs book clash · keep ok · book fat",
        True,
    )


def test_yahoo_keep_prior_vs_book_delta_wide_thin_mid():
    """xang1234 #849: lean hid keep%−rest% share Δ after of-book lean."""
    from stock_checker.yahoo_universe_discovery import yahoo_keep_prior_vs_book_delta

    # No lean → silent (do not invent Δ without lean).
    assert yahoo_keep_prior_vs_book_delta(67) == (None, "", "", False)
    assert yahoo_keep_prior_vs_book_delta(67, lean_bit="") == (None, "", "", False)
    # Refuse bool lean — str(True) must not unlock Δ after lean never spoke.
    assert yahoo_keep_prior_vs_book_delta(
        67, lean_bit=True  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert yahoo_keep_prior_vs_book_delta(
        67, lean_bit=False  # type: ignore[arg-type]
    ) == (None, "", "", False)
    # Bool / gap / >100 → silent (never True→1pp invent).
    assert yahoo_keep_prior_vs_book_delta(True, lean_bit="keep vs book align · both ok") == (
        None,
        "",
        "",
        False,
    )
    assert yahoo_keep_prior_vs_book_delta(None, lean_bit="keep vs book align · both ok") == (
        None,
        "",
        "",
        False,
    )
    assert yahoo_keep_prior_vs_book_delta(101, lean_bit="keep vs book align · both ok") == (
        None,
        "",
        "",
        False,
    )
    # 67% keep → rest 33% → Δ +34 wide; clash + wide warns.
    assert yahoo_keep_prior_vs_book_delta(
        67, lean_bit="keep vs book clash · keep ok · book fat"
    ) == (34, "wide", "align · wide", True)
    # 4% keep → rest 96% → Δ −92 wide; clash + wide warns.
    assert yahoo_keep_prior_vs_book_delta(
        4, lean_bit="keep vs book clash · keep ok · book thin"
    ) == (-92, "wide", "align · wide", True)
    # 20% keep → rest 80% → Δ −60 wide; both-ok stays calm.
    assert yahoo_keep_prior_vs_book_delta(
        20, lean_bit="keep vs book align · both ok"
    ) == (-60, "wide", "align · wide", False)
    # 50/50 → Δ 0 thin; clash itself may warn elsewhere, Δ thin does not.
    assert yahoo_keep_prior_vs_book_delta(
        50, lean_bit="keep vs book clash · keep thin · book fat"
    ) == (0, "thin", "align · thin", False)
    # both thin + wide warns (adverse align).
    assert yahoo_keep_prior_vs_book_delta(
        5, lean_bit="keep vs book align · both thin"
    ) == (-90, "wide", "align · wide", True)
    # Mid band (e.g. 45% → Δ −10) → lean vs Δ clash · mid warn.
    assert yahoo_keep_prior_vs_book_delta(
        45, lean_bit="keep vs book align · both ok"
    ) == (-10, "", "clash · lean · Δ mid", True)
    # 2/3 keep → +33.4pp, not whole +33pp.
    assert yahoo_keep_prior_vs_book_delta(
        66.7, lean_bit="keep vs book clash · keep ok · book fat"
    ) == (33.4, "wide", "align · wide", True)


def test_yahoo_keep_prior_vs_book_delta_lead_keep_rest():
    """xang1234 #849: signed ±pp hid which keep|rest sleeve owns the Δ."""
    from stock_checker.yahoo_universe_discovery import (
        yahoo_keep_prior_vs_book_delta_lead,
    )

    # No lean-vs-Δ align → silent.
    assert yahoo_keep_prior_vs_book_delta_lead(34, "wide") == ""
    assert (
        yahoo_keep_prior_vs_book_delta_lead(
            34, "wide", lean_vs_delta="clash · lean · Δ mid"
        )
        == ""
    )
    # Mid severity / 0pp / bool → silent.
    assert (
        yahoo_keep_prior_vs_book_delta_lead(
            34, "", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert (
        yahoo_keep_prior_vs_book_delta_lead(
            0, "thin", lean_vs_delta="align · thin"
        )
        == ""
    )
    assert (
        yahoo_keep_prior_vs_book_delta_lead(
            True, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert (
        yahoo_keep_prior_vs_book_delta_lead(
            None, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    # Positive keep%−rest% → keep; negative → rest.
    assert (
        yahoo_keep_prior_vs_book_delta_lead(
            34, "wide", lean_vs_delta="align · wide"
        )
        == "keep"
    )
    assert (
        yahoo_keep_prior_vs_book_delta_lead(
            -92, "wide", lean_vs_delta="align · wide"
        )
        == "rest"
    )
    assert (
        yahoo_keep_prior_vs_book_delta_lead(
            -60, "wide", lean_vs_delta="align · wide"
        )
        == "rest"
    )
    assert (
        yahoo_keep_prior_vs_book_delta_lead(
            5, "thin", lean_vs_delta="align · thin"
        )
        == "keep"
    )


def test_yahoo_keep_prior_vs_book_delta_lead_size_ratio():
    """xang1234 #849: Δ lead name hid how many times louder owns quieter."""
    from stock_checker.yahoo_universe_discovery import (
        yahoo_keep_prior_vs_book_delta_lead_size,
    )

    # No lead / bad pct / bool → silent.
    assert yahoo_keep_prior_vs_book_delta_lead_size(67) == (None, None, None)
    assert yahoo_keep_prior_vs_book_delta_lead_size(
        67, delta_lead=""
    ) == (None, None, None)
    assert yahoo_keep_prior_vs_book_delta_lead_size(
        True, delta_lead="keep"
    ) == (None, None, None)
    assert yahoo_keep_prior_vs_book_delta_lead_size(
        None, delta_lead="keep"
    ) == (None, None, None)
    assert yahoo_keep_prior_vs_book_delta_lead_size(
        101, delta_lead="keep"
    ) == (None, None, None)
    # All-keep / all-rest (quieter 0) → silent.
    assert yahoo_keep_prior_vs_book_delta_lead_size(
        100, delta_lead="keep"
    ) == (None, None, None)
    assert yahoo_keep_prior_vs_book_delta_lead_size(
        0, delta_lead="rest"
    ) == (None, None, None)
    # 67 keep / 33 rest → 2.03×; 4 keep / 96 rest → 24×; 20/80 → 4×.
    assert yahoo_keep_prior_vs_book_delta_lead_size(
        67, delta_lead="keep"
    ) == (2.03, 67, 33)
    assert yahoo_keep_prior_vs_book_delta_lead_size(
        4, delta_lead="rest"
    ) == (24.0, 96, 4)
    assert yahoo_keep_prior_vs_book_delta_lead_size(
        20, delta_lead="rest"
    ) == (4.0, 80, 20)
    # 2/3 keep → sides 66.7% / 33.3%, not whole 67% / 33%.
    assert yahoo_keep_prior_vs_book_delta_lead_size(
        66.7, delta_lead="keep"
    ) == (2.0, 66.7, 33.3)
    # Tied 50/50 still yields 1× when lead is forced (0pp path stays silent
    # upstream); helper itself speaks when quieter > 0.
    assert yahoo_keep_prior_vs_book_delta_lead_size(
        50, delta_lead="keep"
    ) == (1.0, 50, 50)


def test_count_yahoo_mover_stocks_sector_only():
    """xang1234 #849: keep-prior magnitude counts yahoo_mover rows only."""
    from stock_checker.yahoo_universe_discovery import count_yahoo_mover_stocks

    assert count_yahoo_mover_stocks(None) == 0
    assert count_yahoo_mover_stocks("junk") == 0
    assert count_yahoo_mover_stocks({}) == 0
    assert (
        count_yahoo_mover_stocks(
            {
                "AAPL": {"sector": "yahoo_mover"},
                "MSFT": {"sector": "yahoo_mover"},
                "SAP.DE": {"sector": "curated"},
                "BAD": "not-a-dict",
                "NONE": {"sector": None},
            }
        )
        == 2
    )


def test_yahoo_keep_prior_market_mix_us_xetra():
    """xang1234 #860: absolute keep-prior N hid US|Xetra sleeve ownership."""
    from stock_checker.yahoo_universe_discovery import (
        count_yahoo_mover_sleeve_counts,
        yahoo_keep_prior_market_mix,
    )

    assert count_yahoo_mover_sleeve_counts(None) == (0, 0)
    assert yahoo_keep_prior_market_mix({}) == ("", "", None)
    assert yahoo_keep_prior_market_mix(
        {"AAPL": {"sector": "yahoo_mover"}, "SAP.DE": {"sector": "curated"}}
    ) == (" · US-only", "US-only", 100)
    assert yahoo_keep_prior_market_mix(
        {"SAP.DE": {"sector": "yahoo_mover"}, "AAPL": {"sector": "curated"}}
    ) == (" · Xetra-only", "Xetra-only", 100)
    assert yahoo_keep_prior_market_mix(
        {
            "AAPL": {"sector": "yahoo_mover"},
            "MSFT": {"sector": "yahoo_mover"},
            "SAP.DE": {"sector": "yahoo_mover"},
        }
    ) == (" · US · 66.7%", "US", 66.7)
    assert "67%" not in yahoo_keep_prior_market_mix(
        {
            "AAPL": {"sector": "yahoo_mover"},
            "MSFT": {"sector": "yahoo_mover"},
            "SAP.DE": {"sector": "yahoo_mover"},
        }
    )[0]
    assert yahoo_keep_prior_market_mix(
        {
            "AAPL": {"sector": "yahoo_mover"},
            "SAP.DE": {"sector": "yahoo_mover"},
            "SIE.DE": {"sector": "yahoo_mover"},
        }
    ) == (" · Xetra · 66.7%", "Xetra", 66.7)
    assert yahoo_keep_prior_market_mix(
        {
            "AAPL": {"sector": "yahoo_mover"},
            "SAP.DE": {"sector": "yahoo_mover"},
        }
    ) == (" · US/Xetra tied", "tied", 50)
    assert count_yahoo_mover_sleeve_counts(
        {
            "AAPL": {"sector": "yahoo_mover"},
            "SAP.DE": {"sector": "yahoo_mover"},
            "BAD": "not-a-dict",
        }
    ) == (1, 1)
    # Blank-key movers stay out of US|Xetra (no invent US-first).
    assert count_yahoo_mover_sleeve_counts(
        {
            "": {"sector": "yahoo_mover"},
            "  ": {"sector": "yahoo_mover"},
            "AAPL": {"sector": "yahoo_mover"},
        }
    ) == (1, 0)


def test_yahoo_keep_prior_market_mix_venue_unknown_blank_keys():
    """xang1234 #862: blank-key movers must not silent-default to US-only."""
    from stock_checker.yahoo_universe_discovery import (
        count_yahoo_mover_stocks,
        yahoo_keep_prior_market_mix,
    )

    blank_only = {
        "": {"sector": "yahoo_mover"},
        "  ": {"sector": "yahoo_mover"},
    }
    assert count_yahoo_mover_stocks(blank_only) == 2
    assert yahoo_keep_prior_market_mix(blank_only) == (
        " · venue unknown",
        "unknown",
        None,
    )
    # Named US + blank still speaks US-only (blank out of venue count).
    assert yahoo_keep_prior_market_mix(
        {
            "": {"sector": "yahoo_mover"},
            "AAPL": {"sector": "yahoo_mover"},
        }
    ) == (" · US-only", "US-only", 100)


def test_fetch_yahoo_screen_403_is_empty_error(monkeypatch):
    import pytest

    from stock_checker.yahoo_universe_discovery import fetch_yahoo_screen_symbols

    class _YF:
        @staticmethod
        def screen(screen, count=25):
            raise RuntimeError("HTTP Error 403: Forbidden")

    monkeypatch.setitem(__import__("sys").modules, "yfinance", _YF)
    with pytest.raises(YahooScreenEmptyError):
        fetch_yahoo_screen_symbols("day_gainers", count=5)


def test_fetch_yahoo_screen_timeout_raises(monkeypatch):
    """xang1234 #639: hung yf.screen cannot stall the scan join forever."""
    import time

    import pytest

    from stock_checker.yahoo_universe_discovery import fetch_yahoo_screen_symbols

    class _YF:
        @staticmethod
        def screen(screen, count=25):
            time.sleep(2.0)
            return {"quotes": []}

    monkeypatch.setitem(__import__("sys").modules, "yfinance", _YF)
    with pytest.raises(TimeoutError, match="timed out"):
        fetch_yahoo_screen_symbols("hang_probe", count=5, timeout_sec=1)


def test_fetch_yahoo_screen_refuses_second_while_hung(monkeypatch):
    """Hung screen stays one worker — a retry must not start another spend."""
    import threading

    import pytest

    from stock_checker.yahoo_universe_discovery import fetch_yahoo_screen_symbols

    release = threading.Event()
    calls = {"n": 0}

    class _YF:
        @staticmethod
        def screen(screen, count=25):
            calls["n"] += 1
            release.wait(5)
            return {"quotes": [{"symbol": "AAPL"}]}

    monkeypatch.setitem(__import__("sys").modules, "yfinance", _YF)
    try:
        with pytest.raises(TimeoutError, match="timed out after"):
            fetch_yahoo_screen_symbols("held_screen", count=5, timeout_sec=1)
        with pytest.raises(TimeoutError, match="still in flight"):
            fetch_yahoo_screen_symbols("held_screen", count=5, timeout_sec=1)
        assert calls["n"] == 1
    finally:
        release.set()


def test_yahoo_discovery_claim_drop_share_bands():
    """portfolio AI count≠share after absolute claim drops (xang1234 #726)."""
    assert yahoo_discovery_claim_drop_share(0) == ("", None, "")
    assert yahoo_discovery_claim_drop_share(-1) == ("", None, "")
    # 1/3 ≈ 33.3% mid · 2/3 ≈ 66.7% hot · custom denom quiet.
    assert yahoo_discovery_claim_drop_share(1) == ("33.3%", 33.3, "ok")
    assert yahoo_discovery_claim_drop_share(2) == ("hot · 66.7%", 66.7, "hot")
    assert yahoo_discovery_claim_drop_share(3) == ("hot · 100%", 100, "hot")
    assert "67%" not in yahoo_discovery_claim_drop_share(2)[0]
    assert yahoo_discovery_claim_drop_share(1, screen_count=8) == (
        "quiet · 12.5%",
        12.5,
        "quiet",
    )


def test_yahoo_discovery_claim_display_refuse_bool():
    """tradermonty #700/#655: True→1 must not invent claim-display lean bits."""
    from stock_checker.yahoo_universe_discovery import (
        yahoo_discovery_claim_drop_reason_lead,
        yahoo_discovery_claim_drop_reason_sample_gap,
        yahoo_discovery_claim_drop_vs_live_lead,
        yahoo_discovery_claim_drop_vs_live_sample_gap,
    )

    # Bool sides silent (never invent lead dead/stale or drop/live).
    assert yahoo_discovery_claim_drop_share(True) == ("", None, "")
    assert yahoo_discovery_claim_drop_share(False) == ("", None, "")
    assert yahoo_discovery_claim_live_share(True) == ("", None, "")
    # Bool screen_count falls back to DEFAULT (3), not invent 1-screen denom.
    assert yahoo_discovery_claim_drop_share(1, screen_count=True) == (
        "33.3%",
        33.3,
        "ok",
    )
    assert yahoo_discovery_claim_drop_vs_kept(True) == ("", None, None, "")
    assert yahoo_discovery_claim_drop_vs_kept(1, screen_count=False) == (
        "vs 2 kept · 66.7%",
        2,
        66.7,
        "ok",
    )
    assert yahoo_discovery_claim_drop_reason_lead(True, True) == ("", "", None)
    assert yahoo_discovery_claim_drop_reason_sample_gap(True, True) == ""
    assert yahoo_discovery_claim_drop_reason_lead(2, 1)[0].startswith("lead")
    assert yahoo_discovery_claim_drop_vs_live_lead(True, 1) == ("", "", None)
    assert yahoo_discovery_claim_drop_vs_live_sample_gap(True, True) == ""
    assert yahoo_discovery_claim_drop_vs_live_sample_gap(1, 1) == "drop/live tied"


def test_yahoo_discovery_claim_live_share_bands():
    """portfolio AI count≠share after absolute claim live (xang1234 stuck)."""
    assert yahoo_discovery_claim_live_share(0) == ("", None, "")
    assert yahoo_discovery_claim_live_share(-1) == ("", None, "")
    assert yahoo_discovery_claim_live_share(1) == ("33.3%", 33.3, "ok")
    assert yahoo_discovery_claim_live_share(2) == ("hot · 66.7%", 66.7, "hot")
    assert yahoo_discovery_claim_live_share(3) == ("hot · 100%", 100, "hot")
    assert "67%" not in yahoo_discovery_claim_live_share(2)[0]
    assert yahoo_discovery_claim_live_share(1, screen_count=8) == (
        "quiet · 12.5%",
        12.5,
        "quiet",
    )


def test_yahoo_discovery_claim_drop_vs_kept_bands():
    """portfolio AI speak-both-sides after claim-drop share (xang1234 #726)."""
    assert yahoo_discovery_claim_drop_vs_kept(0) == ("", None, None, "")
    assert yahoo_discovery_claim_drop_vs_kept(-1) == ("", None, None, "")
    # 1/3 kept 66.7% mid · 2/3 kept 33.3% thin · all-drop thin 0 · custom strong.
    assert yahoo_discovery_claim_drop_vs_kept(1) == (
        "vs 2 kept · 66.7%",
        2,
        66.7,
        "ok",
    )
    assert yahoo_discovery_claim_drop_vs_kept(2) == (
        "vs 1 kept · thin · 33.3%",
        1,
        33.3,
        "thin",
    )
    assert yahoo_discovery_claim_drop_vs_kept(3) == (
        "vs 0 kept · thin · 0%",
        0,
        0,
        "thin",
    )
    assert yahoo_discovery_claim_drop_vs_kept(1, screen_count=8) == (
        "vs 7 kept · strong · 87.5%",
        7,
        87.5,
        "strong",
    )


def test_yahoo_discovery_claim_drop_vs_kept_lean_bands():
    """Screener junk vs ok / opportunity damaged lean after drop+kept sides."""
    bit, warn = yahoo_discovery_claim_drop_vs_kept_lean("hot", "thin")
    assert bit == "drop vs kept align · hot|thin"
    assert warn is False
    bit, warn = yahoo_discovery_claim_drop_vs_kept_lean("quiet", "strong")
    assert bit == "drop vs kept align · quiet|strong"
    assert warn is False
    bit, warn = yahoo_discovery_claim_drop_vs_kept_lean("hot", "strong")
    assert bit == "drop vs kept clash · drop hot · kept strong"
    assert warn is True
    bit, warn = yahoo_discovery_claim_drop_vs_kept_lean("hot", "ok")
    assert bit == "drop vs kept clash · drop hot · kept ok"
    assert warn is True
    bit, warn = yahoo_discovery_claim_drop_vs_kept_lean("quiet", "ok")
    assert bit == "drop vs kept clash · drop quiet · kept ok"
    assert warn is False
    assert yahoo_discovery_claim_drop_vs_kept_lean("", "") == ("", False)
    assert yahoo_discovery_claim_drop_vs_kept_lean("ok", "ok") == ("", False)
    assert yahoo_discovery_claim_lean_meta("") == "quiet"


def test_yahoo_discovery_claim_drop_vs_kept_delta_bands():
    """Mode A / Screener share Δ after drop vs kept lean (count≠spread)."""
    lean_hot = "drop vs kept align · hot|thin"
    pp, sev, lvd, warn = yahoo_discovery_claim_drop_vs_kept_delta(
        67, 33, lean_bit=lean_hot
    )
    assert pp == 34
    assert sev == "wide"
    assert lvd == "align · wide"
    assert warn is True
    # 2/3 → 66.7−33.3 = +33.4, not whole +34.
    pp, sev, lvd, warn = yahoo_discovery_claim_drop_vs_kept_delta(
        66.7, 33.3, lean_bit=lean_hot
    )
    assert pp == 33.4
    assert sev == "wide"
    lean_calm = "drop vs kept align · quiet|strong"
    pp, sev, lvd, warn = yahoo_discovery_claim_drop_vs_kept_delta(
        20, 80, lean_bit=lean_calm
    )
    assert pp == -60
    assert sev == "wide"
    assert lvd == "align · wide"
    assert warn is False
    lean_clash = "drop vs kept clash · drop hot · kept strong"
    pp, sev, lvd, warn = yahoo_discovery_claim_drop_vs_kept_delta(
        55, 45, lean_bit=lean_clash
    )
    assert pp == 10
    assert sev == ""
    assert lvd == "clash · lean · Δ mid"
    assert warn is True
    pp, sev, lvd, warn = yahoo_discovery_claim_drop_vs_kept_delta(
        52, 48, lean_bit=lean_hot
    )
    assert pp == 4
    assert sev == "thin"
    assert lvd == "align · thin"
    assert warn is False
    # Refuse bool lean / pct invent.
    assert yahoo_discovery_claim_drop_vs_kept_delta(67, 33, lean_bit=True) == (
        None,
        "",
        "",
        False,
    )
    assert yahoo_discovery_claim_drop_vs_kept_delta(
        True, 33, lean_bit=lean_hot
    ) == (None, "", "", False)
    assert yahoo_discovery_claim_drop_vs_kept_delta(67, 33, lean_bit="") == (
        None,
        "",
        "",
        False,
    )
    assert yahoo_discovery_claim_lean_meta(
        "vs 1 kept · thin · 33% · drop vs kept align · hot|thin"
        " · Δ wide · +34pp · lean vs Δ align · wide · Δ lead · drop"
        " · Δ lead size · 2.03× · Δ lead size sides · drop 67% · kept 33%",
        warn=True,
    ) == "warn · not thin · drop vs kept · lean/Δ"


def test_yahoo_discovery_claim_drop_vs_kept_delta_lead_drop_kept():
    """Signed ±pp hid which drop|kept sleeve owns the claim-roster Δ."""
    assert yahoo_discovery_claim_drop_vs_kept_delta_lead(34, "wide") == ""
    assert (
        yahoo_discovery_claim_drop_vs_kept_delta_lead(
            34, "wide", lean_vs_delta="clash · lean · Δ mid"
        )
        == ""
    )
    assert (
        yahoo_discovery_claim_drop_vs_kept_delta_lead(
            34, "", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert (
        yahoo_discovery_claim_drop_vs_kept_delta_lead(
            0, "thin", lean_vs_delta="align · thin"
        )
        == ""
    )
    assert (
        yahoo_discovery_claim_drop_vs_kept_delta_lead(
            True, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert (
        yahoo_discovery_claim_drop_vs_kept_delta_lead(
            None, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert (
        yahoo_discovery_claim_drop_vs_kept_delta_lead(
            34, "wide", lean_vs_delta="align · wide"
        )
        == "drop"
    )
    assert (
        yahoo_discovery_claim_drop_vs_kept_delta_lead(
            -60, "wide", lean_vs_delta="align · wide"
        )
        == "kept"
    )
    assert (
        yahoo_discovery_claim_drop_vs_kept_delta_lead(
            5, "thin", lean_vs_delta="align · thin"
        )
        == "drop"
    )


def test_yahoo_discovery_claim_drop_vs_kept_delta_lead_size_ratio():
    """Δ lead name hid how many times louder owns quieter on claim-drop."""
    assert yahoo_discovery_claim_drop_vs_kept_delta_lead_size(67) == (
        None,
        None,
        None,
    )
    assert yahoo_discovery_claim_drop_vs_kept_delta_lead_size(
        67, delta_lead=""
    ) == (None, None, None)
    assert yahoo_discovery_claim_drop_vs_kept_delta_lead_size(
        True, delta_lead="drop"
    ) == (None, None, None)
    assert yahoo_discovery_claim_drop_vs_kept_delta_lead_size(
        None, delta_lead="drop"
    ) == (None, None, None)
    assert yahoo_discovery_claim_drop_vs_kept_delta_lead_size(
        101, delta_lead="drop"
    ) == (None, None, None)
    assert yahoo_discovery_claim_drop_vs_kept_delta_lead_size(
        100, delta_lead="drop"
    ) == (None, None, None)
    assert yahoo_discovery_claim_drop_vs_kept_delta_lead_size(
        0, delta_lead="kept"
    ) == (None, None, None)
    assert yahoo_discovery_claim_drop_vs_kept_delta_lead_size(
        67, delta_lead="drop"
    ) == (2.03, 67, 33)
    # 2/3 drop → sides 66.7% / 33.3%, not whole 67% / 33%.
    assert yahoo_discovery_claim_drop_vs_kept_delta_lead_size(
        66.7, delta_lead="drop"
    ) == (2.0, 66.7, 33.3)
    assert yahoo_discovery_claim_drop_vs_kept_delta_lead_size(
        4, delta_lead="kept"
    ) == (24.0, 96, 4)
    assert yahoo_discovery_claim_drop_vs_kept_delta_lead_size(
        20, delta_lead="kept"
    ) == (4.0, 80, 20)
    assert yahoo_discovery_claim_drop_vs_kept_delta_lead_size(
        50, delta_lead="drop"
    ) == (1.0, 50, 50)


def test_yahoo_discovery_claim_lean_meta_hung_confirm():
    assert yahoo_discovery_claim_lean_meta("", hung=True) == "confirm · hung"
    assert (
        yahoo_discovery_claim_lean_meta("", warn=True, hung=True)
        == "warn · hung"
    )
    assert (
        yahoo_discovery_claim_lean_meta(
            "vs 1 kept · thin · 33% · drop vs kept align · hot|thin"
        )
        == "confirm · not thin · drop vs kept"
    )
    assert (
        yahoo_discovery_claim_lean_meta(
            "drop vs kept clash · drop hot · kept strong", warn=True
        )
        == "warn · not thin · drop vs kept"
    )
    assert (
        yahoo_discovery_claim_lean_meta(
            "vs 1 kept · thin · 33% · drop vs kept align · hot|thin",
            hung=True,
        )
        == "confirm · hung · not thin · drop vs kept"
    )
    assert yahoo_discovery_claim_hung_band(False, "hot") == ("", False)
    assert yahoo_discovery_claim_hung_band(True, "ok") == ("", False)
    assert yahoo_discovery_claim_hung_band(True, "") == ("", False)
    assert yahoo_discovery_claim_hung_band(True, "hot") == (
        "hung band · hot",
        False,
    )
    assert yahoo_discovery_claim_hung_band(True, "quiet") == (
        "hung band · quiet",
        False,
    )
    bit, warn = yahoo_discovery_claim_hung_vs_live_free(
        "hung band · hot", "live vs free clash · live hot · free ok"
    )
    assert bit == "hung vs live-free align · clash"
    assert warn is False
    bit, warn = yahoo_discovery_claim_hung_vs_live_free(
        "hung band · hot", "live vs free align · hot|thin"
    )
    assert bit == "clash · hung vs live-free · live-free align"
    assert warn is True
    assert yahoo_discovery_claim_hung_vs_live_free("", "live vs free align · hot|thin") == (
        "",
        False,
    )
    assert yahoo_discovery_claim_hung_vs_live_free("hung band · hot", "") == (
        "",
        False,
    )
    bit, warn = yahoo_discovery_claim_hung_vs_drop_kept(
        "hung band · hot", "drop vs kept clash · drop hot · kept ok"
    )
    assert bit == "hung vs drop-kept align · clash"
    assert warn is False
    bit, warn = yahoo_discovery_claim_hung_vs_drop_kept(
        "hung band · hot", "drop vs kept align · hot|thin"
    )
    assert bit == "clash · hung vs drop-kept · drop-kept align"
    assert warn is True
    assert yahoo_discovery_claim_hung_vs_drop_kept(
        "", "drop vs kept align · hot|thin"
    ) == ("", False)
    assert yahoo_discovery_claim_hung_vs_drop_kept("hung band · hot", "") == (
        "",
        False,
    )
    bit, warn = yahoo_discovery_claim_hung_lf_vs_hung_dk(
        "hung vs live-free align · clash",
        "hung vs drop-kept align · clash",
    )
    assert bit == "hung lf vs hung dk align · both align"
    assert warn is False
    bit, warn = yahoo_discovery_claim_hung_lf_vs_hung_dk(
        "clash · hung vs live-free · live-free align",
        "clash · hung vs drop-kept · drop-kept align",
    )
    assert bit == "hung lf vs hung dk align · both clash"
    assert warn is True
    bit, warn = yahoo_discovery_claim_hung_lf_vs_hung_dk(
        "clash · hung vs live-free · live-free align",
        "hung vs drop-kept align · clash",
    )
    assert bit == "clash · hung lf vs hung dk · lf clash · dk align"
    assert warn is True
    bit, warn = yahoo_discovery_claim_hung_lf_vs_hung_dk(
        "hung vs live-free align · clash",
        "clash · hung vs drop-kept · drop-kept align",
    )
    assert bit == "clash · hung lf vs hung dk · lf align · dk clash"
    assert warn is True
    assert yahoo_discovery_claim_hung_lf_vs_hung_dk(
        "", "hung vs drop-kept align · clash"
    ) == ("", False)
    assert yahoo_discovery_claim_hung_lf_vs_hung_dk(
        "hung vs live-free align · clash", ""
    ) == ("", False)
    bit, warn = yahoo_discovery_claim_hung_meta_vs_dk_lf(
        "hung lf vs hung dk align · both align",
        "drop-kept vs live-free align · both align",
    )
    assert bit == "hung↔ vs dk/lf align · both align"
    assert warn is False
    bit, warn = yahoo_discovery_claim_hung_meta_vs_dk_lf(
        "hung lf vs hung dk align · both clash",
        "drop-kept vs live-free align · both clash",
    )
    assert bit == "hung↔ vs dk/lf align · both clash"
    assert warn is True
    bit, warn = yahoo_discovery_claim_hung_meta_vs_dk_lf(
        "hung lf vs hung dk align · both clash",
        "drop-kept vs live-free align · both align",
    )
    assert bit == "clash · hung↔ vs dk/lf · hung clash · dk/lf align"
    assert warn is True
    bit, warn = yahoo_discovery_claim_hung_meta_vs_dk_lf(
        "hung lf vs hung dk align · both align",
        "drop-kept vs live-free align · both clash",
    )
    assert bit == "clash · hung↔ vs dk/lf · hung align · dk/lf clash"
    assert warn is True
    bit, warn = yahoo_discovery_claim_hung_meta_vs_dk_lf(
        "clash · hung lf vs hung dk · lf clash · dk align",
        "clash · drop-kept vs live-free · drop clash · live-free align",
    )
    assert bit == "hung↔ vs dk/lf align · both clash"
    assert warn is True
    assert yahoo_discovery_claim_hung_meta_vs_dk_lf(
        "", "drop-kept vs live-free align · both align"
    ) == ("", False)
    assert yahoo_discovery_claim_hung_meta_vs_dk_lf(
        "hung lf vs hung dk align · both align", ""
    ) == ("", False)
    assert (
        yahoo_discovery_claim_lean_meta("hung band · hot", hung=True)
        == "confirm · hung · no result · sole · hung band"
    )
    assert (
        yahoo_discovery_claim_lean_meta(
            "vs 1 free · thin · 33% · live vs free align · hot|thin"
            " · hung band · hot"
            " · clash · hung vs live-free · live-free align",
            warn=True,
            hung=True,
        )
        == "warn · hung · not thin · hung vs live-free · live vs free · hung band"
    )
    assert (
        yahoo_discovery_claim_lean_meta(
            "vs 1 kept · thin · 33% · drop vs kept align · hot|thin"
            " · hung band · hot"
            " · clash · hung vs drop-kept · drop-kept align",
            warn=True,
            hung=True,
        )
        == "warn · hung · not thin · hung vs drop-kept · drop vs kept · hung band"
    )
    assert (
        yahoo_discovery_claim_lean_meta(
            "clash · hung vs live-free · live-free align"
            " · clash · hung vs drop-kept · drop-kept align"
            " · hung lf vs hung dk align · both clash"
            " · clash · hung↔ vs dk/lf · hung clash · dk/lf align",
            warn=True,
            hung=True,
        )
        == (
            "warn · hung · not thin · hung↔ vs dk/lf · hung lf vs hung dk"
            " · hung vs drop-kept · hung vs live-free"
        )
    )
    assert (
        yahoo_discovery_claim_lean_meta(
            "vs 1 free · thin · 33% · live vs free align · hot|thin"
            " · hung band · hot",
            hung=True,
        )
        == "confirm · hung · not thin · live vs free · hung band"
    )
    assert yahoo_discovery_claim_lean_open(lean="") is False
    assert yahoo_discovery_claim_lean_open(
        lean="drop vs kept align · hot|thin", hung=True
    )
    assert yahoo_discovery_claim_lean_open(
        lean="drop vs kept clash · drop hot · kept ok", warn=True
    )
    assert not yahoo_discovery_claim_lean_open(
        lean="drop vs kept align · hot|thin"
    )


def test_yahoo_discovery_claim_live_vs_free_bands():
    """portfolio AI speak-both-sides after claim-live share (xang1234 stuck)."""
    assert yahoo_discovery_claim_live_vs_free(0) == ("", None, None, "")
    assert yahoo_discovery_claim_live_vs_free(-1) == ("", None, None, "")
    # 1/3 free 66.7% mid · 2/3 free 33.3% thin · all-live thin 0 · custom strong.
    assert yahoo_discovery_claim_live_vs_free(1) == (
        "vs 2 free · 66.7%",
        2,
        66.7,
        "ok",
    )
    assert yahoo_discovery_claim_live_vs_free(2) == (
        "vs 1 free · thin · 33.3%",
        1,
        33.3,
        "thin",
    )
    assert yahoo_discovery_claim_live_vs_free(3) == (
        "vs 0 free · thin · 0%",
        0,
        0,
        "thin",
    )
    assert yahoo_discovery_claim_live_vs_free(1, screen_count=8) == (
        "vs 7 free · strong · 87.5%",
        7,
        87.5,
        "strong",
    )


def test_yahoo_discovery_claim_live_vs_free_lean_bands():
    """claim-drop vs kept lean parity after live+free sides (xang1234 stuck)."""
    bit, warn = yahoo_discovery_claim_live_vs_free_lean("hot", "thin")
    assert bit == "live vs free align · hot|thin"
    assert warn is False
    bit, warn = yahoo_discovery_claim_live_vs_free_lean("quiet", "strong")
    assert bit == "live vs free align · quiet|strong"
    assert warn is False
    bit, warn = yahoo_discovery_claim_live_vs_free_lean("hot", "strong")
    assert bit == "live vs free clash · live hot · free strong"
    assert warn is True
    bit, warn = yahoo_discovery_claim_live_vs_free_lean("hot", "ok")
    assert bit == "live vs free clash · live hot · free ok"
    assert warn is True
    bit, warn = yahoo_discovery_claim_live_vs_free_lean("quiet", "ok")
    assert bit == "live vs free clash · live quiet · free ok"
    assert warn is False
    assert yahoo_discovery_claim_live_vs_free_lean("", "") == ("", False)
    assert yahoo_discovery_claim_live_vs_free_lean("ok", "ok") == ("", False)
    assert (
        yahoo_discovery_claim_lean_meta(
            "vs 1 free · thin · 33% · live vs free align · hot|thin"
            " · hung band · hot",
            hung=True,
        )
        == "confirm · hung · not thin · live vs free · hung band"
    )
    assert (
        yahoo_discovery_claim_lean_meta(
            "live vs free clash · live hot · free strong",
            warn=True,
            hung=True,
        )
        == "warn · hung · not thin · live vs free"
    )
    assert (
        yahoo_discovery_claim_lean_meta(
            "vs 1 kept · thin · 33% · drop vs kept align · hot|thin"
            " · vs 1 free · thin · 33% · live vs free align · hot|thin"
            " · hung band · hot",
            hung=True,
        )
        == (
            "confirm · hung · not thin · drop vs kept · live vs free"
            " · hung band"
        )
    )


def test_yahoo_discovery_claim_live_vs_free_delta_bands():
    """Drop vs kept share Δ parity after live vs free lean (count≠spread)."""
    lean_hot = "live vs free align · hot|thin"
    pp, sev, lvd, warn = yahoo_discovery_claim_live_vs_free_delta(
        67, 33, lean_bit=lean_hot
    )
    assert pp == 34
    assert sev == "wide"
    assert lvd == "align · wide"
    assert warn is True
    # 2/3 → 66.7−33.3 = +33.4, not whole +34.
    pp, sev, lvd, warn = yahoo_discovery_claim_live_vs_free_delta(
        66.7, 33.3, lean_bit=lean_hot
    )
    assert pp == 33.4
    assert sev == "wide"
    lean_calm = "live vs free align · quiet|strong"
    pp, sev, lvd, warn = yahoo_discovery_claim_live_vs_free_delta(
        20, 80, lean_bit=lean_calm
    )
    assert pp == -60
    assert sev == "wide"
    assert lvd == "align · wide"
    assert warn is False
    lean_clash = "live vs free clash · live hot · free strong"
    pp, sev, lvd, warn = yahoo_discovery_claim_live_vs_free_delta(
        55, 45, lean_bit=lean_clash
    )
    assert pp == 10
    assert sev == ""
    assert lvd == "clash · lean · Δ mid"
    assert warn is True
    pp, sev, lvd, warn = yahoo_discovery_claim_live_vs_free_delta(
        52, 48, lean_bit=lean_hot
    )
    assert pp == 4
    assert sev == "thin"
    assert lvd == "align · thin"
    assert warn is False
    # Refuse bool lean / pct invent.
    assert yahoo_discovery_claim_live_vs_free_delta(67, 33, lean_bit=True) == (
        None,
        "",
        "",
        False,
    )
    assert yahoo_discovery_claim_live_vs_free_delta(
        True, 33, lean_bit=lean_hot
    ) == (None, "", "", False)
    assert yahoo_discovery_claim_live_vs_free_delta(67, 33, lean_bit="") == (
        None,
        "",
        "",
        False,
    )
    assert (
        yahoo_discovery_claim_lean_meta(
            "vs 1 free · thin · 33% · live vs free align · hot|thin"
            " · Δ wide · +34pp · lean vs Δ align · wide · Δ lead · live"
            " · Δ lead size · 2.03× · Δ lead size sides · live 67% · free 33%",
            warn=True,
            hung=True,
        )
        == "warn · hung · not thin · lean/Δ · live vs free"
    )


def test_yahoo_discovery_claim_live_vs_free_delta_lead_live_free():
    """Signed ±pp hid which live|free sleeve owns the hung-screen Δ."""
    assert yahoo_discovery_claim_live_vs_free_delta_lead(34, "wide") == ""
    assert (
        yahoo_discovery_claim_live_vs_free_delta_lead(
            34, "wide", lean_vs_delta="clash · lean · Δ mid"
        )
        == ""
    )
    assert (
        yahoo_discovery_claim_live_vs_free_delta_lead(
            34, "", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert (
        yahoo_discovery_claim_live_vs_free_delta_lead(
            0, "thin", lean_vs_delta="align · thin"
        )
        == ""
    )
    assert (
        yahoo_discovery_claim_live_vs_free_delta_lead(
            True, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert (
        yahoo_discovery_claim_live_vs_free_delta_lead(
            None, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert (
        yahoo_discovery_claim_live_vs_free_delta_lead(
            34, "wide", lean_vs_delta="align · wide"
        )
        == "live"
    )
    assert (
        yahoo_discovery_claim_live_vs_free_delta_lead(
            -60, "wide", lean_vs_delta="align · wide"
        )
        == "free"
    )
    assert (
        yahoo_discovery_claim_live_vs_free_delta_lead(
            5, "thin", lean_vs_delta="align · thin"
        )
        == "live"
    )


def test_yahoo_discovery_claim_live_vs_free_delta_lead_size_ratio():
    """Δ lead name hid how many times louder owns quieter on claim-live."""
    assert yahoo_discovery_claim_live_vs_free_delta_lead_size(67) == (
        None,
        None,
        None,
    )
    assert yahoo_discovery_claim_live_vs_free_delta_lead_size(
        67, delta_lead=""
    ) == (None, None, None)
    assert yahoo_discovery_claim_live_vs_free_delta_lead_size(
        True, delta_lead="live"
    ) == (None, None, None)
    assert yahoo_discovery_claim_live_vs_free_delta_lead_size(
        None, delta_lead="live"
    ) == (None, None, None)
    assert yahoo_discovery_claim_live_vs_free_delta_lead_size(
        101, delta_lead="live"
    ) == (None, None, None)
    assert yahoo_discovery_claim_live_vs_free_delta_lead_size(
        100, delta_lead="live"
    ) == (None, None, None)
    assert yahoo_discovery_claim_live_vs_free_delta_lead_size(
        0, delta_lead="free"
    ) == (None, None, None)
    assert yahoo_discovery_claim_live_vs_free_delta_lead_size(
        67, delta_lead="live"
    ) == (2.03, 67, 33)
    # 2/3 live → sides 66.7% / 33.3%, not whole 67% / 33%.
    assert yahoo_discovery_claim_live_vs_free_delta_lead_size(
        66.7, delta_lead="live"
    ) == (2.0, 66.7, 33.3)
    assert yahoo_discovery_claim_live_vs_free_delta_lead_size(
        4, delta_lead="free"
    ) == (24.0, 96, 4)
    assert yahoo_discovery_claim_live_vs_free_delta_lead_size(
        20, delta_lead="free"
    ) == (4.0, 80, 20)
    assert yahoo_discovery_claim_live_vs_free_delta_lead_size(
        50, delta_lead="live"
    ) == (1.0, 50, 50)


def test_yahoo_discovery_claim_drop_kept_vs_live_free_bands():
    """Fresher polarity vs scan-meter after drop lean + live lean both spoke."""
    bit, warn = yahoo_discovery_claim_drop_kept_vs_live_free(
        "drop vs kept align · hot|thin",
        "live vs free align · hot|thin",
    )
    assert bit == "drop-kept vs live-free align · both align"
    assert warn is False
    bit, warn = yahoo_discovery_claim_drop_kept_vs_live_free(
        "drop vs kept clash · drop hot · kept strong",
        "live vs free clash · live hot · free strong",
    )
    assert bit == "drop-kept vs live-free align · both clash"
    assert warn is True
    bit, warn = yahoo_discovery_claim_drop_kept_vs_live_free(
        "drop vs kept clash · drop hot · kept ok",
        "live vs free align · quiet|strong",
    )
    assert bit == (
        "clash · drop-kept vs live-free · drop clash · live-free align"
    )
    assert warn is True
    bit, warn = yahoo_discovery_claim_drop_kept_vs_live_free(
        "drop vs kept align · quiet|strong",
        "live vs free clash · live hot · free ok",
    )
    assert bit == (
        "clash · drop-kept vs live-free · drop align · live-free clash"
    )
    assert warn is True
    assert yahoo_discovery_claim_drop_kept_vs_live_free("", "live vs free align · hot|thin") == (
        "",
        False,
    )
    assert yahoo_discovery_claim_drop_kept_vs_live_free(
        "drop vs kept align · hot|thin", ""
    ) == ("", False)
    assert (
        yahoo_discovery_claim_lean_meta(
            "vs 1 kept · thin · 33% · drop vs kept align · hot|thin"
            " · vs 1 free · thin · 33% · live vs free align · hot|thin"
            " · drop-kept vs live-free align · both align"
            " · hung band · hot",
            hung=True,
        )
        == (
            "confirm · hung · not thin · drop-kept vs live-free"
            " · drop vs kept · live vs free · hung band"
        )
    )
    assert (
        yahoo_discovery_claim_lean_meta(
            "drop vs kept clash · drop hot · kept ok"
            " · live vs free clash · live hot · free ok"
            " · drop-kept vs live-free align · both clash",
            warn=True,
            hung=True,
        )
        == (
            "warn · hung · not thin · drop-kept vs live-free"
            " · drop vs kept · live vs free"
        )
    )


def test_yahoo_discovery_claim_drop_reasons_bands():
    """xang1234 history: say dead vs stale after absolute claim drops."""
    from stock_checker.yahoo_universe_discovery import (
        yahoo_discovery_claim_drop_reasons,
    )

    assert yahoo_discovery_claim_drop_reasons(None) == ("", 0, 0)
    assert yahoo_discovery_claim_drop_reasons({}) == ("", 0, 0)
    # Legacy meta with count only stays silent on reason.
    assert yahoo_discovery_claim_drop_reasons(
        {"last_yahoo_claim_drops": 2}
    ) == ("", 0, 0)
    assert yahoo_discovery_claim_drop_reasons(
        {
            "last_yahoo_claim_drops": 2,
            "last_yahoo_claim_drops_dead": 2,
            "last_yahoo_claim_drops_stale": 0,
        }
    ) == ("dead", 2, 0)
    assert yahoo_discovery_claim_drop_reasons(
        {
            "last_yahoo_claim_drops": 1,
            "last_yahoo_claim_drops_dead": 0,
            "last_yahoo_claim_drops_stale": 1,
        }
    ) == ("stale", 0, 1)
    assert yahoo_discovery_claim_drop_reasons(
        {
            "last_yahoo_claim_drops": 3,
            "last_yahoo_claim_drops_dead": 1,
            "last_yahoo_claim_drops_stale": 2,
        }
    ) == ("1 dead · 2 stale", 1, 2)


def test_yahoo_discovery_claim_drop_vs_live_lead_bands():
    """xang1234 multi-meter + portfolio AI after absolute drop beside live."""
    from stock_checker.yahoo_universe_discovery import (
        yahoo_discovery_claim_drop_vs_live_lead,
        yahoo_discovery_claim_drop_vs_live_sample_gap,
    )

    assert yahoo_discovery_claim_drop_vs_live_lead(0, 0) == ("", "", None)
    assert yahoo_discovery_claim_drop_vs_live_lead(2, 0) == ("", "", None)
    assert yahoo_discovery_claim_drop_vs_live_lead(0, 2) == ("", "", None)
    assert yahoo_discovery_claim_drop_vs_live_lead(1, 1) == ("", "", None)
    assert yahoo_discovery_claim_drop_vs_live_sample_gap(1, 1) == "drop/live tied"
    assert yahoo_discovery_claim_drop_vs_live_sample_gap(2, 0) == ""
    assert yahoo_discovery_claim_drop_vs_live_lead(2, 1) == (
        "lead drop · 66.7%",
        "drop",
        66.7,
    )
    assert yahoo_discovery_claim_drop_vs_live_lead(1, 2) == (
        "lead live · 66.7%",
        "live",
        66.7,
    )
    assert "67%" not in yahoo_discovery_claim_drop_vs_live_lead(2, 1)[0]
    assert yahoo_discovery_claim_drop_vs_live_sample_gap(2, 1) == ""


def test_yahoo_discovery_claim_drop_reason_lead_bands():
    """xang1234 multi-meter + portfolio AI after absolute dead/stale."""
    from stock_checker.yahoo_universe_discovery import (
        yahoo_discovery_claim_drop_reason_lead,
        yahoo_discovery_claim_drop_reason_sample_gap,
    )

    assert yahoo_discovery_claim_drop_reason_lead(0, 0) == ("", "", None)
    assert yahoo_discovery_claim_drop_reason_lead(2, 0) == ("", "", None)
    assert yahoo_discovery_claim_drop_reason_lead(0, 2) == ("", "", None)
    assert yahoo_discovery_claim_drop_reason_lead(1, 1) == ("", "", None)
    assert yahoo_discovery_claim_drop_reason_sample_gap(1, 1) == "tied"
    assert yahoo_discovery_claim_drop_reason_sample_gap(2, 0) == ""
    assert yahoo_discovery_claim_drop_reason_lead(1, 2) == (
        "lead stale · 66.7%",
        "stale",
        66.7,
    )
    assert "67%" not in yahoo_discovery_claim_drop_reason_lead(1, 2)[0]
    assert yahoo_discovery_claim_drop_reason_sample_gap(1, 2) == ""
    assert yahoo_discovery_claim_drop_reason_lead(3, 1) == (
        "lead dead · 75%",
        "dead",
        75,
    )


def test_renew_yahoo_screen_claim_extends_active_lease():
    """xang1234 #847: owner renew resets claim age; stale owner rejected."""
    import threading
    import time

    from stock_checker import yahoo_universe_discovery as yud

    release = threading.Event()

    def _hang() -> None:
        release.wait(5)

    worker = threading.Thread(target=_hang, daemon=True)
    other = threading.Thread(target=_hang, daemon=True)
    worker.start()
    other.start()
    try:
        with yud._yahoo_screen_inflight_lock:
            yud._yahoo_screen_inflight.clear()
            yud._yahoo_screen_inflight["renew_probe"] = (
                worker,
                time.monotonic() - 80.0,
            )
        assert yud.renew_yahoo_screen_claim("renew_probe", worker) is True
        with yud._yahoo_screen_inflight_lock:
            held = yud._yahoo_screen_inflight["renew_probe"]
            assert held[0] is worker
            # Fresh stamp — well inside a 120s TTL.
            assert time.monotonic() - float(held[1]) < 2.0
        # Wrong owner / missing key cannot steal the lease.
        assert yud.renew_yahoo_screen_claim("renew_probe", other) is False
        assert yud.renew_yahoo_screen_claim("missing", worker) is False
        # After renew, release_dead must not treat the owner as stale.
        assert yud.release_dead_yahoo_screen_claims(max_age_sec=60.0) == (
            0,
            0,
            0,
        )
        with yud._yahoo_screen_inflight_lock:
            assert "renew_probe" in yud._yahoo_screen_inflight
    finally:
        release.set()
        worker.join(1)
        other.join(1)
        with yud._yahoo_screen_inflight_lock:
            yud._yahoo_screen_inflight.clear()


def test_fetch_yahoo_screen_renews_claim_during_slow_join(monkeypatch):
    """xang1234 #847: join longer than claim/2 renews before resolve."""
    import threading

    from stock_checker import yahoo_universe_discovery as yud

    renews = {"n": 0}
    real_renew = yud.renew_yahoo_screen_claim

    def tracked_renew(screen, worker, *, now=None):
        renews["n"] += 1
        return real_renew(screen, worker, now=now)

    monkeypatch.setattr(yud, "renew_yahoo_screen_claim", tracked_renew)

    class _YF:
        @staticmethod
        def screen(screen, count=25):
            # Hang past one renew slice (claim_max=2 → interval 1s).
            threading.Event().wait(2.2)
            return {
                "quotes": [
                    {"symbol": "MSFT"},
                    {"symbol": "AAPL"},
                    {"symbol": "NVDA"},
                    {"symbol": "GOOG"},
                    {"symbol": "AMZN"},
                ]
            }

    monkeypatch.setitem(__import__("sys").modules, "yfinance", _YF)
    try:
        out = yud.fetch_yahoo_screen_symbols(
            "slow_renew",
            count=5,
            timeout_sec=5,
            claim_max_sec=2,
        )
        assert "MSFT" in out
        assert renews["n"] >= 1
        with yud._yahoo_screen_inflight_lock:
            assert "slow_renew" not in yud._yahoo_screen_inflight
    finally:
        with yud._yahoo_screen_inflight_lock:
            yud._yahoo_screen_inflight.clear()


def test_release_dead_yahoo_screen_claims_drops_finished():
    """xang1234 #726: finished worker must not keep a claim."""
    import threading
    import time

    from stock_checker import yahoo_universe_discovery as yud

    done = threading.Event()

    def _noop() -> None:
        done.set()

    worker = threading.Thread(target=_noop, daemon=True)
    worker.start()
    done.wait(1)
    worker.join(1)
    assert not worker.is_alive()
    with yud._yahoo_screen_inflight_lock:
        # Prior hung-screen tests may leave finished claims — clear first.
        yud._yahoo_screen_inflight.clear()
        yud._yahoo_screen_inflight["dead_probe"] = (worker, time.monotonic())
    assert yud.release_dead_yahoo_screen_claims() == (1, 1, 0)
    with yud._yahoo_screen_inflight_lock:
        assert "dead_probe" not in yud._yahoo_screen_inflight
        assert yud._yahoo_screen_inflight == {}


def test_release_dead_yahoo_screen_claims_drops_stale():
    """xang1234 #726: live zombie past TTL releases as stale, not dead."""
    import threading
    import time

    from stock_checker import yahoo_universe_discovery as yud

    release = threading.Event()

    def _hang() -> None:
        release.wait(5)

    worker = threading.Thread(target=_hang, daemon=True)
    worker.start()
    try:
        with yud._yahoo_screen_inflight_lock:
            yud._yahoo_screen_inflight.clear()
            # Started far enough in the past that TTL is expired.
            yud._yahoo_screen_inflight["stale_probe"] = (
                worker,
                time.monotonic() - 999.0,
            )
        assert yud.release_dead_yahoo_screen_claims(max_age_sec=10.0) == (
            1,
            0,
            1,
        )
        with yud._yahoo_screen_inflight_lock:
            assert "stale_probe" not in yud._yahoo_screen_inflight
    finally:
        release.set()
        worker.join(1)


def test_discover_yahoo_mover_report_returns_claim_drops(monkeypatch):
    """xang1234 #726: pre-bundle sweep count reaches Ops via report[5:]."""
    import threading
    import time

    from stock_checker import yahoo_universe_discovery as yud

    done = threading.Event()

    def _noop() -> None:
        done.set()

    worker = threading.Thread(target=_noop, daemon=True)
    worker.start()
    done.wait(1)
    worker.join(1)
    with yud._yahoo_screen_inflight_lock:
        yud._yahoo_screen_inflight.clear()
        yud._yahoo_screen_inflight["dead_bundle"] = (worker, time.monotonic())

    def boom(screen: str, *, count: int = 25, timeout_sec=None):
        raise YahooScreenEmptyError(screen)

    monkeypatch.setattr(
        "stock_checker.yahoo_universe_discovery.fetch_yahoo_screen_symbols",
        boom,
    )
    report = discover_yahoo_mover_report(screens=("day_gainers",), per_screen=5)
    drops, dead, stale, live = report[5:9]
    assert drops == 1
    assert dead == 1
    assert stale == 0
    assert live == 0
    with yud._yahoo_screen_inflight_lock:
        assert "dead_bundle" not in yud._yahoo_screen_inflight


def test_fetch_yahoo_screen_releases_stale_claim(monkeypatch):
    """xang1234 #726: stale zombie claim releases so catch-up can spend."""
    import threading
    import time

    import pytest

    from stock_checker import yahoo_universe_discovery as yud

    release = threading.Event()
    calls = {"n": 0}

    class _YF:
        @staticmethod
        def screen(screen, count=25):
            calls["n"] += 1
            if calls["n"] == 1:
                release.wait(5)
                return {"quotes": []}
            return {
                "quotes": [
                    {"symbol": "MSFT"},
                    {"symbol": "AAPL"},
                    {"symbol": "NVDA"},
                    {"symbol": "GOOG"},
                    {"symbol": "AMZN"},
                ]
            }

    monkeypatch.setitem(__import__("sys").modules, "yfinance", _YF)
    try:
        with pytest.raises(TimeoutError, match="timed out after"):
            yud.fetch_yahoo_screen_symbols(
                "stale_claim", count=5, timeout_sec=1, claim_max_sec=30
            )
        # Force the held claim past the TTL without waiting wall clock.
        with yud._yahoo_screen_inflight_lock:
            held = yud._yahoo_screen_inflight.get("stale_claim")
            assert held is not None
            worker, _started = held
            yud._yahoo_screen_inflight["stale_claim"] = (
                worker,
                time.monotonic() - 60.0,
            )
        out = yud.fetch_yahoo_screen_symbols(
            "stale_claim", count=5, timeout_sec=1, claim_max_sec=30
        )
        assert calls["n"] == 2
        assert "MSFT" in out
    finally:
        release.set()
        with yud._yahoo_screen_inflight_lock:
            yud._yahoo_screen_inflight.pop("stale_claim", None)


def test_fetch_yahoo_screen_cancel_wins_when_claim_superseded(monkeypatch):
    """xang1234 #848: superseded claim must not return calm OK symbols."""
    import threading
    import time

    import pytest

    from stock_checker import yahoo_universe_discovery as yud

    ready = threading.Event()
    proceed = threading.Event()
    thief_hold = threading.Event()

    class _YF:
        @staticmethod
        def screen(screen, count=25):
            ready.set()
            proceed.wait(5)
            return {
                "quotes": [
                    {"symbol": "MSFT"},
                    {"symbol": "AAPL"},
                    {"symbol": "NVDA"},
                    {"symbol": "GOOG"},
                    {"symbol": "AMZN"},
                ]
            }

    monkeypatch.setitem(__import__("sys").modules, "yfinance", _YF)

    def _thief() -> None:
        thief_hold.wait(5)

    thief = threading.Thread(target=_thief, daemon=True)

    def _steal_when_ready() -> None:
        assert ready.wait(2)
        thief.start()
        with yud._yahoo_screen_inflight_lock:
            yud._yahoo_screen_inflight["cancel_wins"] = (
                thief,
                time.monotonic(),
            )
        proceed.set()

    stealer = threading.Thread(target=_steal_when_ready, daemon=True)
    stealer.start()
    try:
        with pytest.raises(TimeoutError, match="claim cancelled"):
            yud.fetch_yahoo_screen_symbols(
                "cancel_wins", count=5, timeout_sec=5, claim_max_sec=120
            )
        # Thief still owns the lease — late completion must not clear it.
        with yud._yahoo_screen_inflight_lock:
            held = yud._yahoo_screen_inflight.get("cancel_wins")
            assert held is not None
            assert held[0] is thief
    finally:
        proceed.set()
        thief_hold.set()
        stealer.join(2)
        with yud._yahoo_screen_inflight_lock:
            yud._yahoo_screen_inflight.pop("cancel_wins", None)


def test_discover_yahoo_cancel_wins_counts_as_inflight(monkeypatch):
    """xang1234 #848: claim-cancelled completion classifies as inflight."""
    from stock_checker.yahoo_universe_discovery import discover_yahoo_mover_report

    def boom(screen: str, *, count: int = 25, timeout_sec=None, claim_max_sec=None):
        raise TimeoutError(
            f"yahoo screen {screen} claim cancelled — still in flight"
        )

    monkeypatch.setattr(
        "stock_checker.yahoo_universe_discovery.fetch_yahoo_screen_symbols",
        boom,
    )
    _syms, ok, failed, timeouts, inflight, *_rest = discover_yahoo_mover_report(
        screens=("day_gainers",), per_screen=5
    )
    assert ok == 0
    assert failed == 1
    assert timeouts == 0
    assert inflight == 1


def test_count_live_yahoo_screen_claims_inside_ttl():
    """xang1234 stuck-asset: alive worker inside TTL counts as live."""
    import threading
    import time

    from stock_checker import yahoo_universe_discovery as yud

    release = threading.Event()

    def _hang() -> None:
        release.wait(5)

    worker = threading.Thread(target=_hang, daemon=True)
    worker.start()
    try:
        with yud._yahoo_screen_inflight_lock:
            yud._yahoo_screen_inflight.clear()
            yud._yahoo_screen_inflight["live_probe"] = (
                worker,
                time.monotonic(),
            )
        assert yud.count_live_yahoo_screen_claims(max_age_sec=120.0) == 1
        # Past TTL → not live (stale release path owns that).
        with yud._yahoo_screen_inflight_lock:
            yud._yahoo_screen_inflight["live_probe"] = (
                worker,
                time.monotonic() - 999.0,
            )
        assert yud.count_live_yahoo_screen_claims(max_age_sec=10.0) == 0
    finally:
        release.set()
        worker.join(1)
        with yud._yahoo_screen_inflight_lock:
            yud._yahoo_screen_inflight.clear()


def test_claim_live_screen_short_refuses_bool_ceiling() -> None:
    """True→1 must not invent a one-char unknown preset; False must not wipe."""
    from stock_checker.yahoo_universe_discovery import (
        CLAIM_LIVE_SCREEN_CHARS,
        _claim_live_screen_short,
        _coerce_claim_live_screen_chars,
    )

    long_unknown = "custom_screen_preset_alpha"
    default = _claim_live_screen_short(long_unknown)
    assert len(default) == CLAIM_LIVE_SCREEN_CHARS
    assert default == long_unknown[:CLAIM_LIVE_SCREEN_CHARS]
    assert _claim_live_screen_short(long_unknown, n=True) == default
    assert _claim_live_screen_short(long_unknown, n=False) == default
    assert _claim_live_screen_short(long_unknown, n=0) == default
    assert _coerce_claim_live_screen_chars(True) == CLAIM_LIVE_SCREEN_CHARS
    assert _coerce_claim_live_screen_chars(False) == CLAIM_LIVE_SCREEN_CHARS
    assert _claim_live_screen_short(long_unknown, n=8) == long_unknown[:8]
    # Known presets stay mapped (not clipped through the unknown path).
    assert _claim_live_screen_short("day_gainers", n=True) == "gainers"
    assert _claim_live_screen_short("most_actives", n=3) == "actives"


def test_yahoo_discovery_claim_live_screen_sample_gap_bands():
    from stock_checker.yahoo_universe_discovery import (
        yahoo_discovery_claim_live_screen_sample_gap,
    )

    assert yahoo_discovery_claim_live_screen_sample_gap(None) == ""
    assert yahoo_discovery_claim_live_screen_sample_gap([]) == ""
    assert yahoo_discovery_claim_live_screen_sample_gap(["gainers"]) == ""
    assert yahoo_discovery_claim_live_screen_sample_gap(
        ["gainers", "gainers"]
    ) == ""
    assert yahoo_discovery_claim_live_screen_sample_gap(
        ["gainers", "losers"]
    ) == "tied"
    assert yahoo_discovery_claim_live_screen_sample_gap(
        ["gainers", "losers", "actives"]
    ) == "tied"
    assert yahoo_discovery_claim_live_screen_sample_gap(
        ["gainers", "", "losers"]
    ) == "tied"


def test_set_yahoo_discovery_claim_live_bands():
    from stock_checker.yahoo_universe_discovery import (
        set_yahoo_discovery_claim_live,
        yahoo_discovery_claim_live,
        yahoo_discovery_claim_live_screens,
    )

    meta: dict = {}
    assert set_yahoo_discovery_claim_live(meta, 2) == 2
    assert yahoo_discovery_claim_live(meta) == 2
    assert meta.get("last_yahoo_claim_live_screens") == []
    assert set_yahoo_discovery_claim_live(
        meta, 1, screens=("day_gainers", "day_losers")
    ) == 1
    assert meta["last_yahoo_claim_live_screens"] == ["gainers"]
    assert yahoo_discovery_claim_live_screens(meta) == (
        "last gainers",
        ["gainers"],
    )
    assert set_yahoo_discovery_claim_live(
        meta,
        2,
        screens=("day_gainers", "most_actives", "day_losers"),
    ) == 2
    assert meta["last_yahoo_claim_live_screens"] == ["gainers", "actives"]
    assert yahoo_discovery_claim_live_screens(meta) == (
        "in gainers · actives",
        ["gainers", "actives"],
    )
    assert set_yahoo_discovery_claim_live(meta, -1) == 0
    assert yahoo_discovery_claim_live(meta) == 0
    assert meta.get("last_yahoo_claim_live_screens") == []
    assert yahoo_discovery_claim_live_screens(meta) == ("", [])
    assert yahoo_discovery_claim_live(None) == 0
    assert yahoo_discovery_claim_live({"last_yahoo_claim_live": "x"}) == 0
    assert yahoo_discovery_claim_live_screens(
        {"last_yahoo_claim_live": 1}
    ) == ("", [])


def test_discover_yahoo_mover_report_returns_claim_live(monkeypatch):
    """Hung worker left after timeout still counts as claim live."""
    import threading
    import time

    from stock_checker import yahoo_universe_discovery as yud

    release = threading.Event()

    def _hang() -> None:
        release.wait(5)

    worker = threading.Thread(target=_hang, daemon=True)
    worker.start()

    def hang_fetch(screen: str, *, count: int = 25, timeout_sec=None):
        # Mimic join timeout: leave a live claim for this screen.
        with yud._yahoo_screen_inflight_lock:
            yud._yahoo_screen_inflight[str(screen)] = (
                worker,
                time.monotonic(),
            )
        raise TimeoutError(f"yahoo screen {screen} timed out after 1s")

    monkeypatch.setattr(
        "stock_checker.yahoo_universe_discovery.fetch_yahoo_screen_symbols",
        hang_fetch,
    )
    try:
        with yud._yahoo_screen_inflight_lock:
            yud._yahoo_screen_inflight.clear()
        report = discover_yahoo_mover_report(
            screens=("day_gainers",), per_screen=5
        )
        failed, timeouts, live = report[2], report[3], report[8]
        assert failed == 1
        assert timeouts == 1
        assert live == 1
        assert yud.list_live_yahoo_screen_claims() == ["day_gainers"]
    finally:
        release.set()
        worker.join(1)
        with yud._yahoo_screen_inflight_lock:
            yud._yahoo_screen_inflight.clear()


def test_quiet_inventory_chip_refuses_bool_name_cap() -> None:
    """tradermonty #700/#655: True→1 must not invent a one-name lean chip."""
    from stock_checker.yahoo_universe_discovery import (
        _MIX_QUIET_NAME_CAP,
        _MIX_STAGE_RES,
        _coerce_inventory_name_cap,
        _quiet_inventory_chip,
    )

    assert _coerce_inventory_name_cap(True) == _MIX_QUIET_NAME_CAP
    assert _coerce_inventory_name_cap(False) == _MIX_QUIET_NAME_CAP
    assert _coerce_inventory_name_cap(0) == _MIX_QUIET_NAME_CAP
    assert _coerce_inventory_name_cap(None) == _MIX_QUIET_NAME_CAP
    assert _coerce_inventory_name_cap(2) == 2
    # Six spoken stages: bool cap falls back to 4 (+2), not names[:True] → +5.
    lean = (
        "+timeout · +held · 2 timeout · 1 held · hot · 60% · "
        "vs timeout · 40% · clash · timeout hot · held ok"
    )
    out = _quiet_inventory_chip(lean, _MIX_STAGE_RES, cap=True)
    assert out.startswith("quiet · 6 folds · ")
    assert out.endswith("+2")
    assert "+timeout" in out and "share" in out
    # Bool must not collapse to a one-name chip.
    assert out != "quiet · 6 folds · +timeout · +5"
    thin = _quiet_inventory_chip(lean, _MIX_STAGE_RES, cap=2)
    assert thin.endswith("+4")
