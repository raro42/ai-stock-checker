"""Offline: bounded yfinance history/info timeout (tradermonty #904/#905)."""

from __future__ import annotations

import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from stock_checker.yfinance_history import (
    DEFAULT_YF_EARNINGS_TIMEOUT_SEC,
    DEFAULT_YF_FAST_INFO_TIMEOUT_SEC,
    DEFAULT_YF_HISTORY_TIMEOUT_SEC,
    DEFAULT_YF_INFO_TIMEOUT_SEC,
    coerce_yf_earnings_timeout_sec,
    coerce_yf_fast_info_timeout_sec,
    coerce_yf_history_timeout_sec,
    coerce_yf_info_timeout_sec,
    fetch_yfinance_earnings_attrs,
    fetch_yfinance_fast_info,
    fetch_yfinance_history,
    fetch_yfinance_info,
)
from stock_checker.promoted_strategy import load_daily_closes_yfinance


def test_coerce_yf_history_timeout_sec_refuses_bool_and_gap():
    assert coerce_yf_history_timeout_sec(True) == DEFAULT_YF_HISTORY_TIMEOUT_SEC
    assert coerce_yf_history_timeout_sec(False) == DEFAULT_YF_HISTORY_TIMEOUT_SEC
    assert coerce_yf_history_timeout_sec(None) == DEFAULT_YF_HISTORY_TIMEOUT_SEC
    assert coerce_yf_history_timeout_sec(0) == DEFAULT_YF_HISTORY_TIMEOUT_SEC
    assert coerce_yf_history_timeout_sec(-1) == DEFAULT_YF_HISTORY_TIMEOUT_SEC
    assert coerce_yf_history_timeout_sec(15) == 15


def test_coerce_yf_info_timeout_sec_refuses_bool_and_gap():
    assert coerce_yf_info_timeout_sec(True) == DEFAULT_YF_INFO_TIMEOUT_SEC
    assert coerce_yf_info_timeout_sec(False) == DEFAULT_YF_INFO_TIMEOUT_SEC
    assert coerce_yf_info_timeout_sec(None) == DEFAULT_YF_INFO_TIMEOUT_SEC
    assert coerce_yf_info_timeout_sec(0) == DEFAULT_YF_INFO_TIMEOUT_SEC
    assert coerce_yf_info_timeout_sec(12) == 12


def test_fetch_yfinance_history_timeout_raises():
    """Hung worker after join ceiling → TimeoutError (not quiet empty)."""

    class _HangTicker:
        def history(self, period="1mo", interval="1d"):
            threading.Event().wait(30)
            return SimpleNamespace(empty=False)

    with patch("yfinance.Ticker", return_value=_HangTicker()):
        with pytest.raises(TimeoutError, match="timed out"):
            fetch_yfinance_history("AAPL", timeout_sec=1)


def test_fetch_yfinance_history_success():
    frame = SimpleNamespace(empty=False, Close=[1.0, 2.0])

    class _OkTicker:
        def history(self, period="1mo", interval="1d"):
            return frame

    with patch("yfinance.Ticker", return_value=_OkTicker()):
        out = fetch_yfinance_history("AAPL", timeout_sec=5)
    assert out is frame


def test_fetch_yfinance_info_timeout_raises():
    """Hung .info worker after join ceiling → TimeoutError (not quiet {})."""

    class _HangTicker:
        @property
        def info(self):
            threading.Event().wait(30)
            return {"currentPrice": 1.0}

    with patch("yfinance.Ticker", return_value=_HangTicker()):
        with pytest.raises(TimeoutError, match="info .*timed out"):
            fetch_yfinance_info("AAPL", timeout_sec=1)


def test_fetch_yfinance_info_success_and_nondict():
    class _OkTicker:
        @property
        def info(self):
            return {"currentPrice": 150.0, "longName": "Apple"}

    with patch("yfinance.Ticker", return_value=_OkTicker()):
        out = fetch_yfinance_info("AAPL", timeout_sec=5)
    assert out["currentPrice"] == 150.0

    class _JunkTicker:
        @property
        def info(self):
            return None

    with patch("yfinance.Ticker", return_value=_JunkTicker()):
        assert fetch_yfinance_info("AAPL", timeout_sec=5) == {}


def test_coerce_yf_earnings_and_fast_info_timeout_refuse_bool():
    assert coerce_yf_earnings_timeout_sec(True) == DEFAULT_YF_EARNINGS_TIMEOUT_SEC
    assert coerce_yf_earnings_timeout_sec(False) == DEFAULT_YF_EARNINGS_TIMEOUT_SEC
    assert coerce_yf_earnings_timeout_sec(8) == 8
    assert coerce_yf_fast_info_timeout_sec(True) == DEFAULT_YF_FAST_INFO_TIMEOUT_SEC
    assert coerce_yf_fast_info_timeout_sec(False) == DEFAULT_YF_FAST_INFO_TIMEOUT_SEC
    assert coerce_yf_fast_info_timeout_sec(9) == 9


