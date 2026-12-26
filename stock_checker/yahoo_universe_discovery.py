"""
Yahoo Finance movers → curated universe discovery (not auto-buy).

Pulls day gainers / losers via yfinance screen presets and proposes symbols
for StockUniverseManager. Trading still goes through regime / RS / breadth /
fees gates.
"""

from __future__ import annotations

import re
import threading
import time
from datetime import datetime, timezone
from typing import Any, List, Sequence

from stock_checker.symbol_filters import is_tradeable_symbol
from stock_checker.technical_indicators import (
    _finite_signed,
    coerce_nonneg_int,
    coerce_score,
)

# Keep discovery calm — we are not RyanJHamby's 3800-name firehose.
DEFAULT_MOVER_COUNT = 25
# Re-pull Yahoo movers when last discovery is older than this (desk shows age).
DEFAULT_YAHOO_DISCOVERY_MAX_AGE_HOURS = 24
# xang1234 dfb6a86: do not refetch an empty/dead slice every scan cycle.
# Failed Yahoo still retries sooner than the 24h success throttle, but not
# on every 15m scan — calm the thrash when movers stay blocked.
DEFAULT_YAHOO_FAIL_BACKOFF_HOURS = 1
# xang1234 #639: bound hung Yahoo screens (feedparser/requests had no timeout
# and looked like quiet empty forever). Per-screen join ceiling for yf.screen.
DEFAULT_YAHOO_SCREEN_TIMEOUT_SEC = 20
# xang1234 #726: release a pipeline claim when no worker usefully holds the
# stage. Join ceiling does not kill a hung yf.screen thread; without a TTL a
# zombie claim blocked that screen until container restart. Cap claim age so
# catch-up scans can spend again (orphan daemon may linger — hung ≠ forever).
DEFAULT_YAHOO_SCREEN_CLAIM_MAX_SEC = 120
# One live worker per screen name — a later scan must not start a second
# fetch while the first is still inside the claim window (xang1234 #639
# bound hung requests + #642 not-spent + #726 dead-chain-claim).
# Value: (worker, monotonic start).
_yahoo_screen_inflight: dict[str, tuple[threading.Thread, float]] = {}
_yahoo_screen_inflight_lock = threading.Lock()
DEFAULT_SCREENS: tuple[str, ...] = ("day_gainers", "day_losers", "most_actives")
# xang1234: a mostly empty snapshot is a failed fetch, not a quiet day.
EMPTY_SCREEN_FRACTION = 0.2
# Empty-survivor keep-prior magnitude triad (xang1234 #849 / portfolio AI):
# cold=0 · thin=1 · ok≥this. Bare ``ok · 1`` hid a fragile single-name sleeve.
YAHOO_KEEP_PRIOR_OK_MIN = 2
# Keep-prior of-book share triad (xang1234 #849 / portfolio AI count≠share):
# absolute ok·N hid a tiny/fat fraction of the named universe.
YAHOO_KEEP_PRIOR_BOOK_THIN_MAX_PCT = 10
YAHOO_KEEP_PRIOR_BOOK_FAT_MIN_PCT = 50
# Keep vs book share Δ after lean (Mode A missing↔ready / Screener unique↔dup
# + portfolio AI count≠spread + xang1234): lean labels ≠ how far keep%−rest% sits.
YAHOO_KEEP_PRIOR_VS_BOOK_DELTA_WIDE_PP = 20
YAHOO_KEEP_PRIOR_VS_BOOK_DELTA_THIN_PP = 10


def _meta_count_or_zero(value: object) -> int:
    """Non-negative meta count; bool/gap/NaN → 0 (never ``True→1`` / ``False→0``).

    tradermonty #700/#655 + xang1234/portfolio AI — Universe claim-drop /
    claim-live / fail-streak / screen meters must not invent a one-hit
    sample from damaged JSON bools.
    """
    n = coerce_nonneg_int(value)
    return 0 if n is None else n


def _yahoo_keep_share(value: object) -> float | None:
    """Finite keep-prior share % (may be 0), else None — never ``float(True)→1``."""
    if value is None or not _finite_signed(value):
        return None
    return float(value)  # type: ignore[arg-type]


def _yahoo_keep_share_pct(n: int, total: int) -> float:
    """Count÷total share — one decimal unless a tiny nonzero would print ``0``."""
    raw = 100.0 * float(n) / float(total)
    if raw == 0.0:
        return 0.0
    tenths = round(raw, 1)
    if tenths == 0.0:
        return raw
    return tenths


def _yahoo_keep_share_print(share: float) -> str:
    """Share print — tenths so ``2/3`` cannot print whole ``67%``."""
    from stock_checker.risk_halts import format_pp

    return f"{format_pp(float(share))}%"


def _yahoo_keep_tenth_pp(value: float) -> float:
    """Keep one decimal on a pp gap unless a tiny nonzero would print ``0``."""
    if value == 0.0:
        return 0.0
    tenths = round(value, 1)
    if tenths == 0.0:
        return value
    return tenths


def _yahoo_keep_signed_pp_print(delta: float) -> str:
    """Signed pp print — tenths so ``+33.4`` cannot print whole ``+33``."""
    from stock_checker.risk_halts import format_pp

    shown = format_pp(float(delta))
    if float(delta) > 0:
        return f"+{shown}"
    return shown


def _coerce_yahoo_mover_count(
    value: object, default: int = DEFAULT_MOVER_COUNT
) -> int:
    """Mover screen ``count``, or ``default`` when bool/gap.

    tradermonty #700/#655 + xang1234/portfolio AI: ``int(True)→1`` must not
    invent a one-quote Yahoo spend (AI-validate / Ops audit retention peer).
    """
    n = coerce_nonneg_int(value)
    if n is None or n < 1:
        return int(default)
    return min(100, n)


def _coerce_yahoo_screen_timeout_sec(
    value: object, default: int = DEFAULT_YAHOO_SCREEN_TIMEOUT_SEC
) -> int:
    """Per-screen join ceiling seconds, or ``default`` when bool/gap.

    tradermonty #700/#655 + xang1234/portfolio AI: ``int(True)→1`` must not
    invent a 1s hung-screen timeout (soft-allow TTL peer).
    """
    n = coerce_nonneg_int(value)
    if n is None or n < 1:
        return int(default)
    return n


def _coerce_yahoo_claim_max_sec(
    value: object, default: float = DEFAULT_YAHOO_SCREEN_CLAIM_MAX_SEC
) -> float:
    """Inflight claim TTL seconds, or ``default`` when bool/gap.

    tradermonty #700/#655 + xang1234/portfolio AI: ``float(True)→1`` must not
    invent a 1s claim release / stuck-asset band (Ops outcome hours peer).
    """
    from stock_checker.technical_indicators import _finite_signed

    if value is None or not _finite_signed(value):
        return float(default)
    sec = float(value)  # type: ignore[arg-type]
    return sec if sec >= 1.0 else float(default)


def _coerce_yahoo_max_age_hours(
    value: object, default: int = DEFAULT_YAHOO_DISCOVERY_MAX_AGE_HOURS
) -> int:
    """Success-age throttle hours, or ``default`` when bool/gap.

    tradermonty #700/#655 + xang1234/portfolio AI: ``int(True)→1`` must not
    invent a 1h rediscovery band (``yahoo_cache_freshness`` peer; due-from-meta
    was still open after freshness refused).
    """
    n = coerce_nonneg_int(value)
    if n is None or n < 1:
        return int(default)
    return n


def _coerce_yahoo_fail_backoff_hours(
    value: object, default: int = DEFAULT_YAHOO_FAIL_BACKOFF_HOURS
) -> int:
    """Fail-retry backoff hours, or ``default`` when bool/gap.

    tradermonty #700/#655 + xang1234/portfolio AI: ``False→0`` / ``True→1``
    must not invent a cleared or thin fail throttle (numeric ``0`` stays a
    deliberate immediate-retry when a caller passes an int).
    """
    if isinstance(value, bool) or value is None:
        return int(default)
    n = coerce_nonneg_int(value)
    if n is None:
        return int(default)
    return n


def _claim_screen_denom(screen_count: object | None) -> int:
    """Mover-screen roster size for claim share bits; bool/≤0 → DEFAULT_SCREENS.

    Display helpers must not invent a 1-screen denom from ``True`` /
    ``int(True)`` (tradermonty #700/#655 + xang1234 claim honesty).
    """
    if screen_count is None:
        return len(DEFAULT_SCREENS)
    n = coerce_nonneg_int(screen_count)
    if n is None or n < 1:
        return len(DEFAULT_SCREENS)
    return n


class YahooScreenEmptyError(Exception):
    """Yahoo screen returned nothing usable (block / empty payload)."""


def _quotes_from_screen_payload(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, dict):
        quotes = payload.get("quotes")
        if isinstance(quotes, list):
            return [q for q in quotes if isinstance(q, dict)]
    return []


def screen_payload_failed(payload: Any, *, expected: int) -> bool:
    """True when the screen looks blocked or mostly empty (do not stamp cache)."""
    quotes = _quotes_from_screen_payload(payload)
    if not quotes:
        return True
    # tradermonty #700/#655: refuse bool — True→1 invents a 1-quote floor.
    want_n = coerce_nonneg_int(expected)
    if want_n is None or want_n <= 0:
        return True
    want = max(1, want_n)
    floor = max(1, int(want * EMPTY_SCREEN_FRACTION))
    return len(quotes) < floor


def screens_bundle_failed(ok: int, failed: int) -> bool:
    """True when the mover bundle is blocked or majority-failed.

    xang1234: a 403 / empty Finviz snapshot must not raise, and a mostly
    dead refresh is a failed fetch — do not stamp cache fresh or mix in
    leftover quotes from the one screen that still answered.
    """
    # tradermonty #700/#655: refuse bool — True→1 invents a live screen.
    ok_n = _meta_count_or_zero(ok)
    fail_n = _meta_count_or_zero(failed)
    if ok_n <= 0:
        return True
    return fail_n > ok_n


def screens_bundle_partial(ok: int, failed: int) -> bool:
    """True when some screens answered and some failed (not majority-dead).

    xang1234 7e0df1e: skip prune baselines for partly failed fetches — leftover
    quotes from the live screens are still addable, but missing names are not
    a complete drop list.
    """
    if screens_bundle_failed(ok, failed):
        return False
    return _meta_count_or_zero(failed) > 0


def yahoo_discovery_lease_wait_only(
    *,
    screens_failed: object = 0,
    inflight_fails: object = 0,
    timeout_fails: object = 0,
    rate_fails: object = 0,
    plan_fails: object = 0,
    http_fails: object = 0,
) -> bool:
    """True when every failed screen is a held claim (lease wait).

    xang1234 #848: lease waits must not consume provider failure retry budget —
    adapted so inflight-only bundle fails do not bump fail streak or rewrite
    the fail backoff stamp (timeout/rate/plan/http still burn the budget).
    """
    failed = _meta_count_or_zero(screens_failed)
    held = _meta_count_or_zero(inflight_fails)
    if failed <= 0 or held <= 0 or held < failed:
        return False
    if _meta_count_or_zero(timeout_fails) > 0:
        return False
    if _meta_count_or_zero(rate_fails) > 0:
        return False
    if _meta_count_or_zero(plan_fails) > 0:
        return False
    if _meta_count_or_zero(http_fails) > 0:
        return False
    return True


def yahoo_cache_freshness(
    age_sec: float | None,
    *,
    max_age_hours: int = DEFAULT_YAHOO_DISCOVERY_MAX_AGE_HOURS,
    parsed: bool = True,
) -> str:
    """Bound a reused seed by last-good discovery age (xang1234 317b6bb).

    ``never`` = no stamp. ``unknown`` = stamp present but unparsed.
    Otherwise fresh < max_age, aging < 2×, else stale.
    """
    if not parsed:
        return "unknown"
    if age_sec is None:
        return "never"
    # tradermonty #700/#655: refuse bool — True→1h invents a tiny age band;
    # True→1s invents a fake age.
    from stock_checker.technical_indicators import _finite_signed

    hours = _coerce_yahoo_max_age_hours(max_age_hours)
    limit = max(1, hours) * 3600.0
    if not _finite_signed(age_sec):
        return "unknown"
    age = max(0.0, float(age_sec))  # type: ignore[arg-type]
    if age < limit:
        return "fresh"
    if age < 2 * limit:
        return "aging"
    return "stale"


def _naive_utc(dt: datetime) -> datetime:
    """Normalize to naive UTC wall-clock.

    Aware values convert to UTC. Naive values are treated as UTC already
    (legacy stamps + desk ``_parse_book_ts`` parity). Never compare a UTC
    stamp against ``datetime.now()`` in a non-UTC process TZ — that is the
    xang1234 #743 / #744 false-stuck lease bug.
    """
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def yahoo_stamp_utc_iso(now: datetime | None = None) -> str:
    """UTC ISO stamp with ``Z`` for Yahoo discovery success/fail meta.

    xang1234 #744: workers/API may disagree on process TZ; write lease /
    heartbeat activity as aware UTC so age math cannot mark a fresh stamp
    stuck. Naive ``datetime.now().isoformat()`` hid the zone.
    """
    clock = now if now is not None else datetime.now(timezone.utc)
    return _naive_utc(clock).strftime("%Y-%m-%dT%H:%M:%SZ")


def yahoo_clock_utc_naive(now: datetime | None = None) -> datetime:
    """Clock for Yahoo discovery age / backoff (always naive UTC)."""
    if now is None:
        return datetime.now(timezone.utc).replace(tzinfo=None)
    return _naive_utc(now)


def yahoo_fail_streak(meta: Any) -> int:
    """Consecutive failed Yahoo discovery attempts (xang1234 #639).

    Failures that looked like a quiet seed reused the same fail stamp without
    naming how many times in a row movers stayed dead. ``0`` when absent /
    unparseable / success cleared the counter.
    """
    if not isinstance(meta, dict):
        return 0
    return _meta_count_or_zero(meta.get("yahoo_discovery_fail_streak"))


def bump_yahoo_fail_streak(meta: dict[str, Any]) -> int:
    """Increment consecutive-fail counter on a blocked / empty movers fetch."""
    n = yahoo_fail_streak(meta) + 1
    meta["yahoo_discovery_fail_streak"] = n
    return n


def clear_yahoo_fail_streak(meta: dict[str, Any]) -> None:
    """Reset streak after a successful movers snapshot (last_success honesty)."""
    meta["yahoo_discovery_fail_streak"] = 0


# Compact fail reasons for desk (xang1234 #639 last-error chip — not a full
# Manage Sources tooltip). Allowlist only so junk meta cannot inflate the line.
# ``plan`` = payment/plan entitlement (FinRobot FMP 402), not a transient HTTP
# outage — friends must not read a billing wall as Yahoo flake.
# ``rate`` = HTTP 429 / rate-limit (tradermonty #888) — not a generic ``http``
# outage and not a plan wall; still auto-retries after backoff (unlike plan).
YAHOO_FAIL_ERROR_CLASSES: frozenset[str] = frozenset(
    ("timeout", "inflight", "plan", "rate", "http", "empty", "thin", "error")
)
# Hidden spend side of a timeout↔inflight mix (count flag ≠ ownership).
YAHOO_FAIL_ALSO_SHARE_HOT = 50
YAHOO_FAIL_ALSO_SHARE_QUIET = 25
# Claim-drop ownership of the mover screen roster (count ≠ share).
YAHOO_CLAIM_DROP_SHARE_HOT = 50
YAHOO_CLAIM_DROP_SHARE_QUIET = 25
# Remaining screens after claim drop spoke (share ≠ usable roster).
YAHOO_CLAIM_DROP_KEPT_SHARE_STRONG = 75
YAHOO_CLAIM_DROP_KEPT_SHARE_THIN = 50
# Drop vs kept / live vs free share Δ after lean (Mode A missing↔ready /
# Screener unique↔dup + portfolio AI count≠spread + xang1234): lean labels ≠
# how far left%−right% sits.
YAHOO_CLAIM_DROP_VS_KEPT_DELTA_WIDE_PP = 20
YAHOO_CLAIM_DROP_VS_KEPT_DELTA_THIN_PP = 10
YAHOO_CLAIM_LIVE_VS_FREE_DELTA_WIDE_PP = YAHOO_CLAIM_DROP_VS_KEPT_DELTA_WIDE_PP
YAHOO_CLAIM_LIVE_VS_FREE_DELTA_THIN_PP = YAHOO_CLAIM_DROP_VS_KEPT_DELTA_THIN_PP
# Named class owns the mix when its share of timeout+inflight is this high.
YAHOO_FAIL_ALSO_WINNER_STRONG = 75
# Hidden% − winner% after mix lean spoke (labels ≠ how far the shares sit).
YAHOO_FAIL_ALSO_DELTA_WIDE_PP = 20
YAHOO_FAIL_ALSO_DELTA_THIN_PP = 10


def _yahoo_exc_http_code(exc: BaseException) -> int | None:
    """urllib ``code`` or requests ``status_code``; refuse bool."""
    code = getattr(exc, "code", None)
    if code is None:
        code = getattr(exc, "status_code", None)
    if isinstance(code, bool):
        return None
    if isinstance(code, int):
        return code
    try:
        return int(code) if code is not None else None
    except (TypeError, ValueError):
        return None


# tradermonty #707: a bare HTTP 403 is WAF / bad key / edge block — not a plan
# wall. Only promote 403→``plan`` when the body carries an entitlement marker
# (402 / payment-required text stays plan without these).
_YAHOO_PLAN_ENTITLEMENT_MARKERS: tuple[str, ...] = (
    "subscription",
    "legacy endpoint",
    "restricted endpoint",
    "premium query",
    "not available under your current",
)


def _yahoo_plan_entitlement_in_msg(msg: str) -> bool:
    """True when error text names a billing / entitlement refusal."""
    text = (msg or "").lower()
    return any(marker in text for marker in _YAHOO_PLAN_ENTITLEMENT_MARKERS)


