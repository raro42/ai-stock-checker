#!/usr/bin/env python3
"""Unit tests for portfolio fees and P&L (no network)."""

from stock_checker.portfolio import Portfolio


def test_buy_applies_commission_and_reduces_cash():
    p = Portfolio(
        initial_cash=10000.0,
        commission_rate=0.001,
        commission_min_eur=0.0,
        fee_preset="binance_like",
        enable_risk_management=False,
    )
    result = p.buy("AAPL", price=100.0, quantity=10, timestamp="2026-01-01")
    assert result["success"] is True
    # 1000 cost + 1 commission
    assert abs(p.cash - 8999.0) < 1e-6
    assert abs(p.total_fees_paid - 1.0) < 1e-6
    assert p.holdings["AAPL"] == 10


def test_sell_computes_pnl_and_fees():
    p = Portfolio(
        initial_cash=10000.0,
        commission_rate=0.001,
        commission_min_eur=0.0,
        fee_preset="binance_like",
        enable_risk_management=False,
    )
    p.buy("AAPL", price=100.0, quantity=10, timestamp="t1")
    result = p.sell("AAPL", price=110.0, quantity=10, timestamp="t2")
    assert result["success"] is True
    tx = result["transaction"]
    assert abs(tx["profit_loss"] - 100.0) < 1e-6
    assert p.total_fees_paid > 1.0
    assert "AAPL" not in p.holdings


def test_insufficient_funds_fails():
    p = Portfolio(initial_cash=50.0, commission_rate=0.001, commission_min_eur=0.0, enable_risk_management=False)
    result = p.buy("AAPL", price=100.0, quantity=10, timestamp="t1")
    assert result["success"] is False


def test_can_buy_with_cash_and_refuses_short():
    """tradermonty #681: long-only — can_buy must not NameError; shorts refuse."""
    from stock_checker.portfolio import UNSUPPORTED_SHORT_REASON, long_only_quantity_ok

    p = Portfolio(
        initial_cash=10000.0,
        commission_rate=0.001,
        commission_min_eur=0.0,
        fee_preset="binance_like",
        enable_risk_management=False,
    )
    assert p.can_buy("AAPL", 100.0, 1) is True
    assert p.can_buy("AAPL", 100.0, 0) is False
    assert p.can_buy("AAPL", 100.0, -1) is False
    assert long_only_quantity_ok(-1) is False
    buy = p.buy("AAPL", price=100.0, quantity=-2, timestamp="t1")
    assert buy["success"] is False
    assert buy["reason"] == UNSUPPORTED_SHORT_REASON
    p.buy("AAPL", price=100.0, quantity=5, timestamp="t2")
    sell = p.sell("AAPL", price=100.0, quantity=-1, timestamp="t3")
    assert sell["success"] is False
    assert sell["reason"] == UNSUPPORTED_SHORT_REASON
    # Selling more than held is insufficient shares — not a short open.
    over = p.sell("AAPL", price=100.0, quantity=99, timestamp="t4")
    assert over["success"] is False
    assert over["reason"] == "Insufficient shares"


def test_buy_sell_refuse_invalid_fill_marks():
    """tradermonty #655/#754: bool/gap/NaN must not invent €1 fills (float(True)→1.0)."""
    from stock_checker.portfolio import (
        INVALID_FILL_PRICE_REASON,
        fill_price_ok,
        long_only_quantity_ok,
    )

    p = Portfolio(
        initial_cash=10000.0,
        commission_rate=0.001,
        commission_min_eur=0.0,
        fee_preset="binance_like",
        enable_risk_management=False,
    )
    assert fill_price_ok(True) is False
    assert fill_price_ok(0) is False
    assert fill_price_ok(float("nan")) is False
    assert long_only_quantity_ok(True) is False
    assert p.can_buy("AAPL", True, 1) is False
    assert p.can_buy("AAPL", 100.0, True) is False

    bad_buy = p.buy("AAPL", price=True, quantity=1, timestamp="t1")
    assert bad_buy["success"] is False
    assert bad_buy["reason"] == INVALID_FILL_PRICE_REASON
    assert "AAPL" not in p.holdings

    ok = p.buy("AAPL", price=100.0, quantity=5, timestamp="t2")
    assert ok["success"] is True
    bad_sell = p.sell("AAPL", price=True, quantity=1, timestamp="t3")
    assert bad_sell["success"] is False
    assert bad_sell["reason"] == INVALID_FILL_PRICE_REASON
    assert p.holdings["AAPL"] == 5


