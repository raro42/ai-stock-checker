"""Optional named paper ledgers for friend competition (GitHub #4 Mode A).

Ledger-only isolation under ``data/accounts/<id>/``. Scan archives and Ops
knobs stay on the shared ``DATA_DIR`` root. Display / scripts only — not a
new entry gate.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

ACCOUNT_ID_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
MAX_ACCOUNTS = 8
DEFAULT_STARTING_CAPITAL = 100_000.0
SHARED_DESK_ACCOUNT_ID = "desk"
# Race-board ownership of empty shells (named accounts only; legacy excluded).
MISSING_SHARE_HOT = 50.0
MISSING_SHARE_QUIET = 25.0
# Remaining ready named books after missing share (short-refuse vs long).
READY_SHARE_STRONG = 75.0
READY_SHARE_THIN = 50.0
# missing% − ready% after severity lean (short-refuse / unmatched share Δ).
MISSING_VS_READY_DELTA_WIDE_PP = 20.0
MISSING_VS_READY_DELTA_THIN_PP = 10.0


class AccountIdError(ValueError):
    """Invalid or disallowed paper account id."""


def _coerce_ledger_money(
    value: object, *, missing_ok: bool = False
) -> float | None:
    """Finite ≥0 cash/fees/initial, or None when bool/gap/NaN.

    ``missing_ok`` treats absent fields as 0.0 (optional fees/initial); bool
    still refuses so ``True→€1`` cannot invent race equity or fee drag.
    """
    from stock_checker.technical_indicators import _finite_signed

    if value is None:
        return 0.0 if missing_ok else None
    if not _finite_signed(value):
        return None
    amount = float(value)  # type: ignore[arg-type]
    if amount < 0.0:
        return None
    return amount


def _coerce_race_count(value: object) -> int:
    """Non-negative race-board count, else 0 (never ``True→1`` / ``False→0``).

    tradermonty #700/#655 + portfolio AI + xang1234: Mode A missing/ready /
    absent/damaged helpers must not invent a one-book lead from a bool via
    ``int(True)`` (try/except still accepts bool).
    """
    from stock_checker.technical_indicators import coerce_nonneg_int

    n = coerce_nonneg_int(value)
    return 0 if n is None else n


def _coerce_race_share(value: object) -> float | None:
    """Finite share % (may be 0), else None — never ``float(True)→1``."""
    from stock_checker.technical_indicators import _finite_signed

    if value is None or not _finite_signed(value):
        return None
    return float(value)  # type: ignore[arg-type]


def _coerce_race_delta_pp(value: object) -> float | None:
    """Signed Δ pp, else None — never ``float(True)→1`` inventing a slot lead."""
    from stock_checker.technical_indicators import _finite_signed

    if value is None or not _finite_signed(value):
        return None
    return float(value)  # type: ignore[arg-type]


def _keep_race_share_pct(n: int, total: int) -> float:
    """Count÷total share — one decimal unless a tiny nonzero would print ``0``."""
    raw = 100.0 * float(n) / float(total)
    if raw == 0.0:
        return 0.0
    tenths = round(raw, 1)
    if tenths == 0.0:
        return raw
    return tenths


def _keep_race_share_print(share: float) -> str:
    """Share print — tenths so ``2/3`` cannot print whole ``67%``."""
    from stock_checker.risk_halts import format_pp

    return f"{format_pp(float(share))}%"


def _keep_race_tenth_pp(value: float) -> float:
    """Keep one decimal on a pp gap unless a tiny nonzero would print ``0``."""
    if value == 0.0:
        return 0.0
    tenths = round(value, 1)
    if tenths == 0.0:
        return value
    return tenths


def _keep_race_signed_pp_print(delta: float) -> str:
    """Signed pp print — tenths so ``+33.4`` cannot print whole ``+33``."""
    from stock_checker.risk_halts import format_pp

    shown = format_pp(float(delta))
    if float(delta) > 0:
        return f"+{shown}"
    return shown


def normalize_account_id(raw: str | None) -> str:
    """Return validated account id, or ``\"\"`` for the legacy root book."""
    text = str(raw or "").strip().lower()
    if not text:
        return ""
    if not ACCOUNT_ID_RE.fullmatch(text):
        raise AccountIdError(
            "account id must match [a-z][a-z0-9_-]{0,31} "
            f"(got {raw!r})"
        )
    return text


def desk_account_href(path: str, account_id: str = "") -> str:
    """Stamp Mode A ``?account=`` onto a desk path (hash stays after query).

    Footer / glance deep-links used to drop viewing and bounce friends to
    legacy root after Ops Save + countdown already preserved ``?account=``.
    Idempotent when the path already carries any ``account=``; static assets
    are left alone. Invalid ids leave the path unchanged (fail-open).
    """
    text = str(path or "").strip()
    if not text or text.startswith("/desk/static"):
        return text
    try:
        aid = normalize_account_id(account_id)
    except AccountIdError:
        return text
    if not aid:
        return text
    base, hash_sep, frag = text.partition("#")
    if "account=" in base:
        return text
    joiner = "&" if "?" in base else "?"
    stamped = f"{base}{joiner}account={aid}"
    return f"{stamped}#{frag}" if hash_sep else stamped


def ledger_dir(data_dir: Path | str, account_id: str = "") -> Path:
    """Portfolio/trades directory for an account (root when id is empty)."""
    root = Path(data_dir)
    aid = normalize_account_id(account_id)
    if not aid:
        return root
    return root / "accounts" / aid


def accounts_root(data_dir: Path | str) -> Path:
    return Path(data_dir) / "accounts"


def list_account_ids(data_dir: Path | str) -> list[str]:
    """Named accounts that already have a ledger directory."""
    root = accounts_root(data_dir)
    if not root.is_dir():
        return []
    out: list[str] = []
    for child in sorted(root.iterdir()):
        if not child.is_dir():
            continue
        try:
            aid = normalize_account_id(child.name)
        except AccountIdError:
            continue
        if aid:
            out.append(aid)
    return out


def _reject_duplicate_object_keys(pairs: list) -> dict:
    """tradermonty #753: duplicate keys are ambiguous — not a usable ledger."""
    out: dict = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate key: {key!r}")
        out[key] = value
    return out


def _portfolio_money_ok(doc: dict[str, Any]) -> bool:
    """True when cash/fees/initial refuse bool/gap invents."""
    if _coerce_ledger_money(doc.get("cash")) is None:
        return False
    if _coerce_ledger_money(doc.get("total_fees_paid"), missing_ok=True) is None:
        return False
    if _coerce_ledger_money(doc.get("initial_cash"), missing_ok=True) is None:
        return False
    return True


def _portfolio_lots_ok(doc: dict[str, Any]) -> bool:
    """True when open lots have readable qty·avg (no ``True→€1`` invent)."""
    from stock_checker.portfolio import fill_price_ok, long_only_quantity_ok

    holdings = doc.get("holdings") or {}
    avg = doc.get("avg_buy_price") or {}
    if not isinstance(holdings, dict) or not isinstance(avg, dict):
        return False
    for sym, qty in holdings.items():
        if qty is None:
            continue
        if isinstance(qty, bool):
            return False
        if not long_only_quantity_ok(qty):
            # Quiet non-positive numeric lots stay skippable; junk → damaged.
            if isinstance(qty, (int, float)) and float(qty) <= 0:
                continue
            return False
        if not fill_price_ok(avg.get(sym)):
            return False
    return True


def _portfolio_file_status(path: Path) -> str:
    """Read one ``portfolio.json``: ``ok`` / ``missing`` / ``damaged``."""
    if not path.exists():
        return "missing"
    try:
        # tradermonty #737: explicit UTF-8 — locale decode must not garble
        # non-ASCII notes into a fake-ok ledger.
        doc = json.loads(
            path.read_text(encoding="utf-8") or "{}",
            object_pairs_hook=_reject_duplicate_object_keys,
        )
    except (OSError, json.JSONDecodeError, UnicodeError, ValueError):
        return "damaged"
    if not isinstance(doc, dict):
        return "damaged"
    # Content invent refuse (parity with ledger_summary / switcher).
    if not _portfolio_money_ok(doc) or not _portfolio_lots_ok(doc):
        return "damaged"
    return "ok"


