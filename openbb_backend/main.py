#!/usr/bin/env python3
"""OpenBB Workspace custom backend — paper portfolio & signals widgets."""

from __future__ import annotations

import asyncio
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.base import BaseHTTPMiddleware

from openbb_backend.charts import load_cached_price_bars_glance, load_chart_payload
from openbb_backend.desk import (
    _coerce_desk_cash,
    _coerce_desk_score,
    _rec_display_price,
    _scan_sleeve_price_map,
    _coerce_opportunity_strip_limit,
    _fill_commission,
    _fill_signed,
    build_ai_debate_glance,
    build_ai_mode_glance,
    build_laya_glance,
    breadth_glance_history_for_day,
    build_breadth_day_meta,
    build_breadth_glance,
    _coerce_scan_interval_min_to_sec,
    apply_scan_log_advisory_scan_clock,
    build_scan_log_atr_display_glance,
    build_scan_log_daily_loss_glance,
    build_scan_log_pretrade_glance,
    build_scan_log_post_sl_cooldown_glance,
    build_scan_log_postmortem_glance,
    build_scan_log_min_hold_lock_glance,
    build_scan_log_stuck_capital_glance,
    build_scan_log_crypto_policy_glance,
    build_exit_policy_glance,
    build_loss_rotation_glance,
    build_stale_rotation_glance,
    scan_log_policy_glance_without_live_sizer,
    build_scan_log_concentration_glance,
    build_scan_log_listed_fund_overlap_glance,
    build_scan_log_promote_ab_glance,
    build_scan_log_calm_streak_glance,
    build_scan_log_soft_allow_glance,
    build_scan_log_laya_glance,
    build_scan_log_ai_debate_glance,
    build_scan_log_improve_tick_glance,
    attach_concentration_funds_lean,
    build_scan_log_book_posture_glance,
    build_scan_log_book_risk_glance,
    build_scan_log_mark_coverage,
    build_scan_log_ledger_health,
    build_scan_log_next_buy_glance,
    build_scan_log_fee_allowance_glance,
    build_scan_log_fee_burn_glance,
    build_scan_log_book_learn_glance,
    build_scan_log_rebuy_cooldown_glance,
    build_scan_log_equity_hours_glance,
    build_scan_log_freshness,
    build_scan_log_session_glance,
    build_scan_log_universe_discovery_glance,
    build_ledger_health,
    SCREENER_ZERO_RESULT_SLEEVE_N,
    explain_screener_zero_result,
    scan_log_replay_coalesce,
    load_desk_snapshot,
    ledger_last_fill_stamp,
    postmortem_sell_session_ny,
    policy_honesty_fold_meta,
    load_json_checked,
    load_jsonl_checked,
    resolve_opportunities_archive,
    realized_unreadable_readable_share,
    realized_unreadable_share,
    realized_unreadable_suffix,
    ret_vs_start_bit,
    realized_unreadable_vs_readable_delta,
    realized_unreadable_vs_readable_delta_lead,
    realized_unreadable_vs_readable_delta_lead_size,
    realized_unreadable_vs_readable_delta_lead_size_sides,
    realized_unreadable_vs_readable_lean,
    holdings_market_value_sort_key,
    scan_breadth_pulse_for_day,
    scan_day_listed_funds,
    scan_log_snapshot_live_rr,
    speak_today_scan_log_live_rr,
    screener_zero_result_missing_share,
    screener_zero_result_missing_sleeves,
    screener_zero_result_missing_vs_present_delta,
    screener_zero_result_missing_vs_present_delta_lead,
    screener_zero_result_missing_vs_present_delta_lead_size,
    screener_zero_result_missing_vs_present_lean,
    screener_zero_result_present_share,
)

# OpenBB /opportunities_markdown ceilings — bare ``recs[:15]`` /
# ``txt[:12000]`` lied when bool (desk Opportunities strip peer).
OPPORTUNITY_MARKDOWN_RECS_STRIP = 15
OPPORTUNITY_MARKDOWN_BODY_CHARS = 12000
from openbb_backend.charts import _chart_scan_mark, _curve_signed
from stock_checker.opportunity_archive import (
    opportunity_publish_usable,
    opportunity_results_have_content,
)
from stock_checker.portfolio import (
    count_skipped_holdings,
    fill_price_ok,
    ledger_thin_shards_bit,
    long_only_quantity_ok,
    positions_with_skipped_label,
    skipped_holdings_share_suffix,
    skipped_holdings_vs_usable_cascade_suffix,
)
from openbb_backend.desk_logs import LOG_SOURCES, follow_log, list_log_sources, read_log_tail
from openbb_backend.repo_meta import load_repo_meta

DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))
API_KEY = os.getenv("OPENBB_BACKEND_API_KEY", "").strip()
_BACKEND_DIR = Path(__file__).parent

# Desk is same-origin only: no CDN scripts/fonts, no inline JS/CSS.
_DESK_CSP = (
    "default-src 'none'; "
    "base-uri 'none'; "
    "form-action 'none'; "
    "frame-ancestors 'none'; "
    "img-src 'self'; "
    "font-src 'none'; "
    "connect-src 'self'; "
    "style-src 'self'; "
    "script-src 'self'"
)

_DESK_SCREENS = {
    "overview": {
        "template": "desk_overview.html",
        "label": "Overview",
        "title": "Overview — AI Stock Checker Paper Desk",
        "description": "Paper portfolio equity, top holdings, and scan pulse for AI Stock Checker.",
    },
    "charts": {
        "template": "desk_charts.html",
        "label": "Charts",
        "title": "Charts — AI Stock Checker Paper Desk",
        "description": "D3 charts for paper equity path, allocation, relative prices (holdings plus the full scan breakout, crypto, and listed-fund sleeves), and scan-list breadth glance.",
    },
    "screener": {
        "template": "desk_screener.html",
        "label": "Screener",
        "title": "Screener — AI Stock Checker Paper Desk",
        "description": "Ranked paper-trading opportunities, crypto leaders, stock breakouts, and listed funds.",
    },
    "breadth": {
        "template": "desk_breadth.html",
        "label": "Breadth",
        "title": "Breadth — AI Stock Checker Paper Desk",
        "description": "Session mode, cash exposure, and scan coverage breadth.",
    },
    "book": {
        "template": "desk_book.html",
        "label": "Book",
        "title": "Book — AI Stock Checker Paper Desk",
        "description": "Paper holdings, hold times, and recent fills with fees.",
    },
    "ideas": {
        "template": "desk_ideas.html",
        "label": "Ideas",
        "title": "Ideas — AI Stock Checker Paper Desk",
        "description": "External GitHub research watch highlights for transferable trading ideas.",
    },
    "ops": {
        "template": "desk_ops.html",
        "label": "Ops",
        "title": "Ops — AI Stock Checker Paper Desk",
        "description": "Watchdog, runtime logs, and editable AI / regime knobs for the paper trading stack.",
    },
}


def _desk_account_id(request: Request) -> str:
    from stock_checker.paper_accounts import AccountIdError, normalize_account_id

    raw = request.query_params.get("account")
    try:
        return normalize_account_id(raw)
    except AccountIdError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _desk_nav(account_id: str = "") -> list[dict[str, str]]:
    q = f"?account={account_id}" if account_id else ""
    return [
        {
            "screen": key,
            "label": meta["label"],
            "href": ("/desk" if key == "overview" else f"/desk/{key}") + q,
        }
        for key, meta in _DESK_SCREENS.items()
    ]


def _desk_page_context(request: Request, screen: str) -> dict:
    meta = _DESK_SCREENS[screen]
    account_id = _desk_account_id(request)
    path = "/desk" if screen == "overview" else f"/desk/{screen}"
    if account_id:
        path = f"{path}?account={account_id}"
    snap = load_desk_snapshot(DATA_DIR, account=account_id)
    if screen in ("charts", "overview"):
        # Cache glance — HTML first paint cannot wait on live Yahoo bars.
        snap = {
            **snap,
            "price_bars_glance": load_cached_price_bars_glance(
                DATA_DIR, account=account_id
            ),
        }
    return {
        "snap": snap,
        "nav": _desk_nav(account_id),
        "repo": load_repo_meta(),
        "page": {
            "screen": screen,
            "title": meta["title"],
            "description": meta["description"],
            "canonical": str(request.base_url).rstrip("/") + path,
        },
    }



