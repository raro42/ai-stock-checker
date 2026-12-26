"""Offline tests for Mode A paper account helpers (GitHub #4)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from stock_checker.paper_accounts import (
    MAX_ACCOUNTS,
    SHARED_DESK_ACCOUNT_ID,
    AccountIdError,
    account_label,
    account_ledger_missing,
    account_ledger_status,
    account_switcher_options,
    build_leaderboard,
    desk_account_href,
    equity_cost_sort_key,
    ensure_account_ledger,
    leaderboard_absent_vs_damaged_delta,
    leaderboard_absent_vs_damaged_delta_lead,
    leaderboard_absent_vs_damaged_delta_lead_size,
    leaderboard_absent_vs_damaged_lead,
    leaderboard_absent_vs_damaged_lead_size,
    leaderboard_absent_vs_damaged_lean,
    leaderboard_absent_vs_damaged_sample_gap,
    leaderboard_absent_vs_damaged_share_bands,
    leaderboard_delta_lead_size_moods,
    leaderboard_missing_share,
    leaderboard_missing_vs_ready_delta,
    leaderboard_missing_vs_ready_delta_lead,
    leaderboard_missing_vs_ready_delta_lead_size,
    leaderboard_missing_vs_ready_lead,
    leaderboard_missing_vs_ready_lead_size,
    leaderboard_missing_vs_ready_lean,
    leaderboard_missing_vs_ready_sample_gap,
    ledger_dir,
    ledger_summary,
    list_account_ids,
    normalize_account_id,
    ops_save_ownership_fail_bit,
    ops_save_ownership_hang_bit,
    ops_save_ownership_preview_bit,
    ops_save_ownership_skip_bit,
    ops_save_ownership_thin_bit,
    ops_save_ownership_toast_bit,
    ops_shared_ownership,
    shared_desk_pin,
)


def test_normalize_account_id() -> None:
    assert normalize_account_id(None) == ""
    assert normalize_account_id("") == ""
    assert normalize_account_id("  Anna ") == "anna"
    assert normalize_account_id(SHARED_DESK_ACCOUNT_ID) == "desk"
    with pytest.raises(AccountIdError):
        normalize_account_id("Anna!")
    with pytest.raises(AccountIdError):
        normalize_account_id("1bad")


def test_desk_account_href() -> None:
    """FinRobot viewing: stamp ?account= before #fragment; leave legacy alone."""
    assert desk_account_href("/desk/ops", "") == "/desk/ops"
    assert desk_account_href("/desk/ops", "anna") == "/desk/ops?account=anna"
    assert (
        desk_account_href("/desk/ops#soft-h", "anna")
        == "/desk/ops?account=anna#soft-h"
    )
    assert (
        desk_account_href("/desk/ops?dry_run=1", "anna")
        == "/desk/ops?dry_run=1&account=anna"
    )
    # Idempotent when already stamped (any account=).
    assert (
        desk_account_href("/desk/ops?account=anna", "anna")
        == "/desk/ops?account=anna"
    )
    assert (
        desk_account_href("/desk/ops?account=ben#x", "anna")
        == "/desk/ops?account=ben#x"
    )
    assert desk_account_href("/desk/static/desk.js", "anna") == (
        "/desk/static/desk.js"
    )
    assert desk_account_href("/desk/ops", "Anna!") == "/desk/ops"


def test_ledger_dir_and_ensure(tmp_path: Path) -> None:
    assert ledger_dir(tmp_path, "") == tmp_path
    assert ledger_dir(tmp_path, "ben") == tmp_path / "accounts" / "ben"
    path = ensure_account_ledger(tmp_path, "desk")
    assert path == tmp_path / "accounts" / "desk"
    assert path.is_dir()
    assert list_account_ids(tmp_path) == ["desk"]
    assert account_label("desk") == "paper · account desk"
    assert account_label("desk", missing=True) == (
        "paper · account desk · missing ledger"
    )
    assert account_label("desk", damaged=True) == (
        "paper · account desk · damaged ledger"
    )
    assert account_label("") == "paper · legacy root"
    assert account_label("", missing=True) == "paper · legacy root"


def test_ops_shared_ownership() -> None:
    """FinRobot task-ownership: named ?account= does not own Ops Save scope."""
    none = ops_shared_ownership()
    assert none["bit"] == "ops shared"
    assert none["warn"] is False
    assert none["viewing"] is None
    assert none["scope"] == "shared"

    legacy = ops_shared_ownership(viewing="")
    assert legacy["bit"] == "ops shared"
    assert legacy["warn"] is False
    assert legacy["viewing"] == "legacy"
    assert legacy["scope"] == "shared"

    named = ops_shared_ownership(viewing="Anna")
    assert named["bit"] == "ops shared · viewing anna"
    assert named["warn"] is True
    assert named["viewing"] == "anna"
    assert named["scope"] == "shared"

    desk = ops_shared_ownership(viewing="desk")
    assert desk["bit"] == "ops shared · viewing desk"
    assert desk["warn"] is True
    assert desk["viewing"] == "desk"

    # Dry-run · preview; skip · skip; hang · hang; fail · fail; Save · agree;
    # stamp-miss · thin; pin stays absolute.
    assert ops_save_ownership_preview_bit(legacy) == "ops shared · preview"
    assert (
        ops_save_ownership_preview_bit(named)
        == "ops shared · viewing anna · preview"
    )
    assert ops_save_ownership_preview_bit(None) == ""
    assert ops_save_ownership_preview_bit(
        {"bit": "ops shared · preview"}
    ) == ("ops shared · preview")
    assert ops_save_ownership_skip_bit(legacy) == "ops shared · skip"
    assert (
        ops_save_ownership_skip_bit(named)
        == "ops shared · viewing anna · skip"
    )
    assert ops_save_ownership_skip_bit(None) == ""
    assert ops_save_ownership_skip_bit({"bit": "ops shared · skip"}) == (
        "ops shared · skip"
    )
    assert ops_save_ownership_hang_bit(legacy) == "ops shared · hang"
    assert (
        ops_save_ownership_hang_bit(named)
        == "ops shared · viewing anna · hang"
    )
    assert ops_save_ownership_hang_bit(None) == ""
    assert ops_save_ownership_hang_bit({"bit": "ops shared · hang"}) == (
        "ops shared · hang"
    )
    assert ops_save_ownership_fail_bit(legacy) == "ops shared · fail"
    assert (
        ops_save_ownership_fail_bit(named)
        == "ops shared · viewing anna · fail"
    )
    assert ops_save_ownership_fail_bit(None) == ""
    assert ops_save_ownership_fail_bit({"bit": "ops shared · fail"}) == (
        "ops shared · fail"
    )
    assert ops_save_ownership_toast_bit(legacy) == "ops shared · agree"
    assert (
        ops_save_ownership_toast_bit(named)
        == "ops shared · viewing anna · agree"
    )
    assert ops_save_ownership_toast_bit(None) == ""
    assert ops_save_ownership_toast_bit({"bit": "ops shared · agree"}) == (
        "ops shared · agree"
    )
    assert ops_save_ownership_thin_bit(legacy) == "ops shared · thin"
    assert (
        ops_save_ownership_thin_bit(named)
        == "ops shared · viewing anna · thin"
    )
    assert ops_save_ownership_thin_bit(None) == ""
    assert ops_save_ownership_thin_bit({"bit": "ops shared · thin"}) == (
        "ops shared · thin"
    )
    # Stamp-miss must not look stamp=open (agree · thin clash).
    assert "agree" not in ops_save_ownership_thin_bit(legacy)
    assert ops_save_ownership_thin_bit(legacy) != ops_save_ownership_toast_bit(
        legacy
    )


