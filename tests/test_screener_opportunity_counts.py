"""Offline tests for Screener scalar opportunity counts (display only)."""

from openbb_backend.desk import (
    SCREENER_UNIQUE_VS_DUP_DELTA_THIN_PP,
    SCREENER_UNIQUE_VS_DUP_DELTA_WIDE_PP,
    SCREENER_ZERO_MISSING_VS_PRESENT_DELTA_THIN_PP,
    SCREENER_ZERO_MISSING_VS_PRESENT_DELTA_WIDE_PP,
    SCREENER_ZERO_RESULT_SLEEVE_N,
    build_screener_opportunity_counts,
    explain_screener_zero_result,
    screener_unique_vs_dup_delta,
    screener_unique_vs_dup_lean,
    screener_zero_result_missing_share,
    screener_zero_result_missing_sleeves,
    screener_zero_result_missing_vs_present_delta,
    screener_zero_result_missing_vs_present_delta_lead,
    screener_zero_result_missing_vs_present_delta_lead_size,
    screener_zero_result_missing_vs_present_lean,
    screener_zero_result_present_share,
    scan_list_junk_count,
    scan_list_rows,
    screener_delta_lead_size_moods,
    screener_weight_lean_meta,
)


def test_screener_weight_lean_meta_names_the_open():
    assert screener_weight_lean_meta() == "quiet"
    assert screener_weight_lean_meta(n_junk=2) == "junk"
    # Hot lean without spoken stages stays lean-only.
    assert (
        screener_weight_lean_meta(
            junk_vs_ok_lean_vs_delta="align · wide",
            junk_vs_ok_lean_vs_delta_warn=True,
            n_junk=2,
        )
        == "align · wide"
    )
    assert (
        screener_weight_lean_meta(
            junk_vs_ok_lean_vs_delta="clash · lean · Δ mid",
            junk_vs_ok_lean_vs_delta_warn=True,
            n_junk=1,
        )
        == "clash"
    )
    assert (
        screener_weight_lean_meta(
            junk_list_lead_vs_lean="align · both clash",
            junk_list_lead_vs_lean_warn=True,
            junk_vs_ok_lean_vs_delta="align · wide",
            junk_vs_ok_lean_vs_delta_warn=True,
            n_junk=3,
        )
        == "align · both clash"
    )
    assert (
        screener_weight_lean_meta(
            unique_vs_dup_lean_vs_delta="align · wide",
            unique_vs_dup_lean_vs_delta_warn=True,
        )
        == "align · wide"
    )
    # Hot lean appends spoken stages (Hours inactive hot-venue inventory).
    long_lean = (
        "unique vs dup align · strong|quiet · Δ wide · +50pp · "
        "lean vs Δ align · wide · Δ lead · unique · "
        "Δ lead size · 3× · Δ lead size sides · unique 75% · dup 25%"
    )
    assert (
        screener_weight_lean_meta(
            unique_vs_dup_lean_vs_delta="align · wide",
            unique_vs_dup_lean_vs_delta_warn=True,
            weight_lean=long_lean,
        )
        == "align · wide · unique · Δ · lean · lead · +2"
    )
    assert (
        screener_weight_lean_meta(
            junk_vs_ok_lean_vs_delta="clash · lean · Δ mid",
            junk_vs_ok_lean_vs_delta_warn=True,
            weight_lean="junk vs ok clash · junk hot · ok ok",
        )
        == "clash · junk"
    )
    assert (
        screener_weight_lean_meta(
            n_junk=2,
            weight_lean="unique vs dup align · strong|quiet · Δ wide · +50pp",
        )
        == "junk · unique · Δ"
    )
    # Calm fold names spoken stages (not a static cascade label).
    assert (
        screener_weight_lean_meta(weight_lean=long_lean)
        == "quiet · 6 folds · unique · Δ · lean · lead · +2"
    )
    assert (
        screener_weight_lean_meta(
            weight_lean="unique vs dup align · strong|quiet",
        )
        == "quiet · 1 fold · unique"
    )


def test_scan_list_rows_keeps_objects_only():
    rows = scan_list_rows(
        [{"symbol": "AAPL"}, "MSFT", None, 3, {"symbol": "NVDA"}, []]
    )
    assert [r.get("symbol") for r in rows] == ["AAPL", "NVDA"]
    assert scan_list_rows(None) == []
    assert scan_list_rows({"symbol": "X"}) == []
    assert scan_list_rows("bad") == []


def test_scan_list_junk_count():
    """Non-object slots are counted; wrong containers stay 0."""
    assert (
        scan_list_junk_count(
            [{"symbol": "AAPL"}, "MSFT", None, 3, {"symbol": "NVDA"}, []]
        )
        == 4
    )
    assert scan_list_junk_count([]) == 0
    assert scan_list_junk_count(None) == 0
    assert scan_list_junk_count("not-a-list") == 0
    assert scan_list_junk_count({"symbol": "X"}) == 0


def test_junk_slots_do_not_inflate_counts():
    """xang1234 #498 — list length ≠ object rows; junk speaks (not silent)."""
    c = build_screener_opportunity_counts(
        {
            "recommendations": [
                {"symbol": "AAPL"},
                "MSFT",
                None,
                {"symbol": "MSFT"},
            ],
            "crypto_leaders": ["BTC-USD", {"symbol": "BTC-USD"}],
            "stock_breakouts": [None, "NVDA"],
        }
    )
    assert c["n_rec"] == 2
    assert c["n_crypto"] == 1
    assert c["n_brk"] == 0
    assert c["n_total"] == 3
    assert c["n_unique"] == 3
    assert c["n_dup"] == 0
    assert c["n_junk"] == 5
    assert c["n_junk_rec"] == 2
    assert c["n_junk_crypto"] == 1
    assert c["n_junk_brk"] == 2
    assert c["junk_lists"] == "rec · crypto · brk"
    # rec=2 · crypto=1 · brk=2 → tie at 2; lead silent → tied
    assert c["junk_list_lead"] == ""
    assert c["junk_list_lead_name"] == ""
    assert c["junk_list_lead_share"] is None
    assert c["junk_list_lead_margin"] == ""
    assert c["junk_list_lead_sides"] == ""
    assert c["junk_list_sample_gap"] == "tied"
    # 3 object + 5 junk = 8 slots → 62.5% hot · vs 3 ok · thin · 37.5%
    assert c["junk_share_pct"] == 62.5
    assert c["junk_share_severity"] == "hot"
    assert c["ok_share_pct"] == 37.5
    assert c["ok_share_severity"] == "thin"
    assert c["junk_vs_ok"] == "align · hot|thin"
    assert c["junk_vs_ok_warn"] is False
    # junk 62.5 − ok 37.5 = +25pp wide (lean alone ≠ ownership spread)
    assert c["junk_vs_ok_delta_pp"] == 25.0
    assert c["junk_vs_ok_delta_severity"] == "wide"
    assert c["junk_vs_ok_lean_vs_delta"] == "align · wide"
    assert c["junk_vs_ok_lean_vs_delta_warn"] is True
    assert c["junk_vs_ok_delta_lead"] == "junk"
    # 62.5÷37.5 = 1.67× (lead name ≠ ownership multiple)
    assert c["junk_vs_ok_delta_lead_size"] == 1.67
    assert c["junk_vs_ok_delta_lead_size_louder_pct"] == 62.5
    assert c["junk_vs_ok_delta_lead_size_quieter_pct"] == 37.5
    assert c["weight_lean_meta"] == "align · wide · junk · Δ · lean · lead · +2"
    assert c["lists_populated"] == 2
    assert (
        c["weight_core"]
        == "row slots · 5 junk · hot · 62.5% · in rec · crypto · brk · tied · vs 3 ok · thin · 37.5%"
    )
    assert (
        c["weight_lean"]
        == "junk vs ok align · hot|thin · Δ wide · +25pp · lean vs Δ align · wide · Δ lead · junk · Δ lead size · 1.67× · Δ lead size sides · junk 62.5% · ok 37.5%"
    )
    assert (
        c["weight"]
        == "row slots · 5 junk · hot · 62.5% · in rec · crypto · brk · tied · vs 3 ok · thin · 37.5% · junk vs ok align · hot|thin · Δ wide · +25pp · lean vs Δ align · wide · Δ lead · junk · Δ lead size · 1.67× · Δ lead size sides · junk 62.5% · ok 37.5%"
    )
    assert c["tone"] == "warn"


def test_empty_and_non_mapping():
    empty = build_screener_opportunity_counts(None)
    assert empty["n_total"] == 0
    assert empty["n_unique"] == 0
    assert empty["n_dup"] == 0
    assert empty["n_junk"] == 0
    assert empty["n_junk_rec"] == 0
    assert empty["n_junk_crypto"] == 0
    assert empty["n_junk_brk"] == 0
    assert empty["n_funds"] == 0
    assert empty["n_junk_funds"] == 0
    assert empty["junk_lists"] == ""
    assert empty["junk_list_lead"] == ""
    assert empty["junk_list_lead_name"] == ""
    assert empty["junk_list_lead_share"] is None
    assert empty["junk_list_lead_margin"] == ""
    assert empty["junk_list_lead_margin_gap"] is None
    assert empty["junk_list_lead_sides"] == ""
    assert empty["junk_list_lead_sides_name"] == ""
    assert empty["junk_list_lead_sides_n"] is None
    assert empty["junk_list_lead_sides_share"] is None
    assert empty["junk_list_sample_gap"] == ""
    assert empty["junk_list_lead_vs_share"] == ""
    assert empty["junk_list_lead_vs_share_warn"] is False
    assert empty["junk_list_lead_vs_lean"] == ""
    assert empty["junk_list_lead_vs_lean_warn"] is False
    assert empty["junk_share_pct"] is None
    assert empty["junk_share_severity"] == ""
    assert empty["ok_share_pct"] is None
    assert empty["ok_share_severity"] == ""
    assert empty["junk_vs_ok"] == ""
    assert empty["junk_vs_ok_warn"] is False
    assert empty["junk_vs_ok_delta_pp"] is None
    assert empty["junk_vs_ok_delta_severity"] == ""
    assert empty["junk_vs_ok_lean_vs_delta"] == ""
    assert empty["junk_vs_ok_lean_vs_delta_warn"] is False
    assert empty["junk_vs_ok_delta_lead"] == ""
    assert empty["junk_vs_ok_delta_lead_size"] is None
    assert empty["junk_vs_ok_delta_lead_size_louder_pct"] is None
    assert empty["junk_vs_ok_delta_lead_size_quieter_pct"] is None
    assert empty["lean_moods"] == ""
    assert empty["lean_moods_warn"] is False
    assert empty["delta_moods"] == ""
    assert empty["delta_moods_warn"] is False
    assert empty["lean_vs_delta_moods"] == ""
    assert empty["lean_vs_delta_moods_warn"] is False
    assert empty["delta_lead_moods"] == ""
    assert empty["delta_lead_moods_warn"] is False
    assert empty["lean_vs_delta_lead_moods"] == ""
    assert empty["lean_vs_delta_lead_moods_warn"] is False
    assert empty["delta_vs_delta_lead_moods"] == ""
    assert empty["delta_vs_delta_lead_moods_warn"] is False
    assert empty["delta_lead_size_moods"] == ""
    assert empty["delta_lead_size_moods_warn"] is False
    assert empty["weight_lean_meta"] == "quiet"
    assert empty["lists_populated"] == 0
    assert empty["weight"] == "row slots"
    assert empty["unique_share_pct"] is None
    assert empty["dup_share_pct"] is None
    assert empty["dup_share_severity"] == ""
    assert empty["unique_vs_dup"] == ""
    assert empty["unique_vs_dup_warn"] is False
    assert empty["unique_vs_dup_delta_pp"] is None
    assert empty["unique_vs_dup_delta_severity"] == ""
    assert empty["unique_vs_dup_lean_vs_delta"] == ""
    assert empty["unique_vs_dup_lean_vs_delta_warn"] is False
    assert empty["unique_vs_dup_delta_lead"] == ""
    assert empty["unique_vs_dup_delta_lead_size"] is None
    assert empty["unique_vs_dup_delta_lead_size_louder_pct"] is None
    assert empty["unique_vs_dup_delta_lead_size_quieter_pct"] is None
    assert empty["tone"] == "flat"
    assert empty["weight_core"] == "row slots"
    assert empty["weight_lean"] == ""
    assert empty["zero_result_reason"] == ""
    assert empty["zero_result_missing"] == ""
    assert empty["zero_result_missing_n"] == 0
    assert empty["zero_result_missing_share_pct"] is None
    assert empty["zero_result_missing_share_severity"] == ""
    assert empty["zero_result_missing_share_warn"] is False
    assert empty["zero_result_present_n"] == 0
    assert empty["zero_result_present_share_pct"] is None
    assert empty["zero_result_present_share_severity"] == ""
    assert empty["zero_result_present_share_warn"] is False
    assert empty["zero_result_missing_vs_present"] == ""
    assert empty["zero_result_missing_vs_present_warn"] is False
    assert empty["zero_result_missing_vs_present_delta_pp"] is None
    assert empty["zero_result_missing_vs_present_delta_severity"] == ""
    assert empty["zero_result_missing_vs_present_lean_vs_delta"] == ""
    assert empty["zero_result_missing_vs_present_lean_vs_delta_warn"] is False
    assert empty["zero_result_missing_vs_present_delta_lead"] == ""
    assert empty["zero_result_missing_vs_present_delta_lead_size"] is None
    assert empty["zero_result_missing_vs_present_delta_lead_size_louder_pct"] is None
    assert empty["zero_result_missing_vs_present_delta_lead_size_quieter_pct"] is None
    assert build_screener_opportunity_counts("bad")["n_total"] == 0
    assert build_screener_opportunity_counts("bad")["n_junk"] == 0
    assert build_screener_opportunity_counts("bad")["weight"] == "row slots"
    assert build_screener_opportunity_counts("bad")["tone"] == "flat"
    assert build_screener_opportunity_counts("bad")["zero_result_reason"] == ""
    assert build_screener_opportunity_counts("bad")["zero_result_missing"] == ""
    assert build_screener_opportunity_counts("bad")["zero_result_missing_n"] == 0
    assert build_screener_opportunity_counts("bad")["zero_result_present_n"] == 0


