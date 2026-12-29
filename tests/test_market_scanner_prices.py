"""tradermonty #655/#754/#798: scan marks/% refuse bool/gap/NaN invent."""

from __future__ import annotations

import math

import pytest

from stock_checker.market_scanner import (
    MarketScanner,
    _crypto_rank_score,
    breakout_from_high,
    coerce_scan_price,
    coerce_signed_pct,
    crypto_momentum_reasoning,
    format_paper_scan_last,
    format_scan_vol_pct,
    heal_breakout_rec_reasoning,
    heal_crypto_rec_reasoning,
    heal_listed_fund_rec_reasoning,
    heal_rec_reasoning,
    listed_fund_reasoning,
    listed_fund_risk_map,
    rec_with_crypto_risk,
    rec_with_crypto_vol,
    rec_with_listed_fund_risk,
    crypto_leader_risk_map,
    readable_stock_breakout_score,
    stock_breakout_reasoning,
    stock_breakout_score,
    crypto_macd_hist_display,
    crypto_rsi_display,
    day_range_pct,
    finalize_crypto_momentum_score,
    pct_from_high_sort_key,
    rank_crypto_from_ticker,
    stock_near_high,
    stock_pulse_side,
)


def test_coerce_scan_price_refuses_invalid():
    assert coerce_scan_price(100.5) == 100.5
    assert coerce_scan_price(True) is None
    assert coerce_scan_price(False) is None
    assert coerce_scan_price(0) is None
    assert coerce_scan_price(-1) is None
    assert coerce_scan_price(math.nan) is None
    assert coerce_scan_price(None) is None
    assert coerce_scan_price("12.5") is None


def test_format_paper_scan_last_stamps_euros_not_dollars():
    """Console lasts match the paper book. Bool/gap stays n/a, never €1."""
    assert format_paper_scan_last(47263.70) == "€47,263.70"
    assert format_paper_scan_last(1521.75, width=12) == "€    1,521.75"
    assert format_paper_scan_last(True) == "n/a"
    assert format_paper_scan_last(None, width=12) == "         n/a"
    assert "$" not in format_paper_scan_last(47263.70)


def test_coerce_signed_pct_refuses_invalid_and_keeps_signed():
    assert coerce_signed_pct(-1.5) == -1.5
    assert coerce_signed_pct(0.0) == 0.0
    assert coerce_signed_pct(2.25) == 2.25
    assert coerce_signed_pct(True) is None
    assert coerce_signed_pct(False) is None
    assert coerce_signed_pct(math.nan) is None
    assert coerce_signed_pct(None) is None
    assert coerce_signed_pct("1.2") is None


def test_crypto_momentum_reasoning_signs_a_down_day():
    """A hardcoded plus must not print ``+-0.64%`` beside signed chips."""
    assert (
        crypto_momentum_reasoning(-0.64, 6.5)
        == "-0.64% 24h momentum, 6.50% volatility"
    )
    assert "+-" not in crypto_momentum_reasoning(-0.64, 6.5)
    assert (
        crypto_momentum_reasoning(0.91, 6.5)
        == "+0.91% 24h momentum, 6.50% volatility"
    )
    assert crypto_momentum_reasoning(0.0, 6.5) == "+0.00% 24h momentum, 6.50% volatility"
    assert crypto_momentum_reasoning(True, 6.5) == "24h n/a, 6.50% volatility"
    assert crypto_momentum_reasoning(-0.64, True) == "-0.64% 24h momentum, vol n/a"
    assert crypto_momentum_reasoning(None, None) == "24h n/a, vol n/a"
    assert (
        crypto_momentum_reasoning(1.8384214256784093, 3.2592602047328474)
        == "+1.84% 24h momentum, 3.26% volatility"
    )
    assert format_scan_vol_pct(2.9665484706229823) == "2.97%"
    assert format_scan_vol_pct(0.0) == "0.00%"
    assert format_scan_vol_pct(0.004) == "0.004%"
    assert format_scan_vol_pct(True) is None