def test_shared_desk_pin(tmp_path: Path) -> None:
    """#4/#5 named desk pin — unset ≠ login error; open book speaks both sides."""
    pin = shared_desk_pin(tmp_path)
    assert pin["status"] == "missing"
    assert pin["bit"] == "named desk unset"
    assert pin["warn"] is True
    assert pin["viewing_ledger"] == ""
    assert pin["desk_vs_open"] == ""
    # Desk pages pass viewing so unset is not read as a broken site (#5).
    # Empty legacy root must speak · missing (not hardcoded · ok).
    legacy_unset_missing = shared_desk_pin(tmp_path, viewing="")
    assert legacy_unset_missing["bit"] == (
        "named desk unset · open is legacy · missing"
        " · desk vs open align · both warn · unset · missing"
    )
    assert legacy_unset_missing["viewing"] == "legacy"
    assert legacy_unset_missing["viewing_ledger"] == "missing"
    assert legacy_unset_missing["desk_vs_open"] == (
        "desk vs open align · both warn · unset · missing"
    )
    assert legacy_unset_missing["warn"] is True
    # Usable legacy root speaks · ok + clash like a usable named book.
    (tmp_path / "portfolio.json").write_text(
        json.dumps({"cash": 100_000.0, "initial_cash": 100_000.0})
    )
    legacy_unset = shared_desk_pin(tmp_path, viewing="")
    assert legacy_unset["bit"] == (
        "named desk unset · open is legacy · ok"
        " · desk vs open clash · unset · ok"
    )
    assert legacy_unset["viewing_ledger"] == "ok"
    assert legacy_unset["desk_vs_open"] == "desk vs open clash · unset · ok"
    # Corrupt legacy root speaks · damaged (not false · ok).
    (tmp_path / "portfolio.json").write_text("not-json{")
    legacy_unset_dmg = shared_desk_pin(tmp_path, viewing="")
    assert legacy_unset_dmg["bit"] == (
        "named desk unset · open is legacy · damaged"
        " · desk vs open align · both warn · unset · damaged"
    )
    assert legacy_unset_dmg["viewing_ledger"] == "damaged"
    assert legacy_unset_dmg["desk_vs_open"] == (
        "desk vs open align · both warn · unset · damaged"
    )
    (tmp_path / "portfolio.json").write_text(
        json.dumps({"cash": 100_000.0, "initial_cash": 100_000.0})
    )
    # Open named book missing must speak (not calm viewing alone) + both-warn align sides.
    other_unset = shared_desk_pin(tmp_path, viewing="anna")
    assert other_unset["bit"] == (
        "named desk unset · open is anna · missing"
        " · desk vs open align · both warn · unset · missing"
    )
    assert other_unset["viewing_ledger"] == "missing"
    assert other_unset["desk_vs_open"] == (
        "desk vs open align · both warn · unset · missing"
    )
    assert other_unset["warn"] is True
    # Usable open book must speak · ok while signed desk warns (not infected) + clash.
    anna = ensure_account_ledger(tmp_path, "anna")
    (anna / "portfolio.json").write_text(
        json.dumps({"cash": 100_000.0, "initial_cash": 100_000.0})
    )
    unset_ok = shared_desk_pin(tmp_path, viewing="anna")
    assert unset_ok["bit"] == (
        "named desk unset · open is anna · ok · desk vs open clash · unset · ok"
    )
    assert unset_ok["viewing_ledger"] == "ok"
    assert unset_ok["desk_vs_open"] == "desk vs open clash · unset · ok"
    assert unset_ok["warn"] is True

    path = ensure_account_ledger(tmp_path, SHARED_DESK_ACCOUNT_ID)
    (path / "portfolio.json").write_text("not-json{")
    damaged = shared_desk_pin(tmp_path)
    assert damaged["status"] == "damaged"
    assert damaged["bit"] == "named desk damaged"
    assert damaged["warn"] is True
    damaged_legacy = shared_desk_pin(tmp_path, viewing="")
    assert damaged_legacy["bit"] == (
        "named desk damaged · open is legacy · ok"
        " · desk vs open clash · damaged · ok"
    )
    assert damaged_legacy["viewing_ledger"] == "ok"
    assert damaged_legacy["desk_vs_open"] == "desk vs open clash · damaged · ok"
    # Damaged desk + missing open: align names both warn kinds (not bare both warn).
    (anna / "portfolio.json").unlink()
    damaged_missing = shared_desk_pin(tmp_path, viewing="anna")
    assert damaged_missing["bit"] == (
        "named desk damaged · open is anna · missing"
        " · desk vs open align · both warn · damaged · missing"
    )
    assert damaged_missing["desk_vs_open"] == (
        "desk vs open align · both warn · damaged · missing"
    )
    (anna / "portfolio.json").write_text("not-json{")
    damaged_dmg = shared_desk_pin(tmp_path, viewing="anna")
    assert damaged_dmg["bit"] == (
        "named desk damaged · open is anna · damaged"
        " · desk vs open align · both warn · damaged · damaged"
    )
    assert damaged_dmg["desk_vs_open"] == (
        "desk vs open align · both warn · damaged · damaged"
    )
    (anna / "portfolio.json").write_text(
        json.dumps({"cash": 100_000.0, "initial_cash": 100_000.0})
    )
    damaged_ok = shared_desk_pin(tmp_path, viewing="anna")
    assert damaged_ok["bit"] == (
        "named desk damaged · open is anna · ok · desk vs open clash · damaged · ok"
    )
    assert damaged_ok["viewing_ledger"] == "ok"
    assert damaged_ok["desk_vs_open"] == "desk vs open clash · damaged · ok"
    # Damaged desk + corrupt legacy: align names both warn kinds (not false · ok).
    (tmp_path / "portfolio.json").write_text("not-json{")
    damaged_legacy_dmg = shared_desk_pin(tmp_path, viewing="")
    assert damaged_legacy_dmg["bit"] == (
        "named desk damaged · open is legacy · damaged"
        " · desk vs open align · both warn · damaged · damaged"
    )
    assert damaged_legacy_dmg["viewing_ledger"] == "damaged"
    assert damaged_legacy_dmg["desk_vs_open"] == (
        "desk vs open align · both warn · damaged · damaged"
    )
    (tmp_path / "portfolio.json").write_text(
        json.dumps({"cash": 100_000.0, "initial_cash": 100_000.0})
    )

    (path / "portfolio.json").write_text(
        json.dumps({"cash": 100_000.0, "initial_cash": 100_000.0})
    )
    ready = shared_desk_pin(tmp_path)
    assert ready["status"] == "ok"
    assert ready["bit"] == "desk ready"
    assert ready["warn"] is False

    # Ready pin must not imply the open surface is the signed desk book.
    on_desk = shared_desk_pin(tmp_path, viewing="desk")
    assert on_desk["bit"] == "desk ready"
    assert on_desk["viewing"] == "desk"
    assert on_desk["viewing_ledger"] == ""
    legacy = shared_desk_pin(tmp_path, viewing="")
    assert legacy["bit"] == "desk ready · viewing legacy"
    assert legacy["viewing"] == "legacy"
    assert legacy["viewing_ledger"] == "ok"
    assert legacy["warn"] is False
    # Calm ready path stays quiet on open ok (no · ok / mood clutter).
    other_ok = shared_desk_pin(tmp_path, viewing="anna")
    assert other_ok["bit"] == "desk ready · viewing anna"
    assert other_ok["viewing_ledger"] == "ok"
    assert other_ok["desk_vs_open"] == ""
    assert other_ok["warn"] is False

    # Viewing a missing named book warns even when signed desk is ready + clash.
    (anna / "portfolio.json").unlink()
    other = shared_desk_pin(tmp_path, viewing="anna")
    assert other["bit"] == (
        "desk ready · viewing anna · missing · desk vs open clash · ready · missing"
    )
    assert other["viewing"] == "anna"
    assert other["viewing_ledger"] == "missing"
    assert other["desk_vs_open"] == "desk vs open clash · ready · missing"
    assert other["warn"] is True

    (anna / "portfolio.json").write_text("not-json{")
    other_dmg = shared_desk_pin(tmp_path, viewing="anna")
    assert other_dmg["bit"] == (
        "desk ready · viewing anna · damaged · desk vs open clash · ready · damaged"
    )
    assert other_dmg["viewing_ledger"] == "damaged"
    assert other_dmg["desk_vs_open"] == "desk vs open clash · ready · damaged"
    assert other_dmg["warn"] is True

    # Ready desk + corrupt legacy root: warn (not calm viewing legacy alone).
    (tmp_path / "portfolio.json").write_text("not-json{")
    legacy_dmg = shared_desk_pin(tmp_path, viewing="")
    assert legacy_dmg["bit"] == (
        "desk ready · viewing legacy · damaged"
        " · desk vs open clash · ready · damaged"
    )
    assert legacy_dmg["viewing_ledger"] == "damaged"
    assert legacy_dmg["desk_vs_open"] == "desk vs open clash · ready · damaged"
    assert legacy_dmg["warn"] is True
    # Race board still treats legacy as never-missing / never-damaged.
    assert account_ledger_status(tmp_path, "") == "ok"


