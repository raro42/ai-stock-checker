"""Live crypto policy glance (display only)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from openbb_backend.charts import _crypto_policy_glance_from_portfolio
from openbb_backend.desk import (
    CRYPTO_POLICY_GLANCE_SYMBOLS_CAP,
    CRYPTO_POLICY_LINE_CHARS,
    _clip_crypto_policy_line,
    _coerce_crypto_policy_line_chars,
    _coerce_crypto_policy_name_cap,
    build_crypto_policy_glance,
    build_scan_log_crypto_policy_glance,
)

NOW = datetime(2026, 12, 21, 15, 0, tzinfo=timezone.utc)


def test_crypto_policy_glance_empty() -> None:
    assert build_crypto_policy_glance(None)["ready"] is False
    assert build_crypto_policy_glance("BTC-USD")["ready"] is False  # type: ignore[arg-type]


def test_crypto_policy_glance_slot_open() -> None:
    g = build_crypto_policy_glance([{"symbol": "AAPL"}, {"symbol": "MSFT"}])
    assert g["ready"] is True
    assert g["tone"] == "open"
    assert g["slot_open"] is True
    assert g["count"] == 0
    assert g["cap"] == 1
    assert g["defensive_exits_live"] is False
    assert "slot open 0/1" in g["line"]
    assert "BTC/ETH only" in g["line"]
    assert "±10%" in g["line"]
    assert "TP/SL live" not in g["line"]
    assert g["designed_rr"] == 1.0
    assert "RR 1" in g["line"]
    assert g["ref_eur"] is None
    assert g["take_profit_eur"] is None
    assert g["stop_loss_eur"] is None
    assert "~€" not in g["line"]


def test_crypto_policy_glance_speaks_euro_beside_pct() -> None:
    """Bare ±10% hid ~next-buy euro payoff/risk (portfolio AI count≠€)."""
    g = build_crypto_policy_glance([], ref_eur=10_000)
    assert g["ready"] is True
    assert g["ref_eur"] == 10_000.0
    assert g["take_profit_pct"] == 10.0
    assert g["stop_loss_pct"] == 10.0
    assert g["take_profit_eur"] == 1_000.0
    assert g["stop_loss_eur"] == 1_000.0
    assert "exits ±10% · ~€1,000" in g["line"]
    assert "RR 1" in g["line"]
    cents = build_crypto_policy_glance([{"symbol": "ETH-USD"}], ref_eur=6107.87)
    assert cents["take_profit_eur"] == 610.79
    assert "exits ±10% · ~€610.79" in cents["line"]
    assert "~€611" not in cents["line"]
    assert len(cents["line"]) <= CRYPTO_POLICY_LINE_CHARS


def test_crypto_policy_glance_refuses_bool_ref_eur() -> None:
    """True→€1 must not invent crypto exit euros from a bool next-buy notional."""
    g = build_crypto_policy_glance([], ref_eur=True)
    assert g["ref_eur"] is None
    assert g["take_profit_eur"] is None
    assert g["stop_loss_eur"] is None
    assert "~€" not in g["line"]
    g0 = build_crypto_policy_glance([], ref_eur=0)
    assert g0["ref_eur"] is None
    assert "~€" not in g0["line"]
    g_neg = build_crypto_policy_glance([], ref_eur=-500)
    assert g_neg["ref_eur"] is None
    assert "~€" not in g_neg["line"]


def test_crypto_policy_glance_slot_full() -> None:
    g = build_crypto_policy_glance([{"symbol": "AAPL"}, {"symbol": "BTC-USD"}])
    assert g["ready"] is True
    assert g["tone"] == "full"
    assert g["slot_open"] is False
    assert g["count"] == 1
    assert g["defensive_exits_live"] is True
    assert "slot full 1/1" in g["line"]
    assert "TP/SL live" in g["line"]
    assert g["line"].count("TP/SL live") == 1
    assert "BTC-USD" in g["line"]


def test_crypto_policy_glance_over_cap() -> None:
    g = build_crypto_policy_glance(
        ["BTC-USD", "ETH-USD"],
        max_crypto=1,
    )
    assert g["ready"] is True
    assert g["tone"] == "warn"
    assert g["count"] == 2
    assert g["defensive_exits_live"] is True
    assert "over cap 2/1" in g["line"]
    assert "TP/SL live" in g["line"]
    assert g["line"].count("TP/SL live") == 1


def test_crypto_policy_glance_preserve_defensive_when_slot_capped() -> None:
    """Crypto buy-slot block ≠ freeze — speak TP/SL live (tradermonty peer)."""
    full = build_crypto_policy_glance([{"symbol": "BTC-USD"}])
    assert full["defensive_exits_live"] is True
    assert "TP/SL live" in full["line"]
    # Bit sits on status so thin clip still keeps the claim.
    thin = build_crypto_policy_glance([{"symbol": "BTC-USD"}], line_n=28)
    assert "TP/SL live" in thin["line"]
    open_g = build_crypto_policy_glance([])
    assert open_g["defensive_exits_live"] is False
    assert "TP/SL live" not in open_g["line"]


def test_crypto_policy_glance_refuses_bool_cap() -> None:
    """tradermonty #700/#655: False→0 invents over-cap; True→1 must not fake default."""
    g = build_crypto_policy_glance(
        ["BTC-USD"],
        max_crypto=False,  # type: ignore[arg-type]
    )
    assert g["ready"] is True
    assert g["cap"] == 1
    assert g["tone"] == "full"
    assert "slot full 1/1" in g["line"]
    g2 = build_crypto_policy_glance(
        ["BTC-USD", "ETH-USD"],
        max_crypto=True,  # type: ignore[arg-type]
    )
    assert g2["ready"] is True
    assert g2["cap"] == 1
    assert g2["tone"] == "warn"
    assert "over cap 2/1" in g2["line"]


