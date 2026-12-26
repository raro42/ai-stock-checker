"""Holding price-coverage honesty (display only; not a gate)."""

from __future__ import annotations

from openbb_backend.desk import (
    MAX_DORMANT_MARK_COVERAGE_SHARE,
    MAX_NEVER_PRICED_MARK_COVERAGE_SHARE,
    build_mark_coverage,
    mark_coverage_out_mix_delta,
    mark_coverage_out_mix_delta_lead,
    mark_coverage_out_mix_delta_lead_size,
    mark_coverage_out_mix_lead,
    mark_coverage_out_mix_lead_size,
    mark_coverage_out_mix_lean,
    mark_coverage_out_mix_share_bands,
    mark_coverage_out_mix_tied,
)


def test_mark_coverage_empty() -> None:
    g = build_mark_coverage(None)
    assert g["ready"] is False
    assert g["bit"] == ""
    assert build_mark_coverage([])["ready"] is False


def test_mark_coverage_ok() -> None:
    g = build_mark_coverage([{"marked": True}, {"marked": True}])
    assert g["severity"] == "ok"
    assert g["tone"] == "ok"
    assert g["pct"] == 100.0
    assert g["bit"] == "price coverage ok · 2/2"
    assert g["bit_core"] == g["bit"]
    assert g["out_mix_lean_line"] == ""
    assert g["out_mix_lean_fold_warn"] is False
    assert g["out_mix_lean_meta"] == "quiet"
    assert g["line"] == g["bit"]
    assert g["never_priced_out"] == 0
    assert g["dormant_out"] == 0


def test_mark_coverage_thin() -> None:
    g = build_mark_coverage(
        [{"marked": True}, {"marked": False}, {"marked": False}]
    )
    assert g["severity"] == "thin"
    assert g["tone"] == "warn"
    assert g["marked"] == 1
    assert g["open"] == 3
    assert g["bit"] == "price coverage thin · 1/3"
    assert g["line"] == g["bit"]


def test_mark_coverage_none() -> None:
    g = build_mark_coverage([{"marked": False}, {"symbol": "X"}])
    assert g["severity"] == "none"
    assert g["tone"] == "warn"
    assert g["pct"] == 0.0
    assert g["bit"] == "price coverage none · 0/2"
    assert g["line"] == g["bit"]


def test_mark_coverage_never_priced_out_under_share_cap() -> None:
    """xang1234 #843: ≤10% never-priced leave the coverage denominator."""
    rows = [{"marked": True} for _ in range(9)]
    rows.append({"marked": False, "never_priced": True})
    assert len(rows) * MAX_NEVER_PRICED_MARK_COVERAGE_SHARE >= 1
    g = build_mark_coverage(rows)
    assert g["severity"] == "ok"
    assert g["tone"] == "ok"
    assert g["open"] == 10
    assert g["denom"] == 9
    assert g["never_priced"] == 1
    assert g["never_priced_out"] == 1
    assert g["dormant_out"] == 0
    assert g["bit"] == "price coverage ok · 9/9 · 1 never-priced out"
    assert g["line"] == g["bit"]


def test_mark_coverage_never_priced_keeps_counting_over_cap() -> None:
    """Beyond the share cap, never-priced still dilute coverage (fetch fail)."""
    rows = [{"marked": True} for _ in range(8)]
    rows.extend(
        [{"marked": False, "never_priced": True}, {"marked": False, "never_priced": True}]
    )
    g = build_mark_coverage(rows)
    assert g["severity"] == "thin"
    assert g["never_priced"] == 2
    assert g["never_priced_out"] == 0
    assert g["denom"] == 10
    assert g["bit"] == "price coverage thin · 8/10"


def test_mark_coverage_never_priced_requires_explicit_true() -> None:
    """``1`` / truthy junk must not invent an exemption."""
    rows = [{"marked": True} for _ in range(9)]
    rows.append({"marked": False, "never_priced": 1})
    g = build_mark_coverage(rows)
    assert g["never_priced_out"] == 0
    assert g["bit"] == "price coverage thin · 9/10"


