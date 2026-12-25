"""tradermonty #700/#655/#812: decision-sample meters refuse bool invent."""

from __future__ import annotations

from openbb_backend.desk import _decision_sample_gap, _decision_sample_lead


def test_decision_sample_lead_refuses_bool_buckets() -> None:
    # True→1 would invent lead pass · 1 · 100% on a damaged ring.
    bit, name, share, margin, gap, sides, sides_name, sides_n, sides_share = (
        _decision_sample_lead([("pass", True), ("hold", False)])
    )
    assert bit == ""
    assert name == ""
    assert share is None
    assert margin == ""
    assert gap is None
    assert sides == ""
    assert sides_name == ""
    assert sides_n is None
    assert sides_share is None

    # Real counts still speak. 2/3 keeps a tenth so 67% cannot hide 66.7%.
    bit, name, share, *_rest = _decision_sample_lead(
        [("BUY", 2), ("HOLD", 1)]
    )
    assert bit == "lead BUY · 2 · 66.7%"
    assert name == "BUY"
    assert share == 66.7


def test_decision_sample_lead_keeps_live_debate_tenth() -> None:
    # Live Overview 17 HOLD / 7 BUY of 24 is 70.833…%, not whole 71%.
    bit, name, share, *_rest = _decision_sample_lead(
        [("HOLD", 17), ("BUY", 7)]
    )
    assert bit == "lead HOLD · 17 · 70.8%"
    assert name == "HOLD"
    assert share == 70.8


def test_decision_sample_lead_keeps_tiny_nonzero_runner_share() -> None:
    # 1/2500 would print 0% at one decimal; keep extra digits.
    bit, _name, share, _m, _g, sides, _sn, _snn, sides_share = (
        _decision_sample_lead([("HOLD", 2499), ("BUY", 1)])
    )
    assert bit == "lead HOLD · 2499 · 100%"
    assert share == 100.0
    assert sides == "vs BUY · 1 · 0.04%"
    assert sides_share == 0.04


def test_decision_sample_gap_refuses_bool_total() -> None:
    assert _decision_sample_gap(True, "") == ""
    assert _decision_sample_gap(False, "") == ""
    assert _decision_sample_gap(1, "") == "n=1"
    assert _decision_sample_gap(2, "") == "tied"
    assert _decision_sample_gap(2, "BUY") == ""
