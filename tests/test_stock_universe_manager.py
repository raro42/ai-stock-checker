"""Offline tests for curated universe seed merge."""

from datetime import datetime
from pathlib import Path

from stock_checker.stock_universe_manager import (
    StockUniverseManager,
    append_scan_sleeve_coverage,
    count_live_paper_scan_names,
    count_stock_cycle_progress,
    coverage_in_report,
    ensure_coverage_priced,
    format_scan_coverage_line,
    format_scan_cycle_line,
    inject_scan_coverage_into_report,
    join_scan_coverage_line,
    upgrade_scan_coverage_in_report,
    listing_venue,
    pulse_coverage_backfill,
    scan_coverage_backfill_line,
    scan_sleeve_coverage_bits,
    sleeve_scan_coverage_bit,
    speak_unstamped_scan_coverage,
)


def test_ensure_curated_seed_adds_missing_and_drops_pxd(tmp_path: Path):
    mgr = StockUniverseManager(data_dir=str(tmp_path))
    # Seed already ran on empty; force a thin universe with dead ticker.
    mgr.universe = {
        "last_updated": "",
        "total_stocks": 1,
        "stocks": {
            "PXD": {"sector": "energy", "exchange": "NASDAQ", "added": "x"},
            "AAPL": {"sector": "technology", "exchange": "NASDAQ", "added": "x"},
            "OR.PA": {"sector": "luxury", "exchange": "EURONEXT", "added": "x"},
        },
        "sectors": {"energy": ["PXD"], "technology": ["AAPL"], "luxury": ["OR.PA"]},
        "exchanges": {"NASDAQ": ["PXD", "AAPL"], "EURONEXT": ["OR.PA"]},
    }
    mgr._save_universe()
    added = mgr.ensure_curated_seed()
    assert "PXD" not in mgr.universe["stocks"]
    assert "OR.PA" not in mgr.universe["stocks"]
    assert "IBM" in mgr.universe["stocks"]
    assert "AAPL" in mgr.universe["stocks"]
    assert "SAP.DE" in mgr.universe["stocks"]
    assert "4GLD.DE" in mgr.universe["stocks"]
    assert "VWCE.DE" in mgr.universe["stocks"]
    assert "AIR.PA" not in mgr.universe["stocks"]
    assert "MC.PA" not in mgr.universe["stocks"]
    assert mgr.universe["stocks"]["4GLD.DE"]["sector"] == "metal"
    assert added >= 1


def test_discover_yahoo_movers_empty_does_not_stamp_cache(tmp_path: Path, monkeypatch):
    mgr = StockUniverseManager(data_dir=str(tmp_path))
    prior = "2026-09-01T00:00:00"
    mgr.universe.setdefault("meta", {})
    mgr.universe["meta"]["last_yahoo_discovery"] = prior
    mgr.universe["meta"]["last_yahoo_added"] = 3
    mgr._save_universe()
    names = list(mgr.universe["stocks"].keys())[:5]

    def empty_report(*, per_screen: int = 25):
        return [], 0, 3, 0

    monkeypatch.setattr(
        "stock_checker.yahoo_universe_discovery.discover_yahoo_mover_report",
        empty_report,
    )
    added = mgr.discover_yahoo_movers()
    assert added == 0
    meta = mgr.universe["meta"]
    assert meta["last_yahoo_discovery"] == prior
    assert meta["last_yahoo_discovery_status"] == "failed"
    assert meta["last_yahoo_added"] == 3
    assert "last_yahoo_discovery_fail" in meta
    # xang1234 #744: fail lease stamped UTC Z (not naive local isoformat).
    assert str(meta["last_yahoo_discovery_fail"]).endswith("Z")
    assert meta.get("yahoo_discovery_fail_streak") == 1
    assert meta.get("last_yahoo_discovery_error") == "empty"
    for n in names:
        assert n in mgr.universe["stocks"]
    assert meta.get("last_yahoo_screens_ok") == 0
    assert meta.get("last_yahoo_screens_failed") == 3
    assert meta.get("last_yahoo_claim_drops") == 0
    # Cooling hold: second call must not dispatch / bump (#642 not spent).
    assert mgr.discover_yahoo_movers(force=True) == 0
    assert mgr.universe["meta"]["yahoo_discovery_fail_streak"] == 1
    # After backoff expires, a real fail bumps streak (#639 Failed-N×).
    mgr.universe["meta"]["last_yahoo_discovery_fail"] = "2020-01-01T00:00:00"
    mgr._save_universe()
    assert mgr.discover_yahoo_movers() == 0
    assert mgr.universe["meta"]["yahoo_discovery_fail_streak"] == 2


