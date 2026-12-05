#!/usr/bin/env python3

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from stock_checker.technical_indicators import coerce_nonneg_int, coerce_unix_ts


def _coerce_load_limit(value: object) -> Optional[int]:
    """Positive recent-row strip, or None (no strip) when bool/gap/≤0.

    tradermonty #700/#655 + xang1234/portfolio AI: ``True→1`` / ``int(True)``
    must not invent a one-row recent-fill / findings strip after MarketScanner
    strip knobs already refused thin packaging.
    """
    n = coerce_nonneg_int(value)
    if n is None or n < 1:
        return None
    return n


def _load_unix_ts_map(path: Path) -> Dict[str, float]:
    """Load ``{symbol: unix_ts}`` maps used for min-hold / rebuy cooldown.

    tradermonty #927 session-date validate before replay + #498/#753 lean
    wrong-container refuse + xang1234/portfolio AI claim honesty: a list /
    null / non-object file must not look like a calm empty map, and
    ``True→1.0`` (~1970) / gap / NaN stamps must not invent past-min-hold or
    cleared rebuy cooldown when the trader later coerces at use-site only
    for some paths. Unreadable stamps are dropped (missing ≠ epoch invent).
    """
    if not path.exists():
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    out: Dict[str, float] = {}
    for raw_sym, raw_ts in data.items():
        if raw_sym is None:
            continue
        sym = str(raw_sym).strip()
        if not sym:
            continue
        ts = coerce_unix_ts(raw_ts)
        if ts is None:
            continue
        out[sym] = ts
    return out


