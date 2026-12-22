#!/usr/bin/env python3
"""
Dynamic stock universe manager.
Discovers, persists, and manages the full stock universe on disk.
"""

import json
from datetime import datetime, timedelta
from typing import List, Dict
from pathlib import Path

from stock_checker.german_universe import GERMAN_XETRA_SEED
from stock_checker.listed_funds import LISTED_FUND_SEED, is_listed_fund
from stock_checker.secret_redact import safe_exc_text
from stock_checker.symbol_filters import is_paper_equity_symbol

# Yahoo US screens are not a Xetra listing file. Compare prune baselines
# as MIC-lite venues (xang1234 ae9c507), not raw NYSE vs "US" strings.
_US_VENUE_EXCHANGES = frozenset(
    {
        "US",
        "NASDAQ",
        "NYSE",
        "AMEX",
        "ARCA",
        "BATS",
        "NYSEARCA",
        "XNYS",
        "XNAS",
        "ARCX",
    }
)
_XETR_VENUE_EXCHANGES = frozenset({"XETRA", "XETR", "FRA", "GER", "DE"})
YAHOO_MOVER_SNAPSHOT_VENUE = "US"
# Weekday breakout batch defaults (weekend uses 100 / 48 inside MarketScanner).
DEFAULT_SCAN_BATCH_LIMIT = 30
DEFAULT_SCAN_MAX_AGE_HOURS = 24
# Cap Yahoo mover adds per discovery call (universe bloat guard).
DEFAULT_YAHOO_MAX_NEW = 40


def _coerce_scan_batch_limit(
    value: object, default: int = DEFAULT_SCAN_BATCH_LIMIT
) -> int:
    """Scan batch size, or ``default`` when bool/gap.

    tradermonty #700/#655 + xang1234/portfolio AI: ``int(True)→1`` must not
    invent a one-name breakout cycle after Yahoo screen knobs already refused
    thin mover spends.
    """
    from stock_checker.technical_indicators import coerce_nonneg_int

    n = coerce_nonneg_int(value)
    if n is None or n < 1:
        return int(default)
    return n


def _coerce_scan_max_age_hours(
    value: object, default: int = DEFAULT_SCAN_MAX_AGE_HOURS
) -> int:
    """Re-scan age hours, or ``default`` when bool/gap.

    tradermonty #700/#655 + xang1234/portfolio AI: ``int(True)→1`` must not
    invent a 1h "already scanned" band that empties the weekday batch.
    """
    from stock_checker.technical_indicators import coerce_nonneg_int

    n = coerce_nonneg_int(value)
    if n is None or n < 1:
        return int(default)
    return n


def _coerce_yahoo_max_new(
    value: object, default: int = DEFAULT_YAHOO_MAX_NEW
) -> int:
    """Yahoo mover add cap, or ``default`` when bool/gap.

    tradermonty #700/#655 + xang1234/portfolio AI: ``int(True)→1`` must not
    invent a one-name universe grow (mover-count peer).
    """
    from stock_checker.technical_indicators import coerce_nonneg_int

    n = coerce_nonneg_int(value)
    if n is None or n < 1:
        return int(default)
    return n


def count_live_paper_scan_names(universe: object) -> int | None:
    """Live paper scan names: curated US/Xetra/funds plus BTC/ETH.

    ``None`` when the universe payload has no stocks map — missing is not a
    quiet zero. Off-venue leftovers such as ``OR.PA`` do not count.
    """
    if not isinstance(universe, dict):
        return None
    stocks = universe.get("stocks")
    if not isinstance(stocks, dict):
        return None
    from stock_checker.crypto_policy import LIVE_CRYPTO_SYMBOLS

    equity_n = sum(1 for symbol in stocks if is_paper_equity_symbol(str(symbol)))
    return equity_n + len(LIVE_CRYPTO_SYMBOLS)


def stock_cycle_equity_names(universe: object) -> list[str] | None:
    """Stock-cycle names: paper equities minus listed funds.

    Funds and BTC/ETH scan every pass; this list is the rotating breakout
    cycle. ``None`` when the universe payload has no stocks map.
    """
    if not isinstance(universe, dict):
        return None
    stocks = universe.get("stocks")
    if not isinstance(stocks, dict):
        return None
    return [
        str(symbol)
        for symbol in stocks
        if is_paper_equity_symbol(str(symbol)) and not is_listed_fund(str(symbol))
    ]


def count_stock_cycle_progress(
    universe: object, scan_history: object
) -> tuple[int | None, int | None]:
    """Return ``(scanned_in_cycle, cycle_total)`` for the rotating stock scan.

    Scanned counts only names still on the current cycle list, so leftover
    history keys cannot inflate progress. ``(None, None)`` when the universe
    is missing a stocks map.
    """
    names = stock_cycle_equity_names(universe)
    if names is None:
        return None, None
    scanned_map: dict = {}
    if isinstance(scan_history, dict):
        raw = scan_history.get("scanned")
        if isinstance(raw, dict):
            scanned_map = raw
    scanned = sum(1 for symbol in names if symbol in scanned_map)
    return scanned, len(names)


def format_scan_cycle_line(
    scanned_n: object,
    total_n: object,
    *,
    universe_present: bool = False,
    history_present: bool = False,
    history_ok: bool = True,
    batch_n: object = None,
    priced_n: object = None,
) -> str:
    """Speak rotating stock-cycle progress beside live scan size.

    Bare ``history covers 200 names`` hides the cycle denominator. Funds and
    crypto are not in this count. Bool counts stay silent rather than
    inventing ``True→1``. ``this pass N`` speaks when the latest batch is
    smaller or larger than the cycle — ``227/227`` after a leftover 27-name
    pass is not a 227-name scan. ``N/M priced`` speaks when that pass asked
    more names than it priced, even if ``this pass`` stays silent because
    the batch equals the cycle total.
    """
    scanned = (
        scanned_n
        if isinstance(scanned_n, int) and not isinstance(scanned_n, bool)
        else None
    )
    total = (
        total_n
        if isinstance(total_n, int) and not isinstance(total_n, bool)
        else None
    )
    if total is None:
        return "universe unreadable" if universe_present else "universe missing"
    if total < 0:
        total = 0
    if not history_ok:
        gap = "cycle unreadable" if history_present else "cycle missing"
        return f"{gap} · {total} cycle stocks"
    if scanned is None:
        scanned = 0
    if scanned < 0:
        scanned = 0
    if scanned > total:
        scanned = total
    pending = total - scanned
    if pending:
        line = f"cycle {scanned}/{total} stocks · {pending} unscanned"
    else:
        line = f"cycle {scanned}/{total} stocks"
    batch = (
        batch_n
        if isinstance(batch_n, int) and not isinstance(batch_n, bool)
        else None
    )
    if batch is not None and batch >= 0 and total and batch != total:
        line = f"{line} · this pass {batch}"
    priced_bit = stock_batch_priced_coverage_bit(priced_n, batch)
    if priced_bit:
        return f"{line} · {priced_bit}"
    return line


