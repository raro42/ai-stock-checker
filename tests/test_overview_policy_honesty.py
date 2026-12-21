"""Desk screens collapse long policy glances (MonsterDeveloper simplicity)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from openbb_backend.desk import (
    build_atr_display_glance,
    build_equity_hours_glance,
    build_scan_log_atr_display_glance,
    build_scan_log_equity_hours_glance,
    policy_honesty_fold_meta,
)

TEMPLATES = Path(__file__).resolve().parents[1] / "openbb_backend" / "templates"

POLICY_HONESTY_SCREENS = (
    "desk_overview.html",
    "desk_screener.html",
    "desk_ideas.html",
    "desk_book.html",
    "desk_breadth.html",
    "desk_ops.html",
    "desk_scan_log.html",
)

ABOVE_FOLD = (
    "entry_gates_glance(",
    "calm_streak_glance(",
    "promote_ab_glance(",
    "book_posture_glance(",
)

INSIDE_DETAILS = (
    "crypto_policy_glance(",
    "gate_params_glance(",
    "fee_burn_glance(",
    "postmortem_glance(",
)


def test_policy_honesty_details_on_desk_screens() -> None:
    for name in POLICY_HONESTY_SCREENS:
        text = (TEMPLATES / name).read_text(encoding="utf-8")
        assert 'class="policy-honesty' in text, name
        assert 'id="policy-honesty"' in text, name
        assert "policy_honesty_meta" in text, name
        open_idx = text.index('class="policy-honesty')
        close_idx = text.index("</details>", open_idx)
        body = text[open_idx:close_idx]
        above = text[:open_idx]
        for needle in ABOVE_FOLD:
            assert needle in above, f"{name}: {needle} should stay above fold"
            assert needle not in body, f"{name}: {needle} must not be inside details"
        if "{{ book_risk_glance(" in text:
            assert "{{ book_risk_glance(" in above, name
            assert "{{ book_risk_glance(" not in body, name
        for needle in INSIDE_DETAILS:
            assert needle in body, f"{name}: {needle} should be inside details"


def test_policy_honesty_css() -> None:
    css = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "desk.css"
    ).read_text(encoding="utf-8")
    assert ".policy-honesty" in css
    assert ".policy-honesty > summary" in css
    assert ".policy-honesty.warn" in css


def test_charts_js_policy_honesty_parity() -> None:
    """Charts (JS) must match HTML screens: collapse long policy wall."""
    js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'className = "policy-honesty"' in js
    assert "policy_honesty_meta" in js
    assert "policy_honesty_warn" in js
    assert 'id = "policy-honesty"' in js
    assert "function appendGlance" in js
    page = js[js.index("function renderChartsPage") :]
    # Above-fold: gates / calm / promote A/B / posture / risk before details.
    for name in (
        "renderEntryGatesGlance",
        "renderCalmStreakGlance",
        "renderPromoteAbGlance",
        "renderBookPostureGlance",
        "renderBookRiskGlance",
    ):
        assert name in page[: page.index("policy-honesty")], name
    details_idx = page.index("policy-honesty")
    after = page[details_idx:]
    for name in (
        "renderCryptoPolicyGlance",
        "renderGateParamsGlance",
        "renderFeeBurnGlance",
        "renderPostmortemGlance",
    ):
        assert name in after, name
    # Breadth stays after the disclosure (with the chart mounts).
    assert after.index("glanceMount = null") < after.index("renderBreadthGlance")


def test_promote_honesty_fold_in_macro_and_charts() -> None:
    """Close-stat bits sit under details. The short A/B line stays the decision."""
    macro = (TEMPLATES / "macros.html").read_text(encoding="utf-8")
    assert 'class="promote-honesty"' in macro
    assert "glance.summary_line or glance.line" in macro
    assert "glance.honesty_line" in macro
    css = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "desk.css"
    ).read_text(encoding="utf-8")
    assert ".promote-honesty" in css
    js = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "charts.js"
    ).read_text(encoding="utf-8")
    assert "glance.summary_line || glance.line" in js
    assert 'details.className = "promote-honesty"' in js
    assert "promote-kelly" in macro
    assert "promote-streaks" in macro
    assert "promote-edge" in macro
    assert "promote-exit-mix" in macro
    assert "promote-fees" in macro
    assert "promote-polarity" in macro
    assert "glance.kelly_line" in macro
    assert "glance.streak_line" in macro
    assert "glance.edge_line" in macro
    assert "glance.exit_mix_line" in macro
    assert "glance.fees_line" in macro
    assert "glance.polarity_line" in macro
    assert "glance.honesty_fold_meta" in macro
    assert "fold_meta.fees" in macro
    assert "drag · comfortable" not in macro
    assert "drag · comfortable" not in js
    assert "size vs sizer" not in macro
    assert "size vs sizer" not in js
    assert "count ≠ €" not in macro
    assert "count ≠ €" not in js
    assert "wins · losses" not in macro
    assert "wins · losses" not in js
    assert "glance.align_nest_line" in macro
    assert "glance.align_deep_line" in macro
    assert ".promote-kelly" in css
    assert ".promote-streaks" in css
    assert ".promote-edge" in css
    assert ".promote-exit-mix" in css
    assert ".promote-fees" in css
    assert ".promote-polarity" in css
    assert ".promote-align-nest" in css
    assert ".promote-align-deep" in css
    assert "promote-kelly" in js
    assert "promote-streaks" in js
    assert "promote-edge" in js
    assert "promote-exit-mix" in js
    assert "promote-fees" in js
    assert "promote-polarity" in js
    assert "promote-align-nest" in js
    assert "promote-align-deep" in js
    assert "honesty_fold_meta" in js
    assert "glance.honesty_warns" in macro
    assert "glance.honesty_warns" in js
    assert "|length }} hot" in macro
    assert "of {{ glance.honesty_fold_count }}" in macro
    assert "quiet · {{ glance.honesty_fold_count }} {% if glance.honesty_fold_count == 1 %}fold{% else %}folds{% endif %} · {{ glance.honesty_fold_named | join(' · ') }}" in macro
    assert "quiet · {{ glance.honesty_quiet_fold_count }} {% if glance.honesty_quiet_fold_count == 1 %}fold{% else %}folds{% endif %} · {{ glance.honesty_quiet_named | join(' · ') }}" in macro
    assert "glance.honesty_warn_named | join(' · ')" in macro
    assert "{% elif glance.honesty_fold_count %} · quiet · 0 folds{% endif %}" in macro
    assert "honesty_warn_count" in js
    assert "honesty_fold_count" in js
    assert "honesty_folds" in js
    assert "honesty_quiet_folds" in js
    assert "honesty_quiet_fold_count" in js
    assert '"quiet · " + folds.length + calmUnit + " · " + foldNamed.join(" · ")' in js
    assert '" · quiet · " + quietN + quietUnit + " · " + quietNamed.join(" · ")' in js
    assert "honesty_warn_named" in js
    assert "honesty_quiet_named" in js
    assert "honesty_fold_named" in js
    assert 'quietTail = " · quiet · 0 folds"' in js
    assert "hotN +" in js and '" hot"' in js
    assert "ofTotal" in js
    assert "warnNamed.join(\" · \")" in js
    assert "{% if warns %} open{% endif %}" in macro
    assert "details.open = warns.length > 0" in js
    # Hot child folds open with the parent (MonsterDeveloper + xang1234).
    assert "{% if 'fees' in warns %} open{% endif %}" in macro
    assert "{% if 'fee pressure' in warns %} open{% endif %}" in macro
    assert "{% if 'align nest' in warns %} open{% endif %}" in macro
    assert "{% if 'align deep' in warns %} open{% endif %}" in macro
    assert "fold.open = hot" in js
    assert ".promote-honesty.warn" in css


def test_scan_log_policy_honesty_follows_day_hours_and_atr() -> None:
    """A Friday archive chip must not keep today's live Hours quiet."""
    monday = datetime(2026, 12, 21, 9, 30, tzinfo=timezone.utc)
    live_hours = build_equity_hours_glance(now=monday)
    friday_hours = build_scan_log_equity_hours_glance(
        scan_time="2026-12-18T23:49:10Z"
    )
    live_atr = build_atr_display_glance(
        [
            {"symbol": "ETH-USD", "risk_note": "stop atr €100 (−5%) · tgt +20%"},
            {"symbol": "SPY", "risk_note": "risk n/a (stop ≥ entry)"},
        ]
    )
    friday_atr = build_scan_log_atr_display_glance(
        {
            "scan_time": "2026-12-18T23:49:10Z",
            "crypto_leaders": [
                {
                    "symbol": "BTC-USD",
                    "risk_note": "stop atr €200 (−6%) · tgt +20%",
                }
            ],
            "stock_breakouts": [],
            "recommendations": [],
            "listed_funds": [],
        },
        scan_time="2026-12-18T23:49:10Z",
        now=monday,
        live_glance=live_atr,
    )
    assert live_hours["tone"] != "warn"
    assert "half cash" in live_hours["line"]
    assert friday_hours["tone"] == "warn"
    assert "all cash" in friday_hours["line"]
    live_meta, _ = policy_honesty_fold_meta(
        {
            "equity_hours_glance": live_hours,
            "atr_display_glance": live_atr,
        }
    )
    day_meta, day_warn = policy_honesty_fold_meta(
        {
            "equity_hours_glance": friday_hours,
            "atr_display_glance": friday_atr,
        }
    )
    live_hot, _, live_quiet = live_meta.partition("quiet ·")
    day_hot, _, day_quiet = day_meta.partition("quiet ·")
    assert "Hours" not in live_hot
    assert "Hours" in live_quiet
    assert day_warn is True
    assert "Hours" in day_hot
    assert "Hours" not in day_quiet
    assert "1/1 with vol" in friday_atr["line"]
    assert "1/2 with vol" in live_atr["line"]