def test_explain_screener_zero_result_quiet_vs_incomplete():
    """tradermonty #969: answered empty ≠ missing sleeve coverage."""
    assert explain_screener_zero_result(None) == ""
    assert explain_screener_zero_result("bad") == ""  # type: ignore[arg-type]
    assert screener_zero_result_missing_sleeves(None) == ""
    assert screener_zero_result_missing_sleeves("bad") == ""  # type: ignore[arg-type]
    assert screener_zero_result_missing_share("") == (0, None, "", False)
    assert screener_zero_result_missing_share(None) == (0, None, "", False)  # type: ignore[arg-type]
    assert screener_zero_result_present_share(0) == (0, None, "", False)
    assert screener_zero_result_present_share(-1) == (0, None, "", False)
    assert screener_zero_result_present_share("bad") == (0, None, "", False)  # type: ignore[arg-type]
    # Bool refuse — int(True)→1 cannot invent vs 2 present · mid.
    assert screener_zero_result_present_share(True) == (0, None, "", False)  # type: ignore[arg-type]
    assert screener_zero_result_present_share(False) == (0, None, "", False)  # type: ignore[arg-type]
    quiet_ops = {
        "recommendations": [],
        "crypto_leaders": [],
        "stock_breakouts": [],
        "listed_funds": [],
    }
    assert explain_screener_zero_result(quiet_ops) == "quiet"
    assert screener_zero_result_missing_sleeves(quiet_ops) == ""
    assert explain_screener_zero_result({}) == "incomplete"
    assert (
        screener_zero_result_missing_sleeves({})
        == "rec · crypto · brk · funds"
    )
    assert (
        explain_screener_zero_result(
            {
                "recommendations": [],
                "crypto_leaders": [],
                "stock_breakouts": None,
                "listed_funds": [],
            }
        )
        == "incomplete"
    )
    assert (
        screener_zero_result_missing_sleeves(
            {
                "recommendations": [],
                "crypto_leaders": [],
                "stock_breakouts": None,
                "listed_funds": [],
            }
        )
        == "brk"
    )
    assert (
        explain_screener_zero_result({"recommendations": []}) == "incomplete"
    )
    assert (
        screener_zero_result_missing_sleeves({"recommendations": []})
        == "crypto · brk · funds"
    )
    assert (
        explain_screener_zero_result(
            {
                "recommendations": [],
                "crypto_leaders": [],
                "stock_breakouts": [],
            }
        )
        == "incomplete"
    )
    assert (
        screener_zero_result_missing_sleeves(
            {
                "recommendations": [],
                "crypto_leaders": [],
                "stock_breakouts": [],
            }
        )
        == "funds"
    )


def test_screener_zero_result_missing_share_bands():
    """portfolio AI count≠share: absolute missing names ≠ N/4 ownership."""
    assert SCREENER_ZERO_RESULT_SLEEVE_N == 4
    # 1/4 = 25% quiet.
    n, pct, sev, warn = screener_zero_result_missing_share("crypto")
    assert n == 1
    assert pct == 25.0
    assert sev == "quiet"
    assert warn is False
    # 2/4 hot.
    n, pct, sev, warn = screener_zero_result_missing_share("crypto · brk")
    assert n == 2
    assert pct == 50.0
    assert sev == "hot"
    assert warn is True
    # 4/4 hot.
    n, pct, sev, warn = screener_zero_result_missing_share(
        "rec · crypto · brk · funds"
    )
    assert n == 4
    assert pct == 100.0
    assert sev == "hot"
    assert warn is True


def test_screener_zero_result_present_share_bands():
    """Mode A ready peer: missing% alone ≠ determined sleeve remainder."""
    assert SCREENER_ZERO_RESULT_SLEEVE_N == 4
    # Bool refuse — True must not invent a mid present share via int(True).
    assert screener_zero_result_present_share(True) == (0, None, "", False)  # type: ignore[arg-type]
    # 4 missing → 0 present · thin · 0%.
    n, pct, sev, warn = screener_zero_result_present_share(4)
    assert n == 0
    assert pct == 0.0
    assert sev == "thin"
    assert warn is True
    # 3 missing → 1 present · thin · 25%.
    n, pct, sev, warn = screener_zero_result_present_share(3)
    assert n == 1
    assert pct == 25.0
    assert sev == "thin"
    assert warn is True
    # 2 missing → 2 present · mid 50% (no strong/thin).
    n, pct, sev, warn = screener_zero_result_present_share(2)
    assert n == 2
    assert pct == 50.0
    assert sev == ""
    assert warn is False
    # 1 missing → 3 present · strong · 75%.
    n, pct, sev, warn = screener_zero_result_present_share(1)
    assert n == 3
    assert pct == 75.0
    assert sev == "strong"
    assert warn is False
    # Clamp over-total missing to all-missing present.
    n, pct, sev, warn = screener_zero_result_present_share(99)
    assert n == 0
    assert pct == 0.0
    assert sev == "thin"
    assert warn is True


def test_screener_zero_result_missing_vs_present_lean_bands():
    """Mode A missing vs ready lean peer: share labels ≠ severity agreement."""
    # Complementary adverse → align calm.
    bit, warn = screener_zero_result_missing_vs_present_lean("hot", "thin")
    assert bit == "missing vs present align · hot|thin"
    assert warn is False
    bit, warn = screener_zero_result_missing_vs_present_lean("quiet", "strong")
    assert bit == "missing vs present align · quiet|strong"
    assert warn is False
    # Crossed extremes → clash warn.
    bit, warn = screener_zero_result_missing_vs_present_lean("hot", "strong")
    assert bit == "missing vs present clash · missing hot · present strong"
    assert warn is True
    bit, warn = screener_zero_result_missing_vs_present_lean("quiet", "thin")
    assert bit == "missing vs present clash · missing quiet · present thin"
    assert warn is True
    # Sole lean with adverse side → clash warn.
    bit, warn = screener_zero_result_missing_vs_present_lean("hot", "")
    assert bit == "missing vs present clash · missing hot · present ok"
    assert warn is True
    bit, warn = screener_zero_result_missing_vs_present_lean("", "thin")
    assert bit == "missing vs present clash · missing ok · present thin"
    assert warn is True
    # Mid both silent.
    assert screener_zero_result_missing_vs_present_lean("", "") == ("", False)
    assert screener_zero_result_missing_vs_present_lean("ok", "ok") == (
        "",
        False,
    )


def test_screener_unique_vs_dup_lean_bands():
    """Mode A / incomplete lean peer: unique vs dup severity agreement."""
    bit, warn = screener_unique_vs_dup_lean("strong", "quiet")
    assert bit == "align · strong|quiet"
    assert warn is False
    bit, warn = screener_unique_vs_dup_lean("thin", "hot")
    assert bit == "align · thin|hot"
    assert warn is False
    bit, warn = screener_unique_vs_dup_lean("strong", "hot")
    assert bit == "clash · unique strong · dup hot"
    assert warn is True
    bit, warn = screener_unique_vs_dup_lean("thin", "")
    assert bit == "clash · unique thin · dup ok"
    assert warn is True
    bit, warn = screener_unique_vs_dup_lean("", "hot")
    assert bit == "clash · unique ok · dup hot"
    assert warn is True
    bit, warn = screener_unique_vs_dup_lean("strong", "ok")
    assert bit == "clash · unique strong · dup ok"
    assert warn is False
    assert screener_unique_vs_dup_lean("ok", "ok") == ("", False)
    assert screener_unique_vs_dup_lean("", "") == ("", False)


