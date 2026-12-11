"""Offline tests for CHANGELOG → GitHub release body extraction."""

from __future__ import annotations

from stock_checker.changelog_notes import extract_version_section, main


SAMPLE = """# Changelog

## [Unreleased]

- pending

## [v0.3.0] - 2026-11-29

### Added

- Mode B personalities.

### Fixed

- Overnight image build.

## [v0.2.2] - 2026-08-29

- Older.
"""


def test_extract_version_section_body() -> None:
    out = extract_version_section(SAMPLE, "v0.3.0")
    assert out.startswith("## [v0.3.0] - 2026-11-29\n")
    assert "Mode B personalities." in out
    assert "Overnight image build." in out
    assert "v0.2.2" not in out
    assert "Unreleased" not in out
    assert out.endswith("\n")


def test_extract_version_section_older() -> None:
    out = extract_version_section(SAMPLE, "v0.2.2")
    assert out.startswith("## [v0.2.2] - 2026-08-29\n")
    assert "- Older." in out
    assert "v0.3.0" not in out


def test_extract_refuses_missing_and_heading_only() -> None:
    assert extract_version_section(SAMPLE, "v9.9.9") == ""
    assert extract_version_section("## [v1.0.0] - 2026-01-01\n\n", "v1.0.0") == ""
    assert extract_version_section("## [v1.0.0] - 2026-01-01\n", "v1.0.0") == ""


def test_extract_refuses_junk_inputs() -> None:
    assert extract_version_section(SAMPLE, "Unreleased") == ""
    assert extract_version_section(SAMPLE, "0.3.0") == ""
    assert extract_version_section(SAMPLE, True) == ""  # type: ignore[arg-type]
    assert extract_version_section(True, "v0.3.0") == ""  # type: ignore[arg-type]
    assert extract_version_section(None, "v0.3.0") == ""  # type: ignore[arg-type]


def test_cli_prints_section(tmp_path, capsys) -> None:
    path = tmp_path / "CHANGELOG.md"
    path.write_text(SAMPLE, encoding="utf-8")
    assert main(["v0.3.0", "--file", str(path)]) == 0
    printed = capsys.readouterr().out
    assert "Mode B personalities." in printed
    assert main(["v9.9.9", "--file", str(path)]) == 1


def test_real_changelog_v030_has_body() -> None:
    text = open("CHANGELOG.md", encoding="utf-8").read()
    out = extract_version_section(text, "v0.3.0")
    assert "Mode B trader personalities" in out or "Mode B" in out
    assert out.startswith("## [v0.3.0]")
