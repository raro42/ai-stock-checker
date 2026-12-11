"""Extract a Keep-a-Changelog version section for GitHub release notes.

xang1234 release CI shipped empty bodies when the job had no checkout of
``release-notes.md``. Our ``cut_release.sh`` always runs on a local tree, but
linking CHANGELOG alone still hides the curated bullets. Publish the matching
``## [vX.Y.Z]`` section (or refuse) so the GitHub Release body cannot be an
empty/commit-log-only stand-in.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_VER_RE = re.compile(r"^v\d+\.\d+\.\d+$")
_HEADING_RE = re.compile(r"^## \[([^\]]+)\]")


def extract_version_section(changelog: object, version: object) -> str:
    """Return the ``## [version]`` block (heading + body) or ``\"\"``.

    Stops at the next ``## [`` heading. Heading-only / whitespace-only bodies
    refuse (empty string) so a stub section cannot look published.
    Bool / non-string junk → empty (never invent a section from ``True``).
    """
    if isinstance(changelog, bool) or not isinstance(changelog, str):
        return ""
    if isinstance(version, bool) or not isinstance(version, str):
        return ""
    ver = version.strip()
    if not ver or not _VER_RE.match(ver):
        return ""

    lines = changelog.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    start: int | None = None
    for i, line in enumerate(lines):
        m = _HEADING_RE.match(line.strip())
        if m and m.group(1) == ver:
            start = i
            break
    if start is None:
        return ""

    end = len(lines)
    for j in range(start + 1, len(lines)):
        if _HEADING_RE.match(lines[j].strip()):
            end = j
            break

    block_lines = lines[start:end]
    # Drop trailing blank lines for a stable notes file.
    while block_lines and not block_lines[-1].strip():
        block_lines.pop()
    if len(block_lines) < 2:
        return ""
    body = "\n".join(block_lines[1:]).strip()
    if not body:
        return ""
    return "\n".join(block_lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python3 -m stock_checker.changelog_notes",
        description="Print the CHANGELOG.md section for a semver tag (or exit 1).",
    )
    parser.add_argument("version", help="Tag like v0.3.0")
    parser.add_argument(
        "--file",
        default="CHANGELOG.md",
        help="Path to CHANGELOG.md (default: ./CHANGELOG.md)",
    )
    args = parser.parse_args(argv)
    path = Path(args.file)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"cannot read {path}: {exc}", file=sys.stderr)
        return 1
    section = extract_version_section(text, args.version)
    if not section:
        print(
            f"CHANGELOG missing usable section for {args.version} "
            f"(need ## [{args.version}] with body bullets)",
            file=sys.stderr,
        )
        return 1
    sys.stdout.write(section)
    if not section.endswith("\n"):
        sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
