"""Curated ETFs and metal ETCs for the paper scan.

Not the full fund market. No bonds. No leveraged or inverse lines.
.DE names use the Xetra session. US names use US cash hours.
The scanner adds a dedicated ``fund`` sleeve so metals/ETFs are not
breakout-only.

``theme`` groups overlapping exposure (tradermonty theme-detector merge
duplicate ETF holdings) so the desk can speak same-theme doubles without
treating SPY and VWCE as one basket.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping

# sector "etf" = equity basket. sector "metal" = gold or silver note/fund.
# theme = economic overlap key (not venue).
LISTED_FUND_SEED: dict[str, dict[str, str]] = {
    "SPY": {"sector": "etf", "exchange": "NYSE", "theme": "us_equity"},
    "SXR8.DE": {"sector": "etf", "exchange": "XETRA", "theme": "us_equity"},
    "VWCE.DE": {"sector": "etf", "exchange": "XETRA", "theme": "world_equity"},
    "GLD": {"sector": "metal", "exchange": "NYSE", "theme": "gold"},
    "SLV": {"sector": "metal", "exchange": "NYSE", "theme": "silver"},
    "4GLD.DE": {"sector": "metal", "exchange": "XETRA", "theme": "gold"},
    "XAD6.DE": {"sector": "metal", "exchange": "XETRA", "theme": "silver"},
}

LISTED_FUND_THEME_LABELS: dict[str, str] = {
    "us_equity": "US equity",
    "world_equity": "world equity",
    "gold": "gold",
    "silver": "silver",
}


# xang1234 d29437f: a Stock-typed row on the fund sleeve is not a fund.
_STOCK_ROW_TYPES = frozenset({"stock", "equity"})
_FUND_ROW_TYPES = frozenset({"etf", "metal", "fund"})


def is_listed_fund(symbol: str) -> bool:
    """True for a curated ETF or metal ETC (no company earnings)."""
    return str(symbol or "").upper().strip() in LISTED_FUND_SEED


def is_fund_sector(sector: object) -> bool:
    """True when a universe/scan sector is the curated fund sleeve."""
    return str(sector or "").strip().lower() in _FUND_ROW_TYPES


def _row_type(row: Mapping[str, object], *keys: str) -> str:
    for key in keys:
        raw = str(row.get(key) or "").strip().lower()
        if raw:
            return raw
    return ""


def keep_stock_breakout_row(row: object) -> bool:
    """False for curated funds (or fund-typed rows) on the stock breakout list.

    Inverse of the fund-sleeve reject: an ETF near its high is not a stock
    breakout. Non-object rows are not usable breakouts.
    """
    if not isinstance(row, Mapping):
        return False
    if is_listed_fund(str(row.get("symbol") or "")):
        return False
    if is_fund_sector(row.get("sector")) or is_fund_sector(row.get("asset_class")):
        return False
    return True


def keep_listed_fund_row(row: object) -> bool:
    """False for off-allowlist or Stock-typed rows on the fund sleeve.

    xang1234 d29437f: labelling a stock as a fund is a type leak, even when
    the ticker sat on the fund list.
    """
    if not isinstance(row, Mapping):
        return False
    if not is_listed_fund(str(row.get("symbol") or "")):
        return False
    asset = _row_type(row, "asset_class")
    if asset in _STOCK_ROW_TYPES:
        return False
    strategy = _row_type(row, "strategy")
    if strategy == "breakout":
        return False
    return True


def keep_scan_recommendation_row(row: object) -> bool:
    """Drop fund↔stock type leaks from ranked recommendations."""
    if not isinstance(row, Mapping):
        return False
    strategy = _row_type(row, "strategy")
    symbol = str(row.get("symbol") or "")
    if strategy == "fund":
        return keep_listed_fund_row(row)
    if is_listed_fund(symbol):
        return False
    if strategy == "breakout" and (
        is_fund_sector(row.get("sector")) or is_fund_sector(row.get("asset_class"))
    ):
        return False
    return True


def _clean_sleeve_rows(raw: object, keep) -> object:
    if not isinstance(raw, list):
        return raw
    out: list[object] = []
    for row in raw:
        if isinstance(row, Mapping) and not keep(row):
            continue
        out.append(row)
    return out


def clean_opportunity_sleeves(payload: object) -> object:
    """Drop fund rows from stock breakouts and stock-typed rows from funds.

    Non-object slots stay so junk meters still see them. Display / pulse
    honesty — not a new entry gate.
    """
    if not isinstance(payload, dict):
        return payload
    out = dict(payload)
    if "stock_breakouts" in out:
        out["stock_breakouts"] = _clean_sleeve_rows(
            out.get("stock_breakouts"), keep_stock_breakout_row
        )
    if "listed_funds" in out:
        out["listed_funds"] = _clean_sleeve_rows(
            out.get("listed_funds"), keep_listed_fund_row
        )
    if "recommendations" in out:
        out["recommendations"] = _clean_sleeve_rows(
            out.get("recommendations"), keep_scan_recommendation_row
        )
    return out


def listed_fund_theme(symbol: str) -> str:
    """Overlap theme key for a curated fund; empty when unknown."""
    meta = LISTED_FUND_SEED.get(str(symbol or "").upper().strip())
    if not isinstance(meta, dict):
        return ""
    return str(meta.get("theme") or "").strip()


def listed_fund_theme_label(theme: str) -> str:
    """Human label for a theme key (falls back to the key)."""
    key = str(theme or "").strip()
    if not key:
        return ""
    return LISTED_FUND_THEME_LABELS.get(key) or key.replace("_", " ")


def group_listed_fund_themes(
    symbols: Iterable[str],
) -> dict[str, list[str]]:
    """Map theme → unique held symbols (order preserved; unknowns skipped)."""
    out: dict[str, list[str]] = defaultdict(list)
    seen: set[str] = set()
    for raw in symbols:
        sym = str(raw or "").upper().strip()
        if not sym or sym in seen:
            continue
        seen.add(sym)
        theme = listed_fund_theme(sym)
        if theme:
            out[theme].append(sym)
    return dict(out)


def listed_fund_theme_overlaps(
    symbols: Iterable[str],
) -> list[tuple[str, list[str]]]:
    """Themes with ≥2 held names, largest group first (display / risk honesty)."""
    groups = group_listed_fund_themes(symbols)
    overlaps = [
        (theme, syms) for theme, syms in groups.items() if len(syms) >= 2
    ]
    overlaps.sort(key=lambda item: (-len(item[1]), item[0]))
    return overlaps
