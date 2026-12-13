"""
Soft market-regime gate for new paper entries.

Inspired by external screener “market regime filtering”: only block *new* buys
when the reference trend is below its SMA. Existing holds are untouched.
Does not change autoresearch / promote rules.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional, Sequence, Tuple

from stock_checker.technical_indicators import coerce_nonneg_int

# Daily SMA lookbacks — stocks slower, crypto faster (24/7).
# SPY is an S&P 500 *ETF proxy*, not the official ^GSPC index
# (tradermonty #765 instrument identity — prices/volume are SPY's own).
STOCK_BENCHMARK = "SPY"
STOCK_BENCHMARK_KIND = "etf_proxy"
STOCK_BENCHMARK_NOT = "^GSPC"
STOCK_BENCHMARK_IDENTITY = "SPY · ETF proxy · not ^GSPC"
STOCK_SMA_PERIOD = 200
# BTCUSDT is a Binance spot pair for regime/RS SMA — not Yahoo BTC-USD
# (paper live symbols) and not a CMC aggregate index (tradermonty #765/#766).
CRYPTO_BENCHMARK = "BTCUSDT"
CRYPTO_BENCHMARK_KIND = "binance_pair"
CRYPTO_BENCHMARK_NOT = "BTC-USD"
CRYPTO_BENCHMARK_IDENTITY = "BTCUSDT · Binance pair · not BTC-USD"
CRYPTO_SMA_PERIOD = 50

REGIME_ON = "risk_on"
REGIME_OFF = "risk_off"
REGIME_UNKNOWN = "unknown"
# Close within this fraction of its SMA is not a comparable regime episode.
# Display only — the entry gate still uses the binary close-vs-SMA label.
REGIME_WEAK_ANALOGUE_FRAC = 0.005


def regime_gate_enabled() -> bool:
    """REGIME_GATE=0 disables the soft entry filter (default on).

    Junk env keeps default on (xang1234 refuse-shadow / Ops ``_as_bool``).
    """
    from stock_checker.env_bool import env_bool

    return env_bool("REGIME_GATE", True)


def _finite(x: float) -> bool:
    return x == x and x not in (float("inf"), float("-inf"))


def _valid_sma_close(price: object) -> bool:
    """tradermonty #655/#754 + portfolio AI claim honesty: SMA bars must be
    real finite positive closes. Gap/zero/NaN is not a shorter window."""
    if isinstance(price, bool):
        return False
    try:
        value = float(price)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False
    return _finite(value) and value > 0.0


def simple_sma(closes: Sequence[float], period: int) -> Optional[float]:
    # tradermonty #700/#655: refuse bool period — True→SMA(1) invent.
    n = coerce_nonneg_int(period)
    if n is None or n <= 0 or len(closes) < n:
        return None
    window = list(closes[-n:])
    # Do not drop bad bars — a hole is unavailable, not a compressed SMA
    if any(not _valid_sma_close(c) for c in window):
        return None
    return sum(float(c) for c in window) / float(n)


def classify_close_vs_sma(closes: Sequence[float], period: int) -> str:
    """
    risk_on if last close >= SMA(period); risk_off if below; unknown if short
    history or any gap/zero/NaN in the SMA window (never strip bad bars).
    """
    n = coerce_nonneg_int(period)
    if n is None or n <= 0 or len(closes) < n:
        return REGIME_UNKNOWN
    sma = simple_sma(closes, n)
    if sma is None:
        return REGIME_UNKNOWN
    last = float(closes[-1])
    if last >= sma:
        return REGIME_ON
    return REGIME_OFF


def stock_benchmark_identity() -> dict[str, str]:
    """Desk/API identity for the equity regime/RS bench (display only).

    Friends must not read ``SPY`` as the S&P 500 index — SMA and RS use the
    ETF's own series (tradermonty #765 instrument identity). Not a new gate.
    """
    return {
        "symbol": STOCK_BENCHMARK,
        "kind": STOCK_BENCHMARK_KIND,
        "not_index": STOCK_BENCHMARK_NOT,
        "bit": STOCK_BENCHMARK_IDENTITY,
    }


def crypto_benchmark_identity() -> dict[str, str]:
    """Desk/API identity for the crypto regime/RS bench (display only).

    Friends must not read bare ``BTC`` as Yahoo ``BTC-USD`` (paper symbols) —
    SMA and RS use the Binance ``BTCUSDT`` series. Not a new gate.
    """
    return {
        "symbol": CRYPTO_BENCHMARK,
        "kind": CRYPTO_BENCHMARK_KIND,
        "not_yahoo": CRYPTO_BENCHMARK_NOT,
        "bit": CRYPTO_BENCHMARK_IDENTITY,
    }


def regime_analogue_label(
    regime: str,
    close: Optional[float] = None,
    sma: Optional[float] = None,
    *,
    weak_frac: float = REGIME_WEAK_ANALOGUE_FRAC,
) -> str:
    """Desk label for one SMA sleeve. Display only.

    ``risk_on`` / ``risk_off`` is a heuristic (last close vs SMA), not a
    calibrated market-top probability. Missing prices, or a close within
    ``weak_frac`` of the SMA, refuse that name — a weak separation is not
    a comparable episode. The entry gate is unchanged.
    """
    name = str(regime or "").strip()
    if name in {"", "—"}:
        return "—"
    if name == REGIME_UNKNOWN:
        return REGIME_UNKNOWN
    last = _json_float(close)
    average = _json_float(sma)
    if last is None or average is None or average == 0:
        return "no analogue"
    # Refuse bool weak_frac — True→1.0 would mark every sleeve "near SMA".
    frac = _json_float(weak_frac)
    if frac is None or frac < 0.0:
        frac = REGIME_WEAK_ANALOGUE_FRAC
    if abs(last - average) / abs(average) < frac:
        return "near SMA"
    return f"{name} · heuristic"


def new_entry_allowed(
    *,
    is_crypto: bool,
    stock_regime: str,
    crypto_regime: str,
    enabled: bool = True,
) -> Tuple[bool, str]:
    """
    Soft gate for *new* entries only.

    unknown → allow (fail open so a data blip does not freeze the desk).
    """
    if not enabled:
        return True, "regime gate off"
    regime = crypto_regime if is_crypto else stock_regime
    label = "BTC" if is_crypto else "SPY"
    if regime == REGIME_OFF:
        return False, f"{label} risk-off (below SMA)"
    if regime == REGIME_UNKNOWN:
        return True, f"{label} regime unknown — allow"
    return True, f"{label} risk-on"


def _json_float(value: Optional[float]) -> Optional[float]:
    """Finite float, or None when bool/gap/NaN (never ``True→1.0``).

    tradermonty #700/#655 + xang1234/portfolio AI: damaged ``market_regime.json``
    or analogue args must not invent $1 closes / SMA prints for desk labels.
    """
    if value is None or isinstance(value, bool):
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if _finite(v) else None


def snapshot_dict(
    *,
    stock_regime: str,
    crypto_regime: str,
    stock_sma: Optional[float] = None,
    crypto_sma: Optional[float] = None,
    stock_close: Optional[float] = None,
    crypto_close: Optional[float] = None,
    enabled: bool = True,
    detail: str = "",
) -> dict[str, Any]:
    return {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "enabled": enabled,
        "score_kind": "heuristic_sma",
        "calibrated_probability": False,
        "stock_benchmark": STOCK_BENCHMARK,
        "stock_benchmark_kind": STOCK_BENCHMARK_KIND,
        "stock_benchmark_not": STOCK_BENCHMARK_NOT,
        "stock_benchmark_identity": STOCK_BENCHMARK_IDENTITY,
        "stock_sma_period": STOCK_SMA_PERIOD,
        "stock_regime": stock_regime,
        "stock_close": _json_float(stock_close),
        "stock_sma": _json_float(stock_sma),
        "crypto_benchmark": CRYPTO_BENCHMARK,
        "crypto_benchmark_kind": CRYPTO_BENCHMARK_KIND,
        "crypto_benchmark_not": CRYPTO_BENCHMARK_NOT,
        "crypto_benchmark_identity": CRYPTO_BENCHMARK_IDENTITY,
        "crypto_sma_period": CRYPTO_SMA_PERIOD,
        "crypto_regime": crypto_regime,
        "crypto_close": _json_float(crypto_close),
        "crypto_sma": _json_float(crypto_sma),
        "detail": detail,
    }


def _regime_label_contentful(label: object) -> bool:
    """True when a sleeve speaks risk_on/off (not unknown / junk)."""
    if not isinstance(label, str):
        return False
    return label in (REGIME_ON, REGIME_OFF)


def regime_snapshot_has_content(snap: object) -> bool:
    """True when a snapshot has usable regime marks or closes.

    xang1234 #847 empty-live / portfolio AI claim honesty: an all-unknown
    provider-outage stamp is not contentful. Explicit ``enabled=False``
    (gate off) is config honesty, not priced regime content.
    """
    if not isinstance(snap, dict):
        return False
    if snap.get("enabled") is False:
        return False
    if _regime_label_contentful(snap.get("stock_regime")):
        return True
    if _regime_label_contentful(snap.get("crypto_regime")):
        return True
    if _json_float(snap.get("stock_close")) is not None:
        return True
    if _json_float(snap.get("crypto_close")) is not None:
        return True
    return False


# xang1234 #849 keep-prior magnitude triad (Yahoo/opportunities peer):
# equity + crypto sleeves → cold 0 · thin 1 · ok ≥2.
REGIME_KEEP_PRIOR_OK_MIN = 2


def _regime_sleeve_contentful(snap: dict[str, Any], *, side: str) -> bool:
    """True when one venue sleeve has a usable label or close."""
    if side == "stock":
        return (
            _regime_label_contentful(snap.get("stock_regime"))
            or _json_float(snap.get("stock_close")) is not None
        )
    return (
        _regime_label_contentful(snap.get("crypto_regime"))
        or _json_float(snap.get("crypto_close")) is not None
    )


def regime_keep_prior_sleeve_counts(snap: object) -> tuple[int, int]:
    """``(crypto_n, stock_n)`` contentful SPY/BTC sleeves (0/1 each).

    xang1234 #860 market-scoped digests peer (breadth/Charts keep-prior
    mix). Display only.
    """
    if not isinstance(snap, dict):
        return 0, 0
    stock_n = int(_regime_sleeve_contentful(snap, side="stock"))
    crypto_n = int(_regime_sleeve_contentful(snap, side="crypto"))
    return crypto_n, stock_n


def regime_keep_prior_sleeve_count(snap: object) -> int:
    """How many of SPY/BTC sleeves are contentful (0–2). Display only."""
    crypto_n, stock_n = regime_keep_prior_sleeve_counts(snap)
    return crypto_n + stock_n


def regime_keep_prior_severity(n: object) -> str:
    """cold|thin|ok for preserved regime sleeve count."""
    count = coerce_nonneg_int(n)
    if count is None or count <= 0:
        return "cold"
    if count < REGIME_KEEP_PRIOR_OK_MIN:
        return "thin"
    return "ok"


def regime_keep_prior_market_mix(
    snap: object,
) -> tuple[str, str, int | None]:
    """Name stock|crypto ownership of a preserved regime snap (display only).

    xang1234 #860 multi-market digest profiles + breadth/Charts keep-prior
    peer: absolute ``keep prior · ok · N`` hid whether the preserve was
    SPY-only, BTC-only, or both (cash pin ``US-only`` peer).

    Returns ``(sfx, kind, lead_pct)``:
    - sole → `` · stock-only`` / `` · crypto-only``
    - dual → `` · stock/crypto tied`` (pct 50; each sleeve is one bench)

    Silent when no contentful sleeve. Not a gate.
    """
    crypto_n, stock_n = regime_keep_prior_sleeve_counts(snap)
    total = crypto_n + stock_n
    if total <= 0:
        return "", "", None
    if stock_n > 0 and crypto_n <= 0:
        return " · stock-only", "stock-only", 100
    if crypto_n > 0 and stock_n <= 0:
        return " · crypto-only", "crypto-only", 100
    # Dual benches are always 1+1 → tied (no fractional sleeve weight).
    return " · stock/crypto tied", "tied", 50


def regime_keep_prior_bit(snap: object) -> Optional[str]:
    """Ops speak when empty-live stamped a contentful prior.

    xang1234 #847/#849 + portfolio AI: bare ``updated_at`` after preserve
    looked freshly live; stamp + sleeve count so friends see
    ``keep prior · thin|ok · N`` (cold/thin warn; display only).
    xang1234 #860: also name stock|crypto sleeve ownership so absolute N
    cannot hide a sole-BTC preserve as a dual-bench regime day.
    """
    if not isinstance(snap, dict):
        return None
    kept_at = snap.get("empty_live_kept_at")
    if not isinstance(kept_at, str) or not kept_at.strip():
        return None
    if not regime_snapshot_has_content(snap):
        return None
    n = regime_keep_prior_sleeve_count(snap)
    sev = regime_keep_prior_severity(n)
    mix_sfx, _, _ = regime_keep_prior_market_mix(snap)
    return f"keep prior · {sev} · {n}{mix_sfx}"


def _stamp_regime_empty_live_keep(path: Path, prior: dict[str, Any]) -> bool:
    """Annotate prior disk snap without wiping labels or bumping updated_at."""
    stamped = dict(prior)
    stamped["empty_live_kept_at"] = datetime.now(timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # tradermonty #737: match utf-8 reads (load_regime_snapshot) —
        # locale write must not leave a snap Ops cannot re-open.
        path.write_text(
            json.dumps(stamped, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        return True
    except OSError:
        return False


def save_regime_snapshot(data_dir: Path | str, snap: dict[str, Any]) -> bool:
    """Persist Ops regime snapshot.

    Returns True when written. xang1234 #847 empty-live preserve
    (Charts/breadth/opportunities/movers peer): an all-unknown / no-close
    refresh must not wipe a prior contentful ``market_regime.json``.
    On preserve, stamp ``empty_live_kept_at`` (do not bump ``updated_at``)
    so Ops can speak keep-prior magnitude. Gate-off snapshots
    (``enabled=False``) always write so Ops sees the config change.
    Live trader memory still updates separately (fail-open).
    """
    path = Path(data_dir) / "market_regime.json"
    if (
        isinstance(snap, dict)
        and snap.get("enabled") is not False
        and not regime_snapshot_has_content(snap)
    ):
        prior = load_regime_snapshot(data_dir)
        if regime_snapshot_has_content(prior):
            _stamp_regime_empty_live_keep(path, prior)
            return False
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Contentful / gate-off write clears empty-live stamp (fresh publish).
        # tradermonty #737: utf-8 write parity with load_regime_snapshot.
        path.write_text(
            json.dumps(snap, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        return True
    except OSError:
        return False


def load_regime_snapshot(data_dir: Path | str) -> dict[str, Any]:
    path = Path(data_dir) / "market_regime.json"
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _close_or_nan(raw: object) -> float:
    """Positional close for regime/RS loaders.

    Gap/zero/NaN/non-numeric stays ``nan`` so callers see a hole instead of a
    silently shortened series (xang1234 / portfolio AI claim honesty; same
    lineage as ``simple_sma`` refuse-to-strip).
    """
    if isinstance(raw, bool):
        return float("nan")
    try:
        val = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return float("nan")
    if not _finite(val) or val <= 0.0:
        return float("nan")
    return val


def calendar_day_key(raw: object) -> Optional[str]:
    """Normalize a hist index key to ``YYYY-MM-DD`` (tz-naive calendar day).

    xang1234 ``align_closes`` (284186d / d731da6): mixed-tz stamps and
    duplicate calendar dates must not invent phantom daily bars into
    regime/RS windows. Wall-clock date after dropping tz (not UTC convert)
    so the session label stays the exchange day's label. Unreadable → None.
    """
    if raw is None or isinstance(raw, bool):
        return None
    dt: Optional[datetime] = None
    if isinstance(raw, datetime):
        dt = raw
    elif isinstance(raw, date):
        return raw.isoformat()
    elif hasattr(raw, "to_pydatetime"):
        # pandas Timestamp — convert then drop tz (wall clock).
        try:
            converted = raw.to_pydatetime()
            if isinstance(converted, datetime):
                dt = converted
        except (TypeError, ValueError, AttributeError, OverflowError):
            dt = None
    if dt is not None:
        if dt.tzinfo is not None:
            dt = dt.replace(tzinfo=None)
        return dt.strftime("%Y-%m-%d")
    s = str(raw).strip()
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        # "2024-01-02 00:00:00-05:00" / ISO → calendar prefix
        return s[:10]
    return None


def column_from_yfinance_frame(
    hist: Any,
    column: str,
    *,
    coerce: Callable[[object], float],
) -> list[float]:
    """Calendar-day last-wins series from a Yahoo history DataFrame column.

    xang1234 ``align_closes`` (284186d / d731da6): mixed-tz / duplicate index
    stamps must not invent phantom daily bars into analyzer period-% / vol or
    fetcher hist summaries. Same calendar day keeps the **last** print.
    Missing/unreadable index falls back to positional keys (no silent drop).
    """
    if hist is None:
        return []
    try:
        col = hist[column]
    except (KeyError, TypeError, IndexError):
        return []
    try:
        vals = col.tolist() if hasattr(col, "tolist") else list(col)
    except (TypeError, ValueError, AttributeError):
        return []
    if not vals:
        return []
    index = getattr(hist, "index", None)
    by_day: dict[str, float] = {}
    for i, raw in enumerate(vals):
        key: object = i
        if index is not None:
            try:
                key = index[i]
            except (IndexError, KeyError, TypeError):
                key = i
        day = calendar_day_key(key)
        if day is None:
            day = f"_{i}"
        by_day[day] = coerce(raw)
    return [by_day[d] for d in sorted(by_day)]


def closes_from_yfinance_frame(hist: Any) -> list[float]:
    """Daily Close series from a Yahoo frame (calendar-day last-wins)."""
    return column_from_yfinance_frame(hist, "Close", coerce=_close_or_nan)


def volumes_from_yfinance_frame(hist: Any) -> list[float]:
    """Daily Volume series from a Yahoo frame (calendar-day last-wins).

    Invalid / missing / negative volumes keep a ``nan`` slot (zero prints ok)
    so avg_volume refuse-any-gap stays honest after same-day stamp collapse.
    """
    from stock_checker.technical_indicators import _valid_volume

    def _vol_or_nan(raw: object) -> float:
        if not _valid_volume(raw):
            return float("nan")
        try:
            return float(raw)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return float("nan")

    return column_from_yfinance_frame(hist, "Volume", coerce=_vol_or_nan)


def _hist_row_date(idx: object) -> Optional[datetime]:
    """Wall-clock naive datetime for a Yahoo index stamp (or None)."""
    if isinstance(idx, datetime):
        dt = idx
    elif hasattr(idx, "to_pydatetime"):
        try:
            converted = idx.to_pydatetime()
        except (TypeError, ValueError, AttributeError, OverflowError):
            return None
        if not isinstance(converted, datetime):
            return None
        dt = converted
    else:
        return None
    if dt.tzinfo is not None:
        dt = dt.replace(tzinfo=None)
    return dt


def ohlcv_bars_from_yfinance_frame(
    hist: Any,
    *,
    calendar_day: bool = True,
) -> list[dict[str, Any]]:
    """Build coerced OHLCV bars from a Yahoo history DataFrame.

    When ``calendar_day`` (daily intervals): same calendar day keeps the
    **last full bar** — xang1234 align_closes peer after Close/Volume-only
    helpers left CLI backtest ``iterrows`` open to mixed-tz / duplicate
    phantom days. Full-bar last-wins (not column-wise mix) so Open/High/Low
    stay paired with the Close that ``closes_from_yfinance_frame`` keeps.
    Bad last stamp of a day drops that day (no silent fall-back to an
    earlier good stamp). Intraday (``calendar_day=False``) keeps every
    coerced row in order.
    """
    from stock_checker.technical_indicators import coerce_ohlcv_bar

    if hist is None or getattr(hist, "empty", True):
        return []
    try:
        iterator = hist.iterrows()
    except (TypeError, AttributeError, ValueError):
        return []

    # day_key → last (date, open, high, low, close, volume)
    by_day: dict[str, tuple[Any, object, object, object, object, object]] = {}
    ordered: list[tuple[Any, object, object, object, object, object]] = []

    for i, (idx, row) in enumerate(iterator):
        get = row.get if hasattr(row, "get") else None
        if get is None:
            continue
        open_ = get("Open")
        high = get("High")
        low = get("Low")
        close = get("Close")
        vol = get("Volume")
        date_val = _hist_row_date(idx)
        raw = (date_val, open_, high, low, close, vol)
        if not calendar_day:
            ordered.append(raw)
            continue
        day = calendar_day_key(idx)
        if day is None:
            day = f"_{i}"
        by_day[day] = raw

    raw_rows = (
        [by_day[d] for d in sorted(by_day)] if calendar_day else ordered
    )
    bars: list[dict[str, Any]] = []
    for date_val, open_, high, low, close, vol in raw_rows:
        bar = coerce_ohlcv_bar(
            open_=open_,
            high=high,
            low=low,
            close=close,
            volume=vol,
            date=date_val,
        )
        if bar is not None:
            bars.append(bar)
    return bars


def is_daily_yahoo_interval(interval: object) -> bool:
    """True for Yahoo daily bar intervals (calendar-day align applies)."""
    if interval is None or isinstance(interval, bool):
        return False
    s = str(interval).strip().lower()
    return s in {"1d", "1day", "d", "day"}


def collapse_ohlcv_bars_calendar_day(
    bars: Sequence[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Keep **last** OHLCV bar per calendar day (sorted day keys).

    xang1234 #847 / Charts ``_dedupe_daily_chart_points`` peer: stale
    ``*.json`` bar caches written before align_closes can invent phantom
    same-day bars into overnight ``val_score``. Unreadable dates keep a
    unique fallback slot (no silent drop into a shortened series).
    """
    if not bars:
        return []
    by_day: dict[str, dict[str, Any]] = {}
    for i, bar in enumerate(bars):
        if not isinstance(bar, dict):
            continue
        day = calendar_day_key(bar.get("date"))
        if day is None:
            day = f"_{i}"
        by_day[day] = bar
    return [by_day[d] for d in sorted(by_day)]


