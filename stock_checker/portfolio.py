#!/usr/bin/env python3

import math
import numbers
from typing import Any, Dict, List, Optional
from .risk_manager import RiskManager
from .fees import (
    DEFAULT_FEE_PRESET,
    REVOLUT_STANDARD_MIN_EUR,
    REVOLUT_STANDARD_RATE,
    FeeAllowanceLedger,
    coerce_fee_preset,
    free_legs_for_preset,
    rates_for_preset,
)
from .technical_indicators import _finite_signed, _valid_close, coerce_nonneg_int

# Paper desk is long-only (tradermonty #681 reject unsupported equity shorts).
UNSUPPORTED_SHORT_REASON = "Unsupported short — long-only book"
INVALID_FILL_PRICE_REASON = "Invalid fill price — refuse bool/gap/NaN marks"
_DEFAULT_INITIAL_CASH = 10000.0


def _coerce_portfolio_cash(
    value: object, default: float = _DEFAULT_INITIAL_CASH
) -> float:
    """Cash ≥0, or ``default`` when bool/gap (never ``True→€1``).

    tradermonty #700/#655 + xang1234/portfolio AI: ``float(True)`` must not
    invent a €1 book or clear capital to a fake €1 seed.
    """
    if not _finite_signed(value):
        return float(default)
    cash = float(value)  # type: ignore[arg-type]
    if cash < 0.0:
        return float(default)
    return cash


def _coerce_portfolio_rate(value: object, default: float) -> float:
    """Commission rate in [0, 1], or ``default`` when bool/gap (never ``True→100%``)."""
    if not _finite_signed(value):
        return float(default)
    rate = float(value)  # type: ignore[arg-type]
    if rate < 0.0 or rate > 1.0:
        return float(default)
    return rate


def _coerce_portfolio_min_eur(value: object, default: float) -> float:
    """Commission floor ≥0, or ``default`` when bool/gap (never ``True→€1`` invent)."""
    if not _finite_signed(value):
        return float(default)
    floor = float(value)  # type: ignore[arg-type]
    if floor < 0.0:
        return float(default)
    return floor


def _coerce_portfolio_fees_paid(value: object, default: float = 0.0) -> float:
    """Ledger fees paid ≥0, or ``default`` when bool/gap (never ``True→€1`` burn)."""
    if not _finite_signed(value):
        return float(default)
    paid = float(value)  # type: ignore[arg-type]
    if paid < 0.0:
        return float(default)
    return paid


def long_only_quantity_ok(quantity: Any) -> bool:
    """True when qty is a finite positive number (no shorts / zero / NaN / bool)."""
    # float(True)==1.0 — bool must not invent a 1-share lot.
    if isinstance(quantity, bool) or not isinstance(quantity, numbers.Real):
        return False
    q = float(quantity)
    return math.isfinite(q) and q > 0


def fill_price_ok(price: Any) -> bool:
    """tradermonty #655/#754: fills must be real finite positive numbers (never bool)."""
    return _valid_close(price)


def marked_lot_value(quantity: Any, price: Any) -> Optional[float]:
    """Long-lot market value, or None when qty/mark would invent (bool/gap/NaN).

    tradermonty #700/#655 + xang1234/portfolio AI: ``True→€1`` marks must not
    invent MTM equity after fill refuse already covered buy/sell.
    """
    if not long_only_quantity_ok(quantity) or not fill_price_ok(price):
        return None
    return float(quantity) * float(price)


def _finite_holdings_qty(quantity: Any) -> Optional[float]:
    """Finite numeric qty, or None for bool/gap/NaN (never ``True→1``)."""
    if isinstance(quantity, bool) or not isinstance(quantity, numbers.Real):
        return None
    q = float(quantity)
    if not math.isfinite(q):
        return None
    return q


def unsupported_short_symbols(holdings: Any) -> List[str]:
    """Symbols with finite non-positive qty (corrupt / short ledger).

    Bool/gap/NaN qty is unreadable — not an inventable short refuse via
    ``not long_only_quantity_ok`` (xang1234 refuse-shadow + portfolio AI).
    """
    if not isinstance(holdings, dict):
        return []
    out: List[str] = []
    for sym, qty in holdings.items():
        name = str(sym or "").strip()
        if not name:
            continue
        q = _finite_holdings_qty(qty)
        if q is None or q > 0:
            continue
        out.append(name.upper())
    return sorted(set(out))


def readable_book_symbol_count(holdings: Any) -> int:
    """Finite-numeric holding slots (long or ≤0). Bool/gap invent 0 book size."""
    if not isinstance(holdings, dict):
        return 0
    n = 0
    seen: set[str] = set()
    for sym, qty in holdings.items():
        name = str(sym or "").strip().upper()
        if not name or name in seen:
            continue
        if _finite_holdings_qty(qty) is None:
            continue
        seen.add(name)
        n += 1
    return n


def usable_open_symbols_from_maps(
    holdings: Any, avg_buy_price: Any
) -> List[str]:
    """Symbols with real qty·avg — never bool/gap invent open slots.

    xang1234 refuse-shadow + tradermonty #655/#916 + portfolio AI: ``len(holdings)``
    must not count ``True→1`` qty or bool/gap avg as open lots (Charts /
    Overview usable peer). Live trader book-cap / calm / crypto-slot reuse this.
    """
    if not isinstance(holdings, dict) or not isinstance(avg_buy_price, dict):
        return []
    out: List[str] = []
    for sym, qty in holdings.items():
        if not long_only_quantity_ok(qty):
            continue
        if not fill_price_ok(avg_buy_price.get(sym)):
            continue
        out.append(str(sym))
    return out


def holding_qty_is_quiet_zero(quantity: Any) -> bool:
    """True for numeric ``0`` lots (not bool / ``None`` / NaN).

    Quiet flat claims stay silent on skipped-holdings honesty; ghost
    ``qty is None`` must still speak. Display only; not a gate.
    """
    if isinstance(quantity, bool) or not isinstance(quantity, numbers.Real):
        return False
    q = float(quantity)
    return math.isfinite(q) and q == 0.0


def count_skipped_holdings(
    holdings: Any,
    avg_buy_price: Any = None,
    *,
    exclude_symbols: Any = None,
) -> int:
    """Count open-lot claims that fail qty/avg refuse (not quiet zero).

    xang1234 #885 + portfolio AI + tradermonty #700: ``qty is None`` stays
    ledger-ok (``_portfolio_lots_ok``) but silent Overview ``continue`` hid
    ghosts so the book looked smaller/clean. Bool/gap lots still damage Mode A
    ledgers; desk load still speaks them. Finite ≤0 shorts can be excluded when
    short-refuse already owns them. Display only; not a gate.
    """
    if not isinstance(holdings, dict):
        return 0
    avg: Any = avg_buy_price if isinstance(avg_buy_price, dict) else {}
    excl: set[str] = set()
    if isinstance(exclude_symbols, (list, tuple, set)):
        for raw in exclude_symbols:
            name = str(raw or "").strip().upper()
            if name:
                excl.add(name)
    n = 0
    for sym, qty in holdings.items():
        name = str(sym or "").strip().upper()
        if name and name in excl:
            continue
        if long_only_quantity_ok(qty) and fill_price_ok(avg.get(sym)):
            continue
        if holding_qty_is_quiet_zero(qty):
            continue
        n += 1
    return n


