#!/usr/bin/env python3
"""Tests for symbol long-name resolution."""

import json
from pathlib import Path

from openbb_backend.symbol_names import (
    _save_cache,
    crypto_fallback_name,
    display_name,
    resolve_symbol_names,
)


def test_well_known_and_crypto(tmp_path: Path):
    names = resolve_symbol_names(
        ["BMY", "BTC-USD", "WMT"],
        tmp_path,
        live=False,
    )
    assert names["BMY"] == "Bristol-Myers Squibb"
    assert names["BTC-USD"] == "Bitcoin"
    assert names["WMT"] == "Walmart"
    assert display_name("BMY", names) == "Bristol-Myers Squibb"
    assert (tmp_path / "symbol_names.json").exists()


def test_live_fetcher_cached(tmp_path: Path):
    calls = []

    def fetch(sym: str):
        calls.append(sym)
        return "Fetched Co"

    names = resolve_symbol_names(
        ["ZZZ"],
        tmp_path,
        live=True,
        fetcher=fetch,
    )
    assert names["ZZZ"] == "Fetched Co"
    assert calls == ["ZZZ"]
    # Second pass hits cache — no more fetch
    names2 = resolve_symbol_names(["ZZZ"], tmp_path, live=True, fetcher=fetch)
    assert names2["ZZZ"] == "Fetched Co"
    assert calls == ["ZZZ"]


def test_crypto_fallback():
    assert crypto_fallback_name("ETH-USD") == "Ethereum"
    assert crypto_fallback_name("AAPL") is None


def test_fetch_yfinance_name_timeout_falls_back(monkeypatch):
    """Hung Yahoo .info must not invent a name; crypto fallback or None."""
    from openbb_backend import symbol_names as sn

    def _boom(*_a, **_k):
        raise TimeoutError("yfinance info ZZZ timed out after 6s")

    monkeypatch.setattr(
        "stock_checker.yfinance_history.fetch_yfinance_info", _boom
    )
    assert sn._fetch_yfinance_name("ZZZ") is None
    assert sn._fetch_yfinance_name("BTC-USD") == "Bitcoin"


def test_symbol_names_cache_writes_utf8(tmp_path: Path, monkeypatch):
    """tradermonty #737: symbol_names.json write stamps utf-8 (not locale)."""
    seen: dict[str, object] = {}
    real_write = Path.write_text

    def _spy(self: Path, data, encoding=None, errors=None, newline=None):
        if self.name == "symbol_names.json":
            seen["encoding"] = encoding
        return real_write(
            self, data, encoding=encoding, errors=errors, newline=newline
        )

    monkeypatch.setattr(Path, "write_text", _spy)
    path = tmp_path / "symbol_names.json"
    _save_cache(path, {"SAP.DE": "SAP SE"})
    assert seen.get("encoding") == "utf-8"
    raw = path.read_text(encoding="utf-8")
    assert json.loads(raw)["names"]["SAP.DE"] == "SAP SE"
