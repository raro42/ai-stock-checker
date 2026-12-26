"""Same-day scan log keeps a contentful report over a later failed replay."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from openbb_backend.desk import (
    contentful_publish_span_sec,
    find_day_scan_archive,
    format_scan_contentful_between,
    format_scan_contentful_clock,
    format_scan_contentful_lag,
    format_scan_contentful_mid_clocks,
    format_scan_contentful_mid_stamps_missing_share,
    format_scan_contentful_mid_stamps_thin,
    format_scan_contentful_mid_stamps_vs_stamped,
    format_scan_contentful_mid_stamps_vs_stamped_delta,
    format_scan_contentful_mid_stamps_vs_stamped_delta_lead,
    format_scan_contentful_mid_stamps_vs_stamped_delta_lead_size,
    format_scan_contentful_mid_stamps_vs_stamped_lead,
    format_scan_contentful_mid_stamps_vs_stamped_lead_size,
    format_scan_contentful_mid_stamps_vs_stamped_lean,
    format_scan_contentful_newest_bit,
    format_scan_contentful_end_stamps_missing_share,
    format_scan_contentful_end_stamps_vs_stamped,
    format_scan_contentful_end_stamps_vs_stamped_delta,
    format_scan_contentful_end_stamps_vs_stamped_delta_lead,
    format_scan_contentful_end_stamps_vs_stamped_delta_lead_size,
    format_scan_contentful_end_stamps_vs_stamped_lean,
    format_scan_contentful_stamp_missing,
    mid_stamps_fold_meta,
    end_stamps_fold_meta,
    newest_fold_meta,
    format_scan_replay_reason,
    format_scan_replay_skip_bit,
    scan_log_replay_coalesce,
)

_TWO_CLOCKS = (
    "newest of 2 contentful · prior 10:00:00Z · open 18:00:00Z · +8h"
)
_THREE_CLOCKS = (
    "newest of 3 contentful · first 08:00:00Z · since first +10h"
    " · prior 12:00:00Z · open 18:00:00Z · +6h"
)


def _content_json() -> str:
    return json.dumps({"recommendations": [{"symbol": "AAPL"}]})


def test_mid_stamps_fold_meta_refuses_bool() -> None:
    assert mid_stamps_fold_meta(True) == ("", False)
    assert mid_stamps_fold_meta(1) == ("", False)
    assert mid_stamps_fold_meta("") == ("", False)
    assert mid_stamps_fold_meta("mid stamp missing · hot · 100%") == (
        "hot",
        True,
    )
    assert mid_stamps_fold_meta("mid stamps thin · 2 of 3 · 33%") == (
        "thin",
        True,
    )


def test_format_scan_contentful_stamp_missing_refuses_bool() -> None:
    assert format_scan_contentful_stamp_missing(True) == ""
    assert format_scan_contentful_stamp_missing(1) == ""
    assert format_scan_contentful_stamp_missing("") == ""
    assert format_scan_contentful_stamp_missing("mid") == ""
    assert format_scan_contentful_stamp_missing("open") == "open stamp missing"
    assert format_scan_contentful_stamp_missing("prior") == "prior stamp missing"
    assert format_scan_contentful_stamp_missing("first") == "first stamp missing"


def test_format_scan_contentful_end_stamps_missing_share_refuses_bool() -> None:
    assert format_scan_contentful_end_stamps_missing_share(True, 0) == ""
    assert format_scan_contentful_end_stamps_missing_share(1, True) == ""
    assert format_scan_contentful_end_stamps_missing_share(False, False) == ""
    assert format_scan_contentful_end_stamps_missing_share(0, 0) == ""
    assert format_scan_contentful_end_stamps_missing_share(2, 2) == ""
    assert format_scan_contentful_end_stamps_missing_share(2, 1) == "hot · 50%"
    assert format_scan_contentful_end_stamps_missing_share(3, 0) == "hot · 100%"
    assert format_scan_contentful_end_stamps_missing_share(3, 2) == "33.3%"
    assert format_scan_contentful_end_stamps_missing_share(5, 4) == "quiet · 20%"
    # Tiny nonzero share cannot print 0%.
    assert format_scan_contentful_end_stamps_missing_share(250, 249) == (
        "quiet · 0.4%"
    )


def test_format_scan_contentful_end_stamps_vs_stamped_refuses_bool() -> None:
    assert format_scan_contentful_end_stamps_vs_stamped(True, 0) == ""
    assert format_scan_contentful_end_stamps_vs_stamped(1, True) == ""
    assert format_scan_contentful_end_stamps_vs_stamped(False, False) == ""
    assert format_scan_contentful_end_stamps_vs_stamped(0, 0) == ""
    assert format_scan_contentful_end_stamps_vs_stamped(2, 2) == ""
    assert format_scan_contentful_end_stamps_vs_stamped(1, 0) == (
        "vs 0 stamped · thin · 0%"
    )
    assert format_scan_contentful_end_stamps_vs_stamped(2, 0) == (
        "vs 0 stamped · thin · 0%"
    )
    assert format_scan_contentful_end_stamps_vs_stamped(2, 1) == (
        "vs 1 stamped · 50%"
    )
    assert format_scan_contentful_end_stamps_vs_stamped(3, 1) == (
        "vs 1 stamped · thin · 33.3%"
    )
    assert format_scan_contentful_end_stamps_vs_stamped(3, 2) == (
        "vs 2 stamped · 66.7%"
    )
    assert format_scan_contentful_end_stamps_vs_stamped(4, 3) == (
        "vs 3 stamped · strong · 75%"
    )
    assert format_scan_contentful_end_stamps_vs_stamped(5, 3) == (
        "vs 3 stamped · 60%"
    )


def test_format_scan_contentful_end_stamps_vs_stamped_lean_refuses_bool() -> None:
    """Sides/share ≠ severity agreement. Bool / mid-mid must not invent lean."""
    assert format_scan_contentful_end_stamps_vs_stamped_lean(True, 0) == ""
    assert format_scan_contentful_end_stamps_vs_stamped_lean(1, True) == ""
    assert format_scan_contentful_end_stamps_vs_stamped_lean(False, False) == ""
    assert format_scan_contentful_end_stamps_vs_stamped_lean(0, 0) == ""
    assert format_scan_contentful_end_stamps_vs_stamped_lean(2, 2) == ""
    # Mid both (33.3% missing · 66.7% stamped) stay silent — neither lean spoke.
    assert format_scan_contentful_end_stamps_vs_stamped_lean(3, 2) == ""
    assert format_scan_contentful_end_stamps_vs_stamped_lean(1, 0) == (
        "missing vs stamped align · hot|thin"
    )
    assert format_scan_contentful_end_stamps_vs_stamped_lean(2, 0) == (
        "missing vs stamped align · hot|thin"
    )
    # hot · 50% + mid stamped 50% → clash (exactly one lean).
    assert format_scan_contentful_end_stamps_vs_stamped_lean(2, 1) == (
        "missing vs stamped clash · missing hot · stamped ok"
    )
    assert format_scan_contentful_end_stamps_vs_stamped_lean(3, 1) == (
        "missing vs stamped align · hot|thin"
    )
    assert format_scan_contentful_end_stamps_vs_stamped_lean(4, 3) == (
        "missing vs stamped align · quiet|strong"
    )
    assert format_scan_contentful_end_stamps_vs_stamped_lean(4, 1) == (
        "missing vs stamped align · hot|thin"
    )


def test_format_scan_contentful_end_stamps_vs_stamped_delta_refuses_bool() -> None:
    """Lean labels ≠ share spread. Bool / no-lean must not invent Δ."""
    assert format_scan_contentful_end_stamps_vs_stamped_delta(True, 0) == ""
    assert format_scan_contentful_end_stamps_vs_stamped_delta(1, True) == ""
    assert format_scan_contentful_end_stamps_vs_stamped_delta(False, False) == ""
    assert format_scan_contentful_end_stamps_vs_stamped_delta(0, 0) == ""
    assert format_scan_contentful_end_stamps_vs_stamped_delta(2, 2) == ""
    # Mid both lean silent → no Δ unlock.
    assert format_scan_contentful_end_stamps_vs_stamped_delta(3, 2) == ""
    # 100% − 0% = +100pp → wide.
    assert format_scan_contentful_end_stamps_vs_stamped_delta(1, 0) == (
        "Δ wide · +100pp · lean vs Δ align · wide"
    )
    assert format_scan_contentful_end_stamps_vs_stamped_delta(2, 0) == (
        "Δ wide · +100pp · lean vs Δ align · wide"
    )
    # 50% − 50% = 0pp → thin.
    assert format_scan_contentful_end_stamps_vs_stamped_delta(2, 1) == (
        "Δ thin · 0pp · lean vs Δ align · thin"
    )
    # 66.7% − 33.3% = +33.4pp → wide.
    assert format_scan_contentful_end_stamps_vs_stamped_delta(3, 1) == (
        "Δ wide · +33.4pp · lean vs Δ align · wide"
    )
    # 25% − 75% = −50pp → wide.
    assert format_scan_contentful_end_stamps_vs_stamped_delta(4, 3) == (
        "Δ wide · -50pp · lean vs Δ align · wide"
    )
    # 75% − 25% = +50pp → wide.
    assert format_scan_contentful_end_stamps_vs_stamped_delta(4, 1) == (
        "Δ wide · +50pp · lean vs Δ align · wide"
    )


def test_format_scan_contentful_end_stamps_vs_stamped_delta_lead_refuses_bool() -> None:
    """Signed ±pp ≠ ownership. Bool / mid-clash / 0pp must not invent lead."""
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead(True, 0) == ""
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead(1, True) == ""
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead(False, False) == ""
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead(0, 0) == ""
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead(1, 1) == ""
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead(2, 2) == ""
    # Mid both lean silent → no Δ unlock → no lead.
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead(3, 2) == ""
    # 50% − 50% = 0pp thin align → no ownership lead.
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead(2, 1) == ""
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead(1, 0) == (
        "Δ lead · missing"
    )
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead(2, 0) == (
        "Δ lead · missing"
    )
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead(3, 1) == (
        "Δ lead · missing"
    )
    # 25% − 75% → stamped owns the spread.
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead(4, 3) == (
        "Δ lead · stamped"
    )
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead(4, 1) == (
        "Δ lead · missing"
    )


def test_format_scan_contentful_end_stamps_vs_stamped_delta_lead_size_refuses_bool() -> None:
    """Lead name ≠ louder÷quieter. Sole-side / no-lead must stay silent."""
    assert (
        format_scan_contentful_end_stamps_vs_stamped_delta_lead_size(True, 0)
        == ""
    )
    assert (
        format_scan_contentful_end_stamps_vs_stamped_delta_lead_size(1, True)
        == ""
    )
    assert (
        format_scan_contentful_end_stamps_vs_stamped_delta_lead_size(
            False, False
        )
        == ""
    )
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead_size(0, 0) == ""
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead_size(1, 1) == ""
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead_size(2, 2) == ""
    # Mid lean silent / 0pp / sole-side 100% → no size.
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead_size(3, 2) == ""
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead_size(2, 1) == ""
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead_size(1, 0) == ""
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead_size(2, 0) == ""
    # 66.7% / 33.3% ≈ 2× missing louder.
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead_size(3, 1) == (
        "Δ lead size · 2× · Δ lead size sides · missing 66.7% · stamped 33.3%"
    )
    # 75% / 25% = 3× stamped louder.
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead_size(4, 3) == (
        "Δ lead size · 3× · Δ lead size sides · stamped 75% · missing 25%"
    )
    assert format_scan_contentful_end_stamps_vs_stamped_delta_lead_size(4, 1) == (
        "Δ lead size · 3× · Δ lead size sides · missing 75% · stamped 25%"
    )


def test_newest_fold_meta_refuses_bool() -> None:
    assert newest_fold_meta(True) == ("", False)
    assert newest_fold_meta(1) == ("", False)
    assert newest_fold_meta("") == ("", False)
    assert newest_fold_meta("newest of 2 contentful · prior 10:00:00Z") == (
        "quiet",
        False,
    )
    assert newest_fold_meta(
        "newest of 3 contentful · first stamp missing · prior 12:00:00Z"
        " · open 18:00:00Z"
    ) == ("missing", True)
    assert newest_fold_meta(
        "newest of 2 contentful · prior 10:00:00Z · open stamp missing"
    ) == ("missing", True)


def test_end_stamps_fold_meta_refuses_bool() -> None:
    assert end_stamps_fold_meta(True) == ("", False)
    assert end_stamps_fold_meta(1) == ("", False)
    assert end_stamps_fold_meta("") == ("", False)
    assert end_stamps_fold_meta("hot · 50% · vs 1 stamped · 50%") == (
        "hot",
        True,
    )
    assert end_stamps_fold_meta(
        "33.3% · vs 2 stamped · strong · 66.7%"
    ) == ("thin", True)


def test_format_scan_contentful_newest_bit_refuses_bool() -> None:
    assert format_scan_contentful_newest_bit(True) == ""
    assert format_scan_contentful_newest_bit(1) == ""
    assert format_scan_contentful_newest_bit(0) == ""
    assert format_scan_contentful_newest_bit(2) == "newest of 2 contentful"


def test_format_scan_contentful_clock_refuses_bool() -> None:
    """A bool epoch must not become prior 00:00:01Z."""
    epoch = int(datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc).timestamp())
    assert format_scan_contentful_clock(True, role="prior") == ""
    assert format_scan_contentful_clock(False, role="open") == ""
    assert format_scan_contentful_clock(0, role="prior") == ""
    assert format_scan_contentful_clock(-1, role="open") == ""
    assert format_scan_contentful_clock(None, role="prior") == ""
    assert format_scan_contentful_clock(1.5, role="open") == ""
    assert format_scan_contentful_clock(epoch, role="nope") == ""
    assert format_scan_contentful_clock(epoch, role="prior") == "prior 10:00:00Z"
    assert format_scan_contentful_clock(epoch + 8 * 3600, role="open") == (
        "open 18:00:00Z"
    )
    assert format_scan_contentful_clock(epoch - 2 * 3600, role="first") == (
        "first 08:00:00Z"
    )


def test_format_scan_contentful_lag_refuses_bool_and_zero() -> None:
    """A count is not the gap. Bool must not become +1s."""
    assert format_scan_contentful_lag(True) == ""
    assert format_scan_contentful_lag(False) == ""
    assert format_scan_contentful_lag(0) == ""
    assert format_scan_contentful_lag(-30) == ""
    assert format_scan_contentful_lag(None) == ""
    assert format_scan_contentful_lag(45) == "+45s"
    assert format_scan_contentful_lag(90) == "+1m"
    assert format_scan_contentful_lag(30 * 60) == "+30m"
    assert format_scan_contentful_lag(8 * 3600) == "+8h"
    assert format_scan_contentful_lag(90 * 60) == "+1h30m"


def test_format_scan_contentful_between_refuses_bool() -> None:
    """Three named clocks are not the whole day. Bool must not become 1 between."""
    assert format_scan_contentful_between(True) == ""
    assert format_scan_contentful_between(False) == ""
    assert format_scan_contentful_between(0) == ""
    assert format_scan_contentful_between(-1) == ""
    assert format_scan_contentful_between(None) == ""
    assert format_scan_contentful_between(1.5) == ""
    assert format_scan_contentful_between(1) == "1 between first and prior"
    assert format_scan_contentful_between(2) == "2 between first and prior"


def test_format_scan_contentful_mid_stamps_thin_refuses_bool() -> None:
    """Between count ≠ stamped clocks. Bool must not invent thin."""
    assert format_scan_contentful_mid_stamps_thin(True, 0) == ""
    assert format_scan_contentful_mid_stamps_thin(1, True) == ""
    assert format_scan_contentful_mid_stamps_thin(False, False) == ""
    assert format_scan_contentful_mid_stamps_thin(0, 0) == ""
    assert format_scan_contentful_mid_stamps_thin(1, 1) == ""
    assert format_scan_contentful_mid_stamps_thin(2, 2) == ""
    assert format_scan_contentful_mid_stamps_thin(1, 0) == "mid stamp missing"
    assert format_scan_contentful_mid_stamps_thin(2, 0) == (
        "mid stamps missing · 2"
    )
    assert format_scan_contentful_mid_stamps_thin(2, 1) == (
        "mid stamps thin · 1 of 2"
    )
    assert format_scan_contentful_mid_stamps_thin(3, 2) == (
        "mid stamps thin · 2 of 3"
    )


def test_format_scan_contentful_mid_stamps_missing_share_refuses_bool() -> None:
    """Absolute thin ≠ missing ownership. Bool must not invent a share."""
    assert format_scan_contentful_mid_stamps_missing_share(True, 0) == ""
    assert format_scan_contentful_mid_stamps_missing_share(1, True) == ""
    assert format_scan_contentful_mid_stamps_missing_share(False, False) == ""
    assert format_scan_contentful_mid_stamps_missing_share(0, 0) == ""
    assert format_scan_contentful_mid_stamps_missing_share(1, 1) == ""
    assert format_scan_contentful_mid_stamps_missing_share(2, 2) == ""
    assert format_scan_contentful_mid_stamps_missing_share(1, 0) == "hot · 100%"
    assert format_scan_contentful_mid_stamps_missing_share(2, 0) == "hot · 100%"
    assert format_scan_contentful_mid_stamps_missing_share(2, 1) == "hot · 50%"
    assert format_scan_contentful_mid_stamps_missing_share(3, 2) == "33.3%"
    assert format_scan_contentful_mid_stamps_missing_share(4, 3) == "quiet · 25%"
    # Tiny nonzero share cannot print 0%.
    assert format_scan_contentful_mid_stamps_missing_share(250, 249) == (
        "quiet · 0.4%"
    )


def test_format_scan_contentful_mid_stamps_vs_stamped_refuses_bool() -> None:
    """Missing% ≠ stamped remainder. Bool must not invent vs stamped."""
    assert format_scan_contentful_mid_stamps_vs_stamped(True, 0) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped(1, True) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped(False, False) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped(0, 0) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped(1, 1) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped(2, 2) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped(1, 0) == (
        "vs 0 stamped · thin · 0%"
    )
    assert format_scan_contentful_mid_stamps_vs_stamped(2, 0) == (
        "vs 0 stamped · thin · 0%"
    )
    assert format_scan_contentful_mid_stamps_vs_stamped(2, 1) == (
        "vs 1 stamped · 50%"
    )
    assert format_scan_contentful_mid_stamps_vs_stamped(3, 1) == (
        "vs 1 stamped · thin · 33.3%"
    )
    assert format_scan_contentful_mid_stamps_vs_stamped(3, 2) == (
        "vs 2 stamped · 66.7%"
    )
    assert format_scan_contentful_mid_stamps_vs_stamped(4, 3) == (
        "vs 3 stamped · strong · 75%"
    )
    # Mid band: stamped% between thin and strong (e.g. 3 of 5 → 60%).
    assert format_scan_contentful_mid_stamps_vs_stamped(5, 3) == (
        "vs 3 stamped · 60%"
    )


def test_format_scan_contentful_mid_stamps_vs_stamped_lead_refuses_bool() -> None:
    """Sides alone ≠ ownership lead. Bool must not invent lead missing."""
    assert format_scan_contentful_mid_stamps_vs_stamped_lead(True, 0) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_lead(1, True) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_lead(False, False) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_lead(0, 0) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_lead(1, 1) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_lead(2, 2) == ""
    # Sole-side (all unstamped) stays silent — vs stamped already spoke 0%.
    assert format_scan_contentful_mid_stamps_vs_stamped_lead(1, 0) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_lead(2, 0) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_lead(2, 1) == (
        "missing/stamped tied"
    )
    assert format_scan_contentful_mid_stamps_vs_stamped_lead(3, 1) == (
        "lead missing · 66.7%"
    )
    assert format_scan_contentful_mid_stamps_vs_stamped_lead(3, 2) == (
        "lead stamped · 66.7%"
    )
    assert format_scan_contentful_mid_stamps_vs_stamped_lead(4, 1) == (
        "lead missing · 75%"
    )
    assert format_scan_contentful_mid_stamps_vs_stamped_lead(4, 3) == (
        "lead stamped · 75%"
    )
    assert format_scan_contentful_mid_stamps_vs_stamped_lead(4, 2) == (
        "missing/stamped tied"
    )


def test_format_scan_contentful_mid_stamps_vs_stamped_lead_size_refuses_bool() -> None:
    """Lead name/% ≠ magnitude. Bool / tied / sole-side must not invent size."""
    assert format_scan_contentful_mid_stamps_vs_stamped_lead_size(True, 0) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_lead_size(1, True) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_lead_size(False, False) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_lead_size(0, 0) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_lead_size(1, 1) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_lead_size(2, 2) == ""
    # Sole-side and tied stay silent (same gate as ownership lead).
    assert format_scan_contentful_mid_stamps_vs_stamped_lead_size(1, 0) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_lead_size(2, 0) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_lead_size(2, 1) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_lead_size(4, 2) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_lead_size(3, 1) == (
        "lead size · 2× · lead size sides · missing 2 · stamped 1"
    )
    assert format_scan_contentful_mid_stamps_vs_stamped_lead_size(3, 2) == (
        "lead size · 2× · lead size sides · stamped 2 · missing 1"
    )
    assert format_scan_contentful_mid_stamps_vs_stamped_lead_size(4, 1) == (
        "lead size · 3× · lead size sides · missing 3 · stamped 1"
    )
    assert format_scan_contentful_mid_stamps_vs_stamped_lead_size(4, 3) == (
        "lead size · 3× · lead size sides · stamped 3 · missing 1"
    )


def test_format_scan_contentful_mid_stamps_vs_stamped_lean_refuses_bool() -> None:
    """Sides/lead/size ≠ severity agreement. Bool / mid-mid must not invent lean."""
    assert format_scan_contentful_mid_stamps_vs_stamped_lean(True, 0) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_lean(1, True) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_lean(False, False) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_lean(0, 0) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_lean(1, 1) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_lean(2, 2) == ""
    # Mid both (33.3% missing · 66.7% stamped) stay silent — neither lean spoke.
    assert format_scan_contentful_mid_stamps_vs_stamped_lean(3, 2) == ""
    # hot · 100% + thin · 0% → align hot|thin (sole missing still has bands).
    assert format_scan_contentful_mid_stamps_vs_stamped_lean(1, 0) == (
        "missing vs stamped align · hot|thin"
    )
    assert format_scan_contentful_mid_stamps_vs_stamped_lean(2, 0) == (
        "missing vs stamped align · hot|thin"
    )
    # hot · 50% + mid stamped 50% → clash (exactly one lean).
    assert format_scan_contentful_mid_stamps_vs_stamped_lean(2, 1) == (
        "missing vs stamped clash · missing hot · stamped ok"
    )
    # hot · 66.7% + thin · 33.3% → align.
    assert format_scan_contentful_mid_stamps_vs_stamped_lean(3, 1) == (
        "missing vs stamped align · hot|thin"
    )
    # quiet · 25% + strong · 75% → align.
    assert format_scan_contentful_mid_stamps_vs_stamped_lean(4, 3) == (
        "missing vs stamped align · quiet|strong"
    )
    # hot · 75% + thin · 25% → align.
    assert format_scan_contentful_mid_stamps_vs_stamped_lean(4, 1) == (
        "missing vs stamped align · hot|thin"
    )


def test_format_scan_contentful_mid_stamps_vs_stamped_delta_refuses_bool() -> None:
    """Lean labels ≠ share spread. Bool / no-lean must not invent Δ."""
    assert format_scan_contentful_mid_stamps_vs_stamped_delta(True, 0) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_delta(1, True) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_delta(False, False) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_delta(0, 0) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_delta(1, 1) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_delta(2, 2) == ""
    # Mid both lean silent → no Δ unlock.
    assert format_scan_contentful_mid_stamps_vs_stamped_delta(3, 2) == ""
    # 100% − 0% = +100pp → wide.
    assert format_scan_contentful_mid_stamps_vs_stamped_delta(1, 0) == (
        "Δ wide · +100pp · lean vs Δ align · wide"
    )
    assert format_scan_contentful_mid_stamps_vs_stamped_delta(2, 0) == (
        "Δ wide · +100pp · lean vs Δ align · wide"
    )
    # 50% − 50% = 0pp → thin.
    assert format_scan_contentful_mid_stamps_vs_stamped_delta(2, 1) == (
        "Δ thin · 0pp · lean vs Δ align · thin"
    )
    # 66.7% − 33.3% = +33.4pp → wide.
    assert format_scan_contentful_mid_stamps_vs_stamped_delta(3, 1) == (
        "Δ wide · +33.4pp · lean vs Δ align · wide"
    )
    # 25% − 75% = −50pp → wide.
    assert format_scan_contentful_mid_stamps_vs_stamped_delta(4, 3) == (
        "Δ wide · -50pp · lean vs Δ align · wide"
    )
    # 75% − 25% = +50pp → wide.
    assert format_scan_contentful_mid_stamps_vs_stamped_delta(4, 1) == (
        "Δ wide · +50pp · lean vs Δ align · wide"
    )


def test_format_scan_contentful_mid_stamps_vs_stamped_delta_lead_refuses_bool() -> None:
    """Signed ±pp ≠ ownership. Bool / 0pp / no-align must not invent Δ lead."""
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead(True, 0) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead(1, True) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead(False, False) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead(0, 0) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead(1, 1) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead(2, 2) == ""
    # Mid both lean silent → no Δ → no lead.
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead(3, 2) == ""
    # 50% − 50% = 0pp thin align → silent (no ownership of a flat spread).
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead(2, 1) == ""
    # 100% − 0% = +100pp → missing owns.
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead(1, 0) == (
        "Δ lead · missing"
    )
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead(2, 0) == (
        "Δ lead · missing"
    )
    # 66.7% − 33.3% = +33.4pp → missing.
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead(3, 1) == (
        "Δ lead · missing"
    )
    # 25% − 75% = −50pp → stamped.
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead(4, 3) == (
        "Δ lead · stamped"
    )
    # 75% − 25% = +50pp → missing.
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead(4, 1) == (
        "Δ lead · missing"
    )


def test_format_scan_contentful_mid_stamps_vs_stamped_delta_lead_size_refuses_bool() -> None:
    """Lead name ≠ magnitude. Bool / 0% quieter / no-lead must not invent size."""
    assert (
        format_scan_contentful_mid_stamps_vs_stamped_delta_lead_size(True, 0)
        == ""
    )
    assert (
        format_scan_contentful_mid_stamps_vs_stamped_delta_lead_size(1, True)
        == ""
    )
    assert (
        format_scan_contentful_mid_stamps_vs_stamped_delta_lead_size(
            False, False
        )
        == ""
    )
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead_size(0, 0) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead_size(1, 1) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead_size(2, 2) == ""
    # Mid both lean silent → no Δ lead → no size.
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead_size(3, 2) == ""
    # 0pp thin align → no lead → no size.
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead_size(2, 1) == ""
    # Sole-side 100%/0% → quieter 0% silent.
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead_size(1, 0) == ""
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead_size(2, 0) == ""
    # 66.7% ÷ 33.3% ≈ 2× · missing louder.
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead_size(3, 1) == (
        "Δ lead size · 2× · Δ lead size sides · missing 66.7% · stamped 33.3%"
    )
    # 75% ÷ 25% = 3× · stamped louder.
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead_size(4, 3) == (
        "Δ lead size · 3× · Δ lead size sides · stamped 75% · missing 25%"
    )
    # 75% ÷ 25% = 3× · missing louder.
    assert format_scan_contentful_mid_stamps_vs_stamped_delta_lead_size(4, 1) == (
        "Δ lead size · 3× · Δ lead size sides · missing 75% · stamped 25%"
    )


def test_format_scan_contentful_mid_clocks_refuses_bool() -> None:
    """A between count is not the middle clock. Bool must not become mid 00:00:01Z."""
    epoch = int(datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc).timestamp())
    later = epoch + 3 * 3600
    assert format_scan_contentful_mid_clocks(True) == ""
    assert format_scan_contentful_mid_clocks(None) == ""
    assert format_scan_contentful_mid_clocks("10:00:00Z") == ""
    assert format_scan_contentful_mid_clocks([]) == ""
    assert format_scan_contentful_mid_clocks([True, False, None, -1, 0]) == ""
    assert format_scan_contentful_mid_clocks([epoch]) == "mid 10:00:00Z"
    assert format_scan_contentful_mid_clocks([later, epoch]) == (
        "mids 10:00:00Z…13:00:00Z"
    )
    assert format_scan_contentful_mid_clocks([True, epoch, None]) == (
        "mid 10:00:00Z"
    )


def test_format_scan_replay_skip_bit_refuses_bool() -> None:
    assert format_scan_replay_skip_bit(True, kept_contentful=True) == ""
    assert format_scan_replay_skip_bit(0, kept_contentful=True) == ""
    assert format_scan_replay_skip_bit(2, kept_contentful=True) == (
        "replay skip · 2 failed"
    )
    assert format_scan_replay_skip_bit(1, kept_contentful=False) == (
        "replay failed · 1"
    )
    assert format_scan_replay_skip_bit(
        1, kept_contentful=True, reason="empty"
    ) == "replay skip · 1 failed · empty"
    assert format_scan_replay_skip_bit(
        2, kept_contentful=False, reason="damaged"
    ) == "replay failed · 2 · damaged"
    assert format_scan_replay_skip_bit(
        2, kept_contentful=True, reason=True
    ) == "replay skip · 2 failed"
    assert format_scan_replay_reason(["empty", "empty", "damaged"]) == (
        "empty 2 · damaged 1"
    )
    assert format_scan_replay_reason(["blank"]) == "blank"
    assert format_scan_replay_reason([True]) == ""
    assert format_scan_replay_reason(["empty", "nope"]) == ""


def test_find_day_scan_archive_keeps_contentful_over_later_empty(
    tmp_path: Path,
) -> None:
    """xang1234 #913: a later empty twin must not replace the canonical report."""
    day = "2026-09-20"
    ymd = "20260920"
    arch = tmp_path / "archive"
    arch.mkdir()
    early_txt = arch / f"opportunities_{ymd}_120000.txt"
    early_txt.write_text("TOP NAMES\nAAPL\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_120000.json").write_text(
        _content_json(), encoding="utf-8"
    )
    late_txt = arch / f"opportunities_{ymd}_180000.txt"
    late_txt.write_text("PRE-MARKET\nempty\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_180000.json").write_text("{}", encoding="utf-8")

    assert find_day_scan_archive(tmp_path, day) == early_txt
    coalesced = scan_log_replay_coalesce(tmp_path, day)
    assert coalesced["kept_contentful"] is True
    assert coalesced["failed_n"] == 1
    assert coalesced["reason"] == "empty"
    assert coalesced["bit"] == "replay skip · 1 failed · empty"
    assert coalesced["warn"] is True