def test_revolut_min_commission_floor():
    from stock_checker.fees import REVOLUT_STANDARD_MIN_EUR, REVOLUT_STANDARD_RATE

    p = Portfolio(
        initial_cash=10000.0,
        commission_rate=REVOLUT_STANDARD_RATE,
        commission_min_eur=REVOLUT_STANDARD_MIN_EUR,
        fee_preset="revolut_standard",
        enable_risk_management=False,
    )
    # First leg in month is free (Standard allowance = 1)
    result = p.buy("AAPL", price=40.0, quantity=10, timestamp="2026-08-01 10:00:00")
    assert result["success"] is True
    assert abs(result["transaction"]["commission"] - 0.0) < 1e-6
    # Second leg pays €1 min on small notional
    small = p.buy("MSFT", price=10.0, quantity=5, timestamp="2026-08-01 11:00:00")
    assert abs(small["transaction"]["commission"] - 1.0) < 1e-6


def test_portfolio_load_refuses_bool_fee_schedule(tmp_path):
    """tradermonty #700/#655: True→100% / True→€1 must not invent ledger fees."""
    from stock_checker.persistence import DataPersistence

    persistence = DataPersistence(str(tmp_path))
    p = Portfolio(
        initial_cash=10_000.0,
        commission_rate=0.0025,
        commission_min_eur=1.0,
        fee_preset="revolut_standard",
        persistence=persistence,
        enable_risk_management=False,
    )
    p.buy("AAPL", price=100.0, quantity=1, timestamp="t1")
    state = persistence.load_portfolio()
    assert state is not None
    state["commission_rate"] = True
    state["commission_min_eur"] = True
    persistence.save_portfolio(state)

    reloaded = Portfolio(
        initial_cash=10_000.0,
        commission_rate=0.0025,
        commission_min_eur=1.0,
        fee_preset="revolut_standard",
        persistence=persistence,
        enable_risk_management=False,
    )
    assert abs(reloaded.commission_rate - 0.0025) < 1e-9
    assert abs(reloaded.commission_min_eur - 1.0) < 1e-9
    reloaded.set_fee_schedule(rate=True, min_eur=True, persist=False)
    assert abs(reloaded.commission_rate - 0.0025) < 1e-9
    assert abs(reloaded.commission_min_eur - 1.0) < 1e-9


def test_portfolio_ctor_refuses_bool_cash_and_fees():
    """True→€1 cash / True→100% rate / True→€1 min must not seed a new book."""
    from stock_checker.portfolio import (
        _DEFAULT_INITIAL_CASH,
        _coerce_portfolio_cash,
        _coerce_portfolio_fees_paid,
        _coerce_portfolio_min_eur,
        _coerce_portfolio_rate,
    )
    from stock_checker.fees import REVOLUT_STANDARD_MIN_EUR, REVOLUT_STANDARD_RATE

    assert _coerce_portfolio_cash(True) == _DEFAULT_INITIAL_CASH
    assert _coerce_portfolio_cash(False) == _DEFAULT_INITIAL_CASH
    assert _coerce_portfolio_cash(50_000) == 50_000.0
    assert _coerce_portfolio_cash(0) == 0.0
    assert _coerce_portfolio_rate(True, REVOLUT_STANDARD_RATE) == REVOLUT_STANDARD_RATE
    assert _coerce_portfolio_rate(0.001, REVOLUT_STANDARD_RATE) == 0.001
    assert _coerce_portfolio_min_eur(True, REVOLUT_STANDARD_MIN_EUR) == (
        REVOLUT_STANDARD_MIN_EUR
    )
    assert _coerce_portfolio_fees_paid(True) == 0.0
    assert _coerce_portfolio_fees_paid(12.5) == 12.5

    p = Portfolio(
        initial_cash=True,  # type: ignore[arg-type]
        commission_rate=True,  # type: ignore[arg-type]
        commission_min_eur=True,  # type: ignore[arg-type]
        enable_risk_management=False,
    )
    assert p.initial_cash == _DEFAULT_INITIAL_CASH
    assert p.cash == _DEFAULT_INITIAL_CASH
    assert abs(p.commission_rate - REVOLUT_STANDARD_RATE) < 1e-9
    assert abs(p.commission_min_eur - REVOLUT_STANDARD_MIN_EUR) < 1e-9


