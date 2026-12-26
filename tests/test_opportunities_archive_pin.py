"""Opportunity archive latest-pin honesty (xang1234 #682 readiness)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from openbb_backend.desk import (
    archive_pin_lean_meta,
    build_scan_freshness,
    resolve_opportunities_archive,
)
from stock_checker.market_scanner import MarketScanner
from stock_checker.opportunity_archive import (
    heal_opportunities_latest_pin,
    opportunity_archive_content_total,
    opportunity_content_row_count,
    opportunity_content_sleeve_counts,
    opportunity_content_venue_counts,
    opportunity_damaged_vs_ok_delta,
    opportunity_damaged_vs_ok_delta_lead,
    opportunity_damaged_vs_ok_delta_lead_size,
    opportunity_damaged_vs_ok_lead,
    opportunity_damaged_vs_ok_lean,
    opportunity_damaged_vs_ok_sample_gap,
    opportunity_keep_prior_archive_share,
    opportunity_keep_prior_market_mix,
    opportunity_keep_prior_severity,
    opportunity_keep_prior_venue_mix,
    opportunity_keep_prior_vs_archive_delta,
    opportunity_keep_prior_vs_archive_delta_lead,
    opportunity_keep_prior_vs_archive_delta_lead_size,
    opportunity_keep_prior_vs_archive_lean,
    opportunity_keep_prior_vs_damaged_delta_lead_size_moods,
    opportunity_publish_content_count,
    opportunity_results_have_content,
)


def test_resolve_prefers_latest_symlink(tmp_path: Path) -> None:
    arch = tmp_path / "archive"
    arch.mkdir()
    target = arch / "opportunities_20260101_120000.json"
    target.write_text("{}")
    (arch / "opportunities_latest.json").symlink_to(target.name)

    res = resolve_opportunities_archive(tmp_path)
    assert res["pin"] == "latest"
    assert res["fallback"] is False
    assert res["warn"] is False
    assert res["bit"] == ""
    assert Path(res["path"]).resolve() == target.resolve()


def test_resolve_falls_back_when_latest_missing(tmp_path: Path) -> None:
    arch = tmp_path / "archive"
    arch.mkdir()
    older = arch / "opportunities_20260101_120000.json"
    older.write_text("{}")
    newer = arch / "opportunities_20260201_120000.json"
    newer.write_text('{"n": 1}')

    res = resolve_opportunities_archive(tmp_path)
    assert res["pin"] == "missing"
    assert res["fallback"] is True
    assert res["healed"] is True
    assert res["warn"] is True
    assert res["bit"] == "latest missing · healed"
    assert Path(res["path"]) == newer
    # Desk heal retargets so hard-readers match keep-newest next open.
    assert (arch / "opportunities_latest.json").resolve() == newer.resolve()
    again = resolve_opportunities_archive(tmp_path)
    assert again["pin"] == "latest"
    assert again["fallback"] is False
    assert again["healed"] is False
    assert again["bit"] == ""


def test_resolve_falls_back_when_latest_dangling(tmp_path: Path) -> None:
    arch = tmp_path / "archive"
    arch.mkdir()
    (arch / "opportunities_latest.json").symlink_to("opportunities_gone.json")
    kept = arch / "opportunities_20260301_000000.json"
    kept.write_text("{}")

    res = resolve_opportunities_archive(tmp_path)
    assert res["pin"] == "dangling"
    assert res["fallback"] is True
    assert res["healed"] is True
    assert res["warn"] is True
    assert res["bit"] == "latest dangling · healed"
    assert Path(res["path"]) == kept
    assert (arch / "opportunities_latest.json").resolve() == kept.resolve()


def test_resolve_falls_back_when_latest_stale(tmp_path: Path) -> None:
    """Live latest behind a newer timestamped publish → keep-newest (#685)."""
    arch = tmp_path / "archive"
    arch.mkdir()
    pinned = arch / "opportunities_20260101_120000.json"
    pinned.write_text('{"old": true}')
    newer = arch / "opportunities_20260201_120000.json"
    newer.write_text('{"new": true}')
    (arch / "opportunities_latest.json").symlink_to(pinned.name)

    res = resolve_opportunities_archive(tmp_path)
    assert res["pin"] == "stale"
    assert res["fallback"] is True
    assert res["healed"] is True
    assert res["warn"] is True
    assert res["behind"] == 1
    assert res["behind_share_pct"] == 50
    assert res["behind_share_severity"] == "hot"
    assert res["pin_side"] == 1
    assert res["pin_share_pct"] == 50
    assert res["pin_share_severity"] == ""
    # 50/50: behind hot · pin mid → clash (Screener junk vs ok lean parity).
    assert res["behind_vs_pin"] == "clash · behind hot · pin ok"
    assert res["behind_vs_pin_warn"] is True
    assert res["behind_vs_pin_delta_pp"] == 0
    assert res["behind_vs_pin_delta_severity"] == "thin"
    assert res["behind_vs_pin_lean_vs_delta"] == "align · thin"
    assert res["behind_vs_pin_lean_vs_delta_warn"] is False
    assert res["pin_lag_label"] == "lag 31d · stale"
    assert res["pin_lag_severity"] == "stale"
    assert res["pin_lag_sec"] == 31 * 86400
    # stale↔hot crossed (soft-allow last/share extremes).
    assert res["pin_lag_vs_share"] == "clash · stale · hot"
    assert res["pin_lag_vs_share_warn"] is True
    # lag/share clash + lean clash → both-clash (Screener lean vs Δ moods).
    assert res["pin_lag_share_vs_lean"] == "align · both clash"
    assert res["pin_lag_share_vs_lean_warn"] is True
    # both-clash meta-align vs lean↔Δ align → calm both-align (verbs match).
    assert res["pin_lag_share_lean_vs_delta"] == "align · both align"
    assert res["pin_lag_share_lean_vs_delta_warn"] is False
    assert res["bit"] == (
        "latest stale · 1 behind · hot · 50% · vs 1 pin · 50% · "
        "behind vs pin clash · behind hot · pin ok · Δ thin · 0pp · "
        "lean vs Δ align · thin · lag 31d · stale · "
        "lag/share clash · stale · hot · "
        "lag/share vs lean align · both clash · "
        "lag/share↔lean vs lean↔Δ align · both align · healed"
    )
    assert res["bit_core"] == (
        "latest stale · 1 behind · hot · 50% · vs 1 pin · 50% · "
        "lag 31d · stale · healed"
    )
    assert res["pin_lean"] == (
        "behind vs pin clash · behind hot · pin ok · Δ thin · 0pp · "
        "lean vs Δ align · thin · lag/share clash · stale · hot · "
        "lag/share vs lean align · both clash · "
        "lag/share↔lean vs lean↔Δ align · both align"
    )
    assert res["pin_lean_warn"] is True
    assert Path(res["path"]) == newer
    assert (arch / "opportunities_latest.json").resolve() == newer.resolve()


def test_resolve_stale_speaks_behind_count(tmp_path: Path) -> None:
    """Bare stale hid how many publishes sit ahead (portfolio AI count≠share)."""
    arch = tmp_path / "archive"
    arch.mkdir()
    pinned = arch / "opportunities_20260101_120000.json"
    pinned.write_text('{"old": true}')
    mid = arch / "opportunities_20260115_120000.json"
    mid.write_text('{"mid": true}')
    newest = arch / "opportunities_20260201_120000.json"
    newest.write_text('{"new": true}')
    (arch / "opportunities_latest.json").symlink_to(pinned.name)

    res = resolve_opportunities_archive(tmp_path)
    assert res["pin"] == "stale"
    assert res["behind"] == 2
    assert res["behind_share_pct"] == 66.7
    assert res["behind_share_severity"] == "hot"
    assert res["pin_side"] == 1
    assert res["pin_share_pct"] == 33.3
    assert res["pin_share_severity"] == "thin"
    assert res["behind_vs_pin"] == "align · hot|thin"
    assert res["behind_vs_pin_warn"] is False
    assert res["behind_vs_pin_delta_pp"] == 33.4
    assert res["behind_vs_pin_delta_severity"] == "wide"
    assert res["behind_vs_pin_lean_vs_delta"] == "align · wide"
    # Adverse align · hot|thin + Δ wide (Screener junk vs ok lean/Δ).
    assert res["behind_vs_pin_lean_vs_delta_warn"] is True
    assert res["pin_lag_label"] == "lag 31d · stale"
    assert res["pin_lag_severity"] == "stale"
    assert res["pin_lag_vs_share"] == "clash · stale · hot"
    assert res["pin_lag_vs_share_warn"] is True
    # lag/share clash vs lean align → crossed warn.
    assert res["pin_lag_share_vs_lean"] == (
        "clash · lag/share clash · lean align"
    )
    assert res["pin_lag_share_vs_lean_warn"] is True
    # meta-clash vs lean↔Δ align → crossed warn.
    assert res["pin_lag_share_lean_vs_delta"] == (
        "clash · lag/share↔lean clash · lean↔Δ align"
    )
    assert res["pin_lag_share_lean_vs_delta_warn"] is True
    assert res["bit"] == (
        "latest stale · 2 behind · hot · 66.7% · vs 1 pin · thin · 33.3% · "
        "behind vs pin align · hot|thin · Δ wide · +33.4pp · "
        "lean vs Δ align · wide · lag 31d · stale · "
        "lag/share clash · stale · hot · "
        "lag/share vs lean clash · lag/share clash · lean align · "
        "lag/share↔lean vs lean↔Δ clash · lag/share↔lean clash · "
        "lean↔Δ align · healed"
    )
    assert res["bit_core"] == (
        "latest stale · 2 behind · hot · 66.7% · vs 1 pin · thin · 33.3% · "
        "lag 31d · stale · healed"
    )
    assert res["pin_lean"] == (
        "behind vs pin align · hot|thin · Δ wide · +33.4pp · "
        "lean vs Δ align · wide · lag/share clash · stale · hot · "
        "lag/share vs lean clash · lag/share clash · lean align · "
        "lag/share↔lean vs lean↔Δ clash · lag/share↔lean clash · "
        "lean↔Δ align"
    )
    assert res["pin_lean_warn"] is True
    assert Path(res["path"]) == newest
    assert "67%" not in res["bit"]
    assert "33%" not in res["bit"].replace("33.3%", "")


def test_resolve_stale_behind_share_quiet(tmp_path: Path) -> None:
    """Absolute N behind alone hid a sliver lag vs a majority miss."""
    arch = tmp_path / "archive"
    arch.mkdir()
    # 4 older + pin + 1 newer → behind=1 of 6 → 16.7% quiet · vs 5 pin strong
    for i, name in enumerate(
        (
            "opportunities_20260101_120000.json",
            "opportunities_20260102_120000.json",
            "opportunities_20260103_120000.json",
            "opportunities_20260104_120000.json",
            "opportunities_20260105_120000.json",
            "opportunities_20260106_120000.json",
        )
    ):
        (arch / name).write_text(f'{{"i": {i}}}')
    (arch / "opportunities_latest.json").symlink_to(
        "opportunities_20260105_120000.json"
    )

    res = resolve_opportunities_archive(tmp_path)
    assert res["pin"] == "stale"
    assert res["behind"] == 1
    assert res["behind_share_pct"] == 16.7
    assert res["behind_share_severity"] == "quiet"
    assert res["pin_side"] == 5
    assert res["pin_share_pct"] == 83.3
    assert res["pin_share_severity"] == "strong"
    assert res["behind_vs_pin"] == "align · quiet|strong"
    assert res["behind_vs_pin_warn"] is False
    assert res["behind_vs_pin_delta_pp"] == -66.6
    assert res["behind_vs_pin_delta_severity"] == "wide"
    assert res["behind_vs_pin_lean_vs_delta"] == "align · wide"
    # Favorable quiet|strong stays calm on lean vs Δ even when Δ is wide.
    assert res["behind_vs_pin_lean_vs_delta_warn"] is False
    assert res["pin_lag_label"] == "lag 24h · aging"
    assert res["pin_lag_severity"] == "aging"
    # aging lag stays silent on lag/share (extremes only) → vs lean silent
    # → meta vs lean↔Δ silent (missing lag/share↔lean).
    assert res["pin_lag_vs_share"] == ""
    assert res["pin_lag_vs_share_warn"] is False
    assert res["pin_lag_share_vs_lean"] == ""
    assert res["pin_lag_share_vs_lean_warn"] is False
    assert res["pin_lag_share_lean_vs_delta"] == ""
    assert res["pin_lag_share_lean_vs_delta_warn"] is False
    assert res["bit"] == (
        "latest stale · 1 behind · quiet · 16.7% · "
        "vs 5 pin · strong · 83.3% · behind vs pin align · quiet|strong · "
        "Δ wide · -66.6pp · lean vs Δ align · wide · lag 24h · aging · healed"
    )
    assert res["bit_core"] == (
        "latest stale · 1 behind · quiet · 16.7% · "
        "vs 5 pin · strong · 83.3% · lag 24h · aging · healed"
    )
    assert res["pin_lean"] == (
        "behind vs pin align · quiet|strong · Δ wide · -66.6pp · "
        "lean vs Δ align · wide"
    )
    assert res["pin_lean_warn"] is False
    assert Path(res["path"]).name == "opportunities_20260106_120000.json"


def test_resolve_stale_speaks_pin_lag_hours(tmp_path: Path) -> None:
    """Count+% alone hid whether the pin is hours or weeks behind newest."""
    arch = tmp_path / "archive"
    arch.mkdir()
    pinned = arch / "opportunities_20260101_100000.json"
    pinned.write_text('{"old": true}')
    newer = arch / "opportunities_20260101_160000.json"
    newer.write_text('{"new": true}')
    (arch / "opportunities_latest.json").symlink_to(pinned.name)

    res = resolve_opportunities_archive(tmp_path)
    assert res["pin"] == "stale"
    assert res["behind"] == 1
    assert res["behind_vs_pin"] == "clash · behind hot · pin ok"
    assert res["behind_vs_pin_delta_pp"] == 0
    assert res["behind_vs_pin_delta_severity"] == "thin"
    assert res["behind_vs_pin_lean_vs_delta"] == "align · thin"
    assert res["pin_lag_label"] == "lag 6h · aging"
    assert res["pin_lag_severity"] == "aging"
    assert res["pin_lag_sec"] == 6 * 3600
    assert res["pin_lag_vs_share"] == ""
    assert res["pin_lag_vs_share_warn"] is False
    assert res["pin_lag_share_vs_lean"] == ""
    assert res["pin_lag_share_vs_lean_warn"] is False
    assert res["pin_lag_share_lean_vs_delta"] == ""
    assert res["pin_lag_share_lean_vs_delta_warn"] is False
    assert res["bit"] == (
        "latest stale · 1 behind · hot · 50% · vs 1 pin · 50% · "
        "behind vs pin clash · behind hot · pin ok · Δ thin · 0pp · "
        "lean vs Δ align · thin · lag 6h · aging · healed"
    )
    assert Path(res["path"]) == newer


def test_resolve_stale_speaks_pin_lag_fresh(tmp_path: Path) -> None:
    """Bare lag duration hid same-session race vs multi-day miss (FinRobot)."""
    arch = tmp_path / "archive"
    arch.mkdir()
    pinned = arch / "opportunities_20260101_120000.json"
    pinned.write_text('{"old": true}')
    newer = arch / "opportunities_20260101_130000.json"
    newer.write_text('{"new": true}')
    (arch / "opportunities_latest.json").symlink_to(pinned.name)

    res = resolve_opportunities_archive(tmp_path)
    assert res["pin"] == "stale"
    assert res["pin_lag_sec"] == 3600
    assert res["pin_lag_severity"] == "fresh"
    assert res["pin_lag_label"] == "lag 1h · fresh"
    # fresh↔hot align (soft-allow last/share + FinRobot age).
    assert res["pin_lag_vs_share"] == "align · fresh · hot"
    assert res["pin_lag_vs_share_warn"] is False
    # lag/share align vs lean clash → crossed warn.
    assert res["pin_lag_share_vs_lean"] == (
        "clash · lag/share align · lean clash"
    )
    assert res["pin_lag_share_vs_lean_warn"] is True
    # meta-clash vs lean↔Δ align → crossed warn.
    assert res["pin_lag_share_lean_vs_delta"] == (
        "clash · lag/share↔lean clash · lean↔Δ align"
    )
    assert res["pin_lag_share_lean_vs_delta_warn"] is True
    assert (
        "lag 1h · fresh · lag/share align · fresh · hot · "
        "lag/share vs lean clash · lag/share align · lean clash · "
        "lag/share↔lean vs lean↔Δ clash · lag/share↔lean clash · "
        "lean↔Δ align · healed"
    ) in res["bit"]


def test_resolve_missing_archive_speaks_pin() -> None:
    res = resolve_opportunities_archive("/tmp/asc-no-such-desk-data")
    assert res["pin"] == "missing"
    assert res["warn"] is True
    assert res["bit"] == "latest missing"
    assert res["fallback"] is False


def test_scan_freshness_speaks_archive_pin_bit() -> None:
    now = datetime(2026, 10, 25, 12, 0, tzinfo=timezone.utc)
    when = (now - timedelta(minutes=10)).isoformat()
    g = build_scan_freshness(
        when,
        now=now,
        archive_pin="missing",
        archive_pin_bit="latest missing · healed",
        archive_pin_warn=True,
    )
    assert g["ready"] is True
    assert g["archive_pin"] == "missing"
    assert g["archive_pin_bit"] == "latest missing · healed"
    assert g["archive_pin_warn"] is True
    assert "latest missing · healed" in g["line"]
    # Age band on the line stays fresh; display tone escalates for CSS.
    assert " · fresh · " in g["line"]
    assert g["tone"] == "aging"


def test_scan_freshness_pin_only_when_no_scan_time() -> None:
    g = build_scan_freshness(
        None,
        archive_pin="dangling",
        archive_pin_bit="latest dangling",
        archive_pin_warn=True,
    )
    assert g["ready"] is True
    assert g["tone"] == "stale"
    # xang1234 snapshot-first: pin-only paint is last-publish, not live.
    assert g["snapshot"] is True
    assert g["line"] == "snapshot · latest dangling"


def test_scan_freshness_speaks_stale_pin_bit() -> None:
    now = datetime(2026, 10, 25, 12, 0, tzinfo=timezone.utc)
    when = (now - timedelta(minutes=10)).isoformat()
    full_bit = (
        "latest stale · 2 behind · hot · 66.7% · "
        "vs 1 pin · thin · 33.3% · behind vs pin align · hot|thin · "
        "Δ wide · +33.4pp · lean vs Δ align · wide · lag 31d · stale · healed"
    )
    bit_core = (
        "latest stale · 2 behind · hot · 66.7% · "
        "vs 1 pin · thin · 33.3% · lag 31d · stale · healed"
    )
    pin_lean = (
        "behind vs pin align · hot|thin · Δ wide · +33.4pp · "
        "lean vs Δ align · wide"
    )
    g = build_scan_freshness(
        when,
        now=now,
        archive_pin="stale",
        archive_pin_bit=full_bit,
        archive_pin_bit_core=bit_core,
        archive_pin_lean=pin_lean,
        archive_pin_lean_warn=True,
        archive_pin_warn=True,
    )
    assert full_bit in g["line"]
    assert " · fresh · " in g["line"]
    assert g["tone"] == "aging"
    assert g["archive_pin"] == "stale"
    assert g["archive_pin_bit_core"] == bit_core
    assert g["archive_pin_lean"] == pin_lean
    assert g["archive_pin_lean_warn"] is True
    # Bare warn hid which ladder stages spoke (Screener weight lean meta).
    assert g["archive_pin_lean_meta"] == "warn · behind · Δ · lean"


def test_archive_pin_lean_meta_names_spoken_stages() -> None:
    """Quiet/warn chip names pin-lean stages (not a static cascade)."""
    assert archive_pin_lean_meta("") == "quiet"
    quiet = (
        "damaged vs ok align · quiet|strong · Δ wide · -60pp · "
        "lean vs Δ align · wide · Δ lead · ok · "
        "Δ lead size · 4× · "
        "Δ lead size sides · ok 80% · damaged 20%"
    )
    assert archive_pin_lean_meta(quiet) == (
        "quiet · 6 folds · damaged · Δ · lean · lead · +2"
    )
    behind = (
        "behind vs pin align · hot|thin · Δ wide · +33.4pp · "
        "lean vs Δ align · wide · lag/share align · both thin"
    )
    assert archive_pin_lean_meta(behind) == (
        "quiet · 4 folds · behind · Δ · lean · lag/share"
    )
    clash = (
        "damaged vs ok clash · damaged hot · ok ok · Δ thin · 0pp · "
        "lean vs Δ align · thin"
    )
    assert archive_pin_lean_meta(clash, warn=True) == (
        "clash · damaged · Δ · lean"
    )
    assert archive_pin_lean_meta(behind, warn=True) == (
        "warn · behind · Δ · lean · lag/share"
    )


def test_opportunities_markdown_prefers_latest(tmp_path: Path) -> None:
    from openbb_backend.main import _opportunities_markdown_body

    arch = tmp_path / "archive"
    arch.mkdir()
    target = arch / "opportunities_20260101_120000.json"
    target.write_text(
        '{"recommendations":[{"symbol":"AAPL","asset_class":"stock",'
        '"score":40,"reasoning":"ok"}]}'
    )
    (arch / "opportunities_latest.json").symlink_to(target.name)

    body = _opportunities_markdown_body(tmp_path)
    assert "AAPL" in body
    assert "Archive pin" not in body


def test_opportunities_markdown_falls_back_when_latest_stale(tmp_path: Path) -> None:
    """Widget hard-read of opportunities_latest hid keep-newest (#682/#685)."""
    from openbb_backend.main import _opportunities_markdown_body

    arch = tmp_path / "archive"
    arch.mkdir()
    pinned = arch / "opportunities_20260101_120000.json"
    pinned.write_text(
        '{"recommendations":[{"symbol":"OLD","asset_class":"stock",'
        '"score":1,"reasoning":"stale pin"}]}'
    )
    newer = arch / "opportunities_20260201_120000.json"
    newer.write_text(
        '{"recommendations":[{"symbol":"NEW","asset_class":"stock",'
        '"score":99,"reasoning":"keep newest"}]}'
    )
    (arch / "opportunities_latest.json").symlink_to(pinned.name)

    body = _opportunities_markdown_body(tmp_path)
    assert "NEW" in body
    assert "OLD" not in body
    assert (
        "latest stale · 1 behind · hot · 50% · vs 1 pin · 50% · "
        "behind vs pin clash · behind hot · pin ok · Δ thin · 0pp · "
        "lean vs Δ align · thin · lag 31d · stale · "
        "lag/share clash · stale · hot · "
        "lag/share vs lean align · both clash · "
        "lag/share↔lean vs lean↔Δ align · both align · healed"
    ) in body


def test_opportunities_markdown_prefers_txt_twin_of_resolved(tmp_path: Path) -> None:
    from openbb_backend.main import _opportunities_markdown_body

    arch = tmp_path / "archive"
    arch.mkdir()
    newer = arch / "opportunities_20260201_120000.json"
    # Contentful JSON so Workspace may still prefer the twin txt body
    # (empty Total now speaks ZERO_RESULT over a calm twin — see below).
    newer.write_text(
        json.dumps(
            {
                "recommendations": [
                    {
                        "symbol": "AAPL",
                        "asset_class": "stock",
                        "score": 40,
                        "reasoning": "keep",
                    }
                ],
                "crypto_leaders": [],
                "stock_breakouts": [],
            }
        )
    )
    (arch / "opportunities_20260201_120000.txt").write_text("# From twin txt\nKEEP")
    pinned = arch / "opportunities_20260101_120000.json"
    pinned.write_text("{}")
    (arch / "opportunities_latest.json").symlink_to(pinned.name)
    (arch / "opportunities_latest.txt").write_text("# Stale twin\nOLD")

    body = _opportunities_markdown_body(tmp_path)
    assert "KEEP" in body
    assert "OLD" not in body
    assert "healed" in body
    # Contentful resolved twin — pin bit is keep-prior / heal honesty, not the
    # empty-stale cascade that spoke when the newer publish was all-empty lists.
    assert "From twin txt" in body or "KEEP" in body


def test_opportunities_markdown_empty_json_beats_calm_txt_twin(
    tmp_path: Path,
) -> None:
    """xang1234 #885 + portfolio AI: empty JSON Total > calm txt twin.

    Preferring ``.txt`` whenever it existed hid Screener quiet|incomplete
    ZERO_RESULT on Workspace after a real empty publish wrote both files.
    """
    from openbb_backend.main import _opportunities_markdown_body

    arch = tmp_path / "archive"
    arch.mkdir()
    quiet = {
        "scan_time": "2026-12-11T12:00:00",
        "recommendations": [],
        "crypto_leaders": [],
        "stock_breakouts": [],
        "listed_funds": [],
    }
    (arch / "opportunities_latest.json").write_text(
        json.dumps(quiet), encoding="utf-8"
    )
    (arch / "opportunities_latest.txt").write_text(
        "PRE-MARKET OPPORTUNITY LIST\n"
        "SUMMARY:\n"
        "  Total Crypto Leaders: 0\n"
        "  Total Stock Breakouts: 0\n"
        "  Total Recommendations: 0\n"
        "End of Report\n",
        encoding="utf-8",
    )

    body = _opportunities_markdown_body(tmp_path)
    assert "nothing current · 0 · quiet" in body
    assert "Total Recommendations: 0" not in body
    assert "PRE-MARKET OPPORTUNITY LIST" not in body

    incomplete = {"scan_time": "2026-12-11T12:00:00", "recommendations": []}
    (arch / "opportunities_latest.json").write_text(
        json.dumps(incomplete), encoding="utf-8"
    )
    body = _opportunities_markdown_body(tmp_path)
    assert "nothing current · 0 · incomplete" in body
    assert "missing crypto" in body
    assert "PRE-MARKET OPPORTUNITY LIST" not in body


def test_opportunities_markdown_damaged_json_beats_calm_txt_twin(
    tmp_path: Path,
) -> None:
    """xang1234 #885 + portfolio AI: damaged JSON > calm txt twin.

    Preferring ``.txt`` whenever it existed hid a truncated / wrong-container
    publish behind ``Total Recommendations: 0``. Presence alone ≠ usable —
    speak ``damaged`` (not quiet|incomplete from ``_load_json``→``{}``).
    """
    from openbb_backend.main import _opportunities_markdown_body

    arch = tmp_path / "archive"
    arch.mkdir()
    (arch / "opportunities_latest.json").write_text("{not-json", encoding="utf-8")
    (arch / "opportunities_latest.txt").write_text(
        "PRE-MARKET OPPORTUNITY LIST\n"
        "SUMMARY:\n"
        "  Total Recommendations: 0\n"
        "End of Report\n",
        encoding="utf-8",
    )

    body = _opportunities_markdown_body(tmp_path)
    assert "nothing current · 0 · damaged" in body
    assert "quiet" not in body.split("damaged", 1)[0]
    assert "incomplete" not in body
    assert "Total Recommendations: 0" not in body
    assert "PRE-MARKET OPPORTUNITY LIST" not in body

    # Wrong-container object (array) is also unusable — same refuse.
    (arch / "opportunities_latest.json").write_text("[]", encoding="utf-8")
    body = _opportunities_markdown_body(tmp_path)
    assert "nothing current · 0 · damaged" in body
    assert "Total Recommendations: 0" not in body

    # Damaged alone (no twin) must not invent incomplete empty via ``{}``.
    (arch / "opportunities_latest.txt").unlink()
    body = _opportunities_markdown_body(tmp_path)
    assert "nothing current · 0 · damaged" in body
    assert "incomplete" not in body


def test_opportunities_markdown_missing_json_beats_calm_txt_twin(
    tmp_path: Path,
) -> None:
    """xang1234 #885 + portfolio AI: absent JSON > calm txt twin.

    Preferring ``.txt`` whenever it existed hid a deleted / never-written
    machine publish behind ``Total Recommendations: 0``. Twin alone ≠
    usable JSON — speak ``missing`` (not damaged / quiet|incomplete).
    """
    from openbb_backend.main import _opportunities_markdown_body

    arch = tmp_path / "archive"
    arch.mkdir()
    (arch / "opportunities_latest.txt").write_text(
        "PRE-MARKET OPPORTUNITY LIST\n"
        "SUMMARY:\n"
        "  Total Recommendations: 0\n"
        "End of Report\n",
        encoding="utf-8",
    )

    body = _opportunities_markdown_body(tmp_path)
    assert "nothing current · 0 · missing" in body
    assert "damaged" not in body
    assert "quiet" not in body
    assert "incomplete" not in body
    assert "Total Recommendations: 0" not in body
    assert "PRE-MARKET OPPORTUNITY LIST" not in body

    # Contentful twin without JSON is still missing (not a Workspace publish).
    (arch / "opportunities_latest.txt").write_text(
        "# From orphan twin\nKEEP AAPL\n",
        encoding="utf-8",
    )
    body = _opportunities_markdown_body(tmp_path)
    assert "nothing current · 0 · missing" in body
    assert "KEEP AAPL" not in body
    assert "From orphan twin" not in body

    # Neither JSON nor twin → real empty archive (not a fake missing twin).
    (arch / "opportunities_latest.txt").unlink()
    body = _opportunities_markdown_body(tmp_path)
    assert "No opportunity archive yet" in body
    # Pin omitted on empty archive; AI last-known may still speak (not "missing").
    assert "Archive pin" not in body
    assert " · missing" not in body
    assert "0 · missing" not in body


def test_heal_skips_malformed_newest_publish(tmp_path: Path) -> None:
    """xang1234 8d447fa: refuse malformed session — pin usable older only."""
    arch = tmp_path / "archive"
    arch.mkdir()
    good = arch / "opportunities_20260101_120000.json"
    good.write_text('{"ok": true}')
    good_txt = arch / "opportunities_20260101_120000.txt"
    good_txt.write_text("good")
    junk = arch / "opportunities_20260201_120000.json"
    junk.write_text("{not-json")
    (arch / "opportunities_20260201_120000.txt").write_text("junk")
    (arch / "opportunities_latest.json").symlink_to(good.name)
    (arch / "opportunities_latest.txt").symlink_to(good_txt.name)

    assert heal_opportunities_latest_pin(arch) is False
    assert (arch / "opportunities_latest.json").resolve() == good.resolve()
    assert (arch / "opportunities_latest.txt").resolve() == good_txt.resolve()


def test_opportunity_results_have_content_sleeves() -> None:
    """Empty lists / non-dict rows are not contentful (#847 empty-live)."""
    assert opportunity_results_have_content(
        {"recommendations": [{"symbol": "AAPL"}]}
    )
    assert opportunity_results_have_content(
        {"listed_funds": [{"symbol": "GLD"}], "recommendations": []}
    )
    assert not opportunity_results_have_content(
        {
            "recommendations": [],
            "crypto_leaders": [],
            "stock_breakouts": [],
            "listed_funds": [],
        }
    )
    assert not opportunity_results_have_content({"recommendations": ["x"]})
    assert not opportunity_results_have_content({})
    assert not opportunity_results_have_content(None)


def test_save_empty_live_preserves_contentful_latest(tmp_path: Path) -> None:
    """xang1234 #847: empty scan must not wipe a prior ideas pin."""
    arch = tmp_path / "archive"
    arch.mkdir()
    prior = arch / "opportunities_20260101_120000.json"
    prior.write_text(
        '{"recommendations":[{"symbol":"AAPL","rank":1}],'
        '"crypto_leaders":[],"stock_breakouts":[],"listed_funds":[]}'
    )
    (arch / "opportunities_latest.json").symlink_to(prior.name)
    before = list(arch.glob("opportunities_2*.json"))

    scanner = object.__new__(MarketScanner)
    empty = {
        "scan_time": "2026-12-06T18:00:00",
        "recommendations": [],
        "crypto_leaders": [],
        "stock_breakouts": [],
        "listed_funds": [],
    }
    json_path, report_path = scanner.save_opportunities_to_archive(
        empty, data_dir=str(tmp_path)
    )
    assert json_path is None and report_path is None
    assert (arch / "opportunities_latest.json").resolve() == prior.resolve()
    assert list(arch.glob("opportunities_2*.json")) == before
    # xang1234 #894: unpublished empty must not keep an assembly scan_time.
    assert "scan_time" not in empty


def test_save_stamps_scan_time_at_publish_commit(tmp_path: Path) -> None:
    """xang1234 #894: scan_time is publish commit UTC, not assembly stamp."""
    scanner = object.__new__(MarketScanner)
    results = {
        "scan_time": "2000-01-01T00:00:00",  # stale assembly stamp
        "recommendations": [{"symbol": "AAPL", "rank": 1, "asset_class": "stock",
                             "strategy": "momentum", "reasoning": "test"}],
        "crypto_leaders": [],
        "stock_breakouts": [],
        "listed_funds": [],
    }
    json_path, report_path = scanner.save_opportunities_to_archive(
        results, data_dir=str(tmp_path)
    )
    assert json_path is not None and report_path is not None
    stamped = results["scan_time"]
    assert stamped.endswith("Z")
    assert stamped != "2000-01-01T00:00:00"
    on_disk = json.loads(json_path.read_text(encoding="utf-8"))
    assert on_disk["scan_time"] == stamped
    # Filename clock matches publish stamp (UTC Ymd_HMS).
    dt = datetime.fromisoformat(stamped.replace("Z", "+00:00"))
    assert dt.tzinfo is not None
    assert json_path.name == (
        f"opportunities_{dt.strftime('%Y%m%d_%H%M%S')}.json"
    )


def test_heal_prefers_contentful_over_newer_empty(tmp_path: Path) -> None:
    """Empty stamp newer than ideas must not become keep-newest (#847)."""
    arch = tmp_path / "archive"
    arch.mkdir()
    ideas = arch / "opportunities_20260101_120000.json"
    ideas.write_text(
        '{"recommendations":[{"symbol":"MSFT"}],'
        '"crypto_leaders":[],"stock_breakouts":[],"listed_funds":[]}'
    )
    (arch / "opportunities_20260101_120000.txt").write_text("ideas")
    empty = arch / "opportunities_20260201_120000.json"
    empty.write_text(
        '{"recommendations":[],"crypto_leaders":[],'
        '"stock_breakouts":[],"listed_funds":[]}'
    )
    (arch / "opportunities_20260201_120000.txt").write_text("empty")
    (arch / "opportunities_latest.json").symlink_to(empty.name)
    (arch / "opportunities_latest.txt").symlink_to(
        "opportunities_20260201_120000.txt"
    )

    assert heal_opportunities_latest_pin(arch) is True
    assert (arch / "opportunities_latest.json").resolve() == ideas.resolve()


def test_opportunity_keep_prior_count_and_severity() -> None:
    """Empty-live keep-prior magnitude (#849/#855); refuse bool invent."""
    assert opportunity_content_row_count(None) == 0
    assert opportunity_content_row_count({}) == 0
    assert (
        opportunity_content_row_count(
            {
                "recommendations": [{"symbol": "A"}],
                "crypto_leaders": [{"symbol": "BTC"}],
                "stock_breakouts": ["skip"],
                "listed_funds": [],
            }
        )
        == 2
    )
    assert opportunity_keep_prior_severity(0) == ("cold", True)
    assert opportunity_keep_prior_severity(1) == ("thin", True)
    assert opportunity_keep_prior_severity(2) == ("ok", False)
    assert opportunity_keep_prior_severity(True) == ("cold", True)


def test_opportunity_keep_prior_archive_share_thin_ok_fat() -> None:
    """Of-archive share (#849 of-book peer); refuse bool invent."""
    assert opportunity_keep_prior_archive_share(0, 10) == ("", None, "", False)
    assert opportunity_keep_prior_archive_share(2, 0) == ("", None, "", False)
    assert opportunity_keep_prior_archive_share(None, 10) == ("", None, "", False)
    assert opportunity_keep_prior_archive_share(2, None) == ("", None, "", False)
    assert opportunity_keep_prior_archive_share(True, 10) == ("", None, "", False)
    assert opportunity_keep_prior_archive_share(2, True) == ("", None, "", False)
    # 2/50 = 4% thin
    assert opportunity_keep_prior_archive_share(2, 50) == (
        "of archive thin · 4%",
        4,
        "thin",
        True,
    )
    # 2/10 = 20% mid ok
    assert opportunity_keep_prior_archive_share(2, 10) == (
        "of archive ok · 20%",
        20,
        "ok",
        False,
    )
    # 2/2 = 100% fat
    assert opportunity_keep_prior_archive_share(2, 2) == (
        "of archive fat · 100%",
        100,
        "fat",
        True,
    )
    # Cap prior > book
    assert opportunity_keep_prior_archive_share(5, 2)[1] == 100
    # 2/3 keep → 66.7%, not whole 67%.
    assert opportunity_keep_prior_archive_share(2, 3) == (
        "of archive fat · 66.7%",
        66.7,
        "fat",
        True,
    )
    assert "67%" not in opportunity_keep_prior_archive_share(2, 3)[0]


def test_resolve_empty_pin_falls_back_to_contentful(tmp_path: Path) -> None:
    """Desk speaks keep prior · N when empty pin wiped ideas (#847/#849)."""
    arch = tmp_path / "archive"
    arch.mkdir()
    ideas = arch / "opportunities_20260101_120000.json"
    ideas.write_text(
        '{"recommendations":[{"symbol":"NVDA"}],'
        '"crypto_leaders":[],"stock_breakouts":[],"listed_funds":[]}'
    )
    empty = arch / "opportunities_20260201_120000.json"
    empty.write_text(
        '{"recommendations":[],"crypto_leaders":[],'
        '"stock_breakouts":[],"listed_funds":[]}'
    )
    (arch / "opportunities_latest.json").symlink_to(empty.name)

    res = resolve_opportunities_archive(tmp_path)
    assert res["pin"] == "empty"
    assert res["fallback"] is True
    assert res["healed"] is True
    assert res["warn"] is True
    assert res["keep_prior_n"] == 1
    assert res["keep_prior_severity"] == "thin"
    assert res["keep_prior_warn"] is True
    assert res["keep_prior_archive_pct"] == 100
    assert res["keep_prior_archive_severity"] == "fat"
    assert res["keep_prior_archive_warn"] is True
    assert res["keep_prior_vs_archive"] == (
        "keep vs archive clash · keep thin · archive fat"
    )
    assert res["keep_prior_vs_archive_warn"] is True
    assert res["keep_prior_vs_archive_delta_pp"] == 100
    assert res["keep_prior_vs_archive_delta_severity"] == "wide"
    assert res["keep_prior_vs_archive_lean_vs_delta"] == "align · wide"
    assert res["keep_prior_vs_archive_lean_vs_delta_warn"] is True
    assert res["keep_prior_vs_archive_delta_lead"] == "keep"
    # Sole-publish 100% keep → quieter 0 → Δ lead size silent.
    assert res["keep_prior_vs_archive_delta_lead_size"] is None
    assert res["keep_prior_market"] == "stock-only"
    assert res["keep_prior_market_pct"] == 100
    assert res["keep_prior_venue"] == "US-only"
    assert res["keep_prior_venue_pct"] == 100
    assert res["bit"] == (
        "latest empty · keep prior · thin · 1 · stock-only · US-only · of archive fat · 100% · "
        "keep vs archive clash · keep thin · archive fat · "
        "Δ wide · +100pp · lean vs Δ align · wide · Δ lead · keep · healed"
    )
    assert opportunity_publish_content_count(ideas) == 1
    assert opportunity_archive_content_total(arch) == 1
    assert Path(res["path"]) == ideas
    assert (arch / "opportunities_latest.json").resolve() == ideas.resolve()


def test_opportunity_keep_prior_market_mix_sleeves() -> None:
    """xang1234 #860: absolute N hid stock|crypto ownership of preserved ideas."""
    assert opportunity_content_sleeve_counts({}) == (0, 0)
    assert opportunity_keep_prior_market_mix({}) == ("", "", None)
    assert opportunity_keep_prior_market_mix(
        {"recommendations": [{"symbol": "AAPL"}], "crypto_leaders": []}
    ) == (" · stock-only", "stock-only", 100)
    assert opportunity_keep_prior_market_mix(
        {"recommendations": [], "crypto_leaders": [{"symbol": "BTC-USD"}]}
    ) == (" · crypto-only", "crypto-only", 100)
    assert opportunity_content_sleeve_counts(
        {
            "recommendations": [{"symbol": "AAPL"}],
            "crypto_leaders": [{"symbol": "BTC-USD"}],
            "stock_breakouts": [],
            "listed_funds": [],
        }
    ) == (1, 1)
    assert opportunity_keep_prior_market_mix(
        {
            "recommendations": [{"symbol": "AAPL"}],
            "crypto_leaders": [{"symbol": "BTC-USD"}],
        }
    ) == (" · stock/crypto tied", "tied", 50)
    assert opportunity_keep_prior_market_mix(
        {
            "recommendations": [{"symbol": "AAPL"}, {"symbol": "MSFT"}],
            "crypto_leaders": [{"symbol": "BTC-USD"}],
        }
    ) == (" · stock · 66.7%", "stock", 66.7)
    assert "67%" not in opportunity_keep_prior_market_mix(
        {
            "recommendations": [{"symbol": "AAPL"}, {"symbol": "MSFT"}],
            "crypto_leaders": [{"symbol": "BTC-USD"}],
        }
    )[0]
    assert opportunity_keep_prior_market_mix(
        {
            "recommendations": [{"symbol": "AAPL"}],
            "crypto_leaders": [
                {"symbol": "BTC-USD"},
                {"symbol": "ETH-USD"},
            ],
        }
    ) == (" · crypto · 66.7%", "crypto", 66.7)
    # Bool / non-dict rows do not invent sleeve mass.
    assert opportunity_content_sleeve_counts(
        {"recommendations": [True, "AAPL"], "crypto_leaders": [None]}
    ) == (0, 0)


def test_opportunity_keep_prior_venue_mix_us_xetra() -> None:
    """xang1234 #860: stock|crypto alone hid US|Xetra equity ownership."""
    assert opportunity_content_venue_counts({}) == (0, 0)
    assert opportunity_keep_prior_venue_mix({}) == ("", "", None)
    assert opportunity_keep_prior_venue_mix(
        {"recommendations": [{"symbol": "AAPL"}], "crypto_leaders": []}
    ) == (" · US-only", "US-only", 100)
    assert opportunity_keep_prior_venue_mix(
        {
            "recommendations": [{"symbol": "SAP.DE"}],
            "crypto_leaders": [],
            "stock_breakouts": [],
            "listed_funds": [],
        }
    ) == (" · Xetra-only", "Xetra-only", 100)
    assert opportunity_content_venue_counts(
        {
            "recommendations": [{"symbol": "AAPL"}],
            "stock_breakouts": [{"symbol": "SAP.DE"}],
            "crypto_leaders": [{"symbol": "BTC-USD"}],
            "listed_funds": [],
        }
    ) == (1, 1)
    assert opportunity_keep_prior_venue_mix(
        {
            "recommendations": [{"symbol": "AAPL"}],
            "stock_breakouts": [{"symbol": "SAP.DE"}],
            "crypto_leaders": [{"symbol": "BTC-USD"}],
        }
    ) == (" · US/Xetra tied", "tied", 50)
    assert opportunity_keep_prior_venue_mix(
        {
            "recommendations": [
                {"symbol": "AAPL"},
                {"symbol": "MSFT"},
            ],
            "stock_breakouts": [{"symbol": "SAP.DE"}],
        }
    ) == (" · US · 66.7%", "US", 66.7)
    assert "67%" not in opportunity_keep_prior_venue_mix(
        {
            "recommendations": [
                {"symbol": "AAPL"},
                {"symbol": "MSFT"},
            ],
            "stock_breakouts": [{"symbol": "SAP.DE"}],
        }
    )[0]
    assert opportunity_keep_prior_venue_mix(
        {
            "recommendations": [{"symbol": "AAPL"}],
            "listed_funds": [
                {"symbol": "SAP.DE"},
                {"symbol": "SIE.DE"},
            ],
        }
    ) == (" · Xetra · 66.7%", "Xetra", 66.7)
    # Crypto-only stays silent on equity venue (no invent US).
    assert opportunity_keep_prior_venue_mix(
        {"recommendations": [], "crypto_leaders": [{"symbol": "BTC-USD"}]}
    ) == ("", "", None)
    # Blank-symbol equity sleeve → venue unknown (xang1234 #862 /
    # breadth keep-prior peer: stock-only must not silent-default US).
    blank_equity = {
        "recommendations": [{"symbol": ""}, {"symbol": "   "}, {}],
        "crypto_leaders": [],
    }
    assert opportunity_content_venue_counts(blank_equity) == (0, 0)
    assert opportunity_content_sleeve_counts(blank_equity) == (0, 3)
    assert opportunity_keep_prior_venue_mix(blank_equity) == (
        " · venue unknown",
        "unknown",
        None,
    )
    assert opportunity_keep_prior_market_mix(blank_equity) == (
        " · stock-only",
        "stock-only",
        100,
    )


def test_resolve_empty_pin_keep_prior_venue_unknown_blank_symbols(
    tmp_path: Path,
) -> None:
    """Blank-symbol equity preserve speaks venue unknown (xang1234 #862)."""
    arch = tmp_path / "archive"
    arch.mkdir()
    ideas = arch / "opportunities_20260101_120000.json"
    ideas.write_text(
        '{"recommendations":[{"symbol":""},{"symbol":"  "},{}],'
        '"crypto_leaders":[],"stock_breakouts":[],"listed_funds":[]}'
    )
    empty = arch / "opportunities_20260201_120000.json"
    empty.write_text(
        '{"recommendations":[],"crypto_leaders":[],'
        '"stock_breakouts":[],"listed_funds":[]}'
    )
    (arch / "opportunities_latest.json").symlink_to(empty.name)

    res = resolve_opportunities_archive(tmp_path)
    assert res["keep_prior_n"] == 3
    assert res["keep_prior_severity"] == "ok"
    assert res["keep_prior_market"] == "stock-only"
    assert res["keep_prior_venue"] == "unknown"
    assert res["keep_prior_venue_pct"] is None
    assert "stock-only · venue unknown" in res["bit"]


def test_resolve_empty_pin_keep_prior_ok_multi(tmp_path: Path) -> None:
    """≥2 preserved sleeve rows speak keep prior · ok (not fragile thin)."""
    arch = tmp_path / "archive"
    arch.mkdir()
    ideas = arch / "opportunities_20260101_120000.json"
    ideas.write_text(
        '{"recommendations":[{"symbol":"AAPL"},{"symbol":"MSFT"}],'
        '"crypto_leaders":[{"symbol":"BTC-USD"}],'
        '"stock_breakouts":[],"listed_funds":[]}'
    )
    empty = arch / "opportunities_20260201_120000.json"
    empty.write_text(
        '{"recommendations":[],"crypto_leaders":[],'
        '"stock_breakouts":[],"listed_funds":[]}'
    )
    (arch / "opportunities_latest.json").symlink_to(empty.name)

    res = resolve_opportunities_archive(tmp_path)
    assert res["keep_prior_n"] == 3
    assert res["keep_prior_severity"] == "ok"
    assert res["keep_prior_warn"] is False
    assert res["keep_prior_market"] == "stock"
    assert res["keep_prior_market_pct"] == 66.7
    assert res["keep_prior_venue"] == "US-only"
    assert res["keep_prior_venue_pct"] == 100
    assert res["keep_prior_archive_pct"] == 100
    assert res["keep_prior_vs_archive"] == (
        "keep vs archive clash · keep ok · archive fat"
    )
    assert res["keep_prior_vs_archive_warn"] is True
    assert res["keep_prior_vs_archive_delta_pp"] == 100
    assert res["keep_prior_vs_archive_delta_severity"] == "wide"
    assert res["keep_prior_vs_archive_lean_vs_delta"] == "align · wide"
    assert res["keep_prior_vs_archive_lean_vs_delta_warn"] is True
    assert res["keep_prior_vs_archive_delta_lead"] == "keep"
    assert res["keep_prior_vs_archive_delta_lead_size"] is None
    assert res["bit"] == (
        "latest empty · keep prior · ok · 3 · stock · 66.7% · US-only · of archive fat · 100% · "
        "keep vs archive clash · keep ok · archive fat · "
        "Δ wide · +100pp · lean vs Δ align · wide · Δ lead · keep · healed"
    )
    assert "67%" not in res["bit"]


def test_resolve_empty_pin_keep_prior_crypto_only(tmp_path: Path) -> None:
    """Sole crypto preserve names crypto-only (not a stock ideas day)."""
    arch = tmp_path / "archive"
    arch.mkdir()
    ideas = arch / "opportunities_20260101_120000.json"
    ideas.write_text(
        '{"recommendations":[],"crypto_leaders":[{"symbol":"BTC-USD"},'
        '{"symbol":"ETH-USD"}],"stock_breakouts":[],"listed_funds":[]}'
    )
    empty = arch / "opportunities_20260201_120000.json"
    empty.write_text(
        '{"recommendations":[],"crypto_leaders":[],'
        '"stock_breakouts":[],"listed_funds":[]}'
    )
    (arch / "opportunities_latest.json").symlink_to(empty.name)

    res = resolve_opportunities_archive(tmp_path)
    assert res["keep_prior_n"] == 2
    assert res["keep_prior_severity"] == "ok"
    assert res["keep_prior_market"] == "crypto-only"
    assert res["keep_prior_market_pct"] == 100
    assert res["keep_prior_venue"] == ""
    assert res["keep_prior_venue_pct"] is None
    assert "keep prior · ok · 2 · crypto-only" in res["bit"]
    assert "US-only" not in res["bit"]
    assert "Xetra" not in res["bit"]


def test_resolve_empty_pin_keep_prior_xetra_venue(tmp_path: Path) -> None:
    """Sole Xetra equity preserve names Xetra-only (not a US ideas day)."""
    arch = tmp_path / "archive"
    arch.mkdir()
    ideas = arch / "opportunities_20260101_120000.json"
    ideas.write_text(
        '{"recommendations":[{"symbol":"SAP.DE"},{"symbol":"SIE.DE"}],'
        '"crypto_leaders":[],"stock_breakouts":[],"listed_funds":[]}'
    )
    empty = arch / "opportunities_20260201_120000.json"
    empty.write_text(
        '{"recommendations":[],"crypto_leaders":[],'
        '"stock_breakouts":[],"listed_funds":[]}'
    )
    (arch / "opportunities_latest.json").symlink_to(empty.name)

    res = resolve_opportunities_archive(tmp_path)
    assert res["keep_prior_n"] == 2
    assert res["keep_prior_severity"] == "ok"
    assert res["keep_prior_market"] == "stock-only"
    assert res["keep_prior_venue"] == "Xetra-only"
    assert res["keep_prior_venue_pct"] == 100
    assert "stock-only · Xetra-only" in res["bit"]


def test_resolve_empty_pin_keep_prior_of_archive_thin(tmp_path: Path) -> None:
    """Kept newest is a thin slice of archived idea mass (count≠share)."""
    arch = tmp_path / "archive"
    arch.mkdir()
    older = arch / "opportunities_20251201_120000.json"
    older.write_text(
        '{"recommendations":['
        + ",".join(f'{{"symbol":"S{i}"}}' for i in range(48))
        + '],"crypto_leaders":[],"stock_breakouts":[],"listed_funds":[]}'
    )
    ideas = arch / "opportunities_20260101_120000.json"
    ideas.write_text(
        '{"recommendations":[{"symbol":"AAPL"},{"symbol":"MSFT"}],'
        '"crypto_leaders":[],"stock_breakouts":[],"listed_funds":[]}'
    )
    empty = arch / "opportunities_20260201_120000.json"
    empty.write_text(
        '{"recommendations":[],"crypto_leaders":[],'
        '"stock_breakouts":[],"listed_funds":[]}'
    )
    (arch / "opportunities_latest.json").symlink_to(empty.name)

    res = resolve_opportunities_archive(tmp_path)
    assert res["keep_prior_n"] == 2
    assert res["keep_prior_severity"] == "ok"
    assert opportunity_archive_content_total(arch) == 50
    assert res["keep_prior_archive_pct"] == 4
    assert res["keep_prior_archive_severity"] == "thin"
    assert res["keep_prior_archive_warn"] is True
    assert res["keep_prior_vs_archive"] == (
        "keep vs archive clash · keep ok · archive thin"
    )
    assert res["keep_prior_vs_archive_warn"] is True
    assert res["keep_prior_vs_archive_delta_pp"] == -92
    assert res["keep_prior_vs_archive_delta_severity"] == "wide"
    assert res["keep_prior_vs_archive_lean_vs_delta"] == "align · wide"
    assert res["keep_prior_vs_archive_lean_vs_delta_warn"] is True
    assert res["keep_prior_vs_archive_delta_lead"] == "rest"
    assert res["keep_prior_vs_archive_delta_lead_size"] == 24.0
    assert res["keep_prior_vs_archive_delta_lead_size_louder_pct"] == 96
    assert res["keep_prior_vs_archive_delta_lead_size_quieter_pct"] == 4
    assert res["keep_prior_market"] == "stock-only"
    assert res["keep_prior_venue"] == "US-only"
    assert res["bit"] == (
        "latest empty · keep prior · ok · 2 · stock-only · US-only · of archive thin · 4% · "
        "keep vs archive clash · keep ok · archive thin · "
        "Δ wide · -92pp · lean vs Δ align · wide · Δ lead · rest · "
        "Δ lead size · 24× · Δ lead size sides · rest 96% · keep 4% · healed"
    )
    # No junk publishes → keep-prior strip stays alone (no damaged fold).
    assert res["pin_lean"] == ""
    assert res["keep_prior_vs_damaged_delta_lead_size_moods"] == ""


def test_opportunity_keep_prior_vs_damaged_delta_lead_size_moods_helpers() -> None:
    """Matching Δ lead polarity ≠ equal preserve vs junk magnitude."""
    assert opportunity_keep_prior_vs_damaged_delta_lead_size_moods(
        None, 3.0
    ) == ("", False)
    assert opportunity_keep_prior_vs_damaged_delta_lead_size_moods(
        24.0, None
    ) == ("", False)
    assert opportunity_keep_prior_vs_damaged_delta_lead_size_moods(
        True, 3.0
    ) == ("", False)
    assert opportunity_keep_prior_vs_damaged_delta_lead_size_moods(
        24.0, True
    ) == ("", False)
    assert opportunity_keep_prior_vs_damaged_delta_lead_size_moods(
        3.0, 3.0
    ) == ("align · both 3×", True)
    assert opportunity_keep_prior_vs_damaged_delta_lead_size_moods(
        1.5, 1.5
    ) == ("align · both 1.5×", False)
    assert opportunity_keep_prior_vs_damaged_delta_lead_size_moods(
        24.0, 3.0
    ) == ("clash · keep/rest 24× · damaged/ok 3×", True)


def test_resolve_empty_keep_prior_speaks_damaged_size_moods(
    tmp_path: Path,
) -> None:
    """Empty heal fold speaks junk meters + Δ size moods vs keep-prior size.

    Keep-prior strip alone hid a quiet damaged archive and 24× vs 3×
    ownership spreads (Mode A race≠mix / Screener junk≠unique moods).
    """
    arch = tmp_path / "archive"
    arch.mkdir()
    older = arch / "opportunities_20251201_120000.json"
    older.write_text(
        '{"recommendations":['
        + ",".join(f'{{"symbol":"S{i}"}}' for i in range(48))
        + '],"crypto_leaders":[],"stock_breakouts":[],"listed_funds":[]}'
    )
    ideas = arch / "opportunities_20260101_120000.json"
    ideas.write_text(
        '{"recommendations":[{"symbol":"AAPL"},{"symbol":"MSFT"}],'
        '"crypto_leaders":[],"stock_breakouts":[],"listed_funds":[]}'
    )
    empty = arch / "opportunities_20260201_120000.json"
    empty.write_text(
        '{"recommendations":[],"crypto_leaders":[],'
        '"stock_breakouts":[],"listed_funds":[]}'
    )
    (arch / "opportunities_20260115_120000.json").write_text("[]")
    (arch / "opportunities_latest.json").symlink_to(empty.name)

    res = resolve_opportunities_archive(tmp_path)
    assert res["keep_prior_vs_archive_delta_lead_size"] == 24.0
    assert res["damaged"] == 1
    assert res["ok"] == 3
    assert res["damaged_share_pct"] == 25
    assert res["damaged_share_severity"] == "quiet"
    assert res["ok_share_pct"] == 75
    assert res["ok_share_severity"] == "strong"
    assert res["damaged_vs_ok_delta_lead"] == "ok"
    assert res["damaged_vs_ok_delta_lead_size"] == 3.0
    assert res["keep_prior_vs_damaged_delta_lead_size_moods"] == (
        "clash · keep/rest 24× · damaged/ok 3×"
    )
    assert res["keep_prior_vs_damaged_delta_lead_size_moods_warn"] is True
    assert res["pin_lean_warn"] is True
    assert "1 damaged · quiet · 25%" in res["pin_lean"]
    assert "damaged vs ok align · quiet|strong" in res["pin_lean"]
    assert "Δ lead size · 3×" in res["pin_lean"]
    assert (
        "Δ lead size moods clash · keep/rest 24× · damaged/ok 3×"
        in res["pin_lean"]
    )
    # Strip stays preserve-first; junk fold does not rewrite bit_core.
    assert res["bit"].startswith("latest empty · keep prior · ok · 2")
    assert "damaged" not in res["bit_core"]
    assert archive_pin_lean_meta(res["pin_lean"], warn=True).startswith(
        "clash ·"
    )


def test_opportunity_keep_prior_vs_archive_lean_align_clash() -> None:
    """Count severity ≠ share severity after of-archive share (Yahoo peer)."""
    assert opportunity_keep_prior_vs_archive_lean("", "thin") == ("", False)
    assert opportunity_keep_prior_vs_archive_lean("cold", "thin") == ("", False)
    assert opportunity_keep_prior_vs_archive_lean("ok", "") == ("", False)
    assert opportunity_keep_prior_vs_archive_lean("ok", "ok") == (
        "keep vs archive align · both ok",
        False,
    )
    assert opportunity_keep_prior_vs_archive_lean("thin", "thin") == (
        "keep vs archive align · both thin",
        False,
    )
    assert opportunity_keep_prior_vs_archive_lean("ok", "thin") == (
        "keep vs archive clash · keep ok · archive thin",
        True,
    )
    assert opportunity_keep_prior_vs_archive_lean("ok", "fat") == (
        "keep vs archive clash · keep ok · archive fat",
        True,
    )
    assert opportunity_keep_prior_vs_archive_lean("thin", "fat") == (
        "keep vs archive clash · keep thin · archive fat",
        True,
    )
    assert opportunity_keep_prior_vs_archive_lean("thin", "ok") == (
        "keep vs archive clash · keep thin · archive ok",
        True,
    )
    assert opportunity_keep_prior_vs_archive_lean(" OK ", " Fat") == (
        "keep vs archive clash · keep ok · archive fat",
        True,
    )


def test_opportunity_keep_prior_vs_archive_delta_wide_thin_mid() -> None:
    """Lean hid keep%−rest% share Δ after of-archive lean (Yahoo peer)."""
    # No lean → silent (do not invent Δ without lean).
    assert opportunity_keep_prior_vs_archive_delta(67) == (None, "", "", False)
    assert opportunity_keep_prior_vs_archive_delta(67, lean_bit="") == (
        None,
        "",
        "",
        False,
    )
    # Refuse bool lean — str(True) must not unlock Δ after lean never spoke.
    assert opportunity_keep_prior_vs_archive_delta(
        67, lean_bit=True  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert opportunity_keep_prior_vs_archive_delta(
        67, lean_bit=False  # type: ignore[arg-type]
    ) == (None, "", "", False)
    # Bool / gap / >100 → silent (never True→1pp invent).
    assert opportunity_keep_prior_vs_archive_delta(
        True, lean_bit="keep vs archive align · both ok"
    ) == (None, "", "", False)
    assert opportunity_keep_prior_vs_archive_delta(
        None, lean_bit="keep vs archive align · both ok"
    ) == (None, "", "", False)
    assert opportunity_keep_prior_vs_archive_delta(
        101, lean_bit="keep vs archive align · both ok"
    ) == (None, "", "", False)
    # 67% keep → rest 33% → Δ +34 wide; clash + wide warns.
    assert opportunity_keep_prior_vs_archive_delta(
        67, lean_bit="keep vs archive clash · keep ok · archive fat"
    ) == (34, "wide", "align · wide", True)
    # 4% keep → rest 96% → Δ −92 wide; clash + wide warns.
    assert opportunity_keep_prior_vs_archive_delta(
        4, lean_bit="keep vs archive clash · keep ok · archive thin"
    ) == (-92, "wide", "align · wide", True)
    # 20% keep → rest 80% → Δ −60 wide; both-ok stays calm.
    assert opportunity_keep_prior_vs_archive_delta(
        20, lean_bit="keep vs archive align · both ok"
    ) == (-60, "wide", "align · wide", False)
    # 50/50 → Δ 0 thin.
    assert opportunity_keep_prior_vs_archive_delta(
        50, lean_bit="keep vs archive clash · keep thin · archive fat"
    ) == (0, "thin", "align · thin", False)
    # both thin + wide warns (adverse align).
    assert opportunity_keep_prior_vs_archive_delta(
        5, lean_bit="keep vs archive align · both thin"
    ) == (-90, "wide", "align · wide", True)
    # Mid band (45% → Δ −10) → lean vs Δ clash · mid warn.
    assert opportunity_keep_prior_vs_archive_delta(
        45, lean_bit="keep vs archive align · both ok"
    ) == (-10, "", "clash · lean · Δ mid", True)
    # 2/3 keep → +33.4pp, not whole +33pp.
    assert opportunity_keep_prior_vs_archive_delta(
        66.7, lean_bit="keep vs archive clash · keep ok · archive fat"
    ) == (33.4, "wide", "align · wide", True)


def test_opportunity_keep_prior_vs_archive_delta_lead_keep_rest() -> None:
    """Signed ±pp hid which keep|rest sleeve owns the Δ (Yahoo peer)."""
    # No lean-vs-Δ align → silent.
    assert opportunity_keep_prior_vs_archive_delta_lead(34, "wide") == ""
    assert (
        opportunity_keep_prior_vs_archive_delta_lead(
            34, "wide", lean_vs_delta="clash · lean · Δ mid"
        )
        == ""
    )
    # Mid severity / 0pp / bool → silent.
    assert (
        opportunity_keep_prior_vs_archive_delta_lead(
            34, "", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert (
        opportunity_keep_prior_vs_archive_delta_lead(
            0, "thin", lean_vs_delta="align · thin"
        )
        == ""
    )
    assert (
        opportunity_keep_prior_vs_archive_delta_lead(
            True, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert (
        opportunity_keep_prior_vs_archive_delta_lead(
            None, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    # Positive keep%−rest% → keep; negative → rest.
    assert (
        opportunity_keep_prior_vs_archive_delta_lead(
            34, "wide", lean_vs_delta="align · wide"
        )
        == "keep"
    )
    assert (
        opportunity_keep_prior_vs_archive_delta_lead(
            -92, "wide", lean_vs_delta="align · wide"
        )
        == "rest"
    )
    assert (
        opportunity_keep_prior_vs_archive_delta_lead(
            -60, "wide", lean_vs_delta="align · wide"
        )
        == "rest"
    )
    assert (
        opportunity_keep_prior_vs_archive_delta_lead(
            5, "thin", lean_vs_delta="align · thin"
        )
        == "keep"
    )


def test_opportunity_keep_prior_vs_archive_delta_lead_size_helpers() -> None:
    """Δ lead name hid louder%÷quieter% magnitude (Yahoo keep↔book peer)."""
    # No lead / bool pct / sole sleeve → silent.
    assert opportunity_keep_prior_vs_archive_delta_lead_size(67) == (
        None,
        None,
        None,
    )
    assert opportunity_keep_prior_vs_archive_delta_lead_size(
        67, delta_lead=""
    ) == (None, None, None)
    assert opportunity_keep_prior_vs_archive_delta_lead_size(
        True, delta_lead="keep"
    ) == (None, None, None)
    assert opportunity_keep_prior_vs_archive_delta_lead_size(
        100, delta_lead="keep"
    ) == (None, None, None)
    assert opportunity_keep_prior_vs_archive_delta_lead_size(
        0, delta_lead="rest"
    ) == (None, None, None)
    # 4% keep → rest 96% → 24×; lead rest names louder first.
    assert opportunity_keep_prior_vs_archive_delta_lead_size(
        4, delta_lead="rest"
    ) == (24.0, 96, 4)
    # 20% keep → rest 80% → 4×.
    assert opportunity_keep_prior_vs_archive_delta_lead_size(
        20, delta_lead="rest"
    ) == (4.0, 80, 20)
    # 67% keep → rest 33% → ~2.03×.
    assert opportunity_keep_prior_vs_archive_delta_lead_size(
        67, delta_lead="keep"
    ) == (2.03, 67, 33)
    # 2/3 keep → sides 66.7% / 33.3%, not whole 67% / 33%.
    assert opportunity_keep_prior_vs_archive_delta_lead_size(
        66.7, delta_lead="keep"
    ) == (2.0, 66.7, 33.3)


def test_resolve_empty_pin_keep_prior_vs_archive_align(tmp_path: Path) -> None:
    """Mid of-archive share + ok count speak keep vs archive align · both ok."""
    arch = tmp_path / "archive"
    arch.mkdir()
    older = arch / "opportunities_20251201_120000.json"
    older.write_text(
        '{"recommendations":['
        + ",".join(f'{{"symbol":"S{i}"}}' for i in range(8))
        + '],"crypto_leaders":[],"stock_breakouts":[],"listed_funds":[]}'
    )
    ideas = arch / "opportunities_20260101_120000.json"
    ideas.write_text(
        '{"recommendations":[{"symbol":"AAPL"},{"symbol":"MSFT"}],'
        '"crypto_leaders":[],"stock_breakouts":[],"listed_funds":[]}'
    )
    empty = arch / "opportunities_20260201_120000.json"
    empty.write_text(
        '{"recommendations":[],"crypto_leaders":[],'
        '"stock_breakouts":[],"listed_funds":[]}'
    )
    (arch / "opportunities_latest.json").symlink_to(empty.name)

    res = resolve_opportunities_archive(tmp_path)
    assert res["keep_prior_n"] == 2
    assert res["keep_prior_severity"] == "ok"
    assert opportunity_archive_content_total(arch) == 10
    assert res["keep_prior_archive_pct"] == 20
    assert res["keep_prior_archive_severity"] == "ok"
    assert res["keep_prior_archive_warn"] is False
    assert res["keep_prior_vs_archive"] == "keep vs archive align · both ok"
    assert res["keep_prior_vs_archive_warn"] is False
    assert res["keep_prior_vs_archive_delta_pp"] == -60
    assert res["keep_prior_vs_archive_delta_severity"] == "wide"
    assert res["keep_prior_vs_archive_lean_vs_delta"] == "align · wide"
    assert res["keep_prior_vs_archive_lean_vs_delta_warn"] is False
    assert res["keep_prior_vs_archive_delta_lead"] == "rest"
    assert res["keep_prior_vs_archive_delta_lead_size"] == 4.0
    assert res["keep_prior_vs_archive_delta_lead_size_louder_pct"] == 80
    assert res["keep_prior_vs_archive_delta_lead_size_quieter_pct"] == 20
    assert res["keep_prior_market"] == "stock-only"
    assert res["keep_prior_venue"] == "US-only"
    assert res["bit"] == (
        "latest empty · keep prior · ok · 2 · stock-only · US-only · of archive ok · 20% · "
        "keep vs archive align · both ok · "
        "Δ wide · -60pp · lean vs Δ align · wide · Δ lead · rest · "
        "Δ lead size · 4× · Δ lead size sides · rest 80% · keep 20% · healed"
    )


def test_resolve_heals_damaged_latest_pin(tmp_path: Path) -> None:
    """Damaged pin target → speak damaged + heal to newest usable object."""
    arch = tmp_path / "archive"
    arch.mkdir()
    good = arch / "opportunities_20260101_120000.json"
    good.write_text('{"ok": true}')
    junk = arch / "opportunities_20260201_120000.json"
    junk.write_text("[]")  # wrong container ≠ usable book
    (arch / "opportunities_latest.json").symlink_to(junk.name)

    res = resolve_opportunities_archive(tmp_path)
    assert res["pin"] == "damaged"
    assert res["fallback"] is True
    assert res["healed"] is True
    assert res["warn"] is True
    assert res["bit"] == "latest damaged · healed"
    assert Path(res["path"]).resolve() == good.resolve()
    assert (arch / "opportunities_latest.json").resolve() == good.resolve()


def test_resolve_ignores_malformed_newer_for_stale(tmp_path: Path) -> None:
    """Valid pin is not stale when only newer publishes are damaged.

    Still speaks skipped junk — silent usable-filter ≠ clean archive
    (xang1234 40a968e + Screener junk share).
    """
    arch = tmp_path / "archive"
    arch.mkdir()
    pinned = arch / "opportunities_20260101_120000.json"
    pinned.write_text('{"pin": true}')
    (arch / "opportunities_20260201_120000.json").write_text("{truncated")
    (arch / "opportunities_latest.json").symlink_to(pinned.name)

    res = resolve_opportunities_archive(tmp_path)
    assert res["pin"] == "latest"
    assert res["fallback"] is False
    assert res["warn"] is True
    assert res["damaged"] == 1
    assert res["damaged_share_pct"] == 50
    assert res["damaged_share_severity"] == "hot"
    assert res["ok"] == 1
    assert res["ok_share_pct"] == 50
    assert res["ok_share_severity"] == ""
    assert res["damaged_vs_ok_lead"] == ""
    assert res["damaged_vs_ok_sample_gap"] == "damaged/ok tied"
    # 50/50 → damaged hot · ok mid → sole lean clash (Screener junk vs ok).
    assert res["damaged_vs_ok_lean"] == (
        "damaged vs ok clash · damaged hot · ok ok"
    )
    assert res["damaged_vs_ok_lean_warn"] is True
    # 50/50 → 0pp thin (abs <10); lean vs Δ align · thin (mid is 10–19pp).
    assert res["damaged_vs_ok_delta_pp"] == 0
    assert res["damaged_vs_ok_delta_severity"] == "thin"
    assert res["damaged_vs_ok_lean_vs_delta"] == "align · thin"
    assert res["damaged_vs_ok_lean_vs_delta_warn"] is False
    # 0pp thin → Δ lead silent (signed zero has no owner); size stays silent.
    assert res["damaged_vs_ok_delta_lead"] == ""
    assert res["damaged_vs_ok_delta_lead_size"] is None
    assert res["damaged_vs_ok_delta_lead_size_louder_pct"] is None
    assert res["damaged_vs_ok_delta_lead_size_quieter_pct"] is None
    assert res["pin_lean"] == (
        f"{res['damaged_vs_ok_lean']} · Δ thin · 0pp · lean vs Δ align · thin"
    )
    assert res["pin_lean_warn"] is True  # lean clash still warns
    assert res["bit_core"] == (
        "1 damaged · hot · 50% · vs 1 ok · 50% · damaged/ok tied"
    )
    assert res["bit"] == f"{res['bit_core']} · {res['pin_lean']}"
    assert Path(res["path"]).resolve() == pinned.resolve()


def test_resolve_speaks_damaged_quiet_share(tmp_path: Path) -> None:
    """Quiet damaged share when junk is a small slice of the archive."""
    arch = tmp_path / "archive"
    arch.mkdir()
    newest_ok = None
    for stamp in (
        "20260101_120000",
        "20260102_120000",
        "20260103_120000",
        "20260104_120000",
    ):
        newest_ok = arch / f"opportunities_{stamp}.json"
        newest_ok.write_text('{"ok": true}')
    assert newest_ok is not None
    (arch / "opportunities_latest.json").symlink_to(newest_ok.name)
    # One junk among 5 slots → 20% quiet (not newer than the pin).
    (arch / "opportunities_20260103_180000.json").write_text("[]")

    res = resolve_opportunities_archive(tmp_path)
    assert res["pin"] == "latest"
    assert res["damaged"] == 1
    assert res["damaged_share_pct"] == 20
    assert res["damaged_share_severity"] == "quiet"
    assert res["ok"] == 4
    assert res["ok_share_pct"] == 80
    assert res["ok_share_severity"] == "strong"
    assert res["damaged_vs_ok_lead"] == "ok"
    assert res["damaged_vs_ok_lead_pct"] == 80
    assert res["damaged_vs_ok_sample_gap"] == ""
    assert res["damaged_vs_ok_lean"] == (
        "damaged vs ok align · quiet|strong"
    )
    assert res["damaged_vs_ok_lean_warn"] is False
    # 20−80 = −60pp wide; favorable quiet|strong stays calm on Δ warn.
    assert res["damaged_vs_ok_delta_pp"] == -60
    assert res["damaged_vs_ok_delta_severity"] == "wide"
    assert res["damaged_vs_ok_lean_vs_delta"] == "align · wide"
    assert res["damaged_vs_ok_lean_vs_delta_warn"] is False
    assert res["damaged_vs_ok_delta_lead"] == "ok"
    # 80÷20 = 4×; lead name ≠ how many times louder owns quieter.
    assert res["damaged_vs_ok_delta_lead_size"] == 4.0
    assert res["damaged_vs_ok_delta_lead_size_louder_pct"] == 80
    assert res["damaged_vs_ok_delta_lead_size_quieter_pct"] == 20
    assert res["pin_lean"] == (
        f"{res['damaged_vs_ok_lean']} · Δ wide · -60pp · "
        "lean vs Δ align · wide · Δ lead · ok · "
        "Δ lead size · 4× · "
        "Δ lead size sides · ok 80% · damaged 20%"
    )
    assert res["pin_lean_warn"] is False
    assert res["bit_core"] == (
        "1 damaged · quiet · 20% · vs 4 ok · strong · 80% · lead ok · 80%"
    )
    assert res["bit"] == f"{res['bit_core']} · {res['pin_lean']}"
    assert res["warn"] is True


def test_resolve_speaks_damaged_vs_ok_thin(tmp_path: Path) -> None:
    """All-but-one damaged → vs 1 ok · thin + lead damaged (ownership)."""
    arch = tmp_path / "archive"
    arch.mkdir()
    pinned = arch / "opportunities_20260101_120000.json"
    pinned.write_text('{"pin": true}')
    (arch / "opportunities_latest.json").symlink_to(pinned.name)
    for stamp in (
        "20260102_120000",
        "20260103_120000",
        "20260104_120000",
    ):
        (arch / f"opportunities_{stamp}.json").write_text("{truncated")

    res = resolve_opportunities_archive(tmp_path)
    assert res["pin"] == "latest"
    assert res["damaged"] == 3
    assert res["damaged_share_pct"] == 75
    assert res["damaged_share_severity"] == "hot"
    assert res["ok"] == 1
    assert res["ok_share_pct"] == 25
    assert res["ok_share_severity"] == "thin"
    assert res["damaged_vs_ok_lead"] == "damaged"
    assert res["damaged_vs_ok_lead_pct"] == 75
    assert res["damaged_vs_ok_sample_gap"] == ""
    assert res["damaged_vs_ok_lean"] == (
        "damaged vs ok align · hot|thin"
    )
    assert res["damaged_vs_ok_lean_warn"] is False
    # 75−25 = +50pp wide; adverse hot|thin + Δ wide warns.
    assert res["damaged_vs_ok_delta_pp"] == 50
    assert res["damaged_vs_ok_delta_severity"] == "wide"
    assert res["damaged_vs_ok_lean_vs_delta"] == "align · wide"
    assert res["damaged_vs_ok_lean_vs_delta_warn"] is True
    assert res["damaged_vs_ok_delta_lead"] == "damaged"
    # 75÷25 = 3×; lead name ≠ magnitude.
    assert res["damaged_vs_ok_delta_lead_size"] == 3.0
    assert res["damaged_vs_ok_delta_lead_size_louder_pct"] == 75
    assert res["damaged_vs_ok_delta_lead_size_quieter_pct"] == 25
    assert res["pin_lean"] == (
        f"{res['damaged_vs_ok_lean']} · Δ wide · +50pp · "
        "lean vs Δ align · wide · Δ lead · damaged · "
        "Δ lead size · 3× · "
        "Δ lead size sides · damaged 75% · ok 25%"
    )
    assert res["pin_lean_warn"] is True
    assert res["bit_core"] == (
        "3 damaged · hot · 75% · vs 1 ok · thin · 25% · lead damaged · 75%"
    )
    assert res["bit"] == f"{res['bit_core']} · {res['pin_lean']}"
    assert res["warn"] is True


def test_resolve_damaged_share_keeps_tenth(tmp_path: Path) -> None:
    """2 damaged of 3 cannot print whole 67% beside keep-prior tenths."""
    arch = tmp_path / "archive"
    arch.mkdir()
    pinned = arch / "opportunities_20260101_120000.json"
    pinned.write_text('{"pin": true}')
    (arch / "opportunities_latest.json").symlink_to(pinned.name)
    (arch / "opportunities_20260102_120000.json").write_text("{truncated")
    (arch / "opportunities_20260103_120000.json").write_text("[]")

    res = resolve_opportunities_archive(tmp_path)
    assert res["pin"] == "latest"
    assert res["damaged"] == 2
    assert res["ok"] == 1
    assert res["damaged_share_pct"] == 66.7
    assert res["ok_share_pct"] == 33.3
    assert res["damaged_vs_ok_lead"] == "damaged"
    assert res["damaged_vs_ok_lead_pct"] == 66.7
    assert res["damaged_vs_ok_delta_pp"] == 33.4
    assert "67%" not in res["bit"]
    assert "33%" not in res["bit"].replace("33.3%", "")
    assert "lead damaged · 66.7%" in res["bit"]
    assert "Δ wide · +33.4pp" in res["pin_lean"]
    assert "damaged 66.7%" in res["pin_lean"]
    assert "ok 33.3%" in res["pin_lean"]


def test_opportunity_damaged_vs_ok_lead_helpers() -> None:
    """Lead / tied / sole-side silence for damaged vs ok ownership."""
    bit, name, pct = opportunity_damaged_vs_ok_lead(3, 1)
    assert bit == "lead damaged · 75%"
    assert name == "damaged"
    assert pct == 75
    assert opportunity_damaged_vs_ok_sample_gap(3, 1) == ""

    bit, name, pct = opportunity_damaged_vs_ok_lead(1, 4)
    assert bit == "lead ok · 80%"
    assert name == "ok"
    assert pct == 80

    assert opportunity_damaged_vs_ok_lead(1, 1) == ("", "", None)
    assert opportunity_damaged_vs_ok_sample_gap(1, 1) == "damaged/ok tied"
    assert opportunity_damaged_vs_ok_lead(2, 0) == ("", "", None)
    assert opportunity_damaged_vs_ok_sample_gap(2, 0) == ""
    assert opportunity_damaged_vs_ok_lead(0, 0) == ("", "", None)

    # 2/3 keep a tenth so counts cannot print whole 67%.
    bit, name, pct = opportunity_damaged_vs_ok_lead(2, 1)
    assert bit == "lead damaged · 66.7%"
    assert name == "damaged"
    assert pct == 66.7
    assert "67%" not in bit


def test_opportunity_damaged_vs_ok_bool_refuse() -> None:
    """Bool/gap cannot invent archive leads, ties, Δ pp, or size (True→1)."""
    lean = "damaged vs ok align · quiet|strong"
    # int(True)→1 / int(False)→0 would invent lead damaged · 100% or a 1/1 tie.
    assert opportunity_damaged_vs_ok_lead(True, 2) == ("", "", None)
    assert opportunity_damaged_vs_ok_lead(3, False) == ("", "", None)
    assert opportunity_damaged_vs_ok_lead(True, True) == ("", "", None)
    assert opportunity_damaged_vs_ok_sample_gap(True, True) == ""
    assert opportunity_damaged_vs_ok_sample_gap(True, 1) == ""
    # float(True)→1% / float(False)→0% would invent thin Δ / 1× size.
    assert opportunity_damaged_vs_ok_delta(True, 0, lean_bit=lean) == (
        None,
        "",
        "",
        False,
    )
    assert opportunity_damaged_vs_ok_delta(75, False, lean_bit=lean) == (
        None,
        "",
        "",
        False,
    )
    assert (
        opportunity_damaged_vs_ok_delta_lead(
            True, "thin", lean_vs_delta="align · thin"
        )
        == ""
    )
    assert opportunity_damaged_vs_ok_delta_lead_size(
        True, 25, delta_lead="damaged"
    ) == (None, None, None)
    assert opportunity_damaged_vs_ok_delta_lead_size(
        75, False, delta_lead="damaged"
    ) == (None, None, None)


def test_opportunity_damaged_vs_ok_lean_helpers() -> None:
    """Align / clash / mid-silent for damaged vs ok severity lean."""
    bit, warn = opportunity_damaged_vs_ok_lean("hot", "thin")
    assert bit == "damaged vs ok align · hot|thin"
    assert warn is False

    bit, warn = opportunity_damaged_vs_ok_lean("quiet", "strong")
    assert bit == "damaged vs ok align · quiet|strong"
    assert warn is False

    bit, warn = opportunity_damaged_vs_ok_lean("hot", "strong")
    assert bit == "damaged vs ok clash · damaged hot · ok strong"
    assert warn is True

    bit, warn = opportunity_damaged_vs_ok_lean("hot", "")
    assert bit == "damaged vs ok clash · damaged hot · ok ok"
    assert warn is True

    bit, warn = opportunity_damaged_vs_ok_lean("quiet", "")
    assert bit == "damaged vs ok clash · damaged quiet · ok ok"
    assert warn is False

    assert opportunity_damaged_vs_ok_lean("", "") == ("", False)
    assert opportunity_damaged_vs_ok_lean("ok", "ok") == ("", False)


def test_opportunity_damaged_vs_ok_delta_helpers() -> None:
    """Wide / thin / mid + adverse hot|thin warn for damaged vs ok share Δ."""
    lean_fav = "damaged vs ok align · quiet|strong"
    pp, sev, lvd, warn = opportunity_damaged_vs_ok_delta(
        20, 80, lean_bit=lean_fav
    )
    assert (pp, sev, lvd, warn) == (-60, "wide", "align · wide", False)

    lean_adv = "damaged vs ok align · hot|thin"
    pp, sev, lvd, warn = opportunity_damaged_vs_ok_delta(
        75, 25, lean_bit=lean_adv
    )
    assert (pp, sev, lvd, warn) == (50, "wide", "align · wide", True)

    lean_clash = "damaged vs ok clash · damaged hot · ok ok"
    # 0pp is thin (abs <10), not mid.
    pp, sev, lvd, warn = opportunity_damaged_vs_ok_delta(
        50, 50, lean_bit=lean_clash
    )
    assert (pp, sev, lvd, warn) == (0, "thin", "align · thin", False)

    # Mid band (10≤abs<20) → lean vs Δ clash · lean · Δ mid.
    pp, sev, lvd, warn = opportunity_damaged_vs_ok_delta(
        55, 45, lean_bit=lean_clash
    )
    assert (pp, sev, lvd, warn) == (10, "", "clash · lean · Δ mid", True)

    # Thin spread (<10pp) when lean spoke.
    pp, sev, lvd, warn = opportunity_damaged_vs_ok_delta(
        52, 48, lean_bit=lean_clash
    )
    assert (pp, sev, lvd, warn) == (4, "thin", "align · thin", False)

    # Refuse bool lean — str(True) must not unlock Δ after lean never spoke.
    assert opportunity_damaged_vs_ok_delta(
        75, 25, lean_bit=True  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert opportunity_damaged_vs_ok_delta(
        75, 25, lean_bit=False  # type: ignore[arg-type]
    ) == (None, "", "", False)

    # No lean → silent.
    assert opportunity_damaged_vs_ok_delta(75, 25, lean_bit="") == (
        None,
        "",
        "",
        False,
    )


def test_opportunity_damaged_vs_ok_delta_lead_helpers() -> None:
    """Name which side owns a spoken damaged vs ok Δ; mid/0 silent."""
    assert (
        opportunity_damaged_vs_ok_delta_lead(
            50, "wide", lean_vs_delta="align · wide"
        )
        == "damaged"
    )
    assert (
        opportunity_damaged_vs_ok_delta_lead(
            -60, "wide", lean_vs_delta="align · wide"
        )
        == "ok"
    )
    assert (
        opportunity_damaged_vs_ok_delta_lead(
            4, "thin", lean_vs_delta="align · thin"
        )
        == "damaged"
    )
    # 0pp / mid clash / missing lean-vs-Δ stay silent.
    assert (
        opportunity_damaged_vs_ok_delta_lead(
            0, "thin", lean_vs_delta="align · thin"
        )
        == ""
    )
    assert (
        opportunity_damaged_vs_ok_delta_lead(
            10, "", lean_vs_delta="clash · lean · Δ mid"
        )
        == ""
    )
    assert opportunity_damaged_vs_ok_delta_lead(50, "wide") == ""
    assert (
        opportunity_damaged_vs_ok_delta_lead(
            None, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )


def test_opportunity_damaged_vs_ok_delta_lead_size_helpers() -> None:
    """Louder÷quieter after Δ lead; missing lead / zero quieter silent."""
    assert opportunity_damaged_vs_ok_delta_lead_size(
        75, 25, delta_lead="damaged"
    ) == (3.0, 75.0, 25.0)
    assert opportunity_damaged_vs_ok_delta_lead_size(
        20, 80, delta_lead="ok"
    ) == (4.0, 80.0, 20.0)
    # No lead / zero quieter / missing shares → silent.
    assert opportunity_damaged_vs_ok_delta_lead_size(
        75, 25, delta_lead=""
    ) == (None, None, None)
    assert opportunity_damaged_vs_ok_delta_lead_size(
        100, 0, delta_lead="damaged"
    ) == (None, None, None)
    assert opportunity_damaged_vs_ok_delta_lead_size(
        None, 25, delta_lead="damaged"
    ) == (None, None, None)
