"""Listed-fund sleeve helpers stay offline-friendly."""

from __future__ import annotations

import json
from pathlib import Path

from openbb_backend.desk import load_desk_snapshot
from stock_checker.entry_guards import ai_entry_allows
from stock_checker.entry_slots import _is_crypto, score_sort_key
from stock_checker.listed_funds import (
    LISTED_FUND_SEED,
    clean_opportunity_sleeves,
    is_listed_fund,
    keep_listed_fund_row,
    keep_scan_recommendation_row,
    keep_stock_breakout_row,
    listed_fund_scan_ad,
)
from stock_checker.market_scanner import MarketScanner


def test_metals_and_etfs_seeded() -> None:
    assert is_listed_fund("GLD")
    assert is_listed_fund("4GLD.DE")
    assert is_listed_fund("SPY")
    assert "bond" not in " ".join(
        str(v.get("sector")) for v in LISTED_FUND_SEED.values()
    ).lower()


def test_fund_strategy_not_breakout_ai_buy() -> None:
    ok, why = ai_entry_allows("HOLD", "MEDIUM", strategy="fund")
    assert ok is True
    assert why == "AI ok"


def test_fund_asset_not_crypto_slot() -> None:
    assert _is_crypto({"symbol": "GLD", "asset_class": "metal"}) is False
    assert _is_crypto({"symbol": "VWCE.DE", "asset_class": "etf"}) is False


def test_listed_fund_score_sort_refuses_bool_gap_invent() -> None:
    """tradermonty #655 + xang1234: fund sleeve never float(score or 0).

    True→1.0 / None→0 mid-pack invent used to outrank a real flat 0 or
    displace honest ETF/metal rows in the top-2 sleeve.
    """
    rows = [
        {"symbol": "JUNK", "score": True},
        {"symbol": "GAP", "score": None},
        {"symbol": "FLAT", "score": 0.0},
        {"symbol": "GLD", "score": 28.5},
        {"symbol": "BAD", "score": False},
    ]
    ranked = sorted(rows, key=score_sort_key, reverse=True)
    assert [r["symbol"] for r in ranked[:2]] == ["GLD", "FLAT"]
    assert ranked[1]["symbol"] == "FLAT"
    # Bare float(or 0) invents True→1 ahead of honest flat 0.
    invent = sorted(rows, key=lambda r: float(r.get("score") or 0.0), reverse=True)
    assert invent[1]["symbol"] == "JUNK"
    invent_syms = [r["symbol"] for r in invent]
    assert invent_syms.index("JUNK") < invent_syms.index("FLAT")


def test_reject_fund_on_stock_breakout_and_stock_on_fund_sleeve() -> None:
    """xang1234 d29437f: do not label a fund as a stock, or a stock as a fund."""
    assert keep_stock_breakout_row({"symbol": "AAPL", "sector": "technology"})
    assert keep_stock_breakout_row({"symbol": "SAP.DE", "sector": "technology"})
    assert not keep_stock_breakout_row({"symbol": "OR.PA", "sector": "luxury"})
    assert not keep_stock_breakout_row({"symbol": "SXR8.DE", "sector": "etf"})
    assert not keep_stock_breakout_row({"symbol": "VWCE.DE", "sector": "etf"})
    assert not keep_stock_breakout_row({"symbol": "GLD", "sector": "metal"})
    # Fund-typed sector leak even off the allowlist.
    assert not keep_stock_breakout_row({"symbol": "QQQ", "sector": "etf"})

    assert keep_listed_fund_row(
        {"symbol": "SPY", "asset_class": "etf", "strategy": "fund"}
    )
    assert not keep_listed_fund_row(
        {"symbol": "AAPL", "asset_class": "etf", "strategy": "fund"}
    )
    assert not keep_listed_fund_row(
        {"symbol": "SPY", "asset_class": "stock", "strategy": "fund"}
    )
    assert not keep_listed_fund_row(
        {"symbol": "SXR8.DE", "asset_class": "etf", "strategy": "breakout"}
    )

    assert keep_scan_recommendation_row(
        {"symbol": "AAPL", "asset_class": "stock", "strategy": "breakout"}
    )
    assert keep_scan_recommendation_row(
        {"symbol": "VWCE.DE", "asset_class": "etf", "strategy": "fund"}
    )
    assert not keep_scan_recommendation_row(
        {"symbol": "SXR8.DE", "asset_class": "stock", "strategy": "breakout"}
    )


