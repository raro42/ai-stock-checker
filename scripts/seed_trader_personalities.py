#!/usr/bin/env python3
"""Seed Mode B personality ledgers (momentum + defensive) under data/accounts/."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from stock_checker.trader_personalities import (  # noqa: E402
    PERSONALITY_IDS,
    seed_personality_ledgers,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Create momentum/defensive paper books + personality configs"
    )
    parser.add_argument(
        "--data-dir",
        default="data",
        help="Shared host data root (default: data)",
    )
    parser.add_argument(
        "--capital",
        type=float,
        default=100_000.0,
        help="Starting cash per personality (default: 100000)",
    )
    args = parser.parse_args()
    root = Path(args.data_dir)
    paths = seed_personality_ledgers(root, capital=float(args.capital))
    print(f"Seeded {len(paths)} personality ledger(s) under {root}/accounts/")
    for path in paths:
        print(f"  - {path}")
    print("Ids:", ", ".join(PERSONALITY_IDS))
    print(
        "Start challengers: "
        "docker compose --profile personalities up -d --build "
        "trader-momentum trader-defensive"
    )


if __name__ == "__main__":
    main()