def test_later_contentful_stays_the_open_report(tmp_path: Path) -> None:
    """xang1234 #916: a second good publish must not freeze on the first."""
    day = "2026-09-25"
    ymd = "20260925"
    arch = tmp_path / "archive"
    arch.mkdir()
    (arch / f"opportunities_{ymd}_100000.txt").write_text(
        "EARLY CANON\n", encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_100000.json").write_text(
        _content_json(), encoding="utf-8"
    )
    late = arch / f"opportunities_{ymd}_180000.txt"
    late.write_text("LATER CANON\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_180000.json").write_text(
        json.dumps({"recommendations": [{"symbol": "MSFT"}]}),
        encoding="utf-8",
    )
    (arch / f"opportunities_{ymd}_140000.txt").write_text(
        "QUIET MID\n", encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_140000.json").write_text("{}", encoding="utf-8")

    coalesced = scan_log_replay_coalesce(tmp_path, day)
    assert coalesced["path"] == late
    assert coalesced["contentful_n"] == 2
    assert coalesced["newest_bit"] == _TWO_CLOCKS
    assert coalesced["bit"] == "replay skip · 1 failed · empty"
    assert coalesced["warn"] is True
    assert "since first" not in coalesced["newest_bit"]


def test_three_contentful_names_first_and_span(tmp_path: Path) -> None:
    """xang1234 #916: last-step +6h is not the span from the day's first."""
    day = "2026-09-27"
    ymd = "20260927"
    arch = tmp_path / "archive"
    arch.mkdir()
    for stamp, symbol in (
        ("080000", "AAPL"),
        ("120000", "MSFT"),
        ("180000", "NVDA"),
    ):
        (arch / f"opportunities_{ymd}_{stamp}.txt").write_text(
            f"{symbol}\n", encoding="utf-8"
        )
        (arch / f"opportunities_{ymd}_{stamp}.json").write_text(
            json.dumps({"recommendations": [{"symbol": symbol}]}),
            encoding="utf-8",
        )
    coalesced = scan_log_replay_coalesce(tmp_path, day)
    assert coalesced["path"] == arch / f"opportunities_{ymd}_180000.txt"
    assert coalesced["contentful_n"] == 3
    assert coalesced["newest_bit"] == _THREE_CLOCKS
    paths = sorted(arch.glob(f"opportunities_{ymd}_*.txt"))
    assert contentful_publish_span_sec(paths) == 10 * 3600
    assert contentful_publish_span_sec(paths[:2]) is None
    assert "between" not in coalesced["newest_bit"]


def test_four_contentful_names_middles_between_first_and_prior(
    tmp_path: Path,
) -> None:
    """xang1234 #916: newest of 4 plus three clocks hides the unnamed middle."""
    day = "2026-09-29"
    ymd = "20260929"
    arch = tmp_path / "archive"
    arch.mkdir()
    for stamp, symbol in (
        ("080000", "AAPL"),
        ("100000", "MSFT"),
        ("140000", "NVDA"),
        ("180000", "AMZN"),
    ):
        (arch / f"opportunities_{ymd}_{stamp}.txt").write_text(
            f"{symbol}\n", encoding="utf-8"
        )
        (arch / f"opportunities_{ymd}_{stamp}.json").write_text(
            json.dumps({"recommendations": [{"symbol": symbol}]}),
            encoding="utf-8",
        )
    coalesced = scan_log_replay_coalesce(tmp_path, day)
    assert coalesced["contentful_n"] == 4
    assert coalesced["newest_bit"] == (
        "newest of 4 contentful · first 08:00:00Z · since first +10h"
        " · 1 between first and prior · mid 10:00:00Z"
        " · prior 14:00:00Z · open 18:00:00Z · +4h"
    )
    assert coalesced["mid_stamps_bit"] == ""
    assert coalesced["mid_stamps_warn"] is False


def test_five_contentful_names_mid_band(tmp_path: Path) -> None:
    """xang1234 #916: two middles speak earliest…latest, not every clock."""
    day = "2026-10-01"
    ymd = "20261001"
    arch = tmp_path / "archive"
    arch.mkdir()
    for stamp, symbol in (
        ("080000", "AAPL"),
        ("090000", "MSFT"),
        ("130000", "NVDA"),
        ("140000", "AMZN"),
        ("180000", "GOOG"),
    ):
        (arch / f"opportunities_{ymd}_{stamp}.txt").write_text(
            f"{symbol}\n", encoding="utf-8"
        )
        (arch / f"opportunities_{ymd}_{stamp}.json").write_text(
            json.dumps({"recommendations": [{"symbol": symbol}]}),
            encoding="utf-8",
        )
    coalesced = scan_log_replay_coalesce(tmp_path, day)
    assert coalesced["contentful_n"] == 5
    assert coalesced["newest_bit"] == (
        "newest of 5 contentful · first 08:00:00Z · since first +10h"
        " · 2 between first and prior · mids 09:00:00Z…13:00:00Z"
        " · prior 14:00:00Z · open 18:00:00Z · +4h"
    )


def test_missing_prior_clock_does_not_invent_between(tmp_path: Path) -> None:
    """Do not say between first and prior when the prior stamp was not shown."""
    day = "2026-09-30"
    ymd = "20260930"
    arch = tmp_path / "archive"
    arch.mkdir()
    for stamp, symbol in (
        ("080000", "AAPL"),
        ("100000", "MSFT"),
        ("180000", "AMZN"),
    ):
        (arch / f"opportunities_{ymd}_{stamp}.txt").write_text(
            f"{symbol}\n", encoding="utf-8"
        )
        (arch / f"opportunities_{ymd}_{stamp}.json").write_text(
            json.dumps({"recommendations": [{"symbol": symbol}]}),
            encoding="utf-8",
        )
    # Sorts between 100000 and 180000, so it is prior, and the stamp is not 6 digits.
    (arch / f"opportunities_{ymd}_12.txt").write_text("MID\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_12.json").write_text(
        _content_json(), encoding="utf-8"
    )
    coalesced = scan_log_replay_coalesce(tmp_path, day)
    assert coalesced["contentful_n"] == 4
    assert "between" not in coalesced["newest_bit"]
    assert "prior stamp missing" in coalesced["newest_bit"]
    assert " · 33%" not in coalesced["newest_bit"]
    assert "vs 2 stamped · 67%" not in coalesced["newest_bit"]
    assert coalesced["end_stamps_bit"].startswith("33.3%")
    assert "vs 2 stamped · 66.7%" in coalesced["end_stamps_bit"]
    assert coalesced["end_stamps_warn"] is True
    assert coalesced["end_stamps_meta"] == "thin"
    assert "prior 1" not in coalesced["newest_bit"]
    assert "mid " not in coalesced["newest_bit"]
    assert "first 08:00:00Z" in coalesced["newest_bit"]
    assert "open 18:00:00Z" in coalesced["newest_bit"]
    assert coalesced["newest_warn"] is True
    assert coalesced["newest_meta"] == "missing"


def test_unreadable_mid_stamp_keeps_between_without_mid_clock(
    tmp_path: Path,
) -> None:
    """Between count can speak while a middle without a 6-digit stamp stays clockless."""
    day = "2026-10-02"
    ymd = "20261002"
    arch = tmp_path / "archive"
    arch.mkdir()
    for stamp, symbol in (
        ("080000", "AAPL"),
        ("140000", "NVDA"),
        ("180000", "AMZN"),
    ):
        (arch / f"opportunities_{ymd}_{stamp}.txt").write_text(
            f"{symbol}\n", encoding="utf-8"
        )
        (arch / f"opportunities_{ymd}_{stamp}.json").write_text(
            json.dumps({"recommendations": [{"symbol": symbol}]}),
            encoding="utf-8",
        )
    # Sorts between 080000 and 140000; stamp is not 6 digits → no mid clock.
    (arch / f"opportunities_{ymd}_10.txt").write_text("MID\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_10.json").write_text(
        _content_json(), encoding="utf-8"
    )
    coalesced = scan_log_replay_coalesce(tmp_path, day)
    assert coalesced["contentful_n"] == 4
    assert "1 between first and prior" in coalesced["newest_bit"]
    # Mid-stamp honesty is a separate fold — clocks stay clean.
    assert "mid stamp" not in coalesced["newest_bit"]
    assert "hot ·" not in coalesced["newest_bit"]
    assert coalesced["mid_stamps_bit"] == (
        "mid stamp missing · hot · 100%"
        " · vs 0 stamped · thin · 0%"
        " · missing vs stamped align · hot|thin"
        " · Δ wide · +100pp · lean vs Δ align · wide"
        " · Δ lead · missing"
    )
    assert coalesced["mid_stamps_warn"] is True
    assert coalesced["mid_stamps_meta"] == "hot"
    # Sole-side: vs stamped spoke, but count lead stays silent; ±pp still owns.
    assert "lead missing ·" not in coalesced["mid_stamps_bit"]
    assert "lead stamped ·" not in coalesced["mid_stamps_bit"]
    # Sole-side 100%/0% → quieter% silent; no Δ lead size.
    assert "Δ lead size" not in coalesced["mid_stamps_bit"]
    assert "tied" not in coalesced["mid_stamps_bit"]
    assert "mid " not in coalesced["newest_bit"]
    assert "mids " not in coalesced["newest_bit"]


def test_partial_mid_stamps_speak_thin(tmp_path: Path) -> None:
    """xang1234 #916: 2 between + one readable mid must not hide the unstamped middle."""
    day = "2026-10-03"
    ymd = "20261003"
    arch = tmp_path / "archive"
    arch.mkdir()
    for stamp, symbol in (
        ("080000", "AAPL"),
        ("090000", "MSFT"),
        ("140000", "NVDA"),
        ("180000", "AMZN"),
    ):
        (arch / f"opportunities_{ymd}_{stamp}.txt").write_text(
            f"{symbol}\n", encoding="utf-8"
        )
        (arch / f"opportunities_{ymd}_{stamp}.json").write_text(
            json.dumps({"recommendations": [{"symbol": symbol}]}),
            encoding="utf-8",
        )
    # Second middle: sorts between 090000 and 140000; no 6-digit stamp.
    (arch / f"opportunities_{ymd}_10.txt").write_text("MID\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_10.json").write_text(
        _content_json(), encoding="utf-8"
    )
    coalesced = scan_log_replay_coalesce(tmp_path, day)
    assert coalesced["contentful_n"] == 5
    assert coalesced["newest_bit"] == (
        "newest of 5 contentful · first 08:00:00Z · since first +10h"
        " · 2 between first and prior · mid 09:00:00Z"
        " · prior 14:00:00Z · open 18:00:00Z · +4h"
    )
    assert coalesced["mid_stamps_bit"] == (
        "mid stamps thin · 1 of 2 · hot · 50%"
        " · vs 1 stamped · 50% · missing/stamped tied"
        " · missing vs stamped clash · missing hot · stamped ok"
        " · Δ thin · 0pp · lean vs Δ align · thin"
    )
    assert coalesced["mid_stamps_warn"] is True
    assert coalesced["mid_stamps_meta"] == "hot"
    # Tied ownership stays silent on magnitude.
    assert "lead size" not in coalesced["mid_stamps_bit"]


def test_uneven_mid_stamps_speak_lead_size(tmp_path: Path) -> None:
    """xang1234 #916: lead missing|stamped alone must not hide louder÷quieter."""
    day = "2026-10-04"
    ymd = "20261004"
    arch = tmp_path / "archive"
    arch.mkdir()
    for stamp, symbol in (
        ("080000", "AAPL"),
        ("090000", "MSFT"),
        ("140000", "NVDA"),
        ("180000", "AMZN"),
    ):
        (arch / f"opportunities_{ymd}_{stamp}.txt").write_text(
            f"{symbol}\n", encoding="utf-8"
        )
        (arch / f"opportunities_{ymd}_{stamp}.json").write_text(
            json.dumps({"recommendations": [{"symbol": symbol}]}),
            encoding="utf-8",
        )
    # Two unstamped middles between 090000 and 140000 → 3 between, 1 stamped.
    for tag in ("10", "11"):
        (arch / f"opportunities_{ymd}_{tag}.txt").write_text(
            f"MID{tag}\n", encoding="utf-8"
        )
        (arch / f"opportunities_{ymd}_{tag}.json").write_text(
            _content_json(), encoding="utf-8"
        )
    coalesced = scan_log_replay_coalesce(tmp_path, day)
    assert coalesced["contentful_n"] == 6
    assert coalesced["newest_bit"] == (
        "newest of 6 contentful · first 08:00:00Z · since first +10h"
        " · 3 between first and prior · mid 09:00:00Z"
        " · prior 14:00:00Z · open 18:00:00Z · +4h"
    )
    assert coalesced["mid_stamps_bit"] == (
        "mid stamps thin · 1 of 3 · hot · 66.7%"
        " · vs 1 stamped · thin · 33.3% · lead missing · 66.7%"
        " · lead size · 2× · lead size sides · missing 2 · stamped 1"
        " · missing vs stamped align · hot|thin"
        " · Δ wide · +33.4pp · lean vs Δ align · wide"
        " · Δ lead · missing"
        " · Δ lead size · 2× · Δ lead size sides · missing 66.7% · stamped 33.3%"
    )
    assert coalesced["mid_stamps_warn"] is True
    assert coalesced["mid_stamps_meta"] == "hot"


def test_breadth_folds_mid_stamps_honesty(
    tmp_path: Path, monkeypatch
) -> None:
    """Mid-stamp thin/share must fold beside clocks, not bury newest_bit."""
    day = "2026-10-04"
    ymd = "20261004"
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.001,
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    arch = tmp_path / "archive"
    arch.mkdir()
    for stamp, symbol in (
        ("080000", "AAPL"),
        ("090000", "MSFT"),
        ("140000", "NVDA"),
        ("180000", "AMZN"),
    ):
        (arch / f"opportunities_{ymd}_{stamp}.txt").write_text(
            f"{symbol}\n", encoding="utf-8"
        )
        (arch / f"opportunities_{ymd}_{stamp}.json").write_text(
            json.dumps({"recommendations": [{"symbol": symbol}]}),
            encoding="utf-8",
        )
    for tag in ("10", "11"):
        (arch / f"opportunities_{ymd}_{tag}.txt").write_text(
            f"MID{tag}\n", encoding="utf-8"
        )
        (arch / f"opportunities_{ymd}_{tag}.json").write_text(
            _content_json(), encoding="utf-8"
        )
    (tmp_path / "scan_breadth_daily.json").write_text(
        json.dumps(
            [
                {
                    "day": day,
                    "crypto_up": 1,
                    "crypto_down": 0,
                    "crypto_avg_chg": 1.0,
                    "crypto_big_movers": 0,
                    "stock_within_5pct_high": 0,
                }
            ]
        ),
        encoding="utf-8",
    )

    import openbb_backend.main as backend

    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from starlette.testclient import TestClient

    page = TestClient(backend.app).get("/desk/breadth")
    assert page.status_code == 200
    assert 'id="newest-honesty"' in page.text
    assert 'id="mid-stamps-honesty"' in page.text
    assert "Mid stamps" in page.text
    assert "mid stamps thin · 1 of 3" in page.text
    # Clocks stay on newest; thin cascade is the mid fold.
    assert "Δ lead · missing" in page.text
    clocks = (
        "newest of 6 contentful · first 08:00:00Z · since first +10h"
        " · 3 between first and prior · mid 09:00:00Z"
        " · prior 14:00:00Z · open 18:00:00Z · +4h"
    )
    assert clocks in page.text
    assert f"{clocks} · mid stamps thin" not in page.text


def test_unreadable_first_stamp_does_not_invent_span(tmp_path: Path) -> None:
    """A missing first clock must not add since first beside the last step."""
    day = "2026-09-28"
    ymd = "20260928"
    arch = tmp_path / "archive"
    arch.mkdir()
    (arch / f"opportunities_{ymd}_.txt").write_text("EARLIEST\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_.json").write_text(
        _content_json(), encoding="utf-8"
    )
    for stamp in ("120000", "180000"):
        (arch / f"opportunities_{ymd}_{stamp}.txt").write_text(
            "CANON\n", encoding="utf-8"
        )
        (arch / f"opportunities_{ymd}_{stamp}.json").write_text(
            _content_json(), encoding="utf-8"
        )
    coalesced = scan_log_replay_coalesce(tmp_path, day)
    assert coalesced["contentful_n"] == 3
    assert coalesced["newest_bit"] == (
        "newest of 3 contentful · first stamp missing"
        " · prior 12:00:00Z · open 18:00:00Z · +6h"
    )
    assert coalesced["newest_warn"] is True
    assert coalesced["newest_meta"] == "missing"
    assert coalesced["end_stamps_bit"] == (
        "33.3% · vs 2 stamped · 66.7%"
    )
    assert coalesced["end_stamps_warn"] is True
    assert coalesced["end_stamps_meta"] == "thin"
    assert "first 0" not in coalesced["newest_bit"]
    assert "since first" not in coalesced["newest_bit"]


def test_later_unkeyed_txt_does_not_replace_contentful(tmp_path: Path) -> None:
    day = "2026-09-22"
    ymd = "20260922"
    arch = tmp_path / "archive"
    arch.mkdir()
    early = arch / f"opportunities_{ymd}_120000.txt"
    early.write_text("CANON\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_120000.json").write_text(
        _content_json(), encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_180000.txt").write_text(
        "NO JSON TWIN\n", encoding="utf-8"
    )
    assert find_day_scan_archive(tmp_path, day) == early
    assert scan_log_replay_coalesce(tmp_path, day)["bit"] == (
        "replay skip · 1 failed · unkeyed"
    )


def test_replay_bit_names_mixed_failure_classes(tmp_path: Path) -> None:
    """xang1234 #915: a lump count hides which error code owns the replays."""
    day = "2026-09-23"
    ymd = "20260923"
    arch = tmp_path / "archive"
    arch.mkdir()
    (arch / f"opportunities_{ymd}_100000.txt").write_text("CANON\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_100000.json").write_text(
        _content_json(), encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_120000.txt").write_text("QUIET\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_120000.json").write_text("{}", encoding="utf-8")
    (arch / f"opportunities_{ymd}_140000.txt").write_text("BROKEN\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_140000.json").write_text("not-json", encoding="utf-8")
    (arch / f"opportunities_{ymd}_160000.txt").write_text("   \n", encoding="utf-8")

    coalesced = scan_log_replay_coalesce(tmp_path, day)
    assert coalesced["path"] == arch / f"opportunities_{ymd}_100000.txt"
    assert coalesced["failed_n"] == 3
    assert coalesced["reason"] == "empty 1 · damaged 1 · blank 1"
    assert coalesced["bit"] == (
        "replay skip · 3 failed · empty 1 · damaged 1 · blank 1"
    )


def test_replay_failed_counts_the_shown_file(tmp_path: Path) -> None:
    """When nothing contentful was kept, the open report is still a failure."""
    day = "2026-09-24"
    ymd = "20260924"
    arch = tmp_path / "archive"
    arch.mkdir()
    shown = arch / f"opportunities_{ymd}_180000.txt"
    shown.write_text("BROKEN\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_180000.json").write_text(
        "not-json", encoding="utf-8"
    )
    coalesced = scan_log_replay_coalesce(tmp_path, day)
    assert coalesced["path"] == shown
    assert coalesced["kept_contentful"] is False
    assert coalesced["bit"] == "replay failed · 1 · damaged"


def test_find_day_scan_archive_txt_only_stays_newest(tmp_path: Path) -> None:
    """Legacy days with no JSON twin still open the newest report."""
    day = "2026-09-21"
    ymd = "20260921"
    arch = tmp_path / "archive"
    arch.mkdir()
    (arch / f"opportunities_{ymd}_120000.txt").write_text("early\n", encoding="utf-8")
    late = arch / f"opportunities_{ymd}_180000.txt"
    late.write_text("late\n", encoding="utf-8")

    assert find_day_scan_archive(tmp_path, day) == late
    coalesced = scan_log_replay_coalesce(tmp_path, day)
    assert coalesced["bit"] == ""
    assert coalesced["warn"] is False


def test_annotate_scan_history_stamps_replay_skip(tmp_path: Path) -> None:
    """Recent days must name a kept-out replay before the log is opened."""
    from openbb_backend.desk import _annotate_scan_history

    day = "2026-09-20"
    ymd = day.replace("-", "")
    arch = tmp_path / "archive"
    arch.mkdir()
    (arch / f"opportunities_{ymd}_120000.txt").write_text("CANON\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_120000.json").write_text(
        _content_json(), encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_180000.txt").write_text("LATER\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_180000.json").write_text("{}", encoding="utf-8")

    rows = _annotate_scan_history(
        tmp_path, [{"day": day, "crypto_up": 1, "crypto_down": 0}]
    )
    assert rows[0]["has_scan_log"] is True
    assert rows[0]["archive_file"] == f"opportunities_{ymd}_120000.txt"
    assert rows[0]["replay_skip"] == "replay skip · 1 failed · empty"
    assert rows[0]["replay_warn"] is True
    assert rows[0]["contentful_newest"] == ""

    quiet = _annotate_scan_history(tmp_path, [{"day": "2026-01-01"}])
    assert quiet[0]["has_scan_log"] is False
    assert quiet[0]["replay_skip"] == ""
    assert quiet[0]["replay_warn"] is False
    assert quiet[0]["contentful_mid_stamps"] == ""
    assert quiet[0]["mid_stamps_warn"] is False


def test_annotate_scan_history_stamps_mid_stamps(tmp_path: Path) -> None:
    """Recent days must fold mid-stamp thin/share, not leave it scan-log-only."""
    from openbb_backend.desk import _annotate_scan_history

    day = "2026-10-02"
    ymd = day.replace("-", "")
    arch = tmp_path / "archive"
    arch.mkdir()
    for stamp, symbol in (
        ("080000", "AAPL"),
        ("140000", "NVDA"),
        ("180000", "AMZN"),
    ):
        (arch / f"opportunities_{ymd}_{stamp}.txt").write_text(
            f"{symbol}\n", encoding="utf-8"
        )
        (arch / f"opportunities_{ymd}_{stamp}.json").write_text(
            json.dumps({"recommendations": [{"symbol": symbol}]}),
            encoding="utf-8",
        )
    (arch / f"opportunities_{ymd}_10.txt").write_text("MID\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_10.json").write_text(
        _content_json(), encoding="utf-8"
    )

    rows = _annotate_scan_history(
        tmp_path, [{"day": day, "crypto_up": 1, "crypto_down": 0}]
    )
    assert rows[0]["has_scan_log"] is True
    assert "1 between first and prior" in rows[0]["contentful_newest"]
    assert "mid stamp" not in rows[0]["contentful_newest"]
    assert rows[0]["contentful_mid_stamps"].startswith("mid stamp missing")
    assert rows[0]["mid_stamps_warn"] is True
    assert rows[0]["mid_stamps_meta"] == "hot"


def test_charts_history_stamps_latest_replay_only(tmp_path: Path) -> None:
    """Charts history has no desk annotation — stamp only the latest day."""
    from openbb_backend.charts import _scan_breadth_history_rows
    from openbb_backend.desk import build_breadth_glance

    day = "2026-09-20"
    ymd = day.replace("-", "")
    arch = tmp_path / "archive"
    arch.mkdir()
    (arch / f"opportunities_{ymd}_120000.txt").write_text("CANON\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_120000.json").write_text(
        _content_json(), encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_180000.txt").write_text("LATER\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_180000.json").write_text("{}", encoding="utf-8")
    older = {
        "day": "2026-09-19",
        "crypto_n": 2,
        "crypto_up": 1,
        "crypto_down": 1,
    }
    latest = {
        "day": day,
        "crypto_n": 4,
        "crypto_up": 3,
        "crypto_down": 1,
    }
    (tmp_path / "scan_breadth_daily.json").write_text(
        json.dumps([older, latest]), encoding="utf-8"
    )
    rows = _scan_breadth_history_rows(tmp_path)
    assert "replay_skip" not in rows[0]
    assert "contentful_newest" not in rows[0]
    assert rows[-1]["replay_skip"] == "replay skip · 1 failed · empty"
    assert rows[-1]["replay_warn"] is True
    assert rows[-1]["contentful_newest"] == ""
    glance = build_breadth_glance(rows[-1], history=rows)
    assert glance["replay_line"] == "replay skip · 1 failed · empty"
    assert glance["newest_ready"] is False
    assert "replay skip" not in glance["line"]


def test_charts_history_stamps_latest_newest_contentful(tmp_path: Path) -> None:
    """Charts stamps only the latest day when several good scans exist."""
    from openbb_backend.charts import _scan_breadth_history_rows
    from openbb_backend.desk import build_breadth_glance

    day = "2026-09-25"
    ymd = day.replace("-", "")
    arch = tmp_path / "archive"
    arch.mkdir()
    (arch / f"opportunities_{ymd}_100000.txt").write_text("EARLY\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_100000.json").write_text(
        _content_json(), encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_180000.txt").write_text("LATER\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_180000.json").write_text(
        _content_json(), encoding="utf-8"
    )
    older = {"day": "2026-09-24", "crypto_n": 2, "crypto_up": 1, "crypto_down": 1}
    latest = {"day": day, "crypto_n": 4, "crypto_up": 3, "crypto_down": 1}
    (tmp_path / "scan_breadth_daily.json").write_text(
        json.dumps([older, latest]), encoding="utf-8"
    )
    rows = _scan_breadth_history_rows(tmp_path)
    assert "contentful_newest" not in rows[0]
    assert rows[-1]["contentful_newest"] == _TWO_CLOCKS
    glance = build_breadth_glance(rows[-1], history=rows)
    assert glance["newest_line"] == _TWO_CLOCKS
    assert glance["newest_meta"] == "quiet"
    assert "newest of" not in glance["line"]


def test_breadth_recent_day_shows_replay_skip(tmp_path: Path, monkeypatch) -> None:
    day = "2026-09-20"
    ymd = day.replace("-", "")
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.001,
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    arch = tmp_path / "archive"
    arch.mkdir()
    (arch / f"opportunities_{ymd}_120000.txt").write_text(
        "CANONICAL AAPL\n", encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_120000.json").write_text(
        _content_json(), encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_180000.txt").write_text(
        "FAILED LATER\n", encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_180000.json").write_text(
        "not-json", encoding="utf-8"
    )
    (tmp_path / "scan_breadth_daily.json").write_text(
        json.dumps(
            [
                {
                    "day": day,
                    "crypto_up": 1,
                    "crypto_down": 0,
                    "crypto_avg_chg": 1.0,
                    "crypto_big_movers": 0,
                    "stock_within_5pct_high": 0,
                }
            ]
        ),
        encoding="utf-8",
    )

    import openbb_backend.main as backend

    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from starlette.testclient import TestClient

    page = TestClient(backend.app).get("/desk/breadth")
    assert page.status_code == 200
    assert f'id="breadth-replay-{day}"' in page.text
    assert 'id="replay-honesty"' in page.text
    assert "Replay skip" in page.text
    assert "replay skip · 1 failed · damaged" in page.text
    assert "contentful log kept over a failed same-day publish" in page.text


def test_breadth_recent_day_shows_mid_stamps(tmp_path: Path, monkeypatch) -> None:
    """Recent days Log cell folds mid-stamp honesty the scan-log already names."""
    day = "2026-10-02"
    ymd = day.replace("-", "")
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.001,
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    arch = tmp_path / "archive"
    arch.mkdir()
    for stamp, symbol in (
        ("080000", "AAPL"),
        ("140000", "NVDA"),
        ("180000", "AMZN"),
    ):
        (arch / f"opportunities_{ymd}_{stamp}.txt").write_text(
            f"{symbol}\n", encoding="utf-8"
        )
        (arch / f"opportunities_{ymd}_{stamp}.json").write_text(
            json.dumps({"recommendations": [{"symbol": symbol}]}),
            encoding="utf-8",
        )
    (arch / f"opportunities_{ymd}_10.txt").write_text("MID\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_10.json").write_text(
        _content_json(), encoding="utf-8"
    )
    (tmp_path / "scan_breadth_daily.json").write_text(
        json.dumps(
            [
                {
                    "day": day,
                    "crypto_up": 1,
                    "crypto_down": 0,
                    "crypto_avg_chg": 1.0,
                    "crypto_big_movers": 0,
                    "stock_within_5pct_high": 0,
                }
            ]
        ),
        encoding="utf-8",
    )

    import openbb_backend.main as backend

    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from starlette.testclient import TestClient

    page = TestClient(backend.app).get("/desk/breadth")
    assert page.status_code == 200
    assert f'id="breadth-mid-stamps-{day}"' in page.text
    assert "Mid stamps" in page.text
    assert "mid stamp missing" in page.text
    # Visible clock strip stays clean — thin/share lives in the fold body.
    assert f'id="breadth-newest-{day}"' in page.text
    newest_idx = page.text.find(f'id="breadth-newest-{day}"')
    fold_idx = page.text.find(f'id="breadth-mid-stamps-{day}"')
    assert newest_idx != -1 and fold_idx != -1 and newest_idx < fold_idx
    gt = page.text.find(">", newest_idx)
    assert gt != -1 and gt < fold_idx
    visible = page.text[gt + 1 : fold_idx]
    assert "mid stamp missing" not in visible
    assert " · hot ·" not in visible


def test_scan_log_page_shows_replay_skip(tmp_path: Path, monkeypatch) -> None:
    day = "2026-09-20"
    ymd = day.replace("-", "")
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.001,
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    arch = tmp_path / "archive"
    arch.mkdir()
    (arch / f"opportunities_{ymd}_120000.txt").write_text(
        "CANONICAL AAPL\n", encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_120000.json").write_text(
        _content_json(), encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_180000.txt").write_text(
        "FAILED LATER\n", encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_180000.json").write_text(
        "not-json", encoding="utf-8"
    )

    import openbb_backend.main as backend

    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    page = client.get(f"/desk/scan-log/{day}")
    assert page.status_code == 200
    assert "CANONICAL AAPL" in page.text
    assert "FAILED LATER" not in page.text
    assert "scan-log-replay-h" in page.text
    assert "replay skip · 1 failed · damaged" in page.text
    assert "opportunities_20260920_120000.txt" in page.text
    assert "scan-log-newest-h" not in page.text


def test_scan_log_page_names_newer_contentful(tmp_path: Path, monkeypatch) -> None:
    """The open file is the later good publish, and the header says so."""
    day = "2026-09-25"
    ymd = day.replace("-", "")
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.001,
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    arch = tmp_path / "archive"
    arch.mkdir()
    (arch / f"opportunities_{ymd}_100000.txt").write_text(
        "EARLY CANON ONLY\n", encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_100000.json").write_text(
        _content_json(), encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_180000.txt").write_text(
        "LATER CANON ONLY\n", encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_180000.json").write_text(
        json.dumps({"recommendations": [{"symbol": "MSFT"}]}),
        encoding="utf-8",
    )

    import openbb_backend.main as backend

    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from starlette.testclient import TestClient

    page = TestClient(backend.app).get(f"/desk/scan-log/{day}")
    assert page.status_code == 200
    assert "LATER CANON ONLY" in page.text
    assert "EARLY CANON ONLY" not in page.text
    assert "scan-log-newest-h" in page.text
    assert _TWO_CLOCKS in page.text
    assert f"opportunities_{ymd}_180000.txt" in page.text


def test_breadth_recent_day_names_newer_contentful(
    tmp_path: Path, monkeypatch
) -> None:
    day = "2026-09-25"
    ymd = day.replace("-", "")
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.001,
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    arch = tmp_path / "archive"
    arch.mkdir()
    (arch / f"opportunities_{ymd}_100000.txt").write_text(
        "EARLY CANON\n", encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_100000.json").write_text(
        _content_json(), encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_180000.txt").write_text(
        "LATER CANON\n", encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_180000.json").write_text(
        _content_json(), encoding="utf-8"
    )
    (tmp_path / "scan_breadth_daily.json").write_text(
        json.dumps(
            [
                {
                    "day": day,
                    "crypto_up": 1,
                    "crypto_down": 0,
                    "crypto_avg_chg": 1.0,
                    "crypto_big_movers": 0,
                    "stock_within_5pct_high": 0,
                }
            ]
        ),
        encoding="utf-8",
    )

    import openbb_backend.main as backend

    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from starlette.testclient import TestClient

    page = TestClient(backend.app).get("/desk/breadth")
    assert page.status_code == 200
    assert f'id="breadth-newest-{day}"' in page.text
    assert 'id="newest-honesty"' in page.text
    assert "Newest contentful" in page.text
    assert _TWO_CLOCKS in page.text


def test_contentful_lag_stays_quiet_when_stamp_unreadable(tmp_path: Path) -> None:
    """An unreadable filename stamp must not invent a gap — speak open missing."""
    day = "2026-09-26"
    ymd = "20260926"
    arch = tmp_path / "archive"
    arch.mkdir()
    (arch / f"opportunities_{ymd}_100000.txt").write_text("EARLY\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_100000.json").write_text(
        _content_json(), encoding="utf-8"
    )
    late = arch / f"opportunities_{ymd}_badstamp.txt"
    late.write_text("LATER\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_badstamp.json").write_text(
        _content_json(), encoding="utf-8"
    )
    coalesced = scan_log_replay_coalesce(tmp_path, day)
    assert coalesced["path"] == late
    assert coalesced["contentful_n"] == 2
    assert coalesced["newest_bit"] == (
        "newest of 2 contentful · prior 10:00:00Z · open stamp missing"
    )
    assert coalesced["newest_warn"] is True
    assert coalesced["newest_meta"] == "missing"
    assert coalesced["end_stamps_bit"] == (
        "hot · 50% · vs 1 stamped · 50%"
        " · missing vs stamped clash · missing hot · stamped ok"
        " · Δ thin · 0pp · lean vs Δ align · thin"
    )
    assert coalesced["end_stamps_warn"] is True
    assert coalesced["end_stamps_meta"] == "hot"
    assert "open 0" not in coalesced["newest_bit"]
    assert "+" not in coalesced["newest_bit"]
    # 0pp thin align → no ownership lead / size on the end sleeve.
    assert "Δ lead ·" not in coalesced["end_stamps_bit"]
    assert "Δ lead size" not in coalesced["end_stamps_bit"]


def test_end_stamp_delta_lead_size_speaks_ownership(tmp_path: Path) -> None:
    """Signed ±pp alone must not hide which first/prior/open sleeve owns Δ."""
    day = "2026-10-05"
    ymd = "20261005"
    arch = tmp_path / "archive"
    arch.mkdir()
    # Unstamped first + stamped prior + unstamped open → 3 expected / 1 stamped.
    # First epoch must differ from prior (both None collapses the first slot).
    (arch / f"opportunities_{ymd}_.txt").write_text("EARLIEST\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_.json").write_text(
        _content_json(), encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_120000.txt").write_text(
        "PRIOR\n", encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_120000.json").write_text(
        _content_json(), encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_badstamp.txt").write_text(
        "OPEN\n", encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_badstamp.json").write_text(
        _content_json(), encoding="utf-8"
    )
    coalesced = scan_log_replay_coalesce(tmp_path, day)
    assert coalesced["contentful_n"] == 3
    assert coalesced["newest_bit"] == (
        "newest of 3 contentful · first stamp missing"
        " · prior 12:00:00Z · open stamp missing"
    )
    assert coalesced["newest_warn"] is True
    assert coalesced["newest_meta"] == "missing"
    assert coalesced["end_stamps_bit"] == (
        "hot · 66.7%"
        " · vs 1 stamped · thin · 33.3%"
        " · missing vs stamped align · hot|thin"
        " · Δ wide · +33.4pp · lean vs Δ align · wide"
        " · Δ lead · missing"
        " · Δ lead size · 2× · Δ lead size sides · missing 66.7% · stamped 33.3%"
    )
    assert coalesced["end_stamps_warn"] is True
    assert coalesced["end_stamps_meta"] == "hot"


def test_scan_log_glance_folds_newer_contentful(
    tmp_path: Path, monkeypatch
) -> None:
    """Scan-log glance must name the later good publish, not only the header."""
    day = "2026-09-25"
    ymd = day.replace("-", "")
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.001,
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    arch = tmp_path / "archive"
    arch.mkdir()
    (arch / f"opportunities_{ymd}_100000.txt").write_text(
        "EARLY CANON\n", encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_100000.json").write_text(
        _content_json(), encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_180000.txt").write_text(
        "LATER CANON\n", encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_180000.json").write_text(
        _content_json(), encoding="utf-8"
    )
    (tmp_path / "scan_breadth_daily.json").write_text(
        json.dumps(
            [
                {
                    "day": day,
                    "crypto_up": 2,
                    "crypto_down": 1,
                    "crypto_n": 3,
                }
            ]
        ),
        encoding="utf-8",
    )

    import openbb_backend.main as backend

    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from starlette.testclient import TestClient

    page = TestClient(backend.app).get(f"/desk/scan-log/{day}")
    assert page.status_code == 200
    assert "scan-log-newest-h" in page.text
    assert 'class="newest-honesty"' in page.text
    assert "Newest contentful" in page.text
    assert _TWO_CLOCKS in page.text
    assert "not age-since-now" in page.text
    assert "LATER CANON" in page.text


def test_scan_log_page_folds_mid_stamps_and_replay(
    tmp_path: Path, monkeypatch
) -> None:
    """Scan-log header folds mid-stamp + replay honesty off the sysline."""
    day = "2026-10-02"
    ymd = "20261002"
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.001,
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    arch = tmp_path / "archive"
    arch.mkdir()
    for stamp, symbol in (
        ("080000", "AAPL"),
        ("140000", "NVDA"),
        ("180000", "AMZN"),
    ):
        (arch / f"opportunities_{ymd}_{stamp}.txt").write_text(
            f"{symbol}\n", encoding="utf-8"
        )
        (arch / f"opportunities_{ymd}_{stamp}.json").write_text(
            json.dumps({"recommendations": [{"symbol": symbol}]}),
            encoding="utf-8",
        )
    (arch / f"opportunities_{ymd}_10.txt").write_text("MID\n", encoding="utf-8")
    (arch / f"opportunities_{ymd}_10.json").write_text(
        _content_json(), encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_190000.txt").write_text(
        "FAILED LATER\n", encoding="utf-8"
    )
    (arch / f"opportunities_{ymd}_190000.json").write_text(
        "not-json", encoding="utf-8"
    )

    import openbb_backend.main as backend

    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from starlette.testclient import TestClient

    page = TestClient(backend.app).get(f"/desk/scan-log/{day}")
    assert page.status_code == 200
    assert 'id="scan-log-newest-h"' in page.text
    assert 'class="newest-honesty"' in page.text
    assert 'id="scan-log-mid-stamps-h"' in page.text
    assert "mid-stamps-honesty warn" in page.text
    assert "Mid stamps" in page.text
    assert "mid stamp missing" in page.text
    assert 'id="scan-log-replay-h"' in page.text
    assert "replay-honesty warn" in page.text
    assert "replay skip · 1 failed · damaged" in page.text
    # Sysline keeps nav + file only — honesty lives in folds.
    assert "← Back to Breadth" in page.text
    assert " · mid stamp missing" not in page.text