def closes_from_yfinance_hist(hist_data: dict[str, Any]) -> list[float]:
    """Extract chronological closes from StockFetcher.get_historical_data payload.

    Invalid / missing closes keep a ``nan`` slot (do not drop bars).
    Same calendar day (mixed tz / duplicate stamps) keeps the **last** close
    — xang1234 align_closes normalize + dedupe; phantom same-day bars must
    not inflate regime/RS lookbacks.
    """
    rows = hist_data.get("data") if isinstance(hist_data, dict) else None
    if not isinstance(rows, dict) or not rows:
        return []
    by_day: dict[str, float] = {}
    # Sort by raw key string so last-wins is deterministic among same-day dups.
    for key, bar in sorted(rows.items(), key=lambda kv: str(kv[0])):
        day = calendar_day_key(key)
        if day is None:
            # Unreadable stamp — keep under unique fallback so we do not
            # silently drop a bar into a shortened series.
            day = f"_{str(key)}"
        if not isinstance(bar, dict):
            by_day[day] = float("nan")
            continue
        close = bar.get("Close", bar.get("close"))
        by_day[day] = _close_or_nan(close)
    return [by_day[d] for d in sorted(by_day)]


def closes_from_binance_klines(klines: list[dict[str, Any]] | None) -> list[float]:
    """Extract closes; bad/missing candles keep a ``nan`` slot (no compress)."""
    if not klines:
        return []
    out: list[float] = []
    for k in klines:
        if not isinstance(k, dict):
            out.append(float("nan"))
            continue
        out.append(_close_or_nan(k.get("close")))
    return out
