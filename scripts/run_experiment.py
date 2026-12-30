#!/usr/bin/env python3
"""
Fixed-budget paper-strategy experiment runner (autoresearch harness).

Do NOT modify this file during overnight experiments — only edit
stock_checker/experiment_strategy.py.

Prints machine-readable metrics for the agent keep/revert loop:
  val_score: <float>          # higher is better (risk-adjusted)
  total_return_pct: ...
  max_drawdown_pct: ...
  sharpe_ratio: ...
  total_trades: ...
  fees_pct: ...
  experiment_seconds: ...
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# Ensure project root is importable when run as a script
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from stock_checker.backtester import Backtester
from stock_checker.experiment_strategy import generate_signals
from stock_checker.fees import (
    DEFAULT_FEE_PRESET,
    FeeAllowanceLedger,
    _coerce_fee_money,
    free_legs_for_preset,
    rates_for_preset,
)
from stock_checker.portfolio import fill_price_ok, long_only_quantity_ok
from stock_checker.market_regime import (
    collapse_ohlcv_bars_calendar_day,
    ohlcv_bars_from_yfinance_frame,
)
from stock_checker.technical_indicators import (
    _finite_signed,
    coerce_nonneg_int,
    coerce_ohlcv_bar,
)
from stock_checker.walk_forward import coerce_fold_score, walk_forward_val_score

# Live-shaped harness (match Ops / paper desk defaults — do not soften overnight)
TIME_BUDGET_SEC = 120  # wall-clock compute budget inside the experiment
DATA_DIR = Path("data/experiment_bars")
DEFAULT_SYMBOLS = ["SPY", "QQQ", "IWM", "GLD", "AAPL", "MSFT", "NVDA", "JNJ"]
INITIAL_CAPITAL = 100_000.0
FEE_PRESET = DEFAULT_FEE_PRESET  # revolut_standard
COMMISSION, COMMISSION_MIN_EUR = rates_for_preset(FEE_PRESET)
FREE_LEGS_PER_MONTH = free_legs_for_preset(FEE_PRESET)
SLIPPAGE = 0.0005
MAX_POSITIONS = 5
# Daily bars ≈ 24h min hold → 1 bar; position size fills up to max book
MIN_HOLD_BARS = 1
POSITION_FRACTION = 1.0 / MAX_POSITIONS
# xang1234 #847 Charts peer: refresh stale experiment caches; empty live
# must keep collapsed bars (never invent synthetic over a usable series).
DEFAULT_EXPERIMENT_BAR_CACHE_MAX_AGE_SEC = 7 * 24 * 3600
# xang1234 #867/#868/#869 chart_bars age GC peer: prune stale overnight
# symbol caches; protect empty_live_kept_at so preserve cannot be wiped.
DEFAULT_EXPERIMENT_BARS_KEEP_DAYS = 14
EXPERIMENT_BARS_PRUNE_STAMP = ".last_prune"
EXPERIMENT_BARS_PRUNE_INTERVAL_SEC = 6 * 3600
# Protected share of aged candidates (Charts prune count≠share peer).
EXPERIMENT_BARS_PRUNE_PROTECT_SHARE_HOT_PCT = 50.0
EXPERIMENT_BARS_PRUNE_PROTECT_SHARE_QUIET_PCT = 25.0
# Share Δ after protect vs removed lean (Mode A / Screener / Charts prune Δ).
EXPERIMENT_BARS_PRUNE_PROTECT_VS_REMOVED_DELTA_WIDE_PP = 20.0
EXPERIMENT_BARS_PRUNE_PROTECT_VS_REMOVED_DELTA_THIN_PP = 10.0


def make_backtester() -> Backtester:
    """Backtester configured like paper Ops (Revolut fees + book caps)."""
    return Backtester(
        initial_capital=INITIAL_CAPITAL,
        commission_rate=COMMISSION,
        commission_min_eur=COMMISSION_MIN_EUR,
        slippage_pct=SLIPPAGE,
        position_fraction=POSITION_FRACTION,
        max_positions=MAX_POSITIONS,
        min_hold_bars=MIN_HOLD_BARS,
        free_legs_per_month=FREE_LEGS_PER_MONTH,
    )


def estimate_fees_pct(trades, *, capital: float = INITIAL_CAPITAL) -> float:
    """Round-trip fee estimate with monthly free-leg allowance.

    tradermonty #700/#655 + xang1234/portfolio AI: refuse bool qty·price·capital
    so ``True→1`` share / ``True→€1`` fill / ``True→€1`` capital cannot invent
    fee burn into ``val_score`` (parity with paper fill + backtester refuse).
    """
    cap = _coerce_fee_money(capital)
    if not trades or cap is None or cap <= 0:
        return 0.0
    ledger = FeeAllowanceLedger(FREE_LEGS_PER_MONTH)
    fees = 0.0
    for t in trades:
        if not long_only_quantity_ok(getattr(t, "shares", None)):
            continue
        if not fill_price_ok(getattr(t, "entry_price", None)):
            continue
        shares = float(t.shares)
        entry_px = float(t.entry_price)
        entry = abs(shares * entry_px)
        entry_ts = t.entry_time.strftime("%Y-%m-%d") if hasattr(t, "entry_time") else ""
        exit_ts = t.exit_time.strftime("%Y-%m-%d") if hasattr(t, "exit_time") else entry_ts
        fees += ledger.commission_for_leg(
            entry, entry_ts, rate=COMMISSION, min_eur=COMMISSION_MIN_EUR
        )
        exit_px = getattr(t, "exit_price", None)
        if fill_price_ok(exit_px):
            exit_ = abs(shares * float(exit_px))
            fees += ledger.commission_for_leg(
                exit_, exit_ts, rate=COMMISSION, min_eur=COMMISSION_MIN_EUR
            )
        else:
            fees += ledger.commission_for_leg(
                entry, exit_ts, rate=COMMISSION, min_eur=COMMISSION_MIN_EUR
            )
    pct = fees / cap * 100.0
    return pct if pct == pct else 0.0

def _synthetic_bars(symbol: str, n: int = 504, seed: int = 0) -> List[Dict]:
    """Deterministic multi-regime synthetic OHLCV (offline fallback)."""
    # Simple LCG for reproducibility without numpy RandomState coupling
    state = (hash(symbol) ^ seed) & 0xFFFFFFFF

    def rnd() -> float:
        nonlocal state
        state = (1664525 * state + 1013904223) & 0xFFFFFFFF
        return state / 0xFFFFFFFF

    bars: List[Dict] = []
    price = 100.0 + (hash(symbol) % 50)
    day0 = datetime(2023, 1, 3)
    for i in range(n):
        # Regime: trend / mean-revert / chop
        regime = (i // 84) % 3
        if regime == 0:
            drift = 0.0015
            vol = 0.012
        elif regime == 1:
            drift = -0.0005
            vol = 0.02
        else:
            drift = 0.0002
            vol = 0.008
        shock = (rnd() - 0.5) * 2 * vol
        price = max(1.0, price * (1 + drift + shock))
        high = price * (1 + abs(shock))
        low = price * (1 - abs(shock))
        bars.append(
            {
                "date": day0 + timedelta(days=i),
                "open": price,
                "high": high,
                "low": low,
                "close": price,
                "volume": 1_000_000 + int(rnd() * 500_000),
            }
        )
    return bars


def _serialize_ohlcv_bars(bars: List[Dict]) -> List[Dict]:
    """JSON-safe OHLCV rows (date → ISO); skip unreadable dates."""
    out: List[Dict] = []
    for bar in bars:
        if not isinstance(bar, dict):
            continue
        row = dict(bar)
        dt = row.get("date")
        if hasattr(dt, "isoformat"):
            row["date"] = dt.isoformat()
        elif not isinstance(dt, str):
            continue
        out.append(row)
    return out


def _normalize_experiment_cache_symbol(raw: object) -> str:
    """Share-class alias normalize (BRK.B ≡ BRK-B) — Charts #1025 peer."""
    return str(raw or "").strip().upper().replace(".", "-")


