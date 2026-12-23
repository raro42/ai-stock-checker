"""Mark-note honesty: not-consulted live quotes ≠ unavailable."""

from __future__ import annotations

import json
from pathlib import Path

from openbb_backend.desk import (
    desk_live_marks_enabled,
    desk_mark_base_note,
    load_desk_snapshot,
)


def _seed(data: Path, *, aapl_price: object = 105) -> None:
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"AAPL": 10, "BTC-USD": 0.01},
                "avg_buy_price": {"AAPL": 100, "BTC-USD": 50000},
                "total_fees_paid": 12.5,
                "commission_rate": 0.001,
                "last_updated": "2026-07-25T00:00:00",
            }
        ),
        encoding="utf-8",
    )
    (data / "trades.jsonl").write_text("", encoding="utf-8")
    (data / "entry_times.json").write_text(
        json.dumps({"AAPL": 1700000000.0, "BTC-USD": 1700000000.0}),
        encoding="utf-8",
    )
    arch = data / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    breakout: dict[str, object] = {
        "symbol": "AAPL",
        "sector": "tech",
        "pct_from_high": 1.5,
        "strength": "STRONG",
    }
    if aapl_price is not None:
        breakout["price"] = aapl_price
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-07-26T10:00:00Z",
                "crypto_leaders": [{"symbol": "BTC-USD", "price": 60000}],
                "stock_breakouts": [breakout],
                "recommendations": [],
            }
        ),
        encoding="utf-8",
    )


def test_desk_live_marks_enabled_treats_off_as_off() -> None:
    assert desk_live_marks_enabled("1") is True
    assert desk_live_marks_enabled("off") is False
    assert desk_live_marks_enabled("OFF") is False
    assert desk_live_marks_enabled("false") is False
    assert desk_live_marks_enabled("0") is False


def test_mark_base_note_names_why_live_was_not_used() -> None:
    assert (
        desk_mark_base_note("scan", live_marks=True, live_consulted=False)
        == "Marks from latest scan prices (live quotes not consulted)."
    )
    assert (
        desk_mark_base_note("scan", live_marks=True, live_consulted=True)
        == "Marks from latest scan prices (live quotes unavailable)."
    )
    assert (
        desk_mark_base_note("scan", live_marks=False, live_consulted=False)
        == "Marks from latest scan prices (desk live marks off)."
    )
    assert desk_mark_base_note("live", live_marks=True, live_consulted=True) == (
        "Marks from live quotes."
    )
    assert "skipped/unavailable" not in desk_mark_base_note(
        "scan", live_marks=True, live_consulted=False
    )


def test_snapshot_scan_complete_does_not_claim_live_unavailable(
    tmp_path: Path,
) -> None:
    _seed(tmp_path)
    def _no_live(_syms: list[str]) -> dict[str, float]:
        raise AssertionError("live fetch must not run when scan covers the book")

    snap = load_desk_snapshot(
        tmp_path,
        live_marks=True,
        price_fetcher=_no_live,
    )
    assert snap["mark_source"] == "scan"
    assert "live quotes not consulted" in snap["mark_note"]
    assert "unavailable" not in snap["mark_note"]
    assert "skipped/unavailable" not in snap["mark_note"]


def test_snapshot_live_marks_off_does_not_claim_unavailable(tmp_path: Path) -> None:
    _seed(tmp_path)
    snap = load_desk_snapshot(
        tmp_path,
        live_marks=False,
        price_fetcher=lambda _syms: {},
    )
    assert snap["mark_source"] == "scan"
    assert "desk live marks off" in snap["mark_note"]
    assert "unavailable" not in snap["mark_note"]


def test_snapshot_missing_scan_print_live_empty_is_unavailable(
    tmp_path: Path,
) -> None:
    _seed(tmp_path, aapl_price=None)
    snap = load_desk_snapshot(
        tmp_path,
        live_marks=True,
        price_fetcher=lambda _syms: {},
    )
    assert snap["mark_source"] == "scan"
    assert "live quotes unavailable" in snap["mark_note"]
    aapl = next(h for h in snap["holdings"] if h["symbol"] == "AAPL")
    assert aapl["marked"] is False


def test_snapshot_live_fill_does_not_invent_scan_when_scan_missing(
    tmp_path: Path,
) -> None:
    _seed(tmp_path)
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps({"scan_time": "2026-07-26T10:00:00Z"}),
        encoding="utf-8",
    )
    snap = load_desk_snapshot(
        tmp_path,
        live_marks=True,
        price_fetcher=lambda _syms: {"AAPL": 111.0, "BTC-USD": 61000.0},
    )
    assert snap["mark_source"] == "live"
    assert snap["mark_note"].startswith("Marks from live quotes.")
    assert "latest scan" not in snap["mark_note"]
