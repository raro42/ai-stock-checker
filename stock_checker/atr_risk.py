"""
ATR-based stop / rough R:R notes for desk screener (display only).

Does not place trades. Inspired by external screener risk framing:
stop ≈ entry − 2×ATR (or swing low), research target ≈ +20% for a simple
R:R check. Live paper exits stay stock TP +8% / SL -5% and crypto ±10%.
"""

from __future__ import annotations

import re
from typing import Any, Mapping, Optional, Sequence

from stock_checker.technical_indicators import (
    TechnicalIndicators,
    _finite_signed,
    _valid_close,
    _valid_ohlc_bar,
)

# Soft Screener framing only — live stock exits use exit_policy TP/SL, not ATR.
DEFAULT_ATR_MULT = 2.0
DEFAULT_ATR_TARGET_PCT = 0.20
DEFAULT_ATR_MIN_RR = 2.0

# Archived notes stamped ``€1518.02`` beside scan lasts ``€1,594.50``.
_UNGROUPED_STOP_EURO = re.compile(r"(stop (?:atr|swing) €)(\d{4,})(\.\d+)?")
# Glance already names live TP +8%; a bare ``tgt +20%`` looked like that exit.
_BARE_ATR_TGT = re.compile(r"(?<!research )tgt \+(\d+(?:\.\d+)?)%")
# Glance already names designed RR 1.6 / crypto RR 1; a bare ``R:R 22.3``
# looked like that live ratio.
_BARE_ATR_RR = re.compile(
    r"(?<!research )(?<!TP \+8% )(?<!TP \+10% )R:R (\d+(?:\.\d+)?)"
)
# Overview already prints live SL -5% / crypto ±10%; a day-range stop
# inside that band still stamped research R:R (ok) as if the paper book
# would use that stop. A swing stop past that band is the other side.
_INSIDE_LIVE_SL = re.compile(r" · inside live SL -\d+(?:\.\d+)?%")
_WIDER_LIVE_SL = re.compile(r" · wider than live SL -\d+(?:\.\d+)?%")
# Glance already prints live TP +8% / crypto ±10%; research R:R (ok)
# used the +20% target, so a -6.52% crypto stop could stamp (ok) while
# the same stop vs live TP +10% is thin.
_LIVE_TP_RR = re.compile(
    r" · vs live TP \+\d+(?:\.\d+)?% R:R \d+(?:\.\d+)? \((?:ok|thin)\)"
)
# Glance already prints designed RR 1.6 / crypto RR 1; a research-stop
# live-TP ratio of 5.8 (ok) looked like that paper exit ratio.
_DESIGNED_RR_STOCK = re.compile(r" · designed RR \d+(?:\.\d+)?")
_DESIGNED_RR_CRYPTO = re.compile(r" · RR \d+(?:\.\d+)?")
_RESEARCH_RR_BIT = re.compile(
    r"research R:R \d+(?:\.\d+)? \((?:ok|thin)\)"
)
_CRYPTO_LINE_SYM = re.compile(r"\b[A-Z0-9]{2,}-USD\b")


def speak_research_atr_target(text: object) -> str:
    """Name the Screener +20% target and R:R as research.

    Overview already prints ``live TP +8% / SL -5%`` and ``designed RR 1.6``
    while chips stamped unlabeled ``tgt +20%`` / ``R:R 22.3``. Display only
    — disk archives stay as written.
    """
    if not isinstance(text, str) or not text:
        return text if isinstance(text, str) else ""
    spoken = _BARE_ATR_TGT.sub(r"research tgt +\1%", text)
    return _BARE_ATR_RR.sub(r"research R:R \1", spoken)


def _crypto_sleeve(symbol: object = None, text: object = None) -> bool:
    from stock_checker.crypto_policy import is_crypto_symbol

    if symbol is not None and str(symbol).strip():
        return bool(is_crypto_symbol(str(symbol)))
    body = str(text or "")
    return bool(
        _CRYPTO_LINE_SYM.search(body.upper())
        or re.search(r"\bcrypto\b", body, re.I)
    )