# Absolute K skipped ≠ ownership of the open-lot claim set (usable+skipped).
SKIPPED_HOLDINGS_SHARE_HOT = 50.0
SKIPPED_HOLDINGS_SHARE_QUIET = 25.0
# Share Δ after skipped vs usable lean (Mode A MISSING_VS_READY_DELTA_* peer).
SKIPPED_HOLDINGS_VS_USABLE_DELTA_WIDE_PP = 20.0
SKIPPED_HOLDINGS_VS_USABLE_DELTA_THIN_PP = 10.0


def _skipped_share_pct(n: int, total: int) -> float:
    """Count÷total share — one decimal unless a tiny nonzero would print ``0``."""
    raw = 100.0 * float(n) / float(total)
    if raw == 0.0:
        return 0.0
    tenths = round(raw, 1)
    if tenths == 0.0:
        return raw
    return tenths


def _skipped_share_print(share: float) -> str:
    """Share print — tenths so ``2/3`` cannot print whole ``67%``."""
    from stock_checker.risk_halts import format_pp

    return f"{format_pp(float(share))}%"


def _skipped_tenth_pp(value: float) -> float:
    """Keep one decimal on a pp gap unless a tiny nonzero would print ``0``."""
    if value == 0.0:
        return 0.0
    tenths = round(value, 1)
    if tenths == 0.0:
        return value
    return tenths


def _skipped_signed_pp_print(delta: float) -> str:
    """Signed pp print — tenths so ``+33.4`` cannot print whole ``+33``."""
    from stock_checker.risk_halts import format_pp

    shown = format_pp(float(delta))
    return f"+{shown}pp" if float(delta) > 0 else f"{shown}pp"


def skipped_holdings_share(
    n_skipped: Any,
    n_usable: Any,
) -> tuple[Optional[float], str, bool]:
    """Ownership of skipped claims among usable+skipped open lots.

    Returns ``(pct, severity, warn)``. hot ≥50 · quiet ≤25 · mid % only.
    Bool / non-finite refuse (``True→1`` must not invent ``100%``). Absolute
    ``K skipped`` alone hid whether ghosts own most of the book — portfolio AI
    count≠share + xang1234 after desk skipped-holdings absolute. Share keeps
    one decimal so ``2/3`` cannot print whole ``67%``. Display only.
    """
    skipped = coerce_nonneg_int(n_skipped)
    usable = coerce_nonneg_int(n_usable)
    if skipped is None or usable is None:
        return None, "", False
    k = int(skipped)
    n = int(usable)
    if k <= 0:
        return None, "", False
    denom = n + k
    if denom <= 0:
        return None, "", False
    pct = _skipped_share_pct(k, denom)
    if pct >= SKIPPED_HOLDINGS_SHARE_HOT:
        return pct, "hot", True
    if pct <= SKIPPED_HOLDINGS_SHARE_QUIET:
        return pct, "quiet", False
    return pct, "", False


# Absolute skipped% alone hid usable remainder (Mode A vs ready / Screener vs present).
SKIPPED_HOLDINGS_USABLE_SHARE_STRONG = 75.0
SKIPPED_HOLDINGS_USABLE_SHARE_THIN = 50.0


def skipped_holdings_usable_share(
    n_skipped: Any,
    n_usable: Any,
) -> tuple[Optional[int], Optional[float], str, bool]:
    """Usable ownership of usable+skipped when skipped share already spoke.

    Returns ``(n_usable, pct, severity, warn)``. strong ≥75 · thin <50 · mid %
    only; all-skipped ``vs 0 usable · thin · 0%``. Bool / non-finite refuse.
    Skipped% alone hid whether the book still has usable lots — Mode A
    ``vs N ready`` / Screener ``vs N present`` + portfolio AI speak-both-sides
    + xang1234 after skipped-holdings share. Usable share keeps one decimal
    so ``1/3`` cannot print whole ``33%``. Display only.
    """
    skipped = coerce_nonneg_int(n_skipped)
    usable = coerce_nonneg_int(n_usable)
    if skipped is None or usable is None:
        return None, None, "", False
    k = int(skipped)
    n = int(usable)
    if k <= 0:
        return None, None, "", False
    denom = n + k
    if denom <= 0:
        return None, None, "", False
    pct = _skipped_share_pct(n, denom)
    if pct >= SKIPPED_HOLDINGS_USABLE_SHARE_STRONG:
        return n, pct, "strong", False
    if pct < SKIPPED_HOLDINGS_USABLE_SHARE_THIN:
        return n, pct, "thin", True
    return n, pct, "", False


def skipped_holdings_usable_share_suffix(
    n_skipped: Any,
    n_usable: Any,
) -> str:
    """`` · vs N usable · strong|thin · P%`` when usable share spoke, else ``\"\"``."""
    n, pct, severity, _warn = skipped_holdings_usable_share(n_skipped, n_usable)
    if n is None or pct is None:
        return ""
    shown = _skipped_share_print(pct)
    if severity:
        return f" · vs {n} usable · {severity} · {shown}"
    return f" · vs {n} usable · {shown}"


def skipped_holdings_vs_usable_lean(
    skipped_severity: Any,
    usable_severity: Any,
) -> tuple[str, bool]:
    """Lean agreement of skipped vs usable share bands (display only).

    Absolute ``hot|quiet · P%`` + ``vs N usable · strong|thin · P%`` hid
    whether the two *severity* bands agree (Mode A ``missing vs ready`` /
    Screener ``missing vs present`` lean + portfolio AI speak-both-sides +
    xang1234). Align when ``hot|thin`` or ``quiet|strong``; clash when
    exactly one lean spoke or the pair disagrees. Adverse clash (skipped
    hot / usable thin mismatch, or sole hot/thin) warns. Mid both silent.
    Refuse bool severity — ``str(True)`` must not invent lean. Not a gate.
    """
    if isinstance(skipped_severity, bool) or isinstance(usable_severity, bool):
        return "", False
    skip = str(skipped_severity or "").strip().casefold()
    usable = str(usable_severity or "").strip().casefold()
    skip_lean = skip in {"hot", "quiet"}
    usable_lean = usable in {"strong", "thin"}
    if skip_lean and usable_lean:
        matched = (skip == "hot" and usable == "thin") or (
            skip == "quiet" and usable == "strong"
        )
        if matched:
            return f"skipped vs usable align · {skip}|{usable}", False
        return (
            f"skipped vs usable clash · skipped {skip} · usable {usable}",
            True,
        )
    if skip_lean != usable_lean:
        skip_label = skip if skip_lean else (skip or "ok")
        usable_label = usable if usable_lean else (usable or "ok")
        warn = skip == "hot" or usable == "thin"
        return (
            "skipped vs usable clash · "
            f"skipped {skip_label} · usable {usable_label}",
            warn,
        )
    return "", False