def classify_yahoo_discovery_error(
    exc: BaseException | None = None,
    *,
    screens_ok: int | None = None,
    screens_failed: int | None = None,
    timeout_fails: int = 0,
    inflight_fails: int = 0,
    rate_fails: int = 0,
    plan_fails: int = 0,
    http_fails: int = 0,
) -> str:
    """Map a dead Yahoo movers fetch to a compact error class.

    xang1234 #639 reports content-source failures by kind so friends see
    *why* movers stayed dead — not only N× / fail age. Bundle path:
    ``empty`` when no screen answered; ``thin`` when majority failed but
    some answered. Transport timeouts own the class when they are the
    majority of failed screens (hung ≠ quiet empty). A still-live worker
    that refused a second ``yf.screen`` is ``inflight`` (held ≠ a new hang).
    Per-screen HTTP wraps (``YahooScreenEmptyError`` from yf) count as
    ``plan`` / ``rate`` / ``http`` when those own the fail mix — otherwise
    a 429 thrash looks like quiet empty (tradermonty #888 / FinRobot #119).
    Exception path: ``inflight`` / ``timeout`` / ``plan`` / ``rate`` /
    ``http`` / ``error``. FinRobot #119: HTTP 402 / payment-required is
    account plan access, not a retryable provider outage — keep it out of
    the generic ``http`` bucket so the Universe glance speaks ``plan``.
    tradermonty #707: HTTP 403 is ``plan`` only when the body carries an
    entitlement marker (restricted/premium/subscription) — bare 403 stays
    ``http`` (WAF / bad key ≠ billing wall).
    tradermonty #888: HTTP 429 / rate-limit is not a generic ``http`` flake
    (and not a breaker/plan wall) — speak ``rate`` so backoff≠outage.
    """
    # tradermonty #700/#655: refuse bool — True→1 invents timeout/thin class.
    timed_out = _meta_count_or_zero(timeout_fails)
    held = _meta_count_or_zero(inflight_fails)
    rate_n = _meta_count_or_zero(rate_fails)
    plan_n = _meta_count_or_zero(plan_fails)
    http_n = _meta_count_or_zero(http_fails)
    if screens_ok is not None and screens_failed is not None:
        ok_n = _meta_count_or_zero(screens_ok)
        fail_n = _meta_count_or_zero(screens_failed)
        typed = timed_out + held + rate_n + plan_n + http_n
        other_fails = max(0, fail_n - typed)
        dead = ok_n <= 0 or screens_bundle_failed(ok_n, fail_n)
        # Prefer inflight when a refused second spend owns (or ties) peers.
        if (
            held > 0
            and held >= max(1, timed_out)
            and held >= max(1, rate_n)
            and held >= max(1, plan_n)
            and held >= max(1, http_n)
            and held >= max(1, other_fails)
        ):
            if dead:
                return "inflight"
        # Prefer timeout when a fresh hang owns (or ties) the remaining fails.
        if (
            timed_out > 0
            and timed_out >= max(1, rate_n)
            and timed_out >= max(1, plan_n)
            and timed_out >= max(1, http_n)
            and timed_out >= max(1, other_fails)
        ):
            if dead:
                return "timeout"
        # Plan wall before rate/http (FinRobot #119 — entitlement ≠ throttle).
        if plan_n > 0 and plan_n >= max(1, other_fails) and plan_n >= max(
            1, rate_n
        ) and plan_n >= max(1, http_n):
            if dead:
                return "plan"
        # Rate before generic http / empty (tradermonty #888).
        if rate_n > 0 and rate_n >= max(1, other_fails) and rate_n >= max(
            1, http_n
        ):
            if dead:
                return "rate"
        if http_n > 0 and http_n >= max(1, other_fails):
            if dead:
                return "http"
        if ok_n <= 0:
            return "empty"
        if screens_bundle_failed(ok_n, fail_n):
            return "thin"
    if exc is None:
        return "error"
    # fetch_yahoo_screen_symbols wraps yf HTTP failures as empty-from-cause.
    # Walk one cause hop so 429/402/403 are not silent empty (#888 / #119).
    if isinstance(exc, YahooScreenEmptyError):
        cause = exc.__cause__ or exc.__context__
        if cause is not None and cause is not exc:
            chained = classify_yahoo_discovery_error(cause)
            if chained in ("rate", "plan", "http", "timeout", "inflight"):
                return chained
        return "empty"
    name = type(exc).__name__.lower()
    msg = str(exc).lower()
    if "still in flight" in msg:
        return "inflight"
    if (
        isinstance(exc, TimeoutError)
        or "timeout" in name
        or "timed out" in msg
        or "timeout" in msg
    ):
        return "timeout"
    # HTTP status code on urllib/requests-style errors (opaque messages still
    # classify). Refuse bool — True must not invent plan/rate via code=True.
    code = _yahoo_exc_http_code(exc)
    # Payment/plan before generic http (FinRobot ProviderPlanError / 402).
    if (
        code == 402
        or "402" in msg
        or "payment required" in msg
        or "payment/plan" in msg
        or "plan access" in msg
        or "providerplan" in name
    ):
        return "plan"
    # tradermonty #707: 403 is plan only with an entitlement marker — bare
    # 403 stays http (WAF / bad key ≠ billing wall).
    if (code == 403 or "403" in msg) and _yahoo_plan_entitlement_in_msg(msg):
        return "plan"
    # Rate-limit before generic http (tradermonty #888 — 429 ≠ breaker/http).
    if (
        code == 429
        or "429" in msg
        or "too many requests" in msg
        or "rate limit" in msg
        or "rate-limit" in msg
        or "ratelimit" in name
    ):
        return "rate"
    if (
        "http" in name
        or "403" in msg
        or "404" in msg
        or "http error" in msg
        or code in (403, 404)
    ):
        return "http"
    if "empty" in msg:
        return "empty"
    return "error"


def set_yahoo_discovery_error(meta: dict[str, Any], klass: str) -> str:
    """Persist allowlisted fail class on universe meta (clear junk)."""
    clean = str(klass or "").strip().lower()
    if clean not in YAHOO_FAIL_ERROR_CLASSES:
        clean = "error"
    meta["last_yahoo_discovery_error"] = clean
    return clean


def set_yahoo_discovery_error_sides(
    meta: dict[str, Any],
    *,
    timeout_fails: int = 0,
    inflight_fails: int = 0,
) -> None:
    """Persist timeout/inflight screen counts for glance mix honesty."""
    # tradermonty #700/#655: refuse bool — True→1 invents a hung-screen side.
    meta["last_yahoo_timeout_fails"] = _meta_count_or_zero(timeout_fails)
    meta["last_yahoo_inflight_fails"] = _meta_count_or_zero(inflight_fails)


def clear_yahoo_discovery_error(meta: dict[str, Any]) -> None:
    """Drop last-error class after a successful movers snapshot."""
    meta.pop("last_yahoo_discovery_error", None)
    meta.pop("last_yahoo_timeout_fails", None)
    meta.pop("last_yahoo_inflight_fails", None)


def set_yahoo_discovery_claim_drops(
    meta: dict[str, Any],
    drops: int,
    *,
    dead: int = 0,
    stale: int = 0,
) -> int:
    """Persist how many dead/stale screen claims the last spend released.

    ``dead`` = finished worker · ``stale`` = live zombie past claim TTL
    (xang1234 history: say what each release did — absolute N alone hid why).
    """
    # tradermonty #700/#655: refuse bool — True→1 invents a claim-drop sample.
    n = _meta_count_or_zero(drops)
    n_dead = _meta_count_or_zero(dead)
    n_stale = _meta_count_or_zero(stale)
    if n <= 0:
        meta["last_yahoo_claim_drops"] = 0
        meta["last_yahoo_claim_drops_dead"] = 0
        meta["last_yahoo_claim_drops_stale"] = 0
        return 0
    n_dead = min(n_dead, n)
    n_stale = min(n_stale, n - n_dead)
    meta["last_yahoo_claim_drops"] = n
    meta["last_yahoo_claim_drops_dead"] = n_dead
    meta["last_yahoo_claim_drops_stale"] = n_stale
    return n


def set_yahoo_discovery_claim_live(
    meta: dict[str, Any],
    live: int,
    *,
    screens: Sequence[str] | None = None,
) -> int:
    """Persist how many screen claims stay held after the last spend.

    Alive workers inside the claim TTL are not released (xang1234 #726
    single-flight) — a later catch-up of that screen is refused until TTL.
    Absolute claim-drop / ok screens alone hid a stuck hung worker once
    other screens went green (xang1234 history: stuck asset not silent).
    Optional ``screens`` names which presets are still held (xang1234:
    say what a stuck asset blocks — absolute N alone hid the sleeve).
    Junk / negative → 0. Returns the stored count.
    """
    # tradermonty #700/#655: refuse bool — True→1 invents a stuck claim live.
    n = _meta_count_or_zero(live)
    meta["last_yahoo_claim_live"] = n
    if n <= 0:
        meta["last_yahoo_claim_live_screens"] = []
        return 0
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in screens or ():
        label = _claim_live_screen_short(raw)
        if not label or label in seen:
            continue
        seen.add(label)
        cleaned.append(label)
        if len(cleaned) >= n:
            break
    meta["last_yahoo_claim_live_screens"] = cleaned
    return n


def yahoo_discovery_claim_drops(meta: Any) -> int:
    """Read last claim-release count; junk / missing / bool → 0."""
    if not isinstance(meta, dict):
        return 0
    return _meta_count_or_zero(meta.get("last_yahoo_claim_drops"))


def yahoo_discovery_claim_live(meta: Any) -> int:
    """Read last still-held screen claim count; junk / missing / bool → 0."""
    if not isinstance(meta, dict):
        return 0
    return _meta_count_or_zero(meta.get("last_yahoo_claim_live"))


# Compact Ops labels — full Yahoo preset names blow the Universe clip.
# Unknown-preset token ceiling — bare ``token[:12]`` lied when bool
# (breadth pulse / Ideas tip-sha clip peers).
CLAIM_LIVE_SCREEN_CHARS = 12
_CLAIM_LIVE_SCREEN_SHORT: dict[str, str] = {
    "day_gainers": "gainers",
    "day_losers": "losers",
    "most_actives": "actives",
}


def _coerce_claim_live_screen_chars(
    value: object, default: int = CLAIM_LIVE_SCREEN_CHARS
) -> int:
    """Positive unknown Yahoo screen-label ceiling, or ``default`` when bool/gap/≤0.

    FinRobot + xang1234 screener + tradermonty #700/#655 + portfolio AI:
    ``True→1`` must not invent a one-char Universe hung-screen tag via
    ``token[:True]``; ``False→0`` must not wipe (breadth pulse / Ideas
    tip-sha clip peers — unknown presets were still bare ``[:12]`` after
    glance line clips closed).
    """
    n = coerce_nonneg_int(value)
    if n is None or n <= 0:
        return int(default)
    return n


def _claim_live_screen_short(raw: Any, n: object = None) -> str:
    """Map a Yahoo screen key to a short Ops label; junk → \"\"."""
    key = str(raw or "").strip().lower().replace("-", "_").replace(" ", "_")
    if not key:
        return ""
    if key in _CLAIM_LIVE_SCREEN_SHORT:
        return _CLAIM_LIVE_SCREEN_SHORT[key]
    # Unknown preset: keep a short token so glance stays readable.
    # True→1 must not invent a one-char tag via token[:True]
    # (breadth / tip-sha peers — truncate was still bare [:12]).
    token = re.sub(r"[^a-z0-9_]+", "", key)
    if not token:
        return ""
    ceiling = _coerce_claim_live_screen_chars(
        CLAIM_LIVE_SCREEN_CHARS if n is None else n
    )
    return token[:ceiling]


def yahoo_discovery_claim_live_screens(
    meta: Any,
) -> tuple[str, list[str]]:
    """Name stuck screens when claim live already spoke (display only).

    Absolute ``N claim live`` hid which preset still blocks catch-up
    (xang1234 history: say what a stuck asset blocks + Screener junk-list
    pointer + soft-allow gap ``last SYM``). Sole → ``last gainers``;
    multi → ``in gainers · losers``; missing / zero → silent. Returns
    ``(bit, labels)``.
    """
    n = yahoo_discovery_claim_live(meta)
    if n <= 0 or not isinstance(meta, dict):
        return "", []
    raw = meta.get("last_yahoo_claim_live_screens")
    labels: list[str] = []
    seen: set[str] = set()
    if isinstance(raw, (list, tuple)):
        for item in raw:
            label = _claim_live_screen_short(item)
            if not label or label in seen:
                continue
            seen.add(label)
            labels.append(label)
            if len(labels) >= n:
                break
    if not labels:
        return "", []
    if len(labels) == 1:
        return f"last {labels[0]}", labels
    return f"in {' · '.join(labels)}", labels


def yahoo_discovery_claim_live_screen_sample_gap(
    labels: Sequence[str] | None,
) -> str:
    """Speak ``tied`` when ≥2 named stuck screens (display only).

    Multi ``in gainers · losers`` alone hid that equal one-claim sleeves
    have no owner (Screener junk-list / claim-drop reason sample-gap +
    soft-allow / LAYA ``_decision_sample_gap`` parity + portfolio AI
    speak-both-sides). Sole ``last …`` / empty / junk stay silent on gap
    (each hung preset is one claim — no strict lead among equals).
    """
    if not isinstance(labels, (list, tuple)):
        return ""
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in labels:
        label = str(item or "").strip()
        if not label or label in seen:
            continue
        seen.add(label)
        cleaned.append(label)
    if len(cleaned) < 2:
        return ""
    return "tied"


def yahoo_discovery_claim_live_share(
    live: object,
    *,
    screen_count: object | None = None,
) -> tuple[str, float | None, str]:
    """Claim-live ownership of the mover screen roster (portfolio AI count≠share).

    Absolute ``N claim live`` hid whether one hung screen or most of the
    bundle was still held after peers went green (xang1234 stuck-asset +
    claim-drop share parity). Same hot≥50% / quiet≤25% bands as claim-drop
    share. Zero / junk → silent. Returns ``(bit, pct, severity)``.
    """
    return yahoo_discovery_claim_drop_share(live, screen_count=screen_count)


def yahoo_discovery_claim_drop_reasons(
    meta: Any,
) -> tuple[str, int, int]:
    """Dead vs stale sides when claim drops already spoke (display only).

    Absolute ``N claim drop`` hid whether a finished worker leftover or a
    hung zombie was cleared (xang1234 history: say what each release did).
    Returns ``(bit, dead, stale)``. Zero total / both sides zero → silent
    (legacy meta without reason keys stays quiet). All-dead → ``dead``;
    all-stale → ``stale``; mix → ``N dead · M stale``.
    """
    if not isinstance(meta, dict):
        return "", 0, 0
    total = yahoo_discovery_claim_drops(meta)
    if total <= 0:
        return "", 0, 0
    dead = _meta_count_or_zero(meta.get("last_yahoo_claim_drops_dead"))
    stale = _meta_count_or_zero(meta.get("last_yahoo_claim_drops_stale"))
    dead = min(dead, total)
    stale = min(stale, total - dead)
    if dead <= 0 and stale <= 0:
        return "", 0, 0
    if dead > 0 and stale <= 0:
        return ("dead" if dead == total else f"{dead} dead"), dead, 0
    if stale > 0 and dead <= 0:
        return ("stale" if stale == total else f"{stale} stale"), 0, stale
    return f"{dead} dead · {stale} stale", dead, stale


def _claim_two_side_lead(
    left: object,
    right: object,
    *,
    left_name: str,
    right_name: str,
) -> tuple[str, str, float | None]:
    """Strict lead between two positive claim-side counts (display only).

    Both sides must be >0 and total ≥2; strict lead → ``lead NAME · N%``;
    ties / sole-side / junk → silent. Shared by dead/stale reason lead and
    drop/live activity lead. Bool/gap/NaN → 0 (never ``True→1``).
    Share keeps one decimal so ``2/3`` cannot print whole ``67%``.
    """
    n_left = _meta_count_or_zero(left)
    n_right = _meta_count_or_zero(right)
    total = n_left + n_right
    if total < 2 or n_left <= 0 or n_right <= 0:
        return "", "", None
    if n_left == n_right:
        return "", "", None
    if n_right > n_left:
        name, n = right_name, n_right
    else:
        name, n = left_name, n_left
    share = _yahoo_keep_share_pct(n, total)
    return f"lead {name} · {_yahoo_keep_share_print(share)}", name, share


def yahoo_discovery_claim_drop_reason_lead(
    dead: object,
    stale: object,
) -> tuple[str, str, float | None]:
    """Strict lead among dead vs stale claim-drop reasons (display only).

    Absolute ``N dead · M stale`` hid which release reason owns the sweep
    (Screener junk-list lead / soft-allow gap-symbol lead + portfolio AI
    count≠share + xang1234 multi-meter). Returns ``(bit, name, share_pct)``.
    Both sides must be >0 and total ≥2; strict lead → ``lead stale · N%``;
    ties / sole-side / junk → silent (use
    ``yahoo_discovery_claim_drop_reason_sample_gap`` for ``tied``).
    """
    return _claim_two_side_lead(
        dead, stale, left_name="dead", right_name="stale"
    )


def yahoo_discovery_claim_drop_reason_sample_gap(
    dead: object,
    stale: object,
) -> str:
    """Speak ``tied`` when dead/stale both spoke with no strict lead.

    ≥2 reasons with equal dead and stale speaks ``tied`` after the reason
    bit (soft-allow / Screener junk-list sample-gap parity). Lead cases /
    sole-side / zero stay silent on gap. Absolute sides alone hid that a
    50/50 release has no owner. Bool/gap → silent (never ``True→1``).
    Display only.
    """
    n_dead = _meta_count_or_zero(dead)
    n_stale = _meta_count_or_zero(stale)
    if n_dead <= 0 or n_stale <= 0:
        return ""
    lead_bit, _name, _share = yahoo_discovery_claim_drop_reason_lead(
        n_dead, n_stale
    )
    if lead_bit:
        return ""
    return "tied"


def yahoo_discovery_claim_drop_vs_live_lead(
    drops: object,
    live: object,
) -> tuple[str, str, float | None]:
    """Strict lead among claim-drop vs claim-live counts (display only).

    Absolute ``N claim drop`` beside ``M claim live`` hid which claim
    activity owns the sweep (release leftovers vs still-stuck screens —
    xang1234 multi-meter + portfolio AI speak-both-sides after both bits).
    Returns ``(bit, name, share_pct)``. Both sides must be >0 and total ≥2;
    strict lead → ``lead drop · N%`` / ``lead live · N%``; ties / sole-side
    / junk → silent (use ``yahoo_discovery_claim_drop_vs_live_sample_gap``).
    """
    return _claim_two_side_lead(
        drops, live, left_name="drop", right_name="live"
    )


def yahoo_discovery_claim_drop_vs_live_sample_gap(
    drops: object,
    live: object,
) -> str:
    """Speak ``drop/live tied`` when both sides spoke with no strict lead.

    Prefixed ``drop/live`` so the bit stays distinct from claim-live screen
    ``tied`` after ``in …``. Lead cases / sole-side / zero stay silent.
    Absolute drop+live alone hid that a 50/50 claim activity has no owner.
    Bool/gap → silent (never ``True→1``). Display only.
    """
    n_drops = _meta_count_or_zero(drops)
    n_live = _meta_count_or_zero(live)
    if n_drops <= 0 or n_live <= 0:
        return ""
    lead_bit, _name, _share = yahoo_discovery_claim_drop_vs_live_lead(
        n_drops, n_live
    )
    if lead_bit:
        return ""
    return "drop/live tied"


