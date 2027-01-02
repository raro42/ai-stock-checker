#!/usr/bin/env python3
"""Offline tests for OpenBB backend (no httpx required)."""

import json
from datetime import datetime, timezone
from pathlib import Path

import math

from openbb_backend import main as backend
from openbb_backend.desk import (
    _coerce_desk_mark,
    _coerce_desk_score,
    _coerce_desk_signed_pct,
    _prices_from_scan,
    load_desk_snapshot,
)


def _seed_portfolio(data: Path) -> None:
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
                "reset_note": "test reset",
            }
        )
    )
    (data / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-07-26 10:11:35",
                "type": "BUY",
                "symbol": "AAPL",
                "quantity": 10,
                "price": 100,
                "commission": 1,
                "strategy": "breakout",
                "note": "strong breakout, -1.20% from 52w high",
                "score": 38.8,
                "source": "scan",
            }
        )
        + "\n"
        + json.dumps(
            {
                "timestamp": "2026-07-28 12:00:00",
                "type": "SELL",
                "symbol": "AAPL",
                "quantity": 1,
                "price": 110,
                "commission": 1,
                "profit_loss": 9.0,
                "profit_loss_pct": 10.0,
                "exit_reason": "tp",
                "note": "Profit target +10.0% (thr +5%)",
            }
        )
        + "\n"
    )
    (data / "entry_times.json").write_text(
        json.dumps({"AAPL": 1700000000.0, "BTC-USD": 1700000000.0})
    )
    arch = data / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-07-26T10:00:00",
                "recommendations": [
                    {
                        "rank": 1,
                        "symbol": "ETH-USD",
                        "asset_class": "crypto",
                        "strategy": "momentum",
                        "score": 33.5,
                        "reasoning": "test reason",
                    }
                ],
                "crypto_leaders": [
                    {
                        "symbol": "BTC-USD",
                        "price": 60000,
                        "change_24h": 2.5,
                        "score": 70,
                        "volume_surge_pct": 10,
                        "tradeable": True,
                    },
                    {
                        "symbol": "ETH-USD",
                        "price": 3000,
                        "change_24h": -5.0,
                        "score": 40,
                        "volume_surge_pct": 5,
                        "tradeable": True,
                    },
                    {
                        "symbol": "SOL-USD",
                        "price": 150,
                        "change_24h": 0.0,
                        "score": 20,
                        "volume_surge_pct": 1,
                        "tradeable": True,
                    },
                ],
                "stock_breakouts": [
                    {
                        "symbol": "AAPL",
                        "sector": "tech",
                        "price": 105,
                        "pct_from_high": 1.5,
                        "strength": "STRONG",
                        "risk_note": "stop atr €100.00 (−4.8%) · tgt +20% · R:R 4.2 (ok)",
                        "risk_rr": 4.2,
                        "risk_rr_ok": True,
                    },
                    {
                        "symbol": "MSFT",
                        "sector": "tech",
                        "price": 400,
                        "pct_from_high": -12.0,
                        "strength": "WEAK",
                    },
                ],
                "stock_scan_pulse": {
                    "stock_scan_n": 30,
                    "stock_scan_up": 18,
                    "stock_scan_down": 10,
                    "stock_scan_flat": 2,
                    "stock_scan_batch": 30,
                },
            }
        )
    )
    (data / "scanned_symbols.json").write_text(
        json.dumps({"AAPL": {"source": "stock"}, "BTC-USD": {"source": "crypto"}})
    )
    (data / "stock_scan_history.json").write_text(
        json.dumps({"scanned": {"AAPL": "t"}, "last_full_cycle": "2026-07-26T09:00:00"})
    )
    wd = data / "watchdog"
    wd.mkdir(parents=True, exist_ok=True)
    (wd / "status.txt").write_text(
        "needs_agent=0\nreasons=none\n", encoding="utf-8"
    )


def test_portfolio_endpoints_direct(tmp_path: Path, monkeypatch):
    data = tmp_path
    _seed_portfolio(data)
    monkeypatch.setattr(backend, "DATA_DIR", data)
    monkeypatch.setattr(backend, "API_KEY", "")

    rows = backend.portfolio_table()
    assert str(rows[0]["symbol"]).startswith("Last exit ·")
    assert "sold 2026-07-28" in str(rows[0]["symbol"])
    assert str(rows[1]["symbol"]).startswith("Learn ·")
    assert "leftover" in str(rows[1]["symbol"])
    assert any(r.get("symbol") in {"AAPL", "BTC-USD"} for r in rows)
    md = backend.portfolio_markdown().body.decode()
    assert "Paper Portfolio" in md
    assert "**Last exit:**" in md
    assert "Last exit · AAPL" in md
    assert "€+10.00" in md
    assert "sold 2026-07-28" in md
    assert "**Learn:**" in md
    assert "leftover" in md
    # Realized Δ already speaks ASCII; unicode unreadable%−readable% hid that sibling.
    assert "unreadable%-readable%" in md
    assert "unreadable%−readable%" not in md
    trades = backend.trades_table(limit=10)
    assert str(trades[0]["symbol"]).startswith("Last exit ·")
    assert str(trades[1]["symbol"]).startswith("Learn ·")
    assert "leftover" in str(trades[1]["symbol"])
    assert any(r.get("symbol") == "AAPL" for r in trades)
    h0 = backend.health()
    assert h0["ok"] is True
    assert "ai_mode" in h0
    assert "llm_unreachable" in h0
    assert "ai" in h0
    assert h0["learn_ready"] is True
    assert "leftover" in h0["learn"]
    assert h0["last_exit_ready"] is True
    assert "Last exit · AAPL" in h0["last_exit"]
    assert "€+10.00" in h0["last_exit"]
    assert "sold 2026-07-28" in h0["last_exit"]
    from starlette.testclient import TestClient

    home = TestClient(backend.app).get("/", follow_redirects=False)
    assert home.status_code == 302
    assert home.headers["location"] == "/desk"
    widgets = json.loads(
        (Path(backend.__file__).parent / "widgets.json").read_text(
            encoding="utf-8"
        )
    )
    assert "portfolio_markdown" in widgets


def test_openbb_widgets_json_mode_a_account_param():
    """FinRobot / Mode A: widgets.json advertises account for ledger widgets.

    Query dual-path already works; Workspace discovery stayed bare until friends
    knew to type ?account= by hand. Opportunities stay shared (no account param).
    """
    widgets = json.loads(
        (Path(backend.__file__).parent / "widgets.json").read_text(
            encoding="utf-8"
        )
    )
    for key in ("portfolio_markdown", "portfolio_table", "trades_table"):
        params = widgets[key].get("params") or []
        account = next((p for p in params if p.get("paramName") == "account"), None)
        assert account is not None, f"{key} missing account param"
        assert account.get("type") == "text"
        assert account.get("value") == ""
        assert "Mode A" in (account.get("description") or "")
    opp_params = widgets["opportunities_markdown"].get("params") or []
    assert not any(p.get("paramName") == "account" for p in opp_params)
    from starlette.testclient import TestClient

    resp = TestClient(backend.app).get("/widgets.json")
    assert resp.status_code == 200
    live = resp.json()
    assert any(
        p.get("paramName") == "account"
        for p in (live["portfolio_table"].get("params") or [])
    )


def test_openbb_apps_json_mode_a_account_params():
    """FinRobot / Mode A: apps.json default layout stamps account="" on ledgers.

    widgets.json already advertises the param; the Paper Desk app layout still
    used bare {} so Workspace could hide that empty = legacy root. Opportunities
    stay unparametrized (shared archive).
    """
    apps = json.loads(
        (Path(backend.__file__).parent / "apps.json").read_text(encoding="utf-8")
    )
    assert isinstance(apps, list) and apps
    desk = apps[0]
    assert "Mode A" in (desk.get("description") or "")
    layout = desk["tabs"]["desk"]["layout"]
    by_id = {row["i"]: row for row in layout}
    for key in ("portfolio_markdown", "portfolio_table", "trades_table"):
        params = (by_id[key].get("state") or {}).get("params") or {}
        assert "account" in params, f"{key} missing account in apps layout"
        assert params["account"] == ""
    opp_params = (by_id["opportunities_markdown"].get("state") or {}).get("params") or {}
    assert "account" not in opp_params
    from starlette.testclient import TestClient

    resp = TestClient(backend.app).get("/apps.json")
    assert resp.status_code == 200
    live = resp.json()
    live_layout = live[0]["tabs"]["desk"]["layout"]
    live_by_id = {row["i"]: row for row in live_layout}
    assert live_by_id["portfolio_table"]["state"]["params"]["account"] == ""
    assert "account" not in (
        (live_by_id["opportunities_markdown"].get("state") or {}).get("params") or {}
    )


def test_portfolio_widgets_refuse_invalid_invents(tmp_path: Path, monkeypatch):
    """tradermonty #700/#655 + Mode A: bool money/lots → damaged, not €1 invent.

    ``_portfolio_file_status`` marks bool cash/qty as ``damaged`` (desk pin peer).
    OpenBB must speak the sentinel — not a calm GOOD row with n/a cash that
    still looks like a usable book.
    """
    data = tmp_path
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": True,
                "cash": True,
                "holdings": {"GOOD": 2, "BAD": True, "ZERO": 0},
                "avg_buy_price": {"GOOD": 50, "BAD": 10, "ZERO": 10, "GHOST": True},
                "total_fees_paid": True,
                "last_updated": "2026-11-17T00:00:00",
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    monkeypatch.setattr(backend, "API_KEY", "")

    rows = backend.portfolio_table()
    assert len(rows) == 1
    assert rows[0]["symbol"] == "damaged ledger"
    assert rows[0]["quantity"] is None
    md = backend.portfolio_markdown().body.decode()
    assert "**Book:** legacy · damaged ledger" in md
    assert "Initial capital" not in md
    assert "€1.00" not in md


def test_portfolio_widgets_skip_zero_lots_keep_good(tmp_path: Path, monkeypatch):
    """Readable money: skip non-positive lots; keep GOOD (no bool invents)."""
    data = tmp_path
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100_000,
                "cash": 99_900,
                "holdings": {"GOOD": 2, "ZERO": 0},
                "avg_buy_price": {"GOOD": 50, "ZERO": 10},
                "total_fees_paid": 12.5,
                "last_updated": "2026-11-17T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-11-17 12:00:00",
                "type": "SELL",
                "symbol": "X",
                "quantity": 1,
                "price": 10,
                "commission": 1,
                "profit_loss": True,
            }
        )
        + "\n"
        + json.dumps(
            {
                "timestamp": "2026-11-17 13:00:00",
                "type": "SELL",
                "symbol": "Y",
                "quantity": 1,
                "price": 20,
                "commission": 1,
                "profit_loss": 5.5,
            }
        )
        + "\n"
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    monkeypatch.setattr(backend, "API_KEY", "")

    rows = backend.portfolio_table()
    # Prepend realized-thin sentinel (markdown Realized peer) before GOOD.
    assert any(r.get("symbol") == "GOOD" for r in rows)
    good = next(r for r in rows if r.get("symbol") == "GOOD")
    assert good["quantity"] == 2.0
    assert good["cost_basis"] == 100.0
    thin_rows = [
        r for r in rows if "thin" in str(r.get("symbol") or "") and "unreadable" in str(r.get("symbol") or "")
    ]
    assert thin_rows
    assert thin_rows[0]["quantity"] is None
    assert "realized" in str(thin_rows[0]["symbol"]).lower()
    assert "1 unreadable" in str(thin_rows[0]["symbol"])

    fills = backend.trades_table()
    assert any(
        "realized" in str(r.get("symbol") or "").lower()
        and "unreadable" in str(r.get("symbol") or "")
        for r in fills
    )

    md = backend.portfolio_markdown().body.decode()
    assert "**Cash:** €99,900.00" in md
    assert "**Fees paid:** €12.50" in md
    assert "**Holdings (cost basis):** €100.00" in md
    assert "**Positions:** 1" in md
    # Partial unreadable sell P&L → thin + vs readable + lean + Δ.
    assert (
        "**Realized P&L (sells):** €+5.50 · thin · 1 unreadable · hot · 50%"
        " · vs 1 readable · 50%"
        " · unreadable vs readable clash · unreadable hot · readable ok"
        " · Δ thin · 0pp · lean vs Δ align · thin"
        in md
    )
    assert "€1.00" not in md

    # /health speaks the same thin close-evidence (markdown/table peer).
    h = backend.health()
    assert h["ok"] is True
    assert h["realized_status"] == "thin"
    assert "1 unreadable" in str(h["realized"])
    assert h["realized_unreadable"] == 1
    assert h["realized_sells"] == 2
    assert h["realized_readable"] == 1
    assert h["realized_unreadable_share_pct"] == 50.0
    assert h["realized_unreadable_share_severity"] == "hot"
    assert h["realized_readable_share_pct"] == 50.0
    assert "clash" in str(h["realized_unreadable_vs_readable_lean"])
    # 50/50 → Δ 0pp → no lead / named sides (Debate peer: sides only when size spoke).
    assert h["realized_unreadable_vs_readable_delta_lead_size_sides"] == ""


def test_portfolio_markdown_realized_na_when_all_sell_pnl_unreadable(
    tmp_path: Path, monkeypatch
):
    """All-bool sell P&L → realized n/a (never invent calm €0.00 closed book)."""
    from openbb_backend import main as backend

    data = tmp_path
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "cash": 100_000,
                "initial_cash": 100_000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
            }
        )
    )
    (data / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-11-29 10:00:00",
                "type": "SELL",
                "symbol": "BAD",
                "quantity": 1,
                "price": 10,
                "commission": 1,
                "profit_loss": True,
            }
        )
        + "\n"
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    monkeypatch.setattr(backend, "API_KEY", "")
    md = backend.portfolio_markdown().body.decode()
    assert "**Realized P&L (sells):** n/a" in md
    assert "**Realized P&L (sells):** €0.00" not in md
    h = backend.health()
    assert h["realized_status"] == "n/a"
    assert h["realized"] == "n/a"
    assert h["realized_sells"] == 1
    assert h["realized_readable"] == 0
    assert h["realized_unreadable"] == 1


def test_openbb_health_speaks_realized_thin_named_sides(
    tmp_path: Path, monkeypatch
):
    """xang1234 + portfolio AI: /health names realized Δ lead size sides.

    Anonymous louder/quieter hid which close-evidence sleeve owns quieter
    after Debate /health named unavail|content sides. 3 unreadable + 1
    readable → lead unreadable · 75% · readable 25%. Mode A ?account= uses
    that ledger. Display only; not a gate.
    """
    from openbb_backend import main as backend

    data = tmp_path
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "cash": 100_000,
                "initial_cash": 100_000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
            }
        ),
        encoding="utf-8",
    )
    rows = []
    for i, pnl in enumerate((5.5, True, True, True)):
        rows.append(
            json.dumps(
                {
                    "timestamp": f"2026-12-14 10:0{i}:00",
                    "type": "SELL",
                    "symbol": f"S{i}",
                    "quantity": 1,
                    "price": 10,
                    "commission": 1,
                    "profit_loss": pnl,
                }
            )
        )
    (data / "trades.jsonl").write_text("\n".join(rows) + "\n", encoding="utf-8")
    monkeypatch.setattr(backend, "DATA_DIR", data)
    monkeypatch.setattr(backend, "API_KEY", "")
    h = backend.health()
    assert h["ok"] is True
    assert h["realized_status"] == "thin"
    assert h["realized_unreadable"] == 3
    assert h["realized_readable"] == 1
    assert h["realized_unreadable_vs_readable_delta_lead"] == "unreadable"
    assert h["realized_unreadable_vs_readable_delta_lead_size"] == 3.0
    assert (
        h["realized_unreadable_vs_readable_delta_lead_size_sides"]
        == "unreadable 75% · readable 25%"
    )
    # Table sentinel reuses the same cascade (clipped host glance peer).
    rows = backend.portfolio_table()
    thin = next(
        r
        for r in rows
        if "unreadable" in str(r.get("symbol") or "")
        and "realized" in str(r.get("symbol") or "").lower()
    )
    sym = str(thin["symbol"])
    assert "Δ lead · unreadable" in sym
    assert "Δ lead size · 3×" in sym
    assert sym.count("Δ lead size sides · unreadable 75% · readable 25%") == 1


def test_portfolio_markdown_refuses_cost_shadow_ret(tmp_path: Path, monkeypatch):
    """xang1234 refuse-shadow: cost-only open lots must not invent % vs start.

    Missing scan prints keep cash+cost and n/a — cash+cost ≈ start invents calm
    +0.00% beside an honest cost book (desk Overview ret_pct peer). Cash-only
    books still speak a real return.
    """
    monkeypatch.setattr(backend, "API_KEY", "")

    data = tmp_path / "shadow"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100_000,
                "cash": 50_000,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 5000.0},
                "total_fees_paid": 0,
                "last_updated": "2026-11-28T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    monkeypatch.setattr(backend, "DATA_DIR", data)
    md = backend.portfolio_markdown().body.decode()
    assert "**Approx equity:** €100,000.00 (n/a)" in md
    assert "+0.00%" not in md
    assert "cost-only" in md

    cash_only = tmp_path / "cash"
    cash_only.mkdir()
    (cash_only / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100_000,
                "cash": 110_000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "last_updated": "2026-11-28T00:00:00",
            }
        )
    )
    (cash_only / "trades.jsonl").write_text("")
    monkeypatch.setattr(backend, "DATA_DIR", cash_only)
    md_cash = backend.portfolio_markdown().body.decode()
    assert "**Approx equity:** €110,000.00 (€+10,000 · +10.00% vs start)" in md_cash
    assert "(+10.00%)" not in md_cash


def test_portfolio_markdown_equity_uses_scan_marks_not_cost(
    tmp_path: Path, monkeypatch
):
    """Workspace Approx equity must follow scan MTM, not a quieter fill cost."""
    monkeypatch.setattr(backend, "API_KEY", "")
    data = tmp_path / "scan"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100_000,
                "cash": 50_000,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 5000.0},
                "total_fees_paid": 0,
                "last_updated": "2026-12-22T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "recommendations": [
                    {"symbol": "AAPL", "price": 4900.0, "score": 40}
                ]
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    md = backend.portfolio_markdown().body.decode()
    # cash 50k + 10 * 4900 = 99,000; cost book would still speak 100,000 n/a.
    assert "**Approx equity:** €99,000.00 (€-1,000 · -1.00% vs start)" in md
    assert "(-1.00%)" not in md
    assert "**Holdings (scan marks):** €49,000.00 · cost €50,000.00" in md
    assert "**Holdings (cost basis):**" not in md
    assert "€100,000.00 (n/a)" not in md
    assert "scan sleeve prices" in md
    # Empty fills stay Learn-quiet; leftover needs a ledger.
    assert "**Learn:**" not in md
    assert "**Last exit:**" not in md


def test_portfolio_markdown_approx_equity_speaks_overview_vs_start_euro(
    tmp_path: Path, monkeypatch
):
    """Overview already printed ``€+705.15 · +0.71% vs start``.

    Workspace Approx equity still stamped percent-only ``(+0.71%)``.
    Exact whole euros stay compact (``€+10,000``). Cost-only stays
    ``n/a``. A live cent leftover keeps cents.
    """
    monkeypatch.setattr(backend, "API_KEY", "")
    data = tmp_path / "vs_start"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100_000,
                "cash": 50_000,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 5000.0},
                "total_fees_paid": 0,
                "last_updated": "2026-12-28T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "recommendations": [
                    {"symbol": "AAPL", "price": 5070.515, "score": 40}
                ]
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    md = backend.portfolio_markdown().body.decode()
    # cash 50k + 10 * 5070.515 = 100,705.15; Overview euro is €+705.15.
    assert "**Approx equity:** €100,705.15 (€+705.15 · +0.71% vs start)" in md
    assert "(+0.71%)" not in md
    cost = tmp_path / "cost_only"
    cost.mkdir()
    (cost / "portfolio.json").write_text((data / "portfolio.json").read_text())
    (cost / "trades.jsonl").write_text("")
    monkeypatch.setattr(backend, "DATA_DIR", cost)
    cost_md = backend.portfolio_markdown().body.decode()
    assert "**Approx equity:** €100,000.00 (n/a)" in cost_md
    assert "€100,705.15" not in cost_md


def test_portfolio_markdown_speaks_learn_leftover(
    tmp_path: Path, monkeypatch
):
    """Workspace must not hide leftover after fees that Overview already named."""
    monkeypatch.setattr(backend, "API_KEY", "")
    data = tmp_path / "learn"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10_000,
                "cash": 10_030,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 20,
            }
        )
    )
    (data / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-07-26 10:00:00",
                "type": "BUY",
                "symbol": "SPY",
                "quantity": 1.0,
                "price": 100.0,
                "commission": 10.0,
            }
        )
        + "\n"
        + json.dumps(
            {
                "timestamp": "2026-07-28 10:00:00",
                "type": "SELL",
                "symbol": "SPY",
                "quantity": 1.0,
                "price": 110.0,
                "commission": 10.0,
                "profit_loss": 10.0,
                "exit_reason": "tp",
            }
        )
        + "\n"
    )
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    monkeypatch.setattr(backend, "DATA_DIR", data)
    md = backend.portfolio_markdown().body.decode()
    assert "**Last exit:**" in md
    assert "Last exit · SPY" in md
    assert "sold 2026-07-28" in md
    assert "**Learn:**" in md
    assert "leftover €-10.00" in md
    assert "leftover −€10.00" not in md
    opp = backend.opportunities_markdown().body.decode()
    assert "**Last exit:**" in opp
    assert "Last exit · SPY" in opp
    assert "**Learn:**" in opp
    assert "leftover €-10.00" in opp
    hold = backend.portfolio_table()
    fills = backend.trades_table()
    assert str(hold[0]["symbol"]).startswith("Last exit ·")
    assert "sold 2026-07-28" in str(hold[0]["symbol"])
    assert str(hold[1]["symbol"]).startswith("Learn ·")
    assert "leftover €-10.00" in str(hold[1]["symbol"])
    assert hold[1]["quantity"] is None
    assert str(fills[0]["symbol"]).startswith("Last exit ·")
    assert str(fills[1]["symbol"]).startswith("Learn ·")
    assert "leftover €-10.00" in str(fills[1]["symbol"])
    assert fills[1]["fill_ok"] is False
    h = backend.health()
    assert h["learn_ready"] is True
    assert "leftover €-10.00" in h["learn"]
    assert h["last_exit_ready"] is True
    assert "Last exit · SPY" in h["last_exit"]


def test_openbb_last_exit_refuses_bool_sell_stamp(
    tmp_path: Path, monkeypatch
):
    """Bool sell stamp must not invent sold True on Workspace last-exit."""
    monkeypatch.setattr(backend, "API_KEY", "")
    data = tmp_path / "bool-exit"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10_000,
                "cash": 10_030,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 20,
            }
        )
    )
    (data / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-07-26 10:00:00",
                "type": "BUY",
                "symbol": "SPY",
                "quantity": 1.0,
                "price": 100.0,
                "commission": 10.0,
            }
        )
        + "\n"
        + json.dumps(
            {
                "timestamp": True,
                "type": "SELL",
                "symbol": "SPY",
                "quantity": 1.0,
                "price": 110.0,
                "commission": 10.0,
                "profit_loss": 10.0,
                "exit_reason": "tp",
            }
        )
        + "\n"
    )
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    monkeypatch.setattr(backend, "DATA_DIR", data)
    md = backend.portfolio_markdown().body.decode()
    assert "sold True" not in md
    h = backend.health()
    assert "sold True" not in str(h.get("last_exit") or "")


def test_portfolio_markdown_scan_mark_refuses_bool_price(
    tmp_path: Path, monkeypatch
):
    """Bool scan price must not invent True→€1 into Workspace equity."""
    monkeypatch.setattr(backend, "API_KEY", "")
    data = tmp_path / "bool"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100_000,
                "cash": 50_000,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 5000.0},
                "total_fees_paid": 0,
                "last_updated": "2026-12-22T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {"recommendations": [{"symbol": "AAPL", "price": True, "score": 40}]}
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    md = backend.portfolio_markdown().body.decode()
    assert "**Approx equity:** €100,000.00 (n/a)" in md
    assert "**Holdings (cost basis):** €50,000.00" in md
    assert "Holdings (scan marks)" not in md
    assert "€50,010.00" not in md


def test_portfolio_markdown_mode_a_uses_shared_scan_marks(
    tmp_path: Path, monkeypatch
):
    """Mode A summary reads scan marks from the shared root, not the named ledger."""
    from stock_checker.paper_accounts import ensure_account_ledger

    monkeypatch.setattr(backend, "API_KEY", "")
    ensure_account_ledger(tmp_path, "anna")
    anna = tmp_path / "accounts" / "anna"
    (anna / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100_000,
                "cash": 90_000,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 100.0},
                "total_fees_paid": 0,
                "last_updated": "2026-12-22T00:00:00",
            }
        )
    )
    (anna / "trades.jsonl").write_text("")
    (tmp_path / "archive").mkdir()
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "recommendations": [
                    {"symbol": "AAPL", "price": 105.0, "score": 40}
                ]
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    md = backend.portfolio_markdown(account="anna").body.decode()
    assert "**Book:** account anna" in md
    # Shared scan 105, not fill cost 100 → 90,000 + 1,050.
    assert "**Approx equity:** €91,050.00 (€-8,950 · -8.95% vs start)" in md
    assert "(-8.95%)" not in md
    assert "**Holdings (scan marks):** €1,050.00 · cost €1,000.00" in md
    # Ledger-only archive miss would keep cost 91,000 n/a.
    (tmp_path / "archive" / "opportunities_latest.json").write_text("{}")
    cost_md = backend.portfolio_markdown(account="anna").body.decode()
    assert "**Approx equity:** €91,000.00 (n/a)" in cost_md
    assert "**Holdings (cost basis):** €1,000.00" in cost_md


def test_portfolio_markdown_mixed_marks_speak_coverage(
    tmp_path: Path, monkeypatch
):
    """tradermonty kanchi coverage: a partial sleeve is not a complete mark."""
    monkeypatch.setattr(backend, "API_KEY", "")
    data = tmp_path / "mixed"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100_000,
                "cash": 50_000,
                "holdings": {"AAPL": 10, "MSFT": 10},
                "avg_buy_price": {"AAPL": 100.0, "MSFT": 200.0},
                "total_fees_paid": 0,
                "last_updated": "2026-12-22T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "recommendations": [
                    {"symbol": "AAPL", "price": 110.0, "score": 40}
                ]
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    md = backend.portfolio_markdown().body.decode()
    # AAPL 10*110 + MSFT cost 10*200 = 3,100; cash 50k → equity 53,100.
    assert "**Holdings (scan marks):** €3,100.00 · cost €3,000.00" in md
    assert "1/2 marked · 1 unmarked" in md
    assert "**Approx equity:** €53,100.00 (€-46,900 · -46.90% vs start)" in md
    assert "(-46.90%)" not in md
    assert "**Holdings (cost basis):**" not in md


def test_portfolio_markdown_names_ledger_vs_scan_clocks(
    tmp_path: Path, monkeypatch
):
    """Last-fill stamp must not look like today's scan-marked book.

    tradermonty #1252: a quieter older value is not the live clock.
    Live Workspace spoke Updated 2026-12-19 beside scan marks from
    2026-12-23T00:06:48Z.
    """
    monkeypatch.setattr(backend, "API_KEY", "")
    data = tmp_path / "clocks"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100_000,
                "cash": 50_000,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 5000.0},
                "total_fees_paid": 0,
                "last_updated": "2026-12-19T01:15:20.758299",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-23T00:06:48Z",
                "recommendations": [
                    {"symbol": "AAPL", "price": 4900.0, "score": 40}
                ],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    md = backend.portfolio_markdown().body.decode()
    assert "**Ledger:** 2026-12-19T01:15:20.758299 · NY 2026-12-18" in md
    assert "**Scan:** 2026-12-23T00:06:48Z" in md
    assert "**Updated:**" not in md
    assert "**Holdings (scan marks):**" in md
    # Missing scan_time must not reuse the last-fill stamp as the mark clock.
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "recommendations": [
                    {"symbol": "AAPL", "price": 4900.0, "score": 40}
                ]
            }
        )
    )
    missing = backend.portfolio_markdown().body.decode()
    assert "**Ledger:** 2026-12-19T01:15:20.758299 · NY 2026-12-18" in missing
    assert "**Scan:** stamp missing" in missing
    assert "**Scan:** 2026-12-19T01:15:20.758299" not in missing
    # Bool scan_time cannot invent True as a live clock.
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": True,
                "recommendations": [
                    {"symbol": "AAPL", "price": 4900.0, "score": 40}
                ],
            }
        )
    )
    bool_md = backend.portfolio_markdown().body.decode()
    assert "**Scan:** stamp missing" in bool_md
    assert "**Scan:** True" not in bool_md
    # Cost-only book names the ledger stamp and does not invent a scan clock.
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    cost_md = backend.portfolio_markdown().body.decode()
    assert "**Holdings (cost basis):**" in cost_md
    assert "**Ledger:** 2026-12-19T01:15:20.758299 · NY 2026-12-18" in cost_md
    assert "**Scan:**" not in cost_md
    assert "**Updated:**" not in cost_md
    # Same-day US last fill stays quiet.
    doc = json.loads((data / "portfolio.json").read_text())
    doc["last_updated"] = "2026-12-22T16:00:00"
    (data / "portfolio.json").write_text(json.dumps(doc))
    same_day = backend.portfolio_markdown().body.decode()
    assert "**Ledger:** 2026-12-22T16:00:00" in same_day
    assert "NY 2026-12-22" not in same_day
    # Bool last_updated stays n/a.
    doc["last_updated"] = True
    (data / "portfolio.json").write_text(json.dumps(doc))
    bool_ledger = backend.portfolio_markdown().body.decode()
    assert "**Ledger:** n/a" in bool_ledger
    assert "**Ledger:** True" not in bool_ledger
    assert "NY True" not in bool_ledger


def test_portfolio_table_last_mv_uses_scan_marks_not_cost(
    tmp_path: Path, monkeypatch
):
    """Workspace holdings last/MV must follow scan MTM, not a quieter fill cost."""
    monkeypatch.setattr(backend, "API_KEY", "")
    data = tmp_path / "scan"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100_000,
                "cash": 50_000,
                "holdings": {"AAPL": 10, "MSFT": 1},
                "avg_buy_price": {"AAPL": 100.0, "MSFT": 5000.0},
                "total_fees_paid": 0,
                "last_updated": "2026-12-22T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "recommendations": [
                    {"symbol": "AAPL", "price": 105.0, "score": 40}
                ]
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    rows = backend.portfolio_table()
    aapl = next(r for r in rows if r.get("symbol") == "AAPL")
    msft = next(r for r in rows if r.get("symbol") == "MSFT")
    assert aapl["last"] == 105.0
    assert aapl["market_value"] == 1050.0
    assert aapl["unrealized"] == 50.0
    assert aapl["cost_basis"] == 1000.0
    # Missing scan print: last stays n/a; MV fills from cost, not a fake last.
    assert msft["last"] is None
    assert msft["market_value"] == 5000.0
    assert msft["unrealized"] is None
    assert msft["live_rr"] is None
    # Marked sleeve ranks ahead of a fatter unmarked cost shadow.
    assert rows[0]["symbol"] == "AAPL"


def test_portfolio_table_unrealized_matches_displayed_mv_minus_cost(
    tmp_path: Path, monkeypatch
):
    """Table P&L must equal displayed MV minus displayed cost (Book chip peer)."""
    monkeypatch.setattr(backend, "API_KEY", "")
    data = tmp_path / "spy"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100_000,
                "cash": 50_000,
                "holdings": {"SPY": 11.478322717196512},
                "avg_buy_price": {"SPY": 723.6},
                "total_fees_paid": 0,
                "last_updated": "2026-12-22T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {"listed_funds": [{"symbol": "SPY", "price": 740.23, "score": 40}]}
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    rows = backend.portfolio_table()
    spy = next(r for r in rows if r.get("symbol") == "SPY")
    assert spy["market_value"] == 8496.60
    assert spy["cost_basis"] == 8305.71
    assert spy["unrealized"] == 190.89
    snap = load_desk_snapshot(data, live_marks=False)
    assert snap["holdings"][0]["unrealized"] == spy["unrealized"]
    assert snap["holdings"][0]["unrealized_move"].startswith("€190.89")


def test_portfolio_table_scan_mark_refuses_bool_price(
    tmp_path: Path, monkeypatch
):
    """Bool scan price must not invent True→€1 into Workspace last/MV."""
    monkeypatch.setattr(backend, "API_KEY", "")
    data = tmp_path / "bool"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100_000,
                "cash": 50_000,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 5000.0},
                "total_fees_paid": 0,
                "last_updated": "2026-12-22T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {"recommendations": [{"symbol": "AAPL", "price": True, "score": 40}]}
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    rows = backend.portfolio_table()
    aapl = next(r for r in rows if r.get("symbol") == "AAPL")
    assert aapl["last"] is None
    assert aapl["market_value"] == 50_000.0
    assert aapl["unrealized"] is None
    assert aapl["cost_basis"] == 50_000.0


def test_portfolio_table_mode_a_uses_shared_scan_marks(
    tmp_path: Path, monkeypatch
):
    """Mode A holdings last/MV read scan marks from the shared root."""
    from stock_checker.paper_accounts import ensure_account_ledger

    monkeypatch.setattr(backend, "API_KEY", "")
    ensure_account_ledger(tmp_path, "anna")
    anna = tmp_path / "accounts" / "anna"
    (anna / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100_000,
                "cash": 90_000,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 100.0},
                "total_fees_paid": 0,
                "last_updated": "2026-12-22T00:00:00",
            }
        )
    )
    (anna / "trades.jsonl").write_text("")
    (tmp_path / "archive").mkdir()
    (tmp_path / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "recommendations": [
                    {"symbol": "AAPL", "price": 105.0, "score": 40}
                ]
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    rows = backend.portfolio_table(account="anna")
    aapl = next(r for r in rows if r.get("symbol") == "AAPL")
    assert aapl["last"] == 105.0
    assert aapl["market_value"] == 1050.0
    (tmp_path / "archive" / "opportunities_latest.json").write_text("{}")
    cost_rows = backend.portfolio_table(account="anna")
    cost_aapl = next(r for r in cost_rows if r.get("symbol") == "AAPL")
    assert cost_aapl["last"] is None
    assert cost_aapl["market_value"] == 1000.0


def test_trades_table_refuses_invalid_invents(tmp_path: Path, monkeypatch):
    """tradermonty #700/#655: OpenBB trades widget must not invent qty/€1 fills."""
    data = tmp_path
    (data / "portfolio.json").write_text(json.dumps({"cash": 1000, "holdings": {}}))
    (data / "trades.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "timestamp": "2026-11-17 10:00:00",
                        "type": "BUY",
                        "symbol": "GOOD",
                        "quantity": 2,
                        "price": 50,
                        "commission": 1.25,
                    }
                ),
                json.dumps(
                    {
                        "timestamp": "2026-11-17 11:00:00",
                        "type": "BUY",
                        "symbol": "BOOLQ",
                        "quantity": True,
                        "price": 50,
                        "commission": 1,
                    }
                ),
                json.dumps(
                    {
                        "timestamp": "2026-11-17 12:00:00",
                        "type": "SELL",
                        "symbol": "ZEROPX",
                        "quantity": 1,
                        "price": 0,
                        "commission": 1,
                        "profit_loss": 3,
                    }
                ),
                json.dumps(
                    {
                        "timestamp": "2026-11-17 13:00:00",
                        "type": "SELL",
                        "symbol": "BOOLFEE",
                        "quantity": 1,
                        "price": 20,
                        "commission": True,
                        "profit_loss": True,
                    }
                ),
                json.dumps(
                    {
                        "timestamp": "2026-11-17 14:00:00",
                        "type": "SELL",
                        "symbol": "OKSELL",
                        "quantity": 1,
                        "price": 30,
                        "commission": 0,
                        "profit_loss": -2.5,
                    }
                ),
            ]
        )
        + "\n"
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    monkeypatch.setattr(backend, "API_KEY", "")

    rows = backend.trades_table(limit=20)
    by_sym = {r["symbol"]: r for r in rows}
    assert by_sym["GOOD"]["fill_ok"] is True
    assert by_sym["GOOD"]["quantity"] == 2.0
    assert by_sym["GOOD"]["price"] == 50.0
    assert by_sym["GOOD"]["commission"] == 1.25

    assert by_sym["BOOLQ"]["fill_ok"] is False
    assert by_sym["BOOLQ"]["quantity"] is None
    assert by_sym["BOOLQ"]["price"] == 50.0

    assert by_sym["ZEROPX"]["fill_ok"] is False
    assert by_sym["ZEROPX"]["price"] is None
    assert by_sym["ZEROPX"]["quantity"] == 1.0

    assert by_sym["BOOLFEE"]["fill_ok"] is False
    assert by_sym["BOOLFEE"]["commission"] is None
    assert by_sym["BOOLFEE"]["profit_loss"] is None

    assert by_sym["OKSELL"]["fill_ok"] is True
    assert by_sym["OKSELL"]["commission"] == 0.0
    assert by_sym["OKSELL"]["profit_loss"] == -2.5