def test_clean_opportunity_sleeves_drops_type_leaks_keeps_junk_slots() -> None:
    cleaned = clean_opportunity_sleeves(
        {
            "stock_breakouts": [
                {"symbol": "AAPL", "sector": "technology"},
                {"symbol": "OR.PA", "sector": "luxury"},
                {"symbol": "SXR8.DE", "sector": "etf"},
                "junk",
            ],
            "listed_funds": [
                {"symbol": "GLD", "asset_class": "metal"},
                {"symbol": "AAPL", "asset_class": "stock"},
                None,
            ],
            "recommendations": [
                {"symbol": "AAPL", "asset_class": "stock", "strategy": "breakout"},
                {"symbol": "ETH-USD", "asset_class": "crypto", "strategy": "momentum"},
                {"symbol": "OR.PA", "asset_class": "stock", "strategy": "breakout"},
                {
                    "symbol": "SXR8.DE",
                    "asset_class": "stock",
                    "strategy": "breakout",
                },
                {"symbol": "GLD", "asset_class": "metal", "strategy": "fund"},
            ],
        }
    )
    assert [r["symbol"] for r in cleaned["stock_breakouts"] if isinstance(r, dict)] == [
        "AAPL"
    ]
    assert "junk" in cleaned["stock_breakouts"]
    assert [r["symbol"] for r in cleaned["listed_funds"] if isinstance(r, dict)] == [
        "GLD"
    ]
    assert None in cleaned["listed_funds"]
    assert [r["symbol"] for r in cleaned["recommendations"]] == [
        "AAPL",
        "ETH-USD",
        "GLD",
    ]


def test_desk_snapshot_drops_funds_from_stock_breakouts(tmp_path: Path) -> None:
    """Live archive leak: SXR8.DE / VWCE.DE must not sit on Stock breakouts."""
    data = tmp_path
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    arch = data / "archive"
    arch.mkdir()
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-19T11:20:24Z",
                "recommendations": [
                    {
                        "rank": 1,
                        "symbol": "AAPL",
                        "asset_class": "stock",
                        "strategy": "breakout",
                        "score": 38.5,
                    },
                    {
                        "rank": 2,
                        "symbol": "SXR8.DE",
                        "asset_class": "stock",
                        "strategy": "breakout",
                        "score": 39.0,
                    },
                    {
                        "rank": 3,
                        "symbol": "VWCE.DE",
                        "asset_class": "etf",
                        "strategy": "fund",
                        "score": 28.0,
                    },
                ],
                "crypto_leaders": [],
                "stock_breakouts": [
                    {
                        "symbol": "AAPL",
                        "sector": "technology",
                        "price": 105,
                        "pct_from_high": -1.5,
                        "strength": "MODERATE",
                    },
                    {
                        "symbol": "SXR8.DE",
                        "sector": "etf",
                        "price": 500,
                        "pct_from_high": -0.4,
                        "strength": "STRONG",
                    },
                    {
                        "symbol": "VWCE.DE",
                        "sector": "etf",
                        "price": 120,
                        "pct_from_high": -0.8,
                        "strength": "STRONG",
                    },
                ],
                "listed_funds": [
                    {"symbol": "VWCE.DE", "asset_class": "etf", "sector": "etf"},
                    {"symbol": "AAPL", "asset_class": "stock", "sector": "technology"},
                ],
            }
        )
    )
    snap = load_desk_snapshot(data)
    assert [r["symbol"] for r in snap["stock_breakouts"]] == ["AAPL"]
    rec_syms = [r["symbol"] for r in snap["recommendations"]]
    assert rec_syms == ["AAPL", "VWCE.DE"]
    assert [r["symbol"] for r in snap["listed_funds"]] == ["VWCE.DE"]
    assert snap["listed_funds_present"] is True
    assert snap["crypto_leaders_present"] is True
    assert snap["screener_counts"]["n_funds"] == 1
    assert snap["screener_counts"]["n_total"] == 4
    assert snap["scan_breadth"]["stock_breakouts_n"] == 1
    assert snap["scan_breadth"]["stock_within_5pct_high"] == 1