def yahoo_discovery_claim_drop_share(
    drops: object,
    *,
    screen_count: object | None = None,
) -> tuple[str, float | None, str]:
    """Claim-drop ownership of the mover screen roster (portfolio AI count≠share).

    Absolute ``N claim drop`` hid whether one zombie or most of the bundle
    was cleared before spend. Share uses ``len(DEFAULT_SCREENS)`` unless
    ``screen_count`` is passed. ``hot`` ≥50% · ``quiet`` ≤25% · mid shows
    the percent only. Zero / junk / bool → silent (never ``True→1`` /
    ``True→1-screen`` denom). Share keeps one decimal so ``2/3`` cannot
    print whole ``67%``. Returns ``(bit, pct, severity)`` ready to
    append after the count (``hot · 66.7%``).
    """
    n = _meta_count_or_zero(drops)
    if n <= 0:
        return "", None, ""
    denom = _claim_screen_denom(screen_count)
    pct = _yahoo_keep_share_pct(min(n, denom), denom)
    shown = _yahoo_keep_share_print(pct)
    if pct >= YAHOO_CLAIM_DROP_SHARE_HOT:
        return f"hot · {shown}", pct, "hot"
    if pct <= YAHOO_CLAIM_DROP_SHARE_QUIET:
        return f"quiet · {shown}", pct, "quiet"
    return shown, pct, "ok"


def _yahoo_discovery_claim_vs_remainder(
    held: object,
    *,
    noun: str,
    screen_count: object | None = None,
) -> tuple[str, int | None, float | None, str]:
    """Remaining screens opposite a held claim count (display only).

    Shared by claim-drop→kept and claim-live→free. Zero / junk / bool held
    → silent (never ``True→1``). Remainder = denom − min(held, denom);
    ``strong`` ≥75% · ``thin`` <50% · mid shows the percent only. All-held
    → ``vs 0 {noun} · thin · 0%``. Bool/≤0 ``screen_count`` → DEFAULT.
    Share keeps one decimal so ``2/3`` cannot print whole ``67%``.
    """
    n = _meta_count_or_zero(held)
    if n <= 0:
        return "", None, None, ""
    label = str(noun or "").strip() or "kept"
    denom = _claim_screen_denom(screen_count)
    rem = max(0, denom - min(n, denom))
    pct = _yahoo_keep_share_pct(rem, denom)
    shown = _yahoo_keep_share_print(pct)
    if pct >= YAHOO_CLAIM_DROP_KEPT_SHARE_STRONG:
        severity = "strong"
        bit = f"vs {rem} {label} · strong · {shown}"
    elif pct < YAHOO_CLAIM_DROP_KEPT_SHARE_THIN:
        severity = "thin"
        bit = f"vs {rem} {label} · thin · {shown}"
    else:
        severity = "ok"
        bit = f"vs {rem} {label} · {shown}"
    return bit, rem, pct, severity


def yahoo_discovery_claim_drop_vs_kept(
    drops: object,
    *,
    screen_count: object | None = None,
) -> tuple[str, int | None, float | None, str]:
    """Remaining screens when claim-drop share already spoke (display only).

    Absolute drop% alone hid whether the mover roster still had usable
    screens (Screener junk vs ok / soft-allow gap vs other + portfolio AI
    speak-both-sides). Returns ``(bit, kept_n, kept_pct, severity)``.
    Zero / junk drops → silent. Kept = denom − min(drops, denom);
    ``strong`` ≥75% · ``thin`` <50% · mid shows the percent only.
    All-drop → ``vs 0 kept · thin · 0%``.
    """
    return _yahoo_discovery_claim_vs_remainder(
        drops, noun="kept", screen_count=screen_count
    )


def yahoo_discovery_claim_drop_vs_kept_lean(
    drop_severity: str,
    kept_severity: str,
) -> tuple[str, bool]:
    """Lean agreement of claim-drop vs kept share bands (display only).

    Absolute ``hot|quiet · P%`` beside ``vs N kept · strong|thin`` hid
    whether the two *severity* bands agree (Screener junk vs ok lean /
    opportunity damaged vs ok lean + portfolio AI speak-both-sides +
    xang1234 severity). Align when ``hot|thin`` or ``quiet|strong``; clash
    when exactly one lean spoke or the pair disagrees. Adverse clash
    (drop hot / kept thin mismatch, or sole hot/thin) warns. Mid both
    silent. Desk keeps this in ``claim_lean`` so the Universe clip stays
    short. Not a gate.
    """
    drop = str(drop_severity or "").strip().casefold()
    kept = str(kept_severity or "").strip().casefold()
    drop_lean = drop in {"hot", "quiet"}
    kept_lean = kept in {"strong", "thin"}
    if drop_lean and kept_lean:
        matched = (drop == "hot" and kept == "thin") or (
            drop == "quiet" and kept == "strong"
        )
        if matched:
            return f"drop vs kept align · {drop}|{kept}", False
        return f"drop vs kept clash · drop {drop} · kept {kept}", True
    if drop_lean != kept_lean:
        drop_label = drop if drop_lean else (drop or "ok")
        kept_label = kept if kept_lean else (kept or "ok")
        warn = drop == "hot" or kept == "thin"
        return (
            f"drop vs kept clash · drop {drop_label} · kept {kept_label}",
            warn,
        )
    return "", False



def yahoo_discovery_claim_drop_vs_kept_delta(
    drop_share_pct: object,
    kept_share_pct: object,
    *,
    lean_bit: object = "",
    wide_pp: float = YAHOO_CLAIM_DROP_VS_KEPT_DELTA_WIDE_PP,
    thin_pp: float = YAHOO_CLAIM_DROP_VS_KEPT_DELTA_THIN_PP,
) -> tuple[float | None, str, str, bool]:
    """Share Δ after claim-drop vs kept severity lean (display only).

    Lean alone hid how far ``drop% − kept%`` sits (Mode A missing↔ready /
    Screener unique↔dup / Yahoo keep↔book share Δ + portfolio AI
    count≠spread + xang1234). Requires lean already spoke. Wide ≥``wide_pp``
    · thin <``thin_pp`` · mid → ``clash · lean · Δ mid`` (warn). Adverse
    ``clash`` / ``align · hot|thin`` + Δ wide warns; ``quiet|strong`` stays
    calm even on wide. Refuse bool lean — ``str(True)`` cannot unlock Δ
    after lean never spoke; refuse bool pct — ``True→1pp`` cannot invent Δ.

    Returns ``(delta_pp, delta_severity, lean_vs_delta, lean_vs_delta_warn)``.
    Not a new entry gate.
    """
    # Refuse bool lean — str(True)→"True" must not unlock Δ without a real lean.
    if isinstance(lean_bit, bool):
        return None, "", "", False
    if not str(lean_bit or "").strip():
        return None, "", "", False
    # Refuse bool pct — True→1 / False→0 must not invent a mid/thin Δ.
    if isinstance(drop_share_pct, bool) or isinstance(kept_share_pct, bool):
        return None, "", "", False
    drop = _yahoo_keep_share(drop_share_pct)
    kept = _yahoo_keep_share(kept_share_pct)
    if (
        drop is None
        or kept is None
        or drop < 0
        or kept < 0
        or drop > 100
        or kept > 100
    ):
        return None, "", "", False
    raw = _yahoo_keep_tenth_pp(drop - kept)
    abs_delta = abs(raw)
    try:
        wide_floor = float(wide_pp)
    except (TypeError, ValueError):
        wide_floor = float(YAHOO_CLAIM_DROP_VS_KEPT_DELTA_WIDE_PP)
    try:
        thin_ceil = float(thin_pp)
    except (TypeError, ValueError):
        thin_ceil = float(YAHOO_CLAIM_DROP_VS_KEPT_DELTA_THIN_PP)
    if thin_ceil < 0:
        thin_ceil = float(YAHOO_CLAIM_DROP_VS_KEPT_DELTA_THIN_PP)
    if wide_floor <= thin_ceil:
        wide_floor = float(YAHOO_CLAIM_DROP_VS_KEPT_DELTA_WIDE_PP)
        thin_ceil = float(YAHOO_CLAIM_DROP_VS_KEPT_DELTA_THIN_PP)
    delta_sev = ""
    if abs_delta >= wide_floor:
        delta_sev = "wide"
    elif abs_delta < thin_ceil:
        delta_sev = "thin"
    lean = str(lean_bit).strip()
    if delta_sev:
        lean_vs_delta = f"align · {delta_sev}"
        lean_vs_delta_warn = delta_sev == "wide" and (
            lean.startswith("drop vs kept clash")
            or lean.startswith("drop vs kept align · hot|thin")
        )
        return raw, delta_sev, lean_vs_delta, lean_vs_delta_warn
    return raw, "", "clash · lean · Δ mid", True


def yahoo_discovery_claim_drop_vs_kept_delta_lead(
    delta_pp: object,
    delta_severity: str,
    *,
    lean_vs_delta: str = "",
) -> str:
    """Name which sleeve owns a spoken claim-drop vs kept Δ (display only).

    When lean vs Δ already spoke with a Δ (wide|thin) and ±pp ≠ 0,
    positive ``drop% − kept%`` → ``drop``; negative → ``kept``. Mid-Δ
    clash / 0pp stay silent. Signed pp alone hid which claim-roster
    sleeve owns the spread (Mode A missing↔ready Δ lead / Screener
    unique↔dup Δ lead / Yahoo keep↔book Δ lead + portfolio AI
    speak-both-sides + xang1234 after claim-drop vs kept share Δ).
    Returns ``drop|kept`` / ``\"\"``. Refuse bool — ``True→1pp`` cannot
    invent Δ lead. Not a new entry gate.
    """
    if not str(lean_vs_delta or "").startswith("align ·"):
        return ""
    if str(delta_severity or "").strip().casefold() not in {"wide", "thin"}:
        return ""
    # tradermonty #700/#655: refuse bool — True→1pp must not invent Δ lead.
    if isinstance(delta_pp, bool) or not _finite_signed(delta_pp):
        return ""
    pp = float(delta_pp)  # type: ignore[arg-type]
    if pp == 0:
        return ""
    return "drop" if pp > 0 else "kept"


def yahoo_discovery_claim_drop_vs_kept_delta_lead_size(
    drop_share_pct: object,
    *,
    delta_lead: str = "",
) -> tuple[float | None, float | None, float | None]:
    """How many times louder owns quieter after drop|kept Δ lead.

    When ``delta_lead`` already spoke (``drop|kept``) and drop % is known,
    ``Δ lead size · N×`` is louder%÷quieter% (``kept = 100 − drop``);
    zero quieter (all drop / all kept) stays silent. Lead name ≠ magnitude
    (Mode A missing↔ready / Screener unique↔dup / Yahoo keep↔book Δ lead
    size + portfolio AI count≠share + xang1234 after claim-drop vs kept
    Δ lead). Returns ``(size, louder_pct, quieter_pct)`` or
    ``(None, None, None)``. Refuse bool — ``True→1%`` cannot invent
    ``Δ lead size · 1×``. Sides keep tenths so ``2/3`` cannot print
    whole ``67%``. Not a new entry gate.
    """
    lead = str(delta_lead or "").strip().casefold()
    if lead not in {"drop", "kept"}:
        return None, None, None
    drop = _yahoo_keep_share(drop_share_pct)
    if drop is None or drop < 0 or drop > 100:
        return None, None, None
    kept = 100.0 - drop
    louder = max(drop, kept)
    quieter = min(drop, kept)
    if quieter <= 0:
        return None, None, None
    return round(louder / quieter, 2), louder, quieter


def yahoo_discovery_claim_drop_kept_vs_live_free(
    drop_kept_lean: str,
    live_free_lean: str,
) -> tuple[str, bool]:
    """Mood agreement of drop-vs-kept lean vs live-vs-free lean (display only).

    Absolute ``drop vs kept align|clash`` beside ``live vs free align|clash``
    hid whether the two claim meters *agree* — FinRobot edge/conf + portfolio
    AI speak-both-sides + xang1234 multi-meter + improve-tick fresher polarity
    vs scan-meter after claim-drop vs kept lean + claim-live vs free lean hid
    meter agreement. Both calm → ``drop-kept vs live-free align · both
    align`` (confirm). Both adverse → ``… · both clash`` (warn — dual-clash
    ≠ quiet confirm; soft-allow share/lean parity). Mixed →
    ``clash · drop-kept vs live-free · drop clash · live-free align`` /
    ``clash · drop-kept vs live-free · drop align · live-free clash``
    (warn; stage name stays on the chip for lean meta). Sole side silent.
    Desk keeps this under ``claim_lean``. Not a gate.
    """
    dk = str(drop_kept_lean or "").strip()
    lf = str(live_free_lean or "").strip()
    if not dk or not lf:
        return "", False
    dk_adverse = "clash" in dk.casefold()
    lf_adverse = "clash" in lf.casefold()
    if dk_adverse == lf_adverse:
        if dk_adverse:
            return "drop-kept vs live-free align · both clash", True
        return "drop-kept vs live-free align · both align", False
    if dk_adverse:
        return (
            "clash · drop-kept vs live-free · drop clash · live-free align",
            True,
        )
    return (
        "clash · drop-kept vs live-free · drop align · live-free clash",
        True,
    )


def yahoo_discovery_claim_hung_band(
    hung: bool,
    live_share_severity: str,
) -> tuple[str, bool]:
    """Hung live claims vs absolute share band (display only).

    Absolute hung hid whether stuck screens own most of the mover roster
    or only a quiet sleeve — improve-tick stuck band · aging|stale +
    xang1234 severity + portfolio AI count≠share after claim lean hung
    alone. When hung already spoke, lean also names ``hung band ·
    hot|quiet``. Mid share / missing hung silent. Sides explain only (no
    extra warn; hung already opens the fold). Desk keeps this under
    ``claim_lean``. Not a gate.
    """
    if not hung:
        return "", False
    sev = str(live_share_severity or "").strip().lower()
    if sev not in {"hot", "quiet"}:
        return "", False
    return f"hung band · {sev}", False


def yahoo_discovery_claim_hung_vs_live_free(
    hung_band: str,
    live_free_lean: str,
) -> tuple[str, bool]:
    """Hung share-band vs live-vs-free lean mood (display only).

    Absolute ``hung band · hot|quiet`` beside ``live vs free align|clash``
    hid whether the stuck clock and the live/free meter *agree* the
    Universe is not free — FinRobot edge/conf + portfolio AI
    speak-both-sides + xang1234 multi-meter + improve-tick stuck vs scan
    after hung band alone hid live-free agreement. Hung is always
    adverse; live-free clash → ``hung vs live-free align · clash``
    (confirm). Live-free align →
    ``clash · hung vs live-free · live-free align`` (warn — a calm free
    meter does not make a hung clock look live). Sole side silent. Desk
    keeps this under ``claim_lean``. Not a gate.
    """
    hb = str(hung_band or "").strip()
    lf = str(live_free_lean or "").strip()
    if not hb or not lf:
        return "", False
    if "clash" in lf.casefold():
        return "hung vs live-free align · clash", False
    return "clash · hung vs live-free · live-free align", True


def yahoo_discovery_claim_hung_vs_drop_kept(
    hung_band: str,
    drop_kept_lean: str,
) -> tuple[str, bool]:
    """Hung share-band vs drop-vs-kept lean mood (display only).

    Absolute ``hung band · hot|quiet`` beside ``drop vs kept align|clash``
    hid whether the stuck clock and the release meter *agree* the Universe
    is not free — FinRobot edge/conf + portfolio AI speak-both-sides +
    xang1234 multi-meter + hung vs live-free peer after hung band alone
    hid drop-kept agreement. Hung is always adverse; drop-kept clash →
    ``hung vs drop-kept align · clash`` (confirm). Drop-kept align →
    ``clash · hung vs drop-kept · drop-kept align`` (warn — a calm kept
    meter does not make a hung clock look live). Sole side silent. Desk
    keeps this under ``claim_lean``. Not a gate.
    """
    hb = str(hung_band or "").strip()
    dk = str(drop_kept_lean or "").strip()
    if not hb or not dk:
        return "", False
    if "clash" in dk.casefold():
        return "hung vs drop-kept align · clash", False
    return "clash · hung vs drop-kept · drop-kept align", True


def yahoo_discovery_claim_hung_lf_vs_hung_dk(
    hung_vs_live_free: str,
    hung_vs_drop_kept: str,
) -> tuple[str, bool]:
    """Mood agreement of hung-vs-live-free vs hung-vs-drop-kept (display only).

    Absolute ``hung vs live-free align|clash`` beside ``hung vs drop-kept
    align|clash`` hid whether the two hung peer meters *agree* — FinRobot
    edge/conf + portfolio AI speak-both-sides + xang1234 multi-meter +
    improve-tick fresher polarity vs scan-meter + drop-kept vs live-free
    after hung vs live-free + hung vs drop-kept hid meter agreement.
    Hung peer bits that start with ``clash ·`` are warn (calm peer hides
    hung); ``hung vs … align · clash`` is confirm. Both confirm →
    ``hung lf vs hung dk align · both align`` (confirm). Both warn →
    ``… · both clash`` (warn — dual-clash ≠ quiet confirm). Mixed →
    ``clash · hung lf vs hung dk · lf clash|align · dk …`` (warn). Sole
    side silent. Desk keeps this under ``claim_lean``. Not a gate.
    """
    hlf = str(hung_vs_live_free or "").strip()
    hdk = str(hung_vs_drop_kept or "").strip()
    if not hlf or not hdk:
        return "", False
    hlf_warn = hlf.casefold().startswith("clash ·")
    hdk_warn = hdk.casefold().startswith("clash ·")
    if hlf_warn == hdk_warn:
        if hlf_warn:
            return "hung lf vs hung dk align · both clash", True
        return "hung lf vs hung dk align · both align", False
    if hlf_warn:
        return "clash · hung lf vs hung dk · lf clash · dk align", True
    return "clash · hung lf vs hung dk · lf align · dk clash", True


def _yahoo_discovery_claim_meta_adverse(bit: str) -> bool:
    """Warn mood on a claim meta-lean bit (both-clash or clash· prefix)."""
    low = str(bit or "").strip().casefold()
    if not low:
        return False
    return low.startswith("clash ·") or "both clash" in low


def yahoo_discovery_claim_hung_meta_vs_dk_lf(
    hung_lf_vs_hung_dk: str,
    drop_kept_vs_live_free: str,
) -> tuple[str, bool]:
    """Mood agreement of hung lf/dk meta vs drop-kept/live-free (display only).

    Absolute ``hung lf vs hung dk align|clash`` beside ``drop-kept vs
    live-free align|clash`` hid whether the hung peer-meta and the absolute
    claim lean-meta *agree* — FinRobot edge/conf + portfolio AI
    speak-both-sides + xang1234 multi-meter + Window A Kd↔ vs Ks↔Sd /
    improve-tick fresher polarity vs scan-meter after hung lf vs hung dk +
    drop-kept vs live-free hid outer bridge agreement. Both confirm →
    ``hung↔ vs dk/lf align · both align`` (confirm). Both warn →
    ``… · both clash`` (warn — dual-clash ≠ quiet confirm). Mixed →
    ``clash · hung↔ vs dk/lf · hung clash|align · dk/lf …`` (warn). Sole
    side silent. Desk keeps this under ``claim_lean``. Not a gate.
    """
    hung = str(hung_lf_vs_hung_dk or "").strip()
    dk_lf = str(drop_kept_vs_live_free or "").strip()
    if not hung or not dk_lf:
        return "", False
    hung_adverse = _yahoo_discovery_claim_meta_adverse(hung)
    dk_lf_adverse = _yahoo_discovery_claim_meta_adverse(dk_lf)
    if hung_adverse == dk_lf_adverse:
        if hung_adverse:
            return "hung↔ vs dk/lf align · both clash", True
        return "hung↔ vs dk/lf align · both align", False
    if hung_adverse:
        return "clash · hung↔ vs dk/lf · hung clash · dk/lf align", True
    return "clash · hung↔ vs dk/lf · hung align · dk/lf clash", True