def live_stop_loss_pct(
    symbol: object = None, text: object = None
) -> float:
    """Paper SL magnitude for the note's sleeve — stocks/funds 5, crypto 10."""
    from stock_checker.crypto_policy import CRYPTO_STOP_LOSS_PCT
    from stock_checker.exit_policy import DEFAULT_STOP_LOSS_PCT

    if _crypto_sleeve(symbol, text):
        return float(CRYPTO_STOP_LOSS_PCT)
    return float(DEFAULT_STOP_LOSS_PCT)


def live_take_profit_pct(
    symbol: object = None, text: object = None
) -> float:
    """Paper TP magnitude for the note's sleeve — stocks/funds 8, crypto 10."""
    from stock_checker.crypto_policy import CRYPTO_TAKE_PROFIT_PCT
    from stock_checker.exit_policy import DEFAULT_TAKE_PROFIT_PCT

    if _crypto_sleeve(symbol, text):
        return float(CRYPTO_TAKE_PROFIT_PCT)
    return float(DEFAULT_TAKE_PROFIT_PCT)


def _note_risk_pct(body: str, risk_pct: object) -> Optional[float]:
    if _finite_signed(risk_pct) and float(risk_pct) > 0:
        return abs(float(risk_pct))
    match = _STOP_RISK_PCT.search(body)
    if not match:
        return None
    try:
        return abs(float(match.group(3)))
    except (TypeError, ValueError):
        return None


def speak_inside_live_stop(
    text: object,
    *,
    symbol: object = None,
    risk_pct: object = None,
    live_sl_pct: object = None,
) -> str:
    """Name when a research ATR stop sits inside or past the live paper SL.

    Overview already prints ``SL -5%`` while fund chips stamped
    ``research R:R 124.1 (ok)`` on a ``-0.16%`` day-range stop, and
    while a swing chip stamped ``(-5.65%) · research R:R 3.5 (ok)``.
    A stop as wide as the live SL stays silent. Display only — disk
    archives stay as written.
    """
    body = text if isinstance(text, str) else ("" if text is None else str(text))
    if (
        not body
        or "stop " not in body
        or _INSIDE_LIVE_SL.search(body)
        or _WIDER_LIVE_SL.search(body)
    ):
        return body
    pct = _note_risk_pct(body, risk_pct)
    if pct is None:
        return body
    sl = None
    if _finite_signed(live_sl_pct) and float(live_sl_pct) > 0:
        sl = abs(float(live_sl_pct))
    else:
        sl = live_stop_loss_pct(symbol, body)
    if abs(pct - sl) <= 1e-9:
        return body
    if pct < sl:
        return f"{body} · inside live SL -{sl:g}%"
    return f"{body} · wider than live SL -{sl:g}%"


def speak_live_tp_rr(
    text: object,
    *,
    symbol: object = None,
    risk_pct: object = None,
    live_tp_pct: object = None,
) -> str:
    """Name R:R vs the live paper take-profit beside research R:R.

    Overview already prints ``live TP +8%`` and crypto ``±10%`` while
    chips stamped ``research R:R 3.1 (ok)`` from the +20% research
    target. A -6.52% crypto stop is thin against live TP +10%. Display
    only — disk archives stay as written.
    """
    body = text if isinstance(text, str) else ("" if text is None else str(text))
    if (
        not body
        or "stop " not in body
        or "research R:R" not in body
        or _LIVE_TP_RR.search(body)
    ):
        return body
    pct = _note_risk_pct(body, risk_pct)
    if pct is None or pct <= 0:
        return body
    tp = None
    if _finite_signed(live_tp_pct) and float(live_tp_pct) > 0:
        tp = abs(float(live_tp_pct))
    else:
        tp = live_take_profit_pct(symbol, body)
    live_rr = tp / pct
    flag = "ok" if live_rr >= float(DEFAULT_ATR_MIN_RR) else "thin"
    bit = f" · vs live TP +{tp:g}% R:R {live_rr:.1f} ({flag})"
    for rx in (_INSIDE_LIVE_SL, _WIDER_LIVE_SL):
        match = rx.search(body)
        if match:
            return body[: match.start()] + bit + body[match.start() :]
    return f"{body}{bit}"


