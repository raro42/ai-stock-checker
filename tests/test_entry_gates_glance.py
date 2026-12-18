"""Entry-gates glance (display only)."""

from __future__ import annotations

from openbb_backend.desk import build_entry_gates_glance


def test_entry_gates_glance_empty() -> None:
    empty = build_entry_gates_glance(None)
    assert empty["ready"] is False
    assert empty["defensive_exits_live"] is False
    assert build_entry_gates_glance({})["ready"] is False


def test_entry_gates_glance_strict() -> None:
    g = build_entry_gates_glance(
        {
            "regime_gate": True,
            "rs_gate": True,
            "breadth_gate": True,
            "promote_experiment_strategy": False,
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "strict"
    assert g["soft_on"] == 3
    assert g["regime"] is True
    assert g["promote"] is False
    assert g["defensive_exits_live"] is True
    assert g["line"].startswith("TP/SL live")
    assert "TP/SL live" in g["line"]
    assert g["line"].count("TP/SL live") == 1
    assert "regime on" in g["line"]
    assert "promote off" in g["line"]


def test_entry_gates_glance_mixed() -> None:
    g = build_entry_gates_glance(
        {
            "regime_gate": True,
            "rs_gate": False,
            "breadth_gate": True,
            "promote_experiment_strategy": True,
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "mixed"
    assert g["soft_on"] == 2
    assert g["rs"] is False
    assert g["promote"] is True
    assert g["defensive_exits_live"] is True
    assert "TP/SL live" in g["line"]
    assert "RS off" in g["line"]
    assert "promote on" in g["line"]


def test_entry_gates_glance_loose() -> None:
    g = build_entry_gates_glance(
        {
            "regime_gate": False,
            "rs_gate": False,
            "breadth_gate": False,
            "promote_experiment_strategy": False,
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "loose"
    assert g["soft_on"] == 0
    assert g["defensive_exits_live"] is False
    assert "TP/SL" not in g["line"]
    assert "regime off" in g["line"]
    assert "breadth off" in g["line"]


def test_entry_gates_glance_soft_on_preserve_defensive() -> None:
    """Soft entry filters ≠ freeze — speak TP/SL live (tradermonty peer)."""
    soft = build_entry_gates_glance(
        {
            "regime_gate": True,
            "rs_gate": False,
            "breadth_gate": False,
            "promote_experiment_strategy": False,
        }
    )
    assert soft["defensive_exits_live"] is True
    assert soft["line"].startswith("TP/SL live")
    # Promote-only (soft_on=0) stays calm here — promote_contract covers it.
    promote_only = build_entry_gates_glance(
        {
            "regime_gate": False,
            "rs_gate": False,
            "breadth_gate": False,
            "promote_experiment_strategy": True,
        }
    )
    assert promote_only["soft_on"] == 0
    assert promote_only["promote"] is True
    assert promote_only["defensive_exits_live"] is False
    assert "TP/SL" not in promote_only["line"]
    calm = build_entry_gates_glance(
        {
            "regime_gate": False,
            "rs_gate": False,
            "breadth_gate": False,
            "promote_experiment_strategy": False,
        }
    )
    assert calm["defensive_exits_live"] is False
    assert "TP/SL" not in calm["line"]