class DeskSecurityHeaders(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response: Response = await call_next(request)
        path = request.url.path
        if path == "/desk" or path.startswith("/desk/"):
            response.headers["Content-Security-Policy"] = _DESK_CSP
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["Cache-Control"] = "no-store"
            response.headers["Permissions-Policy"] = (
                "geolocation=(), microphone=(), camera=(), payment=()"
            )
        return response


app = FastAPI(
    title="AI Stock Checker → OpenBB",
    description="Paper portfolio, trades, and opportunities for OpenBB Workspace",
    version="0.8.0",
)

app.add_middleware(DeskSecurityHeaders)
app.mount(
    "/desk/static",
    StaticFiles(directory=str(_BACKEND_DIR / "static")),
    name="desk_static",
)
templates = Jinja2Templates(directory=str(_BACKEND_DIR / "templates"))


def _format_px(value: Any) -> str:
    """Show enough decimals for sub-€1 crypto so 0.0908 ≠ 0.08516 as '0.09'."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "—"
    if abs(v) < 1:
        return f"{v:.5f}"
    return f"{v:,.2f}"


templates.env.filters["px"] = _format_px


def _format_signed_pct(value: Any) -> str:
    """Holdings / trade percent — extra digits when one decimal would print ``0.0``."""
    from stock_checker.risk_halts import format_ascii_signed_pct
    from stock_checker.technical_indicators import _finite_signed

    if value is None or isinstance(value, bool) or not _finite_signed(value):
        return "n/a"
    return format_ascii_signed_pct(float(value))


templates.env.filters["signed_pct"] = _format_signed_pct


def _format_chg_24h_pct(value: Any) -> str:
    """Desk 24h percent — two decimals matching rec notes / scan report."""
    from stock_checker.risk_halts import format_chg_24h_pct
    from stock_checker.technical_indicators import _finite_signed

    if value is None or isinstance(value, bool) or not _finite_signed(value):
        return "n/a"
    return format_chg_24h_pct(float(value))


templates.env.filters["chg_24h_pct"] = _format_chg_24h_pct


def _format_scan_vol_pct(value: Any) -> str:
    """Desk crypto volatility — unsigned two decimals matching rec notes."""
    from stock_checker.market_scanner import format_scan_vol_pct

    shown = format_scan_vol_pct(value)
    return shown if shown is not None else "n/a"


templates.env.filters["scan_vol_pct"] = _format_scan_vol_pct


def _format_from_high_pct(value: Any) -> str:
    """Desk from-high percent — signed two decimals matching rec notes."""
    from stock_checker.risk_halts import format_from_high_pct
    from stock_checker.technical_indicators import _finite_signed

    if value is None or isinstance(value, bool) or not _finite_signed(value):
        return "n/a"
    return format_from_high_pct(float(value))


templates.env.filters["from_high_pct"] = _format_from_high_pct


def _format_share_pct(value: Any) -> str:
    """Desk scan-list share — one decimal so stored ``83.3`` cannot print ``83``."""
    from openbb_backend.desk import breadth_share_pct_print

    shown = breadth_share_pct_print(value)
    return shown if shown is not None else "n/a"


templates.env.filters["share_pct"] = _format_share_pct


def _format_share_delta_pp(value: Any) -> str:
    """Desk scan-list pp delta — one decimal so ``+3.3`` cannot print ``+3``."""
    from openbb_backend.desk import _breadth_share_delta_pp_print

    shown = _breadth_share_delta_pp_print(value)
    return shown if shown is not None else "n/a"


templates.env.filters["share_delta_pp"] = _format_share_delta_pp


def _desk_href(path: str, account_id: str = "") -> str:
    """Jinja: keep Mode A ?account= on footer/glance desk links."""
    from stock_checker.paper_accounts import desk_account_href

    return desk_account_href(path, account_id)


templates.env.filters["desk_href"] = _desk_href


def _format_unsigned_euro(value: Any) -> str:
    """Desk unsigned euros — leftover cents cannot round ``6107.87`` to ``€6,108``."""
    from stock_checker.risk_halts import format_unsigned_euro
    from stock_checker.technical_indicators import _finite_signed

    if value is None or isinstance(value, bool) or not _finite_signed(value):
        return "n/a"
    return format_unsigned_euro(float(value))


templates.env.filters["unsigned_euro"] = _format_unsigned_euro

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://pro.openbb.co",
        "https://pro.openbb.dev",
        "http://localhost:7779",
        "http://127.0.0.1:7779",
    ],
    allow_origin_regex=r"https://.*\.openbb\.co",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _check_key(x_api_key: Optional[str]) -> None:
    if not API_KEY:
        return
    if not x_api_key or x_api_key.strip() != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-KEY")


def _load_json(path: Path, default: Any) -> Any:
    """Parse JSON via desk lean-checked loader (xang1234 #498 / #540)."""
    doc, _meta = load_json_checked(path, default)
    return doc


DEFAULT_OPENBB_TRADES_LIMIT = 50


def _coerce_trades_limit(
    value: object, default: int = DEFAULT_OPENBB_TRADES_LIMIT
) -> int:
    """Positive OpenBB trade strip, or ``default`` when bool/gap/≤0.

    tradermonty #700/#655 + xang1234/portfolio AI: ``True→1`` must not invent
    a one-row Workspace recent-fill strip (parity with persistence load limit).
    """
    from stock_checker.persistence import _coerce_load_limit

    n = _coerce_load_limit(value)
    if n is None:
        return int(default)
    return n


def _normalize_widget_account(account: object = "") -> str:
    """Mode A account id for OpenBB widgets; invalid → 400 (desk parity).

    Direct unit-test calls may pass a FastAPI ``Query()`` default object
    when kwargs are omitted — treat non-str as legacy root (empty).
    """
    from stock_checker.paper_accounts import AccountIdError, normalize_account_id

    raw = account if isinstance(account, str) else ""
    try:
        return normalize_account_id(raw)
    except AccountIdError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _widget_ledger_dir(account: object = "") -> Path:
    """Portfolio/trades dir for OpenBB widgets (root when account empty)."""
    from stock_checker.paper_accounts import ledger_dir

    return ledger_dir(DATA_DIR, _normalize_widget_account(account))


def _widget_scan_marks(data_dir: Path | None = None) -> dict[str, float]:
    """Shared scan sleeve prices for OpenBB portfolio widgets (no live Yahoo).

    ``resolve_opportunities_archive`` is pin metadata — prices live in the
    JSON at ``path`` (Charts / Overview peer). Mode A named books still read
    the host scan archive. Bool/gap prints stay out so ``True`` cannot invent
    ``€1`` equity.
    """
    from openbb_backend.charts import _load_opportunities
    from openbb_backend.desk import _prices_from_scan

    root = data_dir if data_dir is not None else DATA_DIR
    opp, _pin = _load_opportunities(root)
    return _prices_from_scan(opp if isinstance(opp, dict) else {})


def _widget_archive_scan_clock(data_dir: Path) -> str:
    """Shared scan ``scan_time`` from a data root.

    Bool/gap scan_time stays empty so ``True`` cannot invent a live print.
    Mode A named books still read the host scan archive.
    """
    from openbb_backend.charts import _load_opportunities

    opp, _pin = _load_opportunities(data_dir)
    if not isinstance(opp, dict):
        return ""
    raw = opp.get("scan_time")
    if isinstance(raw, bool) or raw is None:
        return ""
    if not isinstance(raw, str):
        return ""
    return raw.strip()


def _widget_scan_clock() -> str:
    """Shared scan ``scan_time`` for OpenBB portfolio widgets.

    Last-fill ``last_updated`` is a ledger stamp, not the mark clock.
    Bool/gap scan_time stays empty so ``True`` cannot invent a live print.
    Mode A named books still read the host scan archive.
    """
    return _widget_archive_scan_clock(DATA_DIR)


def _widget_ledger_clock(portfolio: object) -> str:
    """Ledger last-fill stamp. Bool/gap stays ``n/a`` — never invent now.

    When that UTC stamp is still the prior America/New_York session, name
    ``NY 2026-12-18`` so Book last-exit / fills cannot look like a later
    Saturday close. Same-day US fills stay quiet.
    """
    if not isinstance(portfolio, dict):
        return "n/a"
    return ledger_last_fill_stamp(portfolio.get("last_updated"))


def _widget_holdings_markdown_line(
    *,
    marked_value: float,
    cost: float,
    n_marked: int,
    n_unmarked: int,
) -> str:
    """Speak scan-marked holdings beside cost when any sleeve print exists.

    tradermonty kanchi evaluation_coverage: a mixed book is not a complete
    mark. Cost stays named so cash + scan MV cannot be read as fill basis.
    """
    if n_marked <= 0:
        return f"- **Holdings (cost basis):** €{cost:,.2f}"
    line = (
        f"- **Holdings (scan marks):** €{marked_value:,.2f}"
        f" · cost €{cost:,.2f}"
    )
    if n_unmarked > 0:
        total = n_marked + n_unmarked
        line += f" · {n_marked}/{total} marked · {n_unmarked} unmarked"
    return line


def _widget_live_rr_spoken(
    holdings: dict,
    avg: dict,
    marks: dict,
) -> str:
    """Book remaining live RR names for marked lots, market-value order."""
    from openbb_backend.desk import widget_holding_live_rr_bit

    rows: list[dict[str, Any]] = []
    for symbol, qty in holdings.items():
        if not long_only_quantity_ok(qty):
            continue
        buy_raw = avg.get(symbol)
        if not fill_price_ok(buy_raw):
            continue
        last = _chart_scan_mark(symbol, marks)
        if last is None:
            continue
        buy = float(buy_raw)
        q = float(qty)
        basis = round(q * buy, 2)
        mv = round(q * last, 2)
        unreal_pct = ((mv - basis) / basis) * 100 if basis else None
        bit = widget_holding_live_rr_bit(
            symbol=symbol, marked=True, unrealized_pct=unreal_pct
        )
        if not bit:
            continue
        rows.append(
            {
                "symbol": str(symbol),
                "market_value": mv,
                "live_rr": bit,
            }
        )
    if not rows:
        return ""
    rows.sort(key=holdings_market_value_sort_key)
    return " · ".join(f"{row['symbol']} · {row['live_rr']}" for row in rows)


def _widget_live_rr_markdown_line(
    holdings: dict,
    avg: dict,
    marks: dict,
) -> str:
    """Speak Book remaining live RR on the Workspace portfolio summary.

    Paper Holdings already prints ``live RR thin`` for marked lots while
    ``/portfolio_markdown`` still stamped scan MV without that band.
    Unmarked lots stay silent. Empty / cost-only books stay quiet.
    Display only; not a gate.
    """
    spoken = _widget_live_rr_spoken(holdings, avg, marks)
    if not spoken:
        return ""
    return f"- **Live RR:** {spoken}\n"


def _widget_live_rr_line(
    *, account: object = "", data_dir: Path | None = None
) -> str:
    """Book remaining live RR line for a Workspace ledger.

    Mode A uses the named book. Scan marks stay on the shared archive.
    Opportunities stay on the shared host book. Missing or damaged
    ledgers stay quiet. Display only.
    """
    from stock_checker.paper_accounts import ledger_dir

    root = data_dir if data_dir is not None else DATA_DIR
    aid = _normalize_widget_account(account)
    if root == DATA_DIR and _widget_unusable_ledger_label(aid):
        return ""
    ledger = ledger_dir(root, aid)
    portfolio = _load_json(ledger / "portfolio.json", {})
    if not isinstance(portfolio, dict):
        return ""
    holdings = portfolio.get("holdings") or {}
    avg = portfolio.get("avg_buy_price") or {}
    if not isinstance(holdings, dict) or not isinstance(avg, dict):
        return ""
    return _widget_live_rr_spoken(holdings, avg, _widget_scan_marks(root))


def _widget_live_rr_sentinel_label(account: object = "") -> str | None:
    """Fills-table Live RR sentinel. Unmarked / cost-only books stay quiet."""
    line = _widget_live_rr_line(account=account)
    if not line:
        return None
    return f"Live RR · {line}"


def _widget_live_rr_health(account: object = "") -> dict[str, Any]:
    """Book remaining live RR for ``/health`` (markdown / table peer).

    Paper Holdings and ``/portfolio_markdown`` already print ``live RR thin``
    while Workspace liveness still returned ``ok: true`` without that band.
    Unmarked / cost-only / missing ledgers stay quiet. Mode A uses that
    ledger. Display only; not a gate.
    """
    line = _widget_live_rr_line(account=account)
    if not line:
        return {"live_rr": "", "live_rr_ready": False}
    return {"live_rr": line, "live_rr_ready": True}


def _with_table_live_rr_row(
    out: List[Dict], *, row_fn, account: object = ""
) -> List[Dict]:
    """Speak Book remaining live RR on the fills table.

    Paper Holdings already prints ``live RR thin`` while Recent Paper
    Trades still listed those names without that band. Fill rows stay
    ledger history. Honesty sentinels still prepend after this row so
    they stay first. Display only.
    """
    label = _widget_live_rr_sentinel_label(account)
    if not label:
        return out
    return [row_fn(label), *out]


def _widget_ledger_file_status(account_id: str) -> str:
    """Widget ledger ``portfolio.json`` status: ``ok`` / ``missing`` / ``damaged``.

    Reads the resolved book path (named ``accounts/<id>/`` **or** legacy root).
    Race-board ``account_ledger_status(\"\")`` still returns ``ok`` for named-shell
    math — OpenBB widgets must not inherit that silence when root is corrupt.
    Display only; not a gate.
    """
    from stock_checker.paper_accounts import _portfolio_file_status

    return _portfolio_file_status(_widget_ledger_dir(account_id) / "portfolio.json")


def _widget_unusable_ledger_label(account_id: str) -> str | None:
    """Speak label for unusable widget books (named **or** legacy), else ``None``.

    xang1234 #885 prior-volume epoch fence adapted: do not publish a quiet
    empty holdings/trades table when the ledger epoch is unusable
    (absent/corrupt) — that silent ``[]`` looks like a calm empty book.
    Desk pin already speaks legacy root via ``_portfolio_file_status``.
    Display only; not a gate.
    """
    st = _widget_ledger_file_status(account_id)
    if st == "missing":
        return "missing ledger"
    if st == "damaged":
        return "damaged ledger"
    return None


def _widget_trades_file_status(account_id: str) -> str:
    """Widget ``trades.jsonl`` status: ``ok`` / ``thin`` / ``missing`` / ``damaged``.

    ``thin`` (some good rows + dropped junk) keeps usable fills but must not
    look like a clean ledger — desk ``build_ledger_health`` already warns.
    ``malformed`` / ``unreadable`` → ``damaged``. An empty but present file is
    genuine zero fills (``ok``). Display only; not a gate.
    """
    path = _widget_ledger_dir(account_id) / "trades.jsonl"
    _rows, meta = load_jsonl_checked(path)
    state = str(meta.get("state") or "missing")
    if state == "missing":
        return "missing"
    if state in ("malformed", "unreadable"):
        return "damaged"
    if state == "thin":
        return "thin"
    return "ok"


def _widget_trades_thin_bad_lines(account_id: str) -> int:
    """Dropped junk line count when the fills shard is ``thin``, else ``0``.

    tradermonty #700/#655: refuse bool so ``True`` cannot invent ``1 bad line``.
    Display only; not a gate.
    """
    from stock_checker.technical_indicators import coerce_nonneg_int

    if _widget_trades_file_status(account_id) != "thin":
        return 0
    _rows, meta = load_jsonl_checked(
        _widget_ledger_dir(account_id) / "trades.jsonl"
    )
    n = coerce_nonneg_int(meta.get("bad"))
    return int(n) if n is not None else 0


def _widget_trades_logged_label(account_id: str, n_trades: int) -> str:
    """``Trades logged`` cell: absolute count, or missing/damaged/thin honesty.

    Thin keeps usable fills (not a sentinel wipe) but names dropped junk so a
    partial shard cannot look like a clean ``N`` book (desk ledger-thin peer).
    Display only; not a gate.
    """
    bad_label = _widget_unusable_trades_label(account_id)
    if bad_label:
        return bad_label
    if _widget_trades_file_status(account_id) == "thin":
        bad = _widget_trades_thin_bad_lines(account_id)
        line_word = "line" if bad == 1 else "lines"
        return f"{n_trades} · thin · {bad} bad {line_word}"
    return str(n_trades)


def _widget_unusable_trades_label(account_id: str) -> str | None:
    """Speak when the fills shard alone is unusable (portfolio may still be ok).

    xang1234 #885 + portfolio AI + tradermonty #411: quiet ``[]`` / ``Trades
    logged: 0`` / calm ``€0.00`` realized when ``trades.jsonl`` is absent or
    wholly corrupt looks like a never-traded book. Desk ``build_ledger_health``
    already names the shard; OpenBB trades widgets must not stay silent.
    Portfolio-level ``missing|damaged ledger`` still wins when the book itself
    is unusable. ``thin`` is usable-but-warn (not unusable) — see
    ``_widget_trades_logged_label`` / ``_widget_trades_thin_label``. Display
    only; not a gate.
    """
    st = _widget_trades_file_status(account_id)
    if st == "missing":
        return "missing trades"
    if st == "damaged":
        return "damaged trades"
    return None


def _widget_trades_thin_label(account_id: str) -> str | None:
    """Warn label when the fills shard is partial (``thin``).

    xang1234 #885 + portfolio AI: markdown/health already speak thin, but a
    Workspace ``/trades_table`` that only lists clean fills looks like a
    clean book. Prepend this as a ``fill_ok=False`` sentinel (usable rows
    stay) so the table itself refuses quiet-clean publish. Display only;
    not a gate.
    """
    if _widget_trades_file_status(account_id) != "thin":
        return None
    bad = _widget_trades_thin_bad_lines(account_id)
    line_word = "line" if bad == 1 else "lines"
    return f"thin trades · {bad} bad {line_word}"


def _widget_holdings_skipped_count(account_id: str) -> int:
    """Ghost open-lot count when the book is readable, else ``0``.

    Missing/damaged ledger already speaks via ``ledger_status`` — do not invent
    skipped lots from ``_load_json``→``{}``. Display only; not a gate.
    """
    if _widget_ledger_file_status(account_id) != "ok":
        return 0
    portfolio = _load_json(
        _widget_ledger_dir(account_id) / "portfolio.json", {}
    )
    if not isinstance(portfolio, dict):
        return 0
    holdings = portfolio.get("holdings") or {}
    if not isinstance(holdings, dict):
        holdings = {}
    avg = portfolio.get("avg_buy_price") or {}
    if not isinstance(avg, dict):
        avg = {}
    return count_skipped_holdings(holdings, avg)


def _widget_holdings_status(account_id: str) -> str:
    """Widget holdings honesty: ``ok`` / ``thin`` / ``missing`` / ``damaged``.

    Peer of ``trades_status``: markdown/table already speak
    ``N · K skipped · hot|quiet · P%``, but ``/health`` with only
    ``ledger_status=ok`` hid null-qty ghosts. ``thin`` = usable book with
    ≥1 skipped claim. Display only; not a gate.
    """
    st = _widget_ledger_file_status(account_id)
    if st != "ok":
        return st
    if _widget_holdings_skipped_count(account_id) > 0:
        return "thin"
    return "ok"


def _widget_holdings_skipped_label(
    n_skipped: int, n_usable: int = 0
) -> str | None:
    """Warn label when some holding claims are unreadable.

    Peer of ``thin trades · K bad line(s)``: usable rows stay, but the table
    must not look clean. Speaks ownership ``· hot|quiet · P%`` +
    ``· vs N usable · [strong|thin] · P%`` + lean / share Δ / Δ lead /
    size / named sides so absolute K alone cannot hide whether ghosts own
    most of the claim set or usable remainder (markdown / ``/health``
    honesty peer — Debate widget cascade). Display only; not a gate.
    """
    from stock_checker.technical_indicators import coerce_nonneg_int

    n = coerce_nonneg_int(n_skipped)
    if n is None or n <= 0:
        return None
    usable = coerce_nonneg_int(n_usable)
    u = int(usable) if usable is not None else 0
    lot_word = "lot" if n == 1 else "lots"
    return (
        f"skipped holdings · {n} unreadable {lot_word}"
        f"{skipped_holdings_share_suffix(n, u)}"
        f"{skipped_holdings_vs_usable_cascade_suffix(n, u)}"
    )


def _widget_thin_shards_label(account_id: str) -> str | None:
    """Dual vs sole thin-shards bit for OpenBB table sentinels.

    Markdown/health already speak ``Ledger shards:`` / ``thin_shards``, but a
    Workspace holdings table that only shows ``skipped holdings · …`` (or a
    trades table that only shows ``thin trades · …``) hides whether the *other*
    shard is also partial — and a clean opposite table looks calm when sole
    thin sits on the sibling widget. Same mood bit as ``/health`` (xang1234
    #885 refuse-quiet-clean-publish + portfolio AI speak-both-sides). Display
    only; not a gate.
    """
    bit, *_rest = ledger_thin_shards_bit(
        _widget_trades_file_status(account_id),
        _widget_holdings_status(account_id),
    )
    return bit or None


def _widget_ai_unreachable_label() -> str | None:
    """Warn label when last-known LLM is unreachable (FinRobot peer).

    Markdown / health / Charts / opportunities already speak; a Workspace
    ``/portfolio_table`` or ``/trades_table`` that only lists clean lots/fills
    looks calm while Ops already named a dead Ollama. Same glance line as
    ``/health`` ``ai`` (shared host memory — Mode A ``?account=`` does not
    fork; ``ai_mode=off`` quiet). Display only; not a gate / not a live probe.
    """
    h = _widget_ai_health(DATA_DIR)
    unreachable = str(h.get("llm_unreachable") or "").strip()
    last_timeout = str(h.get("llm_last_timeout") or "").strip()
    if not unreachable and not last_timeout:
        return None
    line = str(h.get("ai") or "").strip()
    return line or None


def _widget_laya_health(data_dir: Path) -> dict[str, Any]:
    """Desk LAYA glance for ``/health`` / markdown (advisory peer).

    Shared host ``DATA_DIR`` (not Mode A ``?account=``). Off still speaks
    ``off · no LAYA/JEV URL`` so Workspace cannot look like Ollama Debate
    is the only advisory while Overview already named LAYA. Pass the
    archive scan clock so Workspace LAYA matches desk Overview. Without
    ``scan_time``, cash clash stays silent. A missing or bool scan clock
    does not invent a cash clash. Display only; not a gate / not a live
    probe. Liveness ``ok`` is unchanged.
    """
    scan_time = _widget_archive_scan_clock(data_dir)
    glance = build_laya_glance(data_dir, scan_time=scan_time or None)
    if not glance.get("ready"):
        return {"laya": "", "laya_tone": "", "laya_advisory": False}
    return {
        "laya": str(glance.get("line") or "").strip(),
        "laya_tone": str(glance.get("tone") or ""),
        "laya_advisory": bool(glance.get("advisory")),
    }


def _widget_learn_glance(
    *, account: object = "", data_dir: Path | None = None
) -> dict[str, Any]:
    """Desk Learn glance for OpenBB markdown, tables, and ``/health``.

    Overview / Charts already name leftover after fees. Mode A uses the
    named ledger on portfolio widgets; opportunities stay on the shared
    host book. Scan marks stay on the shared archive. Missing or damaged
    ledgers stay quiet. Display only.
    """
    from stock_checker.book_learn import build_book_learn_from_open_book
    from stock_checker.paper_accounts import ledger_dir
    from openbb_backend.charts import _load_opportunities
    from openbb_backend.desk import _prices_from_scan

    quiet = {
        "ready": False,
        "line": "",
        "tone": "",
    }
    root = data_dir if data_dir is not None else DATA_DIR
    aid = _normalize_widget_account(account)
    if root == DATA_DIR and _widget_unusable_ledger_label(aid):
        return quiet
    ledger = ledger_dir(root, aid)
    portfolio = _load_json(ledger / "portfolio.json", {})
    if not isinstance(portfolio, dict):
        portfolio = {}
    trades, _meta = load_jsonl_checked(ledger / "trades.jsonl")
    holdings = portfolio.get("holdings") or {}
    avg = portfolio.get("avg_buy_price") or {}
    opp, _pin = _load_opportunities(root)
    glance = build_book_learn_from_open_book(
        trades,
        cash=_coerce_desk_cash(portfolio.get("cash")),
        initial=_coerce_desk_cash(portfolio.get("initial_cash")),
        holdings=holdings if isinstance(holdings, dict) else {},
        avg_buy=avg if isinstance(avg, dict) else {},
        marks=_prices_from_scan(opp if isinstance(opp, dict) else {}),
    )
    if not glance.get("ready"):
        return quiet
    return glance


def _widget_learn_line(
    *, account: object = "", data_dir: Path | None = None
) -> str:
    """Desk Learn glance line for OpenBB markdown, tables, and ``/health``."""
    glance = _widget_learn_glance(account=account, data_dir=data_dir)
    if not glance.get("ready"):
        return ""
    return str(glance.get("line") or "").strip()


def _widget_learn_health(account: object = "") -> dict[str, Any]:
    """Desk Learn glance for ``/health`` (markdown / table peer).

    ``ok: true`` must not hide leftover after fees that Overview already
    named. Empty books stay quiet. Mode A uses that ledger. Display only.
    """
    glance = _widget_learn_glance(account=account)
    if not glance.get("ready"):
        return {"learn": "", "learn_tone": "", "learn_ready": False}
    return {
        "learn": str(glance.get("line") or "").strip(),
        "learn_tone": str(glance.get("tone") or ""),
        "learn_ready": True,
    }


def _widget_learn_sentinel_label(account: object = "") -> str | None:
    """Holdings/fills Learn sentinel. Empty books stay quiet."""
    line = _widget_learn_line(account=account)
    if not line:
        return None
    return f"Learn · {line}"


def _with_table_learn_row(
    out: List[Dict], *, row_fn, account: object = ""
) -> List[Dict]:
    """Speak leftover after fees on a holdings/fills table.

    Markdown already names ``Learn:``. A calm Workspace table must not
    hide that lesson. Honesty sentinels (thin shards, skipped lots, LAYA)
    still prepend after this row so they stay first. Display only.
    """
    label = _widget_learn_sentinel_label(account)
    if not label:
        return out
    return [row_fn(label), *out]


def _widget_postmortem_glance(
    *, account: object = "", data_dir: Path | None = None
) -> dict[str, Any]:
    """Desk last-exit glance for OpenBB markdown, tables, and ``/health``.

    Overview / Book / Charts already name the newest closed round. Mode A
    uses the named ledger on portfolio widgets; opportunities stay on the
    shared host book. Missing or damaged ledgers stay quiet. A bool sell
    stamp stays silent. Display only.
    """
    from stock_checker.paper_accounts import ledger_dir
    from stock_checker.trade_postmortem import DEFAULT_LIMIT as POSTMORTEM_LIMIT
    from stock_checker.trade_postmortem import closed_rounds
    from openbb_backend.desk import build_postmortem_glance

    quiet = {
        "ready": False,
        "line": "",
        "tone": "",
    }
    root = data_dir if data_dir is not None else DATA_DIR
    aid = _normalize_widget_account(account)
    if root == DATA_DIR and _widget_unusable_ledger_label(aid):
        return quiet
    ledger = ledger_dir(root, aid)
    trades, _meta = load_jsonl_checked(ledger / "trades.jsonl")
    glance = build_postmortem_glance(closed_rounds(trades, limit=POSTMORTEM_LIMIT))
    if not glance.get("ready"):
        return quiet
    return glance


def _widget_postmortem_line(
    *, account: object = "", data_dir: Path | None = None
) -> str:
    """Desk last-exit glance line for OpenBB markdown, tables, and ``/health``."""
    glance = _widget_postmortem_glance(account=account, data_dir=data_dir)
    if not glance.get("ready"):
        return ""
    return str(glance.get("line") or "").strip()


def _widget_postmortem_health(account: object = "") -> dict[str, Any]:
    """Desk last-exit glance for ``/health`` (markdown / table peer).

    ``ok: true`` must not hide the newest closed round that Overview already
    named. Buy-only books stay quiet. Mode A uses that ledger. Display only.
    """
    glance = _widget_postmortem_glance(account=account)
    if not glance.get("ready"):
        return {
            "last_exit": "",
            "last_exit_tone": "",
            "last_exit_ready": False,
        }
    return {
        "last_exit": str(glance.get("line") or "").strip(),
        "last_exit_tone": str(glance.get("tone") or ""),
        "last_exit_ready": True,
    }


def _widget_postmortem_sentinel_label(account: object = "") -> str | None:
    """Holdings/fills last-exit sentinel. Buy-only books stay quiet."""
    line = _widget_postmortem_line(account=account)
    if not line:
        return None
    return line


def _with_table_postmortem_row(
    out: List[Dict], *, row_fn, account: object = ""
) -> List[Dict]:
    """Speak the newest closed round on a holdings/fills table.

    Markdown already names ``Last exit:``. A calm Workspace table must not
    hide that round. Call after the Learn row so last-exit sits above
    leftover, matching Overview. Honesty sentinels still prepend after
    this row so they stay first. Display only.
    """
    label = _widget_postmortem_sentinel_label(account)
    if not label:
        return out
    return [row_fn(label), *out]


def _widget_laya_label(
    *, warn_only: bool = False, data_dir: Path | None = None
) -> str | None:
    """Desk LAYA glance line for OpenBB markdown widgets.

    Tables (`warn_only=True`) speak only when advisory is on so a friends
    desk with LAYA off stays a calm holdings/fills table, while house
    advisory-on cannot hide behind Debate-only AI. Markdown /health still
    speak ``off · no LAYA/JEV URL``. Shared host glance — Mode A
    ``?account=`` does not fork.
    """
    root = data_dir if data_dir is not None else DATA_DIR
    health = _widget_laya_health(root)
    if warn_only and not health.get("laya_advisory"):
        return None
    line = str(health.get("laya") or "").strip()
    return line or None


def _widget_debate_label(
    *, warn_only: bool = False, data_dir: Path | None = None
) -> str | None:
    """Desk Debate glance line for OpenBB widgets (FinRobot peer).

    Health / opportunities already speak ``Debate:``; a calm
    ``/portfolio_markdown`` or holdings/fills table must not hide dead-LLM
    unavailable ownership that desk Ideas already named. Shared host
    memory — Mode A ``?account=`` does not fork. Empty ring quiet.
    ``warn_only=True`` (tables) speaks only when the line names
    ``unavailable`` (or structured ``debate_unavailable`` > 0) so calm
    BUY/HOLD/SELL counts do not clutter every holdings refresh (AI
    unreachable sentinel peer).

    When unavailable already spoke, also append lean / share Δ / lean vs Δ /
    Δ lead / Δ lead size / named sides from structured ``/health`` cascade
    meta so a clipped 96-char glance alone cannot hide ownership that host
    ``openbb_health_honesty`` already speaks (FinRobot / portfolio AI /
    xang1234 claim honesty). Display only; not a gate / not a live probe.
    """
    from stock_checker.openbb_health_honesty import append_debate_honesty_cascade

    root = data_dir if data_dir is not None else DATA_DIR
    h = _widget_debate_health(root)
    line = str(h.get("debate") or "").strip()
    n_unavail = h.get("debate_unavailable")
    try:
        n_unavail_i = (
            0
            if isinstance(n_unavail, bool) or n_unavail is None
            else int(n_unavail)
        )
    except (TypeError, ValueError):
        n_unavail_i = 0
    if n_unavail_i < 0:
        n_unavail_i = 0
    if not line and n_unavail_i <= 0:
        return None
    unavailable = n_unavail_i > 0 or "unavailable" in line.lower()
    if warn_only and not unavailable:
        return None
    if not line:
        line = f"{n_unavail_i} unavailable"
    if unavailable:
        return append_debate_honesty_cascade(line, h) or None
    return line


def _widget_realized_sell_counts(account_id: object = "") -> tuple[int, int] | None:
    """``(n_sells, n_readable)`` when the fills shard is usable; else ``None``.

    Missing/damaged trades stay on ``trades_status`` (not invent calm zero
    closes). Bool refuse lives in callers via ``_curve_signed``. Display
    only; not a gate.
    """
    if _widget_unusable_trades_label(account_id):
        return None
    sells = [
        t
        for t in _load_trades(5000, account=account_id)
        if isinstance(t, dict) and str(t.get("type") or "").upper() == "SELL"
    ]
    readable = sum(
        1 for t in sells if _curve_signed(t.get("profit_loss")) is not None
    )
    return len(sells), readable


def _widget_realized_thin_label(account_id: object = "") -> str | None:
    """Warn when some sell P&Ls are unreadable (tradermonty / portfolio AI).

    ``/portfolio_markdown`` already speaks ``€N · thin · K unreadable · …``
    (+ lean / share Δ / Δ lead cascade); a calm ``/portfolio_table`` or
    ``/trades_table`` must not hide incomplete close evidence **or** the
    ownership cascade host ``openbb_health_honesty`` already speaks (Debate
    ``append_debate_honesty_cascade`` / Positions skipped-vs-usable peer).
    Mode A ``?account=`` uses that ledger's trades. Missing/damaged trades
    shard stays quiet here (dedicated missing/damaged sentinels). All-
    readable / no sells / all-unreadable silent (caller paths cover those).
    Display only; not a gate.
    """
    from stock_checker.openbb_health_honesty import append_realized_honesty_cascade

    h = _widget_realized_health(account_id)
    if str(h.get("realized_status") or "").strip().casefold() != "thin":
        return None
    line = str(h.get("realized") or "").strip()
    if not line:
        return None
    # Desk suffix is already the full cascade — do not 240-clip it.
    return append_realized_honesty_cascade(line, h, clip_n=None) or None


def _widget_realized_health(account_id: object = "") -> dict[str, Any]:
    """Speak realized close-evidence status on ``/health`` (markdown/table peer).

    ``ok: true`` + calm ledger fields must not hide incomplete sell P&Ls that
    Overview / ``/portfolio_markdown`` / table sentinels already name
    (tradermonty short-income unresolved + portfolio AI speak-both-sides +
    xang1234 claim honesty). Missing/damaged trades stay on ``trades_status``.
    All-readable / no sells → ``realized_status=ok`` (quiet line). Partial →
    ``thin`` + spoken bit + share cascade meta (incl. named
    ``unreadable|readable`` Δ lead size sides — Debate peer; anonymous
    louder/quieter ≠ sleeve labels). All-unreadable → ``n/a``.
    Mode A ``?account=`` uses that ledger. Display only; not a gate.
    """
    quiet: dict[str, Any] = {
        "realized_status": "ok",
        "realized": "",
        "realized_sells": 0,
        "realized_readable": 0,
        "realized_unreadable": 0,
        "realized_unreadable_share_pct": None,
        "realized_unreadable_share_severity": "",
        "realized_readable_share_pct": None,
        "realized_readable_share_severity": "",
        "realized_unreadable_vs_readable_lean": "",
        "realized_unreadable_vs_readable_lean_warn": False,
        "realized_unreadable_vs_readable_delta_pp": None,
        "realized_unreadable_vs_readable_delta_severity": "",
        "realized_unreadable_vs_readable_lean_vs_delta": "",
        "realized_unreadable_vs_readable_lean_vs_delta_warn": False,
        "realized_unreadable_vs_readable_delta_lead": "",
        "realized_unreadable_vs_readable_delta_lead_size": None,
        "realized_unreadable_vs_readable_delta_lead_size_louder_pct": None,
        "realized_unreadable_vs_readable_delta_lead_size_quieter_pct": None,
        "realized_unreadable_vs_readable_delta_lead_size_sides": "",
    }
    counts = _widget_realized_sell_counts(account_id)
    if counts is None:
        return quiet
    n_sells, readable = counts
    quiet["realized_sells"] = n_sells
    quiet["realized_readable"] = readable
    quiet["realized_unreadable"] = max(0, n_sells - readable)
    if n_sells <= 0:
        return quiet
    if readable <= 0:
        quiet["realized_status"] = "n/a"
        quiet["realized"] = "n/a"
        return quiet
    sfx = realized_unreadable_suffix(n_sells, readable)
    if not sfx:
        return quiet
    share_pct, share_sev, _share_warn = realized_unreadable_share(n_sells, readable)
    _rn, read_pct, read_sev, _read_warn = realized_unreadable_readable_share(
        n_sells, readable
    )
    lean, lean_warn = realized_unreadable_vs_readable_lean(share_sev, read_sev)
    (
        delta_pp,
        delta_sev,
        lean_vs_delta,
        lean_vs_delta_warn,
    ) = realized_unreadable_vs_readable_delta(
        share_pct, read_pct, lean_bit=lean
    )
    delta_lead = realized_unreadable_vs_readable_delta_lead(
        delta_pp, delta_sev, lean_vs_delta=lean_vs_delta
    )
    size, louder_pct, quieter_pct = (
        realized_unreadable_vs_readable_delta_lead_size(
            share_pct, read_pct, delta_lead=delta_lead
        )
    )
    sides = realized_unreadable_vs_readable_delta_lead_size_sides(
        share_pct, read_pct, delta_lead=delta_lead
    )
    return {
        "realized_status": "thin",
        "realized": ("realized" + sfx).strip(),
        "realized_sells": n_sells,
        "realized_readable": readable,
        "realized_unreadable": n_sells - readable,
        "realized_unreadable_share_pct": share_pct,
        "realized_unreadable_share_severity": share_sev,
        "realized_readable_share_pct": read_pct,
        "realized_readable_share_severity": read_sev,
        "realized_unreadable_vs_readable_lean": lean,
        "realized_unreadable_vs_readable_lean_warn": lean_warn,
        "realized_unreadable_vs_readable_delta_pp": delta_pp,
        "realized_unreadable_vs_readable_delta_severity": delta_sev,
        "realized_unreadable_vs_readable_lean_vs_delta": lean_vs_delta,
        "realized_unreadable_vs_readable_lean_vs_delta_warn": lean_vs_delta_warn,
        "realized_unreadable_vs_readable_delta_lead": delta_lead,
        "realized_unreadable_vs_readable_delta_lead_size": size,
        "realized_unreadable_vs_readable_delta_lead_size_louder_pct": louder_pct,
        "realized_unreadable_vs_readable_delta_lead_size_quieter_pct": quieter_pct,
        "realized_unreadable_vs_readable_delta_lead_size_sides": sides,
    }


def _widget_positions_label(n_pos: int, n_skipped: int) -> str:
    """``Positions`` cell: ``N`` or ``N · K skipped · … · lean · Δ …``.

    Desk Overview Positions strip stays absolute+share+vs usable (lean under
    ledger fold). OpenBB markdown has no fold — append the same cascade
    ``/health`` honesty already speaks (skipped-holdings table peer).
    """
    base = positions_with_skipped_label(n_pos, n_skipped)
    if n_skipped <= 0:
        return base
    return base + skipped_holdings_vs_usable_cascade_suffix(n_skipped, n_pos)


def _widget_portfolio_sentinel_row(symbol: str) -> Dict:
    """Single unusable/warn row for OpenBB portfolio table widgets."""
    return {
        "symbol": symbol,
        "quantity": None,
        "avg_buy_price": None,
        "cost_basis": None,
        "last": None,
        "market_value": None,
        "unrealized": None,
        "live_rr": None,
    }


def _widget_trades_sentinel_row(symbol: str) -> Dict:
    """Single unusable/warn row for OpenBB trades table widgets."""
    return {
        "timestamp": None,
        "session_ny": None,
        "type": "—",
        "symbol": symbol,
        "quantity": None,
        "price": None,
        "commission": None,
        "profit_loss": None,
        "fill_ok": False,
    }


def _prepend_table_host_sentinels(out: List[Dict], *, row_fn) -> List[Dict]:
    """Prepend last-known AI, unavailable Debate, and advisory-on LAYA.

    Holdings/fills tables already named a dead Ollama and unavailable
    Ideas; they must also name house LAYA advisory-on that Overview /
    ``/health`` already speak. Off stays quiet on tables (markdown still
    names no URL). Display only; not a gate.
    """
    ai_label = _widget_ai_unreachable_label()
    if ai_label:
        out = [row_fn(ai_label), *out]
    debate_label = _widget_debate_label(warn_only=True)
    if debate_label:
        out = [row_fn(debate_label), *out]
    laya_label = _widget_laya_label(warn_only=True)
    if laya_label:
        out = [row_fn(laya_label), *out]
    return out


def _load_trades(
    limit: object = DEFAULT_OPENBB_TRADES_LIMIT,
    *,
    account: object = "",
) -> List[Dict]:
    lim = _coerce_trades_limit(limit)
    ledger = _widget_ledger_dir(account)
    rows, _meta = load_jsonl_checked(ledger / "trades.jsonl")
    return rows[-lim:]


@app.get("/")
def root(request: Request):
    """Browser home is the desk. Widget discovery stays on /widgets.json.

    Mode A / FinRobot task-ownership: keep ``?account=`` (full query) so a
    shared-host bookmark ``/?account=anna`` cannot bounce to legacy ``/desk``.
    """
    q = request.url.query
    url = f"/desk?{q}" if q else "/desk"
    return RedirectResponse(url=url, status_code=302)


@app.get("/desk/api")
def paper_desk_api(account: str = Query(default="")):
    """Same desk snapshot as JSON for scripts / friends tooling.

    Speaks Book remaining live RR (``live_rr`` / ``live_rr_ready``) so
    ``/health`` cannot print ``live RR thin`` beside a silent desk snapshot.
    Overview ``/desk`` speaks that same snapshot line.
    Book ``/desk/book`` speaks that same snapshot line.
    Ideas ``/desk/ideas`` speaks that same snapshot line.
    Ops ``/desk/ops`` speaks that same snapshot line.
    Breadth ``/desk/breadth`` speaks that same snapshot line.
    Today's UTC scan-log ``/desk/scan-log/{day}`` speaks that same snapshot line.
    Older UTC scan-log days stay scan-state.
    """
    from stock_checker.paper_accounts import AccountIdError, normalize_account_id

    try:
        account_id = normalize_account_id(account)
    except AccountIdError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return load_desk_snapshot(DATA_DIR, account=account_id)


@app.get("/desk/api/leaderboard")
def paper_desk_leaderboard():
    """Offline Mode A leaderboard (cost-basis equity; fees shown).

    Speaks Book remaining live RR on each ready row so ``/desk/api`` cannot
    print ``live RR thin`` beside a silent race board. Missing / damaged /
    unmarked / cost-only books stay quiet.
    """
    from stock_checker.paper_accounts import (
        build_leaderboard,
        leaderboard_missing_share,
        shared_desk_pin,
    )

    from openbb_backend.desk import attach_leaderboard_live_rr

    rows = attach_leaderboard_live_rr(build_leaderboard(DATA_DIR), DATA_DIR)
    return {
        "rows": rows,
        "missing": leaderboard_missing_share(rows),
        "shared_desk": shared_desk_pin(DATA_DIR),
    }


@app.get("/desk/api/config")
def desk_config_get(request: Request):
    """Editable trader knobs (no secrets)."""
    from stock_checker.ops_audit import (
        format_last_ops_action_bit,
        last_ops_action,
        ops_changed_impact_warn,
        ops_outcome_vs_file_clash,
        ops_outcome_vs_file_warn,
        ops_save_scope_warn,
        trader_config_mtime_utc,
    )
    from stock_checker.paper_accounts import ops_shared_ownership
    from stock_checker.trader_config import config_precedence_status, load_trader_config

    cfg = load_trader_config(DATA_DIR)
    prec = config_precedence_status(DATA_DIR)
    last_save = last_ops_action(DATA_DIR, kind="config")
    cfg_mtime = trader_config_mtime_utc(DATA_DIR)
    # FinRobot task-ownership adapted: open ?account= ≠ Ops mutation scope.
    view_id = _desk_account_id(request)
    ops_own = ops_shared_ownership(viewing=view_id)
    return {
        **cfg,
        "source": str(prec.get("source") or "env"),
        "precedence": prec.get("line") or "",
        "precedence_tone": prec.get("tone") or "env",
        "precedence_meter": prec.get("meter") or "",
        "precedence_lead": prec.get("lead") or "",
        "precedence_lead_share": prec.get("lead_share") or "",
        "precedence_lead_margin": prec.get("lead_margin") or "",
        "precedence_lead_sides": prec.get("lead_sides") or "",
        "precedence_lead_sides_share": prec.get("lead_sides_share") or "",
        "precedence_lead_sides_share_delta": prec.get("lead_sides_share_delta")
        or "",
        "precedence_lead_sides_share_vs_delta": prec.get(
            "lead_sides_share_vs_delta"
        )
        or "",
        "file_freshness": prec.get("file_freshness") or "",
        "file_age_label": prec.get("file_age_label") or "",
        "file_age_bit": prec.get("file_age_bit") or "",
        "overrides": list(prec.get("overrides") or []),
        "confirms": list(prec.get("confirms") or []),
        "env_fallbacks": list(prec.get("env_fallbacks") or []),
        "last_ops_action": format_last_ops_action_bit(
            last_save, config_mtime=cfg_mtime, viewing=view_id
        ),
        "last_ops_action_id": str((last_save or {}).get("action_id") or ""),
        "last_ops_outcome": str((last_save or {}).get("outcome") or ""),
        "last_ops_file_clash_warn": ops_outcome_vs_file_warn(
            ops_outcome_vs_file_clash(last_save, config_mtime=cfg_mtime)
        ),
        "last_ops_impact_warn": ops_changed_impact_warn(last_save),
        "last_ops_scope_warn": ops_save_scope_warn(
            last_save, viewing=view_id
        ),
        "ops_shared_ownership": ops_own,
        "ops_shared_ownership_bit": str(ops_own.get("bit") or ""),
        "ops_shared_ownership_warn": bool(ops_own.get("warn")),
        "note": (
            "Saved Ops row wins over compose/env for keys present in "
            "data/trader_config.json; intelligent-trader hot-reloads each loop. "
            "Config saves audit-before-act (requested row before write). "
            "Mode A: Ops knobs stay shared — open ?account= does not own Save."
        ),
    }


@app.put("/desk/api/config")
async def desk_config_put(
    request: Request,
    dry_run: bool = Query(
        False,
        description="Preview Save impact only (no audit / disk write)",
    ),
):
    """Update trader knobs from Ops. Never accepts API keys.

    xang1234 #613/#628: audit ``requested`` before the file write; block
    the mutation when that audit commit fails so a silent change cannot
    land without a record of intent.

    ``dry_run=1`` (xang1234 #636 confirm-first): return changed / severity /
    confirm copy without writing — Ops asks once before a hot Save.
    """
    from stock_checker.ops_audit import (
        audited_ops_action,
        ops_save_audit_stamp_bit,
        ops_save_body_detail,
        record_ops_skipped,
    )
    from stock_checker.trader_config import (
        ALLOWED_AI_MODES,
        config_changed_impact_severity,
        config_changed_impact_warn,
        config_save_open_cash_venues,
        format_config_changed_bit,
        format_config_save_confirm,
        format_config_save_session_bit,
        save_trader_config,
        trader_config_changed_keys,
    )

    try:
        body = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="JSON body required") from exc
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="JSON object required")

    # Strip anything that looks like a secret.
    forbidden = {
        k
        for k in body
        if "key" in str(k).lower()
        or "token" in str(k).lower()
        or "secret" in str(k).lower()
        or "password" in str(k).lower()
    }
    if forbidden:
        raise HTTPException(status_code=400, detail="Secrets are not accepted here")

    mode = str(body.get("ai_mode", "")).strip().lower()
    if mode and mode not in ALLOWED_AI_MODES:
        raise HTTPException(
            status_code=400,
            detail=f"ai_mode must be one of: {', '.join(sorted(ALLOWED_AI_MODES))}",
        )

    changed = trader_config_changed_keys(DATA_DIR, body)
    impact = format_config_changed_bit(changed)
    severity = config_changed_impact_severity(changed)
    needs_confirm = config_changed_impact_warn(changed)
    # xang1234 #636 when-to-run: mid-session only matters for hot Saves.
    open_cash = config_save_open_cash_venues() if needs_confirm else []
    session_bit = format_config_save_session_bit(open_cash)
    confirm = format_config_save_confirm(changed, open_cash=open_cash)

    from stock_checker.paper_accounts import (
        ops_save_ownership_fail_bit,
        ops_save_ownership_hang_bit,
        ops_save_ownership_preview_bit,
        ops_save_ownership_skip_bit,
        ops_save_ownership_thin_bit,
        ops_save_ownership_toast_bit,
        ops_shared_ownership,
    )

    ops_own = ops_shared_ownership(viewing=_desk_account_id(request))
    ops_own_bit = str(ops_own.get("bit") or "ops shared")
    ops_own_warn = bool(ops_own.get("warn"))

    # xang1234 #636: preview impact before Run/Save — no audit noise on dry-run.
    # Dry-run speaks · preview (pin absolute; Save · agree; skip · skip) so
    # nothing-stamped is not mistaken for write/refuse (FinRobot + portfolio AI).
    if dry_run:
        preview_own = ops_save_ownership_preview_bit(ops_own) or ops_own_bit
        own_sfx = f" · {preview_own}" if preview_own else ""
        if confirm:
            note = f"{confirm}{own_sfx}"
        elif impact:
            note = f"Quiet Save ({impact}) — no confirm.{own_sfx}"
        else:
            note = f"No config changes — save would skip.{own_sfx}"
        return {
            "ok": True,
            "dry_run": True,
            "changed": changed,
            "changed_bit": impact,
            "changed_impact_severity": severity,
            "needs_confirm": needs_confirm,
            "confirm": confirm,
            "open_cash": open_cash,
            "session_bit": session_bit,
            "mid_session": bool(session_bit),
            "ops_scope": "shared",
            "ops_shared_ownership_bit": preview_own,
            "ops_shared_ownership_warn": ops_own_warn,
            "note": note,
        }

    # xang1234 #623: refuse before audit/write when Save would only skip;
    # record why so glance speaks ``skipped · skip`` (#599 skip-says-why;
    # toast · skip mood parity after pending · hang).
    # True→1 must not invent a one-key strip via sorted(body)[:True]
    # (_safe_detail changed-items peer — HTTP Save was still bare [:16]).
    # FinRobot task-ownership: stamp viewing + ops_scope on skipped too so
    # last-action glance cannot look like a per-ledger no-op refuse.
    if not changed:
        skip_detail = ops_save_body_detail(body)
        view_bit = ops_own.get("viewing")
        if view_bit:
            skip_detail["viewing"] = view_bit
        skip_detail["ops_scope"] = "shared"
        record_ops_skipped(
            DATA_DIR,
            kind="config",
            reason="no-op",
            detail=skip_detail,
        )
        # FinRobot + portfolio AI: refuse toast speaks · skip (audit already
        # stamps shared; bare "save skipped" hid ownership vs · preview/· agree).
        skip_own = ops_save_ownership_skip_bit(ops_own) or ops_own_bit
        skip_msg = "No config changes — save skipped"
        if skip_own:
            skip_msg = f"{skip_msg} · {skip_own}"
        raise HTTPException(
            status_code=409,
            detail=skip_msg,
        )

    # xang1234 #636: persist which knobs this Save affects (glance Δ + toast).
    # Mid-session open_cash only on hot Saves (when-to-run honesty).
    detail = ops_save_body_detail(body)
    detail["changed"] = changed
    if open_cash:
        detail["open_cash"] = open_cash
    # FinRobot task-ownership: stamp which Mode A surface initiated the
    # shared Save (viewing ≠ mutation scope; always ops_scope=shared).
    view_bit = ops_own.get("viewing")
    if view_bit:
        detail["viewing"] = view_bit
    detail["ops_scope"] = "shared"

    saved, audit = audited_ops_action(
        DATA_DIR,
        kind="config",
        detail=detail,
        act=lambda: save_trader_config(DATA_DIR, body),
    )
    if audit.get("blocked") or saved is None:
        if audit.get("reason") == "pending_in_flight":
            # FinRobot + portfolio AI: hang toast speaks · hang (preview/skip/
            # agree parity; bare "in flight" hid shared ownership).
            hang_own = ops_save_ownership_hang_bit(ops_own) or ops_own_bit
            hang_msg = (
                "Ops config save already in flight — wait for the pending "
                "audit outcome, then retry"
            )
            if hang_own:
                hang_msg = f"{hang_msg} · {hang_own}"
            raise HTTPException(status_code=409, detail=hang_msg)
        # FinRobot + portfolio AI: fail toast speaks · fail (hang parity).
        fail_own = ops_save_ownership_fail_bit(ops_own) or ops_own_bit
        fail_msg = "Ops audit unavailable — config not saved"
        if fail_own:
            fail_msg = f"{fail_msg} · {fail_own}"
        raise HTTPException(status_code=503, detail=fail_msg)
    # FinRobot + portfolio AI: toast speaks ownership + · agree (stamp=open
    # match). Warn-only named own_sfx hid calm legacy confirm and named agree.
    # xang1234 incomplete-publish: also speak · ok when the accepted stamp
    # landed (last-action accepted · ok parity) or · thin when write ok but
    # stamp miss (quiet Saved hid hanging pending · hang glance).
    # Stamp-miss must not keep · agree beside · thin (agree claims stamp=open).
    audit_outcome = str(audit.get("outcome") or "accepted")
    stamp_recorded = bool(audit.get("outcome_recorded"))
    stamp_bit = ops_save_audit_stamp_bit(
        outcome=audit_outcome, recorded=stamp_recorded
    )
    if stamp_bit == "thin":
        toast_own = ops_save_ownership_thin_bit(ops_own) or ops_own_bit
        own_sfx = f" · {toast_own}" if toast_own else " · thin"
        # Ownership already carries · thin (hang/skip/fail mood parity).
        stamp_sfx = ""
    else:
        toast_own = ops_save_ownership_toast_bit(ops_own) or ops_own_bit
        own_sfx = f" · {toast_own}" if toast_own else ""
        stamp_sfx = f" · {stamp_bit}" if stamp_bit else ""
    note = (
        f"Saved{own_sfx}{stamp_sfx}. "
        "Trader applies on the next loop iteration (~trade interval)."
    )
    if impact:
        if session_bit:
            note = (
                f"Saved ({impact} · {session_bit}{own_sfx}{stamp_sfx}). "
                "Trader applies on the next loop iteration (~trade interval)."
            )
        else:
            note = (
                f"Saved ({impact}{own_sfx}{stamp_sfx}). "
                "Trader applies on the next loop iteration (~trade interval)."
            )
    return {
        **saved,
        "source": "file",
        "ok": True,
        "action_id": audit.get("action_id") or "",
        "audit_outcome": audit_outcome,
        "audit_outcome_recorded": stamp_recorded,
        "audit_stamp_bit": stamp_bit,
        "changed": changed,
        "changed_bit": impact,
        "changed_impact_severity": severity,
        "open_cash": open_cash,
        "session_bit": session_bit,
        "mid_session": bool(session_bit),
        "ops_scope": "shared",
        "ops_shared_ownership_bit": toast_own,
        "ops_shared_ownership_warn": ops_own_warn,
        "note": note,
    }