class DataPersistence:
    """Handle persistent storage of portfolio, trades, and findings."""

    def __init__(self, data_dir: str = "/data"):
        """
        Initialize persistence layer.

        Args:
            data_dir: Directory to store persistent data (default: /data for container volume)
        """
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)

        self.portfolio_file = self.data_dir / "portfolio.json"
        self.trades_file = self.data_dir / "trades.jsonl"
        self.findings_file = self.data_dir / "findings.jsonl"
        self.state_file = self.data_dir / "state.json"
        self.entry_times_file = self.data_dir / "entry_times.json"
        self.exit_times_file = self.data_dir / "exit_times.json"
        self.scanned_symbols_file = self.data_dir / "scanned_symbols.json"

    def save_portfolio(self, portfolio_data: Dict):
        """Save current portfolio state."""
        portfolio_data["last_updated"] = datetime.now().isoformat()
        with open(self.portfolio_file, "w", encoding="utf-8") as f:
            json.dump(portfolio_data, f, indent=2)

    def load_portfolio(self) -> Optional[Dict]:
        """Load portfolio state from disk."""
        if self.portfolio_file.exists():
            with open(self.portfolio_file, encoding="utf-8") as f:
                return json.load(f)
        return None

    def append_trade(self, trade: Dict):
        """Append a trade to the trades log (JSONL format for streaming)."""
        trade["timestamp"] = trade.get("timestamp", datetime.now().isoformat())
        with open(self.trades_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(trade) + "\n")

    def load_trades(self, limit: Optional[int] = None) -> List[Dict]:
        """Load trades from disk."""
        if not self.trades_file.exists():
            return []

        trades = []
        with open(self.trades_file, encoding="utf-8") as f:
            for line in f:
                trades.append(json.loads(line.strip()))

        lim = _coerce_load_limit(limit)
        if lim is not None:
            return trades[-lim:]
        return trades

    def append_finding(self, finding: Dict):
        """
        Append a market finding/signal to the findings log.

        Finding format:
        {
            "timestamp": "2025-11-29T17:30:00",
            "symbol": "BTC-USD",
            "action": "BUY",
            "confidence": "HIGH",
            "score": 35,
            "price": 90924.55,
            "reasons": ["Strong momentum", "Near 52-week low"],
            "executed": true/false,
            "ai_validated": true/false
        }
        """
        finding["timestamp"] = finding.get("timestamp", datetime.now().isoformat())
        with open(self.findings_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(finding) + "\n")

    def load_findings(
        self,
        limit: Optional[int] = None,
        symbol: Optional[str] = None,
        action: Optional[str] = None
    ) -> List[Dict]:
        """Load findings from disk with optional filters."""
        if not self.findings_file.exists():
            return []

        findings = []
        with open(self.findings_file, encoding="utf-8") as f:
            for line in f:
                finding = json.loads(line.strip())

                # Apply filters
                if symbol and finding.get("symbol") != symbol:
                    continue
                if action and finding.get("action") != action:
                    continue

                findings.append(finding)

        lim = _coerce_load_limit(limit)
        if lim is not None:
            return findings[-lim:]
        return findings

    def save_state(self, state: Dict):
        """Save general application state."""
        state["last_updated"] = datetime.now().isoformat()
        with open(self.state_file, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)

    def load_state(self) -> Optional[Dict]:
        """Load application state."""
        if self.state_file.exists():
            with open(self.state_file, encoding="utf-8") as f:
                return json.load(f)
        return None

    def save_entry_times(self, entry_times: Dict[str, float]):
        """Save position entry times."""
        with open(self.entry_times_file, "w", encoding="utf-8") as f:
            json.dump(entry_times, f, indent=2)

    def load_entry_times(self) -> Dict[str, float]:
        """Load position entry times from disk (usable unix stamps only)."""
        return _load_unix_ts_map(self.entry_times_file)

    def save_exit_times(self, exit_times: Dict[str, float]):
        """Save last exit timestamps (anti rebuy cooldown)."""
        with open(self.exit_times_file, "w", encoding="utf-8") as f:
            json.dump(exit_times, f, indent=2)

    def load_exit_times(self) -> Dict[str, float]:
        """Load last exit timestamps from disk (usable unix stamps only)."""
        return _load_unix_ts_map(self.exit_times_file)

    def track_scanned_symbol(self, symbol: str, source: str):
        """
        Track a scanned symbol with its source.
        
        Args:
            symbol: Symbol like 'BTC-USD' or 'AAPL'
            source: 'crypto' or 'paper'
        """
        # Load existing symbols
        scanned_symbols = self.load_scanned_symbols()
        
        # Update or add symbol
        scanned_symbols[symbol] = {
            "source": source,
            "last_scanned": datetime.now().isoformat(),
            "first_scanned": scanned_symbols.get(symbol, {}).get("first_scanned", datetime.now().isoformat())
        }
        
        # Save back to disk
        with open(self.scanned_symbols_file, "w", encoding="utf-8") as f:
            json.dump(scanned_symbols, f, indent=2)

    def track_scanned_symbols_batch(self, symbols: List[str], source: str):
        """
        Track multiple symbols at once (more efficient for batch scans).
        
        Args:
            symbols: List of symbols
            source: 'crypto' or 'paper'
        """
        scanned_symbols = self.load_scanned_symbols()
        now = datetime.now().isoformat()
        
        for symbol in symbols:
            if symbol not in scanned_symbols:
                scanned_symbols[symbol] = {
                    "source": source,
                    "last_scanned": now,
                    "first_scanned": now
                }
            else:
                scanned_symbols[symbol]["last_scanned"] = now
                # Keep existing first_scanned timestamp
        
        # Save back to disk
        with open(self.scanned_symbols_file, "w", encoding="utf-8") as f:
            json.dump(scanned_symbols, f, indent=2)

    def load_scanned_symbols(self) -> Dict[str, Dict]:
        """
        Load all scanned symbols with their source information.
        
        Returns:
            Dict mapping symbol -> {
                "source": "crypto" | "paper",
                "last_scanned": "2025-11-30T15:00:00",
                "first_scanned": "2025-11-30T10:00:00"
            }
        """
        if self.scanned_symbols_file.exists():
            with open(self.scanned_symbols_file, encoding="utf-8") as f:
                return json.load(f)
        return {}

    def get_symbol_source(self, symbol: str) -> Optional[str]:
        """
        Get the source (crypto/paper) for a symbol.
        
        Returns:
            'crypto', 'paper', or None if not found
        """
        scanned_symbols = self.load_scanned_symbols()
        return scanned_symbols.get(symbol, {}).get("source")

    def get_summary(self) -> Dict:
        """Get a summary of all stored data."""
        trades = self.load_trades()
        findings = self.load_findings()
        portfolio = self.load_portfolio()
        state = self.load_state()

        return {
            "data_directory": str(self.data_dir),
            "total_trades": len(trades),
            "total_findings": len(findings),
            "portfolio_exists": portfolio is not None,
            "state_exists": state is not None,
            "files": {
                "portfolio": str(self.portfolio_file),
                "trades": str(self.trades_file),
                "findings": str(self.findings_file),
                "state": str(self.state_file),
            }
        }

    def export_csv(self, output_dir: Optional[str] = None):
        """Export data to CSV files for analysis."""
        import csv

        output_dir = Path(output_dir or self.data_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        # Export trades
        trades = self.load_trades()
        if trades:
            trades_csv = output_dir / "trades.csv"
            with open(trades_csv, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=trades[0].keys())
                writer.writeheader()
                writer.writerows(trades)

        # Export findings
        findings = self.load_findings()
        if findings:
            findings_csv = output_dir / "findings.csv"
            with open(findings_csv, "w", newline="", encoding="utf-8") as f:
                # Flatten nested lists/dicts
                flattened = []
                for finding in findings:
                    flat = finding.copy()
                    if "reasons" in flat:
                        flat["reasons"] = "; ".join(flat["reasons"])
                    flattened.append(flat)

                writer = csv.DictWriter(f, fieldnames=flattened[0].keys())
                writer.writeheader()
                writer.writerows(flattened)

        return {
            "trades_csv": str(output_dir / "trades.csv") if trades else None,
            "findings_csv": str(output_dir / "findings.csv") if findings else None,
        }