def speak_designed_rr(
    text: object,
    *,
    symbol: object = None,
    live_tp_pct: object = None,
    live_sl_pct: object = None,
) -> str:
    """Name the paper designed RR beside a research-stop live-TP ratio.

    Overview already prints ``designed RR 1.6`` and crypto ``RR 1`` while
    chips stamped ``vs live TP +8% R:R 5.8 (ok)`` from the research stop.
    That live-TP ratio is not the paper exit ratio. Display only — disk
    archives stay as written.
    """
    body = text if isinstance(text, str) else ("" if text is None else str(text))
    live = _LIVE_TP_RR.search(body)
    if not body or "stop " not in body or live is None:
        return body
    crypto = _crypto_sleeve(symbol, body)
    if _finite_signed(live_sl_pct) and abs(float(live_sl_pct)) > 0:
        from stock_checker.crypto_policy import CRYPTO_STOP_LOSS_PCT

        crypto = abs(float(live_sl_pct)) == float(CRYPTO_STOP_LOSS_PCT)
    elif _finite_signed(live_tp_pct) and abs(float(live_tp_pct)) > 0:
        from stock_checker.crypto_policy import CRYPTO_TAKE_PROFIT_PCT

        crypto = abs(float(live_tp_pct)) == float(CRYPTO_TAKE_PROFIT_PCT)
    already = _DESIGNED_RR_CRYPTO if crypto else _DESIGNED_RR_STOCK
    if already.search(body):
        return body
    tp = None
    sl = None
    if _finite_signed(live_tp_pct) and float(live_tp_pct) > 0:
        tp = abs(float(live_tp_pct))
    if _finite_signed(live_sl_pct) and float(live_sl_pct) > 0:
        sl = abs(float(live_sl_pct))
    if tp is None:
        tp = live_take_profit_pct("ETH-USD" if crypto else symbol, body)
    if sl is None:
        sl = live_stop_loss_pct("ETH-USD" if crypto else symbol, body)
    if sl <= 0:
        return body
    rr = tp / sl
    bit = f" · RR {rr:g}" if crypto else f" · designed RR {rr:g}"
    return body[: live.end()] + bit + body[live.end() :]


# Book already names remaining live RR ok/thin/hit; a held screener chip
# that only stamps research R:R (ok) hid that sibling band.
_HELD_LIVE_RR = re.compile(r" · live RR (?:ok|thin|hit)\b")
_HELD_LIVE_RR_BANDS = frozenset({"ok", "thin", "hit"})


def speak_held_live_rr(text: object, band: object = None) -> str:
    """Name Book remaining live RR on a held screener ATR note.

    Book Group Matrix already prints ``thin`` for a held lot whose
    remaining reward:risk sits below designed RR, while Screener still
    stamped ``research R:R 23.8 (ok)`` on that same name. Unheld names
    and a missing band stay silent. Older scan-log days stay scan-state.
    Display only — disk archives stay as written.
    """
    body = text if isinstance(text, str) else ("" if text is None else str(text))
    if not body or "stop " not in body:
        return body
    mood = str(band or "").strip().casefold()
    if mood not in _HELD_LIVE_RR_BANDS:
        return body
    if _HELD_LIVE_RR.search(body):
        return body
    return f"{body} · live RR {mood}"


def speak_held_live_rr_in_text(text: object, bands: object = None) -> str:
    """Rewrite held-name ATR lines with Book live RR.

    Today's UTC scan-log rec tables call this so Screener ``live RR thin``
    cannot sit beside a silent scan-log row. Older days stay scan-state.
    """
    body = text if isinstance(text, str) else ("" if text is None else str(text))
    if not body or not isinstance(bands, Mapping) or not bands:
        return body
    cleaned: dict[str, str] = {}
    for raw_sym, raw_band in bands.items():
        sym = str(raw_sym or "").strip().upper()
        mood = str(raw_band or "").strip().casefold()
        if sym and mood in _HELD_LIVE_RR_BANDS:
            cleaned[sym] = mood
    if not cleaned:
        return body
    symbols = sorted(cleaned, key=len, reverse=True)
    out: list[str] = []
    for line in body.splitlines():
        spoken = line
        if "stop " in line:
            upper = line.upper()
            for sym in symbols:
                if re.search(
                    rf"(?<![A-Z0-9.-]){re.escape(sym)}(?![A-Z0-9.-])",
                    upper,
                ):
                    spoken = speak_held_live_rr(line, cleaned[sym])
                    break
        out.append(spoken)
    rewritten = "\n".join(out)
    if body.endswith("\n"):
        rewritten += "\n"
    return rewritten