@app.get("/desk/api/charts")
def paper_desk_charts(request: Request):
    """Equity / allocation / price series for the Charts screen.

    Mode A: ``?account=`` selects the ledger for book series; opportunities
    and ``chart_bars`` stay on the shared data root (desk snapshot peer).
    Speaks Book remaining live RR (``live_rr`` / ``live_rr_ready``) so
    ``/desk/api`` cannot print ``live RR thin`` beside silent charts JSON.
    """
    return load_chart_payload(DATA_DIR, account=_desk_account_id(request))


@app.get("/desk/api/logs")
def desk_logs_list():
    """Allowlisted log files under DATA_DIR (shared volume with the trader)."""
    return {"sources": list_log_sources(DATA_DIR), "default": "trader"}


@app.get("/desk/api/logs/{source}")
def desk_logs_tail(source: str, max_bytes: int = Query(64_000, ge=1024, le=512_000)):
    """Snapshot tail of one allowlisted log."""
    if source not in LOG_SOURCES:
        raise HTTPException(status_code=404, detail="Unknown log source")
    return read_log_tail(DATA_DIR, source, max_bytes=max_bytes)


@app.get("/desk/api/logs/{source}/stream")
async def desk_logs_stream(source: str):
    """SSE live tail — same files the trader/loops write under /data."""
    if source not in LOG_SOURCES:
        raise HTTPException(status_code=404, detail="Unknown log source")

    async def event_gen():
        try:
            async for chunk in follow_log(DATA_DIR, source):
                for line in chunk.splitlines() or [""]:
                    yield f"data: {line}\n"
                yield "\n"
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 — surface to client then end
            yield f"event: logerror\ndata: {exc}\n\n"

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/favicon.ico")
def favicon_root():
    """Browser default favicon probe."""
    path = _BACKEND_DIR / "static" / "favicon.ico"
    return Response(path.read_bytes(), media_type="image/x-icon")