def _coerce_skipped_share_pct(value: Any) -> Optional[float]:
    """Finite share % (may be 0), else None — never ``float(True)→1``."""
    if value is None or not _finite_signed(value):
        return None
    return float(value)  # type: ignore[arg-type]


def skipped_holdings_vs_usable_delta(
    skipped_share_pct: Any,
    usable_share_pct: Any,
    *,
    lean_bit: Any = "",
    wide_pp: float = SKIPPED_HOLDINGS_VS_USABLE_DELTA_WIDE_PP,
    thin_pp: float = SKIPPED_HOLDINGS_VS_USABLE_DELTA_THIN_PP,
) -> tuple[Optional[float], str, str, bool]:
    """Share Δ after skipped vs usable severity lean (display only).

    Lean alone hid how far ``skipped% − usable%`` sits (Mode A missing vs
    ready share Δ / Screener missing vs present / ledger short↔long +
    portfolio AI count≠spread + xang1234). Requires lean already spoke.
    Wide ≥``wide_pp`` · thin <``thin_pp`` · mid → ``clash · lean · Δ mid``
    (warn). Adverse ``align · hot|thin`` + Δ wide warns; ``quiet|strong``
    stays calm. Refuse bool ``lean_bit`` — ``str(True)`` must not unlock Δ
    after lean never spoke. Δ keeps one decimal so ``+33.4`` cannot print
    whole ``+34``. Returns
    ``(delta_pp, delta_severity, lean_vs_delta, lean_vs_delta_warn)``.
    Not a gate.
    """
    if isinstance(lean_bit, bool):
        return None, "", "", False
    if not str(lean_bit or "").strip():
        return None, "", "", False
    skip = _coerce_skipped_share_pct(skipped_share_pct)
    usable = _coerce_skipped_share_pct(usable_share_pct)
    if skip is None or usable is None:
        return None, "", "", False
    raw = _skipped_tenth_pp(skip - usable)
    abs_delta = abs(raw)
    delta_sev = ""
    if abs_delta >= wide_pp:
        delta_sev = "wide"
    elif abs_delta < thin_pp:
        delta_sev = "thin"
    if delta_sev:
        lean_vs_delta = f"align · {delta_sev}"
        lean_vs_delta_warn = delta_sev == "wide" and str(lean_bit).startswith(
            "skipped vs usable align · hot|thin"
        )
        return raw, delta_sev, lean_vs_delta, lean_vs_delta_warn
    return raw, "", "clash · lean · Δ mid", True


def skipped_holdings_vs_usable_delta_lead(
    delta_pp: Any,
    delta_severity: Any,
    *,
    lean_vs_delta: Any = "",
) -> str:
    """Name which slot owns a spoken skipped vs usable Δ (display only).

    When lean vs Δ already spoke with a Δ (wide|thin) and ±pp ≠ 0,
    positive ``skipped% − usable%`` → ``skipped``; negative → ``usable``.
    Mid-Δ clash / 0pp stay silent. Signed pp alone hid which open-lot
    claim sleeve owns the spread (Mode A missing vs ready Δ lead /
    Screener missing vs present / ledger short↔long + portfolio AI
    speak-both-sides + xang1234). Refuse bool ``delta_pp`` —
    ``True→1pp`` must not invent lead. Returns ``skipped|usable`` /
    ``\"\"``. Not a gate.
    """
    if not str(lean_vs_delta or "").startswith("align ·"):
        return ""
    if str(delta_severity or "").strip().casefold() not in {"wide", "thin"}:
        return ""
    # Refuse bool — float(True)→1.0 cannot invent Δ lead · skipped.
    if isinstance(delta_pp, bool):
        return ""
    try:
        pp = float(delta_pp)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return ""
    if pp != pp or pp == 0:  # NaN or zero
        return ""
    return "skipped" if pp > 0 else "usable"


def skipped_holdings_vs_usable_delta_lead_size(
    skipped_share_pct: Any,
    usable_share_pct: Any,
    *,
    delta_lead: Any = "",
) -> tuple[Optional[float], Optional[float], Optional[float]]:
    """How many times louder owns quieter after Δ lead (display only).

    When ``delta_lead`` already spoke (``skipped|usable``) and both shares
    are known, ``Δ lead size · N×`` is louder%÷quieter%; zero quieter
    (all-skipped / all-usable) stays silent. Lead name ≠ magnitude (Mode A
    missing vs ready Δ lead size / Screener missing vs present / ledger
    short↔long + portfolio AI count≠share + xang1234). Refuse bool
    ``delta_lead`` — ``str(True)`` must not unlock size. Returns
    ``(size, louder_pct, quieter_pct)`` or ``(None, None, None)``. Not a
    gate.
    """
    if isinstance(delta_lead, bool):
        return None, None, None
    lead = str(delta_lead or "").strip().casefold()
    if lead not in {"skipped", "usable"}:
        return None, None, None
    skip = _coerce_skipped_share_pct(skipped_share_pct)
    usable = _coerce_skipped_share_pct(usable_share_pct)
    if skip is None or usable is None:
        return None, None, None
    louder = max(skip, usable)
    quieter = min(skip, usable)
    if quieter <= 0:
        return None, None, None
    return round(louder / quieter, 2), louder, quieter