def test_heal_crypto_rec_reasoning_rewrites_archived_plus_minus():
    """Desk/markdown must not keep a scan archive ``+-`` why."""
    archived = {
        "asset_class": "crypto",
        "change_24h": -0.64,
        "reasoning": "+-0.64% 24h momentum, 6.5% volatility",
    }
    assert heal_crypto_rec_reasoning(archived) == (
        "-0.64% 24h momentum, 6.50% volatility"
    )
    live = rec_with_crypto_vol(
        {
            "symbol": "ETH-USD",
            "asset_class": "crypto",
            "change_24h": 1.8384214256784093,
            "reasoning": "+1.84% 24h momentum, 3.3% volatility",
        },
        {"ETH-USD": 3.2592602047328474},
    )
    assert heal_crypto_rec_reasoning(live) == (
        "+1.84% 24h momentum, 3.26% volatility"
    )
    missing_chg = {
        "asset_class": "crypto",
        "reasoning": "+-0.64% 24h momentum, 6.5% volatility",
    }
    assert heal_crypto_rec_reasoning(missing_chg).startswith("-0.64%")
    stock = {
        "asset_class": "stock",
        "change_24h": -0.64,
        "reasoning": "STRONG breakout, -0.49% from 52w high",
    }
    assert heal_crypto_rec_reasoning(stock) == stock["reasoning"]
    keep = {
        "asset_class": "crypto",
        "reasoning": "test reason",
    }
    assert heal_crypto_rec_reasoning(keep) == "test reason"


def test_crypto_rec_why_speaks_stored_atr_stop():
    """Ideas chips already print ETH ``stop atr`` while rec why hid it."""
    stop = "stop atr €1,474.99 (−6.52%) · tgt +20% · R:R 3.1 (ok)"
    assert crypto_momentum_reasoning(0.42, 3.2592602047328474, stop) == (
        "+0.42% 24h momentum, 3.26% volatility · " + stop
    )
    assert "risk n/a" not in crypto_momentum_reasoning(0.42, 3.26, "risk n/a")
    archived = {
        "symbol": "ETH-USD",
        "asset_class": "crypto",
        "change_24h": 0.4238852327549902,
        "volatility": 3.2592602047328474,
        "reasoning": "+0.42% 24h momentum, 3.26% volatility",
    }
    leaders = {
        "crypto_leaders": [
            {
                "symbol": "ETH-USD",
                "risk_note": stop,
                "risk_rr": 3.1,
                "risk_rr_ok": True,
            }
        ]
    }
    joined = rec_with_crypto_risk(archived, crypto_leader_risk_map(leaders))
    assert heal_crypto_rec_reasoning(joined) == (
        "+0.42% 24h momentum, 3.26% volatility · " + stop
    )
    assert heal_crypto_rec_reasoning(archived) == archived["reasoning"]
    stock = {
        "symbol": "TMO",
        "asset_class": "stock",
        "strategy": "breakout",
        "reasoning": "STRONG breakout, +0.00% from 52w high",
    }
    assert rec_with_crypto_risk(stock, crypto_leader_risk_map(leaders)) == stock


def test_stock_breakout_reasoning_speaks_stored_24h():
    """JSON stored MA ``1.80`` while rec why hid the day move."""
    assert stock_breakout_reasoning("STRONG", 0.0, 1.7999019855354417) == (
        "STRONG breakout, +0.00% from 52w high · +1.80% 24h"
    )
    assert stock_breakout_reasoning(
        "STRONG", -0.2707845433255095, 0.9856232399585094, "stop atr €133.50 (−2.03%)"
    ) == (
        "STRONG breakout, -0.27% from 52w high · +0.99% 24h · "
        "stop atr €133.50 (−2.03%)"
    )
    missing = stock_breakout_reasoning("MODERATE", -1.68, None)
    assert missing == "MODERATE breakout, -1.68% from 52w high"
    assert "24h" not in missing
    assert "24h" not in stock_breakout_reasoning("STRONG", 0.0, True)