@app.get("/desk/scan-log/{day}", response_class=HTMLResponse)
def desk_scan_log(request: Request, day: str):
    """Show the latest scan opportunity report for a UTC day (Breadth Recent days).

    Mode A: honor ``?account=`` for ledger glances + nav (archive stays shared).
    """
    coalesced = scan_log_replay_coalesce(DATA_DIR, day)
    path = coalesced.get("path")
    if not isinstance(path, Path) or not path.is_file():
        raise HTTPException(status_code=404, detail="No scan log for that day")
    try:
        body = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise HTTPException(status_code=500, detail=str(exc)[:120]) from exc
    from stock_checker.listed_funds import listed_funds_in_report
    from stock_checker.market_hours import honest_scan_report_body
    from stock_checker.stock_universe_manager import (
        append_scan_sleeve_coverage,
        coverage_in_report,
        ensure_coverage_priced,
        scan_coverage_backfill_line,
        speak_unstamped_scan_coverage,
        upgrade_scan_coverage_in_report,
    )

    fund_sleeve = scan_day_listed_funds(path.with_suffix(".json"))
    json_doc, _json_meta = load_json_checked(path.with_suffix(".json"), {})
    scan_clock = json_doc.get("scan_time") if isinstance(json_doc, dict) else None
    body = honest_scan_report_body(
        body,
        scan_time=scan_clock,
        scan_doc=json_doc if isinstance(json_doc, dict) else None,
    )
    # Cap huge archives for the browser view.
    if len(body) > 200_000:
        body = body[:200_000] + "\n\n… truncated …\n"
    coverage_line = ""
    if coverage_in_report(body):
        for raw_line in body.splitlines():
            if "Coverage:" in raw_line:
                coverage_line = raw_line.split("Coverage:", 1)[1].strip()
                break
    pulse = json_doc.get("stock_scan_pulse") if isinstance(json_doc, dict) else None
    if not coverage_line:
        coverage_line = scan_coverage_backfill_line(
            json_doc if isinstance(json_doc, dict) else {}
        )
    coverage_line = ensure_coverage_priced(coverage_line, pulse)
    coverage_line = append_scan_sleeve_coverage(
        coverage_line, json_doc if isinstance(json_doc, dict) else {}
    )
    # This-pass-only must not read as a complete live-scan / cycle claim.
    coverage_line = speak_unstamped_scan_coverage(coverage_line)
    body = upgrade_scan_coverage_in_report(body, coverage_line)
    account_id = _desk_account_id(request)
    snap = load_desk_snapshot(DATA_DIR, account=account_id)
    # Day-specific glance (not "latest") — StockBee-style drill-down, display only.
    # Density uses the 14 UTC days ending on this day, not today's window
    # minus later rows (that leftover clip spoke ``0/13`` on yesterday).
    day_pulse = scan_breadth_pulse_for_day(DATA_DIR, day)
    day_meta = build_breadth_day_meta(day_pulse)
    snap = {
        **snap,
        # Live 5/5 sizer leftover must not stamp a Friday archive as today's cash.
        "sizer_leftover_bit": "",
        "breadth_glance": build_breadth_glance(
            day_pulse,
            history=breadth_glance_history_for_day(DATA_DIR, day),
        ),
        # Live weekend pause must not rewrite a Friday archive as crypto-only.
        "session_glance": build_scan_log_session_glance(
            scan_time=scan_clock, body=body
        ),
        # Live latest scan must not stamp a Friday archive as 7m ago · live.
        "scan_freshness": build_scan_log_freshness(
            scan_time=scan_clock,
            body=body,
            scan_interval_sec=_coerce_scan_interval_min_to_sec(
                (snap.get("runtime") or {}).get("scan_interval_min")
                if isinstance(snap.get("runtime"), dict)
                else None
            ),
        ),
        # Live cash hours must not rewrite a Friday archive as today's session.
        "equity_hours_glance": build_scan_log_equity_hours_glance(
            scan_time=scan_clock, body=body
        ),
        # Live Yahoo cache age must not stamp a Friday archive as 55m ago · fresh.
        "universe_discovery_glance": build_scan_log_universe_discovery_glance(
            DATA_DIR, scan_time=scan_clock, body=body
        ),
        # Live ATR vol coverage must not stamp a Friday archive as today's 6/16.
        "atr_display_glance": build_scan_log_atr_display_glance(
            json_doc if isinstance(json_doc, dict) else None,
            scan_time=scan_clock,
            body=body,
            live_glance=snap.get("atr_display_glance"),
        ),
        # Live PASS must not stamp a Friday archive that already realized a loss.
        "pretrade_glance": build_scan_log_pretrade_glance(
            DATA_DIR,
            day,
            scan_time=scan_clock,
            body=body,
            initial=snap.get("initial"),
            account=account_id,
            live_glance=snap.get("pretrade_glance"),
        ),
        # Live UTC-day P&L must not stamp a Friday archive as today's €0 clear.
        "daily_loss_glance": build_scan_log_daily_loss_glance(
            DATA_DIR,
            day,
            initial=snap.get("initial"),
            account=account_id,
            live_glance=snap.get("daily_loss_glance"),
        ),
        # Live rebuy clear must not stamp a Friday archive after that day's stop.
        "rebuy_cooldown_glance": build_scan_log_rebuy_cooldown_glance(
            DATA_DIR,
            day,
            scan_time=scan_clock,
            body=body,
            account=account_id,
            live_glance=snap.get("rebuy_cooldown_glance"),
        ),
        # Live last-SL age must not stamp a Friday archive as today's 123h clear.
        "post_sl_cooldown_glance": build_scan_log_post_sl_cooldown_glance(
            DATA_DIR,
            day,
            scan_time=scan_clock,
            body=body,
            account=account_id,
            live_glance=snap.get("post_sl_cooldown_glance"),
        ),
        # Live last closed round must not stamp a Friday archive as today's BTC rotation.
        "postmortem_glance": build_scan_log_postmortem_glance(
            DATA_DIR,
            day,
            scan_time=scan_clock,
            body=body,
            account=account_id,
            live_glance=snap.get("postmortem_glance"),
        ),
        # Live rotate/trim OK must not stamp a Friday archive after that day's buy.
        "min_hold_lock_glance": build_scan_log_min_hold_lock_glance(
            DATA_DIR,
            day,
            scan_time=scan_clock,
            body=body,
            account=account_id,
            live_glance=snap.get("min_hold_lock_glance"),
        ),
        # Live ETH underwater must not stamp a Friday archive after that day's book.
        "stuck_capital_glance": build_scan_log_stuck_capital_glance(
            DATA_DIR,
            day,
            json_doc=json_doc if isinstance(json_doc, dict) else None,
            scan_time=scan_clock,
            body=body,
            account=account_id,
            live_glance=snap.get("stuck_capital_glance"),
        ),
        # Live ETH slot-full must not stamp a Friday archive that still held BTC.
        "crypto_policy_glance": build_scan_log_crypto_policy_glance(
            DATA_DIR,
            day,
            scan_time=scan_clock,
            body=body,
            account=account_id,
            live_glance=snap.get("crypto_policy_glance"),
        ),
        # Live next-buy / would € must not stamp a Friday archive exit band.
        "exit_policy_glance": scan_log_policy_glance_without_live_sizer(
            day,
            snap.get("exit_policy_glance"),
            build_exit_policy_glance,
        ),
        "loss_rotation_glance": scan_log_policy_glance_without_live_sizer(
            day,
            snap.get("loss_rotation_glance"),
            build_loss_rotation_glance,
        ),
        "stale_rotation_glance": scan_log_policy_glance_without_live_sizer(
            day,
            snap.get("stale_rotation_glance"),
            build_stale_rotation_glance,
        ),
        # Live ETH concentration must not stamp a Friday archive that still held BTC.
        "concentration_glance": build_scan_log_concentration_glance(
            DATA_DIR,
            day,
            json_doc=json_doc if isinstance(json_doc, dict) else None,
            scan_time=scan_clock,
            body=body,
            account=account_id,
            live_glance=snap.get("concentration_glance"),
        ),
        # Live open slots must not stamp a Friday archive that was still at_cap.
        "book_posture_glance": build_scan_log_book_posture_glance(
            DATA_DIR,
            day,
            scan_time=scan_clock,
            body=body,
            account=account_id,
            live_glance=snap.get("book_posture_glance"),
        ),
        # Live next-buy € must not stamp a Friday archive that was still book-full.
        "next_buy_glance": build_scan_log_next_buy_glance(
            DATA_DIR,
            day,
            json_doc=json_doc if isinstance(json_doc, dict) else None,
            scan_time=scan_clock,
            body=body,
            account=account_id,
            live_glance=snap.get("next_buy_glance"),
            max_positions=(
                (snap.get("book_posture_glance") or {}).get("max_positions")
                if isinstance(snap.get("book_posture_glance"), dict)
                else None
            ),
        ),
        # Live monthly quota must not stamp a Friday archive after later fills
        # or after the calendar month rolls.
        "fee_allowance_glance": build_scan_log_fee_allowance_glance(
            DATA_DIR,
            day,
            scan_time=scan_clock,
            body=body,
            account=account_id,
            live_glance=snap.get("fee_allowance_glance"),
            runtime=snap.get("runtime"),
        ),
        # Live cumulative fees must not stamp a Friday archive after later fills.
        "fee_burn_glance": build_scan_log_fee_burn_glance(
            DATA_DIR,
            day,
            scan_time=scan_clock,
            body=body,
            account=account_id,
            live_glance=snap.get("fee_burn_glance"),
            initial=snap.get("initial"),
        ),
        # Live leftover after fees must not stamp a Friday archive after later fills.
        "book_learn_glance": build_scan_log_book_learn_glance(
            DATA_DIR,
            day,
            json_doc=json_doc if isinstance(json_doc, dict) else None,
            scan_time=scan_clock,
            body=body,
            account=account_id,
            live_glance=snap.get("book_learn_glance"),
            initial=snap.get("initial"),
        ),
        # Live open slots / cash % must not stamp a Friday archive that was still at_cap.
        # Older days rebuild cash from that clock's last-fill cash_remaining.
        "book_risk_glance": build_scan_log_book_risk_glance(
            DATA_DIR,
            day,
            json_doc=json_doc if isinstance(json_doc, dict) else None,
            scan_time=scan_clock,
            body=body,
            account=account_id,
            live_glance=snap.get("book_risk_glance"),
            max_positions=(
                (snap.get("book_posture_glance") or {}).get("max_positions")
                if isinstance(snap.get("book_posture_glance"), dict)
                else None
            ),
        ),
        # Live mark coverage must not stamp a Friday archive after later sells.
        "mark_coverage": build_scan_log_mark_coverage(
            DATA_DIR,
            day,
            json_doc=json_doc if isinstance(json_doc, dict) else None,
            scan_time=scan_clock,
            body=body,
            account=account_id,
            live_coverage=snap.get("mark_coverage"),
        ),
        # Live thin/bad ledger must not stamp a Friday archive after later appends.
        "ledger_health": build_scan_log_ledger_health(
            DATA_DIR,
            day,
            scan_time=scan_clock,
            body=body,
            account=account_id,
            live_health=snap.get("ledger_health"),
        ),
    }
    # Live SPY/SXR8 theme doubles must not stamp a Friday archive that
    # already sold one of those names, or hide a double that later left.
    snap["listed_fund_overlap_glance"] = build_scan_log_listed_fund_overlap_glance(
        DATA_DIR,
        day,
        scan_time=scan_clock,
        body=body,
        account=account_id,
        live_glance=snap.get("listed_fund_overlap_glance"),
        concentration_glance=snap.get("concentration_glance"),
    )
    snap["concentration_glance"] = attach_concentration_funds_lean(
        snap.get("concentration_glance")
        if isinstance(snap.get("concentration_glance"), dict)
        else None,
        snap.get("listed_fund_overlap_glance")
        if isinstance(snap.get("listed_fund_overlap_glance"), dict)
        else None,
    )
    # Live Window A sample must not stamp a Friday archive after later fills.
    snap["promote_ab_glance"] = build_scan_log_promote_ab_glance(
        DATA_DIR,
        day,
        scan_time=scan_clock,
        body=body,
        account=account_id,
        live_glance=snap.get("promote_ab_glance"),
        runtime=snap.get("runtime"),
    )
    snap["calm_streak_glance"] = build_scan_log_calm_streak_glance(
        DATA_DIR,
        day,
        scan_time=scan_clock,
        body=body,
        account=account_id,
        live_glance=snap.get("calm_streak_glance"),
        runtime=snap.get("runtime"),
    )
    # Live latest scan must not keep debate / LAYA / improve / soft-allow
    # clash silent beside a Friday archive that is already 2d stale.
    apply_scan_log_advisory_scan_clock(
        snap, DATA_DIR, scan_time=scan_clock, body=body
    )
    # Live cool/expired ring must not stamp a Friday archive that was
    # still hours after that day's fail-open. Advisory rebind ages the
    # live ring against live now; older logs rebuild that day's prefix.
    snap["soft_allow_glance"] = build_scan_log_soft_allow_glance(
        DATA_DIR,
        day,
        scan_time=scan_clock,
        body=body,
        live_glance=snap.get("soft_allow_glance"),
        runtime=snap.get("runtime"),
    )
    # Live LAYA / debate rings must not stamp a Friday archive as
    # today's ``3m ago · fresh`` after those rings have rolled.
    snap["laya_glance"] = build_scan_log_laya_glance(
        DATA_DIR,
        day,
        scan_time=scan_clock,
        body=body,
        live_glance=snap.get("laya_glance"),
        runtime=snap.get("runtime"),
    )
    snap["ai_debate_glance"] = build_scan_log_ai_debate_glance(
        DATA_DIR,
        day,
        scan_time=scan_clock,
        body=body,
        live_glance=snap.get("ai_debate_glance"),
        runtime=snap.get("runtime"),
    )
    # Live improve tick must not stamp a Friday archive as today's
    # ``just now · fresh`` after later hourly ticks.
    snap["improve_tick_glance"] = build_scan_log_improve_tick_glance(
        DATA_DIR,
        day,
        scan_time=scan_clock,
        body=body,
        live_glance=snap.get("improve_tick_glance"),
        runtime=snap.get("runtime"),
    )
    # Live Policy honesty must not keep Hours quiet beside a Friday
    # all-cash warn, or name today's ATR coverage on an older archive.
    ph_meta, ph_warn = policy_honesty_fold_meta(snap)
    snap["policy_honesty_meta"] = ph_meta
    snap["policy_honesty_warn"] = ph_warn
    # Today's rec tables match Screener live RR. Older days stay scan-state.
    body, listed_funds = speak_today_scan_log_live_rr(
        day,
        body,
        fund_sleeve.get("listed_funds") or [],
        snap.get("holdings"),
    )
    # Breadth already prints the snapshot line. Older days stay scan-state
    # so a Friday log cannot inherit today's remaining reward.
    snap["live_rr"], snap["live_rr_ready"] = scan_log_snapshot_live_rr(
        day, snap.get("live_rr"), snap.get("live_rr_ready")
    )
    canon = f"/desk/scan-log/{day}"
    if account_id:
        canon = f"{canon}?account={account_id}"
    return templates.TemplateResponse(
        request=request,
        name="desk_scan_log.html",
        context={
            "snap": snap,
            "nav": _desk_nav(account_id),
            "repo": load_repo_meta(),
            "day": day,
            "day_meta": day_meta,
            "archive_file": path.name,
            "replay_skip": str(coalesced.get("bit") or ""),
            "replay_warn": bool(coalesced.get("warn")),
            "contentful_newest": (
                coalesced.get("newest_bit")
                if isinstance(coalesced.get("newest_bit"), str)
                else ""
            ),
            "newest_warn": bool(coalesced.get("newest_warn")),
            "newest_meta": (
                coalesced.get("newest_meta")
                if isinstance(coalesced.get("newest_meta"), str)
                else ""
            ),
            "contentful_mid_stamps": (
                coalesced.get("mid_stamps_bit")
                if isinstance(coalesced.get("mid_stamps_bit"), str)
                else ""
            ),
            "mid_stamps_warn": bool(coalesced.get("mid_stamps_warn")),
            "mid_stamps_meta": (
                coalesced.get("mid_stamps_meta")
                if isinstance(coalesced.get("mid_stamps_meta"), str)
                else ""
            ),
            "contentful_end_stamps": (
                coalesced.get("end_stamps_bit")
                if isinstance(coalesced.get("end_stamps_bit"), str)
                else ""
            ),
            "end_stamps_warn": bool(coalesced.get("end_stamps_warn")),
            "end_stamps_meta": (
                coalesced.get("end_stamps_meta")
                if isinstance(coalesced.get("end_stamps_meta"), str)
                else ""
            ),
            "body": body,
            "coverage_line": coverage_line,
            "listed_funds": listed_funds,
            "listed_funds_present": bool(fund_sleeve.get("listed_funds_present")),
            "report_has_listed_funds": listed_funds_in_report(body),
            "page": {
                "screen": "breadth",
                "title": f"Scan log {day} — AI Stock Checker Paper Desk",
                "description": f"Trader opportunity report for UTC day {day}.",
                "canonical": str(request.base_url).rstrip("/") + canon,
            },
        },
    )