def skipped_holdings_vs_usable_cascade_suffix(
    n_skipped: Any,
    n_usable: Any,
) -> str:
    """`` · lean · Δ …[ · Δ lead][ · size · sides]`` for OpenBB widgets.

    Desk Positions strip stays absolute+share+vs usable (lean lives under
    the ledger fold). OpenBB ``Positions:`` / ``skipped holdings ·`` have
    no fold — share alone hid severity / ownership that ``/health`` already
    stamps (Debate ``append_debate_honesty_cascade`` / realized thin
    cascade peers + portfolio AI / xang1234 claim honesty). Empty when lean
    never spoke. Bool refuse lives in helpers. Display only; not a gate.
    """
    skip_pct, skip_sev, _sw = skipped_holdings_share(n_skipped, n_usable)
    _n, usable_pct, usable_sev, _uw = skipped_holdings_usable_share(
        n_skipped, n_usable
    )
    lean_bit, _lw = skipped_holdings_vs_usable_lean(skip_sev, usable_sev)
    if not lean_bit:
        return ""
    delta_pp, delta_sev, lean_vs_delta, _dw = skipped_holdings_vs_usable_delta(
        skip_pct, usable_pct, lean_bit=lean_bit
    )
    if delta_pp is None:
        return f" · {lean_bit}"
    parts: list[str] = [lean_bit]
    if delta_sev:
        parts.append(
            f"Δ {delta_sev} · {_skipped_signed_pp_print(float(delta_pp))}"
        )
    if lean_vs_delta:
        parts.append(f"lean vs Δ {lean_vs_delta}")
    lead = skipped_holdings_vs_usable_delta_lead(
        delta_pp, delta_sev, lean_vs_delta=lean_vs_delta
    )
    if lead:
        parts.append(f"Δ lead · {lead}")
    size, louder_pct, quieter_pct = skipped_holdings_vs_usable_delta_lead_size(
        skip_pct, usable_pct, delta_lead=lead
    )
    if size is not None:
        parts.append(f"Δ lead size · {size:g}×")
    if (
        lead
        and louder_pct is not None
        and quieter_pct is not None
        and quieter_pct > 0
    ):
        other = "usable" if lead == "skipped" else "skipped"
        parts.append(
            f"Δ lead size sides · {lead} {_skipped_share_print(louder_pct)} · "
            f"{other} {_skipped_share_print(quieter_pct)}"
        )
    return " · " + " · ".join(parts)


# Two ok|thin shard slots (trades · holdings). Absolute mood labels ≠ N/2.
LEDGER_THIN_SHARDS_N = 2
LEDGER_THIN_SHARDS_SHARE_HOT = 50.0
LEDGER_THIN_SHARDS_SHARE_QUIET = 25.0
# Thin% alone hid ok remainder (Mode A vs ready / Screener vs present /
# skipped vs usable peer).
LEDGER_THIN_SHARDS_OK_SHARE_STRONG = 75.0
LEDGER_THIN_SHARDS_OK_SHARE_THIN = 50.0


def ledger_thin_shards_mood(
    trades_status: Any,
    holdings_status: Any,
) -> tuple[str, bool]:
    """Trades vs holdings thin agree/clash (display only).

    Absolute ``trades_status`` / ``holdings_status`` alone hid whether both
    shards are partial or only one is (Mode A Δ size moods / desk vs open
    mood + portfolio AI speak-both-sides + xang1234 refuse-quiet-clean-
    publish after skipped-holdings left dual thin unlabeled). Compares only
    ``ok``/``thin``; missing/damaged stay on their own fields. Returns
    ``(bit, warn)`` — empty when silent; warn whenever any thin spoke.
    Refuse bool statuses. Not a gate.
    """
    if isinstance(trades_status, bool) or isinstance(holdings_status, bool):
        return "", False
    trades = str(trades_status or "").strip().casefold()
    holdings = str(holdings_status or "").strip().casefold()
    if trades not in {"ok", "thin"} or holdings not in {"ok", "thin"}:
        return "", False
    if trades == "ok" and holdings == "ok":
        return "", False
    if trades == "thin" and holdings == "thin":
        return "thin shards align · both thin", True
    if trades == "thin":
        return "thin shards clash · trades thin · holdings ok", True
    return "thin shards clash · holdings thin · trades ok", True


def ledger_thin_shards_share(
    trades_status: Any,
    holdings_status: Any,
) -> tuple[int, Optional[float], str, bool]:
    """Ownership of thin shards among the two ok|thin slots.

    When mood already spoke (any thin in ``ok``/``thin`` domain), also
    return ``n/2`` + ``hot|quiet`` so absolute align/clash labels cannot
    hide whether one shard slot or both are partial (Yahoo empty missing
    share / Screener incomplete / Mode A missing share + portfolio AI
    count≠share + xang1234). hot ≥50 · quiet ≤25 · mid ``n/2`` only.
    Missing/damaged / bool / both-ok → ``(0, None, \"\", False)``.
    Display only — not a gate.
    """
    if isinstance(trades_status, bool) or isinstance(holdings_status, bool):
        return 0, None, "", False
    trades = str(trades_status or "").strip().casefold()
    holdings = str(holdings_status or "").strip().casefold()
    if trades not in {"ok", "thin"} or holdings not in {"ok", "thin"}:
        return 0, None, "", False
    n = int(trades == "thin") + int(holdings == "thin")
    if n <= 0:
        return 0, None, "", False
    total = LEDGER_THIN_SHARDS_N
    if total <= 0:
        return n, None, "", False
    if n > total:
        n = total
    pct = 100.0 * n / total
    severity = ""
    warn = False
    if pct >= LEDGER_THIN_SHARDS_SHARE_HOT:
        severity = "hot"
        warn = True
    elif pct <= LEDGER_THIN_SHARDS_SHARE_QUIET:
        severity = "quiet"
    return n, pct, severity, warn


def ledger_thin_shards_ok_share(
    trades_status: Any,
    holdings_status: Any,
) -> tuple[int, Optional[float], str, bool]:
    """Remaining ok shard slots after thin share already spoke.

    When thin share already spoke, also return ``vs N ok ·
    [strong|thin] · P%`` so thin% alone cannot hide usable ok remainder
    (Mode A ``vs N ready`` / Screener ``vs N present`` / skipped
    ``vs N usable`` + portfolio AI speak-both-sides + xang1234).
    strong ≥75 · thin <50 · mid % only; both-thin ``vs 0 ok · thin · 0%``.
    Bool / missing/damaged / both-ok → ``(0, None, \"\", False)``.
    Display only — not a gate.
    """
    n_thin, _pct, _sev, _warn = ledger_thin_shards_share(
        trades_status, holdings_status
    )
    if n_thin <= 0:
        return 0, None, "", False
    total = LEDGER_THIN_SHARDS_N
    if total <= 0:
        return 0, None, "", False
    if n_thin > total:
        n_thin = total
    n_ok = total - n_thin
    pct = 100.0 * n_ok / total
    severity = ""
    warn = False
    if pct >= LEDGER_THIN_SHARDS_OK_SHARE_STRONG:
        severity = "strong"
    elif pct < LEDGER_THIN_SHARDS_OK_SHARE_THIN:
        severity = "thin"
        warn = True
    return n_ok, pct, severity, warn


def ledger_thin_shards_ok_share_suffix(
    trades_status: Any,
    holdings_status: Any,
) -> str:
    """`` · vs N ok · strong|thin · P%`` when ok share spoke, else ``\"\"``."""
    n_ok, pct, severity, _warn = ledger_thin_shards_ok_share(
        trades_status, holdings_status
    )
    if pct is None:
        return ""
    if severity:
        return f" · vs {n_ok} ok · {severity} · {int(pct)}%"
    return f" · vs {n_ok} ok · {int(pct)}%"