def test_discover_yahoo_movers_plan_held_after_backoff(
    tmp_path: Path, monkeypatch
):
    """FinRobot #119: plan wall holds even after backoff + force."""
    mgr = StockUniverseManager(data_dir=str(tmp_path))
    mgr.universe.setdefault("meta", {})
    mgr.universe["meta"].update(
        {
            "last_yahoo_discovery": "2026-09-01T00:00:00",
            "last_yahoo_discovery_status": "failed",
            "last_yahoo_discovery_fail": "2020-01-01T00:00:00",
            "last_yahoo_discovery_error": "plan",
            "yahoo_discovery_fail_streak": 3,
        }
    )
    mgr._save_universe()
    calls = {"n": 0}

    def boom(*, per_screen: int = 25):
        calls["n"] += 1
        raise RuntimeError("HTTP 402 Payment Required")

    monkeypatch.setattr(
        "stock_checker.yahoo_universe_discovery.discover_yahoo_mover_report",
        boom,
    )
    assert mgr.discover_yahoo_movers(force=True) == 0
    assert calls["n"] == 0
    assert mgr.universe["meta"]["yahoo_discovery_fail_streak"] == 3
    assert mgr.universe["meta"]["last_yahoo_discovery_error"] == "plan"


def test_discover_yahoo_movers_majority_fail_discards_leftovers(
    tmp_path: Path, monkeypatch
):
    mgr = StockUniverseManager(data_dir=str(tmp_path))
    prior = "2026-09-01T00:00:00"
    mgr.universe.setdefault("meta", {})
    mgr.universe["meta"]["last_yahoo_discovery"] = prior
    mgr.universe["meta"]["last_yahoo_added"] = 3
    mgr._save_universe()

    def thin_report(*, per_screen: int = 25):
        return ["ZZZZFAKE"], 1, 2, 0

    monkeypatch.setattr(
        "stock_checker.yahoo_universe_discovery.discover_yahoo_mover_report",
        thin_report,
    )
    added = mgr.discover_yahoo_movers()
    assert added == 0
    meta = mgr.universe["meta"]
    assert meta["last_yahoo_discovery"] == prior
    assert meta["last_yahoo_discovery_status"] == "failed"
    assert "ZZZZFAKE" not in mgr.universe["stocks"]
    assert meta["last_yahoo_screens_ok"] == 1
    assert meta["last_yahoo_screens_failed"] == 2
    assert meta.get("last_yahoo_discovery_error") == "thin"


def test_discover_yahoo_movers_timeout_class(tmp_path: Path, monkeypatch):
    """xang1234 #639: hung screens speak timeout, not quiet empty."""
    mgr = StockUniverseManager(data_dir=str(tmp_path))
    prior = "2026-09-01T00:00:00"
    mgr.universe.setdefault("meta", {})
    mgr.universe["meta"]["last_yahoo_discovery"] = prior
    mgr._save_universe()

    def timeout_report(*, per_screen: int = 25):
        return [], 0, 3, 3

    monkeypatch.setattr(
        "stock_checker.yahoo_universe_discovery.discover_yahoo_mover_report",
        timeout_report,
    )
    assert mgr.discover_yahoo_movers() == 0
    meta = mgr.universe["meta"]
    assert meta["last_yahoo_discovery_status"] == "failed"
    assert meta.get("last_yahoo_discovery_error") == "timeout"


def test_discover_yahoo_movers_inflight_class(tmp_path: Path, monkeypatch):
    """Refused second Yahoo spend speaks inflight, not a fresh timeout."""
    mgr = StockUniverseManager(data_dir=str(tmp_path))
    mgr.universe.setdefault("meta", {})
    mgr.universe["meta"]["last_yahoo_discovery"] = "2026-09-01T00:00:00"
    mgr._save_universe()

    def held_report(*, per_screen: int = 25):
        return [], 0, 3, 0, 3

    monkeypatch.setattr(
        "stock_checker.yahoo_universe_discovery.discover_yahoo_mover_report",
        held_report,
    )
    assert mgr.discover_yahoo_movers() == 0
    meta = mgr.universe["meta"]
    assert meta.get("last_yahoo_discovery_error") == "inflight"
    assert meta.get("last_yahoo_inflight_fails") == 3
    assert meta.get("last_yahoo_timeout_fails") == 0
    # xang1234 #848: pure lease wait must not invent a fail stamp / streak.
    assert meta.get("last_yahoo_discovery_fail") in (None, "")
    assert meta.get("yahoo_discovery_fail_streak", 0) == 0


