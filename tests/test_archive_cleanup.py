#!/usr/bin/env python3
"""Unit tests for archive cleanup."""

import os
from datetime import datetime, timedelta
from pathlib import Path

from stock_checker.market_scanner import (
    ARCHIVE_PRUNE_PROTECT_VS_REMOVED_DELTA_THIN_PP,
    ARCHIVE_PRUNE_PROTECT_VS_REMOVED_DELTA_WIDE_PP,
    MarketScanner,
    archive_prune_bit,
    archive_prune_protect_share,
    archive_prune_protect_vs_removed_delta,
    archive_prune_protect_vs_removed_delta_lead,
    archive_prune_protect_vs_removed_delta_lead_size,
    archive_prune_protect_vs_removed_lean,
    archive_prune_removed_share,
)


def _age(path: Path, days: int) -> None:
    ts = (datetime.now() - timedelta(days=days)).timestamp()
    os.utime(path, (ts, ts))


def test_archive_prune_bit_and_shares():
    assert archive_prune_bit(0, 0) is None
    assert archive_prune_bit(True, False) is None
    assert archive_prune_bit(2, 0) == "archive prune · 2 removed"
    assert archive_prune_bit(0, 1) == "archive prune · 1 protected"
    # Both sleeves → protect + removed share + lean + Δ (1/2=50% → both hot clash · Δ 0 thin).
    assert archive_prune_bit(1, 1, 2) == (
        "archive prune · 1 removed · 1 protected · "
        "protect hot · 50% · removed hot · 50% · "
        "protect vs removed clash · protect hot · removed hot · "
        "Δ thin · 0pp · lean vs Δ align · thin"
    )
    assert archive_prune_bit(4, 1, 5) == (
        "archive prune · 4 removed · 1 protected · "
        "protect quiet · 20% · removed hot · 80% · "
        "protect vs removed align · quiet|hot · "
        "Δ wide · -60pp · lean vs Δ align · wide · "
        "Δ lead · removed · Δ lead size · 4× · "
        "Δ lead size sides · removed 80% · protect 20%"
    )
    assert archive_prune_bit(1, 4, 5) == (
        "archive prune · 1 removed · 4 protected · "
        "protect hot · 80% · removed quiet · 20% · "
        "protect vs removed align · hot|quiet · "
        "Δ wide · +60pp · lean vs Δ align · wide · "
        "Δ lead · protect · Δ lead size · 4× · "
        "Δ lead size sides · protect 80% · removed 20%"
    )
    assert archive_prune_protect_share(2, 0, 2) == ("", False, None, "")
    assert archive_prune_protect_share(0, 2, 2) == ("", False, None, "")
    assert archive_prune_protect_share(True, True, 2) == (
        "",
        False,
        None,
        "",
    )
    assert archive_prune_removed_share(2, 0, 2) == ("", False, None, "")
    assert archive_prune_removed_share(0, 2, 2) == ("", False, None, "")
    assert archive_prune_protect_vs_removed_lean("quiet", "hot") == (
        "protect vs removed align · quiet|hot",
        False,
    )
    assert archive_prune_protect_vs_removed_lean("hot", "quiet") == (
        "protect vs removed align · hot|quiet",
        True,
    )
    assert ARCHIVE_PRUNE_PROTECT_VS_REMOVED_DELTA_WIDE_PP == 20.0
    assert ARCHIVE_PRUNE_PROTECT_VS_REMOVED_DELTA_THIN_PP == 10.0
    # Share Δ: lean required; adverse hot|quiet + wide warns; quiet|hot calm.
    assert archive_prune_protect_vs_removed_delta(80, 20) == (
        None,
        "",
        "",
        False,
    )
    pp, sev, lvd, warn = archive_prune_protect_vs_removed_delta(
        80,
        20,
        lean_bit="protect vs removed align · hot|quiet",
    )
    assert (pp, sev, lvd, warn) == (60, "wide", "align · wide", True)
    pp, sev, lvd, warn = archive_prune_protect_vs_removed_delta(
        20,
        80,
        lean_bit="protect vs removed align · quiet|hot",
    )
    assert (pp, sev, lvd, warn) == (-60, "wide", "align · wide", False)
    pp, sev, lvd, warn = archive_prune_protect_vs_removed_delta(
        50,
        50,
        lean_bit="protect vs removed clash · protect hot · removed hot",
    )
    assert (pp, sev, lvd, warn) == (0, "thin", "align · thin", False)
    assert archive_prune_protect_vs_removed_delta(
        None, 50, lean_bit="protect vs removed align · quiet|hot"
    ) == (None, "", "", False)
    lean_hq = "protect vs removed align · hot|quiet"
    assert archive_prune_protect_vs_removed_delta(
        True, 20, lean_bit=lean_hq
    ) == (None, "", "", False)
    assert archive_prune_protect_vs_removed_delta(
        80, False, lean_bit=lean_hq
    ) == (None, "", "", False)
    # Bool lean refuse — str(True) must not unlock Δ without a real lean.
    assert archive_prune_protect_vs_removed_delta(
        80, 20, lean_bit=True  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert archive_prune_protect_vs_removed_delta(
        80, 20, lean_bit=False  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert (
        archive_prune_protect_vs_removed_delta_lead(
            60, "wide", lean_vs_delta="align · wide"
        )
        == "protect"
    )
    assert (
        archive_prune_protect_vs_removed_delta_lead(
            -60, "wide", lean_vs_delta="align · wide"
        )
        == "removed"
    )
    assert (
        archive_prune_protect_vs_removed_delta_lead(
            0, "thin", lean_vs_delta="align · thin"
        )
        == ""
    )
    assert archive_prune_protect_vs_removed_delta_lead(60, "wide") == ""
    assert (
        archive_prune_protect_vs_removed_delta_lead(
            True, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert archive_prune_protect_vs_removed_delta_lead_size(
        80, 20, delta_lead="protect"
    ) == (4.0, 80.0, 20.0)
    assert archive_prune_protect_vs_removed_delta_lead_size(
        20, 80, delta_lead="removed"
    ) == (4.0, 80.0, 20.0)
    assert archive_prune_protect_vs_removed_delta_lead_size(
        100, 0, delta_lead="protect"
    ) == (None, None, None)
    assert archive_prune_protect_vs_removed_delta_lead_size(
        80, 20, delta_lead=""
    ) == (None, None, None)
    assert archive_prune_protect_vs_removed_delta_lead_size(
        True, 20, delta_lead="protect"
    ) == (None, None, None)


def test_archive_prune_shares_keep_live_tenth() -> None:
    """2/3 must print 66.7%, not whole 67%."""
    bit = archive_prune_bit(2, 1, 3)
    assert bit is not None
    assert "protect · 33.3%" in bit
    assert "removed hot · 66.7%" in bit
    assert "33%" not in bit.replace("33.3%", "")
    assert "67%" not in bit.replace("66.7%", "")
    assert "Δ wide · -33.4pp" in bit
    assert "Δ lead size sides · removed 66.7% · protect 33.3%" in bit
    share = archive_prune_protect_share(2, 1, 3)
    assert share[2] == 33.3
    rem = archive_prune_removed_share(2, 1, 3)
    assert rem[2] == 66.7
    pp, sev, lvd, warn = archive_prune_protect_vs_removed_delta(
        33.3,
        66.7,
        lean_bit="protect vs removed clash · protect ok · removed hot",
    )
    assert (pp, sev, lvd, warn) == (-33.4, "wide", "align · wide", False)


def test_archive_prune_shares_keep_tiny_nonzero() -> None:
    """A real 1/5000 protect share must not print quiet · 0%."""
    share = archive_prune_protect_share(4999, 1, 5000)
    assert share[0] == "protect quiet · 0.02%"
    assert share[2] == 0.02
    bit = archive_prune_bit(4999, 1, 5000)
    assert bit is not None
    assert "protect quiet · 0.02%" in bit
    assert "quiet · 0%" not in bit


def test_cleanup_old_archives(tmp_path: Path):
    scanner = MarketScanner.__new__(MarketScanner)
    archive = tmp_path / "archive"
    archive.mkdir()

    old = archive / "opportunities_20200101_000000.json"
    old.write_text("{}")
    old_txt = archive / "opportunities_20200101_000000.txt"
    old_txt.write_text("old")
    _age(old, 30)
    _age(old_txt, 30)

    recent = archive / "opportunities_20260725_120000.json"
    recent.write_text("{}")

    removed = scanner.cleanup_old_archives(archive, keep_days=7)
    assert removed == 1
    assert not old.exists()
    assert not old_txt.exists()
    assert recent.exists()


def test_cleanup_speaks_protect_removed_share(tmp_path: Path, capsys):
    """Aged keep-newest + drop speak protect/removed share (not bare removed)."""
    scanner = MarketScanner.__new__(MarketScanner)
    archive = tmp_path / "archive"
    archive.mkdir()

    # Two aged publishes: newest is protected; older is dropped.
    older = archive / "opportunities_20200101_000000.json"
    older.write_text("{}")
    older_txt = archive / "opportunities_20200101_000000.txt"
    older_txt.write_text("older")
    _age(older, 40)
    _age(older_txt, 40)

    newest = archive / "opportunities_20200201_000000.json"
    newest.write_text("{}")
    newest_txt = archive / "opportunities_20200201_000000.txt"
    newest_txt.write_text("newest")
    _age(newest, 30)
    _age(newest_txt, 30)

    removed = scanner.cleanup_old_archives(archive, keep_days=7)
    assert removed == 1
    assert newest.exists()
    assert not older.exists()
    out = capsys.readouterr().out
    assert "archive prune · 1 removed · 1 protected" in out
    assert "protect hot · 50%" in out
    assert "protect vs removed clash · protect hot · removed hot" in out
    assert "Δ thin · 0pp" in out
    assert "lean vs Δ align · thin" in out
    assert "removed hot · 50%" in out


def test_cleanup_keeps_latest_symlink_target(tmp_path: Path):
    """Age prune must not delete the file ``*_latest`` points at (#682)."""
    scanner = MarketScanner.__new__(MarketScanner)
    archive = tmp_path / "archive"
    archive.mkdir()

    pinned = archive / "opportunities_20200101_000000.json"
    pinned.write_text('{"pin": true}')
    pinned_txt = archive / "opportunities_20200101_000000.txt"
    pinned_txt.write_text("pin")
    _age(pinned, 40)
    _age(pinned_txt, 40)

    stray = archive / "opportunities_20200115_000000.json"
    stray.write_text("{}")
    stray_txt = archive / "opportunities_20200115_000000.txt"
    stray_txt.write_text("stray")
    _age(stray, 35)
    _age(stray_txt, 35)

    newest = archive / "opportunities_20200201_000000.json"
    newest.write_text("{}")
    newest_txt = archive / "opportunities_20200201_000000.txt"
    newest_txt.write_text("newest")
    _age(newest, 20)
    _age(newest_txt, 20)

    (archive / "opportunities_latest.json").symlink_to(pinned.name)
    (archive / "opportunities_latest.txt").symlink_to(pinned_txt.name)

    removed = scanner.cleanup_old_archives(archive, keep_days=7)
    # Symlink target + newest protected; middle stray pair is pruned;
    # #685 heal retargets *_latest to newest (stale pin no longer left).
    assert removed == 1
    assert pinned.exists()
    assert pinned_txt.exists()
    assert newest.exists()
    assert not stray.exists()
    assert not stray_txt.exists()
    assert (archive / "opportunities_latest.json").resolve() == newest.resolve()
    assert (archive / "opportunities_latest.txt").resolve() == newest_txt.resolve()


def test_cleanup_keeps_newest_when_all_past_cutoff(tmp_path: Path):
    """When every timestamped pair is stale, keep the newest publish."""
    scanner = MarketScanner.__new__(MarketScanner)
    archive = tmp_path / "archive"
    archive.mkdir()

    older = archive / "opportunities_20200101_000000.json"
    older.write_text("{}")
    older_txt = archive / "opportunities_20200101_000000.txt"
    older_txt.write_text("older")
    _age(older, 40)
    _age(older_txt, 40)

    newest = archive / "opportunities_20200201_000000.json"
    newest.write_text('{"newest": true}')
    newest_txt = archive / "opportunities_20200201_000000.txt"
    newest_txt.write_text("newest")
    _age(newest, 30)
    _age(newest_txt, 30)

    removed = scanner.cleanup_old_archives(archive, keep_days=7)
    assert removed == 1
    assert not older.exists()
    assert not older_txt.exists()
    assert newest.exists()
    assert newest_txt.exists()
    assert (archive / "opportunities_latest.json").resolve() == newest.resolve()
    assert (archive / "opportunities_latest.txt").resolve() == newest_txt.resolve()


def test_heal_opportunities_latest_pin_stale_dangling_missing(tmp_path: Path):
    """#685: retarget missing / dangling / stale *_latest to newest."""
    archive = tmp_path / "archive"
    archive.mkdir()
    older = archive / "opportunities_20200101_000000.json"
    older.write_text('{"old": true}')
    (archive / "opportunities_20200101_000000.txt").write_text("old")
    newest = archive / "opportunities_20200201_120000.json"
    newest.write_text('{"new": true}')
    newest_txt = archive / "opportunities_20200201_120000.txt"
    newest_txt.write_text("new")

    # Stale pin → heal to newest.
    (archive / "opportunities_latest.json").symlink_to(older.name)
    assert MarketScanner.heal_opportunities_latest_pin(archive) is True
    assert (archive / "opportunities_latest.json").resolve() == newest.resolve()
    assert (archive / "opportunities_latest.txt").resolve() == newest_txt.resolve()
    # Already on newest → no-op.
    assert MarketScanner.heal_opportunities_latest_pin(archive) is False

    # Dangling → heal.
    (archive / "opportunities_latest.json").unlink()
    (archive / "opportunities_latest.json").symlink_to("opportunities_gone.json")
    assert MarketScanner.heal_opportunities_latest_pin(archive) is True
    assert (archive / "opportunities_latest.json").resolve() == newest.resolve()

    # Missing → create.
    (archive / "opportunities_latest.json").unlink()
    (archive / "opportunities_latest.txt").unlink()
    assert MarketScanner.heal_opportunities_latest_pin(archive) is True
    assert (archive / "opportunities_latest.json").resolve() == newest.resolve()
    assert (archive / "opportunities_latest.txt").resolve() == newest_txt.resolve()