@app.get("/desk", response_class=HTMLResponse)
@app.get("/desk/{screen}", response_class=HTMLResponse)
def paper_desk(request: Request, screen: str = "overview"):
    """Local paper desk UI — multi-screen (no OpenBB account required)."""
    if screen not in _DESK_SCREENS:
        raise HTTPException(status_code=404, detail="Unknown desk screen")
    meta = _DESK_SCREENS[screen]
    return templates.TemplateResponse(
        request=request,
        name=meta["template"],
        context=_desk_page_context(request, screen),
    )


@app.get("/widgets.json")
def widgets():
    # tradermonty #737: stamp utf-8 so locale cannot mangle OpenBB widget defs.
    return JSONResponse(
        content=json.loads(
            (Path(__file__).parent / "widgets.json").read_text(encoding="utf-8")
        )
    )


@app.get("/apps.json")
def apps():
    # tradermonty #737: stamp utf-8 so locale cannot mangle OpenBB app layout.
    return JSONResponse(
        content=json.loads(
            (Path(__file__).parent / "apps.json").read_text(encoding="utf-8")
        )
    )


@app.get("/portfolio_table")
def portfolio_table(
    account: str = Query(default=""),
    x_api_key: Optional[str] = Header(default=None, alias="X-API-KEY"),
):
    """Holdings table for OpenBB.

    tradermonty #700/#655 + desk Overview: bool/gap qty·avg must not invent
    1-share / €1 cost rows (``True→1.0``).

    Mode A: ``?account=`` selects ``accounts/<id>/`` ledger (Charts API peer);
    bare path stays legacy root. Missing/damaged ledgers (named **or** legacy)
    speak a sentinel row (not a quiet empty ``[]``). Ghost open-lot claims
    (``qty is None``, ledger still ok) prepend ``skipped holdings · K
    unreadable · hot|quiet · P% · vs N usable · …`` so silent refuse cannot
    look like a smaller clean book (thin-trades peer; markdown/health share
    parity). When trades and/or holdings are ``thin``, also prepend the same
    thin-shards mood bit as ``/health`` / markdown ``Ledger shards:`` so a
    holdings table cannot hide dual vs sole partial (or look clean when only
    trades are thin).     FinRobot llm_probe: also prepend shared last-known LLM
    class (``/health`` ``ai`` peer) so a calm holdings table cannot hide a
    dead Ollama; ``ai_mode=off`` quiet; Mode A does not fork AI memory.
    FinRobot debate memory: also prepend Debate glance when the line names
    ``unavailable`` (``/health`` / opportunities peer) so a calm holdings
    table cannot hide dead-LLM Ideas ownership; calm BUY/HOLD/SELL-only
    rings stay off the table (AI unreachable sentinel peer); Mode A does
    not fork AI memory. Also prepend the desk LAYA glance when advisory
    is on (``/health`` / markdown ``LAYA:`` peer) so a calm holdings
    table cannot hide house advisory-on behind Debate-only AI; off stays
    quiet on the table.     Also speak leftover after fees as a ``Learn ·``
    sentinel (``/portfolio_markdown`` / Overview peer) so a calm holdings
    table cannot hide the lesson markdown already named. Empty books stay
    quiet. Also speak the Overview last-exit line so a calm holdings
    table cannot hide the newest closed round. Buy-only books stay quiet.
    Honesty sentinels still sit above last-exit / Learn. tradermonty
    short-income + portfolio AI: also
    prepend ``realized · thin · K unreadable · …`` when some sell P&Ls are
    unreadable (markdown Realized peer) so a calm holdings table cannot
    hide incomplete close evidence. Bool/gap lots still wipe as
    ``damaged ledger``.

    xang1234/portfolio AI: ``last`` / ``market_value`` / ``unrealized`` follow
    the latest scan sleeve prices (markdown Approx equity / Overview peer).
    Fill cost fills MV only when that scan has no print; ``last`` stays
    ``n/a`` so avg cannot look like a live print. A bool scan price does
    not invent ``€1``. Mode A reads scan marks from the shared root.
    Marked lots also speak Book ``live RR thin`` / ``ok`` / ``hit`` so
    Overview cannot print that band beside a silent Workspace row.
    Unmarked lots stay silent.
    """
    _check_key(x_api_key)
    aid = _normalize_widget_account(account)
    unusable = _widget_unusable_ledger_label(aid)
    if unusable:
        out = [_widget_portfolio_sentinel_row(unusable)]
        return _prepend_table_host_sentinels(
            out, row_fn=_widget_portfolio_sentinel_row
        )
    ledger = _widget_ledger_dir(aid)
    portfolio = _load_json(ledger / "portfolio.json", {})
    holdings = portfolio.get("holdings") or {}
    if not isinstance(holdings, dict):
        holdings = {}
    avg = portfolio.get("avg_buy_price") or {}
    if not isinstance(avg, dict):
        avg = {}
    marks = _widget_scan_marks()
    from stock_checker.risk_halts import displayed_lot_unrealized
    from openbb_backend.desk import widget_holding_live_rr_bit

    rows = []
    for symbol, qty in holdings.items():
        if not long_only_quantity_ok(qty):
            continue
        buy_raw = avg.get(symbol)
        if not fill_price_ok(buy_raw):
            continue
        buy = float(buy_raw)
        q = float(qty)
        basis = round(q * buy, 2)
        last = _chart_scan_mark(symbol, marks)
        if last is not None:
            mv = round(q * last, 2)
            unreal_pct = ((mv - basis) / basis) * 100 if basis else None
            live_rr = widget_holding_live_rr_bit(
                symbol=symbol, marked=True, unrealized_pct=unreal_pct
            )
            rows.append(
                {
                    "symbol": symbol,
                    "quantity": round(q, 6),
                    "avg_buy_price": round(buy, 4),
                    "cost_basis": basis,
                    "last": round(last, 4),
                    "market_value": mv,
                    "unrealized": displayed_lot_unrealized(mv, basis),
                    "live_rr": live_rr or None,
                    "marked": True,
                }
            )
        else:
            # Cost still fills MV — last must not invent a live print from avg.
            rows.append(
                {
                    "symbol": symbol,
                    "quantity": round(q, 6),
                    "avg_buy_price": round(buy, 4),
                    "cost_basis": basis,
                    "last": None,
                    "market_value": basis,
                    "unrealized": None,
                    "live_rr": None,
                    "marked": False,
                }
            )
    rows.sort(key=holdings_market_value_sort_key)
    for row in rows:
        row.pop("marked", None)
    out = list(rows)
    out = _with_table_learn_row(
        out, row_fn=_widget_portfolio_sentinel_row, account=aid
    )
    out = _with_table_postmortem_row(
        out, row_fn=_widget_portfolio_sentinel_row, account=aid
    )
    skip_label = _widget_holdings_skipped_label(
        count_skipped_holdings(holdings, avg),
        len(rows),
    )
    if skip_label:
        out = [_widget_portfolio_sentinel_row(skip_label), *out]
    shards = _widget_thin_shards_label(aid)
    if shards:
        out = [_widget_portfolio_sentinel_row(shards), *out]
    realized_thin = _widget_realized_thin_label(aid)
    if realized_thin:
        out = [_widget_portfolio_sentinel_row(realized_thin), *out]
    return _prepend_table_host_sentinels(
        out, row_fn=_widget_portfolio_sentinel_row
    )