def ledger_thin_shards_vs_ok_lean(
    thin_severity: Any,
    ok_severity: Any,
) -> tuple[str, bool]:
    """Lean agreement of thin vs ok share bands (display only).

    Absolute ``hot|quiet · N/2`` + ``vs N ok · strong|thin · P%`` hid
    whether the two *severity* bands agree (Mode A ``missing vs ready`` /
    Screener ``missing vs present`` / skipped ``vs usable`` lean +
    portfolio AI speak-both-sides + xang1234). Align when ``hot|thin`` or
    ``quiet|strong``; clash when exactly one lean spoke or the pair
    disagrees. Adverse clash (thin hot / ok thin mismatch, or sole
    hot/thin) warns. Mid both silent. Refuse bool severity —
    ``str(True)`` must not invent lean. Not a gate.
    """
    if isinstance(thin_severity, bool) or isinstance(ok_severity, bool):
        return "", False
    thin = str(thin_severity or "").strip().casefold()
    ok = str(ok_severity or "").strip().casefold()
    thin_lean = thin in {"hot", "quiet"}
    ok_lean = ok in {"strong", "thin"}
    if thin_lean and ok_lean:
        matched = (thin == "hot" and ok == "thin") or (
            thin == "quiet" and ok == "strong"
        )
        if matched:
            return f"thin vs ok align · {thin}|{ok}", False
        return (
            f"thin vs ok clash · thin {thin} · ok {ok}",
            True,
        )
    if thin_lean != ok_lean:
        thin_label = thin if thin_lean else (thin or "ok")
        ok_label = ok if ok_lean else (ok or "ok")
        warn = thin == "hot" or ok == "thin"
        return (
            f"thin vs ok clash · thin {thin_label} · ok {ok_label}",
            warn,
        )
    return "", False


# Lean alone hid thin%−ok% (Mode A / Screener / skipped vs usable Δ peer).
LEDGER_THIN_SHARDS_VS_OK_DELTA_WIDE_PP = 20.0
LEDGER_THIN_SHARDS_VS_OK_DELTA_THIN_PP = 10.0


def ledger_thin_shards_vs_ok_delta(
    thin_share_pct: Any,
    ok_share_pct: Any,
    *,
    lean_bit: Any = "",
    wide_pp: float = LEDGER_THIN_SHARDS_VS_OK_DELTA_WIDE_PP,
    thin_pp: float = LEDGER_THIN_SHARDS_VS_OK_DELTA_THIN_PP,
) -> tuple[Optional[int], str, str, bool]:
    """Share Δ after thin vs ok severity lean (display only).

    Lean alone hid how far ``thin% − ok%`` sits (Mode A missing vs ready /
    Screener missing vs present / skipped vs usable share Δ + portfolio AI
    count≠spread + xang1234). Requires lean already spoke. Wide ≥``wide_pp``
    · thin <``thin_pp`` · mid → ``clash · lean · Δ mid`` (warn). Adverse
    ``align · hot|thin`` + Δ wide warns; ``quiet|strong`` stays calm.
    Refuse bool ``lean_bit`` — ``str(True)`` must not unlock Δ after lean
    never spoke. Returns
    ``(delta_pp, delta_severity, lean_vs_delta, lean_vs_delta_warn)``.
    Not a gate.
    """
    if isinstance(lean_bit, bool):
        return None, "", "", False
    if not str(lean_bit or "").strip():
        return None, "", "", False
    thin = _coerce_skipped_share_pct(thin_share_pct)
    ok = _coerce_skipped_share_pct(ok_share_pct)
    if thin is None or ok is None:
        return None, "", "", False
    raw = int(round(thin - ok))
    abs_delta = abs(raw)
    delta_sev = ""
    if abs_delta >= wide_pp:
        delta_sev = "wide"
    elif abs_delta < thin_pp:
        delta_sev = "thin"
    if delta_sev:
        lean_vs_delta = f"align · {delta_sev}"
        lean_vs_delta_warn = delta_sev == "wide" and str(lean_bit).startswith(
            "thin vs ok align · hot|thin"
        )
        return raw, delta_sev, lean_vs_delta, lean_vs_delta_warn
    return raw, "", "clash · lean · Δ mid", True


def ledger_thin_shards_vs_ok_delta_lead(
    delta_pp: Any,
    delta_severity: Any,
    *,
    lean_vs_delta: Any = "",
) -> str:
    """Name which slot owns a spoken thin vs ok Δ (display only).

    When lean vs Δ already spoke with a Δ (wide|thin) and ±pp ≠ 0,
    positive ``thin% − ok%`` → ``thin``; negative → ``ok``. Mid-Δ clash /
    0pp stay silent. Signed pp alone hid which shard sleeve owns the
    spread (Mode A missing vs ready Δ lead / Screener missing vs present /
    skipped vs usable Δ lead + portfolio AI speak-both-sides + xang1234).
    Refuse bool ``delta_pp`` — ``True→1pp`` must not invent lead. Returns
    ``thin|ok`` / ``\"\"``. Not a gate.
    """
    if not str(lean_vs_delta or "").startswith("align ·"):
        return ""
    if str(delta_severity or "").strip().casefold() not in {"wide", "thin"}:
        return ""
    # Refuse bool — float(True)→1.0 cannot invent Δ lead · thin.
    if isinstance(delta_pp, bool):
        return ""
    try:
        pp = float(delta_pp)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return ""
    if pp != pp or pp == 0:  # NaN or zero
        return ""
    return "thin" if pp > 0 else "ok"


