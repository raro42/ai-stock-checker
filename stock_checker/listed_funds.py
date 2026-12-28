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

from stock_checker.technical_indicators import (
    _finite_signed,
    _valid_close,
    coerce_score,
)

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
    symbol = str(row.get("symbol") or "")
    if is_listed_fund(symbol):
        return False
    if is_fund_sector(row.get("sector")) or is_fund_sector(row.get("asset_class")):
        return False
    from stock_checker.symbol_filters import is_paper_equity_symbol

    return is_paper_equity_symbol(symbol)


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
    from stock_checker.market_hours import is_crypto_symbol
    from stock_checker.symbol_filters import is_paper_equity_symbol

    if is_crypto_symbol(symbol):
        return True
    return is_paper_equity_symbol(symbol)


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


LISTED_FUNDS_REPORT_HEADING = "LISTED FUNDS (ETF / metal ETC)"


def listed_funds_in_report(body: object) -> bool:
    """True when a human scan report already names the fund sleeve."""
    return isinstance(body, str) and LISTED_FUNDS_REPORT_HEADING in body


def _report_price(value: object) -> str:
    if not _valid_close(value):
        return f"{'n/a':>10}"
    return f"€{float(value):>10.2f}"


def _report_pct(value: object) -> str:
    if not _finite_signed(value):
        return f"{'n/a':>10}"
    # Rec notes already sign ``+0.70% 24h`` / ``-1.67% from 52w high``.
    return f"{float(value):>+9.2f}%"


def _report_score(value: object) -> str:
    score = coerce_score(value)
    if score is None:
        return f"{'n/a':>8}"
    return f"{score:>8.1f}"


def report_risk_note(note: object, *, listed_fund: bool = False) -> str:
    """Stored sleeve risk note for a scan-table row.

    Rec cards and chips already print ``stop atr`` / ``risk n/a (stop ≥ entry)``.
    Bare crypto/breakout ``risk n/a`` stays omitted, matching rec why.
    """
    text = str(note or "").strip()
    if not text:
        return ""
    if not listed_fund and text == "risk n/a":
        return ""
    return text


def listed_funds_report_lines(results: object) -> list[str]:
    """Human report block for the listed-fund sleeve.

    Missing ``listed_funds`` speaks incomplete, not a quiet empty fund day.
    Bool/gap marks speak n/a. Display only — not a gate.
    """
    lines = [
        "=" * 80,
        LISTED_FUNDS_REPORT_HEADING,
        "=" * 80,
    ]
    if not isinstance(results, dict) or not isinstance(
        results.get("listed_funds"), list
    ):
        lines.append(
            "Listed-fund sleeve missing from this scan — coverage incomplete, "
            "not a quiet empty fund day."
        )
        lines.append("")
        return lines
    rows = [row for row in results["listed_funds"] if isinstance(row, Mapping)]
    if not rows:
        lines.append("No listed-fund rows this scan.")
        lines.append("")
        return lines
    lines.append(
        f"{'Symbol':<10} {'Theme':<16} {'Price':<12} {'24h%':<10} "
        f"{'From High':<12} {'Score':<10} {'Risk'}"
    )
    lines.append("-" * 80)
    for row in rows:
        theme = listed_fund_theme_label(str(row.get("theme") or "")) or str(
            row.get("asset_class") or row.get("sector") or "fund"
        )
        chg = row.get("daily_change_pct")
        if chg is None:
            chg = row.get("change_24h")
        risk = report_risk_note(row.get("risk_note"), listed_fund=True)
        risk_bit = f"  {risk}" if risk else ""
        lines.append(
            f"{str(row.get('symbol') or ''):<10} {theme:<16} "
            f"{_report_price(row.get('price'))} {_report_pct(chg)} "
            f"{_report_pct(row.get('pct_from_high'))} {_report_score(row.get('score'))}"
            f"{risk_bit}"
        )
    lines.append("")
    return lines


def listed_funds_report_block(results: object) -> str:
    """Joined report block, including a trailing newline."""
    return "\n".join(listed_funds_report_lines(results)) + "\n"


def listed_funds_summary_line(results: object) -> str:
    """SUMMARY count, or incomplete when the sleeve key is missing."""
    if not isinstance(results, dict) or not isinstance(
        results.get("listed_funds"), list
    ):
        return "  Total Listed Funds: incomplete"
    n = sum(1 for row in results["listed_funds"] if isinstance(row, Mapping))
    return f"  Total Listed Funds: {n}"


def _listed_fund_day_chg(row: Mapping[str, object]) -> float | None:
    """Readable fund 24h %; bool/gap stay unavailable (never True→+1%)."""
    for key in ("daily_change_pct", "change_24h", "change_pct"):
        value = row.get(key)
        if _finite_signed(value):
            return float(value)  # type: ignore[arg-type]
    return None


def listed_fund_scan_ad(rows: object) -> dict[str, int] | None:
    """Fund-sleeve A/D from readable day change. Missing % is not a flat.

    Coverage ``funds 7`` is how many names priced. Stock A/D 84% can hide
    a split fund sleeve (equity funds up, metals down). Bool rows stay
    silent. Display only — not a breadth gate.
    """
    if isinstance(rows, bool) or not isinstance(rows, list):
        return None
    up = down = flat = 0
    seen = False
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        chg = _listed_fund_day_chg(row)
        if chg is None:
            continue
        seen = True
        if chg > 0:
            up += 1
        elif chg < 0:
            down += 1
        else:
            flat += 1
    if not seen:
        return None
    return {
        "fund_scan_up": up,
        "fund_scan_down": down,
        "fund_scan_flat": flat,
    }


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