def test_desk_book_treats_listed_funds_as_on_scan(tmp_path: Path) -> None:
    """Held SPY on listed_funds must not look off-list / off-scan."""
    data = tmp_path
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 4000,
                "holdings": {"SPY": 10, "MSFT": 2},
                "avg_buy_price": {"SPY": 500.0, "MSFT": 400.0},
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    arch = data / "archive"
    arch.mkdir()
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-19T11:20:24Z",
                "recommendations": [
                    {
                        "rank": 1,
                        "symbol": "AAPL",
                        "asset_class": "stock",
                        "strategy": "breakout",
                        "score": 38.5,
                    }
                ],
                "crypto_leaders": [],
                "stock_breakouts": [
                    {
                        "symbol": "AAPL",
                        "sector": "technology",
                        "price": 105,
                        "pct_from_high": -1.5,
                    }
                ],
                "listed_funds": [
                    {
                        "symbol": "SPY",
                        "asset_class": "etf",
                        "sector": "etf",
                        "price": 510.0,
                        "pct_from_high": -0.4,
                        "score": 22.0,
                    }
                ],
            }
        )
    )
    snap = load_desk_snapshot(
        data, live_marks=False, price_fetcher=lambda _syms: {}
    )
    br = snap["book_risk"]
    assert br["scan_list_fund_lots"] == 1
    assert br["scan_list_off_lots"] == 1  # MSFT not on any sleeve
    assert br["scan_on_lots"] == 1
    assert br["scan_off_lots"] == 1
    spy = next(h for h in snap["holdings"] if h["symbol"] == "SPY")
    assert spy["marked"] is True
    assert abs(float(spy["last"]) - 510.0) < 1e-9


def test_ideas_and_overview_list_listed_funds(tmp_path: Path, monkeypatch) -> None:
    """Held SPY on listed_funds must show on Ideas + Overview, not recs-only."""
    data = tmp_path
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 4000,
                "holdings": {"SPY": 10},
                "avg_buy_price": {"SPY": 500.0},
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    arch = data / "archive"
    arch.mkdir()
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-19T14:36:41Z",
                "recommendations": [
                    {
                        "rank": 1,
                        "symbol": "AAPL",
                        "asset_class": "stock",
                        "strategy": "breakout",
                        "score": 38.5,
                        "reasoning": "breakout",
                    }
                ],
                "crypto_leaders": [],
                "stock_breakouts": [],
                "listed_funds": [
                    {
                        "symbol": "SPY",
                        "asset_class": "etf",
                        "theme": "us_equity",
                        "price": 510.0,
                        "pct_from_high": -0.4,
                        "score": 22.0,
                    }
                ],
            }
        )
    )
    from openbb_backend import main as backend
    from starlette.testclient import TestClient

    monkeypatch.setattr(backend, "DATA_DIR", data)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    client = TestClient(backend.app)
    ideas = client.get("/desk/ideas")
    overview = client.get("/desk")
    assert ideas.status_code == 200
    assert overview.status_code == 200
    assert "same list as Screener" not in ideas.text
    assert "Listed funds" in ideas.text
    assert "SPY" in ideas.text
    assert "Listed funds" in overview.text
    assert "SPY" in overview.text
    assert "coverage incomplete" not in ideas.text
    assert "coverage incomplete" not in overview.text

    missing = json.loads((arch / "opportunities_latest.json").read_text())
    del missing["listed_funds"]
    (arch / "opportunities_latest.json").write_text(json.dumps(missing))
    ideas_miss = client.get("/desk/ideas")
    overview_miss = client.get("/desk")
    assert "coverage incomplete" in ideas_miss.text
    assert "coverage incomplete" in overview_miss.text
    assert "quiet empty fund day" in ideas_miss.text