def test_portfolio_load_refuses_bool_cash_and_fees_paid(tmp_path):
    """Damaged ledger True→€1 cash / True→€1 fees must not invent book capital."""
    from stock_checker.persistence import DataPersistence
    from stock_checker.portfolio import _DEFAULT_INITIAL_CASH

    persistence = DataPersistence(str(tmp_path))
    p = Portfolio(
        initial_cash=10_000.0,
        commission_rate=0.0025,
        commission_min_eur=1.0,
        fee_preset="revolut_standard",
        persistence=persistence,
        enable_risk_management=False,
    )
    p.buy("AAPL", price=100.0, quantity=1, timestamp="t1")
    state = persistence.load_portfolio()
    assert state is not None
    state["initial_cash"] = True
    state["cash"] = True
    state["total_fees_paid"] = True
    persistence.save_portfolio(state)

    reloaded = Portfolio(
        initial_cash=10_000.0,
        commission_rate=0.0025,
        commission_min_eur=1.0,
        fee_preset="revolut_standard",
        persistence=persistence,
        enable_risk_management=False,
    )
    assert reloaded.initial_cash == _DEFAULT_INITIAL_CASH
    assert reloaded.cash == _DEFAULT_INITIAL_CASH
    assert reloaded.total_fees_paid == 0.0


def test_portfolio_mtm_refuses_bool_marks():
    """tradermonty #700/#655: True→€1 must not invent holdings MTM equity."""
    from stock_checker.portfolio import marked_lot_value

    assert marked_lot_value(True, 100.0) is None
    assert marked_lot_value(2, True) is None
    assert marked_lot_value(2, 50.0) == 100.0

    p = Portfolio(
        initial_cash=10_000.0,
        commission_rate=0.0,
        commission_min_eur=0.0,
        fee_preset="binance_like",
        enable_risk_management=False,
    )
    p.buy("AAPL", price=100.0, quantity=10, timestamp="t1")
    cash_after = p.cash
    # Bool mark falls back to cost (10×100), never invents 10×€1
    assert abs(p.get_portfolio_value({"AAPL": True}) - (cash_after + 1000.0)) < 1e-6
    assert abs(p.get_holdings_value({"AAPL": True}) - 1000.0) < 1e-6
    assert p.get_position("AAPL", True) is None
    # Real mark still marks to market
    assert abs(p.get_portfolio_value({"AAPL": 110.0}) - (cash_after + 1100.0)) < 1e-6
    pos = p.get_position("AAPL", 110.0)
    assert pos is not None
    assert abs(pos["profit_loss"] - 100.0) < 1e-6


def test_usable_open_count_refuses_bool_gap_lots():
    """xang1234 refuse-shadow: len(holdings) must not invent book-cap / calm slots."""
    from stock_checker.portfolio import usable_open_symbols_from_maps

    p = Portfolio(
        initial_cash=10_000.0,
        commission_rate=0.0,
        commission_min_eur=0.0,
        fee_preset="binance_like",
        enable_risk_management=False,
    )
    p.buy("AAPL", price=100.0, quantity=10, timestamp="t1")
    # Corrupt junk keys — True qty / bool avg / missing avg
    p.holdings["JUNK"] = True
    p.avg_buy_price["JUNK"] = 50.0
    p.holdings["GAP"] = 5.0
    p.avg_buy_price["GAP"] = True
    p.holdings["MISS"] = 2.0
    # no avg for MISS
    assert len(p.holdings) == 4
    assert p.usable_open_count() == 1
    assert p.usable_open_symbols() == ["AAPL"]
    assert usable_open_symbols_from_maps(p.holdings, p.avg_buy_price) == ["AAPL"]
    assert usable_open_symbols_from_maps(None, {}) == []
    assert usable_open_symbols_from_maps({}, None) == []