def test_crypto_policy_glance_refuses_bool_name_cap() -> None:
    """True→1 must not invent a one-name crypto strip via held[:True]."""
    assert (
        _coerce_crypto_policy_name_cap(True) == CRYPTO_POLICY_GLANCE_SYMBOLS_CAP
    )
    assert (
        _coerce_crypto_policy_name_cap(False) == CRYPTO_POLICY_GLANCE_SYMBOLS_CAP
    )
    assert _coerce_crypto_policy_name_cap(0) == CRYPTO_POLICY_GLANCE_SYMBOLS_CAP
    assert _coerce_crypto_policy_name_cap(None) == CRYPTO_POLICY_GLANCE_SYMBOLS_CAP
    assert _coerce_crypto_policy_name_cap(2) == 2

    cryptos = ["BTC-USD", "ETH-USD", "SOL-USD", "DOGE-USD", "ADA-USD"]
    g_true = build_crypto_policy_glance(cryptos, max_crypto=1, symbols_n=True)
    assert g_true["ready"] is True
    assert g_true["count"] == 5
    assert len(g_true["symbols"]) == CRYPTO_POLICY_GLANCE_SYMBOLS_CAP
    assert g_true["symbols"] == ["BTC-USD", "ETH-USD", "SOL-USD"]
    assert "BTC-USD" in g_true["line"]
    assert "ETH-USD" in g_true["line"]
    assert "SOL-USD" in g_true["line"]
    assert "DOGE-USD" not in g_true["line"]
    assert "ADA-USD" not in g_true["line"]
    assert "over cap 5/1" in g_true["line"]

    g_false = build_crypto_policy_glance(cryptos, max_crypto=1, symbols_n=False)
    assert len(g_false["symbols"]) == CRYPTO_POLICY_GLANCE_SYMBOLS_CAP
    assert g_false["symbols"] == ["BTC-USD", "ETH-USD", "SOL-USD"]
    assert "SOL-USD" in g_false["line"]
    assert "DOGE-USD" not in g_false["line"]

    g_short = build_crypto_policy_glance(cryptos, max_crypto=1, symbols_n=2)
    assert g_short["symbols"] == ["BTC-USD", "ETH-USD"]
    assert "BTC-USD" in g_short["line"]
    assert "ETH-USD" in g_short["line"]
    assert "SOL-USD" not in g_short["line"]
    # Absolute over-cap count still uses full crypto holdings, not the bit cap.
    assert "over cap 5/1" in g_short["line"]


def test_crypto_policy_glance_empty_book() -> None:
    g = build_crypto_policy_glance([])
    assert g["ready"] is True
    assert g["tone"] == "open"
    assert "slot open 0/1" in g["line"]


