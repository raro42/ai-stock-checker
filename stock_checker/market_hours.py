"""Equity session helpers — US cash hours vs Xetra (German .DE).

Crypto is 24/7 and is not gated here.
"""

from __future__ import annotations

import re
from datetime import datetime, time as dt_time, timedelta, timezone
from typing import Optional

import pytz

# Xetra continuous cash session (approx; ignores short auctions / holidays).
XETRA_OPEN = dt_time(9, 0)
XETRA_CLOSE = dt_time(17, 30)
XETRA_TZ = "Europe/Berlin"

US_OPEN = dt_time(9, 30)
US_CLOSE = dt_time(16, 0)
US_TZ = "US/Eastern"

# Leftover Yahoo `$` on a EUR paper scan last. Keep `$25M` volume notes intact.
_DOLLAR_SCAN_LAST = re.compile(r"\$(\s*-?[\d,]+(?:\.\d+)?)(?![0-9A-Za-z])")
# Unsigned two-decimal table percents. Rec notes already print ``+1.29%``.
_UNSIGNED_TABLE_PCT = re.compile(r"(?<![+\-−\d.])(\d+\.\d{2})%")
_SIGNED_TABLE_HEADINGS = (
    "TOP CRYPTO MOMENTUM LEADERS",
    "STOCK BREAKOUTS",
    "LISTED FUNDS",
)
# Crypto table 24h is signed; volatility stays a range, not a move.
_CRYPTO_LEADER_ROW = re.compile(
    r"^(?P<pre>\s*\S+\s+(?:€\s*[\d,]+\.\d+|n/a)\s+)"
    r"(?P<chg>[+-]?\d+(?:\.\d+)?%|n/a)"
    r"(?P<mid>\s+)"
    r"[+-]?(?P<vol>\d+(?:\.\d+)?%|n/a)"
)


def is_crypto_symbol(symbol: str) -> bool:
    s = str(symbol or "").upper().strip()
    return s.endswith(("-USD", "-USDT", "USDT")) or "/" in s


def is_german_equity(symbol: str) -> bool:
    """Yahoo Xetra / Frankfurt common stocks use the .DE suffix."""
    return str(symbol or "").upper().strip().endswith(".DE")


def _to_local(tz_name: str, now: Optional[datetime] = None) -> datetime:
    tz = pytz.timezone(tz_name)
    if now is None:
        return datetime.now(tz)
    if now.tzinfo is None:
        return tz.localize(now)
    return now.astimezone(tz)


def _session_closed(
    *,
    tz_name: str,
    open_t: dt_time,
    close_t: dt_time,
    now: Optional[datetime] = None,
) -> bool:
    local = _to_local(tz_name, now)
    if local.weekday() >= 5:
        return True
    t = local.time()
    return t < open_t or t >= close_t


def last_session_close_at(
    *,
    tz_name: str,
    close_t: dt_time,
    now: Optional[datetime] = None,
) -> datetime:
    """Most recent weekday cash close at or before ``now`` (UTC).

    Display/ops honesty for last-published scan provenance — not a gate.
    Holidays are ignored, same as ``_session_closed``.
    """
    tz = pytz.timezone(tz_name)
    local = _to_local(tz_name, now)
    for delta in range(0, 10):
        day = (local - timedelta(days=delta)).date()
        close_dt = tz.localize(datetime.combine(day, close_t))
        if close_dt.weekday() >= 5:
            continue
        if close_dt <= local:
            return close_dt.astimezone(timezone.utc)
    friday = local - timedelta(days=(local.weekday() - 4) % 7)
    return tz.localize(datetime.combine(friday.date(), close_t)).astimezone(
        timezone.utc
    )


def last_us_cash_session_close(*, now: Optional[datetime] = None) -> datetime:
    return last_session_close_at(tz_name=US_TZ, close_t=US_CLOSE, now=now)


def us_session_date(*, now: Optional[datetime] = None):
    """US/Eastern calendar date for session-day meters (not host TZ / UTC).

    Aware stamps convert to America/New_York. Naive ``now`` is US/Eastern
    wall time, matching ``_to_local``. Holidays stay ignored, same as the
    cash-session helpers. Display/ops honesty — not a gate.
    """
    return _to_local(US_TZ, now).date()


def is_us_weekend(*, now: Optional[datetime] = None) -> bool:
    """True on Saturday/Sunday in America/New_York.

    Paper stock buys pause on the US weekend, matching the scanner.
    UTC Sat/Sun is the wrong clock while New York is still on the prior
    evening. Display and scan-report honesty — not a gate.
    """
    return _to_local(US_TZ, now).weekday() >= 5


def last_xetra_session_close(*, now: Optional[datetime] = None) -> datetime:
    return last_session_close_at(tz_name=XETRA_TZ, close_t=XETRA_CLOSE, now=now)


