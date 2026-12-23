"""Losing autoresearch reverts must not wipe unrelated product work."""

from __future__ import annotations

import subprocess
from pathlib import Path

from stock_checker.autoresearch_git import (
    STRATEGY_REL,
    commit_strategy_only,
    revert_losing_experiment,
)


def _git(root: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=root,
        text=True,
        capture_output=True,
        check=True,
    )
    return proc.stdout.strip()


def _init_repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    strategy = root / STRATEGY_REL
    strategy.parent.mkdir(parents=True)
    strategy.write_text("keep-strategy\n", encoding="utf-8")
    (root / "desk.py").write_text("product-keep\n", encoding="utf-8")
    _git(root, "init")
    _git(root, "config", "user.email", "autoresearch-test@example.invalid")
    _git(root, "config", "user.name", "Autoresearch Test")
    _git(root, "add", "--", STRATEGY_REL, "desk.py")
    _git(root, "commit", "-m", "keep")
    return root


def test_revert_losing_experiment_preserves_dirty_product_file(tmp_path: Path) -> None:
    root = _init_repo(tmp_path)
    keep = _git(root, "rev-parse", "--short", "HEAD")
    strategy = root / STRATEGY_REL
    strategy.write_text("losing-strategy\n", encoding="utf-8")
    exp = commit_strategy_only(root, "exp: lose")
    (root / "desk.py").write_text("product-wip\n", encoding="utf-8")

    status = revert_losing_experiment(root, keep, exp)

    assert status == "reverted"
    assert _git(root, "rev-parse", "--short", "HEAD") == keep
    assert strategy.read_text(encoding="utf-8") == "keep-strategy\n"
    assert (root / "desk.py").read_text(encoding="utf-8") == "product-wip\n"


def test_commit_strategy_only_ignores_other_staged_files(tmp_path: Path) -> None:
    root = _init_repo(tmp_path)
    (root / STRATEGY_REL).write_text("exp-strategy\n", encoding="utf-8")
    (root / "desk.py").write_text("staged-product\n", encoding="utf-8")
    _git(root, "add", "--", "desk.py")

    commit_strategy_only(root, "exp: strategy only")

    committed = _git(root, "show", "--name-only", "--pretty=format:", "HEAD")
    assert committed.splitlines() == [STRATEGY_REL]
    staged = _git(root, "diff", "--cached", "--name-only")
    assert "desk.py" in staged.splitlines()


def test_revert_skips_rewind_when_head_moved(tmp_path: Path) -> None:
    root = _init_repo(tmp_path)
    keep = _git(root, "rev-parse", "--short", "HEAD")
    (root / STRATEGY_REL).write_text("losing-strategy\n", encoding="utf-8")
    exp = commit_strategy_only(root, "exp: lose")
    (root / "desk.py").write_text("product-commit\n", encoding="utf-8")
    _git(root, "add", "--", "desk.py")
    _git(root, "commit", "-m", "product ship")
    product = _git(root, "rev-parse", "--short", "HEAD")

    status = revert_losing_experiment(root, keep, exp)

    assert status == "skipped_head_moved"
    assert _git(root, "rev-parse", "--short", "HEAD") == product
    assert (root / "desk.py").read_text(encoding="utf-8") == "product-commit\n"
    assert (root / STRATEGY_REL).read_text(encoding="utf-8") == "keep-strategy\n"


def test_revert_does_not_rewind_past_product_commit_under_experiment(
    tmp_path: Path,
) -> None:
    """A product pull/commit during the tick must survive discard.

    Live 2026-12-23: tick snapped keep at e5b36833, improve fast-forwarded
    to 0c5d700a, then discard ``reset --soft`` to the stale keep and left
    local ``main`` behind origin.
    """
    root = _init_repo(tmp_path)
    keep = _git(root, "rev-parse", "--short", "HEAD")
    (root / "desk.py").write_text("product-commit\n", encoding="utf-8")
    _git(root, "add", "--", "desk.py")
    _git(root, "commit", "-m", "product ship")
    product = _git(root, "rev-parse", "--short", "HEAD")
    (root / STRATEGY_REL).write_text("losing-strategy\n", encoding="utf-8")
    exp = commit_strategy_only(root, "exp: lose")

    status = revert_losing_experiment(root, keep, exp)

    assert status == "reverted_kept_product"
    assert _git(root, "rev-parse", "--short", "HEAD") == product
    assert (root / "desk.py").read_text(encoding="utf-8") == "product-commit\n"
    assert (root / STRATEGY_REL).read_text(encoding="utf-8") == "keep-strategy\n"