def test_discover_yahoo_movers_lease_wait_preserves_fail_budget(
    tmp_path: Path, monkeypatch
):
    """xang1234 #848: inflight-only fails preserve prior streak + fail stamp."""
    mgr = StockUniverseManager(data_dir=str(tmp_path))
    prior_fail = "2026-09-01T12:00:00+00:00"
    mgr.universe.setdefault("meta", {})
    mgr.universe["meta"]["last_yahoo_discovery"] = "2026-08-01T00:00:00"
    mgr.universe["meta"]["last_yahoo_discovery_fail"] = prior_fail
    mgr.universe["meta"]["yahoo_discovery_fail_streak"] = 2
    mgr._save_universe()

    def held_report(*, per_screen: int = 25):
        return [], 0, 3, 0, 3

    monkeypatch.setattr(
        "stock_checker.yahoo_universe_discovery.discover_yahoo_mover_report",
        held_report,
    )
    assert mgr.discover_yahoo_movers(force=True) == 0
    meta = mgr.universe["meta"]
    assert meta.get("last_yahoo_discovery_error") == "inflight"
    assert meta.get("yahoo_discovery_fail_streak") == 2
    assert meta.get("last_yahoo_discovery_fail") == prior_fail


def test_discover_yahoo_movers_timeout_inflight_mix_sides(
    tmp_path: Path, monkeypatch
):
    """Persist both spend sides when mix fails (winner alone hid the other)."""
    mgr = StockUniverseManager(data_dir=str(tmp_path))
    mgr.universe.setdefault("meta", {})
    mgr.universe["meta"]["last_yahoo_discovery"] = "2026-09-01T00:00:00"
    mgr._save_universe()

    def mix_report(*, per_screen: int = 25):
        return [], 0, 3, 1, 2

    monkeypatch.setattr(
        "stock_checker.yahoo_universe_discovery.discover_yahoo_mover_report",
        mix_report,
    )
    assert mgr.discover_yahoo_movers() == 0
    meta = mgr.universe["meta"]
    assert meta.get("last_yahoo_discovery_error") == "inflight"
    assert meta.get("last_yahoo_timeout_fails") == 1
    assert meta.get("last_yahoo_inflight_fails") == 2


def test_discover_yahoo_movers_403_does_not_raise(tmp_path: Path, monkeypatch):
    mgr = StockUniverseManager(data_dir=str(tmp_path))
    prior = "2026-09-01T00:00:00"
    mgr.universe.setdefault("meta", {})
    mgr.universe["meta"]["last_yahoo_discovery"] = prior
    mgr._save_universe()

    def boom(*, per_screen: int = 25):
        raise RuntimeError("HTTP Error 403: Forbidden")

    monkeypatch.setattr(
        "stock_checker.yahoo_universe_discovery.discover_yahoo_mover_report",
        boom,
    )
    added = mgr.discover_yahoo_movers()
    assert added == 0
    assert mgr.universe["meta"]["last_yahoo_discovery"] == prior
    assert mgr.universe["meta"]["last_yahoo_discovery_status"] == "failed"


def test_yahoo_discovery_due_failed_skips_success_age_throttle(tmp_path: Path):
    mgr = StockUniverseManager(data_dir=str(tmp_path))
    mgr.universe.setdefault("meta", {})
    mgr.universe["meta"]["last_yahoo_discovery"] = datetime.now().isoformat()
    mgr.universe["meta"]["last_yahoo_discovery_status"] = "ok"
    assert mgr.yahoo_discovery_due(max_age_hours=24) is False
    # Failed without fail stamp → retry immediately.
    mgr.universe["meta"]["last_yahoo_discovery_status"] = "failed"
    assert mgr.yahoo_discovery_due(max_age_hours=24) is True
    # Fresh fail stamp → cool down inside 1h backoff.
    mgr.universe["meta"]["last_yahoo_discovery_fail"] = datetime.now().isoformat()
    assert mgr.yahoo_discovery_due(max_age_hours=24) is False