@app.get("/portfolio_markdown")
def portfolio_markdown(
    account: str = Query(default=""),
    x_api_key: Optional[str] = Header(default=None, alias="X-API-KEY"),
):
    """Markdown summary of paper portfolio health.

    tradermonty #700/#655 + xang1234/portfolio AI: refuse bool/gap cash·fees·
    lots·P&L so OpenBB widgets cannot invent €1 book / flat +€1 realized.

    xang1234 #772 incomplete-denom: bool/gap cash → Cash/Approx equity ``n/a``
    (never invent calm €0 cash + holdings-only equity as a complete book;
    Overview weight%/Charts allocation peer). Honest ``cash=0`` still sums.

    Mode A: ``?account=`` selects named ledger (Charts API peer); bare stays
    legacy root. Missing/damaged ledgers (named **or** legacy) speak honesty
    instead of a quiet empty €n/a book (desk Overview / pin peer). When the
    book is ok but ``trades.jsonl`` is absent/corrupt, ``Trades logged`` /
    realized speak ``missing|damaged trades`` / ``n/a`` (not calm ``0`` /
    ``€0.00``). Partial ``thin`` shards keep usable fills but speak
    ``N · thin · K bad line(s)`` (desk ledger-thin peer). Ghost open-lot
    claims (``qty is None``) speak ``Positions: N · K skipped`` (thin-trades
    peer; bool/gap lots still wipe as damaged ledger). When trades and/or
    holdings are ``thin``, also speak ``Ledger shards:`` with the same
    thin-shards mood bit as ``/health`` so absolute per-field thin labels
    alone cannot hide dual vs sole partial shards on the summary widget
    (xang1234 #885 refuse-quiet-clean-publish + portfolio AI speak-both-sides
    after health-only left markdown open).     Also speaks shared FinRobot
    last-known LLM class as ``AI:`` (``/health`` ``ai`` peer) so a calm
    book summary cannot hide a dead Ollama; ``ai_mode=off`` stays rules-only
    quiet on unreachable; Mode A ``?account=`` does not fork AI memory.
    Also speaks shared desk Debate glance as ``Debate:`` (``/health`` /
    opportunities peer) so a calm book summary cannot hide dead-LLM
    unavailable ownership that desk Ideas already named; empty ring quiet;
    Mode A does not fork AI memory.
    Also speaks shared desk LAYA glance as ``LAYA:`` (``/health`` peer)
    so Workspace cannot hide house advisory-on while Overview already
    named it. Off still speaks ``off · no LAYA/JEV URL``. LAYA uses the
    latest scan clock, same as Debate.
    Also speaks the desk Learn line as ``Learn:`` so Workspace cannot
    hide leftover after fees while Overview / Charts already named it.
    Empty books stay quiet. Mode A uses the named ledger.
    Also speaks the Overview last-exit line as ``Last exit:`` so Workspace
    cannot hide the newest closed round. Buy-only books stay quiet.
    Also speaks Book ``live RR thin`` / ``ok`` / ``hit`` for marked lots
    so Paper Holdings cannot print that band beside a silent summary.
    Unmarked lots stay silent. Empty / cost-only books stay quiet.
    Mode A uses the named ledger and shared scan marks.
    Approx equity marks open lots at the latest scan sleeve prices (fill
    cost only when that scan has no print) so Workspace cannot sit a
    cost-basis book beside desk Overview scan MTM. A readable vs-start
    speaks the Overview hero euro (`€+705.15 · +0.71% vs start`) so
    Workspace cannot stamp percent-only `(+0.71%)` beside that sibling
    print. % vs start stays n/a while every open lot is cost-only.
    Holdings speak that same scan MV
    and keep fill cost named; a mixed book speaks marked/total so a
    partial sleeve cannot look like a complete live print.
    Ledger speaks the last-fill stamp; Scan speaks the mark clock so a
    19 Dec fill cannot look like today's scan-marked book.
    """
    _check_key(x_api_key)
    aid = _normalize_widget_account(account)
    unusable = _widget_unusable_ledger_label(aid)
    if unusable:
        if aid:
            book_bit = f"account {aid} · {unusable}"
            hint = (
                f"Named Mode A book is unusable — not a €0 reset. Create/reset with\n"
                f"> `docker run --rm -v \"$PWD/data:/app/data\" -v \"$PWD/docs/history:/app/docs/history\" ai-stock-checker python3 scripts/reset_paper_portfolio.py --account {aid}` "
                f"(or fix corrupt\n"
                f"> `data/accounts/{aid}/portfolio.json`). Desk Overview speaks "
                f"the same status."
            )
        else:
            book_bit = f"legacy · {unusable}"
            hint = (
                "Legacy root book is unusable — not a €0 reset. Create/reset with\n"
                "> `docker run --rm -v \"$PWD/data:/app/data\" -v \"$PWD/docs/history:/app/docs/history\" ai-stock-checker python3 scripts/reset_paper_portfolio.py` (or fix corrupt\n"
                "> `data/portfolio.json`). Desk pin speaks the same status."
            )
        ai_line = str(_widget_ai_health(DATA_DIR).get("ai") or "").strip()
        ai_md = f"- **AI:** {ai_line}\n" if ai_line else ""
        laya_line = _widget_laya_label() or ""
        laya_md = f"- **LAYA:** {laya_line}\n" if laya_line else ""
        debate_line = _widget_debate_label() or ""
        debate_md = f"- **Debate:** {debate_line}\n" if debate_line else ""
        md = f"""# Paper Portfolio

- **Book:** {book_bit}
{ai_md}{laya_md}{debate_md}
> {hint}
"""
        return PlainTextResponse(md)
    ledger = _widget_ledger_dir(aid)
    portfolio = _load_json(ledger / "portfolio.json", {})
    trades_bad = _widget_unusable_trades_label(aid)
    trades = [] if trades_bad else _load_trades(5000, account=aid)
    sells = [t for t in trades if t.get("type") == "SELL"]
    raw_fees = portfolio.get("total_fees_paid")
    if raw_fees is None:
        fees_s = "€0.00"
    else:
        fees = _coerce_desk_cash(raw_fees)
        fees_s = f"€{fees:,.2f}" if fees is not None else "n/a"
    # Charts fee-burn / Overview peer: sells with only bool/gap P&L → n/a
    # (never invent calm +€0.00 closed book). No sells → honest €0.
    # Missing/damaged trades shard → n/a (not invent calm €0 closed book).
    # Partial readable + unreadable → € sum · thin · K unreadable
    # (tradermonty short-income unresolved — incomplete ≠ calm full book).
    realized_parts: list[float] = []
    for t in sells:
        pl = _curve_signed(t.get("profit_loss"))
        if pl is not None:
            realized_parts.append(pl)
    if trades_bad:
        realized_s = "n/a"
    elif not sells:
        realized_s = "€0.00"
    elif realized_parts:
        # Overview Realized / last-exit already speak ``€+2,200.03``.
        # Unsigned markdown ``€2,200.03`` hid that sibling print.
        realized_s = (
            f"€{sum(realized_parts):+,.2f}"
            + realized_unreadable_suffix(len(sells), len(realized_parts))
        )
    else:
        realized_s = "n/a"
    trades_logged_s = _widget_trades_logged_label(aid, len(trades))
    cash = _coerce_desk_cash(portfolio.get("cash"))
    cash_readable = cash is not None
    # Claim honesty: missing/bool start capital stays None — never invent €0
    # seed or calm +0.00% return (desk Overview ret_pct peer).
    initial = _coerce_desk_cash(portfolio.get("initial_cash"))
    holdings = portfolio.get("holdings") or {}
    if not isinstance(holdings, dict):
        holdings = {}
    avg = portfolio.get("avg_buy_price") or {}
    if not isinstance(avg, dict):
        avg = {}
    marks = _widget_scan_marks()
    cost = 0.0
    marked_value = 0.0
    n_marked = 0
    n_unmarked = 0
    n_pos = 0
    for s, q in holdings.items():
        if not long_only_quantity_ok(q):
            continue
        buy_raw = avg.get(s)
        if not fill_price_ok(buy_raw):
            continue
        qty = float(q)
        buy = float(buy_raw)
        basis = qty * buy
        cost += basis
        n_pos += 1
        last = _chart_scan_mark(s, marks)
        if last is not None:
            marked_value += qty * last
            n_marked += 1
        else:
            # Cost still fills equity MV — last must not invent a live print
            # from avg (Overview cost-fallback peer).
            marked_value += basis
            n_unmarked += 1
    any_marked = n_marked > 0
    n_skipped = count_skipped_holdings(holdings, avg)
    positions_s = _widget_positions_label(n_pos, n_skipped)
    # Health thin-shards peer: sole-field thin on Trades/Positions hid dual
    # vs sole partial on the summary strip.
    thin_shards, *_rest = ledger_thin_shards_bit(
        _widget_trades_file_status(aid),
        _widget_holdings_status(aid),
    )
    shards_line = (
        f"- **Ledger shards:** {thin_shards}\n" if thin_shards else ""
    )
    if cash_readable:
        cash_s = f"€{cash:,.2f}"
        # Scan MTM when any lot has a sleeve print; otherwise cost.
        # Desk Overview already marks the same book at the scan last.
        holdings_value = marked_value if any_marked else cost
        approx_equity = float(cash) + holdings_value
        if initial is not None and initial > 0.0:
            initial_s = f"€{initial:,.2f}"
            # xang1234 refuse-shadow: cost-only open lots must not invent
            # calm +0.00% vs start (desk Overview ret_pct peer). Scan-marked
            # books compute. Cash-only books still compute.
            if n_pos > 0 and not any_marked:
                ret_s = "n/a"
            else:
                # Overview already prints ``€+705.15 · +0.71% vs start``.
                # Percent-only ``(+0.71%)`` hid that sibling print.
                ret_pct = ((approx_equity / initial) - 1) * 100
                ret_s = ret_vs_start_bit(approx_equity - float(initial), ret_pct) or "n/a"
        else:
            ret_s = "n/a"
            initial_s = "n/a"
        approx_line = f"€{approx_equity:,.2f} ({ret_s})"
    else:
        cash_s = "n/a"
        # Incomplete denom — never invent holdings-only equity or % vs start.
        if initial is not None and initial > 0.0:
            initial_s = f"€{initial:,.2f}"
        else:
            initial_s = "n/a"
        approx_line = "n/a"

    book_line = f"- **Book:** account {aid}\n" if aid else ""
    ai_line = str(_widget_ai_health(DATA_DIR).get("ai") or "").strip()
    ai_md = f"- **AI:** {ai_line}\n" if ai_line else ""
    laya_line = _widget_laya_label() or ""
    laya_md = f"- **LAYA:** {laya_line}\n" if laya_line else ""
    debate_line = _widget_debate_label() or ""
    debate_md = f"- **Debate:** {debate_line}\n" if debate_line else ""
    learn_line = _widget_learn_line(account=aid)
    learn_md = f"- **Learn:** {learn_line}\n" if learn_line else ""
    last_exit_line = _widget_postmortem_line(account=aid)
    last_exit_md = f"- **Last exit:** {last_exit_line}\n" if last_exit_line else ""
    holdings_line = _widget_holdings_markdown_line(
        marked_value=marked_value,
        cost=cost,
        n_marked=n_marked,
        n_unmarked=n_unmarked,
    )
    live_rr_md = _widget_live_rr_markdown_line(holdings, avg, marks)
    ledger_clock = _widget_ledger_clock(portfolio)
    clocks_md = f"- **Ledger:** {ledger_clock}\n"
    if any_marked:
        scan_clock = _widget_scan_clock()
        clocks_md += (
            f"- **Scan:** {scan_clock}\n" if scan_clock else "- **Scan:** stamp missing\n"
        )
    md = f"""# Paper Portfolio

{book_line}- **Initial capital:** {initial_s}
- **Cash:** {cash_s}
{holdings_line}
{live_rr_md}- **Approx equity:** {approx_line}
- **Positions:** {positions_s}
{shards_line}- **Fees paid:** {fees_s}
- **Realized P&L (sells):** {realized_s}
- **Trades logged:** {trades_logged_s}
{ai_md}{laya_md}{debate_md}{last_exit_md}{learn_md}{clocks_md}
> Approx equity and Holdings mark open lots at the latest scan sleeve prices (fill cost only when that scan has no print; cost stays named beside scan MV). A mixed book speaks marked/total so a partial sleeve cannot look complete. Ledger is the last-fill stamp; Scan is the mark clock when any lot is scan-marked (missing clock speaks stamp missing — last fill must not look like today's marks). A readable vs-start speaks the Overview hero euro (`€+705.15 · +0.71% vs start`); % vs start is n/a while every open lot is cost-only; cash/equity n/a when cash is unreadable; fees n/a when the fee field is unreadable; realized n/a when every sell P&L is unreadable or the trades shard is missing/damaged; realized ``€N · thin · K unreadable · hot|quiet · P% · vs N readable · … · lean · Δ …`` when some sells lack readable P&L (tradermonty short-income unresolved — partial close evidence ≠ calm full book; share labels alone ≠ severity agreement; lean alone ≠ unreadable%-readable% spread); Positions ``N · K skipped · hot|quiet · P%`` when ghost open-lot keys (null qty) sit beside readable lots (absolute K ≠ ownership of usable+skipped); Ledger shards speak trades↔holdings thin mood + share cascade when either shard is partial (``/health`` peer — sole ``thin`` on Trades or Positions alone hid dual vs sole); AI speaks shared last-known LLM class (``/health`` peer — not a live probe; Mode A does not fork AI memory); LAYA speaks shared desk advisory glance (``/health`` peer — off still names no URL; scan clock matches Overview); Debate speaks shared Ideas ring (``/health`` / opportunities peer — dead-LLM unavailable ownership; empty ring quiet); Last exit speaks the newest closed round (Overview / Book / Charts peer — buy-only books stay quiet; Mode A uses the named ledger); Learn speaks leftover after fees (Overview / Charts peer — empty books stay quiet; Mode A uses the named ledger); Live RR speaks Book remaining reward for marked lots (Paper Holdings peer — unmarked / cost-only books stay quiet; Mode A uses the named ledger).
"""
    return PlainTextResponse(md)


@app.get("/trades_table")
def trades_table(
    limit: int = Query(40, ge=1, le=200),
    account: str = Query(default=""),
    x_api_key: Optional[str] = Header(default=None, alias="X-API-KEY"),
):
    """Recent trades table.

    tradermonty #700/#655 + desk Recent fills: bool/gap/0 qty·price or bad
    commission/P&L must not invent 1-share / €1 / flat +€1 Workspace rows
    (``True→1.0``). Damaged rows stay visible with nulls + ``fill_ok=False``.

    Mode A: ``?account=`` selects named trades.jsonl (Charts API peer); bare
    stays legacy root. Missing/damaged ledgers (named **or** legacy) speak a
    sentinel row (not a quiet empty ``[]``). When the book is ok but
    ``trades.jsonl`` is absent/corrupt, speak ``missing trades`` /
    ``damaged trades`` (not calm empty fills). Partial ``thin`` shards keep
    usable fills but prepend ``thin trades · K bad line(s)``
    (``fill_ok=False``) so the table itself cannot look clean after
    markdown/health already warned. When trades and/or holdings are ``thin``,
    also prepend the same thin-shards mood bit as ``/health`` / markdown so a
    trades table cannot hide dual vs sole partial (or look clean when only
    holdings are thin).     FinRobot llm_probe: also prepend shared last-known LLM
    class (``/health`` ``ai`` peer) so a calm fills table cannot hide a dead
    Ollama; ``ai_mode=off`` quiet; Mode A does not fork AI memory.
    FinRobot debate memory: also prepend Debate glance when the line names
    ``unavailable`` (``/health`` / opportunities peer) so a calm fills
    table cannot hide dead-LLM Ideas ownership; calm BUY/HOLD/SELL-only
    rings stay off the table; Mode A does not fork AI memory.
    Also prepend the desk LAYA glance when advisory is on (``/health``
    / markdown ``LAYA:`` peer) so a calm fills table cannot hide house
    advisory-on; off stays quiet on the table.
    Also speak leftover after fees as a ``Learn ·`` sentinel
    (``/portfolio_markdown`` peer) so a calm fills table cannot hide
    the lesson markdown already named. Empty books stay quiet.
    Also speak the Overview last-exit line so a calm fills table
    cannot hide the newest closed round. Buy-only books stay quiet.
    Also speak Book ``live RR thin`` / ``ok`` / ``hit`` for marked lots
    so Paper Holdings cannot print that band beside a silent fills table.
    Fill rows stay ledger history. Unmarked / cost-only books stay quiet.
    Fill rows keep the ledger UTC stamp and name ``session_ny`` when
    that stamp is still the prior America/New_York session.
    Honesty sentinels still sit above last-exit / Learn / Live RR.
    tradermonty short-income + portfolio AI: also prepend
    ``realized · thin · K unreadable · …`` when some sell P&Ls are
    unreadable (markdown Realized / holdings-table peer) so a calm fills
    table cannot hide incomplete close evidence.
    Opportunities stays shared archive.
    """
    _check_key(x_api_key)
    aid = _normalize_widget_account(account)
    unusable = _widget_unusable_ledger_label(aid)
    if unusable:
        out = [_widget_trades_sentinel_row(unusable)]
        return _prepend_table_host_sentinels(
            out, row_fn=_widget_trades_sentinel_row
        )
    trades_bad = _widget_unusable_trades_label(aid)
    if trades_bad:
        out = [_widget_trades_sentinel_row(trades_bad)]
        return _prepend_table_host_sentinels(
            out, row_fn=_widget_trades_sentinel_row
        )
    rows = []
    for t in reversed(_load_trades(limit, account=aid)):
        if not isinstance(t, dict):
            continue
        qty_ok = long_only_quantity_ok(t.get("quantity"))
        px_ok = fill_price_ok(t.get("price"))
        commission = _fill_commission(t.get("commission"))
        fill_ok = bool(qty_ok and px_ok and commission is not None)
        rows.append(
            {
                "timestamp": t.get("timestamp"),
                "session_ny": postmortem_sell_session_ny(t.get("timestamp")) or None,
                "type": t.get("type"),
                "symbol": t.get("symbol"),
                "quantity": float(t["quantity"]) if qty_ok else None,
                "price": float(t["price"]) if px_ok else None,
                "commission": commission,
                "profit_loss": _fill_signed(t.get("profit_loss")),
                "fill_ok": fill_ok,
            }
        )
    out = list(rows)
    out = _with_table_live_rr_row(
        out, row_fn=_widget_trades_sentinel_row, account=aid
    )
    out = _with_table_learn_row(
        out, row_fn=_widget_trades_sentinel_row, account=aid
    )
    out = _with_table_postmortem_row(
        out, row_fn=_widget_trades_sentinel_row, account=aid
    )
    thin_label = _widget_trades_thin_label(aid)
    if thin_label:
        out = [_widget_trades_sentinel_row(thin_label), *out]
    shards = _widget_thin_shards_label(aid)
    if shards:
        out = [_widget_trades_sentinel_row(shards), *out]
    realized_thin = _widget_realized_thin_label(aid)
    if realized_thin:
        out = [_widget_trades_sentinel_row(realized_thin), *out]
    return _prepend_table_host_sentinels(
        out, row_fn=_widget_trades_sentinel_row
    )


# Screener Total sleeves for OpenBB JSON fallback (desk zero-result peer).
_OPPORTUNITY_MARKDOWN_SLEEVES = (
    ("recommendations", "rec"),
    ("crypto_leaders", "crypto"),
    ("stock_breakouts", "brk"),
    ("listed_funds", "funds"),
)