def format_scan_coverage_line(
    live_n: object, ever_n: object, *, universe_present: bool = False
) -> str:
    """Speak live scan size beside the historical ever-scanned cache.

    A leftover cache of altcoins / dropped names is not the live universe.
    Bool counts stay silent rather than inventing ``True→1``.
    """
    live = live_n if isinstance(live_n, int) and not isinstance(live_n, bool) else None
    ever = ever_n if isinstance(ever_n, int) and not isinstance(ever_n, bool) else 0
    if ever < 0:
        ever = 0
    if live is None:
        gap = "universe unreadable" if universe_present else "universe missing"
        if ever:
            return f"{gap} · {ever} ever scanned"
        return gap
    if live < 0:
        live = 0
    if ever and ever != live:
        return f"{live} live scan · {ever} ever scanned"
    return f"{live} live scan"


def join_scan_coverage_line(coverage_line: object, cycle_line: object) -> str:
    """Join live-scan size with cycle progress the way Screener already does."""
    if isinstance(coverage_line, bool) or isinstance(cycle_line, bool):
        coverage_line = "" if isinstance(coverage_line, bool) else coverage_line
        cycle_line = "" if isinstance(cycle_line, bool) else cycle_line
    cov = str(coverage_line or "").strip()
    cyc = str(cycle_line or "").strip()
    if not cov:
        return cyc
    if cyc and cyc not in ("universe missing", "universe unreadable") and cyc not in cov:
        return f"{cov} · {cyc}"
    return cov


def _coverage_count(value: object) -> int | None:
    """Non-neg coverage count; bool/gap stay refused rather than ``True→1``."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def stock_batch_priced_coverage_bit(priced: object, batch: object) -> str:
    """Speak ``N/M priced`` when a pass asked more names than it priced."""
    priced_n = _coverage_count(priced)
    batch_n = _coverage_count(batch)
    if priced_n is None or batch_n is None or priced_n >= batch_n:
        return ""
    return f"{priced_n}/{batch_n} priced"


def _sleeve_row_count(rows: object) -> int | None:
    """Published sleeve length; bool/non-list stay silent."""
    if isinstance(rows, bool) or not isinstance(rows, list):
        return None
    return len(rows)


def sleeve_scan_coverage_bit(priced: object, asked: object, noun: str) -> str:
    """Speak a fund/crypto sleeve count, or ``N/M priced`` when a name skipped."""
    priced_n = _coverage_count(priced)
    asked_n = _coverage_count(asked)
    label = str(noun or "").strip()
    if priced_n is None or asked_n is None or asked_n <= 0 or not label:
        return ""
    if priced_n < asked_n:
        return f"{priced_n}/{asked_n} {label} priced"
    return f"{label} {priced_n}"


def _paper_fund_asked() -> int:
    return len(LISTED_FUND_SEED)


def _paper_crypto_asked() -> int:
    from stock_checker.crypto_policy import LIVE_CRYPTO_SYMBOLS

    return len(LIVE_CRYPTO_SYMBOLS)


def scan_sleeve_coverage_bits(doc: object) -> str:
    """Fund + crypto pass bits from pulse stamps, else published sleeves.

    ``this pass 27`` is the rotating stock batch. Funds and BTC/ETH scan
    every pass; a coverage line that omits them reads as a stock-only scan.
    Missing sleeves stay silent rather than inventing the seed size.
    """
    payload = doc if isinstance(doc, dict) else {}
    pulse = payload.get("stock_scan_pulse")
    pulse_doc = pulse if isinstance(pulse, dict) else {}
    fund_n = _coverage_count(pulse_doc.get("fund_scan_n"))
    fund_asked = _coverage_count(pulse_doc.get("fund_scan_batch"))
    if fund_n is None:
        fund_n = _sleeve_row_count(payload.get("listed_funds"))
    if fund_asked is None and fund_n is not None:
        fund_asked = _paper_fund_asked()
    crypto_n = _coverage_count(pulse_doc.get("crypto_scan_n"))
    crypto_asked = _coverage_count(pulse_doc.get("crypto_scan_batch"))
    if crypto_n is None:
        crypto_n = _sleeve_row_count(payload.get("crypto_leaders"))
    if crypto_asked is None and crypto_n is not None:
        crypto_asked = _paper_crypto_asked()
    bits = [
        bit
        for bit in (
            sleeve_scan_coverage_bit(fund_n, fund_asked, "funds"),
            sleeve_scan_coverage_bit(crypto_n, crypto_asked, "crypto"),
        )
        if bit
    ]
    return " · ".join(bits)


def append_scan_sleeve_coverage(line: object, doc: object) -> str:
    """Append fund/crypto pass bits when a coverage line omitted those sleeves."""
    if isinstance(line, bool) or line is None:
        text = ""
    else:
        text = str(line).strip()
    bits = scan_sleeve_coverage_bits(doc)
    if not bits:
        return text
    if bits in text:
        return text
    if not text:
        return bits
    return f"{text} · {bits}"


def ensure_coverage_priced(line: object, pulse: object) -> str:
    """Append that day's ``N/M priced`` when a coverage line omitted the skip.

    A live stamp can already say ``this pass 100`` while two names had no
    price. Do not invent today's cycle, and do not double-speak a bit that
    pulse backfill already named. A fund/crypto ``priced`` skip is not the
    stock-batch skip.
    """
    if isinstance(line, bool) or line is None:
        text = ""
    else:
        text = str(line).strip()
    pulse_doc = pulse if isinstance(pulse, dict) else {}
    bit = stock_batch_priced_coverage_bit(
        pulse_doc.get("stock_scan_n"), pulse_doc.get("stock_scan_batch")
    )
    if not bit:
        return text
    if bit in text:
        return text
    stock_priced_spoken = any(
        token.endswith(" priced")
        and " funds " not in f" {token} "
        and " crypto " not in f" {token} "
        for token in text.split(" · ")
    )
    if stock_priced_spoken:
        return text
    if not text or text == "scan coverage missing":
        return pulse_coverage_backfill(pulse_doc) or text
    return f"{text} · {bit}"


def coverage_in_report(text: object) -> bool:
    """True when a human scan report already names live scan or this-pass size."""
    if isinstance(text, bool) or text is None:
        return False
    blob = str(text)
    return "live scan" in blob or "this pass " in blob or "scan coverage missing" in blob


def speak_unstamped_scan_coverage(line: object) -> str:
    """Name missing live-scan / cycle stamps instead of a this-pass-only claim.

    Older archives can honestly backfill ``this pass 30`` from that day's
    pulse. A line that stops there reads as a complete scan. Do not invent
    today's live universe or cycle onto the report; speak the missing stamps.
    """
    if isinstance(line, bool) or line is None:
        return ""
    text = str(line).strip()
    if not text:
        return ""
    if text == "scan coverage missing" or text.startswith("scan coverage missing"):
        return text
    live_named = (
        "live scan" in text
        or "universe missing" in text
        or "universe unreadable" in text
        or "live-scan stamp missing" in text
    )
    cycle_named = (
        "cycle stamp missing" in text
        or "cycle missing" in text
        or "cycle unreadable" in text
        or any(
            token.startswith("cycle ") and len(token) > 6 and token[6].isdigit()
            for token in text.split(" · ")
        )
    )
    bits: list[str] = []
    if not live_named:
        bits.append("live-scan stamp missing")
    if not cycle_named:
        bits.append("cycle stamp missing")
    if not bits:
        return text
    return " · ".join([*bits, text])


def pulse_coverage_backfill(pulse: object) -> str:
    """Speak this-pass / priced from a day's pulse without inventing cycle."""
    if not isinstance(pulse, dict):
        return ""
    batch_n = _coverage_count(pulse.get("stock_scan_batch"))
    if batch_n is None:
        return ""
    line = f"this pass {batch_n}"
    priced_bit = stock_batch_priced_coverage_bit(pulse.get("stock_scan_n"), batch_n)
    if priced_bit:
        return f"{line} · {priced_bit}"
    return line