def test_mark_coverage_dormant_out_under_share_cap() -> None:
    """xang1234 #478/#843: ≤5% dormant leave the coverage denominator."""
    rows = [{"marked": True} for _ in range(19)]
    rows.append({"marked": False, "dormant": True})
    assert len(rows) * MAX_DORMANT_MARK_COVERAGE_SHARE >= 1
    g = build_mark_coverage(rows)
    assert g["severity"] == "ok"
    assert g["tone"] == "ok"
    assert g["open"] == 20
    assert g["denom"] == 19
    assert g["dormant"] == 1
    assert g["dormant_out"] == 1
    assert g["never_priced_out"] == 0
    assert g["bit"] == "price coverage ok · 19/19 · 1 dormant out"
    assert g["line"] == g["bit"]


def test_mark_coverage_dormant_keeps_counting_over_cap() -> None:
    """Beyond the 5% dormant cap, cost-fallback still dilutes coverage."""
    rows = [{"marked": True} for _ in range(18)]
    rows.extend(
        [{"marked": False, "dormant": True}, {"marked": False, "dormant": True}]
    )
    g = build_mark_coverage(rows)
    assert g["severity"] == "thin"
    assert g["dormant"] == 2
    assert g["dormant_out"] == 0
    assert g["denom"] == 20
    assert g["bit"] == "price coverage thin · 18/20"


def test_mark_coverage_dormant_requires_explicit_true() -> None:
    rows = [{"marked": True} for _ in range(19)]
    rows.append({"marked": False, "dormant": 1})
    g = build_mark_coverage(rows)
    assert g["dormant_out"] == 0
    assert g["bit"] == "price coverage thin · 19/20"


def test_mark_coverage_dual_caps_independent() -> None:
    """Never-priced (10%) + dormant (5%) leave denom under their own caps."""
    # 20 lots: 18 marked, 1 never-priced (5% ≤10%), 1 dormant (5% ≤5%).
    rows = [{"marked": True} for _ in range(18)]
    rows.append({"marked": False, "never_priced": True})
    rows.append({"marked": False, "dormant": True})
    g = build_mark_coverage(rows)
    assert g["severity"] == "ok"
    assert g["denom"] == 18
    assert g["never_priced_out"] == 1
    assert g["dormant_out"] == 1
    assert g["out_mix_tied"] == "never-priced/dormant tied"
    assert g["out_mix_lead"] == ""
    # 50/50 both hot → clash warn (Mode A absent↔damaged lean peer).
    assert g["out_mix_never_share_pct"] == 50
    assert g["out_mix_never_share_severity"] == "hot"
    assert g["out_mix_dormant_share_pct"] == 50
    assert g["out_mix_dormant_share_severity"] == "hot"
    assert g["out_mix_lean"] == (
        "never-priced vs dormant clash · never-priced hot · dormant hot"
    )
    assert g["out_mix_lean_warn"] is True
    # 50−50 = 0pp → thin; clash lean stays calm on lean-vs-Δ thin.
    assert g["out_mix_delta_pp"] == 0
    assert g["out_mix_delta_severity"] == "thin"
    assert g["out_mix_lean_vs_delta"] == "align · thin"
    assert g["out_mix_lean_vs_delta_warn"] is False
    # 0pp thin → no Δ lead (Mode A peer).
    assert g["out_mix_delta_lead"] == ""
    assert g["out_mix_delta_lead_size"] is None
    # MonsterDeveloper: primary bit_core keeps outs + tied; lean/Δ in fold.
    assert g["bit_core"] == (
        "price coverage ok · 18/18 · 1 never-priced out · 1 dormant out"
        " · never-priced/dormant tied"
    )
    assert g["out_mix_lean_line"] == (
        "never-priced vs dormant clash · never-priced hot · dormant hot"
        " · mix Δ thin · 0pp · mix lean vs Δ align · thin"
    )
    assert g["out_mix_lean_fold_warn"] is True
    assert g["out_mix_lean_meta"] == "warn"
    assert g["bit"] == (
        "price coverage ok · 18/18 · 1 never-priced out · 1 dormant out"
        " · never-priced/dormant tied"
        " · never-priced vs dormant clash · never-priced hot · dormant hot"
        " · mix Δ thin · 0pp · mix lean vs Δ align · thin"
    )
    assert g["bit"] == f"{g['bit_core']} · {g['out_mix_lean_line']}"