def test_account_ledger_missing(tmp_path: Path) -> None:
    assert account_ledger_missing(tmp_path, "") is False
    assert account_ledger_status(tmp_path, "") == "ok"
    assert account_ledger_missing(tmp_path, "desk") is True
    assert account_ledger_status(tmp_path, "desk") == "missing"
    path = ensure_account_ledger(tmp_path, "desk")
    assert account_ledger_missing(tmp_path, "desk") is True
    (path / "portfolio.json").write_text(
        json.dumps({"cash": 100_000.0, "initial_cash": 100_000.0})
    )
    assert account_ledger_missing(tmp_path, "desk") is False
    assert account_ledger_status(tmp_path, "desk") == "ok"


def test_account_ledger_duplicate_keys_damaged(tmp_path: Path) -> None:
    """tradermonty #753: duplicate cash keys must not look like a reset book."""
    path = ensure_account_ledger(tmp_path, "desk")
    (path / "portfolio.json").write_text('{"cash": 100000, "cash": 0}')
    assert account_ledger_status(tmp_path, "desk") == "damaged"
    assert account_ledger_missing(tmp_path, "desk") is True


def test_account_ledger_utf8_non_ascii_ok(tmp_path: Path) -> None:
    """tradermonty #737: explicit UTF-8 keeps non-ASCII notes usable."""
    path = ensure_account_ledger(tmp_path, "desk")
    (path / "portfolio.json").write_text(
        '{"cash": 100000, "note": "München · 東京"}', encoding="utf-8"
    )
    assert account_ledger_status(tmp_path, "desk") == "ok"


def test_account_ledger_invalid_utf8_damaged(tmp_path: Path) -> None:
    """tradermonty #737: undecodable bytes → damaged, not a fake €0 book."""
    path = ensure_account_ledger(tmp_path, "desk")
    (path / "portfolio.json").write_bytes(b'{"cash": 1, "note": "\xff\xfe"}')
    assert account_ledger_status(tmp_path, "desk") == "damaged"
    assert account_ledger_missing(tmp_path, "desk") is True


def test_account_ledger_damaged_not_euro_zero_ready(tmp_path: Path) -> None:
    """Corrupt portfolio.json must not rank as a €0 reset / ready book.

    xang1234 tolerate-missing + portfolio AI empty-vs-missing (GitHub #4).
    """
    path = ensure_account_ledger(tmp_path, "ben")
    (path / "portfolio.json").write_text("{not-json")
    assert account_ledger_status(tmp_path, "ben") == "damaged"
    assert account_ledger_missing(tmp_path, "ben") is True
    (tmp_path / "portfolio.json").write_text(
        json.dumps({"cash": 100_000.0, "initial_cash": 100_000.0})
    )
    anna = ensure_account_ledger(tmp_path, "anna")
    (anna / "portfolio.json").write_text(
        json.dumps(
            {
                "cash": 100_000.0,
                "initial_cash": 100_000.0,
                "holdings": {},
                "avg_buy_price": {},
            }
        )
    )
    rows = build_leaderboard(tmp_path)
    by_id = {r["account_id"]: r for r in rows}
    assert list(by_id)[-1] == "ben"  # unusable sorts last
    assert set(by_id) == {"", "anna", "ben"}
    ben = by_id["ben"]
    assert ben["missing"] is True
    assert ben["ledger_status"] == "damaged"
    assert ben["label"] == "paper · account ben · damaged ledger"
    assert ben["equity_cost"] == 0.0
    assert ben["price_coverage"] == "damaged"
    assert by_id["anna"]["missing"] is False
    opts = {o["id"]: o for o in account_switcher_options(tmp_path)}
    assert opts["ben"]["label"] == "ben · damaged"
    assert opts["ben"]["missing"] == "1"
    assert opts["ben"]["ledger_status"] == "damaged"
    share = leaderboard_missing_share(rows)
    assert share["n_missing"] == 1
    assert share["n_damaged"] == 1
    assert share["n_absent"] == 0
    assert share["n_ready"] == 1
    # Corrupt ≠ empty shell on the race-board share bit.
    assert share["bit"] == "1 damaged · hot · 50%"