def test_fetch_yfinance_earnings_attrs_timeout_raises():
    """Hung earnings_dates/calendar join → TimeoutError (not quiet missing)."""

    class _HangTicker:
        @property
        def earnings_dates(self):
            threading.Event().wait(30)
            return None

        @property
        def calendar(self):
            return {}

    with patch("yfinance.Ticker", return_value=_HangTicker()):
        with pytest.raises(TimeoutError, match="earnings .*timed out"):
            fetch_yfinance_earnings_attrs("AAPL", timeout_sec=1)


def test_fetch_yfinance_earnings_attrs_success():
    empty = SimpleNamespace(empty=True)

    class _OkTicker:
        earnings_dates = empty
        calendar = {}

    with patch("yfinance.Ticker", return_value=_OkTicker()):
        out = fetch_yfinance_earnings_attrs("AAPL", timeout_sec=5)
    assert out["earnings_dates"] is empty
    assert out["calendar"] == {}


def test_fetch_yfinance_fast_info_timeout_raises():
    """Hung fast_info join → TimeoutError (not quiet None mark)."""

    class _HangTicker:
        @property
        def fast_info(self):
            threading.Event().wait(30)
            return {"lastPrice": 1.0}

    with patch("yfinance.Ticker", return_value=_HangTicker()):
        with pytest.raises(TimeoutError, match="fast_info .*timed out"):
            fetch_yfinance_fast_info("AAPL", timeout_sec=1)


def test_fetch_yfinance_fast_info_success():
    fi = SimpleNamespace(last_price=123.0)

    class _OkTicker:
        fast_info = fi

    with patch("yfinance.Ticker", return_value=_OkTicker()):
        assert fetch_yfinance_fast_info("AAPL", timeout_sec=5) is fi


def test_get_stock_info_timeout_raises_valueerror():
    from stock_checker.fetcher import StockFetcher

    def _boom(*_a, **_k):
        raise TimeoutError("yfinance info AAPL timed out after 1s")

    f = StockFetcher.__new__(StockFetcher)
    f.finnhub = None
    f.yfinance_fallback = True

    class _Sem:
        @staticmethod
        def get_primary_provider():
            return "yfinance"

        @staticmethod
        def switch_provider(_p: str):
            return None

    f.semaphore = _Sem()
    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_info", _boom
    ):
        with pytest.raises(ValueError, match="timed out|All data sources"):
            f.get_stock_info("AAPL")

def test_load_daily_closes_timeout_fail_open():
    def _boom(*_a, **_k):
        raise TimeoutError("yfinance history AAPL timed out after 1s")

    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_history", _boom
    ):
        assert load_daily_closes_yfinance("AAPL") == []


def test_load_daily_closes_dedupes_duplicate_calendar_days():
    """xang1234 align_closes: promote loader keeps last close per calendar day."""
    from datetime import datetime, timedelta, timezone

    import pandas as pd

    utc = timezone.utc
    ny = timezone(timedelta(hours=-5))
    # Object index (mixed tz) — Yahoo can surface same-day stamps this way.
    frame = pd.DataFrame(
        {
            "Close": [9.0, 10.0, 10.5, 11.0],
        },
        index=[
            datetime(2024, 1, 1),
            datetime(2024, 1, 2, tzinfo=utc),
            datetime(2024, 1, 2, tzinfo=ny),
            datetime(2024, 1, 3),
        ],
    )

    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        return_value=frame,
    ):
        assert load_daily_closes_yfinance("AAPL") == [9.0, 10.5, 11.0]


def test_get_historical_data_timeout_raises_valueerror():
    from stock_checker.fetcher import StockFetcher

    def _boom(*_a, **_k):
        raise TimeoutError("yfinance history AAPL timed out after 1s")

    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_history", _boom
    ):
        with pytest.raises(ValueError, match="timed out|Failed to fetch"):
            StockFetcher().get_historical_data("AAPL", period="5d")


def test_cli_backtest_history_timeout_exits_one(capsys):
    """CLI backtest must not hang forever on Yahoo history (tradermonty #904/#905)."""
    from types import SimpleNamespace

    from stock_checker.cli import cmd_backtest

    def _boom(*_a, **_k):
        raise TimeoutError("yfinance history AAPL timed out after 20s")

    args = SimpleNamespace(
        symbols=["AAPL"],
        period="1y",
        interval="1d",
        strategy="sma",
        capital=10_000.0,
        fee=0.001,
        slippage=0.0,
        position_size=0.1,
        json=False,
    )
    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_history", _boom
    ):
        code = cmd_backtest(args)
    assert code == 1
    err = capsys.readouterr().err
    assert "timed out" in err.lower() or "history failed" in err.lower()


def test_desk_mark_fetch_history_timeout_fail_open():
    """Desk mark path must not hang forever on Yahoo history (#904/#905)."""
    from openbb_backend.desk import _fetch_yfinance_prices

    def _boom(*_a, **_k):
        raise TimeoutError("yfinance history AAPL timed out after 4s")

    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_history", _boom
    ):
        assert _fetch_yfinance_prices(["AAPL"], timeout_s=4.0) == {}