def test_mark_coverage_never_priced_wins_over_dormant_flag() -> None:
    """Both flags on one lot → never-priced only (no double-out)."""
    rows = [{"marked": True} for _ in range(9)]
    rows.append({"marked": False, "never_priced": True, "dormant": True})
    g = build_mark_coverage(rows)
    assert g["never_priced"] == 1
    assert g["dormant"] == 0
    assert g["never_priced_out"] == 1
    assert g["dormant_out"] == 0
    assert g["denom"] == 9
    assert g["out_mix_lead"] == ""
    assert g["out_mix_tied"] == ""
    assert g["bit"] == "price coverage ok · 9/9 · 1 never-priced out"


def test_mark_coverage_out_mix_lead_helpers() -> None:
    """Strict lead / tied / sole-side (Mode A absent↔damaged peer)."""
    bit, name, pct = mark_coverage_out_mix_lead(2, 1)
    assert bit == "lead never-priced · 66.7%"
    assert name == "never-priced"
    assert pct == 66.7
    assert mark_coverage_out_mix_tied(2, 1) == ""
    bit, name, pct = mark_coverage_out_mix_lead(1, 2)
    assert bit == "lead dormant · 66.7%"
    assert name == "dormant"
    assert pct == 66.7
    # Tiny nonzero share cannot print 0%; exact wholes stay compact.
    bit, name, pct = mark_coverage_out_mix_lead(249, 1)
    assert bit == "lead never-priced · 99.6%"
    assert pct == 99.6
    bit, name, pct = mark_coverage_out_mix_lead(3, 1)
    assert bit == "lead never-priced · 75%"
    assert pct == 75.0
    assert mark_coverage_out_mix_lead(1, 1) == ("", "", None)
    assert mark_coverage_out_mix_tied(1, 1) == "never-priced/dormant tied"
    assert mark_coverage_out_mix_lead(2, 0) == ("", "", None)
    assert mark_coverage_out_mix_tied(2, 0) == ""
    # Bool invent refuse — True must not count as one out.
    assert mark_coverage_out_mix_lead(True, 1) == ("", "", None)  # type: ignore[arg-type]
    assert mark_coverage_out_mix_tied(True, True) == ""  # type: ignore[arg-type]


