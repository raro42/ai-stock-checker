"""Opportunity archive readiness pin (keep-newest).

Shared by market_scanner cleanup and desk resolve so hard-readers of
``opportunities_latest`` see the newest publish without waiting for the
next scan prune (xang1234 #682 / #685).

A session-shaped publish is never rewritten; heal/resolve therefore refuse
a malformed JSON artifact and index only usable object publishes
(xang1234 8d447fa / 40a968e market-history refuse-malformed + skip-damaged).

Empty-live preserve (xang1234 #847 Charts/experiment peer): a scan with
no sleeve rows must not retarget ``opportunities_latest`` over a prior
contentful pin, and heal prefers the newest *contentful* publish so an
empty stamp cannot look like a calm nothing-current wipe of real ideas.
"""

from __future__ import annotations

import json
from pathlib import Path

from stock_checker.technical_indicators import _finite_signed, coerce_nonneg_int

# Sleeves that make a publish "contentful" for empty-live preserve.
_CONTENT_SLEEVES = (
    "recommendations",
    "crypto_leaders",
    "stock_breakouts",
    "listed_funds",
)
# Yahoo empty-survivors keep-prior peer: bare ``keep prior`` hid cold vs
# contentful magnitude (xang1234 #849 / #855 feature-run summary persist).
OPPORTUNITY_KEEP_PRIOR_OK_MIN = 2
# Of-archive share bands (Yahoo of-book peer): absolute ok·N hid a thin
# slice of archived idea mass or a fat sole-publish preserve.
OPPORTUNITY_KEEP_PRIOR_ARCHIVE_THIN_MAX_PCT = 10
OPPORTUNITY_KEEP_PRIOR_ARCHIVE_FAT_MIN_PCT = 50
# Share Δ after keep vs archive lean (Yahoo keep↔book Δ peer): lean
# labels hid keep%−rest% spread (rest = 100 − of archive).
OPPORTUNITY_KEEP_PRIOR_VS_ARCHIVE_DELTA_WIDE_PP = 20
OPPORTUNITY_KEEP_PRIOR_VS_ARCHIVE_DELTA_THIN_PP = 10


def _archive_count(value: object) -> int:
    """Non-neg publish count; bool/gap → 0 (never ``True→1``)."""
    n = coerce_nonneg_int(value)
    return 0 if n is None else n


def _archive_share(value: object) -> float | None:
    """Finite share % (may be 0), else None — never ``float(True)→1``."""
    if value is None or not _finite_signed(value):
        return None
    return float(value)  # type: ignore[arg-type]


def _keep_share_pct(n: int, total: int) -> float:
    """Count÷total share — one decimal unless a tiny nonzero would print ``0``."""
    raw = 100.0 * float(n) / float(total)
    if raw == 0.0:
        return 0.0
    tenths = round(raw, 1)
    if tenths == 0.0:
        return raw
    return tenths


def _keep_share_print(share: float) -> str:
    """Share print — tenths so ``2/3`` cannot print whole ``67%``."""
    from stock_checker.risk_halts import format_pp

    return f"{format_pp(float(share))}%"


def _keep_tenth_pp(value: float) -> float:
    """Keep one decimal on a pp gap unless a tiny nonzero would print ``0``."""
    if value == 0.0:
        return 0.0
    tenths = round(value, 1)
    if tenths == 0.0:
        return value
    return tenths


def _keep_signed_pp_print(delta: float) -> str:
    """Signed pp print — tenths so ``+33.4`` cannot print whole ``+33``."""
    from stock_checker.risk_halts import format_pp

    shown = format_pp(float(delta))
    if float(delta) > 0:
        return f"+{shown}"
    return shown


def _archive_delta_pp(value: object) -> int | None:
    """Signed Δ pp, else None — never ``int(True)→1`` inventing a slot lead."""
    if value is None or not _finite_signed(value):
        return None
    return int(value)  # type: ignore[arg-type]


def opportunity_results_have_content(results: object) -> bool:
    """True when any scan sleeve has at least one object row.

    Parseable ``{}`` / all-empty lists are usable JSON but not contentful —
    empty live must not wipe a prior ideas pin (xang1234 #847).
    """
    if not isinstance(results, dict):
        return False
    for key in _CONTENT_SLEEVES:
        rows = results.get(key)
        if isinstance(rows, list) and any(isinstance(r, dict) for r in rows):
            return True
    return False