def test_desk_mark_fetch_fast_info_timeout_fail_open():
    """Empty history → hung fast_info must fail-open (not stall desk marks)."""
    from openbb_backend.desk import _fetch_yfinance_prices

    empty = SimpleNamespace(empty=True)

    def _empty_hist(*_a, **_k):
        return empty

    def _boom_fi(*_a, **_k):
        raise TimeoutError("yfinance fast_info AAPL timed out after 4s")

    with (
        patch(
            "stock_checker.yfinance_history.fetch_yfinance_history",
            _empty_hist,
        ),
        patch(
            "stock_checker.yfinance_history.fetch_yfinance_fast_info",
            _boom_fi,
        ),
    ):
        assert _fetch_yfinance_prices(["AAPL"], timeout_s=4.0) == {}


def test_charts_price_history_timeout_fail_open(tmp_path):
    """Charts equity bars must not hang forever on Yahoo history (#904/#905)."""
    from openbb_backend.charts import fetch_price_history

    def _boom(*_a, **_k):
        raise TimeoutError("yfinance history AAPL timed out after 20s")

    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_history", _boom
    ):
        assert fetch_price_history("AAPL", tmp_path, live=True) == []


def test_run_experiment_history_timeout_uses_synthetic(tmp_path, monkeypatch):
    """Overnight bar loader must not hang forever on Yahoo history (#904/#905)."""
    import scripts.run_experiment as re

    monkeypatch.setattr(re, "DATA_DIR", tmp_path)

    def _boom(*_a, **_k):
        raise TimeoutError("yfinance history SPY timed out after 20s")

    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_history", _boom
    ):
        out = re.load_bars(["SPY"])
    assert "SPY" in out
    assert len(out["SPY"]) > 0


def test_experiment_cache_refuses_undecodable_utf8(tmp_path, monkeypatch):
    """tradermonty #737: locale/undecodable experiment_bars → treat as missing."""
    import scripts.run_experiment as re

    monkeypatch.setattr(re, "DATA_DIR", tmp_path)
    (tmp_path / "SPY.json").write_bytes(b'{"symbol":"SPY","bars":[]}\n\xff\xfe')

    def _boom(*_a, **_k):
        raise TimeoutError("yfinance history SPY timed out after 20s")

    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_history", _boom
    ):
        out = re.load_bars(["SPY"])
    # Treated as missing → synthetic (not a locale-garbled quiet score).
    assert "SPY" in out
    assert len(out["SPY"]) > 0


def test_experiment_cache_refuses_wrong_symbol_identity(tmp_path, monkeypatch):
    """tradermonty #1025: SPY.json holding MSFT bars → treat as missing."""
    import json

    import scripts.run_experiment as re

    monkeypatch.setattr(re, "DATA_DIR", tmp_path)
    assert re._normalize_experiment_cache_symbol("brk.b") == "BRK-B"
    assert re._experiment_cache_symbol_matches("BRK.B", "BRK-B") is True
    assert re._experiment_cache_symbol_matches("brk-b", "BRK.B") is True
    assert re._experiment_cache_symbol_matches("", "SPY") is True
    assert re._experiment_cache_symbol_matches(None, "SPY") is True
    assert re._experiment_cache_symbol_matches("MSFT", "SPY") is False
    assert re._experiment_cache_symbol_matches(True, "SPY") is False  # type: ignore[arg-type]

    bar = {
        "date": "2024-01-01T00:00:00",
        "open": 8.0,
        "high": 9.0,
        "low": 7.5,
        "close": 8.5,
        "volume": 100.0,
    }
    # Basename says SPY but envelope names MSFT — refuse quiet wrong history.
    (tmp_path / "SPY.json").write_text(
        json.dumps({"symbol": "MSFT", "bars": [bar]})
    )

    def _boom(*_a, **_k):
        raise TimeoutError("yfinance history SPY timed out after 20s")

    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_history", _boom
    ):
        out = re.load_bars(["SPY"])
    # Treated as missing → synthetic (not the cached MSFT close 8.5).
    assert "SPY" in out
    assert out["SPY"][0]["close"] != 8.5

    # Blank symbol cell still serves (legacy + #1025 blank CSV cell).
    (tmp_path / "SPY.json").write_text(
        json.dumps({"symbol": "  ", "bars": [bar]})
    )
    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_history", _boom
    ):
        out = re.load_bars(["SPY"])
    assert [b["close"] for b in out["SPY"]] == [8.5]

    # Dot/dash share-class alias still hits.
    (tmp_path / "BRK-B.json").write_text(
        json.dumps({"symbol": "BRK.B", "bars": [bar]})
    )
    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_history", _boom
    ):
        out = re.load_bars(["BRK-B"])
    assert [b["close"] for b in out["BRK-B"]] == [8.5]