def inject_scan_coverage_into_report(body: object, coverage_line: object) -> str:
    """Stamp Coverage into an older report body that omitted the scan size.

    A scan-log header can already speak this-pass size while the copied
    report still lists names with no denominator. Do not rewrite a body
    that already has Coverage, and do not invent a line from a bool.
    An existing Coverage line that omitted a priced skip is upgraded by
    ``upgrade_scan_coverage_in_report``.
    """
    if isinstance(body, bool) or body is None:
        return ""
    text = str(body)
    if isinstance(coverage_line, bool) or coverage_line is None:
        return text
    line = str(coverage_line).strip()
    if not line or "Coverage:" in text:
        return text
    stamp = f"  Coverage: {line}"
    lines = text.splitlines()
    insert_at = None
    last_summary = None
    in_summary = False
    for idx, raw_line in enumerate(lines):
        stripped = raw_line.strip()
        if stripped == "SUMMARY:":
            in_summary = True
            last_summary = idx
            continue
        if in_summary:
            if not stripped:
                continue
            if stripped.startswith("="):
                break
            last_summary = idx
    if last_summary is not None:
        insert_at = last_summary + 1
    else:
        for idx, raw_line in enumerate(lines):
            if raw_line.startswith("Session:") or raw_line.startswith("Generated:"):
                insert_at = idx + 1
    if insert_at is None:
        return text
    lines.insert(insert_at, stamp)
    rebuilt = "\n".join(lines)
    if text.endswith("\n") and not rebuilt.endswith("\n"):
        rebuilt += "\n"
    return rebuilt


def upgrade_scan_coverage_in_report(body: object, coverage_line: object) -> str:
    """Rewrite an existing Coverage line when display honesty added a priced skip."""
    if isinstance(body, bool) or body is None:
        return ""
    text = str(body)
    if isinstance(coverage_line, bool) or coverage_line is None:
        return text
    line = str(coverage_line).strip()
    if not line:
        return text
    if "Coverage:" not in text:
        return inject_scan_coverage_into_report(text, line)
    lines = text.splitlines()
    for idx, raw_line in enumerate(lines):
        if "Coverage:" not in raw_line:
            continue
        prefix = raw_line.split("Coverage:", 1)[0]
        lines[idx] = f"{prefix}Coverage: {line}"
        rebuilt = "\n".join(lines)
        if text.endswith("\n") and not rebuilt.endswith("\n"):
            rebuilt += "\n"
        return rebuilt
    return text


def scan_coverage_backfill_line(doc: object) -> str:
    """Coverage for an older report: stamped line, else pulse, else missing."""
    if not isinstance(doc, dict):
        return "scan coverage missing"
    pulse = doc.get("stock_scan_pulse")
    stamped = doc.get("scan_report_coverage")
    if isinstance(stamped, str) and stamped.strip() and not isinstance(stamped, bool):
        return append_scan_sleeve_coverage(
            ensure_coverage_priced(stamped.strip(), pulse), doc
        )
    joined = join_scan_coverage_line(
        doc.get("scan_coverage_line"), doc.get("scan_cycle_line")
    )
    if joined:
        return append_scan_sleeve_coverage(
            ensure_coverage_priced(joined, pulse), doc
        )
    pulse_line = pulse_coverage_backfill(pulse)
    if pulse_line:
        return append_scan_sleeve_coverage(
            ensure_coverage_priced(pulse_line, pulse), doc
        )
    sleeved = append_scan_sleeve_coverage("scan coverage missing", doc)
    if sleeved:
        return sleeved
    return "scan coverage missing"


def _read_json_object(path: Path) -> tuple[dict, str]:
    if not path.is_file():
        return {}, "missing"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}, "damaged"
    if not isinstance(doc, dict):
        return {}, "damaged"
    return doc, "ok"


def build_scan_coverage_pack(
    universe: object,
    scan_history: object,
    scanned_symbols: object,
    pulse: object = None,
    opportunities: object = None,
    *,
    universe_present: bool = False,
    history_present: bool = False,
    history_ok: bool = True,
) -> dict:
    """Stamp live scan size + cycle progress for desk, Charts, and scan reports."""
    live = count_live_paper_scan_names(universe) if universe_present else None
    if universe_present and live is None:
        live = None
    ever = (
        len(scanned_symbols)
        if isinstance(scanned_symbols, dict)
        else 0
    )
    coverage = format_scan_coverage_line(
        live, ever, universe_present=universe_present
    )
    cycle_scanned, cycle_total = (
        count_stock_cycle_progress(universe, scan_history)
        if universe_present
        else (None, None)
    )
    batch_n = None
    priced_n = None
    if isinstance(pulse, dict):
        batch_n = pulse.get("stock_scan_batch")
        priced_n = pulse.get("stock_scan_n")
    cycle = format_scan_cycle_line(
        cycle_scanned,
        cycle_total,
        universe_present=universe_present,
        history_present=history_present,
        history_ok=history_ok,
        batch_n=batch_n,
        priced_n=priced_n,
    )
    sleeve_doc: dict = {}
    if isinstance(opportunities, dict):
        sleeve_doc.update(opportunities)
    if isinstance(pulse, dict):
        sleeve_doc["stock_scan_pulse"] = pulse
    cycle = append_scan_sleeve_coverage(cycle, sleeve_doc)
    return {
        "scan_coverage_line": coverage,
        "scan_cycle_line": cycle,
        "scan_report_coverage": join_scan_coverage_line(coverage, cycle),
        "live_scan_symbols": live,
        "scanned_symbols": ever,
        "scan_cycle_scanned": cycle_scanned,
        "scan_cycle_total": cycle_total,
    }