def test_heal_breakout_rec_reasoning_inserts_archived_24h():
    """Archived rec why hid MA ``+1.80% 24h`` beside stored ``change_24h``."""
    archived = {
        "asset_class": "stock",
        "strategy": "breakout",
        "change_24h": 1.7999019855354417,
        "reasoning": (
            "STRONG breakout, +0.00% from 52w high · stop atr €665.88 (−2.86%)"
        ),
    }
    assert heal_breakout_rec_reasoning(archived) == (
        "STRONG breakout, +0.00% from 52w high · +1.80% 24h · "
        "stop atr €665.88 (−2.86%)"
    )
    assert heal_rec_reasoning(archived) == heal_breakout_rec_reasoning(archived)
    already = dict(archived)
    already["reasoning"] = heal_breakout_rec_reasoning(archived)
    assert heal_breakout_rec_reasoning(already) == already["reasoning"]
    missing = {
        "asset_class": "stock",
        "strategy": "breakout",
        "reasoning": "STRONG breakout, +0.00% from 52w high",
    }
    assert heal_breakout_rec_reasoning(missing) == missing["reasoning"]
    crypto = {
        "asset_class": "crypto",
        "change_24h": 0.70,
        "reasoning": "+0.70% 24h momentum, 3.26% volatility",
    }
    assert heal_breakout_rec_reasoning(crypto) == crypto["reasoning"]


def test_listed_fund_rec_why_speaks_stored_risk_note():
    """Screener recs already print SXR8 ``risk n/a`` while rec why hid it."""
    note = "risk n/a (stop ≥ entry)"
    assert listed_fund_reasoning(
        "US equity", 0.6968924562069663, -1.6682113067655115, note
    ) == (
        "US equity fund · +0.70% 24h · -1.67% from 52w high · " + note
    )
    assert listed_fund_reasoning("US equity", 0.70, -1.67) == (
        "US equity fund · +0.70% 24h · -1.67% from 52w high"
    )
    archived = {
        "symbol": "SXR8.DE",
        "asset_class": "etf",
        "strategy": "fund",
        "reasoning": "US equity fund · +0.70% 24h · -1.67% from 52w high",
        "risk_note": note,
    }
    spoken = "risk n/a"
    assert heal_listed_fund_rec_reasoning(archived) == (
        archived["reasoning"] + " · " + spoken
    )
    assert heal_rec_reasoning(archived) == heal_listed_fund_rec_reasoning(archived)
    already = dict(archived)
    already["reasoning"] = heal_listed_fund_rec_reasoning(archived)
    assert heal_listed_fund_rec_reasoning(already) == already["reasoning"]
    lying_why = dict(archived)
    lying_why["reasoning"] = archived["reasoning"] + " · " + note
    assert heal_listed_fund_rec_reasoning(lying_why) == (
        archived["reasoning"] + " · " + spoken
    )
    computed = dict(archived)
    computed["day_high"] = 751.0
    computed["day_low"] = 748.0
    assert heal_listed_fund_rec_reasoning(computed) == (
        archived["reasoning"] + " · " + note
    )
    missing_note = {
        "symbol": "SXR8.DE",
        "asset_class": "etf",
        "strategy": "fund",
        "reasoning": archived["reasoning"],
    }
    sleeve = {
        "listed_funds": [{"symbol": "SXR8.DE", "risk_note": note}]
    }
    joined = rec_with_listed_fund_risk(
        missing_note, listed_fund_risk_map(sleeve)
    )
    assert heal_listed_fund_rec_reasoning(joined) == (
        archived["reasoning"] + " · risk n/a"
    )
    assert heal_listed_fund_rec_reasoning(missing_note) == missing_note["reasoning"]
    crypto = {
        "asset_class": "crypto",
        "strategy": "momentum",
        "reasoning": "+0.42% 24h momentum, 3.26% volatility",
        "risk_note": "stop atr €1,474.99 (−6.52%)",
    }
    assert heal_listed_fund_rec_reasoning(crypto) == crypto["reasoning"]
    assert rec_with_listed_fund_risk(crypto, listed_fund_risk_map(sleeve)) == crypto