def yahoo_discovery_claim_lean_meta(
    lean: str, *, warn: bool = False, hung: bool = False
) -> str:
    """Summary chip for Universe claim lean fold (display only).

    Bare quiet/warn hid whether drop vs kept / live vs free / drop-kept vs
    live-free severity spoke — MonsterDeveloper fold inventory + Screener/
    opportunity lean meta + improve-tick finished confirm after sides alone.
    Inventories spoken stages (``hung↔ vs dk/lf`` first ·
    ``hung lf vs hung dk`` · ``hung vs drop-kept`` · ``hung vs live-free`` ·
    ``drop-kept vs live-free`` · ``drop vs kept`` · ``live vs free`` ·
    ``hung band``). Warn → ``warn · …``; calm spoken lean → ``confirm · …``
    (speak-both-sides peer of warn); empty → ``quiet`` (empty + hung →
    ``confirm · hung`` / ``warn · hung`` so a stuck live claim does not
    read calm when the fold later invents body). Spoken meter stages also
    share improve-tick finished thin/not-thin honesty
    (``confirm · not thin · …`` / ``warn · not thin · …``) so bare
    confirm|warn after sides alone does not hide that a meter already
    spoke (xang1234 b09fb49 / 1cd7968 + portfolio AI speak-both-sides).
    When ``hung`` (still-held live claims), meta keeps improve-tick
    ``warn · hung`` / ``confirm · hung`` ownership so bare confirm|warn ·
    not thin does not hide a stuck screen clock (FinRobot + portfolio AI
    speak-both-sides + xang1234 after claim-live stuck). Explain-only
    ``hung band`` alone under hung speaks
    ``confirm · hung · no result · sole · hung band`` (improve-tick hung
    sole thin-reason parity) so an open share-band fold is not mistaken
    for a meter verdict. Meter stages keep ``not thin``. Not a gate.
    """
    text = str(lean or "").strip()
    if not text:
        if hung:
            return "warn · hung" if warn else "confirm · hung"
        return "quiet"
    lower = text.casefold()
    stages: list[str] = []
    if "hung↔ vs dk/lf" in lower:
        stages.append("hung↔ vs dk/lf")
    if "hung lf vs hung dk" in lower:
        stages.append("hung lf vs hung dk")
    if "hung vs drop-kept" in lower:
        stages.append("hung vs drop-kept")
    if "hung vs live-free" in lower:
        stages.append("hung vs live-free")
    if "drop-kept vs live-free" in lower:
        stages.append("drop-kept vs live-free")
    if "drop vs kept" in lower:
        stages.append("drop vs kept")
    if "lean vs Δ" in lower or "lean vs δ" in lower:
        stages.append("lean/Δ")
    if "live vs free" in lower:
        stages.append("live vs free")
    hung_band = "hung band" in lower
    if hung_band:
        stages.append("hung band")
    if warn and hung:
        sev = "warn · hung"
    elif warn:
        sev = "warn"
    elif hung:
        sev = "confirm · hung"
    else:
        sev = "confirm"
    if not stages:
        return sev
    meter = [s for s in stages if s != "hung band"]
    if meter:
        # Meter stages → not thin (improve-tick finished thin/not-thin parity).
        return f"{sev} · not thin · " + " · ".join(stages)
    # Explain-only hung band (improve-tick hung · no result · sole).
    if hung:
        return f"{sev} · no result · sole · hung band"
    return f"{sev} · hung band"


def yahoo_discovery_claim_lean_open(
    *, lean: str, warn: bool = False, hung: bool = False
) -> bool:
    """Whether Universe claim lean ``<details>`` starts open (display only).

    Warn folds already open. Hung live claims with lean body also open so
    stuck-screen meters are not hidden behind a closed accordion (improve-
    tick hung lean open / xang1234 #745). Empty lean stays closed. Not a
    gate.
    """
    if not str(lean or "").strip():
        return False
    return bool(warn) or bool(hung)


def yahoo_discovery_claim_live_vs_free(
    live: object,
    *,
    screen_count: object | None = None,
) -> tuple[str, int | None, float | None, str]:
    """Remaining free screens when claim-live share already spoke (display only).

    Absolute live% alone hid whether peers were free after a hung worker
    (claim-drop vs kept / Screener junk vs ok + portfolio AI speak-both-sides
    + xang1234 stuck-asset). Returns ``(bit, free_n, free_pct, severity)``.
    Zero / junk live → silent. Free = denom − min(live, denom);
    ``strong`` ≥75% · ``thin`` <50% · mid shows the percent only.
    All-live → ``vs 0 free · thin · 0%``.
    """
    return _yahoo_discovery_claim_vs_remainder(
        live, noun="free", screen_count=screen_count
    )


def yahoo_discovery_claim_live_vs_free_lean(
    live_severity: str,
    free_severity: str,
) -> tuple[str, bool]:
    """Lean agreement of claim-live vs free share bands (display only).

    Absolute ``hot|quiet · P%`` beside ``vs N free · strong|thin`` hid
    whether the two *severity* bands agree (claim-drop vs kept lean /
    Screener junk vs ok lean / opportunity damaged vs ok lean + portfolio
    AI speak-both-sides + xang1234 severity + MonsterDeveloper fold). Align
    when ``hot|thin`` or ``quiet|strong``; clash when exactly one lean spoke
    or the pair disagrees. Adverse clash (live hot / free thin mismatch, or
    sole hot/thin) warns. Mid both silent. Desk keeps this in ``claim_lean``
    so the Universe clip stays short. Not a gate.
    """
    live = str(live_severity or "").strip().casefold()
    free = str(free_severity or "").strip().casefold()
    live_lean = live in {"hot", "quiet"}
    free_lean = free in {"strong", "thin"}
    if live_lean and free_lean:
        matched = (live == "hot" and free == "thin") or (
            live == "quiet" and free == "strong"
        )
        if matched:
            return f"live vs free align · {live}|{free}", False
        return f"live vs free clash · live {live} · free {free}", True
    if live_lean != free_lean:
        live_label = live if live_lean else (live or "ok")
        free_label = free if free_lean else (free or "ok")
        warn = live == "hot" or free == "thin"
        return (
            f"live vs free clash · live {live_label} · free {free_label}",
            warn,
        )
    return "", False


def yahoo_discovery_claim_live_vs_free_delta(
    live_share_pct: object,
    free_share_pct: object,
    *,
    lean_bit: object = "",
    wide_pp: float = YAHOO_CLAIM_LIVE_VS_FREE_DELTA_WIDE_PP,
    thin_pp: float = YAHOO_CLAIM_LIVE_VS_FREE_DELTA_THIN_PP,
) -> tuple[float | None, str, str, bool]:
    """Share Δ after claim-live vs free severity lean (display only).

    Lean alone hid how far ``live% − free%`` sits (claim-drop vs kept share Δ
    / Mode A missing↔ready / Screener unique↔dup / Yahoo keep↔book +
    portfolio AI count≠spread + xang1234). Requires lean already spoke.
    Wide ≥``wide_pp`` · thin <``thin_pp`` · mid → ``clash · lean · Δ mid``
    (warn). Adverse ``clash`` / ``align · hot|thin`` + Δ wide warns;
    ``quiet|strong`` stays calm even on wide. Refuse bool lean — ``str(True)``
    cannot unlock Δ after lean never spoke; refuse bool pct — ``True→1pp``
    cannot invent Δ.

    Returns ``(delta_pp, delta_severity, lean_vs_delta, lean_vs_delta_warn)``.
    Not a new entry gate.
    """
    # Refuse bool lean — str(True)→"True" must not unlock Δ without a real lean.
    if isinstance(lean_bit, bool):
        return None, "", "", False
    if not str(lean_bit or "").strip():
        return None, "", "", False
    # Refuse bool pct — True→1 / False→0 must not invent a mid/thin Δ.
    if isinstance(live_share_pct, bool) or isinstance(free_share_pct, bool):
        return None, "", "", False
    live = _yahoo_keep_share(live_share_pct)
    free = _yahoo_keep_share(free_share_pct)
    if (
        live is None
        or free is None
        or live < 0
        or free < 0
        or live > 100
        or free > 100
    ):
        return None, "", "", False
    raw = _yahoo_keep_tenth_pp(live - free)
    abs_delta = abs(raw)
    try:
        wide_floor = float(wide_pp)
    except (TypeError, ValueError):
        wide_floor = float(YAHOO_CLAIM_LIVE_VS_FREE_DELTA_WIDE_PP)
    try:
        thin_ceil = float(thin_pp)
    except (TypeError, ValueError):
        thin_ceil = float(YAHOO_CLAIM_LIVE_VS_FREE_DELTA_THIN_PP)
    if thin_ceil < 0:
        thin_ceil = float(YAHOO_CLAIM_LIVE_VS_FREE_DELTA_THIN_PP)
    if wide_floor <= thin_ceil:
        wide_floor = float(YAHOO_CLAIM_LIVE_VS_FREE_DELTA_WIDE_PP)
        thin_ceil = float(YAHOO_CLAIM_LIVE_VS_FREE_DELTA_THIN_PP)
    delta_sev = ""
    if abs_delta >= wide_floor:
        delta_sev = "wide"
    elif abs_delta < thin_ceil:
        delta_sev = "thin"
    lean = str(lean_bit).strip()
    if delta_sev:
        lean_vs_delta = f"align · {delta_sev}"
        lean_vs_delta_warn = delta_sev == "wide" and (
            lean.startswith("live vs free clash")
            or lean.startswith("live vs free align · hot|thin")
        )
        return raw, delta_sev, lean_vs_delta, lean_vs_delta_warn
    return raw, "", "clash · lean · Δ mid", True


def yahoo_discovery_claim_live_vs_free_delta_lead(
    delta_pp: object,
    delta_severity: str,
    *,
    lean_vs_delta: str = "",
) -> str:
    """Name which sleeve owns a spoken claim-live vs free Δ (display only).

    When lean vs Δ already spoke with a Δ (wide|thin) and ±pp ≠ 0,
    positive ``live% − free%`` → ``live``; negative → ``free``. Mid-Δ
    clash / 0pp stay silent. Signed pp alone hid which hung-screen
    sleeve owns the spread (claim-drop vs kept Δ lead / Mode A
    missing↔ready Δ lead / Yahoo keep↔book Δ lead + portfolio AI
    speak-both-sides + xang1234 after claim-live vs free share Δ).
    Returns ``live|free`` / ``\"\"``. Refuse bool — ``True→1pp`` cannot
    invent Δ lead. Not a new entry gate.
    """
    if not str(lean_vs_delta or "").startswith("align ·"):
        return ""
    if str(delta_severity or "").strip().casefold() not in {"wide", "thin"}:
        return ""
    # tradermonty #700/#655: refuse bool — True→1pp must not invent Δ lead.
    if isinstance(delta_pp, bool) or not _finite_signed(delta_pp):
        return ""
    pp = float(delta_pp)  # type: ignore[arg-type]
    if pp == 0:
        return ""
    return "live" if pp > 0 else "free"


def yahoo_discovery_claim_live_vs_free_delta_lead_size(
    live_share_pct: object,
    *,
    delta_lead: str = "",
) -> tuple[float | None, float | None, float | None]:
    """How many times louder owns quieter after live|free Δ lead.

    When ``delta_lead`` already spoke (``live|free``) and live % is known,
    ``Δ lead size · N×`` is louder%÷quieter% (``free = 100 − live``);
    zero quieter (all live / all free) stays silent. Lead name ≠ magnitude
    (claim-drop vs kept Δ lead size / Mode A missing↔ready / Yahoo
    keep↔book Δ lead size + portfolio AI count≠share + xang1234 after
    claim-live vs free Δ lead). Returns ``(size, louder_pct, quieter_pct)``
    or ``(None, None, None)``. Refuse bool — ``True→1%`` cannot invent
    ``Δ lead size · 1×``. Sides keep tenths so ``2/3`` cannot print
    whole ``67%``. Not a new entry gate.
    """
    lead = str(delta_lead or "").strip().casefold()
    if lead not in {"live", "free"}:
        return None, None, None
    live = _yahoo_keep_share(live_share_pct)
    if live is None or live < 0 or live > 100:
        return None, None, None
    free = 100.0 - live
    louder = max(live, free)
    quieter = min(live, free)
    if quieter <= 0:
        return None, None, None
    return round(louder / quieter, 2), louder, quieter


def yahoo_discovery_error_class(meta: Any) -> str:
    """Read allowlisted last-error class; unknown / missing → ``\"\"``."""
    if not isinstance(meta, dict):
        return ""
    raw = str(meta.get("last_yahoo_discovery_error") or "").strip().lower()
    if raw in YAHOO_FAIL_ERROR_CLASSES:
        return raw
    return ""


def yahoo_fail_plan_held(meta: Any) -> bool:
    """True when last movers fail is a plan entitlement wall (FinRobot #119).

    Plan stays out of the auto-retry circuit: backoff expiry must not
    re-dispatch Yahoo spend against a billing wall. Clear only on a later
    success (or a non-plan fail that replaces the class).
    """
    if not isinstance(meta, dict):
        return False
    status = str(meta.get("last_yahoo_discovery_status") or "").strip().lower()
    if status != "failed":
        return False
    return yahoo_discovery_error_class(meta) == "plan"


def yahoo_discovery_error_sides(meta: Any) -> tuple[int, int]:
    """Read persisted timeout/inflight fail counts; junk / bool → ``(0, 0)``."""
    if not isinstance(meta, dict):
        return 0, 0
    timed = _meta_count_or_zero(meta.get("last_yahoo_timeout_fails"))
    held = _meta_count_or_zero(meta.get("last_yahoo_inflight_fails"))
    return timed, held


def yahoo_fail_error_also_bit(
    klass: str,
    *,
    timeout_fails: int = 0,
    inflight_fails: int = 0,
) -> str:
    """Speak the spend side the winning class hid (xang1234 #639 + portfolio AI).

    ``classify_yahoo_discovery_error`` picks one of ``timeout`` / ``inflight``
    when both screen sides failed. Bare ``inflight`` hid a fresh hang;
    bare ``timeout`` hid a refused second spend. Returns ``+timeout`` /
    ``+held`` / ``\"\"`` (both sides must be >0; other classes stay silent).
    """
    k = str(klass or "").strip().lower()
    # tradermonty #700/#655: refuse bool — True→1 invents a hidden mix side.
    timed = _meta_count_or_zero(timeout_fails)
    held = _meta_count_or_zero(inflight_fails)
    if timed <= 0 or held <= 0:
        return ""
    if k == "inflight":
        return "+timeout"
    if k == "timeout":
        return "+held"
    return ""


def yahoo_fail_error_also_counts(
    klass: str,
    *,
    timeout_fails: int = 0,
    inflight_fails: int = 0,
) -> str:
    """Absolute timeout and inflight counts when the mix bit already spoke.

    Hidden share and Δ hid whether a 50/50 is one hung screen plus one held
    worker or a wide outage (xang1234 #639 + portfolio AI count ≠ share).
    Sole-side and other classes stay silent.
    """
    also = yahoo_fail_error_also_bit(
        klass, timeout_fails=timeout_fails, inflight_fails=inflight_fails
    )
    if not also:
        return ""
    # tradermonty #700/#655: refuse bool — True→1 invents mix absolute sides.
    timed = _meta_count_or_zero(timeout_fails)
    held = _meta_count_or_zero(inflight_fails)
    return f"{timed} timeout · {held} held"


def yahoo_fail_error_also_share(
    klass: str,
    *,
    timeout_fails: int = 0,
    inflight_fails: int = 0,
) -> tuple[str, float | None, str]:
    """Hidden side's share of timeout+inflight (xang1234 #639 + portfolio AI).

    ``+timeout`` / ``+held`` alone hid whether the other spend is half the
    mix or a sliver. Share is the side the winning class did not name.
    ``hot`` ≥50% · ``quiet`` ≤25% · mid shows the percent only. Sole-side
    and other classes stay silent. Share keeps one decimal so ``2/3``
    cannot print whole ``67%``. Returns ``(bit, pct, severity)``.
    """
    also = yahoo_fail_error_also_bit(
        klass, timeout_fails=timeout_fails, inflight_fails=inflight_fails
    )
    if not also:
        return "", None, ""
    # tradermonty #700/#655: refuse bool — True→1 invents mix ownership %.
    timed = _meta_count_or_zero(timeout_fails)
    held = _meta_count_or_zero(inflight_fails)
    total = timed + held
    if total <= 0:
        return "", None, ""
    hidden = timed if also == "+timeout" else held
    pct = _yahoo_keep_share_pct(hidden, total)
    shown = _yahoo_keep_share_print(pct)
    if pct >= YAHOO_FAIL_ALSO_SHARE_HOT:
        return f"hot · {shown}", pct, "hot"
    if pct <= YAHOO_FAIL_ALSO_SHARE_QUIET:
        return f"quiet · {shown}", pct, "quiet"
    return shown, pct, "ok"


def yahoo_fail_error_also_vs_winner(
    klass: str,
    *,
    timeout_fails: int = 0,
    inflight_fails: int = 0,
) -> tuple[str, float | None, str]:
    """Named class's share of timeout+inflight when hidden share already spoke.

    Hidden % alone hid the winning spend's ownership (friends invert
    100−hidden). ``strong`` ≥75 · mid shows the percent only. The winning
    count is at least the hidden count, so this share is ≥50 and there is
    no thin band. Share keeps one decimal so ``2/3`` cannot print whole
    ``67%``. Returns ``(bit, pct, severity)``.
    """
    _bit, hidden_pct, _sev = yahoo_fail_error_also_share(
        klass, timeout_fails=timeout_fails, inflight_fails=inflight_fails
    )
    if hidden_pct is None:
        return "", None, ""
    k = str(klass or "").strip().lower()
    if k not in ("timeout", "inflight"):
        return "", None, ""
    # tradermonty #700/#655: refuse bool — True→1 invents winner ownership %.
    timed = _meta_count_or_zero(timeout_fails)
    held = _meta_count_or_zero(inflight_fails)
    total = timed + held
    if total <= 0:
        return "", None, ""
    winner_n = held if k == "inflight" else timed
    pct = _yahoo_keep_share_pct(winner_n, total)
    shown = _yahoo_keep_share_print(pct)
    if pct >= YAHOO_FAIL_ALSO_WINNER_STRONG:
        return f"vs {k} · strong · {shown}", pct, "strong"
    return f"vs {k} · {shown}", pct, "ok"