def account_ledger_status(data_dir: Path | str, account_id: str = "") -> str:
    """Named-book portfolio status: ``ok`` / ``missing`` / ``damaged``.

    Absent ``portfolio.json`` → ``missing``. Unreadable / non-object JSON →
    ``damaged`` (xang1234 tolerate-missing + portfolio AI empty-vs-missing —
    corrupt must not read as a €0 reset). Legacy root → ``ok`` for the race
    board (never counted as a missing named shell). Pin open-ledger honesty
    reads the root file via ``_shared_desk_view_ledger`` instead. Display only.
    """
    aid = normalize_account_id(account_id)
    if not aid:
        return "ok"
    return _portfolio_file_status(ledger_dir(data_dir, aid) / "portfolio.json")


def account_ledger_missing(data_dir: Path | str, account_id: str = "") -> bool:
    """True when a named account has no usable ``portfolio.json``.

    Covers absent **and** corrupt/non-object files so €0 cash is not mistaken
    for a reset book (display only).
    """
    return account_ledger_status(data_dir, account_id) in {"missing", "damaged"}


def _shared_desk_open_suffix(view_id: str | None) -> str:
    """Suffix when the open surface is not the signed ``desk`` book."""
    if view_id is None or view_id == SHARED_DESK_ACCOUNT_ID:
        return ""
    if not view_id:
        return " · open is legacy"
    return f" · open is {view_id}"


def _shared_desk_view_ledger(
    data_dir: Path | str, view_id: str | None
) -> str:
    """Open-book ledger status when a desk page passes ``viewing``.

    Named books speak ``ok`` / ``missing`` / ``damaged``. Legacy root
    (``view_id == \"\"``) reads ``data_dir/portfolio.json`` the same way so
    warn pins can add ``· ok`` only when the root book is actually usable —
    hardcoded ``ok`` hid missing/corrupt legacy (portfolio AI empty-vs-missing
    + xang1234 claim honesty after legacy open-ok parity). Race-board
    ``account_ledger_status(\"\")`` still returns ``ok`` (legacy never a
    missing named shell). On ``desk`` or with no view context → silent.
    """
    if view_id is None or view_id == SHARED_DESK_ACCOUNT_ID:
        return ""
    if not view_id:
        return _portfolio_file_status(Path(data_dir) / "portfolio.json")
    st = account_ledger_status(data_dir, view_id)
    if st in {"missing", "damaged"}:
        return st
    return "ok"


def _shared_desk_view_ledger_sfx(
    view_ledger: str, *, speak_ok: bool = False
) -> str:
    """Speak open-book ledger after viewing/open.

    Adverse ``missing``/``damaged`` always speak. Usable ``ok`` speaks only when
    ``speak_ok`` (signed desk warns) so a warn pin does not imply the open named
    book is also broken (xang1234 claim honesty + portfolio AI speak-both-sides).
    """
    if view_ledger in {"missing", "damaged"}:
        return f" · {view_ledger}"
    if speak_ok and view_ledger == "ok":
        return " · ok"
    return ""


def _shared_desk_vs_open_sfx(status: str, view_ledger: str, *, ledger_spoke: bool) -> str:
    """Mood when signed desk and spoken open-ledger sides disagree or both warn.

    Absolute ``· ok`` / ``· missing`` alone hide whether the pin and the open
    book agree (portfolio AI speak-both-sides + xang1234 after open-ok honesty).
    Calm ready + quiet open ``ok`` stays silent (no ledger speak → no mood).
    Clash already names both sides; align · both warn also names desk|open warn
    kinds so bare align does not hide unset vs damaged vs missing vs damaged.
    """
    if not ledger_spoke or not view_ledger:
        return ""
    desk_warn = status != "ok"
    open_warn = view_ledger in {"missing", "damaged"}
    desk_label = "damaged" if status == "damaged" else "unset"
    if desk_warn and not open_warn:
        return f" · desk vs open clash · {desk_label} · ok"
    if not desk_warn and open_warn:
        return f" · desk vs open clash · ready · {view_ledger}"
    if desk_warn and open_warn:
        return f" · desk vs open align · both warn · {desk_label} · {view_ledger}"
    return ""


def ops_shared_ownership(*, viewing: str | None = None) -> dict[str, Any]:
    """Mode A Ops knobs are shared — not owned by the open ``?account=`` ledger.

    FinRobot equity web app task-ownership (fd81630): callers must not confuse
    surface context with mutation scope. Here there is **no login**; Ops Save
    always writes root ``data/trader_config.json`` (and audit under shared
    ``data/``). When a named book is open, speak ``ops shared · viewing <id>``
    (warn) so friends do not think Save is per-account. Legacy / no-view stay
    calm ``ops shared``. Display / audit honesty only — not a new entry gate.
    """
    if viewing is None:
        return {
            "bit": "ops shared",
            "warn": False,
            "viewing": None,
            "scope": "shared",
        }
    aid = normalize_account_id(viewing)
    if not aid:
        return {
            "bit": "ops shared",
            "warn": False,
            "viewing": "legacy",
            "scope": "shared",
        }
    return {
        "bit": f"ops shared · viewing {aid}",
        "warn": True,
        "viewing": aid,
        "scope": "shared",
    }


def _ops_ownership_sfx_bit(
    ops_own: Mapping[str, Any] | None, *, sfx: str
) -> str:
    """Append a calm ownership mood suffix; refuse double-append / empty."""
    if not isinstance(ops_own, Mapping):
        return ""
    bit = str(ops_own.get("bit") or "").strip()
    if not bit:
        return ""
    tail = f" · {sfx}"
    if bit.endswith(tail):
        return bit
    return f"{bit}{tail}"


def ops_save_ownership_preview_bit(ops_own: Mapping[str, Any] | None) -> str:
    """Dry-run Ops Save bit — ownership + ``· preview`` (nothing stamped yet).

    Pin stays absolute ``ops shared`` / ``ops shared · viewing <id>``. Successful
    Save speaks ``· agree``. Skipped no-op speaks ``· skip``. Dry-run must not
    look like any of those — bare absolute hid that this response is a preview
    (FinRobot + portfolio AI speak-both-sides after Save toast ``· agree`` left
    dry-run clash-only with the pin).
    """
    return _ops_ownership_sfx_bit(ops_own, sfx="preview")


def ops_save_ownership_skip_bit(ops_own: Mapping[str, Any] | None) -> str:
    """Skipped no-op Ops Save bit — ownership + ``· skip`` (nothing written).

    Pin stays absolute. Dry-run speaks ``· preview``. Successful Save speaks
    ``· agree``. Audit already stamps shared scope on refuse, but the HTTP 409
    detail was bare ``save skipped`` — friends saw no ownership mood beside
    preview/agree (FinRobot + portfolio AI speak-both-sides after dry-run
    ``· preview`` left the refuse toast clash-only).
    """
    return _ops_ownership_sfx_bit(ops_own, sfx="skip")


def ops_save_ownership_hang_bit(ops_own: Mapping[str, Any] | None) -> str:
    """Pending in-flight Ops Save bit — ownership + ``· hang`` (nothing written).

    Pin stays absolute. Dry-run ``· preview`` · skip ``· skip`` · Save ``· agree``.
    Fresh hanging ``requested`` audit refuses with 409; bare ``in flight`` hid
    that the blocked Save still targets shared Ops (FinRobot + portfolio AI
    speak-both-sides after skip/preview/agree left hang clash-only).
    """
    return _ops_ownership_sfx_bit(ops_own, sfx="hang")


def ops_save_ownership_fail_bit(ops_own: Mapping[str, Any] | None) -> str:
    """Audit-unavailable Ops Save bit — ownership + ``· fail`` (nothing written).

    Pin stays absolute. Dry-run ``· preview`` · skip ``· skip`` · hang ``· hang`` ·
    Save ``· agree``. Bare ``Ops audit unavailable`` hid shared mutation scope
    on the 503 toast (FinRobot + portfolio AI speak-both-sides after hang left
    fail clash-only).
    """
    return _ops_ownership_sfx_bit(ops_own, sfx="fail")


def ops_save_ownership_toast_bit(ops_own: Mapping[str, Any] | None) -> str:
    """Successful Ops Save toast bit — ownership + stamp=open ``· agree``.

    Pin stays absolute ``ops shared`` / ``ops shared · viewing <id>``. Dry-run
    speaks ``· preview``. Skipped no-op speaks ``· skip``. Hang/fail speak
    ``· hang`` / ``· fail``. Stamp-miss Save speaks ``· thin`` (not agree).
    After a write that stamped the open surface, also speak ``· agree`` so
    last-action ``shared · via · agree`` / bare ``shared · agree`` is not
    hidden behind warn-only named toast (FinRobot + portfolio AI
    speak-both-sides after last-action agree left Save status clash-only).
    """
    return _ops_ownership_sfx_bit(ops_own, sfx="agree")