def test_stock_near_high_uses_breakout_band_not_tautology():
    """Near-high is within 5% of the high — not ``pct <= 5`` of any print."""
    assert stock_near_high(-1.0) is True
    assert stock_near_high(-5.0) is True
    assert stock_near_high(0.0) is True
    assert stock_near_high(-5.01) is False
    assert stock_near_high(-12.0) is False
    assert stock_near_high(True) is False
    assert stock_near_high(None) is False


def test_stock_pulse_side_refuses_invalid_no_invent_flat():
    """xang1234 breadth: unavailable % must not count as flat in stock_scan_n."""
    assert stock_pulse_side(1.5) == "up"
    assert stock_pulse_side(-0.25) == "down"
    assert stock_pulse_side(0.0) == "flat"
    assert stock_pulse_side(True) is None
    assert stock_pulse_side(False) is None
    assert stock_pulse_side(math.nan) is None
    assert stock_pulse_side(None) is None
    assert stock_pulse_side("1.2") is None


def test_breakout_from_high_refuses_bool_and_gap():
    assert breakout_from_high(95.0, 100.0) == (95.0, 100.0, -5.0)
    assert breakout_from_high(True, 100.0) is None
    assert breakout_from_high(95.0, True) is None
    assert breakout_from_high(0, 100.0) is None
    assert breakout_from_high(95.0, math.nan) is None
    assert breakout_from_high(95.0, None) is None


def test_breakout_from_high_heals_post_breakout_stale_high():
    """tradermonty #936: print > claimed high → at-high 0%, never +N% invent."""
    assert breakout_from_high(105.0, 100.0) == (105.0, 105.0, 0.0)
    assert breakout_from_high(100.0, 100.0) == (100.0, 100.0, 0.0)
    assert breakout_from_high(99.0, 100.0) == (99.0, 100.0, -1.0)


def test_day_range_pct_refuses_invalid_no_invent_flat():
    """Missing high/low must not invent 0% vol via last-print fallback."""
    assert day_range_pct(110.0, 100.0) == 10.0
    assert day_range_pct(100.0, 100.0) == 0.0  # real flat day
    assert day_range_pct(True, 100.0) is None
    assert day_range_pct(110.0, True) is None
    assert day_range_pct(None, 100.0) is None
    assert day_range_pct(110.0, None) is None
    assert day_range_pct(math.nan, 100.0) is None
    assert day_range_pct(90.0, 100.0) is None  # inverted
    assert day_range_pct(0, 100.0) is None
    assert day_range_pct(110.0, 0) is None