def test_discover_yahoo_movers_held_backoff_not_spent(
    tmp_path: Path, monkeypatch
):
    """xang1234 #642: cooling fail backoff never dispatches — force ≠ thrash."""
    mgr = StockUniverseManager(data_dir=str(tmp_path))
    meta = mgr.universe.setdefault("meta", {})
    meta["last_yahoo_discovery_status"] = "failed"
    meta["last_yahoo_discovery_fail"] = datetime.now().isoformat()
    meta["yahoo_discovery_fail_streak"] = 3
    mgr._save_universe()

    called = {"n": 0}

    def boom(*, per_screen: int = 25):
        called["n"] += 1
        raise RuntimeError("should not dispatch")

    monkeypatch.setattr(
        "stock_checker.yahoo_universe_discovery.discover_yahoo_mover_report",
        boom,
    )
    assert mgr.discover_yahoo_movers(force=True) == 0
    assert called["n"] == 0
    assert mgr.universe["meta"]["yahoo_discovery_fail_streak"] == 3
    # Outer force path (weekend/cycle) also yields to fail hold.
    assert mgr.discover_and_add_stocks(force_yahoo=True) >= 0
    assert called["n"] == 0
    assert mgr.universe["meta"]["yahoo_discovery_fail_streak"] == 3


def test_discover_yahoo_movers_prunes_dropped_movers(tmp_path: Path, monkeypatch):
    mgr = StockUniverseManager(data_dir=str(tmp_path))
    assert mgr.add_stock("ZZZZOLD", sector="yahoo_mover", exchange="US")
    assert mgr.add_stock("YYYYKEEP", sector="yahoo_mover", exchange="US")
    mgr._save_universe()

    def ok_report(*, per_screen: int = 25):
        return ["YYYYKEEP", "AAPL"], 3, 0, 0

    monkeypatch.setattr(
        "stock_checker.yahoo_universe_discovery.discover_yahoo_mover_report",
        ok_report,
    )
    mgr.universe.setdefault("meta", {})["yahoo_discovery_fail_streak"] = 4
    mgr._save_universe()
    added = mgr.discover_yahoo_movers()
    assert added == 0
    assert "ZZZZOLD" not in mgr.universe["stocks"]
    assert "YYYYKEEP" in mgr.universe["stocks"]
    assert "AAPL" in mgr.universe["stocks"]
    assert mgr.universe["stocks"]["AAPL"]["sector"] != "yahoo_mover"
    assert mgr.universe["meta"]["last_yahoo_dropped"] == 1
    assert mgr.universe["meta"]["last_yahoo_dropped_venue"] == "US"
    assert mgr.universe["meta"]["last_yahoo_discovery_status"] == "ok"
    assert str(mgr.universe["meta"]["last_yahoo_discovery"]).endswith("Z")
    assert mgr.universe["meta"]["last_yahoo_prune_skipped"] is False
    # Success clears consecutive-fail streak (#639 last_success honesty).
    assert mgr.universe["meta"]["yahoo_discovery_fail_streak"] == 0


def test_discover_yahoo_movers_partial_skips_prune(tmp_path: Path, monkeypatch):
    """Minority-failed screens still add names; do not drop missing movers."""
    mgr = StockUniverseManager(data_dir=str(tmp_path))
    assert mgr.add_stock("ZZZZOLD", sector="yahoo_mover", exchange="US")
    mgr._save_universe()

    def partial_report(*, per_screen: int = 25):
        return ["NEWFAKE"], 2, 1, 0

    monkeypatch.setattr(
        "stock_checker.yahoo_universe_discovery.discover_yahoo_mover_report",
        partial_report,
    )
    added = mgr.discover_yahoo_movers()
    assert added == 1
    assert "NEWFAKE" in mgr.universe["stocks"]
    assert "ZZZZOLD" in mgr.universe["stocks"]
    meta = mgr.universe["meta"]
    assert meta["last_yahoo_discovery_status"] == "ok"
    assert meta["last_yahoo_dropped"] == 0
    assert meta["last_yahoo_prune_skipped"] is True
    assert meta["last_yahoo_screens_ok"] == 2
    assert meta["last_yahoo_screens_failed"] == 1


def test_live_scan_count_skips_off_venue_and_adds_majors() -> None:
    """Leftover Euronext rows are not live paper scan names."""
    assert count_live_paper_scan_names(None) is None
    assert count_live_paper_scan_names({}) is None
    assert (
        count_live_paper_scan_names(
            {
                "stocks": {
                    "AAPL": {"sector": "technology"},
                    "SAP.DE": {"sector": "technology"},
                    "SPY": {"sector": "etf"},
                    "OR.PA": {"sector": "luxury"},
                    "BRK.B": {"sector": "finance"},
                }
            }
        )
        == 6
    )


