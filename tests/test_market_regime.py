"""Offline tests for SMA market-regime gate."""

from pathlib import Path

from stock_checker.market_regime import (
    CRYPTO_BENCHMARK,
    CRYPTO_BENCHMARK_IDENTITY,
    CRYPTO_BENCHMARK_KIND,
    CRYPTO_BENCHMARK_NOT,
    REGIME_OFF,
    REGIME_ON,
    REGIME_UNKNOWN,
    STOCK_BENCHMARK,
    STOCK_BENCHMARK_IDENTITY,
    STOCK_BENCHMARK_KIND,
    STOCK_BENCHMARK_NOT,
    classify_close_vs_sma,
    closes_from_binance_klines,
    closes_from_yfinance_hist,
    crypto_benchmark_identity,
    load_regime_snapshot,
    new_entry_allowed,
    regime_analogue_label,
    regime_keep_prior_bit,
    regime_keep_prior_market_mix,
    regime_keep_prior_severity,
    regime_keep_prior_sleeve_count,
    regime_keep_prior_sleeve_counts,
    regime_snapshot_has_content,
    save_regime_snapshot,
    simple_sma,
    snapshot_dict,
    stock_benchmark_identity,
)


def test_simple_sma_needs_full_window():
    assert simple_sma([1, 2, 3], 5) is None
    assert simple_sma([1, 2, 3, 4, 5], 5) == 3.0


def test_classify_risk_on_off():
    # Rising series ending above SMA
    up = [float(i) for i in range(1, 61)]
    assert classify_close_vs_sma(up, 50) == REGIME_ON
    # Flat then dump below SMA
    dump = [100.0] * 49 + [50.0]
    assert classify_close_vs_sma(dump, 50) == REGIME_OFF
    assert classify_close_vs_sma([1.0, 2.0], 50) == REGIME_UNKNOWN


def test_new_entry_allowed_fail_open_and_block():
    ok, _ = new_entry_allowed(
        is_crypto=False,
        stock_regime=REGIME_ON,
        crypto_regime=REGIME_OFF,
        enabled=True,
    )
    assert ok

    blocked, why = new_entry_allowed(
        is_crypto=False,
        stock_regime=REGIME_OFF,
        crypto_regime=REGIME_ON,
        enabled=True,
    )
    assert not blocked
    assert "SPY" in why

    blocked_c, why_c = new_entry_allowed(
        is_crypto=True,
        stock_regime=REGIME_ON,
        crypto_regime=REGIME_OFF,
        enabled=True,
    )
    assert not blocked_c
    assert "BTC" in why_c

    # Fail open on unknown
    ok_u, _ = new_entry_allowed(
        is_crypto=True,
        stock_regime=REGIME_OFF,
        crypto_regime=REGIME_UNKNOWN,
        enabled=True,
    )
    assert ok_u

    # Gate off always allows
    ok_off, _ = new_entry_allowed(
        is_crypto=False,
        stock_regime=REGIME_OFF,
        crypto_regime=REGIME_OFF,
        enabled=False,
    )
    assert ok_off


def test_regime_snapshot_has_content_sleeves():
    """xang1234 #847: risk_on/off or closes count; unknown/gate-off do not."""
    assert regime_snapshot_has_content(
        snapshot_dict(stock_regime=REGIME_ON, crypto_regime=REGIME_UNKNOWN)
    )
    assert regime_snapshot_has_content(
        snapshot_dict(
            stock_regime=REGIME_UNKNOWN,
            crypto_regime=REGIME_UNKNOWN,
            stock_close=100.0,
        )
    )
    assert not regime_snapshot_has_content(
        snapshot_dict(stock_regime=REGIME_UNKNOWN, crypto_regime=REGIME_UNKNOWN)
    )
    assert not regime_snapshot_has_content(
        snapshot_dict(
            stock_regime=REGIME_ON,
            crypto_regime=REGIME_OFF,
            enabled=False,
        )
    )
    assert not regime_snapshot_has_content(None)
    assert not regime_snapshot_has_content(
        snapshot_dict(
            stock_regime=REGIME_UNKNOWN,
            crypto_regime=REGIME_UNKNOWN,
            stock_close=True,  # bool invent
        )
    )