def test_rank_crypto_from_ticker_refuses_incomplete_marks():
    """Full-universe momentum must not invent scores from None/bool fields."""
    ok = rank_crypto_from_ticker(
        yf_symbol="BTC-USD",
        binance_symbol="BTCUSDT",
        data={
            "current_price": 50_000.0,
            "change_24h": 2.5,
            "high_24h": 51_000.0,
            "low_24h": 49_000.0,
            "volume_24h": 100.0,
            "volume_usdt": 20_000_000.0,
        },
    )
    assert ok is not None
    assert ok["symbol"] == "BTC-USD"
    assert ok["price"] == 50_000.0
    assert ok["change_24h"] == 2.5
    assert ok["volatility"] == pytest.approx((51_000.0 - 49_000.0) / 49_000.0 * 100.0)
    assert ok["score"] > 2.5

    # Missing 24h% after ticker coerce — do not invent flat momentum.
    assert (
        rank_crypto_from_ticker(
            yf_symbol="ETH-USD",
            binance_symbol="ETHUSDT",
            data={
                "current_price": 3_000.0,
                "change_24h": None,
                "high_24h": 3_100.0,
                "low_24h": 2_900.0,
                "volume_usdt": 30_000_000.0,
            },
        )
        is None
    )
    # Bool leftover must not invent $1 / +1% / flat range.
    assert (
        rank_crypto_from_ticker(
            yf_symbol="X-USD",
            binance_symbol="XUSDT",
            data={
                "current_price": True,
                "change_24h": True,
                "high_24h": True,
                "low_24h": True,
                "volume_usdt": True,
            },
        )
        is None
    )
    # volume_usdt=None with present key must not fall through to invent;
    # usable base×price still ranks.
    base_only = rank_crypto_from_ticker(
        yf_symbol="SOL-USD",
        binance_symbol="SOLUSDT",
        data={
            "current_price": 100.0,
            "change_24h": -1.0,
            "high_24h": 105.0,
            "low_24h": 95.0,
            "volume_24h": 200_000.0,
            "volume_usdt": None,
        },
    )
    assert base_only is not None
    assert base_only["volume_usdt"] == pytest.approx(20_000_000.0)
    assert base_only["volume_24h"] == pytest.approx(200_000.0)
    # Quote-only: keep volume_24h=None — never invent a dead 0 base tape.
    quote_only = rank_crypto_from_ticker(
        yf_symbol="AVAX-USD",
        binance_symbol="AVAXUSDT",
        data={
            "current_price": 20.0,
            "change_24h": 1.0,
            "high_24h": 21.0,
            "low_24h": 19.0,
            "volume_24h": None,
            "volume_usdt": 40_000_000.0,
        },
    )
    assert quote_only is not None
    assert quote_only["volume_usdt"] == pytest.approx(40_000_000.0)
    assert quote_only["volume_24h"] is None
    assert (
        rank_crypto_from_ticker(
            yf_symbol="BAD-USD",
            binance_symbol="BADUSDT",
            data={
                "current_price": 10.0,
                "change_24h": 1.0,
                "high_24h": 11.0,
                "low_24h": 9.0,
                "volume_24h": None,
                "volume_usdt": None,
            },
        )
        is None
    )


def test_scan_live_crypto_majors_refuses_invented_zero_volume(monkeypatch) -> None:
    """Missing/bool volume must not invent a dead $0 tape or score bonus."""
    scanner = MarketScanner.__new__(MarketScanner)
    prices = {
        "BTCUSDT": {
            "current_price": 50_000.0,
            "change_24h": 1.5,
            "high_24h": 51_000.0,
            "low_24h": 49_000.0,
            "volume_24h": None,
            "volume_usdt": 80_000_000.0,
        },
        "ETHUSDT": {
            "current_price": 3_000.0,
            "change_24h": -0.5,
            "high_24h": 3_100.0,
            "low_24h": 2_900.0,
            "volume_24h": True,
            "volume_usdt": True,
        },
    }

    class _Binance:
        def get_crypto_price(self, symbol: str):
            return prices.get(symbol)

    class _Persist:
        def track_scanned_symbols_batch(self, symbols, kind):
            self.last = (list(symbols), kind)

    scanner.binance = _Binance()
    scanner.persistence = _Persist()
    out = scanner.scan_live_crypto_majors()
    assert len(out) == 1
    row = out[0]
    assert row["symbol"] == "BTC-USD"
    assert row["volume_usdt"] == pytest.approx(80_000_000.0)
    assert row["volume_24h"] is None
    assert row["score"] > 1.5