def is_us_cash_session_closed(*, now: Optional[datetime] = None) -> bool:
    return _session_closed(tz_name=US_TZ, open_t=US_OPEN, close_t=US_CLOSE, now=now)


def is_xetra_session_closed(*, now: Optional[datetime] = None) -> bool:
    return _session_closed(
        tz_name=XETRA_TZ, open_t=XETRA_OPEN, close_t=XETRA_CLOSE, now=now
    )


def is_equity_session_closed(symbol: str, *, now: Optional[datetime] = None) -> bool:
    """
    True when this equity should not open a new paper buy/sell for hours.

    - Crypto → never closed here (caller skips)
    - *.DE → Xetra 09:00–17:30 Europe/Berlin
    - else → US 09:30–16:00 America/New_York
    """
    if is_crypto_symbol(symbol):
        return False
    if is_german_equity(symbol):
        return is_xetra_session_closed(now=now)
    return is_us_cash_session_closed(now=now)


PAPER_SCAN_REPORT_HEADING = "PAPER SCAN OPPORTUNITY LIST"
PREMARKET_SCAN_REPORT_HEADING = "PRE-MARKET OPPORTUNITY LIST"


def parse_scan_report_time(raw: object) -> Optional[datetime]:
    """Parse a scan-report clock. Bool/blank stay missing rather than now."""
    if isinstance(raw, bool) or raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def resolve_scan_report_clock(
    scan_time: object = None, body: object = None
) -> Optional[datetime]:
    """JSON ``scan_time`` wins; else the report ``Generated:`` line. Missing stays missing."""
    when = parse_scan_report_time(scan_time)
    if when is not None:
        return when
    if isinstance(body, bool) or body is None:
        return None
    for raw_line in str(body).splitlines():
        if raw_line.startswith("Generated:"):
            return parse_scan_report_time(raw_line.split(":", 1)[1])
    return None


def scan_report_session_line(*, now: Optional[datetime] = None) -> str:
    """Speak US/Xetra/weekend beside a scan list. A Sunday noon pass is not pre-market.

    ``cash`` alone hid whether a venue was open. Hours already say
    ``US closed`` / ``Xetra open``; the heading uses the same words.
    """
    if now is None:
        return "Session: session clock missing"
    if is_us_weekend(now=now):
        return "Session: weekend · stocks paused · crypto live"
    us = "US open" if not is_us_cash_session_closed(now=now) else "US closed"
    xetra = (
        "Xetra open" if not is_xetra_session_closed(now=now) else "Xetra closed"
    )
    return f"Session: {us} · {xetra} · crypto live"


def stamp_paper_scan_eur(body: object) -> str:
    """Paper scan lasts are EUR. Older reports stamped leftover ``$``."""
    if isinstance(body, bool) or body is None:
        return ""
    return _DOLLAR_SCAN_LAST.sub(r"€\1", str(body))


def _sign_crypto_leader_table_row(line: str) -> str:
    """Sign crypto-table 24h and keep volatility unsigned.

    Rec notes already print ``3.26% volatility``. A blanket two-decimal
    plus on the leader row stamped ``+3.26%`` beside that rec print.
    """
    match = _CRYPTO_LEADER_ROW.match(line)
    if match is None:
        return line
    chg = match.group("chg")
    if _UNSIGNED_TABLE_PCT.fullmatch(chg):
        chg = f"+{chg}"
    return (
        f"{match.group('pre')}{chg}{match.group('mid')}{match.group('vol')}"
        f"{line[match.end():]}"
    )


def heal_scan_report_signed_table_pcts(body: object) -> str:
    """Sign archived scan-table 24h / from-high prints to match rec notes.

    Older reports stamped crypto ``1.29%`` and fund ``0.70%`` beside rec
    ``+1.29% 24h momentum`` / ``+0.70% 24h``. Exact-zero from-high
    ``0.00%`` also lacked the rec plus. Volatility stays unsigned; two
    decimals rewrite from stored leader JSON when that twin is present.
    Display only — disk archives stay as written.
    """
    if isinstance(body, bool) or body is None:
        return ""
    text = str(body)
    section = ""
    out: list[str] = []
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith(_SIGNED_TABLE_HEADINGS):
            section = stripped
            out.append(raw_line)
            continue
        if stripped.startswith(("TOP ", "STOCK ", "LISTED ", "End of Report", "SUMMARY")):
            if not stripped.startswith(_SIGNED_TABLE_HEADINGS):
                section = ""
        if (
            section
            and stripped
            and not stripped.startswith(("Symbol", "-", "="))
        ):
            if section.startswith("TOP CRYPTO"):
                raw_line = _sign_crypto_leader_table_row(raw_line)
            else:
                raw_line = _UNSIGNED_TABLE_PCT.sub(r"+\1%", raw_line)
        out.append(raw_line)
    rebuilt = "\n".join(out)
    if text.endswith("\n"):
        rebuilt += "\n"
    return rebuilt