def test_scan_coverage_line_speaks_live_beside_ever_scanned() -> None:
    """Historical altcoin cache must not read as the live paper universe."""
    assert format_scan_coverage_line(236, 1796) == "236 live scan · 1796 ever scanned"
    assert format_scan_coverage_line(236, 236) == "236 live scan"
    assert format_scan_coverage_line(236, 0) == "236 live scan"
    assert format_scan_coverage_line(None, 1796) == "universe missing · 1796 ever scanned"
    assert format_scan_coverage_line(None, 0) == "universe missing"
    assert (
        format_scan_coverage_line(None, 1796, universe_present=True)
        == "universe unreadable · 1796 ever scanned"
    )
    assert format_scan_coverage_line(True, 1796) == "universe missing · 1796 ever scanned"
    assert format_scan_coverage_line(236, True) == "236 live scan"


def test_scan_cycle_line_speaks_denominator_not_bare_history() -> None:
    """A rotating stock cycle is not the live universe or a bare name count."""
    assert (
        format_scan_cycle_line(200, 227)
        == "cycle 200/227 stocks · 27 unscanned"
    )
    assert format_scan_cycle_line(227, 227) == "cycle 227/227 stocks"
    assert (
        format_scan_cycle_line(227, 227, batch_n=27)
        == "cycle 227/227 stocks · this pass 27"
    )
    assert (
        format_scan_cycle_line(200, 227, batch_n=100)
        == "cycle 200/227 stocks · 27 unscanned · this pass 100"
    )
    assert (
        format_scan_cycle_line(200, 227, batch_n=100, priced_n=98)
        == "cycle 200/227 stocks · 27 unscanned · this pass 100 · 98/100 priced"
    )
    assert (
        format_scan_cycle_line(227, 227, batch_n=227, priced_n=225)
        == "cycle 227/227 stocks · 225/227 priced"
    )
    assert (
        format_scan_cycle_line(200, 227, batch_n=100, priced_n=100)
        == "cycle 200/227 stocks · 27 unscanned · this pass 100"
    )
    assert (
        format_scan_cycle_line(200, 227, batch_n=100, priced_n=True)
        == "cycle 200/227 stocks · 27 unscanned · this pass 100"
    )
    assert format_scan_cycle_line(227, 227, batch_n=227) == "cycle 227/227 stocks"
    assert format_scan_cycle_line(227, 227, batch_n=True) == "cycle 227/227 stocks"
    assert format_scan_cycle_line(227, 227, batch_n=None) == "cycle 227/227 stocks"
    assert format_scan_cycle_line(0, 227) == "cycle 0/227 stocks · 227 unscanned"
    assert format_scan_cycle_line(True, 227) == "cycle 0/227 stocks · 227 unscanned"
    assert format_scan_cycle_line(200, True) == "universe missing"
    assert (
        format_scan_cycle_line(None, None, universe_present=True)
        == "universe unreadable"
    )
    assert (
        format_scan_cycle_line(200, 227, history_ok=False, history_present=True)
        == "cycle unreadable · 227 cycle stocks"
    )
    assert (
        format_scan_cycle_line(0, 227, history_ok=False, history_present=False)
        == "cycle missing · 227 cycle stocks"
    )


def test_scan_report_coverage_backfill_does_not_invent_cycle() -> None:
    """Older archives can speak this-pass size without today's cycle stamp."""
    assert (
        join_scan_coverage_line(
            "236 live scan · 1796 ever scanned",
            "cycle 200/227 stocks · 27 unscanned · this pass 100",
        )
        == "236 live scan · 1796 ever scanned · cycle 200/227 stocks · 27 unscanned · this pass 100"
    )
    assert join_scan_coverage_line("universe missing", "universe missing") == (
        "universe missing"
    )
    assert join_scan_coverage_line(True, "cycle 1/2 stocks") == "cycle 1/2 stocks"
    assert pulse_coverage_backfill({"stock_scan_batch": 100, "stock_scan_n": 99}) == (
        "this pass 100 · 99/100 priced"
    )
    assert pulse_coverage_backfill({"stock_scan_batch": True, "stock_scan_n": 99}) == ""
    assert (
        scan_coverage_backfill_line(
            {"stock_scan_pulse": {"stock_scan_batch": 100, "stock_scan_n": 99}}
        )
        == "this pass 100 · 99/100 priced"
    )
    assert scan_coverage_backfill_line({}) == "scan coverage missing"
    assert (
        scan_coverage_backfill_line(
            {
                "scan_report_coverage": (
                    "236 live scan · 1796 ever scanned · cycle 200/227 stocks"
                    " · 27 unscanned · this pass 100"
                ),
                "stock_scan_pulse": {"stock_scan_batch": 100, "stock_scan_n": 98},
            }
        )
        == (
            "236 live scan · 1796 ever scanned · cycle 200/227 stocks"
            " · 27 unscanned · this pass 100 · 98/100 priced"
        )
    )
    assert coverage_in_report("Coverage: this pass 100")
    assert not coverage_in_report("Total Stock Breakouts: 10")
    assert not coverage_in_report(True)
    older = (
        "PAPER SCAN OPPORTUNITY LIST\n"
        "Generated: 2026-12-19T23:43:35Z\n"
        "Session: weekend · stocks paused · crypto live\n"
        "SUMMARY:\n"
        "  Total Crypto Leaders: 2\n"
        "  Total Recommendations: 6\n"
        "\n"
        "TOP RECOMMENDATIONS\n"
    )
    stamped = inject_scan_coverage_into_report(
        older, "this pass 100 · 99/100 priced"
    )
    assert "  Coverage: this pass 100 · 99/100 priced" in stamped
    assert stamped.index("Total Recommendations") < stamped.index("Coverage:")
    assert "cycle " not in stamped
    assert inject_scan_coverage_into_report(stamped, "this pass 1") == stamped
    upgraded = upgrade_scan_coverage_in_report(
        stamped.replace(" · 99/100 priced", ""),
        "this pass 100 · 99/100 priced",
    )
    assert "  Coverage: this pass 100 · 99/100 priced" in upgraded
    assert upgraded.count("Coverage:") == 1
    assert inject_scan_coverage_into_report(older, True) == older
    assert inject_scan_coverage_into_report(True, "this pass 1") == ""
    assert (
        inject_scan_coverage_into_report("# Twin body\nKEEPME\n", "this pass 1")
        == "# Twin body\nKEEPME\n"
    )