def test_crypto_pre_deep_rank_refuses_bool_gap_invent():
    """xang1234 + portfolio AI: pre-deep top-N never bare x['score'].

    True→1.0 / missing invent used to outrank an honest flat 0 into the
    deep-analysis strip (post-deep re-sort already used _crypto_rank_score).
    """
    rows = [
        {"symbol": "JUNK", "score": True},
        {"symbol": "GAP", "score": None},
        {"symbol": "FLAT", "score": 0.0},
        {"symbol": "ETH", "score": 12.5},
        {"symbol": "BAD", "score": False},
    ]
    ranked = sorted(rows, key=_crypto_rank_score, reverse=True)
    assert [r["symbol"] for r in ranked[:2]] == ["ETH", "FLAT"]
    # Bare score key puts True ahead of honest flat 0.
    invent = sorted(rows, key=lambda x: x["score"] or 0.0, reverse=True)
    assert invent[1]["symbol"] == "JUNK"
    invent_syms = [r["symbol"] for r in invent]
    assert invent_syms.index("JUNK") < invent_syms.index("FLAT")


def test_breakout_pct_from_high_sort_refuses_bool_gap_invent():
    """xang1234 + portfolio AI: breakout top-N never bare pct_from_high.

    True→+1% / missing invent used to outrank honest −1% near-high into the
    top-3 stock sleeve (identify_best takes breakouts[:3] after this sort).
    """
    rows = [
        {"symbol": "JUNK", "pct_from_high": True},
        {"symbol": "GAP", "pct_from_high": None},
        {"symbol": "NEAR", "pct_from_high": -1.0},
        {"symbol": "AT", "pct_from_high": 0.0},
        {"symbol": "BAD", "pct_from_high": False},
    ]
    ranked = sorted(rows, key=pct_from_high_sort_key, reverse=True)
    assert [r["symbol"] for r in ranked[:2]] == ["AT", "NEAR"]
    # Bare pct key puts True ahead of honest near-high.
    invent = sorted(rows, key=lambda x: x["pct_from_high"] or 0.0, reverse=True)
    invent_syms = [r["symbol"] for r in invent]
    assert invent_syms.index("JUNK") < invent_syms.index("NEAR")


def test_crypto_rsi_macd_display_null_unknown_keeps_other_candidates():
    """tradermonty #963: null/bool RSI·MACD stay N/A; bad macd never aborts."""
    assert crypto_rsi_display(None) == "  N/A"
    assert crypto_rsi_display(True) == "  N/A"
    assert crypto_rsi_display(False) == "  N/A"
    assert crypto_rsi_display(math.nan) == "  N/A"
    assert crypto_rsi_display(-5.0) == "  N/A"
    assert crypto_rsi_display(150.0) == "  N/A"
    assert crypto_rsi_display(0.0) == f"{0.0:>5.1f}"
    assert crypto_rsi_display(55.5) == f"{55.5:>5.1f}"

    assert crypto_macd_hist_display(None) == "    N/A"
    assert crypto_macd_hist_display(True) == "    N/A"
    assert crypto_macd_hist_display({"histogram": None}) == "    N/A"
    assert crypto_macd_hist_display({"histogram": True}) == "    N/A"
    assert crypto_macd_hist_display({"histogram": math.nan}) == "    N/A"
    assert crypto_macd_hist_display({}) == "    N/A"
    # Genuine zero hist still speaks (unknown ≠ measured flat).
    assert crypto_macd_hist_display({"histogram": 0.0}) == f"{0.0:>7.2f}"
    assert crypto_macd_hist_display({"histogram": 0.25}) == f"{0.25:>7.2f}"

    # One bad optional meter must not TypeError-abort the ranked strip.
    rows = [
        {"symbol": "BAD", "rsi": True, "macd": True},
        {"symbol": "GAP", "rsi": None, "macd": {"histogram": None}},
        {"symbol": "OK", "rsi": 42.0, "macd": {"histogram": 0.0}},
    ]
    spoken = [
        (r["symbol"], crypto_rsi_display(r["rsi"]), crypto_macd_hist_display(r["macd"]))
        for r in rows
    ]
    assert spoken[0] == ("BAD", "  N/A", "    N/A")
    assert spoken[1] == ("GAP", "  N/A", "    N/A")
    assert spoken[2] == ("OK", f"{42.0:>5.1f}", f"{0.0:>7.2f}")


