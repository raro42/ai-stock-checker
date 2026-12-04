#!/usr/bin/env python3

from typing import Dict, Optional, List
from .technical_indicators import (
    TechnicalIndicators,
    _finite_signed,
    _valid_close,
    coerce_correlation,
    coerce_nonneg,
    coerce_range_pct,
    coerce_rsi,
    coerce_score,
    coerce_volume_ratio,
)


def _action_from_score(score: float, *, crypto: bool = False) -> tuple[str, str, list[str]]:
    """Map a real composite score to action/confidence (never invent from empty)."""
    reasons: list[str] = []
    if crypto:
        if score >= 40:
            return "BUY", "HIGH", reasons
        if score >= 20:
            return "BUY", "MEDIUM", reasons
        if score >= 5:
            return "BUY", "LOW", reasons
        if score <= -25:
            return "SELL", "HIGH", reasons
        if score <= -10:
            return "SELL", "MEDIUM", reasons
        reasons.append("⏸️ Waiting for crypto micro-movement")
        return "HOLD", "LOW", reasons

    if score >= 50:
        return "BUY", "HIGH", reasons
    if score >= 25:
        return "BUY", "MEDIUM", reasons
    if score >= 5:
        return "BUY", "LOW", reasons
    if score <= -20:
        return "SELL", "HIGH", reasons
    if score <= -5:
        return "SELL", "MEDIUM", reasons
    reasons.append("Waiting for stronger signal")
    return "HOLD", "LOW", reasons