def ops_save_ownership_thin_bit(ops_own: Mapping[str, Any] | None) -> str:
    """Stamp-miss Ops Save toast bit — ownership + ``· thin`` (incomplete publish).

    Pin stays absolute. Dry-run ``· preview`` · skip ``· skip`` · hang ``· hang`` ·
    fail ``· fail`` · stamped Save ``· agree``. When config wrote but the
    accepted audit stamp did not land, speak ``· thin`` — never ``· agree`` —
    so quiet ownership cannot look stamp=open while last-action stays
    ``pending · hang · thin`` (xang1234 #812 incomplete-publish + FinRobot /
    portfolio AI speak-both-sides after Save toast ``· agree · thin`` clash).
    """
    return _ops_ownership_sfx_bit(ops_own, sfx="thin")


def shared_desk_pin(
    data_dir: Path | str,
    *,
    viewing: str | None = None,
) -> dict[str, Any]:
    """Human-signed Mode A shared ``desk`` account pin (display only).

    Issue #4 signoff: shared zeitfenster book may use named ``desk``. Legacy
    root alone is not that signed book — absent/corrupt
    ``accounts/desk/portfolio.json`` must speak (xang1234 claim honesty +
    portfolio AI empty-vs-missing after Mode A missing nests hid the pin).
    Ready speaks calm; missing/damaged warn.

    When ``viewing`` is passed (active desk ``?account=`` / legacy ``\"\"``) and
    the signed book is ready but the surface is not on ``desk``, also speak
    ``viewing legacy`` / ``viewing <id>`` so a calm ``desk ready`` pin does not
    imply the open book is the signed one (xang1234 claim honesty + portfolio
    AI speak-both-sides). Unset/damaged pins use the same ``open is …`` suffix
    so bare ``named desk unset`` is not read as a login error or broken desk
    (GitHub #5). When the open named book itself is missing/damaged, also speak
    ``· missing`` / ``· damaged`` (and warn) so ``viewing anna`` does not hide
    an unusable open ledger. When signed desk warns but the open named book is
    usable, also speak ``· ok`` so unset/damaged does not infect the open book.
    When that open-ledger suffix already spoke, also speak ``desk vs open
    clash|align`` so absolute sides do not hide pin↔open agreement. Align
    ``both warn`` also names desk|open warn kinds (``unset|damaged`` ·
    ``missing|damaged``) so clash-style side names are not dropped on agree.
    Legacy open (``viewing=\"\"``) uses the same ``· ok`` / ``· missing`` /
    ``· damaged`` + clash|align path as a named book after reading root
    ``portfolio.json`` — hardcoded legacy ``ok`` hid an empty or corrupt root
    under an unset/damaged pin. Leaderboard/API without a view context stay
    absolute. Not a new entry gate. There is **no login** — books switch via
    ``?account=``.
    """
    status = account_ledger_status(data_dir, SHARED_DESK_ACCOUNT_ID)
    view_raw = "" if viewing is None else viewing
    view_id = normalize_account_id(view_raw) if viewing is not None else None
    view_out = "" if view_id is None else (view_id or "legacy")
    view_ledger = _shared_desk_view_ledger(data_dir, view_id)
    open_sfx = _shared_desk_open_suffix(view_id)
    # Speak open ``ok`` only while signed desk warns — calm ready path stays quiet.
    speak_ok = status != "ok"
    ledger_sfx = _shared_desk_view_ledger_sfx(view_ledger, speak_ok=speak_ok)
    vs_open_sfx = _shared_desk_vs_open_sfx(
        status, view_ledger, ledger_spoke=bool(ledger_sfx)
    )
    view_warn = view_ledger in {"missing", "damaged"}
    vs_open = vs_open_sfx.lstrip(" ·") if vs_open_sfx else ""
    if status == "ok":
        bit = "desk ready"
        if view_id is not None and view_id != SHARED_DESK_ACCOUNT_ID:
            open_label = "legacy" if not view_id else view_id
            bit = f"desk ready · viewing {open_label}{ledger_sfx}{vs_open_sfx}"
        return {
            "status": "ok",
            "bit": bit,
            "warn": view_warn,
            "viewing": view_out,
            "viewing_ledger": view_ledger,
            "desk_vs_open": vs_open,
        }
    if status == "damaged":
        return {
            "status": "damaged",
            "bit": f"named desk damaged{open_sfx}{ledger_sfx}{vs_open_sfx}",
            "warn": True,
            "viewing": view_out,
            "viewing_ledger": view_ledger,
            "desk_vs_open": vs_open,
        }
    return {
        "status": "missing",
        "bit": f"named desk unset{open_sfx}{ledger_sfx}{vs_open_sfx}",
        "warn": True,
        "viewing": view_out,
        "viewing_ledger": view_ledger,
        "desk_vs_open": vs_open,
    }


def account_label(
    account_id: str = "",
    *,
    missing: bool = False,
    damaged: bool = False,
) -> str:
    aid = normalize_account_id(account_id)
    if not aid:
        return "paper · legacy root"
    if damaged:
        return f"paper · account {aid} · damaged ledger"
    if missing:
        return f"paper · account {aid} · missing ledger"
    return f"paper · account {aid}"


def ensure_account_ledger(data_dir: Path | str, account_id: str) -> Path:
    """Create ``accounts/<id>/`` when missing; enforce max named accounts."""
    aid = normalize_account_id(account_id)
    if not aid:
        raise AccountIdError("named account id required")
    existing = list_account_ids(data_dir)
    target = ledger_dir(data_dir, aid)
    if aid not in existing and len(existing) >= MAX_ACCOUNTS:
        raise AccountIdError(
            f"max {MAX_ACCOUNTS} named accounts on one host "
            f"(have {len(existing)})"
        )
    target.mkdir(parents=True, exist_ok=True)
    return target


def _load_portfolio(path: Path) -> tuple[dict[str, Any], str]:
    """Load portfolio JSON; status is ``ok`` / ``missing`` / ``damaged``."""
    if not path.exists():
        return {}, "missing"
    try:
        # tradermonty #737: explicit UTF-8 (parity with _portfolio_file_status).
        doc = json.loads(path.read_text(encoding="utf-8") or "{}")
    except (OSError, json.JSONDecodeError, UnicodeError):
        return {}, "damaged"
    if not isinstance(doc, dict):
        return {}, "damaged"
    if not _portfolio_money_ok(doc) or not _portfolio_lots_ok(doc):
        return doc, "damaged"
    return doc, "ok"


def _last_trade_at(trades_path: Path) -> str:
    if not trades_path.exists():
        return ""
    last = ""
    try:
        with trades_path.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                ts = str(row.get("timestamp") or "").strip()
                if ts:
                    last = ts
    except (OSError, UnicodeDecodeError):
        # tradermonty #737: undecodable trades.jsonl is not a last-fill stamp.
        return ""
    return last


def _age_label(ts: str, *, now: datetime | None = None) -> str:
    if not ts:
        return ""
    text = ts
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    age_h = max(0.0, (now - dt.astimezone(timezone.utc)).total_seconds() / 3600.0)
    if age_h < 1:
        return f"{int(age_h * 60)}m ago"
    if age_h < 48:
        return f"{age_h:.0f}h ago"
    return f"{age_h / 24.0:.0f}d ago"