def test_mark_coverage_out_mix_lead_on_bit() -> None:
    """Unequal dual outs speak lead ownership + mix size on the coverage bit."""
    # 40 lots: never cap 4 (10%), dormant cap 2 (5%).
    rows = [{"marked": True} for _ in range(37)]
    rows.extend(
        [
            {"marked": False, "never_priced": True},
            {"marked": False, "never_priced": True},
            {"marked": False, "dormant": True},
        ]
    )
    g = build_mark_coverage(rows)
    assert g["never_priced_out"] == 2
    assert g["dormant_out"] == 1
    assert g["out_mix_lead"] == "lead never-priced · 66.7%"
    assert g["out_mix_lead_name"] == "never-priced"
    assert g["out_mix_lead_pct"] == 66.7
    assert g["out_mix_tied"] == ""
    assert g["out_mix_lead_size"] == 2.0
    assert g["out_mix_lead_size_louder"] == 2
    assert g["out_mix_lead_size_quieter"] == 1
    assert g["out_mix_lead_size_bit"] == (
        "mix size · 2× · mix size sides · never-priced 2 · dormant 1"
    )
    # 66.7% hot / 33.3% mid → clash · never-priced hot · dormant ok (warn).
    assert g["out_mix_never_share_pct"] == 66.7
    assert g["out_mix_never_share_severity"] == "hot"
    assert g["out_mix_dormant_share_pct"] == 33.3
    assert g["out_mix_dormant_share_severity"] == ""
    assert g["out_mix_lean"] == (
        "never-priced vs dormant clash · never-priced hot · dormant ok"
    )
    assert g["out_mix_lean_warn"] is True
    # 66.7−33.3 = 33.4pp → wide; clash lean does not warn lean-vs-Δ (Mode A peer).
    assert g["out_mix_delta_pp"] == 33.4
    assert g["out_mix_delta_severity"] == "wide"
    assert g["out_mix_lean_vs_delta"] == "align · wide"
    assert g["out_mix_lean_vs_delta_warn"] is False
    assert g["out_mix_delta_lead"] == "never-priced"
    assert g["out_mix_delta_lead_size"] == 2.0
    assert g["out_mix_delta_lead_size_louder"] == 66.7
    assert g["out_mix_delta_lead_size_quieter"] == 33.3
    assert g["out_mix_delta_lead_size_bit"] == (
        "mix Δ lead size · 2× · mix Δ lead size sides · "
        "never-priced 66.7% · dormant 33.3%"
    )
    assert g["severity"] == "ok"
    assert g["bit_core"] == (
        "price coverage ok · 37/37 · 2 never-priced out · 1 dormant out"
        " · lead never-priced · 66.7%"
        " · mix size · 2× · mix size sides · never-priced 2 · dormant 1"
    )
    assert g["out_mix_lean_line"] == (
        "never-priced vs dormant clash · never-priced hot · dormant ok"
        " · mix Δ wide · +33.4pp · mix lean vs Δ align · wide"
        " · mix Δ lead · never-priced"
        " · mix Δ lead size · 2× · mix Δ lead size sides · "
        "never-priced 66.7% · dormant 33.3%"
    )
    assert g["out_mix_lean_fold_warn"] is True
    assert g["out_mix_lean_meta"] == "warn"
    assert g["bit"] == (
        "price coverage ok · 37/37 · 2 never-priced out · 1 dormant out"
        " · lead never-priced · 66.7%"
        " · mix size · 2× · mix size sides · never-priced 2 · dormant 1"
        " · never-priced vs dormant clash · never-priced hot · dormant ok"
        " · mix Δ wide · +33.4pp · mix lean vs Δ align · wide"
        " · mix Δ lead · never-priced"
        " · mix Δ lead size · 2× · mix Δ lead size sides · "
        "never-priced 66.7% · dormant 33.3%"
    )
    assert g["bit"] == f"{g['bit_core']} · {g['out_mix_lean_line']}"


def test_mark_coverage_out_mix_lead_size_helpers() -> None:
    """Magnitude after lead; tied / sole-side / bool invent stay silent."""
    size, louder, quieter = mark_coverage_out_mix_lead_size(
        2, 1, lead_name="never-priced"
    )
    assert size == 2.0
    assert louder == 2
    assert quieter == 1
    size, louder, quieter = mark_coverage_out_mix_lead_size(
        1, 3, lead_name="dormant"
    )
    assert size == 3.0
    assert louder == 3
    assert quieter == 1
    # Equal counts with a lead name → 1× (build path never sets lead on tied).
    assert mark_coverage_out_mix_lead_size(1, 1, lead_name="never-priced") == (
        1.0,
        1,
        1,
    )
    # No lead name / sole-side silent.
    assert mark_coverage_out_mix_lead_size(2, 1, lead_name="") == (
        None,
        None,
        None,
    )
    assert mark_coverage_out_mix_lead_size(2, 0, lead_name="never-priced") == (
        None,
        None,
        None,
    )
    # Bool invent refuse.
    assert mark_coverage_out_mix_lead_size(
        True, 1, lead_name="never-priced"  # type: ignore[arg-type]
    ) == (None, None, None)


def test_mark_coverage_out_mix_tied_no_size() -> None:
    """Tied dual outs speak tied + lean — no mix size invent."""
    rows = [{"marked": True} for _ in range(18)]
    rows.append({"marked": False, "never_priced": True})
    rows.append({"marked": False, "dormant": True})
    g = build_mark_coverage(rows)
    assert g["out_mix_tied"] == "never-priced/dormant tied"
    assert g["out_mix_lead_size"] is None
    assert g["out_mix_lead_size_bit"] == ""
    assert "mix size" not in g["bit"]
    assert "never-priced vs dormant clash" in g["bit"]


