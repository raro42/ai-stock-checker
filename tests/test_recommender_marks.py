"""tradermonty #655/#795: recommender must not invent scores from bool/gap marks."""

from __future__ import annotations

import math

from stock_checker.recommender import RecommendationEngine
from stock_checker.technical_indicators import _finite_signed


def test_finite_signed_refuses_bool_nan():
    assert _finite_signed(1.5)
    assert _finite_signed(-3.0)
    assert _finite_signed(0)
    assert not _finite_signed(True)
    assert not _finite_signed(False)
    assert not _finite_signed(math.nan)
    assert not _finite_signed(None)
    assert not _finite_signed("1.5")


def test_multi_timeframe_score_ignores_bool_change():
    eng = RecommendationEngine()
    # float(True) == 1.0 would invent mild daily up (+5.25); bool-only → None
    assert eng._calculate_multi_timeframe_score({"daily_change": True}) is None
    assert eng._calculate_multi_timeframe_score({"daily_change": 2.0}) == 10.5
    # Real flat 0% is readable and contributes 0 — not unavailable.
    assert eng._calculate_multi_timeframe_score({"daily_change": 0.0}) == 0.0


def test_technical_score_ignores_bool_rsi_and_marks():
    eng = RecommendationEngine()
    # True→1.0 would look oversold (+12) and True→$1 MA stack invents ±points
    assert eng._calculate_technical_score({"rsi": True}) is None
    assert (
        eng._calculate_technical_score(
            {"current_price": True, "sma_20": True, "sma_50": True}
        )
        is None
    )
    assert (
        eng._calculate_technical_score(
            {"current_price": 110.0, "sma_20": 105.0, "sma_50": 100.0}
        )
        == 5
    )
    assert eng._calculate_technical_score({"rsi": 25.0}) == 12


def test_technical_score_refuses_out_of_band_rsi():
    """tradermonty #655/#917/#950: RSI outside [0,100] must not invent ±points."""
    eng = RecommendationEngine()
    # Negative / >100 used to hit oversold (+12) / overbought (−6).
    assert eng._calculate_technical_score({"rsi": -5.0}) is None
    assert eng._calculate_technical_score({"rsi": 150.0}) is None
    assert eng._calculate_technical_score({"rsi": 0.0}) == 12
    assert eng._calculate_technical_score({"rsi": 100.0}) == -6
    # Band edges beside real SMA still contribute.
    assert (
        eng._calculate_technical_score(
            {"rsi": 25.0, "current_price": 110.0, "sma_20": 105.0, "sma_50": 100.0}
        )
        == 17
    )


def test_bitcoin_recommendation_refuses_out_of_band_rsi():
    eng = RecommendationEngine()
    # RSI-only bag with junk oscillator → unavailable (not invent oversold).
    bad = eng.analyze_bitcoin_recommendation({"rsi": -5.0})
    assert bad["score"] is None
    assert bad["action"] == "unavailable"
    bad_hi = eng.analyze_bitcoin_recommendation({"rsi": 150.0})
    assert bad_hi["score"] is None
    good = eng.analyze_bitcoin_recommendation({"rsi": 25.0})
    assert good["score"] == 4.5
    assert good["action"] == "HOLD"


def test_bitcoin_recommendation_ignores_bool_pct_and_rsi():
    eng = RecommendationEngine()
    # float(True)==1.0 would invent mild +0.5d momentum (+8); bool-only → unavailable
    bad = eng.analyze_bitcoin_recommendation(
        {"daily_change": True, "weekly_change": False, "rsi": True, "volume_ratio": True}
    )
    assert bad["score"] is None
    assert bad["action"] == "unavailable"
    good = eng.analyze_bitcoin_recommendation({"daily_change": 3.0})
    assert good["score"] == 12
    assert good["action"] == "BUY"


def test_empty_recommender_refuses_invented_hold():
    """Empty quote bag must not invent calm HOLD / score=0 (generate_signals parity)."""
    eng = RecommendationEngine()
    stock = eng.analyze_stock_recommendation({})
    assert stock["score"] is None
    assert stock["action"] == "unavailable"
    btc = eng.analyze_bitcoin_recommendation({})
    assert btc["score"] is None
    assert btc["action"] == "unavailable"


def test_volume_sentiment_score_ignores_bool_soft_factors():
    """False→0 volume / True→1d earnings / True sentiment must not invent soft points."""
    eng = RecommendationEngine()
    # False→0.0 would hit volume_ratio < 0.7 (−3); True→1.0 would hit 0≤d≤2 (−4)
    # and clamp sentiment to +1 (+3 news / +2 OpenBB). Bool-only → None.
    assert (
        eng._calculate_volume_sentiment_score(
            {
                "volume_ratio": False,
                "news_sentiment": True,
                "openbb_sentiment": True,
                "days_to_earnings": True,
            }
        )
        is None
    )
    assert eng._calculate_volume_sentiment_score({"volume_ratio": 2.0}) == 5.0
    assert eng._calculate_volume_sentiment_score({"volume_ratio": 0.5}) == -3.0
    assert eng._calculate_volume_sentiment_score({"news_sentiment": 1.0}) == 3.0
    assert eng._calculate_volume_sentiment_score({"openbb_sentiment": -1.0}) == -2.0
    assert eng._calculate_volume_sentiment_score({"days_to_earnings": 1.0}) == -4.0
    assert eng._calculate_volume_sentiment_score({"days_to_earnings": -0.5}) == -2.0