def test_crypto_policy_glance_from_portfolio_dict() -> None:
    g = _crypto_policy_glance_from_portfolio(
        {
            "holdings": {"AAPL": 1.0, "ETH-USD": 0.5},
            "avg_buy_price": {"AAPL": 100.0, "ETH-USD": 2000.0},
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "full"
    assert g["count"] == 1
    assert "ETH-USD" in g["line"]


def test_crypto_policy_glance_from_portfolio_refuses_bool_avg() -> None:
    """Bool/gap avg must not invent a crypto slot-full on Charts.

    xang1234 refuse-shadow + tradermonty #655/#916: bare holdings keys
    previously counted BTC-USD with avg=True as a live crypto slot
    (open-slot / listed-fund / Overview usable rows already refuse).
    """
    # Junk crypto avg + real equity → slot must stay open (not invent full).
    g = _crypto_policy_glance_from_portfolio(
        {
            "holdings": {"AAPL": 10.0, "BTC-USD": 0.01},
            "avg_buy_price": {"AAPL": 100.0, "BTC-USD": True},
        }
    )
    assert g["ready"] is True
    assert g["tone"] == "open"
    assert g["count"] == 0
    assert "slot open 0/1" in g["line"]
    assert "BTC-USD" not in g["line"]

    # Bool qty invents True→1 share into the crypto slot — refuse.
    g2 = _crypto_policy_glance_from_portfolio(
        {
            "holdings": {"ETH-USD": True},
            "avg_buy_price": {"ETH-USD": 2000.0},
        }
    )
    assert g2["count"] == 0
    assert g2["tone"] == "open"
    assert "ETH-USD" not in g2["line"]


def test_clip_crypto_policy_line_refuses_bool_ceiling() -> None:
    """True→1 must not invent line[:True]; False must not wipe via [:False]."""
    long = "x" * (CRYPTO_POLICY_LINE_CHARS + 24)
    assert len(long) > CRYPTO_POLICY_LINE_CHARS
    default = _clip_crypto_policy_line(long)
    assert len(default) == CRYPTO_POLICY_LINE_CHARS
    assert default.endswith("…")
    assert default == long[: CRYPTO_POLICY_LINE_CHARS - 1] + "…"
    assert _clip_crypto_policy_line(long, True) == default
    assert _clip_crypto_policy_line(long, False) == default
    assert _clip_crypto_policy_line(long, 0) == default
    assert _coerce_crypto_policy_line_chars(True) == CRYPTO_POLICY_LINE_CHARS
    assert _coerce_crypto_policy_line_chars(False) == CRYPTO_POLICY_LINE_CHARS
    thin = _clip_crypto_policy_line(long, 12)
    assert thin == long[:11] + "…"
    assert len(thin) == 12


def test_crypto_policy_glance_refuses_bool_line_ceiling() -> None:
    """line_n=True must not invent a one-char strip; False must not wipe."""
    holdings = [{"symbol": "AAPL"}, {"symbol": "BTC-USD"}]
    g = build_crypto_policy_glance(holdings)
    g_bool = build_crypto_policy_glance(holdings, line_n=True)
    g_false = build_crypto_policy_glance(holdings, line_n=False)
    assert g_bool["line"] == g["line"]
    assert g_false["line"] == g["line"]
    assert len(g["line"]) <= CRYPTO_POLICY_LINE_CHARS
    g_short = build_crypto_policy_glance(holdings, line_n=12)
    assert len(g_short["line"]) == 12
    assert g_short["line"].endswith("…")


def _write_dec16_crypto_book(root: Path) -> None:
    """16 Dec 23:46 book still held BTC after ETH stop; later bought ETH again."""
    rows = [
        {
            "type": "BUY",
            "timestamp": "2026-12-10 02:19:20",
            "symbol": "ETH-USD",
            "quantity": 5.06,
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-16 15:04:54",
            "symbol": "ETH-USD",
            "quantity": 5.06,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-16 21:37:09",
            "symbol": "BTC-USD",
            "quantity": 0.15,
        },
        {
            "type": "SELL",
            "timestamp": "2026-12-19 01:08:18",
            "symbol": "BTC-USD",
            "quantity": 0.15,
        },
        {
            "type": "BUY",
            "timestamp": "2026-12-19 01:15:20",
            "symbol": "ETH-USD",
            "quantity": 4.39,
        },
    ]
    (root / "trades.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )


def test_scan_log_crypto_uses_that_scan_book_not_live_eth(tmp_path) -> None:
    """A 16 Dec archive must not inherit today's slot-full ETH-USD."""
    _write_dec16_crypto_book(tmp_path)
    live = build_crypto_policy_glance(
        [{"symbol": "ETH-USD"}], ref_eur=10_000
    )
    day = build_scan_log_crypto_policy_glance(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
    )
    assert "ETH-USD" in str(live.get("line") or "")
    assert "~€" in str(live.get("line") or "")
    assert day["ready"] is True
    assert day["count"] == 1
    assert day["tone"] == "full"
    assert "BTC-USD" in str(day.get("line") or "")
    assert "ETH-USD" not in str(day.get("line") or "")
    assert day.get("ref_eur") is None
    assert "~€" not in str(day.get("line") or "")


def test_scan_log_crypto_keeps_live_glance_on_today(tmp_path) -> None:
    live = {
        "ready": True,
        "tone": "full",
        "line": "slot full 1/1 · TP/SL live · BTC/ETH only · exits ±10% · ETH-USD",
        "count": 1,
        "symbols": ["ETH-USD"],
    }
    got = build_scan_log_crypto_policy_glance(
        tmp_path,
        "2026-12-21",
        scan_time="2026-12-21T15:45:51Z",
        live_glance=live,
        now=NOW,
    )
    assert got["line"] == live["line"]
    assert got["tone"] == "full"


def test_scan_log_crypto_missing_clock_does_not_invent_live_slot(
    tmp_path,
) -> None:
    live = build_crypto_policy_glance([{"symbol": "ETH-USD"}])
    got = build_scan_log_crypto_policy_glance(
        tmp_path,
        "2026-12-16",
        scan_time=None,
        body="no generated stamp",
        live_glance=live,
        now=NOW,
    )
    assert got["ready"] is True
    assert "missing" in str(got.get("line") or "")
    assert "ETH-USD" not in str(got.get("line") or "")
    missing_day = build_scan_log_crypto_policy_glance(
        tmp_path,
        True,
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
    )
    assert "missing" in str(missing_day.get("line") or "")
    assert "ETH-USD" not in str(missing_day.get("line") or "")


def test_crypto_policy_glance_speaks_live_rr_when_marked() -> None:
    """Holdings already print live RR; Crypto cannot hide that band."""
    marked = [
        {
            "symbol": "ETH-USD",
            "marked": True,
            "unrealized_pct": 0.2,
            "kind": "crypto",
        }
    ]
    g = build_crypto_policy_glance(marked, ref_eur=6107.87)
    assert g["ready"] is True
    assert "ETH-USD · live RR thin" in g["line"]
    assert len(g["line"]) <= CRYPTO_POLICY_LINE_CHARS
    silent = build_crypto_policy_glance([{"symbol": "ETH-USD"}])
    assert "live RR" not in silent["line"]
    unmarked = build_crypto_policy_glance(
        [{**marked[0], "marked": False, "unrealized_pct": None}]
    )
    assert "live RR" not in unmarked["line"]
    inferred = build_crypto_policy_glance(
        [{"symbol": "ETH-USD", "unrealized_pct": 0.2, "kind": "crypto"}]
    )
    assert "live RR" not in inferred["line"]


def test_crypto_policy_live_marks_speak_on_desk_and_charts(
    tmp_path: Path,
) -> None:
    """Scan-marked ETH crypto glance must speak Book live RR."""
    (tmp_path / "portfolio.json").write_text(
        json.dumps(
            {
                "cash": 5000,
                "initial_cash": 10000,
                "holdings": {"ETH-USD": 1},
                "avg_buy_price": {"ETH-USD": 1546.25},
                "total_fees_paid": 0,
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "trades.jsonl").write_text("", encoding="utf-8")
    arch = tmp_path / "archive"
    arch.mkdir()
    payload = {
        "scan_time": "2026-12-30T02:00:00Z",
        "listed_funds": [],
        "recommendations": [],
        "crypto_leaders": [{"symbol": "ETH-USD", "price": 1548.65}],
        "stock_breakouts": [],
    }
    (arch / "opportunities_latest.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )
    from openbb_backend.desk import load_desk_snapshot

    snap = load_desk_snapshot(tmp_path, live_marks=False)
    g = snap["crypto_policy_glance"]
    assert g["ready"] is True
    assert "ETH-USD · live RR thin" in g["line"]
    from openbb_backend.charts import load_chart_payload

    charts = load_chart_payload(tmp_path)["crypto_policy_glance"]
    assert "ETH-USD · live RR thin" in charts["line"]


def test_scan_log_crypto_older_day_stays_silent_on_live_rr(tmp_path) -> None:
    """Older scan-log crypto must not inherit today's live RR band."""
    _write_dec16_crypto_book(tmp_path)
    live = build_crypto_policy_glance(
        [
            {
                "symbol": "ETH-USD",
                "marked": True,
                "unrealized_pct": 0.2,
                "kind": "crypto",
            }
        ]
    )
    day = build_scan_log_crypto_policy_glance(
        tmp_path,
        "2026-12-16",
        scan_time="2026-12-16T23:46:39Z",
        live_glance=live,
        now=NOW,
    )
    assert "ETH-USD · live RR thin" in str(live.get("line") or "")
    assert "BTC-USD" in str(day.get("line") or "")
    assert "live RR" not in str(day.get("line") or "")