def test_mark_coverage_out_mix_share_bands_and_lean() -> None:
    """Share bands + severity lean mirror Mode A absent↔damaged."""
    assert mark_coverage_out_mix_share_bands(3, 1) == (
        75,
        "hot",
        25,
        "quiet",
    )
    assert mark_coverage_out_mix_share_bands(2, 1) == (
        66.7,
        "hot",
        33.3,
        "",
    )
    assert mark_coverage_out_mix_share_bands(1, 1) == (
        50,
        "hot",
        50,
        "hot",
    )
    assert mark_coverage_out_mix_share_bands(2, 0) == (
        None,
        "",
        None,
        "",
    )
    # Bool invent refuse.
    assert mark_coverage_out_mix_share_bands(True, 1) == (  # type: ignore[arg-type]
        None,
        "",
        None,
        "",
    )
    assert mark_coverage_out_mix_lean("hot", "quiet") == (
        "never-priced vs dormant align · hot|quiet",
        False,
    )
    assert mark_coverage_out_mix_lean("quiet", "hot") == (
        "never-priced vs dormant align · quiet|hot",
        False,
    )
    bit, warn = mark_coverage_out_mix_lean("hot", "")
    assert bit == (
        "never-priced vs dormant clash · never-priced hot · dormant ok"
    )
    assert warn is True
    bit, warn = mark_coverage_out_mix_lean("hot", "hot")
    assert bit == (
        "never-priced vs dormant clash · never-priced hot · dormant hot"
    )
    assert warn is True
    assert mark_coverage_out_mix_lean("", "") == ("", False)


def test_mark_coverage_out_mix_align_on_bit() -> None:
    """Complementary hot|quiet speaks align (no warn) after dual outs."""
    # 40 lots: never cap 4, dormant cap 2 → 3 never + 1 dormant = 75/25.
    rows = [{"marked": True} for _ in range(36)]
    rows.extend(
        [
            {"marked": False, "never_priced": True},
            {"marked": False, "never_priced": True},
            {"marked": False, "never_priced": True},
            {"marked": False, "dormant": True},
        ]
    )
    g = build_mark_coverage(rows)
    assert g["never_priced_out"] == 3
    assert g["dormant_out"] == 1
    assert g["out_mix_never_share_severity"] == "hot"
    assert g["out_mix_dormant_share_severity"] == "quiet"
    assert g["out_mix_lean"] == "never-priced vs dormant align · hot|quiet"
    assert g["out_mix_lean_warn"] is False
    # 75−25 = 50pp → wide; adverse hot|quiet + wide warns lean-vs-Δ.
    assert g["out_mix_delta_pp"] == 50
    assert g["out_mix_delta_severity"] == "wide"
    assert g["out_mix_lean_vs_delta"] == "align · wide"
    assert g["out_mix_lean_vs_delta_warn"] is True
    assert g["out_mix_delta_lead"] == "never-priced"
    assert g["out_mix_delta_lead_size"] == 3.0
    assert g["out_mix_delta_lead_size_louder"] == 75
    assert g["out_mix_delta_lead_size_quieter"] == 25
    assert "never-priced vs dormant align · hot|quiet" in g["bit"]
    assert "mix Δ wide · +50pp" in g["bit"]
    assert "mix lean vs Δ align · wide" in g["bit"]
    assert "mix Δ lead · never-priced" in g["bit"]
    assert "mix Δ lead size · 3×" in g["bit"]
    assert "mix Δ lead size sides · never-priced 75% · dormant 25%" in g["bit"]
    assert g["out_mix_lean_fold_warn"] is True