def test_desk_scan_coverage_speaks_live_universe_not_cache(
    tmp_path: Path, monkeypatch
) -> None:
    """A leftover ever-scanned cache is not the live paper universe."""
    data = tmp_path
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 10000,
                "holdings": {},
                "avg_buy_price": {},
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    (data / "stock_universe.json").write_text(
        json.dumps(
            {
                "stocks": {
                    "AAPL": {"sector": "technology"},
                    "SAP.DE": {"sector": "technology"},
                    "SPY": {"sector": "etf"},
                    "OR.PA": {"sector": "luxury"},
                }
            }
        )
    )
    (data / "scanned_symbols.json").write_text(
        json.dumps(
            {
                "AAPL": {"source": "paper"},
                "BTC-USD": {"source": "crypto"},
                "SOL-USD": {"source": "crypto"},
                "OR.PA": {"source": "paper"},
            }
        )
    )
    (data / "stock_scan_history.json").write_text(
        json.dumps(
            {
                "scanned": {"AAPL": "t", "SPY": "t", "OR.PA": "t"},
                "last_full_cycle": "2026-12-20T04:05:00",
            }
        )
    )
    snap = load_desk_snapshot(data, live_marks=False)
    assert snap["live_scan_symbols"] == 5
    assert snap["scanned_symbols"] == 4
    assert snap["scan_coverage_line"] == "5 live scan · 4 ever scanned"
    assert snap["scan_cycle_line"] == "cycle 1/2 stocks · 1 unscanned"
    assert snap["scan_history_symbols"] == 1
    assert snap["scan_cycle_total"] == 2

    arch = data / "archive"
    arch.mkdir()
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-20T09:33:30Z",
                "recommendations": [
                    {
                        "rank": 1,
                        "symbol": "AAPL",
                        "asset_class": "stock",
                        "strategy": "breakout",
                        "score": 38.5,
                        "reasoning": "breakout",
                    }
                ],
                "crypto_leaders": [],
                "stock_breakouts": [],
                "listed_funds": [],
                "stock_scan_pulse": {
                    "stock_scan_n": 1,
                    "stock_scan_up": 1,
                    "stock_scan_down": 0,
                    "stock_scan_flat": 0,
                    "stock_scan_batch": 1,
                },
            }
        )
    )
    snap_pass = load_desk_snapshot(data, live_marks=False)
    assert snap_pass["scan_cycle_line"] == (
        "cycle 1/2 stocks · 1 unscanned · this pass 1"
        " · 0/7 funds priced · 0/2 crypto priced"
    )

    (arch / "opportunities_20261220_093330.json").write_text(
        (arch / "opportunities_latest.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (arch / "opportunities_20261220_093330.txt").write_text(
        "PRE-MARKET OPPORTUNITY LIST\n"
        "SUMMARY:\n"
        "  Total Crypto Leaders: 0\n"
        "  Total Stock Breakouts: 0\n"
        "  Total Listed Funds: 0\n"
        "  Total Recommendations: 1\n"
        "AAPL\n"
        "End of Report\n",
        encoding="utf-8",
    )
    (arch / "opportunities_latest.txt").write_text(
        (arch / "opportunities_20261220_093330.txt").read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    from openbb_backend import main as backend
    from starlette.testclient import TestClient

    monkeypatch.setattr(backend, "DATA_DIR", data)
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    client = TestClient(backend.app)
    screener = client.get("/desk/screener")
    ops = client.get("/desk/ops")
    breadth = client.get("/desk/breadth")
    overview = client.get("/desk")
    ideas = client.get("/desk/ideas")
    book = client.get("/desk/book")
    scan_log = client.get("/desk/scan-log/2026-12-20")
    charts = client.get("/desk/api/charts")
    charts_page = client.get("/desk/charts")
    assert screener.status_code == 200
    assert ops.status_code == 200
    assert breadth.status_code == 200
    assert overview.status_code == 200
    assert ideas.status_code == 200
    assert book.status_code == 200
    assert scan_log.status_code == 200
    assert charts.status_code == 200
    assert charts_page.status_code == 200
    for page in (screener, ops, breadth, overview, ideas, book, charts_page):
        assert "5 live scan · 4 ever scanned" in page.text
        assert (
            "cycle 1/2 stocks · 1 unscanned · this pass 1"
            " · 0/7 funds priced · 0/2 crypto priced"
        ) in page.text
        assert "4 symbols tracked" not in page.text
        assert "Tracked symbols 4" not in page.text
        assert "history covers" not in page.text
    chart_payload = charts.json()
    assert chart_payload["scan_report_coverage"] == (
        "5 live scan · 4 ever scanned · cycle 1/2 stocks · 1 unscanned · this pass 1"
        " · 0/7 funds priced · 0/2 crypto priced"
    )
    # Older txt omitted coverage; pulse backfill must not invent today's cycle
    # onto a day report as if the archive had stamped it. Missing stamps speak.
    assert "this pass 1" in scan_log.text
    log_pre = scan_log.text.split('<pre class="scan-log"', 1)[1].split("</pre>", 1)[0]
    assert (
        "Coverage: live-scan stamp missing · cycle stamp missing · this pass 1"
        " · 0/7 funds priced · 0/2 crypto priced"
    ) in log_pre
    assert "cycle 1/2" not in log_pre
    assert "5 live scan" not in log_pre
    md = backend.opportunities_markdown().body.decode()
    assert (
        "Coverage: live-scan stamp missing · cycle stamp missing · this pass 1"
        " · 0/7 funds priced · 0/2 crypto priced"
    ) in md
    assert "cycle 1/2" not in md
    assert "Last full cycle" in ops.text
    assert "Scan cycle 2026-12-20T04:05:00" not in ops.text


def test_overview_lists_held_fund_past_first_three(
    tmp_path: Path, monkeypatch
) -> None:
    """A first-three Overview clip hid held 4GLD.DE behind SXR8/VWCE/SPY."""
    data = tmp_path
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 4000,
                "holdings": {"SPY": 10, "4GLD.DE": 5},
                "avg_buy_price": {"SPY": 500.0, "4GLD.DE": 100.0},
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    arch = data / "archive"
    arch.mkdir()
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-19T18:54:04Z",
                "recommendations": [
                    {
                        "rank": 1,
                        "symbol": "AAPL",
                        "asset_class": "stock",
                        "strategy": "breakout",
                        "score": 38.5,
                        "reasoning": "breakout",
                    }
                ],
                "crypto_leaders": [],
                "stock_breakouts": [],
                "listed_funds": [
                    {
                        "symbol": "SXR8.DE",
                        "asset_class": "etf",
                        "theme": "us_equity",
                        "price": 738.6,
                        "pct_from_high": -2.2,
                        "score": 29.7,
                    },
                    {
                        "symbol": "VWCE.DE",
                        "asset_class": "etf",
                        "theme": "world_equity",
                        "price": 169.3,
                        "pct_from_high": -2.7,
                        "score": 29.2,
                    },
                    {
                        "symbol": "SPY",
                        "asset_class": "etf",
                        "theme": "us_equity",
                        "price": 727.4,
                        "pct_from_high": -6.9,
                        "score": 28.5,
                    },
                    {
                        "symbol": "4GLD.DE",
                        "asset_class": "metal",
                        "theme": "gold",
                        "price": 109.8,
                        "pct_from_high": -26.4,
                        "score": 26.5,
                    },
                ],
            }
        )
    )
    from openbb_backend import main as backend
    from starlette.testclient import TestClient

    monkeypatch.setattr(backend, "DATA_DIR", data)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    client = TestClient(backend.app)
    overview = client.get("/desk")
    assert overview.status_code == 200
    funds = overview.text.split('id="overview-funds-h"', 1)[1].split(
        "Open screener", 1
    )[0]
    assert "SXR8.DE" in funds
    assert "VWCE.DE" in funds
    assert "SPY" in funds
    assert "4GLD.DE" in funds


