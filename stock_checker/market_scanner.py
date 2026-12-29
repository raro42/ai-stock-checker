#!/usr/bin/env python3

from __future__ import annotations

import re
import time
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Tuple
import pytz
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from .binance_fetcher import BinanceFetcher
from .entry_slots import STOCK_BREAKOUT_SCORE_BASE, score_sort_key
from .fetcher import StockFetcher
from .relative_strength import is_xetra_equity_symbol
from .secret_redact import redact_secrets, safe_exc_text
from .stock_universe_manager import StockUniverseManager
from .symbol_filters import filter_ranked_opportunities, is_tradeable_symbol
from .technical_indicators import (
    _finite_signed,
    _valid_close,
    _valid_volume,
    coerce_nonneg_int,
    coerce_rsi,
    coerce_score,
)

DEFAULT_TOP_CRYPTO_COUNT = 3
DEFAULT_CRYPTO_MOMENTUM_TOP_N = 10
DEFAULT_ARCHIVE_KEEP_DAYS = 7


def _coerce_top_crypto_count(
    value: object, default: int = DEFAULT_TOP_CRYPTO_COUNT
) -> int:
    """Live-major strip length, or ``default`` when bool/gap.

    tradermonty #700/#655 + xang1234/portfolio AI: ``int(True)→1`` must not
    invent a one-name crypto recommendation strip after universe scan knobs
    already refused thin breakout cycles.
    """
    n = coerce_nonneg_int(value)
    if n is None or n < 1:
        return int(default)
    return n


def _coerce_scan_top_n(
    value: object, default: int = DEFAULT_CRYPTO_MOMENTUM_TOP_N
) -> int:
    """Deep-analysis candidate count, or ``default`` when bool/gap.

    tradermonty #700/#655 + xang1234/portfolio AI: ``int(True)→1`` /
    ``min(True, n)→True`` must not invent a one-name alt deep-analysis pass.
    """
    n = coerce_nonneg_int(value)
    if n is None or n < 1:
        return int(default)
    return n


def _coerce_archive_keep_days(
    value: object, default: int = DEFAULT_ARCHIVE_KEEP_DAYS
) -> int:
    """Opportunity archive retention days, or ``default`` when bool/gap.

    tradermonty #700/#655 + xang1234/portfolio AI: ``True→1d`` must not invent
    a thin keep window that wipes the week of publish history.
    """
    n = coerce_nonneg_int(value)
    if n is None or n < 1:
        return int(default)
    return n


# Keep-newest / latest-pin share of aged archive candidates (count≠share).
ARCHIVE_PRUNE_PROTECT_SHARE_HOT_PCT = 50.0
ARCHIVE_PRUNE_PROTECT_SHARE_QUIET_PCT = 25.0
# Share Δ after protect vs removed lean (Mode A / Screener / Charts prune Δ).
ARCHIVE_PRUNE_PROTECT_VS_REMOVED_DELTA_WIDE_PP = 20.0
ARCHIVE_PRUNE_PROTECT_VS_REMOVED_DELTA_THIN_PP = 10.0


def _archive_share_pct(part: int, whole: int) -> float:
    """Count÷total share — one decimal unless a tiny nonzero would print ``0``."""
    raw = 100.0 * float(part) / float(whole)
    if raw == 0.0:
        return 0.0
    tenths = round(raw, 1)
    if tenths == 0.0:
        return raw
    return tenths


def _archive_share_print(share: float) -> str:
    """Share print — tenths so ``2/3`` cannot print whole ``67%``."""
    from stock_checker.risk_halts import format_pp

    return f"{format_pp(float(share))}%"


def _archive_tenth_pp(value: float) -> float:
    """Keep one decimal on a pp gap unless a tiny nonzero would print ``0``."""
    if value == 0.0:
        return 0.0
    tenths = round(value, 1)
    if tenths == 0.0:
        return value
    return tenths


def _archive_signed_pp_print(delta: float) -> str:
    """Signed pp print — tenths so ``-33.4`` cannot print whole ``-33``."""
    from stock_checker.risk_halts import format_pp

    shown = format_pp(float(delta))
    if float(delta) > 0:
        return f"+{shown}"
    return shown


def archive_prune_protect_share(
    removed: object = 0,
    protected: object = 0,
    candidates: object = 0,
    *,
    hot_pct: float = ARCHIVE_PRUNE_PROTECT_SHARE_HOT_PCT,
    quiet_pct: float = ARCHIVE_PRUNE_PROTECT_SHARE_QUIET_PCT,
) -> Tuple[str, bool, Optional[float], str]:
    """Protected sleeve ownership of aged opportunity-archive candidates.

    Absolute ``N removed · M protected`` hid whether keep-newest / latest-pin
    dominated the GC set (Charts/experiment prune protect share + portfolio
    AI count≠share peer). Sole-side silent; bool counts refuse. Display
    only; not a gate.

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
    pct = _archive_share_pct(prot_n, cand_n)
    shown = _archive_share_print(pct)
    try:
        hot_floor = float(hot_pct)
    except (TypeError, ValueError):
        hot_floor = float(ARCHIVE_PRUNE_PROTECT_SHARE_HOT_PCT)
    try:
        quiet_ceil = float(quiet_pct)
    except (TypeError, ValueError):
        quiet_ceil = float(ARCHIVE_PRUNE_PROTECT_SHARE_QUIET_PCT)
    if pct >= hot_floor:
        return f"protect hot · {shown}", True, pct, "hot"
    if pct <= quiet_ceil:
        return f"protect quiet · {shown}", False, pct, "quiet"
    return f"protect · {shown}", False, pct, ""


def archive_prune_removed_share(
    removed: object = 0,
    protected: object = 0,
    candidates: object = 0,
    *,
    hot_pct: float = ARCHIVE_PRUNE_PROTECT_SHARE_HOT_PCT,
    quiet_pct: float = ARCHIVE_PRUNE_PROTECT_SHARE_QUIET_PCT,
) -> Tuple[str, bool, Optional[float], str]:
    """Removed sleeve ownership of aged opportunity-archive candidates.

    Protect-% alone hid the dropped sleeve (Charts/experiment prune removed
    share + Screener unique↔dup + portfolio AI speak-both-sides). Sole-side
    silent; bool counts refuse. ``removed quiet`` warns (GC starved);
    ``removed hot`` speaks calm. Display only; not a gate.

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
    pct = _archive_share_pct(rem_n, cand_n)
    shown = _archive_share_print(pct)
    try:
        hot_floor = float(hot_pct)
    except (TypeError, ValueError):
        hot_floor = float(ARCHIVE_PRUNE_PROTECT_SHARE_HOT_PCT)
    try:
        quiet_ceil = float(quiet_pct)
    except (TypeError, ValueError):
        quiet_ceil = float(ARCHIVE_PRUNE_PROTECT_SHARE_QUIET_PCT)
    if pct >= hot_floor:
        return f"removed hot · {shown}", False, pct, "hot"
    if pct <= quiet_ceil:
        return f"removed quiet · {shown}", True, pct, "quiet"
    return f"removed · {shown}", False, pct, ""


def archive_prune_protect_vs_removed_lean(
    protect_severity: str,
    removed_severity: str,
) -> Tuple[str, bool]:
    """Lean agreement of protect vs removed share bands (display only).

    Absolute protect% + removed% hid whether severity bands agree (Charts
    ``chart_bars_prune_protect_vs_removed_lean`` / Screener unique↔dup +
    portfolio AI speak-both-sides + xang1234). Align ``hot|quiet`` /
    ``quiet|hot``; clash otherwise when a lean band spoke. Adverse
    ``hot|quiet`` align and adverse clash warn. Mid both silent. Console
    appends lean after shares. Not a new entry gate.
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


def archive_prune_protect_vs_removed_delta(
    protect_share_pct: float | int | None,
    removed_share_pct: float | int | None,
    *,
    lean_bit: str = "",
    wide_pp: float = ARCHIVE_PRUNE_PROTECT_VS_REMOVED_DELTA_WIDE_PP,
    thin_pp: float = ARCHIVE_PRUNE_PROTECT_VS_REMOVED_DELTA_THIN_PP,
) -> Tuple[Optional[float], str, str, bool]:
    """Share Δ after prune protect vs removed severity lean (display only).

    Lean alone hid ``protect% − removed%`` (Charts/experiment prune Δ /
    Mode A missing vs ready / Screener incomplete Δ + portfolio AI
    count≠spread + xang1234). Requires lean already spoke. Wide
    ≥``wide_pp`` · thin <``thin_pp`` · mid →
    ``lean vs Δ clash · lean · Δ mid`` (warn). Adverse
    ``align · hot|quiet`` + Δ wide warns; ``quiet|hot`` stays calm.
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
    raw = _archive_tenth_pp(prot - rem)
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