def test_trades_table_names_ny_session_when_utc_rolled(tmp_path: Path, monkeypatch):
    """Book fills already named NY Friday; Workspace must not keep Saturday UTC alone."""
    data = tmp_path
    (data / "portfolio.json").write_text(json.dumps({"cash": 1000, "holdings": {}}))
    (data / "trades.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "timestamp": "2026-12-19 01:08:18",
                        "type": "SELL",
                        "symbol": "BTC-USD",
                        "quantity": 0.1,
                        "price": 47250,
                        "commission": 1,
                        "profit_loss": 223.0,
                    }
                ),
                json.dumps(
                    {
                        "timestamp": "2026-07-21 12:00:00",
                        "type": "BUY",
                        "symbol": "AAPL",
                        "quantity": 1,
                        "price": 100,
                        "commission": 1,
                    }
                ),
                json.dumps(
                    {
                        "timestamp": True,
                        "type": "BUY",
                        "symbol": "BOOLTS",
                        "quantity": 1,
                        "price": 100,
                        "commission": 1,
                    }
                ),
            ]
        )
        + "\n"
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    monkeypatch.setattr(backend, "API_KEY", "")

    rows = backend.trades_table(limit=20)
    by_sym = {r["symbol"]: r for r in rows if r.get("fill_ok") is True}
    assert by_sym["BTC-USD"]["timestamp"] == "2026-12-19 01:08:18"
    assert by_sym["BTC-USD"]["session_ny"] == "2026-12-18"
    assert by_sym["AAPL"]["session_ny"] is None
    assert by_sym["BOOLTS"]["session_ny"] is None


def test_opportunities_markdown_undecodable_txt_twin_is_damaged(
    tmp_path: Path, monkeypatch
):
    """tradermonty #737: undecodable contentful txt twin → damaged, not garbled."""
    data = tmp_path
    arch = data / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    # Usable JSON with content so the twin preference path is reached.
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-13T00:00:00",
                "recommendations": [
                    {
                        "symbol": "AAPL",
                        "asset_class": "stock",
                        "score": 50.0,
                        "reasoning": "ok",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (arch / "opportunities_latest.txt").write_bytes(
        b"TOP NAMES\nAAPL\n\xff\xfe garbled"
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    monkeypatch.setattr(backend, "API_KEY", "")
    md = backend.opportunities_markdown().body.decode()
    assert "nothing current · 0 · damaged" in md
    assert "garbled" not in md
    assert "score=50" not in md


def test_desk_watchdog_undecodable_status_is_empty(tmp_path: Path):
    """tradermonty #737: undecodable watchdog status → empty, not garbled strip."""
    _seed_portfolio(tmp_path)
    wd = tmp_path / "watchdog" / "status.txt"
    wd.write_bytes(b"needs_agent=1\n\xff\xfe")
    snap = load_desk_snapshot(
        tmp_path, live_marks=False, price_fetcher=lambda _s: {}
    )
    assert snap["watchdog"] == ""


def test_opportunities_markdown_refuses_invalid_score(tmp_path: Path, monkeypatch):
    """tradermonty #700/#655 + staskh n/a: OpenBB opp widget must not invent scores."""
    data = tmp_path
    arch = data / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-11-18T00:00:00",
                "recommendations": [
                    {
                        "symbol": "ETH-USD",
                        "asset_class": "crypto",
                        "score": 33.5,
                        "reasoning": "ok momentum",
                    },
                    {
                        "symbol": "BAD-USD",
                        "asset_class": "crypto",
                        "score": True,
                        "reasoning": "bool invent",
                    },
                    {
                        "symbol": "GAP",
                        "asset_class": "stock",
                        "score": None,
                        "reasoning": "missing",
                    },
                ],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    monkeypatch.setattr(backend, "API_KEY", "")

    md = backend.opportunities_markdown().body.decode()
    assert "ETH-USD" in md
    assert "score=33.5" in md
    assert "score=n/a" in md
    assert "score=True" not in md
    assert "score=1" not in md  # True must not invent 1
    assert "€1" not in md


def test_opportunities_markdown_heals_crypto_plus_minus_why(
    tmp_path: Path, monkeypatch
):
    """Archived ``+-0.64%`` crypto why must sign from stored 24h."""
    data = tmp_path
    _seed_portfolio(data)
    arch = data / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-25T18:00:00",
                "recommendations": [
                    {
                        "symbol": "ETH-USD",
                        "asset_class": "crypto",
                        "score": 13,
                        "change_24h": -0.64,
                        "reasoning": "+-0.64% 24h momentum, 6.5% volatility",
                    }
                ],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    monkeypatch.setattr(backend, "API_KEY", "")
    md = backend.opportunities_markdown().body.decode()
    assert "-0.64% 24h momentum, 6.50% volatility" in md
    assert "+-0.64%" not in md


def test_opportunities_markdown_zero_result_quiet_incomplete_and_other_sleeves(
    tmp_path: Path, monkeypatch
):
    """tradermonty #1018 + Screener: empty Total speaks quiet|incomplete.

    Bare ``# No recommendations`` hid answered empty vs undetermined coverage
    and hid crypto/brk rows when only the recommendations sleeve was empty.
    """
    data = tmp_path
    arch = data / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(backend, "DATA_DIR", data)
    monkeypatch.setattr(backend, "API_KEY", "")

    quiet = {
        "scan_time": "2026-12-11T00:00:00",
        "recommendations": [],
        "crypto_leaders": [],
        "stock_breakouts": [],
        "listed_funds": [],
    }
    (arch / "opportunities_latest.json").write_text(
        json.dumps(quiet), encoding="utf-8"
    )
    md = backend.opportunities_markdown().body.decode()
    assert "nothing current · 0 · quiet" in md
    assert "# No recommendations" not in md

    incomplete = {"scan_time": "2026-12-11T00:00:00", "recommendations": []}
    (arch / "opportunities_latest.json").write_text(
        json.dumps(incomplete), encoding="utf-8"
    )
    md = backend.opportunities_markdown().body.decode()
    assert "nothing current · 0 · incomplete" in md
    assert "missing crypto" in md
    assert "brk" in md
    assert "funds" in md
    # 3/4 missing → hot · 3/4 + vs 1 present · thin · 25%
    # + complementary lean align · hot|thin + share Δ (Screener weight-lean peer)
    assert " · hot · 3/4" in md
    assert "vs 1 present · thin ·" in md
    assert "missing vs present align · hot|thin" in md
    assert "Δ wide · +" in md and "pp" in md
    assert "lean vs Δ align · wide" in md
    # 75−25 = +50pp → Δ lead · missing
    # + quieter% > 0 → Δ lead size · 3× + named sides (Screener peer)
    assert "Δ lead · missing" in md
    assert "Δ lead size · 3×" in md
    assert "Δ lead size sides · missing" in md and "present" in md
    assert "# No recommendations" not in md

    # One missing sleeve → quiet · 1/4 + vs 3 present · strong · 75%
    one_miss = {
        "scan_time": "2026-12-11T00:00:00",
        "recommendations": [],
        "crypto_leaders": [],
        "stock_breakouts": None,
        "listed_funds": [],
    }
    (arch / "opportunities_latest.json").write_text(
        json.dumps(one_miss), encoding="utf-8"
    )
    md = backend.opportunities_markdown().body.decode()
    assert "nothing current · 0 · incomplete" in md
    assert "missing brk" in md
    assert " · quiet · 1/4" in md
    assert "vs 3 present · strong · 75%" in md
    assert "missing vs present align · quiet|strong" in md
    assert "Δ wide · -50pp" in md
    assert "Δ lead · present" in md
    assert "Δ lead size · 3×" in md
    assert "# No recommendations" not in md

    # Rec empty but crypto has a row — must not look like a calm empty day.
    crypto_only = {
        "scan_time": "2026-12-11T00:00:00",
        "recommendations": [],
        "crypto_leaders": [
            {
                "symbol": "BTC-USD",
                "asset_class": "crypto",
                "score": 55.0,
                "reasoning": "leader",
            }
        ],
        "stock_breakouts": [],
        "listed_funds": [],
    }
    (arch / "opportunities_latest.json").write_text(
        json.dumps(crypto_only), encoding="utf-8"
    )
    md = backend.opportunities_markdown().body.decode()
    assert "BTC-USD" in md
    assert "score=55" in md
    assert "nothing current" not in md
    assert "# No recommendations" not in md


def test_coerce_desk_mark_refuses_invalid():
    assert _coerce_desk_mark(105.0) == 105.0
    assert _coerce_desk_mark(True) is None
    assert _coerce_desk_mark(False) is None
    assert _coerce_desk_mark(0) is None
    assert _coerce_desk_mark(-1) is None
    assert _coerce_desk_mark(math.nan) is None
    assert _coerce_desk_mark(None) is None
    assert _coerce_desk_mark("12.5") is None


def test_coerce_desk_score_refuses_bool_allows_zero():
    """tradermonty #700/#655: score may be 0; bool/NaN must not invent 1.0."""
    assert _coerce_desk_score(0) == 0.0
    assert _coerce_desk_score(42.5) == 42.5
    assert _coerce_desk_score(True) is None
    assert _coerce_desk_score(False) is None
    assert _coerce_desk_score(math.nan) is None
    assert _coerce_desk_score(None) is None
    assert _coerce_desk_score("9") is None


def test_coerce_desk_signed_pct_refuses_invalid():
    """Opportunities archive % — never invent flat 0.0 / True→1.0."""
    assert _coerce_desk_signed_pct(-1.5) == -1.5
    assert _coerce_desk_signed_pct(0.0) == 0.0
    assert _coerce_desk_signed_pct(2.25) == 2.25
    assert _coerce_desk_signed_pct(True) is None
    assert _coerce_desk_signed_pct(False) is None
    assert _coerce_desk_signed_pct(math.nan) is None
    assert _coerce_desk_signed_pct(None) is None
    assert _coerce_desk_signed_pct("1.2") is None


def test_desk_share_pct_filter_keeps_live_tenth():
    """Live Breadth stored 83.3 while the pulse printed whole 83%."""
    fmt = backend.templates.env.filters["share_pct"]
    assert fmt(83.3) == "83.3%"
    assert fmt(80.0) == "80%"
    assert fmt(0.04) == "0.04%"
    assert fmt(True) == "n/a"
    assert fmt(None) == "n/a"
    delta = backend.templates.env.filters["share_delta_pp"]
    assert delta(3.3) == "+3.3"
    assert delta(-1.0) == "-1"
    assert delta(True) == "n/a"


def test_desk_signed_pct_filter_keeps_tiny_nonzero():
    """Holdings / trade percent must not print a tiny nonzero mark as ``-0.0%``."""
    fmt = backend.templates.env.filters["signed_pct"]
    assert fmt(-0.036985668053635) == "-0.04%"
    assert fmt(0.006) == "+0.01%"
    assert fmt(0.0) == "+0.0%"
    assert fmt(2.5) == "+2.5%"
    assert fmt(True) == "n/a"
    assert fmt(None) == "n/a"


def test_desk_chg_24h_pct_filter_keeps_rec_two_decimals():
    """Rec notes already named ETH ``+1.67%`` while leaders printed ``+1.7%``."""
    fmt = backend.templates.env.filters["chg_24h_pct"]
    assert fmt(1.666305442584501) == "+1.67%"
    assert fmt(1.3680030183218042) == "+1.37%"
    assert fmt(0.6968924562069663) == "+0.70%"
    assert fmt(0.6736792341330899) == "+0.67%"
    assert fmt(-0.036985668053635) == "-0.04%"
    assert fmt(0.006) == "+0.01%"
    assert fmt(0.0) == "+0.00%"
    assert fmt(True) == "n/a"
    assert fmt(None) == "n/a"


def test_desk_fund_and_crypto_24h_keep_tiny_nonzero(
    tmp_path: Path, monkeypatch
):
    """Scan report already named 4GLD ``-0.04%`` while Ideas printed ``-0.0%``."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setattr(backend, "API_KEY", "")
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-24T22:46:40Z",
                "crypto_leaders": [
                    {
                        "symbol": "BTC-USD",
                        "price": 48898.27,
                        "change_24h": 0.037,
                        "score": 17,
                    }
                ],
                "listed_funds": [
                    {
                        "symbol": "4GLD.DE",
                        "price": 108.11,
                        "daily_change_pct": -0.036985668053635,
                        "pct_from_high": -27.5,
                        "theme": "gold",
                    }
                ],
                "recommendations": [],
                "stock_breakouts": [],
            }
        )
    )
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    for path in ("/desk", "/desk/ideas", "/desk/screener"):
        html = client.get(path).text
        assert "+0.04% 24h" in html
        assert "+0.0% 24h" not in html
        assert "+0.00% 24h" not in html
    for path in ("/desk", "/desk/ideas", "/desk/screener"):
        html = client.get(path).text
        assert "-0.04% 24h" in html
        assert "-0.0% 24h" not in html
        assert "-0.00% 24h" not in html


def test_desk_crypto_and_fund_24h_keep_rec_two_decimals(
    tmp_path: Path, monkeypatch
):
    """Rec notes already named ETH ``+1.67%`` / SXR8 ``+0.70%`` while chips rounded."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setattr(backend, "API_KEY", "")
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-27T09:41:00Z",
                "crypto_leaders": [
                    {
                        "symbol": "ETH-USD",
                        "price": 1594.88,
                        "change_24h": 1.666305442584501,
                        "score": 13,
                    },
                    {
                        "symbol": "BTC-USD",
                        "price": 49758.39,
                        "change_24h": 1.3680030183218042,
                        "score": 13,
                    },
                ],
                "listed_funds": [
                    {
                        "symbol": "SXR8.DE",
                        "price": 742.70,
                        "daily_change_pct": 0.6968924562069663,
                        "pct_from_high": -1.67,
                        "theme": "US equity",
                    },
                    {
                        "symbol": "VWCE.DE",
                        "price": 170.36,
                        "daily_change_pct": 0.6736792341330899,
                        "pct_from_high": -2.07,
                        "theme": "world equity",
                    },
                ],
                "recommendations": [],
                "stock_breakouts": [],
            }
        )
    )
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    for path in ("/desk", "/desk/ideas", "/desk/screener"):
        html = client.get(path).text
        assert "+1.67% 24h" in html
        assert "+1.37% 24h" in html
        assert "+1.7% 24h" not in html
        assert "+1.4% 24h" not in html
    for path in ("/desk", "/desk/ideas", "/desk/screener"):
        html = client.get(path).text
        assert "+0.70% 24h" in html
        assert "+0.67% 24h" in html
        assert "+0.7% 24h" not in html
    breadth = client.get("/desk/breadth").text
    avg = breadth.split("Crypto avg 24h", 1)[1][:180]
    assert "+1.52%" in avg
    assert "+1.5%" not in avg.replace("+1.52%", "")


def test_desk_from_high_pct_filter_keeps_tiny_nonzero():
    """Live Visa ``-0.009%`` must not print as a flat ``-0.0%`` from high."""
    fmt = backend.templates.env.filters["from_high_pct"]
    assert fmt(-0.00893954631801623) == "-0.01%"
    assert fmt(0.006) == "+0.01%"
    assert fmt(0.0) == "+0.00%"
    assert fmt(-1.1517624121434575) == "-1.15%"
    assert fmt(-1.67) == "-1.67%"
    assert fmt(True) == "n/a"
    assert fmt(None) == "n/a"


def test_desk_breakout_from_high_keeps_tiny_nonzero(
    tmp_path: Path, monkeypatch
):
    """Scan report already named Visa ``-0.01%`` while Overview printed ``-0.0%``."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setattr(backend, "API_KEY", "")
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-24T23:46:40Z",
                "crypto_leaders": [],
                "listed_funds": [
                    {
                        "symbol": "4GLD.DE",
                        "price": 108.11,
                        "daily_change_pct": -0.04,
                        "pct_from_high": -0.0089,
                        "theme": "gold",
                    },
                    {
                        "symbol": "SXR8.DE",
                        "price": 742.70,
                        "daily_change_pct": 0.70,
                        "pct_from_high": -1.67,
                        "theme": "US equity",
                    },
                ],
                "recommendations": [],
                "stock_breakouts": [
                    {
                        "symbol": "V",
                        "sector": "payments",
                        "price": 447.41,
                        "pct_from_high": -0.00893954631801623,
                        "strength": "STRONG",
                    }
                ],
            }
        )
    )
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    for path in ("/desk", "/desk/ideas", "/desk/screener"):
        html = client.get(path).text
        assert "-0.01% from high" in html
        assert "-0.0% from high" not in html
        assert "-0.00% from high" not in html
        assert "-1.67% from high" in html
        assert "-1.7% from high" not in html
    for path in ("/desk", "/desk/ideas", "/desk/screener"):
        html = client.get(path).text
        assert "+0.70% 24h" in html
        assert "+0.7% 24h" not in html


def test_desk_from_high_exact_zero_matches_rec_sign(
    tmp_path: Path, monkeypatch
):
    """Live TMO rec ``+0.00% from 52w high`` cannot sit beside chip ``0.0%``."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setattr(backend, "API_KEY", "")
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-27T10:31:59Z",
                "crypto_leaders": [],
                "listed_funds": [],
                "recommendations": [
                    {
                        "symbol": "TMO",
                        "price": 728.27,
                        "reasoning": "STRONG breakout, +0.00% from 52w high",
                        "score": 40,
                    }
                ],
                "stock_breakouts": [
                    {
                        "symbol": "TMO",
                        "sector": "healthcare",
                        "price": 728.27,
                        "pct_from_high": 0.0,
                        "strength": "STRONG",
                    }
                ],
            }
        )
    )
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    for path in ("/desk", "/desk/ideas", "/desk/screener"):
        html = client.get(path).text
        assert "+0.00% from 52w high" in html
        assert "+0.00% from high" in html
        assert "0.0% from high" not in html.replace("+0.00% from high", "")


def test_desk_breakout_chips_speak_stored_24h(
    tmp_path: Path, monkeypatch
):
    """JSON stored MA ``1.80`` while breakout chips hid the day move."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setattr(backend, "API_KEY", "")
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-27T21:23:54Z",
                "crypto_leaders": [],
                "listed_funds": [],
                "recommendations": [
                    {
                        "symbol": "MA",
                        "asset_class": "stock",
                        "strategy": "breakout",
                        "price": 685.49,
                        "score": 40.0,
                        "pct_from_high": 0.0,
                        "change_24h": 1.7999019855354417,
                        "reasoning": "STRONG breakout, +0.00% from 52w high",
                    }
                ],
                "stock_breakouts": [
                    {
                        "symbol": "MA",
                        "sector": "payments",
                        "price": 685.49,
                        "pct_from_high": 0.0,
                        "daily_change_pct": 1.7999019855354417,
                        "strength": "STRONG",
                    },
                    {
                        "symbol": "DIS",
                        "sector": "entertainment",
                        "price": 136.27,
                        "pct_from_high": -0.2707845433255095,
                        "daily_change_pct": -0.036985668053635,
                        "strength": "STRONG",
                    },
                ],
            }
        )
    )
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    for path in ("/desk", "/desk/ideas", "/desk/screener"):
        html = client.get(path).text
        assert "+0.00% from 52w high · +1.80% 24h" in html
        assert "+1.80% 24h" in html
        assert "-0.04% 24h" in html
        assert "-0.0% 24h" not in html
    md = client.get("/opportunities_markdown").text
    assert "+1.80% 24h" in md


def test_desk_crypto_rec_why_speaks_leader_atr_stop(
    tmp_path: Path, monkeypatch
):
    """JSON stored ETH ``stop atr €1,474.99`` while rec why hid the stop."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setattr(backend, "API_KEY", "")
    archived = "stop atr €1,474.99 (−6.52%) · tgt +20% · R:R 3.1 (ok)"
    stop = (
        "stop atr €1,474.99 (-6.52%) · research tgt +20% · "
        "research R:R 3.1 (ok) · vs live TP +10% R:R 1.5 (thin) · "
        "RR 1 · inside live SL -10%"
    )
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-27T22:39:56Z",
                "crypto_leaders": [
                    {
                        "symbol": "ETH-USD",
                        "price": 1577.84,
                        "change_24h": 0.4238852327549902,
                        "volatility": 3.2592602047328474,
                        "score": 12.1,
                        "risk_note": archived,
                        "risk_rr": 3.1,
                        "risk_rr_ok": True,
                    }
                ],
                "listed_funds": [],
                "stock_breakouts": [],
                "recommendations": [
                    {
                        "rank": 1,
                        "symbol": "ETH-USD",
                        "asset_class": "crypto",
                        "strategy": "momentum",
                        "price": 1577.84,
                        "score": 12.1,
                        "change_24h": 0.4238852327549902,
                        "volatility": 3.2592602047328474,
                        "reasoning": "+0.42% 24h momentum, 3.26% volatility",
                    }
                ],
            }
        )
    )
    (arch / "opportunities_latest.txt").write_text(
        "PAPER SCAN OPPORTUNITY LIST\n"
        "Generated: 2026-12-27T22:39:56Z\n"
        "TOP RECOMMENDATIONS (Ranked by Opportunity Score)\n"
        "1      ETH-USD      crypto     momentum         12.1  €  1,577.84  "
        "+0.42% 24h momentum, 3.26% volatility\n"
        "End of Report\n",
        encoding="utf-8",
    )
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    for path in ("/desk", "/desk/ideas", "/desk/screener"):
        html = client.get(path).text
        assert "+0.42% 24h momentum, 3.26% volatility · " + stop in html
    screener = client.get("/desk/screener").text
    assert screener.count("+0.42% 24h momentum, 3.26% volatility · " + stop) == 1
    assert screener.count(stop) == 2
    md = client.get("/opportunities_markdown").text
    assert stop in md


def test_overview_scan_pulse_chips_speak_ideas_risk_notes(
    tmp_path: Path, monkeypatch
):
    """JSON stored sleeve stops while Overview chips hid Ideas risk notes."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setattr(backend, "API_KEY", "")
    crypto_archived = "stop atr €1,471.65 (−6.52%) · tgt +20% · R:R 3.1 (ok)"
    breakout_archived = "stop swing €33.47 (−3.18%) · tgt +20% · R:R 6.3 (ok)"
    crypto_stop = (
        "stop atr €1,471.65 (-6.52%) · research tgt +20% · "
        "research R:R 3.1 (ok) · vs live TP +10% R:R 1.5 (thin) · "
        "RR 1 · inside live SL -10%"
    )
    breakout_stop = (
        "stop swing €33.47 (-3.18%) · research tgt +20% · "
        "research R:R 6.3 (ok) · vs live TP +8% R:R 2.5 (ok) · "
        "designed RR 1.6 · inside live SL -5%"
    )
    fund_note = "risk n/a"
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-27T23:45:13Z",
                "crypto_leaders": [
                    {
                        "symbol": "ETH-USD",
                        "price": 1574.27,
                        "change_24h": -0.3153395599176836,
                        "volatility": 3.2592602047328474,
                        "score": 11.3,
                        "risk_note": crypto_archived,
                        "risk_pct": 6.518576864197367,
                    }
                ],
                "stock_breakouts": [
                    {
                        "symbol": "S",
                        "sector": "cloud",
                        "price": 34.57,
                        "pct_from_high": -1.2567837760639753,
                        "daily_change_pct": 0.7284382284382284,
                        "strength": "MODERATE",
                        "risk_note": breakout_archived,
                        "risk_pct": 3.18194966734163,
                    }
                ],
                "listed_funds": [
                    {
                        "symbol": "SXR8.DE",
                        "theme": "us_equity",
                        "price": 742.7,
                        "pct_from_high": -1.6682113067655115,
                        "daily_change_pct": 0.6968924562069663,
                        "score": 28.4,
                        "risk_note": "risk n/a (stop ≥ entry)",
                    }
                ],
                "recommendations": [],
            }
        )
    )
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    ideas = client.get("/desk/ideas").text
    overview_crypto = overview.split('id="overview-crypto-leaders-h"', 1)[1].split(
        'id="overview-breakouts-h"', 1
    )[0]
    overview_brk = overview.split('id="overview-breakouts-h"', 1)[1].split(
        'id="overview-funds-h"', 1
    )[0]
    overview_funds = overview.split('id="overview-funds-h"', 1)[1]
    ideas_crypto = ideas.split('id="ideas-crypto-leaders-h"', 1)[1].split(
        'id="ideas-breakouts-h"', 1
    )[0]
    ideas_brk = ideas.split('id="ideas-breakouts-h"', 1)[1].split(
        'id="ideas-funds-h"', 1
    )[0]
    ideas_funds = ideas.split('id="ideas-funds-h"', 1)[1]
    assert crypto_stop in overview_crypto
    assert crypto_stop in ideas_crypto
    assert breakout_stop in overview_brk
    assert breakout_stop in ideas_brk
    assert fund_note in overview_funds
    assert fund_note in ideas_funds


def test_held_screener_chips_speak_book_live_rr(
    tmp_path: Path, monkeypatch
):
    """Book RR thin cannot sit beside Screener research (ok) on a held fund."""
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    monkeypatch.setattr(backend, "API_KEY", "")
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1, "4GLD.DE": 1},
                "avg_buy_price": {"SXR8.DE": 726.28, "4GLD.DE": 111.79},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-29T00:00:00",
            }
        )
    )
    (tmp_path / "entry_times.json").write_text(
        json.dumps({"SXR8.DE": 1700000000.0, "4GLD.DE": 1700000000.0})
    )
    from stock_checker.atr_risk import heal_atr_risk_pct

    sxr8_archived = "stop atr €726.20 (−0.84%) · tgt +20% · R:R 23.8 (ok)"
    gold_archived = "stop atr €106.10 (−1.28%) · tgt +20% · R:R 15.6 (ok)"
    msft_archived = "stop swing €390.00 (−2.50%) · tgt +20% · R:R 8.0 (ok)"
    sxr8_note = heal_atr_risk_pct(
        sxr8_archived, entry=751.32, symbol="SXR8.DE"
    )
    gold_note = heal_atr_risk_pct(
        gold_archived, entry=107.48, symbol="4GLD.DE"
    )
    msft_note = heal_atr_risk_pct(msft_archived, entry=400.0, symbol="MSFT")
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    payload = {
        "scan_time": "2026-12-29T18:20:00Z",
        "crypto_leaders": [],
        "stock_breakouts": [
            {
                "symbol": "MSFT",
                "sector": "tech",
                "price": 400.0,
                "pct_from_high": -1.2,
                "strength": "MODERATE",
                "risk_note": msft_archived,
                "risk_pct": 2.5,
            }
        ],
        "listed_funds": [
            {
                "symbol": "SXR8.DE",
                "theme": "us_equity",
                "price": 751.32,
                "pct_from_high": -0.4,
                "daily_change_pct": 0.3,
                "score": 28.4,
                "risk_note": sxr8_archived,
                "risk_pct": 0.84,
            },
            {
                "symbol": "4GLD.DE",
                "theme": "metal",
                "price": 107.48,
                "pct_from_high": -1.1,
                "daily_change_pct": -0.2,
                "score": 22.1,
                "risk_note": gold_archived,
                "risk_pct": 1.28,
            },
        ],
        "recommendations": [
            {
                "rank": 1,
                "symbol": "SXR8.DE",
                "asset_class": "etf",
                "strategy": "fund",
                "price": 751.32,
                "score": 28.4,
                "reasoning": "US equity fund",
                "risk_note": sxr8_archived,
                "risk_pct": 0.84,
            }
        ],
    }
    (arch / "opportunities_latest.json").write_text(json.dumps(payload))
    report = (
        "PAPER SCAN OPPORTUNITY LIST\n"
        "Generated: 2026-12-29T18:20:00Z\n"
        "TOP RECOMMENDATIONS (Ranked by Opportunity Score)\n"
        "1      SXR8.DE      etf        fund             28.4  €    751.32  "
        "US equity fund · " + sxr8_archived + "\n"
        "LISTED FUNDS (ETF / metal ETC)\n"
        "SXR8.DE    US equity        €    751.32    +0.30%     -0.40%     28.4  "
        + sxr8_archived
        + "\n"
        "4GLD.DE    metal            €    107.48    -0.20%     -1.10%     22.1  "
        + gold_archived
        + "\n"
        "STOCK BREAKOUTS (Near 52-Week Highs)\n"
        "MSFT       tech             €    400.00     +0.10%      -1.20% MODERATE         40.0  "
        + msft_archived
        + "\n"
        "End of Report\n"
    )
    (arch / "opportunities_latest.txt").write_text(report, encoding="utf-8")
    (arch / "opportunities_20261229_182000.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )
    (arch / "opportunities_20261229_182000.txt").write_text(
        report, encoding="utf-8"
    )
    cache = tmp_path / "chart_bars"
    cache.mkdir(exist_ok=True)
    for sym, closes in (
        ("SXR8.DE", (726.28, 740.0)),
        ("4GLD.DE", (111.79, 109.0)),
        ("MSFT", (390.0, 400.0)),
    ):
        (cache / f"{sym}.json").write_text(
            json.dumps(
                {
                    "symbol": sym,
                    "interval": "1d",
                    "fetched_at": 9e12,
                    "points": [
                        {"t": "2026-12-27T00:00:00Z", "close": closes[0]},
                        {"t": "2026-12-28T00:00:00Z", "close": closes[1]},
                    ],
                }
            )
        )
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    held_sxr8 = sxr8_note + " · live RR thin"
    held_gold = gold_note + " · live RR ok"
    for path in ("/desk", "/desk/ideas", "/desk/screener"):
        html = client.get(path).text
        assert held_sxr8 in html
        assert held_gold in html
        assert msft_note in html
        assert msft_note + " · live RR" not in html
    md = client.get("/opportunities_markdown").text
    assert held_sxr8 in md
    assert held_gold in md
    assert msft_note in md
    log = client.get("/desk/scan-log/2026-12-29")
    assert log.status_code == 200
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if today == "2026-12-29":
        assert held_sxr8 in log.text
        assert held_gold in log.text
        assert msft_note + " · live RR" not in log.text
    else:
        assert sxr8_note in log.text
        assert gold_note in log.text
        assert sxr8_note + " · live RR" not in log.text
        assert gold_note + " · live RR" not in log.text
    overview = client.get("/desk").text
    overview_holds = overview.split('id="hold-h"', 1)[1].split("</section>", 1)[0]
    book = client.get("/desk/book").text
    book_holds = book.split('id="hold-h"', 1)[1].split("</section>", 1)[0]
    assert "live RR thin" in overview_holds
    assert "live RR ok" in overview_holds
    assert "live RR thin" in book_holds
    assert "live RR ok" in book_holds
    assert "MSFT" not in overview_holds
    stuck = overview.split('class="marks stuck"', 1)[1].split("</p>", 1)[0]
    assert "4GLD.DE" in stuck
    assert "live RR ok" in stuck
    glance = client.get("/desk/api/charts").json()["stuck_capital_glance"]["line"]
    assert "4GLD.DE" in glance
    assert "live RR ok" in glance
    conc = client.get("/desk/api/charts").json()["concentration_glance"]["line"]
    assert "SXR8.DE" in conc or "4GLD.DE" in conc
    assert "live RR" in conc
    overview_conc = overview.split("Concentration", 1)[1].split("Listed fund", 1)[0]
    assert "live RR" in overview_conc
    overview_risk = overview.split("Book risk", 1)[1].split("Full book", 1)[0]
    assert "live RR" in overview_risk
    charts_risk = client.get("/desk/api/charts").json()["book_risk_glance"]["line"]
    assert "live RR" in charts_risk
    book_risk_note = book.split('class="risk-note"', 1)[1].split("</p>", 1)[0]
    assert "live RR" in book_risk_note
    book_largest = book.split(">Largest<", 1)[1].split("</li>", 1)[0]
    assert "live RR" in book_largest
    book_leader = book.split(">Leader<", 1)[1].split("</li>", 1)[0]
    assert "live RR" in book_leader
    # Today's UTC scan-log keeps live glance RR. An older day stays scan-state.
    if datetime.now(timezone.utc).strftime("%Y-%m-%d") == "2026-12-29":
        assert "live RR ok" in log.text
    else:
        log_risk = log.text.split('id="scan-log-book-risk-h"', 1)[1].split(
            "</section>", 1
        )[0]
        log_conc = log.text.split('id="scan-log-conc-h"', 1)[1].split(
            "</section>", 1
        )[0]
        assert "live RR" not in log_risk
        assert "live RR" not in log_conc
        if 'id="scan-log-fund-overlap-h"' in log.text:
            log_funds = log.text.split(
                'id="scan-log-fund-overlap-h"', 1
            )[1].split("</section>", 1)[0]
            assert "live RR" not in log_funds
        if 'id="scan-log-crypto-h"' in log.text:
            log_crypto = log.text.split(
                'id="scan-log-crypto-h"', 1
            )[1].split("</section>", 1)[0]
            assert "live RR" not in log_crypto
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    bands = {
        str(row.get("symbol")): row.get("live_rr_bit")
        for row in snap.get("holdings") or []
    }
    assert bands.get("SXR8.DE") == "live RR thin"
    assert bands.get("4GLD.DE") == "live RR ok"
    table = {row.get("symbol"): row for row in client.get("/portfolio_table").json()}
    assert table["SXR8.DE"]["live_rr"] == "live RR thin"
    assert table["4GLD.DE"]["live_rr"] == "live RR ok"
    charts = client.get("/desk/api/charts").json()
    alloc = {row.get("symbol"): row for row in charts.get("allocation") or []}
    assert alloc["SXR8.DE"]["live_rr_bit"] == "live RR thin"
    assert alloc["4GLD.DE"]["live_rr_bit"] == "live RR ok"
    assert alloc["CASH"]["live_rr_bit"] == ""
    from_buy = {row.get("symbol"): row for row in charts.get("from_buy") or []}
    assert from_buy["SXR8.DE"]["live_rr_bit"] == "live RR thin"
    assert from_buy["4GLD.DE"]["live_rr_bit"] == "live RR ok"
    prices = {row.get("symbol"): row for row in charts.get("prices") or []}
    assert prices["SXR8.DE"]["live_rr_bit"] == "live RR thin"
    assert prices["4GLD.DE"]["live_rr_bit"] == "live RR ok"
    assert prices["MSFT"]["live_rr_bit"] == ""


def test_today_scan_log_rec_tables_speak_book_live_rr(
    tmp_path: Path, monkeypatch
):
    """Today's scan-log rec tables cannot hide Screener live RR thin."""
    from datetime import timedelta

    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    monkeypatch.setattr(backend, "API_KEY", "")
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1, "4GLD.DE": 1},
                "avg_buy_price": {"SXR8.DE": 726.28, "4GLD.DE": 111.79},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (tmp_path / "entry_times.json").write_text(
        json.dumps({"SXR8.DE": 1700000000.0, "4GLD.DE": 1700000000.0})
    )
    from stock_checker.atr_risk import heal_atr_risk_pct

    sxr8_archived = "stop atr €726.20 (−0.84%) · tgt +20% · R:R 23.8 (ok)"
    gold_archived = "stop atr €106.10 (−1.28%) · tgt +20% · R:R 15.6 (ok)"
    msft_archived = "stop swing €390.00 (−2.50%) · tgt +20% · R:R 8.0 (ok)"
    sxr8_note = heal_atr_risk_pct(
        sxr8_archived, entry=751.32, symbol="SXR8.DE"
    )
    gold_note = heal_atr_risk_pct(
        gold_archived, entry=107.48, symbol="4GLD.DE"
    )
    msft_note = heal_atr_risk_pct(msft_archived, entry=400.0, symbol="MSFT")
    today = datetime.now(timezone.utc)
    day = today.strftime("%Y-%m-%d")
    stamp = today.strftime("%Y%m%d_%H%M%S")
    yday = today - timedelta(days=1)
    yday_key = yday.strftime("%Y-%m-%d")
    yday_stamp = yday.strftime("%Y%m%d_182000")
    payload = {
        "scan_time": today.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "crypto_leaders": [],
        "stock_breakouts": [
            {
                "symbol": "MSFT",
                "sector": "tech",
                "price": 400.0,
                "pct_from_high": -1.2,
                "strength": "MODERATE",
                "risk_note": msft_archived,
                "risk_pct": 2.5,
            }
        ],
        "listed_funds": [
            {
                "symbol": "SXR8.DE",
                "theme": "us_equity",
                "price": 751.32,
                "pct_from_high": -0.4,
                "daily_change_pct": 0.3,
                "score": 28.4,
                "risk_note": sxr8_archived,
                "risk_pct": 0.84,
            },
            {
                "symbol": "4GLD.DE",
                "theme": "metal",
                "price": 107.48,
                "pct_from_high": -1.1,
                "daily_change_pct": -0.2,
                "score": 22.1,
                "risk_note": gold_archived,
                "risk_pct": 1.28,
            },
        ],
        "recommendations": [
            {
                "rank": 1,
                "symbol": "SXR8.DE",
                "asset_class": "etf",
                "strategy": "fund",
                "price": 751.32,
                "score": 28.4,
                "reasoning": "US equity fund",
                "risk_note": sxr8_archived,
                "risk_pct": 0.84,
            }
        ],
    }
    report = (
        "PAPER SCAN OPPORTUNITY LIST\n"
        f"Generated: {payload['scan_time']}\n"
        "TOP RECOMMENDATIONS (Ranked by Opportunity Score)\n"
        "1      SXR8.DE      etf        fund             28.4  €    751.32  "
        "US equity fund · " + sxr8_archived + "\n"
        "LISTED FUNDS (ETF / metal ETC)\n"
        "SXR8.DE    US equity        €    751.32    +0.30%     -0.40%     28.4  "
        + sxr8_archived
        + "\n"
        "4GLD.DE    metal            €    107.48    -0.20%     -1.10%     22.1  "
        + gold_archived
        + "\n"
        "STOCK BREAKOUTS (Near 52-Week Highs)\n"
        "MSFT       tech             €    400.00     +0.10%      -1.20% MODERATE         40.0  "
        + msft_archived
        + "\n"
        "End of Report\n"
    )
    y_payload = dict(payload)
    y_payload["scan_time"] = yday.strftime("%Y-%m-%dT18:20:00Z")
    y_report = report.replace(str(payload["scan_time"]), str(y_payload["scan_time"]))
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(json.dumps(payload))
    (arch / "opportunities_latest.txt").write_text(report, encoding="utf-8")
    (arch / f"opportunities_{stamp}.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )
    (arch / f"opportunities_{stamp}.txt").write_text(report, encoding="utf-8")
    (arch / f"opportunities_{yday_stamp}.json").write_text(
        json.dumps(y_payload), encoding="utf-8"
    )
    (arch / f"opportunities_{yday_stamp}.txt").write_text(
        y_report, encoding="utf-8"
    )
    cache = tmp_path / "chart_bars"
    cache.mkdir(exist_ok=True)
    for sym, closes in (
        ("SXR8.DE", (726.28, 740.0)),
        ("4GLD.DE", (111.79, 109.0)),
        ("MSFT", (390.0, 400.0)),
    ):
        (cache / f"{sym}.json").write_text(
            json.dumps(
                {
                    "symbol": sym,
                    "interval": "1d",
                    "fetched_at": 9e12,
                    "points": [
                        {"t": "2026-12-27T00:00:00Z", "close": closes[0]},
                        {"t": "2026-12-28T00:00:00Z", "close": closes[1]},
                    ],
                }
            )
        )
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    held_sxr8 = sxr8_note + " · live RR thin"
    held_gold = gold_note + " · live RR ok"
    today_log = client.get(f"/desk/scan-log/{day}")
    assert today_log.status_code == 200
    assert held_sxr8 in today_log.text
    assert held_gold in today_log.text
    assert msft_note in today_log.text
    assert msft_note + " · live RR" not in today_log.text
    y_log = client.get(f"/desk/scan-log/{yday_key}")
    assert y_log.status_code == 200
    assert sxr8_note in y_log.text
    assert gold_note in y_log.text
    assert sxr8_note + " · live RR" not in y_log.text
    assert gold_note + " · live RR" not in y_log.text


def test_held_live_rr_bit_stays_silent_when_unmarked():
    """A cost-only holding must not invent live RR thin beside last n/a."""
    from openbb_backend.desk import held_live_rr_bit

    assert (
        held_live_rr_bit(
            {
                "symbol": "SXR8.DE",
                "marked": True,
                "unrealized_pct": 3.45,
                "kind": "stock",
            }
        )
        == "live RR thin"
    )
    assert (
        held_live_rr_bit(
            {
                "symbol": "SXR8.DE",
                "marked": False,
                "unrealized_pct": None,
                "kind": "stock",
            }
        )
        == ""
    )
    assert held_live_rr_bit(None) == ""


def test_portfolio_markdown_speaks_book_live_rr(
    tmp_path: Path, monkeypatch
):
    """Paper Holdings already printed live RR thin. Summary cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1, "4GLD.DE": 1, "MSFT": 1},
                "avg_buy_price": {
                    "SXR8.DE": 726.28,
                    "4GLD.DE": 111.79,
                    "MSFT": 400.0,
                },
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "listed_funds": [
                    {"symbol": "SXR8.DE", "price": 751.32, "score": 28.4},
                    {"symbol": "4GLD.DE", "price": 107.48, "score": 22.1},
                ],
                "stock_breakouts": [],
                "recommendations": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    md = client.get("/portfolio_markdown").text
    table = {
        row.get("symbol"): row for row in client.get("/portfolio_table").json()
    }
    assert table["SXR8.DE"]["live_rr"] == "live RR thin"
    assert table["4GLD.DE"]["live_rr"] == "live RR ok"
    assert table["MSFT"]["live_rr"] is None
    assert (
        "**Live RR:** SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in md
    )
    assert "MSFT · live RR" not in md
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    cost_md = client.get("/portfolio_markdown").text
    assert "**Live RR:**" not in cost_md
    assert "**Holdings (cost basis):**" in cost_md


def test_trades_table_speaks_book_live_rr(tmp_path: Path, monkeypatch):
    """Paper Holdings already printed live RR thin. Fills cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1, "4GLD.DE": 1, "MSFT": 1},
                "avg_buy_price": {
                    "SXR8.DE": 726.28,
                    "4GLD.DE": 111.79,
                    "MSFT": 400.0,
                },
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-12-30 10:00:00",
                "type": "BUY",
                "symbol": "SXR8.DE",
                "quantity": 1,
                "price": 726.28,
                "commission": 1.82,
            }
        )
        + "\n"
    )
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "listed_funds": [
                    {"symbol": "SXR8.DE", "price": 751.32, "score": 28.4},
                    {"symbol": "4GLD.DE", "price": 107.48, "score": 22.1},
                ],
                "stock_breakouts": [],
                "recommendations": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    table = {
        row.get("symbol"): row for row in client.get("/portfolio_table").json()
    }
    fills = client.get("/trades_table").json()
    assert table["SXR8.DE"]["live_rr"] == "live RR thin"
    assert table["4GLD.DE"]["live_rr"] == "live RR ok"
    assert table["MSFT"]["live_rr"] is None
    live_rows = [
        row
        for row in fills
        if str(row.get("symbol") or "").startswith("Live RR ·")
    ]
    assert live_rows
    assert live_rows[0]["fill_ok"] is False
    assert (
        live_rows[0]["symbol"]
        == "Live RR · SXR8.DE · live RR thin · 4GLD.DE · live RR ok"
    )
    assert "MSFT · live RR" not in str(live_rows[0]["symbol"])
    fill = next(row for row in fills if row.get("symbol") == "SXR8.DE")
    assert fill["fill_ok"] is True
    assert "live RR" not in str(fill.get("symbol") or "")
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    cost_fills = client.get("/trades_table").json()
    assert all(
        not str(row.get("symbol") or "").startswith("Live RR ·")
        for row in cost_fills
    )