def test_unstamped_scan_coverage_names_missing_live_and_cycle() -> None:
    """A this-pass-only line must not read as a complete live-scan / cycle claim."""
    assert speak_unstamped_scan_coverage(True) == ""
    assert speak_unstamped_scan_coverage("") == ""
    assert speak_unstamped_scan_coverage("scan coverage missing") == (
        "scan coverage missing"
    )
    assert speak_unstamped_scan_coverage(
        "scan coverage missing · funds 7 · crypto 2"
    ) == "scan coverage missing · funds 7 · crypto 2"
    assert (
        speak_unstamped_scan_coverage("this pass 30 · funds 7 · crypto 2")
        == "live-scan stamp missing · cycle stamp missing · this pass 30 · funds 7 · crypto 2"
    )
    assert (
        speak_unstamped_scan_coverage(
            "this pass 100 · 99/100 priced · funds 7 · crypto 2"
        )
        == (
            "live-scan stamp missing · cycle stamp missing · this pass 100"
            " · 99/100 priced · funds 7 · crypto 2"
        )
    )
    full = (
        "239 live scan · 1800 ever scanned · cycle 150/230 stocks · 80 unscanned"
        " · this pass 30 · funds 7 · crypto 2"
    )
    assert speak_unstamped_scan_coverage(full) == full
    assert speak_unstamped_scan_coverage(
        "239 live scan · 1800 ever scanned · this pass 30"
    ) == (
        "cycle stamp missing · 239 live scan · 1800 ever scanned · this pass 30"
    )
    assert speak_unstamped_scan_coverage(
        "cycle 150/230 stocks · this pass 30"
    ) == "live-scan stamp missing · cycle 150/230 stocks · this pass 30"
    assert speak_unstamped_scan_coverage("universe missing · cycle missing") == (
        "universe missing · cycle missing"
    )
    already = (
        "live-scan stamp missing · cycle stamp missing · this pass 30"
    )
    assert speak_unstamped_scan_coverage(already) == already