def archive_prune_protect_vs_removed_delta_lead(
    delta_pp: float | int | None,
    delta_severity: str,
    *,
    lean_vs_delta: str = "",
) -> str:
    """Name which sleeve owns a spoken prune protect vs removed Δ.

    When lean vs Δ already spoke with a Δ (wide|thin) and ±pp ≠ 0,
    positive ``protect% − removed%`` → ``protect``; negative → ``removed``.
    Mid-Δ clash / 0pp stay silent. Signed pp alone hid which keep-newest
    GC sleeve owns the spread (Charts/experiment prune Δ lead / Mode A
    missing vs ready / Screener incomplete Δ lead + portfolio AI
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


def archive_prune_protect_vs_removed_delta_lead_size(
    protect_share_pct: float | int | None,
    removed_share_pct: float | int | None,
    *,
    delta_lead: str = "",
) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """How many times louder owns quieter after prune protect vs removed Δ lead.

    When ``delta_lead`` already spoke (``protect|removed``) and both shares
    are known, ``Δ lead size · N×`` is louder%÷quieter%; zero quieter stays
    silent. Lead name ≠ magnitude (Charts/experiment prune / Mode A /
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


def archive_prune_bit(
    removed: object = 0,
    protected: object = 0,
    candidates: object = 0,
) -> Optional[str]:
    """Console speak for opportunity-archive age prune (display only).

    Speaks ``archive prune · N removed · M protected`` and, when both
    sleeves spoke, ``protect [hot|quiet] · N%`` + ``removed [hot|quiet] · N%``
    of aged candidates + protect vs removed lean + share Δ when a severity
    band spoke (Charts/experiment prune speak-both-sides peer; count≠share
    / count≠spread after keep-newest protect hid share). Bool counts refuse.
    """
    rem = coerce_nonneg_int(removed)
    prot = coerce_nonneg_int(protected)
    rem_n = 0 if rem is None else rem
    prot_n = 0 if prot is None else prot
    if rem_n <= 0 and prot_n <= 0:
        return None
    parts = ["archive prune"]
    if rem_n > 0:
        parts.append(f"{rem_n} removed")
    if prot_n > 0:
        parts.append(f"{prot_n} protected")
    share_bit, _, protect_pct, protect_sev = archive_prune_protect_share(
        rem_n, prot_n, candidates
    )
    if share_bit:
        parts.append(share_bit)
    rem_bit, _, rem_pct, rem_sev = archive_prune_removed_share(
        rem_n, prot_n, candidates
    )
    if rem_bit:
        parts.append(rem_bit)
    lean_bit, _ = archive_prune_protect_vs_removed_lean(protect_sev, rem_sev)
    if lean_bit:
        parts.append(lean_bit)
        delta_pp, delta_sev, lean_vs_delta, _ = (
            archive_prune_protect_vs_removed_delta(
                protect_pct, rem_pct, lean_bit=lean_bit
            )
        )
        if delta_sev and delta_pp is not None:
            parts.append(
                f"Δ {delta_sev} · {_archive_signed_pp_print(delta_pp)}pp"
            )
            if lean_vs_delta:
                parts.append(f"lean vs Δ {lean_vs_delta}")
            delta_lead = archive_prune_protect_vs_removed_delta_lead(
                delta_pp, delta_sev, lean_vs_delta=lean_vs_delta
            )
            if delta_lead:
                parts.append(f"Δ lead · {delta_lead}")
            size, louder, quieter = (
                archive_prune_protect_vs_removed_delta_lead_size(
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
                    f"{_archive_share_print(louder)} · "
                    f"{d_other} {_archive_share_print(quieter)}"
                )
        elif lean_vs_delta:
            parts.append(f"lean vs Δ {lean_vs_delta}")
    return " · ".join(parts)


def coerce_scan_price(value: object) -> Optional[float]:
    """tradermonty #655/#754: scan marks must be real finite positive (never bool)."""
    if not _valid_close(value):
        return None
    return float(value)


def format_paper_scan_last(
    value: object,
    *,
    width: int | None = None,
    decimals: int = 2,
) -> str:
    """Paper scan last in euros. Bool/gap stays ``n/a`` — never ``True→€1``."""
    px = coerce_scan_price(value)
    if px is None:
        if width is None:
            return "n/a"
        return f"{'n/a':>{int(width)}}"
    if width is None:
        return f"€{px:,.{int(decimals)}f}"
    return f"€{px:>{int(width)},.{int(decimals)}f}"


def coerce_signed_pct(value: object) -> Optional[float]:
    """Finite signed % (may be ≤0); never invent flat ``0.0`` / ``True→1.0``.

    tradermonty #798/#655 + xang1234/portfolio AI claim honesty: missing 24h%
    or pct-from-high is unavailable — do not score as flat or near-high.
    """
    if not _finite_signed(value):
        return None
    return float(value)


_CRYPTO_VOL_IN_REASONING = re.compile(
    r"([+-]?\d+(?:\.\d+)?)%\s+volatility",
    re.IGNORECASE,
)


def format_scan_vol_pct(value: object) -> Optional[str]:
    """Unsigned scan volatility — two decimals matching rec 24h ``+.2f``.

    Rec 24h already prints ``+1.84%`` while stored ETH ``3.259`` still
    rounded to ``3.3%``. Extra digits stay when two decimals would print
    ``0.00`` on a nonzero range. Exact zero stays ``0.00%``. Bool/gap
    stays unread so ``True→1.0`` cannot invent ``1.00%``.
    """
    vol = coerce_signed_pct(value)
    if vol is None:
        return None
    mag = abs(vol)
    digits = 2
    while digits < 6 and mag != 0.0 and round(mag, digits) == 0.0:
        digits += 1
    return f"{vol:.{digits}f}%"


def crypto_leader_vol_map(doc: object) -> dict[str, object]:
    """Stored crypto-leader volatility keyed by symbol. Rec rows omit it."""
    out: dict[str, object] = {}
    if not isinstance(doc, Mapping):
        return out
    rows = doc.get("crypto_leaders")
    if not isinstance(rows, list):
        return out
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        sym = str(row.get("symbol") or "").strip()
        if not sym or coerce_signed_pct(row.get("volatility")) is None:
            continue
        out[sym] = row.get("volatility")
    return out


def crypto_leader_risk_map(doc: object) -> dict[str, dict[str, object]]:
    """Stored crypto-leader ATR notes keyed by symbol. Older recs omit them."""
    out: dict[str, dict[str, object]] = {}
    if not isinstance(doc, Mapping):
        return out
    rows = doc.get("crypto_leaders")
    if not isinstance(rows, list):
        return out
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        sym = str(row.get("symbol") or "").strip()
        note = str(row.get("risk_note") or "").strip()
        if not sym or not note:
            continue
        out[sym] = {
            "risk_note": note,
            "risk_rr": row.get("risk_rr"),
            "risk_rr_ok": row.get("risk_rr_ok"),
            "risk_pct": row.get("risk_pct"),
        }
    return out


def rec_with_crypto_vol(
    row: Mapping[str, object] | None, vol_by_symbol: Mapping[str, object] | None
) -> dict[str, object]:
    """Copy leader volatility onto a crypto rec so heal can rewrite ``3.3%``."""
    if not isinstance(row, Mapping):
        return {}
    out = dict(row)
    if coerce_signed_pct(out.get("volatility")) is not None:
        return out
    klass = str(out.get("asset_class") or "").strip().casefold()
    if klass not in {"crypto", "cryptocurrency"}:
        return out
    sym = str(out.get("symbol") or "").strip()
    if vol_by_symbol and sym in vol_by_symbol:
        out["volatility"] = vol_by_symbol[sym]
    return out


def listed_fund_risk_map(doc: object) -> dict[str, dict[str, object]]:
    """Stored listed-fund risk notes keyed by symbol. Older recs omit them."""
    out: dict[str, dict[str, object]] = {}
    if not isinstance(doc, Mapping):
        return out
    rows = doc.get("listed_funds")
    if not isinstance(rows, list):
        return out
    from stock_checker.atr_risk import heal_listed_fund_missing_range_note

    for row in rows:
        if not isinstance(row, Mapping):
            continue
        sym = str(row.get("symbol") or "").strip()
        note = heal_listed_fund_missing_range_note(row.get("risk_note"), row).strip()
        if not sym or not note:
            continue
        stored = {
            "risk_note": note,
            "risk_rr": row.get("risk_rr"),
            "risk_rr_ok": row.get("risk_rr_ok"),
            "risk_pct": row.get("risk_pct"),
        }
        if row.get("day_high") is not None:
            stored["day_high"] = row.get("day_high")
        if row.get("day_low") is not None:
            stored["day_low"] = row.get("day_low")
        out[sym] = stored
    return out


def rec_with_listed_fund_risk(
    row: Mapping[str, object] | None,
    risk_by_symbol: Mapping[str, Mapping[str, object]] | None,
) -> dict[str, object]:
    """Copy sleeve risk notes onto a listed-fund rec so heal can speak them."""
    if not isinstance(row, Mapping):
        return {}
    out = dict(row)
    klass = str(out.get("asset_class") or "").strip().casefold()
    strategy = str(out.get("strategy") or "").strip().casefold()
    if klass not in {"etf", "metal", "fund"} and strategy != "fund":
        return out
    from stock_checker.atr_risk import heal_listed_fund_missing_range_note

    sym = str(out.get("symbol") or "").strip()
    stored = risk_by_symbol.get(sym) if risk_by_symbol and sym else None
    if isinstance(stored, Mapping):
        if out.get("day_high") is None and stored.get("day_high") is not None:
            out["day_high"] = stored.get("day_high")
        if out.get("day_low") is None and stored.get("day_low") is not None:
            out["day_low"] = stored.get("day_low")
        if not str(out.get("risk_note") or "").strip():
            note = str(stored.get("risk_note") or "").strip()
            if note:
                out["risk_note"] = note
                if out.get("risk_rr") is None:
                    out["risk_rr"] = stored.get("risk_rr")
                if out.get("risk_rr_ok") is None:
                    out["risk_rr_ok"] = stored.get("risk_rr_ok")
                if out.get("risk_pct") is None:
                    out["risk_pct"] = stored.get("risk_pct")
    if str(out.get("risk_note") or "").strip():
        out["risk_note"] = heal_listed_fund_missing_range_note(
            out.get("risk_note"), out
        )
    return out


def rec_with_crypto_risk(
    row: Mapping[str, object] | None,
    risk_by_symbol: Mapping[str, Mapping[str, object]] | None,
) -> dict[str, object]:
    """Copy leader ATR notes onto a crypto rec so heal can speak the stop."""
    if not isinstance(row, Mapping):
        return {}
    out = dict(row)
    if str(out.get("risk_note") or "").strip():
        return out
    klass = str(out.get("asset_class") or "").strip().casefold()
    if klass not in {"crypto", "cryptocurrency"}:
        return out
    sym = str(out.get("symbol") or "").strip()
    stored = risk_by_symbol.get(sym) if risk_by_symbol and sym else None
    if not isinstance(stored, Mapping):
        return out
    note = str(stored.get("risk_note") or "").strip()
    if not note:
        return out
    out["risk_note"] = note
    if out.get("risk_rr") is None:
        out["risk_rr"] = stored.get("risk_rr")
    if out.get("risk_rr_ok") is None:
        out["risk_rr_ok"] = stored.get("risk_rr_ok")
    if out.get("risk_pct") is None:
        out["risk_pct"] = stored.get("risk_pct")
    return out


def crypto_momentum_reasoning(
    change_24h: object, volatility: object = None, risk_note: object = None
) -> str:
    """Signed crypto rec why — never ``+-0.64%`` from a hardcoded plus.

    Crypto-leader chips already print ``-0.64% 24h``. A down day must not
    stamp a plus onto the same stored ``change_24h``. Volatility keeps two
    decimals so stored ``3.259`` cannot print ``3.3%`` beside ``+1.84%``.
    Bool/gap 24h speaks ``24h n/a``; unread vol speaks ``vol n/a``. Ideas
    chips already print the stored ATR stop while rec why hid it. Missing
    or ``risk n/a`` stays omitted. Not a gate.
    """
    chg = coerce_signed_pct(change_24h)
    chg_bit = f"{chg:+.2f}% 24h momentum" if chg is not None else "24h n/a"
    vol_fmt = format_scan_vol_pct(volatility)
    vol_bit = f"{vol_fmt} volatility" if vol_fmt is not None else "vol n/a"
    text = f"{chg_bit}, {vol_bit}"
    risk_bit = str(risk_note or "").strip()
    if risk_bit and risk_bit != "risk n/a":
        text = f"{text} · {risk_bit}"
    return text


def _stock_breakout_day_chg(row: Mapping[str, object] | None) -> Optional[float]:
    """Readable breakout 24h %; bool/gap stay unavailable (never True→+1%)."""
    if not isinstance(row, Mapping):
        return None
    for key in ("change_24h", "daily_change_pct", "change_pct"):
        chg = coerce_signed_pct(row.get(key))
        if chg is not None:
            return chg
    return None


def stock_breakout_score(pct_from_high: object) -> Optional[float]:
    """Near-high score band: ``40 + pct_from_high``. Bool/gap stay unread."""
    pct = coerce_signed_pct(pct_from_high)
    if pct is None:
        return None
    return float(STOCK_BREAKOUT_SCORE_BASE) + pct


def readable_stock_breakout_score(row: Mapping[str, object] | None) -> Optional[float]:
    """Stored breakout score, or the documented band when older JSON omitted it.

    Rec cards already print ``score 39.2`` while the sleeve JSON hid the
    band. A stored bool stays unread rather than inventing from from-high.
    """
    if not isinstance(row, Mapping):
        return None
    if "score" in row:
        return coerce_score(row.get("score"))
    return stock_breakout_score(row.get("pct_from_high"))


def stock_breakout_reasoning(
    strength: object,
    pct_from_high: object,
    change_24h: object = None,
    risk_note: object = None,
) -> str:
    """Breakout rec why — from-high plus stored 24h when readable.

    Listed-fund recs already speak ``+0.70% 24h`` while JSON stored MA
    ``1.80`` beside a from-high-only breakout why. Missing 24h stays
    omitted. Not a gate.
    """
    pct = coerce_signed_pct(pct_from_high)
    pct_bit = f"{pct:+.2f}% from 52w high" if pct is not None else "high n/a"
    label = str(strength or "").strip() or "breakout"
    text = f"{label} breakout, {pct_bit}"
    chg = coerce_signed_pct(change_24h)
    if chg is not None:
        text = f"{text} · {chg:+.2f}% 24h"
    risk_bit = str(risk_note or "").strip()
    if risk_bit and risk_bit != "risk n/a":
        text = f"{text} · {risk_bit}"
    return text


def risk_note_spoken_in(note: object, text: object) -> bool:
    """True when a stored risk note, or its display rewrite, is already on the line.

    Display heal speaks ``research tgt +20%`` / ``research R:R`` while
    JSON still stores unlabeled ``tgt +20%`` / ``R:R``. A second scan-log
    pass must not append the archived note beside the rewritten one.
    """
    bit = str(note or "").strip()
    hay = str(text or "")
    if not bit:
        return True
    if bit in hay:
        return True
    from stock_checker.atr_risk import heal_atr_risk_pct, live_stop_loss_pct

    spoken = heal_atr_risk_pct(bit).strip()
    if spoken and spoken in hay:
        return True
    # Crypto notes need the live ±10% band; scan-log lines name ETH-USD.
    if live_stop_loss_pct(text=hay) != live_stop_loss_pct(text=bit):
        crypto_spoken = heal_atr_risk_pct(
            bit, symbol="ETH-USD"
        ).strip()
        return bool(crypto_spoken) and crypto_spoken in hay
    return False


def listed_fund_reasoning(
    theme_label: object,
    change_24h: object = None,
    pct_from_high: object = None,
    risk_note: object = None,
) -> str:
    """Listed-fund rec why — 24h / from-high plus the stored risk note.

    Screener recs and listed-fund chips already print
    ``risk n/a (stop ≥ entry)`` while Overview / Ideas rec why hid it.
    Empty notes stay omitted. Not a gate.
    """
    label = str(theme_label or "").strip() or "listed"
    chg = coerce_signed_pct(change_24h)
    pct = coerce_signed_pct(pct_from_high)
    chg_bit = f"{chg:+.2f}% 24h" if chg is not None else "chg n/a"
    pct_bit = f"{pct:+.2f}% from 52w high" if pct is not None else "high n/a"
    text = f"{label} fund · {chg_bit} · {pct_bit}"
    risk_bit = str(risk_note or "").strip()
    if risk_bit:
        text = f"{text} · {risk_bit}"
    return text


def _is_listed_fund_rec(row: Mapping[str, object] | None) -> bool:
    if not isinstance(row, Mapping):
        return False
    klass = str(row.get("asset_class") or "").strip().casefold()
    strategy = str(row.get("strategy") or "").strip().casefold()
    return klass in {"etf", "metal", "fund"} or strategy == "fund"


def heal_listed_fund_rec_reasoning(row: Mapping[str, object] | None) -> str:
    """Append stored listed-fund risk notes onto archived rec why.

    Screener recs and listed-fund chips already printed
    ``risk n/a (stop ≥ entry)`` while ranked SXR8 why stayed
    ``US equity fund · +0.70% 24h · -1.67% from 52w high``. Crypto and
    breakout rows stay on their own healers. Not a gate.
    """
    if not isinstance(row, Mapping):
        return ""
    reasoning = str(row.get("reasoning") or "")
    if not _is_listed_fund_rec(row):
        return reasoning
    from stock_checker.atr_risk import (
        heal_listed_fund_missing_range_note,
        heal_listed_fund_missing_range_text,
    )

    reasoning = heal_listed_fund_missing_range_text(reasoning, row)
    note = heal_listed_fund_missing_range_note(row.get("risk_note"), row).strip()
    if not note or risk_note_spoken_in(note, reasoning):
        return reasoning
    if reasoning:
        return f"{reasoning} · {note}"
    return note


_BREAKOUT_FROM_HIGH = re.compile(
    r"(breakout,\s+[+-]?\d+(?:\.\d+)?%\s+from 52w high)"
)


def heal_breakout_rec_reasoning(row: Mapping[str, object] | None) -> str:
    """Insert stored breakout 24h into archived rec why (display only).

    Older scans stamped ``STRONG breakout, +0.00% from 52w high`` while
    JSON already stored ``change_24h``. Crypto rows stay on
    ``heal_crypto_rec_reasoning``. Not a gate.
    """
    if not isinstance(row, Mapping):
        return ""
    reasoning = str(row.get("reasoning") or "")
    klass = str(row.get("asset_class") or "").strip().casefold()
    strategy = str(row.get("strategy") or "").strip().casefold()
    if klass not in {"stock", "equity"} and strategy != "breakout":
        return reasoning
    if "24h" in reasoning:
        return reasoning
    chg = _stock_breakout_day_chg(row)
    if chg is None:
        return reasoning
    bit = f"{chg:+.2f}% 24h"
    match = _BREAKOUT_FROM_HIGH.search(reasoning)
    if match:
        return (
            reasoning[: match.end()]
            + f" · {bit}"
            + reasoning[match.end() :]
        )
    if reasoning:
        return f"{reasoning} · {bit}"
    return bit


def heal_rec_reasoning(row: Mapping[str, object] | None) -> str:
    """Heal crypto sign/vol, stock-breakout 24h, and listed-fund risk notes."""
    if not isinstance(row, Mapping):
        return ""
    healed = dict(row)
    healed["reasoning"] = heal_crypto_rec_reasoning(row)
    healed["reasoning"] = heal_breakout_rec_reasoning(healed)
    return heal_listed_fund_rec_reasoning(healed)


def heal_crypto_rec_reasoning(row: Mapping[str, object] | None) -> str:
    """Rewrite archived crypto rec why from stored 24h (display only).

    Older scans stamped ``+{change}`` so a down day printed ``+-0.64%``
    beside chips that already signed the same move. Prefer stored
    ``change_24h``; if that field is missing, drop a leading ``+-``.
    Non-crypto rows keep their reasoning. Not a gate.
    """
    if not isinstance(row, Mapping):
        return ""
    reasoning = str(row.get("reasoning") or "")
    klass = str(row.get("asset_class") or "").strip().casefold()
    if klass not in {"crypto", "cryptocurrency"}:
        return reasoning
    chg = coerce_signed_pct(row.get("change_24h"))
    if chg is None:
        if reasoning.startswith("+-"):
            return "-" + reasoning[2:]
        return reasoning
    vol = coerce_signed_pct(row.get("volatility"))
    if vol is None:
        match = _CRYPTO_VOL_IN_REASONING.search(reasoning)
        if match:
            try:
                vol = coerce_signed_pct(float(match.group(1)))
            except (TypeError, ValueError):
                vol = None
    return crypto_momentum_reasoning(chg, vol, row.get("risk_note"))


_CRYPTO_REC_VOL = re.compile(r"(\d+(?:\.\d+)?)%\s+volatility", re.IGNORECASE)
_CRYPTO_TABLE_VOL = re.compile(
    r"^(\S+\s+€\s*[\d,]+\.\d+\s+[+-]?\d+(?:\.\d+)?%\s+)[+-]?(\d+(?:\.\d+)?)(%)"
)


def heal_scan_report_crypto_vol(body: object, scan_doc: object = None) -> str:
    """Rewrite archived one-decimal crypto vol from stored leader JSON.

    Rec ``+1.84% 24h`` already kept two decimals while the same line and
    crypto table still printed ``3.3%`` / ``3.0%`` beside stored ``3.259``
    / ``2.967``. Display only — disk archives stay as written.
    """
    if isinstance(body, bool) or body is None:
        return ""
    text = str(body)
    vols = crypto_leader_vol_map(scan_doc)
    if not vols:
        return text
    rec_vol = {
        sym: fmt
        for sym, raw in vols.items()
        if (fmt := format_scan_vol_pct(raw)) is not None
    }
    if not rec_vol:
        return text
    out: list[str] = []
    in_crypto = False
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("TOP CRYPTO"):
            in_crypto = True
            out.append(raw_line)
            continue
        if in_crypto and stripped.startswith(
            ("STOCK ", "LISTED ", "TOP ", "End of Report", "SUMMARY")
        ):
            in_crypto = False
        line = raw_line
        for sym, fmt in rec_vol.items():
            if sym not in line:
                continue
            if "volatility" in line:
                line = _CRYPTO_REC_VOL.sub(f"{fmt} volatility", line, count=1)
            elif in_crypto:
                line = _CRYPTO_TABLE_VOL.sub(rf"\g<1>{fmt}", line, count=1)
            break
        out.append(line)
    rebuilt = "\n".join(out)
    if text.endswith("\n"):
        rebuilt += "\n"
    return rebuilt


_BREAKOUT_TABLE_ROW = re.compile(
    r"^(?P<pre>\s*\S+\s+.+?\s+(?:€\s*[\d,]+\.\d+|n/a)\s+)"
    r"(?:(?P<chg>[+-]?\d+(?:\.\d+)?%|n/a)\s+)?"
    r"(?P<high>[+-]?\d+(?:\.\d+)?%|n/a)"
    r"(?P<rest>\s+\S.*)$"
)


def stock_breakout_24h_map(scan_doc: object) -> dict[str, float]:
    """Symbol → readable breakout 24h from a scan JSON twin."""
    if not isinstance(scan_doc, Mapping):
        return {}
    out: dict[str, float] = {}
    for key in ("stock_breakouts", "recommendations"):
        rows = scan_doc.get(key)
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, Mapping):
                continue
            klass = str(row.get("asset_class") or "").strip().casefold()
            strategy = str(row.get("strategy") or "").strip().casefold()
            if key == "recommendations" and klass not in {
                "stock",
                "equity",
            } and strategy != "breakout":
                continue
            chg = _stock_breakout_day_chg(row)
            sym = str(row.get("symbol") or "").strip().upper()
            if chg is None or not sym:
                continue
            out.setdefault(sym, chg)
    return out


def heal_scan_report_breakout_24h(body: object, scan_doc: object = None) -> str:
    """Speak stored breakout 24h on archived rec why and the stock table.

    Rec JSON already stored MA ``1.80`` while the from-high-only why and
    stock table hid the day move listed funds already printed. Display
    only — disk archives stay as written.
    """
    if isinstance(body, bool) or body is None:
        return ""
    text = str(body)
    chg_map = stock_breakout_24h_map(scan_doc)
    rec_rows: dict[str, Mapping[str, object]] = {}
    if isinstance(scan_doc, Mapping) and isinstance(
        scan_doc.get("recommendations"), list
    ):
        for row in scan_doc["recommendations"]:
            if isinstance(row, Mapping) and row.get("symbol"):
                rec_rows[str(row.get("symbol")).strip().upper()] = row
    out: list[str] = []
    in_recs = False
    in_stocks = False
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("TOP RECOMMENDATIONS"):
            in_recs = True
            in_stocks = False
            out.append(raw_line)
            continue
        if stripped.startswith("STOCK BREAKOUTS"):
            in_recs = False
            in_stocks = True
            out.append(raw_line)
            continue
        if stripped.startswith(
            ("TOP CRYPTO", "LISTED ", "End of Report", "SUMMARY")
        ):
            in_recs = False
            in_stocks = False
        line = raw_line
        if in_recs and stripped and not stripped.startswith(
            ("Rank", "-", "=")
        ):
            parts = stripped.split()
            sym = parts[1].upper() if len(parts) > 1 else ""
            row = rec_rows.get(sym)
            if row is not None:
                healed = heal_breakout_rec_reasoning(row)
                old = str(row.get("reasoning") or "")
                if old and old in line and healed != old:
                    line = line.replace(old, healed, 1)
            elif chg_map and "24h" not in line:
                chg = chg_map.get(sym)
                match = _BREAKOUT_FROM_HIGH.search(line)
                if chg is not None and match:
                    line = (
                        line[: match.end()]
                        + f" · {chg:+.2f}% 24h"
                        + line[match.end() :]
                    )
        elif (
            in_stocks
            and chg_map
            and stripped.startswith("Symbol")
            and "24h%" not in stripped
        ):
            line = (
                f"{'Symbol':<10} {'Sector':<20} {'Price':<12} {'24h%':<10} "
                f"{'From High':<12} {'Strength'}"
            )
        elif in_stocks and chg_map and stripped and not stripped.startswith(
            ("-", "=")
        ):
            match = _BREAKOUT_TABLE_ROW.match(line)
            if match:
                sym = stripped.split()[0].upper()
                chg = chg_map.get(sym)
                chg_bit = f"{chg:>+9.2f}%" if chg is not None else f"{'n/a':>10}"
                high = match.group("high")
                high_bit = f"{high:>11}"
                line = (
                    f"{match.group('pre').rstrip()} {chg_bit} "
                    f"{high_bit}{match.group('rest')}"
                )
        out.append(line)
    rebuilt = "\n".join(out)
    if text.endswith("\n"):
        rebuilt += "\n"
    return rebuilt


def stock_breakout_score_map(scan_doc: object) -> dict[str, Optional[float]]:
    """Symbol → readable breakout score from a scan JSON twin."""
    if not isinstance(scan_doc, Mapping):
        return {}
    out: dict[str, Optional[float]] = {}
    rows = scan_doc.get("stock_breakouts")
    if isinstance(rows, list):
        for row in rows:
            if not isinstance(row, Mapping):
                continue
            sym = str(row.get("symbol") or "").strip().upper()
            if not sym:
                continue
            out.setdefault(sym, readable_stock_breakout_score(row))
    recs = scan_doc.get("recommendations")
    if isinstance(recs, list):
        for row in recs:
            if not isinstance(row, Mapping):
                continue
            klass = str(row.get("asset_class") or "").strip().casefold()
            strategy = str(row.get("strategy") or "").strip().casefold()
            if klass not in {"stock", "equity"} and strategy != "breakout":
                continue
            sym = str(row.get("symbol") or "").strip().upper()
            if not sym or sym in out:
                continue
            out[sym] = coerce_score(row.get("score"))
    return out


def heal_scan_report_breakout_score(body: object, scan_doc: object = None) -> str:
    """Speak rec / JSON breakout scores on an archived stock table.

    Rec cards already print ``score 39.2`` while the stock table stayed
    Strength-only beside listed-fund ``28.4``. Display only — disk
    archives stay as written.
    """
    if isinstance(body, bool) or body is None:
        return ""
    text = str(body)
    score_map = stock_breakout_score_map(scan_doc)
    if not score_map:
        return text
    out: list[str] = []
    in_stocks = False
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("STOCK BREAKOUTS"):
            in_stocks = True
            out.append(raw_line)
            continue
        if stripped.startswith(
            ("TOP CRYPTO", "LISTED ", "End of Report", "SUMMARY", "TOP RECOMMENDATIONS")
        ):
            in_stocks = False
        line = raw_line
        if in_stocks and stripped.startswith("Symbol") and "Score" not in stripped:
            line = (
                f"{'Symbol':<10} {'Sector':<20} {'Price':<12} {'24h%':<10} "
                f"{'From High':<12} {'Strength':<10} {'Score'}"
            )
        elif in_stocks and stripped and not stripped.startswith(("-", "=", "Symbol")):
            match = _BREAKOUT_TABLE_ROW.match(line)
            if match:
                sym = stripped.split()[0].upper()
                if sym in score_map:
                    sc = score_map[sym]
                    score_bit = f"{sc:>8.1f}" if sc is not None else f"{'n/a':>8}"
                    rest = match.group("rest").strip()
                    tokens = rest.split()
                    strength = tokens[0] if tokens else ""
                    # Keep a trailing Risk note the score rewrite would drop.
                    tail = ""
                    if len(tokens) >= 2:
                        score_tok = tokens[1]
                        if score_tok.replace(".", "", 1).isdigit() or score_tok == "n/a":
                            extra = tokens[2:]
                        else:
                            extra = tokens[1:]
                        if extra:
                            tail = "  " + " ".join(extra)
                    high = match.group("high")
                    high_bit = f"{high:>11}"
                    chg = match.group("chg")
                    chg_bit = (
                        f"{chg:>10}" if chg is not None else f"{'n/a':>10}"
                    )
                    line = (
                        f"{match.group('pre').rstrip()} {chg_bit} "
                        f"{high_bit} {strength:<10} {score_bit}{tail}"
                    )
        out.append(line)
    rebuilt = "\n".join(out)
    if text.endswith("\n"):
        rebuilt += "\n"
    return rebuilt


def heal_scan_report_crypto_atr(body: object, scan_doc: object = None) -> str:
    """Speak stored crypto ATR stops on archived rec why.

    Ideas crypto-leader chips already printed ``stop atr €1,474.99`` while
    ranked ETH rec why stayed ``+0.42% 24h momentum, 3.26% volatility``.
    Display only — disk archives stay as written.
    """
    if isinstance(body, bool) or body is None:
        return ""
    text = str(body)
    risk_map = crypto_leader_risk_map(scan_doc)
    rec_rows: dict[str, Mapping[str, object]] = {}
    if isinstance(scan_doc, Mapping) and isinstance(
        scan_doc.get("recommendations"), list
    ):
        for row in scan_doc["recommendations"]:
            if isinstance(row, Mapping) and row.get("symbol"):
                rec_rows[str(row.get("symbol")).strip().upper()] = row
    out: list[str] = []
    in_recs = False
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("TOP RECOMMENDATIONS"):
            in_recs = True
            out.append(raw_line)
            continue
        if stripped.startswith(
            ("TOP CRYPTO", "STOCK BREAKOUTS", "LISTED ", "End of Report", "SUMMARY")
        ):
            in_recs = False
        line = raw_line
        if in_recs and stripped and not stripped.startswith(("Rank", "-", "=")):
            parts = stripped.split()
            sym = parts[1].upper() if len(parts) > 1 else ""
            row = rec_rows.get(sym)
            if row is not None:
                healed_row = rec_with_crypto_risk(row, risk_map)
                klass = str(healed_row.get("asset_class") or "").strip().casefold()
                if klass in {"crypto", "cryptocurrency"}:
                    healed = heal_crypto_rec_reasoning(healed_row)
                    old = str(row.get("reasoning") or "")
                    if old and old in line and healed != old:
                        line = line.replace(old, healed, 1)
                    elif healed and "24h momentum" in line and healed not in line:
                        # Older why already healed vol/sign; still insert the stop.
                        vol_why = crypto_momentum_reasoning(
                            healed_row.get("change_24h"),
                            healed_row.get("volatility"),
                        )
                        if vol_why in line and healed.startswith(vol_why):
                            line = line.replace(vol_why, healed, 1)
        out.append(line)
    rebuilt = "\n".join(out)
    if text.endswith("\n"):
        rebuilt += "\n"
    return rebuilt


def heal_scan_report_listed_fund_risk(
    body: object, scan_doc: object = None
) -> str:
    """Speak stored listed-fund risk notes on archived rec why.

    Screener recs and listed-fund chips already printed
    ``risk n/a (stop ≥ entry)`` while ranked SXR8 why hid the note.
    Display only — disk archives stay as written.
    """
    if isinstance(body, bool) or body is None:
        return ""
    text = str(body)
    risk_map = listed_fund_risk_map(scan_doc)
    rec_rows: dict[str, Mapping[str, object]] = {}
    if isinstance(scan_doc, Mapping) and isinstance(
        scan_doc.get("recommendations"), list
    ):
        for row in scan_doc["recommendations"]:
            if isinstance(row, Mapping) and row.get("symbol"):
                rec_rows[str(row.get("symbol")).strip().upper()] = row
    out: list[str] = []
    in_recs = False
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("TOP RECOMMENDATIONS"):
            in_recs = True
            out.append(raw_line)
            continue
        if stripped.startswith(
            ("TOP CRYPTO", "STOCK BREAKOUTS", "LISTED ", "End of Report", "SUMMARY")
        ):
            in_recs = False
        line = raw_line
        if in_recs and stripped and not stripped.startswith(("Rank", "-", "=")):
            parts = stripped.split()
            sym = parts[1].upper() if len(parts) > 1 else ""
            row = rec_rows.get(sym)
            if row is not None:
                healed_row = rec_with_listed_fund_risk(row, risk_map)
                if _is_listed_fund_rec(healed_row):
                    healed = heal_listed_fund_rec_reasoning(healed_row)
                    old = str(row.get("reasoning") or "")
                    if old and old in line and healed != old:
                        line = line.replace(old, healed, 1)
        out.append(line)
    rebuilt = "\n".join(out)
    if text.endswith("\n"):
        rebuilt += "\n"
    return rebuilt


def stock_breakout_risk_map(doc: object) -> dict[str, str]:
    """Stored breakout risk notes keyed by symbol. Older rows omit them."""
    from stock_checker.listed_funds import report_risk_note

    out: dict[str, str] = {}
    if not isinstance(doc, Mapping):
        return out
    for key in ("stock_breakouts", "recommendations"):
        rows = doc.get(key)
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, Mapping):
                continue
            klass = str(row.get("asset_class") or "").strip().casefold()
            strategy = str(row.get("strategy") or "").strip().casefold()
            if key == "recommendations" and klass not in {
                "stock",
                "equity",
            } and strategy != "breakout":
                continue
            sym = str(row.get("symbol") or "").strip().upper()
            note = report_risk_note(row.get("risk_note"))
            if not sym or not note or sym in out:
                continue
            out[sym] = note
    return out