def test_experiment_cache_refuses_wrong_interval_identity(tmp_path, monkeypatch):
    """tradermonty #1025 peer: SPY.json holding 15m rows → treat as missing."""
    import json

    import scripts.run_experiment as re

    monkeypatch.setattr(re, "DATA_DIR", tmp_path)
    assert re._normalize_experiment_cache_interval("daily") == "1d"
    assert re._normalize_experiment_cache_interval("1H") == "60m"
    assert re._experiment_cache_interval_matches("1d") is True
    assert re._experiment_cache_interval_matches("daily") is True
    assert re._experiment_cache_interval_matches("") is True
    assert re._experiment_cache_interval_matches(None) is True
    assert re._experiment_cache_interval_matches("15m") is False
    assert re._experiment_cache_interval_matches(True) is False  # type: ignore[arg-type]

    bar = {
        "date": "2024-01-01T00:00:00",
        "open": 8.0,
        "high": 9.0,
        "low": 7.5,
        "close": 8.5,
        "volume": 100.0,
    }
    # Basename daily path but payload names 15m — refuse quiet wrong cadence.
    (tmp_path / "SPY.json").write_text(
        json.dumps({"symbol": "SPY", "interval": "15m", "bars": [bar]})
    )

    def _boom(*_a, **_k):
        raise TimeoutError("yfinance history SPY timed out after 20s")

    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_history", _boom
    ):
        out = re.load_bars(["SPY"])
    # Treated as missing → synthetic (not the cached 15m close 8.5).
    assert "SPY" in out
    assert out["SPY"][0]["close"] != 8.5

    # Blank interval cell still serves (legacy omit / blank).
    (tmp_path / "SPY.json").write_text(
        json.dumps({"symbol": "SPY", "interval": "  ", "bars": [bar]})
    )
    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_history", _boom
    ):
        out = re.load_bars(["SPY"])
    assert [b["close"] for b in out["SPY"]] == [8.5]

    # Daily alias still hits.
    (tmp_path / "SPY.json").write_text(
        json.dumps({"symbol": "SPY", "interval": "daily", "bars": [bar]})
    )
    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_history", _boom
    ):
        out = re.load_bars(["SPY"])
    assert [b["close"] for b in out["SPY"]] == [8.5]


def test_experiment_contentful_write_stamps_identity(tmp_path, monkeypatch):
    """Contentful Yahoo refresh stamps symbol+interval (Charts write peer).

    Bare-list writes used to drop identity after a successful refresh so a
    renamed file could quiet-score again; always-envelope closes that hole.
    """
    import json
    from datetime import datetime

    import pandas as pd

    import scripts.run_experiment as re

    monkeypatch.setattr(re, "DATA_DIR", tmp_path)
    frame = pd.DataFrame(
        {
            "Open": [8.0],
            "High": [9.0],
            "Low": [7.5],
            "Close": [8.5],
            "Volume": [100.0],
        },
        index=[datetime(2024, 1, 1)],
    )

    seen: dict = {}
    real_write = Path.write_text

    def _spy(self: Path, data, encoding=None, errors=None, newline=None):
        if self.name == "SPY.json":
            seen["encoding"] = encoding
        return real_write(
            self, data, encoding=encoding, errors=errors, newline=newline
        )

    monkeypatch.setattr(Path, "write_text", _spy)

    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        return_value=frame,
    ):
        out = re.load_bars(["SPY"])
    assert [b["close"] for b in out["SPY"]] == [8.5]
    # tradermonty #737 / Charts peer: contentful write must stamp utf-8.
    assert seen.get("encoding") == "utf-8"
    on_disk = json.loads((tmp_path / "SPY.json").read_text(encoding="utf-8"))
    assert isinstance(on_disk, dict)
    assert on_disk.get("symbol") == "SPY"
    assert on_disk.get("interval") == "1d"
    assert "empty_live_kept_at" not in on_disk
    assert [row["close"] for row in on_disk["bars"]] == [8.5]
    # Not age-GC protected (contentful ≠ empty-live preserve).
    assert re.experiment_bar_cache_protected(tmp_path / "SPY.json") is False

    # Rename stamped SPY → MSFT.json: refuse quiet wrong-symbol (not basename).
    (tmp_path / "MSFT.json").write_text(
        json.dumps(on_disk), encoding="utf-8"
    )

    def _boom(*_a, **_k):
        raise TimeoutError("yfinance history MSFT timed out after 20s")

    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_history", _boom
    ):
        renamed = re.load_bars(["MSFT"])
    assert "MSFT" in renamed
    assert renamed["MSFT"][0]["close"] != 8.5


def test_run_experiment_load_bars_cache_collapses_same_day(
    tmp_path, monkeypatch
):
    """Stale experiment *.json with same-day dupes collapse before val_score."""
    import json
    from datetime import datetime

    import scripts.run_experiment as re

    monkeypatch.setattr(re, "DATA_DIR", tmp_path)
    cache = tmp_path / "SPY.json"
    cache.write_text(
        json.dumps(
            [
                {
                    "date": "2024-01-01T00:00:00",
                    "open": 8.0,
                    "high": 9.0,
                    "low": 7.5,
                    "close": 8.5,
                    "volume": 100.0,
                },
                {
                    "date": "2024-01-02T00:00:00+00:00",
                    "open": 9.0,
                    "high": 10.0,
                    "low": 8.5,
                    "close": 9.5,
                    "volume": 200.0,
                },
                {
                    "date": "2024-01-02T00:00:00-05:00",
                    "open": 10.0,
                    "high": 11.0,
                    "low": 9.5,
                    "close": 10.5,
                    "volume": 250.0,
                },
                {
                    "date": "2024-01-03T00:00:00",
                    "open": 10.5,
                    "high": 11.5,
                    "low": 10.0,
                    "close": 11.0,
                    "volume": 300.0,
                },
            ]
        )
    )
    out = re.load_bars(["SPY"])
    assert [b["close"] for b in out["SPY"]] == [8.5, 10.5, 11.0]
    # Honest rewrite so next overnight tick cannot re-inflate phantoms.
    # Contentful collapse stamps identity (Charts write peer) — not a bare list.
    rewritten = json.loads(cache.read_text())
    assert isinstance(rewritten, dict)
    assert rewritten.get("symbol") == "SPY"
    assert rewritten.get("interval") == "1d"
    assert "empty_live_kept_at" not in rewritten
    assert len(rewritten["bars"]) == 3
    assert rewritten["bars"][1]["close"] == 10.5


