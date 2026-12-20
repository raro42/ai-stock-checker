#!/usr/bin/env python3
"""Watch curated GitHub repos for new commits and releases.

Writes:
  data/github_watch/state.json   — last-seen SHAs / tags (local)
  data/github_watch/latest.json  — machine digest for desk / scripts
  data/github_watch/latest.md    — human digest
  docs/history/github_watch_YYYY-MM-DD.md — dated copy when --archive

Uses `gh api` when available, else HTTPS + optional GITHUB_TOKEN.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WATCHLIST = ROOT / "config" / "github_watchlist.json"
DEFAULT_STATE_DIR = ROOT / "data" / "github_watch"

# Adaptive cadence: check ~½ of the average commit gap, clamped.
MIN_CHECK_INTERVAL_SEC = 3 * 3600  # hot repos
MAX_CHECK_INTERVAL_SEC = 7 * 86400  # cold / archived
DEFAULT_CHECK_INTERVAL_SEC = 2 * 86400
MIN_LOOP_SLEEP_SEC = 15 * 60
MAX_LOOP_SLEEP_SEC = 12 * 3600


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _cached_tip_message(row: object) -> str:
    """Last published tip text, or the newest cached commit message.

    Skip / unchanged / fetch-error paths used to persist ``tip_message=""``
    even when the prior digest still held the commit list. Ideas then said
    "no tip messages yet" while Watched repos already named last-commit dates.
    """
    if not isinstance(row, dict):
        return ""
    tip = str(row.get("tip_message") or "").strip()
    if tip:
        return tip
    commits = row.get("commits") or []
    if isinstance(commits, list) and commits and isinstance(commits[0], dict):
        return str(commits[0].get("message") or "").strip()
    return ""


def _parse_iso(value: str) -> Optional[datetime]:
    if not value or not isinstance(value, str):
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def avg_commit_gap_seconds(commits: list[dict[str, Any]]) -> Optional[float]:
    """Mean seconds between consecutive commits (newest-first list)."""
    dates: list[datetime] = []
    for c in commits:
        dt = _parse_iso(str(c.get("date") or ""))
        if dt is not None:
            dates.append(dt)
    if len(dates) < 2:
        return None
    gaps = [(dates[i] - dates[i + 1]).total_seconds() for i in range(len(dates) - 1)]
    gaps = [g for g in gaps if g > 0]
    if not gaps:
        return None
    return sum(gaps) / len(gaps)


def _coerce_gap_sec(value: object) -> Optional[float]:
    """Finite positive gap seconds, else None.

    tradermonty #700/#655 + xang1234/portfolio AI: refuse bool —
    ``isinstance(True, (int, float))`` / ``float(True)→1`` must not invent a
    1s avg gap (½ → MIN recheck) or ``86400 commits/day``.
    """
    if value is None or isinstance(value, bool):
        return None
    if not isinstance(value, (int, float)):
        return None
    try:
        gap = float(value)
    except (TypeError, ValueError):
        return None
    if gap != gap or gap <= 0:  # NaN / non-positive
        return None
    return gap


def interval_from_cadence(
    avg_gap_sec: object = None,
    *,
    archived: bool = False,
    single_commit_age_sec: object = None,
) -> int:
    """Map commit cadence → next re-check interval (seconds)."""
    if archived:
        return MAX_CHECK_INTERVAL_SEC
    gap = _coerce_gap_sec(avg_gap_sec)
    age = _coerce_gap_sec(single_commit_age_sec)
    if gap is not None:
        # Recheck about halfway to the next expected commit.
        raw = gap * 0.5
    elif age is not None:
        # One sample: wait longer if the tip is already old.
        raw = max(age * 0.5, DEFAULT_CHECK_INTERVAL_SEC)
    else:
        raw = float(DEFAULT_CHECK_INTERVAL_SEC)
    return int(max(MIN_CHECK_INTERVAL_SEC, min(MAX_CHECK_INTERVAL_SEC, raw)))


def commits_per_day(avg_gap_sec: object = None) -> float:
    gap = _coerce_gap_sec(avg_gap_sec)
    if gap is None:
        return 0.0
    return 86400.0 / gap


def _coerce_check_interval_sec(
    value: object, *, default: int = DEFAULT_CHECK_INTERVAL_SEC
) -> int:
    """Stored recheck interval — refuse bool ``True→1s`` invent."""
    gap = _coerce_gap_sec(value)
    if gap is None:
        return int(default)
    return int(max(MIN_CHECK_INTERVAL_SEC, min(MAX_CHECK_INTERVAL_SEC, gap)))


def _coerce_commits_per_day_rate(value: object) -> float:
    """Persisted cpd display — refuse bool ``True→1`` invent."""
    if value is None or isinstance(value, bool):
        return 0.0
    if not isinstance(value, (int, float)):
        return 0.0
    try:
        rate = float(value)
    except (TypeError, ValueError):
        return 0.0
    if rate != rate or rate < 0:
        return 0.0
    return rate


def _coerce_nonneg_count(value: object) -> int:
    """Non-negative meter count — refuse bool ``True→1`` invent."""
    if value is None or isinstance(value, bool):
        return 0
    if not isinstance(value, (int, float)):
        return 0
    try:
        n = int(value)
    except (TypeError, ValueError):
        return 0
    if n < 0:
        return 0
    return n


def _coerce_star_count(value: object) -> int:
    """Non-negative star count — refuse bool ``True→1★`` invent.

    tradermonty #700/#655 + xang1234/portfolio AI: desk already refuses bool
    stars on read; writer ``int(stargazers_count or 0)`` / damaged state must
    not persist a fake 1★ into the Ideas digest.
    """
    return _coerce_nonneg_count(value)


def _coerce_loop_sleep_sec(
    value: object, *, default: int = DEFAULT_CHECK_INTERVAL_SEC
) -> int:
    """Host-loop sleep seconds — refuse bool ``True→1s`` invent.

    Desk already refuses bool digest sleep via ``_sample_count`` peers;
    writer ``next_sleep_sec=True`` must not persist a 1s Ideas cadence.
    """
    if value is None or isinstance(value, bool):
        return int(default)
    if not isinstance(value, (int, float)):
        return int(default)
    try:
        n = float(value)
    except (TypeError, ValueError):
        return int(default)
    if n != n or n < 0:  # NaN
        return int(default)
    return int(max(MIN_LOOP_SLEEP_SEC, min(MAX_LOOP_SLEEP_SEC, n)))


def _coerce_gap_hours(value: object) -> Optional[float]:
    """Avg gap hours for cadence display — refuse bool ``True→1.0h`` invent."""
    if value is None or isinstance(value, bool):
        return None
    if not isinstance(value, (int, float)):
        return None
    try:
        hours = float(value)
    except (TypeError, ValueError):
        return None
    if hours != hours or hours < 0:
        return None
    return hours


def _coerce_page_limit(
    value: object, *, default: int, ceiling: int = 100
) -> int:
    """GitHub ``per_page`` / commit strip — refuse bool ``True→1`` invent.

    tradermonty #700/#655 + xang1234/portfolio AI after cadence refuse: a
    damaged ``commits=True`` / ``releases=True`` must not invent a one-row
    tip strip (``per_page=1``) that looks like a quiet repo.
    """
    if value is None or isinstance(value, bool):
        return int(default)
    if not isinstance(value, (int, float)):
        return int(default)
    try:
        n = int(value)
    except (TypeError, ValueError):
        return int(default)
    if n <= 0:
        return int(default)
    return int(min(ceiling, n))


def is_repo_due(prev: dict[str, Any], now: Optional[datetime] = None) -> bool:
    now = now or _now()
    nxt = _parse_iso(str(prev.get("next_check_at") or ""))
    if nxt is None:
        return True
    return now >= nxt


def next_sleep_seconds(state: dict[str, Any], now: Optional[datetime] = None) -> int:
    """Seconds until the soonest due repo (clamped for the host loop)."""
    now = now or _now()
    soonest: Optional[float] = None
    for prev in (state.get("repos") or {}).values():
        nxt = _parse_iso(str(prev.get("next_check_at") or ""))
        if nxt is None:
            return MIN_LOOP_SLEEP_SEC
        delta = (nxt - now).total_seconds()
        if soonest is None or delta < soonest:
            soonest = delta
    if soonest is None:
        return DEFAULT_CHECK_INTERVAL_SEC
    return int(max(MIN_LOOP_SLEEP_SEC, min(MAX_LOOP_SLEEP_SEC, max(0, soonest))))


def load_watchlist(path: Path) -> list[dict[str, str]]:
    # tradermonty #737: utf-8 read — locale must not mangle why-notes.
    data = json.loads(path.read_text(encoding="utf-8"))
    repos = data.get("repos") or []
    out = []
    for row in repos:
        repo = (row.get("repo") or "").strip()
        if not repo or "/" not in repo:
            continue
        out.append({"repo": repo, "why": (row.get("why") or "").strip()})
    return out


def load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"repos": {}}
    try:
        # tradermonty #737: undecodable bytes → empty state (not a crash /
        # locale-garbled cadence map).
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        return {"repos": {}}


def save_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # tradermonty #737: utf-8 write parity with load_state / digest readers.
    path.write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )


class GitHubClient:
    """Thin client: prefer `gh api`, fall back to urllib."""

    def __init__(self, token: Optional[str] = None, use_gh: bool = True):
        self.token = (token or os.getenv("GITHUB_TOKEN") or "").strip() or None
        self.use_gh = use_gh and shutil.which("gh") is not None

    def get_json(self, path: str) -> Any:
        """path like /repos/owner/name/commits?per_page=5"""
        if self.use_gh:
            try:
                proc = subprocess.run(
                    ["gh", "api", path.lstrip("/")],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=60,
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    return json.loads(proc.stdout)
                # fall through on auth/rate errors
            except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError):
                pass

        url = f"https://api.github.com{path if path.startswith('/') else '/' + path}"
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "ai-stock-checker-github-watch",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as exc:
            body = _clip_http_body(exc.read().decode(errors="replace"))
            raise RuntimeError(f"GitHub HTTP {exc.code} for {path}: {body}") from exc


# Digest / Ideas tip short SHA — bare ``sha[:7]`` lied when bool (desk footer
# / Ideas tip-sha clip peers).
SHORT_SHA_CHARS = 7


def _coerce_short_sha_chars(
    value: object, default: int = SHORT_SHA_CHARS
) -> int:
    """Positive digest short-SHA ceiling, or ``default`` when bool/gap/≤0.

    FinRobot + xang1234 screener + tradermonty #700/#655 + portfolio AI:
    ``True→1`` must not invent a one-char digest/Ideas tip tag via
    ``sha[:True]``; ``False→0`` must not wipe (desk footer short-SHA /
    Ideas tip-sha clip peers — watch digest generator was still bare
    ``[:7]`` after footer refuse closed).
    """
    if value is None or isinstance(value, bool):
        return int(default)
    if not isinstance(value, (int, float)):
        return int(default)
    try:
        n = int(value)
    except (TypeError, ValueError):
        return int(default)
    if n <= 0:
        return int(default)
    return n


def _short_sha(sha: object, n: object = None) -> str:
    """Hard-truncate commit SHA for digest / Ideas tip (no ellipsis)."""
    ceiling = _coerce_short_sha_chars(SHORT_SHA_CHARS if n is None else n)
    return str(sha or "")[:ceiling]


# Digest repo description / commit subject — bare ``[:240]`` / ``[:160]`` lied
# when bool (short-SHA clip peers).
DESCRIPTION_CHARS = 240
COMMIT_MESSAGE_CHARS = 160


def _coerce_description_chars(
    value: object, default: int = DESCRIPTION_CHARS
) -> int:
    """Positive digest description ceiling, or ``default`` when bool/gap/≤0.

    FinRobot + xang1234 screener + tradermonty #700/#655 + portfolio AI:
    ``True→1`` must not invent a one-char repo blurb via ``desc[:True]``;
    ``False→0`` must not wipe (short-SHA clip peer — digest meta was still
    bare ``[:240]`` after SHA refuse closed).
    """
    if value is None or isinstance(value, bool):
        return int(default)
    if not isinstance(value, (int, float)):
        return int(default)
    try:
        n = int(value)
    except (TypeError, ValueError):
        return int(default)
    if n <= 0:
        return int(default)
    return n


def _clip_description(text: object, n: object = None) -> str:
    """Hard-truncate repo description for digest (no ellipsis)."""
    ceiling = _coerce_description_chars(DESCRIPTION_CHARS if n is None else n)
    return str(text or "")[:ceiling]


def _coerce_commit_message_chars(
    value: object, default: int = COMMIT_MESSAGE_CHARS
) -> int:
    """Positive digest commit-subject ceiling, or ``default`` when bool/gap/≤0.

    FinRobot + xang1234 screener + tradermonty #700/#655 + portfolio AI:
    ``True→1`` must not invent a one-char subject via ``msg[:True]``;
    ``False→0`` must not wipe (description / short-SHA clip peers — digest
    activity was still bare ``[:160]`` after SHA refuse closed).
    """
    if value is None or isinstance(value, bool):
        return int(default)
    if not isinstance(value, (int, float)):
        return int(default)
    try:
        n = int(value)
    except (TypeError, ValueError):
        return int(default)
    if n <= 0:
        return int(default)
    return n


def _clip_commit_message(text: object, n: object = None) -> str:
    """First-line hard-truncate for digest commit subjects (no ellipsis)."""
    ceiling = _coerce_commit_message_chars(
        COMMIT_MESSAGE_CHARS if n is None else n
    )
    first = str(text or "").split("\n", 1)[0]
    return first[:ceiling]


# Digest ISO date display — bare ``[:10]`` lied when bool (description /
# message clip peers).
DATE_CHARS = 10


def _coerce_date_chars(value: object, default: int = DATE_CHARS) -> int:
    """Positive digest date ceiling, or ``default`` when bool/gap/≤0.

    FinRobot + xang1234 screener + tradermonty #700/#655 + portfolio AI:
    ``True→1`` must not invent a one-char date via ``date[:True]``;
    ``False→0`` must not wipe (description / message clip peers — digest
    commit/release stamps were still bare ``[:10]`` after message refuse
    closed).
    """
    if value is None or isinstance(value, bool):
        return int(default)
    if not isinstance(value, (int, float)):
        return int(default)
    try:
        n = int(value)
    except (TypeError, ValueError):
        return int(default)
    if n <= 0:
        return int(default)
    return n


def _clip_date(text: object, n: object = None) -> str:
    """Hard-truncate ISO stamps to YYYY-MM-DD for digest (no ellipsis)."""
    ceiling = _coerce_date_chars(DATE_CHARS if n is None else n)
    return str(text or "")[:ceiling]


# GitHub HTTP error body — bare ``[:300]`` lied when bool (date / description
# clip peers).
HTTP_BODY_CHARS = 300


def _coerce_http_body_chars(
    value: object, default: int = HTTP_BODY_CHARS
) -> int:
    """Positive HTTP error-body ceiling, or ``default`` when bool/gap/≤0.

    FinRobot + xang1234 screener + tradermonty #700/#655 + portfolio AI:
    ``True→1`` must not invent a one-char API error snippet via
    ``body[:True]``; ``False→0`` must not wipe (date / description clip
    peers — urllib HTTPError path was still bare ``[:300]`` after date
    refuse closed).
    """
    if value is None or isinstance(value, bool):
        return int(default)
    if not isinstance(value, (int, float)):
        return int(default)
    try:
        n = int(value)
    except (TypeError, ValueError):
        return int(default)
    if n <= 0:
        return int(default)
    return n


def _clip_http_body(text: object, n: object = None) -> str:
    """Hard-truncate GitHub API error bodies for RuntimeError (no ellipsis)."""
    ceiling = _coerce_http_body_chars(HTTP_BODY_CHARS if n is None else n)
    return str(text or "")[:ceiling]


# Digest idea-bullet strip — bare ``ideas[:40]`` / console ``[:12]`` lied when
# bool (HTTP-body / date clip peers).
IDEA_BULLET_CAP = 40
IDEA_BULLET_PRINT_CAP = 12


def _coerce_idea_bullet_cap(
    value: object, default: int = IDEA_BULLET_CAP
) -> int:
    """Positive idea-bullet list ceiling, or ``default`` when bool/gap/≤0.

    FinRobot + xang1234 screener + tradermonty #700/#655 + portfolio AI:
    ``True→1`` must not invent a one-bullet digest strip via ``ideas[:True]``;
    ``False→0`` must not wipe (HTTP-body / date clip peers — digest persist
    was still bare ``[:40]`` after HTTP-body refuse closed).
    """
    if value is None or isinstance(value, bool):
        return int(default)
    if not isinstance(value, (int, float)):
        return int(default)
    try:
        n = int(value)
    except (TypeError, ValueError):
        return int(default)
    if n <= 0:
        return int(default)
    return n


def _coerce_idea_bullet_print_cap(
    value: object, default: int = IDEA_BULLET_PRINT_CAP
) -> int:
    """Positive console idea-bullet ceiling, or ``default`` when bool/gap/≤0.

    Same claim-honesty as persist cap — CLI print was still bare ``[:12]``.
    """
    return _coerce_idea_bullet_cap(value, default=default)


def _clip_idea_bullets(items: object, n: object = None) -> list:
    """Hard-cap idea-bullet lists for digest persist (no invented 1-row strip)."""
    ceiling = _coerce_idea_bullet_cap(IDEA_BULLET_CAP if n is None else n)
    if not isinstance(items, (list, tuple)):
        return []
    return list(items)[:ceiling]


def _clip_idea_bullets_print(items: object, n: object = None) -> list:
    """Hard-cap idea-bullet lists for CLI print."""
    ceiling = _coerce_idea_bullet_print_cap(
        IDEA_BULLET_PRINT_CAP if n is None else n
    )
    if not isinstance(items, (list, tuple)):
        return []
    return list(items)[:ceiling]


# Tip-window / digest list caps — bare ``commits[:3]`` / ``releases[:1]`` /
# markdown ``new_c[:8]`` / ``new_r[:5]`` lied when bool (idea-bullet peers).
TIP_COMMIT_CAP = 3
TIP_RELEASE_CAP = 1
DIGEST_COMMIT_PRINT_CAP = 8
DIGEST_RELEASE_PRINT_CAP = 5


def _clip_list_cap(items: object, n: object, *, default: int) -> list:
    """Hard-cap tip/digest lists (no invented 1-row strip via ``[:True]``)."""
    ceiling = _coerce_idea_bullet_cap(
        default if n is None else n, default=default
    )
    if not isinstance(items, (list, tuple)):
        return []
    return list(items)[:ceiling]


def _clip_tip_commits(items: object, n: object = None) -> list:
    """First-seen tip commit window — refuse bool ``True→1`` invent."""
    return _clip_list_cap(items, n, default=TIP_COMMIT_CAP)


def _clip_tip_releases(items: object, n: object = None) -> list:
    """First-seen tip release window — refuse bool ``True→1`` invent."""
    return _clip_list_cap(items, n, default=TIP_RELEASE_CAP)


def _clip_digest_commits(items: object, n: object = None) -> list:
    """Digest markdown commit strip — refuse bool ``True→1`` invent."""
    return _clip_list_cap(items, n, default=DIGEST_COMMIT_PRINT_CAP)


def _clip_digest_releases(items: object, n: object = None) -> list:
    """Digest markdown release strip — refuse bool ``True→1`` invent."""
    return _clip_list_cap(items, n, default=DIGEST_RELEASE_PRINT_CAP)


def fetch_repo_meta(client: GitHubClient, repo: str) -> dict[str, Any]:
    try:
        meta = client.get_json(f"/repos/{repo}") or {}
    except Exception as exc:  # noqa: BLE001
        return {"repo": repo, "error": str(exc)}
    return {
        "repo": repo,
        "url": meta.get("html_url") or f"https://github.com/{repo}",
        "description": _clip_description(meta.get("description") or ""),
        "stars": _coerce_star_count(meta.get("stargazers_count")),
        "pushed_at": meta.get("pushed_at") or "",
        "default_branch": meta.get("default_branch") or "main",
        "archived": bool(meta.get("archived")),
        "error": None,
    }


def fetch_repo_activity(
    client: GitHubClient, repo: str, *, commits: object = 8, releases: object = 3
) -> dict[str, Any]:
    commits_n = _coerce_page_limit(commits, default=8)
    releases_n = _coerce_page_limit(releases, default=3)
    meta = fetch_repo_meta(client, repo)
    if meta.get("error"):
        return {**meta, "commits": [], "releases": []}

    commit_rows: list[dict[str, Any]] = []
    try:
        raw = client.get_json(f"/repos/{repo}/commits?per_page={commits_n}") or []
        if isinstance(raw, list):
            for c in raw:
                commit = c.get("commit") or {}
                author = commit.get("author") or {}
                commit_rows.append(
                    {
                        "sha": c.get("sha") or "",
                        "short": _short_sha(c.get("sha") or ""),
                        "message": _clip_commit_message(commit.get("message") or ""),
                        "date": author.get("date") or "",
                        "url": c.get("html_url")
                        or f"https://github.com/{repo}/commit/{c.get('sha')}",
                    }
                )
    except Exception as exc:  # noqa: BLE001
        commit_rows = []
        meta["_commits_error"] = str(exc)

    release_rows: list[dict[str, Any]] = []
    try:
        raw = client.get_json(f"/repos/{repo}/releases?per_page={releases_n}") or []
        if isinstance(raw, list):
            for r in raw:
                release_rows.append(
                    {
                        "tag": r.get("tag_name") or "",
                        "name": r.get("name") or r.get("tag_name") or "",
                        "published_at": r.get("published_at") or "",
                        "url": r.get("html_url") or "",
                        "prerelease": bool(r.get("prerelease")),
                    }
                )
    except Exception as exc:  # noqa: BLE001
        meta["_releases_error"] = str(exc)

    return {
        **meta,
        "commits": commit_rows,
        "releases": release_rows,
    }


def diff_against_state(
    activity: dict[str, Any], prev: dict[str, Any]
) -> dict[str, Any]:
    """Return new commits/releases since last run (or all if first seen)."""
    prev = prev or {}
    last_sha = prev.get("last_commit_sha") or ""
    last_tag = prev.get("last_release_tag") or ""
    commits = activity.get("commits") or []
    releases = activity.get("releases") or []

    new_commits: list[dict] = []
    for c in commits:
        if last_sha and c.get("sha") == last_sha:
            break
        new_commits.append(c)
    # On first run, only highlight the tip (avoid dumping history as "new")
    first_seen = not last_sha
    if first_seen:
        new_commits = _clip_tip_commits(commits)

    new_releases: list[dict] = []
    for r in releases:
        if last_tag and r.get("tag") == last_tag:
            break
        new_releases.append(r)
    if not last_tag and releases:
        new_releases = _clip_tip_releases(releases)

    tip_sha = commits[0]["sha"] if commits else last_sha
    tip_tag = releases[0]["tag"] if releases else last_tag

    return {
        "first_seen": first_seen,
        "new_commits": new_commits,
        "new_releases": new_releases,
        "has_updates": bool(new_commits or new_releases) and not first_seen,
        "baseline": first_seen,
        "tip_sha": tip_sha,
        "tip_tag": tip_tag,
        "tip_message": commits[0]["message"] if commits else "",
    }


def build_digest(
    watchlist: list[dict[str, str]],
    activities: list[dict[str, Any]],
    diffs: list[dict[str, Any]],
    *,
    checked_count: int = 0,
    skipped_count: int = 0,
    next_sleep_sec: int = DEFAULT_CHECK_INTERVAL_SEC,
) -> dict[str, Any]:
    why = {w["repo"]: w.get("why") or "" for w in watchlist}
    rows = []
    updates = 0
    for act, diff in zip(activities, diffs):
        repo = act["repo"]
        row = {
            **act,
            "why": why.get(repo, ""),
            **{
                k: diff[k]
                for k in (
                    "first_seen",
                    "new_commits",
                    "new_releases",
                    "has_updates",
                    "baseline",
                    "tip_sha",
                    "tip_tag",
                    "tip_message",
                )
            },
        }
        # tradermonty #700/#655: never persist True→1★ into Ideas digest.
        row["stars"] = _coerce_star_count(row.get("stars"))
        if row.get("has_updates"):
            updates += 1
        rows.append(row)

    ideas: list[str] = []
    for row in rows:
        if row.get("error") or row.get("skipped"):
            continue
        label = row["repo"]
        if row.get("has_updates"):
            for c in row.get("new_commits") or []:
                ideas.append(
                    f"{label}: commit {_short_sha(c['sha'])} — {c['message']}"
                )
            for r in row.get("new_releases") or []:
                ideas.append(
                    f"{label}: release {r['tag']} — {r.get('name') or r['tag']}"
                )
        elif row.get("baseline") and row.get("tip_message"):
            ideas.append(f"{label} (baseline): {row['tip_message']}")

    # tradermonty #700/#655 + xang1234/portfolio AI: desk already refuses bool
    # digest counts on read — writer must not persist True→1 activity meters.
    return {
        "generated_at": _now_iso(),
        "repo_count": _coerce_nonneg_count(len(rows)),
        "checked_count": _coerce_nonneg_count(checked_count),
        "skipped_count": _coerce_nonneg_count(skipped_count),
        "update_count": _coerce_nonneg_count(updates),
        "next_sleep_sec": _coerce_loop_sleep_sec(next_sleep_sec),
        "idea_bullets": _clip_idea_bullets(ideas),
        "repos": rows,
    }


def render_markdown(digest: dict[str, Any]) -> str:
    repo_n = _coerce_nonneg_count(digest.get("repo_count"))
    checked_n = _coerce_nonneg_count(digest.get("checked_count"))
    skipped_n = _coerce_nonneg_count(digest.get("skipped_count"))
    update_n = _coerce_nonneg_count(digest.get("update_count"))
    sleep_n = _coerce_loop_sleep_sec(digest.get("next_sleep_sec"), default=0)
    lines = [
        f"# GitHub idea watch — {digest.get('generated_at', '')}",
        "",
        "Curated external repos. Adapt **one** transferable pattern at a time; re-benchmark before adopting.",
        "",
        f"- Repos watched: **{repo_n}**",
        f"- Checked this run: **{checked_n}** · skipped (not due): **{skipped_n}**",
        f"- Repos with new activity: **{update_n}**",
        f"- Next loop sleep: **{sleep_n}s** (cadence-aware)",
        "",
    ]
    bullets = digest.get("idea_bullets") or []
    if bullets:
        lines.append("## Highlights")
        lines.append("")
        for b in bullets:
            lines.append(f"- {b}")
        lines.append("")
    else:
        lines.append("_No new commits/releases since last check._")
        lines.append("")

    lines.append("## Per repo")
    lines.append("")
    for row in digest.get("repos") or []:
        name = row.get("repo")
        lines.append(f"### [{name}]({row.get('url')})")
        if row.get("error"):
            lines.append(f"- **Error:** `{row['error']}`")
            lines.append("")
            continue
        why = row.get("why") or ""
        if why:
            lines.append(f"- Watch reason: {why}")
        desc = row.get("description") or ""
        if desc:
            lines.append(f"- {desc}")
        lines.append(
            f"- Stars: {_coerce_star_count(row.get('stars'))} · pushed: {row.get('pushed_at') or '—'} · "
            f"branch: `{row.get('default_branch')}`"
            + (" · **archived**" if row.get("archived") else "")
        )
        gap_h = _coerce_gap_hours(row.get("avg_commit_gap_hours"))
        if gap_h is not None:
            iv = _coerce_gap_sec(row.get("check_interval_sec"))
            recheck_h = int(iv / 3600) if iv is not None else 0
            lines.append(
                f"- Cadence: ~{_coerce_commits_per_day_rate(row.get('commits_per_day')):.2f} commits/day "
                f"(avg gap {gap_h:.1f}h) · "
                f"recheck every {recheck_h}h · "
                f"next {row.get('next_check_at') or '—'}"
            )
        if row.get("skipped"):
            lines.append("- Status: **skipped** (not due yet)")
        elif row.get("unchanged_push"):
            lines.append("- Status: due but `pushed_at` unchanged — no deep fetch")
        elif row.get("baseline"):
            lines.append("- Status: **baseline recorded** (first watch)")
        elif row.get("has_updates"):
            lines.append("- Status: **updates since last run**")
        else:
            lines.append("- Status: quiet")

        new_c = _clip_digest_commits(row.get("new_commits") or [])
        if new_c:
            lines.append("- Commits:")
            for c in new_c:
                lines.append(
                    f"  - [`{c['short']}`]({c['url']}) {_clip_date(c.get('date'))} — {c['message']}"
                )
        new_r = _clip_digest_releases(row.get("new_releases") or [])
        if new_r:
            lines.append("- Releases:")
            for r in new_r:
                lines.append(
                    f"  - [{r['tag']}]({r['url']}) {_clip_date(r.get('published_at'))} — {r.get('name')}"
                )
        lines.append("")

    lines.append("## How to use")
    lines.append("")
    lines.append("1. Skim highlights for UX, risk, or research patterns we lack.")
    lines.append("2. Open one PR/commit; note a single idea in IMPROVEMENT.md Phase C.")
    lines.append("3. Implement a minimal slice; never promote without walk-forward / paper evidence.")
    lines.append("")
    return "\n".join(lines)


def _schedule_fields(
    *,
    avg_gap: object,
    interval: int,
    now: datetime,
) -> dict[str, Any]:
    gap = _coerce_gap_sec(avg_gap)
    next_at = now.timestamp() + interval
    next_iso = datetime.fromtimestamp(next_at, tz=timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    return {
        "avg_commit_gap_sec": gap,
        "avg_commit_gap_hours": round(gap / 3600.0, 2) if gap is not None else None,
        "commits_per_day": round(commits_per_day(gap), 3),
        "check_interval_sec": interval,
        "next_check_at": next_iso,
    }


def update_repo_state(
    prev: dict[str, Any],
    *,
    tip_sha: str,
    tip_tag: str,
    url: Any,
    stars: Any,
    pushed_at: str,
    schedule: dict[str, Any],
) -> dict[str, Any]:
    return {
        "last_commit_sha": tip_sha or prev.get("last_commit_sha") or "",
        "last_release_tag": tip_tag or prev.get("last_release_tag") or "",
        "last_checked": _now_iso(),
        "url": url,
        "stars": _coerce_star_count(stars),
        "pushed_at": pushed_at,
        **schedule,
    }


def run_watch(
    *,
    watchlist_path: Path,
    state_dir: Path,
    client: Optional[GitHubClient] = None,
    archive: bool = True,
    commit_count: object = 8,
    force: bool = False,
) -> dict[str, Any]:
    watchlist = load_watchlist(watchlist_path)
    if not watchlist:
        raise SystemExit(f"No repos in {watchlist_path}")

    commit_count = _coerce_page_limit(commit_count, default=8)
    state_path = state_dir / "state.json"
    state = load_state(state_path)
    client = client or GitHubClient()
    now = _now()
    prev_digest = _load_json(state_dir / "latest.json", {})
    prev_by_repo = {
        r.get("repo"): r for r in (prev_digest.get("repos") or []) if r.get("repo")
    }

    activities: list[dict[str, Any]] = []
    diffs: list[dict[str, Any]] = []
    checked = 0
    skipped = 0
    repos_state = state.setdefault("repos", {})

    for item in watchlist:
        repo = item["repo"]
        prev = repos_state.get(repo) or {}
        due = force or is_repo_due(prev, now)

        if not due:
            skipped += 1
            cached = prev_by_repo.get(repo) or {
                "repo": repo,
                "url": prev.get("url") or f"https://github.com/{repo}",
                "commits": [],
                "releases": [],
            }
            act = {
                **cached,
                "skipped": True,
                "check_interval_sec": _coerce_gap_sec(prev.get("check_interval_sec")),
                "next_check_at": prev.get("next_check_at"),
                # Refuse bool True→1.0h cadence invent from damaged state.
                "avg_commit_gap_hours": _coerce_gap_hours(
                    prev.get("avg_commit_gap_hours")
                ),
                "commits_per_day": _coerce_commits_per_day_rate(
                    prev.get("commits_per_day")
                ),
            }
            diff = {
                "first_seen": False,
                "new_commits": [],
                "new_releases": [],
                "has_updates": False,
                "baseline": False,
                "tip_sha": prev.get("last_commit_sha") or "",
                "tip_tag": prev.get("last_release_tag") or "",
                "tip_message": _cached_tip_message(cached),
            }
            activities.append(act)
            diffs.append(diff)
            continue

        checked += 1
        meta = fetch_repo_meta(client, repo)
        if meta.get("error"):
            cached = prev_by_repo.get(repo) or {}
            act = {
                **meta,
                "commits": cached.get("commits") or [],
                "releases": cached.get("releases") or [],
                "skipped": False,
            }
            interval = _coerce_check_interval_sec(prev.get("check_interval_sec"))
            schedule = _schedule_fields(
                avg_gap=prev.get("avg_commit_gap_sec"), interval=interval, now=now
            )
            repos_state[repo] = update_repo_state(
                prev,
                tip_sha=prev.get("last_commit_sha") or "",
                tip_tag=prev.get("last_release_tag") or "",
                url=meta.get("url"),
                stars=prev.get("stars"),
                pushed_at=prev.get("pushed_at") or "",
                schedule=schedule,
            )
            activities.append(act)
            diffs.append(
                {
                    "first_seen": False,
                    "new_commits": [],
                    "new_releases": [],
                    "has_updates": False,
                    "baseline": False,
                    "tip_sha": prev.get("last_commit_sha") or "",
                    "tip_tag": prev.get("last_release_tag") or "",
                    "tip_message": _cached_tip_message(cached),
                }
            )
            continue

        pushed_at = meta.get("pushed_at") or ""
        unchanged = bool(
            prev.get("last_commit_sha")
            and prev.get("pushed_at")
            and prev.get("pushed_at") == pushed_at
        )

        if unchanged and not force:
            # Repo due by clock, but GitHub says no new push — cheap skip of commits API.
            avg_gap = _coerce_gap_sec(prev.get("avg_commit_gap_sec"))
            interval = interval_from_cadence(
                avg_gap,
                archived=bool(meta.get("archived")),
            )
            schedule = _schedule_fields(avg_gap=avg_gap, interval=interval, now=now)
            repos_state[repo] = update_repo_state(
                prev,
                tip_sha=prev.get("last_commit_sha") or "",
                tip_tag=prev.get("last_release_tag") or "",
                url=meta.get("url"),
                stars=meta.get("stars"),
                pushed_at=pushed_at,
                schedule=schedule,
            )
            cached = prev_by_repo.get(repo) or {}
            act = {
                **meta,
                "commits": cached.get("commits") or [],
                "releases": cached.get("releases") or [],
                "unchanged_push": True,
                "skipped": False,
                **{
                    k: schedule[k]
                    for k in (
                        "avg_commit_gap_hours",
                        "commits_per_day",
                        "check_interval_sec",
                        "next_check_at",
                    )
                },
            }
            activities.append(act)
            diffs.append(
                {
                    "first_seen": False,
                    "new_commits": [],
                    "new_releases": [],
                    "has_updates": False,
                    "baseline": False,
                    "tip_sha": prev.get("last_commit_sha") or "",
                    "tip_tag": prev.get("last_release_tag") or "",
                    "tip_message": _cached_tip_message(cached),
                }
            )
            continue

        act = fetch_repo_activity(client, repo, commits=commit_count)
        act["skipped"] = False
        act["unchanged_push"] = False
        diff = diff_against_state(act, prev)
        avg_gap = avg_commit_gap_seconds(act.get("commits") or [])
        age = None
        commits = act.get("commits") or []
        if avg_gap is None and commits:
            tip_dt = _parse_iso(str(commits[0].get("date") or ""))
            if tip_dt is not None:
                age = (now - tip_dt).total_seconds()
        interval = interval_from_cadence(
            avg_gap, archived=bool(act.get("archived")), single_commit_age_sec=age
        )
        schedule = _schedule_fields(avg_gap=avg_gap, interval=interval, now=now)
        act.update(
            {
                "avg_commit_gap_hours": schedule["avg_commit_gap_hours"],
                "commits_per_day": schedule["commits_per_day"],
                "check_interval_sec": schedule["check_interval_sec"],
                "next_check_at": schedule["next_check_at"],
            }
        )
        repos_state[repo] = update_repo_state(
            prev,
            tip_sha=diff.get("tip_sha") or "",
            tip_tag=diff.get("tip_tag") or "",
            url=act.get("url"),
            stars=act.get("stars"),
            pushed_at=act.get("pushed_at") or "",
            schedule=schedule,
        )
        activities.append(act)
        diffs.append(diff)

    state["updated_at"] = _now_iso()
    sleep_sec = next_sleep_seconds(state, now)
    state["next_sleep_sec"] = sleep_sec
    digest = build_digest(
        watchlist,
        activities,
        diffs,
        checked_count=checked,
        skipped_count=skipped,
        next_sleep_sec=sleep_sec,
    )

    save_json(state_path, state)
    save_json(state_dir / "latest.json", digest)
    (state_dir / "next_sleep_sec").write_text(
        str(sleep_sec) + "\n", encoding="utf-8"
    )
    md = render_markdown(digest)
    # Digests may carry non-ASCII commit subjects / descriptions.
    (state_dir / "latest.md").write_text(md, encoding="utf-8")

    if archive and (digest.get("update_count") or checked > 0):
        hist = ROOT / "docs" / "history"
        hist.mkdir(parents=True, exist_ok=True)
        dated = hist / f"github_watch_{_today()}.md"
        dated.write_text(md, encoding="utf-8")
        (hist / "github_watch_latest.md").write_text(md, encoding="utf-8")

    return digest


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        return default


def main(argv: Optional[list[str]] = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--watchlist",
        type=Path,
        default=DEFAULT_WATCHLIST,
        help="Path to github_watchlist.json",
    )
    p.add_argument(
        "--state-dir",
        type=Path,
        default=DEFAULT_STATE_DIR,
        help="Directory for state + latest digest",
    )
    p.add_argument(
        "--no-archive",
        action="store_true",
        help="Skip writing docs/history copies",
    )
    p.add_argument("--commits", type=int, default=8, help="Commits to fetch per repo")
    p.add_argument(
        "--force",
        action="store_true",
        help="Ignore next_check_at and re-fetch all repos",
    )
    p.add_argument(
        "--no-gh",
        action="store_true",
        help="Force HTTPS API instead of `gh api`",
    )
    args = p.parse_args(argv)

    client = GitHubClient(use_gh=not args.no_gh)
    digest = run_watch(
        watchlist_path=args.watchlist,
        state_dir=args.state_dir,
        client=client,
        archive=not args.no_archive,
        commit_count=args.commits,
        force=args.force,
    )
    print(
        f"github_watch: checked={digest.get('checked_count', 0)} "
        f"skipped={digest.get('skipped_count', 0)} "
        f"updates={digest.get('update_count', 0)} "
        f"next_sleep={digest.get('next_sleep_sec')}s → {args.state_dir / 'latest.md'}"
    )
    for bullet in _clip_idea_bullets_print(digest.get("idea_bullets") or []):
        print(f"  • {bullet}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