def heal_scan_report_sleeve_table_risk(
    body: object, scan_doc: object = None
) -> str:
    """Speak stored sleeve risk notes on archived scan tables.

    Rec cards and chips already printed ``stop atr €1,424.11`` /
    ``risk n/a (stop ≥ entry)`` while crypto, breakout, and listed-fund
    tables hid those JSON notes. Display only — disk archives stay as
    written.
    """
    if isinstance(body, bool) or body is None:
        return ""
    text = str(body)
    from stock_checker.listed_funds import report_risk_note

    crypto_notes = {
        sym: report_risk_note(row.get("risk_note"))
        for sym, row in crypto_leader_risk_map(scan_doc).items()
    }
    crypto_notes = {sym: note for sym, note in crypto_notes.items() if note}
    fund_notes = {
        sym: report_risk_note(row.get("risk_note"), listed_fund=True)
        for sym, row in listed_fund_risk_map(scan_doc).items()
    }
    fund_notes = {sym: note for sym, note in fund_notes.items() if note}
    stock_notes = stock_breakout_risk_map(scan_doc)
    if not crypto_notes and not fund_notes and not stock_notes:
        return text
    out: list[str] = []
    section = ""
    notes: dict[str, str] = {}
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("TOP CRYPTO"):
            section = "crypto"
            notes = crypto_notes
            out.append(raw_line)
            continue
        if stripped.startswith("STOCK BREAKOUTS"):
            section = "stocks"
            notes = stock_notes
            out.append(raw_line)
            continue
        if stripped.startswith("LISTED "):
            section = "funds"
            notes = fund_notes
            out.append(raw_line)
            continue
        if stripped.startswith(
            ("TOP ", "STOCK ", "LISTED ", "End of Report", "SUMMARY")
        ):
            section = ""
            notes = {}
        line = raw_line
        if section and notes and stripped.startswith("Symbol") and "Risk" not in stripped:
            line = f"{raw_line.rstrip()}  Risk"
        elif (
            section
            and notes
            and stripped
            and not stripped.startswith(("-", "=", "Symbol"))
        ):
            sym = stripped.split()[0].upper()
            note = notes.get(sym, "")
            if note and not risk_note_spoken_in(note, line):
                line = f"{line.rstrip()}  {note}"
        out.append(line)
    rebuilt = "\n".join(out)
    if text.endswith("\n"):
        rebuilt += "\n"
    return rebuilt