def _experiment_cache_symbol_matches(
    cached_symbol: object, requested: str
) -> bool:
    """True when experiment_bars JSON ``symbol`` may serve ``requested``.

    tradermonty #1025 / Charts chart_bars peer: mismatched identity → treat
    file as missing (do not score ``MSFT`` bars as ``SPY``). Blank / missing
    ``symbol`` counts as the requested name (legacy bare list + blank cell).
    Non-string refuse. Dot/dash aliases match.
    """
    if cached_symbol is None:
        return True
    if not isinstance(cached_symbol, str):
        return False
    cell = cached_symbol.strip()
    if not cell:
        return True
    return _normalize_experiment_cache_symbol(
        cell
    ) == _normalize_experiment_cache_symbol(requested)


# Overnight harness always loads Yahoo daily bars — Charts #1025 interval peer.
EXPERIMENT_BARS_INTERVAL = "1d"


def _normalize_experiment_cache_interval(raw: object) -> str:
    """Normalize experiment_bars interval identity (``1d``≡``daily``).

    tradermonty #1025 / Charts chart_bars peer after symbol: basename alone
    cannot invent another cadence's bars into overnight ``val_score``.
    """
    text = str(raw or "").strip().lower()
    if text in {"1d", "d", "day", "daily"}:
        return "1d"
    if text in {"60m", "1h", "60min", "60mins"}:
        return "60m"
    return text


def _experiment_cache_interval_matches(
    cached_interval: object, requested: str = EXPERIMENT_BARS_INTERVAL
) -> bool:
    """True when experiment_bars JSON ``interval`` may serve ``requested``.

    Wrong cadence → treat file as missing (do not score ``15m`` rows as
    daily overnight bars). Blank / missing ``interval`` counts as the
    requested cadence (legacy bare list / omit). Non-string refuse.
    Daily / hourly aliases match Charts chart_bars.
    """
    if cached_interval is None:
        return True
    if not isinstance(cached_interval, str):
        return False
    cell = cached_interval.strip()
    if not cell:
        return True
    return _normalize_experiment_cache_interval(
        cell
    ) == _normalize_experiment_cache_interval(requested)


def _parse_experiment_bar_doc(
    raw: object,
) -> Tuple[Optional[List], Optional[str], object, object]:
    """Accept bare bar list or identity envelope (Charts chart_bars peer).

    Legacy caches are a JSON list; new writes use
    ``{"bars": [...], "symbol": "...", "interval": "1d"}`` (+ optional
    ``empty_live_kept_at`` for age-GC protect). Returns
    ``(rows, kept_at, symbol_cell, interval_cell)`` — identity cells are
    ``None`` for bare lists / missing key (legacy allow).
    """
    if isinstance(raw, list):
        return raw, None, None, None
    if not isinstance(raw, dict):
        return None, None, None, None
    bars = raw.get("bars")
    if not isinstance(bars, list):
        return None, None, None, None
    kept = raw.get("empty_live_kept_at")
    kept_at = kept.strip() if isinstance(kept, str) and kept.strip() else None
    # Absent key → None (legacy allow); present bool/num still checked.
    symbol_cell = raw["symbol"] if "symbol" in raw else None
    interval_cell = raw["interval"] if "interval" in raw else None
    return bars, kept_at, symbol_cell, interval_cell


def _experiment_empty_live_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write_experiment_bar_cache(
    cache: Path,
    bars: List[Dict],
    *,
    empty_live_kept_at: Optional[str] = None,
    preserve_mtime: Optional[float] = None,
    symbol: Optional[str] = None,
) -> None:
    """Persist bars as an identity envelope (Charts chart_bars peer).

    Always stamps ``interval=1d`` (+ ``symbol`` when known) so a contentful
    Yahoo refresh cannot re-drop identity back to a bare list that basename
    alone would quiet-score after a rename. ``empty_live_kept_at`` remains
    optional (age-GC protect only when set). Legacy bare-list *reads* still
    allow missing identity cells.
    """
    rows = _serialize_ohlcv_bars(bars)
    payload: dict = {
        "bars": rows,
        # tradermonty #1025 — stamp daily so a renamed intraday file
        # cannot quiet-score as overnight bars (Charts write peer).
        "interval": EXPERIMENT_BARS_INTERVAL,
    }
    if symbol:
        payload["symbol"] = str(symbol)
    if empty_live_kept_at:
        payload["empty_live_kept_at"] = str(empty_live_kept_at)
    # tradermonty #737 / Charts chart_bars peer: utf-8 write matches
    # load_bars reads so a locale default cannot leave an unreadable
    # overnight envelope after identity stamps.
    cache.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    if preserve_mtime is not None and math.isfinite(float(preserve_mtime)):
        import os

        ts = float(preserve_mtime)
        os.utime(cache, (ts, ts))