def ledger_thin_shards_bit(
    trades_status: Any,
    holdings_status: Any,
) -> tuple[
    str,
    bool,
    int,
    Optional[float],
    str,
    int,
    Optional[float],
    str,
    str,
    bool,
    Optional[int],
    str,
    str,
    bool,
    str,
]:
    """Mood + ownership share + vs-ok remainder + severity lean + share Δ + Δ lead.

    Returns ``(bit, warn, n_thin, share_pct, share_severity, n_ok, ok_pct,
    ok_severity, lean, lean_warn, delta_pp, delta_severity, lean_vs_delta,
    lean_vs_delta_warn, delta_lead)``. Share appends `` · hot|quiet · N/2``
    (or mid `` · N/2``) then `` · vs N ok · …`` onto the mood bit when mood
    already spoke; lean appends `` · thin vs ok align|clash · …`` when both
    share severity bands already spoke; share Δ appends
    `` · Δ wide|thin · ±Npp`` + `` · lean vs Δ align|clash · …`` when lean
    already spoke; Δ lead appends `` · Δ lead · thin|ok`` when lean vs Δ
    spoke with a non-zero wide|thin Δ — absolute dual/sole labels alone hid
    ownership, thin% alone hid usable ok remainder, share labels alone hid
    severity agreement, lean alone hid thin%−ok% spread, and signed ±pp
    alone hid which sleeve owns the spread. Warn if mood, thin share, ok
    share, lean, or lean-vs-Δ warns.
    """
    mood, mood_warn = ledger_thin_shards_mood(trades_status, holdings_status)
    n, pct, severity, share_warn = ledger_thin_shards_share(
        trades_status, holdings_status
    )
    n_ok, ok_pct, ok_severity, ok_warn = ledger_thin_shards_ok_share(
        trades_status, holdings_status
    )
    lean, lean_warn = ledger_thin_shards_vs_ok_lean(severity, ok_severity)
    delta_pp, delta_sev, lean_vs_delta, lean_vs_delta_warn = (
        ledger_thin_shards_vs_ok_delta(
            pct, ok_pct, lean_bit=lean
        )
    )
    delta_lead = ledger_thin_shards_vs_ok_delta_lead(
        delta_pp, delta_sev, lean_vs_delta=lean_vs_delta
    )
    if not mood:
        return (
            "",
            False,
            0,
            None,
            "",
            0,
            None,
            "",
            "",
            False,
            None,
            "",
            "",
            False,
            "",
        )
    if n > 0 and pct is not None:
        share_bit = f"{n}/{LEDGER_THIN_SHARDS_N}"
        if severity:
            mood = f"{mood} · {severity} · {share_bit}"
        else:
            mood = f"{mood} · {share_bit}"
        mood += ledger_thin_shards_ok_share_suffix(trades_status, holdings_status)
        if lean:
            mood = f"{mood} · {lean}"
            if delta_sev and delta_pp is not None:
                sign = f"+{delta_pp}" if delta_pp > 0 else f"{delta_pp}"
                mood = f"{mood} · Δ {delta_sev} · {sign}pp"
            if lean_vs_delta:
                mood = f"{mood} · lean vs Δ {lean_vs_delta}"
            if delta_lead:
                mood = f"{mood} · Δ lead · {delta_lead}"
    return (
        mood,
        bool(
            mood_warn
            or share_warn
            or ok_warn
            or lean_warn
            or lean_vs_delta_warn
        ),
        n,
        pct,
        severity,
        n_ok,
        ok_pct,
        ok_severity,
        lean,
        lean_warn,
        delta_pp,
        delta_sev,
        lean_vs_delta,
        lean_vs_delta_warn,
        delta_lead,
    )


def skipped_holdings_share_suffix(
    n_skipped: Any,
    n_usable: Any,
) -> str:
    """`` · hot|quiet · N%`` + `` · vs N usable · …`` when skipped share spoke.

    Severity lean lives under ledger lean fold (not Positions strip) so
    absolute+share+vs usable stay short — Mode A / Screener lean-fold peer.
    """
    pct, severity, _warn = skipped_holdings_share(n_skipped, n_usable)
    if pct is None:
        return ""
    shown = _skipped_share_print(pct)
    if severity:
        base = f" · {severity} · {shown}"
    else:
        base = f" · {shown}"
    return base + skipped_holdings_usable_share_suffix(n_skipped, n_usable)


def positions_with_skipped_label(n_pos: Any, n_skipped: Any) -> str:
    """``N`` or ``N · K skipped[ · hot|quiet · P% · vs N usable · …]``."""
    pos = coerce_nonneg_int(n_pos)
    skipped = coerce_nonneg_int(n_skipped)
    n = int(pos) if pos is not None else 0
    k = int(skipped) if skipped is not None else 0
    if k > 0:
        return f"{n} · {k} skipped{skipped_holdings_share_suffix(k, n)}"
    return str(n)