def heal_scan_report_listed_fund_missing_range(
    body: object, scan_doc: object = None
) -> str:
    """Rewrite archived fund ``stop ≥ entry`` notes that had no day tape.

    Live listed funds already stay ``risk n/a`` when the day range is
    missing. Older scan-log reports still stamp ``stop ≥ entry`` from
    that missing side. A stored day range keeps a computed stop at entry.
    Display only — disk archives stay as written.
    """
    if isinstance(body, bool) or body is None:
        return ""
    text = str(body)
    from stock_checker.atr_risk import heal_listed_fund_missing_range_text

    rows: dict[str, Mapping[str, object]] = {}
    if isinstance(scan_doc, Mapping):
        for key in ("listed_funds", "recommendations"):
            raw_rows = scan_doc.get(key)
            if not isinstance(raw_rows, list):
                continue
            for row in raw_rows:
                if not isinstance(row, Mapping) or not row.get("symbol"):
                    continue
                if key == "recommendations" and not _is_listed_fund_rec(row):
                    continue
                sym = str(row.get("symbol")).strip().upper()
                if sym and sym not in rows:
                    rows[sym] = row
    out: list[str] = []
    section = ""
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("TOP RECOMMENDATIONS"):
            section = "recs"
            out.append(raw_line)
            continue
        if stripped.startswith("LISTED "):
            section = "funds"
            out.append(raw_line)
            continue
        if stripped.startswith(
            ("TOP CRYPTO", "STOCK BREAKOUTS", "LISTED ", "End of Report", "SUMMARY")
        ):
            section = ""
        line = raw_line
        if section and stripped and not stripped.startswith(("Rank", "-", "=", "Symbol")):
            parts = stripped.split()
            sym = ""
            if section == "recs" and len(parts) > 1:
                klass = parts[2].casefold() if len(parts) > 2 else ""
                strategy = parts[3].casefold() if len(parts) > 3 else ""
                if klass in {"etf", "metal", "fund"} or strategy == "fund":
                    sym = parts[1].upper()
            elif section == "funds":
                sym = parts[0].upper()
            if sym:
                line = heal_listed_fund_missing_range_text(line, rows.get(sym))
        out.append(line)
    rebuilt = "\n".join(out)
    if text.endswith("\n"):
        rebuilt += "\n"
    return rebuilt


def pct_from_high_sort_key(row: Mapping[str, object]) -> float:
    """Readable near-high % first; bool/gap/NaN sort last (never invent True→1%).

    Stock breakout proximity used to bare-sort ``pct_from_high`` — ``True``
    ranks as +1% and steals the top-3 sleeve from honest −5..0 near-highs
    (parity with ``score_sort_key`` / crypto pre-deep coerce). staskh
    unlisted-strike skip-quietly adapted as unreadable → last, not invented.
    """
    pct = coerce_signed_pct(row.get("pct_from_high"))
    return pct if pct is not None else float("-inf")


def stock_near_high(pct_from_high: object) -> bool:
    """True when pct-from-high is readable and within the 5% breakout band.

    xang1234 breadth: missing/bool % is not near-high. A tautological
    ``pct <= 5`` recount of an already-filtered breakout list is not a
    scan-list near-high share.
    """
    pct = coerce_signed_pct(pct_from_high)
    return pct is not None and pct >= -5.0


def stock_pulse_side(day_chg: object) -> Optional[str]:
    """Scan-batch A/D bucket: ``up`` / ``down`` / ``flat``, or None when % unavailable.

    xang1234 breadth + tradermonty #798/#655: bool/gap/NaN must not inflate
    ``stock_scan_n`` as invented flat (that silently boosts advance/decline).
    """
    pct = coerce_signed_pct(day_chg)
    if pct is None:
        return None
    if pct > 0:
        return "up"
    if pct < 0:
        return "down"
    return "flat"


def breakout_from_high(
    price: object, high_52w: object
) -> Optional[Tuple[float, float, float]]:
    """Return ``(price, high_52w, pct_from_high)`` or None when either mark is unusable.

    tradermonty #936 + xang1234/portfolio AI: a print above the claimed 52w high
    is a post-breakout / stale-high pair — never invent ``+N% from high`` (you
    cannot sit above a true high). Heal the high to the print and speak at-high
    ``0%`` so breakout detection still fires without a dishonest depth claim.
    """
    px = coerce_scan_price(price)
    hi = coerce_scan_price(high_52w)
    if px is None or hi is None:
        return None
    if px > hi:
        hi = px
    return px, hi, ((px - hi) / hi) * 100.0


def day_range_pct(high: object, low: object) -> Optional[float]:
    """Return ``((high-low)/low)*100`` or None when day OHLC is unusable.

    xang1234/portfolio AI + tradermonty #798/#655: missing/bool/gap high·low
    must not fall back to last print and invent flat ``0%`` day-range vol.
    Real flat days (high==low) stay ``0.0``.
    """
    hi = coerce_scan_price(high)
    lo = coerce_scan_price(low)
    if hi is None or lo is None or lo > hi:
        return None
    return ((hi - lo) / lo) * 100.0


def crypto_rsi_display(rsi: object) -> str:
    """Console RSI column, or ``N/A`` when null/bool/out-of-band.

    tradermonty #963 + #655 + xang1234/portfolio AI: optional RSI stays
    unknown — never ``.get('rsi', 0)`` / ``True→1.0`` invent. Genuine in-band
    ``0.0`` still speaks. Display only; scoring already uses ``coerce_rsi``.
    """
    v = coerce_rsi(rsi)
    if v is None:
        return "  N/A"
    return f"{v:>5.1f}"


def crypto_macd_hist_display(macd: object) -> str:
    """Console MACD histogram column, or ``N/A`` when missing/invalid.

    tradermonty #963 + #655 + xang1234/portfolio AI: null hist stays unknown
    (not ``.get('histogram', 0)``); non-dict ``macd`` must not
    ``'histogram' in True`` TypeError-abort the ranked print loop so other
    candidates still speak. Genuine ``0.0`` still speaks.
    """
    if not isinstance(macd, Mapping):
        return "    N/A"
    hist = macd.get("histogram")
    if not _finite_signed(hist):
        return "    N/A"
    return f"{float(hist):>7.2f}"  # type: ignore[arg-type]


def _quote_volume_usdt(data: Mapping[str, object], price: float) -> Optional[float]:
    """USDT quote volume, or base×price; None when unreadable (never ``True→$1``)."""
    raw_usdt = data.get("volume_usdt")
    if _valid_volume(raw_usdt):
        return float(raw_usdt)  # type: ignore[arg-type]
    raw_base = data.get("volume_24h")
    if _valid_volume(raw_base):
        return float(raw_base) * price  # type: ignore[arg-type]
    return None


def liquidity_deep_fields(
    liquidity: Optional[Mapping[str, object]],
) -> Dict[str, object]:
    """Order-book deep fields, or gap markers when the book is unreadable.

    tradermonty #896/#892 + xang1234/portfolio AI after breakout miss→None:
    a failed/empty depth check must not invent ``liquidity_score=0`` /
    ``spread_pct=999`` as a measured dead book. ``tradeable=False`` stays
    fail-closed (unknown book ≠ safe to size).
    """
    if liquidity:
        return {
            "liquidity_score": liquidity.get("liquidity_score"),
            "spread_pct": liquidity.get("spread_pct"),
            "tradeable": bool(liquidity.get("tradeable")),
        }
    return {
        "liquidity_score": None,
        "spread_pct": None,
        "tradeable": False,
    }


def pressure_deep_fields(
    pressure: Optional[Mapping[str, object]],
) -> Dict[str, object]:
    """Buy/sell pressure deep fields, or gap markers when trades are unreadable.

    tradermonty #896/#892 + xang1234/portfolio AI: miss must not invent a
    balanced ``buy_ratio=0.5`` / flat ``pressure_score=0`` / zero volumes as
    a measured neutral tape.
    """
    if pressure:
        return {
            "buy_ratio": pressure.get("buy_ratio"),
            "pressure_score": pressure.get("pressure_score"),
            "buy_volume": pressure.get("buy_volume"),
            "sell_volume": pressure.get("sell_volume"),
        }
    return {
        "buy_ratio": None,
        "pressure_score": None,
        "buy_volume": None,
        "sell_volume": None,
    }


def _crypto_readable_score(crypto: Mapping[str, object]) -> Optional[float]:
    """Readable final_score, else ticker score; never invent flat 0 from gaps."""
    fs = coerce_score(crypto.get("final_score"))
    if fs is not None:
        return fs
    return coerce_score(crypto.get("score"))