def test_ideas_and_overview_list_crypto_leaders(tmp_path: Path, monkeypatch) -> None:
    """Unheld BTC on crypto_leaders must show on Ideas + Overview, not recs-only."""
    data = tmp_path
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 4000,
                "holdings": {"ETH-USD": 1},
                "avg_buy_price": {"ETH-USD": 2000.0},
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    arch = data / "archive"
    arch.mkdir()
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-19T17:46:33Z",
                "recommendations": [
                    {
                        "rank": 1,
                        "symbol": "ETH-USD",
                        "asset_class": "crypto",
                        "strategy": "momentum",
                        "score": 16.5,
                        "reasoning": "momentum",
                    }
                ],
                "crypto_leaders": [
                    {
                        "symbol": "ETH-USD",
                        "price": 2100.0,
                        "change_24h": 3.1,
                        "score": 16.5,
                    },
                    {
                        "symbol": "BTC-USD",
                        "price": 46000.0,
                        "change_24h": 2.6,
                        "score": 14.8,
                    },
                ],
                "stock_breakouts": [],
                "listed_funds": [],
            }
        )
    )
    from openbb_backend import main as backend
    from starlette.testclient import TestClient

    monkeypatch.setattr(backend, "DATA_DIR", data)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    client = TestClient(backend.app)
    ideas = client.get("/desk/ideas")
    overview = client.get("/desk")
    screener = client.get("/desk/screener")
    assert ideas.status_code == 200
    assert overview.status_code == 200
    assert screener.status_code == 200
    ideas_crypto = ideas.text.split('id="ideas-crypto-leaders-h"', 1)[1].split(
        'id="ideas-breakouts-h"', 1
    )[0]
    overview_crypto = overview.text.split('id="overview-crypto-leaders-h"', 1)[1].split(
        'id="overview-breakouts-h"', 1
    )[0]
    assert "BTC-USD" in ideas_crypto
    assert "BTC-USD" in overview_crypto
    assert "quiet empty crypto day" not in ideas_crypto
    assert "quiet empty crypto day" not in overview_crypto

    missing = json.loads((arch / "opportunities_latest.json").read_text())
    del missing["crypto_leaders"]
    (arch / "opportunities_latest.json").write_text(json.dumps(missing))
    ideas_miss = client.get("/desk/ideas")
    overview_miss = client.get("/desk")
    screener_miss = client.get("/desk/screener")
    ideas_miss_crypto = ideas_miss.text.split(
        'id="ideas-crypto-leaders-h"', 1
    )[1].split('id="ideas-breakouts-h"', 1)[0]
    overview_miss_crypto = overview_miss.text.split(
        'id="overview-crypto-leaders-h"', 1
    )[1].split('id="overview-breakouts-h"', 1)[0]
    assert "quiet empty crypto day" in ideas_miss_crypto
    assert "quiet empty crypto day" in overview_miss_crypto
    assert "quiet empty crypto day" in screener_miss.text
    assert "BTC-USD" not in ideas_miss_crypto
    assert "BTC-USD" not in overview_miss_crypto