def yahoo_fail_error_also_vs_lean(
    hidden_severity: str,
    winner_severity: str,
) -> tuple[str, bool]:
    """Hidden share vs named-class share when both sides already spoke.

    Side-by-side percents hid a quiet sliver that agrees with a strong
    winner, and a hot half-mix whose class label does not own the spend.
    Mid/mid stays silent. ``align · quiet|strong`` does not warn.
    ``clash · hidden hot · winner ok`` (50/50) warns. Returns ``(bit, warn)``.
    """
    hidden = str(hidden_severity or "").strip().lower()
    winner = str(winner_severity or "").strip().lower()
    if hidden not in {"hot", "quiet", "ok"} or winner not in {"strong", "ok"}:
        return "", False
    if hidden not in {"hot", "quiet"} and winner != "strong":
        return "", False
    if hidden == "quiet" and winner == "strong":
        return "align · quiet|strong", False
    warn = hidden == "hot"
    return f"clash · hidden {hidden} · winner {winner}", warn


def yahoo_fail_error_also_vs_delta(
    hidden_pct: object,
    winner_pct: object,
) -> tuple[str, float | None, str]:
    """Hidden% − winner% once mix lean already spoke (xang1234 + portfolio AI).

    ``align · quiet|strong`` / ``clash · hidden hot`` hid whether the spend
    shares sit on top of each other or a wide gap. ``wide`` ≥20pp · ``thin``
    <10pp. Mid stays silent on the Δ bit — pair with
    ``yahoo_fail_error_also_vs_lean_vs_delta`` for lean-spoke + mid clash.
    Δ keeps one decimal so ``33.3 − 66.7`` cannot print whole ``-33pp``.
    Returns ``(bit, pp, severity)``.
    """
    hidden = _yahoo_keep_share(hidden_pct)
    winner = _yahoo_keep_share(winner_pct)
    if (
        hidden is None
        or winner is None
        or hidden < 0
        or winner < 0
        or hidden > 100
        or winner > 100
    ):
        return "", None, ""
    delta = _yahoo_keep_tenth_pp(hidden - winner)
    abs_delta = abs(delta)
    if abs_delta >= YAHOO_FAIL_ALSO_DELTA_WIDE_PP:
        severity = "wide"
    elif abs_delta < YAHOO_FAIL_ALSO_DELTA_THIN_PP:
        severity = "thin"
    else:
        return "", None, ""
    return (
        f"Δ {severity} · {_yahoo_keep_signed_pp_print(delta)}pp",
        delta,
        severity,
    )


def yahoo_fail_error_also_vs_lean_vs_delta(
    lean_bit: object,
    delta_severity: object,
) -> tuple[str, bool]:
    """Mix lean vs ownership-Δ when lean already spoke (display only).

    Lean labels ≠ Δ mid silent / wide|thin confirm (Mode A missing↔ready /
    Screener unique↔dup / mark-coverage out-mix / soft-allow short vs gap +
    portfolio AI speak-both-sides + xang1234 after mix Δ alone). When lean
    spoke: Δ wide|thin → ``align · wide|thin``; Δ mid →
    ``clash · lean · Δ mid`` (warn). Adverse ``clash · hidden hot`` + Δ wide
    warns; favorable ``align · quiet|strong`` stays calm even on wide.
    Refuse bool lean — ``str(True)`` cannot unlock lean-vs-Δ after lean
    never spoke. Returns ``(bit, warn)``. Not a gate.
    """
    if isinstance(lean_bit, bool) or isinstance(delta_severity, bool):
        return "", False
    lean = str(lean_bit or "").strip()
    if not lean:
        return "", False
    sev = str(delta_severity or "").strip().casefold()
    if sev in {"wide", "thin"}:
        warn = sev == "wide" and lean.startswith("clash")
        return f"align · {sev}", warn
    return "clash · lean · Δ mid", True


def yahoo_fail_error_also_vs_delta_lead(
    klass: str,
    delta_pp: object,
    severity: str,
) -> str:
    """Name which spend side owns a spoken mix Δ (xang1234 + portfolio AI).

    ``Δ wide · -50pp`` is hidden%−winner%. The sign alone hid whether
    ``timeout`` or ``held`` is louder. Zero pp and a silent mid band stay
    quiet (lean-vs-Δ mid clash covers the mid case). Returns
    ``Δ lead · timeout|held`` / ``\"\"``.
    """
    if str(severity or "").strip().lower() not in {"wide", "thin"}:
        return ""
    # tradermonty #700/#655: refuse bool — True→1pp must not invent Δ lead.
    if not _finite_signed(delta_pp):
        return ""
    delta = float(delta_pp)  # type: ignore[arg-type]
    if delta == 0:
        return ""
    k = str(klass or "").strip().lower()
    if k == "inflight":
        winner, hidden = "held", "timeout"
    elif k == "timeout":
        winner, hidden = "timeout", "held"
    else:
        return ""
    lead = winner if delta < 0 else hidden
    return f"Δ lead · {lead}"


def yahoo_fail_error_also_vs_delta_lead_size(
    lead: str,
    hidden_pct: object,
    winner_pct: object,
    *,
    timeout_fails: int | None = None,
    inflight_fails: int | None = None,
) -> tuple[str, float | None]:
    """How many times the louder mix side owns the quieter one.

    ``Δ lead · held`` names the side. It hid a 3× ownership gap versus a
    near tie. Whole percents also hid a 7-to-1 screen mix as ``7.33×``
    (1 and 7 → 12% and 88%). When both screen counts are known, the ratio
    uses those counts. Otherwise it uses the percents. Speaks only after
    lead already spoke and the quieter side is above zero. Returns
    ``(Δ lead size · N×, ratio)`` / ``(\"\", None)``.
    """
    if not str(lead or "").strip():
        return "", None
    louder: float | None = None
    quieter: float | None = None
    if timeout_fails is not None and inflight_fails is not None:
        # tradermonty #700/#655: refuse bool — True→1 invents Δ lead size.
        timed = _meta_count_or_zero(timeout_fails)
        held = _meta_count_or_zero(inflight_fails)
        if timed > 0 and held > 0:
            louder = float(max(timed, held))
            quieter = float(min(timed, held))
    if louder is None:
        # tradermonty #700/#655: refuse bool — True→1pp invents Δ lead size · 1×.
        hidden = _yahoo_keep_share(hidden_pct)
        winner = _yahoo_keep_share(winner_pct)
        if hidden is None or winner is None:
            return "", None
        louder = max(hidden, winner)
        quieter = min(hidden, winner)
    if quieter is None or quieter <= 0:
        return "", None
    size = round(louder / quieter, 2)
    return f"Δ lead size · {size:g}×", size


def yahoo_fail_error_also_vs_delta_lead_size_sides(
    size: float | None,
    klass: str,
    hidden_pct: object,
    winner_pct: object,
    *,
    timeout_fails: int | None = None,
    inflight_fails: int | None = None,
) -> tuple[str, float | None, float | None]:
    """Both named spend sides once mix Δ lead size already spoke.

    ``Δ lead size · 3×`` hid that held is 3 screens and timeout is 1.
    Whole percents also hid a 7-to-1 mix as ``88%`` / ``12%`` beside
    ``7×``. When both screen counts are known and unequal, the sides use
    those counts. Otherwise they use the percents. Speaks only after a
    positive size and a known class. Louder name first. Percent sides keep
    one decimal so ``2/3`` cannot print whole ``67%``. Returns
    ``(Δ lead size sides · held 7 · timeout 1, louder, quieter)``
    / ``(\"\", None, None)``.
    """
    # tradermonty #700/#655: refuse bool — True→1.0 invents a 1× sides speak.
    ratio = coerce_score(size)
    if ratio is None:
        return "", None, None
    k = str(klass or "").strip().lower()
    if k == "inflight":
        pass
    elif k == "timeout":
        pass
    else:
        return "", None, None
    if ratio <= 0:
        return "", None, None
    if timeout_fails is not None and inflight_fails is not None:
        # tradermonty #700/#655: refuse bool — True→1 invents Δ lead sides.
        timed = _meta_count_or_zero(timeout_fails)
        held = _meta_count_or_zero(inflight_fails)
        if timed > 0 and held > 0 and timed != held:
            if held > timed:
                loud_name, quiet_name = "held", "timeout"
                louder, quieter = held, timed
            else:
                loud_name, quiet_name = "timeout", "held"
                louder, quieter = timed, held
            bit = (
                f"Δ lead size sides · {loud_name} {louder}"
                f" · {quiet_name} {quieter}"
            )
            return bit, float(louder), float(quieter)
    hidden = _yahoo_keep_share(hidden_pct)
    winner = _yahoo_keep_share(winner_pct)
    if hidden is None or winner is None:
        return "", None, None
    if k == "inflight":
        winner_name, hidden_name = "held", "timeout"
    else:
        winner_name, hidden_name = "timeout", "held"
    louder = max(hidden, winner)
    quieter = min(hidden, winner)
    if quieter <= 0:
        return "", None, None
    if hidden >= winner:
        loud_name, quiet_name = hidden_name, winner_name
    else:
        loud_name, quiet_name = winner_name, hidden_name
    bit = (
        f"Δ lead size sides · {loud_name} {_yahoo_keep_share_print(louder)}"
        f" · {quiet_name} {_yahoo_keep_share_print(quieter)}"
    )
    return bit, louder, quieter


def yahoo_fail_error_also_vs_delta_lead_size_sides_delta(
    sides: str,
    louder: int | None,
    quieter: int | None,
) -> tuple[str, int | None, str]:
    """Additive screen gap once mix Δ lead size sides named counts.

    ``Δ wide · -20pp`` is hidden%−winner% on rounded shares. A 3-vs-2 mix
    is one extra hung screen and still reads wide. ``held 3 · timeout 2``
    plus ``1.5×`` does not say that. Speak only after count sides (no
    ``%`` — percent sides already have the pp Δ). One extra screen is
    ``thin``; two or more is ``wide``. Returns
    ``(Δ lead size sides Δ wide|thin · N screens, gap, severity)``
    / ``(\"\", None, \"\")``.
    """
    text = str(sides or "")
    if not text.strip() or "%" in text:
        return "", None, ""
    # tradermonty #700/#655: refuse bool — True→1 / False→0 invents thin · 1 screen.
    loud_n = coerce_nonneg_int(louder)
    quiet_n = coerce_nonneg_int(quieter)
    if loud_n is None or quiet_n is None:
        return "", None, ""
    gap = loud_n - quiet_n
    if gap <= 0:
        return "", None, ""
    severity = "thin" if gap == 1 else "wide"
    unit = "screen" if gap == 1 else "screens"
    return (
        f"Δ lead size sides Δ {severity} · {gap} {unit}",
        gap,
        severity,
    )


def yahoo_fail_error_also_vs_delta_lead_size_sides_share(
    sides_delta: str,
    sides: str,
    louder: int | None,
    quieter: int | None,
) -> tuple[str, float | None, float | None]:
    """Ownership of the count pair once mix Δ lead size sides Δ spoke.

    ``wide · 6 screens`` on 7 vs 1 is 87.5/12.5. The same gap on 20 vs 14
    is 58.8/41.2. Absolute screens ≠ who owns the pair. Percent sides stay
    silent (they already name %). Share keeps one decimal so ``2/3``
    cannot print whole ``67%``. Returns
    ``(Δ lead size sides share · held 87.5% · timeout 12.5%, louder%, quieter%)``
    / ``(\"\", None, None)``.
    """
    if not str(sides_delta or "").strip():
        return "", None, None
    text = str(sides or "")
    if not text.strip() or "%" in text:
        return "", None, None
    # tradermonty #700/#655: refuse bool — True→1 invents sides share · 50%/50%.
    loud_n = coerce_nonneg_int(louder)
    quiet_n = coerce_nonneg_int(quieter)
    if loud_n is None or quiet_n is None:
        return "", None, None
    total = loud_n + quiet_n
    if loud_n <= 0 or quiet_n <= 0 or total <= 0:
        return "", None, None
    parts = [part.strip() for part in text.split(" · ")]
    if len(parts) < 3:
        return "", None, None
    loud_bits = parts[1].split()
    quiet_bits = parts[2].split()
    if len(loud_bits) < 2 or len(quiet_bits) < 2:
        return "", None, None
    loud_name, quiet_name = loud_bits[0], quiet_bits[0]
    if not loud_name.isalpha() or not quiet_name.isalpha():
        return "", None, None
    loud_pct = _yahoo_keep_share_pct(loud_n, total)
    quiet_pct = _yahoo_keep_share_pct(quiet_n, total)
    bit = (
        f"Δ lead size sides share · {loud_name} {_yahoo_keep_share_print(loud_pct)}"
        f" · {quiet_name} {_yahoo_keep_share_print(quiet_pct)}"
    )
    return bit, loud_pct, quiet_pct


def yahoo_fail_error_also_vs_delta_lead_size_sides_share_delta(
    share: str,
    louder_pct: object,
    quieter_pct: object,
) -> tuple[str, float | None, str]:
    """Ownership spread once mix Δ lead size sides share already spoke.

    ``held 87.5% · timeout 12.5%`` and ``timeout 58.8% · held 41.2%`` both
    name sides after the same screen-gap label can fire. Absolute % ≠ how
    far the pair sits. ``wide`` ≥20pp · ``thin`` <10pp · mid silent (no nest).
    Louder−quieter is always ≥0 when share spoke. Δ keeps one decimal.
    Returns ``(Δ lead size sides share Δ wide|thin · +Npp, pp, severity)``
    / ``(\"\", None, \"\")``.
    """
    if not str(share or "").strip():
        return "", None, ""
    # tradermonty #700/#655: refuse bool — True→1pp / False→0pp invents thin · +1pp.
    loud_pct = _yahoo_keep_share(louder_pct)
    quiet_pct = _yahoo_keep_share(quieter_pct)
    if (
        loud_pct is None
        or quiet_pct is None
        or loud_pct < 0
        or quiet_pct < 0
        or loud_pct > 100
        or quiet_pct > 100
    ):
        return "", None, ""
    delta = _yahoo_keep_tenth_pp(loud_pct - quiet_pct)
    if delta < 0:
        return "", None, ""
    abs_delta = abs(delta)
    if abs_delta >= YAHOO_FAIL_ALSO_DELTA_WIDE_PP:
        severity = "wide"
    elif abs_delta < YAHOO_FAIL_ALSO_DELTA_THIN_PP:
        severity = "thin"
    else:
        return "", None, ""
    return (
        f"Δ lead size sides share Δ {severity} · {_yahoo_keep_signed_pp_print(delta)}pp",
        delta,
        severity,
    )


def yahoo_fail_error_also_vs_delta_lead_size_sides_share_vs_gap(
    share_delta: str,
    share_severity: str,
    gap_severity: str,
) -> tuple[str, str, bool]:
    """Ownership-spread severity vs screen-gap severity (speak-both-sides).

    ``wide · 6 screens`` beside ``share Δ wide · +76pp`` can still hide a
    thin 1-screen gap beside a wide ownership spread (2 vs 1 is +34pp).
    Absolute screens ≠ pp ownership. Speak only when both severities are
    ``wide|thin`` (share Δ mid stays silent upstream). Same lean →
    ``align · wide|thin`` (not silent confirm). ``align · wide`` warns
    (both sides confirm a lopsided outage; ``align · thin`` stays calm).
    Crossed → ``clash · screens thin|wide · % wide|thin`` and warns.
    Returns ``(verb, bit, warn)`` / ``(\"\", \"\", False)``.
    """
    if not str(share_delta or "").strip():
        return "", "", False
    share = str(share_severity or "").strip().lower()
    gap = str(gap_severity or "").strip().lower()
    if share not in ("wide", "thin") or gap not in ("wide", "thin"):
        return "", "", False
    if share == gap:
        return (
            "align",
            f"Δ lead size sides share vs gap align · {share}",
            share == "wide",
        )
    return (
        "clash",
        f"Δ lead size sides share vs gap clash · screens {gap} · % {share}",
        True,
    )


# Quiet mix chip names spoken stages (Close honesty inventory). Cap matches
# the calm fold-name clip so a long Δ ladder does not bury the hidden side.
_MIX_QUIET_NAME_CAP = 4
_MIX_STAGE_RES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"^\+timeout\b"), "+timeout"),
    (re.compile(r"^\+held\b"), "+held"),
    (re.compile(r"^\d+ timeout · \d+ held\b"), "counts"),
    (re.compile(r"^(?:hot|quiet) · \d+(?:\.\d+)?%"), "share"),
    (re.compile(r"^\d+(?:\.\d+)?%"), "share"),
    (re.compile(r"^vs (?:timeout|inflight) · (?:strong · )?\d+(?:\.\d+)?%"), "vs"),
    (re.compile(r"^lean vs Δ\b"), "lean/Δ"),
    (re.compile(r"^(?:align|clash) ·"), "lean"),
    (re.compile(r"^Δ lead size sides share vs gap\b"), "vs gap"),
    (re.compile(r"^Δ lead size sides share Δ\b"), "share Δ"),
    (re.compile(r"^Δ lead size sides share ·"), "own"),
    (re.compile(r"^Δ lead size sides Δ\b"), "screens"),
    (re.compile(r"^Δ lead size sides ·"), "sides"),
    (re.compile(r"^Δ lead size ·"), "size"),
    (re.compile(r"^Δ lead ·"), "lead"),
    (re.compile(r"^Δ "), "Δ"),
)


def _coerce_inventory_name_cap(
    value: object, default: int = _MIX_QUIET_NAME_CAP
) -> int:
    """Positive lean/inventory name ceiling, or ``default`` when bool/gap/≤0.

    tradermonty #700/#655 + xang1234/portfolio AI: ``True→1`` must not invent
    a one-name quiet/hot stage chip via ``names[:True]``; ``False→0`` must not
    wipe the inventory (console/Book/LAYA char-clip peer — fold-name strip
    ceilings were still open).
    """
    n = coerce_nonneg_int(value)
    if n is None or n <= 0:
        return int(default)
    return n


def _quiet_inventory_chip(
    text: str,
    stages: tuple[tuple[re.Pattern[str], str], ...],
    *,
    cap: object = _MIX_QUIET_NAME_CAP,
    quiet: bool = True,
    front_if: str = "",
) -> str:
    """Name stages that actually spoke.

    Quiet: ``quiet · N folds · … · +K``. Hot tail (``quiet=False``): clipped
    names only (``unique · Δ · lean · lead · +K``), or ``""`` when none —
    Hours inactive hot-venue append parity. ``front_if`` moves matching
    names ahead of the clip so an adverse tail (``both clash``) is not
    hidden behind ``+K``.
    """
    ceiling = _coerce_inventory_name_cap(cap)

    def stage_at(blob: str) -> tuple[str, int] | None:
        for rx, label in stages:
            match = rx.match(blob)
            if not match:
                continue
            # Capture groups append to the label (``gap`` + ticker + age).
            pieces = [label] if label else []
            for i in range(1, (match.lastindex or 0) + 1):
                piece = str(match.group(i) or "").strip()
                if piece:
                    pieces.append(piece)
            shown = " ".join(pieces).strip()
            if shown:
                return shown, match.end()
        return None

    rest = str(text or "").strip()
    if not rest:
        return "quiet" if quiet else ""
    names: list[str] = []
    for _ in range(24):
        hit = stage_at(rest)
        if hit is None:
            break
        label, end = hit
        names.append(label)
        tail = rest[end:]
        rest = ""
        while tail:
            if tail.startswith(" · "):
                nxt = tail[3:]
                if stage_at(nxt):
                    rest = nxt
                    break
                tail = nxt
                continue
            sep = tail.find(" · ")
            if sep < 0:
                break
            tail = tail[sep:]
    if not names:
        return "quiet" if quiet else ""
    if front_if:
        front = [name for name in names if front_if in name]
        back = [name for name in names if front_if not in name]
        names = front + back
    extra = len(names) - ceiling
    shown = names[:ceiling]
    if extra > 0:
        shown.append(f"+{extra}")
    joined = " · ".join(shown)
    if not quiet:
        return joined
    unit = "fold" if len(names) == 1 else "folds"
    return f"quiet · {len(names)} {unit} · {joined}"