def opportunity_publish_usable(path: Path) -> bool:
    """True when ``path`` is a parseable JSON object (dict).

    Truncated / wrong-container publishes must not become the readiness pin
    or the keep-newest target — presence alone ≠ usable.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return False
    try:
        doc = json.loads(text)
    except json.JSONDecodeError:
        return False
    return isinstance(doc, dict)


def opportunity_publish_has_content(path: Path) -> bool:
    """True when ``path`` is a usable object publish with ≥1 sleeve row."""
    if not opportunity_publish_usable(path):
        return False
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return opportunity_results_have_content(doc)


def opportunity_content_row_count(results: object) -> int:
    """Count object rows across content sleeves (display magnitude).

    xang1234 #849/#855 + portfolio AI: bare empty-live ``keep prior`` hid
    cold curated-only vs a real preserved ideas roster — Total-style count
    across sleeves (unique symbols not required; duplicate list roles ok).
    Refuse bool — ``True→1`` cannot invent a one-idea preserve.
    """
    crypto_n, stock_n = opportunity_content_sleeve_counts(results)
    return crypto_n + stock_n


def opportunity_content_sleeve_counts(results: object) -> tuple[int, int]:
    """``(crypto_n, stock_n)`` object rows across content sleeves.

    xang1234 #860 market-scoped digests peer (breadth/Charts/regime
    keep-prior mix): ``crypto_leaders`` is the crypto sleeve; other
    content sleeves count as stock (recommendations / breakouts /
    listed funds). Display only — not a gate.
    """
    if not isinstance(results, dict):
        return 0, 0
    crypto_n = stock_n = 0
    for key in _CONTENT_SLEEVES:
        rows = results.get(key)
        if not isinstance(rows, list):
            continue
        n = sum(1 for row in rows if isinstance(row, dict))
        if key == "crypto_leaders":
            crypto_n += n
        else:
            stock_n += n
    return crypto_n, stock_n


def opportunity_content_venue_counts(results: object) -> tuple[int, int]:
    """``(us_n, xetra_n)`` among equity-sleeve object rows with a symbol.

    xang1234 #860 multi-market digest + Yahoo keep-prior US|Xetra peer:
    stock|crypto mix alone hid whether preserved equity ideas were
    US-only, Xetra-only, or mixed. ``crypto_leaders`` stay out; blank
    symbols stay out (no invent). Display only — not a gate.
    """
    from stock_checker.relative_strength import is_xetra_equity_symbol

    if not isinstance(results, dict):
        return 0, 0
    us_n = xetra_n = 0
    for key in _CONTENT_SLEEVES:
        if key == "crypto_leaders":
            continue
        rows = results.get(key)
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            sym = str(row.get("symbol") or "").strip()
            if not sym:
                continue
            if is_xetra_equity_symbol(sym):
                xetra_n += 1
            else:
                us_n += 1
    return us_n, xetra_n


def opportunity_keep_prior_venue_mix(
    results: object,
) -> tuple[str, str, float | None]:
    """Name US|Xetra ownership of preserved equity ideas (display only).

    xang1234 #860 multi-market digest profiles + Yahoo keep-prior venue
    peer + portfolio AI claim honesty: absolute ``ok · N`` / stock-only
    hid a sole-Xetra preserve as a US movers-style ideas day.

    Returns ``(sfx, kind, lead_pct)``:
    - sole → `` · US-only`` / `` · Xetra-only``
    - dual lead → `` · US · N%`` / `` · Xetra · N%``
    - tied → `` · US/Xetra tied`` (pct 50)
    - equity sleeve rows present but no classifiable symbols →
      `` · venue unknown`` (xang1234 #862 / breadth keep-prior peer:
      blank-symbol stock-only must not read as a silent US ideas day)

    Silent when no equity sleeve (crypto-only / empty). Not a gate.
    """
    us_n, xetra_n = opportunity_content_venue_counts(results)
    total = us_n + xetra_n
    if total <= 0:
        _, stock_n = opportunity_content_sleeve_counts(results)
        if stock_n > 0:
            return " · venue unknown", "unknown", None
        return "", "", None
    if us_n > 0 and xetra_n <= 0:
        return " · US-only", "US-only", 100
    if xetra_n > 0 and us_n <= 0:
        return " · Xetra-only", "Xetra-only", 100
    if us_n == xetra_n:
        return " · US/Xetra tied", "tied", 50.0
    if us_n > xetra_n:
        pct = _keep_share_pct(us_n, total)
        return f" · US · {_keep_share_print(pct)}", "US", pct
    pct = _keep_share_pct(xetra_n, total)
    return f" · Xetra · {_keep_share_print(pct)}", "Xetra", pct


def opportunity_publish_content_count(path: Path) -> int:
    """Object-row count for a contentful publish path, else 0."""
    if not opportunity_publish_usable(path):
        return 0
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return 0
    return opportunity_content_row_count(doc)


def opportunity_publish_sleeve_counts(path: Path) -> tuple[int, int]:
    """``(crypto_n, stock_n)`` for a contentful publish path, else ``(0, 0)``."""
    if not opportunity_publish_usable(path):
        return 0, 0
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return 0, 0
    return opportunity_content_sleeve_counts(doc)


def opportunity_keep_prior_market_mix(
    results: object,
) -> tuple[str, str, float | None]:
    """Name stock|crypto ownership of a preserved ideas publish (display only).

    xang1234 #860 multi-market digest profiles + breadth/Charts/regime
    keep-prior peer: absolute ``keep prior · ok · N`` hid whether the
    preserve was stock-only, crypto-only, or mixed (cash pin ``US-only``
    peer).

    Returns ``(sfx, kind, lead_pct)``:
    - sole → `` · stock-only`` / `` · crypto-only``
    - dual lead → `` · stock · N%`` / `` · crypto · N%``
    - tied → `` · stock/crypto tied`` (pct 50)

    Silent when no classifiable sleeve rows. Not a gate.
    """
    crypto_n, stock_n = opportunity_content_sleeve_counts(results)
    total = crypto_n + stock_n
    if total <= 0:
        return "", "", None
    if stock_n > 0 and crypto_n <= 0:
        return " · stock-only", "stock-only", 100
    if crypto_n > 0 and stock_n <= 0:
        return " · crypto-only", "crypto-only", 100
    if stock_n == crypto_n:
        return " · stock/crypto tied", "tied", 50.0
    if stock_n > crypto_n:
        pct = _keep_share_pct(stock_n, total)
        return f" · stock · {_keep_share_print(pct)}", "stock", pct
    pct = _keep_share_pct(crypto_n, total)
    return f" · crypto · {_keep_share_print(pct)}", "crypto", pct


def opportunity_keep_prior_severity(
    n: object,
    *,
    ok_min: int = OPPORTUNITY_KEEP_PRIOR_OK_MIN,
) -> tuple[str, bool]:
    """``cold|thin|ok`` for empty-live keep-prior count (display only).

    Yahoo movers peer: cold=0 · thin=1 warn · ok ≥``ok_min`` calm. Not a
    new entry gate.
    """
    count = _archive_count(n)
    floor = (
        ok_min
        if coerce_nonneg_int(ok_min) is not None and int(ok_min) > 0
        else OPPORTUNITY_KEEP_PRIOR_OK_MIN
    )
    if count <= 0:
        return "cold", True
    if count < floor:
        return "thin", True
    return "ok", False


def opportunity_archive_content_total(archive_dir: Path) -> int:
    """Sum object-row counts across all contentful timestamped publishes.

    Empty-live keep-prior of-archive denominator (Yahoo of-book peer) —
    absolute kept N hid a thin slice of archived idea mass after quiet
    empty pin heal (xang1234 #849/#855). Empty stamps contribute 0.
    """
    if not archive_dir.is_dir():
        return 0
    total = 0
    for path in timestamped_opportunity_publishes(archive_dir):
        total += opportunity_publish_content_count(path)
    return total


def opportunity_keep_prior_archive_share(
    prior: object,
    archive_total: object,
    *,
    thin_max_pct: int = OPPORTUNITY_KEEP_PRIOR_ARCHIVE_THIN_MAX_PCT,
    fat_min_pct: int = OPPORTUNITY_KEEP_PRIOR_ARCHIVE_FAT_MIN_PCT,
) -> tuple[str, float | None, str, bool]:
    """Of-archive share for empty-live keep-prior magnitude (display only).

    Returns ``(speak, pct, severity, warn)``. Silent when prior ≤0 (cold
    already covers) or archive total missing/0 (no invent 0% / True→1%).
    Speak ``of archive thin|ok|fat · N%`` — absolute ok·N hid a tiny
    preserve of a large idea archive or a fat sole-publish book after
    empty-live heal (Yahoo of-book + xang1234 #849 Wave4 + portfolio AI
    count≠share). Thin (<thin_max) and fat (≥fat_min) warn; mid ok calm.
    """
    n = coerce_nonneg_int(prior)
    book = coerce_nonneg_int(archive_total)
    if n is None or n <= 0 or book is None or book <= 0:
        return "", None, "", False
    if n > book:
        n = book
    pct = _keep_share_pct(n, book)
    shown = _keep_share_print(pct)
    thin_ceil = coerce_nonneg_int(thin_max_pct)
    if thin_ceil is None:
        thin_ceil = OPPORTUNITY_KEEP_PRIOR_ARCHIVE_THIN_MAX_PCT
    fat_floor = coerce_nonneg_int(fat_min_pct)
    if fat_floor is None or fat_floor < 1:
        fat_floor = OPPORTUNITY_KEEP_PRIOR_ARCHIVE_FAT_MIN_PCT
    if thin_ceil >= fat_floor:
        thin_ceil = OPPORTUNITY_KEEP_PRIOR_ARCHIVE_THIN_MAX_PCT
        fat_floor = OPPORTUNITY_KEEP_PRIOR_ARCHIVE_FAT_MIN_PCT
    if pct < thin_ceil:
        return f"of archive thin · {shown}", pct, "thin", True
    if pct >= fat_floor:
        return f"of archive fat · {shown}", pct, "fat", True
    return f"of archive ok · {shown}", pct, "ok", False


def opportunity_keep_prior_vs_archive_lean(
    prior_severity: str,
    archive_severity: str,
) -> tuple[str, bool]:
    """Lean agreement of keep-prior vs of-archive share bands (display only).

    Absolute ``ok · N`` + ``of archive thin|fat`` hid whether count severity
    and share severity agree (Yahoo keep↔book lean / Mode A missing↔ready /
    Screener unique↔dup + portfolio AI speak-both-sides + xang1234 after
    of-archive share). Requires both bands already spoke (cold prior is
    silent — no of-archive bit). Align when both ok or both thin; clash
    when flavors disagree (ok↔thin, ok↔fat, thin↔fat). Adverse clash warns.
    Missing / cold / mid-only silent. Not a new entry gate.
    """
    prior = str(prior_severity or "").strip().casefold()
    archive = str(archive_severity or "").strip().casefold()
    # Cold has no of-archive bit (share helper silent when prior≤0).
    if prior not in {"thin", "ok"} or archive not in {"thin", "ok", "fat"}:
        return "", False
    if prior == archive == "ok":
        return "keep vs archive align · both ok", False
    if prior == archive == "thin":
        return "keep vs archive align · both thin", False
    warn = prior == "thin" or archive in {"thin", "fat"}
    return f"keep vs archive clash · keep {prior} · archive {archive}", warn


def opportunity_keep_prior_vs_archive_delta(
    archive_pct: object,
    *,
    lean_bit: str = "",
    wide_pp: float = OPPORTUNITY_KEEP_PRIOR_VS_ARCHIVE_DELTA_WIDE_PP,
    thin_pp: float = OPPORTUNITY_KEEP_PRIOR_VS_ARCHIVE_DELTA_THIN_PP,
) -> tuple[float | None, str, str, bool]:
    """Share Δ after keep-prior vs of-archive lean (display only).

    Lean alone hid how far ``keep% − rest%`` sits (``rest = 100 − of
    archive``; Yahoo keep↔book share Δ / Mode A missing↔ready / Screener
    unique↔dup + portfolio AI count≠spread + xang1234). Requires lean
    already spoke. Wide ≥``wide_pp`` · thin <``thin_pp`` · mid →
    ``clash · lean · Δ mid`` (warn). Adverse ``clash`` / ``align · both
    thin`` + Δ wide warns; calm ``align · both ok`` stays calm even on
    wide.

    Returns ``(delta_pp, delta_severity, lean_vs_delta, lean_vs_delta_warn)``.
    Refuse bool lean — ``str(True)`` cannot unlock Δ after lean never spoke
    (Screener unique↔dup / Mode A / prune lean refuse peers). Not a new
    entry gate.
    """
    # Refuse bool lean — str(True)→"True" must not unlock Δ without a real lean.
    if isinstance(lean_bit, bool):
        return None, "", "", False
    if not str(lean_bit or "").strip():
        return None, "", "", False
    keep = _archive_share(archive_pct)
    if keep is None or keep < 0 or keep > 100:
        return None, "", "", False
    rest = 100.0 - keep
    raw = _keep_tenth_pp(keep - rest)
    abs_delta = abs(raw)
    try:
        wide_floor = float(wide_pp)
    except (TypeError, ValueError):
        wide_floor = float(OPPORTUNITY_KEEP_PRIOR_VS_ARCHIVE_DELTA_WIDE_PP)
    try:
        thin_ceil = float(thin_pp)
    except (TypeError, ValueError):
        thin_ceil = float(OPPORTUNITY_KEEP_PRIOR_VS_ARCHIVE_DELTA_THIN_PP)
    if thin_ceil < 0:
        thin_ceil = float(OPPORTUNITY_KEEP_PRIOR_VS_ARCHIVE_DELTA_THIN_PP)
    if wide_floor <= thin_ceil:
        wide_floor = float(OPPORTUNITY_KEEP_PRIOR_VS_ARCHIVE_DELTA_WIDE_PP)
        thin_ceil = float(OPPORTUNITY_KEEP_PRIOR_VS_ARCHIVE_DELTA_THIN_PP)
    delta_sev = ""
    if abs_delta >= wide_floor:
        delta_sev = "wide"
    elif abs_delta < thin_ceil:
        delta_sev = "thin"
    lean = str(lean_bit).strip()
    if delta_sev:
        lean_vs_delta = f"align · {delta_sev}"
        lean_vs_delta_warn = delta_sev == "wide" and (
            lean.startswith("keep vs archive clash")
            or lean.startswith("keep vs archive align · both thin")
        )
        return raw, delta_sev, lean_vs_delta, lean_vs_delta_warn
    return raw, "", "clash · lean · Δ mid", True


def opportunity_keep_prior_vs_archive_delta_lead(
    delta_pp: object,
    delta_severity: str,
    *,
    lean_vs_delta: str = "",
) -> str:
    """Name which sleeve owns a spoken keep vs archive Δ (display only).

    When lean vs Δ already spoke with a Δ (wide|thin) and ±pp ≠ 0,
    positive ``keep% − rest%`` → ``keep``; negative → ``rest``. Mid-Δ
    clash / 0pp stay silent. Signed pp alone hid which of-archive sleeve
    owns the spread (Yahoo keep↔book Δ lead / Mode A missing↔ready /
    Screener unique↔dup + portfolio AI speak-both-sides + xang1234 after
    keep vs archive share Δ). Returns ``keep|rest`` / ``\"\"``. Refuse
    bool — ``True→1pp`` cannot invent Δ lead. Not a new entry gate.
    """
    if not str(lean_vs_delta or "").startswith("align ·"):
        return ""
    if str(delta_severity or "").strip().casefold() not in {"wide", "thin"}:
        return ""
    if isinstance(delta_pp, bool) or not _finite_signed(delta_pp):
        return ""
    pp = float(delta_pp)  # type: ignore[arg-type]
    if pp == 0:
        return ""
    return "keep" if pp > 0 else "rest"


def opportunity_keep_prior_vs_archive_delta_lead_size(
    archive_pct: object,
    *,
    delta_lead: str = "",
) -> tuple[float | None, float | None, float | None]:
    """How many times louder owns quieter after keep|rest Δ lead.

    When ``delta_lead`` already spoke (``keep|rest``) and of-archive % is
    known, ``Δ lead size · N×`` is louder%÷quieter% (``rest = 100 − keep``);
    zero quieter (all keep / all rest) stays silent. Lead name ≠ magnitude
    (Yahoo keep↔book / Mode A missing↔ready / Screener unique↔dup /
    opportunity damaged vs ok Δ lead size + portfolio AI count≠share +
    xang1234 after keep vs archive Δ lead). Returns
    ``(size, louder_pct, quieter_pct)`` or ``(None, None, None)``. Refuse
    bool — ``True→1%`` cannot invent ``Δ lead size · 1×``. Not a new entry
    gate.
    """
    lead = str(delta_lead or "").strip().casefold()
    if lead not in {"keep", "rest"}:
        return None, None, None
    keep = _archive_share(archive_pct)
    if keep is None or keep < 0 or keep > 100:
        return None, None, None
    rest = 100.0 - keep
    louder = max(keep, rest)
    quieter = min(keep, rest)
    if quieter <= 0:
        return None, None, None
    return round(louder / quieter, 2), louder, quieter


def opportunity_keep_prior_vs_damaged_delta_lead_size_moods(
    keep_size: object,
    damaged_size: object,
) -> tuple[str, bool]:
    """Keep/rest vs damaged/ok Δ lead size mood (display only).

    When empty-live keep↔archive ``Δ lead size · N×`` and archive
    damaged↔ok ``Δ lead size · M×`` already spoke: same →
    ``align · both N×``; crossed →
    ``clash · keep/rest N× · damaged/ok M×``. Missing either silent.
    Dual fat (≥2×) + clash warn; equal thin calm. Matching Δ lead
    polarity alone hid 24× vs 3× ownership spreads across preserve
    magnitude vs junk-archive meters (Mode A missing↔ready vs
    absent↔damaged / Screener junk≠unique Δ lead size moods +
    portfolio AI count≠share + xang1234 after keep-prior Δ lead size).
    Refuse bool — ``float(True)→1×`` cannot invent size moods. Not a
    new entry gate.
    """
    keep_sz = _archive_share(keep_size)
    dmg_sz = _archive_share(damaged_size)
    if keep_sz is None or dmg_sz is None:
        return "", False
    keep_s = f"{keep_sz:g}"
    dmg_s = f"{dmg_sz:g}"
    if abs(keep_sz - dmg_sz) < 1e-9:
        return f"align · both {keep_s}×", keep_sz >= 2.0
    return (
        f"clash · keep/rest {keep_s}× · damaged/ok {dmg_s}×",
        True,
    )


def timestamped_opportunity_publishes(archive_dir: Path) -> list[Path]:
    """All timestamped opportunity JSON paths, oldest→newest by filename."""
    if not archive_dir.is_dir():
        return []
    return sorted(archive_dir.glob("opportunities_2*.json"))


def usable_opportunity_publishes(archive_dir: Path) -> list[Path]:
    """Timestamped opportunity JSON objects, oldest→newest by filename."""
    return [
        p
        for p in timestamped_opportunity_publishes(archive_dir)
        if opportunity_publish_usable(p)
    ]


def damaged_opportunity_publish_count(archive_dir: Path) -> int:
    """Count timestamped publishes that are not usable JSON objects.

    Silent skip ≠ hide damage — desk speaks this so keep-newest refuse
    does not look like a clean archive (xang1234 40a968e + Screener junk).
    """
    return sum(
        1
        for p in timestamped_opportunity_publishes(archive_dir)
        if not opportunity_publish_usable(p)
    )


def opportunity_damaged_vs_ok_lead(
    damaged: int,
    ok: int,
) -> tuple[str, str, int | None]:
    """Strict lead among damaged vs ok publish counts (display only).

    Absolute ``N damaged`` beside ``vs M ok`` hid which slot type owns the
    archive (xang1234 market-history skip-damaged + claim-drop vs live lead +
    portfolio AI count≠share). Both sides must be >0 and total ≥2; strict
    lead → ``lead damaged · N%`` / ``lead ok · N%``; ties / sole-side →
    silent (use ``opportunity_damaged_vs_ok_sample_gap`` for tied).
    tradermonty #700/#655 + portfolio AI + xang1234: refuse bool —
    ``int(True)→1`` cannot invent archive leads.
    """
    n_dmg = _archive_count(damaged)
    n_ok = _archive_count(ok)
    total = n_dmg + n_ok
    if total < 2 or n_dmg <= 0 or n_ok <= 0:
        return "", "", None
    if n_dmg == n_ok:
        return "", "", None
    if n_dmg > n_ok:
        name, n = "damaged", n_dmg
    else:
        name, n = "ok", n_ok
    share = int(round(100.0 * n / total))
    return f"lead {name} · {share}%", name, share


def opportunity_damaged_vs_ok_sample_gap(damaged: int, ok: int) -> str:
    """Speak ``damaged/ok tied`` when both sides spoke with no strict lead.

    Prefixed so the bit stays distinct from Yahoo claim ``tied`` /
    ``drop/live tied``. Lead cases / sole-side / zero stay silent.
    Absolute damaged+ok alone hid that a 50/50 archive has no owner.
    Display only. Refuse bool — ``True/True`` is not a real 1/1 tie.
    """
    lead_bit, _name, _share = opportunity_damaged_vs_ok_lead(damaged, ok)
    if lead_bit:
        return ""
    n_dmg = _archive_count(damaged)
    n_ok = _archive_count(ok)
    if n_dmg <= 0 or n_ok <= 0:
        return ""
    if n_dmg != n_ok:
        return ""
    return "damaged/ok tied"


def opportunity_damaged_vs_ok_lean(
    damaged_severity: str,
    ok_severity: str,
) -> tuple[str, bool]:
    """Lean agreement of damaged vs ok share bands (display only).

    Absolute sides + ownership lead hid whether the two *severity* bands
    agree (Screener ``junk vs ok`` lean + portfolio AI speak-both-sides).
    Align when ``hot|thin`` or ``quiet|strong``; clash when exactly one
    lean spoke or the pair disagrees. Adverse clash (damaged hot / ok thin
    mismatch, or sole hot/thin) warns. Mid both silent. Desk keeps this in
    ``pin_lean`` so the scan-freshness core clip stays short.
    """
    dmg = str(damaged_severity or "").strip().casefold()
    ok = str(ok_severity or "").strip().casefold()
    dmg_lean = dmg in {"hot", "quiet"}
    ok_lean = ok in {"strong", "thin"}
    if dmg_lean and ok_lean:
        matched = (dmg == "hot" and ok == "thin") or (
            dmg == "quiet" and ok == "strong"
        )
        if matched:
            return f"damaged vs ok align · {dmg}|{ok}", False
        return f"damaged vs ok clash · damaged {dmg} · ok {ok}", True
    if dmg_lean != ok_lean:
        dmg_label = dmg if dmg_lean else (dmg or "ok")
        ok_label = ok if ok_lean else (ok or "ok")
        warn = dmg == "hot" or ok == "thin"
        return (
            f"damaged vs ok clash · damaged {dmg_label} · ok {ok_label}",
            warn,
        )
    return "", False


def opportunity_damaged_vs_ok_delta(
    damaged_share_pct: float | int | None,
    ok_share_pct: float | int | None,
    *,
    lean_bit: str = "",
    wide_pp: float = 20.0,
    thin_pp: float = 10.0,
) -> tuple[int | None, str, str, bool]:
    """Share Δ after damaged vs ok lean (display only).

    Lean alone hid how far ``damaged% − ok%`` sits (Screener junk vs ok
    share Δ + behind-vs-pin Δ + portfolio AI count≠spread). Requires lean
    already spoke. Wide ≥``wide_pp`` · thin <``thin_pp`` · mid →
    ``lean vs Δ clash · lean · Δ mid`` (warn). Adverse
    ``align · hot|thin`` + Δ wide warns; ``quiet|strong`` stays calm.

    Returns ``(delta_pp, delta_severity, lean_vs_delta, lean_vs_delta_warn)``.
    Refuse bool — ``float(True)→1%`` cannot invent ``Δ thin · +1pp``.
    Refuse bool lean — ``str(True)`` cannot unlock Δ after lean never spoke
    (Screener unique↔dup / Mode A / prune lean refuse peers).
    """
    # Refuse bool lean — str(True)→"True" must not unlock Δ without a real lean.
    if isinstance(lean_bit, bool):
        return None, "", "", False
    if not str(lean_bit or "").strip():
        return None, "", "", False
    dmg = _archive_share(damaged_share_pct)
    ok = _archive_share(ok_share_pct)
    if dmg is None or ok is None:
        return None, "", "", False
    raw = int(round(dmg - ok))
    abs_delta = abs(raw)
    delta_sev = ""
    if abs_delta >= wide_pp:
        delta_sev = "wide"
    elif abs_delta < thin_pp:
        delta_sev = "thin"
    if delta_sev:
        lean_vs_delta = f"align · {delta_sev}"
        lean_vs_delta_warn = delta_sev == "wide" and str(lean_bit).startswith(
            "damaged vs ok align · hot|thin"
        )
        return raw, delta_sev, lean_vs_delta, lean_vs_delta_warn
    return raw, "", "clash · lean · Δ mid", True


def opportunity_damaged_vs_ok_delta_lead(
    delta_pp: int | None,
    delta_severity: str,
    *,
    lean_vs_delta: str = "",
) -> str:
    """Name which slot type owns a spoken damaged vs ok Δ (display only).

    When lean vs Δ already spoke with a Δ (wide|thin) and ±pp ≠ 0,
    positive ``damaged% − ok%`` → ``damaged``; negative → ``ok``. Mid-Δ
    clash / 0pp stay silent. Signed pp alone hid which archive slot type
    owns the spread (Screener unique vs dup / Yahoo mix / Window A sleeve
    Δ lead + portfolio AI speak-both-sides). Returns ``damaged|ok`` / ``\"\"``.
    Refuse bool — ``int(True)→1`` cannot invent ``Δ lead · damaged``.
    """
    if not str(lean_vs_delta or "").startswith("align ·"):
        return ""
    if str(delta_severity or "").strip().casefold() not in {"wide", "thin"}:
        return ""
    pp = _archive_delta_pp(delta_pp)
    if pp is None or pp == 0:
        return ""
    return "damaged" if pp > 0 else "ok"


def opportunity_damaged_vs_ok_delta_lead_size(
    damaged_share_pct: float | int | None,
    ok_share_pct: float | int | None,
    *,
    delta_lead: str = "",
) -> tuple[float | None, float | None, float | None]:
    """How many times louder owns quieter after Δ lead (display only).

    When ``delta_lead`` already spoke (``damaged|ok``) and both shares are
    known, ``Δ lead size · N×`` is louder%÷quieter%; zero quieter (all one
    side) stays silent. Desk names sides ``damaged|ok N% · ok|damaged M%``
    (louder first). Lead name ≠ magnitude (Screener junk vs ok /
    unique vs dup Δ lead size + portfolio AI count≠share). Returns
    ``(size, louder_pct, quieter_pct)`` or ``(None, None, None)``.
    Refuse bool — ``float(True)→1%`` cannot invent ``Δ lead size · 1×``.
    """
    if str(delta_lead or "").strip().casefold() not in {"damaged", "ok"}:
        return None, None, None
    dmg = _archive_share(damaged_share_pct)
    ok = _archive_share(ok_share_pct)
    if dmg is None or ok is None:
        return None, None, None
    louder = max(dmg, ok)
    quieter = min(dmg, ok)
    if quieter <= 0:
        return None, None, None
    return round(louder / quieter, 2), louder, quieter


def newest_contentful_opportunity_publish(archive_dir: Path) -> Path | None:
    """Newest filename among contentful usable publishes (or None)."""
    contentful = [
        p
        for p in usable_opportunity_publishes(archive_dir)
        if opportunity_publish_has_content(p)
    ]
    return contentful[-1] if contentful else None


def newest_usable_opportunity_publish(archive_dir: Path) -> Path | None:
    """Newest keep-newest target among usable timestamped publishes.

    Prefers the newest *contentful* publish so an empty-live stamp cannot
    heal-wipe a prior ideas pin (xang1234 #847). Falls back to newest
    usable object when every publish is empty (cold / quiet-only archive).
    """
    contentful = newest_contentful_opportunity_publish(archive_dir)
    if contentful is not None:
        return contentful
    usable = usable_opportunity_publishes(archive_dir)
    return usable[-1] if usable else None


def heal_opportunities_latest_pin(archive_dir: Path) -> bool:
    """Retarget ``*_latest`` to the newest keep-newest target.

    Filename sort matches desk ``resolve_opportunities_archive`` (not mtime).
    Malformed / wrong-container JSON is skipped so heal never promotes junk
    over a good older publish. Content-empty stamps lose to contentful
    peers (xang1234 #847 empty-live). Returns True when a pin was created
    or retargeted.
    """
    if not archive_dir.is_dir():
        return False
    newest = newest_usable_opportunity_publish(archive_dir)
    if newest is None:
        return False
    healed = False
    for latest_name, target in (
        ("opportunities_latest.json", newest),
        (
            "opportunities_latest.txt",
            newest.with_suffix(".txt")
            if newest.with_suffix(".txt").exists()
            else None,
        ),
    ):
        if target is None or not target.exists():
            continue
        latest = archive_dir / latest_name
        need = True
        if latest.is_symlink() or latest.is_file():
            try:
                if latest_name.endswith(".json") and latest.exists():
                    # Live pin on a damaged / empty-over-contentful artifact
                    # must retarget even when the symlink name already
                    # matches a junk or empty path.
                    resolved = latest.resolve()
                    if not opportunity_publish_usable(resolved):
                        need = True
                    elif (
                        opportunity_publish_has_content(newest)
                        and not opportunity_publish_has_content(resolved)
                    ):
                        need = True
                    else:
                        need = resolved != target.resolve()
                else:
                    need = (not latest.exists()) or (
                        latest.resolve() != target.resolve()
                    )
            except OSError:
                need = True
        if not need:
            continue
        try:
            if latest.exists() or latest.is_symlink():
                latest.unlink()
            latest.symlink_to(target.name)
            healed = True
        except OSError as exc:
            print(f"⚠️  Could not heal {latest_name}: {exc}")
    if healed:
        print(f"📌 Healed opportunities_latest → {newest.name}")
    return healed