def test_save_regime_empty_live_preserves_contentful(tmp_path: Path):
    """xang1234 #847: all-unknown refresh must not wipe a contentful snap."""
    prior = snapshot_dict(
        stock_regime=REGIME_ON,
        crypto_regime=REGIME_OFF,
        stock_close=500.0,
        crypto_close=90000.0,
        detail="SPY=risk_on; BTC=risk_off",
    )
    assert save_regime_snapshot(tmp_path, prior) is True
    empty = snapshot_dict(
        stock_regime=REGIME_UNKNOWN,
        crypto_regime=REGIME_UNKNOWN,
        detail="SPY fetch failed; BTC fetch failed",
    )
    assert save_regime_snapshot(tmp_path, empty) is False
    kept = load_regime_snapshot(tmp_path)
    assert kept["stock_regime"] == REGIME_ON
    assert kept["crypto_regime"] == REGIME_OFF
    assert kept["stock_close"] == 500.0
    # #849: stamp keep-prior without inventing a fresh updated_at.
    assert isinstance(kept.get("empty_live_kept_at"), str)
    assert kept["empty_live_kept_at"]
    assert kept["updated_at"] == prior["updated_at"]
    # xang1234 #860: dual SPY+BTC preserve names stock/crypto tied.
    assert regime_keep_prior_bit(kept) == (
        "keep prior · ok · 2 · stock/crypto tied"
    )
    assert regime_keep_prior_market_mix(kept) == (
        " · stock/crypto tied",
        "tied",
        50,
    )


def test_regime_keep_prior_bit_severity_and_clear(tmp_path: Path):
    """Thin single-sleeve warn; contentful refresh clears the stamp."""
    assert regime_keep_prior_severity(0) == "cold"
    assert regime_keep_prior_severity(1) == "thin"
    assert regime_keep_prior_severity(2) == "ok"
    assert regime_keep_prior_bit({}) is None
    assert regime_keep_prior_bit({"empty_live_kept_at": "x"}) is None

    prior = snapshot_dict(
        stock_regime=REGIME_ON,
        crypto_regime=REGIME_UNKNOWN,
        stock_close=500.0,
    )
    assert regime_keep_prior_sleeve_count(prior) == 1
    assert regime_keep_prior_sleeve_counts(prior) == (0, 1)
    assert save_regime_snapshot(tmp_path, prior) is True
    empty = snapshot_dict(
        stock_regime=REGIME_UNKNOWN, crypto_regime=REGIME_UNKNOWN
    )
    assert save_regime_snapshot(tmp_path, empty) is False
    kept = load_regime_snapshot(tmp_path)
    # xang1234 #860: sole SPY names stock-only (not a dual-bench day).
    assert regime_keep_prior_bit(kept) == (
        "keep prior · thin · 1 · stock-only"
    )
    assert regime_keep_prior_market_mix(kept) == (
        " · stock-only",
        "stock-only",
        100,
    )

    # Direct bit (no disk): sole BTC cannot look like a SPY day.
    crypto_only = snapshot_dict(
        stock_regime=REGIME_UNKNOWN,
        crypto_regime=REGIME_ON,
        crypto_close=90000.0,
    )
    crypto_only["empty_live_kept_at"] = "2026-12-08T00:00:00Z"
    assert regime_keep_prior_sleeve_counts(crypto_only) == (1, 0)
    assert regime_keep_prior_bit(crypto_only) == (
        "keep prior · thin · 1 · crypto-only"
    )
    assert regime_keep_prior_market_mix(crypto_only) == (
        " · crypto-only",
        "crypto-only",
        100,
    )

    nxt = snapshot_dict(stock_regime=REGIME_OFF, crypto_regime=REGIME_ON)
    assert save_regime_snapshot(tmp_path, nxt) is True
    fresh = load_regime_snapshot(tmp_path)
    assert "empty_live_kept_at" not in fresh
    assert regime_keep_prior_bit(fresh) is None


