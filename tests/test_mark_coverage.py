"""Holding price-coverage honesty (display only; not a gate)."""

from __future__ import annotations

from openbb_backend.desk import (
    MAX_NEVER_PRICED_MARK_COVERAGE_SHARE,
    build_mark_coverage,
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
    assert g["line"] == g["bit"]
    assert g["never_priced_out"] == 0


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
