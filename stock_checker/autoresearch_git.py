"""Safe keep/revert git helpers for overnight autoresearch.

Ollama and param workers share the product working tree with the hourly
improve loop. ``git reset --hard`` on discard wiped uncommitted desk/docs
work. Revert only ``experiment_strategy.py`` and refuse to rewind HEAD when
a product commit landed during the tick.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

STRATEGY_REL = "stock_checker/experiment_strategy.py"


def _git(
    root: Path, *args: str, check: bool = True
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=root,
        text=True,
        capture_output=True,
        check=check,
    )


def git_short_head(root: Path) -> str:
    return _git(root, "rev-parse", "--short", "HEAD").stdout.strip()


def _full_hash(root: Path, rev: str) -> str:
    return _git(root, "rev-parse", rev).stdout.strip()


def commit_strategy_only(root: Path, message: str) -> str:
    """Commit only the experiment strategy file, even if other paths are staged."""
    _git(root, "add", "--", STRATEGY_REL)
    _git(root, "commit", "-m", message, "--", STRATEGY_REL)
    return git_short_head(root)


def revert_losing_experiment(
    root: Path,
    keep_commit: str,
    experiment_commit: str,
) -> str:
    """Drop a losing experiment without wiping unrelated product work.

    Returns ``reverted`` when HEAD was the experiment commit, or
    ``skipped_head_moved`` when a later commit must stay. Never uses
    ``reset --hard``.

    ``keep_commit`` is the tick-start snapshot. If a product pull/commit
    landed before the experiment commit, rewind only to the experiment
    parent — not to that stale keep SHA.
    """
    keep = _full_hash(root, keep_commit)
    exp = _full_hash(root, experiment_commit)
    head = _full_hash(root, "HEAD")
    if head != exp:
        _git(root, "checkout", keep, "--", STRATEGY_REL)
        return "skipped_head_moved"
    exp_parent = _full_hash(root, f"{exp}^")
    _git(root, "reset", "--soft", exp_parent)
    _git(root, "checkout", keep, "--", STRATEGY_REL)
    if exp_parent != keep:
        return "reverted_kept_product"
    return "reverted"