def _mix_quiet_chip(mix_lean: str) -> str:
    """``quiet · N folds · +timeout · counts · … · +K`` for bits on the line."""
    return _quiet_inventory_chip(
        mix_lean, _MIX_STAGE_RES, cap=_MIX_QUIET_NAME_CAP
    )


def yahoo_fail_mix_lean_meta(
    *,
    share_vs_gap: str,
    share_vs_gap_verb: str,
    share_vs_gap_warn: bool,
    lean_warn: bool,
    mix_lean: str = "",
) -> str:
    """Summary chip for the mix fold — why it opened, not another body bit.

    A quiet fold names the stages that spoke
    (``quiet · N folds · +timeout · counts · share · vs``), clipped at 4,
    so ``timeout · held`` does not claim both spend sides when the line is
    only the hidden flag plus counts. Empty text stays ``quiet``.
    A warned share-vs-gap speaks ``align · wide`` or ``clash`` (the fold
    body still holds the full bit). A lean-only warn speaks ``clash``.
    Hot chips also append clipped spoken stages
    (``align · wide · +timeout · counts · share · vs``) so severity alone
    does not hide which ladder bits spoke (Screener weight / Hours inactive
    hot inventory). ``align · thin`` does not warn, so it uses the quiet
    inventory.
    """

    def _hot(severity: str) -> str:
        stage_tail = _quiet_inventory_chip(
            mix_lean, _MIX_STAGE_RES, cap=_MIX_QUIET_NAME_CAP, quiet=False
        )
        if stage_tail:
            return f"{severity} · {stage_tail}"
        return severity

    if share_vs_gap_warn and str(share_vs_gap or "").strip():
        verb = str(share_vs_gap_verb or "").strip().lower()
        if verb == "align":
            tail = str(share_vs_gap).rsplit("·", 1)[-1].strip().lower()
            if tail in ("wide", "thin"):
                return _hot(f"align · {tail}")
        if verb == "clash":
            return _hot("clash")
    if lean_warn:
        return _hot("clash")
    return _mix_quiet_chip(mix_lean)


# Quiet error/streak chip names spoken relationships (mix quiet inventory).
# Longer prefixes first so ``error seed/fail`` is not read as ``seed/fail``.
_CASCADE_QUIET_NAME_CAP = 4
_CASCADE_STAGE_RES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"^error sf/budget\b"), "sf/budget"),
    (re.compile(r"^error seed/fail\b"), "seed/fail"),
    (re.compile(r"^error/budget\b"), "budget"),
    (re.compile(r"^error/fail\b"), "fail"),
    (re.compile(r"^error/seed\b"), "seed"),
    (re.compile(r"^sf/budget\b"), "sf/budget"),
    (re.compile(r"^streak/budget\b"), "budget"),
    (re.compile(r"^streak/fail\b"), "fail"),
    (re.compile(r"^streak/seed\b"), "seed"),
    (re.compile(r"^seed/fail\b"), "seed/fail"),
)


def _cascade_quiet_chip(lean: str) -> str:
    """``quiet · N folds · seed · budget · …`` for bits on the lean line."""
    return _quiet_inventory_chip(
        lean, _CASCADE_STAGE_RES, cap=_CASCADE_QUIET_NAME_CAP
    )


def yahoo_fail_cascade_lean_meta(
    *,
    outer_bit: str = "",
    outer_warn: bool = False,
    inner_bit: str = "",
    inner_warn: bool = False,
    lean: str = "",
) -> str:
    """Summary chip for error/streak lean folds — why open, not another body bit.

    A quiet fold names the stages that spoke
    (``quiet · N folds · seed · budget``), clipped at 4, so ``cascade`` does
    not claim seed/fail/budget when the line is only a seed bit. Empty text
    stays ``quiet``. Prefer outer sf/budget warn over inner seed/fail.
    ``align · both clash`` / adverse ``align · both align`` keep that phrase;
    any ``clash · …`` bit shortens to ``clash``. Hot chips also append
    clipped spoken stages (``align · both clash · seed · budget · +K``) so
    severity alone does not hide which relationships spoke (mix / Screener
    weight hot inventory). Fold body still holds the full relationship text
    (mix-fold meta parity).
    """

    def _hot(severity: str) -> str:
        stage_tail = _quiet_inventory_chip(
            lean, _CASCADE_STAGE_RES, cap=_CASCADE_QUIET_NAME_CAP, quiet=False
        )
        if stage_tail:
            return f"{severity} · {stage_tail}"
        return severity

    bit = ""
    if outer_warn and str(outer_bit or "").strip():
        bit = str(outer_bit).strip()
    elif inner_warn and str(inner_bit or "").strip():
        bit = str(inner_bit).strip()
    else:
        return _cascade_quiet_chip(lean)
    low = bit.lower()
    if low.startswith("align · both "):
        tail = low[len("align · both ") :].strip()
        if tail in ("clash", "align"):
            return _hot(f"align · both {tail}")
    if low.startswith("clash"):
        return _hot("clash")
    return _hot("clash")


def yahoo_fail_error_vs_seed(error: str, seed_freshness: str) -> str:
    """Typed last-error vs reused-seed extremes (xang1234 #639 + portfolio AI).

    Allowlisted ``empty|thin|timeout|inflight|plan|rate|http|error`` alone
    hid a still-fresh reused list on the *first* fail (N× / streak/seed stay
    silent until ≥2).
    Same polarity as ``yahoo_fail_streak_vs_seed``: fresh seed clashes with a
    typed dead Yahoo; stale seed aligns. Mid ``aging`` / missing class /
    never|unknown stay silent. Returns ``clash · fresh`` / ``align · stale``
    / ``""``.
    """
    klass = str(error or "").strip().lower()
    if klass not in YAHOO_FAIL_ERROR_CLASSES:
        return ""
    band = str(seed_freshness or "").strip().lower()
    if band == "fresh":
        return "clash · fresh"
    if band == "stale":
        return "align · stale"
    return ""


def yahoo_fail_error_vs_fail(error: str, fail_freshness: str) -> str:
    """Typed last-error vs fail-stamp extremes (xang1234 #639 + portfolio AI).

    Allowlisted class alone hid a stale fail stamp on the *first* fail
    (N× / streak/fail stay silent until ≥2). Same polarity as
    ``yahoo_fail_streak_vs_fail``: fresh fail aligns with typed death; stale
    fail clashes (class printed without a live death clock). Mid ``aging`` /
    missing class / never|unknown stay silent. Returns ``align · fresh`` /
    ``clash · stale`` / ``""``.
    """
    klass = str(error or "").strip().lower()
    if klass not in YAHOO_FAIL_ERROR_CLASSES:
        return ""
    band = str(fail_freshness or "").strip().lower()
    if band == "fresh":
        return "align · fresh"
    if band == "stale":
        return "clash · stale"
    return ""


def yahoo_fail_streak_vs_seed(streak: object, seed_freshness: str) -> str:
    """Streak vs reused-seed extremes when N× already spoke (xang1234 #639).

    Chronic ``N×`` beside a still-fresh seed looks healthy; a stale seed with
    a hot streak agrees. Mid ``aging`` / streak <2 / never|unknown stay
    silent. Returns ``clash · fresh`` / ``align · stale`` / ``""``.
    """
    # tradermonty #700/#655: refuse bool — True→1 does not unlock N× speak
    # via int(True); still refuse so damaged meta cannot look like a count.
    n = coerce_nonneg_int(streak)
    if n is None or n < 2:
        return ""
    band = str(seed_freshness or "").strip().lower()
    if band == "fresh":
        return "clash · fresh"
    if band == "stale":
        return "align · stale"
    return ""


def yahoo_fail_streak_vs_fail(streak: object, fail_freshness: str) -> str:
    """Streak vs fail-stamp extremes when N× already spoke (xang1234 #639).

    Chronic ``N×`` with a fresh fail stamp agrees (live dead Yahoo). A stale
    fail stamp beside a hot streak clashes — counter kept climbing without a
    live death clock. Mid ``aging`` / streak <2 / never|unknown stay silent.
    Polarity is inverted vs ``yahoo_fail_streak_vs_seed`` (seed fresh = clash).
    Returns ``align · fresh`` / ``clash · stale`` / ``""``.
    """
    # tradermonty #700/#655: refuse bool — True→1 must not look like a streak.
    n = coerce_nonneg_int(streak)
    if n is None or n < 2:
        return ""
    band = str(fail_freshness or "").strip().lower()
    if band == "fresh":
        return "align · fresh"
    if band == "stale":
        return "clash · stale"
    return ""


def _yahoo_fail_budget_spend_bit(
    *,
    retry_due: bool,
    retry_remain_sec: object = None,
    plan_held: bool = False,
) -> str:
    """Fetch-budget hold vs about-to-spend (xang1234 #640/#642).

    Cooling (remain > 0) is unused capacity: ``clash · held · not spent``.
    FinRobot #119 plan walls stay held even after backoff expiry (not
    ``align · due``). Retry due aligns: ``align · due``. Missing remain
    while not due stays silent. Shared by streak (N×≥2) and first-fail
    typed error.
    """
    if plan_held:
        return "clash · held · not spent"
    if retry_due:
        return "align · due"
    # tradermonty #700/#655: refuse bool — True→1s invents held · not spent.
    remain = (
        coerce_nonneg_int(retry_remain_sec)
        if retry_remain_sec is not None
        else None
    )
    if remain is not None and remain > 0:
        # xang1234 #642: cooling = reservation not dispatched — speak not spent
        # so held backoff ≠ a live fetch that already burned budget.
        return "clash · held · not spent"
    return ""


def yahoo_fail_streak_vs_budget(
    streak: object,
    *,
    retry_due: bool,
    retry_remain_sec: object = None,
    plan_held: bool = False,
) -> str:
    """Streak vs fetch-budget spend when N× already spoke (xang1234 #640).

    Chronic ``N×`` alone hid whether discovery is still spending Yahoo fetch
    budget or holding unused capacity in fail backoff. Cooling (remain > 0)
    clashes with a hot streak (counter ≠ live spend). Retry due aligns
    (about to spend / spending again). Plan held never aligns due.
    Streak <2 / missing remain while not due stay silent. Returns
    ``clash · held · not spent`` / ``align · due`` / ``""``.
    """
    # tradermonty #700/#655: refuse bool — True→1 streak / remain invent.
    n = coerce_nonneg_int(streak)
    if n is None or n < 2:
        return ""
    return _yahoo_fail_budget_spend_bit(
        retry_due=retry_due,
        retry_remain_sec=retry_remain_sec,
        plan_held=plan_held,
    )


def yahoo_fail_error_vs_budget(
    error: str,
    *,
    retry_due: bool,
    retry_remain_sec: object = None,
    plan_held: bool = False,
) -> str:
    """Typed last-error vs fetch-budget on the first fail (xang1234 #640).

    Allowlisted class alone hid whether the first fail is holding unused
    Yahoo capacity or about to spend. Same grammar as
    ``yahoo_fail_streak_vs_budget``. Callers omit this when N× already owns
    streak/budget. Missing class / missing remain while not due stay silent.
    Returns ``clash · held · not spent`` / ``align · due`` / ``""``.
    """
    klass = str(error or "").strip().lower()
    if klass not in YAHOO_FAIL_ERROR_CLASSES:
        return ""
    return _yahoo_fail_budget_spend_bit(
        retry_due=retry_due,
        retry_remain_sec=retry_remain_sec,
        plan_held=plan_held or klass == "plan",
    )


def yahoo_fail_streak_seed_vs_fail(
    streak_vs_seed: str,
    streak_vs_fail: str,
) -> tuple[str, bool]:
    """Streak/seed vs streak/fail relationship agreement (display only).

    Returns ``(bit, warn)``. N×↔seed ≠ N×↔fail stamp. When both already
    spoke: same verb speaks ``align · both align|clash`` — ``both align``
    stays calm; ``both clash`` warns (dual-clash agreement ≠ quiet confirm).
    Crossed verbs speak ``clash · seed align|clash · fail align|clash``
    (warn). Missing either stays silent — portfolio AI speak-both-sides +
    soft-allow share/lean parity after streak/seed + streak/fail alone hid
    whether the two relationships agree. Not a gate.
    """
    seed_bit = str(streak_vs_seed or "").strip()
    fail_bit = str(streak_vs_fail or "").strip()
    if not seed_bit or not fail_bit:
        return "", False

    def _verb(bit: str) -> str | None:
        if bit.startswith("align · "):
            return "align"
        if bit.startswith("clash · "):
            return "clash"
        return None

    seed_verb = _verb(seed_bit)
    fail_verb = _verb(fail_bit)
    if seed_verb is None or fail_verb is None:
        return "", False
    if seed_verb == fail_verb:
        return f"align · both {seed_verb}", seed_verb == "clash"
    return f"clash · seed {seed_verb} · fail {fail_verb}", True


def yahoo_fail_error_seed_vs_fail(
    error_vs_seed: str,
    error_vs_fail: str,
) -> tuple[str, bool]:
    """Error/seed vs error/fail relationship on first fail (display only).

    Same bit grammar as ``yahoo_fail_streak_seed_vs_fail`` — typed death vs
    seed ≠ typed death vs fail stamp. Side-by-side ``error/seed`` +
    ``error/fail`` alone hid whether the two relationships agree before
    N×≥2. Reuses the streak helper (identical verbs). Not a gate.
    """
    return yahoo_fail_streak_seed_vs_fail(error_vs_seed, error_vs_fail)


def yahoo_fail_error_seed_fail_vs_budget(
    error_seed_vs_fail: str,
    error_vs_budget: str,
) -> tuple[str, bool]:
    """Error seed/fail vs error/budget on the first fail (display only).

    Same bit grammar as ``yahoo_fail_streak_seed_fail_vs_budget``.
    Side-by-side ``error seed/fail`` + ``error/budget`` alone hid whether
    typed-death relationships agree with fetch-budget hold before N×≥2
    (including dual-clash under retry-due). Callers omit this when streak
    sf/budget already owns the lean. Not a gate.
    """
    return yahoo_fail_streak_seed_fail_vs_budget(
        error_seed_vs_fail, error_vs_budget
    )


def yahoo_fail_streak_seed_fail_vs_budget(
    seed_vs_fail: str,
    streak_vs_budget: str,
) -> tuple[str, bool]:
    """Seed/fail meta vs streak/budget agreement (display only).

    Returns ``(bit, warn)``. Seed/fail relationship ≠ fetch-budget hold.
    When both already spoke: same verb speaks ``align · both align|clash``
    — outer ``both clash`` warns; calm ``both align`` warns when seed/fail
    already spoke ``both clash`` and budget is ``due`` (inner dual-clash
    about to spend ≠ quiet confirm; soft-allow share/lean both-clash warn
    parity). Crossed verbs speak
    ``clash · seed/fail align|clash · budget align|clash`` (warn). Missing
    either stays silent — portfolio AI speak-both-sides + soft-allow
    share/lean parity after seed/fail + streak/budget alone hid whether
    the two relationships agree. Not a gate.
    """
    sf_bit = str(seed_vs_fail or "").strip()
    budget_bit = str(streak_vs_budget or "").strip()
    if not sf_bit or not budget_bit:
        return "", False

    def _verb(bit: str) -> str | None:
        if bit.startswith("align · "):
            return "align"
        if bit.startswith("clash · "):
            return "clash"
        return None

    sf_verb = _verb(sf_bit)
    budget_verb = _verb(budget_bit)
    if sf_verb is None or budget_verb is None:
        return "", False
    if sf_verb == budget_verb:
        bit = f"align · both {sf_verb}"
        # RyanJHamby + soft-allow both-clash warn: outer both-align can still
        # hide seed/fail dual-clash under retry-due (about to spend Yahoo).
        adverse_due = (
            sf_verb == "align"
            and "both clash" in sf_bit
            and "due" in budget_bit
        )
        return bit, sf_verb == "clash" or adverse_due
    return f"clash · seed/fail {sf_verb} · budget {budget_verb}", True


def yahoo_empty_survivors(meta: Any) -> bool:
    """True when quiet filtered screens spoke empty survivors (not fail).

    xang1234 #847/#848: screens answered but zero tradeable survivors keep
    prior movers + success-cache age + a prior fail stamp — that is not
    provider death (majority-blocked ``empty`` still burns cooloff).

    Prefer status ``empty`` (claim honesty). Legacy disks that stamped
    ``failed`` + error ``empty`` + ``prune_skipped`` still count.
    """
    if not isinstance(meta, dict):
        return False
    status = str(meta.get("last_yahoo_discovery_status") or "").strip().lower()
    if status == "empty":
        return True
    # Legacy: quiet filtered empty used to look like provider death.
    if status != "failed":
        return False
    if yahoo_discovery_error_class(meta) != "empty":
        return False
    return bool(meta.get("last_yahoo_prune_skipped"))


def yahoo_empty_survivors_coverage(
    screens_ok: object,
    screens_failed: object,
) -> str:
    """``quiet`` vs ``incomplete`` for empty-survivor screen coverage.

    tradermonty #1012 / #969 + Screener ``quiet|incomplete`` peer: missing
    ``last_yahoo_screens_*`` evidence is undetermined evaluation — not a
    measured quiet empty day. Both counts known (including measured 0) →
    ``quiet``; either missing/unrefusable → ``incomplete``. Display only.
    """
    ok = coerce_nonneg_int(screens_ok)
    failed = coerce_nonneg_int(screens_failed)
    if ok is None or failed is None:
        return "incomplete"
    return "quiet"


# Empty-survivor incomplete screens meta ownership (Screener zero-result
# missing share peer / FinRobot incomplete≠measured): ok + fail = 2 slots.
YAHOO_EMPTY_MISSING_SCREEN_N = 2
YAHOO_EMPTY_MISSING_SHARE_HOT = 50.0
YAHOO_EMPTY_MISSING_SHARE_QUIET = 25.0
# Screener / Mode A present-share peer (2 screens meta slots).
YAHOO_EMPTY_PRESENT_SHARE_STRONG = 75.0
YAHOO_EMPTY_PRESENT_SHARE_THIN = 50.0
# Incomplete missing%−present% after lean (Screener ZERO_MISSING_VS_PRESENT /
# Mode A MISSING_VS_READY Δ peer). Wide ≥20pp · thin <10pp · mid → clash.
YAHOO_EMPTY_MISSING_VS_PRESENT_DELTA_WIDE_PP = 20.0
YAHOO_EMPTY_MISSING_VS_PRESENT_DELTA_THIN_PP = 10.0