def _opportunity_markdown_zero_result(data: object) -> str:
    """Speak empty Total like Screener (tradermonty #969/#1018).

    Bare ``# No recommendations`` hid quiet≠incomplete and hid crypto/brk
    rows when only the recommendations sleeve was empty. Incomplete also
    speaks missing share ``· hot|quiet · N/4`` + ``vs N present ·
    [strong|thin] · P%`` so absolute ``missing crypto`` cannot hide
    ownership or usable remainder (Screener desk peer). When both share
    severity bands already spoke, also speak ``missing vs present
    align|clash`` so share labels cannot hide severity agreement (Mode A
    missing vs ready lean + Screener weight-lean fold peer). When lean
    already spoke, also speak ``Δ wide|thin · ±Npp`` + ``lean vs Δ
    align|clash`` so lean alone cannot hide missing%−present% spread
    (Screener incomplete share Δ + Mode A missing vs ready share Δ +
    portfolio AI count≠spread + xang1234). When lean vs Δ already spoke
    with a non-zero wide|thin Δ, also speak ``Δ lead · missing|present``
    so signed ±pp alone cannot hide which empty-Total sleeve owns the
    spread (Screener incomplete Δ lead + Mode A missing vs ready Δ lead
    + portfolio AI speak-both-sides + xang1234). When Δ lead already spoke
    and quieter% > 0, also speak ``Δ lead size · N×`` + named
    ``Δ lead size sides · missing|present N% · present|missing M%`` so
    lead name alone cannot hide magnitude (Screener incomplete Δ lead
    size + Mode A missing vs ready Δ lead size + portfolio AI
    count≠share + xang1234; all-missing quieter silent). Display only.
    """
    payload = data if isinstance(data, dict) else None
    reason = explain_screener_zero_result(payload)
    if not reason:
        reason = "incomplete"
    bit = f"# nothing current · 0 · {reason}"
    if reason != "incomplete":
        return bit
    missing = screener_zero_result_missing_sleeves(payload)
    if not missing:
        return bit
    bit = f"{bit} · missing {missing}"
    n_missing, miss_pct, miss_sev, _miss_warn = screener_zero_result_missing_share(
        missing
    )
    if n_missing <= 0:
        return bit
    share_bit = f"{n_missing}/{SCREENER_ZERO_RESULT_SLEEVE_N}"
    if miss_sev:
        bit = f"{bit} · {miss_sev} · {share_bit}"
    else:
        bit = f"{bit} · {share_bit}"
    n_present, present_pct, present_sev, _present_warn = (
        screener_zero_result_present_share(n_missing)
    )
    present_bit = f"vs {n_present} present"
    if present_pct is not None:
        pct_bit = f"{present_pct:g}%"
        if present_sev:
            present_bit = f"{present_bit} · {present_sev} · {pct_bit}"
        else:
            present_bit = f"{present_bit} · {pct_bit}"
    bit = f"{bit} · {present_bit}"
    lean_bit, _lean_warn = screener_zero_result_missing_vs_present_lean(
        miss_sev, present_sev
    )
    if lean_bit:
        bit = f"{bit} · {lean_bit}"
        delta_pp, delta_sev, lean_vs_delta, _lvd_warn = (
            screener_zero_result_missing_vs_present_delta(
                miss_pct, present_pct, lean_bit=lean_bit
            )
        )
        if delta_sev and delta_pp is not None:
            sign = f"+{delta_pp:g}" if delta_pp > 0 else f"{delta_pp:g}"
            bit = f"{bit} · Δ {delta_sev} · {sign}pp"
        if lean_vs_delta:
            bit = f"{bit} · lean vs Δ {lean_vs_delta}"
        delta_lead = screener_zero_result_missing_vs_present_delta_lead(
            delta_pp,
            delta_sev,
            lean_vs_delta=lean_vs_delta,
        )
        if delta_lead:
            bit = f"{bit} · Δ lead · {delta_lead}"
            size, louder_pct, quieter_pct = (
                screener_zero_result_missing_vs_present_delta_lead_size(
                    miss_pct,
                    present_pct,
                    delta_lead=delta_lead,
                )
            )
            if size is not None:
                bit = f"{bit} · Δ lead size · {size:g}×"
            if (
                louder_pct is not None
                and quieter_pct is not None
                and delta_lead in {"missing", "present"}
            ):
                other = "present" if delta_lead == "missing" else "missing"
                bit = (
                    f"{bit} · Δ lead size sides · {delta_lead} "
                    f"{louder_pct:g}% · {other} {quieter_pct:g}%"
                )
    return bit


def _opportunity_markdown_row(
    row: object,
    sleeve_prices: dict[str, float] | None = None,
    live_rr_bands: dict[str, str] | None = None,
) -> str | None:
    """One markdown bullet; bool/gap score → ``n/a`` (never ``True→1``)."""
    if not isinstance(row, dict):
        return None
    score = _coerce_desk_score(row.get("score"))
    score_s = f"{score:g}" if score is not None else "n/a"
    px = _rec_display_price(row, sleeve_prices or {})
    price_s = f"€{_format_px(px)}" if px is not None else "n/a"
    from stock_checker.atr_risk import heal_atr_risk_pct, speak_held_live_rr
    from stock_checker.market_scanner import heal_rec_reasoning

    note = heal_atr_risk_pct(
        heal_rec_reasoning(row),
        entry=row.get("price"),
        risk_pct=row.get("risk_pct"),
        symbol=row.get("symbol"),
    )
    bands = live_rr_bands or {}
    band = bands.get(str(row.get("symbol") or "").strip().upper())
    note = speak_held_live_rr(note, band)
    return (
        f"- **{row.get('symbol')}** ({row.get('asset_class')}) "
        f"score={score_s} · {price_s} — "
        f"{note}"
    )


def _opportunities_markdown_body(
    data_dir: Path,
    *,
    recs_n: object = None,
    body_n: object = None,
) -> str:
    """Prefer opportunities_latest; fall back like desk (xang1234 #682/#685).

    Hard-reading ``opportunities_latest.txt``/``.json`` alone hid a missing,
    dangling, or stale pin that desk/Charts already fall back from.

    tradermonty #700/#655 + staskh dash-for-null: JSON fallback must not dump
    bool/gap scores as printable marks (``True→1`` / bare ``True``).

    FinRobot + xang1234 screener + tradermonty #700/#655 + portfolio AI:
    strip/body ceilings refuse bool so ``True→1`` cannot invent a one-name
    Workspace strip via ``recs[:True]`` / one-char txt via ``body[:True]``;
    ``False→0`` must not wipe (desk Opportunities strip peer — OpenBB widget
    was still bare ``[:15]`` / ``[:12000]``).

    tradermonty #1018 CANSLIM ZERO_RESULT_REASON + Screener Total: JSON with
    zero object rows speaks ``nothing current · 0 · quiet|incomplete`` (not
    calm ``# No recommendations``); incomplete also speaks missing share +
    vs present + missing vs present align|clash when both severity bands
    spoke + share Δ / lean vs Δ + ``Δ lead · missing|present`` when lean
    vs Δ already spoke with a non-zero wide|thin Δ; crypto/brk/fund sleeves
    still list when rec alone is empty.

    xang1234 #885 + portfolio AI refuse-quiet-empty: a contentful-looking
    ``.txt`` twin must not hide an empty JSON Total — Workspace preferred
    the human report and skipped ZERO_RESULT whenever the twin existed.
    Empty usable JSON → speak quiet|incomplete; contentful still prefers
    the twin txt.

    Same refuse when the resolved JSON **exists but is unusable** (truncated /
    wrong-container / non-object): a calm ``Total Recommendations: 0`` twin
    must not hide ``damaged`` — ``_load_json``→``{}`` also lied as incomplete
    empty. Speak ``nothing current · 0 · damaged`` (distinct from
    quiet|incomplete).

    Same refuse when the resolved JSON is **absent** but a ``.txt`` twin
    remains: a calm ``Total Recommendations: 0`` (or contentful) report must
    not hide ``missing`` — twin alone ≠ a machine publish. Speak
    ``nothing current · 0 · missing`` (distinct from damaged / quiet).

    FinRobot llm_probe + portfolio AI: also speak shared last-known LLM class
    as ``AI:`` (``/health`` / ``/portfolio_markdown`` / Charts peer) so a calm
    opportunities widget cannot hide a dead Ollama; ``ai_mode=off`` stays
    rules-only quiet on unreachable; Mode A does not fork AI memory (shared
    archive + shared host config).

    FinRobot + portfolio AI debate memory: also speak shared desk Debate
    glance as ``Debate:`` (``/health`` ``debate`` peer — Ideas strip) so a
    calm opportunities pin cannot hide dead-LLM unavailable ownership /
    vs contentful remainder that desk Overview already named; empty ring
    stays quiet; Mode A does not fork AI memory. When unavailable already
    spoke, ``Debate:`` also appends lean / Δ / lead / size / sides from
    structured cascade meta so a clipped 96-char glance alone cannot hide
    ownership host ``openbb_health_honesty`` already speaks.

    Portfolio AI: also speak leftover after fees as ``Learn:``
    (``/portfolio_markdown`` / Overview peer) so a calm opportunities
    pin cannot hide the lesson desk Ideas already named. Empty books
    stay quiet.     Also speak the Overview last-exit line so a calm
    opportunities pin cannot hide the newest closed round. Buy-only
    books stay quiet.
    Also speak Book remaining live RR as ``Live RR:``
    (``/portfolio_markdown`` / ``/health`` peer) so a calm opportunities
    pin cannot hide ``live RR thin`` when a held name dropped off today's
    recs. Unmarked / cost-only books stay quiet.
    """
    # True→1 must not invent a one-name / one-char OpenBB strip.
    recs_cap = _coerce_opportunity_strip_limit(
        OPPORTUNITY_MARKDOWN_RECS_STRIP if recs_n is None else recs_n,
        OPPORTUNITY_MARKDOWN_RECS_STRIP,
    )
    body_cap = _coerce_opportunity_strip_limit(
        OPPORTUNITY_MARKDOWN_BODY_CHARS if body_n is None else body_n,
        OPPORTUNITY_MARKDOWN_BODY_CHARS,
    )

    archive_res = resolve_opportunities_archive(data_dir)
    path = Path(archive_res["path"])
    pin_bit = str(archive_res.get("bit") or "").strip()
    pin_prefix = f"_Archive pin: {pin_bit}_\n\n" if pin_bit else ""
    ai_line = str(_widget_ai_health(data_dir).get("ai") or "").strip()
    ai_prefix = f"- **AI:** {ai_line}\n\n" if ai_line else ""
    laya_line = _widget_laya_label(data_dir=data_dir) or ""
    laya_prefix = f"- **LAYA:** {laya_line}\n\n" if laya_line else ""
    debate_line = _widget_debate_label(data_dir=data_dir) or ""
    debate_prefix = f"- **Debate:** {debate_line}\n\n" if debate_line else ""
    learn_line = _widget_learn_line(data_dir=data_dir)
    learn_prefix = f"- **Learn:** {learn_line}\n\n" if learn_line else ""
    last_exit_line = _widget_postmortem_line(data_dir=data_dir)
    last_exit_prefix = (
        f"- **Last exit:** {last_exit_line}\n\n" if last_exit_line else ""
    )
    live_rr_line = _widget_live_rr_line(data_dir=data_dir)
    live_rr_prefix = (
        f"- **Live RR:** {live_rr_line}\n\n" if live_rr_line else ""
    )

    def _finish(body: str, *, use_pin: bool = True) -> str:
        # Empty-archive path historically omitted the pin (no publish to age).
        head = (
            (pin_prefix if use_pin else "")
            + ai_prefix
            + laya_prefix
            + debate_prefix
            + last_exit_prefix
            + learn_prefix
            + live_rr_prefix
        )
        return f"{head}{body}" if head else body

    json_path = path if path.suffix.lower() == ".json" else path.with_suffix(".json")
    txt = path.with_suffix(".txt") if path.suffix.lower() == ".json" else path
    data: Any = None
    # Empty / damaged / missing honesty before txt preference.
    if opportunity_publish_usable(json_path):
        data = _load_json(json_path, {})
        if isinstance(data, dict):
            from stock_checker.listed_funds import clean_opportunity_sleeves

            cleaned = clean_opportunity_sleeves(data)
            if isinstance(cleaned, dict):
                data = cleaned
        if isinstance(data, dict) and not opportunity_results_have_content(data):
            return _finish(_opportunity_markdown_zero_result(data))
    elif json_path.is_file():
        # Presence alone ≠ usable — do not prefer a calm twin or invent quiet.
        return _finish("# nothing current · 0 · damaged")
    elif txt.is_file():
        # Twin alone ≠ machine publish — do not hide absent JSON.
        return _finish("# nothing current · 0 · missing")

    if txt.is_file():
        # tradermonty #737: locale/undecodable twin must not invent garbled
        # opportunity markdown (fail-open as damaged).
        try:
            raw = txt.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return _finish("# nothing current · 0 · damaged")
        from stock_checker.listed_funds import (
            listed_funds_in_report,
            listed_funds_report_block,
        )

        extra = ""
        if isinstance(data, dict) and not listed_funds_in_report(raw):
            extra = listed_funds_report_block(data).strip()
        from stock_checker.stock_universe_manager import (
            append_scan_sleeve_coverage,
            coverage_in_report,
            ensure_coverage_priced,
            scan_coverage_backfill_line,
            speak_unstamped_scan_coverage,
            upgrade_scan_coverage_in_report,
        )
        from stock_checker.market_hours import honest_scan_report_body

        scan_clock = data.get("scan_time") if isinstance(data, dict) else None
        clipped = honest_scan_report_body(
            raw,
            scan_time=scan_clock,
            scan_doc=data if isinstance(data, dict) else None,
        )
        pulse = data.get("stock_scan_pulse") if isinstance(data, dict) else None
        if not coverage_in_report(clipped):
            clipped = upgrade_scan_coverage_in_report(
                clipped,
                speak_unstamped_scan_coverage(scan_coverage_backfill_line(data)),
            )
        else:
            stamped = ""
            for raw_line in clipped.splitlines():
                if "Coverage:" in raw_line:
                    stamped = raw_line.split("Coverage:", 1)[1].strip()
                    break
            clipped = upgrade_scan_coverage_in_report(
                clipped,
                speak_unstamped_scan_coverage(
                    append_scan_sleeve_coverage(
                        ensure_coverage_priced(stamped, pulse),
                        data if isinstance(data, dict) else {},
                    )
                ),
            )
        clipped = clipped[:body_cap]
        if extra and len(clipped) + 2 + len(extra) <= body_cap:
            body = clipped.rstrip() + "\n\n" + extra + "\n"
        else:
            body = clipped
        from stock_checker.atr_risk import speak_held_live_rr_in_text
        from openbb_backend.desk import held_live_rr_bands_for_data_dir

        body = speak_held_live_rr_in_text(
            body, held_live_rr_bands_for_data_dir(data_dir)
        )
        return _finish(body)

    if path.is_file():
        data = _load_json(path, {})
        if not isinstance(data, dict):
            data = {}
        from stock_checker.listed_funds import clean_opportunity_sleeves

        cleaned = clean_opportunity_sleeves(data)
        if isinstance(cleaned, dict):
            data = cleaned
        from stock_checker.market_hours import (
            PAPER_SCAN_REPORT_HEADING,
            parse_scan_report_time,
            scan_report_session_line,
        )
        from stock_checker.stock_universe_manager import (
            scan_coverage_backfill_line,
            speak_unstamped_scan_coverage,
        )

        lines = [
            "# Latest opportunities",
            "",
            PAPER_SCAN_REPORT_HEADING,
            scan_report_session_line(
                now=parse_scan_report_time(data.get("scan_time"))
            ),
            f"Coverage: {speak_unstamped_scan_coverage(scan_coverage_backfill_line(data))}",
            "",
        ]
        shown = 0
        sleeve_prices = _scan_sleeve_price_map(
            data.get("crypto_leaders"),
            data.get("stock_breakouts"),
            data.get("listed_funds"),
        )
        from stock_checker.market_scanner import (
            crypto_leader_risk_map,
            crypto_leader_vol_map,
            listed_fund_risk_map,
            rec_with_crypto_risk,
            rec_with_crypto_vol,
            rec_with_listed_fund_risk,
        )

        crypto_vols = crypto_leader_vol_map(data)
        crypto_risks = crypto_leader_risk_map(data)
        fund_risks = listed_fund_risk_map(data)
        from openbb_backend.desk import held_live_rr_bands_for_data_dir

        live_rr_bands = held_live_rr_bands_for_data_dir(data_dir)
        for key, _label in _OPPORTUNITY_MARKDOWN_SLEEVES:
            rows = data.get(key)
            if not isinstance(rows, list):
                continue
            for row in rows:
                if shown >= recs_cap:
                    break
                if key == "recommendations":
                    row = rec_with_listed_fund_risk(
                        rec_with_crypto_risk(
                            rec_with_crypto_vol(row, crypto_vols), crypto_risks
                        ),
                        fund_risks,
                    )
                bullet = _opportunity_markdown_row(
                    row, sleeve_prices, live_rr_bands
                )
                if bullet is None:
                    continue
                lines.append(bullet)
                shown += 1
            if shown >= recs_cap:
                break
        if shown:
            body = "\n".join(lines)
        else:
            body = _opportunity_markdown_zero_result(data)
        from stock_checker.atr_risk import speak_held_live_rr_in_text
        from openbb_backend.desk import held_live_rr_bands_for_data_dir

        body = speak_held_live_rr_in_text(
            body, held_live_rr_bands_for_data_dir(data_dir)
        )
        return _finish(body)

    # No pin — nothing published to age (AI last-known still speaks).
    return _finish(
        "# No opportunity archive yet\nRun intelligent-trader scans first.",
        use_pin=False,
    )


@app.get("/opportunities_markdown")
def opportunities_markdown(
    x_api_key: Optional[str] = Header(default=None, alias="X-API-KEY"),
):
    """Latest archived opportunities (keep-newest parity with desk).

    tradermonty #700/#655 + desk Opportunities: bool/gap scores speak ``n/a``
    on the JSON fallback path (``True→1.0`` refuse). Strip/body ceilings also
    refuse bool invent (``[:15]`` / ``[:12000]`` peers). Empty Total speaks
    Screener ``nothing current · quiet|incomplete`` (+ incomplete missing
    share / vs present — tradermonty #1018/#969 peer). Empty usable JSON
    wins over a calm ``.txt`` twin so Workspace cannot hide ZERO_RESULT;
    unusable/damaged JSON also refuses the twin and speaks ``damaged``;
    absent JSON with a twin leftover speaks ``missing``
    (xang1234 #885 refuse-quiet-empty + portfolio AI). Also speaks shared
    FinRobot last-known LLM class as ``AI:`` (``/health`` /
    ``/portfolio_markdown`` / Charts peer) so Workspace opportunities cannot
    hide a dead Ollama behind a calm archive pin; ``ai_mode=off`` stays
    rules-only quiet on unreachable.     Also speaks shared desk Debate glance
    as ``Debate:`` (``/health`` ``debate`` peer) so Workspace cannot hide
    dead-LLM unavailable ownership that desk Ideas already named.
    Also speaks shared desk LAYA glance as ``LAYA:`` (``/health`` peer)
    so a calm opportunities pin cannot hide house advisory-on.
    Also speaks leftover after fees as ``Learn:`` (``/portfolio_markdown``
    peer) so Workspace opportunities cannot hide the Overview lesson.
    Also speaks Book remaining live RR as ``Live RR:``
    (``/portfolio_markdown`` / ``/health`` peer) so a held name that
    dropped off today's recs cannot hide ``live RR thin``.
    """
    _check_key(x_api_key)
    return PlainTextResponse(_opportunities_markdown_body(DATA_DIR))