# Older listed-fund scans skipped the day tape and stamped a missing
# stop as a computed stop sitting at entry.
_FUND_MISSING_RANGE_STOP = "risk n/a (stop ≥ entry)"


def listed_fund_has_day_range(row: object) -> bool:
    """True when a listed-fund row stored a readable day high/low."""
    if not isinstance(row, Mapping):
        return False
    return _valid_close(row.get("day_high")) and _valid_close(row.get("day_low"))


def heal_listed_fund_missing_range_note(
    note: object, row: object = None
) -> str:
    """Speak ``risk n/a`` when a fund claimed ``stop ≥ entry`` with no day tape.

    Live funds already stay ``risk n/a`` when the day range is missing.
    Older archives still stamp ``stop ≥ entry`` from that missing side.
    A stored day range keeps a computed stop that rounded to the entry.
    Display only — disk archives stay as written.
    """
    text = note if isinstance(note, str) else ("" if note is None else str(note))
    if text.strip() != _FUND_MISSING_RANGE_STOP:
        return text
    if listed_fund_has_day_range(row):
        return _FUND_MISSING_RANGE_STOP
    return "risk n/a"


def heal_listed_fund_missing_range_text(
    text: object, row: object = None
) -> str:
    """Rewrite the missing-range fund lie inside rec why or a scan-log line."""
    body = text if isinstance(text, str) else ("" if text is None else str(text))
    spoken = heal_listed_fund_missing_range_note(_FUND_MISSING_RANGE_STOP, row)
    if spoken == _FUND_MISSING_RANGE_STOP:
        return body
    return body.replace(_FUND_MISSING_RANGE_STOP, spoken)


def displayed_scan_last(value: object) -> Optional[float]:
    """Scan last as the desk prints it — cents, or five decimals under €1.

    SLV last ``37.585`` prints ``€37.59``. Risk from the unrounded tape
    stamped ``(-2.06%)`` beside that cent last and stop ``€36.81``.
    """
    if not _valid_close(value):
        return None
    raw = float(value)
    shown = f"{raw:.5f}" if abs(raw) < 1 else f"{raw:.2f}"
    try:
        return float(shown)
    except ValueError:
        return None


def format_atr_stop_euro(amount: float) -> str:
    """Screener stop euro — thousands match scan last / Book ``|px``."""
    return f"€{float(amount):,.2f}"


def heal_atr_stop_thousands(text: object) -> str:
    """Rewrite ungrouped stop euros so ``€1518.02`` cannot sit beside ``€1,594.50``."""
    if not isinstance(text, str) or not text:
        return text if isinstance(text, str) else ""

    def _group(match: re.Match[str]) -> str:
        grouped = f"{int(match.group(2)):,}"
        frac = match.group(3) or ""
        return f"{match.group(1)}{grouped}{frac}"

    return _UNGROUPED_STOP_EURO.sub(_group, text)


# Archived notes stamped ``−2.0%`` beside stored DIS ``2.033`` and from-high ``-0.27%``.
# Rec from-high / 24h already speak ASCII ``-``; stop risk must use that same sign.
_STOP_EURO = re.compile(r"stop (?:atr|swing) €([\d,]+\.\d{2})")
_STOP_RISK_PCT = re.compile(
    r"(stop (?:atr|swing) €[\d,]+\.\d{2} \()([−-])(\d+(?:\.\d+)?)(%)"
)
_STOP_RISK_UNICODE = re.compile(
    r"(stop (?:atr|swing)(?: €[\d,]+(?:\.\d+)?)? \()−"
)
_LINE_EURO = re.compile(r"€\s*([\d,]+\.\d+)")


def ascii_stop_risk_sign(text: object) -> str:
    """Rewrite stop-risk unicode minus to the rec from-high ASCII sign."""
    if not isinstance(text, str) or not text:
        return text if isinstance(text, str) else ""
    return _STOP_RISK_UNICODE.sub(r"\1-", text)