def test_ledger_summary_refuses_bool_invent(tmp_path: Path) -> None:
    """tradermonty #700/#655: True→€1 must not invent race equity / lots."""
    path = ensure_account_ledger(tmp_path, "ben")
    (path / "portfolio.json").write_text(
        json.dumps(
            {
                "cash": True,
                "initial_cash": 100_000.0,
                "total_fees_paid": False,
                "holdings": {},
                "avg_buy_price": {},
            }
        )
    )
    row = ledger_summary(tmp_path, "ben")
    assert row["ledger_status"] == "damaged"
    assert row["missing"] is True
    assert row["equity_cost"] == 0.0
    assert row["price_coverage"] == "damaged"

    (path / "portfolio.json").write_text(
        json.dumps(
            {
                "cash": 50_000.0,
                "initial_cash": 100_000.0,
                "total_fees_paid": 0.0,
                "holdings": {"WMT": True},
                "avg_buy_price": {"WMT": 100.0},
            }
        )
    )
    # Bool qty ≠ 1-share invent — damaged (not quiet cash-only ready).
    row = ledger_summary(tmp_path, "ben")
    assert row["ledger_status"] == "damaged"
    assert row["equity_cost"] == 0.0
    assert account_ledger_status(tmp_path, "ben") == "damaged"

    (path / "portfolio.json").write_text(
        json.dumps(
            {
                "cash": 50_000.0,
                "initial_cash": 100_000.0,
                "total_fees_paid": 0.0,
                "holdings": {"WMT": 10},
                "avg_buy_price": {"WMT": True},
            }
        )
    )
    row = ledger_summary(tmp_path, "ben")
    assert row["ledger_status"] == "damaged"
    assert row["equity_cost"] == 0.0
    assert row["open_positions"] == 0
    assert account_ledger_status(tmp_path, "ben") == "damaged"


def test_leaderboard_missing_damaged_mix_bit(tmp_path: Path) -> None:
    """Absent + damaged both speak on the share bit (not bare N missing)."""
    (tmp_path / "portfolio.json").write_text(
        json.dumps({"cash": 100_000.0, "initial_cash": 100_000.0})
    )
    anna = ensure_account_ledger(tmp_path, "anna")
    (anna / "portfolio.json").write_text(
        json.dumps({"cash": 100_000.0, "initial_cash": 100_000.0, "holdings": {}})
    )
    ensure_account_ledger(tmp_path, "desk")  # absent portfolio
    ben = ensure_account_ledger(tmp_path, "ben")
    (ben / "portfolio.json").write_text("{not-json")
    rows = build_leaderboard(tmp_path)
    share = leaderboard_missing_share(rows)
    assert share["n_named"] == 3
    assert share["n_missing"] == 2
    assert share["n_absent"] == 1
    assert share["n_damaged"] == 1
    assert share["n_ready"] == 1
    assert share["bit"] == "1 missing · 1 damaged · hot · 66.7%"
    assert share["warn"] is True
    # Mix ownership: 1+1 → tied (distinct from race-board missing/ready).
    assert share["absent_vs_damaged_sample_gap"] == "absent/damaged tied"
    assert share["absent_vs_damaged_lead"] == ""
    # 50/50 → both hot → severity clash (postmortem skip-reason parity).
    assert share["absent_vs_damaged_lean"] == (
        "absent vs damaged clash · absent hot · damaged hot"
    )
    assert share["absent_vs_damaged_lean_warn"] is True
    assert share["lean_warn"] is True
    assert share["lean"].startswith("absent/damaged tied ·")
    assert "absent vs damaged clash · absent hot · damaged hot" in share["lean"]
    assert "mix severity" in share["lean_meta"]
    assert "absent/damaged" in share["lean_meta"]


def test_leaderboard_absent_vs_damaged_lead() -> None:
    """Mix ownership lead uses absent|damaged (not missing|ready)."""
    assert leaderboard_absent_vs_damaged_lead(2, 0) == ("", "", None)
    assert leaderboard_absent_vs_damaged_lead(0, 2) == ("", "", None)
    assert leaderboard_absent_vs_damaged_lead(1, 1) == ("", "", None)
    assert leaderboard_absent_vs_damaged_sample_gap(1, 1) == "absent/damaged tied"
    assert leaderboard_absent_vs_damaged_sample_gap(2, 0) == ""
    assert leaderboard_absent_vs_damaged_lead(2, 1) == (
        "lead absent · 66.7%",
        "absent",
        66.7,
    )
    assert leaderboard_absent_vs_damaged_lead(1, 2) == (
        "lead damaged · 66.7%",
        "damaged",
        66.7,
    )
    assert leaderboard_absent_vs_damaged_sample_gap(2, 1) == ""


def test_leaderboard_race_share_keeps_tenth() -> None:
    """2 of 3 cannot print whole 67% beside the race-board tenth bit."""
    assert leaderboard_missing_vs_ready_lead(2, 1) == (
        "lead missing · 66.7%",
        "missing",
        66.7,
    )
    assert leaderboard_absent_vs_damaged_lead(2, 1)[0] == "lead absent · 66.7%"
    assert leaderboard_absent_vs_damaged_delta(
        66.7, 33.3, lean_bit="absent vs damaged clash · absent hot · damaged ok"
    ) == (33.4, "wide", "align · wide", False)
    race = leaderboard_missing_share(
        [
            {"account_id": "a0", "missing": True, "ledger_status": "missing"},
            {"account_id": "a1", "missing": True, "ledger_status": "missing"},
            {"account_id": "a2", "missing": False, "ledger_status": "ok"},
        ]
    )
    assert race["bit"] == "2 missing · hot · 66.7%"
    assert race["vs_ready_lead"] == "lead missing · 66.7%"
    assert race["vs_ready_delta_pp"] == 33.4
    assert "lead missing · 66.7%" in race["lean"]
    assert "Δ wide · +33.4pp" in race["lean"]
    assert "67%" not in race["bit"]
    assert "67%" not in race["lean"]
    mix = leaderboard_missing_share(
        [
            {"account_id": "b0", "missing": True, "ledger_status": "missing"},
            {"account_id": "b1", "missing": True, "ledger_status": "missing"},
            {"account_id": "b2", "missing": True, "ledger_status": "damaged"},
        ]
    )
    assert mix["absent_vs_damaged_lead"] == "lead absent · 66.7%"
    assert mix["absent_vs_damaged_absent_share_pct"] == 66.7
    assert mix["absent_vs_damaged_damaged_share_pct"] == 33.3
    assert mix["absent_vs_damaged_delta_pp"] == 33.4
    assert "lead absent · 66.7%" in mix["lean"]
    assert "mix Δ wide · +33.4pp" in mix["lean"]
    assert "absent 66.7%" in mix["lean"]
    assert "67%" not in mix["lean"]