def test_health_speaks_book_live_rr(tmp_path: Path, monkeypatch):
    """Paper Holdings already printed live RR thin. /health cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1, "4GLD.DE": 1, "MSFT": 1},
                "avg_buy_price": {
                    "SXR8.DE": 726.28,
                    "4GLD.DE": 111.79,
                    "MSFT": 400.0,
                },
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "listed_funds": [
                    {"symbol": "SXR8.DE", "price": 751.32, "score": 28.4},
                    {"symbol": "4GLD.DE", "price": 107.48, "score": 22.1},
                ],
                "stock_breakouts": [],
                "recommendations": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    md = client.get("/portfolio_markdown").text
    health = client.get("/health").json()
    assert (
        "**Live RR:** SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in md
    )
    assert health["ok"] is True
    assert health["live_rr_ready"] is True
    assert health["live_rr"] == "SXR8.DE · live RR thin · 4GLD.DE · live RR ok"
    assert "MSFT · live RR" not in health["live_rr"]
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    cost_health = client.get("/health").json()
    assert cost_health["ok"] is True
    assert cost_health["live_rr_ready"] is False
    assert cost_health["live_rr"] == ""


def test_opportunities_markdown_speaks_book_live_rr(
    tmp_path: Path, monkeypatch
):
    """Portfolio markdown already printed live RR thin. Opportunities cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1, "4GLD.DE": 1, "MSFT": 1},
                "avg_buy_price": {
                    "SXR8.DE": 726.28,
                    "4GLD.DE": 111.79,
                    "MSFT": 400.0,
                },
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "listed_funds": [
                    {"symbol": "SXR8.DE", "price": 751.32, "score": 28.4},
                    {"symbol": "4GLD.DE", "price": 107.48, "score": 22.1},
                ],
                "stock_breakouts": [
                    {"symbol": "EXTR", "price": 34.62, "score": 39.7},
                ],
                "recommendations": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    md = client.get("/portfolio_markdown").text
    opp = client.get("/opportunities_markdown").text
    assert (
        "**Live RR:** SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in md
    )
    assert (
        "**Live RR:** SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in opp
    )
    assert "MSFT · live RR" not in opp
    # Held names off today's recs still speak on the header.
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "listed_funds": [
                    {"symbol": "SXR8.DE", "price": 751.32, "score": 28.4},
                    {"symbol": "4GLD.DE", "price": 107.48, "score": 22.1},
                ],
                "stock_breakouts": [
                    {"symbol": "EXTR", "price": 34.62, "score": 39.7},
                ],
                "recommendations": [
                    {"symbol": "EXTR", "price": 34.62, "score": 39.7},
                ],
            }
        )
    )
    dropped = client.get("/opportunities_markdown").text
    assert (
        "**Live RR:** SXR8.DE · live RR thin · 4GLD.DE · live RR ok"
        in dropped
    )


def test_desk_api_speaks_book_live_rr(tmp_path: Path, monkeypatch):
    """/health already printed live RR thin. /desk/api cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1, "4GLD.DE": 1, "MSFT": 1},
                "avg_buy_price": {
                    "SXR8.DE": 726.28,
                    "4GLD.DE": 111.79,
                    "MSFT": 400.0,
                },
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "listed_funds": [
                    {"symbol": "SXR8.DE", "price": 751.32, "score": 28.4},
                    {"symbol": "4GLD.DE", "price": 107.48, "score": 22.1},
                ],
                "stock_breakouts": [],
                "recommendations": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    health = client.get("/health").json()
    snap = client.get("/desk/api").json()
    assert health["live_rr"] == "SXR8.DE · live RR thin · 4GLD.DE · live RR ok"
    assert snap["live_rr_ready"] is True
    assert snap["live_rr"] == health["live_rr"]
    assert "MSFT · live RR" not in snap["live_rr"]
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    cost_snap = client.get("/desk/api").json()
    assert cost_snap["live_rr_ready"] is False
    assert cost_snap["live_rr"] == ""
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    cost_opp = client.get("/opportunities_markdown").text
    assert "**Live RR:**" not in cost_opp


def test_desk_charts_api_speaks_book_live_rr(tmp_path: Path, monkeypatch):
    """/desk/api already printed live RR thin. Charts JSON cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1, "4GLD.DE": 1, "MSFT": 1},
                "avg_buy_price": {
                    "SXR8.DE": 726.28,
                    "4GLD.DE": 111.79,
                    "MSFT": 400.0,
                },
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "listed_funds": [
                    {"symbol": "SXR8.DE", "price": 751.32, "score": 28.4},
                    {"symbol": "4GLD.DE", "price": 107.48, "score": 22.1},
                ],
                "stock_breakouts": [],
                "recommendations": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    snap = client.get("/desk/api").json()
    charts = client.get("/desk/api/charts").json()
    assert snap["live_rr"] == "SXR8.DE · live RR thin · 4GLD.DE · live RR ok"
    assert charts["live_rr_ready"] is True
    assert charts["live_rr"] == snap["live_rr"]
    assert "MSFT · live RR" not in charts["live_rr"]
    alloc = {row.get("symbol"): row for row in charts.get("allocation") or []}
    assert alloc["SXR8.DE"]["live_rr_bit"] == "live RR thin"
    assert alloc["CASH"]["live_rr_bit"] == ""
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    cost_charts = client.get("/desk/api/charts").json()
    assert cost_charts["live_rr_ready"] is False
    assert cost_charts["live_rr"] == ""


def test_desk_charts_page_speaks_snapshot_live_rr(tmp_path: Path, monkeypatch):
    """/desk/api/charts already printed live RR thin. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1, "4GLD.DE": 1, "MSFT": 1},
                "avg_buy_price": {
                    "SXR8.DE": 726.28,
                    "4GLD.DE": 111.79,
                    "MSFT": 400.0,
                },
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "listed_funds": [
                    {"symbol": "SXR8.DE", "price": 751.32, "score": 28.4},
                    {"symbol": "4GLD.DE", "price": 107.48, "score": 22.1},
                ],
                "stock_breakouts": [],
                "recommendations": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    charts = client.get("/desk/api/charts").json()
    page = client.get("/desk/charts").text
    assert charts["live_rr"] == "SXR8.DE · live RR thin · 4GLD.DE · live RR ok"
    assert 'id="charts-live-rr"' in page
    assert "Live RR · SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in page
    assert "MSFT · live RR" not in page
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert "function renderLiveRrGlance(" in charts_js
    assert "payload.live_rr" in charts_js
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    cost_page = client.get("/desk/charts").text
    assert "Live RR ·" not in cost_page
    assert "live RR thin" not in cost_page


def test_desk_charts_page_speaks_window_a_close_honesty(
    tmp_path: Path, monkeypatch
):
    """Overview already printed Window A Close honesty. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1},
                "avg_buy_price": {"SXR8.DE": 726.28},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "trader_config.json").write_text(
        json.dumps(
            {
                "promote_experiment_strategy": False,
                "max_positions": 5,
                "min_hold_hours": 24,
                "fee_preset": "revolut_standard",
                "regime_gate": False,
                "rs_gate": True,
                "breadth_gate": False,
                "ai_mode": "validate",
                "ai_multi_role": False,
            }
        )
    )
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    glance = api["promote_ab_glance"]
    assert glance["ready"] is True
    assert "promote-ab-glance" in overview
    assert 'id="charts-promote-ab-h"' in charts
    assert "promote-ab-glance" in charts
    body = glance.get("summary_line") or glance.get("line") or ""
    assert body
    assert body in overview
    assert body in charts
    honesty = glance.get("honesty_line") or ""
    if honesty:
        assert "Close honesty" in overview
        assert "Close honesty" in charts
        assert honesty in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.promote-ab-glance")' in charts_js


def test_desk_charts_page_speaks_book_learn_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed leftover after fees. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "learn"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10_000,
                "cash": 10_030,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 20,
            }
        )
    )
    (data / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-07-26 10:00:00",
                "type": "BUY",
                "symbol": "SPY",
                "quantity": 1.0,
                "price": 100.0,
                "commission": 10.0,
            }
        )
        + "\n"
        + json.dumps(
            {
                "timestamp": "2026-07-28 10:00:00",
                "type": "SELL",
                "symbol": "SPY",
                "quantity": 1.0,
                "price": 110.0,
                "commission": 10.0,
                "profit_loss": 10.0,
                "exit_reason": "tp",
            }
        )
        + "\n"
    )
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    glance = api["book_learn_glance"]
    assert glance["ready"] is True
    line = glance.get("line") or ""
    assert "leftover €-10.00" in line
    assert "book-learn-glance" in overview
    assert 'id="charts-learn-h"' in charts
    assert "book-learn-glance" in charts
    assert line in overview
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.book-learn-glance")' in charts_js
    (data / "trades.jsonl").write_text("")
    quiet = client.get("/desk/charts").text
    assert "book-learn-glance" not in quiet
    assert "leftover €-10.00" not in quiet


def test_desk_charts_page_speaks_book_risk_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed slots/posture. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1},
                "avg_buy_price": {"SXR8.DE": 726.28},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    glance = api["book_risk_glance"]
    assert glance["ready"] is True
    line = glance.get("line") or ""
    assert line
    assert "book-risk-glance" in overview
    assert 'id="charts-book-risk-h"' in charts
    assert "book-risk-glance" in charts
    assert line in overview
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.book-risk-glance")' in charts_js


def test_desk_charts_page_speaks_conc_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed largest-name Conc. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1},
                "avg_buy_price": {"SXR8.DE": 726.28},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    glance = api["concentration_glance"]
    assert glance["ready"] is True
    line = glance.get("line") or ""
    assert line
    assert "concentration-glance" in overview
    assert 'id="charts-conc-h"' in charts
    assert "concentration-glance" in charts
    assert line in overview
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.concentration-glance")' in charts_js


def test_desk_charts_page_speaks_mark_coverage_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Screener already printed Marks. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1},
                "avg_buy_price": {"SXR8.DE": 726.28},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    screener = client.get("/desk/screener").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    glance = api["mark_coverage"]
    assert glance["ready"] is True
    line = glance.get("bit_core") or glance.get("line") or glance.get("bit") or ""
    assert line
    assert "price coverage" in line
    assert "mark-coverage-glance" in screener
    assert 'id="charts-marks-h"' in charts
    assert "mark-coverage-glance" in charts
    assert line in screener
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.mark-coverage-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setenv("DATA_DIR", str(quiet))
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_ready = quiet_api["mark_coverage"]["ready"] is True
    assert ("mark-coverage-glance" in quiet_charts) is quiet_ready
    assert ("charts-marks-h" in quiet_charts) is quiet_ready


def test_desk_charts_page_speaks_price_bars_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Charts JSON already printed aging/stale bars. HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1},
                "avg_buy_price": {"SXR8.DE": 726.28},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    cache = data / "chart_bars"
    cache.mkdir()
    (cache / "SXR8.DE.json").write_text(
        json.dumps(
            {
                "symbol": "SXR8.DE",
                "interval": "1d",
                "fetched_at": 1,
                "points": [
                    {"t": "2026-11-01T00:00:00Z", "close": 700.0},
                    {"t": "2026-11-02T00:00:00Z", "close": 710.0},
                ],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api/charts").json()
    glance = api["price_bars_glance"]
    assert glance["ready"] is True
    line = glance.get("line") or glance.get("bit_core") or glance.get("bit") or ""
    assert line
    assert "stale" in line
    assert 'id="charts-price-bars-h"' in charts
    assert "price-bars-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.price-bars-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setenv("DATA_DIR", str(quiet))
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api/charts").json()
    quiet_ready = quiet_api["price_bars_glance"]["ready"] is True
    assert ("price-bars-glance" in quiet_charts) is quiet_ready
    assert ("charts-price-bars-h" in quiet_charts) is quiet_ready


def test_desk_overview_page_speaks_price_bars_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Charts already printed aging/stale bars. Overview HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    monkeypatch.setenv("DATA_DIR", str(data))
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1},
                "avg_buy_price": {"SXR8.DE": 726.28},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    cache = data / "chart_bars"
    cache.mkdir()
    (cache / "SXR8.DE.json").write_text(
        json.dumps(
            {
                "symbol": "SXR8.DE",
                "interval": "1d",
                "fetched_at": 1,
                "points": [
                    {"t": "2026-11-01T00:00:00Z", "close": 700.0},
                    {"t": "2026-11-02T00:00:00Z", "close": 710.0},
                ],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api/charts").json()
    glance = api["price_bars_glance"]
    assert glance["ready"] is True
    line = glance.get("line") or glance.get("bit_core") or glance.get("bit") or ""
    assert line
    assert "stale" in line
    assert 'id="overview-price-bars-h"' in overview
    assert "price-bars-glance" in overview
    assert line in overview
    assert line in charts

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setenv("DATA_DIR", str(quiet))
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_overview = TestClient(backend.app).get("/desk").text
    quiet_api = TestClient(backend.app).get("/desk/api/charts").json()
    quiet_ready = quiet_api["price_bars_glance"]["ready"] is True
    assert ("price-bars-glance" in quiet_overview) is quiet_ready
    assert ("overview-price-bars-h" in quiet_overview) is quiet_ready


def test_desk_overview_page_speaks_scan_coverage_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Charts already printed live scan / cycle. Overview first paint cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
                "stock_scan_pulse": {"stock_scan_batch": 1, "stock_scan_n": 1},
            }
        )
    )
    (data / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {
                    "AAPL": {"sector": "technology"},
                    "MSFT": {"sector": "technology"},
                    "SPY": {"sector": "etf"},
                }
            }
        )
    )
    (data / "scanned_symbols.json").write_text(
        json.dumps({"AAPL": {"source": "discovery"}, "SPY": {"source": "listed_fund"}})
    )
    (data / "stock_scan_history.json").write_text(
        json.dumps({"scanned": {"AAPL": "t"}, "last_full_cycle": "2026-12-20T04:05:00"})
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    cov = api.get("scan_coverage_line") or ""
    cycle = api.get("scan_cycle_line") or ""
    report = charts_api.get("scan_report_coverage") or ""
    assert cov
    assert "live scan" in cov
    assert report
    assert 'class="sub scan-coverage"' in overview
    assert report in overview
    assert report in charts
    if cycle and cycle not in ("universe missing", "universe unreadable"):
        assert cycle in overview

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_overview = TestClient(backend.app).get("/desk").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_line = (quiet_api.get("scan_coverage_line") or "").strip()
    # Missing universe is named, not a silent completed cycle.
    assert quiet_line
    assert 'class="sub scan-coverage"' in quiet_overview
    assert quiet_line in quiet_overview


def test_desk_overview_page_speaks_screener_counts_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Charts already printed unique/dup shares. Overview first paint cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "recommendations": [
                    {"symbol": "AAA"},
                    {"symbol": "BBB"},
                    {"symbol": "CCC"},
                ],
                "crypto_leaders": [{"symbol": "AAA"}],
                "stock_breakouts": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    core = (api.get("screener_counts") or {}).get("weight_core") or ""
    lean = (api.get("screener_counts") or {}).get("weight_lean") or ""
    assert core
    assert "unique" in core
    assert "dup" in core
    assert core == (charts_api.get("screener_counts") or {}).get("weight_core")
    assert 'id="overview-screener-counts-h"' in overview
    assert "screener-counts-glance" in overview
    assert core in overview
    assert core in charts
    if lean:
        assert lean in overview
        assert "screener-weight-lean" in overview

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setenv("DATA_DIR", str(quiet))
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_overview = TestClient(backend.app).get("/desk").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_counts = quiet_api.get("screener_counts") or {}
    quiet_core = (
        quiet_counts.get("weight_core")
        if isinstance(quiet_counts.get("weight_core"), str)
        else ""
    )
    quiet_lean = (
        quiet_counts.get("weight_lean")
        if isinstance(quiet_counts.get("weight_lean"), str)
        else ""
    )
    quiet_ready = bool((quiet_core and quiet_core != "row slots") or quiet_lean)
    # Missing artifact stays silent — row slots is not a completed unique census.
    assert ("screener-counts-glance" in quiet_overview) is quiet_ready
    assert ("overview-screener-counts-h" in quiet_overview) is quiet_ready
    if not quiet_ready:
        assert quiet_core in ("", "row slots")


def test_desk_overview_page_speaks_mark_coverage_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Charts already printed Marks. Overview first paint cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1},
                "avg_buy_price": {"SXR8.DE": 726.28},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    glance = api["mark_coverage"]
    assert glance["ready"] is True
    line = glance.get("bit_core") or glance.get("line") or glance.get("bit") or ""
    assert line
    assert "price coverage" in line
    assert 'id="overview-marks-h"' in overview
    assert "mark-coverage-glance" in overview
    assert line in overview
    assert line in charts
    lean = glance.get("out_mix_lean_line") or ""
    if lean:
        assert lean in overview
        assert "mark-coverage-out-mix-lean" in overview

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setenv("DATA_DIR", str(quiet))
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_overview = TestClient(backend.app).get("/desk").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_ready = quiet_api["mark_coverage"]["ready"] is True
    # Empty books stay quiet — a silent first paint is not a completed mark census.
    assert ("mark-coverage-glance" in quiet_overview) is quiet_ready
    assert ("overview-marks-h" in quiet_overview) is quiet_ready


def test_desk_book_page_speaks_mark_coverage_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed Marks. Book first paint cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1},
                "avg_buy_price": {"SXR8.DE": 726.28},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    book = client.get("/desk/book").text
    overview = client.get("/desk").text
    api = client.get("/desk/api").json()
    glance = api["mark_coverage"]
    assert glance["ready"] is True
    line = glance.get("bit_core") or glance.get("line") or glance.get("bit") or ""
    assert line
    assert "price coverage" in line
    assert 'id="book-marks-h"' in book
    assert "mark-coverage-glance" in book
    assert line in book
    assert line in overview
    lean = glance.get("out_mix_lean_line") or ""
    if lean:
        assert lean in book
        assert "mark-coverage-out-mix-lean" in book

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setenv("DATA_DIR", str(quiet))
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_book = TestClient(backend.app).get("/desk/book").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_ready = quiet_api["mark_coverage"]["ready"] is True
    # Empty books stay quiet — a silent first paint is not a completed mark census.
    assert ("mark-coverage-glance" in quiet_book) is quiet_ready
    assert ("book-marks-h" in quiet_book) is quiet_ready


def test_desk_charts_page_speaks_ledger_health_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed Ledger health. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1},
                "avg_buy_price": {"SXR8.DE": 726.28},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    glance = api["ledger_health"]
    assert glance["ready"] is True
    line = glance.get("line") or glance.get("bit") or ""
    assert line
    assert "ledger-health-glance" in overview
    assert 'id="charts-ledger-h"' in charts
    assert "ledger-health-glance" in charts
    assert line in overview
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.ledger-health-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    monkeypatch.setenv("DATA_DIR", str(quiet))
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_ready = quiet_api["ledger_health"]["ready"] is True
    assert ("ledger-health-glance" in quiet_charts) is quiet_ready
    assert ("charts-ledger-h" in quiet_charts) is quiet_ready


def test_desk_charts_page_speaks_pretrade_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Book already printed Pre-trade. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1},
                "avg_buy_price": {"SXR8.DE": 726.28},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    book = client.get("/desk/book").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    glance = api["pretrade_glance"]
    assert glance["ready"] is True
    level = glance.get("level") or ""
    notes = "; ".join(glance.get("notes") or []) or (glance.get("line") or "")
    assert level
    assert notes
    assert "pretrade-glance" in book
    assert 'id="charts-pretrade-h"' in charts
    assert "pretrade-glance" in charts
    assert level in book
    assert level in charts
    assert notes in book
    assert notes in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.pretrade-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setenv("DATA_DIR", str(quiet))
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_ready = quiet_api["pretrade_glance"]["ready"] is True
    assert ("pretrade-glance" in quiet_charts) is quiet_ready
    assert ("charts-pretrade-h" in quiet_charts) is quiet_ready


def test_desk_charts_page_speaks_next_buy_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Book already printed next-buy size. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1},
                "avg_buy_price": {"SXR8.DE": 726.28},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    book = client.get("/desk/book").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    glance = api["next_buy_glance"]
    assert glance["ready"] is True
    line = glance.get("line") or ""
    assert line
    assert "next-buy-glance" in book
    assert 'id="charts-size-h"' in charts
    assert "next-buy-glance" in charts
    assert line in book
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.next-buy-glance")' in charts_js


def test_desk_charts_page_speaks_stuck_capital_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed stuck capital. Charts HTML cannot stay silent."""
    import time

    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    now = 1_700_000_000.0
    monkeypatch.setattr(time, "time", lambda: now)
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"EXPE": 10},
                "avg_buy_price": {"EXPE": 100},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "entry_times.json").write_text(json.dumps({"EXPE": now - 48 * 3600}))
    (data / "trader_config.json").write_text(json.dumps({"min_hold_hours": 24}))
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "stock_breakouts": [
                    {"symbol": "EXPE", "price": 92.0, "pct_from_high": 0.05}
                ]
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    glance = api["stuck_capital_glance"]
    assert glance["ready"] is True
    line = glance.get("line") or ""
    assert line
    assert "EXPE" in line
    assert "stuck-capital-glance" in overview
    assert 'id="charts-stuck-h"' in charts
    assert "stuck-capital-glance" in charts
    assert line in overview
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.stuck-capital-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1},
                "avg_buy_price": {"SXR8.DE": 726.28},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    (quiet / "archive" / "opportunities_latest.json").write_text("{}")
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    assert quiet_api["stuck_capital_glance"]["ready"] is False
    assert "stuck-capital-glance" not in quiet_charts
    assert "charts-stuck-h" not in quiet_charts


def test_desk_charts_page_speaks_hold_lock_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed Hold lock. Charts HTML cannot stay silent."""
    import time

    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    now = 1_700_000_000.0
    monkeypatch.setattr(time, "time", lambda: now)
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"EXPE": 10},
                "avg_buy_price": {"EXPE": 100},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "entry_times.json").write_text(json.dumps({"EXPE": now - 48 * 3600}))
    (data / "trader_config.json").write_text(json.dumps({"min_hold_hours": 24}))
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    glance = api["min_hold_lock_glance"]
    assert glance["ready"] is True
    line = glance.get("line") or ""
    assert line
    assert "min-hold-lock-glance" in overview
    assert 'id="charts-min-hold-lock-h"' in charts
    assert "min-hold-lock-glance" in charts
    assert line in overview
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.min-hold-lock-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    (quiet / "archive" / "opportunities_latest.json").write_text("{}")
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    assert quiet_api["min_hold_lock_glance"]["ready"] is False
    assert "min-hold-lock-glance" not in quiet_charts
    assert "charts-min-hold-lock-h" not in quiet_charts


def test_desk_charts_page_speaks_last_exit_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed Last exit. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "timestamp": "2026-07-20 10:00:00",
                        "type": "BUY",
                        "symbol": "AAPL",
                        "quantity": 10,
                        "price": 100,
                        "commission": 1,
                        "note": "momentum",
                    }
                ),
                json.dumps(
                    {
                        "timestamp": "2026-07-21 12:00:00",
                        "type": "SELL",
                        "symbol": "AAPL",
                        "quantity": 10,
                        "price": 108,
                        "commission": 1,
                        "exit_reason": "take_profit",
                        "profit_loss": 80,
                    }
                ),
            ]
        )
        + "\n"
    )
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    glance = api["postmortem_glance"]
    assert glance["ready"] is True
    line = glance.get("line") or ""
    assert line
    assert "Last exit · AAPL" in line
    assert "postmortem-glance" in overview
    assert 'id="charts-post-h"' in charts
    assert "postmortem-glance" in charts
    assert line in overview
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.postmortem-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    (quiet / "archive" / "opportunities_latest.json").write_text("{}")
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    assert quiet_api["postmortem_glance"]["ready"] is False
    assert "postmortem-glance" not in quiet_charts
    assert "charts-post-h" not in quiet_charts


def test_desk_charts_page_speaks_breadth_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed scan breadth. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-31T15:00:00Z",
                "crypto_leaders": [
                    {"symbol": "BTC-USD", "change_24h": 1.2, "price": 60000},
                    {"symbol": "ETH-USD", "change_24h": -0.8, "price": 3000},
                ],
                "stock_breakouts": [
                    {
                        "symbol": "AAPL",
                        "pct_from_high": 1.5,
                        "price": 105,
                    }
                ],
                "stock_scan_pulse": {
                    "stock_scan_n": 10,
                    "stock_scan_up": 6,
                    "stock_scan_down": 4,
                    "stock_scan_near_high": 2,
                    "stock_scan_us": 10,
                    "stock_scan_xetra": 0,
                },
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    glance = api["breadth_glance"]
    assert glance["ready"] is True
    line = glance.get("line") or ""
    assert line
    assert "stock 6/4" in line
    assert "breadth-glance" in overview
    assert 'id="charts-breadth-h"' in charts
    assert "breadth-glance" in charts
    assert line in overview
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.breadth-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    (quiet / "archive" / "opportunities_latest.json").write_text("{}")
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    assert quiet_api["breadth_glance"]["ready"] is False
    assert "breadth-glance" not in quiet_charts
    assert "charts-breadth-h" not in quiet_charts