def _rewrite_collapsed_bar_cache(
    cache: Path,
    bars: List[Dict],
    *,
    before_n: int,
    preserve_mtime: Optional[float] = None,
    empty_live_kept_at: Optional[str] = None,
    symbol: Optional[str] = None,
) -> None:
    """Persist honest series when read-side collapse dropped phantoms.

    Preserves prior mtime when provided so phantom cleanup cannot reset
    the #847 stale-refresh TTL (Charts keep ``fetched_at`` peer). Keeps an
    existing empty-live stamp so age GC protect survives collapse rewrite.
    """
    if before_n <= 0 or len(bars) >= before_n:
        return
    try:
        _write_experiment_bar_cache(
            cache,
            bars,
            empty_live_kept_at=empty_live_kept_at,
            preserve_mtime=preserve_mtime,
            symbol=symbol,
        )
    except OSError:
        return


def coerce_experiment_bars_keep_days(
    value: object, default: int = DEFAULT_EXPERIMENT_BARS_KEEP_DAYS
) -> int:
    """Retention days; bool/gap → default (never ``True→1d`` wipe)."""
    n = coerce_nonneg_int(value)
    if n is None or n < 1:
        return int(default)
    return n


def experiment_bar_cache_protected(path: Path) -> bool:
    """True when cache JSON has an empty-live keep stamp (do not age-prune)."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return False
    _, kept, _, _ = _parse_experiment_bar_doc(raw)
    return kept is not None


def cleanup_old_experiment_bars(
    bars_dir: Path | str,
    *,
    keep_days: object = DEFAULT_EXPERIMENT_BARS_KEEP_DAYS,
    dry_run: bool = False,
    now: Optional[float] = None,
) -> Dict[str, int]:
    """Age-prune ``experiment_bars/*.json`` older than keep_days.

    xang1234 #867/#868/#869 chart_bars guarded GC peer: protect
    ``empty_live_kept_at`` envelopes so provider-outage preserve cannot be
    wiped by mtime age. ``dry_run`` counts without unlink; bool ``keep_days``
    falls back to ``DEFAULT_EXPERIMENT_BARS_KEEP_DAYS``. Dotfiles stay out.
    Returns ``removed`` / ``protected`` / ``candidates``. Not a gate.
    """
    root = Path(bars_dir)
    out = {"removed": 0, "protected": 0, "candidates": 0}
    if not root.is_dir():
        return out
    keep = coerce_experiment_bars_keep_days(keep_days)
    cutoff = (time.time() if now is None else float(now)) - (keep * 86400)
    try:
        root_resolved = root.resolve()
    except OSError:
        root_resolved = root

    for path in root.glob("*.json"):
        if path.name.startswith("."):
            continue
        try:
            resolved = path.resolve()
        except OSError:
            continue
        try:
            if resolved.parent != root_resolved:
                continue
            mtime = resolved.stat().st_mtime
        except OSError:
            continue
        if mtime >= cutoff:
            continue
        out["candidates"] += 1
        if experiment_bar_cache_protected(resolved):
            out["protected"] += 1
            continue
        out["removed"] += 1
        if dry_run:
            continue
        try:
            resolved.unlink()
        except OSError:
            out["removed"] -= 1
    return out


def _experiment_share_pct(part: int, whole: int) -> float:
    """Count÷total share — one decimal unless a tiny nonzero would print ``0``."""
    raw = 100.0 * float(part) / float(whole)
    if raw == 0.0:
        return 0.0
    tenths = round(raw, 1)
    if tenths == 0.0:
        return raw
    return tenths


def _experiment_share_print(share: float) -> str:
    """Share print — tenths so ``2/3`` cannot print whole ``67%``."""
    from stock_checker.risk_halts import format_pp

    return f"{format_pp(float(share))}%"


def _experiment_tenth_pp(value: float) -> float:
    """Keep one decimal on a pp gap unless a tiny nonzero would print ``0``."""
    if value == 0.0:
        return 0.0
    tenths = round(value, 1)
    if tenths == 0.0:
        return value
    return tenths


def _experiment_signed_pp_print(delta: float) -> str:
    """Signed pp print — tenths so ``-33.4`` cannot print whole ``-33``."""
    from stock_checker.risk_halts import format_pp

    shown = format_pp(float(delta))
    if float(delta) > 0:
        return f"+{shown}"
    return shown


def experiment_bars_prune_protect_share(
    removed: object = 0,
    protected: object = 0,
    candidates: object = 0,
    *,
    hot_pct: float = EXPERIMENT_BARS_PRUNE_PROTECT_SHARE_HOT_PCT,
    quiet_pct: float = EXPERIMENT_BARS_PRUNE_PROTECT_SHARE_QUIET_PCT,
) -> tuple[str, bool, Optional[float], str]:
    """Protected sleeve ownership of aged experiment_bars candidates.

    Absolute ``N removed · M protected`` hid whether empty-live preserve
    dominated the GC set (Charts ``chart_bars_prune_protect_share`` +
    portfolio AI count≠share peer). Sole-side stays silent — 100% is
    already implied. Bool counts refuse. Display only; not a gate.

    Returns ``(bit, warn, protect_pct, severity)``.
    """
    rem = coerce_nonneg_int(removed)
    prot = coerce_nonneg_int(protected)
    cand = coerce_nonneg_int(candidates)
    rem_n = 0 if rem is None else rem
    prot_n = 0 if prot is None else prot
    cand_n = 0 if cand is None else cand
    if cand_n <= 0:
        cand_n = rem_n + prot_n
    if rem_n <= 0 or prot_n <= 0 or cand_n <= 0:
        return "", False, None, ""
    pct = _experiment_share_pct(prot_n, cand_n)
    shown = _experiment_share_print(pct)
    try:
        hot_floor = float(hot_pct)
    except (TypeError, ValueError):
        hot_floor = float(EXPERIMENT_BARS_PRUNE_PROTECT_SHARE_HOT_PCT)
    try:
        quiet_ceil = float(quiet_pct)
    except (TypeError, ValueError):
        quiet_ceil = float(EXPERIMENT_BARS_PRUNE_PROTECT_SHARE_QUIET_PCT)
    if pct >= hot_floor:
        return f"protect hot · {shown}", True, pct, "hot"
    if pct <= quiet_ceil:
        return f"protect quiet · {shown}", False, pct, "quiet"
    return f"protect · {shown}", False, pct, ""


def experiment_bars_prune_removed_share(
    removed: object = 0,
    protected: object = 0,
    candidates: object = 0,
    *,
    hot_pct: float = EXPERIMENT_BARS_PRUNE_PROTECT_SHARE_HOT_PCT,
    quiet_pct: float = EXPERIMENT_BARS_PRUNE_PROTECT_SHARE_QUIET_PCT,
) -> tuple[str, bool, Optional[float], str]:
    """Removed sleeve ownership of aged experiment_bars candidates.

    Protect-% alone hid the dropped sleeve (Charts
    ``chart_bars_prune_removed_share`` + Screener unique↔dup + portfolio
    AI speak-both-sides). Sole-side silent; bool counts refuse.
    ``removed quiet`` warns (GC starved); ``removed hot`` speaks calm.
    Display only; not a gate.

    Returns ``(bit, warn, removed_pct, severity)``.
    """
    rem = coerce_nonneg_int(removed)
    prot = coerce_nonneg_int(protected)
    cand = coerce_nonneg_int(candidates)
    rem_n = 0 if rem is None else rem
    prot_n = 0 if prot is None else prot
    cand_n = 0 if cand is None else cand
    if cand_n <= 0:
        cand_n = rem_n + prot_n
    if rem_n <= 0 or prot_n <= 0 or cand_n <= 0:
        return "", False, None, ""
    pct = _experiment_share_pct(rem_n, cand_n)
    shown = _experiment_share_print(pct)
    try:
        hot_floor = float(hot_pct)
    except (TypeError, ValueError):
        hot_floor = float(EXPERIMENT_BARS_PRUNE_PROTECT_SHARE_HOT_PCT)
    try:
        quiet_ceil = float(quiet_pct)
    except (TypeError, ValueError):
        quiet_ceil = float(EXPERIMENT_BARS_PRUNE_PROTECT_SHARE_QUIET_PCT)
    if pct >= hot_floor:
        return f"removed hot · {shown}", False, pct, "hot"
    if pct <= quiet_ceil:
        return f"removed quiet · {shown}", True, pct, "quiet"
    return f"removed · {shown}", False, pct, ""


def experiment_bars_prune_protect_vs_removed_lean(
    protect_severity: str,
    removed_severity: str,
) -> tuple[str, bool]:
    """Lean agreement of protect vs removed share bands (display only).

    Absolute protect% + removed% hid whether severity bands agree (Charts
    ``chart_bars_prune_protect_vs_removed_lean`` / Screener unique↔dup +
    portfolio AI speak-both-sides + xang1234). Align ``hot|quiet`` /
    ``quiet|hot``; clash otherwise when a lean band spoke. Adverse
    ``hot|quiet`` align and adverse clash warn. Mid both silent. Console
    appends lean after shares so overnight logs see severity agreement.
    Not a new entry gate.
    """
    prot = str(protect_severity or "").strip().casefold()
    rem = str(removed_severity or "").strip().casefold()
    prot_lean = prot in {"hot", "quiet"}
    rem_lean = rem in {"hot", "quiet"}
    if prot_lean and rem_lean:
        matched = (prot == "hot" and rem == "quiet") or (
            prot == "quiet" and rem == "hot"
        )
        if matched:
            return (
                f"protect vs removed align · {prot}|{rem}",
                prot == "hot",
            )
        return (
            f"protect vs removed clash · protect {prot} · removed {rem}",
            True,
        )
    if prot_lean != rem_lean:
        prot_label = prot if prot_lean else (prot or "ok")
        rem_label = rem if rem_lean else (rem or "ok")
        warn = prot == "hot" or rem == "quiet"
        return (
            f"protect vs removed clash · protect {prot_label} · "
            f"removed {rem_label}",
            warn,
        )
    return "", False


def experiment_bars_prune_protect_vs_removed_delta(
    protect_share_pct: float | int | None,
    removed_share_pct: float | int | None,
    *,
    lean_bit: str = "",
    wide_pp: float = EXPERIMENT_BARS_PRUNE_PROTECT_VS_REMOVED_DELTA_WIDE_PP,
    thin_pp: float = EXPERIMENT_BARS_PRUNE_PROTECT_VS_REMOVED_DELTA_THIN_PP,
) -> tuple[Optional[float], str, str, bool]:
    """Share Δ after prune protect vs removed severity lean (display only).

    Lean alone hid ``protect% − removed%`` (Charts/archive prune Δ / Mode A
    missing vs ready / Screener incomplete Δ + portfolio AI count≠spread +
    xang1234). Requires lean already spoke. Wide ≥``wide_pp`` · thin
    <``thin_pp`` · mid → ``lean vs Δ clash · lean · Δ mid`` (warn).
    Adverse ``align · hot|quiet`` + Δ wide warns; ``quiet|hot`` stays calm.
    Refuse bool lean — ``str(True)`` cannot unlock Δ after lean never spoke
    (min-hold lean refuse peer). Δ keeps one decimal so ``33.3 − 66.7``
    cannot print whole ``-33pp``. Returns
    ``(delta_pp, delta_severity, lean_vs_delta, lean_vs_delta_warn)``.
    Not a new entry gate.
    """
    # Refuse bool lean — str(True)→"True" must not unlock Δ without a real lean.
    if isinstance(lean_bit, bool):
        return None, "", "", False
    if not str(lean_bit or "").strip():
        return None, "", "", False
    # Refuse bool — float(True)→1.0 cannot invent ±1pp after Δ lead size refuse.
    if isinstance(protect_share_pct, bool) or isinstance(
        removed_share_pct, bool
    ):
        return None, "", "", False
    try:
        prot = float(protect_share_pct)  # type: ignore[arg-type]
        rem = float(removed_share_pct)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None, "", "", False
    if prot != prot or rem != rem:  # NaN
        return None, "", "", False
    raw = _experiment_tenth_pp(prot - rem)
    abs_delta = abs(raw)
    delta_sev = ""
    if abs_delta >= wide_pp:
        delta_sev = "wide"
    elif abs_delta < thin_pp:
        delta_sev = "thin"
    if delta_sev:
        lean_vs_delta = f"align · {delta_sev}"
        lean_vs_delta_warn = delta_sev == "wide" and str(lean_bit).startswith(
            "protect vs removed align · hot|quiet"
        )
        return raw, delta_sev, lean_vs_delta, lean_vs_delta_warn
    return raw, "", "clash · lean · Δ mid", True


def experiment_bars_prune_protect_vs_removed_delta_lead(
    delta_pp: float | int | None,
    delta_severity: str,
    *,
    lean_vs_delta: str = "",
) -> str:
    """Name which sleeve owns a spoken prune protect vs removed Δ.

    When lean vs Δ already spoke with a Δ (wide|thin) and ±pp ≠ 0,
    positive ``protect% − removed%`` → ``protect``; negative → ``removed``.
    Mid-Δ clash / 0pp stay silent. Signed pp alone hid which empty-live
    overnight GC sleeve owns the spread (Charts/archive prune Δ lead /
    Mode A missing vs ready / Screener incomplete Δ lead + portfolio AI
    speak-both-sides + xang1234). Returns ``protect|removed`` / ``\"\"``.
    Display only — not a gate.
    """
    if not str(lean_vs_delta or "").startswith("align ·"):
        return ""
    if str(delta_severity or "").strip().casefold() not in {"wide", "thin"}:
        return ""
    # Refuse bool — float(True)→1.0 cannot invent Δ lead · protect.
    if isinstance(delta_pp, bool):
        return ""
    try:
        pp = float(delta_pp)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return ""
    if pp != pp or pp == 0:  # NaN or zero
        return ""
    return "protect" if pp > 0 else "removed"


def experiment_bars_prune_protect_vs_removed_delta_lead_size(
    protect_share_pct: float | int | None,
    removed_share_pct: float | int | None,
    *,
    delta_lead: str = "",
) -> tuple[Optional[float], Optional[float], Optional[float]]:
    """How many times louder owns quieter after prune protect vs removed Δ lead.

    When ``delta_lead`` already spoke (``protect|removed``) and both shares
    are known, ``Δ lead size · N×`` is louder%÷quieter%; zero quieter stays
    silent. Lead name ≠ magnitude (Charts/archive prune / Mode A /
    Screener incomplete Δ lead size + portfolio AI count≠share + xang1234).
    Returns ``(size, louder_pct, quieter_pct)`` or ``(None, None, None)``.
    Refuse bool. Display only — not a gate.
    """
    if str(delta_lead or "").strip().casefold() not in {"protect", "removed"}:
        return None, None, None
    if isinstance(protect_share_pct, bool) or isinstance(
        removed_share_pct, bool
    ):
        return None, None, None
    try:
        prot = float(protect_share_pct)  # type: ignore[arg-type]
        rem = float(removed_share_pct)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None, None, None
    if prot != prot or rem != rem:  # NaN
        return None, None, None
    louder = max(prot, rem)
    quieter = min(prot, rem)
    if quieter <= 0:
        return None, None, None
    return round(louder / quieter, 2), louder, quieter


def experiment_bars_prune_bit(
    removed: object = 0,
    protected: object = 0,
    candidates: object = 0,
) -> Optional[str]:
    """Console speak for last experiment_bars age prune (display only).

    Speaks ``experiment bars prune · N removed · M protected`` and, when
    both sleeves spoke, ``protect [hot|quiet] · N%`` + ``removed
    [hot|quiet] · N%`` of candidates + protect vs removed lean + share Δ
    when a severity band spoke (Charts prune speak-both-sides peer;
    count≠share / count≠spread). Bool counts refuse.
    """
    rem = coerce_nonneg_int(removed)
    prot = coerce_nonneg_int(protected)
    rem_n = 0 if rem is None else rem
    prot_n = 0 if prot is None else prot
    if rem_n <= 0 and prot_n <= 0:
        return None
    parts = ["experiment bars prune"]
    if rem_n > 0:
        parts.append(f"{rem_n} removed")
    if prot_n > 0:
        parts.append(f"{prot_n} protected")
    share_bit, _, protect_pct, protect_sev = experiment_bars_prune_protect_share(
        rem_n, prot_n, candidates
    )
    if share_bit:
        parts.append(share_bit)
    rem_bit, _, rem_pct, rem_sev = experiment_bars_prune_removed_share(
        rem_n, prot_n, candidates
    )
    if rem_bit:
        parts.append(rem_bit)
    lean_bit, _ = experiment_bars_prune_protect_vs_removed_lean(
        protect_sev, rem_sev
    )
    if lean_bit:
        parts.append(lean_bit)
        delta_pp, delta_sev, lean_vs_delta, _ = (
            experiment_bars_prune_protect_vs_removed_delta(
                protect_pct, rem_pct, lean_bit=lean_bit
            )
        )
        if delta_sev and delta_pp is not None:
            parts.append(
                f"Δ {delta_sev} · {_experiment_signed_pp_print(delta_pp)}pp"
            )
            if lean_vs_delta:
                parts.append(f"lean vs Δ {lean_vs_delta}")
            delta_lead = experiment_bars_prune_protect_vs_removed_delta_lead(
                delta_pp, delta_sev, lean_vs_delta=lean_vs_delta
            )
            if delta_lead:
                parts.append(f"Δ lead · {delta_lead}")
            size, louder, quieter = (
                experiment_bars_prune_protect_vs_removed_delta_lead_size(
                    protect_pct, rem_pct, delta_lead=delta_lead
                )
            )
            if size is not None:
                parts.append(f"Δ lead size · {size:g}×")
            if (
                louder is not None
                and quieter is not None
                and delta_lead in {"protect", "removed"}
            ):
                d_other = "removed" if delta_lead == "protect" else "protect"
                parts.append(
                    f"Δ lead size sides · {delta_lead} "
                    f"{_experiment_share_print(louder)} · "
                    f"{d_other} {_experiment_share_print(quieter)}"
                )
        elif lean_vs_delta:
            parts.append(f"lean vs Δ {lean_vs_delta}")
    return " · ".join(parts)


def write_experiment_bars_prune_stamp(
    bars_dir: Path | str,
    result: Dict[str, int],
    *,
    ts: Optional[float] = None,
) -> None:
    """Persist last prune counts under ``experiment_bars/.last_prune``."""
    root = Path(bars_dir)
    stamp = root / EXPERIMENT_BARS_PRUNE_STAMP
    when = time.time() if ts is None else float(ts)
    payload = {
        "ts": when,
        "removed": int(result.get("removed") or 0),
        "protected": int(result.get("protected") or 0),
        "candidates": int(result.get("candidates") or 0),
    }
    try:
        root.mkdir(parents=True, exist_ok=True)
        stamp.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    except OSError:
        pass


def maybe_cleanup_old_experiment_bars(
    bars_dir: Path | str,
    *,
    keep_days: object = DEFAULT_EXPERIMENT_BARS_KEEP_DAYS,
    interval_sec: float = EXPERIMENT_BARS_PRUNE_INTERVAL_SEC,
    now: Optional[float] = None,
) -> Optional[Dict[str, int]]:
    """Throttle-apply experiment_bars age prune (load_bars hook).

    Writes ``.last_prune`` after a real attempt so overnight loops do not
    seq-scan every tick. Returns counts, or ``None`` when not due.
    """
    root = Path(bars_dir)
    stamp = root / EXPERIMENT_BARS_PRUNE_STAMP
    ts = time.time() if now is None else float(now)
    try:
        if stamp.is_file() and (ts - stamp.stat().st_mtime) < float(interval_sec):
            return None
    except OSError:
        pass
    result = cleanup_old_experiment_bars(
        root, keep_days=keep_days, dry_run=False, now=ts
    )
    write_experiment_bars_prune_stamp(root, result, ts=ts)
    return result


def coerce_experiment_bar_cache_max_age_sec(
    value: object = None,
    *,
    default: int = DEFAULT_EXPERIMENT_BAR_CACHE_MAX_AGE_SEC,
) -> int:
    """Positive age seconds; bool/gap/NaN → default (no True→1s invent)."""
    if isinstance(value, bool) or value is None:
        return int(default)
    try:
        n = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return int(default)
    if not math.isfinite(n) or n <= 0:
        return int(default)
    return int(n)


# xang1234 #849 keep-prior magnitude triad (regime/Charts peer):
# one preserved symbol is a fragile sleeve; two or more is a real book.
EXPERIMENT_KEEP_PRIOR_OK_MIN = 2


def experiment_keep_prior_severity(n: object) -> str:
    """cold|thin|ok for how many symbols empty-live kept (display only)."""
    count = coerce_nonneg_int(n)
    if count is None or count <= 0:
        return "cold"
    if count < EXPERIMENT_KEEP_PRIOR_OK_MIN:
        return "thin"
    return "ok"


def experiment_keep_prior_bit(n: object) -> Optional[str]:
    """Speak when empty Yahoo kept usable caches (not a fresh publish).

    xang1234 #847/#849 + regime console peer: a silent ``continue`` made
    a preserved overnight series look like a calm Yahoo miss. Cold (0)
    stays silent. Not a gate.
    """
    count = coerce_nonneg_int(n)
    if count is None or count <= 0:
        return None
    sev = experiment_keep_prior_severity(count)
    return f"keep prior · {sev} · {count}"


def experiment_bar_cache_stale(
    cache: Path,
    *,
    max_age_sec: object = None,
    now: Optional[float] = None,
) -> bool:
    """True when cache mtime is older than max age (Charts TTL peer)."""
    ceiling = coerce_experiment_bar_cache_max_age_sec(max_age_sec)
    try:
        mtime = cache.stat().st_mtime
    except OSError:
        return True
    clock = time.time() if now is None else float(now)
    if isinstance(now, bool) or not math.isfinite(clock):
        clock = time.time()
    return (clock - float(mtime)) >= float(ceiling)


def _yahoo_bars_or_none(symbol: str) -> Optional[List[Dict]]:
    """Fetch + align_closes daily bars; None when empty/unusable."""
    from stock_checker.yfinance_history import fetch_yfinance_history

    hist = fetch_yfinance_history(symbol, period="2y", interval="1d")
    if hist is None or hist.empty:
        return None
    bars = ohlcv_bars_from_yfinance_frame(hist, calendar_day=True)
    return bars or None


def load_bars(
    symbols: List[str],
    *,
    max_age_sec: object = None,
) -> Dict[str, List[Dict]]:
    """Load cached bars, else try yfinance once, else synthetic.

    Daily bars use xang1234 align_closes last-wins (live fetch + stale
    cache collapse) so mixed-tz / duplicate stamps cannot invent phantom
    days into overnight ``val_score`` — Charts ``chart_bars`` peer.

    xang1234 #847 empty-live preserve: stale caches refresh via Yahoo, but
    an empty/failed live must keep the collapsed series (never invent
    synthetic over usable bars — Charts ``fetch_price_history`` peer).

    xang1234 #867: throttle age-prune of this cache dir; empty-live stamped
    envelopes stay protected (Charts ``cleanup_old_chart_bars`` peer).
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    prune = maybe_cleanup_old_experiment_bars(DATA_DIR)
    if prune is not None:
        prune_bit = experiment_bars_prune_bit(
            prune.get("removed"),
            prune.get("protected"),
            prune.get("candidates"),
        )
        if prune_bit:
            print(prune_bit)
    out: Dict[str, List[Dict]] = {}
    age_ceiling = coerce_experiment_bar_cache_max_age_sec(max_age_sec)

    missing: List[str] = []
    stale_refresh: List[str] = []
    for symbol in symbols:
        cache = DATA_DIR / f"{symbol}.json"
        if cache.exists():
            try:
                # tradermonty #737: match experiment_bars utf-8 writes —
                # locale/undecodable must not invent overnight bars.
                raw = json.loads(cache.read_text(encoding="utf-8"))
            except (
                OSError,
                UnicodeDecodeError,
                json.JSONDecodeError,
                TypeError,
                ValueError,
            ):
                missing.append(symbol)
                continue
            rows, kept_at, cached_sym, cached_iv = _parse_experiment_bar_doc(
                raw
            )
            if rows is None:
                missing.append(symbol)
                continue
            # tradermonty #1025: basename alone ≠ identity — refuse
            # wrong-symbol / wrong-interval envelopes (Charts peer).
            if not _experiment_cache_symbol_matches(cached_sym, symbol):
                missing.append(symbol)
                continue
            if not _experiment_cache_interval_matches(cached_iv):
                missing.append(symbol)
                continue
            bars = []
            for row in rows:
                if not isinstance(row, dict):
                    continue
                dt = row.get("date")
                if isinstance(dt, str):
                    try:
                        dt = datetime.fromisoformat(dt)
                    except ValueError:
                        continue
                bar = coerce_ohlcv_bar(
                    open_=row.get("open"),
                    high=row.get("high"),
                    low=row.get("low"),
                    close=row.get("close"),
                    volume=row.get("volume"),
                    date=dt,
                )
                if bar is not None:
                    bars.append(bar)
            if bars:
                try:
                    prior_mtime = cache.stat().st_mtime
                except OSError:
                    prior_mtime = None
                # Stale from disk age *before* rewrite so phantom cleanup
                # cannot reset the #847 refresh TTL.
                is_stale = experiment_bar_cache_stale(
                    cache, max_age_sec=age_ceiling
                )
                # xang1234 #847: collapse phantom same-day bars on read.
                cleaned = collapse_ohlcv_bars_calendar_day(bars)
                _rewrite_collapsed_bar_cache(
                    cache,
                    cleaned,
                    before_n=len(bars),
                    preserve_mtime=prior_mtime,
                    empty_live_kept_at=kept_at,
                    # Stamp identity even when collapsing a legacy bare list
                    # (Charts write peer — basename alone ≠ identity).
                    symbol=symbol,
                )
                out[symbol] = cleaned
                if is_stale:
                    stale_refresh.append(symbol)
            else:
                missing.append(symbol)
        else:
            missing.append(symbol)

    fetch_symbols = list(dict.fromkeys([*missing, *stale_refresh]))
    # Symbols whose usable cache survived an empty or failed live refresh.
    preserved: List[str] = []
    refreshed: set[str] = set()
    if fetch_symbols:
        try:
            for symbol in fetch_symbols:
                # Bound history join (tradermonty #904/#905) — hung Yahoo ≠
                # calm empty cache; TimeoutError falls through below.
                bars = _yahoo_bars_or_none(symbol)
                if bars is None:
                    # xang1234 #847: incomplete/empty live must not wipe a
                    # usable collapsed cache (Charts empty-live peer).
                    if symbol in out:
                        preserved.append(symbol)
                        cache = DATA_DIR / f"{symbol}.json"
                        try:
                            prior_mtime = cache.stat().st_mtime
                        except OSError:
                            prior_mtime = None
                        try:
                            # Stamp envelope so #867 age GC cannot wipe
                            # empty-live preserve (mtime stays stale).
                            _write_experiment_bar_cache(
                                cache,
                                out[symbol],
                                empty_live_kept_at=_experiment_empty_live_stamp(),
                                preserve_mtime=prior_mtime,
                                symbol=symbol,
                            )
                        except OSError:
                            pass
                        continue
                    out[symbol] = _synthetic_bars(symbol)
                    continue
                cache = DATA_DIR / f"{symbol}.json"
                try:
                    # Contentful write clears empty-live stamp but keeps
                    # symbol+interval identity (Charts write peer).
                    _write_experiment_bar_cache(cache, bars, symbol=symbol)
                except OSError:
                    pass
                out[symbol] = bars
                refreshed.add(symbol)
                print(f"cached_bars: {symbol} n={len(bars)}")
        except Exception as exc:
            print(f"yfinance_fallback: {exc}")
            for symbol in fetch_symbols:
                if symbol in refreshed or symbol in preserved:
                    continue
                # Raised live (timeout) must not look like a synthetic
                # wipe when a usable collapsed cache is already in hand.
                if symbol in out:
                    preserved.append(symbol)
                    cache = DATA_DIR / f"{symbol}.json"
                    try:
                        prior_mtime = cache.stat().st_mtime
                    except OSError:
                        prior_mtime = None
                    try:
                        _write_experiment_bar_cache(
                            cache,
                            out[symbol],
                            empty_live_kept_at=_experiment_empty_live_stamp(),
                            preserve_mtime=prior_mtime,
                            symbol=symbol,
                        )
                    except OSError:
                        pass
                    continue
                out[symbol] = _synthetic_bars(symbol)
    keep_bit = experiment_keep_prior_bit(len(preserved))
    if keep_bit:
        print(f"experiment bars empty live · {keep_bit}")

    for symbol in symbols:
        if symbol not in out:
            out[symbol] = _synthetic_bars(symbol)

    return out


def compute_val_score(metrics: dict) -> float:
    """
    Single scalar for keep/revert (higher is better).

    Sharpe primary, penalize drawdown and fee burn, require some activity.

    tradermonty #700/#655 + xang1234/portfolio AI: refuse bool metrics so
    ``True→1.0`` Sharpe / ``True→1`` trade / ``True→1%`` fees cannot invent
    a keepable ``val_score`` after backtester knob refuse.
    """
    def _f(key: str, default: float = 0.0) -> float:
        raw = metrics.get(key, default) if isinstance(metrics, dict) else default
        if not _finite_signed(raw):
            return default
        return float(raw)  # type: ignore[arg-type]

    sharpe = _f("sharpe_ratio")
    dd = _f("max_drawdown")  # already in %
    ret = _f("total_return_pct")
    trades_n = coerce_nonneg_int(
        metrics.get("total_trades", 0) if isinstance(metrics, dict) else 0
    )
    trades = 0 if trades_n is None else trades_n
    fees_pct = _f("fees_pct")

    if trades < 2:
        return -100.0  # inactive strategy is a failure

    score = sharpe * 10.0 + ret * 0.05 - dd * 0.15 - fees_pct * 0.5
    return coerce_fold_score(score)


def _metrics_for_bars(bt: Backtester, data: Dict[str, List[Dict]]) -> dict:
    result = bt.backtest(data, generate_signals)
    metrics = result.calculate_metrics()
    metrics["fees_pct"] = estimate_fees_pct(result.trades)
    return metrics


def _buy_and_hold_spy(bars_by_symbol, index, portfolio):
    """All-in SPY once; hold forever (keep-gate baseline)."""
    if "SPY" not in bars_by_symbol:
        return {}
    if "SPY" in portfolio.get("positions", {}):
        return {}
    if index < 1:
        return {}
    return {"SPY": "BUY"}


def _spy_walkforward_blend(data: Dict[str, List[Dict]]) -> float:
    """SPY buy-and-hold WF blend on the same bars (live-shaped fees)."""
    bt = Backtester(
        initial_capital=INITIAL_CAPITAL,
        commission_rate=COMMISSION,
        commission_min_eur=COMMISSION_MIN_EUR,
        slippage_pct=SLIPPAGE,
        position_fraction=0.99,
        max_positions=0,
        min_hold_bars=MIN_HOLD_BARS,
    )

    def fold_score(fold_data: Dict[str, List[Dict]]) -> float:
        result = bt.backtest(fold_data, _buy_and_hold_spy)
        metrics = result.calculate_metrics()
        metrics["fees_pct"] = estimate_fees_pct(result.trades)
        # Allow single round-trip (buy-and-hold); still refuse bool meters.
        def _f(key: str, default: float = 0.0) -> float:
            raw = metrics.get(key, default)
            if not _finite_signed(raw):
                return default
            return float(raw)  # type: ignore[arg-type]

        score = (
            _f("sharpe_ratio") * 10.0
            + _f("total_return_pct") * 0.05
            - _f("max_drawdown") * 0.15
            - _f("fees_pct") * 0.5
        )
        return coerce_fold_score(score)

    wf_score, fold_scores = walk_forward_val_score(data, fold_score, n_folds=3, min_bars=80)
    worst = min(fold_scores) if fold_scores else -100.0
    blend = 0.75 * wf_score + 0.25 * worst
    return blend if blend == blend else -100.0


def run() -> int:
    t0 = time.time()
    symbols = list(DEFAULT_SYMBOLS)
    data = load_bars(symbols)

    bt = make_backtester()

    # Full-sample metrics (reporting) + walk-forward mean score (keep/revert)
    full_metrics = _metrics_for_bars(bt, data)

    def fold_score(fold_data: Dict[str, List[Dict]]) -> float:
        return compute_val_score(_metrics_for_bars(bt, fold_data))

    wf_score, fold_scores = walk_forward_val_score(data, fold_score, n_folds=3, min_bars=80)
    # Conservative blend: mean OOS, lightly penalize weak worst fold
    worst = min(fold_scores) if fold_scores else -100.0
    best_score = 0.75 * wf_score + 0.25 * worst
    if best_score != best_score:
        best_score = -100.0

    spy_wf = _spy_walkforward_blend(data)
    beats_spy = best_score > spy_wf

    elapsed = time.time() - t0
    runs = 1 + len(fold_scores)

    print("---")
    print(f"val_score:            {best_score:.6f}")
    print(f"wf_score_mean:        {wf_score:.6f}")
    print(f"wf_score_min:         {worst:.6f}")
    print(f"wf_fold_scores:       {','.join(f'{s:.4f}' for s in fold_scores)}")
    print(f"spy_wf_blend:         {spy_wf:.6f}")
    print(f"beats_buy_hold_spy_walkforward: {str(beats_spy).lower()}")
    print(f"total_return_pct:     {full_metrics['total_return_pct']:.6f}")
    print(f"max_drawdown_pct:     {full_metrics['max_drawdown']:.6f}")
    print(f"sharpe_ratio:         {full_metrics['sharpe_ratio']:.6f}")
    print(f"total_trades:         {full_metrics['total_trades']}")
    print(f"win_rate:             {full_metrics['win_rate']:.6f}")
    print(f"fees_pct:             {full_metrics.get('fees_pct', 0):.6f}")
    print(f"fee_preset:           {FEE_PRESET}")
    print(f"commission_rate:      {COMMISSION}")
    print(f"commission_min_eur:   {COMMISSION_MIN_EUR}")
    print(f"free_legs_per_month:  {FREE_LEGS_PER_MONTH}")
    print(f"max_positions:        {MAX_POSITIONS}")
    print(f"min_hold_bars:        {MIN_HOLD_BARS}")
    print(f"experiment_seconds:   {elapsed:.1f}")
    print(f"runs:                 {runs}")
    print(f"symbols:              {','.join(symbols)}")
    return 0


def _parse_cli(argv: list[str] | None = None) -> None:
    """``--help`` must not start a harness run. No-arg overnight path stays."""
    argparse.ArgumentParser(description=__doc__).parse_args(argv)


if __name__ == "__main__":
    _parse_cli()
    raise SystemExit(run())