def honest_scan_report_body(
    body: object, *, scan_time: object = None, scan_doc: object = None
) -> str:
    """Rewrite a lying PRE-MARKET heading and stamp the session clock.

    Older archives keep the stale title on disk. Display uses the report
    clock so a weekend scan log does not keep calling itself pre-market.
    A stored ``Xetra cash`` line is rewritten from that same clock so the
    heading does not hide whether Xetra was open. A missing clock does not
    invent today's session over an existing stamp. Leftover ``$`` scan
    lasts rewrite to ``€`` so Workspace/scan-log cannot dollar-stamp a
    book the desk already marks in euros. Unsigned scan-table 24h /
    from-high prints rewrite to the rec-note sign. Ungrouped stop
    euros rewrite to scan-last thousands so ``€47277.76`` cannot sit
    beside ``€49,845.79``. Stop risk rewrites from the line last and
    stop euro so ``-2.0%`` cannot sit beside stored ``2.033``. Displayed
    cent last wins over unrounded tape so SLV ``€37.59`` / ``€36.81``
    cannot sit beside ``(-2.06%)``. Stop
    risk speaks the from-high ASCII minus. ATR notes speak
    ``research tgt +20%`` and ``research R:R`` so live ``TP +8%`` /
    ``designed RR 1.6`` cannot sit beside unlabeled ``tgt +20%`` /
    ``R:R 22.3``. Notes also speak ``designed RR 1.6`` / crypto
    ``RR 1`` so glance ``designed RR 1.6`` cannot sit beside
    ``vs live TP +8% R:R 5.8 (ok)`` from the research stop. Crypto volatility rewrites
    from stored leader JSON so ``3.3%`` cannot sit beside ``+1.84% 24h``.
    """
    if isinstance(body, bool) or body is None:
        return ""
    from stock_checker.atr_risk import (
        ascii_scan_doc_stop_signs,
        ascii_stop_risk_sign,
        heal_atr_stop_thousands,
        heal_scan_report_atr_risk_pct,
    )
    from stock_checker.market_scanner import (
        heal_scan_report_breakout_24h,
        heal_scan_report_breakout_score,
        heal_scan_report_crypto_atr,
        heal_scan_report_crypto_vol,
        heal_scan_report_listed_fund_missing_range,
        heal_scan_report_listed_fund_risk,
        heal_scan_report_sleeve_table_risk,
    )

    scan_doc = ascii_scan_doc_stop_signs(scan_doc)
    text = heal_scan_report_atr_risk_pct(
        heal_atr_stop_thousands(
                heal_scan_report_listed_fund_missing_range(
                heal_scan_report_listed_fund_risk(
                heal_scan_report_crypto_atr(
                    heal_scan_report_breakout_score(
                        heal_scan_report_breakout_24h(
                            heal_scan_report_crypto_vol(
                                heal_scan_report_sleeve_table_risk(
                                    heal_scan_report_signed_table_pcts(
                                        stamp_paper_scan_eur(
                                            ascii_stop_risk_sign(str(body))
                                        )
                                    ),
                                    scan_doc,
                                ),
                                scan_doc,
                            ),
                            scan_doc,
                        ),
                        scan_doc,
                    ),
                    scan_doc,
                ),
                scan_doc,
                ),
                scan_doc,
            )
        )
    )
    when = resolve_scan_report_clock(scan_time, text)
    heading = PAPER_SCAN_REPORT_HEADING
    if PREMARKET_SCAN_REPORT_HEADING in text:
        text = text.replace(PREMARKET_SCAN_REPORT_HEADING, heading, 1)
    session = scan_report_session_line(now=when)
    lines = text.splitlines()
    session_idx = next(
        (idx for idx, raw_line in enumerate(lines) if raw_line.startswith("Session:")),
        None,
    )
    if session_idx is not None:
        # Keep a stamped line when the clock is missing; rewrite when we know it.
        if when is None or lines[session_idx] == session:
            return text
        lines[session_idx] = session
        rebuilt = "\n".join(lines)
        if text.endswith("\n"):
            rebuilt += "\n"
        return rebuilt
    if session in text:
        return text
    insert_at = None
    for idx, raw_line in enumerate(lines):
        if raw_line.startswith("Generated:"):
            insert_at = idx + 1
            break
        if raw_line.strip() == heading:
            insert_at = idx + 1
    if insert_at is None:
        return text
    lines.insert(insert_at, session)
    rebuilt = "\n".join(lines)
    if text.endswith("\n"):
        rebuilt += "\n"
    return rebuilt