class Portfolio:
    """Manage portfolio with cash, holdings, and transaction tracking."""

    def __init__(
        self,
        initial_cash: float = 10000.0,
        commission_rate: float = REVOLUT_STANDARD_RATE,
        commission_min_eur: float = REVOLUT_STANDARD_MIN_EUR,
        persistence=None,
        enable_risk_management: bool = True,
        fee_preset: str = DEFAULT_FEE_PRESET,
    ):
        """
        Initialize portfolio.

        Args:
            initial_cash: Starting cash in EUR
            commission_rate: Commission rate per side (default Revolut 0.25%)
            commission_min_eur: Minimum commission per side in EUR (default €1)
            persistence: DataPersistence instance for saving state
            fee_preset: Named preset label stored for Ops/desk honesty
        """
        self.persistence = persistence
        self.fee_preset = coerce_fee_preset(fee_preset)
        # tradermonty #700/#655 + xang1234/portfolio AI: coerce ctor knobs first so
        # True→€1 cash / True→100% rate / True→€1 min cannot seed a new book —
        # and so load fallbacks are never bool either.
        cash0 = _coerce_portfolio_cash(initial_cash)
        rate0 = _coerce_portfolio_rate(commission_rate, REVOLUT_STANDARD_RATE)
        min0 = _coerce_portfolio_min_eur(commission_min_eur, REVOLUT_STANDARD_MIN_EUR)

        # Try to load existing portfolio state
        if self.persistence:
            loaded = self.persistence.load_portfolio()
            if loaded:
                init = _coerce_portfolio_cash(
                    loaded.get("initial_cash"), cash0
                )
                live = _coerce_portfolio_cash(loaded.get("cash"), init)
                self.initial_cash = init
                self.cash = live
                self.commission_rate = _coerce_portfolio_rate(
                    loaded.get("commission_rate", rate0), rate0
                )
                self.commission_min_eur = _coerce_portfolio_min_eur(
                    loaded.get("commission_min_eur", min0), min0
                )
                self.fee_preset = coerce_fee_preset(
                    loaded.get("fee_preset"), self.fee_preset
                )
                self.holdings = loaded["holdings"]
                self.avg_buy_price = loaded["avg_buy_price"]
                self.total_fees_paid = _coerce_portfolio_fees_paid(
                    loaded.get("total_fees_paid"), 0.0
                )
                self.transactions = self.persistence.load_trades()
                self._init_fee_allowance(loaded)
                self.enable_risk_management = enable_risk_management
                if self.enable_risk_management:
                    self.risk_manager = RiskManager()
                else:
                    self.risk_manager = None
                return

        # Initialize new portfolio
        self.initial_cash = cash0
        self.cash = cash0
        self.commission_rate = rate0
        self.commission_min_eur = min0
        self.holdings: Dict[str, float] = {}  # symbol -> quantity
        self.avg_buy_price: Dict[str, float] = {}  # symbol -> avg price
        self.transactions: List[Dict] = []
        self.total_fees_paid = 0.0
        self._init_fee_allowance(None)

        # Initialize risk management
        self.enable_risk_management = enable_risk_management
        if self.enable_risk_management:
            self.risk_manager = RiskManager()
        else:
            self.risk_manager = None

        # Save initial state
        if self.persistence:
            self._save_state()

    def usable_open_symbols(self) -> List[str]:
        """Open names with readable qty·avg (never bool/gap invent slots)."""
        return usable_open_symbols_from_maps(self.holdings, self.avg_buy_price)

    def usable_open_count(self) -> int:
        """Book-cap / calm / posture count — ``len(holdings)`` peer that refuses invent."""
        return len(self.usable_open_symbols())

    def _init_fee_allowance(self, loaded: Optional[Dict[str, Any]]) -> None:
        free = free_legs_for_preset(self.fee_preset)
        if isinstance(loaded, dict) and loaded.get("fee_allowance_month"):
            self._fee_allowance = FeeAllowanceLedger.from_state(
                loaded, free_legs_per_month=free
            )
        elif self.transactions:
            self._fee_allowance = FeeAllowanceLedger.reconcile_from_transactions(
                self.transactions, free_legs_per_month=free
            )
        else:
            self._fee_allowance = FeeAllowanceLedger(free)

    def commission_for(self, notional: float, timestamp: str = "") -> float:
        """One-side commission with monthly free-leg allowance."""
        return self._fee_allowance.commission_for_leg(
            notional,
            timestamp,
            rate=self.commission_rate,
            min_eur=self.commission_min_eur,
        )

    def fee_allowance_remaining(self) -> int:
        return self._fee_allowance.remaining()

    def set_fee_schedule(
        self,
        *,
        rate: float,
        min_eur: float,
        preset: str = "custom",
        free_legs_per_month: Optional[int] = None,
        persist: bool = True,
    ) -> None:
        """Update live fee schedule (Ops hot-reload). Affects future fills only."""
        # tradermonty #700/#655: refuse bool — float(True) invents 100% / €1.
        if not _finite_signed(rate) or not _finite_signed(min_eur):
            return
        self.commission_rate = float(rate)  # type: ignore[arg-type]
        self.commission_min_eur = max(0.0, float(min_eur))  # type: ignore[arg-type]
        self.fee_preset = coerce_fee_preset(preset, "custom")
        if free_legs_per_month is not None:
            # tradermonty #700/#655: refuse bool — int(True)→1 invents a free leg.
            n = coerce_nonneg_int(free_legs_per_month)
            self._fee_allowance.free_legs_per_month = 0 if n is None else n
        elif self.fee_preset != "custom":
            self._fee_allowance.free_legs_per_month = free_legs_for_preset(
                self.fee_preset
            )
        if persist and self.persistence:
            self._save_state()

    def apply_fee_preset(self, preset: object, *, persist: bool = True) -> None:
        key = coerce_fee_preset(preset)
        rate, min_eur = rates_for_preset(key)
        self.set_fee_schedule(
            rate=rate,
            min_eur=min_eur,
            preset=key,
            free_legs_per_month=free_legs_for_preset(key),
            persist=persist,
        )
    def _lot_money(self, symbol: str, quantity: Any, mark: Any) -> float:
        """Usable mark×qty, else cost basis, else 0 (never invent True→€1 MTM)."""
        mv = marked_lot_value(quantity, mark)
        if mv is not None:
            return mv
        cost = marked_lot_value(quantity, self.avg_buy_price.get(symbol))
        return 0.0 if cost is None else cost

    def get_portfolio_value(self, current_prices: Dict[str, float]) -> float:
        """Calculate total portfolio value including cash and holdings."""
        holdings_value = 0.0
        prices = current_prices or {}
        for symbol, quantity in self.holdings.items():
            holdings_value += self._lot_money(symbol, quantity, prices.get(symbol))
        return self.cash + holdings_value

    def get_total_value(self, current_prices: Dict[str, float] = None) -> float:
        """
        Calculate total portfolio value.
        If current_prices not provided, uses average buy prices (conservative estimate).
        """
        if current_prices:
            return self.get_portfolio_value(current_prices)

        # Use avg buy prices as fallback (refuse bool/gap cost invent)
        holdings_value = 0.0
        for symbol, quantity in self.holdings.items():
            holdings_value += self._lot_money(symbol, quantity, None)
        return self.cash + holdings_value

    def get_holdings_value(self, current_prices: Dict[str, float]) -> float:
        """Calculate value of holdings only."""
        holdings_value = 0.0
        prices = current_prices or {}
        for symbol, quantity in self.holdings.items():
            holdings_value += self._lot_money(symbol, quantity, prices.get(symbol))
        return holdings_value

    def can_buy(
        self,
        symbol: str,
        price: float,
        quantity: float,
        timestamp: str = "",
    ) -> bool:
        """Check if we have enough cash to buy (long-only; qty/price must be usable)."""
        if not long_only_quantity_ok(quantity) or not fill_price_ok(price):
            return False
        cost = float(price) * float(quantity)
        commission = self.commission_for(cost, timestamp)
        total_cost = cost + commission
        return self.cash >= total_cost

    @staticmethod
    def _refuse_short(quantity: float) -> Optional[Dict[str, Any]]:
        if long_only_quantity_ok(quantity):
            return None
        return {
            "success": False,
            "reason": UNSUPPORTED_SHORT_REASON,
            "quantity_requested": quantity,
        }

    @staticmethod
    def _refuse_bad_fill(price: Any) -> Optional[Dict[str, Any]]:
        if fill_price_ok(price):
            return None
        return {
            "success": False,
            "reason": INVALID_FILL_PRICE_REASON,
            "price_requested": price,
        }

    def buy(
        self,
        symbol: str,
        price: float,
        quantity: float,
        timestamp: str,
        *,
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict:
        """
        Execute buy order.

        Returns transaction details or None if insufficient funds.
        """
        refused = self._refuse_short(quantity)
        if refused:
            return refused
        bad_px = self._refuse_bad_fill(price)
        if bad_px:
            return bad_px

        price = float(price)
        quantity = float(quantity)
        cost = price * quantity
        commission = self.commission_for(cost, timestamp)
        total_cost = cost + commission

        if self.cash < total_cost:
            return {
                "success": False,
                "reason": "Insufficient funds",
                "cash_available": self.cash,
                "cost_required": total_cost,
            }

        # Update holdings
        if symbol in self.holdings:
            # Update average buy price
            old_quantity = self.holdings[symbol]
            old_total_cost = old_quantity * self.avg_buy_price[symbol]
            new_total_cost = old_total_cost + cost
            new_quantity = old_quantity + quantity
            self.avg_buy_price[symbol] = new_total_cost / new_quantity
            self.holdings[symbol] = new_quantity
        else:
            self.holdings[symbol] = quantity
            self.avg_buy_price[symbol] = price

        self.cash -= total_cost
        self.total_fees_paid += commission

        transaction = {
            "timestamp": timestamp,
            "type": "BUY",
            "symbol": symbol,
            "quantity": quantity,
            "price": price,
            "cost": cost,
            "commission": commission,
            "total_cost": total_cost,
            "cash_remaining": self.cash,
        }
        if context:
            for key in ("strategy", "note", "score", "confidence", "source"):
                val = context.get(key)
                if val is not None and val != "":
                    transaction[key] = val
        self.transactions.append(transaction)

        # Persist trade and state
        if self.persistence:
            self.persistence.append_trade(transaction)
            self._save_state()

        return {"success": True, "transaction": transaction}

    def can_sell(self, symbol: str, quantity: float) -> bool:
        """Check if we have enough shares to sell (long-only; no short opens)."""
        if not long_only_quantity_ok(quantity):
            return False
        return symbol in self.holdings and self.holdings[symbol] >= quantity

    def sell(
        self,
        symbol: str,
        price: float,
        quantity: float,
        timestamp: str,
        *,
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict:
        """
        Execute sell order.

        Returns transaction details or None if insufficient shares.
        """
        refused = self._refuse_short(quantity)
        if refused:
            return refused
        bad_px = self._refuse_bad_fill(price)
        if bad_px:
            return bad_px
        if not self.can_sell(symbol, quantity):
            return {
                "success": False,
                "reason": "Insufficient shares",
                "holdings": self.holdings.get(symbol, 0),
                "quantity_requested": quantity,
            }

        price = float(price)
        quantity = float(quantity)
        proceeds = price * quantity
        commission = self.commission_for(proceeds, timestamp)
        net_proceeds = proceeds - commission

        # Calculate profit/loss
        buy_price = self.avg_buy_price[symbol]
        profit_loss = (price - buy_price) * quantity

        # Update holdings
        self.holdings[symbol] -= quantity
        if self.holdings[symbol] <= 0:
            del self.holdings[symbol]
            del self.avg_buy_price[symbol]

        self.cash += net_proceeds
        self.total_fees_paid += commission

        transaction = {
            "timestamp": timestamp,
            "type": "SELL",
            "symbol": symbol,
            "quantity": quantity,
            "price": price,
            "proceeds": proceeds,
            "commission": commission,
            "net_proceeds": net_proceeds,
            "buy_price": buy_price,
            "profit_loss": profit_loss,
            "profit_loss_pct": (profit_loss / (buy_price * quantity)) * 100,
            "cash_remaining": self.cash,
        }
        if context:
            for key in ("exit_reason", "note", "source"):
                val = context.get(key)
                if val is not None and val != "":
                    transaction[key] = val
        self.transactions.append(transaction)

        # Persist trade and state
        if self.persistence:
            self.persistence.append_trade(transaction)
            self._save_state()

        return {"success": True, "transaction": transaction}

    def _save_state(self):
        """Save portfolio state to disk."""
        if self.persistence:
            self.persistence.save_portfolio({
                "initial_cash": self.initial_cash,
                "cash": self.cash,
                "commission_rate": self.commission_rate,
                "commission_min_eur": self.commission_min_eur,
                "fee_preset": self.fee_preset,
                "holdings": self.holdings,
                "avg_buy_price": self.avg_buy_price,
                "total_fees_paid": self.total_fees_paid,
                **self._fee_allowance.to_state(),
            })

    def get_position(self, symbol: str, current_price: float) -> Optional[Dict]:
        """Get details about a specific position."""
        if symbol not in self.holdings:
            return None

        quantity = self.holdings[symbol]
        avg_buy = self.avg_buy_price.get(symbol)
        # Refuse bool/gap marks — float(True)→€1 invents fake MTM / ±1% P&L.
        if (
            not long_only_quantity_ok(quantity)
            or not fill_price_ok(avg_buy)
            or not fill_price_ok(current_price)
        ):
            return None
        qty = float(quantity)
        mark = float(current_price)
        cost = float(avg_buy)
        current_value = qty * mark
        cost_basis = qty * cost
        profit_loss = current_value - cost_basis
        profit_loss_pct = (profit_loss / cost_basis) * 100

        return {
            "symbol": symbol,
            "quantity": qty,
            "avg_buy_price": cost,
            "current_price": mark,
            "cost_basis": cost_basis,
            "current_value": current_value,
            "profit_loss": profit_loss,
            "profit_loss_pct": profit_loss_pct,
        }

    def get_summary(self, current_prices: Dict[str, float]) -> Dict:
        """Get portfolio summary with performance metrics."""
        total_value = self.get_portfolio_value(current_prices)
        holdings_value = self.get_holdings_value(current_prices)
        total_return = total_value - self.initial_cash
        total_return_pct = (total_return / self.initial_cash) * 100

        # Usable qty·avg only — bare holdings.keys() let bool/gap junk burn
        # summary loops (exit / book-cap refuse peer).
        positions = []
        for symbol in self.usable_open_symbols():
            if symbol in current_prices:
                pos = self.get_position(symbol, current_prices[symbol])
                if pos:
                    positions.append(pos)

        summary = {
            "initial_cash": self.initial_cash,
            "current_cash": self.cash,
            "holdings_value": holdings_value,
            "total_value": total_value,
            "total_return": total_return,
            "total_return_pct": total_return_pct,
            "total_fees_paid": self.total_fees_paid,
            "positions": positions,
            "num_transactions": len(self.transactions),
        }

        # Add risk metrics if enabled
        if self.risk_manager:
            risk_metrics = self.risk_manager.get_risk_metrics(total_value)
            summary['risk_metrics'] = risk_metrics

        return summary

    def check_stop_losses(self, current_prices: Dict[str, float]) -> List[str]:
        """
        Check all positions for stop loss triggers.

        Returns:
            List of symbols that triggered stop loss
        """
        if not self.risk_manager:
            return []

        # Usable qty·avg only — bool/gap junk keys must not invent stop hits
        # via bare holdings.keys() (A10 display RiskManager; exit-path peer).
        triggered = []
        for symbol in self.usable_open_symbols():
            if symbol in current_prices:
                if self.risk_manager.check_stop_loss(symbol, current_prices[symbol]):
                    triggered.append(symbol)

        return triggered

    def set_position_stop_loss(self, symbol: str, entry_price: float, atr: Optional[float] = None):
        """Set stop loss for a position."""
        if self.risk_manager:
            return self.risk_manager.set_stop_loss(symbol, entry_price, atr)
        return None

    def remove_position_risk(self, symbol: str):
        """Remove position from risk tracking."""
        if self.risk_manager:
            self.risk_manager.remove_position(symbol)