class RecommendationEngine:
    """Advanced recommendation engine with multi-factor analysis."""

    def __init__(self):
        self.indicators = TechnicalIndicators()

    def analyze_stock_recommendation(self, stock_data: dict) -> Dict:
        """
        Analyze stock and generate buy/sell/hold recommendation using advanced factors.

        Returns dict with action, confidence, reasoning, and score.
        Empty/bool-only quote bags speak ``unavailable`` / ``score=None`` — never
        invent calm HOLD / overall_score=0 (parity with generate_signals).
        """
        symbol = stock_data.get("symbol", "Unknown")
        current_price = stock_data.get("current_price")
        reasons: list[str] = []

        parts: list[float] = []
        for calc in (
            self._calculate_multi_timeframe_score,
            self._calculate_technical_score,
            self._calculate_fundamental_score,
            self._calculate_volume_sentiment_score,
        ):
            try:
                part = calc(stock_data)
            except Exception:
                part = None
            if part is not None:
                parts.append(float(part))

        if not parts:
            return {
                "symbol": symbol,
                "action": "unavailable",
                "confidence": "NONE",
                "score": None,
                "reasons": ["No readable momentum/technical/fundamental inputs"],
                "current_price": current_price,
            }

        score = float(sum(parts))
        action, confidence, reasons = _action_from_score(score)
        return {
            "symbol": symbol,
            "action": action,
            "confidence": confidence,
            "score": score,
            "reasons": reasons,
            "current_price": current_price,
        }

    def _calculate_multi_timeframe_score(self, stock_data: dict) -> Optional[float]:
        """Multi-timeframe momentum, or None when no readable % prints."""
        score = 0.0
        had = False

        # Bool/NaN % prints must not invent mild daily up (float(True)→1.0).
        # Real flat 0% is readable and contributes 0 — empty/missing is None.
        daily_change: Optional[float] = None
        weekly_change: Optional[float] = None
        monthly_change: Optional[float] = None
        dc = stock_data.get("daily_change")
        if _finite_signed(dc):
            daily_change = float(dc)
            had = True
        wc = stock_data.get("weekly_change")
        if _finite_signed(wc):
            weekly_change = float(wc)
            had = True
        mc = stock_data.get("monthly_change")
        if _finite_signed(mc):
            monthly_change = float(mc)
            had = True

        if not had:
            return None

        # Daily momentum (35% weight)
        if daily_change is not None:
            if daily_change > 3:
                score += 15.75  # Strong daily up
            elif daily_change > 1.5:
                score += 10.5   # Moderate daily up
            elif daily_change > 0.5:
                score += 5.25   # Mild daily up
            elif daily_change < -3:
                score += 10.5   # Daily dip (reversal potential)
            elif daily_change < -1.5:
                score += 5.25   # Moderate daily dip

        # Weekly trend confirmation (35% weight)
        if weekly_change is not None:
            if weekly_change > 5:
                score += 15.75
            elif weekly_change > 2:
                score += 10.5
            elif weekly_change < -5:
                score += 7     # Weekly dip potential

        # Monthly context (30% weight)
        if monthly_change is not None:
            if monthly_change > 10:
                score += 13.5  # Bull market context
            elif monthly_change < -10:
                score += 6.75  # Bear market caution

        return score

    def _calculate_technical_score(self, stock_data: dict) -> Optional[float]:
        """Technical indicators scoring, or None when RSI/MACD/SMA all missing."""
        score = 0.0
        had = False

        # RSI — bool/NaN/out-of-band unavailable (True→1.0 / −5 ≠ oversold)
        rsi_v = coerce_rsi(stock_data.get("rsi"))
        if rsi_v is not None:
            had = True
            if rsi_v < 30:
                score += 12  # Oversold
            elif rsi_v > 70:
                score -= 6   # Overbought
            elif rsi_v > 60:
                score += 3   # Bullish
            elif rsi_v < 40:
                score -= 2   # Bearish

        # MACD signal
        macd_signal = stock_data.get("macd_histogram")
        if _finite_signed(macd_signal):
            had = True
            macd_v = float(macd_signal)
            if macd_v > 0.1:
                score += 8   # Bullish divergence
            elif macd_v < -0.1:
                score -= 4   # Bearish divergence

        # Moving average alignment — gap/bool marks unavailable (True→$1 invent)
        current_price = stock_data.get("current_price")
        sma_20 = stock_data.get("sma_20")
        sma_50 = stock_data.get("sma_50")
        if (
            _valid_close(current_price)
            and _valid_close(sma_20)
            and _valid_close(sma_50)
        ):
            had = True
            px, s20, s50 = float(current_price), float(sma_20), float(sma_50)
            if px > s20 > s50:
                score += 5
            elif px < s20 < s50:
                score -= 3

        if not had:
            return None
        return score

    def _calculate_fundamental_score(self, stock_data: dict) -> Optional[float]:
        """Fundamental analysis, or None when no readable valuation inputs."""
        score = 0.0
        had = False

        # 52-week position — out-of-band [0,100] unavailable (−10 ≠ value)
        rp = coerce_range_pct(stock_data.get("52_week_position"))
        if rp is not None:
            had = True
            if rp < 25:
                score += 8  # Potential value
            elif rp > 90:
                score -= 3  # Potentially overextended

        # P/E ratio (if available). tradermonty #950 + #655 + xang1234/
        # portfolio AI: non-positive PE (loss-making / blank→0) must not invent
        # "cheap" value (+7 via pe < 20). Same refuse as market_cap > 0.
        pe_ratio = stock_data.get("pe_ratio")
        if _finite_signed(pe_ratio) and float(pe_ratio) > 0:
            had = True
            pe = float(pe_ratio)
            if pe < 20:
                score += 7
            elif pe > 35:
                score -= 5

        # Market cap consideration (smaller caps = higher risk/reward)
        market_cap = stock_data.get("market_cap")
        if _finite_signed(market_cap) and float(market_cap) > 0:
            had = True
            if float(market_cap) < 5000000000:  # Under $5B
                score += 5  # Small/mid cap premium

        # Analyst recommendations — only when explicitly present (no default N/A invent)
        rating_scores = {
            "Strong Buy": 5,
            "Buy": 3,
            "Hold": 0,
            "Sell": -3,
            "Strong Sell": -5
        }
        if "analyst_rating" in stock_data:
            analyst_rating = stock_data.get("analyst_rating")
            if isinstance(analyst_rating, str) and analyst_rating in rating_scores:
                had = True
                score += rating_scores[analyst_rating]

        if not had:
            return None
        return score

    def _calculate_volume_sentiment_score(self, stock_data: dict) -> Optional[float]:
        """Volume/sentiment soft score, or None when no readable soft factors."""
        score = 0.0
        had = False

        # tradermonty #700/#655/#896/#900/#950 + xang1234/portfolio AI: refuse
        # bool (False→0 invents thin −3) and negative ratios (same thin invent)
        # after RSI/PE/range band refuse; out-of-band sentiment must not clamp
        # to ±1 (invents soft points); junk days_to_earnings outside the
        # near-window must not invent a flat soft score via had=True alone.
        vr = coerce_volume_ratio(stock_data.get("volume_ratio"))
        if vr is not None:
            had = True
            if vr > 1.5:
                score += 5
            elif vr < 0.7:
                score -= 3

        ns = coerce_correlation(stock_data.get("news_sentiment"))
        if ns is not None:
            had = True
            score += ns * 3.0

        os_ = coerce_correlation(stock_data.get("openbb_sentiment"))
        if os_ is not None:
            had = True
            score += os_ * 2.0

        days_to_earn = stock_data.get("days_to_earnings")
        if _finite_signed(days_to_earn):
            d = float(days_to_earn)  # type: ignore[arg-type]
            if 0 <= d <= 2:
                had = True
                score -= 4
            elif -1 <= d < 0:
                had = True
                score -= 2

        if not had:
            return None
        return float(max(-10.0, min(10.0, score)))

    def analyze_bitcoin_recommendation(self, btc_data: dict) -> Dict:
        """
        Analyze Bitcoin with enhanced crypto-specific factors.

        Empty/bool-only bags speak ``unavailable`` / ``score=None`` — never invent
        calm HOLD / score=0 (parity with generate_signals empty refuse).
        """
        current_price = btc_data.get("current_price")
        # Bool/NaN/% gaps unavailable — never invent flat 0 / True→1.0 momentum.
        # MarketAnalyzer speaks change_1d/7d/30d; older callers use daily/weekly/monthly.
        change_1d: Optional[float] = None
        change_7d: Optional[float] = None
        change_30d: Optional[float] = None
        volatility: Optional[float] = None
        volume_ratio: Optional[float] = None
        dc = btc_data.get("daily_change")
        if not _finite_signed(dc):
            dc = btc_data.get("change_1d")
        if _finite_signed(dc):
            change_1d = float(dc)
        wc = btc_data.get("weekly_change")
        if not _finite_signed(wc):
            wc = btc_data.get("change_7d")
        if _finite_signed(wc):
            change_7d = float(wc)
        mc = btc_data.get("monthly_change")
        if not _finite_signed(mc):
            mc = btc_data.get("change_30d")
        if _finite_signed(mc):
            change_30d = float(mc)
        # Negative / bool vol must not invent calm HOLD (had=True · score 0)
        # or a fake high-vol premium (>8 → +3) — parity with volume_ratio ≥0.
        volatility = coerce_nonneg(btc_data.get("volatility_30d"))
        volume_ratio = coerce_volume_ratio(btc_data.get("volume_ratio"))
        rsi_v = coerce_rsi(btc_data.get("rsi"))
        had = (
            change_1d is not None
            or change_7d is not None
            or change_30d is not None
            or volatility is not None
            or volume_ratio is not None
            or rsi_v is not None
        )
        if not had:
            return {
                "symbol": "BTC-USD",
                "action": "unavailable",
                "confidence": "NONE",
                "score": None,
                "reasons": ["No readable momentum/technical inputs"],
                "current_price": current_price,
            }

        score = 0.0

        # SHORT-TERM MOMENTUM (40% weight)
        if change_1d is not None:
            if change_1d > 5:
                score += 16  # Explosive up
            elif change_1d > 2:
                score += 12  # Good momentum
            elif change_1d > 0.5:
                score += 8   # Positive momentum
            elif change_1d < -5:
                score += 14  # Flash crash = buy!
            elif change_1d < -2:
                score += 10  # Medium dip

        # MEDIUM-TERM TREND (30% weight)
        if change_7d is not None:
            if change_7d > 15:
                score += 12
            elif change_7d > 5:
                score += 6
            elif change_7d < -15:
                score += 9  # Oversold

        # LONG-TERM CONTEXT (15% weight)
        if change_30d is not None:
            if change_30d > 20:
                score += 6
            elif change_30d < -20:
                score += 4.5

        # TECHNICAL FACTORS (15% weight) — out-of-band RSI unavailable
        if rsi_v is not None:
            if rsi_v < 30:
                score += 4.5  # Oversold
            elif rsi_v > 70:
                score -= 2.25  # Overbought

        if volume_ratio is not None and volume_ratio > 1.5:
            score += 2.25  # Volume confirmation

        # VOLATILITY PREMIUM
        if volatility is not None and volatility > 8:
            score += 3  # High vol = more opportunity

        action, confidence, reasons = _action_from_score(score, crypto=True)
        return {
            "symbol": "BTC-USD",
            "action": action,
            "confidence": confidence,
            "score": score,
            "reasons": reasons,
            "current_price": current_price,
        }

    def analyze_with_technical_indicators(
        self,
        stock_data: dict,
        price_history: Optional[List[float]] = None,
        volume_history: Optional[List[float]] = None,
        high_history: Optional[List[float]] = None,
        low_history: Optional[List[float]] = None
    ) -> Dict:
        """
        Enhanced analysis using technical indicators.

        Args:
            stock_data: Basic stock data
            price_history: List of closing prices (oldest to newest)
            volume_history: List of volumes
            high_history: List of high prices
            low_history: List of low prices

        Returns:
            Dict with action, confidence, score, and technical signals
        """
        # Get base recommendation
        base_rec = self.analyze_stock_recommendation(stock_data)

        # If we have price history, enhance with technical analysis
        if price_history and len(price_history) >= 20:
            tech_signals = self.indicators.generate_signals(
                prices=price_history,
                volumes=volume_history,
                highs=high_history,
                lows=low_history
            )

            # Attach signals always; blend only when overall_score is real.
            # Empty/flat tape → overall_score None (not 0 HOLD invent).
            base_rec['technical_signals'] = tech_signals
            tech_score = coerce_score(tech_signals.get('overall_score'))
            if tech_score is None:
                return base_rec

            base_score = coerce_score(base_rec.get('score'))
            if base_score is None:
                # Rule bag empty but history indicators spoke — use tech alone.
                combined_score = float(tech_score)
            else:
                combined_score = (base_score * 0.6) + (float(tech_score) * 0.4)

            base_rec['score'] = combined_score
            action, confidence, reasons = _action_from_score(combined_score)
            base_rec['action'] = action
            base_rec['confidence'] = confidence
            base_rec['reasons'] = reasons

        return base_rec