def test_screener_unique_vs_dup_delta_bands():
    """Mode A / incomplete share Δ peer + lean_bit bool refuse."""
    assert SCREENER_UNIQUE_VS_DUP_DELTA_WIDE_PP == 20.0
    assert SCREENER_UNIQUE_VS_DUP_DELTA_THIN_PP == 10.0
    lean = "align · thin|hot"
    # No lean → silent.
    assert screener_unique_vs_dup_delta(75.0, 25.0, lean_bit="") == (
        None,
        "",
        "",
        False,
    )
    # Adverse thin|hot + wide → warn.
    pp, sev, lvd, warn = screener_unique_vs_dup_delta(
        40.0, 60.0, lean_bit=lean
    )
    assert pp == -20.0
    assert sev == "wide"
    assert lvd == "align · wide"
    assert warn is True
    # Favorable strong|quiet + wide stays calm.
    pp, sev, lvd, warn = screener_unique_vs_dup_delta(
        75.0, 25.0, lean_bit="align · strong|quiet"
    )
    assert pp == 50.0
    assert sev == "wide"
    assert lvd == "align · wide"
    assert warn is False
    # Thin |Δ| <10 with lean → thin align calm.
    pp, sev, lvd, warn = screener_unique_vs_dup_delta(
        54.0, 46.0, lean_bit=lean
    )
    assert pp == 8.0
    assert sev == "thin"
    assert lvd == "align · thin"
    assert warn is False
    # Mid |Δ| → lean vs Δ clash warn (helper still returns pp).
    pp, sev, lvd, warn = screener_unique_vs_dup_delta(
        45.0, 55.0, lean_bit=lean
    )
    assert pp == -10.0
    assert sev == ""
    assert lvd == "clash · lean · Δ mid"
    assert warn is True
    # Bool refuse — True→1pp / False→0pp cannot invent Δ.
    assert screener_unique_vs_dup_delta(
        True, 0.0, lean_bit=lean  # type: ignore[arg-type]
    ) == (None, "", "", False)
    # Bool lean refuse — str(True) must not unlock Δ without a real lean.
    assert screener_unique_vs_dup_delta(
        75.0, 25.0, lean_bit=True  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert screener_unique_vs_dup_delta(
        75.0, 25.0, lean_bit=False  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert screener_unique_vs_dup_delta(
        75.0, False, lean_bit=lean  # type: ignore[arg-type]
    ) == (None, "", "", False)


def test_screener_zero_result_missing_vs_present_delta_bands():
    """Mode A share Δ peer: lean labels ≠ missing%−present% spread."""
    assert SCREENER_ZERO_MISSING_VS_PRESENT_DELTA_WIDE_PP == 20.0
    assert SCREENER_ZERO_MISSING_VS_PRESENT_DELTA_THIN_PP == 10.0
    lean = "missing vs present align · hot|thin"
    # No lean → silent.
    assert screener_zero_result_missing_vs_present_delta(
        100.0, 0.0, lean_bit=""
    ) == (None, "", "", False)
    # 100−0 → wide + adverse align warn.
    pp, sev, lvd, warn = screener_zero_result_missing_vs_present_delta(
        100.0, 0.0, lean_bit=lean
    )
    assert pp == 100.0
    assert sev == "wide"
    assert lvd == "align · wide"
    assert warn is True
    # Favorable quiet|strong + wide stays calm.
    pp, sev, lvd, warn = screener_zero_result_missing_vs_present_delta(
        0.0,
        100.0,
        lean_bit="missing vs present align · quiet|strong",
    )
    assert pp == -100.0
    assert sev == "wide"
    assert lvd == "align · wide"
    assert warn is False
    # Thin |Δ| <10 with lean → thin align calm (unless hot|thin — still calm on thin).
    pp, sev, lvd, warn = screener_zero_result_missing_vs_present_delta(
        54.0, 46.0, lean_bit=lean
    )
    assert pp == 8.0
    assert sev == "thin"
    assert lvd == "align · thin"
    assert warn is False
    # Mid |Δ| silent on Δ severity → lean vs Δ clash warn.
    pp, sev, lvd, warn = screener_zero_result_missing_vs_present_delta(
        57.0, 43.0, lean_bit=lean
    )
    assert pp == 14.0
    assert sev == ""
    assert lvd == "clash · lean · Δ mid"
    assert warn is True
    # Bad shares → silent.
    assert screener_zero_result_missing_vs_present_delta(
        None, 0.0, lean_bit=lean
    ) == (None, "", "", False)
    assert screener_zero_result_missing_vs_present_delta(
        "bad", 0.0, lean_bit=lean  # type: ignore[arg-type]
    ) == (None, "", "", False)
    # Bool refuse — True→1pp / False→0pp cannot invent Δ.
    assert screener_zero_result_missing_vs_present_delta(
        True, 0.0, lean_bit=lean  # type: ignore[arg-type]
    ) == (None, "", "", False)
    # Bool lean refuse — str(True) must not unlock Δ without a real lean.
    assert screener_zero_result_missing_vs_present_delta(
        100.0, 0.0, lean_bit=True  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert screener_zero_result_missing_vs_present_delta(
        100.0, 0.0, lean_bit=False  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert screener_zero_result_missing_vs_present_delta(
        100.0, False, lean_bit=lean  # type: ignore[arg-type]
    ) == (None, "", "", False)


def test_screener_zero_result_missing_vs_present_delta_lead_bands():
    """Mode A Δ lead peer: ±pp ≠ which empty-Total sleeve owns the spread."""
    # Align wide + positive → missing.
    assert (
        screener_zero_result_missing_vs_present_delta_lead(
            100.0, "wide", lean_vs_delta="align · wide"
        )
        == "missing"
    )
    # Align thin + negative → present.
    assert (
        screener_zero_result_missing_vs_present_delta_lead(
            -8.0, "thin", lean_vs_delta="align · thin"
        )
        == "present"
    )
    # Mid clash / 0pp / no align → silent.
    assert (
        screener_zero_result_missing_vs_present_delta_lead(
            14.0, "", lean_vs_delta="clash · lean · Δ mid"
        )
        == ""
    )
    assert (
        screener_zero_result_missing_vs_present_delta_lead(
            0.0, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert (
        screener_zero_result_missing_vs_present_delta_lead(
            100.0, "wide", lean_vs_delta=""
        )
        == ""
    )
    assert (
        screener_zero_result_missing_vs_present_delta_lead(
            None, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    # Bool refuse — True→1pp cannot invent Δ lead · missing.
    assert (
        screener_zero_result_missing_vs_present_delta_lead(
            True, "wide", lean_vs_delta="align · wide"  # type: ignore[arg-type]
        )
        == ""
    )


def test_screener_zero_result_missing_vs_present_delta_lead_size_bands():
    """Mode A Δ lead size peer: lead name ≠ louder÷quieter magnitude."""
    size, louder, quieter = screener_zero_result_missing_vs_present_delta_lead_size(
        200.0 / 3, 100.0 / 3, delta_lead="missing"
    )
    assert size == 2.0
    assert louder is not None and quieter is not None
    assert abs(louder - 200.0 / 3) < 0.1
    assert abs(quieter - 100.0 / 3) < 0.1
    # Present owns the spread → same magnitude, quieter is missing%.
    size, louder, quieter = screener_zero_result_missing_vs_present_delta_lead_size(
        25.0, 75.0, delta_lead="present"
    )
    assert size == 3.0
    assert louder == 75.0
    assert quieter == 25.0
    # All-missing quieter 0% / no lead / bool refuse → silent.
    assert screener_zero_result_missing_vs_present_delta_lead_size(
        100.0, 0.0, delta_lead="missing"
    ) == (None, None, None)
    assert screener_zero_result_missing_vs_present_delta_lead_size(
        66.7, 33.3, delta_lead=""
    ) == (None, None, None)
    assert screener_zero_result_missing_vs_present_delta_lead_size(
        True, 33.3, delta_lead="missing"  # type: ignore[arg-type]
    ) == (None, None, None)
    assert screener_zero_result_missing_vs_present_delta_lead_size(
        None, 33.3, delta_lead="missing"
    ) == (None, None, None)


def test_published_empty_speaks_nothing_current():
    """xang1234 #676 + tradermonty #969: empty publish ≠ quiet row slots."""
    c = build_screener_opportunity_counts(
        {
            "recommendations": [],
            "crypto_leaders": [],
            "stock_breakouts": [],
            "listed_funds": [],
        }
    )
    assert c["n_total"] == 0
    assert c["n_junk"] == 0
    assert c["lists_populated"] == 0
    assert c["zero_result_reason"] == "quiet"
    assert c["zero_result_missing"] == ""
    assert c["zero_result_missing_n"] == 0
    assert c["zero_result_present_n"] == 0
    assert c["zero_result_missing_vs_present"] == ""
    assert c["zero_result_missing_vs_present_delta_pp"] is None
    assert c["zero_result_missing_vs_present_delta_lead"] == ""
    assert c["zero_result_missing_vs_present_delta_lead_size"] is None
    assert c["weight"] == "nothing current · 0 · quiet"
    assert c["weight_core"] == "nothing current · 0 · quiet"
    assert c["weight_lean"] == ""
    assert c["tone"] == "warn"
    bare = build_screener_opportunity_counts({})
    assert bare["zero_result_reason"] == "incomplete"
    assert bare["zero_result_missing"] == "rec · crypto · brk · funds"
    assert bare["zero_result_missing_n"] == 4
    assert bare["zero_result_missing_share_severity"] == "hot"
    assert bare["zero_result_missing_share_warn"] is True
    assert bare["zero_result_present_n"] == 0
    assert bare["zero_result_present_share_severity"] == "thin"
    assert bare["zero_result_present_share_warn"] is True
    assert bare["zero_result_missing_vs_present"] == (
        "missing vs present align · hot|thin"
    )
    assert bare["zero_result_missing_vs_present_warn"] is False
    assert bare["zero_result_missing_vs_present_delta_pp"] == 100.0
    assert bare["zero_result_missing_vs_present_delta_severity"] == "wide"
    assert bare["zero_result_missing_vs_present_lean_vs_delta"] == "align · wide"
    assert bare["zero_result_missing_vs_present_lean_vs_delta_warn"] is True
    assert bare["zero_result_missing_vs_present_delta_lead"] == "missing"
    # All-missing quieter 0% → size silent (Mode A parity).
    assert bare["zero_result_missing_vs_present_delta_lead_size"] is None
    assert bare["weight_core"] == (
        "nothing current · 0 · incomplete · missing rec · crypto · brk · funds"
        " · hot · 4/4 · vs 0 present · thin · 0%"
    )
    assert bare["weight_lean"] == (
        "missing vs present align · hot|thin"
        " · Δ wide · +100pp · lean vs Δ align · wide"
        " · Δ lead · missing"
    )
    assert bare["weight"] == (
        f"{bare['weight_core']} · {bare['weight_lean']}"
    )
    # Adverse hot|thin + Δ wide opens on lean vs Δ chip; lead stage capped in.
    assert bare["weight_lean_meta"] == (
        "align · wide · missing · Δ · lean · lead"
    )
    assert bare["tone"] == "warn"
    partial = build_screener_opportunity_counts(
        {
            "recommendations": [],
            "crypto_leaders": "bad",
            "stock_breakouts": [],
            "listed_funds": [],
        }
    )
    assert partial["zero_result_reason"] == "incomplete"
    assert partial["zero_result_missing"] == "crypto"
    assert partial["zero_result_missing_n"] == 1
    assert partial["zero_result_missing_share_severity"] == "quiet"
    assert partial["zero_result_missing_share_warn"] is False
    assert partial["zero_result_present_n"] == 3
    assert partial["zero_result_present_share_severity"] == "strong"
    assert partial["zero_result_present_share_warn"] is False
    assert partial["zero_result_present_share_pct"] == 75.0
    # quiet|strong align; 25−75 = −50pp wide.
    assert partial["zero_result_missing_vs_present"] == (
        "missing vs present align · quiet|strong"
    )
    assert partial["zero_result_missing_vs_present_warn"] is False
    assert partial["zero_result_missing_vs_present_delta_pp"] == -50.0
    assert partial["zero_result_missing_vs_present_delta_severity"] == "wide"
    assert partial["zero_result_missing_vs_present_lean_vs_delta"] == "align · wide"
    assert partial["zero_result_missing_vs_present_delta_lead"] == "present"
    assert partial["zero_result_missing_vs_present_delta_lead_size"] == 3.0
    assert partial["weight_core"] == (
        "nothing current · 0 · incomplete · missing crypto · quiet · 1/4"
        " · vs 3 present · strong · 75%"
    )
    assert partial["weight_lean"] == (
        "missing vs present align · quiet|strong"
        " · Δ wide · -50pp · lean vs Δ align · wide"
        " · Δ lead · present"
        " · Δ lead size · 3×"
        " · Δ lead size sides · present 75% · missing 25%"
    )
    assert partial["weight"] == (
        f"{partial['weight_core']} · {partial['weight_lean']}"
    )
    # Favorable quiet|strong stays calm; cap-4 names stages, overflow +2.
    assert partial["weight_lean_meta"] == (
        "quiet · 6 folds · missing · Δ · lean · lead · +2"
    )
    two = build_screener_opportunity_counts(
        {
            "recommendations": [],
            "crypto_leaders": None,
            "stock_breakouts": "x",
            "listed_funds": [],
        }
    )
    assert two["zero_result_missing"] == "crypto · brk"
    assert two["zero_result_missing_n"] == 2
    assert two["zero_result_missing_share_severity"] == "hot"
    assert two["zero_result_present_n"] == 2
    assert two["zero_result_present_share_severity"] == ""
    assert two["zero_result_present_share_warn"] is False
    assert two["zero_result_present_share_pct"] == 50.0
    # hot missing vs mid present → clash (exactly one lean spoke).
    assert two["zero_result_missing_vs_present"] == (
        "missing vs present clash · missing hot · present ok"
    )
    assert two["zero_result_missing_vs_present_warn"] is True
    # 50−50 = 0pp → Δ thin; 0pp stays silent on Δ lead / size.
    assert two["zero_result_missing_vs_present_delta_pp"] == 0.0
    assert two["zero_result_missing_vs_present_delta_severity"] == "thin"
    assert two["zero_result_missing_vs_present_lean_vs_delta"] == "align · thin"
    assert two["zero_result_missing_vs_present_delta_lead"] == ""
    assert two["zero_result_missing_vs_present_delta_lead_size"] is None
    assert two["weight_core"] == (
        "nothing current · 0 · incomplete · missing crypto · brk · hot · 2/4"
        " · vs 2 present · 50%"
    )
    assert two["weight_lean"] == (
        "missing vs present clash · missing hot · present ok"
        " · Δ thin · 0pp · lean vs Δ align · thin"
    )
    assert two["weight"] == f"{two['weight_core']} · {two['weight_lean']}"
    assert two["weight_lean_meta"] == "clash · missing · Δ · lean"


def test_junk_appends_on_overlap_weight():
    """Junk speak sits on weight_core even when unique/dup already spoke."""
    c = build_screener_opportunity_counts(
        {
            "recommendations": [
                {"symbol": "AAPL"},
                {"symbol": "MSFT"},
                "junk",
            ],
            "crypto_leaders": [{"symbol": "AAPL"}],
            "stock_breakouts": [{"symbol": "MSFT"}, None],
        }
    )
    assert c["n_total"] == 4
    assert c["n_unique"] == 2
    assert c["n_dup"] == 2
    assert c["n_junk"] == 2
    assert c["n_junk_rec"] == 1
    assert c["n_junk_crypto"] == 0
    assert c["n_junk_brk"] == 1
    assert c["junk_lists"] == "rec · brk"
    # rec=1 · brk=1 → tie; lead silent → tied
    assert c["junk_list_lead"] == ""
    assert c["junk_list_lead_share"] is None
    assert c["junk_list_sample_gap"] == "tied"
    # 4 object + 2 junk = 6 slots → 33.3% mid (ok) · vs 4 ok · 66.7% mid — no lean
    assert c["junk_share_pct"] == 33.3
    assert c["junk_share_severity"] == "ok"
    assert c["ok_share_pct"] == 66.7
    assert c["ok_share_severity"] == "ok"
    assert c["junk_vs_ok"] == ""
    assert c["junk_vs_ok_warn"] is False
    # mid junk/ok both ok → no lean → no Δ
    assert c["junk_vs_ok_delta_pp"] is None
    assert c["junk_vs_ok_delta_severity"] == ""
    assert c["junk_vs_ok_lean_vs_delta"] == ""
    assert c["overlap"] is True
    assert c["weight_core"].endswith(
        " · 2 junk · 33.3% · in rec · brk · tied · vs 4 ok · 66.7%"
    )
    # junk sits on weight_core; unique/dup lean cascade stays after core
    assert (
        " · 2 junk · 33.3% · in rec · brk · tied · vs 4 ok · 66.7% · unique vs dup"
        in c["weight"]
    )
    assert "junk vs ok" not in c["weight_lean"]
    assert c["tone"] == "warn"


def test_scalar_list_lengths():
    c = build_screener_opportunity_counts(
        {
            "recommendations": [{"symbol": "AAPL"}, {"symbol": "MSFT"}],
            "crypto_leaders": [{"symbol": "BTC-USD"}],
            "stock_breakouts": [],
        }
    )
    assert c["n_rec"] == 2
    assert c["n_crypto"] == 1
    assert c["n_brk"] == 0
    assert c["n_funds"] == 0
    assert c["n_total"] == 3
    assert c["n_unique"] == 3
    assert c["n_dup"] == 0
    assert c["lists_populated"] == 2
    assert c["overlap"] is False
    assert c["unique_share_pct"] is None
    assert c["dup_share_pct"] is None
    assert c["dup_share_severity"] == ""
    assert c["unique_vs_dup"] == ""
    assert c["weight"] == "row slots"
    assert c["weight_core"] == "row slots"
    assert c["weight_lean"] == ""
    assert c["tone"] == "flat"


def test_listed_funds_count_in_total_missing_sleeve_incomplete():
    """Fund sleeve is a Total list; missing listed_funds ≠ quiet empty funds."""
    c = build_screener_opportunity_counts(
        {
            "recommendations": [{"symbol": "AAPL"}],
            "crypto_leaders": [{"symbol": "BTC-USD"}],
            "stock_breakouts": [],
            "listed_funds": [{"symbol": "VWCE.DE"}, {"symbol": "GLD"}],
        }
    )
    assert c["n_funds"] == 2
    assert c["n_total"] == 4
    assert c["lists_populated"] == 3
    empty_funds = build_screener_opportunity_counts(
        {
            "recommendations": [],
            "crypto_leaders": [],
            "stock_breakouts": [],
        }
    )
    assert empty_funds["zero_result_reason"] == "incomplete"
    assert empty_funds["zero_result_missing"] == "funds"
    assert empty_funds["n_funds"] == 0


def test_overlap_speaks_unique_share_ok():
    c = build_screener_opportunity_counts(
        {
            "recommendations": [{"symbol": "NVDA"}, {"symbol": "AAPL"}],
            "crypto_leaders": [{"symbol": "BTC-USD"}],
            "stock_breakouts": [{"symbol": "NVDA"}],
        }
    )
    assert c["n_total"] == 4
    assert c["n_unique"] == 3
    assert c["n_dup"] == 1
    assert c["overlap"] is True
    assert c["unique_share_pct"] == 75.0
    assert c["dup_share_pct"] == 25.0
    assert c["unique_share_severity"] == "strong"
    assert c["dup_share_severity"] == "quiet"
    assert c["unique_vs_dup"] == "align · strong|quiet"
    assert c["unique_vs_dup_warn"] is False
    assert c["unique_vs_dup_delta_pp"] == 50.0
    assert c["unique_vs_dup_delta_severity"] == "wide"
    assert c["unique_vs_dup_lean_vs_delta"] == "align · wide"
    assert c["unique_vs_dup_lean_vs_delta_warn"] is False
    assert c["weight_lean_meta"] == "quiet · 6 folds · unique · Δ · lean · lead · +2"
    assert c["unique_vs_dup_delta_lead"] == "unique"
    assert c["unique_vs_dup_delta_lead_size"] == 3.0
    assert c["unique_vs_dup_delta_lead_size_louder_pct"] == 75.0
    assert c["unique_vs_dup_delta_lead_size_quieter_pct"] == 25.0
    assert c["weight_core"] == "3 unique · strong · 75% · 1 dup · quiet · 25%"
    assert (
        c["weight_lean"]
        == "unique vs dup align · strong|quiet · Δ wide · +50pp · lean vs Δ align · wide · Δ lead · unique · Δ lead size · 3× · Δ lead size sides · unique 75% · dup 25%"
    )
    assert (
        c["weight"]
        == "3 unique · strong · 75% · 1 dup · quiet · 25% · unique vs dup align · strong|quiet · Δ wide · +50pp · lean vs Δ align · wide · Δ lead · unique · Δ lead size · 3× · Δ lead size sides · unique 75% · dup 25%"
    )
    assert c["tone"] == "flat"
    assert c["lists_populated"] == 3


def test_overlap_unique_share_thin_warns():
    # 2 unique across 5 slots → 40% thin · 60% dup hot → align
    c = build_screener_opportunity_counts(
        {
            "recommendations": [{"symbol": "AAPL"}, {"symbol": "AAPL"}],
            "crypto_leaders": [{"symbol": "AAPL"}],
            "stock_breakouts": [{"symbol": "MSFT"}, {"symbol": "AAPL"}],
        }
    )
    assert c["n_total"] == 5
    assert c["n_unique"] == 2
    assert c["n_dup"] == 3
    assert c["unique_share_pct"] == 40.0
    assert c["dup_share_pct"] == 60.0
    assert c["unique_share_severity"] == "thin"
    assert c["dup_share_severity"] == "hot"
    assert c["unique_vs_dup"] == "align · thin|hot"
    assert c["unique_vs_dup_warn"] is False
    assert c["unique_vs_dup_delta_pp"] == -20.0
    assert c["unique_vs_dup_delta_severity"] == "wide"
    assert c["unique_vs_dup_lean_vs_delta"] == "align · wide"
    assert c["unique_vs_dup_lean_vs_delta_warn"] is True
    assert c["weight_lean_meta"] == "align · wide · unique · Δ · lean · lead · +2"
    assert c["unique_vs_dup_delta_lead"] == "dup"
    assert c["unique_vs_dup_delta_lead_size"] == 1.5
    assert c["unique_vs_dup_delta_lead_size_louder_pct"] == 60.0
    assert c["unique_vs_dup_delta_lead_size_quieter_pct"] == 40.0
    assert c["weight_core"] == "2 unique · thin · 40% · 3 dup · hot · 60%"
    assert (
        c["weight_lean"]
        == "unique vs dup align · thin|hot · Δ wide · -20pp · lean vs Δ align · wide · Δ lead · dup · Δ lead size · 1.5× · Δ lead size sides · dup 60% · unique 40%"
    )
    assert (
        c["weight"]
        == "2 unique · thin · 40% · 3 dup · hot · 60% · unique vs dup align · thin|hot · Δ wide · -20pp · lean vs Δ align · wide · Δ lead · dup · Δ lead size · 1.5× · Δ lead size sides · dup 60% · unique 40%"
    )
    assert c["tone"] == "warn"


def test_overlap_unique_share_mid_ok():
    # 3 unique / 5 slots → 60% mid (ok) · 40% dup mid (ok) → both mid silent
    c = build_screener_opportunity_counts(
        {
            "recommendations": [{"symbol": "A"}, {"symbol": "B"}, {"symbol": "C"}],
            "crypto_leaders": [{"symbol": "A"}],
            "stock_breakouts": [{"symbol": "B"}],
        }
    )
    assert c["n_total"] == 5
    assert c["n_unique"] == 3
    assert c["n_dup"] == 2
    assert c["unique_share_pct"] == 60.0
    assert c["dup_share_pct"] == 40.0
    assert c["unique_share_severity"] == "ok"
    assert c["dup_share_severity"] == "ok"
    assert c["unique_vs_dup"] == ""
    assert c["unique_vs_dup_warn"] is False
    assert c["unique_vs_dup_delta_pp"] is None
    assert c["unique_vs_dup_delta_severity"] == ""
    assert c["unique_vs_dup_lean_vs_delta"] == ""
    assert c["unique_vs_dup_lean_vs_delta_warn"] is False
    assert c["unique_vs_dup_delta_lead"] == ""
    assert c["unique_vs_dup_delta_lead_size"] is None
    assert c["unique_vs_dup_delta_lead_size_louder_pct"] is None
    assert c["unique_vs_dup_delta_lead_size_quieter_pct"] is None
    assert c["weight_core"] == "3 unique · 60% · 2 dup · 40%"
    assert c["weight_lean"] == ""
    assert c["weight"] == "3 unique · 60% · 2 dup · 40%"
    assert c["tone"] == "flat"


def test_overlap_unique_vs_dup_clash_at_half():
    # 2 unique / 4 slots → 50% unique ok · 50% dup hot → exactly one lean
    # Δ 0pp is thin (<10) so lean clash speaks; Δ thin · 0pp also speaks
    # zero Δ → no Δ lead (even)
    c = build_screener_opportunity_counts(
        {
            "recommendations": [{"symbol": "AAPL"}, {"symbol": "MSFT"}],
            "crypto_leaders": [{"symbol": "AAPL"}],
            "stock_breakouts": [{"symbol": "MSFT"}],
        }
    )
    assert c["n_total"] == 4
    assert c["n_unique"] == 2
    assert c["n_dup"] == 2
    assert c["unique_share_pct"] == 50.0
    assert c["dup_share_pct"] == 50.0
    assert c["unique_share_severity"] == "ok"
    assert c["dup_share_severity"] == "hot"
    assert c["unique_vs_dup"] == "clash · unique ok · dup hot"
    assert c["unique_vs_dup_warn"] is True
    assert c["unique_vs_dup_delta_pp"] == 0.0
    assert c["unique_vs_dup_delta_severity"] == "thin"
    assert c["unique_vs_dup_lean_vs_delta"] == "align · thin"
    assert c["unique_vs_dup_lean_vs_delta_warn"] is False
    assert c["unique_vs_dup_delta_lead"] == ""
    assert c["unique_vs_dup_delta_lead_size"] is None
    assert c["unique_vs_dup_delta_lead_size_louder_pct"] is None
    assert c["unique_vs_dup_delta_lead_size_quieter_pct"] is None
    assert c["weight_core"] == "2 unique · 50% · 2 dup · hot · 50%"
    assert (
        c["weight_lean"]
        == "unique vs dup clash · unique ok · dup hot · Δ thin · 0pp · lean vs Δ align · thin"
    )
    assert (
        c["weight"]
        == "2 unique · 50% · 2 dup · hot · 50% · unique vs dup clash · unique ok · dup hot · Δ thin · 0pp · lean vs Δ align · thin"
    )
    assert c["tone"] == "warn"


def test_string_symbols_and_bad_list_type():
    """Bare strings are junk slots — only Mapping rows count (xang1234 #498)."""
    c = build_screener_opportunity_counts(
        {
            "recommendations": ["aapl", "msft"],
            "crypto_leaders": "not-a-list",
            "stock_breakouts": [{"symbol": "AAPL"}],
        }
    )
    assert c["n_rec"] == 0
    assert c["n_crypto"] == 0
    assert c["n_brk"] == 1
    assert c["n_total"] == 1
    assert c["n_unique"] == 1
    assert c["n_dup"] == 0
    assert c["n_junk"] == 2  # two string slots; wrong-container crypto = 0
    assert c["n_junk_rec"] == 2
    assert c["n_junk_crypto"] == 0
    assert c["n_junk_brk"] == 0
    assert c["junk_lists"] == "rec"
    # sole-list → lead silent; sample gap speaks n=1 (pointer alone ≠ thin sample)
    assert c["junk_list_lead"] == ""
    assert c["junk_list_lead_share"] is None
    assert c["junk_list_sample_gap"] == "n=1"
    # 1 object + 2 junk = 3 slots → 66.7% hot · vs 1 ok · thin · 33.3%
    assert c["junk_share_pct"] == 66.7
    assert c["junk_share_severity"] == "hot"
    assert c["ok_share_pct"] == 33.3
    assert c["ok_share_severity"] == "thin"
    assert c["junk_vs_ok"] == "align · hot|thin"
    # junk 66.7 − ok 33.3 = +33.4pp wide
    assert c["junk_vs_ok_delta_pp"] == 33.4
    assert c["junk_vs_ok_delta_severity"] == "wide"
    assert c["junk_vs_ok_lean_vs_delta"] == "align · wide"
    assert c["junk_vs_ok_lean_vs_delta_warn"] is True
    assert c["junk_vs_ok_delta_lead"] == "junk"
    # 66.7÷33.3 ≈ 2×
    assert c["junk_vs_ok_delta_lead_size"] == 2.0
    assert c["junk_vs_ok_delta_lead_size_louder_pct"] == 66.7
    assert c["junk_vs_ok_delta_lead_size_quieter_pct"] == 33.3
    assert c["weight_lean_meta"] == "align · wide · junk · Δ · lean · lead · +2"
    assert c["overlap"] is False
    assert c["unique_share_pct"] is None
    assert c["dup_share_pct"] is None
    assert (
        c["weight_core"]
        == "row slots · 2 junk · hot · 66.7% · in rec · n=1 · vs 1 ok · thin · 33.3%"
    )
    assert (
        c["weight_lean"]
        == "junk vs ok align · hot|thin · Δ wide · +33.4pp · lean vs Δ align · wide · Δ lead · junk · Δ lead size · 2× · Δ lead size sides · junk 66.7% · ok 33.3%"
    )
    assert (
        c["weight"]
        == "row slots · 2 junk · hot · 66.7% · in rec · n=1 · vs 1 ok · thin · 33.3% · junk vs ok align · hot|thin · Δ wide · +33.4pp · lean vs Δ align · wide · Δ lead · junk · Δ lead size · 2× · Δ lead size sides · junk 66.7% · ok 33.3%"
    )
    assert c["tone"] == "warn"


def test_junk_share_quiet_band():
    """Quiet ≤25%: absolute junk ≠ sparse damage share."""
    recs = [{"symbol": f"S{i}"} for i in range(7)] + ["junk"]
    c = build_screener_opportunity_counts(
        {
            "recommendations": recs,
            "crypto_leaders": [],
            "stock_breakouts": [],
        }
    )
    assert c["n_total"] == 7
    assert c["n_junk"] == 1
    assert c["junk_lists"] == "rec"
    # 7 + 1 = 8 slots → 12.5% quiet · vs 7 ok · strong · 87.5%
    assert c["junk_share_pct"] == 12.5
    assert c["junk_share_severity"] == "quiet"
    assert c["ok_share_pct"] == 87.5
    assert c["ok_share_severity"] == "strong"
    assert c["junk_vs_ok"] == "align · quiet|strong"
    assert c["junk_vs_ok_warn"] is False
    # junk 12.5 − ok 87.5 = −75pp wide
    assert c["junk_vs_ok_delta_pp"] == -75.0
    assert c["junk_vs_ok_delta_severity"] == "wide"
    assert c["junk_vs_ok_lean_vs_delta"] == "align · wide"
    assert c["junk_vs_ok_lean_vs_delta_warn"] is False
    assert c["junk_vs_ok_delta_lead"] == "ok"
    # 87.5÷12.5 = 7×
    assert c["junk_vs_ok_delta_lead_size"] == 7.0
    assert c["junk_vs_ok_delta_lead_size_louder_pct"] == 87.5
    assert c["junk_vs_ok_delta_lead_size_quieter_pct"] == 12.5
    assert c["weight_lean_meta"] == "junk · junk · Δ · lean · lead · +2"
    assert c["junk_list_sample_gap"] == "n=1"
    assert (
        c["weight_core"]
        == "row slots · 1 junk · quiet · 12.5% · in rec · n=1 · vs 7 ok · strong · 87.5%"
    )
    assert (
        c["weight_lean"]
        == "junk vs ok align · quiet|strong · Δ wide · -75pp · lean vs Δ align · wide · Δ lead · ok · Δ lead size · 7× · Δ lead size sides · ok 87.5% · junk 12.5%"
    )
    assert (
        c["weight"]
        == "row slots · 1 junk · quiet · 12.5% · in rec · n=1 · vs 7 ok · strong · 87.5% · junk vs ok align · quiet|strong · Δ wide · -75pp · lean vs Δ align · wide · Δ lead · ok · Δ lead size · 7× · Δ lead size sides · ok 87.5% · junk 12.5%"
    )
    assert c["tone"] == "warn"


def test_junk_all_slots_speaks_zero_ok():
    """All-junk lists: junk% alone hid empty Total — speak vs 0 ok."""
    c = build_screener_opportunity_counts(
        {
            "recommendations": ["a", "b"],
            "crypto_leaders": [None],
            "stock_breakouts": [],
        }
    )
    assert c["n_total"] == 0
    assert c["n_junk"] == 3
    assert c["n_junk_rec"] == 2
    assert c["n_junk_crypto"] == 1
    assert c["n_junk_brk"] == 0
    assert c["junk_lists"] == "rec · crypto"
    # rec=2 · crypto=1 → lead rec · 2 · 66.7% · ahead thin · +1 · vs crypto · 1 · 33.3%
    assert c["junk_list_lead"] == "lead rec · 2 · 66.7%"
    assert c["junk_list_lead_name"] == "rec"
    assert c["junk_list_lead_share"] == 66.7
    assert c["junk_list_lead_margin"] == "ahead thin · +1"
    assert c["junk_list_lead_margin_gap"] == 1
    assert c["junk_list_lead_sides"] == "vs crypto · 1 · 33.3%"
    assert c["junk_list_lead_sides_name"] == "crypto"
    assert c["junk_list_lead_sides_n"] == 1
    assert c["junk_list_lead_sides_share"] == 33.3
    assert c["junk_list_sample_gap"] == ""
    assert c["junk_share_pct"] == 100.0
    assert c["junk_share_severity"] == "hot"
    assert c["ok_share_pct"] == 0.0
    assert c["ok_share_severity"] == "thin"
    # lead 67% fat ↔ junk hot → lead/share align; junk/ok align → lead/lean both align
    assert c["junk_list_lead_vs_share"] == "align · fat · hot"
    assert c["junk_list_lead_vs_share_warn"] is False
    assert c["junk_vs_ok"] == "align · hot|thin"
    # junk 100 − ok 0 = +100pp wide
    assert c["junk_vs_ok_delta_pp"] == 100.0
    assert c["junk_vs_ok_delta_severity"] == "wide"
    assert c["junk_vs_ok_lean_vs_delta"] == "align · wide"
    assert c["junk_vs_ok_lean_vs_delta_warn"] is True
    assert c["junk_vs_ok_delta_lead"] == "junk"
    # all-junk quieter=0 → size silent (no ÷0)
    assert c["junk_vs_ok_delta_lead_size"] is None
    assert c["junk_vs_ok_delta_lead_size_louder_pct"] is None
    assert c["junk_vs_ok_delta_lead_size_quieter_pct"] is None
    assert c["weight_lean_meta"] == (
        "align · wide · lead/share · junk · Δ · lean · +2"
    )
    assert c["junk_list_lead_vs_lean"] == "align · both align"
    assert c["junk_list_lead_vs_lean_warn"] is False
    assert (
        c["weight_core"]
        == "row slots · 3 junk · hot · 100% · in rec · crypto · lead rec · 2 · 66.7% · ahead thin · +1 · vs crypto · 1 · 33.3% · vs 0 ok · thin · 0%"
    )
    assert (
        c["weight_lean"]
        == "lead/share align · fat · hot · junk vs ok align · hot|thin · Δ wide · +100pp · lean vs Δ align · wide · Δ lead · junk · lead/lean align · both align"
    )
    assert (
        c["weight"]
        == "row slots · 3 junk · hot · 100% · in rec · crypto · lead rec · 2 · 66.7% · ahead thin · +1 · vs crypto · 1 · 33.3% · vs 0 ok · thin · 0% · lead/share align · fat · hot · junk vs ok align · hot|thin · Δ wide · +100pp · lean vs Δ align · wide · Δ lead · junk · lead/lean align · both align"
    )
    assert c["tone"] == "warn"


def test_junk_list_lead_strict():
    """≥2 damaged lists + strict max → lead; pointer ≠ ownership."""
    c = build_screener_opportunity_counts(
        {
            "recommendations": ["a", "b", "c"],
            "crypto_leaders": [None],
            "stock_breakouts": ["x"],
        }
    )
    assert c["n_junk"] == 5
    assert c["n_junk_rec"] == 3
    assert c["n_junk_crypto"] == 1
    assert c["n_junk_brk"] == 1
    assert c["junk_lists"] == "rec · crypto · brk"
    assert c["junk_list_lead"] == "lead rec · 3 · 60%"
    assert c["junk_list_lead_name"] == "rec"
    assert c["junk_list_lead_share"] == 60
    # ahead wide · +2; crypto=brk=1 → tied runners → sides silent
    assert c["junk_list_lead_margin"] == "ahead wide · +2"
    assert c["junk_list_lead_margin_gap"] == 2
    assert c["junk_list_lead_sides"] == ""
    assert c["junk_list_lead_sides_name"] == ""
    assert c["junk_list_lead_sides_n"] is None
    assert c["junk_list_lead_sides_share"] is None
    assert c["junk_list_sample_gap"] == ""
    assert "lead rec · 3 · 60%" in c["weight_core"]
    assert "ahead wide · +2" in c["weight_core"]
    assert "vs crypto" not in c["weight_core"]
    assert "tied" not in c["weight_core"]
    assert c["tone"] == "warn"


def test_junk_list_sample_gap_tied():
    """≥2 damaged lists with no strict lead → tied (silent tie hid ownership)."""
    c = build_screener_opportunity_counts(
        {
            "recommendations": ["a"],
            "crypto_leaders": [None],
            "stock_breakouts": [],
        }
    )
    assert c["n_junk"] == 2
    assert c["n_junk_rec"] == 1
    assert c["n_junk_crypto"] == 1
    assert c["junk_lists"] == "rec · crypto"
    assert c["junk_list_lead"] == ""
    assert c["junk_list_lead_margin"] == ""
    assert c["junk_list_lead_sides"] == ""
    assert c["junk_list_sample_gap"] == "tied"
    assert " · tied · " in c["weight_core"]
    assert c["tone"] == "warn"


def test_junk_list_sample_gap_n1():
    """Sole damaged sleeve → n=1 (in rec alone ≠ a thin multi-list sample)."""
    c = build_screener_opportunity_counts(
        {
            "recommendations": ["a", "b"],
            "crypto_leaders": [],
            "stock_breakouts": [],
        }
    )
    assert c["n_junk"] == 2
    assert c["junk_lists"] == "rec"
    assert c["junk_list_lead"] == ""
    assert c["junk_list_sample_gap"] == "n=1"
    assert " · n=1 · " in c["weight_core"]
    assert c["tone"] == "warn"


def test_junk_list_lead_margin_sides():
    """Lead % alone ≠ ahead / #2 — soft-allow gap symbol margin/sides parity."""
    c = build_screener_opportunity_counts(
        {
            "recommendations": ["a", "b", "c", "d"],
            "crypto_leaders": [None],
            "stock_breakouts": [],
        }
    )
    assert c["n_junk_rec"] == 4
    assert c["n_junk_crypto"] == 1
    assert c["junk_list_lead"] == "lead rec · 4 · 80%"
    assert c["junk_list_lead_margin"] == "ahead wide · +3"
    assert c["junk_list_lead_margin_gap"] == 3
    assert c["junk_list_lead_sides"] == "vs crypto · 1 · 20%"
    assert c["junk_list_lead_sides_name"] == "crypto"
    assert c["junk_list_lead_sides_n"] == 1
    assert c["junk_list_lead_sides_share"] == 20
    assert c["junk_list_lead_vs_share"] == "align · fat · hot"
    assert c["junk_list_lead_vs_lean"] == "align · both align"
    assert "ahead wide · +3" in c["weight_core"]
    assert "vs crypto · 1 · 20%" in c["weight_core"]
    assert "lead/share align · fat · hot" in c["weight_lean"]
    assert "lead/lean align · both align" in c["weight_lean"]
    assert c["tone"] == "warn"


def test_junk_list_lead_vs_share_clash_fat_quiet():
    """Lead fat + quiet junk share → clash (sleeve conc ≠ book heat)."""
    c = build_screener_opportunity_counts(
        {
            "recommendations": ["a", "b", "c"],
            "crypto_leaders": [None],
            "stock_breakouts": [{"symbol": f"OK{i}"} for i in range(20)],
        }
    )
    assert c["n_junk"] == 4
    assert c["n_total"] == 20
    assert c["junk_list_lead"] == "lead rec · 3 · 75%"
    assert c["junk_list_lead_share"] == 75
    assert c["junk_share_severity"] == "quiet"
    assert c["junk_list_lead_vs_share"] == "clash · fat · quiet"
    assert c["junk_list_lead_vs_share_warn"] is True
    assert "lead/share clash · fat · quiet" in c["weight_lean"]
    # lead/share clash + junk/ok align → lead/lean clash (not transitive)
    assert c["junk_vs_ok"].startswith("align ·")
    assert c["junk_list_lead_vs_lean"] == "clash · lead clash · lean align"
    assert c["junk_list_lead_vs_lean_warn"] is True
    assert "lead/lean clash · lead clash · lean align" in c["weight_lean"]
    assert c["tone"] == "warn"


def test_junk_list_lead_vs_share_align_thin_quiet():
    """Lead thin + quiet junk share → align (diffuse damage, cool book)."""
    c = build_screener_opportunity_counts(
        {
            "recommendations": ["a", "b", "c"],
            "crypto_leaders": [None, None],
            "stock_breakouts": [None, None]
            + [{"symbol": f"OK{i}"} for i in range(40)],
        }
    )
    assert c["n_junk"] == 7
    assert c["n_total"] == 40
    assert c["junk_list_lead"] == "lead rec · 3 · 42.9%"
    assert c["junk_list_lead_share"] == 42.9
    assert c["junk_share_severity"] == "quiet"
    assert c["junk_list_lead_vs_share"] == "align · thin · quiet"
    assert c["junk_list_lead_vs_share_warn"] is False
    assert "lead/share align · thin · quiet" in c["weight_lean"]
    assert c["junk_vs_ok"].startswith("align ·")
    assert c["junk_list_lead_vs_lean"] == "align · both align"
    assert c["junk_list_lead_vs_lean_warn"] is False
    assert "lead/lean align · both align" in c["weight_lean"]


def test_junk_list_lead_vs_share_silent_without_lead():
    """Tied / n=1 → no lead/share (lead alone gates the relationship)."""
    tied = build_screener_opportunity_counts(
        {
            "recommendations": ["a"],
            "crypto_leaders": [None],
            "stock_breakouts": [],
        }
    )
    assert tied["junk_list_sample_gap"] == "tied"
    assert tied["junk_list_lead_vs_share"] == ""
    assert tied["junk_list_lead_vs_lean"] == ""
    sole = build_screener_opportunity_counts(
        {
            "recommendations": ["a", "b"],
            "crypto_leaders": [],
            "stock_breakouts": [],
        }
    )
    assert sole["junk_list_sample_gap"] == "n=1"
    assert sole["junk_list_lead_vs_share"] == ""
    assert sole["junk_list_lead_vs_lean"] == ""


def test_junk_list_lead_vs_lean_both_clash():
    """Dual-clash agreement warns (silent confirm hid adverse both-clash)."""
    # junk=7 · ok=7 · slots=14 → 50% hot · ok 50% mid → junk_vs_ok clash
    # lead rec 43% thin + hot → lead/share clash → both clash
    c = build_screener_opportunity_counts(
        {
            "recommendations": ["a", "b", "c"],
            "crypto_leaders": [None, None],
            "stock_breakouts": [None, None]
            + [{"symbol": f"OK{i}"} for i in range(7)],
        }
    )
    assert c["n_junk"] == 7
    assert c["n_total"] == 7
    assert c["junk_share_severity"] == "hot"
    assert c["ok_share_severity"] == "ok"
    assert c["junk_list_lead_share"] == 42.9
    assert c["junk_list_lead_vs_share"] == "clash · thin · hot"
    assert c["junk_vs_ok"] == "clash · junk hot · ok ok"
    assert c["junk_list_lead_vs_lean"] == "align · both clash"
    assert c["junk_list_lead_vs_lean_warn"] is True
    assert "lead/lean align · both clash" in c["weight_lean"]


def test_junk_vs_ok_clash_at_half():
    """50/50: junk hot + ok mid → exactly one lean (unique/dup half clash)."""
    c = build_screener_opportunity_counts(
        {
            "recommendations": [{"symbol": "AAPL"}, "junk"],
            "crypto_leaders": [],
            "stock_breakouts": [],
        }
    )
    assert c["n_total"] == 1
    assert c["n_junk"] == 1
    assert c["junk_lists"] == "rec"
    assert c["junk_share_pct"] == 50.0
    assert c["junk_share_severity"] == "hot"
    assert c["ok_share_pct"] == 50.0
    assert c["ok_share_severity"] == "ok"
    assert c["junk_vs_ok"] == "clash · junk hot · ok ok"
    assert c["junk_vs_ok_warn"] is True
    # 50−50 = 0pp thin (near-even ownership still speaks Δ thin)
    assert c["junk_vs_ok_delta_pp"] == 0.0
    assert c["junk_vs_ok_delta_severity"] == "thin"
    assert c["junk_vs_ok_lean_vs_delta"] == "align · thin"
    assert c["junk_vs_ok_lean_vs_delta_warn"] is False
    # 0pp thin → no Δ lead (sign ≠ ownership; unique/dup 0pp parity)
    assert c["junk_vs_ok_delta_lead"] == ""
    assert c["weight_lean_meta"] == "clash · junk · Δ · lean"
    assert c["junk_list_sample_gap"] == "n=1"
    assert (
        c["weight_core"]
        == "row slots · 1 junk · hot · 50% · in rec · n=1 · vs 1 ok · 50%"
    )
    assert (
        c["weight_lean"]
        == "junk vs ok clash · junk hot · ok ok · Δ thin · 0pp · lean vs Δ align · thin"
    )
    assert (
        c["weight"]
        == "row slots · 1 junk · hot · 50% · in rec · n=1 · vs 1 ok · 50% · junk vs ok clash · junk hot · ok ok · Δ thin · 0pp · lean vs Δ align · thin"
    )
    assert c["tone"] == "warn"


def test_junk_vs_ok_delta_mid_silent():
    """Lean spoke + |junk%−ok%| mid → lean vs Δ clash; Δ bit itself silent."""
    # 4 junk + 3 ok = 7 slots → 57.1% hot · 42.9% thin · Δ +14.2 mid
    c = build_screener_opportunity_counts(
        {
            "recommendations": ["a", "b", "c", "d"],
            "crypto_leaders": [],
            "stock_breakouts": [
                {"symbol": "OK1"},
                {"symbol": "OK2"},
                {"symbol": "OK3"},
            ],
        }
    )
    assert c["n_junk"] == 4
    assert c["n_total"] == 3
    assert c["junk_share_pct"] == 57.1
    assert c["ok_share_pct"] == 42.9
    assert c["junk_vs_ok"] == "align · hot|thin"
    assert c["junk_vs_ok_delta_pp"] is None
    assert c["junk_vs_ok_delta_severity"] == ""
    assert c["junk_vs_ok_lean_vs_delta"] == "clash · lean · Δ mid"
    assert c["junk_vs_ok_lean_vs_delta_warn"] is True
    assert c["junk_vs_ok_delta_lead"] == ""
    assert c["weight_lean_meta"] == "clash · junk · lean · Δ"
    assert "Δ wide" not in c["weight_lean"]
    assert "Δ thin" not in c["weight_lean"]
    assert "Δ lead ·" not in c["weight_lean"]
    assert "lean vs Δ clash · lean · Δ mid" in c["weight_lean"]


def test_overlap_unique_vs_dup_delta_mid_silent():
    # 11 unique / 20 slots → 55% ok · 45% ok → no lean; no Δ
    # Force lean via 12/20 = 60% ok unique · 40% ok dup — still no lean words
    # Use 14 unique / 20 = 70% ok · 30% ok — still mid unique (ok) + mid-ish dup
    # Need lean spoken + mid Δ: 11 slots with lean? Use clash path with |Δ| mid.
    # 3 unique / 5.5? Use integers: 7 unique / 13 ≈ 53.8% unique ok · 46.2% dup ok → no lean.
    # Lean + mid Δ: unique thin needs <50%, so Δ = unique−dup = 2u−100.
    # For |Δ| in [10, 20): e.g. unique 45% → Δ = −10 → mid (|Δ|=10 not <10, not ≥20).
    # 9 unique / 20 = 45% thin · 55% hot → align · |Δ|=10 → mid silent.
    c = build_screener_opportunity_counts(
        {
            "recommendations": [{"symbol": f"S{i}"} for i in range(9)],
            "crypto_leaders": [{"symbol": "S0"}, {"symbol": "S1"}],
            "stock_breakouts": [
                {"symbol": "S2"},
                {"symbol": "S3"},
                {"symbol": "S4"},
                {"symbol": "S5"},
                {"symbol": "S6"},
                {"symbol": "S7"},
                {"symbol": "S8"},
                {"symbol": "S0"},
                {"symbol": "S1"},
            ],
        }
    )
    assert c["n_total"] == 20
    assert c["n_unique"] == 9
    assert c["n_dup"] == 11
    assert c["unique_share_pct"] == 45.0
    assert c["dup_share_pct"] == 55.0
    assert c["unique_vs_dup"] == "align · thin|hot"
    assert c["unique_vs_dup_delta_pp"] is None
    assert c["unique_vs_dup_delta_severity"] == ""
    assert c["unique_vs_dup_lean_vs_delta"] == "clash · lean · Δ mid"
    assert c["unique_vs_dup_lean_vs_delta_warn"] is True
    assert c["unique_vs_dup_delta_lead"] == ""
    assert c["unique_vs_dup_delta_lead_size"] is None
    assert c["unique_vs_dup_delta_lead_size_louder_pct"] is None
    assert c["unique_vs_dup_delta_lead_size_quieter_pct"] is None
    assert c["weight_core"] == (
        "9 unique · thin · 45% · 11 dup · hot · 55%"
    )
    assert (
        c["weight_lean"]
        == "unique vs dup align · thin|hot · lean vs Δ clash · lean · Δ mid"
    )
    assert (
        c["weight"]
        == "9 unique · thin · 45% · 11 dup · hot · 55% · unique vs dup align · thin|hot · lean vs Δ clash · lean · Δ mid"
    )
    assert c["tone"] == "warn"
    assert c["lean_moods"] == ""
    assert c["lean_moods_warn"] is False
    assert c["delta_moods"] == ""
    assert c["delta_moods_warn"] is False
    assert c["lean_vs_delta_moods"] == ""
    assert c["lean_vs_delta_moods_warn"] is False
    assert c["delta_lead_moods"] == ""
    assert c["delta_lead_moods_warn"] is False
    assert c["lean_vs_delta_lead_moods"] == ""
    assert c["lean_vs_delta_lead_moods_warn"] is False
    assert c["delta_vs_delta_lead_moods"] == ""
    assert c["delta_vs_delta_lead_moods_warn"] is False


def test_screener_weight_lean_meta_lean_moods_warn():
    """Lean moods warn owns the chip before junk/unique lean vs Δ."""
    assert (
        screener_weight_lean_meta(
            lean_moods="clash · junk/ok align · unique/dup clash",
            lean_moods_warn=True,
            junk_vs_ok_lean_vs_delta="align · wide",
            junk_vs_ok_lean_vs_delta_warn=True,
            n_junk=2,
            weight_lean=(
                "unique vs dup clash · unique ok · dup hot · "
                "junk vs ok align · quiet|strong · lean moods "
                "clash · junk/ok align · unique/dup clash"
            ),
        )
        == "clash · unique · junk · moods"
    )
    assert (
        screener_weight_lean_meta(
            lean_moods="align · both clash",
            lean_moods_warn=True,
            n_junk=1,
        )
        == "align · both clash"
    )
    # Lean vs Δ moods warn preferred over lean moods / Δ moods.
    assert (
        screener_weight_lean_meta(
            lean_vs_delta_moods="clash · lean align · Δ clash",
            lean_vs_delta_moods_warn=True,
            lean_moods="align · both align",
            lean_moods_warn=False,
            delta_moods="clash · junk/ok wide · unique/dup thin",
            delta_moods_warn=True,
            n_junk=2,
            weight_lean=(
                "lean moods align · both align · Δ moods "
                "clash · junk/ok wide · unique/dup thin · "
                "lean vs Δ moods clash · lean align · Δ clash"
            ),
        )
        == "clash · moods · Δ moods · lean/Δ moods · Δ"
    )
    assert (
        screener_weight_lean_meta(
            delta_moods="align · both wide",
            delta_moods_warn=True,
            n_junk=1,
            weight_lean="Δ moods align · both wide",
        )
        == "align · both wide · Δ moods"
    )


def test_overlap_and_junk_lean_moods_align():
    """Both junk/ok + unique/dup lean verbs align → lean moods both align."""
    c = build_screener_opportunity_counts(
        {
            # 4 object · 3 unique · 1 dup → unique strong|quiet align
            "recommendations": [
                {"symbol": "NVDA"},
                {"symbol": "AAPL"},
                "j1",
                "j2",
            ],
            "crypto_leaders": [{"symbol": "BTC-USD"}, "j3"],
            # 5 junk · 4 ok → 55.6% hot · 44.4% thin → junk/ok align
            "stock_breakouts": [{"symbol": "NVDA"}, "j4", "j5"],
        }
    )
    assert c["n_total"] == 4
    assert c["n_unique"] == 3
    assert c["n_dup"] == 1
    assert c["n_junk"] == 5
    assert c["unique_vs_dup"] == "align · strong|quiet"
    assert c["junk_vs_ok"] == "align · hot|thin"
    assert c["lean_moods"] == "align · both align"
    assert c["lean_moods_warn"] is False
    assert "lean moods align · both align" in c["weight_lean"]
    # Junk Δ mid (≈11pp) → no Δ moods; lean vs Δ moods silent.
    assert c["delta_moods"] == ""
    assert c["lean_vs_delta_moods"] == ""
    assert c["tone"] == "warn"  # junk always warns


def test_overlap_and_junk_lean_moods_clash():
    """Junk/ok align vs unique/dup clash → lean moods clash (warn)."""
    c = build_screener_opportunity_counts(
        {
            # 4 object · 2 unique · 2 dup → 50/50 · dup hot → unique clash
            "recommendations": [{"symbol": "AAPL"}, {"symbol": "MSFT"}, "j"],
            "crypto_leaders": [{"symbol": "AAPL"}],
            "stock_breakouts": [{"symbol": "MSFT"}],
        }
    )
    assert c["n_total"] == 4
    assert c["n_unique"] == 2
    assert c["n_dup"] == 2
    assert c["n_junk"] == 1
    assert c["unique_vs_dup"] == "clash · unique ok · dup hot"
    # 1 junk / 5 slots → 20% quiet · 80% strong → junk/ok align
    assert c["junk_vs_ok"] == "align · quiet|strong"
    assert c["lean_moods"] == "clash · junk/ok align · unique/dup clash"
    assert c["lean_moods_warn"] is True
    assert "lean moods clash · junk/ok align · unique/dup clash" in c["weight_lean"]
    # 50/50 unique/dup → lean/Δ align · thin (0pp); junk quiet|strong → wide.
    assert c["unique_vs_dup_lean_vs_delta"] == "align · thin"
    assert c["junk_vs_ok_lean_vs_delta"] == "align · wide"
    assert c["delta_moods"] == "clash · junk/ok wide · unique/dup thin"
    assert c["delta_moods_warn"] is True
    assert c["lean_vs_delta_moods"] == "align · both clash"
    assert c["lean_vs_delta_moods_warn"] is True
    assert c["weight_lean_meta"].startswith("align · both clash")
    assert c["tone"] == "warn"


def test_overlap_and_junk_delta_moods_both_wide():
    """Both junk/ok + unique/dup lean/Δ align wide → Δ moods both wide (warn)."""
    c = build_screener_opportunity_counts(
        {
            # 4 object · 3 unique · 1 dup → 75% strong|quiet · Δ +50 wide
            "recommendations": [
                {"symbol": "NVDA"},
                {"symbol": "AAPL"},
                "j1",
                "j2",
                "j3",
            ],
            "crypto_leaders": [{"symbol": "BTC-USD"}, "j4"],
            # 6 junk · 4 ok → 60% hot · 40% thin · Δ +20 wide
            "stock_breakouts": [{"symbol": "NVDA"}, "j5", "j6"],
        }
    )
    assert c["n_total"] == 4
    assert c["n_unique"] == 3
    assert c["n_dup"] == 1
    assert c["n_junk"] == 6
    assert c["unique_vs_dup"] == "align · strong|quiet"
    assert c["unique_vs_dup_lean_vs_delta"] == "align · wide"
    assert c["junk_vs_ok"] == "align · hot|thin"
    assert c["junk_vs_ok_lean_vs_delta"] == "align · wide"
    assert c["lean_moods"] == "align · both align"
    assert c["lean_moods_warn"] is False
    assert c["delta_moods"] == "align · both wide"
    assert c["delta_moods_warn"] is True
    assert c["lean_vs_delta_moods"] == "align · both align"
    assert c["lean_vs_delta_moods_warn"] is False
    # junk lead · unique lead → crossed adverse/healthy
    assert c["junk_vs_ok_delta_lead"] == "junk"
    assert c["unique_vs_dup_delta_lead"] == "unique"
    assert c["delta_lead_moods"] == "clash · junk/ok junk · unique/dup unique"
    assert c["delta_lead_moods_warn"] is True
    # lean moods both-align vs Δ lead moods clash → lean vs Δ lead clash
    assert c["lean_vs_delta_lead_moods"] == (
        "clash · lean align · Δ lead clash"
    )
    assert c["lean_vs_delta_lead_moods_warn"] is True
    # Δ moods both-align vs Δ lead moods clash → Δ vs Δ lead clash
    assert c["delta_vs_delta_lead_moods"] == (
        "clash · Δ align · Δ lead clash"
    )
    assert c["delta_vs_delta_lead_moods_warn"] is True
    # junk 60÷40 = 1.5× · unique 75÷25 = 3× → size moods clash
    assert c["junk_vs_ok_delta_lead_size"] == 1.5
    assert c["unique_vs_dup_delta_lead_size"] == 3.0
    assert c["delta_lead_size_moods"] == (
        "clash · junk/ok 1.5× · unique/dup 3×"
    )
    assert c["delta_lead_size_moods_warn"] is True
    assert "Δ moods align · both wide" in c["weight_lean"]
    assert "lean vs Δ moods align · both align" in c["weight_lean"]
    assert "Δ lead moods clash · junk/ok junk · unique/dup unique" in c[
        "weight_lean"
    ]
    assert "lean vs Δ lead moods clash · lean align · Δ lead clash" in c[
        "weight_lean"
    ]
    assert "Δ vs Δ lead moods clash · Δ align · Δ lead clash" in c[
        "weight_lean"
    ]
    assert "Δ lead size moods clash · junk/ok 1.5× · unique/dup 3×" in c[
        "weight_lean"
    ]
    # lean vs Δ lead moods warn preferred over Δ vs Δ lead / size / Δ moods.
    assert c["weight_lean_meta"].startswith("clash")
    assert c["tone"] == "warn"


def test_screener_delta_lead_size_moods_bool_refuse() -> None:
    """Bool/gap cannot invent junk/unique Δ size moods (True→1×)."""
    assert screener_delta_lead_size_moods(3.0, 3.0) == (
        "align · both 3×",
        True,
    )
    assert screener_delta_lead_size_moods(1.5, 1.5) == (
        "align · both 1.5×",
        False,
    )
    assert screener_delta_lead_size_moods(1.5, 3.0) == (
        "clash · junk/ok 1.5× · unique/dup 3×",
        True,
    )
    assert screener_delta_lead_size_moods(None, 2.0) == ("", False)
    assert screener_delta_lead_size_moods(2.0, None) == ("", False)
    # float(True)→1.0 / float(False)→0.0 would invent thin size moods.
    assert screener_delta_lead_size_moods(True, 3.0) == ("", False)
    assert screener_delta_lead_size_moods(3.0, False) == ("", False)
    assert screener_delta_lead_size_moods(True, True) == ("", False)


def test_overlap_and_junk_delta_moods_clash():
    """Junk/ok lean/Δ thin vs unique/dup lean/Δ wide → Δ moods clash."""
    # Unique 3/4 = 75% strong|quiet · Δ +50 → lean/Δ align · wide.
    # Junk 4/8 = 50% hot · 50% ok · Δ 0 → lean/Δ align · thin
    # (junk lean ≠ ok lean → junk/ok clash verb; Δ still thin).
    c = build_screener_opportunity_counts(
        {
            "recommendations": [
                {"symbol": "NVDA"},
                {"symbol": "AAPL"},
                "j1",
                "j2",
            ],
            "crypto_leaders": [{"symbol": "BTC-USD"}, "j3"],
            "stock_breakouts": [{"symbol": "NVDA"}, "j4"],
        }
    )
    assert c["n_total"] == 4
    assert c["n_unique"] == 3
    assert c["n_dup"] == 1
    assert c["n_junk"] == 4
    assert c["unique_vs_dup"] == "align · strong|quiet"
    assert c["unique_vs_dup_lean_vs_delta"] == "align · wide"
    assert c["junk_vs_ok"] == "clash · junk hot · ok ok"
    assert c["junk_vs_ok_lean_vs_delta"] == "align · thin"
    assert c["lean_moods"] == "clash · junk/ok clash · unique/dup align"
    assert c["lean_moods_warn"] is True
    assert c["delta_moods"] == "clash · junk/ok thin · unique/dup wide"
    assert c["delta_moods_warn"] is True
    assert c["lean_vs_delta_moods"] == "align · both clash"
    assert c["lean_vs_delta_moods_warn"] is True
    # Junk Δ 0pp → no junk Δ lead → Δ lead moods + lean vs Δ lead silent.
    assert c["junk_vs_ok_delta_lead"] == ""
    assert c["delta_lead_moods"] == ""
    assert c["delta_lead_moods_warn"] is False
    assert c["lean_vs_delta_lead_moods"] == ""
    assert c["lean_vs_delta_lead_moods_warn"] is False
    # No Δ lead moods → Δ vs Δ lead moods silent.
    assert c["delta_vs_delta_lead_moods"] == ""
    assert c["delta_vs_delta_lead_moods_warn"] is False
    assert "Δ moods clash · junk/ok thin · unique/dup wide" in c["weight_lean"]
    assert "lean vs Δ moods align · both clash" in c["weight_lean"]
    # Multi-list junk lead/lean clash owns the chip before lean/Δ moods.
    assert c["weight_lean_meta"].startswith("clash")
    assert c["tone"] == "warn"


def test_overlap_and_junk_delta_lead_moods_both_healthy():
    """ok Δ lead + unique Δ lead → Δ lead moods both healthy (calm)."""
    c = build_screener_opportunity_counts(
        {
            # 4 object · 3 unique · 1 dup → unique lead · healthy
            "recommendations": [
                {"symbol": "NVDA"},
                {"symbol": "AAPL"},
                "j1",
            ],
            "crypto_leaders": [{"symbol": "BTC-USD"}],
            # 1 junk · 4 ok → 20% quiet · ok lead · healthy
            "stock_breakouts": [{"symbol": "NVDA"}],
        }
    )
    assert c["n_total"] == 4
    assert c["n_unique"] == 3
    assert c["n_dup"] == 1
    assert c["n_junk"] == 1
    assert c["junk_vs_ok_delta_lead"] == "ok"
    assert c["unique_vs_dup_delta_lead"] == "unique"
    assert c["delta_lead_moods"] == "align · both healthy"
    assert c["delta_lead_moods_warn"] is False
    assert "Δ lead moods align · both healthy" in c["weight_lean"]
    # lean moods both-align + Δ lead moods both-align → lean vs Δ lead align
    assert c["lean_moods"] == "align · both align"
    assert c["lean_vs_delta_lead_moods"] == "align · both align"
    assert c["lean_vs_delta_lead_moods_warn"] is False
    assert "lean vs Δ lead moods align · both align" in c["weight_lean"]
    # When Δ moods also spoke align → Δ vs Δ lead both-align (calm)
    if c["delta_moods"]:
        assert c["delta_vs_delta_lead_moods"] == "align · both align"
        assert c["delta_vs_delta_lead_moods_warn"] is False
        assert "Δ vs Δ lead moods align · both align" in c["weight_lean"]


def test_overlap_and_junk_delta_lead_moods_both_adverse():
    """junk Δ lead + dup Δ lead → Δ lead moods both adverse (warn)."""
    c = build_screener_opportunity_counts(
        {
            # 6 object · 2 unique · 4 dup → dup lead · adverse
            "recommendations": [
                {"symbol": "AAPL"},
                {"symbol": "MSFT"},
                "j1",
                "j2",
                "j3",
            ],
            "crypto_leaders": [{"symbol": "AAPL"}, {"symbol": "MSFT"}],
            # 6 junk · 6 ok → 50% mid lean; need junk>ok for junk lead
            # 7 junk / 13 slots ≈ 53.8% hot · Δ thin → still lead junk
            "stock_breakouts": [
                {"symbol": "AAPL"},
                {"symbol": "MSFT"},
                "j4",
                "j5",
                "j6",
                "j7",
            ],
        }
    )
    assert c["n_total"] == 6
    assert c["n_unique"] == 2
    assert c["n_dup"] == 4
    assert c["unique_vs_dup_delta_lead"] == "dup"
    assert c["junk_vs_ok_delta_lead"] == "junk"
    assert c["delta_lead_moods"] == "align · both adverse"
    assert c["delta_lead_moods_warn"] is True
    assert "Δ lead moods align · both adverse" in c["weight_lean"]
    assert c["tone"] == "warn"
    # Δ lead moods verb is still "align" (both adverse) — lean vs Δ lead
    # only warns on dual-clash or crossed verbs, not on adverse band.
    assert c["lean_moods"]
    lean_v = (
        "align"
        if c["lean_moods"].startswith("align ·")
        else "clash"
        if c["lean_moods"].startswith("clash ·")
        else ""
    )
    assert lean_v in {"align", "clash"}
    if lean_v == "align":
        assert c["lean_vs_delta_lead_moods"] == "align · both align"
        assert c["lean_vs_delta_lead_moods_warn"] is False
    else:
        assert c["lean_vs_delta_lead_moods"] == (
            "clash · lean clash · Δ lead align"
        )
        assert c["lean_vs_delta_lead_moods_warn"] is True


def test_screener_weight_lean_meta_delta_lead_moods_warn():
    """Δ lead moods warn owns the chip before Δ moods."""
    assert (
        screener_weight_lean_meta(
            delta_lead_moods="clash · junk/ok junk · unique/dup unique",
            delta_lead_moods_warn=True,
            delta_moods="align · both wide",
            delta_moods_warn=True,
            n_junk=2,
            weight_lean=(
                "Δ moods align · both wide · Δ lead moods "
                "clash · junk/ok junk · unique/dup unique"
            ),
        )
        # Inventory follows spoken order on the lean line (Δ moods before
        # Δ lead moods), not meta preference order.
        == "clash · Δ moods · Δ lead moods"
    )
    assert (
        screener_weight_lean_meta(
            delta_lead_moods="align · both adverse",
            delta_lead_moods_warn=True,
            n_junk=1,
        )
        == "align · both adverse"
    )


def test_screener_weight_lean_meta_lean_vs_delta_lead_moods_warn():
    """lean vs Δ lead moods warn owns the chip before lean vs Δ moods."""
    assert (
        screener_weight_lean_meta(
            lean_vs_delta_lead_moods="clash · lean align · Δ lead clash",
            lean_vs_delta_lead_moods_warn=True,
            lean_vs_delta_moods="align · both clash",
            lean_vs_delta_moods_warn=True,
            delta_lead_moods="clash · junk/ok junk · unique/dup unique",
            delta_lead_moods_warn=True,
            n_junk=2,
            weight_lean=(
                "lean vs Δ moods align · both clash · "
                "Δ lead moods clash · junk/ok junk · unique/dup unique · "
                "lean vs Δ lead moods clash · lean align · Δ lead clash"
            ),
        )
        # Cap 4: lean/Δ moods · Δ lead moods · lean/Δ lead moods · lead
        # (trailing ``Δ lead clash`` on the lean-vs bit).
        == "clash · lean/Δ moods · Δ lead moods · lean/Δ lead moods · lead"
    )
    assert (
        screener_weight_lean_meta(
            lean_vs_delta_lead_moods="align · both clash",
            lean_vs_delta_lead_moods_warn=True,
            n_junk=1,
        )
        == "align · both clash"
    )


def test_screener_weight_lean_meta_delta_vs_delta_lead_moods_warn():
    """Δ vs Δ lead moods warn owns the chip before lean vs Δ moods."""
    assert (
        screener_weight_lean_meta(
            delta_vs_delta_lead_moods="clash · Δ align · Δ lead clash",
            delta_vs_delta_lead_moods_warn=True,
            lean_vs_delta_moods="align · both clash",
            lean_vs_delta_moods_warn=True,
            delta_moods="align · both wide",
            delta_moods_warn=True,
            n_junk=2,
            weight_lean=(
                "Δ moods align · both wide · lean vs Δ moods align · both clash · "
                "Δ vs Δ lead moods clash · Δ align · Δ lead clash"
            ),
        )
        # Cap 4 + overflow: Δ moods · lean/Δ moods · Δ/Δ lead moods · Δ
        # (``Δ align``) then ``+1`` for trailing ``Δ lead clash`` → lead.
        == "clash · Δ moods · lean/Δ moods · Δ/Δ lead moods · Δ · +1"
    )
    assert (
        screener_weight_lean_meta(
            delta_vs_delta_lead_moods="align · both clash",
            delta_vs_delta_lead_moods_warn=True,
            n_junk=1,
        )
        == "align · both clash"
    )