def test_ideas_and_overview_list_stock_breakouts(
    tmp_path: Path, monkeypatch
) -> None:
    """A later breakout that missed recs must show on Ideas + Overview."""
    data = tmp_path
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 4000,
                "holdings": {},
                "avg_buy_price": {},
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    arch = data / "archive"
    arch.mkdir()
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-19T19:00:00Z",
                "recommendations": [
                    {
                        "rank": 1,
                        "symbol": "LFTO",
                        "asset_class": "stock",
                        "strategy": "breakout",
                        "score": 40.0,
                        "reasoning": "breakout",
                    }
                ],
                "crypto_leaders": [],
                "stock_breakouts": [
                    {
                        "symbol": "LFTO",
                        "sector": "yahoo_mover",
                        "price": 30.0,
                        "pct_from_high": -0.1,
                        "strength": "STRONG",
                    },
                    {
                        "symbol": "RWE.DE",
                        "sector": "utilities",
                        "price": 42.0,
                        "pct_from_high": -1.4,
                        "strength": "MODERATE",
                    },
                ],
                "listed_funds": [],
            }
        )
    )
    from openbb_backend import main as backend
    from starlette.testclient import TestClient

    monkeypatch.setattr(backend, "DATA_DIR", data)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    snap = load_desk_snapshot(
        data, live_marks=False, price_fetcher=lambda _syms: {}
    )
    assert snap["stock_breakouts_present"] is True
    assert [row["symbol"] for row in snap["stock_breakouts"]] == ["LFTO", "RWE.DE"]

    client = TestClient(backend.app)
    ideas = client.get("/desk/ideas")
    overview = client.get("/desk")
    screener = client.get("/desk/screener")
    assert ideas.status_code == 200
    assert overview.status_code == 200
    assert screener.status_code == 200
    ideas_brk = ideas.text.split('id="ideas-breakouts-h"', 1)[1].split(
        'id="ideas-funds-h"', 1
    )[0]
    overview_brk = overview.text.split('id="overview-breakouts-h"', 1)[1].split(
        'id="overview-funds-h"', 1
    )[0]
    assert "RWE.DE" in ideas_brk
    assert "RWE.DE" in overview_brk
    assert "quiet empty breakout day" not in ideas_brk
    assert "quiet empty breakout day" not in overview_brk

    missing = json.loads((arch / "opportunities_latest.json").read_text())
    del missing["stock_breakouts"]
    (arch / "opportunities_latest.json").write_text(json.dumps(missing))
    ideas_miss = client.get("/desk/ideas")
    overview_miss = client.get("/desk")
    screener_miss = client.get("/desk/screener")
    ideas_miss_brk = ideas_miss.text.split('id="ideas-breakouts-h"', 1)[1].split(
        'id="ideas-funds-h"', 1
    )[0]
    overview_miss_brk = overview_miss.text.split(
        'id="overview-breakouts-h"', 1
    )[1].split('id="overview-funds-h"', 1)[0]
    assert "quiet empty breakout day" in ideas_miss_brk
    assert "quiet empty breakout day" in overview_miss_brk
    assert "quiet empty breakout day" in screener_miss.text
    assert "RWE.DE" not in ideas_miss_brk
    assert "RWE.DE" not in overview_miss_brk