def test_finalize_crypto_momentum_score_refuses_bool_bonuses():
    """Deep-analysis True must not invent breakout/RSI/MACD/pressure bonuses."""
    base_only = finalize_crypto_momentum_score({"score": 10.0})
    assert base_only == pytest.approx(10.0)

    ok = finalize_crypto_momentum_score(
        {
            "score": 10.0,
            "breakout_score": 100.0,
            "liquidity_score": 50.0,
            "rsi": 35.0,
            "macd": {"histogram": 0.5},
            "pressure_score": 40.0,
        }
    )
    # 10 + 100*0.3 + 50*0.2 + RSI+5 + MACD+3 + pressure+3
    assert ok == pytest.approx(10.0 + 30.0 + 10.0 + 5 + 3 + 3)

    # Bool leftovers: True*0.3 / True<40 / True>0.1 must not invent bonuses.
    refuse = finalize_crypto_momentum_score(
        {
            "score": 10.0,
            "breakout_score": True,
            "liquidity_score": True,
            "rsi": True,
            "macd": {"histogram": True},
            "pressure_score": True,
        }
    )
    assert refuse == pytest.approx(10.0)

    # Bool/missing base with no fired bonuses → None (never invent calm 0).
    assert finalize_crypto_momentum_score({"score": True}) is None
    assert finalize_crypto_momentum_score({}) is None
    # Real ticker score 0 still returns 0; bonus-only path still speaks.
    assert finalize_crypto_momentum_score({"score": 0.0}) == pytest.approx(0.0)
    assert finalize_crypto_momentum_score({"rsi": 35.0}) == pytest.approx(5.0)
    # Out-of-band RSI must not invent ±5 (parity with coerce_rsi scorers).
    assert finalize_crypto_momentum_score({"score": 10.0, "rsi": -5.0}) == pytest.approx(
        10.0
    )
    assert finalize_crypto_momentum_score({"score": 10.0, "rsi": 150.0}) == pytest.approx(
        10.0
    )
    assert finalize_crypto_momentum_score({"rsi": -5.0}) is None


def test_stock_breakout_score_matches_rec_band() -> None:
    """Rec ``40 + pct_from_high`` cannot hide on the sleeve JSON."""
    assert stock_breakout_score(-0.7546439628482983) == pytest.approx(
        39.2453560371517
    )
    assert stock_breakout_score(True) is None
    assert readable_stock_breakout_score(
        {"pct_from_high": -0.7546439628482983}
    ) == pytest.approx(39.2453560371517)
    assert readable_stock_breakout_score({"score": True, "pct_from_high": -0.75}) is None
    assert readable_stock_breakout_score({"score": 39.0}) == pytest.approx(39.0)


def test_scan_report_tables_sign_24h_and_from_high_like_rec_notes() -> None:
    """Scan tables printed unsigned ``1.29%`` beside rec ``+1.29% 24h momentum``."""
    scanner = object.__new__(MarketScanner)
    report = scanner._format_opportunities_report(
        {
            "scan_time": "2026-12-27T12:51:37Z",
            "crypto_leaders": [
                {
                    "symbol": "ETH-USD",
                    "price": 1593.36,
                    "change_24h": 1.2930541251859429,
                    "volatility": 2.372202230559175,
                    "score": 12.47915524046553,
                }
            ],
            "stock_breakouts": [
                {
                    "symbol": "TMO",
                    "sector": "healthcare",
                    "price": 500.0,
                    "pct_from_high": 0.0,
                    "daily_change_pct": 1.7999019855354417,
                    "strength": "STRONG",
                }
            ],
            "listed_funds": [
                {
                    "symbol": "SXR8.DE",
                    "theme": "us_equity",
                    "asset_class": "etf",
                    "price": 742.7,
                    "daily_change_pct": 0.6968924562069663,
                    "pct_from_high": -1.6682113067655115,
                    "score": 28.363250194853865,
                }
            ],
            "recommendations": [
                {
                    "rank": 1,
                    "symbol": "ETH-USD",
                    "asset_class": "crypto",
                    "strategy": "momentum",
                    "score": 12.47915524046553,
                    "price": 1593.36,
                    "reasoning": "+1.29% 24h momentum, 2.4% volatility",
                }
            ],
        }
    )
    recs = report.split("TOP RECOMMENDATIONS", 1)[1].split("TOP CRYPTO", 1)[0]
    crypto = report.split("TOP CRYPTO MOMENTUM LEADERS", 1)[1].split(
        "STOCK BREAKOUTS", 1
    )[0]
    stocks = report.split("STOCK BREAKOUTS", 1)[1].split("LISTED FUNDS", 1)[0]
    funds = report.split("LISTED FUNDS", 1)[1]
    assert "+1.29% 24h momentum" in recs
    assert "+1.29%" in crypto
    assert "1.29%" not in crypto.replace("+1.29%", "")
    assert "2.37%" in crypto
    assert "2.4%" not in crypto.replace("2.37%", "")
    assert "+2.37%" not in crypto
    assert "+0.00%" in stocks
    assert "+1.80%" in stocks
    assert "24h%" in stocks
    assert "+0.70%" in funds
    assert "-1.67%" in funds
    assert "0.70%" not in funds.replace("+0.70%", "")
    assert "Score" in stocks
    assert "40.0" in stocks