def scan_coverage_from_data_dir(
    data_dir: object, pulse: object = None, opportunities: object = None
) -> dict:
    """Load universe / cycle / ever-scanned files and stamp coverage."""
    root = Path(str(data_dir or "."))
    universe, universe_state = _read_json_object(root / "stock_universe.json")
    history, history_state = _read_json_object(root / "stock_scan_history.json")
    scanned, scanned_state = _read_json_object(root / "scanned_symbols.json")
    latest_doc: dict | None = None
    if pulse is None or not isinstance(opportunities, dict):
        latest, latest_state = _read_json_object(
            root / "archive" / "opportunities_latest.json"
        )
        if latest_state == "ok":
            latest_doc = latest
            if pulse is None:
                pulse = latest.get("stock_scan_pulse")
    opp_doc = opportunities if isinstance(opportunities, dict) else latest_doc
    return build_scan_coverage_pack(
        universe if universe_state == "ok" else {},
        history if history_state == "ok" else {},
        scanned if scanned_state == "ok" else {},
        pulse,
        opp_doc,
        universe_present=universe_state != "missing",
        history_present=history_state != "missing",
        history_ok=history_state == "ok",
    )


def listing_venue(symbol: str, exchange: str = "") -> str:
    """Normalize listing to US / XETR / other (MIC-lite).

    ``.DE`` suffix wins over a stamped US tag so a Yahoo US snapshot cannot
    deactivate a Xetra row. Unknown exchanges stay distinct from US.
    Off-venue suffixes such as ``.PA`` are not a silent US default.
    """
    sym = str(symbol or "").strip().upper()
    if sym.endswith(".DE"):
        return "XETR"
    if "." in sym and not is_paper_equity_symbol(sym):
        return sym.rsplit(".", 1)[-1] or "OTHER"
    ex = str(exchange or "").strip().upper()
    if ex in _XETR_VENUE_EXCHANGES:
        return "XETR"
    if not ex or ex in _US_VENUE_EXCHANGES:
        return "US"
    return ex