def test_scan_coverage_speaks_fund_and_crypto_sleeves() -> None:
    """A stock this-pass count is not the whole scan — funds and BTC/ETH scan too."""
    assert sleeve_scan_coverage_bit(7, 7, "funds") == "funds 7"
    assert sleeve_scan_coverage_bit(6, 7, "funds") == "6/7 funds priced"
    assert sleeve_scan_coverage_bit(2, 2, "crypto") == "crypto 2"
    assert sleeve_scan_coverage_bit(1, 2, "crypto") == "1/2 crypto priced"
    assert sleeve_scan_coverage_bit(True, 7, "funds") == ""
    assert sleeve_scan_coverage_bit(7, True, "funds") == ""
    assert (
        scan_sleeve_coverage_bits(
            {
                "listed_funds": [{}] * 7,
                "crypto_leaders": [{}, {}],
            }
        )
        == "funds 7 · crypto 2"
    )
    assert (
        scan_sleeve_coverage_bits(
            {
                "listed_funds": [{}] * 6,
                "crypto_leaders": [{}],
            }
        )
        == "6/7 funds priced · 1/2 crypto priced"
    )
    assert scan_sleeve_coverage_bits({"listed_funds": True, "crypto_leaders": []}) == (
        "0/2 crypto priced"
    )
    assert scan_sleeve_coverage_bits({}) == ""
    assert (
        append_scan_sleeve_coverage(
            "cycle 227/227 stocks · this pass 27",
            {"listed_funds": [{}] * 7, "crypto_leaders": [{}, {}]},
        )
        == "cycle 227/227 stocks · this pass 27 · funds 7 · crypto 2"
    )
    assert (
        scan_coverage_backfill_line(
            {
                "stock_scan_pulse": {"stock_scan_batch": 100, "stock_scan_n": 99},
                "listed_funds": [{}] * 7,
                "crypto_leaders": [{}, {}],
            }
        )
        == "this pass 100 · 99/100 priced · funds 7 · crypto 2"
    )
    # Fund skip speech must not hide a stock-batch priced skip upgrade.
    assert (
        ensure_coverage_priced(
            "this pass 100 · 6/7 funds priced",
            {"stock_scan_batch": 100, "stock_scan_n": 98},
        )
        == "this pass 100 · 6/7 funds priced · 98/100 priced"
    )


def test_scan_batch_finishes_leftovers_before_cycle_wrap(tmp_path: Path) -> None:
    """A short leftover batch is not a full cycle — weekend 27 < 100 must not skip."""
    mgr = StockUniverseManager(data_dir=str(tmp_path))
    names = [f"S{i}" for i in range(40)]
    mgr.universe["stocks"] = {
        name: {"sector": "test", "exchange": "US"} for name in names
    }
    recent = datetime.now().isoformat()
    leftover = names[-27:]
    mgr.scan_history["scanned"] = {name: recent for name in names[:-27]}
    mgr.scan_history["last_full_cycle"] = "2026-12-20T05:12:29"
    batch, reset = mgr.get_stocks_to_scan(limit=100, max_age_hours=48)
    assert reset is False
    assert set(batch) == set(leftover)
    assert mgr.scan_history["last_full_cycle"] == "2026-12-20T05:12:29"
    assert len(mgr.scan_history["scanned"]) == 13


def test_scan_batch_wraps_only_when_cycle_is_fresh(tmp_path: Path) -> None:
    """Reset after every cycle name was scanned inside the re-scan window."""
    mgr = StockUniverseManager(data_dir=str(tmp_path))
    names = [f"S{i}" for i in range(12)]
    mgr.universe["stocks"] = {
        name: {"sector": "test", "exchange": "US"} for name in names
    }
    recent = datetime.now().isoformat()
    mgr.scan_history["scanned"] = {name: recent for name in names}
    batch, reset = mgr.get_stocks_to_scan(limit=5, max_age_hours=24)
    assert reset is True
    assert len(batch) == 5
    assert set(batch) <= set(names)
    assert mgr.scan_history["scanned"] == {}
    assert mgr.scan_history.get("last_full_cycle")


def test_stock_cycle_progress_skips_funds_and_off_venue() -> None:
    universe = {
        "stocks": {
            "AAPL": {},
            "SAP.DE": {},
            "SPY": {},
            "OR.PA": {},
        }
    }
    history = {
        "scanned": {
            "AAPL": "t",
            "SPY": "t",
            "OR.PA": "t",
            "SOL-USD": "t",
        }
    }
    assert count_stock_cycle_progress(universe, history) == (1, 2)
    assert count_stock_cycle_progress({}, history) == (None, None)


def test_listing_venue_mic_lite_us_vs_xetra():
    assert listing_venue("AAPL", "NASDAQ") == "US"
    assert listing_venue("IBM", "NYSE") == "US"
    assert listing_venue("ZZZZ", "US") == "US"
    assert listing_venue("SAP.DE", "US") == "XETR"
    assert listing_venue("VWCE.DE", "XETRA") == "XETR"
    assert listing_venue("FOO", "LSE") == "LSE"
    assert listing_venue("OR.PA", "") == "PA"
    assert listing_venue("BRK.B", "NYSE") == "US"


def test_add_stock_refuses_off_venue_listing(tmp_path: Path):
    mgr = StockUniverseManager(data_dir=str(tmp_path))
    assert mgr.add_stock("OR.PA", "luxury", "EURONEXT") is False
    assert "OR.PA" not in mgr.universe["stocks"]
    assert "SAP.DE" in mgr.universe["stocks"]


