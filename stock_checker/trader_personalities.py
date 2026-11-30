"""Mode B trader personalities — separate ledgers, shared scan archive.

Three race books (control stays on host root; challengers use named accounts):

- ``momentum`` — loose gates, AI validate without multi-role
- ``defensive`` — regime + RS + breadth + multi-role (old freeze stack)
- host / legacy root — control (Ops knobs; usually the unlocked desk)

Followers set ``ASC_ACCOUNT`` + ``ASC_FOLLOW_SCAN=1`` + ``ASC_SHARED_DATA=/data``
so they trade the lead scanner's ``archive/opportunities_latest.json`` without
fighting the archive pin.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from stock_checker.paper_accounts import (
    AccountIdError,
    ensure_account_ledger,
    ledger_dir,
    normalize_account_id,
)

# Challenger account ids (host root remains control).
PERSONALITY_IDS: tuple[str, ...] = ("momentum", "defensive")

PERSONALITY_CONFIGS: dict[str, dict[str, Any]] = {
    "momentum": {
        "ai_mode": "validate",
        "ai_model": "gemma4:latest",
        "ai_multi_role": False,
        "regime_gate": False,
        "rs_gate": False,
        "breadth_gate": False,
        "fee_preset": "revolut_standard",
        "max_positions": 5,
        "min_hold_hours": 24.0,
        "promote_experiment_strategy": False,
        "personality": "momentum",
        "personality_note": "Loose gates — chase scan names; AI validate, no multi-role.",
    },
    "defensive": {
        "ai_mode": "validate",
        "ai_model": "gemma4:latest",
        "ai_multi_role": True,
        "regime_gate": True,
        "rs_gate": True,
        "breadth_gate": True,
        "fee_preset": "revolut_standard",
        "max_positions": 5,
        "min_hold_hours": 24.0,
        "promote_experiment_strategy": False,
        "personality": "defensive",
        "personality_note": "Strict soft gates + multi-role — stay flat in risk-off.",
    },
}


@dataclass(frozen=True)
class TraderPaths:
    """Ledger vs shared market state for Mode B."""

    ledger_dir: Path
    shared_dir: Path
    account_id: str
    follow_scan: bool
    personality: str


def _env_bool(name: str, default: bool = False) -> bool:
    """Junk keeps ``default`` (never invent Mode-B follow-scan on)."""
    from stock_checker.env_bool import env_bool

    return env_bool(name, default)


def resolve_trader_paths(
    *,
    data_dir: str | Path | None = None,
    account: str | None = None,
    shared: str | Path | None = None,
    follow_scan: bool | None = None,
) -> TraderPaths:
    """Resolve ledger + shared dirs from env or explicit args."""
    root = Path(data_dir or os.getenv("DATA_DIR") or "/data")
    shared_raw = shared if shared is not None else os.getenv("ASC_SHARED_DATA")
    account_raw = account if account is not None else os.getenv("ASC_ACCOUNT", "")
    try:
        aid = normalize_account_id(account_raw or "")
    except AccountIdError:
        aid = ""

    if aid:
        shared_dir = Path(shared_raw) if shared_raw else root
        ledger = ledger_dir(shared_dir, aid)
        personality = str(
            PERSONALITY_CONFIGS.get(aid, {}).get("personality") or aid
        )
    else:
        shared_dir = Path(shared_raw) if shared_raw else root
        ledger = root
        personality = "control"

    if follow_scan is None:
        follow_scan = _env_bool("ASC_FOLLOW_SCAN", default=bool(aid))

    return TraderPaths(
        ledger_dir=ledger,
        shared_dir=shared_dir,
        account_id=aid,
        follow_scan=bool(follow_scan) and bool(aid),
        personality=personality,
    )


def personality_config(account_id: str) -> dict[str, Any]:
    """Return a copy of the personality Ops overlay (empty if unknown)."""
    aid = str(account_id or "").strip().lower()
    base = PERSONALITY_CONFIGS.get(aid)
    return dict(base) if isinstance(base, dict) else {}


def seed_personality_ledgers(
    data_dir: str | Path,
    *,
    capital: float = 100_000.0,
    ids: tuple[str, ...] | None = None,
) -> list[Path]:
    """Create named ledgers + trader_config.json for each personality."""
    from stock_checker.trader_config import save_trader_config

    root = Path(data_dir)
    root.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []
    for aid in ids or PERSONALITY_IDS:
        cfg = personality_config(aid)
        if not cfg:
            continue
        path = ensure_account_ledger(root, aid)
        portfolio = path / "portfolio.json"
        if not portfolio.exists():
            from datetime import datetime

            doc = {
                "initial_cash": float(capital),
                "cash": float(capital),
                "commission_rate": 0.0025,
                "commission_min_eur": 1.0,
                "fee_preset": "revolut_standard",
                "holdings": {},
                "avg_buy_price": {},
                "total_fees_paid": 0.0,
                "fee_allowance_month": datetime.now().strftime("%Y-%m"),
                "fee_allowance_used": 0,
                "free_legs_per_month": 1,
                "personality": aid,
                "last_updated": datetime.now().isoformat(),
            }
            portfolio.write_text(json.dumps(doc, indent=2), encoding="utf-8")
            (path / "trades.jsonl").write_text("", encoding="utf-8")
            (path / "entry_times.json").write_text("{}", encoding="utf-8")
        save_trader_config(path, cfg)
        created.append(path)
    return created


def load_shared_scan_results(shared_dir: str | Path) -> dict[str, Any] | None:
    """Load lead scanner publish from shared archive (follow mode)."""
    latest = Path(shared_dir) / "archive" / "opportunities_latest.json"
    if not latest.is_file():
        return None
    try:
        doc = json.loads(latest.read_text(encoding="utf-8") or "{}")
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(doc, dict):
        return None
    return doc