def _widget_ai_health(data_dir: Path) -> dict[str, Any]:
    """FinRobot last-known LLM class for ``/health`` (no live probe).

    Shared host ``DATA_DIR`` (not Mode A ``?account=``). ``ai_mode=off``
    stays quiet. Liveness ``ok`` is unchanged — dead Ollama is honesty,
    not a down backend.
    """
    from stock_checker.ai_validate_memory import (
        ai_mode_llm_runtime_fields,
        last_llm_unreachable_detail_from_memory,
    )
    from stock_checker.trader_config import load_trader_config

    cfg = load_trader_config(data_dir)
    ai_mode = str(cfg.get("ai_mode") or "off")
    detail = (
        last_llm_unreachable_detail_from_memory(data_dir)
        if ai_mode != "off"
        else {"code": "", "at": ""}
    )
    glance = build_ai_mode_glance(
        {
            "ai_mode": ai_mode,
            "ai_model": str(cfg.get("ai_model") or "gemma4:latest"),
            "ai_multi_role": bool(cfg.get("ai_multi_role", True)),
            **ai_mode_llm_runtime_fields(detail),
        }
    )
    return {
        "ai_mode": str(glance.get("ai_mode") or "off"),
        "llm_unreachable": str(glance.get("llm_unreachable") or ""),
        "llm_unreachable_freshness": str(
            glance.get("llm_unreachable_freshness") or ""
        ),
        "llm_last_timeout": str(glance.get("llm_last_timeout") or ""),
        "llm_last_timeout_freshness": str(
            glance.get("llm_last_timeout_freshness") or ""
        ),
        "ai": str(glance.get("line") or ""),
    }


def _widget_debate_health_quiet() -> dict[str, Any]:
    """Empty Debate fields for ``/health`` (no ring / placeholder)."""
    return {
        "debate": "",
        "debate_tone": "",
        "debate_unavailable": 0,
        "debate_ring_n": 0,
        "debate_unavailable_share_pct": None,
        "debate_unavailable_share_severity": "",
        "debate_contentful_n": None,
        "debate_contentful_share_pct": None,
        "debate_contentful_share_severity": "",
        "debate_unavailable_vs_contentful_lean": "",
        "debate_unavailable_vs_contentful_lean_warn": False,
        "debate_unavailable_vs_contentful_delta_pp": None,
        "debate_unavailable_vs_contentful_delta_severity": "",
        "debate_unavailable_vs_contentful_lean_vs_delta": "",
        "debate_unavailable_vs_contentful_lean_vs_delta_warn": False,
        "debate_unavailable_vs_contentful_delta_lead": "",
        "debate_unavailable_vs_contentful_delta_lead_size": None,
        "debate_unavailable_vs_contentful_delta_lead_louder_pct": None,
        "debate_unavailable_vs_contentful_delta_lead_quieter_pct": None,
        "debate_unavailable_vs_contentful_delta_lead_size_sides": "",
    }


def _widget_debate_health(data_dir: Path) -> dict[str, Any]:
    """Desk Debate glance for ``/health`` / opportunities (FinRobot peer).

    Shared host ``DATA_DIR`` (not Mode A ``?account=``). Empty validate
    memory stays quiet (desk ``No validate debates yet · Ideas empty``
    placeholder is not Workspace content — only speak when the ring has
    contentful and/or unavailable rows). Liveness ``ok`` is unchanged —
    unavailable mix is honesty, not a down backend.

    Also stamps structured unavailable ownership cascade meta (share /
    vs contentful / lean / Δ / lead / size / named sides) so a clipped
    ``debate`` line alone cannot hide fields desk Overview already
    computed (realized ``/health`` cascade peer + portfolio AI
    speak-both-sides + xang1234 claim honesty). Display only; not a
    gate / not a live probe.

    Pass the archive scan clock so Workspace Debate matches desk Ideas.
    Without ``scan_time``, cash clash stays silent and the 96-char clip
    can name ``soft stale`` while Overview already speaks ``cash aging``.
    A missing or bool scan clock does not invent a cash clash.
    """
    quiet = _widget_debate_health_quiet()
    scan_time = _widget_archive_scan_clock(data_dir)
    glance = build_ai_debate_glance(
        data_dir, scan_time=scan_time or None
    )
    if not glance.get("ready"):
        return quiet
    line = str(glance.get("line") or "").strip()
    # Desk empty placeholder is ready for Overview link — Workspace stays quiet.
    # Preserve-defensive prefix must not make an empty ring look contentful.
    core = line
    if core.startswith("TP/SL live · "):
        core = core[len("TP/SL live · ") :]
    if not core or core.startswith("No validate debates yet"):
        return quiet
    return {
        "debate": line,
        "debate_tone": str(glance.get("tone") or ""),
        "debate_unavailable": int(glance.get("unavailable") or 0),
        "debate_ring_n": int(glance.get("ring_n") or 0),
        "debate_unavailable_share_pct": glance.get("unavailable_share_pct"),
        "debate_unavailable_share_severity": str(
            glance.get("unavailable_share_severity") or ""
        ),
        "debate_contentful_n": glance.get("contentful_n"),
        "debate_contentful_share_pct": glance.get("contentful_share_pct"),
        "debate_contentful_share_severity": str(
            glance.get("contentful_share_severity") or ""
        ),
        "debate_unavailable_vs_contentful_lean": str(
            glance.get("unavailable_vs_contentful_lean") or ""
        ),
        "debate_unavailable_vs_contentful_lean_warn": bool(
            glance.get("unavailable_vs_contentful_lean_warn")
        ),
        "debate_unavailable_vs_contentful_delta_pp": glance.get(
            "unavailable_vs_contentful_delta_pp"
        ),
        "debate_unavailable_vs_contentful_delta_severity": str(
            glance.get("unavailable_vs_contentful_delta_severity") or ""
        ),
        "debate_unavailable_vs_contentful_lean_vs_delta": str(
            glance.get("unavailable_vs_contentful_lean_vs_delta") or ""
        ),
        "debate_unavailable_vs_contentful_lean_vs_delta_warn": bool(
            glance.get("unavailable_vs_contentful_lean_vs_delta_warn")
        ),
        "debate_unavailable_vs_contentful_delta_lead": str(
            glance.get("unavailable_vs_contentful_delta_lead") or ""
        ),
        "debate_unavailable_vs_contentful_delta_lead_size": glance.get(
            "unavailable_vs_contentful_delta_lead_size"
        ),
        "debate_unavailable_vs_contentful_delta_lead_louder_pct": glance.get(
            "unavailable_vs_contentful_delta_lead_louder_pct"
        ),
        "debate_unavailable_vs_contentful_delta_lead_quieter_pct": glance.get(
            "unavailable_vs_contentful_delta_lead_quieter_pct"
        ),
        "debate_unavailable_vs_contentful_delta_lead_size_sides": str(
            glance.get("unavailable_vs_contentful_delta_lead_size_sides") or ""
        ),
    }


@app.get("/health")
def health(account: str = Query(default="")):
    """Liveness + ledger parse glance.

    Mode A: ``?account=`` checks named book health; bare stays legacy root.
    Always speaks ``ledger_status`` (``ok`` / ``missing`` / ``damaged``) for
    the resolved book so ``portfolio_exists`` alone cannot hide a corrupt
    shell (named **or** legacy — desk pin peer). Also speaks ``trades_status``
    (``ok`` / ``thin`` / ``missing`` / ``damaged``) so an ok portfolio cannot
    hide a missing/damaged/partial ``trades.jsonl`` shard (desk ledger-health
    peer).     Also speaks ``holdings_status`` (``ok`` / ``thin`` / ``missing`` /
    ``damaged``) + ``holdings_skipped`` + skipped share
    (``holdings_skipped_share_pct`` / ``_severity``) + usable remainder
    (``holdings_usable`` / ``holdings_usable_share_*``) + skipped vs usable
    lean (``holdings_skipped_vs_usable_lean``) + share Δ
    (``holdings_skipped_vs_usable_delta_*`` / ``lean_vs_delta``) + Δ lead
    (``holdings_skipped_vs_usable_delta_lead``) + Δ lead size
    (``holdings_skipped_vs_usable_delta_lead_size`` / louder|quieter %) +
    thin-shards mood + ownership share (``thin_shards`` /
    ``thin_shards_warn`` / ``thin_shards_n`` / ``thin_shards_share_*``) +
    vs-ok remainder (``thin_shards_ok`` / ``thin_shards_ok_share_*``) +
    thin vs ok lean (``thin_shards_vs_ok_lean``) + share Δ
    (``thin_shards_vs_ok_delta_*`` / ``lean_vs_delta``) + Δ lead
    (``thin_shards_vs_ok_delta_lead``) so
    ``ledger_status=ok`` cannot hide null-qty ghost lots, that absolute K ≠
    ownership of the open-lot claim set, that skipped% alone hid usable lots,
    that share labels alone hid severity agreement, that lean alone hid
    skipped%−usable% spread, that signed ±pp alone hid which sleeve owns
    the spread, that lead name alone hid how many times louder owns quieter,
    that absolute ``trades_status`` / ``holdings_status`` alone hid whether
    both shards are partial or only one is, that absolute align/clash alone
    hid whether one of two shard slots or both are thin, that thin% alone
    hid usable ok remainder, that thin vs ok share labels alone hid
    severity agreement, that lean alone hid thin%−ok% spread, or that
    signed thin%−ok% ±pp alone hid which shard sleeve owns the spread
    (Mode A Δ size moods / desk vs open; Yahoo missing share / vs present;
    Screener vs present; portfolio AI count≠share / speak-both-sides).
    Opportunities / scan archive stay shared (not reported here).
    Also speaks shared FinRobot last-known LLM class (``ai_mode`` /
    ``llm_unreachable`` / ``llm_unreachable_freshness`` / ``ai``) from AI
    validate memory so ``ok: true`` cannot hide a dead Ollama while Ops
    glance already named ``unreachable · connect`` (not a live probe;
    ``ai_mode=off`` stays quiet; Mode A ``?account=`` does not fork AI
    memory).     Also speaks shared desk Debate glance (``debate`` /
    ``debate_tone`` + unavailable ownership cascade meta) so ``ok: true``
    cannot hide dead-LLM unavailable ownership that desk Ideas already
    named (opportunities ``Debate:`` peer; empty ring quiet; Mode A does
    not fork AI memory; clipped line alone ≠ structured share/lean/Δ).
    Also speaks shared desk LAYA glance (``laya`` / ``laya_tone``) so
    ``ok: true`` cannot hide house advisory-on that Overview already
    named. Off still speaks ``off · no LAYA/JEV URL``. LAYA uses the
    latest scan clock; a missing or bool scan clock does not invent a
    cash clash.
    Also speaks leftover after fees (``learn`` / ``learn_tone``) so
    ``ok: true`` cannot hide the Overview lesson markdown already named.
    Empty books stay quiet. Mode A uses that ledger.
    Also speaks realized close-evidence status (``realized_status`` /
    ``realized`` + unreadable share cascade) so ``ok: true`` cannot hide
    incomplete sell P&Ls that Overview / markdown / table sentinels
    already name (tradermonty short-income unresolved; Mode A uses that
    ledger's trades; missing/damaged fills stay on ``trades_status``).
    Also speaks Book remaining live RR (``live_rr`` / ``live_rr_ready``)
    so ``ok: true`` cannot hide ``live RR thin`` that Paper Holdings and
    ``/portfolio_markdown`` already named. Unmarked / cost-only books stay
    quiet. Mode A uses that ledger. Display only.
    """
    aid = _normalize_widget_account(account)
    book = _widget_ledger_dir(aid)
    ledger = build_ledger_health(book)
    ledger_ok = _widget_ledger_file_status(aid) == "ok"
    trades_st = _widget_trades_file_status(aid)
    holdings_st = _widget_holdings_status(aid)
    (
        thin_shards,
        thin_shards_warn,
        thin_shards_n,
        thin_shards_share_pct,
        thin_shards_share_severity,
        thin_shards_ok,
        thin_shards_ok_share_pct,
        thin_shards_ok_share_severity,
        thin_shards_vs_ok_lean,
        thin_shards_vs_ok_lean_warn,
        thin_shards_vs_ok_delta_pp,
        thin_shards_vs_ok_delta_severity,
        thin_shards_vs_ok_lean_vs_delta,
        thin_shards_vs_ok_lean_vs_delta_warn,
        thin_shards_vs_ok_delta_lead,
    ) = ledger_thin_shards_bit(trades_st, holdings_st)
    out: Dict[str, Any] = {
        "ok": True,
        "time": datetime.utcnow().isoformat() + "Z",
        "portfolio_exists": (book / "portfolio.json").exists(),
        "ledger": ledger.get("line") or "ledger none",
        "ledger_severity": ledger.get("severity") or "",
        "ledger_status": _widget_ledger_file_status(aid),
        "trades_status": trades_st,
        "holdings_status": holdings_st,
        "thin_shards": thin_shards,
        "thin_shards_warn": thin_shards_warn,
        "thin_shards_n": thin_shards_n,
        "thin_shards_share_pct": thin_shards_share_pct,
        "thin_shards_share_severity": thin_shards_share_severity,
        "thin_shards_ok": thin_shards_ok,
        "thin_shards_ok_share_pct": thin_shards_ok_share_pct,
        "thin_shards_ok_share_severity": thin_shards_ok_share_severity,
        "thin_shards_vs_ok_lean": thin_shards_vs_ok_lean,
        "thin_shards_vs_ok_lean_warn": thin_shards_vs_ok_lean_warn,
        "thin_shards_vs_ok_delta_pp": thin_shards_vs_ok_delta_pp,
        "thin_shards_vs_ok_delta_severity": thin_shards_vs_ok_delta_severity,
        "thin_shards_vs_ok_lean_vs_delta": thin_shards_vs_ok_lean_vs_delta,
        "thin_shards_vs_ok_lean_vs_delta_warn": (
            thin_shards_vs_ok_lean_vs_delta_warn
        ),
        "thin_shards_vs_ok_delta_lead": thin_shards_vs_ok_delta_lead,
        "holdings_skipped": int(ledger.get("holdings_skipped") or 0)
        if ledger_ok
        else 0,
        "holdings_skipped_share_pct": ledger.get("holdings_skipped_share_pct"),
        "holdings_skipped_share_severity": ledger.get(
            "holdings_skipped_share_severity"
        )
        or "",
        "holdings_usable": int(ledger.get("holdings_usable") or 0)
        if ledger_ok
        else 0,
        "holdings_usable_share_pct": ledger.get("holdings_usable_share_pct"),
        "holdings_usable_share_severity": ledger.get(
            "holdings_usable_share_severity"
        )
        or "",
        "holdings_skipped_vs_usable_lean": ledger.get(
            "holdings_skipped_vs_usable_lean"
        )
        or "",
        "holdings_skipped_vs_usable_lean_warn": bool(
            ledger.get("holdings_skipped_vs_usable_lean_warn")
        )
        if ledger_ok
        else False,
        "holdings_skipped_vs_usable_delta_pp": ledger.get(
            "holdings_skipped_vs_usable_delta_pp"
        ),
        "holdings_skipped_vs_usable_delta_severity": ledger.get(
            "holdings_skipped_vs_usable_delta_severity"
        )
        or "",
        "holdings_skipped_vs_usable_lean_vs_delta": ledger.get(
            "holdings_skipped_vs_usable_lean_vs_delta"
        )
        or "",
        "holdings_skipped_vs_usable_lean_vs_delta_warn": bool(
            ledger.get("holdings_skipped_vs_usable_lean_vs_delta_warn")
        )
        if ledger_ok
        else False,
        "holdings_skipped_vs_usable_delta_lead": ledger.get(
            "holdings_skipped_vs_usable_delta_lead"
        )
        or "",
        "holdings_skipped_vs_usable_delta_lead_size": ledger.get(
            "holdings_skipped_vs_usable_delta_lead_size"
        ),
        "holdings_skipped_vs_usable_delta_lead_size_louder_pct": ledger.get(
            "holdings_skipped_vs_usable_delta_lead_size_louder_pct"
        ),
        "holdings_skipped_vs_usable_delta_lead_size_quieter_pct": ledger.get(
            "holdings_skipped_vs_usable_delta_lead_size_quieter_pct"
        ),
    }
    out.update(_widget_ai_health(DATA_DIR))
    # Desk LAYA glance on /health so Workspace cannot hide house
    # advisory-on while Overview already named it (markdown LAYA: peer).
    out.update(_widget_laya_health(DATA_DIR))
    # FinRobot + portfolio AI: desk Debate glance on /health so Workspace
    # liveness cannot hide dead-LLM unavailable ownership (opportunities
    # Debate: peer; Mode A does not fork AI memory).
    out.update(_widget_debate_health(DATA_DIR))
    # tradermonty + portfolio AI: realized thin / n/a on /health so
    # Workspace liveness cannot hide incomplete close evidence after
    # markdown / table sentinels already spoke (Mode A ledger-aware).
    out.update(_widget_realized_health(aid))
    # Portfolio AI: leftover after fees on /health so Workspace liveness
    # cannot hide the Overview lesson markdown already named.
    out.update(_widget_learn_health(aid))
    # Portfolio AI: newest closed round on /health so Workspace liveness
    # cannot hide the Overview last-exit markdown already named.
    out.update(_widget_postmortem_health(aid))
    # Portfolio AI: Book remaining live RR on /health so Workspace
    # liveness cannot hide live RR thin that holdings / markdown already
    # named.
    out.update(_widget_live_rr_health(aid))
    if aid:
        out["account"] = aid
    return out