def _crypto_rank_score(crypto: Mapping[str, object]) -> float:
    """Sort key: readable score first; missing sorts last (never invent 0)."""
    sc = _crypto_readable_score(crypto)
    return sc if sc is not None else float("-inf")


def finalize_crypto_momentum_score(crypto: Mapping[str, object]) -> Optional[float]:
    """Ticker score + deep-analysis bonuses; refuse bool/NaN invent.

    tradermonty #700/#655 + xang1234/portfolio AI after ``rank_crypto_from_ticker``:
    ``True * 0.3`` breakout · ``True * 0.2`` liquidity · ``True < 40`` RSI
    oversold · ``True > 0.1`` MACD bullish must not invent ``final_score``.
    Unreadable sleeves contribute 0 (fail-open; do not invent a bonus).

    tradermonty #900 hedge-ratio sizing: missing/bool base with no fired deep
    bonuses → ``None`` (never invent calm ``final_score=0`` like equal-dollar
    legs when beta is unreadable). Real ticker ``score=0`` still returns 0.
    """
    raw_score = crypto.get("score")
    has_base = _finite_signed(raw_score)
    base = float(raw_score) if has_base else 0.0  # type: ignore[arg-type]

    brk = crypto.get("breakout_score")
    if _finite_signed(brk):
        base += float(brk) * 0.3  # type: ignore[arg-type]

    liq = crypto.get("liquidity_score")
    if _finite_signed(liq):
        base += float(liq) * 0.2  # type: ignore[arg-type]

    rsi_bonus = 0
    rsi_v = coerce_rsi(crypto.get("rsi"))
    if rsi_v is not None:
        if rsi_v < 40:
            rsi_bonus = 5
        elif rsi_v > 70:
            rsi_bonus = -5

    macd_bonus = 0
    macd = crypto.get("macd")
    if isinstance(macd, Mapping):
        hist = macd.get("histogram")
        if _finite_signed(hist):
            h = float(hist)  # type: ignore[arg-type]
            if h > 0.1:
                macd_bonus = 3
            elif h < -0.1:
                macd_bonus = -3

    pressure_bonus = 0
    ps = crypto.get("pressure_score")
    if _finite_signed(ps):
        p = float(ps)  # type: ignore[arg-type]
        if p > 30:
            pressure_bonus = 3
        elif p < -30:
            pressure_bonus = -3

    total = base + rsi_bonus + macd_bonus + pressure_bonus
    if not has_base and total == 0.0:
        return None
    return total


def rank_crypto_from_ticker(
    *,
    yf_symbol: str,
    binance_symbol: str,
    data: Mapping[str, object],
) -> Optional[Dict]:
    """Score one Binance 24hr row, or None when marks/%/range/volume invent.

    tradermonty #700/#655 + xang1234/portfolio AI after ticker coerce: missing
    ``change_24h`` / high·low / volume must not invent momentum or vol scores
    via ``None`` arithmetic or ``float(True)`` leftovers. Live majors already
    skip unreadable fields — full-universe momentum rank was still open.
    """
    price = coerce_scan_price(data.get("current_price"))
    change_24h = coerce_signed_pct(data.get("change_24h"))
    vol_range = day_range_pct(data.get("high_24h"), data.get("low_24h"))
    if price is None or change_24h is None or vol_range is None:
        return None
    volume_usdt = _quote_volume_usdt(data, price)
    if volume_usdt is None:
        return None
    # Keep None — ``else 0.0`` invents a dead base-volume tape when only
    # quoteVolume is readable (parity with trade_count / liquidity miss→None).
    vol_raw = data.get("volume_24h")
    volume_24h = (
        float(vol_raw)  # type: ignore[arg-type]
        if _valid_volume(vol_raw)
        else None
    )
    volatility_score = min(vol_range * 0.5, 20)  # Cap at +20 points
    volume_score = min(volume_usdt / 10_000_000, 10)  # $10M = 1 point
    total_score = change_24h + volatility_score + volume_score
    return {
        "symbol": yf_symbol,
        "binance_symbol": binance_symbol,
        "price": price,
        "change_24h": change_24h,
        "volume_24h": volume_24h,
        "volume_usdt": volume_usdt,
        "volatility": vol_range,
        "score": total_score,
    }