def ascii_scan_doc_stop_signs(doc: object) -> object:
    """Copy a scan JSON twin with stop-risk signs matching rec from-high.

    Display joiners match archived why against JSON ``reasoning``. A
    unicode ``−6.52%`` on disk cannot miss an ASCII ``-6.52%`` line.
    """
    if not isinstance(doc, Mapping):
        return doc
    out = dict(doc)
    for key in (
        "recommendations",
        "crypto_leaders",
        "stock_breakouts",
        "listed_funds",
    ):
        rows = out.get(key)
        if not isinstance(rows, list):
            continue
        rewritten: list[Any] = []
        for row in rows:
            if not isinstance(row, Mapping):
                rewritten.append(row)
                continue
            item = dict(row)
            for field in ("reasoning", "risk_note"):
                if field in item:
                    item[field] = ascii_stop_risk_sign(item.get(field))
            rewritten.append(item)
        out[key] = rewritten
    return out


def format_atr_risk_pct(value: object) -> Optional[str]:
    """Unsigned ATR risk distance — two decimals matching from-high / 24h.

    Rec from-high already prints ``-0.27%`` while stored DIS risk ``2.033``
    still rounded to ``2.0%``. Extra digits stay when two decimals would
    print ``0.00`` on a nonzero gap. Exact zero stays ``0.00%``. Bool/gap
    stays unread so ``True→1.0`` cannot invent ``1.00%``.
    """
    if not _finite_signed(value):
        return None
    mag = abs(float(value))
    digits = 2
    while digits < 6 and mag != 0.0 and round(mag, digits) == 0.0:
        digits += 1
    return f"{mag:.{digits}f}%"


def _parse_euro_amount(raw: str) -> Optional[float]:
    try:
        return float(raw.replace(",", ""))
    except (TypeError, ValueError):
        return None


def risk_pct_from_entry_stop(entry: object, stop: object) -> Optional[float]:
    """Risk distance from reported cent stop — same math as ``risk_reward_note``."""
    if not _valid_close(entry) or not _finite_signed(stop):
        return None
    e = float(entry)
    s = float(stop)
    if not (0.0 < s < e):
        return None
    return (e - s) / e * 100.0


def speak_research_rr_from_risk(text: object, risk_pct: object) -> str:
    """Rewrite research R:R from the displayed stop risk.

    SLV last ``€37.59`` and stop ``€36.81`` imply ``(-2.08%)`` while the
    chip still stamped ``research R:R 9.7`` from unrounded ``2.06%``.
    """
    body = text if isinstance(text, str) else ("" if text is None else str(text))
    if not body or "research R:R" not in body:
        return body
    if not _finite_signed(risk_pct) or float(risk_pct) <= 0:
        return body
    rr = (float(DEFAULT_ATR_TARGET_PCT) * 100.0) / float(risk_pct)
    flag = "ok" if rr >= float(DEFAULT_ATR_MIN_RR) else "thin"
    return _RESEARCH_RR_BIT.sub(
        f"research R:R {rr:.1f} ({flag})", body, count=1
    )