def test_desk_charts_page_speaks_crypto_policy_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed BTC/ETH · one slot. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("crypto_policy_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert "BTC/ETH only" in line
    assert line == (charts_api.get("crypto_policy_glance") or {}).get("line")
    assert line in overview
    assert 'id="charts-crypto-h"' in charts
    assert "crypto-policy-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.crypto-policy-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("crypto_policy_glance") or {}
    quiet_ready = bool(quiet_glance.get("ready") and quiet_glance.get("line"))
    # Empty cash book still speaks slot-open policy — silence is not BTC/ETH honesty.
    assert ("crypto-policy-glance" in quiet_charts) is quiet_ready
    assert ("charts-crypto-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert str(quiet_glance.get("line")) in quiet_charts


def test_desk_charts_page_speaks_exit_policy_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed TP +8% / SL -5%. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("exit_policy_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert "TP +8%" in line
    assert "designed RR 1.6" in line
    assert line == (charts_api.get("exit_policy_glance") or {}).get("line")
    assert line in overview
    assert 'id="charts-exit-h"' in charts
    assert "exit-policy-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.exit-policy-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("exit_policy_glance") or {}
    quiet_ready = bool(quiet_glance.get("ready") and quiet_glance.get("line"))
    # Empty cash book still speaks live TP/SL — silence is not exit honesty.
    assert ("exit-policy-glance" in quiet_charts) is quiet_ready
    assert ("charts-exit-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert str(quiet_glance.get("line")) in quiet_charts


def test_desk_charts_page_speaks_earnings_blackout_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed 2d/1d NY blackout. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("earnings_blackout_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert "TP/SL live" in line
    assert "2d/1d" in line
    assert "crypto exempt" in line
    assert line == (charts_api.get("earnings_blackout_glance") or {}).get("line")
    assert line in overview
    assert 'id="charts-earnings-h"' in charts
    assert "earnings-blackout-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.earnings-blackout-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("earnings_blackout_glance") or {}
    quiet_ready = bool(quiet_glance.get("ready") and quiet_glance.get("line"))
    # Empty cash book still speaks stock blackout — silence is not earnings honesty.
    assert ("earnings-blackout-glance" in quiet_charts) is quiet_ready
    assert ("charts-earnings-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert str(quiet_glance.get("line")) in quiet_charts


def test_desk_charts_page_speaks_ai_mode_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed validate/off LLM path. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("ai_mode_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert "multi-role" in line
    assert line == (charts_api.get("ai_mode_glance") or {}).get("line")
    assert line in overview
    assert 'id="charts-ai-h"' in charts
    assert "ai-mode-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.ai-mode-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("ai_mode_glance") or {}
    quiet_ready = bool(quiet_glance.get("ready") and quiet_glance.get("line"))
    # Empty cash book still speaks AI path — silence is not LLM-mode honesty.
    assert ("ai-mode-glance" in quiet_charts) is quiet_ready
    assert ("charts-ai-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert str(quiet_glance.get("line")) in quiet_charts


def test_desk_charts_page_speaks_ai_roles_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed bull/bear/risk idle. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("ai_roles_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert "roles" in line
    assert line == (charts_api.get("ai_roles_glance") or {}).get("line")
    assert line in overview
    assert 'id="charts-ai-roles-h"' in charts
    assert "ai-roles-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.ai-roles-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("ai_roles_glance") or {}
    quiet_ready = bool(quiet_glance.get("ready") and quiet_glance.get("line"))
    # Empty cash book still speaks multi-role contract — silence is not roles honesty.
    assert ("ai-roles-glance" in quiet_charts) is quiet_ready
    assert ("charts-ai-roles-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert str(quiet_glance.get("line")) in quiet_charts


def test_desk_charts_page_speaks_laya_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed LAYA advisory. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    monkeypatch.delenv("LAYA_BASE_URL", raising=False)
    monkeypatch.delenv("JEV_BASE_URL", raising=False)
    monkeypatch.delenv("LAYA_ADVISORY", raising=False)
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("laya_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert "not a gate" in line
    assert line == (charts_api.get("laya_glance") or {}).get("line")
    assert line in overview
    assert 'id="charts-laya-h"' in charts
    assert "laya-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.laya-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    monkeypatch.delenv("LAYA_BASE_URL", raising=False)
    monkeypatch.delenv("JEV_BASE_URL", raising=False)
    monkeypatch.delenv("LAYA_ADVISORY", raising=False)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("laya_glance") or {}
    quiet_ready = bool(quiet_glance.get("ready") and quiet_glance.get("line"))
    # Empty cash book still speaks LAYA advisory — silence is not fail-open honesty.
    assert ("laya-glance" in quiet_charts) is quiet_ready
    assert ("charts-laya-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert str(quiet_glance.get("line")) in quiet_charts


def test_desk_charts_page_speaks_ai_debate_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed validate debate memory. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("ai_debate_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert "debate" in line.lower()
    assert line == (charts_api.get("ai_debate_glance") or {}).get("line")
    assert line in overview
    assert 'id="charts-ai-debate-h"' in charts
    assert "ai-debate-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.ai-debate-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("ai_debate_glance") or {}
    quiet_ready = bool(quiet_glance.get("ready") and quiet_glance.get("line"))
    # Empty cash book still speaks debate memory — silence is not validate-memory honesty.
    assert ("ai-debate-glance" in quiet_charts) is quiet_ready
    assert ("charts-ai-debate-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert str(quiet_glance.get("line")) in quiet_charts


def test_desk_charts_page_speaks_ai_validate_scope_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed top-N LLM scope. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("ai_validate_scope_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert "scanner" in line.lower() or "top" in line.lower() or "off" in line.lower()
    assert line == (charts_api.get("ai_validate_scope_glance") or {}).get("line")
    assert line in overview
    assert 'id="charts-ai-scope-h"' in charts
    assert "ai-validate-scope-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.ai-validate-scope-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("ai_validate_scope_glance") or {}
    quiet_ready = bool(quiet_glance.get("ready") and quiet_glance.get("line"))
    # Empty cash book still speaks AI top-N scope — silence is not LLM-scope honesty.
    assert ("ai-validate-scope-glance" in quiet_charts) is quiet_ready
    assert ("charts-ai-scope-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert str(quiet_glance.get("line")) in quiet_charts


def test_desk_charts_page_speaks_session_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed weekday/weekend session. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("session_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert "weekday" in line.lower() or "weekend" in line.lower() or "crypto" in line.lower()
    assert line == (charts_api.get("session_glance") or {}).get("line")
    assert line in overview
    assert 'id="charts-session-h"' in charts
    assert "session-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.session-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("session_glance") or {}
    quiet_ready = bool(quiet_glance.get("ready") and quiet_glance.get("line"))
    # Empty cash book still speaks session — silence is not weekday/weekend honesty.
    assert ("session-glance" in quiet_charts) is quiet_ready
    assert ("charts-session-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert str(quiet_glance.get("line")) in quiet_charts


def test_desk_charts_page_speaks_equity_hours_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed live US vs Xetra hours. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("equity_hours_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert line.startswith("active · ")
    assert "crypto" in line
    assert line == (charts_api.get("equity_hours_glance") or {}).get("line")
    assert line in overview
    assert 'id="charts-equity-hours-h"' in charts
    assert "equity-hours-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.equity-hours-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("equity_hours_glance") or {}
    quiet_ready = bool(quiet_glance.get("ready") and quiet_glance.get("line"))
    # Empty cash book still speaks hours — silence is not US vs Xetra honesty.
    assert ("equity-hours-glance" in quiet_charts) is quiet_ready
    assert ("charts-equity-hours-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert str(quiet_glance.get("line")) in quiet_charts


def test_desk_charts_page_speaks_breakout_guard_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed AI BUY / LOW blocked. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("breakout_guard_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert line.startswith("TP/SL live")
    assert "AI BUY" in line
    assert "LOW blocked" in line
    assert line == (charts_api.get("breakout_guard_glance") or {}).get("line")
    assert line in overview
    assert 'id="charts-breakout-h"' in charts
    assert "breakout-guard-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.breakout-guard-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("breakout_guard_glance") or {}
    quiet_ready = bool(quiet_glance.get("ready") and quiet_glance.get("line"))
    # Empty cash book still speaks breakout guards — silence is not AI BUY honesty.
    assert ("breakout-guard-glance" in quiet_charts) is quiet_ready
    assert ("charts-breakout-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert str(quiet_glance.get("line")) in quiet_charts


def test_desk_charts_page_speaks_loss_rotation_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed no loss-rotation. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("loss_rotation_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert line.startswith("TP/SL live")
    assert "no loss-rotation" in line
    assert line == (charts_api.get("loss_rotation_glance") or {}).get("line")
    assert line in overview
    assert 'id="charts-loss-rot-h"' in charts
    assert "loss-rotation-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.loss-rotation-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("loss_rotation_glance") or {}
    quiet_ready = bool(quiet_glance.get("ready") and quiet_glance.get("line"))
    # Empty cash book still speaks no-loss-rotation — silence is not Protect honesty.
    assert ("loss-rotation-glance" in quiet_charts) is quiet_ready
    assert ("charts-loss-rot-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert str(quiet_glance.get("line")) in quiet_charts


def test_desk_charts_page_speaks_stale_rotation_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed stale rotation. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("stale_rotation_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert line.startswith("TP/SL live")
    assert "off full scan list" in line
    assert "top-N replacement" in line
    assert line == (charts_api.get("stale_rotation_glance") or {}).get("line")
    assert line in overview
    assert 'id="charts-stale-rot-h"' in charts
    assert "stale-rotation-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.stale-rotation-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("stale_rotation_glance") or {}
    quiet_ready = bool(quiet_glance.get("ready") and quiet_glance.get("line"))
    # Empty cash book still speaks stale rotation — silence is not SCHW honesty.
    assert ("stale-rotation-glance" in quiet_charts) is quiet_ready
    assert ("charts-stale-rot-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert str(quiet_glance.get("line")) in quiet_charts


def test_desk_charts_page_speaks_junk_filter_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed junk filters. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("junk_filter_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert line.startswith("TP/SL live")
    assert "stables" in line
    assert "leveraged" in line
    assert "noise" in line
    assert line == (charts_api.get("junk_filter_glance") or {}).get("line")
    assert line in overview
    assert 'id="charts-junk-h"' in charts
    assert "junk-filter-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.junk-filter-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("junk_filter_glance") or {}
    quiet_ready = bool(quiet_glance.get("ready") and quiet_glance.get("line"))
    # Empty cash book still speaks junk filters — silence is not ESP/BANK honesty.
    assert ("junk-filter-glance" in quiet_charts) is quiet_ready
    assert ("charts-junk-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert str(quiet_glance.get("line")) in quiet_charts


def test_desk_charts_page_speaks_atr_display_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed ATR display-only. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("atr_display_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert line.startswith("TP/SL live")
    assert "not ATR" in line
    assert (charts_api.get("atr_display_glance") or {}).get("line") == glance.get(
        "line"
    )
    assert line in overview
    assert 'id="charts-atr-h"' in charts
    assert "atr-display-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.atr-display-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("atr_display_glance") or {}
    quiet_line = (
        quiet_glance.get("line")
        if isinstance(quiet_glance.get("line"), str)
        else ""
    )
    quiet_ready = bool(quiet_glance.get("ready") and quiet_line)
    # Empty cash book still speaks ATR display — silence is not display-only honesty.
    assert ("atr-display-glance" in quiet_charts) is quiet_ready
    assert ("charts-atr-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert quiet_line in quiet_charts


def test_desk_charts_page_speaks_entry_slots_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed entry-slot ranking. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("entry_slots_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert line.startswith("TP/SL live")
    assert "interleave" in line
    assert "not pure sort" in line
    assert (charts_api.get("entry_slots_glance") or {}).get("line") == glance.get(
        "line"
    )
    assert line in overview
    assert 'id="charts-entry-slots-h"' in charts
    assert "entry-slots-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.entry-slots-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("entry_slots_glance") or {}
    quiet_line = (
        quiet_glance.get("line")
        if isinstance(quiet_glance.get("line"), str)
        else ""
    )
    quiet_ready = bool(quiet_glance.get("ready") and quiet_line)
    # Empty cash book still speaks entry slots — silence is not ranking honesty.
    assert ("entry-slots-glance" in quiet_charts) is quiet_ready
    assert ("charts-entry-slots-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert quiet_line in quiet_charts


def test_desk_charts_page_speaks_promote_contract_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed promote contract. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("promote_contract_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert "entry veto" in line
    assert "exit_policy" in line
    assert (charts_api.get("promote_contract_glance") or {}).get("line") == glance.get(
        "line"
    )
    assert line in overview
    assert 'id="charts-promote-contract-h"' in charts
    assert "promote-contract-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.promote-contract-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("promote_contract_glance") or {}
    quiet_line = (
        quiet_glance.get("line")
        if isinstance(quiet_glance.get("line"), str)
        else ""
    )
    quiet_ready = bool(quiet_glance.get("ready") and quiet_line)
    # Empty cash book still speaks promote contract — silence is not entry-veto honesty.
    assert ("promote-contract-glance" in quiet_charts) is quiet_ready
    assert ("charts-promote-contract-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert quiet_line in quiet_charts


def test_desk_charts_page_speaks_gate_roles_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed gate roles. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("gate_roles_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert "starve→RS off first" in line
    assert (charts_api.get("gate_roles_glance") or {}).get("line") == glance.get(
        "line"
    )
    assert line in overview
    assert 'id="charts-gate-roles-h"' in charts
    assert "gate-roles-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.gate-roles-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("gate_roles_glance") or {}
    quiet_line = (
        quiet_glance.get("line")
        if isinstance(quiet_glance.get("line"), str)
        else ""
    )
    quiet_ready = bool(quiet_glance.get("ready") and quiet_line)
    # Empty cash book still speaks gate roles — silence is not A14 role honesty.
    assert ("gate-roles-glance" in quiet_charts) is quiet_ready
    assert ("charts-gate-roles-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert quiet_line in quiet_charts


def test_desk_charts_page_speaks_gate_params_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed gate params. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("gate_params_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert "fail-open" in line
    assert "SMA200" in line
    assert (charts_api.get("gate_params_glance") or {}).get("line") == glance.get(
        "line"
    )
    assert line in overview
    assert 'id="charts-gate-params-h"' in charts
    assert "gate-params-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.gate-params-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("gate_params_glance") or {}
    quiet_line = (
        quiet_glance.get("line")
        if isinstance(quiet_glance.get("line"), str)
        else ""
    )
    quiet_ready = bool(quiet_glance.get("ready") and quiet_line)
    # Empty cash book still speaks gate params — silence is not knob honesty.
    assert ("gate-params-glance" in quiet_charts) is quiet_ready
    assert ("charts-gate-params-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert quiet_line in quiet_charts


def test_desk_charts_page_speaks_book_limits_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed book limits. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("book_limits_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert "slots" in line
    assert "hold" in line
    assert (charts_api.get("book_limits_glance") or {}).get("line") == glance.get(
        "line"
    )
    assert line in overview
    assert 'id="charts-book-limits-h"' in charts
    assert "book-limits-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.book-limits-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("book_limits_glance") or {}
    quiet_line = (
        quiet_glance.get("line")
        if isinstance(quiet_glance.get("line"), str)
        else ""
    )
    quiet_ready = bool(quiet_glance.get("ready") and quiet_line)
    # Empty cash book still speaks book limits — silence is not packaging honesty.
    assert ("book-limits-glance" in quiet_charts) is quiet_ready
    assert ("charts-book-limits-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert quiet_line in quiet_charts


def test_desk_charts_page_speaks_rebuy_cooldown_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed rebuy cooldown. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("rebuy_cooldown_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert "rebuy" in line.lower() or "lock" in line.lower() or "clear" in line
    assert (charts_api.get("rebuy_cooldown_glance") or {}).get("line") == glance.get(
        "line"
    )
    assert line in overview
    assert 'id="charts-rebuy-h"' in charts
    assert "rebuy-cooldown-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.rebuy-cooldown-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("rebuy_cooldown_glance") or {}
    quiet_line = (
        quiet_glance.get("line")
        if isinstance(quiet_glance.get("line"), str)
        else ""
    )
    quiet_ready = bool(quiet_glance.get("ready") and quiet_line)
    # Empty cash book still speaks the rebuy lock — silence is not flip-flop honesty.
    assert ("rebuy-cooldown-glance" in quiet_charts) is quiet_ready
    assert ("charts-rebuy-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert quiet_line in quiet_charts


def test_desk_charts_page_speaks_daily_loss_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed daily loss halt. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("daily_loss_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert "halt" in line.lower() or "clear" in line or "loss" in line.lower()
    assert (charts_api.get("daily_loss_glance") or {}).get("line") == glance.get(
        "line"
    )
    assert line in overview
    assert 'id="charts-day-loss-h"' in charts
    assert "daily-loss-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.daily-loss-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("daily_loss_glance") or {}
    quiet_line = (
        quiet_glance.get("line")
        if isinstance(quiet_glance.get("line"), str)
        else ""
    )
    quiet_ready = bool(quiet_glance.get("ready") and quiet_line)
    # Empty cash book still speaks the halt contract — silence is not halt honesty.
    assert ("daily-loss-glance" in quiet_charts) is quiet_ready
    assert ("charts-day-loss-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert quiet_line in quiet_charts


def test_desk_charts_page_speaks_listed_fund_overlap_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed same-theme fund doubles. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SPY": 1, "SXR8.DE": 1},
                "avg_buy_price": {"SPY": 500.0, "SXR8.DE": 500.0},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("listed_fund_overlap_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert "US equity" in line
    assert "SPY" in line
    assert "SXR8.DE" in line
    assert (charts_api.get("listed_fund_overlap_glance") or {}).get("line") == glance.get(
        "line"
    )
    assert line in overview
    assert 'id="charts-funds-h"' in charts
    assert "listed-fund-overlap-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.listed-fund-overlap-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("listed_fund_overlap_glance") or {}
    quiet_ready = bool(quiet_glance.get("ready"))
    # Empty cash book has no same-theme doubles — inventing a Funds strip is not honesty.
    assert quiet_ready is False
    assert "listed-fund-overlap-glance" not in quiet_charts
    assert "charts-funds-h" not in quiet_charts


def test_desk_charts_page_speaks_post_sl_cooldown_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed post-SL cooldown. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("post_sl_cooldown_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert "SL" in line or "sl" in line.lower()
    assert (charts_api.get("post_sl_cooldown_glance") or {}).get("line") == glance.get(
        "line"
    )
    assert line in overview
    assert 'id="charts-post-sl-h"' in charts
    assert "post-sl-cooldown-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.post-sl-cooldown-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("post_sl_cooldown_glance") or {}
    quiet_line = (
        quiet_glance.get("line")
        if isinstance(quiet_glance.get("line"), str)
        else ""
    )
    quiet_ready = bool(quiet_glance.get("ready") and quiet_line)
    # Empty cash book still speaks the post-SL contract — silence is not cooldown honesty.
    assert ("post-sl-cooldown-glance" in quiet_charts) is quiet_ready
    assert ("charts-post-sl-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert quiet_line in quiet_charts


def test_desk_charts_page_speaks_loop_cadence_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed loop cadence. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("loop_cadence_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert "scan" in line.lower()
    assert (charts_api.get("loop_cadence_glance") or {}).get("line") == glance.get(
        "line"
    )
    assert line in overview
    assert 'id="charts-loop-cadence-h"' in charts
    assert "loop-cadence-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.loop-cadence-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("loop_cadence_glance") or {}
    quiet_line = (
        quiet_glance.get("line")
        if isinstance(quiet_glance.get("line"), str)
        else ""
    )
    quiet_ready = bool(quiet_glance.get("ready") and quiet_line)
    # Empty cash book still speaks the cadence contract — silence is not packaging honesty.
    assert ("loop-cadence-glance" in quiet_charts) is quiet_ready
    assert ("charts-loop-cadence-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert quiet_line in quiet_charts


def test_desk_charts_page_speaks_improve_tick_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed improve tick. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    (data / "run_cursor_improve.log").write_text(
        f"{stamp} cursor improve start\n{stamp} cursor improve end rc=0\n",
        encoding="utf-8",
    )
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("improve_tick_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert (charts_api.get("improve_tick_glance") or {}).get("line") == glance.get(
        "line"
    )
    assert line in overview
    assert 'id="charts-improve-tick-h"' in charts
    assert "improve-tick-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.improve-tick-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("improve_tick_glance") or {}
    quiet_line = (
        quiet_glance.get("line")
        if isinstance(quiet_glance.get("line"), str)
        else ""
    )
    quiet_ready = bool(quiet_glance.get("ready") and quiet_line)
    # Missing improve logs stay silent — inventing a keep-alive strip is not honesty.
    assert ("improve-tick-glance" in quiet_charts) is quiet_ready
    assert ("charts-improve-tick-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert quiet_line in quiet_charts


def test_desk_charts_page_speaks_fee_allowance_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed fee allowance. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    # Desk runtime reads DATA_DIR from the environment, not backend.DATA_DIR.
    monkeypatch.setenv("DATA_DIR", str(data))
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "free_legs_per_month": 1,
                "fee_allowance_used": 1,
                "fee_allowance_month": datetime.now(timezone.utc).strftime("%Y-%m"),
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("fee_allowance_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert "free" in line.lower() or "TP/SL" in line
    assert (charts_api.get("fee_allowance_glance") or {}).get("line") == glance.get(
        "line"
    )
    assert line in overview
    assert 'id="charts-fee-allowance-h"' in charts
    assert "fee-allowance-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.fee-allowance-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    monkeypatch.setenv("DATA_DIR", str(quiet))
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("fee_allowance_glance") or {}
    quiet_line = (
        quiet_glance.get("line")
        if isinstance(quiet_glance.get("line"), str)
        else ""
    )
    quiet_ready = bool(quiet_glance.get("ready") and quiet_line)
    # Empty cash book still speaks the free-legs contract — silence is not quota honesty.
    assert ("fee-allowance-glance" in quiet_charts) is quiet_ready
    assert ("charts-fee-allowance-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert quiet_line in quiet_charts


def test_desk_charts_page_speaks_fee_burn_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed fee burn. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    # Desk runtime reads DATA_DIR from the environment, not backend.DATA_DIR.
    monkeypatch.setenv("DATA_DIR", str(data))
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("fee_burn_glance") or {}
    line = glance.get("line") if isinstance(glance.get("line"), str) else ""
    assert glance.get("ready") is True
    assert line
    assert "€" in line or "n/a" in line or "TP/SL" in line
    assert (charts_api.get("fee_burn_glance") or {}).get("line") == glance.get(
        "line"
    )
    assert line in overview
    assert 'id="charts-fee-burn-h"' in charts
    assert "fee-burn-glance" in charts
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.fee-burn-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    monkeypatch.setenv("DATA_DIR", str(quiet))
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("fee_burn_glance") or {}
    quiet_line = (
        quiet_glance.get("line")
        if isinstance(quiet_glance.get("line"), str)
        else ""
    )
    quiet_ready = bool(quiet_glance.get("ready") and quiet_line)
    # Zero-fee books stay silent — inventing drag is not fee-burn honesty.
    assert ("fee-burn-glance" in quiet_charts) is quiet_ready
    assert ("charts-fee-burn-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert quiet_line in quiet_charts


def test_desk_charts_page_speaks_universe_discovery_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed universe discovery. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [{"symbol": "BTC-USD"}],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    glance = api.get("universe_discovery_glance") or {}
    line_core = (
        glance.get("line_core")
        if isinstance(glance.get("line_core"), str)
        else glance.get("line")
        if isinstance(glance.get("line"), str)
        else ""
    )
    assert glance.get("ready") is True
    assert line_core
    assert "US+DE" in line_core
    assert "discovery-only" in line_core
    assert (charts_api.get("universe_discovery_glance") or {}).get("line") == glance.get(
        "line"
    )
    assert line_core in overview
    assert 'id="charts-universe-h"' in charts
    assert "universe-discovery-glance" in charts
    assert line_core in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.universe-discovery-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_glance = quiet_api.get("universe_discovery_glance") or {}
    quiet_core = (
        quiet_glance.get("line_core")
        if isinstance(quiet_glance.get("line_core"), str)
        else quiet_glance.get("line")
        if isinstance(quiet_glance.get("line"), str)
        else ""
    )
    quiet_ready = bool(quiet_glance.get("ready") and quiet_core)
    # Empty cash book still speaks universe discovery — silence is not discovery-only honesty.
    assert ("universe-discovery-glance" in quiet_charts) is quiet_ready
    assert ("charts-universe-h" in quiet_charts) is quiet_ready
    if quiet_ready:
        assert quiet_core in quiet_charts


def test_desk_charts_page_speaks_screener_counts_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Screener already printed unique/dup shares. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "recommendations": [
                    {"symbol": "AAA"},
                    {"symbol": "BBB"},
                    {"symbol": "CCC"},
                ],
                "crypto_leaders": [{"symbol": "AAA"}],
                "stock_breakouts": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    screener = client.get("/desk/screener").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    core = (api.get("screener_counts") or {}).get("weight_core") or ""
    lean = (api.get("screener_counts") or {}).get("weight_lean") or ""
    assert core
    assert "unique" in core
    assert "dup" in core
    assert core == (charts_api.get("screener_counts") or {}).get("weight_core")
    assert core in screener
    assert 'id="charts-screener-counts-h"' in charts
    assert "screener-counts-glance" in charts
    assert core in charts
    if lean:
        assert lean in charts
        assert "screener-weight-lean" in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.screener-counts-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_counts = quiet_api.get("screener_counts") or {}
    quiet_core = (
        quiet_counts.get("weight_core")
        if isinstance(quiet_counts.get("weight_core"), str)
        else ""
    )
    quiet_lean = (
        quiet_counts.get("weight_lean")
        if isinstance(quiet_counts.get("weight_lean"), str)
        else ""
    )
    quiet_ready = bool((quiet_core and quiet_core != "row slots") or quiet_lean)
    # Missing artifact stays silent — row slots is not a completed unique census.
    assert ("screener-counts-glance" in quiet_charts) is quiet_ready
    assert ("charts-screener-counts-h" in quiet_charts) is quiet_ready
    if not quiet_ready:
        assert quiet_core in ("", "row slots")


def test_desk_charts_page_speaks_scan_coverage_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Screener already printed live scan / cycle. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
                "stock_scan_pulse": {"stock_scan_batch": 1, "stock_scan_n": 1},
            }
        )
    )
    (data / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {
                    "AAPL": {"sector": "technology"},
                    "MSFT": {"sector": "technology"},
                    "SPY": {"sector": "etf"},
                }
            }
        )
    )
    (data / "scanned_symbols.json").write_text(
        json.dumps({"AAPL": {"source": "discovery"}, "SPY": {"source": "listed_fund"}})
    )
    (data / "stock_scan_history.json").write_text(
        json.dumps({"scanned": {"AAPL": "t"}, "last_full_cycle": "2026-12-20T04:05:00"})
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    screener = client.get("/desk/screener").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    charts_api = client.get("/desk/api/charts").json()
    cov = api.get("scan_coverage_line") or ""
    cycle = api.get("scan_cycle_line") or ""
    report = charts_api.get("scan_report_coverage") or ""
    assert cov
    assert "live scan" in cov
    assert report
    assert cov in screener
    assert 'class="sub scan-coverage"' in charts
    assert report in charts
    if cycle and cycle not in ("universe missing", "universe unreadable"):
        assert cycle in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("p.scan-coverage")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_line = (quiet_api.get("scan_coverage_line") or "").strip()
    # Missing universe is named, not a silent completed cycle.
    assert quiet_line
    assert 'class="sub scan-coverage"' in quiet_charts
    assert quiet_line in quiet_charts


def test_desk_charts_page_speaks_scan_freshness_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed scan age. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": datetime.now(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "crypto_leaders": [],
                "stock_breakouts": [],
                "recommendations": [],
                "listed_funds": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    fresh = api["scan_freshness"]
    assert fresh["ready"] is True
    age = fresh.get("age_label") or fresh.get("line") or ""
    assert age
    assert 'class="scan-fresh' in overview
    assert 'class="scan-fresh' in charts
    assert age in overview
    assert age in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("p.scan-fresh")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_ready = quiet_api["scan_freshness"]["ready"] is True
    assert ('class="scan-fresh' in quiet_charts) is quiet_ready


def test_desk_charts_page_speaks_soft_allow_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed fail-open soft-allows. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    from stock_checker.gate_audit import record_soft_allow

    record_soft_allow(data, "rs", "insufficient history")
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    glance = api["soft_allow_glance"]
    assert glance["ready"] is True
    line = glance.get("line_core") or glance.get("line") or ""
    assert line
    assert "soft-allow-glance" in overview
    assert 'id="charts-soft-allow-h"' in charts
    assert "soft-allow-glance" in charts
    assert line in overview
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.soft-allow-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    assert quiet_api["soft_allow_glance"]["ready"] is False
    assert "soft-allow-glance" not in quiet_charts
    assert "charts-soft-allow-h" not in quiet_charts


def test_desk_charts_page_speaks_calm_streak_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed Paper calm streak. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    monkeypatch.setenv("DATA_DIR", str(data))
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    (data / "paper_calm.json").write_text(
        json.dumps(
            {
                "streak_days": 12,
                "required_days": 30,
                "ready_for_compose_default": False,
                "detail": "fee quiet",
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    glance = api["calm_streak_glance"]
    assert glance["ready"] is True
    line = glance.get("line") or ""
    assert line
    assert "12/30" in line
    assert "calm-streak-glance" in overview
    assert 'id="charts-calm-h"' in charts
    assert "calm-streak-glance" in charts
    assert line in overview
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.calm-streak-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setenv("DATA_DIR", str(quiet))
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_ready = quiet_api["calm_streak_glance"]["ready"] is True
    assert ("calm-streak-glance" in quiet_charts) is quiet_ready
    assert ("charts-calm-h" in quiet_charts) is quiet_ready


def test_desk_charts_page_speaks_entry_gates_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed Entry gates. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    monkeypatch.setenv("DATA_DIR", str(data))
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    (data / "trader_config.json").write_text(
        json.dumps(
            {
                "regime_gate": False,
                "rs_gate": True,
                "breadth_gate": False,
                "promote_experiment_strategy": False,
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    glance = api["entry_gates_glance"]
    assert glance["ready"] is True
    line = glance.get("line") or ""
    assert line
    assert "RS on" in line
    assert "entry-gates-glance" in overview
    assert 'id="charts-gates-h"' in charts
    assert "entry-gates-glance" in charts
    assert line in overview
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.entry-gates-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setenv("DATA_DIR", str(quiet))
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_ready = quiet_api["entry_gates_glance"]["ready"] is True
    assert ("entry-gates-glance" in quiet_charts) is quiet_ready
    assert ("charts-gates-h" in quiet_charts) is quiet_ready


def test_desk_charts_page_speaks_book_posture_on_first_paint(
    tmp_path: Path, monkeypatch
):
    """Overview already printed Book posture. Charts HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    monkeypatch.setenv("DATA_DIR", str(data))
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"MSFT": 1, "AAPL": 1},
                "avg_buy_price": {"MSFT": 400.0, "AAPL": 180.0},
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    charts = client.get("/desk/charts").text
    api = client.get("/desk/api").json()
    glance = api["book_posture_glance"]
    assert glance["ready"] is True
    line = glance.get("line") or ""
    assert line
    assert "live open" in line or "at_cap" in line or "overweight" in line
    assert "book-posture-glance" in overview
    assert 'id="charts-book-posture-h"' in charts
    assert "book-posture-glance" in charts
    assert line in overview
    assert line in charts
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert 'document.querySelector("section.book-posture-glance")' in charts_js

    quiet = tmp_path / "quiet"
    quiet.mkdir()
    (quiet / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (quiet / "trades.jsonl").write_text("")
    (quiet / "archive").mkdir()
    monkeypatch.setenv("DATA_DIR", str(quiet))
    monkeypatch.setattr(backend, "DATA_DIR", quiet)
    quiet_charts = TestClient(backend.app).get("/desk/charts").text
    quiet_api = TestClient(backend.app).get("/desk/api").json()
    quiet_ready = quiet_api["book_posture_glance"]["ready"] is True
    assert ("book-posture-glance" in quiet_charts) is quiet_ready
    assert ("charts-book-posture-h" in quiet_charts) is quiet_ready


def test_desk_overview_page_speaks_snapshot_live_rr(tmp_path: Path, monkeypatch):
    """Charts already printed Live RR thin. Overview HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1, "4GLD.DE": 1, "MSFT": 1},
                "avg_buy_price": {
                    "SXR8.DE": 726.28,
                    "4GLD.DE": 111.79,
                    "MSFT": 400.0,
                },
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "listed_funds": [
                    {"symbol": "SXR8.DE", "price": 751.32, "score": 28.4},
                    {"symbol": "4GLD.DE", "price": 107.48, "score": 22.1},
                ],
                "stock_breakouts": [],
                "recommendations": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    snap = client.get("/desk/api").json()
    page = client.get("/desk").text
    assert snap["live_rr"] == "SXR8.DE · live RR thin · 4GLD.DE · live RR ok"
    assert 'id="overview-live-rr"' in page
    assert "Live RR · SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in page
    assert "MSFT · live RR" not in page
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    cost_page = client.get("/desk").text
    assert "Live RR ·" not in cost_page
    assert "live RR thin" not in cost_page


def test_desk_book_page_speaks_snapshot_live_rr(tmp_path: Path, monkeypatch):
    """Overview already printed Live RR thin. Book HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1, "4GLD.DE": 1, "MSFT": 1},
                "avg_buy_price": {
                    "SXR8.DE": 726.28,
                    "4GLD.DE": 111.79,
                    "MSFT": 400.0,
                },
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "listed_funds": [
                    {"symbol": "SXR8.DE", "price": 751.32, "score": 28.4},
                    {"symbol": "4GLD.DE", "price": 107.48, "score": 22.1},
                ],
                "stock_breakouts": [],
                "recommendations": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    snap = client.get("/desk/api").json()
    overview = client.get("/desk").text
    page = client.get("/desk/book").text
    assert snap["live_rr"] == "SXR8.DE · live RR thin · 4GLD.DE · live RR ok"
    assert "Live RR · SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in overview
    assert 'id="book-live-rr"' in page
    assert "Live RR · SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in page
    assert "MSFT · live RR" not in page
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    cost_page = client.get("/desk/book").text
    assert "Live RR ·" not in cost_page
    assert "live RR thin" not in cost_page


def test_desk_screener_page_speaks_snapshot_live_rr(tmp_path: Path, monkeypatch):
    """Book already printed Live RR thin. Screener HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1, "4GLD.DE": 1, "MSFT": 1},
                "avg_buy_price": {
                    "SXR8.DE": 726.28,
                    "4GLD.DE": 111.79,
                    "MSFT": 400.0,
                },
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "listed_funds": [
                    {"symbol": "SXR8.DE", "price": 751.32, "score": 28.4},
                    {"symbol": "4GLD.DE", "price": 107.48, "score": 22.1},
                ],
                "stock_breakouts": [],
                "recommendations": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    snap = client.get("/desk/api").json()
    book = client.get("/desk/book").text
    page = client.get("/desk/screener").text
    assert snap["live_rr"] == "SXR8.DE · live RR thin · 4GLD.DE · live RR ok"
    assert "Live RR · SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in book
    assert 'id="screener-live-rr"' in page
    assert "Live RR · SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in page
    assert "MSFT · live RR" not in page
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    cost_page = client.get("/desk/screener").text
    assert "Live RR ·" not in cost_page
    assert "live RR thin" not in cost_page


def test_desk_ideas_page_speaks_snapshot_live_rr(tmp_path: Path, monkeypatch):
    """Screener already printed Live RR thin. Ideas HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1, "4GLD.DE": 1, "MSFT": 1},
                "avg_buy_price": {
                    "SXR8.DE": 726.28,
                    "4GLD.DE": 111.79,
                    "MSFT": 400.0,
                },
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "listed_funds": [
                    {"symbol": "SXR8.DE", "price": 751.32, "score": 28.4},
                    {"symbol": "4GLD.DE", "price": 107.48, "score": 22.1},
                ],
                "stock_breakouts": [],
                "recommendations": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    snap = client.get("/desk/api").json()
    screener = client.get("/desk/screener").text
    page = client.get("/desk/ideas").text
    assert snap["live_rr"] == "SXR8.DE · live RR thin · 4GLD.DE · live RR ok"
    assert "Live RR · SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in screener
    assert 'id="ideas-live-rr"' in page
    assert "Live RR · SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in page
    assert "MSFT · live RR" not in page
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    cost_page = client.get("/desk/ideas").text
    assert "Live RR ·" not in cost_page
    assert "live RR thin" not in cost_page


def test_desk_ops_page_speaks_snapshot_live_rr(tmp_path: Path, monkeypatch):
    """Ideas already printed Live RR thin. Ops HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1, "4GLD.DE": 1, "MSFT": 1},
                "avg_buy_price": {
                    "SXR8.DE": 726.28,
                    "4GLD.DE": 111.79,
                    "MSFT": 400.0,
                },
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "listed_funds": [
                    {"symbol": "SXR8.DE", "price": 751.32, "score": 28.4},
                    {"symbol": "4GLD.DE", "price": 107.48, "score": 22.1},
                ],
                "stock_breakouts": [],
                "recommendations": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    snap = client.get("/desk/api").json()
    ideas = client.get("/desk/ideas").text
    page = client.get("/desk/ops").text
    assert snap["live_rr"] == "SXR8.DE · live RR thin · 4GLD.DE · live RR ok"
    assert "Live RR · SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in ideas
    assert 'id="ops-live-rr"' in page
    assert "Live RR · SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in page
    assert "MSFT · live RR" not in page
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    cost_page = client.get("/desk/ops").text
    assert "Live RR ·" not in cost_page
    assert "live RR thin" not in cost_page


def test_desk_breadth_page_speaks_snapshot_live_rr(tmp_path: Path, monkeypatch):
    """Ops already printed Live RR thin. Breadth HTML cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1, "4GLD.DE": 1, "MSFT": 1},
                "avg_buy_price": {
                    "SXR8.DE": 726.28,
                    "4GLD.DE": 111.79,
                    "MSFT": 400.0,
                },
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "listed_funds": [
                    {"symbol": "SXR8.DE", "price": 751.32, "score": 28.4},
                    {"symbol": "4GLD.DE", "price": 107.48, "score": 22.1},
                ],
                "stock_breakouts": [],
                "recommendations": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    snap = client.get("/desk/api").json()
    ops = client.get("/desk/ops").text
    page = client.get("/desk/breadth").text
    assert snap["live_rr"] == "SXR8.DE · live RR thin · 4GLD.DE · live RR ok"
    assert "Live RR · SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in ops
    assert 'id="breadth-live-rr"' in page
    assert "Live RR · SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in page
    assert "MSFT · live RR" not in page
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    cost_page = client.get("/desk/breadth").text
    assert "Live RR ·" not in cost_page
    assert "live RR thin" not in cost_page


def test_scan_log_snapshot_live_rr_stays_today_only():
    """A Friday archive cannot inherit today's Book remaining-reward line."""
    from datetime import datetime, timezone

    from openbb_backend.desk import scan_log_snapshot_live_rr

    now = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)
    line = "SXR8.DE · live RR thin · 4GLD.DE · live RR ok"
    assert scan_log_snapshot_live_rr(
        "2026-12-31", line, True, now=now
    ) == (line, True)
    assert scan_log_snapshot_live_rr(
        "2026-12-30", line, True, now=now
    ) == ("", False)
    assert scan_log_snapshot_live_rr(
        "2026-12-31", line, False, now=now
    ) == ("", False)
    assert scan_log_snapshot_live_rr(
        True, line, True, now=now
    ) == ("", False)


def test_desk_scan_log_page_speaks_snapshot_live_rr(tmp_path: Path, monkeypatch):
    """Breadth already printed Live RR thin. Today's scan-log HTML cannot stay silent."""
    from datetime import timedelta

    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1, "4GLD.DE": 1, "MSFT": 1},
                "avg_buy_price": {
                    "SXR8.DE": 726.28,
                    "4GLD.DE": 111.79,
                    "MSFT": 400.0,
                },
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    today = datetime.now(timezone.utc)
    day = today.strftime("%Y-%m-%d")
    stamp = today.strftime("%Y%m%d_%H%M%S")
    yday = today - timedelta(days=1)
    yday_key = yday.strftime("%Y-%m-%d")
    yday_stamp = yday.strftime("%Y%m%d_182000")
    payload = {
        "scan_time": today.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "listed_funds": [
            {"symbol": "SXR8.DE", "price": 751.32, "score": 28.4},
            {"symbol": "4GLD.DE", "price": 107.48, "score": 22.1},
        ],
        "stock_breakouts": [],
        "recommendations": [],
        "coverage": "this pass 2",
    }
    report = (
        "PAPER SCAN OPPORTUNITY LIST\n"
        f"Generated: {payload['scan_time']}\n"
        "Coverage: this pass 2\n"
        "LISTED FUNDS (ETF / metal ETC)\n"
        "SXR8.DE    US equity        €    751.32\n"
        "4GLD.DE    metal            €    107.48\n"
        "End of Report\n"
    )
    y_payload = dict(payload)
    y_payload["scan_time"] = yday.strftime("%Y-%m-%dT18:20:00Z")
    y_report = report.replace(str(payload["scan_time"]), str(y_payload["scan_time"]))
    arch = data / "archive"
    arch.mkdir()
    (arch / "opportunities_latest.json").write_text(json.dumps(payload))
    (arch / "opportunities_latest.txt").write_text(report, encoding="utf-8")
    (arch / f"opportunities_{stamp}.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )
    (arch / f"opportunities_{stamp}.txt").write_text(report, encoding="utf-8")
    (arch / f"opportunities_{yday_stamp}.json").write_text(
        json.dumps(y_payload), encoding="utf-8"
    )
    (arch / f"opportunities_{yday_stamp}.txt").write_text(
        y_report, encoding="utf-8"
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    snap = client.get("/desk/api").json()
    breadth = client.get("/desk/breadth").text
    page = client.get(f"/desk/scan-log/{day}").text
    y_page = client.get(f"/desk/scan-log/{yday_key}").text
    assert snap["live_rr"] == "SXR8.DE · live RR thin · 4GLD.DE · live RR ok"
    assert "Live RR · SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in breadth
    assert 'id="scan-log-live-rr"' in page
    assert "Live RR · SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in page
    assert "MSFT · live RR" not in page
    assert "Live RR · SXR8.DE" not in y_page
    assert "live RR thin" not in y_page
    for path in arch.glob("opportunities_*.json"):
        path.write_text("{}")
    (arch / "opportunities_latest.json").write_text("{}")
    cost_page = client.get(f"/desk/scan-log/{day}").text
    assert "Live RR ·" not in cost_page
    assert "live RR thin" not in cost_page


def test_leaderboard_speaks_book_live_rr(tmp_path: Path, monkeypatch):
    """/desk/api already printed live RR thin. Leaderboard cannot stay silent."""
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setenv("DESK_CHART_LIVE", "0")
    data = tmp_path / "book"
    data.mkdir()
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 5000,
                "holdings": {"SXR8.DE": 1, "4GLD.DE": 1, "MSFT": 1},
                "avg_buy_price": {
                    "SXR8.DE": 726.28,
                    "4GLD.DE": 111.79,
                    "MSFT": 400.0,
                },
                "total_fees_paid": 2.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    anna = data / "accounts" / "anna"
    anna.mkdir(parents=True)
    (anna / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 8000,
                "holdings": {"4GLD.DE": 1},
                "avg_buy_price": {"4GLD.DE": 111.79},
                "total_fees_paid": 1.0,
                "commission_rate": 0.0025,
                "last_updated": "2026-12-30T00:00:00",
            }
        )
    )
    (anna / "trades.jsonl").write_text("")
    missing = data / "accounts" / "ben"
    missing.mkdir(parents=True)
    (data / "archive").mkdir()
    (data / "archive" / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "listed_funds": [
                    {"symbol": "SXR8.DE", "price": 751.32, "score": 28.4},
                    {"symbol": "4GLD.DE", "price": 107.48, "score": 22.1},
                ],
                "stock_breakouts": [],
                "recommendations": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    snap = client.get("/desk/api").json()
    board = client.get("/desk/api/leaderboard").json()
    rows = {str(row.get("account_id") or ""): row for row in board["rows"]}
    assert snap["live_rr"] == "SXR8.DE · live RR thin · 4GLD.DE · live RR ok"
    assert rows[""]["live_rr_ready"] is True
    assert rows[""]["live_rr"] == snap["live_rr"]
    assert "MSFT · live RR" not in rows[""]["live_rr"]
    assert rows["anna"]["live_rr_ready"] is True
    assert rows["anna"]["live_rr"] == "4GLD.DE · live RR ok"
    assert rows["ben"]["missing"] is True
    assert rows["ben"]["live_rr_ready"] is False
    assert rows["ben"]["live_rr"] == ""
    page = client.get("/desk").text
    assert "SXR8.DE · live RR thin · 4GLD.DE · live RR ok" in page
    assert "4GLD.DE · live RR ok" in page
    (data / "archive" / "opportunities_latest.json").write_text("{}")
    cost_board = client.get("/desk/api/leaderboard").json()
    cost_rows = {
        str(row.get("account_id") or ""): row for row in cost_board["rows"]
    }
    assert cost_rows[""]["live_rr_ready"] is False
    assert cost_rows[""]["live_rr"] == ""
    assert cost_rows["anna"]["live_rr_ready"] is False
    assert cost_rows["anna"]["live_rr"] == ""


def test_desk_listed_fund_rec_why_speaks_screener_risk_note(
    tmp_path: Path, monkeypatch
):
    """JSON stored SXR8 ``risk n/a`` while Overview / Ideas rec why hid it."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setattr(backend, "API_KEY", "")
    archived = "risk n/a (stop ≥ entry)"
    note = "risk n/a"
    why = "US equity fund · +0.70% 24h · -1.67% from 52w high"
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-28T00:39:45Z",
                "crypto_leaders": [],
                "stock_breakouts": [],
                "listed_funds": [
                    {
                        "symbol": "SXR8.DE",
                        "theme": "us_equity",
                        "price": 742.7,
                        "pct_from_high": -1.6682113067655115,
                        "daily_change_pct": 0.6968924562069663,
                        "score": 28.4,
                        "risk_note": archived,
                    }
                ],
                "recommendations": [
                    {
                        "rank": 5,
                        "symbol": "SXR8.DE",
                        "asset_class": "etf",
                        "strategy": "fund",
                        "price": 742.7,
                        "score": 28.4,
                        "reasoning": why,
                        "risk_note": archived,
                    }
                ],
            }
        )
    )
    (arch / "opportunities_latest.txt").write_text(
        "PAPER SCAN OPPORTUNITY LIST\n"
        "Generated: 2026-12-28T00:39:45Z\n"
        "TOP RECOMMENDATIONS (Ranked by Opportunity Score)\n"
        "5      SXR8.DE      etf        fund             28.4  €    742.70  "
        + why
        + "\n"
        "End of Report\n",
        encoding="utf-8",
    )
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    spoken = why + " · " + note
    for path in ("/desk", "/desk/ideas", "/desk/screener"):
        html = client.get(path).text
        assert spoken in html
    screener = client.get("/desk/screener").text
    recs = screener.split('id="rec-h"', 1)[1].split("Crypto leaders", 1)[0]
    assert recs.count(spoken) == 1
    assert recs.count(note) == 1
    md = client.get("/opportunities_markdown").text
    assert spoken in md


def test_desk_overview_ranked_recs_speak_ideas_strategy(
    tmp_path: Path, monkeypatch
):
    """Ideas already named ``etf · fund`` while Overview hid strategy."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setattr(backend, "API_KEY", "")
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-28T01:53:44Z",
                "crypto_leaders": [],
                "stock_breakouts": [],
                "listed_funds": [],
                "recommendations": [
                    {
                        "rank": 1,
                        "symbol": "ETH-USD",
                        "asset_class": "crypto",
                        "strategy": "momentum",
                        "price": 1563.11,
                        "score": 10.7,
                        "reasoning": "+0.42% 24h momentum",
                    },
                    {
                        "rank": 2,
                        "symbol": "MA",
                        "asset_class": "stock",
                        "strategy": "breakout",
                        "price": 512.4,
                        "score": 40.0,
                        "reasoning": "STRONG breakout",
                    },
                    {
                        "rank": 5,
                        "symbol": "SXR8.DE",
                        "asset_class": "etf",
                        "strategy": "fund",
                        "price": 742.7,
                        "score": 28.4,
                        "reasoning": "US equity fund",
                    },
                ],
            }
        )
    )
    (arch / "opportunities_latest.txt").write_text(
        "PAPER SCAN OPPORTUNITY LIST\n"
        "Generated: 2026-12-28T01:53:44Z\n"
        "End of Report\n",
        encoding="utf-8",
    )
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    spoken = (
        "crypto · momentum · score 10.7",
        "stock · breakout · score 40.0",
        "etf · fund · score 28.4",
    )
    hidden = (
        "crypto · score 10.7",
        "stock · score 40.0",
        "etf · score 28.4",
    )
    for path in ("/desk", "/desk/ideas", "/desk/screener"):
        html = client.get(path).text
        recs = html.split('class="recs"', 1)[1].split("</ul>", 1)[0]
        for bit in spoken:
            assert bit in recs
        for bit in hidden:
            assert bit not in recs


def test_desk_crypto_leader_score_keeps_rec_one_decimal(
    tmp_path: Path, monkeypatch
):
    """Live ETH rec ``score 12.4`` cannot sit beside chip ``score 12``."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setattr(backend, "API_KEY", "")
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-27T11:40:38Z",
                "crypto_leaders": [
                    {
                        "symbol": "ETH-USD",
                        "price": 1592.25,
                        "change_24h": 1.24,
                        "score": 12.4,
                    },
                    {
                        "symbol": "BTC-USD",
                        "price": 87800.0,
                        "change_24h": None,
                        "score": 11.0,
                    },
                    {
                        "symbol": "SOL-USD",
                        "price": 150.0,
                        "change_24h": 0.5,
                        "score": True,
                    },
                ],
                "listed_funds": [],
                "recommendations": [
                    {
                        "rank": 1,
                        "symbol": "ETH-USD",
                        "asset_class": "crypto",
                        "strategy": "momentum",
                        "price": 1592.25,
                        "score": 12.4,
                        "reasoning": "+1.24% 24h momentum, 2.3% volatility",
                    }
                ],
                "stock_breakouts": [],
            }
        )
    )
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    for path in ("/desk", "/desk/ideas", "/desk/screener"):
        html = client.get(path).text
        leftover = html.replace("score 12.4", "")
        assert html.count("score 12.4") >= 2
        assert "score 12" not in leftover
        assert "score 11.0" in html
        assert "n/a 24h · vol n/a · score 11.0" in html
        assert "n/a score" in html
        assert "score 1<" not in leftover.replace("score 11.0", "")


def test_desk_scan_vol_pct_filter_keeps_rec_two_decimals():
    """Rec notes already named ETH ``3.26% volatility`` while chips hid it."""
    fmt = backend.templates.env.filters["scan_vol_pct"]
    assert fmt(3.2592602047328474) == "3.26%"
    assert fmt(4.240514892054346) == "4.24%"
    assert fmt(0.006) == "0.01%"
    assert fmt(0.0) == "0.00%"
    assert fmt(True) == "n/a"
    assert fmt(None) == "n/a"


def test_desk_crypto_leader_chips_speak_rec_volatility(
    tmp_path: Path, monkeypatch
):
    """Live ETH rec ``4.24% volatility`` cannot sit beside a vol-hidden chip."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setattr(backend, "API_KEY", "")
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-28T05:03:44Z",
                "crypto_leaders": [
                    {
                        "symbol": "ETH-USD",
                        "price": 1556.89,
                        "change_24h": -1.4414494258258093,
                        "volatility": 4.240514892054346,
                        "score": 10.678808020201364,
                    },
                    {
                        "symbol": "BTC-USD",
                        "price": 48318.39,
                        "change_24h": None,
                        "volatility": True,
                        "score": 10.4,
                    },
                    {
                        "symbol": "SOL-USD",
                        "price": 150.0,
                        "change_24h": 0.5,
                        "score": 11.0,
                    },
                ],
                "listed_funds": [],
                "recommendations": [
                    {
                        "rank": 1,
                        "symbol": "ETH-USD",
                        "asset_class": "crypto",
                        "strategy": "momentum",
                        "price": 1556.89,
                        "score": 10.678808020201364,
                        "change_24h": -1.4414494258258093,
                        "volatility": 4.240514892054346,
                        "reasoning": "-1.44% 24h momentum, 4.24% volatility",
                    }
                ],
                "stock_breakouts": [],
            }
        )
    )
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    for path in ("/desk", "/desk/ideas", "/desk/screener"):
        html = client.get(path).text
        assert "-1.44% 24h · 4.24% volatility · score 10.7" in html
        assert "n/a 24h · vol n/a · score 10.4" in html
        assert "+0.50% 24h · vol n/a · score 11.0" in html
        assert "-1.44% 24h momentum, 4.24% volatility" in html
        leftover = html.replace("4.24% volatility", "")
        assert "4.24%" not in leftover
        assert "1.00% volatility" not in html


def test_desk_listed_fund_score_keeps_rec_one_decimal(
    tmp_path: Path, monkeypatch
):
    """Live SXR8 rec ``score 28.4`` cannot sit beside a score-hidden fund chip."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setattr(backend, "API_KEY", "")
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-28T02:49:32Z",
                "crypto_leaders": [],
                "stock_breakouts": [],
                "listed_funds": [
                    {
                        "symbol": "SXR8.DE",
                        "theme": "us_equity",
                        "price": 742.7,
                        "pct_from_high": -1.6682113067655115,
                        "daily_change_pct": 0.6968924562069663,
                        "score": 28.363250194853865,
                    },
                    {
                        "symbol": "VWCE.DE",
                        "theme": "world_equity",
                        "price": 170.36,
                        "pct_from_high": -2.07,
                        "daily_change_pct": None,
                        "score": 28.3,
                    },
                    {
                        "symbol": "SLV",
                        "theme": "silver",
                        "price": 38.3,
                        "pct_from_high": -65.13,
                        "daily_change_pct": 1.16,
                        "score": True,
                    },
                ],
                "recommendations": [
                    {
                        "rank": 5,
                        "symbol": "SXR8.DE",
                        "asset_class": "etf",
                        "strategy": "fund",
                        "price": 742.7,
                        "score": 28.363250194853865,
                        "reasoning": "US equity fund · +0.70% 24h · -1.67% from 52w high",
                    }
                ],
            }
        )
    )
    report = (
        "PAPER SCAN OPPORTUNITY LIST\n"
        "Generated: 2026-12-28T02:49:32Z\n"
        "TOP RECOMMENDATIONS (Ranked by Opportunity Score)\n"
        "5      SXR8.DE      etf        fund             28.4  €    742.70  "
        "US equity fund · +0.70% 24h · -1.67% from 52w high\n"
        "End of Report\n"
    )
    (arch / "opportunities_latest.txt").write_text(report, encoding="utf-8")
    dated_json = (arch / "opportunities_latest.json").read_text(encoding="utf-8")
    (arch / "opportunities_20261228_024932.json").write_text(
        dated_json, encoding="utf-8"
    )
    (arch / "opportunities_20261228_024932.txt").write_text(
        report, encoding="utf-8"
    )
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    for path in ("/desk", "/desk/ideas", "/desk/screener"):
        html = client.get(path).text
        leftover = html.replace("score 28.4", "").replace("score 28.3", "")
        assert html.count("score 28.4") >= 2
        assert "score 28" not in leftover
        assert "score 28.3" in html
        assert "n/a score" in html
        assert "score 1<" not in leftover
    log = client.get("/desk/scan-log/2026-12-28")
    assert log.status_code == 200
    assert "score 28.4" in log.text
    assert "n/a score" in log.text


def test_scan_log_listed_fund_fallback_chips_speak_risk_notes(
    tmp_path: Path, monkeypatch
):
    """JSON stored SXR8 ``risk n/a`` while older scan-log fallback chips hid it."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setattr(backend, "API_KEY", "")
    archived = "risk n/a (stop ≥ entry)"
    note = "risk n/a"
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    payload = {
        "scan_time": "2026-12-21T08:12:00Z",
        "crypto_leaders": [],
        "stock_breakouts": [],
        "listed_funds": [
            {
                "symbol": "SXR8.DE",
                "theme": "us_equity",
                "price": 742.7,
                "pct_from_high": -1.6682113067655115,
                "daily_change_pct": 0.6968924562069663,
                "score": 28.4,
                "risk_note": archived,
            },
            {
                "symbol": "VWCE.DE",
                "theme": "world_equity",
                "price": 170.36,
                "pct_from_high": -2.07,
                "daily_change_pct": None,
                "score": 28.3,
            },
        ],
        "recommendations": [],
    }
    report = (
        "PAPER SCAN OPPORTUNITY LIST\n"
        "Generated: 2026-12-21T08:12:00Z\n"
        "TOP RECOMMENDATIONS (Ranked by Opportunity Score)\n"
        "End of Report\n"
    )
    (arch / "opportunities_20261221_081200.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )
    (arch / "opportunities_20261221_081200.txt").write_text(
        report, encoding="utf-8"
    )
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    log = client.get("/desk/scan-log/2026-12-21")
    assert log.status_code == 200
    assert 'id="scan-log-funds-h"' in log.text
    funds = log.text.split('id="scan-log-funds-h"', 1)[1].split("</section>", 1)[0]
    assert note in funds
    sxr8 = funds.split("SXR8.DE", 1)[1].split("VWCE.DE", 1)[0]
    assert note in sxr8
    vwce = funds.split("VWCE.DE", 1)[1]
    assert note not in vwce
    assert "score 28.4" in funds
    headed = report.replace(
        "End of Report\n",
        "LISTED FUNDS (ETF / metal ETC)\nEnd of Report\n",
    )
    (arch / "opportunities_20261221_081200.txt").write_text(
        headed, encoding="utf-8"
    )
    headed_log = client.get("/desk/scan-log/2026-12-21")
    assert headed_log.status_code == 200
    assert 'id="scan-log-funds-h"' not in headed_log.text


def test_desk_stock_breakout_score_keeps_rec_one_decimal(
    tmp_path: Path, monkeypatch
):
    """Live VZ rec ``score 39.2`` cannot sit beside a score-hidden breakout chip."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setattr(backend, "API_KEY", "")
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-28T04:01:33Z",
                "crypto_leaders": [],
                "listed_funds": [],
                "stock_breakouts": [
                    {
                        "symbol": "VZ",
                        "sector": "telecom",
                        "price": 51.29,
                        "pct_from_high": -0.7546439628482983,
                        "daily_change_pct": 0.8454581203303179,
                        "strength": "STRONG",
                    },
                    {
                        "symbol": "PG",
                        "sector": "consumer",
                        "price": 176.49,
                        "pct_from_high": -0.9818222621184919,
                        "daily_change_pct": 0.7765659795580504,
                        "strength": "STRONG",
                        "score": 39.01817773788151,
                    },
                    {
                        "symbol": "AMC",
                        "sector": "yahoo_mover",
                        "price": 3.91,
                        "pct_from_high": -1.5113350125944598,
                        "daily_change_pct": 3.713527851458889,
                        "strength": "MODERATE",
                        "score": True,
                    },
                ],
                "recommendations": [
                    {
                        "rank": 2,
                        "symbol": "VZ",
                        "asset_class": "stock",
                        "strategy": "breakout",
                        "price": 51.29,
                        "score": 39.2453560371517,
                        "reasoning": "STRONG breakout, -0.75% from 52w high · +0.85% 24h",
                    }
                ],
            }
        )
    )
    report = (
        "PAPER SCAN OPPORTUNITY LIST\n"
        "Generated: 2026-12-28T04:01:33Z\n"
        "TOP RECOMMENDATIONS (Ranked by Opportunity Score)\n"
        "2      VZ           stock      breakout         39.2  €     51.29  "
        "STRONG breakout, -0.75% from 52w high · +0.85% 24h\n"
        "STOCK BREAKOUTS (Near 52-Week Highs)\n"
        "Symbol     Sector               Price        24h%       From High    Strength\n"
        "VZ         telecom              €     51.29     +0.85%      -0.75% STRONG\n"
        "End of Report\n"
    )
    (arch / "opportunities_latest.txt").write_text(report, encoding="utf-8")
    dated_json = (arch / "opportunities_latest.json").read_text(encoding="utf-8")
    (arch / "opportunities_20261228_040133.json").write_text(
        dated_json, encoding="utf-8"
    )
    (arch / "opportunities_20261228_040133.txt").write_text(
        report, encoding="utf-8"
    )
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    for path in ("/desk", "/desk/ideas", "/desk/screener"):
        html = client.get(path).text
        leftover = html.replace("score 39.2", "").replace("score 39.0", "")
        assert html.count("score 39.2") >= 2
        assert "score 39" not in leftover
        assert "score 39.0" in html
        assert "n/a score" in html
        assert "score 1<" not in leftover
    log = client.get("/desk/scan-log/2026-12-28")
    assert log.status_code == 200
    assert "39.2" in log.text
    assert "Score" in log.text.split("STOCK BREAKOUTS", 1)[1]


def test_overview_holdings_last_keeps_book_thousands_separator(
    tmp_path: Path, monkeypatch
):
    """Live ETH Book ``last €1,579.50`` cannot sit beside Overview ``last €1579.50``."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setattr(backend, "API_KEY", "")
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-27T13:51:20Z",
                "crypto_leaders": [
                    {
                        "symbol": "BTC-USD",
                        "price": 49481.16,
                        "change_24h": 0.21,
                        "score": 11.5,
                    }
                ],
                "listed_funds": [],
                "recommendations": [],
                "stock_breakouts": [],
            }
        )
    )
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    book = client.get("/desk/book").text
    assert "last €49,481.16" in overview
    assert "last €49,481.16" in book
    leftover = overview.replace("€49,481.16", "")
    assert "€49481.16" not in leftover
    assert "last €49481.16" not in overview


def test_desk_crypto_stop_notes_keep_scan_last_thousands(
    tmp_path: Path, monkeypatch
):
    """Live ETH last ``€1,594.50`` cannot sit beside stop ``€1518.02``."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setattr(backend, "API_KEY", "")
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-27T15:01:18Z",
                "crypto_leaders": [
                    {
                        "symbol": "ETH-USD",
                        "price": 1594.50,
                        "change_24h": 1.12,
                        "score": 12.3,
                        "risk_note": "stop atr €1518.02 (−4.8%) · tgt +20% · R:R 4.2 (ok)",
                    },
                    {
                        "symbol": "BTC-USD",
                        "price": 49845.79,
                        "change_24h": 1.03,
                        "score": 12.3,
                        "risk_note": "stop atr €47277.76 (−5.2%) · tgt +20% · R:R 3.9 (ok)",
                    },
                ],
                "listed_funds": [],
                "recommendations": [],
                "stock_breakouts": [],
            }
        )
    )
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    for path in ("/desk/ideas", "/desk/screener"):
        html = client.get(path).text
        assert "stop atr €1,518.02" in html
        assert "stop atr €47,277.76" in html
        leftover = html.replace("€1,518.02", "").replace("€47,277.76", "")
        assert "€1518.02" not in leftover
        assert "€47277.76" not in leftover
        assert "(-4.80%)" in html
        assert "(-5.15%)" in html
        assert "−4.80%" not in html
        assert "−5.15%" not in html
        assert "−4.8%" not in html
        assert "−5.2%" not in html


def test_desk_book_fill_scores_keep_rec_one_decimal(
    tmp_path: Path, monkeypatch
):
    """Live ledger ``26.3`` cannot sit beside Book ``score 26``."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setattr(backend, "API_KEY", "")
    (tmp_path / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-12-19 01:15:20",
                "type": "BUY",
                "symbol": "ETH-USD",
                "quantity": 4.3902,
                "price": 1546.25,
                "commission": 16.97,
                "strategy": "momentum",
                "note": "+2.01% 24h momentum",
                "score": 26.3,
                "source": "scan",
            }
        )
        + "\n"
        + json.dumps(
            {
                "timestamp": "2026-12-19 01:20:00",
                "type": "SELL",
                "symbol": "ETH-USD",
                "quantity": 1.0,
                "price": 1600.0,
                "commission": 4.0,
                "profit_loss": 40.0,
                "profit_loss_pct": 2.6,
                "exit_reason": "tp",
                "note": "Profit target +2.6%",
            }
        )
        + "\n"
        + json.dumps(
            {
                "timestamp": "2026-12-19 02:00:00",
                "type": "BUY",
                "symbol": "BTC-USD",
                "quantity": 0.01,
                "price": 46245.54,
                "commission": 1.0,
                "strategy": "momentum",
                "note": "bool score must not invent",
                "score": True,
                "source": "scan",
            }
        )
        + "\n"
    )
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    html = client.get("/desk/book").text
    leftover = html.replace("score 26.3", "")
    assert html.count("score 26.3") >= 2
    assert "score 26" not in leftover
    assert "score True" not in html
    assert "score 1<" not in leftover


def test_desk_breadth_crypto_avg_keeps_tiny_nonzero(
    tmp_path: Path, monkeypatch
):
    """Live Recent days said ``2026-12-13 · -0.0%`` while daily stored ``-0.044%``."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setattr(backend, "API_KEY", "")
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-25T01:00:00Z",
                "crypto_leaders": [
                    {
                        "symbol": "BTC-USD",
                        "price": 48898.27,
                        "change_24h": 0.037,
                        "score": 17,
                    },
                    {
                        "symbol": "ETH-USD",
                        "price": 3500.0,
                        "change_24h": 0.037,
                        "score": 12,
                    },
                ],
                "listed_funds": [],
                "recommendations": [],
                "stock_breakouts": [],
            }
        )
    )
    (tmp_path / "scan_breadth_daily.json").write_text(
        json.dumps(
            [
                {
                    "day": "2026-12-13",
                    "scan_time": "2026-12-13T22:59:55Z",
                    "crypto_n": 2,
                    "crypto_up": 1,
                    "crypto_down": 1,
                    "crypto_avg_chg": -0.04405031193749592,
                    "crypto_big_movers": 0,
                    "stock_breakouts_n": 9,
                    "stock_within_5pct_high": 9,
                    "stock_scan_n": 98,
                    "stock_scan_up": 45,
                    "stock_scan_down": 53,
                }
            ]
        )
    )
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    html = client.get("/desk/breadth").text
    assert "Crypto avg 24h" in html
    assert "+0.04%" in html
    assert "2026-12-13" in html
    assert "-0.04%" in html
    assert "-0.0%" not in html
    assert "+0.0%" not in html


def test_desk_last_exit_and_book_keep_tiny_nonzero_pct(
    tmp_path: Path, monkeypatch
):
    """Book euros already named a tiny close while percent printed ``-0.0%``."""
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 99996.26,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 2.0,
                "commission_rate": 0.001,
                "last_updated": "2026-07-28T12:00:00",
            }
        )
    )
    (tmp_path / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-07-26 10:11:35",
                "type": "BUY",
                "symbol": "SPY",
                "quantity": 10,
                "price": 100,
                "commission": 1,
            }
        )
        + "\n"
        + json.dumps(
            {
                "timestamp": "2026-07-28 12:00:00",
                "type": "SELL",
                "symbol": "SPY",
                "quantity": 10,
                "price": 99.963,
                "commission": 1,
                "profit_loss": -0.37,
                "profit_loss_pct": -0.037,
                "exit_reason": "trim",
            }
        )
        + "\n"
    )
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    monkeypatch.setattr(backend, "API_KEY", "")
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk").text
    book = client.get("/desk/book").text
    assert "Last exit · SPY" in overview
    assert "€-0.37 · -0.04%" in overview
    assert "-0.004% vs start" in overview
    realized_strip = overview.split(">Realized</span>", 1)
    assert len(realized_strip) == 2
    assert "€-0.37 · -0.0004%" in realized_strip[1][:120]
    assert "-0.0%" not in realized_strip[1][:120]
    fees_strip = overview.split(">Fees</span>", 1)
    assert len(fees_strip) == 2
    assert "€2.00 · 0.002%" in fees_strip[1][:80]
    assert "0.0%" not in fees_strip[1][:80]
    breadth = client.get("/desk/breadth").text
    fee_drag = breadth.split(">Fee drag</span>", 1)
    assert len(fee_drag) == 2
    assert "€2.00 · 0.002%" in fee_drag[1][:80]
    assert "0.0%" not in fee_drag[1][:80]
    assert "<small>-0.04%</small>" in book
    assert "-0.0%</small>" not in book
    assert "€-0.37 · -0.0%" not in overview.split("Last exit", 1)[1][:180]


def test_desk_opportunities_signed_pct_refuse_invalid(
    tmp_path: Path, monkeypatch
):
    """Missing/bool archive % stay None — pulse does not invent flat or near-high."""
    data = tmp_path
    _seed_portfolio(data)
    arch = data / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-11-17T06:00:00",
                "recommendations": [],
                "crypto_leaders": [
                    {
                        "symbol": "BTC-USD",
                        "price": 60000,
                        "change_24h": True,
                        "score": 70,
                    },
                    {
                        "symbol": "ETH-USD",
                        "price": 3000,
                        "change_24h": None,
                        "score": 40,
                    },
                    {
                        "symbol": "SOL-USD",
                        "price": 150,
                        "change_24h": 3.0,
                        "score": 20,
                    },
                ],
                "stock_breakouts": [
                    {
                        "symbol": "AAPL",
                        "sector": "tech",
                        "price": 105,
                        "pct_from_high": False,
                        "strength": "STRONG",
                    },
                    {
                        "symbol": "MSFT",
                        "sector": "tech",
                        "price": 400,
                        "pct_from_high": 1.5,
                        "strength": "STRONG",
                    },
                ],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    snap = load_desk_snapshot(data)
    btc = next(c for c in snap["crypto_leaders"] if c["symbol"] == "BTC-USD")
    eth = next(c for c in snap["crypto_leaders"] if c["symbol"] == "ETH-USD")
    sol = next(c for c in snap["crypto_leaders"] if c["symbol"] == "SOL-USD")
    assert btc["change_24h"] is None
    assert eth["change_24h"] is None
    assert sol["change_24h"] == 3.0
    aapl = next(s for s in snap["stock_breakouts"] if s["symbol"] == "AAPL")
    msft = next(s for s in snap["stock_breakouts"] if s["symbol"] == "MSFT")
    assert aapl["pct_from_high"] is None
    assert msft["pct_from_high"] == 1.5
    sb = snap["scan_breadth"]
    assert sb["crypto_n"] == 3
    assert sb["crypto_up"] == 1
    assert sb["crypto_down"] == 0
    assert sb["crypto_flat"] == 0  # unavailable ≠ invent flat
    assert abs(sb["crypto_avg_chg"] - 3.0) < 1e-9
    assert sb["stock_within_5pct_high"] == 1  # MSFT only; bool AAPL refused


def test_desk_breadth_crypto_avg_refuses_empty_or_bool(
    tmp_path: Path, monkeypatch
):
    """No readable 24h % → crypto_avg_chg None (never invent flat 0.0 / True→1)."""
    data = tmp_path
    _seed_portfolio(data)
    arch = data / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-11-18T01:00:00",
                "recommendations": [],
                "crypto_leaders": [
                    {
                        "symbol": "BTC-USD",
                        "price": 60000,
                        "change_24h": True,
                        "score": 70,
                    },
                    {
                        "symbol": "ETH-USD",
                        "price": 3000,
                        "change_24h": None,
                        "score": 40,
                    },
                ],
                "stock_breakouts": [],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    snap = load_desk_snapshot(data)
    sb = snap["scan_breadth"]
    assert sb["crypto_n"] == 2
    assert sb["crypto_up"] == 0
    assert sb["crypto_down"] == 0
    assert sb["crypto_flat"] == 0
    assert sb["crypto_avg_chg"] is None
    hist = snap["scan_breadth_history"]
    assert hist
    assert hist[-1]["crypto_avg_chg"] is None
    daily = json.loads((data / "scan_breadth_daily.json").read_text())
    assert daily[-1]["crypto_avg_chg"] is None


def test_desk_breadth_stock_pulse_refuses_bool_counts(
    tmp_path: Path, monkeypatch
):
    """tradermonty #700/#655 + xang1234: True→1 must not invent stock A/D pulse."""
    data = tmp_path
    _seed_portfolio(data)
    arch = data / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-11-19T09:00:00",
                "recommendations": [],
                "crypto_leaders": [],
                "stock_breakouts": [],
                "stock_scan_pulse": {
                    "stock_scan_n": True,
                    "stock_scan_up": True,
                    "stock_scan_down": False,
                    "stock_scan_flat": True,
                    "stock_scan_near_high": True,
                },
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    snap = load_desk_snapshot(data)
    sb = snap["scan_breadth"]
    assert sb["stock_scan_n"] == 0
    assert sb["stock_scan_up"] == 0
    assert sb["stock_scan_down"] == 0
    assert sb["stock_scan_flat"] == 0
    assert sb["stock_scan_near_high"] == 0
    assert sb["stock_advance_pct"] is None
    daily = json.loads((data / "scan_breadth_daily.json").read_text())
    assert daily[-1]["stock_scan_n"] == 0
    assert daily[-1]["stock_scan_up"] == 0
    assert daily[-1]["stock_scan_down"] == 0
    assert daily[-1]["stock_scan_flat"] == 0


def test_desk_snapshot_refuses_invalid_holdings_cash(tmp_path: Path, monkeypatch):
    """Bool/gap qty·avg·cash must not invent €1 Overview lots or book cash."""
    data = tmp_path
    _seed_portfolio(data)
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": True,  # invent €1 start if floated
                "cash": False,
                "holdings": {
                    "AAPL": 10,
                    "BADQTY": True,
                    "BADPX": 5,
                    "ZERO": 0,
                },
                "avg_buy_price": {
                    "AAPL": 100,
                    "BADQTY": 50,
                    "BADPX": True,
                    "ZERO": 10,
                },
                "total_fees_paid": True,
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    snap = load_desk_snapshot(data, live_marks=False, price_fetcher=lambda _s: {})
    symbols = {h["symbol"] for h in snap["holdings"]}
    assert symbols == {"AAPL"}
    assert snap["cash"] == 0.0
    assert snap["cash_readable"] is False
    assert snap["initial"] is None  # bool seed → None, not invent €0.00
    assert snap["ret_pct"] is None
    assert snap["fees"] == 0.0
    assert snap["fees_readable"] is False
    aapl = snap["holdings"][0]
    assert aapl["quantity"] == 10.0
    assert aapl["avg_buy"] == 100.0
    assert aapl["cost_basis"] == 1000.0


def test_desk_snapshot_refuses_invalid_opportunity_price_score(
    tmp_path: Path, monkeypatch
):
    """Bool/gap price·score must not invent €1 / score 0 on Screener rows."""
    data = tmp_path
    _seed_portfolio(data)
    arch = data / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-11-17T18:00:00",
                "recommendations": [
                    {
                        "rank": 1,
                        "symbol": "ETH-USD",
                        "asset_class": "crypto",
                        "strategy": "momentum",
                        "score": True,
                        "reasoning": "test",
                    },
                    {
                        "rank": 2,
                        "symbol": "AAPL",
                        "asset_class": "stock",
                        "strategy": "breakout",
                        "score": 38.8,
                        "reasoning": "ok",
                    },
                ],
                "crypto_leaders": [
                    {
                        "symbol": "BTC-USD",
                        "price": True,
                        "change_24h": 1.0,
                        "score": False,
                        "volume_surge_pct": True,
                    },
                    {
                        "symbol": "ETH-USD",
                        "price": 3000,
                        "change_24h": 2.0,
                        "score": 40,
                        "volume_surge_pct": 12.5,
                    },
                ],
                "stock_breakouts": [
                    {
                        "symbol": "AAPL",
                        "sector": "tech",
                        "price": 0,
                        "pct_from_high": 1.0,
                        "strength": "STRONG",
                    },
                    {
                        "symbol": "MSFT",
                        "sector": "tech",
                        "price": 400,
                        "pct_from_high": 1.5,
                        "strength": "STRONG",
                    },
                ],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    snap = load_desk_snapshot(data, live_marks=False, price_fetcher=lambda _s: {})
    eth_rec = next(r for r in snap["recommendations"] if r["symbol"] == "ETH-USD")
    aapl_rec = next(r for r in snap["recommendations"] if r["symbol"] == "AAPL")
    assert eth_rec["score"] is None
    assert aapl_rec["score"] == 38.8
    btc = next(c for c in snap["crypto_leaders"] if c["symbol"] == "BTC-USD")
    eth = next(c for c in snap["crypto_leaders"] if c["symbol"] == "ETH-USD")
    assert btc["price"] is None
    assert btc["score"] is None
    assert btc["volume_surge_pct"] is None
    assert btc["volatility"] is None
    assert eth["price"] == 3000.0
    assert eth["score"] == 40.0
    assert eth["volume_surge_pct"] == 12.5
    aapl = next(s for s in snap["stock_breakouts"] if s["symbol"] == "AAPL")
    msft = next(s for s in snap["stock_breakouts"] if s["symbol"] == "MSFT")
    assert aapl["price"] is None
    assert msft["price"] == 400.0
    assert eth_rec["price"] == 3000.0
    assert aapl_rec["price"] is None
    # Book scan Score map reuses `_coerce_desk_score` (bool ETH rec / BTC False
    # cannot invent True→1.0); strip stays on book_risk, not snapshot top-level.


def test_desk_snapshot_heals_crypto_plus_minus_why(tmp_path: Path, monkeypatch):
    """Overview rec why must not keep archived ``+-`` beside signed chips."""
    data = tmp_path
    _seed_portfolio(data)
    arch = data / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-25T18:00:00",
                "recommendations": [
                    {
                        "rank": 1,
                        "symbol": "ETH-USD",
                        "asset_class": "crypto",
                        "strategy": "momentum",
                        "score": 13.0,
                        "change_24h": -0.64,
                        "reasoning": "+-0.64% 24h momentum, 6.5% volatility",
                    }
                ],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    snap = load_desk_snapshot(data, live_marks=False, price_fetcher=lambda _s: {})
    eth = snap["recommendations"][0]
    assert eth["reasoning"] == "-0.64% 24h momentum, 6.50% volatility"
    assert "+-" not in eth["reasoning"]


def test_ranked_recs_speak_scan_last_from_sleeve(tmp_path: Path, monkeypatch):
    """Ranked recs must name the scan last the sleeves already printed.

    Live Overview / Screener / Ideas rec rows omitted price while crypto
    leaders already showed BTC/ETH lasts. An omitted rec price backfills
    from the same scan's sleeve. A bool rec price stays n/a and does not
    invent €1 or borrow a quieter sibling last.
    """
    data = tmp_path
    _seed_portfolio(data)
    arch = data / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-23T09:54:04Z",
                "recommendations": [
                    {
                        "rank": 1,
                        "symbol": "ETH-USD",
                        "asset_class": "crypto",
                        "strategy": "momentum",
                        "score": 18.0,
                        "reasoning": "omitted last",
                    },
                    {
                        "rank": 2,
                        "symbol": "BTC-USD",
                        "asset_class": "crypto",
                        "strategy": "momentum",
                        "score": 19.0,
                        "price": True,
                        "reasoning": "bool last",
                    },
                    {
                        "rank": 3,
                        "symbol": "SXR8.DE",
                        "asset_class": "etf",
                        "strategy": "fund",
                        "score": 28.0,
                        "price": 741.02,
                        "reasoning": "stamped last",
                    },
                ],
                "crypto_leaders": [
                    {"symbol": "ETH-USD", "price": 1520.28, "score": 18},
                    {"symbol": "BTC-USD", "price": 47157.69, "score": 19},
                ],
                "listed_funds": [
                    {"symbol": "SXR8.DE", "price": 700.0, "score": 28},
                ],
            }
        )
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    snap = load_desk_snapshot(data, live_marks=False, price_fetcher=lambda _s: {})
    by_sym = {r["symbol"]: r for r in snap["recommendations"]}
    assert by_sym["ETH-USD"]["price"] == 1520.28
    assert by_sym["BTC-USD"]["price"] is None
    assert by_sym["SXR8.DE"]["price"] == 741.02
    monkeypatch.setattr(backend, "API_KEY", "")
    from starlette.testclient import TestClient

    html = TestClient(backend.app).get("/desk").text
    assert "€1,520.28" in html
    assert "€47,157.69" in html
    assert "4.715e+" not in html
    md = backend.opportunities_markdown().body.decode()
    assert "- **ETH-USD** (crypto) score=18 · €1,520.28 — omitted last" in md
    assert "- **BTC-USD** (crypto) score=19 · n/a — bool last" in md
    assert "- **SXR8.DE** (etf) score=28 · €741.02 — stamped last" in md
    # Sibling crypto leaders still name the scan last; the rec must not borrow it.
    assert "€47,157.69" in md
    assert "score=19 · €1" not in md
    assert "€47157.7" not in md


def test_opportunities_markdown_rewrites_dollar_scan_lasts(
    tmp_path: Path, monkeypatch
):
    """Workspace txt twin must stamp EUR lasts, not leftover Yahoo dollars."""
    monkeypatch.setattr(backend, "API_KEY", "")
    data = tmp_path
    _seed_portfolio(data)
    arch = data / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-23T11:02:18Z",
                "recommendations": [
                    {
                        "rank": 1,
                        "symbol": "BTC-USD",
                        "asset_class": "crypto",
                        "strategy": "momentum",
                        "score": 18.6,
                        "price": 47220.62,
                        "reasoning": "momentum",
                    }
                ],
                "crypto_leaders": [
                    {"symbol": "BTC-USD", "price": 47220.62, "score": 18.6}
                ],
            }
        )
    )
    (arch / "opportunities_latest.txt").write_text(
        "PAPER SCAN OPPORTUNITY LIST\n"
        "Generated: 2026-12-23T11:02:18Z\n"
        "Session: US closed · Xetra open · crypto live\n"
        "Coverage: 2 live scan\n"
        "BTC-USD      $   47,220.62     3.47%\n"
        "stop swing €189.24\n"
        "min volume $25M stays a volume note\n"
    )
    monkeypatch.setattr(backend, "DATA_DIR", data)
    md = backend.opportunities_markdown().body.decode()
    assert "€   47,220.62" in md
    assert "$   47,220.62" not in md
    assert "€189.24" in md
    assert "$25M" in md


def test_prices_from_scan_skips_bool_and_nan():
    prices = _prices_from_scan(
        {
            "stock_breakouts": [
                {"symbol": "AAPL", "price": True},
                {"symbol": "MSFT", "price": math.nan},
                {"symbol": "IBM", "price": 190.5},
            ],
            "crypto_leaders": [
                {"symbol": "BTC-USD", "price": False},
                {"symbol": "ETH-USD", "price": 3000.0},
            ],
            "listed_funds": [
                {"symbol": "SPY", "price": True},
                {"symbol": "GLD", "price": 180.25},
            ],
            "recommendations": [
                {"symbol": "IBM", "price": 1.0},
            ],
        }
    )
    assert prices == {"IBM": 190.5, "ETH-USD": 3000.0, "GLD": 180.25}


def test_desk_snapshot_invalid_scan_mark_falls_to_cost(tmp_path: Path):
    """Bool scan price must not mark the book at $1 (True→1.0)."""
    _seed_portfolio(tmp_path)
    arch = tmp_path / "archive" / "opportunities_latest.json"
    doc = json.loads(arch.read_text())
    for row in doc["stock_breakouts"]:
        if row.get("symbol") == "AAPL":
            row["price"] = True
    arch.write_text(json.dumps(doc))
    snap = load_desk_snapshot(
        tmp_path,
        live_marks=False,
        price_fetcher=lambda _syms: {},
    )
    aapl = next(h for h in snap["holdings"] if h["symbol"] == "AAPL")
    assert aapl["marked"] is False
    # Cost fills MV — never invent live last from avg (xang1234 refuse-shadow).
    assert aapl["last"] is None
    assert abs(float(aapl["market_value"]) - float(aapl["cost_basis"])) < 1e-9


def test_desk_snapshot_realized_refuses_bool_pnl(tmp_path: Path):
    """Overview realized must not invent True→€1 / flat or 0 into sell P&L sum."""
    _seed_portfolio(tmp_path)
    trades = (tmp_path / "trades.jsonl").read_text(encoding="utf-8").rstrip() + "\n"
    trades += (
        json.dumps(
            {
                "timestamp": "2026-07-29 12:00:00",
                "type": "SELL",
                "symbol": "BOOL",
                "quantity": 1,
                "price": 10,
                "commission": 1,
                "profit_loss": True,
            }
        )
        + "\n"
        + json.dumps(
            {
                "timestamp": "2026-07-29 13:00:00",
                "type": "SELL",
                "symbol": "OK",
                "quantity": 1,
                "price": 20,
                "commission": 1,
                "profit_loss": 2.5,
            }
        )
        + "\n"
    )
    (tmp_path / "trades.jsonl").write_text(trades, encoding="utf-8")
    snap = load_desk_snapshot(
        tmp_path,
        live_marks=False,
        price_fetcher=lambda _syms: {},
    )
    # Seed sell +9 + OK +2.5; bool True must not add +1.
    assert snap["realized"] == 11.5
    assert snap["sell_count"] == 3


def test_desk_snapshot_rich(tmp_path: Path):
    _seed_portfolio(tmp_path)
    snap = load_desk_snapshot(
        tmp_path,
        live_marks=False,
        price_fetcher=lambda _syms: {},
    )
    assert snap["cash"] == 5000
    assert snap["positions"] == 2
    assert snap["book_start"] == "2026-07-26"
    assert snap["book_age_days"] is not None
    assert snap["book_age_label"].startswith("2026-07-26 (")
    assert snap["realized"] == 9.0
    assert snap["buy_count"] == 1
    assert snap["sell_count"] == 1
    assert any(h["symbol"] == "BTC-USD" and h["kind"] == "crypto" for h in snap["holdings"])
    aapl = next(h for h in snap["holdings"] if h["symbol"] == "AAPL")
    assert aapl["marked"] is True
    assert aapl["last"] == 105
    assert aapl["unrealized"] > 0
    assert "unrealized_pct" in snap
    assert snap["unrealized_total"] == snap["market_value"] - snap["cost_basis_total"]
    if snap["cost_basis_total"]:
        expected = snap["unrealized_total"] / snap["cost_basis_total"] * 100
        assert abs(snap["unrealized_pct"] - expected) < 1e-6
    assert snap["recommendations"][0]["symbol"] == "ETH-USD"
    assert snap["pretrade_level"] in {"PASS", "WARN", "FAIL"}
    assert isinstance(snap["pretrade_notes"], list)
    assert isinstance(snap["soft_allows"], list)
    assert "ready" in snap["soft_allow_glance"]
    assert snap["soft_allow_glance"]["ready"] is False
    assert "ready" in snap["book_risk_glance"]
    assert snap["book_risk_glance"]["ready"] is True
    assert snap["book_risk_glance"]["posture"] in {"open", "at_cap", "overweight"}
    assert "eur" in snap["entry_size"]
    assert snap["entry_size"]["slots_open"] >= 0
    assert "ready" in snap["next_buy_glance"]
    assert snap["next_buy_glance"]["ready"] is True
    assert snap["crypto_leaders"][0]["symbol"] == "BTC-USD"
    assert len(snap["crypto_leaders"]) == 3  # top list capped for UI; pulse uses full scan
    assert "tone" in snap["scan_freshness"]
    assert snap["scan_freshness"]["ready"] is True
    assert snap["scan_freshness"]["tone"] in {"fresh", "aging", "stale", "unknown"}
    assert snap["stock_breakouts"][0]["symbol"] == "AAPL"
    assert snap["stock_breakouts"][0]["name"] == "Apple"
    sb = snap["scan_breadth"]
    assert sb["crypto_n"] == 3
    assert sb["crypto_up"] == 1
    assert sb["crypto_down"] == 1
    assert sb["crypto_flat"] == 1
    assert sb["crypto_big_movers"] == 1  # ETH −5%
    assert abs(sb["crypto_avg_chg"] - ((2.5 - 5.0 + 0.0) / 3)) < 1e-9
    assert sb["stock_breakouts_n"] == 2
    assert sb["stock_within_5pct_high"] == 1
    assert sb["near_high_pct"] == round(100.0 * 1 / 30, 1)
    assert sb["stock_scan_n"] == 30
    assert sb["stock_scan_up"] == 18
    assert sb["stock_scan_down"] == 10
    assert sb["stock_scan_batch"] == 30
    assert sb["stock_batch_priced_bit"] == ""
    assert sb["crypto_scan_n"] == 3
    assert "crypto 3" in sb["sleeve_coverage_bit"]
    assert "(-4.76%)" in str(snap["stock_breakouts"][0]["risk_note"])
    assert "−4.76%" not in str(snap["stock_breakouts"][0]["risk_note"])
    assert "−4.8%" not in str(snap["stock_breakouts"][0]["risk_note"])
    assert snap["scan_breadth_history"]
    assert snap["scan_breadth_history"][-1]["crypto_up"] == 1
    assert snap["scan_breadth_history"][-1]["stock_scan_batch"] == 30
    assert (tmp_path / "scan_breadth_daily.json").exists()
    assert any(h["symbol"] == "BTC-USD" and h["name"] == "Bitcoin" for h in snap["holdings"])
    assert "needs_agent=0" in snap["watchdog"]
    assert snap["mark_source"] in {"scan", "live+scan"}
    assert snap["mark_coverage"]["severity"] == "ok"
    assert snap["mark_coverage"]["bit"] == "price coverage ok · 2/2"
    assert "price coverage ok · 2/2" in snap["mark_note"]
    assert snap["ledger_health"]["severity"] == "ok"
    assert snap["ledger_health"]["line"] == "ledger ok"
    assert snap["github_ideas"] == []
    assert snap["github_watch_updates"] == 0
    assert snap["github_watch_has_digest"] is False
    assert snap["adopted_ideas"]
    assert snap["github_repos"] == []
    assert snap["github_watch_notes"] == []
    assert "ai_mode" in snap["runtime"]
    assert snap["runtime"]["max_positions"] == 5
    assert snap["runtime"]["promote_experiment_strategy"] is False
    assert "trader_version" in snap["runtime"]
    assert snap["runtime"]["python_expected"] == "3.11"
    assert "python_running" in snap["runtime"]
    assert "python_pin_ok" in snap["runtime"]
    assert "llm_key_set" in snap["runtime"]
    assert "regime_gate" in snap["runtime"]
    assert "rs_gate" in snap["runtime"]
    assert "breadth_gate" in snap["runtime"]
    assert "calm_streak_days" in snap["runtime"]
    assert "calm_hint" in snap["runtime"]
    assert "stock_regime" in snap["runtime"]
    assert "stock_regime_label" in snap["runtime"]
    assert "crypto_regime_label" in snap["runtime"]
    assert "regime_keep_prior_bit" in snap["runtime"]
    assert "regime_keep_prior_warn" in snap["runtime"]
    assert "regime_keep_prior_market" in snap["runtime"]
    assert "regime_keep_prior_market_pct" in snap["runtime"]
    assert "config_source" in snap["runtime"]
    # Never leak secrets into the desk snapshot
    assert "OPENAI_API_KEY" not in str(snap["runtime"])
    assert "api_key" not in str(snap["runtime"]).lower()


def test_github_watch_notes_include_last_commit_date(tmp_path: Path):
    _seed_portfolio(tmp_path)
    gw = tmp_path / "github_watch"
    gw.mkdir(parents=True, exist_ok=True)
    (gw / "latest.json").write_text(
        json.dumps(
            {
                "generated_at": "2026-07-26T10:27:37Z",
                "repo_count": 2,
                "checked_count": 2,
                "update_count": 0,
                "idea_bullets": [],
                "repos": [
                    {
                        "repo": "acme/old",
                        "url": "https://github.com/acme/old",
                        "why": "older tip",
                        "stars": 1,
                        "pushed_at": "2026-06-01T12:00:00Z",
                        "has_updates": False,
                        "tip_sha": "1111111111111111",
                        "tip_message": "Old idea",
                        "commits": [
                            {
                                "sha": "1111111111111111deadbeef",
                                "date": "2026-06-01T08:00:00Z",
                                "message": "Old idea",
                            }
                        ],
                    },
                    {
                        "repo": "acme/screener",
                        "url": "https://github.com/acme/screener",
                        "why": "test",
                        "stars": 3,
                        "pushed_at": "2026-07-20T12:00:00Z",
                        "has_updates": False,
                        "tip_sha": "abcdef0123456789",
                        "tip_message": "Tune breadth window",
                        "commits": [
                            {
                                "sha": "abcdef0123456789deadbeef",
                                "date": "2026-07-19T08:15:00Z",
                                "message": "Tune breadth window",
                            }
                        ],
                    },
                ],
            }
        )
    )
    snap = load_desk_snapshot(
        tmp_path,
        live_marks=False,
        price_fetcher=lambda _syms: {},
    )
    assert snap["github_watch_has_digest"] is True
    # Newest last_commit_at first (Quiet tips + repo list).
    assert snap["github_repos"][0]["repo"] == "acme/screener"
    assert snap["github_repos"][0]["last_commit_at"] == "2026-07-19"
    assert snap["github_repos"][1]["repo"] == "acme/old"
    assert "acme/screener: latest abcdef0 · 2026-07-19" in snap["github_watch_notes"][0]
    assert "acme/old:" in snap["github_watch_notes"][1]


def test_github_watch_digest_refuses_bool_counts(tmp_path: Path):
    """int(True)→1 must not invent Ideas «1 with new activity» / 1★."""
    _seed_portfolio(tmp_path)
    gw = tmp_path / "github_watch"
    gw.mkdir(parents=True, exist_ok=True)
    (gw / "latest.json").write_text(
        json.dumps(
            {
                "generated_at": "2026-11-22T20:56:09Z",
                "repo_count": True,
                "checked_count": False,
                "update_count": True,
                "idea_bullets": [],
                "repos": [
                    {
                        "repo": "acme/quiet",
                        "url": "https://github.com/acme/quiet",
                        "why": "test",
                        "stars": True,
                        "pushed_at": "2026-11-20T12:00:00Z",
                        "has_updates": False,
                        "tip_sha": "",
                        "tip_message": "",
                        "commits": [],
                    }
                ],
            }
        )
    )
    snap = load_desk_snapshot(
        tmp_path,
        live_marks=False,
        price_fetcher=lambda _syms: {},
    )
    assert snap["github_watch_updates"] == 0
    assert snap["github_watch_repos"] == 0
    assert snap["github_watch_checked"] == 0
    assert snap["github_repos"][0]["stars"] == 0


def test_desk_config_api_put(tmp_path: Path, monkeypatch):
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    bad = client.put("/desk/api/config", json={"ai_mode": "nope"})
    assert bad.status_code == 400
    secret = client.put("/desk/api/config", json={"api_key": "x", "ai_mode": "validate"})
    assert secret.status_code == 400
    ok = client.put(
        "/desk/api/config",
        json={
            "ai_mode": "validate",
            "ai_model": "gemma4:latest",
            "ai_multi_role": True,
            "regime_gate": True,
            "rs_gate": True,
            "breadth_gate": True,
            "fee_preset": "revolut_standard",
        },
    )
    assert ok.status_code == 200
    assert ok.json()["ai_mode"] == "validate"
    assert ok.json()["fee_preset"] == "revolut_standard"
    assert ok.json().get("rs_gate") is True
    assert ok.json().get("breadth_gate") is True
    assert abs(ok.json()["commission_rate"] - 0.0025) < 1e-9
    assert ok.json().get("audit_outcome") == "accepted"
    assert ok.json().get("action_id")
    assert ok.json().get("audit_outcome_recorded") is True
    assert ok.json().get("audit_stamp_bit") == "ok"
    assert " · ok" in str(ok.json().get("note") or "")
    # xang1234 #636: Save response + glance speak which knobs moved.
    assert isinstance(ok.json().get("changed"), list)
    assert ok.json().get("changed")
    assert str(ok.json().get("changed_bit") or "").startswith("Δ ")
    assert (tmp_path / "trader_config.json").exists()
    assert (tmp_path / "ops_actions.json").exists()
    got = client.get("/desk/api/config")
    assert got.status_code == 200
    assert got.json()["ai_mode"] == "validate"
    last_ops = str(got.json().get("last_ops_action") or "")
    assert "last config · accepted · ok" in last_ops
    assert "Δ " in last_ops


def test_desk_config_api_put_refuses_pending_in_flight(tmp_path: Path, monkeypatch):
    """Fresh hanging requested → 409; does not rewrite trader_config."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from stock_checker.ops_audit import append_ops_action
    from stock_checker.trader_config import save_trader_config
    from starlette.testclient import TestClient

    save_trader_config(tmp_path, {"ai_mode": "off"})
    append_ops_action(
        tmp_path,
        {
            "id": "hang",
            "action_id": "act-hang",
            "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "kind": "config",
            "outcome": "requested",
            "detail": {},
        },
    )
    client = TestClient(backend.app)
    refused = client.put(
        "/desk/api/config",
        json={"ai_mode": "validate", "fee_preset": "revolut_standard"},
    )
    assert refused.status_code == 409
    detail = str(refused.json().get("detail") or "")
    assert "in flight" in detail.lower()
    # Hang toast speaks · hang (preview/skip/agree parity; shared ownership).
    assert "ops shared · hang" in detail
    named = client.put(
        "/desk/api/config?account=anna",
        json={"ai_mode": "validate", "fee_preset": "revolut_standard"},
    )
    assert named.status_code == 409
    assert "ops shared · viewing anna · hang" in str(
        named.json().get("detail") or ""
    )
    # Prior saved row must remain (no silent overwrite).
    from stock_checker.trader_config import load_trader_config

    assert load_trader_config(tmp_path).get("ai_mode") == "off"


def test_desk_config_api_dry_run_preview_no_write(tmp_path: Path, monkeypatch):
    """xang1234 #636 confirm-first: dry_run returns impact without audit/write."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from stock_checker.ops_audit import load_ops_actions
    from stock_checker.trader_config import load_trader_config, save_trader_config
    from starlette.testclient import TestClient

    save_trader_config(
        tmp_path,
        {
            "ai_mode": "off",
            "fee_preset": "revolut_standard",
            "min_hold_hours": 24,
            "max_positions": 5,
        },
    )
    mtime_before = (tmp_path / "trader_config.json").stat().st_mtime_ns
    client = TestClient(backend.app)
    hot = client.put(
        "/desk/api/config?dry_run=1",
        json={
            "ai_mode": "off",
            "fee_preset": "revolut_standard",
            "min_hold_hours": 48,
            "max_positions": 5,
        },
    )
    assert hot.status_code == 200
    body = hot.json()
    assert body.get("dry_run") is True
    assert body.get("needs_confirm") is True
    assert body.get("changed_impact_severity") == "hot"
    assert "min_hold_hours" in (body.get("changed") or [])
    assert str(body.get("changed_bit") or "").startswith("Δ hot")
    assert "Continue?" in str(body.get("confirm") or "")
    # Mid-session fields always present on hot dry-run (may be empty off-hours).
    assert "open_cash" in body
    assert "session_bit" in body
    assert "mid_session" in body
    assert isinstance(body.get("open_cash"), list)
    if body.get("mid_session"):
        assert "mid session" in str(body.get("confirm") or "")
        assert body.get("session_bit")
    quiet = client.put(
        "/desk/api/config?dry_run=1",
        json={
            "ai_mode": "validate",
            "fee_preset": "revolut_standard",
            "min_hold_hours": 24,
            "max_positions": 5,
        },
    )
    assert quiet.status_code == 200
    q = quiet.json()
    assert q.get("needs_confirm") is False
    assert q.get("changed_impact_severity") == "quiet"
    assert q.get("confirm") == ""
    noop = client.put(
        "/desk/api/config?dry_run=1",
        json={
            "ai_mode": "off",
            "fee_preset": "revolut_standard",
            "min_hold_hours": 24,
            "max_positions": 5,
        },
    )
    assert noop.status_code == 200
    assert noop.json().get("changed") == []
    assert noop.json().get("needs_confirm") is False
    # Dry-run must not rewrite disk or append audit rows.
    assert (tmp_path / "trader_config.json").stat().st_mtime_ns == mtime_before
    assert load_trader_config(tmp_path).get("ai_mode") == "off"
    assert load_trader_config(tmp_path).get("min_hold_hours") == 24
    assert load_ops_actions(tmp_path) == []


def test_desk_config_api_put_refuses_noop(tmp_path: Path, monkeypatch):
    """xang1234 #623: equal knobs → 409 skipped; no trader_config rewrite."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from stock_checker.ops_audit import last_ops_action, load_ops_actions
    from stock_checker.trader_config import load_trader_config, save_trader_config
    from starlette.testclient import TestClient

    saved = save_trader_config(
        tmp_path,
        {
            "ai_mode": "validate",
            "ai_model": "gemma4:latest",
            "ai_multi_role": True,
            "regime_gate": True,
            "rs_gate": True,
            "breadth_gate": True,
            "fee_preset": "revolut_standard",
        },
    )
    mtime_before = (tmp_path / "trader_config.json").stat().st_mtime_ns
    client = TestClient(backend.app)
    refused = client.put(
        "/desk/api/config",
        json={
            "ai_mode": saved["ai_mode"],
            "ai_model": saved["ai_model"],
            "ai_multi_role": saved["ai_multi_role"],
            "regime_gate": saved["regime_gate"],
            "rs_gate": saved["rs_gate"],
            "breadth_gate": saved["breadth_gate"],
            "fee_preset": saved["fee_preset"],
        },
    )
    assert refused.status_code == 409
    assert "skipped" in str(refused.json().get("detail") or "").lower()
    assert (tmp_path / "trader_config.json").stat().st_mtime_ns == mtime_before
    assert load_trader_config(tmp_path).get("ai_mode") == "validate"
    last = last_ops_action(tmp_path, kind="config")
    assert last is not None
    assert last["outcome"] == "skipped"
    assert last.get("reason") == "no-op"
    # No requested/accepted pair for a refused no-op.
    assert [e["outcome"] for e in load_ops_actions(tmp_path)] == ["skipped"]
    from stock_checker.ops_audit import format_last_ops_action_bit

    assert "skipped · skip" in format_last_ops_action_bit(last)


def test_desk_ops_has_config_form(tmp_path: Path, monkeypatch):
    _seed_portfolio(tmp_path)
    from stock_checker.gate_audit import record_soft_allow

    record_soft_allow(tmp_path, "promote", "XYZ: skip_no_bars")
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    resp = client.get("/desk/ops")
    assert resp.status_code == 200
    assert 'data-ops-config' in resp.text
    assert 'id="ops-ai-mode"' in resp.text
    assert 'data-ops-logs' in resp.text
    assert 'id="ops-log-view"' in resp.text
    assert "Fail-open soft-allows" in resp.text
    assert "skip_no_bars" in resp.text
    assert "[promote]" in resp.text
    assert "breadth-glance" in resp.text
    assert "ops-breadth-h" in resp.text
    assert "breadth gate" in resp.text
    assert "ops-pretrade-h" in resp.text
    assert "pretrade-level" in resp.text
    assert "Buy-halt honesty before knobs" in resp.text
    assert "soft-allow-glance" in resp.text
    assert 'href="#soft-h"' in resp.text
    assert "Memory below" in resp.text
    assert "book-risk-glance" in resp.text
    assert "ops-book-risk-h" in resp.text
    assert "book limits" in resp.text
    assert "not a calibrated market-top probability" in resp.text
    assert "ops shared" in resp.text
    assert "ops-ownership" in resp.text
    assert "Ledger last fill" in resp.text
    assert "Portfolio updated" not in resp.text


def test_desk_ops_ledger_last_fill_names_ny_session_when_utc_rolled(
    tmp_path: Path, monkeypatch
):
    """Ops last-fill UTC Saturday must name the Friday NY session Book already spoke."""
    _seed_portfolio(tmp_path)
    doc = json.loads((tmp_path / "portfolio.json").read_text())
    doc["last_updated"] = "2026-12-19T01:15:20.758299"
    (tmp_path / "portfolio.json").write_text(json.dumps(doc))
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    resp = client.get("/desk/ops")
    assert resp.status_code == 200
    assert "Ledger last fill 2026-12-19T01:15:20.758299 · NY 2026-12-18" in resp.text
    doc["last_updated"] = "2026-12-22T16:00:00"
    (tmp_path / "portfolio.json").write_text(json.dumps(doc))
    same_day = client.get("/desk/ops")
    assert "Ledger last fill 2026-12-22T16:00:00" in same_day.text
    assert "NY 2026-12-22" not in same_day.text
    doc["last_updated"] = True
    (tmp_path / "portfolio.json").write_text(json.dumps(doc))
    bool_fill = client.get("/desk/ops")
    assert "Ledger last fill n/a" in bool_fill.text
    assert "Ledger last fill True" not in bool_fill.text
    assert "NY True" not in bool_fill.text
    cfg = client.get("/desk/api/config")
    assert cfg.status_code == 200
    assert cfg.json().get("ops_shared_ownership_bit") == "ops shared"
    assert cfg.json().get("ops_shared_ownership_warn") is False


def test_desk_ops_shared_ownership_named_account(tmp_path: Path, monkeypatch):
    """FinRobot ownership: named ?account= warns that Ops Save stays shared."""
    from stock_checker.paper_accounts import ensure_account_ledger

    _seed_portfolio(tmp_path)
    ensure_account_ledger(tmp_path, "anna")
    (tmp_path / "accounts" / "anna" / "portfolio.json").write_text(
        (tmp_path / "portfolio.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    resp = client.get("/desk/ops?account=anna")
    assert resp.status_code == 200
    assert "ops shared · viewing anna" in resp.text
    assert "ops-ownership warn" in resp.text
    # Footer quick links must keep Mode A viewing (countdown / Ops Save parity).
    assert 'href="/desk/ops?account=anna"' in resp.text
    assert 'href="/desk/screener?account=anna"' in resp.text
    assert 'href="/desk/book?account=anna"' in resp.text
    home = client.get("/desk?account=anna")
    assert home.status_code == 200
    # Glance deep-links stamp account before #fragment when the strip renders.
    assert "desk_href" not in home.text  # filter applied, not leaked
    if "pretrade-glance-link" in home.text:
        assert 'href="/desk?account=anna"' in home.text
    cfg = client.get("/desk/api/config?account=anna")
    assert cfg.status_code == 200
    body = cfg.json()
    assert body.get("ops_shared_ownership_bit") == "ops shared · viewing anna"
    assert body.get("ops_shared_ownership_warn") is True
    # Save still hits shared trader_config; audit stamps viewing + ops_scope.
    # Response also speaks ownership so the toast cannot look per-ledger.
    put = client.put(
        "/desk/api/config?account=anna",
        json={"ai_mode": "validate", "ai_model": "gemma4:latest"},
    )
    assert put.status_code == 200, put.text
    put_body = put.json()
    assert put_body.get("ops_scope") == "shared"
    # Successful Save toast speaks stamp=open · agree (pin/dry-run stay absolute).
    assert put_body.get("ops_shared_ownership_bit") == (
        "ops shared · viewing anna · agree"
    )
    assert put_body.get("ops_shared_ownership_warn") is True
    assert "ops shared · viewing anna · agree" in str(put_body.get("note") or "")
    dry = client.put(
        "/desk/api/config?account=anna&dry_run=1",
        json={"ai_mode": "off", "ai_model": "gemma4:latest"},
    )
    assert dry.status_code == 200, dry.text
    dry_body = dry.json()
    assert dry_body.get("ops_scope") == "shared"
    # Dry-run speaks · preview (pin absolute; Save · agree) — nothing stamped.
    assert dry_body.get("ops_shared_ownership_bit") == (
        "ops shared · viewing anna · preview"
    )
    assert dry_body.get("ops_shared_ownership_warn") is True
    assert "ops shared · viewing anna · preview" in str(
        dry_body.get("note") or ""
    )
    from stock_checker.ops_audit import last_ops_action

    last = last_ops_action(tmp_path, kind="config")
    detail = (last or {}).get("detail") or {}
    assert detail.get("ops_scope") == "shared"
    assert detail.get("viewing") == "anna"
    from stock_checker.ops_audit import format_last_ops_action_bit

    assert "shared · via anna · agree" in format_last_ops_action_bit(
        last, viewing="anna"
    )
    # Skipped no-op also stamps ownership (surface≠mutation on refuse path).
    skip = client.put(
        "/desk/api/config?account=anna",
        json={"ai_mode": "validate", "ai_model": "gemma4:latest"},
    )
    assert skip.status_code == 409, skip.text
    # Refuse toast speaks · skip (preview/agree parity; audit already stamped).
    assert "ops shared · viewing anna · skip" in str(
        skip.json().get("detail") or ""
    )
    skipped = last_ops_action(tmp_path, kind="config")
    skip_detail = (skipped or {}).get("detail") or {}
    assert (skipped or {}).get("outcome") == "skipped"
    assert skip_detail.get("ops_scope") == "shared"
    assert skip_detail.get("viewing") == "anna"
    assert "shared · via anna" in format_last_ops_action_bit(skipped)
    # Legacy Save toast also speaks · agree (warn-only named hid calm confirm).
    legacy_put = client.put(
        "/desk/api/config",
        json={"ai_mode": "off", "ai_model": "gemma4:latest"},
    )
    assert legacy_put.status_code == 200, legacy_put.text
    legacy_body = legacy_put.json()
    assert legacy_body.get("ops_shared_ownership_bit") == "ops shared · agree"
    assert "ops shared · agree" in str(legacy_body.get("note") or "")
    assert legacy_body.get("audit_stamp_bit") == "ok"
    assert " · ok" in str(legacy_body.get("note") or "")
    # Static Ops Save must not drop ?account= (surface≠mutation stamp).
    desk_js = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "desk.js"
    ).read_text(encoding="utf-8")
    assert "function opsConfigUrl(" in desk_js
    assert 'params.get("account")' in desk_js
    assert "ops_shared_ownership_bit" in desk_js
    # Toast · ok / · thin (not bare · audited) — last-action accepted · ok parity.
    assert "audit_stamp_bit" in desk_js
    assert '" · audited"' not in desk_js
    assert 'stamp === "thin"' in desk_js
    # Stamp-miss ownership · thin must not double-append · thin beside agree.
    assert "ownHasThin" in desk_js
    # Mode A: countdown reload must keep ?account= (Ops Save parity).
    assert "function reloadSafe(" in desk_js
    assert "window.location.search" in desk_js
    assert "path + search" in desk_js
    # Charts glance deep-links + /desk/api/charts fetch (JS-built) must stamp
    # ?account= — footer/Jinja already covered; Charts SPA was still bare.
    charts_js = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "static"
        / "charts.js"
    ).read_text(encoding="utf-8")
    assert "function deskAccountHref(" in charts_js
    assert 'params.get("account")' in charts_js
    assert "deskAccountHref(\"/desk/breadth\")" in charts_js
    assert "deskAccountHref(\"/desk/api/charts\")" in charts_js
    assert 'link.href = "/desk' not in charts_js
    # Mode A dual-path: API must honor ?account= for book series (not stamp-only).
    charts_anna = client.get("/desk/api/charts?account=anna")
    assert charts_anna.status_code == 200
    charts_body = charts_anna.json()
    assert charts_body.get("account") == "anna"
    assert "equity" in charts_body and "allocation" in charts_body


def test_root_redirect_mode_a_account_preserve(tmp_path: Path, monkeypatch):
    """FinRobot / Mode A: /?account= must land on /desk?account= (not bare /desk)."""
    from stock_checker.paper_accounts import ensure_account_ledger

    _seed_portfolio(tmp_path)
    ensure_account_ledger(tmp_path, "anna")
    (tmp_path / "accounts" / "anna" / "portfolio.json").write_text(
        (tmp_path / "portfolio.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    bare = client.get("/", follow_redirects=False)
    assert bare.status_code == 302
    assert bare.headers["location"] == "/desk"
    named = client.get("/?account=anna", follow_redirects=False)
    assert named.status_code == 302
    assert named.headers["location"] == "/desk?account=anna"
    # Follow once: named book surface, not legacy root label.
    land = client.get("/?account=anna", follow_redirects=True)
    assert land.status_code == 200
    assert "paper · account anna" in land.text


def test_openbb_health_finrobot_last_known_llm(tmp_path: Path, monkeypatch):
    """FinRobot: /health speaks last-known unreachable from AI memory.

    Liveness stays ok; Workspace cannot hide a dead Ollama behind ledger-ok.
    Shared DATA_DIR — named ?account= does not fork AI memory. ai_mode=off
    stays quiet.
    """
    from stock_checker.ai_validate_memory import record_ai_validate

    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setattr(backend, "API_KEY", "")
    (tmp_path / "trader_config.json").write_text(
        json.dumps({"ai_mode": "validate", "ai_model": "gemma4:latest"}),
        encoding="utf-8",
    )
    record_ai_validate(
        tmp_path,
        {
            "action": "HOLD",
            "parse_mode": "unavailable",
            "llm_unreachable": "connect",
            "reasons": ["ollama_error:connect"],
        },
        symbol="AAPL",
        kept=True,
    )
    h = backend.health()
    assert h["ok"] is True
    assert h["ai_mode"] == "validate"
    assert h["llm_unreachable"] == "connect"
    assert "unreachable · connect" in h["ai"]
    assert "last known" in h["ai"]
    assert h["llm_unreachable_freshness"] in {"", "fresh", "aging", "stale"}

    named = backend.health(account="anna")
    assert named["ok"] is True
    assert named["account"] == "anna"
    assert named["llm_unreachable"] == "connect"

    (tmp_path / "trader_config.json").write_text(
        json.dumps({"ai_mode": "off"}),
        encoding="utf-8",
    )
    off = backend.health()
    assert off["ok"] is True
    assert off["ai_mode"] == "off"
    assert off["llm_unreachable"] == ""
    assert "unreachable" not in off["ai"]


def test_openbb_portfolio_markdown_finrobot_last_known_llm(
    tmp_path: Path, monkeypatch
):
    """FinRobot: /portfolio_markdown speaks last-known unreachable.

    Health-only left Workspace summary looking like a calm book while Ops
    already named a dead Ollama. Shared DATA_DIR — named ?account= does not
    fork AI memory. ai_mode=off stays quiet on unreachable.
    """
    from stock_checker.ai_validate_memory import record_ai_validate

    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setattr(backend, "API_KEY", "")
    (tmp_path / "trader_config.json").write_text(
        json.dumps({"ai_mode": "validate", "ai_model": "gemma4:latest"}),
        encoding="utf-8",
    )
    record_ai_validate(
        tmp_path,
        {
            "action": "HOLD",
            "parse_mode": "unavailable",
            "llm_unreachable": "connect",
            "reasons": ["ollama_error:connect"],
        },
        symbol="AAPL",
        kept=True,
    )
    md = backend.portfolio_markdown().body.decode()
    assert "**AI:**" in md
    assert "unreachable · connect" in md
    assert "last known" in md

    named = backend.portfolio_markdown(account="anna").body.decode()
    assert "unreachable · connect" in named

    (tmp_path / "trader_config.json").write_text(
        json.dumps({"ai_mode": "off"}),
        encoding="utf-8",
    )
    off_md = backend.portfolio_markdown().body.decode()
    assert "unreachable" not in off_md
    assert "rules only" in off_md
    # Debate memory is independent of ai_mode (ring already recorded).
    assert "**Debate:**" in off_md
    assert "unavailable" in off_md


def test_openbb_portfolio_markdown_speaks_debate_unavailable(
    tmp_path: Path, monkeypatch
):
    """FinRobot: /portfolio_markdown speaks Debate when validate memory has rows.

    Health / opportunities already named unavailable ownership; a calm
    Workspace book summary must not hide dead-LLM Ideas mix. Shared
    DATA_DIR — named ?account= does not fork. Empty ring quiet.
    """
    from stock_checker.ai_validate_memory import record_ai_validate

    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setattr(backend, "API_KEY", "")
    quiet = backend.portfolio_markdown().body.decode()
    assert "**Debate:**" not in quiet

    record_ai_validate(
        tmp_path,
        {
            "action": "HOLD",
            "parse_mode": "unavailable",
            "llm_unreachable": "connect",
            "reasons": ["ollama_error:connect"],
        },
        symbol="AAPL",
        kept=True,
    )
    md = backend.portfolio_markdown().body.decode()
    assert "**Debate:**" in md
    assert "unavailable" in md

    named = backend.portfolio_markdown(account="anna").body.decode()
    assert "**Debate:**" in named
    assert "unavailable" in named


def test_openbb_debate_widgets_speak_honesty_cascade(
    tmp_path: Path, monkeypatch
):
    """Clipped Debate glance alone cannot hide lean/Δ on Workspace widgets.

    Host openbb_health_honesty already appends structured cascade; markdown
    / opportunities Debate: must match (FinRobot / portfolio AI / xang1234).
    """
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setattr(backend, "API_KEY", "")
    clipped = {
        "debate": "3 unavailable · hot · 75%",
        "debate_tone": "aging",
        "debate_unavailable": 3,
        "debate_ring_n": 4,
        "debate_unavailable_share_pct": 75.0,
        "debate_unavailable_share_severity": "hot",
        "debate_contentful_n": 1,
        "debate_contentful_share_pct": 25.0,
        "debate_contentful_share_severity": "thin",
        "debate_unavailable_vs_contentful_lean": (
            "unavailable vs contentful align · hot|thin"
        ),
        "debate_unavailable_vs_contentful_lean_warn": False,
        "debate_unavailable_vs_contentful_delta_pp": 50,
        "debate_unavailable_vs_contentful_delta_severity": "wide",
        "debate_unavailable_vs_contentful_lean_vs_delta": "align · wide",
        "debate_unavailable_vs_contentful_lean_vs_delta_warn": False,
        "debate_unavailable_vs_contentful_delta_lead": "unavailable",
        "debate_unavailable_vs_contentful_delta_lead_size": 3.0,
        "debate_unavailable_vs_contentful_delta_lead_louder_pct": 75.0,
        "debate_unavailable_vs_contentful_delta_lead_quieter_pct": 25.0,
        "debate_unavailable_vs_contentful_delta_lead_size_sides": (
            "unavail 75% · content 25%"
        ),
    }
    monkeypatch.setattr(
        backend, "_widget_debate_health", lambda _d: clipped
    )
    label = backend._widget_debate_label()
    assert label is not None
    assert "unavailable vs contentful align · hot|thin" in label
    assert "Δ wide · +50pp" in label
    assert "Δ lead · unavailable" in label
    assert "Δ lead size · 3×" in label
    assert "unavail 75% · content 25%" in label

    md = backend.portfolio_markdown().body.decode()
    assert "**Debate:**" in md
    assert "unavailable vs contentful align · hot|thin" in md
    assert "Δ lead · unavailable" in md

    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-15T00:00:00",
                "recommendations": [],
                "crypto_leaders": [],
                "stock_breakouts": [],
                "listed_funds": [],
            }
        ),
        encoding="utf-8",
    )
    opp = backend.opportunities_markdown().body.decode()
    assert "**Debate:**" in opp
    assert "unavailable vs contentful align · hot|thin" in opp
    assert "Δ lead size · 3×" in opp


def test_opportunities_markdown_speaks_last_known_llm_unreachable(
    tmp_path: Path, monkeypatch
):
    """FinRobot llm_probe: opportunities speak shared last-known LLM class.

    Health / portfolio_markdown / Charts already named unreachable; a calm
    Workspace opportunities pin must not hide a dead Ollama. ``ai_mode=off``
    stays rules-only quiet on unreachable. Shared archive — not per-account.
    """
    from stock_checker.ai_validate_memory import record_ai_validate

    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setattr(backend, "API_KEY", "")
    (tmp_path / "trader_config.json").write_text(
        json.dumps({"ai_mode": "validate", "ai_model": "gemma4:latest"}),
        encoding="utf-8",
    )
    quiet = {
        "scan_time": "2026-12-14T00:00:00",
        "recommendations": [],
        "crypto_leaders": [],
        "stock_breakouts": [],
        "listed_funds": [],
    }
    (arch / "opportunities_latest.json").write_text(
        json.dumps(quiet), encoding="utf-8"
    )
    record_ai_validate(
        tmp_path,
        {
            "action": "HOLD",
            "parse_mode": "unavailable",
            "llm_unreachable": "timeout",
            "reasons": ["ollama_error:timeout"],
        },
        symbol="MSFT",
        kept=True,
    )
    md = backend.opportunities_markdown().body.decode()
    assert "**AI:**" in md
    assert "unreachable · timeout" in md
    assert "last known" in md
    assert "nothing current · 0 · quiet" in md
    # FinRobot debate memory: sole-unavailable ring must speak on Workspace
    # opportunities (desk Debate glance peer) — calm pin hid ownership.
    assert "**Debate:**" in md
    assert "unavailable" in md

    (tmp_path / "trader_config.json").write_text(
        json.dumps({"ai_mode": "off"}),
        encoding="utf-8",
    )
    off_md = backend.opportunities_markdown().body.decode()
    assert "unreachable" not in off_md
    assert "rules only" in off_md
    # Debate memory is independent of ai_mode (ring already recorded).
    assert "**Debate:**" in off_md
    assert "unavailable" in off_md


def test_openbb_health_speaks_debate_unavailable(tmp_path: Path, monkeypatch):
    """FinRobot: /health speaks desk Debate glance when validate memory has rows.

    Opportunities Debate: peer — Workspace liveness cannot hide dead-LLM
    unavailable ownership that desk Overview already named. Empty ring quiet.
    Shared DATA_DIR — named ?account= does not fork AI memory.
    Also stamps structured unavailable ownership cascade (share / vs
    contentful / lean) so a clipped debate line alone cannot hide fields
    Overview already computed (realized /health cascade peer).
    """
    from stock_checker.ai_validate_memory import record_ai_validate

    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setattr(backend, "API_KEY", "")
    quiet = backend.health()
    assert quiet["ok"] is True
    assert quiet["debate"] == ""
    assert quiet["debate_unavailable"] == 0
    assert quiet["debate_unavailable_share_pct"] is None

    record_ai_validate(
        tmp_path,
        {
            "action": "HOLD",
            "parse_mode": "unavailable",
            "llm_unreachable": "connect",
            "reasons": ["ollama_error:connect"],
        },
        symbol="AAPL",
        kept=True,
    )
    h = backend.health()
    assert h["ok"] is True
    assert "unavailable" in h["debate"]
    assert h["debate_tone"] in {"ok", "aging", "warn", "fresh", "stale", ""}
    # Sole-unavailable ring → hot · 100% + vs 0 contentful · thin · 0%.
    assert h["debate_unavailable"] == 1
    assert h["debate_ring_n"] == 1
    assert h["debate_unavailable_share_pct"] == 100.0
    assert h["debate_unavailable_share_severity"] == "hot"
    assert h["debate_contentful_n"] == 0
    assert h["debate_contentful_share_pct"] == 0.0
    assert h["debate_contentful_share_severity"] == "thin"

    named = backend.health(account="anna")
    assert named["ok"] is True
    assert "unavailable" in named["debate"]
    assert named["debate_unavailable"] == 1
    assert named["debate_unavailable_share_pct"] == 100.0


def test_openbb_health_debate_uses_scan_clock(tmp_path: Path, monkeypatch):
    """Workspace Debate must use the same scan clock as desk Ideas.

    Live /health said ``clash · soft stale`` while Overview already said
    ``clash · debate fresh · cash aging``. Health called the glance
    without ``scan_time``, so cash clash stayed silent and the clip
    named the next soft-allow clash. A bool scan clock must not invent
    a cash clash.
    """
    from datetime import datetime, timedelta, timezone

    from openbb_backend.desk import build_ai_debate_glance
    from stock_checker.ai_validate_memory import record_ai_validate

    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setattr(backend, "API_KEY", "")
    (tmp_path / "trader_config.json").write_text(
        json.dumps({"ai_mode": "validate", "ai_model": "gemma4:latest"}),
        encoding="utf-8",
    )
    now = datetime.now(timezone.utc)
    fresh_at = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    stale_soft = (now - timedelta(hours=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    record_ai_validate(
        tmp_path,
        {"action": "HOLD", "confidence": "MEDIUM", "score": 20, "reasons": ["tape"]},
        symbol="VWCE.DE",
        kept=True,
    )
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": fresh_at,
                "recommendations": [],
                "crypto_leaders": [],
                "stock_breakouts": [],
                "listed_funds": [],
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "gate_soft_allows.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": stale_soft,
                        "gate": "rs",
                        "reason": "ANT RS unknown — short history — allow",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    desk = build_ai_debate_glance(tmp_path, scan_time=fresh_at)
    bare = build_ai_debate_glance(tmp_path)
    h = backend.health()
    assert h["debate"] == desk["line"]
    cash = str(desk.get("debate_vs_cash_clock_clash") or "")
    if cash:
        assert "cash" in h["debate"]
        assert h["debate"] != bare["line"]
        md = backend.portfolio_markdown().body.decode()
        assert "**Debate:**" in md
        assert "cash" in md
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": True,
                "recommendations": [],
                "crypto_leaders": [],
                "stock_breakouts": [],
                "listed_funds": [],
            }
        ),
        encoding="utf-8",
    )
    bool_h = backend.health()
    bool_bare = build_ai_debate_glance(tmp_path)
    assert bool_h["debate"] == bool_bare["line"]
    assert "cash aging" not in bool_h["debate"]
    assert "cash fresh" not in bool_h["debate"]


def test_openbb_health_speaks_laya_off(tmp_path: Path, monkeypatch):
    """Workspace must name LAYA off, not hide it behind Debate-only AI."""
    from openbb_backend.desk import build_laya_glance

    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.delenv("LAYA_BASE_URL", raising=False)
    monkeypatch.delenv("JEV_BASE_URL", raising=False)
    monkeypatch.delenv("LAYA_ADVISORY", raising=False)
    desk = build_laya_glance(tmp_path)
    h = backend.health()
    assert h["laya"] == desk["line"]
    assert "no LAYA" in h["laya"] or "off" in h["laya"]
    md = backend.portfolio_markdown().body.decode()
    assert "**LAYA:**" in md
    opp = backend.opportunities_markdown().body.decode()
    assert "**LAYA:**" in opp
    # Tables stay calm when advisory is off; markdown still names no URL.
    hold = backend.portfolio_table()
    fills = backend.trades_table()
    assert all("LAYA" not in str(r.get("symbol") or "") for r in hold)
    assert all("advisory on" not in str(r.get("symbol") or "") for r in hold)
    assert all("no LAYA" not in str(r.get("symbol") or "") for r in hold)
    assert all("advisory on" not in str(r.get("symbol") or "") for r in fills)
    assert all("no LAYA" not in str(r.get("symbol") or "") for r in fills)


def test_openbb_health_laya_uses_scan_clock(tmp_path: Path, monkeypatch):
    """Workspace LAYA must use the same scan clock as desk Overview.

    Health without ``scan_time`` leaves cash clash silent, so a clipped
    LAYA line can name the next peer clash while Overview already says
    ``clash · laya fresh · cash aging``. A bool scan clock must not
    invent a cash clash.
    """
    from datetime import datetime, timedelta, timezone

    from openbb_backend.desk import build_laya_glance

    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("LAYA_BASE_URL", "http://laya.test")
    monkeypatch.setenv("LAYA_ADVISORY", "1")
    monkeypatch.setenv("LAYA_MODEL", "laya:en")
    now = datetime.now(timezone.utc)
    fresh_at = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    stale_soft = (now - timedelta(hours=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    (tmp_path / "laya_decisions.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": fresh_at,
                        "symbol": "VWCE.DE",
                        "ok": True,
                        "fail_open": False,
                        "reason": "ok",
                        "entry": "hold",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": fresh_at,
                "recommendations": [],
                "crypto_leaders": [],
                "stock_breakouts": [],
                "listed_funds": [],
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "gate_soft_allows.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": stale_soft,
                        "gate": "rs",
                        "reason": "ANT RS unknown — short history — allow",
                    }
                ]
            }
        )
        + "\n",
        encoding="utf-8",
    )
    desk = build_laya_glance(tmp_path, scan_time=fresh_at)
    bare = build_laya_glance(tmp_path)
    h = backend.health()
    assert h["laya"] == desk["line"]
    cash = str(desk.get("laya_vs_cash_clock_clash") or "")
    if cash:
        assert "cash" in h["laya"]
        assert h["laya"] != bare["line"]
        md = backend.portfolio_markdown().body.decode()
        assert "**LAYA:**" in md
        assert "cash" in md
        opp = backend.opportunities_markdown().body.decode()
        assert "**LAYA:**" in opp
        assert "cash" in opp
        hold = backend.portfolio_table()
        fills = backend.trades_table()
        assert "advisory on" in str(hold[0].get("symbol") or "")
        assert "cash" in str(hold[0].get("symbol") or "")
        assert hold[0]["quantity"] is None
        assert "advisory on" in str(fills[0].get("symbol") or "")
        assert "cash" in str(fills[0].get("symbol") or "")
        assert fills[0]["fill_ok"] is False
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": True,
                "recommendations": [],
                "crypto_leaders": [],
                "stock_breakouts": [],
                "listed_funds": [],
            }
        ),
        encoding="utf-8",
    )
    bool_h = backend.health()
    bool_bare = build_laya_glance(tmp_path)
    assert bool_h["laya"] == bool_bare["line"]
    assert "cash aging" not in bool_h["laya"]
    assert "cash fresh" not in bool_h["laya"]
    bool_hold = backend.portfolio_table()
    assert "advisory on" in str(bool_hold[0].get("symbol") or "")
    assert "cash aging" not in str(bool_hold[0].get("symbol") or "")
    assert "cash fresh" not in str(bool_hold[0].get("symbol") or "")


def test_openbb_table_widgets_speak_laya_when_advisory_on(
    tmp_path: Path, monkeypatch
):
    """Holdings/fills must name house LAYA advisory-on, not hide it.

    Health / markdown already spoke the desk LAYA glance. A calm
    Workspace holdings or fills table that only prepends unavailable
    Debate still looks like Ollama is the only advisory. Off stays
    quiet on tables. Mode A named books share the host glance.
    """
    from stock_checker.paper_accounts import ensure_account_ledger

    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("LAYA_BASE_URL", "http://laya.test")
    monkeypatch.setenv("LAYA_ADVISORY", "1")
    monkeypatch.setenv("LAYA_MODEL", "laya:en")
    hold = backend.portfolio_table()
    fills = backend.trades_table()
    assert "advisory on" in str(hold[0].get("symbol") or "")
    assert hold[0]["quantity"] is None
    assert "advisory on" in str(fills[0].get("symbol") or "")
    assert fills[0]["fill_ok"] is False
    ensure_account_ledger(tmp_path, "anna")
    named = backend.portfolio_table(account="anna")
    assert "advisory on" in str(named[0].get("symbol") or "")


def test_openbb_table_widgets_speak_last_known_llm_unreachable(
    tmp_path: Path, monkeypatch
):
    """FinRobot llm_probe: portfolio/trades tables prepend last-known LLM.

    Markdown / health / Charts / opportunities already named unreachable; a
    calm Workspace holdings or fills table must not hide a dead Ollama.
    Shared host memory — named ?account= does not fork. ai_mode=off quiet.
    Also prepend Debate when the ring names unavailable (health peer) so
    ai_mode=off cannot hide dead-LLM Ideas ownership on calm tables.
    """
    from stock_checker.ai_validate_memory import record_ai_validate
    from stock_checker.paper_accounts import ensure_account_ledger

    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setattr(backend, "API_KEY", "")
    (tmp_path / "trader_config.json").write_text(
        json.dumps({"ai_mode": "validate", "ai_model": "gemma4:latest"}),
        encoding="utf-8",
    )
    record_ai_validate(
        tmp_path,
        {
            "action": "HOLD",
            "parse_mode": "unavailable",
            "llm_unreachable": "auth",
            "reasons": ["ollama_error:auth"],
        },
        symbol="AAPL",
        kept=True,
    )
    hold = backend.portfolio_table()
    assert hold
    # Debate (unavailable) prepends first; AI unreachable follows.
    assert "unavailable" in hold[0]["symbol"]
    assert hold[0]["quantity"] is None
    assert any("unreachable · auth" in str(r.get("symbol") or "") for r in hold)
    assert any("last known" in str(r.get("symbol") or "") for r in hold)

    fills = backend.trades_table()
    assert fills
    assert "unavailable" in fills[0]["symbol"]
    assert fills[0]["fill_ok"] is False
    assert any("unreachable · auth" in str(r.get("symbol") or "") for r in fills)

    ensure_account_ledger(tmp_path, "anna")
    named = backend.portfolio_table(account="anna")
    assert "unavailable" in named[0]["symbol"]
    assert any("unreachable · auth" in str(r.get("symbol") or "") for r in named)

    (tmp_path / "trader_config.json").write_text(
        json.dumps({"ai_mode": "off"}),
        encoding="utf-8",
    )
    off_hold = backend.portfolio_table()
    assert all("unreachable" not in str(r.get("symbol") or "") for r in off_hold)
    # Debate memory is independent of ai_mode.
    assert any("unavailable" in str(r.get("symbol") or "") for r in off_hold)
    off_fills = backend.trades_table()
    assert all("unreachable" not in str(r.get("symbol") or "") for r in off_fills)
    assert any("unavailable" in str(r.get("symbol") or "") for r in off_fills)


def test_openbb_widgets_mode_a_account_ledger_dual_path(
    tmp_path: Path, monkeypatch
):
    """FinRobot / Mode A: OpenBB portfolio/trades/?health honor ?account=.

    Charts API already dual-pathed named ledgers; Workspace widgets still
    read legacy root only — so a friend watching anna on desk saw MSFT on
    OpenBB. Opportunities stay shared archive (not asserted here).
    """
    from stock_checker.paper_accounts import ensure_account_ledger

    _seed_portfolio(tmp_path)
    # Distinct legacy root so a wrong path cannot look like anna.
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 50000,
                "holdings": {"MSFT": 5},
                "avg_buy_price": {"MSFT": 200},
                "total_fees_paid": 2,
                "last_updated": "2026-12-10T12:00:00",
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-12-10 10:00:00",
                "type": "BUY",
                "symbol": "MSFT",
                "quantity": 5,
                "price": 200,
                "commission": 2,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    ensure_account_ledger(tmp_path, "anna")
    anna = tmp_path / "accounts" / "anna"
    (anna / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 100000,
                "cash": 90000,
                "holdings": {"AAPL": 10},
                "avg_buy_price": {"AAPL": 100},
                "total_fees_paid": 1,
                "last_updated": "2026-12-10T12:00:00",
            }
        ),
        encoding="utf-8",
    )
    (anna / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-12-10 09:00:00",
                "type": "BUY",
                "symbol": "AAPL",
                "quantity": 10,
                "price": 100,
                "commission": 1,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setattr(backend, "API_KEY", "")
    from starlette.testclient import TestClient

    client = TestClient(backend.app)

    root_rows = client.get("/portfolio_table").json()
    assert str(root_rows[0]["symbol"]).startswith("Learn ·")
    assert any(r.get("symbol") == "MSFT" for r in root_rows)
    anna_rows = client.get("/portfolio_table?account=anna").json()
    assert str(anna_rows[0]["symbol"]).startswith("Learn ·")
    anna_aapl = next(r for r in anna_rows if r.get("symbol") == "AAPL")
    assert anna_aapl["cost_basis"] == 1000.0

    root_md = client.get("/portfolio_markdown").text
    assert "**Book:** account" not in root_md
    assert "€50,000.00" in root_md  # legacy cash
    anna_md = client.get("/portfolio_markdown?account=anna").text
    assert "**Book:** account anna" in anna_md
    assert "€90,000.00" in anna_md
    assert "€50,000.00" not in anna_md

    root_trades = client.get("/trades_table").json()
    assert str(root_trades[0]["symbol"]).startswith("Learn ·")
    assert any(r.get("symbol") == "MSFT" for r in root_trades)
    anna_trades = client.get("/trades_table?account=anna").json()
    assert str(anna_trades[0]["symbol"]).startswith("Learn ·")
    assert any(r.get("symbol") == "AAPL" for r in anna_trades)

    root_h = client.get("/health").json()
    assert root_h["ok"] is True
    assert "account" not in root_h
    assert root_h["portfolio_exists"] is True
    assert root_h["last_exit_ready"] is False
    assert "**Last exit:**" not in root_md
    assert "**Last exit:**" not in anna_md
    anna_h = client.get("/health?account=anna").json()
    assert anna_h["ok"] is True
    assert anna_h["last_exit_ready"] is False
    assert anna_h["account"] == "anna"
    assert anna_h["portfolio_exists"] is True
    assert anna_h["ledger_status"] == "ok"

    bad = client.get("/portfolio_table?account=BAD!")
    assert bad.status_code == 400


def test_openbb_widgets_mode_a_missing_damaged_ledger_honesty(
    tmp_path: Path, monkeypatch
):
    """FinRobot / Mode A / xang1234: OpenBB speaks missing|damaged ledger.

    Dual-path + widgets.json/apps.json already route named books; a missing
    or corrupt shell must not look like a quiet empty €n/a Workspace book
    (desk Overview missing/damaged peer).
    """
    _seed_portfolio(tmp_path)
    # Empty shell dir without portfolio.json → missing
    (tmp_path / "accounts" / "ghost").mkdir(parents=True, exist_ok=True)
    # Corrupt portfolio → damaged
    bad = tmp_path / "accounts" / "broken"
    bad.mkdir(parents=True, exist_ok=True)
    (bad / "portfolio.json").write_text("{not-json", encoding="utf-8")
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setattr(backend, "API_KEY", "")
    from starlette.testclient import TestClient

    client = TestClient(backend.app)

    miss_md = client.get("/portfolio_markdown?account=ghost").text
    assert "**Book:** account ghost · missing ledger" in miss_md
    assert "Initial capital" not in miss_md
    miss_rows = client.get("/portfolio_table?account=ghost").json()
    assert len(miss_rows) == 1
    assert miss_rows[0]["symbol"] == "missing ledger"
    assert miss_rows[0]["quantity"] is None
    miss_trades = client.get("/trades_table?account=ghost").json()
    assert len(miss_trades) == 1
    assert miss_trades[0]["symbol"] == "missing ledger"
    assert miss_trades[0]["fill_ok"] is False
    miss_h = client.get("/health?account=ghost").json()
    assert miss_h["account"] == "ghost"
    assert miss_h["ledger_status"] == "missing"
    assert miss_h["trades_status"] == "missing"
    assert miss_h["portfolio_exists"] is False

    dmg_md = client.get("/portfolio_markdown?account=broken").text
    assert "**Book:** account broken · damaged ledger" in dmg_md
    assert "Initial capital" not in dmg_md
    dmg_rows = client.get("/portfolio_table?account=broken").json()
    assert len(dmg_rows) == 1
    assert dmg_rows[0]["symbol"] == "damaged ledger"
    assert dmg_rows[0]["cost_basis"] is None
    dmg_trades = client.get("/trades_table?account=broken").json()
    assert len(dmg_trades) == 1
    assert dmg_trades[0]["symbol"] == "damaged ledger"
    assert dmg_trades[0]["type"] == "—"
    dmg_h = client.get("/health?account=broken").json()
    assert dmg_h["account"] == "broken"
    assert dmg_h["ledger_status"] == "damaged"
    assert dmg_h["trades_status"] == "missing"
    assert dmg_h["portfolio_exists"] is True  # file exists; content unusable

    ok_h = client.get("/health?account=anna").json()
    # anna was never seeded here — also missing
    assert ok_h.get("ledger_status") == "missing"
    assert ok_h.get("trades_status") == "missing"
    root_h = client.get("/health").json()
    # Seeded root portfolio → ok (race-board silence is paper_accounts only)
    assert root_h.get("ledger_status") == "ok"
    assert root_h.get("trades_status") == "ok"


def test_openbb_widgets_legacy_root_missing_damaged_ledger_honesty(
    tmp_path: Path, monkeypatch
):
    """xang1234 #885 + portfolio AI: legacy root OpenBB refuses quiet empty.

    Named Mode A honesty already spoke; bare widgets still used ``_load_json``
    → ``{}`` / ``[]`` when root ``portfolio.json`` was absent/corrupt — calm
    empty book lie. Desk pin already reads root via ``_portfolio_file_status``.
    """
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setattr(backend, "API_KEY", "")
    from starlette.testclient import TestClient

    client = TestClient(backend.app)

    miss_md = client.get("/portfolio_markdown").text
    assert "**Book:** legacy · missing ledger" in miss_md
    assert "Initial capital" not in miss_md
    miss_rows = client.get("/portfolio_table").json()
    assert len(miss_rows) == 1
    assert miss_rows[0]["symbol"] == "missing ledger"
    assert miss_rows[0]["quantity"] is None
    miss_trades = client.get("/trades_table").json()
    assert len(miss_trades) == 1
    assert miss_trades[0]["symbol"] == "missing ledger"
    assert miss_trades[0]["fill_ok"] is False
    miss_h = client.get("/health").json()
    assert "account" not in miss_h
    assert miss_h["ledger_status"] == "missing"
    assert miss_h["trades_status"] == "missing"
    assert miss_h["portfolio_exists"] is False

    (tmp_path / "portfolio.json").write_text("{not-json", encoding="utf-8")
    dmg_md = client.get("/portfolio_markdown").text
    assert "**Book:** legacy · damaged ledger" in dmg_md
    assert "Initial capital" not in dmg_md
    dmg_rows = client.get("/portfolio_table").json()
    assert len(dmg_rows) == 1
    assert dmg_rows[0]["symbol"] == "damaged ledger"
    assert dmg_rows[0]["cost_basis"] is None
    dmg_trades = client.get("/trades_table").json()
    assert len(dmg_trades) == 1
    assert dmg_trades[0]["symbol"] == "damaged ledger"
    assert dmg_trades[0]["type"] == "—"
    dmg_h = client.get("/health").json()
    assert dmg_h["ledger_status"] == "damaged"
    assert dmg_h["trades_status"] == "missing"
    assert dmg_h["portfolio_exists"] is True  # file exists; content unusable


def test_openbb_widgets_missing_damaged_trades_shard_honesty(
    tmp_path: Path, monkeypatch
):
    """xang1234 #885 + portfolio AI + tradermonty #411: trades shard alone.

    Portfolio-ok books still returned calm ``[]`` / ``Trades logged: 0`` /
    ``€0.00`` realized when ``trades.jsonl`` was absent or wholly corrupt —
    never-traded lie. Desk ``build_ledger_health`` already names the shard.
    """
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setattr(backend, "API_KEY", "")
    from starlette.testclient import TestClient

    # Usable portfolio, no trades file → missing trades (not calm empty fills)
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0,
            }
        ),
        encoding="utf-8",
    )
    client = TestClient(backend.app)

    miss_md = client.get("/portfolio_markdown").text
    assert "**Trades logged:** missing trades" in miss_md
    assert "**Realized P&L (sells):** n/a" in miss_md
    miss_trades = client.get("/trades_table").json()
    assert len(miss_trades) == 1
    assert miss_trades[0]["symbol"] == "missing trades"
    assert miss_trades[0]["fill_ok"] is False
    miss_h = client.get("/health").json()
    assert miss_h["ledger_status"] == "ok"
    assert miss_h["trades_status"] == "missing"

    # Present but wholly corrupt → damaged trades
    (tmp_path / "trades.jsonl").write_text("not-json\n{]\n", encoding="utf-8")
    dmg_md = client.get("/portfolio_markdown").text
    assert "**Trades logged:** damaged trades" in dmg_md
    assert "**Realized P&L (sells):** n/a" in dmg_md
    dmg_trades = client.get("/trades_table").json()
    assert len(dmg_trades) == 1
    assert dmg_trades[0]["symbol"] == "damaged trades"
    assert dmg_trades[0]["type"] == "—"
    dmg_h = client.get("/health").json()
    assert dmg_h["ledger_status"] == "ok"
    assert dmg_h["trades_status"] == "damaged"

    # Empty but present file → genuine zero fills (calm [] / 0 is honest)
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    ok_md = client.get("/portfolio_markdown").text
    assert "**Trades logged:** 0" in ok_md
    assert "**Realized P&L (sells):** €0.00" in ok_md
    assert client.get("/trades_table").json() == []
    ok_h = client.get("/health").json()
    assert ok_h["trades_status"] == "ok"

    # Named Mode A parity
    anna = tmp_path / "accounts" / "anna"
    anna.mkdir(parents=True, exist_ok=True)
    (anna / "portfolio.json").write_text(
        (tmp_path / "portfolio.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    anna_miss = client.get("/trades_table?account=anna").json()
    assert anna_miss[0]["symbol"] == "missing trades"
    anna_h = client.get("/health?account=anna").json()
    assert anna_h["account"] == "anna"
    assert anna_h["ledger_status"] == "ok"
    assert anna_h["trades_status"] == "missing"


def test_openbb_widgets_skipped_holdings_honesty(
    tmp_path: Path, monkeypatch
):
    """Null/ghost open-lot keys must not look like a smaller clean book.

    xang1234 #885 + portfolio AI + tradermonty #700: ``_portfolio_lots_ok``
    tolerates ``qty is None`` (ledger stays ok) while ``/portfolio_table``
    silent-``continue`` hid the ghost beside GOOD — calm ``Positions: 1``.
    Bool/gap lots still mark the whole book ``damaged`` (existing path).
    Quiet numeric zero lots stay silent (not skipped).
    """
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setattr(backend, "API_KEY", "")
    from starlette.testclient import TestClient

    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 9000,
                "holdings": {
                    "GOOD": 2,
                    "GHOST": None,
                    "ZERO": 0,
                },
                "avg_buy_price": {
                    "GOOD": 50,
                    "GHOST": 10,
                    "ZERO": 10,
                },
                "total_fees_paid": 1,
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    client = TestClient(backend.app)

    sole_holdings_thin = (
        "thin shards clash · holdings thin · trades ok · hot · 1/2 · vs 1 ok · 50%"
        " · thin vs ok clash · thin hot · ok ok · Δ thin · 0pp · lean vs Δ align · thin"
    )
    skipped_cascade = (
        "skipped holdings · 1 unreadable lot · hot · 50% · vs 1 usable · 50%"
        " · skipped vs usable clash · skipped hot · usable ok"
        " · Δ thin · 0pp · lean vs Δ align · thin"
    )
    positions_cascade = (
        "1 · 1 skipped · hot · 50% · vs 1 usable · 50%"
        " · skipped vs usable clash · skipped hot · usable ok"
        " · Δ thin · 0pp · lean vs Δ align · thin"
    )
    rows = client.get("/portfolio_table").json()
    # Thin-shards first (refuse quiet-clean opposite/sole) + skipped + usable.
    assert len(rows) == 3
    assert rows[0]["symbol"] == sole_holdings_thin
    assert rows[0]["quantity"] is None
    assert rows[1]["symbol"] == skipped_cascade
    assert rows[1]["quantity"] is None
    assert rows[2]["symbol"] == "GOOD"
    assert rows[2]["quantity"] == 2.0
    # Trades table must not look calm when only holdings are thin.
    sole_hold_trades = client.get("/trades_table").json()
    assert sole_hold_trades[0]["symbol"] == sole_holdings_thin
    assert sole_hold_trades[0]["fill_ok"] is False
    md = client.get("/portfolio_markdown").text
    assert f"**Positions:** {positions_cascade}" in md
    assert "**Holdings (cost basis):** €100.00" in md
    h = client.get("/health").json()
    assert h["ledger_status"] == "ok"
    # Health must not stay calm ok after markdown/table already named ghosts
    # (trades_status=thin peer). Absolute K ≠ ownership share; skipped% ≠ usable.
    assert h["holdings_status"] == "thin"
    assert h["holdings_skipped"] == 1
    assert h["holdings_skipped_share_pct"] == 50.0
    assert h["holdings_skipped_share_severity"] == "hot"
    assert h["holdings_usable"] == 1
    assert h["holdings_usable_share_pct"] == 50.0
    assert h["holdings_usable_share_severity"] == ""
    # hot + mid usable → clash; 0pp → thin Δ (Mode A / Screener Δ peer).
    assert (
        h["holdings_skipped_vs_usable_lean"]
        == "skipped vs usable clash · skipped hot · usable ok"
    )
    assert h["holdings_skipped_vs_usable_lean_warn"] is True
    assert h["holdings_skipped_vs_usable_delta_pp"] == 0
    assert h["holdings_skipped_vs_usable_delta_severity"] == "thin"
    assert h["holdings_skipped_vs_usable_lean_vs_delta"] == "align · thin"
    assert h["holdings_skipped_vs_usable_lean_vs_delta_warn"] is False
    assert h["holdings_skipped_vs_usable_delta_lead"] == ""
    assert h["holdings_skipped_vs_usable_delta_lead_size"] is None
    # Empty trades.jsonl is ok — sole holdings thin must speak clash + 1/2 + 0pp Δ.
    assert h["trades_status"] == "ok"
    assert h["thin_shards"] == sole_holdings_thin
    assert h["thin_shards_warn"] is True
    assert h["thin_shards_n"] == 1
    assert h["thin_shards_share_pct"] == 50.0
    assert h["thin_shards_share_severity"] == "hot"
    assert h["thin_shards_ok"] == 1
    assert h["thin_shards_ok_share_pct"] == 50.0
    assert h["thin_shards_ok_share_severity"] == ""
    assert h["thin_shards_vs_ok_lean"] == (
        "thin vs ok clash · thin hot · ok ok"
    )
    assert h["thin_shards_vs_ok_lean_warn"] is True
    assert h["thin_shards_vs_ok_delta_pp"] == 0
    assert h["thin_shards_vs_ok_delta_severity"] == "thin"
    assert h["thin_shards_vs_ok_lean_vs_delta"] == "align · thin"
    assert h["thin_shards_vs_ok_lean_vs_delta_warn"] is False
    assert h["thin_shards_vs_ok_delta_lead"] == ""

    # Ghost-only holdings → sentinel (not calm cash-only [])
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {"GHOST": None},
                "avg_buy_price": {"GHOST": 10},
                "total_fees_paid": 0,
            }
        ),
        encoding="utf-8",
    )
    all_ghost = client.get("/portfolio_table").json()
    assert len(all_ghost) == 2
    assert all_ghost[0]["symbol"].startswith(
        "thin shards clash · holdings thin · trades ok"
    )
    assert all_ghost[1]["symbol"] == (
        "skipped holdings · 1 unreadable lot · hot · 100%"
        " · vs 0 usable · thin · 0%"
        " · skipped vs usable align · hot|thin"
        " · Δ wide · +100pp · lean vs Δ align · wide"
        " · Δ lead · skipped"
    )
    all_md = client.get("/portfolio_markdown").text
    assert (
        "**Positions:** 0 · 1 skipped · hot · 100% · vs 0 usable · thin · 0%"
        " · skipped vs usable align · hot|thin"
        " · Δ wide · +100pp · lean vs Δ align · wide"
        " · Δ lead · skipped"
        in all_md
    )
    all_h = client.get("/health").json()
    assert all_h["ledger_status"] == "ok"
    assert all_h["holdings_status"] == "thin"
    assert all_h["holdings_skipped"] == 1
    assert all_h["holdings_skipped_share_pct"] == 100.0
    assert all_h["holdings_skipped_share_severity"] == "hot"
    assert all_h["holdings_usable"] == 0
    assert all_h["holdings_usable_share_pct"] == 0.0
    assert all_h["holdings_usable_share_severity"] == "thin"
    assert (
        all_h["holdings_skipped_vs_usable_lean"]
        == "skipped vs usable align · hot|thin"
    )
    assert all_h["holdings_skipped_vs_usable_lean_warn"] is False
    # 100−0 = +100pp → wide; adverse hot|thin + wide warns.
    assert all_h["holdings_skipped_vs_usable_delta_pp"] == 100
    assert all_h["holdings_skipped_vs_usable_delta_severity"] == "wide"
    assert all_h["holdings_skipped_vs_usable_lean_vs_delta"] == "align · wide"
    assert all_h["holdings_skipped_vs_usable_lean_vs_delta_warn"] is True
    # +100pp → Δ lead · skipped; quieter 0% → size silent (all-skipped).
    assert all_h["holdings_skipped_vs_usable_delta_lead"] == "skipped"
    assert all_h["holdings_skipped_vs_usable_delta_lead_size"] is None

    # Clean book → holdings_status ok (not stuck thin)
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 9000,
                "holdings": {"GOOD": 2, "ZERO": 0},
                "avg_buy_price": {"GOOD": 50, "ZERO": 10},
                "total_fees_paid": 1,
            }
        ),
        encoding="utf-8",
    )
    clean_h = client.get("/health").json()
    assert clean_h["ledger_status"] == "ok"
    assert clean_h["holdings_status"] == "ok"
    assert clean_h["holdings_skipped"] == 0
    assert clean_h["holdings_skipped_share_pct"] is None
    assert clean_h["holdings_usable_share_pct"] is None
    assert clean_h["holdings_skipped_vs_usable_lean"] == ""
    assert clean_h["holdings_skipped_vs_usable_lean_warn"] is False
    assert clean_h["holdings_skipped_vs_usable_delta_pp"] is None
    assert clean_h["holdings_skipped_vs_usable_lean_vs_delta"] == ""
    assert clean_h["holdings_skipped_vs_usable_delta_lead"] == ""
    assert clean_h["holdings_skipped_vs_usable_delta_lead_size"] is None
    assert clean_h["thin_shards"] == ""
    assert clean_h["thin_shards_warn"] is False
    assert clean_h["thin_shards_n"] == 0
    assert clean_h["thin_shards_share_pct"] is None
    assert clean_h["thin_shards_share_severity"] == ""
    assert clean_h["thin_shards_ok"] == 0
    assert clean_h["thin_shards_ok_share_pct"] is None
    assert clean_h["thin_shards_ok_share_severity"] == ""
    assert clean_h["thin_shards_vs_ok_lean"] == ""
    assert clean_h["thin_shards_vs_ok_lean_warn"] is False
    assert clean_h["thin_shards_vs_ok_delta_pp"] is None
    assert clean_h["thin_shards_vs_ok_delta_severity"] == ""
    assert clean_h["thin_shards_vs_ok_lean_vs_delta"] == ""
    assert clean_h["thin_shards_vs_ok_lean_vs_delta_warn"] is False

    # Named Mode A parity
    anna = tmp_path / "accounts" / "anna"
    anna.mkdir(parents=True, exist_ok=True)
    (anna / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 9000,
                "holdings": {"GOOD": 1, "GHOST": None},
                "avg_buy_price": {"GOOD": 100, "GHOST": 1},
                "total_fees_paid": 0,
            }
        ),
        encoding="utf-8",
    )
    (anna / "trades.jsonl").write_text("", encoding="utf-8")
    anna_rows = client.get("/portfolio_table?account=anna").json()
    assert anna_rows[0]["symbol"] == (
        "thin shards clash · holdings thin · trades ok · hot · 1/2 · vs 1 ok · 50%"
        " · thin vs ok clash · thin hot · ok ok · Δ thin · 0pp · lean vs Δ align · thin"
    )
    assert anna_rows[1]["symbol"] == (
        "skipped holdings · 1 unreadable lot · hot · 50% · vs 1 usable · 50%"
        " · skipped vs usable clash · skipped hot · usable ok"
        " · Δ thin · 0pp · lean vs Δ align · thin"
    )
    assert anna_rows[2]["symbol"] == "GOOD"
    anna_md = client.get("/portfolio_markdown?account=anna").text
    assert (
        "**Positions:** 1 · 1 skipped · hot · 50% · vs 1 usable · 50%"
        " · skipped vs usable clash · skipped hot · usable ok"
        " · Δ thin · 0pp · lean vs Δ align · thin"
        in anna_md
    )
    anna_h = client.get("/health?account=anna").json()
    assert anna_h["ledger_status"] == "ok"
    assert anna_h["holdings_status"] == "thin"
    assert anna_h["holdings_skipped"] == 1
    assert anna_h["holdings_skipped_share_pct"] == 50.0
    assert anna_h["holdings_skipped_share_severity"] == "hot"
    assert anna_h["holdings_usable"] == 1
    assert anna_h["holdings_usable_share_pct"] == 50.0
    assert anna_h["holdings_usable_share_severity"] == ""
    assert (
        anna_h["holdings_skipped_vs_usable_lean"]
        == "skipped vs usable clash · skipped hot · usable ok"
    )
    assert anna_h["holdings_skipped_vs_usable_lean_warn"] is True
    assert anna_h["holdings_skipped_vs_usable_delta_pp"] == 0
    assert anna_h["holdings_skipped_vs_usable_delta_severity"] == "thin"
    assert anna_h["holdings_skipped_vs_usable_lean_vs_delta"] == "align · thin"
    assert anna_h["holdings_skipped_vs_usable_lean_vs_delta_warn"] is False
    assert anna_h["holdings_skipped_vs_usable_delta_lead"] == ""
    assert anna_h["holdings_skipped_vs_usable_delta_lead_size"] is None
    assert anna_h["thin_shards"] == (
        "thin shards clash · holdings thin · trades ok · hot · 1/2 · vs 1 ok · 50% · thin vs ok clash · thin hot · ok ok · Δ thin · 0pp · lean vs Δ align · thin"
    )
    assert anna_h["thin_shards_n"] == 1
    assert anna_h["thin_shards_share_severity"] == "hot"


def test_openbb_widgets_thin_trades_shard_honesty(
    tmp_path: Path, monkeypatch
):
    """Desk ledger-thin peer: partial trades.jsonl must not look clean.

    xang1234 #885 + portfolio AI + tradermonty #411: good rows still speak,
    but ``trades_status=ok`` + bare ``Trades logged: N`` hid dropped junk.
    Table also prepends a ``thin trades · K bad line(s)`` warn sentinel so
    Workspace fill lists cannot look clean after markdown/health already spoke.
    """
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setattr(backend, "API_KEY", "")
    from starlette.testclient import TestClient

    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 9000,
                "holdings": {"AAPL": 1},
                "avg_buy_price": {"AAPL": 100},
                "total_fees_paid": 1,
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text(
        '{"type":"BUY","symbol":"AAPL","quantity":1,"price":100,'
        '"commission":1}\n'
        "not-json\n"
        '{"type":"SELL","symbol":"MSFT","quantity":1,"price":110,'
        '"commission":1,"profit_loss":9}\n',
        encoding="utf-8",
    )
    client = TestClient(backend.app)

    sole_trades_thin = (
        "thin shards clash · trades thin · holdings ok · hot · 1/2 · vs 1 ok · 50%"
        " · thin vs ok clash · thin hot · ok ok · Δ thin · 0pp · lean vs Δ align · thin"
    )
    thin_md = client.get("/portfolio_markdown").text
    assert "**Trades logged:** 2 · thin · 1 bad line" in thin_md
    assert "**Realized P&L (sells):** €+9.00" in thin_md
    assert "**Realized P&L (sells):** €9.00" not in thin_md
    thin_trades = client.get("/trades_table").json()
    # Thin-shards + thin-trades warn + last-exit + Learn + usable fills.
    assert len(thin_trades) == 6
    assert thin_trades[0]["symbol"] == sole_trades_thin
    assert thin_trades[0]["fill_ok"] is False
    assert thin_trades[1]["symbol"] == "thin trades · 1 bad line"
    assert thin_trades[1]["fill_ok"] is False
    assert str(thin_trades[2]["symbol"]).startswith("Unmatched ·")
    assert str(thin_trades[3]["symbol"]).startswith("Learn ·")
    assert {r["symbol"] for r in thin_trades[4:]} == {"AAPL", "MSFT"}
    # Holdings table must not look calm when only trades are thin.
    thin_hold = client.get("/portfolio_table").json()
    assert thin_hold[0]["symbol"] == sole_trades_thin
    assert thin_hold[0]["quantity"] is None
    assert str(thin_hold[1]["symbol"]).startswith("Unmatched ·")
    assert str(thin_hold[2]["symbol"]).startswith("Learn ·")
    assert thin_hold[3]["symbol"] == "AAPL"
    thin_h = client.get("/health").json()
    assert thin_h["ledger_status"] == "ok"
    assert thin_h["trades_status"] == "thin"
    assert thin_h["holdings_status"] == "ok"
    assert "ledger thin" in thin_h["ledger"]
    # Sole trades thin must speak clash + hot · 1/2 (holdings ok cannot hide).
    assert thin_h["thin_shards"] == sole_trades_thin
    assert thin_h["thin_shards_warn"] is True
    assert thin_h["thin_shards_n"] == 1
    assert thin_h["thin_shards_share_pct"] == 50.0
    assert thin_h["thin_shards_share_severity"] == "hot"

    # Named Mode A parity
    anna = tmp_path / "accounts" / "anna"
    anna.mkdir(parents=True, exist_ok=True)
    (anna / "portfolio.json").write_text(
        (tmp_path / "portfolio.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (anna / "trades.jsonl").write_text(
        (tmp_path / "trades.jsonl").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    anna_md = client.get("/portfolio_markdown?account=anna").text
    assert "**Trades logged:** 2 · thin · 1 bad line" in anna_md
    assert (
        "**Ledger shards:** thin shards clash · trades thin · holdings ok"
        " · hot · 1/2 · vs 1 ok · 50% · thin vs ok clash · thin hot · ok ok"
        " · Δ thin · 0pp · lean vs Δ align · thin"
    ) in anna_md
    anna_trades = client.get("/trades_table?account=anna").json()
    assert anna_trades[0]["symbol"] == sole_trades_thin
    assert anna_trades[1]["symbol"] == "thin trades · 1 bad line"
    assert anna_trades[1]["fill_ok"] is False
    assert str(anna_trades[2]["symbol"]).startswith("Unmatched ·")
    assert str(anna_trades[3]["symbol"]).startswith("Learn ·")
    assert len(anna_trades) == 6
    anna_h = client.get("/health?account=anna").json()
    assert anna_h["account"] == "anna"
    assert anna_h["trades_status"] == "thin"
    assert anna_h["thin_shards"] == sole_trades_thin
    assert anna_h["thin_shards_warn"] is True
    assert anna_h["thin_shards_n"] == 1

    # Dual thin: trades junk + ghost lot → align · both thin · hot · 2/2.
    both_thin = (
        "thin shards align · both thin · hot · 2/2 · vs 0 ok · thin · 0%"
        " · thin vs ok align · hot|thin · Δ wide · +100pp · lean vs Δ align · wide"
        " · Δ lead · thin"
    )
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 9000,
                "holdings": {"AAPL": 1, "GHOST": None},
                "avg_buy_price": {"AAPL": 100, "GHOST": 10},
                "total_fees_paid": 1,
            }
        ),
        encoding="utf-8",
    )
    both_h = client.get("/health").json()
    assert both_h["trades_status"] == "thin"
    assert both_h["holdings_status"] == "thin"
    assert both_h["thin_shards"] == both_thin
    assert both_h["thin_shards_warn"] is True
    assert both_h["thin_shards_n"] == 2
    assert both_h["thin_shards_share_pct"] == 100.0
    assert both_h["thin_shards_share_severity"] == "hot"
    assert both_h["thin_shards_ok"] == 0
    assert both_h["thin_shards_ok_share_pct"] == 0.0
    assert both_h["thin_shards_ok_share_severity"] == "thin"
    assert both_h["thin_shards_vs_ok_lean"] == "thin vs ok align · hot|thin"
    assert both_h["thin_shards_vs_ok_lean_warn"] is False
    # 100−0 = +100pp → wide; adverse hot|thin + wide warns; lead thin.
    assert both_h["thin_shards_vs_ok_delta_pp"] == 100
    assert both_h["thin_shards_vs_ok_delta_severity"] == "wide"
    assert both_h["thin_shards_vs_ok_lean_vs_delta"] == "align · wide"
    assert both_h["thin_shards_vs_ok_lean_vs_delta_warn"] is True
    assert both_h["thin_shards_vs_ok_delta_lead"] == "thin"
    # Summary + table widget parity: dual thin cannot stay health-only.
    both_md = client.get("/portfolio_markdown").text
    assert (
        "**Ledger shards:** thin shards align · both thin · hot · 2/2"
        " · vs 0 ok · thin · 0% · thin vs ok align · hot|thin"
        " · Δ wide · +100pp · lean vs Δ align · wide · Δ lead · thin"
    ) in both_md
    assert "**Positions:**" in both_md and "skipped" in both_md
    both_hold = client.get("/portfolio_table").json()
    assert both_hold[0]["symbol"] == both_thin
    assert both_hold[1]["symbol"].startswith("skipped holdings ·")
    assert str(both_hold[2]["symbol"]).startswith("Unmatched ·")
    assert str(both_hold[3]["symbol"]).startswith("Learn ·")
    assert both_hold[4]["symbol"] == "AAPL"
    both_trades = client.get("/trades_table").json()
    assert both_trades[0]["symbol"] == both_thin
    assert both_trades[1]["symbol"] == "thin trades · 1 bad line"
    assert str(both_trades[2]["symbol"]).startswith("Unmatched ·")
    assert str(both_trades[3]["symbol"]).startswith("Learn ·")


def test_desk_scan_log_mode_a_account_preserve(tmp_path: Path, monkeypatch):
    """FinRobot / Mode A: scan-log + Breadth day links keep ?account=."""
    from stock_checker.paper_accounts import ensure_account_ledger

    _seed_portfolio(tmp_path)
    ensure_account_ledger(tmp_path, "anna")
    (tmp_path / "accounts" / "anna" / "portfolio.json").write_text(
        (tmp_path / "portfolio.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    day = "2026-09-20"
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / f"opportunities_{day.replace('-', '')}_120000.txt").write_text(
        "TOP NAMES\nAAPL\n", encoding="utf-8"
    )
    (tmp_path / "scan_breadth_daily.json").write_text(
        json.dumps(
            [
                {
                    "day": day,
                    "scan_time": f"{day}T12:00:00Z",
                    "crypto_n": 2,
                    "crypto_up": 1,
                    "crypto_down": 1,
                    "crypto_avg_chg": 0.5,
                    "crypto_big_movers": 0,
                    "stock_breakouts_n": 1,
                    "stock_within_5pct_high": 0,
                    "stock_scan_n": 4,
                    "stock_scan_up": 2,
                    "stock_scan_down": 2,
                }
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    breadth = client.get("/desk/breadth?account=anna")
    assert breadth.status_code == 200
    stamped = f"/desk/scan-log/{day}?account=anna"
    assert stamped in breadth.text
    assert f'href="{stamped}"' in breadth.text
    log_page = client.get(f"/desk/scan-log/{day}?account=anna")
    assert log_page.status_code == 200
    assert "paper · account anna" in log_page.text
    assert 'href="/desk/breadth?account=anna"' in log_page.text
    assert 'href="/desk/ops?account=anna"' in log_page.text
    assert 'href="/desk?account=anna"' in log_page.text


def test_desk_config_api_put_stamp_miss_ownership_thin(
    tmp_path: Path, monkeypatch
):
    """Stamp miss: Save toast ownership · thin (not · agree · thin clash)."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")

    def _thin_audit(data_dir, *, kind, detail, act):
        saved = act()
        return saved, {
            "blocked": False,
            "action_id": "thin-test",
            "outcome": "accepted",
            "outcome_recorded": False,
        }

    monkeypatch.setattr(
        "stock_checker.ops_audit.audited_ops_action", _thin_audit
    )
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    put = client.put(
        "/desk/api/config?account=anna",
        json={"ai_mode": "validate", "ai_model": "gemma4:latest"},
    )
    assert put.status_code == 200, put.text
    body = put.json()
    assert body.get("audit_stamp_bit") == "thin"
    assert body.get("audit_outcome_recorded") is False
    assert body.get("ops_shared_ownership_bit") == (
        "ops shared · viewing anna · thin"
    )
    note = str(body.get("note") or "")
    assert "ops shared · viewing anna · thin" in note
    assert "agree" not in note
    # Ownership already carries · thin — note must not speak · agree · thin.
    assert " · thin · thin" not in note


def test_desk_ops_soft_allow_lead_row_tag(tmp_path: Path, monkeypatch):
    """portfolio AI + xang1234: Ops list marks glance lead + runner gate×band."""
    _seed_portfolio(tmp_path)
    from stock_checker.gate_audit import record_soft_allow

    record_soft_allow(tmp_path, "rs", "insufficient a")
    record_soft_allow(tmp_path, "rs", "insufficient b")
    record_soft_allow(tmp_path, "regime", "unknown — no SPY bars")
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    resp = client.get("/desk/ops")
    assert resp.status_code == 200
    assert "soft-allow-lead" in resp.text
    assert "soft-allow-lead-tag" in resp.text
    # Band identity on the tag (not bare "leads") — ≠ row aging/expired.
    assert ">leads · fresh<" in resp.text
    assert "leads · band" in resp.text
    assert resp.text.count("soft-allow-lead-tag") == 2
    # Speak-both-sides: runner gate×band gets vs · band (not accent lead).
    assert "soft-allow-runner" in resp.text
    assert "soft-allow-runner-tag" in resp.text
    assert ">vs · fresh<" in resp.text
    assert "vs · band" in resp.text
    assert resp.text.count("soft-allow-runner-tag") == 1
    # Ops inventory: Lead owns concentration; Runner is its own speak-both-sides line.
    assert "soft-allow-lead-summary" in resp.text
    assert "Lead · rs ×2 · fresh · 66.7% · ahead thin · +1 · share Δ wide · +33.4pp" in resp.text
    assert "soft-allow-runner-summary" in resp.text
    assert "Runner · regime ×1 · fresh · 33.3% · behind thin · -1" in resp.text
    # Lead already speaks ASCII ahead · +1; unicode −1 hid that sibling print.
    assert "behind thin · −1" not in resp.text
    lead_summary = resp.text.split("soft-allow-lead-summary", 1)[1].split("</p>", 1)[0]
    assert "vs " not in lead_summary
    assert "behind " not in lead_summary
    assert "Lead · gate ×N · band · M%" in resp.text
    assert "ahead · +K" in resp.text
    assert "Runner · gate ×K · band · P%" in resp.text
    assert "behind · -K" in resp.text
    assert "behind · −K" not in resp.text


def test_desk_help_copy_speaks_glance_ascii_minus(tmp_path: Path, monkeypatch):
    """Lead/Δ already speak ASCII; help copy cannot keep unicode subtraction."""
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    ops = client.get("/desk/ops")
    assert ops.status_code == 200
    assert "lead-#2" in ops.text
    assert "lead−#2" not in ops.text
    ideas = client.get("/desk/ideas")
    assert ideas.status_code == 200
    assert "unique%-dup%" in ideas.text
    assert "unique%−dup%" not in ideas.text
    api = client.get("/desk/api")
    assert api.status_code == 200
    assert "unique%-dup%" in api.text
    assert "unique%−dup%" not in api.text
    macros = (
        Path(__file__).resolve().parents[1]
        / "openbb_backend"
        / "templates"
        / "macros.html"
    ).read_text(encoding="utf-8")
    assert "keep%-rest%" in macros
    assert "keep%−rest%" not in macros


def test_desk_ops_soft_allow_lead_inventory_sole(tmp_path: Path, monkeypatch):
    """Sole-gate lead inventory speaks 100% ownership; omits ahead/runner (no runner)."""
    _seed_portfolio(tmp_path)
    from stock_checker.gate_audit import record_soft_allow

    record_soft_allow(tmp_path, "rs", "insufficient a")
    record_soft_allow(tmp_path, "rs", "insufficient b")
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    resp = client.get("/desk/ops")
    assert resp.status_code == 200
    assert "soft-allow-lead-summary" in resp.text
    assert "Lead · rs ×2 · fresh · 100%" in resp.text
    summary = resp.text.split("soft-allow-lead-summary", 1)[1].split("</p>", 1)[0]
    assert "ahead " not in summary
    assert "vs " not in summary
    assert "share Δ" not in summary
    assert "soft-allow-runner-summary" not in resp.text
    lead_only = resp.text.split("soft-allow-lead-summary", 1)[1].split("</p>", 1)[0]
    assert "Runner ·" not in lead_only


def test_desk_breadth_day_meta_mismatch(tmp_path: Path, monkeypatch):
    """xang1234: Recent days + scan-log warn when scan_time misses the UTC day."""
    _seed_portfolio(tmp_path)
    # Use a past UTC day so today's upsert does not replace the fixture row.
    day = "2026-09-20"
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / f"opportunities_{day.replace('-', '')}_120000.txt").write_text(
        "TOP NAMES\nAAPL\n", encoding="utf-8"
    )
    (tmp_path / "scan_breadth_daily.json").write_text(
        json.dumps(
            [
                {
                    "day": day,
                    "scan_time": "2026-09-19T12:00:00Z",
                    "crypto_n": 2,
                    "crypto_up": 1,
                    "crypto_down": 1,
                    "crypto_avg_chg": 0.5,
                    "crypto_big_movers": 0,
                    "stock_breakouts_n": 1,
                    "stock_within_5pct_high": 0,
                    "stock_scan_n": 4,
                    "stock_scan_up": 2,
                    "stock_scan_down": 2,
                }
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    breadth = client.get("/desk/breadth")
    assert breadth.status_code == 200
    assert "meta mismatch · scan on 2026-09-19" in breadth.text
    assert "scan_time must cover the day" in breadth.text
    log_page = client.get(f"/desk/scan-log/{day}")
    assert log_page.status_code == 200
    assert "scan-log-day-meta-h" in log_page.text
    assert "meta mismatch · scan on 2026-09-19" in log_page.text


def test_desk_overview_soft_allow_glance(tmp_path: Path, monkeypatch):
    _seed_portfolio(tmp_path)
    from stock_checker.gate_audit import record_soft_allow

    record_soft_allow(tmp_path, "regime", "unknown — no SPY bars")
    (tmp_path / "gate_soft_allows.json").write_text(
        json.dumps(
            {
                "events": [
                    {
                        "at": "2026-09-08T11:00:00Z",
                        "gate": "rs",
                        "reason": "WBS RS unknown — allow",
                    },
                    {
                        "at": datetime.now(timezone.utc).strftime(
                            "%Y-%m-%dT%H:%M:%SZ"
                        ),
                        "gate": "regime",
                        "reason": "unknown — no SPY bars",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    overview = client.get("/desk/")
    assert overview.status_code == 200
    assert "soft-allow-glance" in overview.text
    assert "no SPY bars" in overview.text
    assert "/desk/ops#soft-h" in overview.text
    book = client.get("/desk/book")
    assert book.status_code == 200
    assert "soft-allow-glance" in book.text
    assert "Ops memory" in book.text
    screener = client.get("/desk/screener")
    assert screener.status_code == 200
    assert "soft-allow-glance" in screener.text
    ideas = client.get("/desk/ideas")
    assert ideas.status_code == 200
    assert "soft-allow-glance" in ideas.text
    assert "no SPY bars" in ideas.text
    breadth = client.get("/desk/breadth")
    assert breadth.status_code == 200
    assert "soft-allow-glance" in breadth.text
    assert "Ops memory" in breadth.text
    assert "pretrade-glance" in breadth.text
    assert "breadth-pretrade-h" in breadth.text
    assert "Pre-trade" in breadth.text
    charts = client.get("/desk/charts")
    assert charts.status_code == 200
    assert "soft-allow-glance" in charts.text
    assert "charts-soft-allow-h" in charts.text
    assert "no SPY bars" in charts.text
    day = "2026-09-08"
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / f"opportunities_{day.replace('-', '')}_120000.txt").write_text(
        "Generated: 2026-09-08T12:00:00Z\nTOP NAMES\nBTC-USD\n", encoding="utf-8"
    )
    log_page = client.get(f"/desk/scan-log/{day}")
    assert log_page.status_code == 200
    assert "soft-allow-glance" in log_page.text
    assert "WBS RS unknown" in log_page.text
    # Today's fail-open is after this 2026-09-08 archive clock.
    assert "no SPY bars" not in log_page.text
    assert "pretrade-glance" in log_page.text
    assert "scan-log-pretrade-h" in log_page.text
    assert "book-risk-glance" in log_page.text
    assert "scan-log-book-risk-h" in log_page.text


def test_desk_html_screens(tmp_path: Path, monkeypatch):
    _seed_portfolio(tmp_path)
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    from starlette.testclient import TestClient

    client = TestClient(backend.app)
    resp = client.get("/desk")
    assert resp.status_code == 200
    assert "Skip to content" in resp.text
    assert 'rel="icon"' in resp.text
    assert 'name="description"' in resp.text
    assert 'aria-current="page"' in resp.text
    assert "Desk screens" in resp.text
    assert "refresh-eta" in resp.text
    assert 'data-seconds="300"' in resp.text
    assert "Auto-refresh pauses while the tab is idle" in resp.text
    # xang1234 #874: idle tab pauses Ops SSE + resets refresh countdown.
    desk_js = (
        Path(__file__).resolve().parents[1] / "openbb_backend" / "static" / "desk.js"
    ).read_text(encoding="utf-8")
    assert "paused · tab idle" in desk_js
    assert 'el.textContent = "paused"' in desk_js
    assert "left = total" in desk_js
    assert "visibilitychange" in desk_js
    assert "fonts.googleapis" not in resp.text
    assert "GitHub" in resp.text
    assert resp.headers.get("content-security-policy", "").find("img-src 'self'") >= 0

    for path in ("/desk/charts", "/desk/screener", "/desk/breadth", "/desk/book", "/desk/ideas", "/desk/ops"):
        r = client.get(path)
        assert r.status_code == 200, path
        assert "AI Stock Checker" in r.text

    for path in ("/desk/", "/desk/book", "/desk/screener", "/desk/breadth", "/desk/ideas", "/desk/ops"):
        html = client.get(path).text
        assert "Book learning" in html, path
        assert "leftover" in html, path

    assert "Apple" in client.get("/desk/screener").text
    screener = client.get("/desk/screener")
    assert 'aria-label="Screener counts"' in screener.text
    assert "populated this scan" in screener.text
    assert ">Total<" in screener.text or "Total" in screener.text
    assert "Listed funds" in screener.text
    assert "four lists" in screener.text
    assert "row slots" in screener.text or "unique" in screener.text or "nothing current" in screener.text
    assert "breadth-glance" in screener.text
    assert "screener-breadth-h" in screener.text
    assert "Full breadth" in screener.text
    overview = client.get("/desk")
    assert "Bitcoin" in overview.text
    assert "breadth-glance" in overview.text
    assert "Full breadth" in overview.text
    assert "Scan-list estimate with priced counts" in overview.text
    assert "stock 18/10" in overview.text
    assert "flat 2" in overview.text
    breadth = client.get("/desk/breadth")
    assert "Scan pulse" in breadth.text
    assert "Crypto A/D" in breadth.text
    assert "flat 2" in breadth.text
    assert "Stock batch A/D 18/10 of 30 priced names this scan · flat 2" in breadth.text
    assert "Recent days" in breadth.text
    assert 'id="pulse-key"' in breadth.text
    assert "breadth-days-table" in breadth.text
    assert "near-high" in breadth.text
    assert "book-risk-glance" in breadth.text
    assert "breadth-book-risk-h" in breadth.text
    assert "Slots and posture beside breadth" in breadth.text

    # Seed a day archive so Breadth can link the scan log.
    day = "2026-07-26"
    arch = tmp_path / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    (arch / f"opportunities_{day.replace('-', '')}_120000.txt").write_text(
        "TOP NAMES\nBTC-USD\n", encoding="utf-8"
    )
    hist = tmp_path / "scan_breadth_daily.json"
    hist.write_text(
        json.dumps(
            [
                {
                    "day": "2026-07-25",
                    "crypto_up": 0,
                    "crypto_down": 2,
                    "crypto_avg_chg": -1.0,
                    "crypto_big_movers": 1,
                    "stock_within_5pct_high": 0,
                },
                {
                    "day": day,
                    "crypto_up": 1,
                    "crypto_down": 0,
                    "crypto_avg_chg": 1.0,
                    "crypto_big_movers": 0,
                    "stock_within_5pct_high": 1,
                },
            ]
        ),
        encoding="utf-8",
    )
    breadth2 = client.get("/desk/breadth")
    assert f"/desk/scan-log/{day}" in breadth2.text
    assert 'id="breadth-ad-spark"' in breadth2.text
    assert "Crypto A/D net" in breadth2.text
    # Glance already speaks ASCII (+0); unicode up − down hid that sibling print.
    assert "up - down" in breadth2.text
    assert "up − down" not in breadth2.text
    assert "breadth-ad-spark-svg" in breadth2.text
    assert "stock A/D" in breadth2.text
    # Seed stock batch A/D history → second spark appears after ≥2 days.
    hist.write_text(
        json.dumps(
            [
                {
                    "day": "2026-07-25",
                    "crypto_up": 0,
                    "crypto_down": 2,
                    "crypto_avg_chg": -1.0,
                    "crypto_big_movers": 1,
                    "stock_within_5pct_high": 0,
                    "stock_scan_n": 10,
                    "stock_scan_up": 2,
                    "stock_scan_down": 6,
                },
                {
                    "day": day,
                    "crypto_up": 1,
                    "crypto_down": 0,
                    "crypto_avg_chg": 1.0,
                    "crypto_big_movers": 0,
                    "stock_within_5pct_high": 1,
                    "stock_scan_n": 12,
                    "stock_scan_up": 8,
                    "stock_scan_down": 3,
                },
            ]
        ),
        encoding="utf-8",
    )
    breadth3 = client.get("/desk/breadth")
    assert 'id="breadth-stock-ad-spark"' in breadth3.text
    assert "Stock batch A/D net" in breadth3.text
    assert "8/3" in breadth3.text
    log_page = client.get(f"/desk/scan-log/{day}")
    assert log_page.status_code == 200
    assert "BTC-USD" in log_page.text
    assert "breadth-glance" in log_page.text
    assert "scan-log-breadth-h" in log_page.text
    assert "crypto 1/0" in log_page.text
    assert "stock 8/3" in log_page.text
    assert "estimate · not full-universe" in log_page.text
    assert "scan-fresh" in log_page.text
    assert "pretrade-glance" in log_page.text
    assert "scan-log-pretrade-h" in log_page.text
    assert "book-risk-glance" in log_page.text
    assert "scan-log-book-risk-h" in log_page.text
    assert client.get("/desk/scan-log/1999-01-01").status_code == 404
    assert "Scan-log day breadth glance" in client.get("/desk/ideas").text
    book = client.get("/desk/book")
    assert "hold-spark" in book.text
    assert "average buy" in book.text.lower() or "avg cost" in book.text.lower()
    assert "+10.0%" in book.text
    assert "breakout" in book.text
    assert "52w high" in book.text
    assert "Profit target" in book.text
    assert "data/trades.jsonl" in book.text
    assert "breadth-glance" in book.text
    assert "book-breadth-h" in book.text
    assert "Full breadth" in book.text
    assert "context for adds" in book.text
    assert "scan-fresh" in book.text
    ideas = client.get("/desk/ideas")
    assert "Paper candidates" in ideas.text
    assert "Adopted here" in ideas.text
    assert "Book breadth beside holdings" in ideas.text
    assert "No GitHub watch digest yet" in ideas.text  # seeded fixture has no watch file
    assert "scan-fresh" in ideas.text
    assert "Book / Ideas / Charts" in ideas.text
    assert "d3.min.js" in client.get("/desk/charts").text
    assert "charts.js" in client.get("/desk/charts").text
    assert "hold-spark" in client.get("/desk/book").text
    assert "d3.min.js" in client.get("/desk/book").text
    assert "Buys / Sells" in client.get("/desk").text
    assert "unreal-spark" in client.get("/desk").text
    assert "ch-unreal" in client.get("/desk").text
    overview = client.get("/desk")
    assert "pretrade" in overview.text
    assert "Next buy" in overview.text or "No new buy size" in overview.text
    assert "Pre-trade + position sizer" in client.get("/desk/ideas").text

    ops = client.get("/desk/ops")
    assert ops.text.find("Trader config") >= 0
    assert "AI mode" in ops.text
    assert "Live logs" in ops.text
    assert "breadth-glance" in ops.text
    assert "ops-breadth-h" in ops.text
    assert "Ops breadth beside gate knobs" in client.get("/desk/ideas").text

    (tmp_path / "logs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "logs" / "trader.log").write_text("tee-line\n", encoding="utf-8")
    logs_list = client.get("/desk/api/logs")
    assert logs_list.status_code == 200
    assert logs_list.json()["default"] == "trader"
    tail = client.get("/desk/api/logs/trader")
    assert tail.status_code == 200
    assert "tee-line" in tail.json()["text"]
    assert client.get("/desk/api/logs/nope").status_code == 404

    charts = client.get("/desk/api/charts")
    assert charts.status_code == 200
    body = charts.json()
    assert "equity" in body and "allocation" in body
    assert "from_buy" in body
    assert "unrealized" in body
    assert "breadth_glance" in body
    assert "ready" in body["breadth_glance"]

    assert client.get("/desk/nope").status_code == 404
    api = client.get("/desk/api")
    assert api.status_code == 200
    assert api.json()["positions"] == 2

    ico = client.get("/desk/static/favicon.ico")
    assert ico.status_code == 200
    assert ico.content[:4] == b"\x00\x00\x01\x00" or ico.content[:4] == b"\x00\x00\x01\x00"
    svg = client.get("/desk/static/favicon.svg")
    assert svg.status_code == 200
    assert b"<svg" in svg.content
    root_ico = client.get("/favicon.ico")
    assert root_ico.status_code == 200