def test_summary_and_stop_loss_skip_bool_gap_lots():
    """Usable-open only — junk keys must not invent summary rows or stop hits."""
    p = Portfolio(
        initial_cash=10_000.0,
        commission_rate=0.0,
        commission_min_eur=0.0,
        fee_preset="binance_like",
        enable_risk_management=True,
    )
    p.buy("AAPL", price=100.0, quantity=10, timestamp="t1")
    p.set_position_stop_loss("AAPL", 100.0)
    # Corrupt junk + a planted RiskManager stop that must stay silent.
    p.holdings["JUNK"] = True
    p.avg_buy_price["JUNK"] = 50.0
    assert p.risk_manager is not None
    p.risk_manager.stop_losses["JUNK"] = 40.0

    summary = p.get_summary({"AAPL": 110.0, "JUNK": 1.0})
    assert [pos["symbol"] for pos in summary["positions"]] == ["AAPL"]

    # Both marks below planted stops — only usable AAPL may trigger.
    triggered = p.check_stop_losses({"AAPL": 50.0, "JUNK": 1.0})
    assert triggered == ["AAPL"]


def test_unsupported_short_refuses_bool_gap_invent():
    """Bool/gap qty must not invent short refuse or inflate readable book size."""
    from stock_checker.portfolio import (
        readable_book_symbol_count,
        unsupported_short_symbols,
    )

    holdings = {
        "AAPL": 10,
        "TSLA": -3,
        "ZERO": 0,
        "JUNK": True,
        "GAP": False,
        "BAD": "x",
        "NAN": float("nan"),
    }
    assert unsupported_short_symbols(holdings) == ["TSLA", "ZERO"]
    # Finite numeric only: AAPL + TSLA + ZERO (not bool/gap/NaN).
    assert readable_book_symbol_count(holdings) == 3
    assert readable_book_symbol_count(None) == 0
    assert unsupported_short_symbols(None) == []