def test_mark_coverage_out_mix_delta_helpers() -> None:
    """Share Δ after lean; mid clash; bool invent refuse (Mode A peer)."""
    lean_hot_quiet = "never-priced vs dormant align · hot|quiet"
    lean_quiet_hot = "never-priced vs dormant align · quiet|hot"
    lean_clash = "never-priced vs dormant clash · never-priced hot · dormant ok"
    pp, sev, lvd, warn = mark_coverage_out_mix_delta(
        75, 25, lean_bit=lean_hot_quiet
    )
    assert (pp, sev, lvd, warn) == (50, "wide", "align · wide", True)
    pp, sev, lvd, warn = mark_coverage_out_mix_delta(
        25, 75, lean_bit=lean_quiet_hot
    )
    assert (pp, sev, lvd, warn) == (-50, "wide", "align · wide", False)
    pp, sev, lvd, warn = mark_coverage_out_mix_delta(
        67, 33, lean_bit=lean_clash
    )
    assert (pp, sev, lvd, warn) == (34, "wide", "align · wide", False)
    pp, sev, lvd, warn = mark_coverage_out_mix_delta(
        66.7, 33.3, lean_bit=lean_clash
    )
    assert (pp, sev, lvd, warn) == (33.4, "wide", "align · wide", False)
    pp, sev, lvd, warn = mark_coverage_out_mix_delta(
        50, 50, lean_bit=lean_clash
    )
    assert (pp, sev, lvd, warn) == (0, "thin", "align · thin", False)
    # Mid band (10–19pp) → lean vs Δ clash warn.
    pp, sev, lvd, warn = mark_coverage_out_mix_delta(
        55, 45, lean_bit=lean_clash
    )
    assert (pp, sev, lvd, warn) == (10, "", "clash · lean · Δ mid", True)
    # No lean / bool invent silent.
    assert mark_coverage_out_mix_delta(75, 25, lean_bit="") == (
        None,
        "",
        "",
        False,
    )
    assert mark_coverage_out_mix_delta(
        True, 25, lean_bit=lean_hot_quiet  # type: ignore[arg-type]
    ) == (None, "", "", False)
    # Refuse bool lean — str(True) must not unlock Δ after lean never spoke.
    assert mark_coverage_out_mix_delta(
        75, 25, lean_bit=True  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert mark_coverage_out_mix_delta(
        75, 25, lean_bit=False  # type: ignore[arg-type]
    ) == (None, "", "", False)


def test_mark_coverage_out_mix_delta_lead_helpers() -> None:
    """Δ lead names never-priced|dormant; 0pp/mid/bool silent (Mode A peer)."""
    assert (
        mark_coverage_out_mix_delta_lead(34, "wide", lean_vs_delta="align · wide")
        == "never-priced"
    )
    assert (
        mark_coverage_out_mix_delta_lead(-50, "wide", lean_vs_delta="align · wide")
        == "dormant"
    )
    assert (
        mark_coverage_out_mix_delta_lead(0, "thin", lean_vs_delta="align · thin")
        == ""
    )
    assert (
        mark_coverage_out_mix_delta_lead(
            10, "", lean_vs_delta="clash · lean · Δ mid"
        )
        == ""
    )
    assert mark_coverage_out_mix_delta_lead(34, "wide", lean_vs_delta="") == ""
    assert (
        mark_coverage_out_mix_delta_lead(
            True, "wide", lean_vs_delta="align · wide"  # type: ignore[arg-type]
        )
        == ""
    )
    size, louder, quieter = mark_coverage_out_mix_delta_lead_size(
        67, 33, delta_lead="never-priced"
    )
    assert (size, louder, quieter) == (2.03, 67.0, 33.0)
    size, louder, quieter = mark_coverage_out_mix_delta_lead_size(
        66.7, 33.3, delta_lead="never-priced"
    )
    assert (size, louder, quieter) == (2.0, 66.7, 33.3)
    size, louder, quieter = mark_coverage_out_mix_delta_lead_size(
        25, 75, delta_lead="dormant"
    )
    assert (size, louder, quieter) == (3.0, 75.0, 25.0)
    assert mark_coverage_out_mix_delta_lead_size(
        67, 33, delta_lead=""
    ) == (None, None, None)
    assert mark_coverage_out_mix_delta_lead_size(
        100, 0, delta_lead="never-priced"
    ) == (None, None, None)
    assert mark_coverage_out_mix_delta_lead_size(
        True, 33, delta_lead="never-priced"  # type: ignore[arg-type]
    ) == (None, None, None)