def test_scan_report_tables_speak_stored_risk_notes() -> None:
    """Rec/chip stops cannot hide on risk-silent scan tables."""
    stop = "stop atr €1,424.11 (−8.51%) · tgt +20% · R:R 2.3 (ok)"
    swing = "stop swing €128.73 (−3.38%) · tgt +20% · R:R 5.9 (ok)"
    fund = "risk n/a (stop ≥ entry)"
    scanner = object.__new__(MarketScanner)
    report = scanner._format_opportunities_report(
        {
            "scan_time": "2026-12-28T06:11:05Z",
            "crypto_leaders": [
                {
                    "symbol": "ETH-USD",
                    "price": 1556.63,
                    "change_24h": -1.3773703250821914,
                    "volatility": 4.256635286385336,
                    "score": 10.750947318110477,
                    "risk_note": stop,
                },
                {
                    "symbol": "BTC-USD",
                    "price": 48409.88,
                    "change_24h": -1.7,
                    "volatility": 4.53,
                    "score": 10.6,
                    "risk_note": "risk n/a",
                },
            ],
            "stock_breakouts": [
                {
                    "symbol": "CSCO",
                    "sector": "technology",
                    "price": 133.23,
                    "pct_from_high": -0.5523624692095312,
                    "daily_change_pct": 1.6324662445647924,
                    "strength": "STRONG",
                    "score": 39.447637530790466,
                    "risk_note": swing,
                }
            ],
            "listed_funds": [
                {
                    "symbol": "SXR8.DE",
                    "theme": "us_equity",
                    "asset_class": "etf",
                    "price": 742.7,
                    "daily_change_pct": 0.6968924562069663,
                    "pct_from_high": -1.6682113067655115,
                    "score": 28.363250194853865,
                    "risk_note": fund,
                }
            ],
            "recommendations": [],
        }
    )
    crypto = report.split("TOP CRYPTO MOMENTUM LEADERS", 1)[1].split(
        "STOCK BREAKOUTS", 1
    )[0]
    stocks = report.split("STOCK BREAKOUTS", 1)[1].split("LISTED FUNDS", 1)[0]
    funds = report.split("LISTED FUNDS", 1)[1]
    eth = next(line for line in crypto.splitlines() if line.startswith("ETH-USD"))
    btc = next(line for line in crypto.splitlines() if line.startswith("BTC-USD"))
    csco = next(line for line in stocks.splitlines() if line.startswith("CSCO"))
    sxr8 = next(line for line in funds.splitlines() if line.startswith("SXR8.DE"))
    assert "Risk" in crypto
    assert stop in eth
    assert "risk n/a" not in btc
    assert swing in csco
    assert fund in sxr8