def test_prune_dropped_yahoo_movers_scopes_us_baseline(tmp_path: Path):
    mgr = StockUniverseManager(data_dir=str(tmp_path))
    assert mgr.add_stock("ZZZZOLD", sector="yahoo_mover", exchange="US")
    assert mgr.add_stock("ZZZZ.DE", sector="yahoo_mover", exchange="US")
    assert mgr.add_stock("KEEPUS", sector="yahoo_mover", exchange="NASDAQ")
    dropped = mgr.prune_dropped_yahoo_movers(["KEEPUS"], venue="US")
    assert dropped == 1
    assert "ZZZZOLD" not in mgr.universe["stocks"]
    assert "ZZZZ.DE" in mgr.universe["stocks"]
    assert "KEEPUS" in mgr.universe["stocks"]


def test_discover_yahoo_movers_empty_does_not_prune_movers(
    tmp_path: Path, monkeypatch
):
    mgr = StockUniverseManager(data_dir=str(tmp_path))
    assert mgr.add_stock("ZZZZOLD", sector="yahoo_mover", exchange="US")
    mgr._save_universe()

    def empty_report(*, per_screen: int = 25):
        return [], 0, 3, 0

    monkeypatch.setattr(
        "stock_checker.yahoo_universe_discovery.discover_yahoo_mover_report",
        empty_report,
    )
    added = mgr.discover_yahoo_movers()
    assert added == 0
    assert "ZZZZOLD" in mgr.universe["stocks"]
    assert mgr.universe["meta"].get("last_yahoo_dropped") is None


def test_discover_yahoo_movers_empty_survivors_does_not_prune(
    tmp_path: Path, monkeypatch
):
    """xang1234 #847/#848: ok screens + zero survivors ≠ drop-all / fail burn."""
    mgr = StockUniverseManager(data_dir=str(tmp_path))
    assert mgr.add_stock("ZZZZOLD", sector="yahoo_mover", exchange="US")
    prior = "2026-09-01T00:00:00Z"
    prior_fail = "2026-08-15T12:00:00Z"
    mgr.universe.setdefault("meta", {})
    mgr.universe["meta"]["last_yahoo_discovery"] = prior
    mgr.universe["meta"]["last_yahoo_discovery_fail"] = prior_fail
    mgr.universe["meta"]["yahoo_discovery_fail_streak"] = 2
    mgr._save_universe()

    def quiet_empty_ok(*, per_screen: int = 25):
        # All screens "ok", union filtered to nothing — not majority-failed.
        return [], 3, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0

    monkeypatch.setattr(
        "stock_checker.yahoo_universe_discovery.discover_yahoo_mover_report",
        quiet_empty_ok,
    )
    added = mgr.discover_yahoo_movers()
    assert added == 0
    assert "ZZZZOLD" in mgr.universe["stocks"]
    meta = mgr.universe["meta"]
    assert meta.get("last_yahoo_discovery") == prior
    # Claim honesty: quiet filtered empty ≠ provider ``failed``.
    assert meta.get("last_yahoo_discovery_status") == "empty"
    assert meta.get("last_yahoo_prune_skipped") is True
    assert meta.get("last_yahoo_dropped") == 0
    assert meta.get("last_yahoo_discovery_error") == "empty"
    # Screens answered — empty survivors must not burn fail streak / stamp.
    assert meta.get("yahoo_discovery_fail_streak") == 2
    assert meta.get("last_yahoo_discovery_fail") == prior_fail


def test_discover_yahoo_movers_empty_survivors_not_held_by_preserved_fail(
    tmp_path: Path, monkeypatch
):
    """xang1234 #847/#848: empty survivors + preserved fail ≠ fail-backoff hold."""
    mgr = StockUniverseManager(data_dir=str(tmp_path))
    meta = mgr.universe.setdefault("meta", {})
    # Stale success-age + recent preserved fail + status empty speak.
    meta["last_yahoo_discovery"] = "2026-09-01T00:00:00Z"
    meta["last_yahoo_discovery_status"] = "empty"
    meta["last_yahoo_discovery_fail"] = datetime.now().isoformat()
    meta["last_yahoo_discovery_error"] = "empty"
    meta["last_yahoo_prune_skipped"] = True
    meta["yahoo_discovery_fail_streak"] = 0
    mgr._save_universe()

    called = {"n": 0}

    def ok_report(*, per_screen: int = 25):
        called["n"] += 1
        return ["AAPL"], 3, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0

    monkeypatch.setattr(
        "stock_checker.yahoo_universe_discovery.discover_yahoo_mover_report",
        ok_report,
    )
    # force=True still yielded to real fail cooloff; empty survivors must spend.
    assert mgr.discover_yahoo_movers(force=True) >= 0
    assert called["n"] == 1