def heal_atr_risk_pct(
    text: object,
    *,
    entry: object = None,
    risk_pct: object = None,
    symbol: object = None,
) -> str:
    """Rewrite archived one-decimal stop risk from stored JSON or scan lasts.

    Rec from-high already kept two decimals and ASCII ``-0.27%`` while
    the same line still printed unicode ``−2.0%`` beside stored DIS
    ``2.033``. Display only — disk archives stay as written. Prefer the
    displayed cent last and cent stop so ``€37.59`` / ``€36.81`` cannot
    sit beside unrounded ``(-2.06%)``. Stored ``risk_pct`` stays the
    fallback when the last is missing. Stop risk speaks the from-high
    ASCII minus. Research R:R follows that same displayed risk.
    """
    grouped = heal_atr_stop_thousands(text)
    if not grouped or "stop " not in grouped:
        return speak_research_atr_target(grouped)
    stop_m = _STOP_EURO.search(grouped)
    stop = _parse_euro_amount(stop_m.group(1)) if stop_m else None
    shown = displayed_scan_last(entry)
    pct = risk_pct_from_entry_stop(shown, stop)
    if pct is None and _finite_signed(risk_pct) and float(risk_pct) > 0:
        pct = abs(float(risk_pct))
    fmt = format_atr_risk_pct(pct)
    if fmt is None:
        spoken = speak_research_atr_target(ascii_stop_risk_sign(grouped))
    else:
        body = fmt[:-1]

        def _rewrite(match: re.Match[str]) -> str:
            return f"{match.group(1)}-{body}{match.group(4)}"

        spoken = speak_research_atr_target(
            ascii_stop_risk_sign(_STOP_RISK_PCT.sub(_rewrite, grouped, count=1))
        )
    held = pct if pct is not None else risk_pct
    spoken = speak_research_rr_from_risk(spoken, held)
    return speak_inside_live_stop(
        speak_designed_rr(
            speak_live_tp_rr(spoken, symbol=symbol, risk_pct=held),
            symbol=symbol,
        ),
        symbol=symbol,
        risk_pct=held,
    )


def heal_scan_report_atr_risk_pct(body: object) -> str:
    """Rewrite scan-report stop risk from the line last and stop euro."""
    if isinstance(body, bool) or body is None:
        return ""
    text = str(body)
    out: list[str] = []
    for raw_line in text.splitlines():
        if "stop atr" in raw_line or "stop swing" in raw_line:
            euros = _LINE_EURO.findall(raw_line)
            entry = _parse_euro_amount(euros[0]) if euros else None
            out.append(heal_atr_risk_pct(raw_line, entry=entry, symbol=None))
        else:
            out.append(raw_line)
    rewritten = "\n".join(out)
    if text.endswith("\n"):
        rewritten += "\n"
    return rewritten


def average_true_range(
    highs: Sequence[float],
    lows: Sequence[float],
    closes: Sequence[float],
    *,
    period: int = 14,
) -> Optional[float]:
    """Wilder ATR (RMA) for Screener notes — same math as ``TechnicalIndicators``.

    xang1234 #749: trailing SMA / span-EMA of true range is not Wilder.
    tradermonty #655/#798: validate OHLC *before* ``float()`` so ``True→1.0``
    cannot invent a Screener stop. Display-only; live exits stay TP/SL.
    """
    if len(highs) != len(lows) or len(highs) != len(closes):
        return None
    h: list[float] = []
    lo: list[float] = []
    c: list[float] = []
    for hi, low, close in zip(highs, lows, closes):
        if not _valid_ohlc_bar(hi, low, close):
            return None
        h.append(float(hi))
        lo.append(float(low))
        c.append(float(close))
    return TechnicalIndicators.calculate_atr(h, lo, c, period=period)