def yahoo_empty_survivors_missing_screens(
    screens_ok: object,
    screens_failed: object,
) -> str:
    """Short names of missing/unrefusable empty-survivor screen meta.

    Screener incomplete sleeve pointer peer (tradermonty #969): bare
    ``incomplete`` cannot hide whether ``last_yahoo_screens_ok`` and/or
    ``last_yahoo_screens_failed`` is undetermined. Quiet (both known) →
    ``\"\"``. Labels ``ok`` / ``fail``. Display only — not a gate.
    """
    bits: list[str] = []
    if coerce_nonneg_int(screens_ok) is None:
        bits.append("ok")
    if coerce_nonneg_int(screens_failed) is None:
        bits.append("fail")
    return " · ".join(bits)


def yahoo_empty_survivors_missing_share(
    missing: str,
) -> tuple[int, float | None, str, bool]:
    """Ownership of undetermined empty-survivor screens meta.

    When missing ok/fail names already spoke, also return ``n/2`` +
    ``hot|quiet`` so absolute ``missing ok`` cannot hide whether one
    field or both are undetermined (Screener incomplete missing share /
    FinRobot keyless-fallback incomplete≠measured peer). hot ≥50% ·
    quiet ≤25% · mid shows ``n/2`` only. Empty missing →
    ``(0, None, \"\", False)``. Display only — not a gate.
    """
    if not isinstance(missing, str) or not missing.strip():
        return 0, None, "", False
    n = len([p for p in missing.split(" · ") if p.strip()])
    if n <= 0:
        return 0, None, "", False
    total = YAHOO_EMPTY_MISSING_SCREEN_N
    if total <= 0:
        return n, None, "", False
    if n > total:
        n = total
    pct = 100.0 * n / total
    severity = ""
    warn = False
    if pct >= YAHOO_EMPTY_MISSING_SHARE_HOT:
        severity = "hot"
        warn = True
    elif pct <= YAHOO_EMPTY_MISSING_SHARE_QUIET:
        severity = "quiet"
    return n, pct, severity, warn


def yahoo_empty_survivors_present_share(
    n_missing: object,
) -> tuple[int, float | None, str, bool]:
    """Remaining known screens meta after incomplete missing share.

    When missing share already spoke, also return ``vs N present ·
    [strong|thin] · P%`` so undetermined ownership alone cannot hide
    usable ok/fail coverage (Screener ``vs N present`` / Mode A
    ``vs N ready`` peer). strong ≥75% · thin <50% · mid shows % only;
    all-missing ``vs 0 present · thin · 0%``. ``n_missing`` ≤0 → silent.
    Refuse bool — ``int(True)→1`` cannot invent ``vs 1 present``.
    Display only — not a gate.
    """
    if isinstance(n_missing, bool):
        return 0, None, "", False
    try:
        missing_n = int(n_missing)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0, None, "", False
    if missing_n <= 0:
        return 0, None, "", False
    total = YAHOO_EMPTY_MISSING_SCREEN_N
    if total <= 0:
        return 0, None, "", False
    if missing_n > total:
        missing_n = total
    n_present = total - missing_n
    pct = 100.0 * n_present / total
    severity = ""
    warn = False
    if pct >= YAHOO_EMPTY_PRESENT_SHARE_STRONG:
        severity = "strong"
    elif pct < YAHOO_EMPTY_PRESENT_SHARE_THIN:
        severity = "thin"
        warn = True
    return n_present, pct, severity, warn


def yahoo_empty_survivors_missing_vs_present_lean(
    missing_severity: object,
    present_severity: object,
) -> tuple[str, bool]:
    """Lean agreement of incomplete missing vs present share bands.

    Absolute ``N/2`` + ``vs N present`` hid whether the two *severity*
    bands agree (Screener incomplete missing vs present lean / Mode A
    missing vs ready + portfolio AI speak-both-sides + xang1234). Align
    when ``hot|thin`` or ``quiet|strong``; clash when exactly one lean
    spoke or the pair disagrees. Adverse clash (missing hot / present
    thin mismatch, or sole hot/thin) warns. Mid both silent. Lives under
    the Universe empty-lean fold so the empty strip stays absolute+share.
    Display only — not a gate.
    """
    miss = str(missing_severity or "").strip().casefold()
    present = str(present_severity or "").strip().casefold()
    miss_lean = miss in {"hot", "quiet"}
    present_lean = present in {"strong", "thin"}
    if miss_lean and present_lean:
        matched = (miss == "hot" and present == "thin") or (
            miss == "quiet" and present == "strong"
        )
        if matched:
            return f"missing vs present align · {miss}|{present}", False
        return (
            f"missing vs present clash · missing {miss} · present {present}",
            True,
        )
    if miss_lean != present_lean:
        miss_label = miss if miss_lean else (miss or "ok")
        present_label = present if present_lean else (present or "ok")
        warn = miss == "hot" or present == "thin"
        return (
            "missing vs present clash · "
            f"missing {miss_label} · present {present_label}",
            warn,
        )
    return "", False


def yahoo_empty_survivors_missing_vs_present_delta(
    missing_share_pct: float | int | None,
    present_share_pct: float | int | None,
    *,
    lean_bit: str = "",
    wide_pp: float = YAHOO_EMPTY_MISSING_VS_PRESENT_DELTA_WIDE_PP,
    thin_pp: float = YAHOO_EMPTY_MISSING_VS_PRESENT_DELTA_THIN_PP,
) -> tuple[float | None, str, str, bool]:
    """Share Δ after incomplete missing vs present severity lean.

    Lean alone hid how far ``missing% − present%`` sits (Screener
    incomplete / Mode A missing vs ready share Δ + portfolio AI
    count≠spread + xang1234). Requires lean already spoke. Wide
    ≥``wide_pp`` · thin <``thin_pp`` · mid → ``lean vs Δ clash · lean ·
    Δ mid`` (warn). Adverse ``align · hot|thin`` + Δ wide warns;
    ``quiet|strong`` stays calm. Refuse bool — ``True→1pp`` cannot invent
    Δ; bool ``lean_bit`` cannot invent Δ via ``str(True)`` after lean
    never spoke. Returns
    ``(delta_pp, delta_severity, lean_vs_delta, lean_vs_delta_warn)``.
    Display only — not a gate.
    """
    if isinstance(lean_bit, bool):
        return None, "", "", False
    if not str(lean_bit or "").strip():
        return None, "", "", False
    if isinstance(missing_share_pct, bool) or isinstance(
        present_share_pct, bool
    ):
        return None, "", "", False
    try:
        miss = float(missing_share_pct)  # type: ignore[arg-type]
        present = float(present_share_pct)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None, "", "", False
    if miss != miss or present != present:  # NaN
        return None, "", "", False
    delta_pp = round(miss - present, 1)
    abs_delta = abs(delta_pp)
    delta_sev = ""
    if abs_delta >= wide_pp:
        delta_sev = "wide"
    elif abs_delta < thin_pp:
        delta_sev = "thin"
    lean = str(lean_bit).strip()
    if delta_sev:
        lean_vs_delta = f"align · {delta_sev}"
        lean_vs_delta_warn = delta_sev == "wide" and lean.startswith(
            "missing vs present align · hot|thin"
        )
        return delta_pp, delta_sev, lean_vs_delta, lean_vs_delta_warn
    return delta_pp, "", "clash · lean · Δ mid", True


def yahoo_empty_survivors_missing_vs_present_delta_lead(
    delta_pp: float | int | None,
    delta_severity: object,
    *,
    lean_vs_delta: str = "",
) -> str:
    """Name which sleeve owns a spoken incomplete missing vs present Δ.

    When lean vs Δ already spoke with a Δ (wide|thin) and ±pp ≠ 0,
    positive ``missing% − present%`` → ``missing``; negative → ``present``.
    Mid-Δ clash / 0pp stay silent. Signed pp alone hid which empty-screens
    sleeve owns the spread (Screener incomplete / Mode A missing vs ready
    Δ lead + portfolio AI speak-both-sides + xang1234). Refuse bool —
    ``True→1pp`` cannot invent lead. Returns ``missing|present`` / ``\"\"``.
    Display only — not a gate.
    """
    if not str(lean_vs_delta or "").startswith("align ·"):
        return ""
    if str(delta_severity or "").strip().casefold() not in {"wide", "thin"}:
        return ""
    # Refuse bool — float(True)→1.0 cannot invent Δ lead · missing.
    if isinstance(delta_pp, bool):
        return ""
    try:
        pp = float(delta_pp)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return ""
    if pp != pp or pp == 0:  # NaN or zero
        return ""
    return "missing" if pp > 0 else "present"


def count_yahoo_mover_sleeve_counts(stocks: Any) -> tuple[int, int]:
    """``(us_n, xetra_n)`` yahoo_mover rows by equity venue.

    xang1234 #860 multi-market digest peer (breadth/Charts stock|crypto
    keep-prior mix) + cash pin ``US-only``: absolute keep-prior N hid
    whether the preserved movers sleeve was US-only, Xetra-only, or
    mixed. ``.DE`` → Xetra; other named yahoo_mover symbols → US.
    Blank/whitespace keys stay out (no invent US — xang1234 #862 /
    breadth·opportunities venue-unknown peer). Non-dict / non-mover rows
    never invent a count. Display only — not a gate.
    """
    from stock_checker.relative_strength import is_xetra_equity_symbol

    if not isinstance(stocks, dict):
        return 0, 0
    us_n = xetra_n = 0
    for sym, info in stocks.items():
        if not isinstance(info, dict):
            continue
        if str(info.get("sector") or "") != "yahoo_mover":
            continue
        key = str(sym or "").strip()
        if not key:
            continue
        if is_xetra_equity_symbol(key):
            xetra_n += 1
        else:
            us_n += 1
    return us_n, xetra_n


def count_yahoo_mover_stocks(stocks: Any) -> int:
    """How many universe rows are tagged ``yahoo_mover`` (kept prior sleeve).

    xang1234 #847/#849 empty-live + cache-preserve magnitude: bare
    ``keep prior`` hid whether the movers sleeve still holds names or is a
    cold curated-only book (0). Counts blank-key movers too (preserve
    magnitude ≠ venue classifiable). Bool/gap/non-dict rows never invent
    a count.
    """
    if not isinstance(stocks, dict):
        return 0
    n = 0
    for info in stocks.values():
        if not isinstance(info, dict):
            continue
        if str(info.get("sector") or "") != "yahoo_mover":
            continue
        n += 1
    return n


def yahoo_keep_prior_market_mix(
    stocks: Any,
) -> tuple[str, str, float | None]:
    """Name US|Xetra ownership of a preserved yahoo_mover sleeve (display).

    xang1234 #860 multi-market digest profiles + breadth/Charts/regime/
    opportunities keep-prior mix peer + cash pin ``US-only``: absolute
    ``keep prior · ok · N`` hid whether the preserve was US-only,
    Xetra-only, or mixed.

    Returns ``(sfx, kind, lead_pct)``:
    - sole → `` · US-only`` / `` · Xetra-only``
    - dual lead → `` · US · N%`` / `` · Xetra · N%``
    - tied → `` · US/Xetra tied`` (pct 50)
    - yahoo_mover rows present but no classifiable symbols →
      `` · venue unknown`` (xang1234 #862 / breadth·opportunities peer:
      blank-key movers must not silent-default to a US movers day)

    Silent when no yahoo_mover rows. Not a gate.
    """
    us_n, xetra_n = count_yahoo_mover_sleeve_counts(stocks)
    total = us_n + xetra_n
    if total <= 0:
        if count_yahoo_mover_stocks(stocks) > 0:
            return " · venue unknown", "unknown", None
        return "", "", None
    if us_n > 0 and xetra_n <= 0:
        return " · US-only", "US-only", 100
    if xetra_n > 0 and us_n <= 0:
        return " · Xetra-only", "Xetra-only", 100
    if us_n == xetra_n:
        return " · US/Xetra tied", "tied", 50.0
    if us_n > xetra_n:
        pct = _yahoo_keep_share_pct(us_n, total)
        return f" · US · {_yahoo_keep_share_print(pct)}", "US", pct
    pct = _yahoo_keep_share_pct(xetra_n, total)
    return f" · Xetra · {_yahoo_keep_share_print(pct)}", "Xetra", pct


def count_universe_named_stocks(stocks: Any) -> int:
    """How many named universe rows are dict bags (book denom for prior share).

    xang1234 #849 / portfolio AI count≠share: absolute keep-prior N hid
    whether the sleeve is 2/2 or 2/50 of the book. Non-dict values never
    invent a denominator slot.
    """
    if not isinstance(stocks, dict):
        return 0
    return sum(1 for info in stocks.values() if isinstance(info, dict))


def yahoo_keep_prior_severity(
    count: object,
    *,
    ok_min: int = YAHOO_KEEP_PRIOR_OK_MIN,
) -> tuple[str, str, bool]:
    """Severity for empty-survivor keep-prior magnitude.

    Returns ``(speak, severity, warn)`` where speak is ``cold · N``,
    ``thin · N``, or ``ok · N``. xang1234 #849 Wave4 bind cached-frame
    magnitude + portfolio AI speak-both-sides severity triad: bare
    ``keep prior · N`` hid cold curated-only (0); bare ``ok · 1`` hid a
    fragile single-name preserve — cold/thin warn; ok ≥ ``ok_min`` calm.
    Bool/gap/NaN count → cold · 0 (never ``True→1`` invent ok).
    """
    n = coerce_nonneg_int(count)
    if n is None or n <= 0:
        return "cold · 0", "cold", True
    floor = coerce_nonneg_int(ok_min)
    if floor is None or floor < 1:
        floor = YAHOO_KEEP_PRIOR_OK_MIN
    if n < floor:
        return f"thin · {n}", "thin", True
    return f"ok · {n}", "ok", False


def yahoo_keep_prior_book_share(
    prior: object,
    total: object,
    *,
    thin_max_pct: int = YAHOO_KEEP_PRIOR_BOOK_THIN_MAX_PCT,
    fat_min_pct: int = YAHOO_KEEP_PRIOR_BOOK_FAT_MIN_PCT,
) -> tuple[str, float | None, str, bool]:
    """Of-book share for empty-survivor keep-prior magnitude.

    Returns ``(speak, pct, severity, warn)``. Silent when prior ≤0 (cold
    already covers) or total missing/0 (no invent 0% / True→1%). Speak
    ``of book thin|ok|fat · N%`` — absolute ok·N hid a tiny sleeve of a
    large curated book or a fat stale-mover-dominated book after quiet
    empty screens (xang1234 #849 Wave4 + portfolio AI count≠share).
    Thin (<thin_max) and fat (≥fat_min) warn; mid ok calm.
    """
    n = coerce_nonneg_int(prior)
    book = coerce_nonneg_int(total)
    if n is None or n <= 0 or book is None or book <= 0:
        return "", None, "", False
    # Cap display when prior somehow exceeds book (damaged sector tags).
    if n > book:
        n = book
    pct = _yahoo_keep_share_pct(n, book)
    shown = _yahoo_keep_share_print(pct)
    thin_ceil = coerce_nonneg_int(thin_max_pct)
    if thin_ceil is None:
        thin_ceil = YAHOO_KEEP_PRIOR_BOOK_THIN_MAX_PCT
    fat_floor = coerce_nonneg_int(fat_min_pct)
    if fat_floor is None or fat_floor < 1:
        fat_floor = YAHOO_KEEP_PRIOR_BOOK_FAT_MIN_PCT
    if thin_ceil >= fat_floor:
        # Bad band overlap → keep default floors (never invent mid silent).
        thin_ceil = YAHOO_KEEP_PRIOR_BOOK_THIN_MAX_PCT
        fat_floor = YAHOO_KEEP_PRIOR_BOOK_FAT_MIN_PCT
    if pct < thin_ceil:
        return f"of book thin · {shown}", pct, "thin", True
    if pct >= fat_floor:
        return f"of book fat · {shown}", pct, "fat", True
    return f"of book ok · {shown}", pct, "ok", False


def yahoo_keep_prior_vs_book_lean(
    prior_severity: str,
    book_severity: str,
) -> tuple[str, bool]:
    """Lean agreement of keep-prior vs of-book share bands (display only).

    Absolute ``ok · N`` + ``of book thin|fat`` hid whether count severity and
    share severity agree (Mode A missing↔ready lean / Screener unique↔dup
    lean + portfolio AI speak-both-sides + xang1234 after of-book share).
    Requires both bands already spoke (cold prior is silent — no of-book
    bit). Align when both ok or both thin; clash when flavors disagree
    (ok↔thin, ok↔fat, thin↔fat). Adverse clash warns. Missing / cold /
    mid-only silent. Not a new entry gate.
    """
    prior = str(prior_severity or "").strip().casefold()
    book = str(book_severity or "").strip().casefold()
    # Cold has no of-book bit (share helper silent when prior≤0).
    if prior not in {"thin", "ok"} or book not in {"thin", "ok", "fat"}:
        return "", False
    if prior == book == "ok":
        return "keep vs book align · both ok", False
    if prior == book == "thin":
        return "keep vs book align · both thin", False
    warn = prior == "thin" or book in {"thin", "fat"}
    return f"keep vs book clash · keep {prior} · book {book}", warn