def test_run_experiment_load_bars_yahoo_dedupes_calendar_day(
    tmp_path, monkeypatch
):
    """Live Yahoo fetch uses ohlcv last-wins (not raw iterrows)."""
    import json
    from datetime import datetime, timedelta, timezone

    import pandas as pd

    import scripts.run_experiment as re

    monkeypatch.setattr(re, "DATA_DIR", tmp_path)
    utc = timezone.utc
    ny = timezone(timedelta(hours=-5))
    frame = pd.DataFrame(
        {
            "Open": [8.0, 9.0, 10.0, 10.5],
            "High": [9.0, 10.0, 11.0, 11.5],
            "Low": [7.5, 8.5, 9.5, 10.0],
            "Close": [8.5, 9.5, 10.5, 11.0],
            "Volume": [100.0, 200.0, 250.0, 300.0],
        },
        index=[
            datetime(2024, 1, 1),
            datetime(2024, 1, 2, tzinfo=utc),
            datetime(2024, 1, 2, tzinfo=ny),
            datetime(2024, 1, 3),
        ],
    )

    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        return_value=frame,
    ):
        out = re.load_bars(["QQQ"])
    assert [b["close"] for b in out["QQQ"]] == [8.5, 10.5, 11.0]
    cached = json.loads((tmp_path / "QQQ.json").read_text())
    # Contentful Yahoo write stamps symbol+interval (not a bare list).
    assert isinstance(cached, dict)
    assert cached.get("symbol") == "QQQ"
    assert cached.get("interval") == "1d"
    assert "empty_live_kept_at" not in cached
    assert len(cached["bars"]) == 3


def test_coerce_experiment_bar_cache_max_age_sec_refuses_bool():
    import scripts.run_experiment as re

    assert (
        re.coerce_experiment_bar_cache_max_age_sec(True)
        == re.DEFAULT_EXPERIMENT_BAR_CACHE_MAX_AGE_SEC
    )
    assert (
        re.coerce_experiment_bar_cache_max_age_sec(False)
        == re.DEFAULT_EXPERIMENT_BAR_CACHE_MAX_AGE_SEC
    )
    assert (
        re.coerce_experiment_bar_cache_max_age_sec(None)
        == re.DEFAULT_EXPERIMENT_BAR_CACHE_MAX_AGE_SEC
    )
    assert re.coerce_experiment_bar_cache_max_age_sec(0) == (
        re.DEFAULT_EXPERIMENT_BAR_CACHE_MAX_AGE_SEC
    )
    assert re.coerce_experiment_bar_cache_max_age_sec(3600) == 3600


def test_experiment_keep_prior_bit_refuses_bool_and_cold():
    """Empty-live magnitude: 0/bool silent, one name thin, two ok."""
    import scripts.run_experiment as re

    assert re.experiment_keep_prior_bit(0) is None
    assert re.experiment_keep_prior_bit(True) is None
    assert re.experiment_keep_prior_bit(False) is None
    assert re.experiment_keep_prior_severity(1) == "thin"
    assert re.experiment_keep_prior_bit(1) == "keep prior · thin · 1"
    assert re.experiment_keep_prior_bit(2) == "keep prior · ok · 2"