def test_volume_sentiment_score_refuses_negative_volume_ratio():
    """tradermonty #655/#896/#950: negative volume_ratio must not invent thin (−3)."""
    eng = RecommendationEngine()
    assert eng._calculate_volume_sentiment_score({"volume_ratio": -1.0}) is None
    assert eng._calculate_volume_sentiment_score({"volume_ratio": -0.01}) is None
    # Zero is a real quiet print → thin (−3).
    assert eng._calculate_volume_sentiment_score({"volume_ratio": 0.0}) == -3.0
    # Negative sibling must not wipe a readable surge.
    assert (
        eng._calculate_volume_sentiment_score(
            {"volume_ratio": 2.0, "news_sentiment": 0.0}
        )
        == 5.0
    )


def test_volume_sentiment_score_refuses_out_of_band_sentiment():
    """tradermonty #655/#900/#950: |sentiment| > 1 must not clamp-invent ±soft pts."""
    eng = RecommendationEngine()
    # Old clamp max(-1,min(1,x)) invented news +3 / OpenBB +2 from junk.
    assert eng._calculate_volume_sentiment_score({"news_sentiment": 5.0}) is None
    assert eng._calculate_volume_sentiment_score({"news_sentiment": -2.0}) is None
    assert eng._calculate_volume_sentiment_score({"openbb_sentiment": 1.5}) is None
    assert eng._calculate_volume_sentiment_score({"openbb_sentiment": -1.01}) is None
    # Edges stay real; out-of-band sibling must not wipe a readable surge.
    assert eng._calculate_volume_sentiment_score({"news_sentiment": 1.0}) == 3.0
    assert eng._calculate_volume_sentiment_score({"openbb_sentiment": -1.0}) == -2.0
    assert (
        eng._calculate_volume_sentiment_score(
            {"volume_ratio": 2.0, "news_sentiment": 99.0}
        )
        == 5.0
    )
    # Junk days_to_earnings outside the near-window ≠ flat soft invent.
    assert eng._calculate_volume_sentiment_score({"days_to_earnings": 30.0}) is None
    assert eng._calculate_volume_sentiment_score({"days_to_earnings": -5.0}) is None
    assert eng._calculate_volume_sentiment_score({"days_to_earnings": 1.0}) == -4.0


def test_bitcoin_recommendation_refuses_negative_volume_ratio():
    eng = RecommendationEngine()
    bad = eng.analyze_bitcoin_recommendation({"volume_ratio": -2.0})
    assert bad["score"] is None
    assert bad["action"] == "unavailable"
    good = eng.analyze_bitcoin_recommendation({"volume_ratio": 2.0})
    assert good["score"] == 2.25
    assert good["action"] == "HOLD"


def test_bitcoin_recommendation_refuses_negative_volatility():
    """tradermonty #655/#900/#950: negative vol must not invent calm HOLD / +3 premium."""
    eng = RecommendationEngine()
    # Old _finite_signed(-1) → had=True · score 0 → HOLD; −9 used to miss premium.
    bad = eng.analyze_bitcoin_recommendation({"volatility_30d": -1.0})
    assert bad["score"] is None
    assert bad["action"] == "unavailable"
    bad_hot = eng.analyze_bitcoin_recommendation({"volatility_30d": -9.0})
    assert bad_hot["score"] is None
    assert bad_hot["action"] == "unavailable"
    # Zero is a real quiet print (had) with no premium.
    quiet = eng.analyze_bitcoin_recommendation({"volatility_30d": 0.0})
    assert quiet["score"] == 0.0
    assert quiet["action"] == "HOLD"
    hot = eng.analyze_bitcoin_recommendation({"volatility_30d": 9.0})
    assert hot["score"] == 3.0
    assert hot["action"] == "HOLD"


def test_fundamental_score_refuses_nonpositive_pe():
    """tradermonty #950/#655: loss-making / zero PE must not invent cheap (+7)."""
    eng = RecommendationEngine()
    # pe < 20 used to award +7 even for pe ≤ 0 (loss-makers look "cheap").
    assert eng._calculate_fundamental_score({"pe_ratio": -5.0}) is None
    assert eng._calculate_fundamental_score({"pe_ratio": 0.0}) is None
    assert eng._calculate_fundamental_score({"pe_ratio": True}) is None
    assert eng._calculate_fundamental_score({"pe_ratio": False}) is None
    assert eng._calculate_fundamental_score({"pe_ratio": 15.0}) == 7
    assert eng._calculate_fundamental_score({"pe_ratio": 40.0}) == -5
    # Mid band still counts as readable input (had) with 0 contribution.
    assert eng._calculate_fundamental_score({"pe_ratio": 25.0}) == 0.0
    # Positive PE beside other inputs must not be wiped by a junk sibling PE.
    assert (
        eng._calculate_fundamental_score(
            {"pe_ratio": 18.0, "market_cap": 1_000_000_000.0}
        )
        == 12
    )


def test_fundamental_score_refuses_out_of_band_range_pct():
    """tradermonty #936/#950: 52w position outside [0,100] must not invent value."""
    eng = RecommendationEngine()
    # −10 used to award +8 (rp < 25); 150 used to hit overextended (−3).
    assert eng._calculate_fundamental_score({"52_week_position": -10.0}) is None
    assert eng._calculate_fundamental_score({"52_week_position": 150.0}) is None
    assert eng._calculate_fundamental_score({"52_week_position": True}) is None
    assert eng._calculate_fundamental_score({"52_week_position": 10.0}) == 8
    assert eng._calculate_fundamental_score({"52_week_position": 95.0}) == -3
    assert eng._calculate_fundamental_score({"52_week_position": 50.0}) == 0.0
    assert eng._calculate_fundamental_score({"52_week_position": 0.0}) == 8
    assert eng._calculate_fundamental_score({"52_week_position": 100.0}) == -3