def test_count_skipped_holdings_ghost_null_qty():
    """xang1234 #885: null-qty ghosts speak; quiet 0 stays silent; shorts excludable."""
    from stock_checker.portfolio import (
        count_skipped_holdings,
        holding_qty_is_quiet_zero,
        ledger_thin_shards_bit,
        ledger_thin_shards_mood,
        ledger_thin_shards_ok_share,
        ledger_thin_shards_share,
        ledger_thin_shards_vs_ok_delta,
        ledger_thin_shards_vs_ok_delta_lead,
        ledger_thin_shards_vs_ok_lean,
        positions_with_skipped_label,
        skipped_holdings_share,
        skipped_holdings_usable_share,
        skipped_holdings_vs_usable_cascade_suffix,
        skipped_holdings_vs_usable_delta,
        skipped_holdings_vs_usable_delta_lead,
        skipped_holdings_vs_usable_delta_lead_size,
        skipped_holdings_vs_usable_lean,
        unsupported_short_symbols,
    )

    holdings = {
        "GOOD": 2,
        "GHOST": None,
        "ZERO": 0,
        "SHORT": -1,
        "JUNK": True,
    }
    avg = {"GOOD": 10.0, "GHOST": 5.0, "ZERO": 1.0, "SHORT": 2.0, "JUNK": 3.0}
    assert holding_qty_is_quiet_zero(0) is True
    assert holding_qty_is_quiet_zero(None) is False
    assert holding_qty_is_quiet_zero(True) is False
    # Ghost + short + junk (quiet zero silent; GOOD usable).
    assert count_skipped_holdings(holdings, avg) == 3
    shorts = unsupported_short_symbols(holdings)
    assert set(shorts) == {"SHORT", "ZERO"}
    # Short-refuse names excluded → ghost + junk only.
    assert count_skipped_holdings(holdings, avg, exclude_symbols=shorts) == 2
    # 2 skipped of 1+2 = 66.7% → hot; usable 33.3% → thin (absolute K ≠ ownership).
    # 2/3 cannot print whole 67%. Desk Positions strip stays absolute+share+vs
    # usable (lean is ledger-fold only); OpenBB widgets append cascade.
    assert (
        positions_with_skipped_label(1, 2)
        == "1 · 2 skipped · hot · 66.7% · vs 1 usable · thin · 33.3%"
    )
    assert skipped_holdings_vs_usable_cascade_suffix(2, 1) == (
        " · skipped vs usable align · hot|thin"
        " · Δ wide · +33.4pp · lean vs Δ align · wide"
        " · Δ lead · skipped · Δ lead size · 2×"
        " · Δ lead size sides · skipped 66.7% · usable 33.3%"
    )
    assert skipped_holdings_vs_usable_cascade_suffix(0, 1) == ""
    assert skipped_holdings_vs_usable_lean("hot", "thin") == (
        "skipped vs usable align · hot|thin",
        False,
    )
    # 66.7−33.3 = +33.4pp → wide; adverse hot|thin + wide warns; Δ lead · skipped.
    assert skipped_holdings_vs_usable_delta(
        66.7, 33.3, lean_bit="skipped vs usable align · hot|thin"
    ) == (33.4, "wide", "align · wide", True)
    assert (
        skipped_holdings_vs_usable_delta_lead(
            33.4, "wide", lean_vs_delta="align · wide"
        )
        == "skipped"
    )
    # Lead name ≠ magnitude — 66.7÷33.3 ≈ 2×; named skipped|usable sides.
    assert skipped_holdings_vs_usable_delta_lead_size(
        66.7, 33.3, delta_lead="skipped"
    ) == (2.0, 66.7, 33.3)
    # 50/50 → skipped hot · 50%; usable mid · 50% (thin is <50) → clash.
    assert (
        positions_with_skipped_label(1, 1)
        == "1 · 1 skipped · hot · 50% · vs 1 usable · 50%"
    )
    assert skipped_holdings_vs_usable_lean("hot", "") == (
        "skipped vs usable clash · skipped hot · usable ok",
        True,
    )
    # 0pp after clash lean → thin Δ · lean vs Δ align · thin (calm); lead silent.
    assert skipped_holdings_vs_usable_delta(
        50, 50, lean_bit="skipped vs usable clash · skipped hot · usable ok"
    ) == (0, "thin", "align · thin", False)
    assert (
        skipped_holdings_vs_usable_delta_lead(
            0, "thin", lean_vs_delta="align · thin"
        )
        == ""
    )
    assert (
        positions_with_skipped_label(3, 1)
        == "3 · 1 skipped · quiet · 25% · vs 3 usable · strong · 75%"
    )
    assert skipped_holdings_vs_usable_lean("quiet", "strong") == (
        "skipped vs usable align · quiet|strong",
        False,
    )
    # quiet|strong + wide Δ stays calm (not adverse); Δ lead · usable.
    assert skipped_holdings_vs_usable_delta(
        25, 75, lean_bit="skipped vs usable align · quiet|strong"
    ) == (-50, "wide", "align · wide", False)
    assert (
        skipped_holdings_vs_usable_delta_lead(
            -50, "wide", lean_vs_delta="align · wide"
        )
        == "usable"
    )
    assert skipped_holdings_vs_usable_delta_lead_size(
        25, 75, delta_lead="usable"
    ) == (3.0, 75.0, 25.0)
    # Bool / mid-clash / empty lean_vs_delta refuse lead.
    assert (
        skipped_holdings_vs_usable_delta_lead(
            True, "wide", lean_vs_delta="align · wide"
        )
        == ""
    )
    assert (
        skipped_holdings_vs_usable_delta_lead(
            33.4, "wide", lean_vs_delta="clash · lean · Δ mid"
        )
        == ""
    )
    assert (
        skipped_holdings_vs_usable_delta_lead(33.4, "wide", lean_vs_delta="")
        == ""
    )
    # Size refuse: bool lead / empty lead / zero quieter / all-skipped.
    assert skipped_holdings_vs_usable_delta_lead_size(
        66.7, 33.3, delta_lead=True
    ) == (None, None, None)
    assert skipped_holdings_vs_usable_delta_lead_size(
        66.7, 33.3, delta_lead=""
    ) == (None, None, None)
    assert skipped_holdings_vs_usable_delta_lead_size(
        100, 0, delta_lead="skipped"
    ) == (None, None, None)
    assert positions_with_skipped_label(0, 0) == "0"
    # Mid both silent; bool severity refuse.
    assert skipped_holdings_vs_usable_lean("", "") == ("", False)
    assert skipped_holdings_vs_usable_lean(True, "thin") == ("", False)
    assert skipped_holdings_vs_usable_lean("hot", False) == ("", False)
    # Thin-shards mood: dual partial / sole / calm / missing / bool refuse.
    assert ledger_thin_shards_mood("thin", "thin") == (
        "thin shards align · both thin",
        True,
    )
    assert ledger_thin_shards_mood("thin", "ok") == (
        "thin shards clash · trades thin · holdings ok",
        True,
    )
    assert ledger_thin_shards_mood("ok", "thin") == (
        "thin shards clash · holdings thin · trades ok",
        True,
    )
    assert ledger_thin_shards_mood("ok", "ok") == ("", False)
    assert ledger_thin_shards_mood("missing", "thin") == ("", False)
    assert ledger_thin_shards_mood("thin", "damaged") == ("", False)
    assert ledger_thin_shards_mood(True, "thin") == ("", False)
    assert ledger_thin_shards_mood("thin", False) == ("", False)
    # Thin-shards share: absolute mood ≠ N/2 ownership (Yahoo missing share peer).
    assert ledger_thin_shards_share("thin", "thin") == (2, 100.0, "hot", True)
    assert ledger_thin_shards_share("thin", "ok") == (1, 50.0, "hot", True)
    assert ledger_thin_shards_share("ok", "thin") == (1, 50.0, "hot", True)
    assert ledger_thin_shards_share("ok", "ok") == (0, None, "", False)
    assert ledger_thin_shards_share("missing", "thin") == (0, None, "", False)
    assert ledger_thin_shards_share(True, "thin") == (0, None, "", False)
    # Thin% alone hid ok remainder (Mode A vs ready / Screener vs present peer).
    assert ledger_thin_shards_ok_share("thin", "thin") == (0, 0.0, "thin", True)
    assert ledger_thin_shards_ok_share("thin", "ok") == (1, 50.0, "", False)
    assert ledger_thin_shards_ok_share("ok", "thin") == (1, 50.0, "", False)
    assert ledger_thin_shards_ok_share("ok", "ok") == (0, None, "", False)
    assert ledger_thin_shards_ok_share(True, "thin") == (0, None, "", False)
    # Thin vs ok lean: share labels alone hid severity agreement.
    assert ledger_thin_shards_vs_ok_lean("hot", "thin") == (
        "thin vs ok align · hot|thin",
        False,
    )
    assert ledger_thin_shards_vs_ok_lean("quiet", "strong") == (
        "thin vs ok align · quiet|strong",
        False,
    )
    assert ledger_thin_shards_vs_ok_lean("hot", "") == (
        "thin vs ok clash · thin hot · ok ok",
        True,
    )
    assert ledger_thin_shards_vs_ok_lean("hot", "strong") == (
        "thin vs ok clash · thin hot · ok strong",
        True,
    )
    assert ledger_thin_shards_vs_ok_lean("", "") == ("", False)
    assert ledger_thin_shards_vs_ok_lean(True, "thin") == ("", False)
    assert ledger_thin_shards_vs_ok_lean("hot", False) == ("", False)
    # Thin vs ok share Δ: lean alone hid thin%−ok% (Mode A / skipped peer).
    assert ledger_thin_shards_vs_ok_delta(50, 50, lean_bit=True) == (
        None,
        "",
        "",
        False,
    )
    assert ledger_thin_shards_vs_ok_delta(50, 50, lean_bit="") == (
        None,
        "",
        "",
        False,
    )
    assert ledger_thin_shards_vs_ok_delta(
        50,
        50,
        lean_bit="thin vs ok clash · thin hot · ok ok",
    ) == (0, "thin", "align · thin", False)
    assert ledger_thin_shards_vs_ok_delta(
        100,
        0,
        lean_bit="thin vs ok align · hot|thin",
    ) == (100, "wide", "align · wide", True)
    assert ledger_thin_shards_vs_ok_delta(
        55,
        45,
        lean_bit="thin vs ok clash · thin hot · ok ok",
    ) == (10, "", "clash · lean · Δ mid", True)
    # Δ lead: signed ±pp alone hid which sleeve owns the spread.
    assert ledger_thin_shards_vs_ok_delta_lead(
        0, "thin", lean_vs_delta="align · thin"
    ) == ""
    assert ledger_thin_shards_vs_ok_delta_lead(
        100, "wide", lean_vs_delta="align · wide"
    ) == "thin"
    assert ledger_thin_shards_vs_ok_delta_lead(
        -100, "wide", lean_vs_delta="align · wide"
    ) == "ok"
    assert ledger_thin_shards_vs_ok_delta_lead(
        True, "wide", lean_vs_delta="align · wide"
    ) == ""
    assert ledger_thin_shards_vs_ok_delta_lead(
        100, "wide", lean_vs_delta="clash · lean · Δ mid"
    ) == ""
    # Sole thin: hot + mid ok → clash; 0pp → thin Δ (no lead); both thin → wide + lead thin.
    assert ledger_thin_shards_bit("thin", "ok") == (
        "thin shards clash · trades thin · holdings ok · hot · 1/2"
        " · vs 1 ok · 50% · thin vs ok clash · thin hot · ok ok"
        " · Δ thin · 0pp · lean vs Δ align · thin",
        True,
        1,
        50.0,
        "hot",
        1,
        50.0,
        "",
        "thin vs ok clash · thin hot · ok ok",
        True,
        0,
        "thin",
        "align · thin",
        False,
        "",
    )
    assert ledger_thin_shards_bit("thin", "thin") == (
        "thin shards align · both thin · hot · 2/2 · vs 0 ok · thin · 0%"
        " · thin vs ok align · hot|thin"
        " · Δ wide · +100pp · lean vs Δ align · wide · Δ lead · thin",
        True,
        2,
        100.0,
        "hot",
        0,
        0.0,
        "thin",
        "thin vs ok align · hot|thin",
        False,
        100,
        "wide",
        "align · wide",
        True,
        "thin",
    )
    assert ledger_thin_shards_bit("ok", "ok") == (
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
    # Bool lean refuse — True must not unlock Δ; empty lean silent.
    assert skipped_holdings_vs_usable_delta(50, 50, lean_bit=True) == (
        None,
        "",
        "",
        False,
    )
    assert skipped_holdings_vs_usable_delta(50, 50, lean_bit="") == (
        None,
        "",
        "",
        False,
    )
    # Mid band (10≤|Δ|<20) → clash · lean · Δ mid warn.
    assert skipped_holdings_vs_usable_delta(
        55, 45, lean_bit="skipped vs usable clash · skipped hot · usable ok"
    ) == (10, "", "clash · lean · Δ mid", True)
    # Bool refuse — True must not invent 100% ownership / vs 1 usable.
    assert skipped_holdings_share(True, 0) == (None, "", False)
    assert skipped_holdings_share(1, True) == (None, "", False)
    assert skipped_holdings_usable_share(True, 0) == (None, None, "", False)
    assert skipped_holdings_usable_share(1, True) == (None, None, "", False)
    assert count_skipped_holdings(None, {}) == 0
    # Tiny nonzero share cannot print 0% beside 1/250.
    pct, sev, _warn = skipped_holdings_share(1, 249)
    assert pct == 0.4
    assert sev == "quiet"
    assert "quiet · 0.4%" in positions_with_skipped_label(249, 1)
    assert "quiet · 0%" not in positions_with_skipped_label(249, 1)