class StockUniverseManager:
    """Manage dynamic stock universe with disk persistence."""

    def __init__(self, data_dir: str = "/data"):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(exist_ok=True)

        self.universe_file = self.data_dir / "stock_universe.json"
        self.scan_history_file = self.data_dir / "stock_scan_history.json"

        # Load or initialize universe
        self.universe = self._load_universe()
        self.scan_history = self._load_scan_history()

        # Seed with initial stocks if universe is empty
        if not self.universe.get("stocks"):
            self._seed_initial_universe()

    def _load_universe(self) -> Dict:
        """Load stock universe from disk."""
        if self.universe_file.exists():
            try:
                with open(self.universe_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                print(f"⚠️  Error loading universe: {safe_exc_text(e)}")
                return self._create_empty_universe()
        return self._create_empty_universe()

    def _create_empty_universe(self) -> Dict:
        """Create empty universe structure."""
        return {
            "last_updated": datetime.now().isoformat(),
            "total_stocks": 0,
            "stocks": {},  # symbol -> {"sector": str, "exchange": str, "added": timestamp}
            "sectors": {},  # sector -> [symbols]
            "exchanges": {}  # exchange -> [symbols]
        }

    def _save_universe(self):
        """Save universe to disk."""
        self.universe["last_updated"] = datetime.now().isoformat()
        self.universe["total_stocks"] = len(self.universe["stocks"])

        with open(self.universe_file, "w", encoding="utf-8") as f:
            json.dump(self.universe, f, indent=2)

    def _load_scan_history(self) -> Dict:
        """Load scan history from disk."""
        if self.scan_history_file.exists():
            try:
                with open(self.scan_history_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                print(f"⚠️  Error loading scan history: {safe_exc_text(e)}")
                return {"scanned": {}, "last_full_cycle": None}
        return {"scanned": {}, "last_full_cycle": None}

    def _save_scan_history(self):
        """Save scan history to disk."""
        with open(self.scan_history_file, "w", encoding="utf-8") as f:
            json.dump(self.scan_history, f, indent=2)

    def _seed_initial_universe(self):
        """Seed with initial comprehensive stock list."""
        print("🌱 Seeding initial stock universe...")

        initial_stocks = {
            # US Mega Cap Tech
            "AAPL": {"sector": "technology", "exchange": "NASDAQ"},
            "MSFT": {"sector": "technology", "exchange": "NASDAQ"},
            "GOOGL": {"sector": "technology", "exchange": "NASDAQ"},
            "AMZN": {"sector": "technology", "exchange": "NASDAQ"},
            "NVDA": {"sector": "technology", "exchange": "NASDAQ"},
            "META": {"sector": "technology", "exchange": "NASDAQ"},
            "TSLA": {"sector": "automotive", "exchange": "NASDAQ"},
            "ORCL": {"sector": "technology", "exchange": "NYSE"},
            "ADBE": {"sector": "technology", "exchange": "NASDAQ"},
            "CRM": {"sector": "technology", "exchange": "NYSE"},
            "NFLX": {"sector": "entertainment", "exchange": "NASDAQ"},
            "DIS": {"sector": "entertainment", "exchange": "NYSE"},

            # Semiconductors
            "AMD": {"sector": "semiconductor", "exchange": "NASDAQ"},
            "INTC": {"sector": "semiconductor", "exchange": "NASDAQ"},
            "QCOM": {"sector": "semiconductor", "exchange": "NASDAQ"},
            "AVGO": {"sector": "semiconductor", "exchange": "NASDAQ"},
            "TSM": {"sector": "semiconductor", "exchange": "NYSE"},
            "ASML": {"sector": "semiconductor", "exchange": "NASDAQ"},
            "MU": {"sector": "semiconductor", "exchange": "NASDAQ"},
            "AMAT": {"sector": "semiconductor", "exchange": "NASDAQ"},
            "LRCX": {"sector": "semiconductor", "exchange": "NASDAQ"},
            "KLAC": {"sector": "semiconductor", "exchange": "NASDAQ"},
            "MRVL": {"sector": "semiconductor", "exchange": "NASDAQ"},
            "ON": {"sector": "semiconductor", "exchange": "NASDAQ"},

            # AI & Cloud
            "PLTR": {"sector": "ai", "exchange": "NYSE"},
            "AI": {"sector": "ai", "exchange": "NYSE"},
            "SNOW": {"sector": "cloud", "exchange": "NYSE"},
            "NET": {"sector": "cloud", "exchange": "NYSE"},
            "DDOG": {"sector": "cloud", "exchange": "NASDAQ"},
            "CRWD": {"sector": "cybersecurity", "exchange": "NASDAQ"},
            "ZS": {"sector": "cybersecurity", "exchange": "NASDAQ"},
            "S": {"sector": "cloud", "exchange": "NYSE"},
            "PANW": {"sector": "cybersecurity", "exchange": "NASDAQ"},
            "FTNT": {"sector": "cybersecurity", "exchange": "NASDAQ"},

            # Finance
            "JPM": {"sector": "banking", "exchange": "NYSE"},
            "BAC": {"sector": "banking", "exchange": "NYSE"},
            "GS": {"sector": "banking", "exchange": "NYSE"},
            "MS": {"sector": "banking", "exchange": "NYSE"},
            "V": {"sector": "payments", "exchange": "NYSE"},
            "MA": {"sector": "payments", "exchange": "NYSE"},
            "AXP": {"sector": "payments", "exchange": "NYSE"},
            "C": {"sector": "banking", "exchange": "NYSE"},
            "WFC": {"sector": "banking", "exchange": "NYSE"},
            "BLK": {"sector": "asset_management", "exchange": "NYSE"},
            "SCHW": {"sector": "brokerage", "exchange": "NYSE"},
            "USB": {"sector": "banking", "exchange": "NYSE"},

            # Energy
            "XOM": {"sector": "energy", "exchange": "NYSE"},
            "CVX": {"sector": "energy", "exchange": "NYSE"},
            "COP": {"sector": "energy", "exchange": "NYSE"},
            "SLB": {"sector": "energy", "exchange": "NYSE"},
            "OXY": {"sector": "energy", "exchange": "NYSE"},
            "EOG": {"sector": "energy", "exchange": "NYSE"},
            "MPC": {"sector": "energy", "exchange": "NYSE"},
            "PSX": {"sector": "energy", "exchange": "NYSE"},
            "VLO": {"sector": "energy", "exchange": "NYSE"},
            "HAL": {"sector": "energy", "exchange": "NYSE"},
            "BKR": {"sector": "energy", "exchange": "NASDAQ"},

            # Consumer
            "WMT": {"sector": "retail", "exchange": "NYSE"},
            "TGT": {"sector": "retail", "exchange": "NYSE"},
            "COST": {"sector": "retail", "exchange": "NASDAQ"},
            "NKE": {"sector": "apparel", "exchange": "NYSE"},
            "LULU": {"sector": "apparel", "exchange": "NASDAQ"},
            "HD": {"sector": "retail", "exchange": "NYSE"},
            "LOW": {"sector": "retail", "exchange": "NYSE"},
            "MCD": {"sector": "restaurant", "exchange": "NYSE"},
            "SBUX": {"sector": "restaurant", "exchange": "NASDAQ"},
            "CMG": {"sector": "restaurant", "exchange": "NYSE"},
            "BKNG": {"sector": "travel", "exchange": "NASDAQ"},
            "MAR": {"sector": "hospitality", "exchange": "NASDAQ"},

            # Healthcare
            "UNH": {"sector": "healthcare", "exchange": "NYSE"},
            "JNJ": {"sector": "healthcare", "exchange": "NYSE"},
            "LLY": {"sector": "pharma", "exchange": "NYSE"},
            "ABBV": {"sector": "pharma", "exchange": "NYSE"},
            "PFE": {"sector": "pharma", "exchange": "NYSE"},
            "TMO": {"sector": "healthcare", "exchange": "NYSE"},
            "ABT": {"sector": "healthcare", "exchange": "NYSE"},
            "DHR": {"sector": "healthcare", "exchange": "NYSE"},
            "BMY": {"sector": "pharma", "exchange": "NYSE"},
            "AMGN": {"sector": "biotech", "exchange": "NASDAQ"},
            "GILD": {"sector": "biotech", "exchange": "NASDAQ"},
            "VRTX": {"sector": "biotech", "exchange": "NASDAQ"},

            # Crypto Stocks
            "COIN": {"sector": "crypto", "exchange": "NASDAQ"},
            "MSTR": {"sector": "crypto", "exchange": "NASDAQ"},
            "MARA": {"sector": "crypto", "exchange": "NASDAQ"},
            "RIOT": {"sector": "crypto", "exchange": "NASDAQ"},
            "HUT": {"sector": "crypto", "exchange": "NASDAQ"},
            "CLSK": {"sector": "crypto", "exchange": "NASDAQ"},
            "BITF": {"sector": "crypto", "exchange": "NASDAQ"},
            "CIFR": {"sector": "crypto", "exchange": "NASDAQ"},

            # German Xetra (.DE) + US-listed ADR / dual names
            **GERMAN_XETRA_SEED,
            "SAP": {"sector": "technology", "exchange": "NYSE"},
            "SHEL": {"sector": "energy", "exchange": "NYSE"},
            "BP": {"sector": "energy", "exchange": "NYSE"},

            # Industrial
            "BA": {"sector": "aerospace", "exchange": "NYSE"},
            "CAT": {"sector": "machinery", "exchange": "NYSE"},
            "DE": {"sector": "agriculture", "exchange": "NYSE"},
            "GE": {"sector": "industrial", "exchange": "NYSE"},
            "HON": {"sector": "industrial", "exchange": "NASDAQ"},
            "LMT": {"sector": "defense", "exchange": "NYSE"},
            "RTX": {"sector": "defense", "exchange": "NYSE"},
            "UPS": {"sector": "logistics", "exchange": "NYSE"},
            "FDX": {"sector": "logistics", "exchange": "NYSE"},
            "MMM": {"sector": "industrial", "exchange": "NYSE"},
            "EMR": {"sector": "industrial", "exchange": "NYSE"},
            "ETN": {"sector": "industrial", "exchange": "NYSE"},

            # Large-cap refresh (2026-08) — liquid names missing from older seed
            "IBM": {"sector": "technology", "exchange": "NYSE"},
            "CSCO": {"sector": "technology", "exchange": "NASDAQ"},
            "ACN": {"sector": "technology", "exchange": "NYSE"},
            "NOW": {"sector": "cloud", "exchange": "NYSE"},
            "INTU": {"sector": "software", "exchange": "NASDAQ"},
            "TXN": {"sector": "semiconductor", "exchange": "NASDAQ"},
            "ADI": {"sector": "semiconductor", "exchange": "NASDAQ"},
            "ISRG": {"sector": "healthcare", "exchange": "NASDAQ"},
            "SYK": {"sector": "healthcare", "exchange": "NYSE"},
            "MDT": {"sector": "healthcare", "exchange": "NYSE"},
            "PEP": {"sector": "consumer", "exchange": "NASDAQ"},
            "KO": {"sector": "consumer", "exchange": "NYSE"},
            "PG": {"sector": "consumer", "exchange": "NYSE"},
            "PM": {"sector": "consumer", "exchange": "NYSE"},
            "TMUS": {"sector": "telecom", "exchange": "NASDAQ"},
            "VZ": {"sector": "telecom", "exchange": "NYSE"},
            "T": {"sector": "telecom", "exchange": "NYSE"},
            "UBER": {"sector": "travel", "exchange": "NYSE"},
            "ABNB": {"sector": "travel", "exchange": "NASDAQ"},
            "SHOP": {"sector": "retail", "exchange": "NYSE"},
            "MELI": {"sector": "retail", "exchange": "NASDAQ"},
            "APP": {"sector": "software", "exchange": "NASDAQ"},
            "ARM": {"sector": "semiconductor", "exchange": "NASDAQ"},
            "SMCI": {"sector": "technology", "exchange": "NASDAQ"},
            **LISTED_FUND_SEED,
        }

        for symbol, info in initial_stocks.items():
            self.add_stock(symbol, info["sector"], info["exchange"])

        self._save_universe()
        print(f"✅ Seeded {len(initial_stocks)} stocks")

    def ensure_curated_seed(self) -> int:
        """
        Merge curated seed into an existing universe (add missing only).

        Safe for live data/: does not delete Yahoo-discovered names.
        Returns count of newly added symbols.
        """
        removed = False
        for dead in ("PXD",):
            if self._drop_stock(dead):
                removed = True
        stocks = self.universe.get("stocks")
        if isinstance(stocks, dict):
            for symbol in list(stocks):
                if not is_paper_equity_symbol(str(symbol)):
                    if self._drop_stock(symbol):
                        removed = True

        # Large-cap refresh + liquid US names + German Xetra (same as seed).
        extras = {
            "IBM": {"sector": "technology", "exchange": "NYSE"},
            "CSCO": {"sector": "technology", "exchange": "NASDAQ"},
            "ACN": {"sector": "technology", "exchange": "NYSE"},
            "NOW": {"sector": "cloud", "exchange": "NYSE"},
            "INTU": {"sector": "software", "exchange": "NASDAQ"},
            "TXN": {"sector": "semiconductor", "exchange": "NASDAQ"},
            "ADI": {"sector": "semiconductor", "exchange": "NASDAQ"},
            "ISRG": {"sector": "healthcare", "exchange": "NASDAQ"},
            "SYK": {"sector": "healthcare", "exchange": "NYSE"},
            "MDT": {"sector": "healthcare", "exchange": "NYSE"},
            "PEP": {"sector": "consumer", "exchange": "NASDAQ"},
            "KO": {"sector": "consumer", "exchange": "NYSE"},
            "PG": {"sector": "consumer", "exchange": "NYSE"},
            "PM": {"sector": "consumer", "exchange": "NYSE"},
            "TMUS": {"sector": "telecom", "exchange": "NASDAQ"},
            "VZ": {"sector": "telecom", "exchange": "NYSE"},
            "T": {"sector": "telecom", "exchange": "NYSE"},
            "UBER": {"sector": "travel", "exchange": "NYSE"},
            "ABNB": {"sector": "travel", "exchange": "NASDAQ"},
            "SHOP": {"sector": "retail", "exchange": "NYSE"},
            "MELI": {"sector": "retail", "exchange": "NASDAQ"},
            "APP": {"sector": "software", "exchange": "NASDAQ"},
            "ARM": {"sector": "semiconductor", "exchange": "NASDAQ"},
            "SMCI": {"sector": "technology", "exchange": "NASDAQ"},
            **GERMAN_XETRA_SEED,
            **LISTED_FUND_SEED,
        }
        added = 0
        for symbol, info in extras.items():
            if self.add_stock(symbol, info["sector"], info["exchange"]):
                added += 1
        if added or removed:
            self._save_universe()
        after = len(self.universe.get("stocks") or {})
        if added or removed:
            print(f"🌱 Universe seed merge: +{added} (now {after} names)")
        return added

    def yahoo_discovery_due(self, *, max_age_hours: int | None = None) -> bool:
        """True when Yahoo movers have never run or last *success* is older than max_age.

        xang1234: a failed fetch does not inherit the success-age throttle.
        Reused seed age is still shown on the desk. After a fail, retry waits
        the fail backoff (default 1h) so empty/blocked slices are not refetched
        every scan cycle (xang1234 dfb6a86).
        """
        from stock_checker.yahoo_universe_discovery import (
            DEFAULT_YAHOO_DISCOVERY_MAX_AGE_HOURS,
            _coerce_yahoo_max_age_hours,
            yahoo_discovery_due_from_meta,
        )

        # Pass through coerce — pre-int(True)→1 bypassed due_from_meta refuse.
        age_limit = (
            DEFAULT_YAHOO_DISCOVERY_MAX_AGE_HOURS
            if max_age_hours is None
            else _coerce_yahoo_max_age_hours(max_age_hours)
        )
        return yahoo_discovery_due_from_meta(
            self.universe.get("meta"),
            max_age_hours=age_limit,
        )

    def discover_yahoo_movers(
        self,
        *,
        per_screen: int = 25,
        max_new: int = 40,
        force: bool = False,
        max_age_hours: int | None = None,
    ) -> int:
        """
        Add Yahoo day gainers/losers/actives into the universe (discovery only).

        Does not buy anything. Caps new adds per call to avoid universe bloat.

        xang1234 #640/#642: fail backoff always holds unused fetch budget —
        weekend/cycle ``force`` cannot thrash a cooling dead Yahoo (reservation
        cancelled before dispatch → not spent; do not bump fail streak).
        Success-age freshness still yields to ``force=True``.
        """
        from stock_checker.yahoo_universe_discovery import (
            bump_yahoo_fail_streak,
            classify_yahoo_discovery_error,
            clear_yahoo_discovery_error,
            clear_yahoo_fail_streak,
            discover_yahoo_mover_report,
            list_live_yahoo_screen_claims,
            screens_bundle_failed,
            screens_bundle_partial,
            set_yahoo_discovery_claim_drops,
            set_yahoo_discovery_claim_live,
            set_yahoo_discovery_error,
            set_yahoo_discovery_error_sides,
            yahoo_discovery_lease_wait_only,
            yahoo_fail_plan_held,
            yahoo_fail_retry_remaining_sec,
            yahoo_stamp_utc_iso,
            _coerce_yahoo_mover_count,
        )

        # Yahoo screen knobs already refuse bool; manager per_screen/max_new
        # were still open to int(True)→1 quote / one-name grow.
        per_screen = _coerce_yahoo_mover_count(per_screen)
        max_new = _coerce_yahoo_max_new(max_new)

        meta = self.universe.setdefault("meta", {})
        if not isinstance(meta, dict):
            meta = {}
            self.universe["meta"] = meta

        remain = yahoo_fail_retry_remaining_sec(meta)
        if remain is not None and remain > 0:
            # Held backoff: never dispatch — #642 refund before spend.
            rem = int(remain)
            if rem < 60:
                wait = "<1m"
            elif rem < 3600:
                wait = f"{rem // 60}m"
            else:
                wait = f"{rem // 3600}h"
            print(f"   📡 Yahoo movers held (fail backoff {wait}) — not spent")
            return 0
        # FinRobot #119: plan wall outlives backoff — weekend/cycle force
        # must not thrash a billing entitlement (same as mid-backoff hold).
        if yahoo_fail_plan_held(meta):
            print("   📡 Yahoo movers held (plan) — not spent")
            return 0
        if not force and not self.yahoo_discovery_due(max_age_hours=max_age_hours):
            print("   📡 Yahoo movers skipped (discovery fresh) — not spent")
            return 0

        screens_ok = 0
        screens_failed = 0
        timeout_fails = 0
        inflight_fails = 0
        rate_fails = 0
        plan_fails = 0
        http_fails = 0
        claim_drops = 0
        claim_dead = 0
        claim_stale = 0
        claim_live = 0
        try:
            report = discover_yahoo_mover_report(per_screen=per_screen)
            symbols = report[0]
            screens_ok = report[1]
            screens_failed = report[2]
            timeout_fails = report[3]
            if len(report) > 4:
                inflight_fails = report[4]
            if len(report) > 5:
                claim_drops = report[5]
            if len(report) > 7:
                claim_dead = report[6]
                claim_stale = report[7]
            if len(report) > 8:
                claim_live = report[8]
            if len(report) > 9:
                rate_fails = report[9]
            if len(report) > 10:
                plan_fails = report[10]
            if len(report) > 11:
                http_fails = report[11]
        except Exception as e:
            print(f"   ⚠️ Yahoo movers discovery failed: {safe_exc_text(e)}")
            meta["last_yahoo_discovery_status"] = "failed"
            meta["last_yahoo_discovery_fail"] = yahoo_stamp_utc_iso()
            meta["last_yahoo_screens_ok"] = 0
            meta["last_yahoo_screens_failed"] = 0
            meta["last_yahoo_prune_skipped"] = False
            # Exception path never reached the pre-bundle sweep.
            set_yahoo_discovery_claim_drops(meta, 0)
            set_yahoo_discovery_claim_live(meta, 0, screens=())
            # xang1234 #639: fail stamp alone hid repeated dead fetches;
            # last-error class names why (inflight/timeout/http/empty/error).
            set_yahoo_discovery_error(meta, classify_yahoo_discovery_error(e))
            # Exception path has no per-screen mix — clear stale sides.
            set_yahoo_discovery_error_sides(meta, timeout_fails=0, inflight_fails=0)
            bump_yahoo_fail_streak(meta)
            self.ensure_curated_seed()
            self._save_universe()
            return 0

        meta["last_yahoo_screens_ok"] = int(screens_ok)
        meta["last_yahoo_screens_failed"] = int(screens_failed)
        # xang1234 #726: Ops console release visibility — speak zombie drops.
        set_yahoo_discovery_claim_drops(
            meta, claim_drops, dead=claim_dead, stale=claim_stale
        )
        # xang1234 stuck-asset honesty: hung screen still held after peers.
        # Name which presets block catch-up (say what a stuck asset blocks).
        live_screens = list_live_yahoo_screen_claims() if claim_live else []
        if live_screens:
            claim_live = len(live_screens)
        set_yahoo_discovery_claim_live(
            meta, claim_live, screens=live_screens
        )
        if screens_bundle_failed(screens_ok, screens_failed):
            # xang1234: failed / majority-blocked fetch → reuse seed; do not
            # stamp cache fresh; discard leftover quotes from a thin screen.
            lease_wait = yahoo_discovery_lease_wait_only(
                screens_failed=screens_failed,
                inflight_fails=inflight_fails,
                timeout_fails=timeout_fails,
                rate_fails=rate_fails,
                plan_fails=plan_fails,
                http_fails=http_fails,
            )
            meta["last_yahoo_discovery_status"] = "failed"
            # xang1234 #848: pure lease waits must not rewrite the fail
            # backoff stamp or burn streak (provider death still does).
            if not lease_wait:
                meta["last_yahoo_discovery_fail"] = yahoo_stamp_utc_iso()
            meta["last_yahoo_prune_skipped"] = False
            set_yahoo_discovery_error(
                meta,
                classify_yahoo_discovery_error(
                    screens_ok=screens_ok,
                    screens_failed=screens_failed,
                    timeout_fails=timeout_fails,
                    inflight_fails=inflight_fails,
                    rate_fails=rate_fails,
                    plan_fails=plan_fails,
                    http_fails=http_fails,
                ),
            )
            # Winning class alone hid the other spend side (timeout↔held).
            set_yahoo_discovery_error_sides(
                meta,
                timeout_fails=timeout_fails,
                inflight_fails=inflight_fails,
            )
            if not lease_wait:
                bump_yahoo_fail_streak(meta)
            self.ensure_curated_seed()
            self._save_universe()
            print(
                "   ⚠️ Yahoo movers empty/blocked "
                f"({screens_ok}/{screens_ok + screens_failed} screens) "
                "— reuse curated seed; cache age kept"
            )
            return 0

        # xang1234 #847 empty-live preserve (Charts/breadth/opportunities peer):
        # screens answered but zero tradeable survivors is not a complete
        # drop-all snapshot — keep prior yahoo_movers and success-cache age.
        # xang1234 #848 lease-wait peer: quiet filtered empty is not provider
        # death — do not rewrite fail backoff stamp or burn fail streak
        # (success-age still gates the next spend).
        # Claim honesty: stamp status ``empty`` (not ``failed``) so Universe
        # cannot speak ``Yahoo fail`` when screens answered OK.
        if not symbols:
            meta["last_yahoo_discovery_status"] = "empty"
            meta["last_yahoo_prune_skipped"] = True
            meta["last_yahoo_added"] = 0
            meta["last_yahoo_dropped"] = 0
            set_yahoo_discovery_error(meta, "empty")
            set_yahoo_discovery_error_sides(
                meta,
                timeout_fails=timeout_fails,
                inflight_fails=inflight_fails,
            )
            self.ensure_curated_seed()
            self._save_universe()
            print(
                "   ⚠️ Yahoo movers empty survivors "
                f"({screens_ok}/{screens_ok + screens_failed} screens) "
                "— keep prior movers; cache age kept"
            )
            return 0

        added = 0
        for sym in symbols:
            if added >= max_new:
                break
            venue = listing_venue(sym)
            exchange = "XETRA" if venue == "XETR" else "US"
            if self.add_stock(sym, sector="yahoo_mover", exchange=exchange):
                added += 1
        # Complete snapshot only: empty/majority-fail returned above.
        # xang1234 7e0df1e: a minority-failed bundle is still addable, but
        # missing names are not a drop list — skip prune.
        prune_skipped = screens_bundle_partial(screens_ok, screens_failed)
        if prune_skipped:
            dropped = 0
        else:
            dropped = self.prune_dropped_yahoo_movers(
                symbols, venue=YAHOO_MOVER_SNAPSHOT_VENUE
            )
        meta["last_yahoo_discovery"] = yahoo_stamp_utc_iso()
        meta["last_yahoo_discovery_status"] = "ok"
        meta["last_yahoo_added"] = added
        meta["last_yahoo_dropped"] = dropped
        meta["last_yahoo_dropped_venue"] = YAHOO_MOVER_SNAPSHOT_VENUE
        meta["last_yahoo_prune_skipped"] = prune_skipped
        # xang1234 #639: only a success advances last-good; clear fail streak
        # + last-error class (last_success honesty).
        clear_yahoo_fail_streak(meta)
        clear_yahoo_discovery_error(meta)
        self._save_universe()
        if prune_skipped:
            print(
                f"   📡 Yahoo movers → universe: +{added} "
                f"(partial {screens_ok}/{screens_ok + screens_failed} · skip prune)"
            )
        elif added or dropped:
            print(
                f"   📡 Yahoo movers → universe: +{added} −{dropped} (cap {max_new})"
            )
        else:
            print("   📡 Yahoo movers → universe: no new names")
        return added

    def _drop_stock(self, symbol: str) -> bool:
        """Remove a symbol from stocks plus sector/exchange indexes."""
        stocks = self.universe.get("stocks")
        if not isinstance(stocks, dict) or symbol not in stocks:
            return False
        del stocks[symbol]
        for idx in (self.universe.get("sectors"), self.universe.get("exchanges")):
            if not isinstance(idx, dict):
                continue
            for key, syms in list(idx.items()):
                if isinstance(syms, list) and symbol in syms:
                    idx[key] = [s for s in syms if s != symbol]
        return True

    def prune_dropped_yahoo_movers(
        self,
        live_symbols: List[str],
        *,
        venue: str = YAHOO_MOVER_SNAPSHOT_VENUE,
    ) -> int:
        """Drop yahoo_mover names absent from a complete movers snapshot.

        xang1234 weekly-US-stale-seed: deactivate symbols the source dropped.
        Incomplete/empty/partly-failed fetches must not call this
        (empty ≠ drop-all; a minority-failed bundle is not a drop list).
        Curated seed names stay even if they were never movers.
        Baseline is scoped to the snapshot venue (US Yahoo screens ≠ Xetra).
        """
        live = {str(s).strip().upper() for s in live_symbols if str(s).strip()}
        want = str(venue or YAHOO_MOVER_SNAPSHOT_VENUE).strip().upper() or "US"
        dropped = 0
        stocks = self.universe.get("stocks")
        if not isinstance(stocks, dict):
            return 0
        for symbol, info in list(stocks.items()):
            if not isinstance(info, dict):
                continue
            if str(info.get("sector") or "") != "yahoo_mover":
                continue
            row_venue = listing_venue(symbol, str(info.get("exchange") or ""))
            if row_venue != want:
                continue
            if str(symbol).strip().upper() in live:
                continue
            if self._drop_stock(symbol):
                dropped += 1
        return dropped

    def add_stock(self, symbol: str, sector: str = "unknown", exchange: str = "unknown"):
        """Add a stock to the universe."""
        if not is_paper_equity_symbol(str(symbol or "")):
            return False
        if symbol not in self.universe["stocks"]:
            self.universe["stocks"][symbol] = {
                "sector": sector,
                "exchange": exchange,
                "added": datetime.now().isoformat()
            }

            # Update sector index
            if sector not in self.universe["sectors"]:
                self.universe["sectors"][sector] = []
            if symbol not in self.universe["sectors"][sector]:
                self.universe["sectors"][sector].append(symbol)

            # Update exchange index
            if exchange not in self.universe["exchanges"]:
                self.universe["exchanges"][exchange] = []
            if symbol not in self.universe["exchanges"][exchange]:
                self.universe["exchanges"][exchange].append(symbol)

            return True
        return False

    def add_stocks_batch(self, stocks: List[Dict]):
        """Add multiple stocks at once."""
        added = 0
        for stock in stocks:
            if self.add_stock(stock.get("symbol"), stock.get("sector", "unknown"), stock.get("exchange", "unknown")):
                added += 1

        if added > 0:
            self._save_universe()
            print(f"✅ Added {added} new stocks to universe")

        return added

    def get_stocks_to_scan(
        self,
        limit: int = DEFAULT_SCAN_BATCH_LIMIT,
        max_age_hours: int = DEFAULT_SCAN_MAX_AGE_HOURS,
    ) -> tuple:
        """
        Get next batch of stocks to scan based on scan history.
        
        Returns:
            Tuple of (list of symbols to scan, was_cycle_reset)
            was_cycle_reset: True if a full cycle was just completed and reset
        """
        # Yahoo screen knobs already refused bool; scan batch/age were still
        # open to int(True)→1 name / 1h re-scan invent.
        limit = _coerce_scan_batch_limit(limit)
        max_age_hours = _coerce_scan_max_age_hours(max_age_hours)
        cutoff_time = (datetime.now() - timedelta(hours=max_age_hours)).isoformat()

        # Cycle names match desk progress: paper equities minus listed funds.
        all_stocks = stock_cycle_equity_names(self.universe) or []

        # Filter out recently scanned stocks
        unscanned = []
        stale = []

        for symbol in all_stocks:
            last_scan = self.scan_history["scanned"].get(symbol)

            if not last_scan:
                unscanned.append(symbol)
            elif last_scan < cutoff_time:
                stale.append(symbol)

        # Prioritize: unscanned first, then stale
        candidates = unscanned + stale

        # Wrap only after every cycle name is fresh. A short leftover batch
        # (weekend 27 < 100, weekday 27 < 30) is not a completed cycle.
        was_reset = False
        if not candidates and all_stocks:
            print(f"🔄 Completed full market cycle! Scanned {len(all_stocks)} stocks")
            self.scan_history["last_full_cycle"] = datetime.now().isoformat()
            self.scan_history["scanned"] = {}
            self._save_scan_history()
            candidates = all_stocks
            was_reset = True

        # Return next batch
        import random
        random.shuffle(candidates)  # Randomize to avoid patterns
        return candidates[:limit], was_reset

    def mark_scanned(self, symbols: List[str]):
        """Mark stocks as scanned."""
        now = datetime.now().isoformat()
        for symbol in symbols:
            self.scan_history["scanned"][symbol] = now

        self._save_scan_history()

    def get_stats(self) -> Dict:
        """Get universe statistics."""
        # Reload scan history from disk to ensure we have latest data
        self.scan_history = self._load_scan_history()
        
        scanned, total = count_stock_cycle_progress(self.universe, self.scan_history)
        if scanned is None or total is None:
            scanned, total = 0, 0

        return {
            "total_stocks": total,
            "scanned_stocks": scanned,
            "unscanned_stocks": total - scanned,
            "coverage_pct": (scanned / total * 100) if total > 0 else 0,
            "sectors": len(self.universe["sectors"]),
            "exchanges": len(self.universe["exchanges"]),
            "last_updated": self.universe.get("last_updated"),
            "last_full_cycle": self.scan_history.get("last_full_cycle")
        }

    def discover_and_add_stocks(
        self, *, force_yahoo: bool = False, yahoo_max_age_hours: int | None = None
    ) -> int:
        """Merge curated seed + Yahoo movers into the universe (discovery only)."""
        from stock_checker.yahoo_universe_discovery import (
            DEFAULT_YAHOO_DISCOVERY_MAX_AGE_HOURS,
            _coerce_yahoo_max_age_hours,
        )

        # Pre-int(True)→1 bypassed due refuse — coerce at the boundary.
        age_h = (
            DEFAULT_YAHOO_DISCOVERY_MAX_AGE_HOURS
            if yahoo_max_age_hours is None
            else _coerce_yahoo_max_age_hours(yahoo_max_age_hours)
        )
        added = self.ensure_curated_seed()
        try:
            added += self.discover_yahoo_movers(
                force=force_yahoo, max_age_hours=age_h
            )
        except Exception as e:
            print(f"⚠️  Yahoo discovery skipped: {safe_exc_text(e, limit=100)}")
        return added
