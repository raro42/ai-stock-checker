"""tradermonty #737 follow-up: friends reset path UTF-8 IO."""

from __future__ import annotations

import json
from pathlib import Path

from scripts import reset_paper_portfolio as reset


def test_summarize_trades_preserves_non_ascii(tmp_path: Path) -> None:
    path = tmp_path / "trades.jsonl"
    path.write_text(
        '{"type":"BUY","symbol":"SAP.DE","note":"München · 東京","commission":1.0}\n',
        encoding="utf-8",
    )
    summary = reset._summarize_trades(path)
    assert summary["buys"] == 1
    assert summary["symbols"]["SAP.DE"] == 1


def test_summarize_trades_invalid_utf8_is_empty(tmp_path: Path) -> None:
    """Undecodable bytes → empty summary, not a locale-garbled fee sample."""
    path = tmp_path / "trades.jsonl"
    path.write_bytes(b'{"type":"BUY","commission":1}\n\xff\xfe\n')
    summary = reset._summarize_trades(path)
    assert summary["trade_lines"] == 0
    assert summary["buys"] == 0


def test_write_history_markdown_utf8(tmp_path: Path) -> None:
    out = tmp_path / "reset_note.md"
    reset.write_history_markdown(
        out,
        stamp="2026-12-13",
        capital=100_000.0,
        keep=["SAP.DE"],
        old_portfolio={
            "initial_cash": 100_000.0,
            "cash": 50_000.0,
            "total_fees_paid": 12.0,
            "holdings": {"SAP.DE": 10.0},
        },
        summary={
            "trade_lines": 1,
            "buys": 1,
            "sells": 0,
            "fees_approx": 1.0,
            "realized_pnl_approx": 0.0,
            "symbols": {"SAP.DE": 1},
        },
        backup_dir=tmp_path / "backup",
    )
    text = out.read_text(encoding="utf-8")
    assert "SAP.DE" in text
    assert "€100,000.00" in text


def test_reset_writes_utf8_portfolio_and_entry(tmp_path: Path, monkeypatch) -> None:
    data = tmp_path / "data"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "cash": 90000.0,
                "initial_cash": 100000.0,
                "holdings": {"SAP.DE": 5.0},
                "avg_buy_price": {"SAP.DE": 200.0},
                "total_fees_paid": 0.0,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (data / "trades.jsonl").write_text("", encoding="utf-8")
    (data / "entry_times.json").write_text(
        json.dumps({"SAP.DE": 1_700_000_000.0}) + "\n", encoding="utf-8"
    )
    hist = tmp_path / "history"
    monkeypatch.setattr(
        "sys.argv",
        [
            "reset_paper_portfolio.py",
            "--data-dir",
            str(data),
            "--capital",
            "100000",
            "--keep",
            "SAP.DE",
            "--history-dir",
            str(hist),
            "--no-backup",
        ],
    )
    reset.main()
    port = json.loads((data / "portfolio.json").read_text(encoding="utf-8"))
    assert port["holdings"]["SAP.DE"] == 5.0
    entry = json.loads((data / "entry_times.json").read_text(encoding="utf-8"))
    assert "SAP.DE" in entry
    src = Path(reset.__file__).read_text(encoding="utf-8")
    assert 'encoding="utf-8"' in src


def test_reset_source_stamps_utf8() -> None:
    src = Path(reset.__file__).read_text(encoding="utf-8")
    assert 'portfolio.json").write_text(' in src or "portfolio.json" in src
    assert 'encoding="utf-8"' in src
    assert "UnicodeDecodeError" in src
