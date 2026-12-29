#!/usr/bin/env python3
"""Offline tests for desk repo footer metadata."""

import json
import subprocess
from pathlib import Path

import pytest

from openbb_backend.repo_meta import (
    BUILD_INFO_SHORT_SHA_CHARS,
    REPO_SHORT_SHA_CHARS,
    _clip_repo_short_sha,
    _coerce_repo_short_sha_chars,
    _git_log,
    _parse_git_date,
    load_repo_meta,
    write_build_info,
)


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        [
            "git",
            "-c",
            "user.name=desk-test",
            "-c",
            "user.email=desk-test@example.com",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "init.defaultBranch=main",
            *args,
        ],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def _init_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init")
    (repo / "note.txt").write_text("product\n", encoding="utf-8")
    _git(repo, "add", "note.txt")
    _git(repo, "commit", "-m", "Speak desk help copy with glance ASCII minus.")
    return repo


def _commit(repo: Path, body: str, message: str) -> str:
    (repo / "note.txt").write_text(body, encoding="utf-8")
    _git(repo, "add", "note.txt")
    _git(repo, "commit", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def git_available() -> None:
    try:
        subprocess.run(
            ["git", "--version"],
            capture_output=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("git is required for footer SHA honesty tests")


def test_parse_git_date_utc():
    iso, display = _parse_git_date("2026-07-26T14:30:00+02:00")
    assert iso == "2026-07-26T12:30:00Z"
    assert "UTC" in display


def test_load_repo_meta_from_probe():
    meta = load_repo_meta(
        repo_url="https://github.com/raro42/ai-stock-checker",
        git_probe=lambda: {
            "sha": "abc123def456",
            "short_sha": "abc123d",
            "message": "style desk links with a shared palette",
            "committed_at": "2026-07-26T10:43:00Z",
            "committed_at_display": "2026-07-26 10:43 UTC",
        },
    )
    assert meta["available"] is True
    assert meta["short_sha"] == "abc123d"
    assert meta["commit_url"].endswith("/commit/abc123def456")
    assert "shared palette" in meta["message"]


def test_load_repo_meta_missing():
    meta = load_repo_meta(git_probe=lambda: None)
    assert meta["available"] is False
    assert meta["url"].endswith("ai-stock-checker")


def test_repo_short_sha_clip_refuses_bool_ceiling() -> None:
    """True→1 must not invent a one-char footer SHA; False must not wipe."""
    full = "deadbeefcafebabe01234567"
    default = _clip_repo_short_sha(full)
    assert len(default) == REPO_SHORT_SHA_CHARS
    assert default == full[:REPO_SHORT_SHA_CHARS]
    assert _clip_repo_short_sha(full, True) == default
    assert _clip_repo_short_sha(full, False) == default
    assert _clip_repo_short_sha(full, 0) == default
    assert _coerce_repo_short_sha_chars(True) == REPO_SHORT_SHA_CHARS
    assert _coerce_repo_short_sha_chars(False) == REPO_SHORT_SHA_CHARS
    assert _clip_repo_short_sha(full, 4) == full[:4]

    build = _clip_repo_short_sha(full, default=BUILD_INFO_SHORT_SHA_CHARS)
    assert len(build) == BUILD_INFO_SHORT_SHA_CHARS
    assert _clip_repo_short_sha(
        full, True, default=BUILD_INFO_SHORT_SHA_CHARS
    ) == build
    assert _clip_repo_short_sha(
        full, False, default=BUILD_INFO_SHORT_SHA_CHARS
    ) == build
    assert (
        _coerce_repo_short_sha_chars(True, BUILD_INFO_SHORT_SHA_CHARS)
        == BUILD_INFO_SHORT_SHA_CHARS
    )


def test_load_repo_meta_fallback_sha_refuses_bool_ceiling() -> None:
    """Missing short_sha falls back to clipped full SHA — bool cannot invent."""
    full = "abcdef0123456789deadbeef"
    meta = load_repo_meta(
        git_probe=lambda: {
            "sha": full,
            "short_sha": "",
            "message": "footer claim honesty",
            "committed_at": "2026-11-26T18:00:00Z",
            "committed_at_display": "2026-11-26 18:00 UTC",
        },
        short_sha_n=True,
    )
    assert meta["short_sha"] == full[:REPO_SHORT_SHA_CHARS]
    thin = load_repo_meta(
        git_probe=lambda: {
            "sha": full,
            "short_sha": "",
            "message": "footer claim honesty",
            "committed_at": "2026-11-26T18:00:00Z",
            "committed_at_display": "2026-11-26 18:00 UTC",
        },
        short_sha_n=3,
    )
    assert thin["short_sha"] == full[:3]


def test_write_build_info_writes_utf8(tmp_path: Path, monkeypatch):
    """tradermonty #737: build_info.json write stamps utf-8 (not locale)."""
    seen: dict[str, object] = {}
    real_write = Path.write_text

    def _spy(self: Path, data, encoding=None, errors=None, newline=None):
        if self.name == "build_info.json":
            seen["encoding"] = encoding
        return real_write(
            self, data, encoding=encoding, errors=errors, newline=newline
        )

    monkeypatch.setattr(Path, "write_text", _spy)
    path = tmp_path / "build_info.json"
    payload = write_build_info(path)
    assert seen.get("encoding") == "utf-8"
    raw = path.read_text(encoding="utf-8")
    assert json.loads(raw)["repo_url"] == payload["repo_url"]


def test_from_build_info_reads_utf8_and_refuses_undecodable(
    tmp_path: Path, monkeypatch
):
    """tradermonty #737: footer read matches utf-8 write; junk → missing."""
    import openbb_backend.repo_meta as rm

    path = tmp_path / "build_info.json"
    path.write_text(
        json.dumps(
            {
                "short_sha": "deadbeefcafe",
                "sha": "deadbeefcafe0123456789",
                "message": "München · 東京 footer",
                "committed_at": "2026-12-13T06:00:00Z",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(rm, "BUILD_INFO_PATH", path)
    got = rm._from_build_info()
    assert got is not None
    assert "München" in got["message"]
    assert "東京" in got["message"]
    assert got["short_sha"] == "deadbeefcafe"

    path.write_bytes(b'{"short_sha":"dead"}\n\xff\xfe')
    assert rm._from_build_info() is None
    # git_probe=None still tries build_info; undecodable → unavailable.
    monkeypatch.setattr(rm, "_git_log", lambda **_k: None)
    meta = load_repo_meta()
    assert meta["available"] is False


def test_git_log_skips_unpublished_exp_sha(
    tmp_path: Path, git_available: None
) -> None:
    """Overnight exp HEAD must not stamp a SHA GitHub origin/main never published."""
    repo = _init_repo(tmp_path)
    product = _git(repo, "rev-parse", "HEAD")
    _git(repo, "update-ref", "refs/remotes/origin/main", product)
    exp = _commit(repo, "experiment\n", "exp: Removed the hard volatility cap")
    assert exp != product
    got = _git_log(str(repo / ".git"))
    assert got is not None
    assert got["sha"] == product
    assert not got["message"].startswith("exp:")


def test_git_log_keeps_published_exp_sha(
    tmp_path: Path, git_available: None
) -> None:
    """A kept experiment that already matches origin/main may still show."""
    repo = _init_repo(tmp_path)
    exp = _commit(repo, "kept\n", "exp: keep the milder volume floor")
    _git(repo, "update-ref", "refs/remotes/origin/main", exp)
    got = _git_log(str(repo / ".git"))
    assert got is not None
    assert got["sha"] == exp
    assert got["message"].startswith("exp:")


def test_git_log_keeps_unpublished_product_sha(
    tmp_path: Path, git_available: None
) -> None:
    """Product HEAD stays even when it is ahead of origin/main."""
    repo = _init_repo(tmp_path)
    published = _git(repo, "rev-parse", "HEAD")
    _git(repo, "update-ref", "refs/remotes/origin/main", published)
    product = _commit(
        repo, "ship\n", "Skip unpublished overnight exp SHA on the desk footer."
    )
    got = _git_log(str(repo / ".git"))
    assert got is not None
    assert got["sha"] == product
    assert got["sha"] != published


def test_git_log_keeps_exp_sha_without_origin(
    tmp_path: Path, git_available: None
) -> None:
    """No origin/main means the footer cannot name a GitHub sibling."""
    repo = _init_repo(tmp_path)
    exp = _commit(repo, "local-only\n", "exp: local keep without a remote")
    got = _git_log(str(repo / ".git"))
    assert got is not None
    assert got["sha"] == exp
    assert got["message"].startswith("exp:")
