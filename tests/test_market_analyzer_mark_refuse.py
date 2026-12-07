"""MarketAnalyzer close/% must refuse bool invents (tradermonty #700/#655)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pandas as pd

from stock_checker.market_analyzer import (
    MarketAnalyzer,
    abs_change_pct_sort_key,
    daily_hist_dict_from_frame,
    period_pct_change_contiguous,
    return_stdev_pct_adjacent,
)
from stock_checker.recommender import RecommendationEngine


def test_daily_hist_dict_dedupes_mixed_tz_same_day() -> None:
    """xang1234 align_closes: BTC historical_data is calendar days, not raw rows."""
    utc = timezone.utc
    ny = timezone(timedelta(hours=-5))
    hist = pd.DataFrame(
        {
            "Open": [8.0, 9.0, 9.5, 10.0],
            "High": [9.0, 10.0, 10.5, 11.0],
            "Low": [7.0, 8.0, 9.0, 9.5],
            "Close": [9.0, 10.0, 10.5, 11.0],
            "Volume": [100.0, 200.0, 250.0, 300.0],
        },
        index=[
            datetime(2024, 1, 1),
            datetime(2024, 1, 2, tzinfo=utc),
            datetime(2024, 1, 2, tzinfo=ny),
            datetime(2024, 1, 3),
        ],
    )
    out = daily_hist_dict_from_frame(hist, last_n=30)
    assert list(out) == ["2024-01-01", "2024-01-02", "2024-01-03"]
    # Last same-day stamp wins Close (NY after UTC on calendar day).
    assert out["2024-01-02"]["Close"] == 10.5
    # Raw tail(4) would keep 4 phantom rows; calendar collapse keeps 3.
    invent = hist.tail(30).to_dict(orient="index")
    assert len(invent) == 4


def test_get_bitcoin_data_historical_calendar_day(monkeypatch) -> None:
    """get_bitcoin_data historical_data must not invent phantom same-day bars."""
    analyzer = MarketAnalyzer()
    utc = timezone.utc
    ny = timezone(timedelta(hours=-5))
    # Contiguous closes after calendar collapse: 100, 110, 120 → clean %.
    hist = pd.DataFrame(
        {
            "Open": [100.0, 105.0, 108.0, 115.0],
            "High": [101.0, 106.0, 109.0, 121.0],
            "Low": [99.0, 104.0, 107.0, 114.0],
            "Close": [100.0, 105.0, 110.0, 120.0],
            "Volume": [1.0, 2.0, 3.0, 4.0],
        },
        index=[
            datetime(2024, 6, 1),
            datetime(2024, 6, 2, tzinfo=utc),
            datetime(2024, 6, 2, tzinfo=ny),
            datetime(2024, 6, 3),
        ],
    )

    monkeypatch.setattr(
        "stock_checker.market_analyzer.fetch_yfinance_history",
        lambda *_a, **_k: hist,
    )
    monkeypatch.setattr(
        "stock_checker.market_analyzer.fetch_yfinance_info",
        lambda *_a, **_k: {
            "volume24Hr": 1e6,
            "marketCap": 1e12,
            "fiftyTwoWeekHigh": 130.0,
            "fiftyTwoWeekLow": 90.0,
        },
    )
    # Avoid nested period fetches inventing extra hist calls.
    monkeypatch.setattr(analyzer, "_get_period_change", lambda *_a, **_k: 1.0)

    out = analyzer.get_bitcoin_data()
    hd = out["historical_data"]
    assert list(hd) == ["2024-06-01", "2024-06-02", "2024-06-03"]
    assert hd["2024-06-02"]["Close"] == 110.0
    assert out["current_price"] == 120.0
    assert out["change_30d"] == 20.0


def test_period_pct_change_contiguous_refuses_gap_stitch() -> None:
    """Any mid-series hole refuses first→last % (hist price_change peer).

    Endpoints-only used to stitch across Yahoo gaps and invent calm period %.
    """
    assert period_pct_change_contiguous([100.0, 110.0]) == 10.0
    # Drop-stitch would still speak 100→55 = −45%.
    assert period_pct_change_contiguous([100.0, float("nan"), 55.0]) is None
    assert period_pct_change_contiguous([100.0, True, 110.0]) is None
    assert period_pct_change_contiguous([100.0, 0.0, 110.0]) is None
    assert period_pct_change_contiguous([100.0]) is None
    assert period_pct_change_contiguous("junk") is None


def test_return_stdev_pct_adjacent_refuses_gap_stitch() -> None:
    """Any hole refuses the whole vol window (promote refuse-to-shorten).

    Adjacent-pair skip still pooled fragmented segments into one regime;
    mid-series NaN / bool / zero must not invent calm/crash continuity.
    """
    # Drop-stitch or segment-pool would still speak a vol from the sides.
    gappy = [100.0, 110.0, float("nan"), 50.0, 55.0]
    assert return_stdev_pct_adjacent(gappy) is None
    invent = return_stdev_pct_adjacent([100.0, 110.0, 50.0, 55.0])
    assert invent is not None and invent > 0.0
    # Bool / zero / gap refuse the whole series (no True→1.0 stitch).
    assert return_stdev_pct_adjacent([100.0, True, 110.0]) is None
    assert return_stdev_pct_adjacent([100.0, 0.0, 110.0]) is None
    assert return_stdev_pct_adjacent([100.0]) is None
    assert return_stdev_pct_adjacent("junk") is None
    # Clean two-bar series → one return → stdev 0.
    assert return_stdev_pct_adjacent([100.0, 110.0]) == 0.0


def test_abs_change_pct_sort_refuses_bool_gap_invent() -> None:
    """xang1234 + portfolio AI: movers top-N never bare abs(change_pct).

    True→1% / missing invent used to outrank honest flat 0 into the CLI/
    monitor movers strip (parity with breakout pct_from_high_sort_key).
    """
    rows = [
        {"symbol": "JUNK", "change_pct": True},
        {"symbol": "GAP", "change_pct": None},
        {"symbol": "FLAT", "change_pct": 0.0},
        {"symbol": "HOT", "change_pct": -4.5},
        {"symbol": "BAD", "change_pct": False},
    ]
    ranked = sorted(rows, key=abs_change_pct_sort_key, reverse=True)
    assert [r["symbol"] for r in ranked[:2]] == ["HOT", "FLAT"]
    # Bare abs(key) puts True ahead of honest flat 0.
    invent = sorted(rows, key=lambda x: abs(x["change_pct"] or 0.0), reverse=True)
    invent_syms = [r["symbol"] for r in invent]
    assert invent_syms.index("JUNK") < invent_syms.index("FLAT")


def test_get_top_movers_skips_bool_closes(monkeypatch) -> None:
    """True→$1 closes must not invent a mover row."""
    analyzer = MarketAnalyzer()
    monkeypatch.setattr(analyzer, "get_sp500_components", lambda: ["BAD", "OK"])

    class _Series:
        def __init__(self, vals):
            self._vals = vals

        @property
        def iloc(self):
            return self

        def __getitem__(self, idx: int):
            return self._vals[idx]

        def tolist(self):
            return list(self._vals)

    class _Hist:
        def __init__(self, closes):
            self.empty = False
            self._closes = closes

        def __len__(self) -> int:
            return len(self._closes)

        def __getitem__(self, key: str):
            assert key == "Close"
            return _Series(self._closes)

    def _fake_hist(symbol, period="1d", **_k):
        if symbol == "BAD":
            return _Hist([True, True])
        return _Hist([100.0, 110.0])

    def _fake_info(symbol, **_k):
        return {"longName": symbol, "volume": 100, "marketCap": 1e9}

    monkeypatch.setattr(
        "stock_checker.market_analyzer.fetch_yfinance_history", _fake_hist
    )
    monkeypatch.setattr(
        "stock_checker.market_analyzer.fetch_yfinance_info", _fake_info
    )
    out = analyzer.get_top_movers(limit=10)
    assert [row["symbol"] for row in out] == ["OK"]
    assert out[0]["change_pct"] == 10.0
    assert out[0]["volume"] == 100.0


def test_get_top_movers_skips_history_timeout(monkeypatch) -> None:
    """Hung Yahoo join timeout must skip the name (not stall the movers strip)."""
    analyzer = MarketAnalyzer()
    monkeypatch.setattr(analyzer, "get_sp500_components", lambda: ["HANG", "OK"])

    class _Series:
        def __init__(self, vals):
            self._vals = vals

        @property
        def iloc(self):
            return self

        def __getitem__(self, idx: int):
            return self._vals[idx]

        def tolist(self):
            return list(self._vals)

    class _Hist:
        empty = False

        def __len__(self) -> int:
            return 2

        def __getitem__(self, key: str):
            return _Series([100.0, 110.0])

    def _fake_hist(symbol, period="1d", **_k):
        if symbol == "HANG":
            raise TimeoutError("yfinance history HANG timed out after 20s")
        return _Hist()

    def _fake_info(symbol, **_k):
        return {"longName": symbol, "volume": 50, "marketCap": 1e9}

    monkeypatch.setattr(
        "stock_checker.market_analyzer.fetch_yfinance_history", _fake_hist
    )
    monkeypatch.setattr(
        "stock_checker.market_analyzer.fetch_yfinance_info", _fake_info
    )
    out = analyzer.get_top_movers(limit=10)
    assert [row["symbol"] for row in out] == ["OK"]


def test_get_period_change_unavailable_not_flat_zero(monkeypatch) -> None:
    """Missing/bool bars → None (never invent flat 0.0% change)."""
    analyzer = MarketAnalyzer()

    class _Empty:
        empty = True

        def __len__(self) -> int:
            return 0

    monkeypatch.setattr(
        "stock_checker.market_analyzer.fetch_yfinance_history",
        lambda *_a, **_k: _Empty(),
    )
    assert analyzer._get_period_change("AAPL", "1d") is None

    class _Series:
        def __init__(self, vals):
            self._vals = vals

        @property
        def iloc(self):
            return self

        def __getitem__(self, idx: int):
            return self._vals[idx]

        def tolist(self):
            return list(self._vals)

    class _BoolHist:
        empty = False

        def __len__(self) -> int:
            return 2

        def __getitem__(self, key: str):
            return _Series([True, False])

    monkeypatch.setattr(
        "stock_checker.market_analyzer.fetch_yfinance_history",
        lambda *_a, **_k: _BoolHist(),
    )
    assert analyzer._get_period_change("AAPL", "1d") is None


def test_get_period_change_dedupes_mixed_tz_same_day(monkeypatch) -> None:
    """xang1234 align_closes: same-day stamps must not invent period % bars."""
    from datetime import datetime, timedelta, timezone

    import pandas as pd

    analyzer = MarketAnalyzer()
    utc = timezone.utc
    ny = timezone(timedelta(hours=-5))
    # Four index rows → three calendar days (100 → 110 → 120 = +20%).
    frame = pd.DataFrame(
        {"Close": [100.0, 105.0, 110.0, 120.0]},
        index=[
            datetime(2024, 1, 1),
            datetime(2024, 1, 2, tzinfo=utc),
            datetime(2024, 1, 2, tzinfo=ny),
            datetime(2024, 1, 3),
        ],
    )
    monkeypatch.setattr(
        "stock_checker.market_analyzer.fetch_yfinance_history",
        lambda *_a, **_k: frame,
    )
    assert analyzer._get_period_change("AAPL", "5d") == 20.0

    # Two stamps, one calendar day → refuse (len after dedupe < 2).
    same_day = pd.DataFrame(
        {"Close": [100.0, 110.0]},
        index=[
            datetime(2024, 1, 2, tzinfo=utc),
            datetime(2024, 1, 2, tzinfo=ny),
        ],
    )
    monkeypatch.setattr(
        "stock_checker.market_analyzer.fetch_yfinance_history",
        lambda *_a, **_k: same_day,
    )
    assert analyzer._get_period_change("AAPL", "1d") is None


def test_get_period_change_refuses_mid_series_gap(monkeypatch) -> None:
    """Mid-series NaN must not invent calm endpoints-only period %."""
    analyzer = MarketAnalyzer()

    class _Series:
        def __init__(self, vals):
            self._vals = vals

        def tolist(self):
            return list(self._vals)

    class _Hist:
        def __init__(self, closes):
            self.empty = False
            self._closes = closes

        def __len__(self) -> int:
            return len(self._closes)

        def __getitem__(self, key: str):
            return _Series(self._closes)

    # Endpoints-only would speak 100→110 = +10% across the hole.
    monkeypatch.setattr(
        "stock_checker.market_analyzer.fetch_yfinance_history",
        lambda *_a, **_k: _Hist([100.0, float("nan"), 110.0]),
    )
    assert analyzer._get_period_change("AAPL", "7d") is None

    monkeypatch.setattr(
        "stock_checker.market_analyzer.fetch_yfinance_history",
        lambda *_a, **_k: _Hist([100.0, 105.0, 110.0]),
    )
    assert analyzer._get_period_change("AAPL", "7d") == 10.0


def test_get_top_movers_skips_mid_series_gap(monkeypatch) -> None:
    """Gappy Close window must not invent a calm mover via endpoints-only."""
    analyzer = MarketAnalyzer()
    monkeypatch.setattr(analyzer, "get_sp500_components", lambda: ["GAP", "OK"])

    class _Series:
        def __init__(self, vals):
            self._vals = vals

        def tolist(self):
            return list(self._vals)

    class _Hist:
        def __init__(self, closes):
            self.empty = False
            self._closes = closes

        def __len__(self) -> int:
            return len(self._closes)

        def __getitem__(self, key: str):
            return _Series(self._closes)

    def _fake_hist(symbol, period="1d", **_k):
        if symbol == "GAP":
            return _Hist([100.0, float("nan"), 130.0])
        return _Hist([100.0, 110.0])

    def _fake_info(symbol, **_k):
        return {"longName": symbol, "volume": 100, "marketCap": 1e9}

    monkeypatch.setattr(
        "stock_checker.market_analyzer.fetch_yfinance_history", _fake_hist
    )
    monkeypatch.setattr(
        "stock_checker.market_analyzer.fetch_yfinance_info", _fake_info
    )
    out = analyzer.get_top_movers(limit=10)
    assert [row["symbol"] for row in out] == ["OK"]


def test_get_period_change_timeout_unavailable(monkeypatch) -> None:
    """History timeout → None (never invent flat 0.0%)."""
    analyzer = MarketAnalyzer()

    def _boom(*_a, **_k):
        raise TimeoutError("yfinance history AAPL timed out after 20s")

    monkeypatch.setattr(
        "stock_checker.market_analyzer.fetch_yfinance_history", _boom
    )
    assert analyzer._get_period_change("AAPL", "1d") is None


def test_bitcoin_recommender_reads_change_1d_alias() -> None:
    """MarketAnalyzer change_1d must score (not silent flat-0 via missing daily_change)."""
    eng = RecommendationEngine()
    aliased = eng.analyze_bitcoin_recommendation({"change_1d": 6.0})
    legacy = eng.analyze_bitcoin_recommendation({"daily_change": 6.0})
    quiet = eng.analyze_bitcoin_recommendation({})
    assert aliased["score"] == legacy["score"]
    assert aliased["score"] is not None and aliased["score"] > 0
    assert quiet["score"] is None
    assert quiet["action"] == "unavailable"


def test_bitcoin_recommender_refuses_bool_change_1d() -> None:
    """True→1.0% must not invent mild BTC momentum via change_1d alias."""
    eng = RecommendationEngine()
    bad = eng.analyze_bitcoin_recommendation({"change_1d": True})
    quiet = eng.analyze_bitcoin_recommendation({})
    assert bad["score"] is None
    assert bad["action"] == "unavailable"
    assert bad["score"] == quiet["score"]


def test_bitcoin_investment_refuses_negative_volatility(monkeypatch) -> None:
    """tradermonty #655/#900: negative vol must not invent Low risk / Low-Vol uptrend."""
    analyzer = MarketAnalyzer()

    def _fake_btc():
        return {
            "symbol": "BTC-USD",
            "name": "Bitcoin",
            "current_price": 100.0,
            "24h_volume": 1.0,
            "market_cap": 1.0,
            "change_1d": 1.0,
            "change_7d": 2.0,
            "change_30d": 12.0,
            "volatility_30d": -3.0,
            "52_week_high": 120.0,
            "52_week_low": 80.0,
            "historical_data": {},
        }

    monkeypatch.setattr(analyzer, "get_bitcoin_data", _fake_btc)
    out = analyzer.analyze_bitcoin_for_investment()
    assert out["risk_level"] == "Unavailable"
    # Without refuse, −3 < 5 would invent Strong Uptrend - Low Volatility.
    assert out["momentum"] == "Moderate Uptrend"