def test_leaderboard_absent_vs_damaged_lead_size() -> None:
    """Mix lead size is louder÷quieter; sole/no-lead silent."""
    assert leaderboard_absent_vs_damaged_lead_size(
        2, 0, lead_name="absent"
    ) == (None, None, None)
    assert leaderboard_absent_vs_damaged_lead_size(
        2, 1, lead_name=""
    ) == (None, None, None)
    assert leaderboard_absent_vs_damaged_lead_size(
        2, 1, lead_name="absent"
    ) == (2.0, 2, 1)
    assert leaderboard_absent_vs_damaged_lead_size(
        1, 3, lead_name="damaged"
    ) == (3.0, 3, 1)


def test_leaderboard_absent_vs_damaged_share_bands_and_lean() -> None:
    """Mix share bands + severity lean mirror postmortem skip-reason."""
    assert leaderboard_absent_vs_damaged_share_bands(3, 1) == (
        75.0,
        "hot",
        25.0,
        "quiet",
    )
    assert leaderboard_absent_vs_damaged_share_bands(2, 1) == (
        66.7,
        "hot",
        33.3,
        "",
    )
    assert leaderboard_absent_vs_damaged_share_bands(1, 1) == (
        50.0,
        "hot",
        50.0,
        "hot",
    )
    assert leaderboard_absent_vs_damaged_share_bands(2, 0) == (
        None,
        "",
        None,
        "",
    )
    assert leaderboard_absent_vs_damaged_lean("hot", "quiet") == (
        "absent vs damaged align · hot|quiet",
        False,
    )
    assert leaderboard_absent_vs_damaged_lean("quiet", "hot") == (
        "absent vs damaged align · quiet|hot",
        False,
    )
    bit, warn = leaderboard_absent_vs_damaged_lean("hot", "")
    assert bit == "absent vs damaged clash · absent hot · damaged ok"
    assert warn is True
    bit, warn = leaderboard_absent_vs_damaged_lean("hot", "hot")
    assert bit == "absent vs damaged clash · absent hot · damaged hot"
    assert warn is True
    assert leaderboard_absent_vs_damaged_lean("", "") == ("", False)


def test_leaderboard_absent_vs_damaged_lead_on_lean(tmp_path: Path) -> None:
    """Strict mix lead speaks on lean when absent ≠ damaged."""
    (tmp_path / "portfolio.json").write_text(
        json.dumps({"cash": 100_000.0, "initial_cash": 100_000.0})
    )
    anna = ensure_account_ledger(tmp_path, "anna")
    (anna / "portfolio.json").write_text(
        json.dumps({"cash": 100_000.0, "initial_cash": 100_000.0, "holdings": {}})
    )
    ensure_account_ledger(tmp_path, "desk")  # absent
    ensure_account_ledger(tmp_path, "cara")  # absent
    ben = ensure_account_ledger(tmp_path, "ben")
    (ben / "portfolio.json").write_text("{not-json")
    rows = build_leaderboard(tmp_path)
    share = leaderboard_missing_share(rows)
    assert share["n_absent"] == 2
    assert share["n_damaged"] == 1
    assert share["bit"] == "2 missing · 1 damaged · hot · 75%"
    assert share["absent_vs_damaged_lead"] == "lead absent · 66.7%"
    assert share["absent_vs_damaged_lead_name"] == "absent"
    assert share["absent_vs_damaged_lead_size"] == 2.0
    assert share["absent_vs_damaged_lead_size_louder"] == 2
    assert share["absent_vs_damaged_lead_size_quieter"] == 1
    assert share["lean"].startswith("lead absent · 66.7% ·")
    assert "mix size · 2×" in share["lean"]
    assert "mix size sides · absent 2 · damaged 1" in share["lean"]
    assert "mix size" in share["lean_meta"]
    # 2+1 → absent hot · damaged mid → sole-hot clash.
    assert share["absent_vs_damaged_lean"] == (
        "absent vs damaged clash · absent hot · damaged ok"
    )
    assert share["absent_vs_damaged_lean_warn"] is True
    assert "absent vs damaged clash · absent hot · damaged ok" in share["lean"]
    assert "mix severity" in share["lean_meta"]
    # 66.7−33.3 → +33.4pp wide Δ; clash lean → align · wide without adverse warn.
    assert share["absent_vs_damaged_delta_pp"] == 33.4
    assert share["absent_vs_damaged_delta_severity"] == "wide"
    assert share["absent_vs_damaged_lean_vs_delta"] == "align · wide"
    assert share["absent_vs_damaged_lean_vs_delta_warn"] is False
    assert "mix Δ wide · +33.4pp" in share["lean"]
    assert "mix lean vs Δ align · wide" in share["lean"]
    assert share["absent_vs_damaged_delta_lead"] == "absent"
    assert "mix Δ lead · absent" in share["lean"]
    # 66.7÷33.3 → ~2×; named sides keep absent/damaged (not anonymous).
    assert share["absent_vs_damaged_delta_lead_size"] == 2.0
    assert share["absent_vs_damaged_delta_lead_size_louder"] == 66.7
    assert share["absent_vs_damaged_delta_lead_size_quieter"] == 33.3
    assert "mix Δ lead size · 2×" in share["lean"]
    assert "mix Δ lead size sides · absent 66.7% · damaged 33.3%" in share["lean"]
    assert "mix Δ" in share["lean_meta"]
    assert "mix lean/Δ" in share["lean_meta"]
    assert "mix Δ lead" in share["lean_meta"]
    assert "mix Δ size" in share["lean_meta"]
    # Race-board ownership stays distinct (missing vs ready, not absent).
    assert "lead missing ·" in share["lean"]
    # Race Δ size 3× vs mix Δ size 2× → size moods clash (warn).
    assert share["vs_ready_delta_lead_size"] == 3.0
    assert share["delta_lead_size_moods"] == (
        "clash · missing/ready 3× · absent/damaged 2×"
    )
    assert share["delta_lead_size_moods_warn"] is True
    assert (
        "Δ size moods clash · missing/ready 3× · absent/damaged 2×"
        in share["lean"]
    )
    assert "Δ size moods" in share["lean_meta"]
    assert share["lean_warn"] is True


def test_leaderboard_delta_lead_size_moods() -> None:
    """Race vs mix Δ lead size moods (display only)."""
    assert leaderboard_delta_lead_size_moods(3.0, 3.0) == (
        "align · both 3×",
        True,
    )
    assert leaderboard_delta_lead_size_moods(1.5, 1.5) == (
        "align · both 1.5×",
        False,
    )
    assert leaderboard_delta_lead_size_moods(3.0, 2.0) == (
        "clash · missing/ready 3× · absent/damaged 2×",
        True,
    )
    assert leaderboard_delta_lead_size_moods(None, 2.0) == ("", False)
    assert leaderboard_delta_lead_size_moods(2.0, None) == ("", False)
    assert leaderboard_delta_lead_size_moods(None, None) == ("", False)
    # True→1× must not invent race≠mix size moods.
    assert leaderboard_delta_lead_size_moods(True, 3.0) == ("", False)
    assert leaderboard_delta_lead_size_moods(3.0, False) == ("", False)