def risk_reward_note(
    *,
    entry: float,
    atr: Optional[float],
    swing_low: Optional[float] = None,
    atr_mult: float = DEFAULT_ATR_MULT,
    target_pct: float = DEFAULT_ATR_TARGET_PCT,
    min_rr: float = DEFAULT_ATR_MIN_RR,
    live_sl_pct: Optional[float] = None,
    live_tp_pct: Optional[float] = None,
) -> dict[str, Any]:
    """
    Build a soft risk note for UI.

    Stop = max(entry − atr_mult×ATR, swing_low×0.98) when both exist (more
    conservative = higher stop). Fail soft when inputs missing.
    """
    out: dict[str, Any] = {
        "entry": None,
        "stop": None,
        "target": None,
        "risk_pct": None,
        "reward_pct": None,
        "rr": None,
        "rr_ok": None,
        "stop_type": "none",
        "summary": "risk n/a",
    }
    # tradermonty #655/#798: never ``float(True)`` → invent €1 entry / stop.
    if not _valid_close(entry):
        return out
    if not (_finite_signed(target_pct) and _finite_signed(atr_mult) and _finite_signed(min_rr)):
        return out
    e = float(entry)
    out["entry"] = e
    out["target"] = e * (1.0 + float(target_pct))
    out["reward_pct"] = float(target_pct) * 100.0

    atr_stop = None
    if atr is not None and _valid_close(atr):
        atr_stop = e - float(atr_mult) * float(atr)

    swing_stop = None
    if swing_low is not None and _valid_close(swing_low):
        swing_stop = float(swing_low) * 0.98

    stop = None
    stop_type = "none"
    if atr_stop is not None and swing_stop is not None:
        # Higher stop = less risk distance (more conservative placement).
        if atr_stop >= swing_stop:
            stop, stop_type = atr_stop, "atr"
        else:
            stop, stop_type = swing_stop, "swing"
    elif atr_stop is not None:
        stop, stop_type = atr_stop, "atr"
    elif swing_stop is not None:
        stop, stop_type = swing_stop, "swing"

    if stop is None:
        # Missing ATR/swing is not a computed stop sitting at entry
        # (staskh no-bid: do not stamp a priced print from a missing side).
        out["summary"] = "risk n/a"
        return out

    # tradermonty #813: report risk against the monetized (cent) stop, not
    # raw atr×mult — display stop and −risk% must agree with €stop.2f.
    # The desk last is also monetized, so SLV ``37.585`` → ``€37.59``
    # cannot keep a ``(-2.06%)`` print from the unrounded tape.
    reported = round(float(stop), 2)
    shown = displayed_scan_last(e) or e
    if not (0.0 < reported < shown):
        out["summary"] = "risk n/a (stop ≥ entry)"
        return out

    risk = shown - reported
    risk_pct = risk / shown
    # Reward follows the printed last too, so research R:R cannot keep
    # the unrounded tape while the chip already speaks displayed risk.
    reward = shown * float(target_pct)
    rr = reward / risk if risk > 0 else None
    out["stop"] = reported
    out["stop_type"] = stop_type
    out["risk_pct"] = risk_pct * 100.0
    out["rr"] = rr
    out["rr_ok"] = bool(rr is not None and rr >= float(min_rr))
    flag = "ok" if out["rr_ok"] else "thin"
    stop_euro = format_atr_stop_euro(reported)
    risk_fmt = format_atr_risk_pct(risk_pct * 100.0) or "0.00%"
    out["summary"] = (
        f"stop {stop_type} {stop_euro} (-{risk_fmt}) · "
        f"research tgt +{target_pct*100:.0f}% · research R:R {rr:.1f} ({flag})"
        if rr is not None
        else f"stop {stop_type} {stop_euro}"
    )
    if live_sl_pct is not None or live_tp_pct is not None:
        tp = live_tp_pct
        if tp is None and live_sl_pct is not None:
            from stock_checker.crypto_policy import (
                CRYPTO_STOP_LOSS_PCT,
                CRYPTO_TAKE_PROFIT_PCT,
            )
            from stock_checker.exit_policy import DEFAULT_TAKE_PROFIT_PCT

            tp = (
                CRYPTO_TAKE_PROFIT_PCT
                if abs(float(live_sl_pct)) == float(CRYPTO_STOP_LOSS_PCT)
                else DEFAULT_TAKE_PROFIT_PCT
            )
        out["summary"] = speak_designed_rr(
            speak_live_tp_rr(
                out["summary"],
                risk_pct=out["risk_pct"],
                live_tp_pct=tp,
            ),
            live_tp_pct=tp,
            live_sl_pct=live_sl_pct,
        )
    if live_sl_pct is not None:
        out["summary"] = speak_inside_live_stop(
            out["summary"],
            risk_pct=out["risk_pct"],
            live_sl_pct=live_sl_pct,
        )
    return out


def risk_note_has_vol(summary: str | None) -> bool:
    """True when a Screener risk note has a stop (vol proxy), not soft n/a.

    staskh-style honesty: missing vol must be visible. Desk soft-n/a (display);
    does not refuse entries — live exits stay exit_policy TP/SL.
    """
    s = (summary or "").strip().lower()
    if not s or s.startswith("risk n/a"):
        return False
    return s.startswith("stop ")