def test_save_regime_empty_first_stamp_still_writes(tmp_path: Path):
    """Cold start: empty stamp writes (no prior contentful to keep)."""
    empty = snapshot_dict(
        stock_regime=REGIME_UNKNOWN, crypto_regime=REGIME_UNKNOWN
    )
    assert save_regime_snapshot(tmp_path, empty) is True
    assert load_regime_snapshot(tmp_path)["stock_regime"] == REGIME_UNKNOWN


def test_save_regime_gate_off_always_writes(tmp_path: Path):
    """Gate-off config honesty must overwrite a prior contentful snap."""
    prior = snapshot_dict(stock_regime=REGIME_ON, crypto_regime=REGIME_ON)
    assert save_regime_snapshot(tmp_path, prior) is True
    off = snapshot_dict(
        stock_regime=REGIME_UNKNOWN,
        crypto_regime=REGIME_UNKNOWN,
        enabled=False,
        detail="REGIME_GATE=0",
    )
    assert save_regime_snapshot(tmp_path, off) is True
    kept = load_regime_snapshot(tmp_path)
    assert kept.get("enabled") is False
    assert kept["detail"] == "REGIME_GATE=0"


def test_save_regime_contentful_refresh_overwrites(tmp_path: Path):
    """A later contentful refresh still replaces the prior."""
    prior = snapshot_dict(stock_regime=REGIME_ON, crypto_regime=REGIME_ON)
    assert save_regime_snapshot(tmp_path, prior) is True
    nxt = snapshot_dict(stock_regime=REGIME_OFF, crypto_regime=REGIME_ON)
    assert save_regime_snapshot(tmp_path, nxt) is True
    assert load_regime_snapshot(tmp_path)["stock_regime"] == REGIME_OFF


def test_close_extractors():
    hist = {
        "data": {
            "2024-01-02": {"Close": 10.0},
            "2024-01-01": {"Close": 9.0},
        }
    }
    assert closes_from_yfinance_hist(hist) == [9.0, 10.0]
    klines = [{"close": 1}, {"close": "2.5"}, {"close": "x"}]
    out = closes_from_binance_klines(klines)
    assert out[0] == 1.0 and out[1] == 2.5
    assert len(out) == 3
    assert out[2] != out[2]  # invalid close keeps a nan slot


def test_close_extractors_preserve_gap_slots():
    """xang1234 / portfolio AI: do not compress regime/RS series on bad bars."""
    hist = {
        "data": {
            "2024-01-01": {"Close": 9.0},
            "2024-01-02": {"Close": None},
            "2024-01-03": {"Close": 0.0},
            "2024-01-04": {"Close": 11.0},
        }
    }
    closes = closes_from_yfinance_hist(hist)
    assert len(closes) == 4
    assert closes[0] == 9.0 and closes[3] == 11.0
    assert closes[1] != closes[1] and closes[2] != closes[2]
    klines = [{"close": 1.0}, "bad", {"close": -2}, {"close": 3.0}]
    kn = closes_from_binance_klines(klines)
    assert len(kn) == 4
    assert kn[0] == 1.0 and kn[3] == 3.0
    assert kn[1] != kn[1] and kn[2] != kn[2]


def test_closes_from_yfinance_hist_dedupes_mixed_tz_same_day():
    """xang1234 align_closes: mixed-tz stamps for one calendar day → one bar."""
    from datetime import datetime, timezone, timedelta
    from stock_checker.market_regime import calendar_day_key, closes_from_yfinance_hist

    ny = timezone(timedelta(hours=-5))
    utc = timezone.utc
    assert calendar_day_key(datetime(2024, 1, 2, 0, 0, tzinfo=ny)) == "2024-01-02"
    assert calendar_day_key(datetime(2024, 1, 2, 0, 0, tzinfo=utc)) == "2024-01-02"
    assert calendar_day_key("2024-01-02 00:00:00-05:00") == "2024-01-02"

    hist = {
        "data": {
            "2024-01-01": {"Close": 9.0},
            # Same calendar day, different tz suffixes (Yahoo index string keys).
            # Last-wins follows sorted raw-key order ('+' before '-').
            "2024-01-02 00:00:00+00:00": {"Close": 10.0},
            "2024-01-02 00:00:00-05:00": {"Close": 10.5},
            "2024-01-03": {"Close": 11.0},
        }
    }
    closes = closes_from_yfinance_hist(hist)
    assert closes == [9.0, 10.5, 11.0]