def test_scan_log_page_policy_honesty_follows_day_hours(
    tmp_path, monkeypatch
) -> None:
    """Live Policy honesty must not sit beside a Friday all-cash Hours strip."""
    from starlette.testclient import TestClient

    (tmp_path / "portfolio.json").write_text(
        '{"cash": 100000, "initial_cash": 100000, "holdings": {}, '
        '"total_fees_paid": 0}',
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    arch = tmp_path / "archive"
    arch.mkdir()
    (arch / "opportunities_20261218_234910.txt").write_text(
        "PAPER SCAN OPPORTUNITY LIST\n"
        "Generated: 2026-12-18T23:49:10Z\n"
        "Session: US closed · Xetra closed · crypto live\n"
        "SUMMARY:\n",
        encoding="utf-8",
    )
    (arch / "opportunities_20261218_234910.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-18T23:49:10Z",
                "crypto_leaders": [
                    {
                        "symbol": "BTC-USD",
                        "risk_note": "stop atr €200 (−6%) · tgt +20%",
                    }
                ],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        ),
        encoding="utf-8",
    )
    import openbb_backend.main as backend

    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    page = TestClient(backend.app).get("/desk/scan-log/2026-12-18")
    assert page.status_code == 200
    hours = page.text.split('id="scan-log-equity-hours-h"', 1)[1].split(
        "</section>", 1
    )[0]
    assert "all cash" in hours
    policy = page.text.split('id="policy-honesty"', 1)[1].split("</summary>", 1)[0]
    hot, _, quiet = policy.partition("quiet ·")
    assert "Hours" in hot
    assert "Hours" not in quiet
    assert "this day's strips" in page.text
    live = TestClient(backend.app).get("/desk")
    assert live.status_code == 200