def test_overview_lists_full_ranked_recs(tmp_path: Path, monkeypatch) -> None:
    """A first-three Overview clip hid later ranked recs Ideas already named."""
    data = tmp_path
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 4000,
                "holdings": {},
                "avg_buy_price": {},
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    arch = data / "archive"
    arch.mkdir()
    recs = [
        {
            "rank": i,
            "symbol": sym,
            "asset_class": kind,
            "strategy": strat,
            "score": 40.0 - i,
            "reasoning": "ranked",
        }
        for i, (sym, kind, strat) in enumerate(
            [
                ("ETH-USD", "crypto", "momentum"),
                ("ATEN", "stock", "breakout"),
                ("TMO", "stock", "breakout"),
                ("PG", "stock", "breakout"),
                ("SXR8.DE", "etf", "fund"),
                ("VWCE.DE", "etf", "fund"),
            ],
            start=1,
        )
    ]
    (arch / "opportunities_latest.json").write_text(
        json.dumps(
            {
                "scan_time": "2026-12-19T21:59:25Z",
                "recommendations": recs,
                "crypto_leaders": [],
                "stock_breakouts": [],
                "listed_funds": [],
            }
        )
    )
    from openbb_backend import main as backend
    from starlette.testclient import TestClient

    monkeypatch.setattr(backend, "DATA_DIR", data)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    snap = load_desk_snapshot(
        data, live_marks=False, price_fetcher=lambda _syms: {}
    )
    assert [row["symbol"] for row in snap["recommendations"]] == [
        "ETH-USD",
        "ATEN",
        "TMO",
        "PG",
        "SXR8.DE",
        "VWCE.DE",
    ]

    client = TestClient(backend.app)
    overview = client.get("/desk")
    ideas = client.get("/desk/ideas")
    screener = client.get("/desk/screener")
    assert overview.status_code == 200
    assert ideas.status_code == 200
    assert screener.status_code == 200
    overview_recs = overview.text.split('id="pulse-h"', 1)[1].split(
        'id="overview-crypto-leaders-h"', 1
    )[0]
    assert "Ranked recs plus" in overview_recs
    assert "PG" in overview_recs
    assert "SXR8.DE" in overview_recs
    assert "VWCE.DE" in overview_recs
    assert "#6" in overview_recs
    assert "PG" in ideas.text
    assert "VWCE.DE" in screener.text


def test_opportunities_report_lists_fund_sleeve() -> None:
    """Held SPY that missed recs must appear on the human scan report."""
    from stock_checker.listed_funds import LISTED_FUNDS_REPORT_HEADING
    from stock_checker.market_scanner import MarketScanner

    scanner = object.__new__(MarketScanner)
    report = scanner._format_opportunities_report(
        {
            "scan_time": "2026-12-19T15:44:06Z",
            "crypto_leaders": [],
            "stock_breakouts": [],
            "recommendations": [
                {
                    "rank": 1,
                    "symbol": "AAPL",
                    "asset_class": "stock",
                    "strategy": "breakout",
                    "score": 38.5,
                    "price": 196.73,
                    "reasoning": "breakout",
                }
            ],
            "listed_funds": [
                {
                    "symbol": "SPY",
                    "theme": "us_equity",
                    "asset_class": "etf",
                    "price": 510.0,
                    "daily_change_pct": 0.4,
                    "pct_from_high": -0.4,
                    "score": True,
                }
            ],
        }
    )
    assert "Total Listed Funds: 1" in report
    assert LISTED_FUNDS_REPORT_HEADING in report
    assert "SPY" in report
    assert "€    196.73" in report
    assert "$" not in report
    fund_block = report.split(LISTED_FUNDS_REPORT_HEADING, 1)[1]
    assert "n/a" in fund_block
    assert "True" not in fund_block
    assert "€    510.00" in fund_block
    assert "+0.40%" in fund_block
    assert "-0.40%" in fund_block
    assert "$" not in fund_block

    missing = scanner._format_opportunities_report(
        {
            "scan_time": "2026-12-19T15:44:06Z",
            "crypto_leaders": [],
            "stock_breakouts": [],
            "recommendations": [],
        }
    )
    assert "Total Listed Funds: incomplete" in missing
    assert "coverage incomplete" in missing
    assert "quiet empty fund day" in missing
    assert "Coverage: scan coverage missing · 0/2 crypto priced" in missing