def atr_vol_coverage(
    rows: Sequence[Mapping[str, Any]] | None,
) -> dict[str, Any]:
    """Count Screener rows with usable ATR/vol notes vs soft n/a (display only)."""
    total = 0
    with_vol = 0
    for row in rows or ():
        if not isinstance(row, Mapping):
            continue
        note = row.get("risk_note")
        if note is None and row.get("summary") is not None:
            note = row.get("summary")
        # Count only rows that carry a risk_note field (incl. empty / n/a).
        if "risk_note" not in row and "summary" not in row:
            continue
        total += 1
        if risk_note_has_vol(str(note) if note is not None else ""):
            with_vol += 1
    missing = max(0, total - with_vol)
    pct = round(100.0 * with_vol / total, 1) if total else None
    return {
        "total": total,
        "with_vol": with_vol,
        "missing": missing,
        "coverage_pct": pct,
    }


def note_from_day_range(
    *,
    entry: float,
    day_high: Optional[float] = None,
    day_low: Optional[float] = None,
    volatility_pct: Optional[float] = None,
    live_sl_pct: Optional[float] = None,
    live_tp_pct: Optional[float] = None,
) -> dict[str, Any]:
    """
    Soft risk note when we only have a day range or a volatility %.

    Day range stands in for 1×ATR; crypto often passes volatility_pct instead.
    Display-only — not an exit order.
    """
    atr = None
    swing = None
    if not _valid_close(entry):
        return risk_reward_note(
            entry=0.0, atr=None, live_sl_pct=live_sl_pct, live_tp_pct=live_tp_pct
        )
    e = float(entry)
    day_ok = False
    if day_high is not None and day_low is not None:
        # tradermonty/#655 + xang1234 OHLC integrity: entry must sit in
        # [low, high] or the day range is not a usable ATR/swing proxy.
        # Validate *before* float so bool/gap cannot invent a day ATR.
        if _valid_ohlc_bar(day_high, day_low, e):
            hi, lo = float(day_high), float(day_low)
            if hi > lo:
                atr = hi - lo
                swing = lo
                day_ok = True
    if atr is None and volatility_pct is not None and _finite_signed(volatility_pct):
        # Treat quoted volatility % as a rough ATR% of price (signed ok; abs).
        atr = e * (abs(float(volatility_pct)) / 100.0)
        if not _valid_close(atr):
            atr = None
    # Bare day_low without a coherent day OHLC must not invent a swing stop.
    if swing is None and not day_ok and day_low is not None and day_high is None:
        if _valid_close(day_low):
            swing = float(day_low)
    return risk_reward_note(
        entry=e,
        atr=atr,
        swing_low=swing,
        live_sl_pct=live_sl_pct,
        live_tp_pct=live_tp_pct,
    )


def note_from_ohlc_rows(
    rows: Sequence[Mapping[str, Any]] | None,
    *,
    entry: Optional[float] = None,
    atr_period: int = 14,
    swing_lookback: int = 20,
) -> dict[str, Any]:
    """Compute ATR note from chronological OHLCV-like dict rows."""
    if not rows:
        return risk_reward_note(entry=entry or 0.0, atr=None)
    highs: list[float] = []
    lows: list[float] = []
    closes: list[float] = []
    for r in rows:
        if not isinstance(r, Mapping):
            # Non-bar slot would compress the series — refuse the note.
            return risk_reward_note(entry=entry or 0.0, atr=None)
        h_raw = r.get("high", r.get("High"))
        l_raw = r.get("low", r.get("Low"))
        c_raw = r.get("close", r.get("Close"))
        # Validate before float — bool/gap must not compress into Wilder ATR.
        if not _valid_ohlc_bar(h_raw, l_raw, c_raw):
            return risk_reward_note(entry=entry or 0.0, atr=None)
        highs.append(float(h_raw))
        lows.append(float(l_raw))
        closes.append(float(c_raw))
    if not closes:
        return risk_reward_note(entry=entry or 0.0, atr=None)
    if entry is not None:
        if not _valid_close(entry):
            return risk_reward_note(entry=0.0, atr=None)
        px = float(entry)
    else:
        px = closes[-1]
    atr = average_true_range(highs, lows, closes, period=atr_period)
    swing = None
    if len(lows) >= 2:
        window = lows[-min(swing_lookback, len(lows)) :]
        swing = min(window) if window else None
    return risk_reward_note(entry=px, atr=atr, swing_low=swing)