class MarketScanner:
    """
    Advanced market scanner to identify top performers and opportunities.

    Analyzes:
    - Momentum leaders (top gainers)
    - Volume spikes (unusual activity)
    - Breakouts (52-week highs with momentum)
    - Value plays (deep pullbacks with strong fundamentals)
    - Sector rotation (which sectors are hot)
    """

    def __init__(
        self,
        top_crypto_count: int = DEFAULT_TOP_CRYPTO_COUNT,
        data_dir: str = "/data",
    ):
        self.binance = BinanceFetcher()
        self.stock_fetcher = StockFetcher()
        # Universe batch knobs already refuse bool; scanner strip was still open.
        self.top_crypto_count = _coerce_top_crypto_count(top_crypto_count)
        self.data_dir = str(data_dir or "/data")

        # Import CoinMarketCap fetcher
        try:
            from .coinmarketcap_fetcher import CoinMarketCapFetcher
            self.cmc = CoinMarketCapFetcher()
        except ImportError:
            self.cmc = None
            print("⚠️  CoinMarketCap fetcher not available")

        # Comprehensive watchlists
        self.crypto_universe = [
            'BTCUSDT', 'ETHUSDT', 'BNBUSDT', 'SOLUSDT', 'XRPUSDT',
            'ADAUSDT', 'DOGEUSDT', 'AVAXUSDT', 'DOTUSDT', 'MATICUSDT',
            'LINKUSDT', 'UNIUSDT', 'LTCUSDT', 'ATOMUSDT', 'NEARUSDT'
        ]

        # Initialize persistent stock universe manager
        self.universe_manager = StockUniverseManager(data_dir=self.data_dir)
        
        # Initialize persistence for symbol tracking
        from .persistence import DataPersistence
        self.persistence = DataPersistence(data_dir=self.data_dir)
        self._last_stock_scan_pulse: dict = {}

    def is_weekend(self) -> bool:
        """
        Check if it's currently a weekend (Saturday or Sunday).
        
        Returns:
            True if it's Saturday or Sunday, False otherwise
        """
        try:
            from .market_hours import is_us_weekend

            return is_us_weekend()
        except Exception as e:
            print(f"⚠️  Weekend detection failed: {safe_exc_text(e)}, assuming not weekend")
            return False

    def is_market_closed(self) -> bool:
        """
        US cash session closed? (9:30–16:00 America/New_York, Mon–Fri).

        For per-symbol hours (German .DE uses Xetra), use
        ``is_symbol_session_closed``.
        """
        try:
            from .market_hours import is_us_cash_session_closed

            return is_us_cash_session_closed()
        except Exception as e:
            print(f"⚠️  Market hours detection failed: {safe_exc_text(e)}, assuming market might be open")
            return False

    def is_symbol_session_closed(self, symbol: str) -> bool:
        """True when this equity should not open a new paper trade for hours."""
        try:
            from .market_hours import is_equity_session_closed

            return is_equity_session_closed(symbol)
        except Exception as e:
            print(f"⚠️  Symbol session detection failed for {symbol}: {safe_exc_text(e)}")
            return self.is_market_closed()

    def scan_crypto_momentum(
        self, top_n: int = DEFAULT_CRYPTO_MOMENTUM_TOP_N
    ) -> List[Dict]:
        """
        Scan crypto market for top momentum plays.

        Returns:
            List of top cryptos ranked by:
            - 24h % change (primary)
            - Volume surge
            - Volatility (opportunity)
        """
        top_n = _coerce_scan_top_n(top_n)
        import sys

        print(f"\n{'='*70}")
        print(f"🔍  CRYPTO MARKET SCAN - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"{'='*70}")

        # Show CoinMarketCap top gainers/losers first
        if self.cmc:
            print(f"\n📊 CoinMarketCap Top Movers:")
            movers = self.cmc.get_top_movers()

            if movers.get('gainers'):
                print(f"\n🚀 TOP GAINERS:")
                print(f"{'Symbol':<10} {'Price':<15} {'24h%':<10}")
                print(f"{'-'*35}")
                for coin in movers['gainers'][:5]:
                    print(f"{coin['symbol']:<10} ${coin['price']:<14,.4f} {coin['change_24h']:>8.2f}%")

            if movers.get('losers'):
                print(f"\n📉 TOP LOSERS:")
                print(f"{'Symbol':<10} {'Price':<15} {'24h%':<10}")
                print(f"{'-'*35}")
                for coin in movers['losers'][:5]:
                    print(f"{coin['symbol']:<10} ${coin['price']:<14,.4f} {coin['change_24h']:>8.2f}%")

            sys.stdout.flush()

        # Scan ALL Binance pairs (not just watchlist)
        print(f"\n📋 Scanning ALL Binance USDT pairs (min volume: $25M)...")
        sys.stdout.flush()
        prices = self.binance.get_all_tickers(min_volume_usdt=25000000)

        if not prices:
            print("❌ Failed to fetch crypto data")
            return []

        print(f"   Found {len(prices)} liquid trading pairs")
        sys.stdout.flush()
        
        # Track all scanned crypto symbols
        crypto_symbols = [symbol.replace('USDT', '-USD') for symbol in prices.keys()]
        self.persistence.track_scanned_symbols_batch(crypto_symbols, "crypto")

        # Calculate scores (skip stables, leveraged tokens, noise, unreadable marks)
        ranked = []
        skipped = 0
        skipped_unreadable = 0
        for symbol, data in prices.items():
            yf_symbol = symbol.replace('USDT', '-USD')
            if not is_tradeable_symbol(yf_symbol):
                skipped += 1
                continue
            row = rank_crypto_from_ticker(
                yf_symbol=yf_symbol,
                binance_symbol=symbol,
                data=data if isinstance(data, Mapping) else {},
            )
            if row is None:
                skipped_unreadable += 1
                continue
            ranked.append(row)

        # Sort by score — coerce key (parity with post-deep re-sort). Never
        # bare x['score']: True→1.0 / missing invents deep-analysis top-N.
        ranked.sort(key=_crypto_rank_score, reverse=True)
        if skipped:
            print(f"   Filtered out {skipped} non-tradeable symbols (stables/leveraged/noise)")
        if skipped_unreadable:
            print(
                f"   Skipped {skipped_unreadable} pairs with unreadable "
                f"24h%/range/volume (no invent)"
            )

        # Enhance top candidates with breakout & liquidity analysis
        print(f"\n🔬 Deep analysis on top {min(top_n, len(ranked))} candidates...")
        sys.stdout.flush()

        for crypto in ranked[:top_n]:
            symbol = crypto['binance_symbol']

            # Breakout analysis — miss/gap → None (never invent score 0 / flat 0% surge)
            breakout = self.binance.analyze_breakout(symbol)
            if breakout:
                crypto['breakout_score'] = breakout.get('breakout_score')
                crypto['is_higher_high'] = breakout.get('is_higher_high')
                # tradermonty #896/#892: bare .get(..., 0) invented flat surge
                crypto['volume_surge_pct'] = breakout.get('volume_surge_pct')
            else:
                crypto['breakout_score'] = None
                crypto['is_higher_high'] = None
                crypto['volume_surge_pct'] = None

            # Liquidity check — miss/gap → None (never invent score 0 / spread 999)
            crypto.update(liquidity_deep_fields(self.binance.check_liquidity(symbol)))

            # Buy/sell pressure — miss/gap → None (never invent balanced 0.5 / flat 0)
            crypto.update(
                pressure_deep_fields(
                    self.binance.analyze_buy_sell_pressure(symbol, limit=100)
                )
            )

            # Calculate technical indicators for top 3 candidates only.
            # tradermonty #963: coerce optional RSI/MACD at intake so null/
            # bool/non-dict leftovers never reach the ranked print loop.
            if crypto in ranked[:3]:
                tech_indicators = self.binance.get_technical_indicators(symbol)
                if tech_indicators:
                    crypto["rsi"] = coerce_rsi(tech_indicators.get("rsi"))
                    macd_raw = tech_indicators.get("macd")
                    crypto["macd"] = macd_raw if isinstance(macd_raw, Mapping) else None
                else:
                    crypto["rsi"] = None
                    crypto["macd"] = None
            else:
                crypto["rsi"] = None
                crypto["macd"] = None

            # Deep bonuses — refuse bool/NaN so True cannot invent final_score.
            crypto["final_score"] = finalize_crypto_momentum_score(crypto)

        # Re-sort by final score (None / bool sort last — never invent flat 0).
        ranked.sort(key=_crypto_rank_score, reverse=True)

        # Display results
        print(f"\n{'Rank':<5} {'Symbol':<12} {'Price':<15} {'24h%':<10} {'Breakout':<10} {'Liquid':<8} {'RSI':<8} {'MACD':<10} {'Score':<8}")
        print(f"{'-'*98}")

        for i, crypto in enumerate(ranked[:top_n], 1):
            # tradermonty #963: one bad optional meter must not abort the strip.
            ch = coerce_signed_pct(crypto.get("change_24h"))
            if ch is None:
                emoji = "⚪"
                ch_display = f"{'n/a':>8}"
            else:
                emoji = "🚀" if ch > 10 else "🟢" if ch > 0 else "🔴"
                ch_display = f"{ch:>8.2f}"
            px_display = format_paper_scan_last(crypto.get("price"), width=12)
            brk = crypto.get("breakout_score")
            brk_ok = _finite_signed(brk)
            breakout_emoji = (
                "🔥"
                if brk_ok and float(brk) > 70  # type: ignore[arg-type]
                else "⚡"
                if brk_ok and float(brk) > 40  # type: ignore[arg-type]
                else "  "
            )
            tradeable_emoji = "✅" if crypto.get("tradeable", False) else "⚠️"
            rsi_display = crypto_rsi_display(crypto.get("rsi"))
            macd_display = crypto_macd_hist_display(crypto.get("macd"))
            brk_display = f"{float(brk):>5.0f}" if brk_ok else "  N/A"  # type: ignore[arg-type]
            liq = crypto.get("liquidity_score")
            liq_display = (
                f"{float(liq):>3.0f}" if _finite_signed(liq) else "N/A"  # type: ignore[arg-type]
            )

            rank_sc = _crypto_readable_score(crypto)
            score_display = (
                f"{rank_sc:>7.1f}" if rank_sc is not None else f"{'n/a':>7}"
            )
            print(
                f"{i:<5} {emoji} {crypto['symbol']:<10} {px_display} "
                f"{ch_display}% {breakout_emoji} {brk_display} "
                f"{tradeable_emoji} {liq_display:>3} {rsi_display:>7} "
                f"{macd_display:>9} {score_display}"
            )

        print(f"{'='*80}\n")
        sys.stdout.flush()
        return ranked[:top_n]

    def scan_live_crypto_majors(self) -> List[Dict]:
        """
        Price/momentum for LIVE_CRYPTO_SYMBOLS only (BTC/ETH).

        Used by the live paper path — no full Binance alt scan.
        """
        from stock_checker.crypto_policy import LIVE_CRYPTO_SYMBOLS, normalize_live_crypto_symbol

        import sys

        print(f"\n{'='*70}")
        print(f"🔍  LIVE CRYPTO MAJORS - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"{'='*70}")
        out: List[Dict] = []
        for yf_sym in sorted(LIVE_CRYPTO_SYMBOLS):
            bsym = yf_sym.replace("-USD", "USDT")
            data = self.binance.get_crypto_price(bsym)
            if not data:
                print(f"   ⚠️  No price for {bsym}")
                continue
            price = coerce_scan_price(data.get("current_price"))
            if price is None:
                print(f"   ⚠️  Invalid price for {bsym} (unavailable)")
                continue
            chg = coerce_signed_pct(data.get("change_24h"))
            if chg is None:
                print(f"   ⚠️  Invalid 24h% for {bsym} (unavailable)")
                continue
            vol_range = day_range_pct(data.get("high_24h"), data.get("low_24h"))
            if vol_range is None:
                print(f"   ⚠️  Invalid day range for {bsym} (unavailable)")
                continue
            # Prefer quoteVolume; never invent dead $0 / base 0 when volume
            # prints are missing/bool (trade_count / liquidity miss→None).
            volume_usdt = _quote_volume_usdt(data, price)
            if volume_usdt is None:
                print(f"   ⚠️  Invalid volume for {bsym} (unavailable)")
                continue
            vol_raw = data.get("volume_24h")
            volume_base = (
                float(vol_raw)  # type: ignore[arg-type]
                if _valid_volume(vol_raw)
                else None
            )
            score = chg + min(vol_range * 0.5, 20) + min(volume_usdt / 10_000_000, 10)
            row = {
                "symbol": normalize_live_crypto_symbol(yf_sym),
                "binance_symbol": bsym,
                "price": price,
                "change_24h": chg,
                "volume_24h": volume_base,
                "volume_usdt": volume_usdt,
                "volatility": vol_range,
                "score": score,
                "final_score": score,
                "tradeable": True,
            }
            out.append(row)
            print(
                f"   {row['symbol']}: {format_paper_scan_last(price)}  "
                f"24h {chg:+.2f}%  score {score:.1f}"
            )
        self.persistence.track_scanned_symbols_batch(
            [r["symbol"] for r in out], "crypto"
        )
        out.sort(key=_crypto_rank_score, reverse=True)
        print(f"{'='*70}\n")
        sys.stdout.flush()
        return out

    def scan_listed_funds(self) -> List[Dict]:
        """Scan curated ETF / metal ETC list for a fund sleeve (not breakout-only)."""
        import sys

        from stock_checker.listed_funds import (
            LISTED_FUND_SEED,
            keep_listed_fund_row,
            listed_fund_theme_label,
        )

        print(f"\n{'='*70}")
        print("🪙  LISTED FUNDS / METALS SCAN")
        print(f"{'='*70}")

        rows: List[Dict] = []
        for symbol, meta in LISTED_FUND_SEED.items():
            sector = str((meta or {}).get("sector") or "etf")
            theme = str((meta or {}).get("theme") or "")
            try:
                data = self.stock_fetcher.get_stock_info(symbol)
            except Exception as exc:
                print(f"   {symbol}: skip ({safe_exc_text(exc, limit=60)})")
                continue
            if not isinstance(data, dict):
                continue
            price = coerce_scan_price(data.get("current_price"))
            if price is None:
                print(f"   {symbol}: no price")
                continue
            # Reuse breakout_from_high so stale high (print > claimed) speaks
            # at-high 0% — never invent +N% from high (tradermonty #936).
            broke = breakout_from_high(price, data.get("52_week_high"))
            pct = broke[2] if broke is not None else None
            chg = coerce_signed_pct(data.get("daily_change_pct"))
            if chg is None:
                chg = coerce_signed_pct(data.get("change_pct"))
            # Mild momentum band so funds can compete without dominating breakouts.
            score = 28.0 + (float(chg) if chg is not None else 0.0)
            if pct is not None:
                score += max(-5.0, min(0.0, float(pct))) * 0.2
            theme_label = listed_fund_theme_label(theme) or theme or sector
            row = {
                "symbol": symbol,
                "name": data.get("name") or symbol,
                "asset_class": "metal" if sector == "metal" else "etf",
                "sector": sector,
                "theme": theme,
                "price": price,
                "pct_from_high": pct,
                "daily_change_pct": chg,
                "score": score,
            }
            from stock_checker.atr_risk import note_from_day_range

            vol = coerce_signed_pct(data.get("volatility"))
            # Breakouts already price the Yahoo/Finnhub day tape. Funds
            # used to skip that range and stamp stop ≥ entry from a
            # missing volatility field get_stock_info never returns.
            from stock_checker.exit_policy import DEFAULT_STOP_LOSS_PCT

            risk = note_from_day_range(
                entry=price,
                day_high=data.get("day_high"),
                day_low=data.get("day_low"),
                volatility_pct=vol,
                live_sl_pct=DEFAULT_STOP_LOSS_PCT,
            )
            row["risk_note"] = risk.get("summary") or ""
            row["risk_rr"] = risk.get("rr")
            row["risk_rr_ok"] = risk.get("rr_ok")
            row["risk_pct"] = risk.get("risk_pct")
            from stock_checker.technical_indicators import _valid_close

            # Display heal needs the tape so a later computed stop ≥ entry
            # cannot look like the old missing-range lie.
            if _valid_close(data.get("day_high")) and _valid_close(
                data.get("day_low")
            ):
                row["day_high"] = float(data.get("day_high"))
                row["day_low"] = float(data.get("day_low"))
            row["reasoning"] = listed_fund_reasoning(
                theme_label, chg, pct, row["risk_note"]
            )
            # xang1234 d29437f: never keep a Stock-typed / off-allowlist row
            # on the fund sleeve.
            if not keep_listed_fund_row(row):
                print(f"   {symbol}: skip (not a listed fund)")
                continue
            rows.append(row)
            print(f"   {symbol}: {row['reasoning']} · score {score:.1f}")
            self.persistence.track_scanned_symbol(symbol, "fund")
            sys.stdout.flush()

        # Never float(score or 0): None/False→mid-pack 0, True→1.0 invents
        # fund sleeve rank (crypto majors already use coerce_score sort keys).
        rows.sort(key=score_sort_key, reverse=True)
        print(f"{'='*70}\n")
        return rows

    def scan_stock_breakouts(self, sector: str = None) -> List[Dict]:
        """
        Scan for stocks breaking to new highs with momentum.
        Uses persistent disk-based rotation to cover entire market over time.
        
        On weekends, scans more aggressively to build a list for Monday opening.

        Args:
            sector: Specific sector to scan, or None for all
        """
        import sys

        print(f"\n{'='*70}")
        print(f"📈  STOCK BREAKOUT SCAN - {sector or 'ALL SECTORS'}")
        print(f"{'='*70}")

        # Weekend mode: scan more aggressively
        is_weekend = self.is_weekend()
        if is_weekend:
            print(f"🌙  WEEKEND MODE: Scanning aggressively to build Monday watchlist")
            scan_limit = 100  # Scan more stocks on weekends
            max_age_hours = 48  # Don't re-scan stocks scanned in last 48 hours
        else:
            scan_limit = 30
            max_age_hours = 24

        # Get statistics
        stats = self.universe_manager.get_stats()
        print(f"📊  Universe: {stats['total_stocks']} stocks | "
              f"Scanned: {stats['scanned_stocks']} ({stats['coverage_pct']:.1f}%) | "
              f"Unscanned: {stats['unscanned_stocks']}")

        # Get stocks to scan (limit depends on weekend mode)
        stocks_to_scan, cycle_just_reset = self.universe_manager.get_stocks_to_scan(limit=scan_limit, max_age_hours=max_age_hours)
        
        # Curated seed + Yahoo movers: on cycle reset, weekends, or when discovery is stale.
        discovery_due = self.universe_manager.yahoo_discovery_due()
        if cycle_just_reset or is_weekend or discovery_due:
            print(f"\n🔍 Universe refresh (seed merge + Yahoo movers discovery)...")
            self._add_stocks_from_coinmarketcap(
                force_yahoo=cycle_just_reset or is_weekend or discovery_due
            )
            # Re-fetch batch if we just grew the universe on an empty unscanned set.
            stocks_to_scan, cycle_just_reset = self.universe_manager.get_stocks_to_scan(
                limit=scan_limit, max_age_hours=max_age_hours
            )

        if cycle_just_reset:
            print(f"📋  Starting new cycle: Scanning {len(stocks_to_scan)} stocks")
        else:
            print(f"📋  Scanning {len(stocks_to_scan)} stocks this pass")
        print(f"   Stocks: {', '.join(stocks_to_scan[:10])}{'...' if len(stocks_to_scan) > 10 else ''}")
        sys.stdout.flush()

        from stock_checker.listed_funds import is_fund_sector, is_listed_fund

        breakouts = []
        # Batch advance/decline for this scan slice (broader than breakouts-only).
        stock_up = 0
        stock_down = 0
        stock_flat = 0
        stock_priced = 0
        stock_near = 0
        # xang1234 #860: US|Xetra among priced equities (breadth keep-prior venue).
        stock_us = 0
        stock_xetra = 0

        for idx, symbol in enumerate(stocks_to_scan, 1):
            # Get sector info for display
            sector_name = self.universe_manager.universe["stocks"].get(symbol, {}).get("sector", "unknown")
            # Funds stay on the fund sleeve — do not scan or rank them as stocks.
            if not is_tradeable_symbol(symbol, allow_crypto=False):
                print(
                    f"   [{idx}/{len(stocks_to_scan)}] Scanning {symbol}... "
                    "✓ (off-universe listing — skipped)"
                )
                sys.stdout.flush()
                self.universe_manager.mark_scanned([symbol])
                continue
            if is_listed_fund(symbol) or is_fund_sector(sector_name):
                print(
                    f"   [{idx}/{len(stocks_to_scan)}] Scanning {symbol}... "
                    "✓ (listed fund — fund sleeve)"
                )
                sys.stdout.flush()
                self.universe_manager.mark_scanned([symbol])
                continue
            print(f"   [{idx}/{len(stocks_to_scan)}] Scanning {symbol}...", end=" ", flush=True)
            try:
                # Add timeout protection (30 seconds per stock)
                with ThreadPoolExecutor(max_workers=1) as executor:
                    future = executor.submit(self.stock_fetcher.get_stock_info, symbol)
                    try:
                        data = future.result(timeout=30)  # 30 second timeout
                    except FutureTimeoutError:
                        print(f"⏱️  Timeout after 30s")
                        sys.stdout.flush()
                        # Mark as scanned even on timeout to avoid retrying immediately
                        self.universe_manager.mark_scanned([symbol])
                        # Track symbol as paper even on timeout
                        self.persistence.track_scanned_symbol(symbol, "paper")
                        continue

                price_raw = data.get("current_price")
                if not _valid_close(price_raw):
                    # bool True is truthy — refuse True→$1 invent; None/0 stay "no price"
                    label = "no price data" if not price_raw else "invalid price"
                    print(f"✓ ({label})")
                    sys.stdout.flush()
                    self.universe_manager.mark_scanned([symbol])
                    self.persistence.track_scanned_symbol(symbol, "paper")
                    continue

                high_52w_raw = data.get("52_week_high")
                day_chg = coerce_signed_pct(data.get("daily_change_pct"))
                side = stock_pulse_side(day_chg)
                if side is not None:
                    stock_priced += 1
                    if is_xetra_equity_symbol(symbol):
                        stock_xetra += 1
                    else:
                        stock_us += 1
                    if side == "up":
                        stock_up += 1
                    elif side == "down":
                        stock_down += 1
                    else:
                        stock_flat += 1

                broke = breakout_from_high(price_raw, high_52w_raw)
                if broke is None:
                    print("✓ (no/invalid 52w high)")
                    sys.stdout.flush()
                    self.universe_manager.mark_scanned([symbol])
                    self.persistence.track_scanned_symbol(symbol, "paper")
                    continue
                price, high_52w, pct_from_high = broke
                # Near-high share uses the priced batch, not the breakout sleeve.
                if side is not None and stock_near_high(pct_from_high):
                    stock_near += 1

                # Breakout if within 5% of 52-week high
                if pct_from_high >= -5:
                    print(f"🔥 BREAKOUT! ({pct_from_high:+.2f}% from high)")
                    sys.stdout.flush()
                    from stock_checker.atr_risk import note_from_day_range

                    from stock_checker.exit_policy import DEFAULT_STOP_LOSS_PCT

                    risk = note_from_day_range(
                        entry=price,
                        day_high=data.get("day_high"),
                        day_low=data.get("day_low"),
                        live_sl_pct=DEFAULT_STOP_LOSS_PCT,
                    )
                    breakouts.append({
                        'symbol': symbol,
                        'sector': sector_name,
                        'price': price,
                        'pct_from_high': pct_from_high,
                        'strength': 'STRONG' if pct_from_high >= -1 else 'MODERATE',
                        'daily_change_pct': day_chg,
                        'score': stock_breakout_score(pct_from_high),
                        'risk_note': risk.get("summary") or "risk n/a",
                        'risk_rr': risk.get("rr"),
                        'risk_rr_ok': risk.get("rr_ok"),
                        'risk_pct': risk.get("risk_pct"),
                    })
                else:
                    print("✓")
                    sys.stdout.flush()

                # Mark as scanned immediately after successful processing
                self.universe_manager.mark_scanned([symbol])
                # Track symbol as paper
                self.persistence.track_scanned_symbol(symbol, "paper")
                time.sleep(0.15)  # Faster rate limiting

            except Exception as e:
                print(f"⚠️  Error: {safe_exc_text(e, limit=50)}")
                sys.stdout.flush()
                # Mark as scanned even on error to avoid infinite retry loop
                self.universe_manager.mark_scanned([symbol])
                # Track symbol as paper even on error
                self.persistence.track_scanned_symbol(symbol, "paper")
                continue

        # Sort by proximity to highs — never bare pct (True→+1% invents rank).
        breakouts.sort(key=pct_from_high_sort_key, reverse=True)

        # Stash batch A/D for identify_best_opportunities / desk Breadth.
        self._last_stock_scan_pulse = {
            "stock_scan_n": stock_priced,
            "stock_scan_up": stock_up,
            "stock_scan_down": stock_down,
            "stock_scan_flat": stock_flat,
            "stock_scan_near_high": stock_near,
            "stock_scan_us": stock_us,
            "stock_scan_xetra": stock_xetra,
            "stock_scan_batch": len(stocks_to_scan),
        }

        if breakouts:
            print(f"\n{'Symbol':<10} {'Sector':<15} {'Price':<12} {'From High':<12} {'Strength'}")
            print(f"{'-'*70}")
            for b in breakouts:
                emoji = '🔥' if b['strength'] == 'STRONG' else '⚡'
                print(
                    f"{emoji} {b['symbol']:<10} {b['sector']:<15} "
                    f"{format_paper_scan_last(b.get('price'), width=10)} "
                    f"{b['pct_from_high']:>9.2f}% {b['strength']}"
                )
        else:
            print("No breakouts detected in current scan")

        # Show updated statistics
        updated_stats = self.universe_manager.get_stats()
        
        if cycle_just_reset:
            print(f"\n📊  New cycle started: {updated_stats['scanned_stocks']}/{updated_stats['total_stocks']} stocks scanned in this cycle ({updated_stats['coverage_pct']:.1f}%)")
            if updated_stats['last_full_cycle']:
                print(f"   Previous full cycle completed: {updated_stats['last_full_cycle']}")
        else:
            print(f"\n📊  Progress: {updated_stats['scanned_stocks']}/{updated_stats['total_stocks']} stocks scanned ({updated_stats['coverage_pct']:.1f}%)")
            if updated_stats['last_full_cycle']:
                print(f"   Last full cycle: {updated_stats['last_full_cycle']}")

        print(f"{'='*70}\n")
        return breakouts

    def _add_stocks_from_coinmarketcap(self, *, force_yahoo: bool = False):
        """
        Expand the stock universe: curated seed merge + Yahoo movers discovery.

        Does not place trades — only grows the scan list behind existing filters.
        """
        try:
            print("   🌱 Refreshing stock universe (seed merge + Yahoo movers)...")
            added = self.universe_manager.discover_and_add_stocks(force_yahoo=force_yahoo)
            if added:
                print(f"   ✅ Universe grew by {added} name(s)")
            else:
                print("   ℹ️  Universe unchanged this pass")
        except Exception as e:
            print(f"   ⚠️  Error expanding stock universe: {safe_exc_text(e)}")

    def _format_opportunities_report(self, results: dict) -> str:
        """
        Format opportunities as human-readable report.
        
        Args:
            results: Dict from identify_best_opportunities() containing:
                - crypto_leaders: List of crypto opportunities
                - stock_breakouts: List of stock breakouts
                - recommendations: List of ranked recommendations
                - listed_funds: List of curated ETF / metal ETC rows
                - scan_time: ISO timestamp
        
        Returns:
            Formatted string report
        """
        from stock_checker.market_hours import (
            PAPER_SCAN_REPORT_HEADING,
            parse_scan_report_time,
            scan_report_session_line,
        )

        scan_when = parse_scan_report_time(results.get("scan_time"))
        lines = [
            f"\n{'='*80}",
            PAPER_SCAN_REPORT_HEADING,
            f"Generated: {results['scan_time']}",
            scan_report_session_line(now=scan_when),
            f"{'='*80}\n",
        ]
        
        # Summary
        lines.append("SUMMARY:")
        lines.append(f"  Total Crypto Leaders: {len(results['crypto_leaders'])}")
        lines.append(f"  Total Stock Breakouts: {len(results['stock_breakouts'])}")
        from stock_checker.listed_funds import (
            listed_funds_report_lines,
            listed_funds_summary_line,
        )

        lines.append(listed_funds_summary_line(results))
        lines.append(f"  Total Recommendations: {len(results['recommendations'])}")
        from stock_checker.stock_universe_manager import (
            coverage_in_report,
            join_scan_coverage_line,
            scan_coverage_backfill_line,
        )

        coverage = results.get("scan_report_coverage")
        if not (isinstance(coverage, str) and coverage.strip()):
            coverage = join_scan_coverage_line(
                results.get("scan_coverage_line"), results.get("scan_cycle_line")
            )
        if not (isinstance(coverage, str) and coverage.strip()):
            coverage = scan_coverage_backfill_line(results)
        if isinstance(coverage, str) and coverage.strip() and coverage_in_report(
            coverage
        ):
            lines.append(f"  Coverage: {coverage.strip()}")
        elif isinstance(coverage, str) and coverage.strip() == "scan coverage missing":
            lines.append("  Coverage: scan coverage missing")
        lines.append("")
        
        # Top Recommendations
        if results['recommendations']:
            lines.append(f"{'='*80}")
            lines.append("TOP RECOMMENDATIONS (Ranked by Opportunity Score)")
            lines.append(f"{'='*80}")
            lines.append(
                f"{'Rank':<6} {'Symbol':<12} {'Type':<10} {'Strategy':<12} "
                f"{'Score':<10} {'Price':<12} {'Reasoning'}"
            )
            lines.append(f"{'-'*80}")
            
            for rec in results['recommendations']:
                # tradermonty #700/#655: never invent flat 0 for missing score.
                sc = coerce_score(rec.get("score"))
                score_bit = f"{sc:>8.1f}" if sc is not None else f"{'n/a':>8}"
                px = coerce_scan_price(rec.get("price"))
                price_bit = f"€{px:>10,.2f}" if px is not None else f"{'n/a':>11}"
                lines.append(
                    f"{rec['rank']:<6} {rec['symbol']:<12} {rec['asset_class']:<10} "
                    f"{rec['strategy']:<12} {score_bit}  {price_bit}  {rec['reasoning']}"
                )
            lines.append("")
        
        # Top Crypto Leaders
        if results['crypto_leaders']:
            lines.append(f"{'='*80}")
            lines.append("TOP CRYPTO MOMENTUM LEADERS")
            lines.append(f"{'='*80}")
            from stock_checker.listed_funds import report_risk_note

            lines.append(
                f"{'Symbol':<12} {'Price':<15} {'24h%':<10} {'Volatility':<12} "
                f"{'Score':<10} {'Risk'}"
            )
            lines.append(f"{'-'*80}")
            
            for crypto in results['crypto_leaders'][:10]:
                sc = _crypto_readable_score(crypto)
                score_bit = f"{sc:>8.1f}" if sc is not None else f"{'n/a':>8}"
                px = coerce_scan_price(crypto.get("price"))
                price_bit = f"€{px:>12,.2f}" if px is not None else f"{'n/a':>13}"
                chg = coerce_signed_pct(crypto.get("change_24h"))
                # Rec notes already sign ``+1.29% 24h momentum``.
                chg_bit = f"{chg:>+8.2f}%" if chg is not None else f"{'n/a':>9}"
                vol_fmt = format_scan_vol_pct(crypto.get("volatility"))
                vol_bit = f"{vol_fmt:>11}" if vol_fmt is not None else f"{'n/a':>11}"
                risk = report_risk_note(crypto.get("risk_note"))
                risk_bit = f"  {risk}" if risk else ""
                lines.append(
                    f"{crypto['symbol']:<12} {price_bit} "
                    f"{chg_bit} {vol_bit} "
                    f"{score_bit}{risk_bit}"
                )
            lines.append("")
        
        # Stock Breakouts
        if results['stock_breakouts']:
            lines.append(f"{'='*80}")
            lines.append("STOCK BREAKOUTS (Near 52-Week Highs)")
            lines.append(f"{'='*80}")
            from stock_checker.listed_funds import report_risk_note

            lines.append(
                f"{'Symbol':<10} {'Sector':<20} {'Price':<12} {'24h%':<10} "
                f"{'From High':<12} {'Strength':<10} {'Score':<10} {'Risk'}"
            )
            lines.append(f"{'-'*80}")
            
            for stock in results['stock_breakouts']:
                px = coerce_scan_price(stock.get("price"))
                price_bit = f"€{px:>10.2f}" if px is not None else f"{'n/a':>11}"
                chg = _stock_breakout_day_chg(stock)
                chg_bit = f"{chg:>+9.2f}%" if chg is not None else f"{'n/a':>10}"
                from_high = stock.get("pct_from_high")
                high_bit = (
                    f"{float(from_high):>+10.2f}%"
                    if _finite_signed(from_high)
                    else f"{'n/a':>11}"
                )
                sc = readable_stock_breakout_score(stock)
                score_bit = f"{sc:>8.1f}" if sc is not None else f"{'n/a':>8}"
                risk = report_risk_note(stock.get("risk_note"))
                risk_bit = f"  {risk}" if risk else ""
                lines.append(
                    f"{stock['symbol']:<10} {stock.get('sector', 'N/A'):<20} "
                    f"{price_bit} {chg_bit} {high_bit} "
                    f"{str(stock.get('strength') or ''):<10} {score_bit}{risk_bit}"
                )
            lines.append("")

        lines.extend(listed_funds_report_lines(results))
        
        lines.append(f"{'='*80}")
        lines.append(f"End of Report")
        lines.append(f"{'='*80}\n")
        
        return "\n".join(lines)

    def save_opportunities_to_archive(self, results: Dict, data_dir: str = "/data") -> tuple:
        """
        Save opportunity list to archive directory with timestamp.
        Creates both JSON and human-readable text files.
        
        Args:
            results: Dict from identify_best_opportunities() containing scan results
            data_dir: Base data directory (default: /data)
        
        Returns:
            Tuple of (json_path, report_path) or (None, None) on error /
            empty-live preserve (prior contentful pin kept).
        """
        try:
            from stock_checker.opportunity_archive import (
                opportunity_publish_has_content,
                opportunity_publish_usable,
                opportunity_results_have_content,
            )

            data_path = Path(data_dir)
            archive_dir = data_path / "archive"
            archive_dir.mkdir(parents=True, exist_ok=True)

            # xang1234 #847 empty-live preserve (Charts/experiment peer):
            # an all-empty scan must not wipe a prior contentful
            # opportunities_latest pin (provider outage ≠ calm nothing).
            if not opportunity_results_have_content(results):
                latest_json = archive_dir / "opportunities_latest.json"
                try:
                    if latest_json.exists() or latest_json.is_symlink():
                        prior = latest_json.resolve()
                        if (
                            opportunity_publish_usable(prior)
                            and opportunity_publish_has_content(prior)
                        ):
                            print(
                                "📌 Preserving opportunities_latest "
                                "(empty live · prior content kept)"
                            )
                            # xang1234 #894: unpublished empty must not keep a
                            # caller/assembly scan_time that looks like a pin.
                            if isinstance(results, dict):
                                results.pop("scan_time", None)
                            return None, None
                except OSError:
                    pass

            # xang1234 #894: stamp at publish commit (after empty-live refuse),
            # not at scan assembly / transaction start. Overwrite any caller
            # assembly stamp so desk age matches when the pin becomes visible.
            publish_dt = datetime.now(timezone.utc)
            publish_at = publish_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
            if isinstance(results, dict):
                results["scan_time"] = publish_at
                data_dir_stamp = getattr(self, "data_dir", None) or data_dir
                try:
                    from stock_checker.stock_universe_manager import (
                        scan_coverage_from_data_dir,
                    )

                    pack = scan_coverage_from_data_dir(
                        data_dir_stamp,
                        pulse=results.get("stock_scan_pulse"),
                        opportunities=results,
                    )
                    results["scan_coverage_line"] = pack.get("scan_coverage_line")
                    results["scan_cycle_line"] = pack.get("scan_cycle_line")
                    results["scan_report_coverage"] = pack.get(
                        "scan_report_coverage"
                    )
                except (OSError, TypeError, ValueError):
                    results.setdefault(
                        "scan_report_coverage", "scan coverage missing"
                    )
            date_str = publish_dt.strftime("%Y%m%d")
            time_str = publish_dt.strftime("%H%M%S")

            json_filename = f"opportunities_{date_str}_{time_str}.json"
            report_filename = f"opportunities_{date_str}_{time_str}.txt"
            json_path = archive_dir / json_filename
            report_path = archive_dir / report_filename

            report = self._format_opportunities_report(results)

            # Save JSON data (explicit UTF-8 — locale encoding must not mangle notes)
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(results, f, indent=2, default=str, ensure_ascii=False)

            with open(report_path, "w", encoding="utf-8") as f:
                f.write(report)
            
            # Create symlinks to latest (for easy access)
            try:
                latest_json = archive_dir / "opportunities_latest.json"
                latest_report = archive_dir / "opportunities_latest.txt"
                
                if latest_json.exists() or latest_json.is_symlink():
                    latest_json.unlink()
                if latest_report.exists() or latest_report.is_symlink():
                    latest_report.unlink()
                
                latest_json.symlink_to(json_filename)
                latest_report.symlink_to(report_filename)
            except Exception as symlink_error:
                # Symlinks are optional, don't fail if they can't be created
                print(
                    f"⚠️  Could not create symlinks: {safe_exc_text(symlink_error)}"
                )
            
            print(f"\n{'='*80}")
            print(f"💾 OPPORTUNITY LIST SAVED TO ARCHIVE")
            print(f"{'='*80}")
            print(f"JSON: {json_path}")
            print(f"Report: {report_path}")
            print(f"Latest: {archive_dir / 'opportunities_latest.json'}")
            print(f"{'='*80}\n")

            self.cleanup_old_archives(
                archive_dir, keep_days=DEFAULT_ARCHIVE_KEEP_DAYS
            )
            
            return json_path, report_path
            
        except Exception as e:
            import traceback

            print(f"⚠️  Failed to save opportunities to archive: {safe_exc_text(e)}")
            print(redact_secrets(traceback.format_exc()))
            return None, None

    @staticmethod
    def heal_opportunities_latest_pin(archive_dir: Path) -> bool:
        """Retarget ``*_latest`` to the newest timestamped publish when behind.

        Desk already falls back when ``opportunities_latest`` is missing,
        dangling, or stale — but leaving the pin behind still hid the
        current auto scan from hard-readers (xang1234 #685 keep-newest).
        Cleanup + desk resolve heal so the readiness name matches the
        newest publish. Filename sort matches desk resolve (not mtime).
        Returns True when a pin was created or retargeted.
        """
        from stock_checker.opportunity_archive import (
            heal_opportunities_latest_pin as _heal,
        )

        return _heal(archive_dir)

    def cleanup_old_archives(
        self, archive_dir: Path, keep_days: int = DEFAULT_ARCHIVE_KEEP_DAYS
    ) -> int:
        """Delete timestamped opportunity archives older than keep_days.

        Bool/gap ``keep_days`` falls back to ``DEFAULT_ARCHIVE_KEEP_DAYS`` so
        ``True→1d`` cannot invent a thin wipe of the week of publish history.

        Always keep ``*_latest`` names, the resolved targets of latest
        symlinks (and their .json/.txt twins), and the single newest
        timestamped pair — age prune must not dangle ``*_latest`` or wipe
        the only publish (xang1234 #682 keep-newest-auto adapted). After
        prune, retarget ``*_latest`` to the newest publish when behind
        (#685 heal — display fallback alone left the pin stale).

        Console speaks ``archive prune · N removed · M protected`` plus
        protect/removed share of aged candidates when both sleeves spoke
        (Charts/experiment prune count≠share peer; xang1234 #867).
        """
        import time as time_mod

        if not archive_dir.exists():
            return 0
        keep_days = _coerce_archive_keep_days(keep_days)
        cutoff = time_mod.time() - (keep_days * 86400)
        try:
            archive_root = archive_dir.resolve()
        except OSError:
            archive_root = archive_dir

        protected: set[Path] = set()

        def _protect(path: Path) -> None:
            try:
                resolved = path.resolve()
            except OSError:
                return
            try:
                if not resolved.exists():
                    return
                if resolved.parent.resolve() != archive_root:
                    return
            except OSError:
                return
            protected.add(resolved)
            twin = (
                resolved.with_suffix(".txt")
                if resolved.suffix == ".json"
                else resolved.with_suffix(".json")
            )
            try:
                if twin.exists() and twin.parent.resolve() == archive_root:
                    protected.add(twin.resolve())
            except OSError:
                pass

        for latest_name in (
            "opportunities_latest.json",
            "opportunities_latest.txt",
        ):
            latest = archive_dir / latest_name
            if latest.is_symlink() or latest.is_file():
                _protect(latest)

        candidates: list[Path] = []
        for path in archive_dir.glob("opportunities_*.json"):
            if path.name.endswith("_latest.json") or "latest" in path.name:
                continue
            candidates.append(path)

        if candidates:
            try:
                newest = max(candidates, key=lambda p: p.stat().st_mtime)
            except OSError:
                newest = None
            if newest is not None:
                _protect(newest)

        removed = 0
        aged_protected = 0
        for path in candidates:
            try:
                mtime = path.stat().st_mtime
            except OSError:
                continue
            if mtime >= cutoff:
                continue
            try:
                resolved = path.resolve()
            except OSError:
                resolved = path
            if resolved in protected:
                aged_protected += 1
                continue
            try:
                path.unlink(missing_ok=True)
                twin = path.with_suffix(".txt")
                twin.unlink(missing_ok=True)
                removed += 1
            except OSError as exc:
                print(
                    f"⚠️  Could not remove archive {path.name}: "
                    f"{safe_exc_text(exc)}"
                )
        bit = archive_prune_bit(
            removed, aged_protected, removed + aged_protected
        )
        if bit:
            print(f"🧹 {bit}")
        self.heal_opportunities_latest_pin(archive_dir)
        return removed

    def identify_best_opportunities(self) -> Dict:
        """
        Comprehensive market analysis to identify top opportunities.

        Returns:
            Dict with:
            - top_crypto_momentum: Best crypto plays
            - stock_breakouts: Stocks at new highs
            - sector_leaders: Strongest sectors
            - recommendations: Prioritized trade ideas
        """
        print(f"\n{'#'*70}")
        print(f"🎯  MARKET OPPORTUNITY ANALYSIS")
        print(f"{'#'*70}\n")

        # Live crypto: majors only (BTC/ETH). Do not scan the alt carnival —
        # trader will not buy them; scanning them wastes time and confuses Screener.
        from stock_checker.crypto_policy import LIVE_CRYPTO_SYMBOLS

        print(f"\n📋 Scanning live crypto majors only: {', '.join(sorted(LIVE_CRYPTO_SYMBOLS))}")
        crypto_leaders = self.scan_live_crypto_majors()

        # Scan stocks
        from stock_checker.listed_funds import (
            clean_opportunity_sleeves,
            keep_stock_breakout_row,
        )

        breakouts = [
            row
            for row in self.scan_stock_breakouts()
            if keep_stock_breakout_row(row)
        ]
        listed_funds = self.scan_listed_funds()

        # Generate recommendations
        recommendations = []

        # ATR notes before rec why so ranked crypto recs speak the Ideas stop.
        from stock_checker.atr_risk import note_from_day_range

        for crypto in crypto_leaders:
            px = coerce_scan_price(crypto.get("price"))
            if px is None:
                continue
            # Unavailable vol → None (never invent flat 0% ATR% risk note)
            vol = coerce_signed_pct(crypto.get("volatility"))
            from stock_checker.crypto_policy import CRYPTO_STOP_LOSS_PCT

            risk = note_from_day_range(
                entry=px,
                volatility_pct=vol,
                live_sl_pct=CRYPTO_STOP_LOSS_PCT,
            )
            crypto["risk_note"] = risk.get("summary") or "risk n/a"
            crypto["risk_rr"] = risk.get("rr")
            crypto["risk_rr_ok"] = risk.get("rr_ok")
            crypto["risk_pct"] = risk.get("risk_pct")

        # At most top_crypto_count majors (policy also caps open crypto slots to 1).
        # Coerce again — damaged in-memory True must not invent a 1-name strip.
        n_crypto = _coerce_top_crypto_count(self.top_crypto_count)
        top_cryptos = list(crypto_leaders[:n_crypto])

        for i, crypto in enumerate(top_cryptos, 1):
            risk_bit = crypto.get("risk_note") or ""
            recommendations.append({
                'rank': i,
                'symbol': crypto['symbol'],
                'asset_class': 'crypto',
                'strategy': 'momentum',
                'score': _crypto_readable_score(crypto),
                'price': coerce_scan_price(crypto.get('price')),
                'change_24h': crypto.get('change_24h'),
                'volatility': crypto.get('volatility'),
                'reasoning': crypto_momentum_reasoning(
                    crypto.get('change_24h'),
                    crypto.get('volatility'),
                    risk_bit,
                ),
                'risk_note': risk_bit,
                'risk_rr': crypto.get('risk_rr'),
                'risk_rr_ok': crypto.get('risk_rr_ok'),
                'risk_pct': crypto.get('risk_pct'),
            })

        # Top stock breakouts — score band so near-highs can compete with crypto
        # momentum points without raw 24h% domination (review A11).
        stock_rank = len(recommendations) + 1
        for stock in breakouts[:3]:
            pct = coerce_signed_pct(stock.get("pct_from_high"))
            if pct is None:
                continue
            risk_bit = stock.get("risk_note") or ""
            reasoning = stock_breakout_reasoning(
                stock.get("strength"),
                pct,
                stock.get("daily_change_pct"),
                risk_bit,
            )
            recommendations.append({
                'rank': stock_rank,
                'symbol': stock['symbol'],
                'asset_class': 'stock',
                'strategy': 'breakout',
                # Map [-5, 0] near-high into ~[35, 40] so sort slots aren't crypto-only.
                'score': stock_breakout_score(pct),
                'price': coerce_scan_price(stock.get('price')),
                'pct_from_high': pct,
                'change_24h': stock.get('daily_change_pct'),
                'reasoning': reasoning,
                'risk_note': risk_bit,
                'risk_rr': stock.get('risk_rr'),
                'risk_rr_ok': stock.get('risk_rr_ok'),
                'risk_pct': stock.get('risk_pct'),
            })
            stock_rank += 1

        # Curated ETF / metal ETC sleeve — not breakout AI BUY; strategy=fund.
        for fund in listed_funds[:2]:
            recommendations.append({
                "rank": stock_rank,
                "symbol": fund["symbol"],
                "name": fund.get("name") or fund["symbol"],
                "asset_class": fund.get("asset_class") or "fund",
                "strategy": "fund",
                "score": fund.get("score"),
                "price": coerce_scan_price(fund.get("price")),
                "pct_from_high": fund.get("pct_from_high"),
                "change_24h": fund.get("daily_change_pct"),
                "reasoning": heal_listed_fund_rec_reasoning(
                    {
                        "asset_class": fund.get("asset_class") or "fund",
                        "strategy": "fund",
                        "reasoning": fund.get("reasoning") or "listed fund",
                        "risk_note": fund.get("risk_note") or "",
                    }
                ),
                "risk_note": fund.get("risk_note") or "",
                "risk_rr": fund.get("risk_rr"),
                "risk_rr_ok": fund.get("risk_rr_ok"),
                "risk_pct": fund.get("risk_pct"),
                "sector": fund.get("sector") or "",
                "theme": fund.get("theme") or "",
            })
            stock_rank += 1

        # Display final recommendations
        print(f"\n{'='*70}")
        print(f"🏆 TOP INVESTMENT OPPORTUNITIES")
        print(f"{'='*70}")
        print(f"{'Rank':<5} {'Symbol':<10} {'Type':<10} {'Strategy':<12} {'Reasoning'}")
        print(f"{'-'*70}")

        for rec in recommendations:
            print(f"{rec['rank']:<5} {rec['symbol']:<10} {rec['asset_class']:<10} "
                  f"{rec['strategy']:<12} {rec['reasoning']}")

        print(f"{'='*70}\n")

        recommendations = filter_ranked_opportunities(recommendations)
        cleaned = clean_opportunity_sleeves(
            {
                "crypto_leaders": filter_ranked_opportunities(crypto_leaders),
                "stock_breakouts": filter_ranked_opportunities(breakouts),
                "listed_funds": filter_ranked_opportunities(listed_funds),
                "recommendations": recommendations,
            }
        )
        if not isinstance(cleaned, dict):
            cleaned = {}
        recommendations = list(cleaned.get("recommendations") or [])
        # Re-rank after filtering
        for i, rec in enumerate(recommendations, 1):
            rec['rank'] = i

        results = {
            'crypto_leaders': list(cleaned.get("crypto_leaders") or []),
            'stock_breakouts': list(cleaned.get("stock_breakouts") or []),
            'listed_funds': list(cleaned.get("listed_funds") or []),
            'recommendations': recommendations,
            # scan_time stamped in save_opportunities_to_archive at publish
            # commit (xang1234 #894) — not here at assembly start.
            'stock_scan_pulse': getattr(self, "_last_stock_scan_pulse", {}) or {},
        }
        from stock_checker.crypto_policy import LIVE_CRYPTO_SYMBOLS
        from stock_checker.listed_funds import LISTED_FUND_SEED

        pulse = dict(results.get("stock_scan_pulse") or {})
        pulse["fund_scan_batch"] = len(LISTED_FUND_SEED)
        pulse["fund_scan_n"] = len(results["listed_funds"])
        from stock_checker.listed_funds import listed_fund_scan_ad

        fund_ad = listed_fund_scan_ad(results["listed_funds"])
        if fund_ad:
            pulse.update(fund_ad)
        pulse["crypto_scan_batch"] = len(LIVE_CRYPTO_SYMBOLS)
        pulse["crypto_scan_n"] = len(results["crypto_leaders"])
        results["stock_scan_pulse"] = pulse
        self._last_stock_scan_pulse = pulse

        # Always pin latest for Mode B followers + desk (was weekend/closed-only).
        self.save_opportunities_to_archive(results, data_dir=self.data_dir)

        return results