def yahoo_keep_prior_vs_book_delta(
    book_pct: object,
    *,
    lean_bit: str = "",
    wide_pp: float = YAHOO_KEEP_PRIOR_VS_BOOK_DELTA_WIDE_PP,
    thin_pp: float = YAHOO_KEEP_PRIOR_VS_BOOK_DELTA_THIN_PP,
) -> tuple[float | None, str, str, bool]:
    """Share Δ after keep-prior vs of-book lean (display only).

    Lean alone hid how far ``keep% − rest%`` sits (``rest = 100 − of book``;
    Mode A missing↔ready share Δ / Screener unique↔dup Δ + portfolio AI
    count≠spread + xang1234). Requires lean already spoke. Wide ≥``wide_pp``
    · thin <``thin_pp`` · mid → ``clash · lean · Δ mid`` (warn). Adverse
    ``clash`` / ``align · both thin`` + Δ wide warns; calm ``align · both
    ok`` stays calm even on wide.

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
    keep = _yahoo_keep_share(book_pct)
    if keep is None or keep < 0 or keep > 100:
        return None, "", "", False
    rest = 100.0 - keep
    raw = _yahoo_keep_tenth_pp(keep - rest)
    abs_delta = abs(raw)
    try:
        wide_floor = float(wide_pp)
    except (TypeError, ValueError):
        wide_floor = float(YAHOO_KEEP_PRIOR_VS_BOOK_DELTA_WIDE_PP)
    try:
        thin_ceil = float(thin_pp)
    except (TypeError, ValueError):
        thin_ceil = float(YAHOO_KEEP_PRIOR_VS_BOOK_DELTA_THIN_PP)
    if thin_ceil < 0:
        thin_ceil = float(YAHOO_KEEP_PRIOR_VS_BOOK_DELTA_THIN_PP)
    if wide_floor <= thin_ceil:
        wide_floor = float(YAHOO_KEEP_PRIOR_VS_BOOK_DELTA_WIDE_PP)
        thin_ceil = float(YAHOO_KEEP_PRIOR_VS_BOOK_DELTA_THIN_PP)
    delta_sev = ""
    if abs_delta >= wide_floor:
        delta_sev = "wide"
    elif abs_delta < thin_ceil:
        delta_sev = "thin"
    lean = str(lean_bit).strip()
    if delta_sev:
        lean_vs_delta = f"align · {delta_sev}"
        # Adverse clash or both-thin + wide confirms the spread; both-ok calm.
        lean_vs_delta_warn = delta_sev == "wide" and (
            lean.startswith("keep vs book clash")
            or lean.startswith("keep vs book align · both thin")
        )
        return raw, delta_sev, lean_vs_delta, lean_vs_delta_warn
    return raw, "", "clash · lean · Δ mid", True


def yahoo_keep_prior_vs_book_delta_lead(
    delta_pp: object,
    delta_severity: str,
    *,
    lean_vs_delta: str = "",
) -> str:
    """Name which sleeve owns a spoken keep vs book Δ (display only).

    When lean vs Δ already spoke with a Δ (wide|thin) and ±pp ≠ 0,
    positive ``keep% − rest%`` → ``keep``; negative → ``rest``. Mid-Δ
    clash / 0pp stay silent. Signed pp alone hid which of-book sleeve
    owns the spread (Mode A missing↔ready Δ lead / Screener unique↔dup
    Δ lead + portfolio AI speak-both-sides + xang1234 after keep vs book
    share Δ). Returns ``keep|rest`` / ``\"\"``. Not a new entry gate.
    """
    if not str(lean_vs_delta or "").startswith("align ·"):
        return ""
    if str(delta_severity or "").strip().casefold() not in {"wide", "thin"}:
        return ""
    # tradermonty #700/#655: refuse bool — True→1pp must not invent Δ lead.
    if isinstance(delta_pp, bool) or not _finite_signed(delta_pp):
        return ""
    pp = float(delta_pp)  # type: ignore[arg-type]
    if pp == 0:
        return ""
    return "keep" if pp > 0 else "rest"


def yahoo_keep_prior_vs_book_delta_lead_size(
    book_pct: object,
    *,
    delta_lead: str = "",
) -> tuple[float | None, float | None, float | None]:
    """How many times louder owns quieter after keep|rest Δ lead.

    When ``delta_lead`` already spoke (``keep|rest``) and of-book % is
    known, ``Δ lead size · N×`` is louder%÷quieter% (``rest = 100 − keep``);
    zero quieter (all keep / all rest) stays silent. Lead name ≠ magnitude
    (Mode A missing↔ready / Screener unique↔dup / opportunity damaged vs
    ok Δ lead size + portfolio AI count≠share + xang1234 after keep vs
    book Δ lead). Returns ``(size, louder_pct, quieter_pct)`` or
    ``(None, None, None)``. Refuse bool — ``True→1%`` cannot invent
    ``Δ lead size · 1×``. Not a new entry gate.
    """
    lead = str(delta_lead or "").strip().casefold()
    if lead not in {"keep", "rest"}:
        return None, None, None
    keep = _yahoo_keep_share(book_pct)
    if keep is None or keep < 0 or keep > 100:
        return None, None, None
    rest = 100.0 - keep
    louder = max(keep, rest)
    quieter = min(keep, rest)
    if quieter <= 0:
        return None, None, None
    return round(louder / quieter, 2), louder, quieter


def yahoo_fail_retry_remaining_sec(
    meta: Any,
    *,
    now: datetime | None = None,
    fail_backoff_hours: int = DEFAULT_YAHOO_FAIL_BACKOFF_HOURS,
) -> int | None:
    """Seconds left on the fail backoff, or ``0`` when retry is due.

    ``None`` when status is not failed or the fail stamp is missing/unparsed
    (caller should treat missing stamp as retry-due immediately).

    xang1234 #847/#848 empty survivors: quiet filtered ``empty`` (or legacy
    ``failed`` + ``empty`` + prune-skipped) may keep a prior fail stamp but
    is not provider death — return ``None`` so movers spend / desk remain
    cannot invent fail-backoff cooloff (success-age gates the next spend via
    ``yahoo_discovery_due_from_meta``). Majority-blocked ``empty`` (prune not
    skipped) still cools off.
    """
    if not isinstance(meta, dict):
        return None
    # Preserved fail stamp after empty survivors ≠ cooloff evidence.
    if yahoo_empty_survivors(meta):
        return None
    status = str(meta.get("last_yahoo_discovery_status") or "").strip().lower()
    if status != "failed":
        return None
    fail_raw = str(meta.get("last_yahoo_discovery_fail") or "").strip()
    if not fail_raw:
        return None
    try:
        then = datetime.fromisoformat(fail_raw.replace("Z", "+00:00"))
        then = _naive_utc(then)
        clock = yahoo_clock_utc_naive(now)
        age_sec = max(0.0, (clock - then).total_seconds())
        # Cache freshness already refused bool age; fail backoff was still open.
        limit = max(0, _coerce_yahoo_fail_backoff_hours(fail_backoff_hours)) * 3600.0
        return max(0, int(limit - age_sec))
    except (TypeError, ValueError):
        return None


def yahoo_discovery_due_from_meta(
    meta: Any,
    *,
    now: datetime | None = None,
    max_age_hours: int = DEFAULT_YAHOO_DISCOVERY_MAX_AGE_HOURS,
    fail_backoff_hours: int = DEFAULT_YAHOO_FAIL_BACKOFF_HOURS,
) -> bool:
    """True when movers have never succeeded or last success is older than max_age.

    xang1234: a failed fetch does not inherit the success-age throttle.
    xang1234 dfb6a86: after a failed fetch, wait ``fail_backoff_hours`` before
    retrying (missing fail stamp → retry immediately).
    FinRobot #119: a ``plan`` fail stays out of the auto-retry circuit —
    backoff expiry must not mark discovery due against a billing wall.
    xang1234 #847/#848 empty survivors: quiet filtered screens speak
    ``empty`` (or legacy ``failed`` + ``empty`` + prune-skipped) but are not
    provider death — fall through to success-age (do not inherit a preserved
    fail stamp cooloff or invent immediate-due when the fail stamp is
    absent). Majority-blocked ``empty`` still uses fail backoff.
    """
    if not isinstance(meta, dict):
        return True
    status = str(meta.get("last_yahoo_discovery_status") or "").strip().lower()
    # Quiet filtered empty is not provider death — success-age gates spend.
    empty_survivors = yahoo_empty_survivors(meta)
    if status == "failed" and not empty_survivors:
        # Plan entitlement ≠ flake — never auto-due (desk: retry held · plan).
        if yahoo_fail_plan_held(meta):
            return False
        remain = yahoo_fail_retry_remaining_sec(
            meta, now=now, fail_backoff_hours=fail_backoff_hours
        )
        # No / bad fail stamp → try again (cannot apply backoff).
        if remain is None:
            return True
        return remain <= 0
    last = str(meta.get("last_yahoo_discovery") or "").strip()
    if not last:
        return True
    try:
        then = datetime.fromisoformat(last.replace("Z", "+00:00"))
        then = _naive_utc(then)
        clock = yahoo_clock_utc_naive(now)
        age_h = (clock - then).total_seconds() / 3600.0
        # Freshness band already refused bool; due-from-meta was still open.
        return age_h >= float(_coerce_yahoo_max_age_hours(max_age_hours))
    except (TypeError, ValueError):
        return True


def renew_yahoo_screen_claim(
    screen: str,
    worker: threading.Thread,
    *,
    now: float | None = None,
) -> bool:
    """Extend an active Yahoo screen claim while the caller still owns it.

    xang1234 #847 half-open probe lease renew: a slow-but-alive ``yf.screen``
    must not outlive its claim TTL mid-join, or ``release_dead`` / a second
    spend can treat the owner as a stale zombie and start a parallel fetch.
    Only the held worker identity renews (stale token → False).
    """
    screen_key = str(screen or "").strip() or "screen"
    clock = time.monotonic() if now is None else float(now)
    with _yahoo_screen_inflight_lock:
        held = _yahoo_screen_inflight.get(screen_key)
        if held is None:
            return False
        held_worker, _started = held
        if held_worker is not worker or not worker.is_alive():
            return False
        _yahoo_screen_inflight[screen_key] = (worker, clock)
        return True


def release_dead_yahoo_screen_claims(
    *,
    max_age_sec: float | None = None,
    now: float | None = None,
) -> tuple[int, int, int]:
    """Drop finished or stale Yahoo screen claims (xang1234 #726).

    Returns ``(released, dead, stale)``. ``dead`` = finished worker;
    ``stale`` = live zombie past claim TTL. Alive workers younger than the
    claim TTL stay held so a second spend is refused.
    """
    ceiling = _coerce_yahoo_claim_max_sec(
        DEFAULT_YAHOO_SCREEN_CLAIM_MAX_SEC if max_age_sec is None else max_age_sec
    )
    clock = time.monotonic() if now is None else float(now)
    released = 0
    dead = 0
    stale = 0
    with _yahoo_screen_inflight_lock:
        for key, entry in list(_yahoo_screen_inflight.items()):
            worker, started = entry
            age = clock - float(started)
            if worker.is_alive() and age < ceiling:
                continue
            if worker.is_alive():
                stale += 1
            else:
                dead += 1
            _yahoo_screen_inflight.pop(key, None)
            released += 1
    return released, dead, stale


def list_live_yahoo_screen_claims(
    *,
    max_age_sec: float | None = None,
    now: float | None = None,
) -> list[str]:
    """Screen keys still held by alive workers inside the claim TTL.

    Oldest claim first (most stuck). Does not mutate the map. Finished /
    stale zombies are omitted — ``release_dead_yahoo_screen_claims`` clears
    those. Used so Ops can name which preset blocks catch-up (xang1234:
    say what a stuck asset blocks).
    """
    ceiling = _coerce_yahoo_claim_max_sec(
        DEFAULT_YAHOO_SCREEN_CLAIM_MAX_SEC if max_age_sec is None else max_age_sec
    )
    clock = time.monotonic() if now is None else float(now)
    held: list[tuple[float, str]] = []
    with _yahoo_screen_inflight_lock:
        for key, entry in _yahoo_screen_inflight.items():
            worker, started = entry
            age = clock - float(started)
            if worker.is_alive() and age < ceiling:
                held.append((float(started), str(key)))
    held.sort()
    return [name for _started, name in held]


def count_live_yahoo_screen_claims(
    *,
    max_age_sec: float | None = None,
    now: float | None = None,
) -> int:
    """Count alive workers still inside the claim TTL (display/ops).

    Does not mutate the map. Finished / stale zombies are not live —
    ``release_dead_yahoo_screen_claims`` clears those. A hung screen that
    timed out but is still inside TTL stays live and blocks that name
    (xang1234 stuck-asset honesty after other screens go green).
    """
    return len(list_live_yahoo_screen_claims(max_age_sec=max_age_sec, now=now))


def fetch_yahoo_screen_symbols(
    screen: str,
    *,
    count: int = DEFAULT_MOVER_COUNT,
    timeout_sec: int | None = None,
    claim_max_sec: float | None = None,
) -> List[str]:
    """
    Return tradeable equity symbols from a yfinance predefined screen.

    Network call — wrap in try/except at call sites. Offline tests should mock.
    xang1234 #639: join ceiling so a hung Yahoo cannot stall the scan loop;
    timeout raises ``TimeoutError`` (not quiet empty). A still-live worker
    inside the claim TTL blocks a second dispatch for the same screen
    (hung ≠ another spend). xang1234 #726: dead or stale claims release so a
    zombie hang cannot block that screen until container restart.
    xang1234 #848 cancel-wins: if another spend owns the claim when this
    worker finishes, raise ``TimeoutError`` (inflight) — a superseded
    completion must not look like a calm OK symbol list.
    """
    import yfinance as yf

    # Meta count / cache freshness already refused bool; fetch knobs were still
    # open to int(True)→1 quote · 1s timeout · float(True)→1s claim.
    want = _coerce_yahoo_mover_count(count)
    limit = _coerce_yahoo_screen_timeout_sec(
        DEFAULT_YAHOO_SCREEN_TIMEOUT_SEC if timeout_sec is None else timeout_sec
    )
    claim_ceiling = _coerce_yahoo_claim_max_sec(
        DEFAULT_YAHOO_SCREEN_CLAIM_MAX_SEC if claim_max_sec is None else claim_max_sec
    )
    screen_key = str(screen or "").strip() or "screen"
    box: dict[str, Any] = {}

    def _call() -> None:
        try:
            box["payload"] = yf.screen(screen, count=want)
        except Exception as e:
            box["error"] = e

    worker = threading.Thread(
        target=_call, name=f"yahoo-screen-{screen_key}", daemon=True
    )
    with _yahoo_screen_inflight_lock:
        prev = _yahoo_screen_inflight.get(screen_key)
        if prev is not None:
            prev_worker, started = prev
            age = time.monotonic() - float(started)
            if prev_worker.is_alive() and age < claim_ceiling:
                raise TimeoutError(
                    f"yahoo screen {screen_key} still in flight — timed out"
                )
            # Dead thread or stale zombie claim — release before new spend.
            _yahoo_screen_inflight.pop(screen_key, None)
        _yahoo_screen_inflight[screen_key] = (worker, time.monotonic())
    worker.start()
    # xang1234 #847: renew half-open probe lease during slow joins so a
    # timeout > claim/2 cannot outlive the TTL before resolve (default
    # 20s join / 120s claim never renews — interval is claim/2).
    renew_interval = max(float(claim_ceiling) / 2.0, 0.5)
    claim_superseded = False
    try:
        deadline = time.monotonic() + float(limit)
        renewed_at = time.monotonic()
        while worker.is_alive():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            slice_sec = min(remaining, renew_interval)
            worker.join(timeout=float(slice_sec))
            if not worker.is_alive():
                break
            if time.monotonic() - renewed_at >= renew_interval:
                renew_yahoo_screen_claim(screen_key, worker)
                renewed_at = time.monotonic()
        if worker.is_alive():
            raise TimeoutError(
                f"yahoo screen {screen_key} timed out after {limit}s"
            )
    finally:
        if not worker.is_alive():
            with _yahoo_screen_inflight_lock:
                held = _yahoo_screen_inflight.get(screen_key)
                if held is not None and held[0] is not worker:
                    # Another spend owns the lease — cancel wins over this
                    # late completion (xang1234 #848).
                    claim_superseded = True
                elif held is not None and held[0] is worker:
                    _yahoo_screen_inflight.pop(screen_key, None)
    if claim_superseded:
        raise TimeoutError(
            f"yahoo screen {screen_key} claim cancelled — still in flight"
        )
    if "error" in box:
        err = box["error"]
        if isinstance(err, TimeoutError):
            raise err
        # xang1234 008f0ca: HTTP 403 / soft block → failed screen, not a raise
        # out of universe refresh.
        raise YahooScreenEmptyError(screen) from err
    payload = box.get("payload")
    if screen_payload_failed(payload, expected=want):
        raise YahooScreenEmptyError(screen)
    out: list[str] = []
    seen: set[str] = set()
    for q in _quotes_from_screen_payload(payload):
        sym = str(q.get("symbol") or "").strip().upper()
        if not sym or sym in seen:
            continue
        if not is_tradeable_symbol(sym):
            continue
        # Skip obvious non-common noise (warrants / units) if any slip through.
        if any(ch in sym for ch in ("=", "^", "/")):
            continue
        seen.add(sym)
        out.append(sym)
    return out


def discover_yahoo_mover_report(
    *,
    screens: Sequence[str] = DEFAULT_SCREENS,
    per_screen: int = DEFAULT_MOVER_COUNT,
    timeout_sec: int | None = None,
) -> tuple[List[str], int, int, int, int, int, int, int, int, int, int, int]:
    """Symbols plus ok / failed / timeout / inflight / claim / HTTP counts.

    Claim drops (xang1234 #726): finished or stale single-flight claims
    released before this bundle — Ops can see a zombie was cleared.
    Claim live (xang1234 stuck-asset honesty): alive workers still inside
    TTL after the bundle — a hung screen is not silent once peers succeed.
    Trailing ints are ``claim_drops``, ``claim_dead``, ``claim_stale``,
    ``claim_live``, then ``rate_fails`` / ``plan_fails`` / ``http_fails``
    (tradermonty #888 / FinRobot #119 — yf HTTP wraps must not look like
    quiet empty when throttle/plan/http owns the mix).
    """
    # Sweep finished/stale claims before the bundle so a prior hung screen
    # does not poison the first name in the list (xang1234 #726).
    claim_drops, claim_dead, claim_stale = release_dead_yahoo_screen_claims()
    out: list[str] = []
    seen: set[str] = set()
    ok = 0
    failed = 0
    timeouts = 0
    inflight = 0
    rate_fails = 0
    plan_fails = 0
    http_fails = 0
    for name in screens:
        try:
            batch = fetch_yahoo_screen_symbols(
                name, count=per_screen, timeout_sec=timeout_sec
            )
            ok += 1
        except TimeoutError as e:
            failed += 1
            if "still in flight" in str(e).lower():
                inflight += 1
            else:
                timeouts += 1
            continue
        except Exception as e:
            failed += 1
            # YahooScreenEmptyError-from-HTTP still classifies via cause hop.
            klass = classify_yahoo_discovery_error(e)
            if klass == "rate":
                rate_fails += 1
            elif klass == "plan":
                plan_fails += 1
            elif klass == "http":
                http_fails += 1
            continue
        for sym in batch:
            if sym in seen:
                continue
            if not is_tradeable_symbol(sym):
                continue
            seen.add(sym)
            out.append(sym)
    claim_live = count_live_yahoo_screen_claims()
    return (
        out,
        ok,
        failed,
        timeouts,
        inflight,
        claim_drops,
        claim_dead,
        claim_stale,
        claim_live,
        rate_fails,
        plan_fails,
        http_fails,
    )


def discover_yahoo_mover_symbols(
    *,
    screens: Sequence[str] = DEFAULT_SCREENS,
    per_screen: int = DEFAULT_MOVER_COUNT,
) -> List[str]:
    """Union of symbols across screens, stable order, de-duplicated."""
    report = discover_yahoo_mover_report(
        screens=screens, per_screen=per_screen
    )
    return report[0]


def sector_hint_from_quote(quote: dict[str, Any] | None) -> str:
    if not isinstance(quote, dict):
        return "unknown"
    sector = quote.get("sector")
    if isinstance(sector, str) and sector.strip():
        return sector.strip().lower().replace(" ", "_")
    return "unknown"


def exchange_hint_from_quote(quote: dict[str, Any] | None) -> str:
    if not isinstance(quote, dict):
        return "unknown"
    for key in ("fullExchangeName", "exchange"):
        val = quote.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip().upper()
    return "unknown"