def test_scan_log_and_markdown_list_funds_when_txt_omits_sleeve(
    tmp_path: Path, monkeypatch
) -> None:
    """Older text reports hid SPY; JSON twin + markdown backfill keep it visible."""
    data = tmp_path
    (data / "portfolio.json").write_text(
        json.dumps(
            {
                "initial_cash": 10000,
                "cash": 4000,
                "holdings": {"SPY": 10},
                "avg_buy_price": {"SPY": 500.0},
            }
        )
    )
    (data / "trades.jsonl").write_text("")
    day = "2026-12-19"
    arch = data / "archive"
    arch.mkdir()
    payload = {
        "scan_time": "2026-12-19T15:44:06Z",
        "recommendations": [
            {
                "rank": 1,
                "symbol": "AAPL",
                "asset_class": "stock",
                "strategy": "breakout",
                "score": 38.5,
                "reasoning": "breakout",
            }
        ],
        "crypto_leaders": [],
        "stock_breakouts": [],
        "listed_funds": [
            {
                "symbol": "SPY",
                "theme": "us_equity",
                "asset_class": "etf",
                "price": 510.0,
                "pct_from_high": -0.4,
                "daily_change_pct": 0.4,
                "score": 22.0,
            }
        ],
    }
    (arch / "opportunities_20261219_154406.json").write_text(json.dumps(payload))
    (arch / "opportunities_20261219_154406.txt").write_text(
        "PRE-MARKET OPPORTUNITY LIST\n"
        "SUMMARY:\n"
        "  Total Crypto Leaders: 0\n"
        "  Total Stock Breakouts: 0\n"
        "  Total Recommendations: 1\n"
        "AAPL\n"
        "End of Report\n",
        encoding="utf-8",
    )
    (arch / "opportunities_latest.json").write_text(json.dumps(payload))
    (arch / "opportunities_latest.txt").write_text(
        (arch / "opportunities_20261219_154406.txt").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    from openbb_backend import main as backend
    from starlette.testclient import TestClient

    monkeypatch.setattr(backend, "DATA_DIR", data)
    monkeypatch.setattr(backend, "API_KEY", "")
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    client = TestClient(backend.app)
    log_page = client.get(f"/desk/scan-log/{day}")
    assert log_page.status_code == 200
    assert "Listed funds" in log_page.text
    assert "SPY" in log_page.text
    assert "PRE-MARKET OPPORTUNITY LIST" not in log_page.text
    assert "PAPER SCAN OPPORTUNITY LIST" in log_page.text
    assert "Session: weekend · stocks paused · crypto live" in log_page.text
    log_pre = log_page.text.split('<pre class="scan-log"', 1)[1].split("</pre>", 1)[0]
    assert (
        "Coverage: scan coverage missing · 1/7 funds priced · 0/2 crypto priced"
        in log_pre
    )
    md = backend.opportunities_markdown().body.decode()
    assert "LISTED FUNDS (ETF / metal ETC)" in md
    assert "SPY" in md
    assert "PRE-MARKET OPPORTUNITY LIST" not in md
    assert "Session: weekend · stocks paused · crypto live" in md
    assert (
        "Coverage: scan coverage missing · 1/7 funds priced · 0/2 crypto priced"
        in md
    )

    missing = dict(payload)
    del missing["listed_funds"]
    (arch / "opportunities_20261219_154406.json").write_text(json.dumps(missing))
    (arch / "opportunities_latest.json").write_text(json.dumps(missing))
    log_miss = client.get(f"/desk/scan-log/{day}")
    assert "coverage incomplete" in log_miss.text
    assert "quiet empty fund day" in log_miss.text


def test_listed_fund_scan_ad_skips_unreadable_change() -> None:
    """Coverage count is not A/D — bool/gap % must not invent a flat fund."""
    rows = [
        {"symbol": "SPY", "daily_change_pct": 1.5},
        {"symbol": "GLD", "daily_change_pct": -1.5},
        {"symbol": "SLV", "change_24h": 0.0},
        {"symbol": "BAD", "daily_change_pct": True},
        {"symbol": "GAP"},
    ]
    assert listed_fund_scan_ad(rows) == {
        "fund_scan_up": 1,
        "fund_scan_down": 1,
        "fund_scan_flat": 1,
    }
    assert listed_fund_scan_ad(True) is None
    assert listed_fund_scan_ad([{"symbol": "SPY"}]) is None


def test_listed_fund_scan_prices_day_range_not_missing_vol(tmp_path: Path) -> None:
    """Funds used to stamp stop ≥ entry because get_stock_info has no volatility."""
    scanner = MarketScanner(data_dir=str(tmp_path))

    def _info(symbol: str) -> dict:
        return {
            "name": symbol,
            "current_price": 100.0,
            "52_week_high": 101.0,
            "daily_change_pct": 0.4,
            "day_high": 101.0,
            "day_low": 99.0,
        }

    scanner.stock_fetcher.get_stock_info = _info  # type: ignore[method-assign]
    rows = scanner.scan_listed_funds()
    assert len(rows) == len(LISTED_FUND_SEED)
    for row in rows:
        note = str(row.get("risk_note") or "")
        assert note.startswith("stop "), note
        assert "research tgt +20%" in note
        assert "research R:R " in note
        assert "stop ≥ entry" not in note
        assert row.get("day_high") == 101.0
        assert row.get("day_low") == 99.0


def test_listed_fund_scan_missing_day_range_stays_risk_na(tmp_path: Path) -> None:
    scanner = MarketScanner(data_dir=str(tmp_path))

    def _info(symbol: str) -> dict:
        return {
            "name": symbol,
            "current_price": 100.0,
            "52_week_high": 101.0,
            "daily_change_pct": 0.4,
        }

    scanner.stock_fetcher.get_stock_info = _info  # type: ignore[method-assign]
    rows = scanner.scan_listed_funds()
    assert rows
    for row in rows:
        assert row.get("risk_note") == "risk n/a"
        assert "stop ≥ entry" not in str(row.get("risk_note"))