def test_cleanup_old_experiment_bars_protects_empty_live(tmp_path):
    """xang1234 #867: age-prune experiment_bars; keep empty-live stamps."""
    import json
    import os
    import time

    import scripts.run_experiment as re

    def _age(path, days: int) -> None:
        ts = time.time() - days * 86400
        os.utime(path, (ts, ts))

    bare = [
        {
            "date": "2024-01-01T00:00:00",
            "open": 1.0,
            "high": 2.0,
            "low": 0.5,
            "close": 1.5,
            "volume": 10.0,
        }
    ]
    stale = tmp_path / "OLD.json"
    stale.write_text(json.dumps(bare))
    _age(stale, 40)
    kept = tmp_path / "KEEP.json"
    kept.write_text(
        json.dumps(
            {"bars": bare, "empty_live_kept_at": "2026-12-01T00:00:00Z"}
        )
    )
    _age(kept, 40)
    fresh = tmp_path / "NEW.json"
    fresh.write_text(json.dumps(bare))

    dry = re.cleanup_old_experiment_bars(tmp_path, keep_days=14, dry_run=True)
    assert dry == {"removed": 1, "protected": 1, "candidates": 2}
    assert stale.exists() and kept.exists() and fresh.exists()

    applied = re.cleanup_old_experiment_bars(
        tmp_path, keep_days=14, dry_run=False
    )
    assert applied == {"removed": 1, "protected": 1, "candidates": 2}
    assert not stale.exists()
    assert kept.exists()
    assert fresh.exists()

    assert (
        re.coerce_experiment_bars_keep_days(True)
        == re.DEFAULT_EXPERIMENT_BARS_KEEP_DAYS
    )
    assert re.experiment_bars_prune_bit(0, 0) is None
    assert re.experiment_bars_prune_bit(True, False) is None
    # Both sleeves → protect mid + removed hot + lean clash + Δ (1/3=33.3% · 2/3=66.7%).
    assert (
        re.experiment_bars_prune_bit(2, 1, 3)
        == "experiment bars prune · 2 removed · 1 protected · protect · 33.3%"
        " · removed hot · 66.7%"
        " · protect vs removed clash · protect ok · removed hot"
        " · Δ wide · -33.4pp · lean vs Δ align · wide"
        " · Δ lead · removed · Δ lead size · 2×"
        " · Δ lead size sides · removed 66.7% · protect 33.3%"
    )
    # Hot protect + hot removed (1/2=50% each) → lean clash + Δ thin 0pp.
    assert (
        re.experiment_bars_prune_bit(1, 1, 2)
        == "experiment bars prune · 1 removed · 1 protected · protect hot · 50%"
        " · removed hot · 50%"
        " · protect vs removed clash · protect hot · removed hot"
        " · Δ thin · 0pp · lean vs Δ align · thin"
    )
    # Quiet protect / hot removed (1/5=20% · 4/5=80%) → healthy align.
    assert (
        re.experiment_bars_prune_bit(4, 1, 5)
        == "experiment bars prune · 4 removed · 1 protected · protect quiet · 20%"
        " · removed hot · 80%"
        " · protect vs removed align · quiet|hot"
        " · Δ wide · -60pp · lean vs Δ align · wide"
        " · Δ lead · removed · Δ lead size · 4× · "
        "Δ lead size sides · removed 80% · protect 20%"
    )
    # Hot protect / quiet removed (4/5=80% · 1/5=20%) → adverse align + Δ wide warn path.
    assert (
        re.experiment_bars_prune_bit(1, 4, 5)
        == "experiment bars prune · 1 removed · 4 protected · protect hot · 80%"
        " · removed quiet · 20%"
        " · protect vs removed align · hot|quiet"
        " · Δ wide · +60pp · lean vs Δ align · wide"
        " · Δ lead · protect · Δ lead size · 4× · "
        "Δ lead size sides · protect 80% · removed 20%"
    )
    # Sole-side → no share (100% implied).
    assert re.experiment_bars_prune_protect_share(2, 0, 2) == (
        "",
        False,
        None,
        "",
    )
    assert re.experiment_bars_prune_protect_share(0, 2, 2) == (
        "",
        False,
        None,
        "",
    )
    assert re.experiment_bars_prune_protect_share(True, True, 2) == (
        "",
        False,
        None,
        "",
    )
    assert re.experiment_bars_prune_removed_share(2, 0, 2) == (
        "",
        False,
        None,
        "",
    )
    assert re.experiment_bars_prune_removed_share(0, 2, 2) == (
        "",
        False,
        None,
        "",
    )
    assert re.experiment_bars_prune_protect_vs_removed_lean("quiet", "hot") == (
        "protect vs removed align · quiet|hot",
        False,
    )
    assert re.EXPERIMENT_BARS_PRUNE_PROTECT_VS_REMOVED_DELTA_WIDE_PP == 20.0
    assert re.EXPERIMENT_BARS_PRUNE_PROTECT_VS_REMOVED_DELTA_THIN_PP == 10.0
    pp, sev, lvd, warn = re.experiment_bars_prune_protect_vs_removed_delta(
        80,
        20,
        lean_bit="protect vs removed align · hot|quiet",
    )
    assert (pp, sev, lvd, warn) == (60, "wide", "align · wide", True)
    pp, sev, lvd, warn = re.experiment_bars_prune_protect_vs_removed_delta(
        20,
        80,
        lean_bit="protect vs removed align · quiet|hot",
    )
    assert (pp, sev, lvd, warn) == (-60, "wide", "align · wide", False)
    lean_hq = "protect vs removed align · hot|quiet"
    assert re.experiment_bars_prune_protect_vs_removed_delta(
        True, 20, lean_bit=lean_hq
    ) == (None, "", "", False)
    assert re.experiment_bars_prune_protect_vs_removed_delta(
        80, False, lean_bit=lean_hq
    ) == (None, "", "", False)
    # Bool lean refuse — str(True) must not unlock Δ without a real lean.
    assert re.experiment_bars_prune_protect_vs_removed_delta(
        80, 20, lean_bit=True  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert re.experiment_bars_prune_protect_vs_removed_delta(
        80, 20, lean_bit=False  # type: ignore[arg-type]
    ) == (None, "", "", False)
    assert (
        re.experiment_bars_prune_protect_vs_removed_delta_lead(
            60, "wide", lean_vs_delta="align · wide"
        )
        == "protect"
    )
    assert (
        re.experiment_bars_prune_protect_vs_removed_delta_lead(
            -60, "wide", lean_vs_delta="align · wide"
        )
        == "removed"
    )
    assert (
        re.experiment_bars_prune_protect_vs_removed_delta_lead(
            0, "thin", lean_vs_delta="align · thin"
        )
        == ""
    )
    assert re.experiment_bars_prune_protect_vs_removed_delta_lead(60, "wide") == ""
    assert (
        re.experiment_bars_prune_protect_vs_removed_delta_lead(
            True, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert re.experiment_bars_prune_protect_vs_removed_delta_lead_size(
        80, 20, delta_lead="protect"
    ) == (4.0, 80.0, 20.0)
    assert re.experiment_bars_prune_protect_vs_removed_delta_lead_size(
        20, 80, delta_lead="removed"
    ) == (4.0, 80.0, 20.0)
    assert re.experiment_bars_prune_protect_vs_removed_delta_lead_size(
        100, 0, delta_lead="protect"
    ) == (None, None, None)
    assert re.experiment_bars_prune_protect_vs_removed_delta_lead_size(
        80, 20, delta_lead=""
    ) == (None, None, None)
    # Absolute-only path (no candidates) still speaks counts; share uses rem+prot.
    # 33.3−66.7 → −33.4pp wide; clash lean stays calm on wide (adverse is hot|quiet only).
    # Δ lead size · 2× (66.7÷33.3); named sides louder first.
    assert (
        re.experiment_bars_prune_bit(2, 1)
        == "experiment bars prune · 2 removed · 1 protected · protect · 33.3%"
        " · removed hot · 66.7%"
        " · protect vs removed clash · protect ok · removed hot"
        " · Δ wide · -33.4pp · lean vs Δ align · wide"
        " · Δ lead · removed · Δ lead size · 2×"
        " · Δ lead size sides · removed 66.7% · protect 33.3%"
    )
    tiny = re.experiment_bars_prune_protect_share(4999, 1, 5000)
    assert tiny[0] == "protect quiet · 0.02%"
    assert tiny[2] == 0.02


def test_maybe_cleanup_old_experiment_bars_throttles(tmp_path):
    """load_bars prune hook skips re-prune inside the interval window."""
    import json
    import os
    import time

    import scripts.run_experiment as re

    stale = tmp_path / "OLD.json"
    stale.write_text(json.dumps([{"date": "2024-01-01T00:00:00", "close": 1.0}]))
    old = time.time() - 40 * 86400
    os.utime(stale, (old, old))

    first = re.maybe_cleanup_old_experiment_bars(
        tmp_path, keep_days=14, interval_sec=3600
    )
    assert first is not None
    assert first["removed"] == 1
    assert not stale.exists()
    assert (tmp_path / re.EXPERIMENT_BARS_PRUNE_STAMP).is_file()

    (tmp_path / "OLD2.json").write_text(json.dumps([{"close": 2.0}]))
    os.utime(tmp_path / "OLD2.json", (old, old))
    second = re.maybe_cleanup_old_experiment_bars(
        tmp_path, keep_days=14, interval_sec=3600
    )
    assert second is None
    assert (tmp_path / "OLD2.json").exists()


def test_run_experiment_empty_live_stamps_envelope_for_age_gc(
    tmp_path, monkeypatch
):
    """Empty Yahoo preserve writes empty_live_kept_at so #867 GC protects."""
    import json
    import os
    import time

    import pandas as pd

    import scripts.run_experiment as re

    monkeypatch.setattr(re, "DATA_DIR", tmp_path)
    # Already-pruned this session so load_bars does not race the stamp write.
    (tmp_path / re.EXPERIMENT_BARS_PRUNE_STAMP).write_text(
        json.dumps({"ts": time.time(), "removed": 0, "protected": 0, "candidates": 0})
    )
    cache = tmp_path / "SPY.json"
    cache.write_text(
        json.dumps(
            [
                {
                    "date": "2024-01-01T00:00:00",
                    "open": 8.0,
                    "high": 9.0,
                    "low": 7.5,
                    "close": 8.5,
                    "volume": 100.0,
                }
            ]
        )
    )
    old = time.time() - (8 * 24 * 3600)
    os.utime(cache, (old, old))

    def _empty_hist(symbol, period="2y", interval="1d"):
        return pd.DataFrame(
            {"Close": [float("nan")]},
            index=pd.to_datetime(["2024-06-01"]),
        )

    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        _empty_hist,
    ):
        out = re.load_bars(["SPY"], max_age_sec=7 * 24 * 3600)
    assert [b["close"] for b in out["SPY"]] == [8.5]
    on_disk = json.loads(cache.read_text())
    assert isinstance(on_disk, dict)
    assert on_disk.get("empty_live_kept_at")
    assert on_disk.get("symbol") == "SPY"
    assert on_disk.get("interval") == "1d"
    assert [row["close"] for row in on_disk["bars"]] == [8.5]
    assert re.experiment_bar_cache_protected(cache)


def test_run_experiment_empty_live_speaks_keep_prior(
    tmp_path, monkeypatch, capsys
):
    """Stale cache + empty Yahoo must say keep prior (not a fresh publish)."""
    import json
    import os
    import time

    import pandas as pd

    import scripts.run_experiment as re

    monkeypatch.setattr(re, "DATA_DIR", tmp_path)
    cache = tmp_path / "SPY.json"
    cache.write_text(
        json.dumps(
            [
                {
                    "date": "2024-01-01T00:00:00",
                    "open": 8.0,
                    "high": 9.0,
                    "low": 7.5,
                    "close": 8.5,
                    "volume": 100.0,
                }
            ]
        )
    )
    old = time.time() - (8 * 24 * 3600)
    os.utime(cache, (old, old))

    def _empty_hist(symbol, period="2y", interval="1d"):
        return pd.DataFrame(
            {"Close": [float("nan")]},
            index=pd.to_datetime(["2024-06-01"]),
        )

    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        _empty_hist,
    ):
        out = re.load_bars(["SPY"], max_age_sec=7 * 24 * 3600)
    assert [b["close"] for b in out["SPY"]] == [8.5]
    spoken = capsys.readouterr().out
    assert "experiment bars empty live · keep prior · thin · 1" in spoken


def test_run_experiment_timeout_on_stale_cache_speaks_keep_prior(
    tmp_path, monkeypatch, capsys
):
    """Timeout on a stale cache keeps bars and does not claim a synthetic wipe."""
    import json
    import os
    import time

    import scripts.run_experiment as re

    monkeypatch.setattr(re, "DATA_DIR", tmp_path)
    cache = tmp_path / "QQQ.json"
    cache.write_text(
        json.dumps(
            [
                {
                    "date": "2024-01-01T00:00:00",
                    "open": 1.0,
                    "high": 2.0,
                    "low": 0.5,
                    "close": 1.5,
                    "volume": 10.0,
                }
            ]
        )
    )
    old = time.time() - (8 * 24 * 3600)
    os.utime(cache, (old, old))

    def _boom(*_a, **_k):
        raise TimeoutError("yfinance history QQQ timed out after 20s")

    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        _boom,
    ):
        out = re.load_bars(["QQQ"], max_age_sec=7 * 24 * 3600)
    assert [b["close"] for b in out["QQQ"]] == [1.5]
    spoken = capsys.readouterr().out
    assert "yfinance_fallback:" in spoken
    assert "experiment bars empty live · keep prior · thin · 1" in spoken