def test_closes_from_yfinance_hist_dedupes_duplicate_dates():
    """xang1234 align_closes: duplicate calendar dates keep latest close."""
    from stock_checker.market_regime import closes_from_yfinance_hist

    hist = {
        "data": {
            "2024-01-01": {"Close": 9.0},
            "2024-01-02": {"Close": 10.0},
            "2024-01-02T16:00:00": {"Close": 10.25},  # same day, later stamp wins
            "2024-01-03": {"Close": 11.0},
        }
    }
    assert closes_from_yfinance_hist(hist) == [9.0, 10.25, 11.0]


def test_closes_from_yfinance_frame_dedupes_mixed_tz():
    """xang1234 align_closes: DataFrame Close path (analyzer/fetcher peer)."""
    from datetime import datetime, timedelta, timezone

    import pandas as pd

    from stock_checker.market_regime import (
        closes_from_yfinance_frame,
        volumes_from_yfinance_frame,
    )

    utc = timezone.utc
    ny = timezone(timedelta(hours=-5))
    frame = pd.DataFrame(
        {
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
    assert closes_from_yfinance_frame(frame) == [9.0, 10.5, 11.0]
    assert volumes_from_yfinance_frame(frame) == [100.0, 250.0, 300.0]


def test_ohlcv_bars_from_yfinance_frame_dedupes_mixed_tz():
    """xang1234 align_closes: full-bar last-wins for CLI backtest / fetcher."""
    from datetime import datetime, timedelta, timezone

    import pandas as pd

    from stock_checker.market_regime import (
        is_daily_yahoo_interval,
        ohlcv_bars_from_yfinance_frame,
    )

    utc = timezone.utc
    ny = timezone(timedelta(hours=-5))
    frame = pd.DataFrame(
        {
            "Open": [8.5, 9.5, 10.0, 10.5],
            "High": [9.5, 10.5, 11.0, 11.5],
            "Low": [8.0, 9.0, 9.5, 10.0],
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
    bars = ohlcv_bars_from_yfinance_frame(frame, calendar_day=True)
    assert len(bars) == 3
    assert [b["close"] for b in bars] == [9.0, 10.5, 11.0]
    assert [b["volume"] for b in bars] == [100.0, 250.0, 300.0]
    assert bars[1]["open"] == 10.0  # last same-day stamp, not first
    # Intraday keeps every coerced row (no calendar collapse).
    intra = ohlcv_bars_from_yfinance_frame(frame, calendar_day=False)
    assert len(intra) == 4
    assert is_daily_yahoo_interval("1d")
    assert is_daily_yahoo_interval("1h") is False
    assert is_daily_yahoo_interval(True) is False


def test_collapse_ohlcv_bars_calendar_day_last_wins():
    """xang1234 #847: stale experiment bar caches collapse same-day phantoms."""
    from datetime import datetime, timedelta, timezone

    from stock_checker.market_regime import collapse_ohlcv_bars_calendar_day

    utc = timezone.utc
    ny = timezone(timedelta(hours=-5))
    bars = [
        {
            "date": datetime(2024, 1, 1),
            "open": 8.0,
            "high": 9.0,
            "low": 7.5,
            "close": 8.5,
            "volume": 100.0,
        },
        {
            "date": datetime(2024, 1, 2, tzinfo=utc),
            "open": 9.0,
            "high": 10.0,
            "low": 8.5,
            "close": 9.5,
            "volume": 200.0,
        },
        {
            "date": datetime(2024, 1, 2, tzinfo=ny),
            "open": 10.0,
            "high": 11.0,
            "low": 9.5,
            "close": 10.5,
            "volume": 250.0,
        },
        {
            "date": datetime(2024, 1, 3),
            "open": 10.5,
            "high": 11.5,
            "low": 10.0,
            "close": 11.0,
            "volume": 300.0,
        },
    ]
    cleaned = collapse_ohlcv_bars_calendar_day(bars)
    assert len(cleaned) == 3
    assert [b["close"] for b in cleaned] == [8.5, 10.5, 11.0]
    assert cleaned[1]["volume"] == 250.0
    assert collapse_ohlcv_bars_calendar_day([]) == []
    assert collapse_ohlcv_bars_calendar_day(None) == []


def test_regime_analogue_rejects_weak_or_incomplete():
    # Far enough from the average to name the heuristic sleeve.
    assert regime_analogue_label(REGIME_ON, 110.0, 100.0) == "risk_on · heuristic"
    assert regime_analogue_label(REGIME_OFF, 90.0, 100.0) == "risk_off · heuristic"
    # Hugging the SMA is not a comparable episode.
    assert regime_analogue_label(REGIME_ON, 100.2, 100.0) == "near SMA"
    assert regime_analogue_label(REGIME_OFF, 99.6, 100.0) == "near SMA"
    # Named regime without prices cannot be checked — refuse the claim.
    assert regime_analogue_label(REGIME_ON, None, 100.0) == "no analogue"
    assert regime_analogue_label(REGIME_OFF, 100.0, None) == "no analogue"
    assert regime_analogue_label(REGIME_UNKNOWN, 110.0, 100.0) == REGIME_UNKNOWN
    assert regime_analogue_label("", None, None) == "—"
    # Gate reason strings stay the binary close-vs-SMA rule.
    blocked, why = new_entry_allowed(
        is_crypto=False,
        stock_regime=REGIME_OFF,
        crypto_regime=REGIME_ON,
        enabled=True,
    )
    assert not blocked
    assert why == "SPY risk-off (below SMA)"
    snap = snapshot_dict(stock_regime=REGIME_ON, crypto_regime=REGIME_OFF)
    assert snap["score_kind"] == "heuristic_sma"
    assert snap["calibrated_probability"] is False
    assert snap["stock_benchmark"] == STOCK_BENCHMARK
    assert snap["stock_benchmark_kind"] == STOCK_BENCHMARK_KIND
    assert snap["stock_benchmark_not"] == STOCK_BENCHMARK_NOT
    assert snap["stock_benchmark_identity"] == STOCK_BENCHMARK_IDENTITY
    assert snap["crypto_benchmark"] == CRYPTO_BENCHMARK
    assert snap["crypto_benchmark_kind"] == CRYPTO_BENCHMARK_KIND
    assert snap["crypto_benchmark_not"] == CRYPTO_BENCHMARK_NOT
    assert snap["crypto_benchmark_identity"] == CRYPTO_BENCHMARK_IDENTITY
    assert snap["crypto_benchmark"] != "BTC-USD"


def test_stock_benchmark_identity_etf_proxy_not_index():
    """tradermonty #765: SPY is an ETF proxy, not ^GSPC (display only)."""
    ident = stock_benchmark_identity()
    assert ident["symbol"] == "SPY"
    assert ident["kind"] == "etf_proxy"
    assert ident["not_index"] == "^GSPC"
    assert ident["bit"] == STOCK_BENCHMARK_IDENTITY
    assert "ETF proxy" in ident["bit"]
    assert "^GSPC" in ident["bit"]


def test_crypto_benchmark_identity_binance_pair_not_yahoo():
    """tradermonty #765/#766: BTCUSDT is Binance, not Yahoo BTC-USD."""
    ident = crypto_benchmark_identity()
    assert ident["symbol"] == "BTCUSDT"
    assert ident["kind"] == "binance_pair"
    assert ident["not_yahoo"] == "BTC-USD"
    assert ident["bit"] == CRYPTO_BENCHMARK_IDENTITY
    assert "Binance" in ident["bit"]
    assert "BTC-USD" in ident["bit"]


def test_nan_closes_fail_open_as_unknown():
    assert classify_close_vs_sma([float("nan")] * 60, 50) == REGIME_UNKNOWN
    # Gap in the SMA window is unknown — do not strip NaN and score risk_off
    # (xang1234 / portfolio AI claim honesty after silent shorten)
    series = [100.0] * 49 + [float("nan"), 50.0]
    assert classify_close_vs_sma(series, 50) == REGIME_UNKNOWN
    assert simple_sma(series, 50) is None


def test_zero_or_negative_close_fail_open_as_unknown():
    """tradermonty #655/#754: zero/neg close ≠ a real regime episode."""
    assert classify_close_vs_sma([100.0] * 49 + [0.0], 50) == REGIME_UNKNOWN
    assert classify_close_vs_sma([100.0] * 49 + [-1.0], 50) == REGIME_UNKNOWN
    assert simple_sma([100.0] * 49 + [0.0], 50) is None


def test_regime_bool_meters_refuse_true_to_one():
    """tradermonty #700/#655 + xang1234/portfolio AI: True→1 invent refused."""
    # Bool period must not invent SMA(1) / risk_on from a single True bar.
    assert simple_sma([100.0, 110.0], True) is None  # type: ignore[arg-type]
    assert classify_close_vs_sma([100.0, 110.0], True) == REGIME_UNKNOWN  # type: ignore[arg-type]
    assert simple_sma([100.0] * 50, False) is None  # type: ignore[arg-type]
    # Damaged snap closes/SMA must not invent $1 analogue claims.
    assert regime_analogue_label(REGIME_ON, True, 100.0) == "no analogue"
    assert regime_analogue_label(REGIME_ON, 110.0, True) == "no analogue"
    assert regime_analogue_label(REGIME_ON, True, True) == "no analogue"
    # Bool weak_frac must not force every sleeve to "near SMA".
    assert (
        regime_analogue_label(REGIME_ON, 110.0, 100.0, weak_frac=True)
        == "risk_on · heuristic"
    )
    snap = snapshot_dict(
        stock_regime=REGIME_ON,
        crypto_regime=REGIME_OFF,
        stock_close=True,  # type: ignore[arg-type]
        stock_sma=True,  # type: ignore[arg-type]
        crypto_close=False,  # type: ignore[arg-type]
        crypto_sma=False,  # type: ignore[arg-type]
    )
    assert snap["stock_close"] is None and snap["stock_sma"] is None
    assert snap["crypto_close"] is None and snap["crypto_sma"] is None


def test_save_regime_snapshot_writes_utf8(tmp_path: Path, monkeypatch):
    """tradermonty #737: contentful + empty-live stamp write utf-8 (not locale)."""
    seen: list[object] = []
    real_write = Path.write_text

    def _spy(self: Path, data, encoding=None, errors=None, newline=None):
        if self.name == "market_regime.json":
            seen.append(encoding)
        return real_write(
            self, data, encoding=encoding, errors=errors, newline=newline
        )

    monkeypatch.setattr(Path, "write_text", _spy)
    prior = snapshot_dict(
        stock_regime=REGIME_ON,
        crypto_regime=REGIME_OFF,
        stock_close=500.0,
        crypto_close=90000.0,
    )
    assert save_regime_snapshot(tmp_path, prior) is True
    empty = snapshot_dict(
        stock_regime=REGIME_UNKNOWN,
        crypto_regime=REGIME_UNKNOWN,
        detail="SPY fetch failed; BTC fetch failed",
    )
    assert save_regime_snapshot(tmp_path, empty) is False
    assert seen == ["utf-8", "utf-8"]
    raw = (tmp_path / "market_regime.json").read_text(encoding="utf-8")
    assert "empty_live_kept_at" in raw