def test_leaderboard_race_count_bool_refuse() -> None:
    """tradermonty #700/#655: True→1 must not invent Mode A race leads."""
    assert leaderboard_missing_vs_ready_lead(True, 3) == ("", "", None)
    assert leaderboard_missing_vs_ready_lead(3, False) == ("", "", None)
    assert leaderboard_missing_vs_ready_sample_gap(True, True) == ""
    assert leaderboard_missing_vs_ready_lead_size(
        True, 1, lead_name="missing"
    ) == (None, None, None)
    assert leaderboard_absent_vs_damaged_lead(True, 2) == ("", "", None)
    assert leaderboard_absent_vs_damaged_lead(2, False) == ("", "", None)
    assert leaderboard_absent_vs_damaged_sample_gap(True, True) == ""
    assert leaderboard_absent_vs_damaged_lead_size(
        True, 1, lead_name="absent"
    ) == (None, None, None)
    assert leaderboard_absent_vs_damaged_share_bands(True, 1) == (
        None,
        "",
        None,
        "",
    )
    # float(True)→1pp / int(True)→1 must not invent Δ / Δ lead.
    assert leaderboard_missing_vs_ready_delta(
        True, 25, lean_bit="missing vs ready align · hot|thin"
    ) == (None, "", "", False)
    assert (
        leaderboard_missing_vs_ready_delta_lead(
            True, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert leaderboard_missing_vs_ready_delta_lead_size(
        True, 25, delta_lead="missing"
    ) == (None, None, None)
    assert leaderboard_absent_vs_damaged_delta(
        True, 25, lean_bit="absent vs damaged align · hot|quiet"
    ) == (None, "", "", False)
    assert (
        leaderboard_absent_vs_damaged_delta_lead(
            True, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert leaderboard_absent_vs_damaged_delta_lead_size(
        True, 25, delta_lead="absent"
    ) == (None, None, None)


def test_leaderboard_absent_vs_damaged_delta() -> None:
    """Mix share Δ after severity lean (display only)."""
    assert leaderboard_absent_vs_damaged_delta(
        75, 25, lean_bit="absent vs damaged align · hot|quiet"
    ) == (50.0, "wide", "align · wide", True)
    assert leaderboard_absent_vs_damaged_delta(
        25, 75, lean_bit="absent vs damaged align · quiet|hot"
    ) == (-50.0, "wide", "align · wide", False)
    assert leaderboard_absent_vs_damaged_delta(
        55, 45, lean_bit="absent vs damaged clash · absent hot · damaged ok"
    ) == (10.0, "", "clash · lean · Δ mid", True)
    assert leaderboard_absent_vs_damaged_delta(50, 50, lean_bit="") == (
        None,
        "",
        "",
        False,
    )
    # Refuse bool lean — str(True) must not unlock Δ after lean never spoke.
    assert leaderboard_absent_vs_damaged_delta(
        75, 25, lean_bit=True  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert leaderboard_absent_vs_damaged_delta(
        75, 25, lean_bit=False  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert (
        leaderboard_absent_vs_damaged_delta_lead(
            50, "wide", lean_vs_delta="align · wide"
        )
        == "absent"
    )
    assert (
        leaderboard_absent_vs_damaged_delta_lead(
            -50, "wide", lean_vs_delta="align · wide"
        )
        == "damaged"
    )
    assert (
        leaderboard_absent_vs_damaged_delta_lead(
            0, "thin", lean_vs_delta="align · thin"
        )
        == ""
    )
    assert (
        leaderboard_absent_vs_damaged_delta_lead(
            10, "", lean_vs_delta="clash · lean · Δ mid"
        )
        == ""
    )
    assert leaderboard_absent_vs_damaged_delta_lead_size(
        75, 25, delta_lead="absent"
    ) == (3.0, 75.0, 25.0)
    assert leaderboard_absent_vs_damaged_delta_lead_size(
        25, 75, delta_lead="damaged"
    ) == (3.0, 75.0, 25.0)
    assert leaderboard_absent_vs_damaged_delta_lead_size(
        100, 0, delta_lead="absent"
    ) == (None, None, None)
    assert leaderboard_absent_vs_damaged_delta_lead_size(
        66.7, 33.3, delta_lead=""
    ) == (None, None, None)


def test_max_accounts(tmp_path: Path) -> None:
    for i in range(MAX_ACCOUNTS):
        ensure_account_ledger(tmp_path, f"u{i}")
    with pytest.raises(AccountIdError, match="max"):
        ensure_account_ledger(tmp_path, "overflow")
    # Idempotent create of an existing id still works at the cap.
    ensure_account_ledger(tmp_path, "u0")


def test_leaderboard_cost_basis(tmp_path: Path) -> None:
    root_port = {
        "cash": 50_000.0,
        "initial_cash": 100_000.0,
        "total_fees_paid": 12.5,
        "holdings": {"WMT": 10},
        "avg_buy_price": {"WMT": 100.0},
    }
    (tmp_path / "portfolio.json").write_text(json.dumps(root_port))
    (tmp_path / "trades.jsonl").write_text(
        json.dumps(
            {
                "type": "BUY",
                "symbol": "WMT",
                "timestamp": "2026-11-01T12:00:00+00:00",
            }
        )
        + "\n"
    )
    anna = ensure_account_ledger(tmp_path, "anna")
    (anna / "portfolio.json").write_text(
        json.dumps(
            {
                "cash": 100_000.0,
                "initial_cash": 100_000.0,
                "total_fees_paid": 0.0,
                "holdings": {},
                "avg_buy_price": {},
            }
        )
    )
    # Empty shell dir must not rank as a €0 race loser.
    ensure_account_ledger(tmp_path, "desk")
    rows = build_leaderboard(tmp_path)
    # Sorted by equity desc; missing ledgers last.
    assert [r["account_id"] for r in rows] == ["anna", "", "desk"]
    anna_row, legacy, desk = rows[0], rows[1], rows[2]
    assert anna_row["equity_cost"] == 100_000.0
    assert anna_row["missing"] is False
    assert legacy["equity_cost"] == 51_000.0  # 50k cash + 1k WMT cost
    assert legacy["open_positions"] == 1
    assert legacy["fees"] == 12.5
    assert legacy["price_coverage"] == "cost"
    assert desk["missing"] is True
    assert desk["label"] == "paper · account desk · missing ledger"
    assert desk["equity_cost"] == 0.0
    assert desk["price_coverage"] == "missing"
    opts = account_switcher_options(tmp_path)
    assert opts[0]["id"] == ""
    by_id = {o["id"]: o for o in opts}
    assert by_id["anna"]["href_q"] == "?account=anna"
    assert by_id["anna"]["label"] == "anna"
    assert by_id["desk"]["label"] == "desk · missing"
    assert by_id["desk"]["missing"] == "1"
    # Absolute 1 missing ≠ board ownership — 1 of 2 named = 50% hot.
    share = leaderboard_missing_share(rows)
    assert share["n_named"] == 2
    assert share["n_missing"] == 1
    assert share["n_ready"] == 1
    assert share["missing_share_pct"] == 50.0
    assert share["missing_share_severity"] == "hot"
    assert share["warn"] is True
    assert share["bit"] == "1 missing · hot · 50%"
    # Missing% alone ≠ usable race peers — 1 of 2 ready = 50% mid (ok).
    assert share["ready_share_pct"] == 50.0
    assert share["ready_share_severity"] == "ok"
    # 1 missing · 1 ready → tied ownership (no strict lead · no size).
    # hot missing + mid ready → severity clash (sides alone ≠ band agreement).
    assert share["vs_ready_sample_gap"] == "missing/ready tied"
    assert share["vs_ready_lead"] == ""
    assert share["vs_ready_lead_size"] is None
    assert share["vs_ready_lean"] == (
        "missing vs ready clash · missing hot · ready ok"
    )
    assert share["vs_ready_lean_warn"] is True
    # 50% − 50% = 0pp → thin Δ; clash severity stays calm on lean vs Δ.
    # 0pp → Δ lead silent (signed pp alone ≠ ownership when spread is 0).
    assert share["vs_ready_delta_pp"] == 0.0
    assert share["vs_ready_delta_severity"] == "thin"
    assert share["vs_ready_lean_vs_delta"] == "align · thin"
    assert share["vs_ready_lean_vs_delta_warn"] is False
    assert share["vs_ready_delta_lead"] == ""
    assert share["vs_ready_delta_lead_size"] is None
    assert share["lean"] == (
        "vs 1 ready · 50% · missing/ready tied · "
        "missing vs ready clash · missing hot · ready ok · "
        "Δ thin · 0pp · lean vs Δ align · thin"
    )
    assert share["lean_warn"] is True
    assert share["lean_meta"] == (
        "vs ready · ownership · severity · Δ · lean/Δ"
    )
    # All ready → silent (bit + lean).
    ready_only = leaderboard_missing_share(
        [r for r in rows if not r.get("missing")]
    )
    assert ready_only["bit"] == ""
    assert ready_only["lean"] == ""
    # Sole missing named → 100% hot · vs 0 ready thin · align hot|thin.
    # 100% − 0% = +100pp → wide Δ; adverse hot|thin + wide warns.
    sole = leaderboard_missing_share([rows[2]])
    assert sole["bit"] == "1 missing · hot · 100%"
    assert sole["vs_ready_lean"] == "missing vs ready align · hot|thin"
    assert sole["vs_ready_lean_warn"] is False
    assert sole["vs_ready_delta_pp"] == 100.0
    assert sole["vs_ready_delta_severity"] == "wide"
    assert sole["vs_ready_lean_vs_delta"] == "align · wide"
    assert sole["vs_ready_lean_vs_delta_warn"] is True
    assert sole["vs_ready_delta_lead"] == "missing"
    # 100% vs 0% → Δ lead size silent (zero quieter).
    assert sole["vs_ready_delta_lead_size"] is None
    assert sole["lean"] == (
        "vs 0 ready · thin · 0% · missing vs ready align · hot|thin · "
        "Δ wide · +100pp · lean vs Δ align · wide · Δ lead · missing"
    )
    assert sole["lean_warn"] is True  # thin ready + adverse Δ open the fold
    assert sole["vs_ready_lead"] == ""
    assert sole["vs_ready_sample_gap"] == ""
    assert sole["vs_ready_lead_size"] is None
    assert sole["lean_meta"] == "vs ready · severity · Δ · lean/Δ · Δ lead"
    # Quiet band: 1 of 5 named → missing quiet · ready strong · align · size.
    quiet_rows = [
        {"account_id": "a0", "missing": True},
        {"account_id": "a1", "missing": False},
        {"account_id": "a2", "missing": False},
        {"account_id": "a3", "missing": False},
        {"account_id": "a4", "missing": False},
    ]
    quiet = leaderboard_missing_share(quiet_rows)
    assert quiet["missing_share_severity"] == "quiet"
    assert quiet["warn"] is False
    assert quiet["bit"] == "1 missing · quiet · 20%"
    assert quiet["ready_share_severity"] == "strong"
    assert quiet["vs_ready_lead"] == "lead ready · 80%"
    assert quiet["vs_ready_lead_name"] == "ready"
    assert quiet["vs_ready_lead_pct"] == 80.0
    assert quiet["vs_ready_lead_size"] == 4.0
    assert quiet["vs_ready_lead_size_louder"] == 4
    assert quiet["vs_ready_lead_size_quieter"] == 1
    assert quiet["vs_ready_lean"] == "missing vs ready align · quiet|strong"
    assert quiet["vs_ready_lean_warn"] is False
    # 20% − 80% = −60pp → wide Δ; quiet|strong stays calm on lean vs Δ.
    # Negative spread → Δ lead ready (signed pp ≠ slot name).
    assert quiet["vs_ready_delta_pp"] == -60.0
    assert quiet["vs_ready_delta_severity"] == "wide"
    assert quiet["vs_ready_lean_vs_delta"] == "align · wide"
    assert quiet["vs_ready_lean_vs_delta_warn"] is False
    assert quiet["vs_ready_delta_lead"] == "ready"
    # 80%÷20% → Δ lead size 4× (lead name ≠ magnitude).
    assert quiet["vs_ready_delta_lead_size"] == 4.0
    assert quiet["vs_ready_delta_lead_size_louder"] == 80.0
    assert quiet["vs_ready_delta_lead_size_quieter"] == 20.0
    assert quiet["lean"] == (
        "vs 4 ready · strong · 80% · lead ready · 80% · "
        "lead size · 4× · lead size sides · ready 4 · missing 1 · "
        "missing vs ready align · quiet|strong · "
        "Δ wide · -60pp · lean vs Δ align · wide · Δ lead · ready · "
        "Δ lead size · 4× · "
        "Δ lead size sides · ready 80% · missing 20%"
    )
    assert quiet["lean_warn"] is False
    assert quiet["lean_meta"] == (
        "vs ready · ownership · size · severity · Δ · lean/Δ · Δ lead · Δ size"
    )
    # Missing-heavy board → lead missing · size 3× · align hot|thin.
    # 75% − 25% = +50pp → wide Δ; adverse hot|thin + wide warns.
    heavy = leaderboard_missing_share(
        [
            {"account_id": "m0", "missing": True},
            {"account_id": "m1", "missing": True},
            {"account_id": "m2", "missing": True},
            {"account_id": "r0", "missing": False},
        ]
    )
    assert heavy["vs_ready_lead"] == "lead missing · 75%"
    assert heavy["vs_ready_lead_name"] == "missing"
    assert heavy["vs_ready_lead_size"] == 3.0
    assert heavy["vs_ready_lean"] == "missing vs ready align · hot|thin"
    assert heavy["vs_ready_delta_pp"] == 50.0
    assert heavy["vs_ready_delta_severity"] == "wide"
    assert heavy["vs_ready_lean_vs_delta"] == "align · wide"
    assert heavy["vs_ready_lean_vs_delta_warn"] is True
    assert heavy["vs_ready_delta_lead"] == "missing"
    assert heavy["vs_ready_delta_lead_size"] == 3.0
    assert heavy["vs_ready_delta_lead_size_louder"] == 75.0
    assert heavy["vs_ready_delta_lead_size_quieter"] == 25.0
    assert "lead missing · 75%" in heavy["lean"]
    assert "lead size · 3×" in heavy["lean"]
    assert "lead size sides · missing 3 · ready 1" in heavy["lean"]
    assert "missing vs ready align · hot|thin" in heavy["lean"]
    assert "Δ wide · +50pp" in heavy["lean"]
    assert "lean vs Δ align · wide" in heavy["lean"]
    assert "Δ lead · missing" in heavy["lean"]
    assert "Δ lead size · 3×" in heavy["lean"]
    assert "Δ lead size sides · missing 75% · ready 25%" in heavy["lean"]
    assert heavy["lean_warn"] is True
    assert heavy["lean_meta"] == (
        "vs ready · ownership · size · severity · Δ · lean/Δ · Δ lead · Δ size"
    )
    # Helpers: sole-side / tie / bad input / lead size / severity lean / Δ.
    assert leaderboard_missing_vs_ready_lead(2, 0) == ("", "", None)
    assert leaderboard_missing_vs_ready_lead(1, 1) == ("", "", None)
    assert leaderboard_missing_vs_ready_sample_gap(1, 1) == (
        "missing/ready tied"
    )
    assert leaderboard_missing_vs_ready_sample_gap(2, 1) == ""
    assert leaderboard_missing_vs_ready_lead_size(
        4, 1, lead_name="missing"
    ) == (4.0, 4, 1)
    assert leaderboard_missing_vs_ready_lead_size(
        1, 1, lead_name=""
    ) == (None, None, None)
    assert leaderboard_missing_vs_ready_lead_size(
        2, 0, lead_name="missing"
    ) == (None, None, None)
    assert leaderboard_missing_vs_ready_lean("hot", "thin") == (
        "missing vs ready align · hot|thin",
        False,
    )
    assert leaderboard_missing_vs_ready_lean("quiet", "strong") == (
        "missing vs ready align · quiet|strong",
        False,
    )
    assert leaderboard_missing_vs_ready_lean("hot", "strong") == (
        "missing vs ready clash · missing hot · ready strong",
        True,
    )
    assert leaderboard_missing_vs_ready_lean("hot", "ok") == (
        "missing vs ready clash · missing hot · ready ok",
        True,
    )
    assert leaderboard_missing_vs_ready_lean("ok", "ok") == ("", False)
    assert leaderboard_missing_vs_ready_delta(
        75, 25, lean_bit="missing vs ready align · hot|thin"
    ) == (50.0, "wide", "align · wide", True)
    assert leaderboard_missing_vs_ready_delta(
        20, 80, lean_bit="missing vs ready align · quiet|strong"
    ) == (-60.0, "wide", "align · wide", False)
    assert leaderboard_missing_vs_ready_delta(
        55, 45, lean_bit="missing vs ready clash · missing hot · ready ok"
    ) == (10.0, "", "clash · lean · Δ mid", True)
    assert leaderboard_missing_vs_ready_delta(50, 50, lean_bit="") == (
        None,
        "",
        "",
        False,
    )
    # Refuse bool lean — str(True) must not unlock Δ after lean never spoke.
    assert leaderboard_missing_vs_ready_delta(
        75, 25, lean_bit=True  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert leaderboard_missing_vs_ready_delta(
        75, 25, lean_bit=False  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert (
        leaderboard_missing_vs_ready_delta_lead(
            50, "wide", lean_vs_delta="align · wide"
        )
        == "missing"
    )
    assert (
        leaderboard_missing_vs_ready_delta_lead(
            -60, "wide", lean_vs_delta="align · wide"
        )
        == "ready"
    )
    assert (
        leaderboard_missing_vs_ready_delta_lead(
            0, "thin", lean_vs_delta="align · thin"
        )
        == ""
    )
    assert (
        leaderboard_missing_vs_ready_delta_lead(
            10, "", lean_vs_delta="clash · lean · Δ mid"
        )
        == ""
    )
    assert leaderboard_missing_vs_ready_delta_lead_size(
        75, 25, delta_lead="missing"
    ) == (3.0, 75.0, 25.0)
    assert leaderboard_missing_vs_ready_delta_lead_size(
        20, 80, delta_lead="ready"
    ) == (4.0, 80.0, 20.0)
    assert leaderboard_missing_vs_ready_delta_lead_size(
        100, 0, delta_lead="missing"
    ) == (None, None, None)
    assert leaderboard_missing_vs_ready_delta_lead_size(
        50, 50, delta_lead=""
    ) == (None, None, None)
    # Legacy-only board silent.
    legacy_only = leaderboard_missing_share([rows[1]])
    assert legacy_only["bit"] == ""
    assert legacy_only["lean"] == ""


def test_equity_cost_sort_key_refuses_bool_invent() -> None:
    """True→€1 must not steal the race board from honest flat €0 books."""
    honest_zero = {"missing": False, "equity_cost": 0.0, "account_id": "zero"}
    honest_fat = {"missing": False, "equity_cost": 100_000.0, "account_id": "fat"}
    invent_true = {"missing": False, "equity_cost": True, "account_id": "bool"}
    invent_none = {"missing": False, "equity_cost": None, "account_id": "gap"}
    missing = {"missing": True, "equity_cost": 0.0, "account_id": "shell"}

    # Bare float(or 0) would rank True ahead of honest €0 (−1 < −0).
    invent_rank = sorted(
        [honest_zero, invent_true],
        key=lambda r: (
            1 if r.get("missing") else 0,
            -float(r.get("equity_cost") or 0),
        ),
    )
    assert [r["account_id"] for r in invent_rank] == ["bool", "zero"]

    honest = sorted(
        [honest_zero, honest_fat, invent_true, invent_none, missing],
        key=equity_cost_sort_key,
    )
    assert [r["account_id"] for r in honest] == [
        "fat",
        "zero",
        "bool",
        "gap",
        "shell",
    ]
    assert equity_cost_sort_key(invent_true) == (1, 0.0)
    assert equity_cost_sort_key({"missing": False, "equity_cost": float("nan")}) == (
        1,
        0.0,
    )