def test_run_experiment_empty_live_preserves_stale_cleaned_cache(
    tmp_path, monkeypatch
):
    """xang1234 #847: empty Yahoo on stale refresh must keep collapsed bars."""
    import json
    import os
    import time

    import pandas as pd

    import scripts.run_experiment as re

    monkeypatch.setattr(re, "DATA_DIR", tmp_path)
    cache = tmp_path / "SPY.json"
    cache.write_text(
        json.dumps(
            [
                {
                    "date": "2024-01-01T00:00:00",
                    "open": 8.0,
                    "high": 9.0,
                    "low": 7.5,
                    "close": 8.5,
                    "volume": 100.0,
                },
                {
                    "date": "2024-01-02T00:00:00",
                    "open": 9.0,
                    "high": 10.0,
                    "low": 8.5,
                    "close": 9.5,
                    "volume": 200.0,
                },
                {
                    "date": "2024-01-02T05:00:00",
                    "open": 10.0,
                    "high": 11.0,
                    "low": 9.5,
                    "close": 10.5,
                    "volume": 250.0,
                },
            ]
        )
    )
    # Force stale so refresh path runs (Charts expired fetched_at peer).
    old = time.time() - (8 * 24 * 3600)
    os.utime(cache, (old, old))

    def _empty_hist(symbol, period="2y", interval="1d"):
        return pd.DataFrame(
            {"Close": [float("nan")]},
            index=pd.to_datetime(["2024-06-01"]),
        )

    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        _empty_hist,
    ):
        out = re.load_bars(["SPY"], max_age_sec=7 * 24 * 3600)
    # Collapsed last-wins kept — not synthetic invent / blank wipe.
    assert [b["close"] for b in out["SPY"]] == [8.5, 10.5]
    on_disk = json.loads(cache.read_text())
    # Empty-live preserve stamps an envelope for #867 age-GC protect.
    assert isinstance(on_disk, dict)
    assert on_disk.get("empty_live_kept_at")
    assert [row["close"] for row in on_disk["bars"]] == [8.5, 10.5]


def test_run_experiment_fresh_cache_skips_yahoo_refresh(
    tmp_path, monkeypatch
):
    """Fresh collapsed cache must not spend Yahoo (TTL not due)."""
    import json

    import scripts.run_experiment as re

    monkeypatch.setattr(re, "DATA_DIR", tmp_path)
    cache = tmp_path / "QQQ.json"
    cache.write_text(
        json.dumps(
            [
                {
                    "date": "2024-01-01T00:00:00",
                    "open": 1.0,
                    "high": 2.0,
                    "low": 0.5,
                    "close": 1.5,
                    "volume": 10.0,
                }
            ]
        )
    )

    def _boom(*_a, **_k):
        raise AssertionError("fresh cache must not call Yahoo")

    with patch(
        "stock_checker.yfinance_history.fetch_yfinance_history",
        _boom,
    ):
        out = re.load_bars(["QQQ"], max_age_sec=7 * 24 * 3600)
    assert [b["close"] for b in out["QQQ"]] == [1.5]