def ledger_summary(
    data_dir: Path | str,
    account_id: str = "",
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Offline book row for leaderboard (cost-basis equity; no live marks)."""
    aid = normalize_account_id(account_id)
    ledger = ledger_dir(data_dir, aid)
    portfolio, file_status = _load_portfolio(ledger / "portfolio.json")
    holdings = portfolio.get("holdings") or {}
    avg = portfolio.get("avg_buy_price") or {}
    if not isinstance(holdings, dict):
        holdings = {}
    if not isinstance(avg, dict):
        avg = {}
    cash = 0.0
    fees = 0.0
    initial = 0.0
    cost = 0.0
    open_n = 0
    # Named books: absent or corrupt portfolio ≠ €0 reset / race loser.
    # Content invent refuse lives in _load_portfolio / _portfolio_file_status.
    if aid and file_status in {"missing", "damaged"}:
        status = file_status
    elif file_status != "ok":
        # Legacy missing root: quiet €0 race row (never a missing named shell).
        status = "ok"
    else:
        status = "ok"
        cash = float(_coerce_ledger_money(portfolio.get("cash")) or 0.0)
        fees = float(
            _coerce_ledger_money(
                portfolio.get("total_fees_paid"), missing_ok=True
            )
            or 0.0
        )
        initial = float(
            _coerce_ledger_money(
                portfolio.get("initial_cash"), missing_ok=True
            )
            or 0.0
        )
        from stock_checker.portfolio import fill_price_ok, long_only_quantity_ok

        for _sym, qty in holdings.items():
            if not long_only_quantity_ok(qty):
                continue
            px_raw = avg.get(_sym)
            if not fill_price_ok(px_raw):
                continue
            open_n += 1
            cost += float(qty) * float(px_raw)
    unusable = status in {"missing", "damaged"}
    last_trade = _last_trade_at(ledger / "trades.jsonl")
    return {
        "account_id": aid,
        "label": account_label(
            aid, missing=status == "missing", damaged=status == "damaged"
        ),
        "path": str(ledger),
        "missing": unusable,
        "ledger_status": status,
        "cash": 0.0 if unusable else cash,
        "fees": 0.0 if unusable else fees,
        "initial": 0.0 if unusable else initial,
        "equity_cost": 0.0 if unusable else cash + cost,
        "open_positions": 0 if unusable else open_n,
        "last_trade_at": "" if unusable else last_trade,
        "last_trade_age": "" if unusable else _age_label(last_trade, now=now),
        "price_coverage": status if unusable else "cost",
    }


def equity_cost_sort_key(row: Mapping[str, object] | object) -> tuple[int, float]:
    """Ready books by cost-basis equity desc; missing/unreadable last.

    Mode A used to bare-sort ``-float(equity_cost or 0)`` — ``True`` ranks as
    €1 and steals the race board from honest flat €0 / quiet names (parity with
    CMC/movers coerce-sort). xang1234 screener + portfolio AI claim honesty:
    bool/gap/NaN → with missing shells, not invented mid-pack.
    """
    if not isinstance(row, Mapping):
        return (1, 0.0)
    if row.get("missing"):
        return (1, 0.0)
    eq = _coerce_ledger_money(row.get("equity_cost"))
    if eq is None:
        return (1, 0.0)
    return (0, -eq)


def build_leaderboard(
    data_dir: Path | str,
    *,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Legacy root + named accounts, sorted by cost-basis equity desc.

    Missing ledgers sort last so empty dirs do not look like race losers.
    """
    rows = [ledger_summary(data_dir, "", now=now)]
    for aid in list_account_ids(data_dir):
        rows.append(ledger_summary(data_dir, aid, now=now))
    rows.sort(key=equity_cost_sort_key)
    return rows


def leaderboard_missing_vs_ready_lead(
    n_missing: int,
    n_ready: int,
) -> tuple[str, str, float | None]:
    """Strict lead among missing vs ready named counts (display only).

    Absolute ``N missing`` beside ``vs M ready`` hid which slot owns the
    race board (short-refuse vs long lead + portfolio AI count≠share +
    xang1234 multi-meter). Both sides must be >0 and total ≥2; strict lead
    → ``lead missing · N%`` / ``lead ready · N%``; ties / sole-side → silent
    (use ``leaderboard_missing_vs_ready_sample_gap`` for ``missing/ready
    tied``). Share keeps one decimal so ``2/3`` cannot print whole ``67%``.
    Not a new entry gate.
    """
    missing_n = _coerce_race_count(n_missing)
    ready_n = _coerce_race_count(n_ready)
    total = missing_n + ready_n
    if total < 2 or missing_n <= 0 or ready_n <= 0 or missing_n == ready_n:
        return "", "", None
    if missing_n > ready_n:
        name, n = "missing", missing_n
    else:
        name, n = "ready", ready_n
    share = _keep_race_share_pct(n, total)
    return f"lead {name} · {_keep_race_share_print(share)}", name, share


def leaderboard_missing_vs_ready_sample_gap(
    n_missing: int,
    n_ready: int,
) -> str:
    """Speak ``missing/ready tied`` when both sides spoke with no strict lead.

    Lead / sole-side / zero stay silent. Display only.
    """
    missing_n = _coerce_race_count(n_missing)
    ready_n = _coerce_race_count(n_ready)
    if missing_n <= 0 or ready_n <= 0:
        return ""
    lead_bit, _name, _share = leaderboard_missing_vs_ready_lead(
        missing_n, ready_n
    )
    if lead_bit:
        return ""
    return "missing/ready tied"


def leaderboard_missing_vs_ready_lead_size(
    n_missing: int,
    n_ready: int,
    *,
    lead_name: str = "",
) -> tuple[float | None, int | None, int | None]:
    """How many times louder owns quieter after missing/ready lead (display).

    When ``lead_name`` already spoke (``missing|ready``) and both counts are
    >0, ``lead size · N×`` is louder÷quieter; zero quieter stays silent.
    Lead name/% ≠ magnitude (short-refuse vs long lead size + portfolio AI
    count≠share + xang1234 multi-meter). Returns ``(size, louder_n,
    quieter_n)`` or all-None. Not a new entry gate.
    """
    if str(lead_name or "").strip().casefold() not in {"missing", "ready"}:
        return None, None, None
    missing_n = _coerce_race_count(n_missing)
    ready_n = _coerce_race_count(n_ready)
    quieter = min(missing_n, ready_n)
    louder = max(missing_n, ready_n)
    if quieter <= 0:
        return None, None, None
    return round(louder / quieter, 2), louder, quieter


def leaderboard_missing_vs_ready_lean(
    missing_severity: str,
    ready_severity: str,
) -> tuple[str, bool]:
    """Lean agreement of missing vs ready share bands (display only).

    Absolute sides + ownership lead + lead size hid whether the two
    *severity* bands agree (short-refuse vs long lean / unmatched vs matched
    lean + portfolio AI speak-both-sides + xang1234 severity). Align when
    ``hot|thin`` or ``quiet|strong``; clash when exactly one lean spoke or
    the pair disagrees. Adverse clash (missing hot / ready thin mismatch,
    or sole hot/thin) warns. Mid both silent. Lives under the Overview
    missing lean fold. Not a new entry gate.
    """
    miss = str(missing_severity or "").strip().casefold()
    ready = str(ready_severity or "").strip().casefold()
    miss_lean = miss in {"hot", "quiet"}
    ready_lean = ready in {"strong", "thin"}
    if miss_lean and ready_lean:
        matched = (miss == "hot" and ready == "thin") or (
            miss == "quiet" and ready == "strong"
        )
        if matched:
            return f"missing vs ready align · {miss}|{ready}", False
        return (
            f"missing vs ready clash · missing {miss} · ready {ready}",
            True,
        )
    if miss_lean != ready_lean:
        miss_label = miss if miss_lean else (miss or "ok")
        ready_label = ready if ready_lean else (ready or "ok")
        warn = miss == "hot" or ready == "thin"
        return (
            f"missing vs ready clash · missing {miss_label} · ready {ready_label}",
            warn,
        )
    return "", False


def leaderboard_missing_vs_ready_delta(
    missing_share_pct: float | int | None,
    ready_share_pct: float | int | None,
    *,
    lean_bit: str = "",
    wide_pp: float = MISSING_VS_READY_DELTA_WIDE_PP,
    thin_pp: float = MISSING_VS_READY_DELTA_THIN_PP,
) -> tuple[float | None, str, str, bool]:
    """Share Δ after missing vs ready severity lean (display only).

    Lean alone hid how far ``missing% − ready%`` sits (short-refuse vs long
    share Δ / unmatched vs matched share Δ + portfolio AI count≠spread +
    xang1234 severity). Requires lean already spoke. Wide ≥``wide_pp`` ·
    thin <``thin_pp`` · mid → ``lean vs Δ clash · lean · Δ mid`` (warn).
    Adverse ``align · hot|thin`` + Δ wide warns; ``quiet|strong`` stays
    calm. Refuse bool ``lean_bit`` — ``str(True)`` must not unlock Δ after
    lean never spoke (Screener incomplete / prune lean refuse peer).
    Δ keeps one decimal so ``66.7 − 33.3`` cannot print whole ``+33pp``.

    Returns ``(delta_pp, delta_severity, lean_vs_delta, lean_vs_delta_warn)``.
    Not a new entry gate.
    """
    # Refuse bool lean — str(True)→"True" must not unlock Δ without a real lean.
    if isinstance(lean_bit, bool):
        return None, "", "", False
    if not str(lean_bit or "").strip():
        return None, "", "", False
    miss = _coerce_race_share(missing_share_pct)
    ready = _coerce_race_share(ready_share_pct)
    if miss is None or ready is None:
        return None, "", "", False
    raw = _keep_race_tenth_pp(miss - ready)
    abs_delta = abs(raw)
    delta_sev = ""
    if abs_delta >= wide_pp:
        delta_sev = "wide"
    elif abs_delta < thin_pp:
        delta_sev = "thin"
    if delta_sev:
        lean_vs_delta = f"align · {delta_sev}"
        lean_vs_delta_warn = delta_sev == "wide" and str(lean_bit).startswith(
            "missing vs ready align · hot|thin"
        )
        return raw, delta_sev, lean_vs_delta, lean_vs_delta_warn
    return raw, "", "clash · lean · Δ mid", True


def leaderboard_missing_vs_ready_delta_lead(
    delta_pp: float | int | None,
    delta_severity: str,
    *,
    lean_vs_delta: str = "",
) -> str:
    """Name which slot owns a spoken missing vs ready Δ (display only).

    When lean vs Δ already spoke with a Δ (wide|thin) and ±pp ≠ 0,
    positive ``missing% − ready%`` → ``missing``; negative → ``ready``.
    Mid-Δ clash / 0pp stay silent. Signed pp alone hid which race-board
    slot owns the spread (opportunity damaged vs ok / Screener unique vs
    dup Δ lead + portfolio AI speak-both-sides + xang1234). Returns
    ``missing|ready`` / ``\"\"``. Not a new entry gate.
    """
    if not str(lean_vs_delta or "").startswith("align ·"):
        return ""
    if str(delta_severity or "").strip().casefold() not in {"wide", "thin"}:
        return ""
    pp = _coerce_race_delta_pp(delta_pp)
    if pp is None or pp == 0:
        return ""
    return "missing" if pp > 0 else "ready"


def leaderboard_missing_vs_ready_delta_lead_size(
    missing_share_pct: float | int | None,
    ready_share_pct: float | int | None,
    *,
    delta_lead: str = "",
) -> tuple[float | None, float | None, float | None]:
    """How many times louder owns quieter after Δ lead (display only).

    When ``delta_lead`` already spoke (``missing|ready``) and both shares
    are known, ``Δ lead size · N×`` is louder%÷quieter%; zero quieter
    (all-missing) stays silent. Lead name ≠ magnitude (short-refuse vs
    long / unmatched vs matched / opportunity damaged vs ok Δ lead size
    + portfolio AI count≠share + xang1234). Returns
    ``(size, louder_pct, quieter_pct)`` or ``(None, None, None)``. Not a
    new entry gate.
    """
    if str(delta_lead or "").strip().casefold() not in {"missing", "ready"}:
        return None, None, None
    miss = _coerce_race_share(missing_share_pct)
    ready = _coerce_race_share(ready_share_pct)
    if miss is None or ready is None:
        return None, None, None
    louder = max(miss, ready)
    quieter = min(miss, ready)
    if quieter <= 0:
        return None, None, None
    return round(louder / quieter, 2), louder, quieter


def _leaderboard_unusable_noun(n_absent: object, n_damaged: object) -> str:
    """Speak absent vs damaged mix on the race strip (display only).

    Portfolio AI empty-vs-missing + xang1234 tolerate-missing: a corrupt
    ``portfolio.json`` must not read as a bare empty shell on the share bit.
    """
    absent = _coerce_race_count(n_absent)
    damaged = _coerce_race_count(n_damaged)
    if damaged <= 0:
        return f"{absent} missing"
    if absent <= 0:
        return f"{damaged} damaged"
    return f"{absent} missing · {damaged} damaged"


def leaderboard_absent_vs_damaged_lead(
    n_absent: int,
    n_damaged: int,
) -> tuple[str, str, float | None]:
    """Strict lead among empty-shell vs corrupt unusable books (display only).

    Absolute ``N missing · M damaged`` hid which unusable kind owns the race
    board (postmortem skip-reason lead + portfolio AI count≠share + xang1234).
    Both sides must be >0 and total ≥2; strict lead → ``lead absent|damaged ·
    N%``; ties / sole-side → silent (use
    ``leaderboard_absent_vs_damaged_sample_gap``). Uses ``absent`` (not
    ``missing``) so the bit stays distinct from ``lead missing|ready``.
    Share keeps one decimal so ``2/3`` cannot print whole ``67%``.
    Not a new entry gate.
    """
    absent = _coerce_race_count(n_absent)
    damaged = _coerce_race_count(n_damaged)
    total = absent + damaged
    if total < 2 or absent <= 0 or damaged <= 0 or absent == damaged:
        return "", "", None
    if absent > damaged:
        name, n = "absent", absent
    else:
        name, n = "damaged", damaged
    share = _keep_race_share_pct(n, total)
    return f"lead {name} · {_keep_race_share_print(share)}", name, share


def leaderboard_absent_vs_damaged_sample_gap(
    n_absent: int,
    n_damaged: int,
) -> str:
    """Speak ``absent/damaged tied`` when both unusable kinds spoke with no lead.

    Lead / sole-side / zero stay silent. Display only.
    """
    absent = _coerce_race_count(n_absent)
    damaged = _coerce_race_count(n_damaged)
    if absent <= 0 or damaged <= 0:
        return ""
    lead_bit, _name, _share = leaderboard_absent_vs_damaged_lead(
        absent, damaged
    )
    if lead_bit:
        return ""
    return "absent/damaged tied"


def leaderboard_absent_vs_damaged_lead_size(
    n_absent: int,
    n_damaged: int,
    *,
    lead_name: str = "",
) -> tuple[float | None, int | None, int | None]:
    """How many times louder owns quieter after absent/damaged lead (display).

    When ``lead_name`` already spoke (``absent|damaged``) and both counts are
    >0, ``mix size · N×`` is louder÷quieter; zero quieter stays silent. Lead
    name/% ≠ magnitude (postmortem skip-reason lead size + missing vs ready
    lead size + portfolio AI count≠share + xang1234). Returns
    ``(size, louder_n, quieter_n)`` or all-None. Not a new entry gate.
    """
    if str(lead_name or "").strip().casefold() not in {"absent", "damaged"}:
        return None, None, None
    absent_n = _coerce_race_count(n_absent)
    damaged_n = _coerce_race_count(n_damaged)
    quieter = min(absent_n, damaged_n)
    louder = max(absent_n, damaged_n)
    if quieter <= 0:
        return None, None, None
    return round(louder / quieter, 2), louder, quieter


def leaderboard_absent_vs_damaged_share_bands(
    n_absent: int,
    n_damaged: int,
    *,
    hot: float = MISSING_SHARE_HOT,
    quiet: float = MISSING_SHARE_QUIET,
) -> tuple[float | None, str, float | None, str]:
    """Per-kind ownership of the unusable mix (display only).

    Absolute mix + lead + mix size hid whether empty-shell vs corrupt *share*
    of unusable is extreme (postmortem skip-reason share bands + portfolio AI
    count≠share + xang1234). Both sides must be >0; sole-side / zero → silent.
    Returns ``(absent_pct, absent_sev, damaged_pct, damaged_sev)`` with
    ``hot|quiet|\"\"`` severities. Not a new entry gate.
    """
    absent = _coerce_race_count(n_absent)
    damaged = _coerce_race_count(n_damaged)
    total = absent + damaged
    if total <= 0 or absent <= 0 or damaged <= 0:
        return None, "", None, ""
    absent_pct = _keep_race_share_pct(absent, total)
    damaged_pct = _keep_race_share_pct(damaged, total)

    def _sev(pct: float) -> str:
        if pct >= hot:
            return "hot"
        if pct <= quiet:
            return "quiet"
        return ""

    return absent_pct, _sev(absent_pct), damaged_pct, _sev(damaged_pct)


def leaderboard_absent_vs_damaged_lean(
    absent_severity: str,
    damaged_severity: str,
) -> tuple[str, bool]:
    """Lean agreement of absent vs damaged mix-share bands (display only).

    Absolute mix + ownership lead + mix size hid whether the two *severity*
    bands agree (postmortem skip-reason lean / missing vs ready lean +
    portfolio AI speak-both-sides + xang1234 severity). Both sides use
    ``hot|quiet`` of unusable. Align when complementary ``hot|quiet`` /
    ``quiet|hot``; clash when exactly one lean spoke or both hot (e.g.
    50/50). Adverse clash (any ``hot``) warns. Mid both silent. Lives under
    the missing lean fold. Not a new entry gate.
    """
    a = str(absent_severity or "").strip().casefold()
    d = str(damaged_severity or "").strip().casefold()
    a_lean = a in {"hot", "quiet"}
    d_lean = d in {"hot", "quiet"}
    if a_lean and d_lean:
        complementary = (a == "hot" and d == "quiet") or (
            a == "quiet" and d == "hot"
        )
        if complementary:
            return f"absent vs damaged align · {a}|{d}", False
        return (
            f"absent vs damaged clash · absent {a} · damaged {d}",
            True,
        )
    if a_lean != d_lean:
        a_label = a if a_lean else (a or "ok")
        d_label = d if d_lean else (d or "ok")
        warn = a == "hot" or d == "hot"
        return (
            "absent vs damaged clash · absent "
            f"{a_label} · damaged {d_label}",
            warn,
        )
    return "", False


def leaderboard_absent_vs_damaged_delta(
    absent_share_pct: float | int | None,
    damaged_share_pct: float | int | None,
    *,
    lean_bit: str = "",
    wide_pp: float = MISSING_VS_READY_DELTA_WIDE_PP,
    thin_pp: float = MISSING_VS_READY_DELTA_THIN_PP,
) -> tuple[float | None, str, str, bool]:
    """Share Δ after absent vs damaged severity lean (display only).

    Lean alone hid how far ``absent% − damaged%`` sits (missing vs ready
    share Δ / portfolio AI count≠spread + xang1234). Requires lean already
    spoke. Wide ≥``wide_pp`` · thin <``thin_pp`` · mid →
    ``lean vs Δ clash · lean · Δ mid`` (warn). Adverse
    ``align · hot|quiet`` + Δ wide warns; ``quiet|hot`` stays calm.
    Refuse bool ``lean_bit`` — ``str(True)`` must not unlock Δ after lean
    never spoke (missing↔ready / Screener incomplete lean refuse peer).
    Δ keeps one decimal so ``66.7 − 33.3`` cannot print whole ``+33pp``.

    Returns ``(delta_pp, delta_severity, lean_vs_delta, lean_vs_delta_warn)``.
    Not a new entry gate.
    """
    # Refuse bool lean — str(True)→"True" must not unlock Δ without a real lean.
    if isinstance(lean_bit, bool):
        return None, "", "", False
    if not str(lean_bit or "").strip():
        return None, "", "", False
    absent = _coerce_race_share(absent_share_pct)
    damaged = _coerce_race_share(damaged_share_pct)
    if absent is None or damaged is None:
        return None, "", "", False
    raw = _keep_race_tenth_pp(absent - damaged)
    abs_delta = abs(raw)
    delta_sev = ""
    if abs_delta >= wide_pp:
        delta_sev = "wide"
    elif abs_delta < thin_pp:
        delta_sev = "thin"
    if delta_sev:
        lean_vs_delta = f"align · {delta_sev}"
        lean_vs_delta_warn = delta_sev == "wide" and str(lean_bit).startswith(
            "absent vs damaged align · hot|quiet"
        )
        return raw, delta_sev, lean_vs_delta, lean_vs_delta_warn
    return raw, "", "clash · lean · Δ mid", True


def leaderboard_absent_vs_damaged_delta_lead(
    delta_pp: float | int | None,
    delta_severity: str,
    *,
    lean_vs_delta: str = "",
) -> str:
    """Name which unusable kind owns a spoken absent vs damaged Δ (display).

    When lean vs Δ already spoke with a Δ (wide|thin) and ±pp ≠ 0,
    positive ``absent% − damaged%`` → ``absent``; negative → ``damaged``.
    Mid-Δ clash / 0pp stay silent. Signed pp alone hid which empty vs
    corrupt slot owns the spread (missing vs ready Δ lead + portfolio AI
    speak-both-sides + xang1234). Returns ``absent|damaged`` / ``\"\"``.
    Prefixed ``mix Δ lead`` on the lean so it stays distinct from race-board
    ``Δ lead · missing|ready``. Not a new entry gate.
    """
    if not str(lean_vs_delta or "").startswith("align ·"):
        return ""
    if str(delta_severity or "").strip().casefold() not in {"wide", "thin"}:
        return ""
    pp = _coerce_race_delta_pp(delta_pp)
    if pp is None or pp == 0:
        return ""
    return "absent" if pp > 0 else "damaged"


def leaderboard_absent_vs_damaged_delta_lead_size(
    absent_share_pct: float | int | None,
    damaged_share_pct: float | int | None,
    *,
    delta_lead: str = "",
) -> tuple[float | None, float | None, float | None]:
    """How many times louder owns quieter after mix Δ lead (display only).

    When ``delta_lead`` already spoke (``absent|damaged``) and both shares
    are known, ``mix Δ lead size · N×`` is louder%÷quieter%; zero quieter
    stays silent. Lead name ≠ magnitude (missing vs ready Δ lead size /
    portfolio AI count≠share + xang1234). Returns
    ``(size, louder_pct, quieter_pct)`` or ``(None, None, None)``.
    Prefixed ``mix Δ lead size`` so it stays distinct from race-board
    ``Δ lead size · missing|ready``. Not a new entry gate.
    """
    if str(delta_lead or "").strip().casefold() not in {"absent", "damaged"}:
        return None, None, None
    absent = _coerce_race_share(absent_share_pct)
    damaged = _coerce_race_share(damaged_share_pct)
    if absent is None or damaged is None:
        return None, None, None
    louder = max(absent, damaged)
    quieter = min(absent, damaged)
    if quieter <= 0:
        return None, None, None
    return round(louder / quieter, 2), louder, quieter


def leaderboard_delta_lead_size_moods(
    race_size: float | int | None,
    mix_size: float | int | None,
) -> tuple[str, bool]:
    """Race-board vs mix Δ lead size mood (display only).

    When both ``Δ lead size · N×`` (missing|ready) and ``mix Δ lead size ·
    M×`` (absent|damaged) already spoke: same → ``align · both N×``;
    crossed → ``clash · missing/ready N× · absent/damaged M×``. Missing
    either silent. Dual fat (≥2×) + clash warn; equal thin calm. Side-by-
    side magnitudes alone hid whether ownership spreads agree (soft-allow
    short / Screener / Window A fill vs close Δ lead size moods + portfolio
    AI count≠share + xang1234). Prefixed ``Δ size moods`` in the lean fold
    so ``Δ size`` + ``mix Δ size`` stay distinct. Not a new entry gate.
    """
    race_f = _coerce_race_share(race_size)
    mix_f = _coerce_race_share(mix_size)
    if race_f is None or mix_f is None:
        return "", False
    race_s = f"{race_f:g}"
    mix_s = f"{mix_f:g}"
    if abs(race_f - mix_f) < 1e-9:
        return f"align · both {race_s}×", race_f >= 2.0
    return (
        f"clash · missing/ready {race_s}× · absent/damaged {mix_s}×",
        True,
    )


def leaderboard_missing_share(
    rows: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """Named-account missing-ledger ownership (display only).

    Absolute ``N missing`` on a row ≠ most of the race board. Denominator is
    named accounts only (legacy root is never a missing shell). Silent when
    zero missing or no named books. Hot ≥50% · quiet ≤25% (mid % only).

    ``n_missing`` stays total unusable (absent + damaged) for ready/share
    math. When any damaged named book exists, primary ``bit`` speaks the
    absent/damaged mix (``N damaged`` alone, or ``N missing · M damaged``)
    so a corrupt ledger is not mistaken for an empty shell. When both
    absent + damaged counts are >0, lean also speaks mix ownership
    ``lead absent|damaged · N%`` or ``absent/damaged tied`` (sole-side
    silent; ``absent`` ≠ race-board ``lead missing|ready``) so absolute
    mix alone does not hide which unusable kind owns the board. When mix
    ownership lead already spoke and quieter count >0, also append
    ``mix size · N×`` + ``mix size sides · absent|damaged N ·
    damaged|absent M`` (louder slot first) so name/% ≠ magnitude and
    anonymous louder/quieter does not hide which unusable kind owns quieter.
    When both absent + damaged share severity bands already spoke, also
    append ``absent vs damaged align · hot|quiet`` / ``clash · absent hot ·
    damaged ok`` so sides/lead/size alone do not hide severity agreement
    (postmortem skip-reason lean parity). When mix severity lean already
    spoke, also append ``mix Δ wide|thin · ±Npp`` + ``mix lean vs Δ
    align|clash`` so lean alone does not hide absent%−damaged% spread
    (missing vs ready share Δ parity). When lean vs Δ already spoke with a
    non-zero Δ, also append ``mix Δ lead · absent|damaged`` so signed pp
    alone does not hide which unusable kind owns the spread. When mix Δ
    lead already spoke and quieter% > 0, also append ``mix Δ lead size ·
    N×`` + ``mix Δ lead size sides · absent|damaged N% · damaged|absent
    M%`` (louder slot first) so lead name alone does not hide magnitude
    or which share owns quieter (missing vs ready Δ lead size parity).

    When missing already spoke, also fill ``lean`` with remaining ready books
    ``vs N ready · [strong|thin] · P%`` (strong ≥75% · thin <50%; all-missing
    ``vs 0 ready · thin · 0%``). When both missing + ready counts are >0,
    append ownership ``lead missing|ready · N%`` or ``missing/ready tied``
    (sole-side / all-missing silent). When ownership lead already spoke and
    quieter count >0, also append ``lead size · N×`` + ``lead size sides ·
    missing|ready N · ready|missing M`` (louder slot first; Yahoo named
    sides) so name/% ≠ magnitude and anonymous louder/quieter does not
    hide which race-board slot owns the count. When missing + ready
    severity bands already spoke, also append ``missing vs ready align ·
    hot|thin`` / ``quiet|strong`` or ``clash · missing hot · ready ok`` so
    sides/lead/size alone do not hide severity agreement. When severity lean
    already spoke, also append ``Δ wide|thin · ±Npp`` + ``lean vs Δ
    align|clash`` so lean alone does not hide missing%−ready% spread. When
    lean vs Δ already spoke with a non-zero Δ, also append ``Δ lead ·
    missing|ready`` so signed pp alone does not hide which slot owns the
    spread. When Δ lead already spoke and quieter% > 0, also append
    ``Δ lead size · N×`` + ``Δ lead size sides · missing|ready N% ·
    ready|missing M%`` (louder slot first) so lead name alone does not hide
    magnitude or which share owns quieter. When both race-board + mix Δ
    lead sizes already spoke, also append ``Δ size moods align · both N×``
    / ``clash · missing/ready N× · absent/damaged M×`` so matching Δ lead
    polarity cannot hide 3× vs 2× ownership spreads across the two meters
    (soft-allow / Screener / Window A size moods parity). Primary ``bit``
    stays absolute+share so the Overview race strip stays short; lean lives
    under a details fold.
    """
    out: dict[str, Any] = {
        "n_named": 0,
        "n_missing": 0,
        "n_absent": 0,
        "n_damaged": 0,
        "n_ready": 0,
        "missing_share_pct": None,
        "missing_share_severity": "",
        "ready_share_pct": None,
        "ready_share_severity": "",
        "absent_vs_damaged_lead": "",
        "absent_vs_damaged_lead_name": "",
        "absent_vs_damaged_lead_pct": None,
        "absent_vs_damaged_sample_gap": "",
        "absent_vs_damaged_lead_size": None,
        "absent_vs_damaged_lead_size_louder": None,
        "absent_vs_damaged_lead_size_quieter": None,
        "absent_vs_damaged_absent_share_pct": None,
        "absent_vs_damaged_absent_severity": "",
        "absent_vs_damaged_damaged_share_pct": None,
        "absent_vs_damaged_damaged_severity": "",
        "absent_vs_damaged_lean": "",
        "absent_vs_damaged_lean_warn": False,
        "absent_vs_damaged_delta_pp": None,
        "absent_vs_damaged_delta_severity": "",
        "absent_vs_damaged_lean_vs_delta": "",
        "absent_vs_damaged_lean_vs_delta_warn": False,
        "absent_vs_damaged_delta_lead": "",
        "absent_vs_damaged_delta_lead_size": None,
        "absent_vs_damaged_delta_lead_size_louder": None,
        "absent_vs_damaged_delta_lead_size_quieter": None,
        "vs_ready_lead": "",
        "vs_ready_lead_name": "",
        "vs_ready_lead_pct": None,
        "vs_ready_sample_gap": "",
        "vs_ready_lead_size": None,
        "vs_ready_lead_size_louder": None,
        "vs_ready_lead_size_quieter": None,
        "vs_ready_lean": "",
        "vs_ready_lean_warn": False,
        "vs_ready_delta_pp": None,
        "vs_ready_delta_severity": "",
        "vs_ready_lean_vs_delta": "",
        "vs_ready_lean_vs_delta_warn": False,
        "vs_ready_delta_lead": "",
        "vs_ready_delta_lead_size": None,
        "vs_ready_delta_lead_size_louder": None,
        "vs_ready_delta_lead_size_quieter": None,
        "delta_lead_size_moods": "",
        "delta_lead_size_moods_warn": False,
        "bit": "",
        "lean": "",
        "lean_meta": "",
        "lean_warn": False,
        "warn": False,
    }
    named = [r for r in (rows or []) if str(r.get("account_id") or "")]
    n_named = len(named)
    if n_named <= 0:
        return out
    n_missing = sum(1 for r in named if r.get("missing"))
    n_damaged = sum(
        1 for r in named if str(r.get("ledger_status") or "") == "damaged"
    )
    n_absent = sum(
        1 for r in named if str(r.get("ledger_status") or "") == "missing"
    )
    # Rows without ledger_status still count as unusable via missing=True.
    if n_absent + n_damaged < n_missing:
        n_absent = n_missing - n_damaged
    n_ready = n_named - n_missing
    out["n_named"] = n_named
    out["n_missing"] = n_missing
    out["n_absent"] = n_absent
    out["n_damaged"] = n_damaged
    out["n_ready"] = n_ready
    if n_missing <= 0:
        return out
    pct = _keep_race_share_pct(n_missing, n_named)
    out["missing_share_pct"] = pct
    noun = _leaderboard_unusable_noun(n_absent, n_damaged)
    pct_print = _keep_race_share_print(pct)
    if pct >= MISSING_SHARE_HOT:
        out["missing_share_severity"] = "hot"
        out["bit"] = f"{noun} · hot · {pct_print}"
        out["warn"] = True
    elif pct <= MISSING_SHARE_QUIET:
        out["missing_share_severity"] = "quiet"
        out["bit"] = f"{noun} · quiet · {pct_print}"
    else:
        out["missing_share_severity"] = "ok"
        out["bit"] = f"{noun} · {pct_print}"

    ready_pct = _keep_race_share_pct(n_ready, n_named) if n_named else 0.0
    out["ready_share_pct"] = ready_pct
    lean_parts: list[str] = []
    meta_parts: list[str] = []
    mix_lead, mix_name, mix_pct = leaderboard_absent_vs_damaged_lead(
        n_absent, n_damaged
    )
    mix_gap = leaderboard_absent_vs_damaged_sample_gap(n_absent, n_damaged)
    out["absent_vs_damaged_lead"] = mix_lead
    out["absent_vs_damaged_lead_name"] = mix_name
    out["absent_vs_damaged_lead_pct"] = mix_pct
    out["absent_vs_damaged_sample_gap"] = mix_gap
    mix_own = mix_lead or mix_gap
    if mix_own:
        lean_parts.append(mix_own)
        meta_parts.append("absent/damaged")
    mix_size, mix_louder, mix_quieter = leaderboard_absent_vs_damaged_lead_size(
        n_absent, n_damaged, lead_name=mix_name
    )
    out["absent_vs_damaged_lead_size"] = mix_size
    out["absent_vs_damaged_lead_size_louder"] = mix_louder
    out["absent_vs_damaged_lead_size_quieter"] = mix_quieter
    if (
        mix_size is not None
        and mix_louder is not None
        and mix_quieter is not None
    ):
        mix_other = "damaged" if mix_name == "absent" else "absent"
        lean_parts.append(f"mix size · {mix_size:g}×")
        lean_parts.append(
            f"mix size sides · {mix_name} {mix_louder} · "
            f"{mix_other} {mix_quieter}"
        )
        meta_parts.append("mix size")
    (
        absent_mix_pct,
        absent_mix_sev,
        damaged_mix_pct,
        damaged_mix_sev,
    ) = leaderboard_absent_vs_damaged_share_bands(n_absent, n_damaged)
    out["absent_vs_damaged_absent_share_pct"] = absent_mix_pct
    out["absent_vs_damaged_absent_severity"] = absent_mix_sev
    out["absent_vs_damaged_damaged_share_pct"] = damaged_mix_pct
    out["absent_vs_damaged_damaged_severity"] = damaged_mix_sev
    mix_sev_bit, mix_sev_warn = leaderboard_absent_vs_damaged_lean(
        absent_mix_sev, damaged_mix_sev
    )
    out["absent_vs_damaged_lean"] = mix_sev_bit
    out["absent_vs_damaged_lean_warn"] = mix_sev_warn
    if mix_sev_bit:
        lean_parts.append(mix_sev_bit)
        meta_parts.append("mix severity")
        if mix_sev_warn:
            out["lean_warn"] = True
        (
            mix_delta_pp,
            mix_delta_sev,
            mix_lean_vs_delta,
            mix_lean_vs_delta_warn,
        ) = leaderboard_absent_vs_damaged_delta(
            absent_mix_pct,
            damaged_mix_pct,
            lean_bit=mix_sev_bit,
        )
        out["absent_vs_damaged_delta_pp"] = mix_delta_pp
        out["absent_vs_damaged_delta_severity"] = mix_delta_sev
        out["absent_vs_damaged_lean_vs_delta"] = mix_lean_vs_delta
        out["absent_vs_damaged_lean_vs_delta_warn"] = mix_lean_vs_delta_warn
        if mix_delta_sev and mix_delta_pp is not None:
            sign = _keep_race_signed_pp_print(float(mix_delta_pp))
            lean_parts.append(f"mix Δ {mix_delta_sev} · {sign}pp")
            meta_parts.append("mix Δ")
        if mix_lean_vs_delta:
            lean_parts.append(f"mix lean vs Δ {mix_lean_vs_delta}")
            meta_parts.append("mix lean/Δ")
            if mix_lean_vs_delta_warn:
                out["lean_warn"] = True
        mix_delta_lead = leaderboard_absent_vs_damaged_delta_lead(
            mix_delta_pp,
            mix_delta_sev,
            lean_vs_delta=mix_lean_vs_delta,
        )
        out["absent_vs_damaged_delta_lead"] = mix_delta_lead
        if mix_delta_lead:
            lean_parts.append(f"mix Δ lead · {mix_delta_lead}")
            meta_parts.append("mix Δ lead")
            mix_d_size, mix_d_louder, mix_d_quieter = (
                leaderboard_absent_vs_damaged_delta_lead_size(
                    absent_mix_pct,
                    damaged_mix_pct,
                    delta_lead=mix_delta_lead,
                )
            )
            out["absent_vs_damaged_delta_lead_size"] = mix_d_size
            out["absent_vs_damaged_delta_lead_size_louder"] = mix_d_louder
            out["absent_vs_damaged_delta_lead_size_quieter"] = mix_d_quieter
            if (
                mix_d_size is not None
                and mix_d_louder is not None
                and mix_d_quieter is not None
            ):
                mix_d_other = (
                    "damaged" if mix_delta_lead == "absent" else "absent"
                )
                lean_parts.append(f"mix Δ lead size · {mix_d_size:g}×")
                lean_parts.append(
                    f"mix Δ lead size sides · {mix_delta_lead} "
                    f"{mix_d_louder:g}% · {mix_d_other} {mix_d_quieter:g}%"
                )
                meta_parts.append("mix Δ size")
    if ready_pct >= READY_SHARE_STRONG:
        out["ready_share_severity"] = "strong"
        lean_parts.append(
            f"vs {n_ready} ready · strong · {_keep_race_share_print(ready_pct)}"
        )
    elif ready_pct < READY_SHARE_THIN:
        out["ready_share_severity"] = "thin"
        lean_parts.append(
            f"vs {n_ready} ready · thin · {_keep_race_share_print(ready_pct)}"
        )
        out["lean_warn"] = True
    else:
        out["ready_share_severity"] = "ok"
        lean_parts.append(
            f"vs {n_ready} ready · {_keep_race_share_print(ready_pct)}"
        )

    lead_bit, lead_name, lead_pct = leaderboard_missing_vs_ready_lead(
        n_missing, n_ready
    )
    sample_gap = leaderboard_missing_vs_ready_sample_gap(n_missing, n_ready)
    out["vs_ready_lead"] = lead_bit
    out["vs_ready_lead_name"] = lead_name
    out["vs_ready_lead_pct"] = lead_pct
    out["vs_ready_sample_gap"] = sample_gap
    own = lead_bit or sample_gap
    meta_parts.append("vs ready")
    if own:
        lean_parts.append(own)
        meta_parts.append("ownership")
    size, louder, quieter = leaderboard_missing_vs_ready_lead_size(
        n_missing, n_ready, lead_name=lead_name
    )
    out["vs_ready_lead_size"] = size
    out["vs_ready_lead_size_louder"] = louder
    out["vs_ready_lead_size_quieter"] = quieter
    if size is not None and louder is not None and quieter is not None:
        other = "ready" if lead_name == "missing" else "missing"
        lean_parts.append(f"lead size · {size:g}×")
        lean_parts.append(
            f"lead size sides · {lead_name} {louder} · {other} {quieter}"
        )
        meta_parts.append("size")
    sev_bit, sev_warn = leaderboard_missing_vs_ready_lean(
        out["missing_share_severity"],
        out["ready_share_severity"],
    )
    out["vs_ready_lean"] = sev_bit
    out["vs_ready_lean_warn"] = sev_warn
    if sev_bit:
        lean_parts.append(sev_bit)
        meta_parts.append("severity")
        if sev_warn:
            out["lean_warn"] = True
        (
            delta_pp,
            delta_sev,
            lean_vs_delta,
            lean_vs_delta_warn,
        ) = leaderboard_missing_vs_ready_delta(
            out["missing_share_pct"],
            out["ready_share_pct"],
            lean_bit=sev_bit,
        )
        out["vs_ready_delta_pp"] = delta_pp
        out["vs_ready_delta_severity"] = delta_sev
        out["vs_ready_lean_vs_delta"] = lean_vs_delta
        out["vs_ready_lean_vs_delta_warn"] = lean_vs_delta_warn
        if delta_sev and delta_pp is not None:
            sign = _keep_race_signed_pp_print(float(delta_pp))
            lean_parts.append(f"Δ {delta_sev} · {sign}pp")
            meta_parts.append("Δ")
        if lean_vs_delta:
            lean_parts.append(f"lean vs Δ {lean_vs_delta}")
            meta_parts.append("lean/Δ")
            if lean_vs_delta_warn:
                out["lean_warn"] = True
        delta_lead = leaderboard_missing_vs_ready_delta_lead(
            delta_pp,
            delta_sev,
            lean_vs_delta=lean_vs_delta,
        )
        out["vs_ready_delta_lead"] = delta_lead
        if delta_lead:
            lean_parts.append(f"Δ lead · {delta_lead}")
            meta_parts.append("Δ lead")
            d_size, d_louder, d_quieter = (
                leaderboard_missing_vs_ready_delta_lead_size(
                    out["missing_share_pct"],
                    out["ready_share_pct"],
                    delta_lead=delta_lead,
                )
            )
            out["vs_ready_delta_lead_size"] = d_size
            out["vs_ready_delta_lead_size_louder"] = d_louder
            out["vs_ready_delta_lead_size_quieter"] = d_quieter
            if (
                d_size is not None
                and d_louder is not None
                and d_quieter is not None
            ):
                d_other = "ready" if delta_lead == "missing" else "missing"
                lean_parts.append(f"Δ lead size · {d_size:g}×")
                lean_parts.append(
                    f"Δ lead size sides · {delta_lead} {d_louder:g}% · "
                    f"{d_other} {d_quieter:g}%"
                )
                meta_parts.append("Δ size")
    size_moods, size_moods_warn = leaderboard_delta_lead_size_moods(
        out["vs_ready_delta_lead_size"],
        out["absent_vs_damaged_delta_lead_size"],
    )
    out["delta_lead_size_moods"] = size_moods
    out["delta_lead_size_moods_warn"] = size_moods_warn
    if size_moods:
        lean_parts.append(f"Δ size moods {size_moods}")
        meta_parts.append("Δ size moods")
        if size_moods_warn:
            out["lean_warn"] = True
    out["lean_meta"] = " · ".join(meta_parts)
    out["lean"] = " · ".join(lean_parts)
    return out


def account_switcher_options(data_dir: Path | str) -> list[dict[str, str]]:
    """Desk switcher entries: legacy root first, then named ids."""
    opts = [{"id": "", "label": "legacy root", "href_q": ""}]
    for aid in list_account_ids(data_dir):
        status = account_ledger_status(data_dir, aid)
        if status == "damaged":
            label = f"{aid} · damaged"
        elif status == "missing":
            label = f"{aid} · missing"
        else:
            label = aid
        opts.append(
            {
                "id": aid,
                "label": label,
                "href_q": f"?account={aid}",
                "missing": "1" if status in {"missing", "damaged"} else "",
                "ledger_status": status,
            }
        )
    return opts
