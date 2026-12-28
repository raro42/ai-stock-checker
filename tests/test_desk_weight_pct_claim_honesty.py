"""Overview/Book weight% must not invent 100% of book when cash is unreadable."""

from __future__ import annotations

import json
from pathlib import Path

from openbb_backend.desk import (
    cash_of_book_bit,
    deployed_bit,
    fees_of_start_bit,
    load_desk_snapshot,
    realized_of_start_bit,
    realized_unreadable_suffix,
)


def _write_book(tmp: Path, portfolio: dict) -> None:
    (tmp / "portfolio.json").write_text(json.dumps(portfolio))
    (tmp / "trades.jsonl").write_text("")


def test_deployed_bit_euro_beside_pct() -> None:
    assert deployed_bit(50_000.0, 50.0) == "€50,000 · 50%"
    assert deployed_bit(1_000.0, 100.0) == "€1,000 · 100%"
    assert deployed_bit(0.0, 0.0) == "€0 · 0%"
    assert deployed_bit(250.0) == "€250"
    assert deployed_bit(None, 26.0) == "26%"
    assert deployed_bit(None, None) == ""
    assert deployed_bit(True, True) == ""  # type: ignore[arg-type]
    assert deployed_bit(39_667.0, 39.373) == "€39,667 · 39.4%"
    assert deployed_bit(39_667.0, 39.373) != "€39,667 · 39%"
    assert deployed_bit(40.0, 0.04) == "€40 · 0.04%"
    assert deployed_bit(39_697.18, 39.373) == "€39,697.18 · 39.4%"
    assert deployed_bit(0.35, 0.04) == "€0.35 · 0.04%"


def test_cash_of_book_bit_euro_beside_pct() -> None:
    """Cash share reuses unsigned €·% shape (speak-both-sides vs deployed)."""
    assert cash_of_book_bit(50_000.0, 50.0) == "€50,000 · 50%"
    assert cash_of_book_bit(0.0, 0.0) == "€0 · 0%"
    assert cash_of_book_bit(None, 40.0) == "40%"
    assert cash_of_book_bit(True, True) == ""  # type: ignore[arg-type]
    assert cash_of_book_bit(61_079.0, 60.627) == "€61,079 · 60.6%"
    assert cash_of_book_bit(61_079.0, 60.627) != "€61,079 · 61%"
    assert cash_of_book_bit(40.0, 0.04) == "€40 · 0.04%"
    assert cash_of_book_bit(61_078.71, 60.627) == "€61,078.71 · 60.6%"
    assert cash_of_book_bit(61_078.71, 60.627) != "€61,079 · 60.6%"
    assert cash_of_book_bit(0.35, 0.04) == "€0.35 · 0.04%"


def test_fees_of_start_bit_euro_beside_pct() -> None:
    """Fees use cents + one-decimal % of start (fee-burn peer)."""
    assert fees_of_start_bit(1_655.61, 1.65561) == "€1,655.61 · 1.7%"
    assert fees_of_start_bit(0.0, 0.0) == "€0.00 · 0.0%"
    assert fees_of_start_bit(50.0) == "€50.00"
    assert fees_of_start_bit(None, 2.0) == "2.0%"
    assert fees_of_start_bit(None, None) == ""
    assert fees_of_start_bit(True, True) == ""  # type: ignore[arg-type]


def test_fees_of_start_bit_keeps_tiny_nonzero_pct() -> None:
    """A real €2 commission must not print as a flat 0.0% of start."""
    assert fees_of_start_bit(2.0, 0.002) == "€2.00 · 0.002%"
    assert fees_of_start_bit(5.5, 0.0055) == "€5.50 · 0.01%"
    assert fees_of_start_bit(None, 0.002) == "0.002%"
    assert "0.0%" not in fees_of_start_bit(2.0, 0.002)
    assert fees_of_start_bit(True, 0.002) == "0.002%"  # type: ignore[arg-type]
    assert fees_of_start_bit(2.0, True) == "€2.00"  # type: ignore[arg-type]


def test_realized_of_start_bit_euro_beside_pct() -> None:
    """Realized uses signed cents + % of start (fees peer)."""
    assert realized_of_start_bit(250.5, 0.2505) == "€+250.50 · +0.3%"
    assert realized_of_start_bit(-80.25, -0.08025) == "€-80.25 · -0.1%"
    assert realized_of_start_bit(0.0, 0.0) == "€+0.00 · +0.0%"
    assert realized_of_start_bit(50.0) == "€+50.00"
    assert realized_of_start_bit(None, 2.0) == "+2.0%"
    assert realized_of_start_bit(None, None) == ""
    assert realized_of_start_bit(True, True) == ""  # type: ignore[arg-type]


def test_realized_of_start_bit_keeps_tiny_nonzero_pct() -> None:
    """A real −€0.37 close must not print as a flat −0.0% of start."""
    assert realized_of_start_bit(-0.37, -0.00037) == "€-0.37 · -0.0004%"
    assert realized_of_start_bit(5.5, 0.0055) == "€+5.50 · +0.01%"
    assert realized_of_start_bit(None, -0.00037) == "-0.0004%"
    assert "-0.0%" not in realized_of_start_bit(-0.37, -0.00037)
    assert realized_of_start_bit(True, -0.00037) == "-0.0004%"  # type: ignore[arg-type]
    assert realized_of_start_bit(-0.37, True) == "€-0.37"  # type: ignore[arg-type]
    # Partial unreadable closes → thin + share + vs readable + lean + Δ.
    assert realized_of_start_bit(5.5, n_sells=2, n_readable=1) == (
        "€+5.50 · thin · 1 unreadable · hot · 50% · vs 1 readable · 50%"
        " · unreadable vs readable clash · unreadable hot · readable ok"
        " · Δ thin · 0pp · lean vs Δ align · thin"
    )
    assert realized_of_start_bit(5.5, n_sells=1, n_readable=1) == "€+5.50"
    assert realized_unreadable_suffix(2, 1) == (
        " · thin · 1 unreadable · hot · 50% · vs 1 readable · 50%"
        " · unreadable vs readable clash · unreadable hot · readable ok"
        " · Δ thin · 0pp · lean vs Δ align · thin"
    )
    assert realized_unreadable_suffix(5, 4) == (
        " · thin · 1 unreadable · quiet · 20% · vs 4 readable · strong · 80%"
        " · unreadable vs readable align · quiet|strong"
        " · Δ wide · -60pp · lean vs Δ align · wide · Δ lead · readable"
        " · Δ lead size · 4× · Δ lead size sides · readable 80% · unreadable 20%"
    )
    # Mid both severities → share+vs readable only (lean silent → no Δ).
    # 1/3 cannot print whole 33% / 67%.
    assert (
        realized_unreadable_suffix(3, 2)
        == " · thin · 1 unreadable · 33.3% · vs 2 readable · 66.7%"
    )
    # Readable thin (<50%): 1 of 4 closes → align · hot|thin + adverse wide Δ.
    assert realized_unreadable_suffix(4, 1) == (
        " · thin · 3 unreadable · hot · 75% · vs 1 readable · thin · 25%"
        " · unreadable vs readable align · hot|thin"
        " · Δ wide · +50pp · lean vs Δ align · wide · Δ lead · unreadable"
        " · Δ lead size · 3× · Δ lead size sides · unreadable 75% · readable 25%"
    )
    assert realized_unreadable_suffix(2, 2) == ""
    assert realized_unreadable_suffix(True, 1) == ""  # type: ignore[arg-type]


def test_realized_unreadable_shares_keep_live_tenth() -> None:
    """1/3 cannot print whole 33% / 67% beside counts that already said 1/3."""
    from openbb_backend.desk import (
        realized_unreadable_readable_share,
        realized_unreadable_readable_share_suffix,
        realized_unreadable_share,
        realized_unreadable_share_suffix,
        realized_unreadable_vs_readable_delta,
        realized_unreadable_vs_readable_delta_lead_size_sides,
        realized_unreadable_vs_readable_delta_suffix,
        realized_unreadable_vs_readable_lean,
    )

    pct, sev, warn = realized_unreadable_share(3, 2)
    assert pct == 33.3
    assert sev == ""
    assert warn is False
    assert realized_unreadable_share_suffix(3, 2) == " · 33.3%"
    n, rpct, rsev, rwarn = realized_unreadable_readable_share(3, 2)
    assert n == 2
    assert rpct == 66.7
    assert rsev == ""
    assert rwarn is False
    assert (
        realized_unreadable_readable_share_suffix(3, 2)
        == " · vs 2 readable · 66.7%"
    )
    # Fixture 2/3 cannot print whole 67%.
    pct, sev, warn = realized_unreadable_share(3, 1)
    assert pct == 66.7
    assert sev == "hot"
    assert warn is True
    assert realized_unreadable_share_suffix(3, 1) == " · hot · 66.7%"
    n, rpct, rsev, rwarn = realized_unreadable_readable_share(3, 1)
    assert n == 1
    assert rpct == 33.3
    assert rsev == "thin"
    lean, _lwarn = realized_unreadable_vs_readable_lean(sev, rsev)
    dpp, dsev, lvd, _lvdw = realized_unreadable_vs_readable_delta(
        pct, rpct, lean_bit=lean
    )
    assert dpp == 33.4
    assert dsev == "wide"
    assert lvd == "align · wide"
    assert "Δ wide · +33.4pp" in realized_unreadable_vs_readable_delta_suffix(3, 1)
    assert (
        realized_unreadable_vs_readable_delta_lead_size_sides(
            pct, rpct, delta_lead="unreadable"
        )
        == "unreadable 66.7% · readable 33.3%"
    )
    # Exact wholes stay compact.
    assert realized_unreadable_share_suffix(2, 1) == " · hot · 50%"
    assert realized_unreadable_share_suffix(5, 4) == " · quiet · 20%"
    # Tiny nonzero share cannot print 0%.
    tiny, tiny_sev, _tw = realized_unreadable_share(250, 249)
    assert tiny == 0.4
    assert tiny_sev == "quiet"
    assert realized_unreadable_share_suffix(250, 249) == " · quiet · 0.4%"


def test_weight_pct_none_when_cash_bool(tmp_path: Path) -> None:
    """Bool cash → strip still €0, but never invent 100% of book / deployed."""
    _write_book(
        tmp_path,
        {
            "cash": True,
            "initial_cash": 100_000,
            "holdings": {"AAPL": 10},
            "avg_buy_price": {"AAPL": 100.0},
            "total_fees_paid": 0,
        },
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["cash"] == 0.0
    assert snap["cash_readable"] is False
    # OpenBB markdown peer: never invent holdings-only equity / −100% ret /
    # next-buy from coerced €0 cash.
    assert snap["equity"] is None
    assert snap["equity_cost"] is None
    assert snap["ret_pct"] is None
    assert snap["deployed_pct"] is None
    assert snap["deployed_eur"] is None
    assert snap["deployed_bit"] == ""
    assert snap["cash_of_book_eur"] is None
    assert snap["cash_of_book_pct"] is None
    assert snap["cash_bit"] == ""
    entry = snap.get("entry_size") or {}
    assert entry.get("capped_by") == "unreadable"
    assert snap["holdings"]
    row = snap["holdings"][0]
    assert row["symbol"] == "AAPL"
    assert row["weight_pct"] is None
    assert row["weight_bar_pct"] is None
    # Absolute sleeve € still speaks.
    assert row["market_value"] == 1000.0
    # Conc peer: never invent cash 0% / largest 100% from holdings-only equity.
    br = snap["book_risk"]
    assert br["cash_eur"] is None
    assert br["cash_pct"] is None
    assert br["cash_bit"] == ""
    assert br["largest_pct"] is None
    assert br["largest_symbol"] == "AAPL"
    assert br["largest_eur"] == 1000.0
    assert br["largest_bit"] == "AAPL €1,000"
    assert br["open_positions"] == 1
    assert "cash unreadable" in br["note"]
    conc = snap.get("concentration_glance") or {}
    assert conc.get("largest_pct") is None
    assert conc.get("warn") is True
    # Next-buy peer: never invent calm ``no cash`` from strip €0 cash.
    es = snap.get("entry_size") or {}
    assert es.get("capped_by") == "unreadable"
    assert es.get("eur") == 0.0
    nb = snap.get("next_buy_glance") or {}
    assert nb.get("capped_by") == "unreadable"
    assert nb.get("tone") == "warn"
    assert str(nb.get("line") or "") == "Next buy n/a · cash unreadable"


def test_equity_none_empty_book_when_cash_bool(tmp_path: Path) -> None:
    """Bool cash + empty book → equity/ret n/a (never invent −100% wiped)."""
    _write_book(
        tmp_path,
        {
            "cash": True,
            "initial_cash": 100_000,
            "holdings": {},
            "avg_buy_price": {},
            "total_fees_paid": 0,
        },
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["cash"] == 0.0
    assert snap["cash_readable"] is False
    assert snap["equity"] is None
    assert snap["ret_pct"] is None
    assert snap["positions"] == 0
    entry = snap.get("entry_size") or {}
    assert entry.get("capped_by") == "unreadable"


def test_weight_pct_computes_when_cash_zero_readable(tmp_path: Path) -> None:
    """Honest cash=0 still weights — unreadable ≠ empty wallet."""
    _write_book(
        tmp_path,
        {
            "cash": 0,
            "initial_cash": 100_000,
            "holdings": {"AAPL": 10},
            "avg_buy_price": {"AAPL": 100.0},
            "total_fees_paid": 0,
        },
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["cash"] == 0.0
    assert snap["cash_readable"] is True
    assert snap["deployed_pct"] is not None
    assert abs(float(snap["deployed_pct"]) - 100.0) < 1e-6
    assert snap["deployed_eur"] == 1000.0
    assert snap["deployed_bit"] == "€1,000 · 100%"
    assert snap["cash_of_book_eur"] == 0.0
    assert abs(float(snap["cash_of_book_pct"]) - 0.0) < 1e-6
    assert snap["cash_bit"] == "€0 · 0%"
    br = snap["book_risk"]
    assert br["cash_eur"] == 0.0
    assert abs(float(br["cash_pct"]) - 0.0) < 1e-6
    assert br["cash_bit"] == "€0 · 0%"
    row = snap["holdings"][0]
    assert abs(float(row["weight_pct"]) - 100.0) < 1e-6
    assert abs(float(row["weight_bar_pct"]) - 100.0) < 1e-6
    es = snap.get("entry_size") or {}
    assert es.get("capped_by") == "no_cash"
    assert es.get("eur") == 0.0


def test_desk_skipped_holdings_ghost_null_qty(
    tmp_path: Path, monkeypatch
) -> None:
    """xang1234 #885 desk parity: null-qty ghosts thin ledger + Overview/Book."""
    from openbb_backend import main as backend
    from starlette.testclient import TestClient

    _write_book(
        tmp_path,
        {
            "cash": 10_000,
            "initial_cash": 10_000,
            "holdings": {"GOOD": 2, "GHOST": None},
            "avg_buy_price": {"GOOD": 100.0, "GHOST": 50.0},
            "total_fees_paid": 0,
        },
    )
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["holdings_skipped"] == 1
    assert snap["positions"] == 1
    assert (
        snap["positions_label"]
        == "1 · 1 skipped · hot · 50% · vs 1 usable · 50%"
    )
    assert snap["ledger_health"]["severity"] == "thin"
    assert (
        "1 skipped holding · hot · 50% · vs 1 usable · 50%"
        in snap["ledger_health"]["line"]
    )
    assert snap["ledger_health"]["holdings_skipped_share_pct"] == 50.0
    assert snap["ledger_health"]["holdings_usable_share_pct"] == 50.0
    assert (
        snap["ledger_health"]["holdings_skipped_vs_usable_lean"]
        == "skipped vs usable clash · skipped hot · usable ok"
    )
    assert snap["ledger_health"]["holdings_skipped_vs_usable_lean_warn"] is True
    assert snap["ledger_health"]["holdings_skipped_vs_usable_delta_pp"] == 0
    assert (
        snap["ledger_health"]["holdings_skipped_vs_usable_delta_severity"]
        == "thin"
    )
    assert (
        snap["ledger_health"]["holdings_skipped_vs_usable_lean_vs_delta"]
        == "align · thin"
    )
    assert snap["ledger_health"]["holdings_skipped_vs_usable_delta_lead"] == ""
    assert (
        "skipped vs usable clash · skipped hot · usable ok"
        " · Δ thin · 0pp · lean vs Δ align · thin"
        " · thin shards clash · holdings thin · trades ok · hot · 1/2 · vs 1 ok · 50% · thin vs ok clash · thin hot · ok ok · Δ thin · 0pp · lean vs Δ align · thin"
        in snap["ledger_health"]["lean"]
    )
    assert "Δ lead ·" not in snap["ledger_health"]["lean"]
    assert snap["ledger_health"]["thin_shards"] == (
        "thin shards clash · holdings thin · trades ok · hot · 1/2 · vs 1 ok · 50% · thin vs ok clash · thin hot · ok ok · Δ thin · 0pp · lean vs Δ align · thin"
    )
    assert snap["ledger_health"]["thin_shards_warn"] is True
    assert snap["ledger_health"]["thin_shards_n"] == 1
    assert snap["ledger_health"]["thin_shards_share_pct"] == 50.0
    assert snap["ledger_health"]["thin_shards_share_severity"] == "hot"

    client = TestClient(backend.app)
    overview = client.get("/desk")
    assert overview.status_code == 200
    assert "1 · 1 skipped · hot · 50% · vs 1 usable · 50%" in overview.text
    assert "skipped vs usable clash · skipped hot · usable ok" in overview.text
    assert "Δ thin · 0pp" in overview.text
    assert "lean vs Δ align · thin" in overview.text
    assert (
        "thin shards clash · holdings thin · trades ok · hot · 1/2 · vs 1 ok · 50% · thin vs ok clash · thin hot · ok ok · Δ thin · 0pp · lean vs Δ align · thin"
        in overview.text
    )
    assert "ghost open-lot keys skipped" in overview.text
    book = client.get("/desk/book")
    assert book.status_code == 200
    assert "1 · 1 skipped · hot · 50% · vs 1 usable · 50%" in book.text
    assert "skipped vs usable clash · skipped hot · usable ok" in book.text
    assert "Δ thin · 0pp" in book.text
    assert (
        "thin shards clash · holdings thin · trades ok · hot · 1/2 · vs 1 ok · 50% · thin vs ok clash · thin hot · ok ok · Δ thin · 0pp · lean vs Δ align · thin"
        in book.text
    )

    # All-ghost book must not speak calm empty.
    _write_book(
        tmp_path,
        {
            "cash": 10_000,
            "initial_cash": 10_000,
            "holdings": {"GHOST": None},
            "avg_buy_price": {"GHOST": 50.0},
            "total_fees_paid": 0,
        },
    )
    empty_snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert empty_snap["positions"] == 0
    assert empty_snap["holdings_skipped"] == 1
    assert (
        empty_snap["positions_label"]
        == "0 · 1 skipped · hot · 100% · vs 0 usable · thin · 0%"
    )
    assert (
        empty_snap["ledger_health"]["holdings_skipped_vs_usable_delta_lead"]
        == "skipped"
    )
    # Quieter usable 0% → size silent (all-skipped).
    assert (
        empty_snap["ledger_health"][
            "holdings_skipped_vs_usable_delta_lead_size"
        ]
        is None
    )
    assert "Δ lead · skipped" in empty_snap["ledger_health"]["lean"]
    assert "Δ lead size" not in empty_snap["ledger_health"]["lean"]
    empty_ov = client.get("/desk")
    assert empty_ov.status_code == 200
    assert "not a clean empty book" in empty_ov.text
    assert "No open positions." not in empty_ov.text
    assert "Δ lead · skipped" in empty_ov.text


def test_overview_html_cash_na_when_unreadable(
    tmp_path: Path, monkeypatch
) -> None:
    """Hero/Breadth/Book must not invent cash €0 beside equity n/a."""
    from openbb_backend import main as backend
    from starlette.testclient import TestClient

    _write_book(
        tmp_path,
        {
            "cash": True,
            "initial_cash": 100_000,
            "holdings": {"AAPL": 10},
            "avg_buy_price": {"AAPL": 100.0},
            "total_fees_paid": 0,
        },
    )
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    client = TestClient(backend.app)
    overview = client.get("/desk")
    assert overview.status_code == 200
    assert "cash n/a" in overview.text
    assert "cash €0.00" not in overview.text
    assert "Next buy n/a · cash unreadable" in overview.text
    assert "No new buy size" not in overview.text
    breadth = client.get("/desk/breadth")
    assert breadth.status_code == 200
    assert "Next buy n/a · cash unreadable" in breadth.text
    assert "Cash" in breadth.text
    book = client.get("/desk/book")
    assert book.status_code == 200
    # Book risk Cash strip uses cash_bit (empty → n/a), never invent calm €0.
    # Mix may still speak `cr €0 · 0%` of invested — that is not cash.
    risk = book.text.split("Risk metrics", 1)[-1][:500]
    cash_cell = risk.split(">Cash<", 1)[-1].split("</li>", 1)[0]
    assert "n/a" in cash_cell
    assert "€0 · 0%" not in cash_cell
    assert "cash n/a" in book.text


def test_book_html_cash_euro_beside_pct(tmp_path: Path, monkeypatch) -> None:
    """Book risk Cash strip speaks €·% (Overview cash_bit parity)."""
    from openbb_backend import main as backend
    from starlette.testclient import TestClient

    _write_book(
        tmp_path,
        {
            "cash": 50_000,
            "initial_cash": 100_000,
            "holdings": {"AAPL": 10},
            "avg_buy_price": {"AAPL": 5000.0},
            "total_fees_paid": 0,
        },
    )
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    client = TestClient(backend.app)
    book = client.get("/desk/book")
    assert book.status_code == 200
    assert "€50,000 · 50%" in book.text


def test_book_html_largest_euro_beside_pct(tmp_path: Path, monkeypatch) -> None:
    """Book risk Largest strip speaks SYM €·% (Cash bit peer)."""
    from openbb_backend import main as backend
    from openbb_backend.desk import load_desk_snapshot
    from starlette.testclient import TestClient

    _write_book(
        tmp_path,
        {
            "cash": 50_000,
            "initial_cash": 100_000,
            "holdings": {"AAPL": 10},
            "avg_buy_price": {"AAPL": 5000.0},
            "total_fees_paid": 0,
        },
    )
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    br = snap["book_risk"]
    assert br["largest_symbol"] == "AAPL"
    assert br["largest_eur"] == 50_000.0
    assert abs(float(br["largest_pct"]) - 50.0) < 1e-6
    assert br["largest_bit"] == "AAPL €50,000 · 50%"
    conc = snap.get("concentration_glance") or {}
    assert conc.get("largest_eur") == 50_000.0
    assert "AAPL €50,000 · 50%" in str(conc.get("line") or "")
    client = TestClient(backend.app)
    book = client.get("/desk/book")
    assert book.status_code == 200
    assert "AAPL €50,000 · 50%" in book.text
    overview = client.get("/desk")
    assert overview.status_code == 200
    assert "AAPL €50,000 · 50%" in overview.text


def test_book_html_mix_euro_beside_pct(tmp_path: Path, monkeypatch) -> None:
    """Book risk Mix strip speaks eq/cr €·% (Cash/Largest peer)."""
    from openbb_backend import main as backend
    from openbb_backend.desk import load_desk_snapshot
    from starlette.testclient import TestClient

    _write_book(
        tmp_path,
        {
            "cash": 20_000,
            "initial_cash": 100_000,
            "holdings": {"AAPL": 10, "BTC-USD": 1},
            "avg_buy_price": {"AAPL": 5500.0, "BTC-USD": 25_000.0},
            "total_fees_paid": 0,
        },
    )
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    br = snap["book_risk"]
    assert br["equity_eur"] == 55_000.0
    assert br["crypto_eur"] == 25_000.0
    assert abs(float(br["equity_pct"]) - 68.8) < 0.1
    assert abs(float(br["crypto_pct"]) - 31.2) < 0.1
    assert br["mix_bit"] == "eq €55,000 · 68.8% / cr €25,000 · 31.2%"
    assert "mix eq €55,000 · 68.8% / cr €25,000 · 31.2%" in br["note"]
    client = TestClient(backend.app)
    book = client.get("/desk/book")
    assert book.status_code == 200
    assert "eq €55,000 · 68.8% / cr €25,000 · 31.2%" in book.text
    assert "eq €55,000 · 69%" not in book.text


def test_overview_html_fees_na_when_unreadable(
    tmp_path: Path, monkeypatch
) -> None:
    """Fees strip must not invent €0.00 when total_fees_paid is bool."""
    from openbb_backend import main as backend
    from starlette.testclient import TestClient

    _write_book(
        tmp_path,
        {
            "cash": 90_000,
            "initial_cash": 100_000,
            "holdings": {"AAPL": 10},
            "avg_buy_price": {"AAPL": 100.0},
            "total_fees_paid": True,
        },
    )
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    client = TestClient(backend.app)
    overview = client.get("/desk")
    assert overview.status_code == 200
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["fees_readable"] is False
    assert snap["fees"] == 0.0
    assert snap["fees_of_start_eur"] is None
    assert snap["fees_of_start_pct"] is None
    assert snap["fees_bit"] == ""
    # Fee-burn glance peer: speak n/a (never invent calm €0 / 0% of start).
    fb = snap.get("fee_burn_glance") or {}
    assert fb.get("ready") is True
    assert fb.get("tone") == "warn"
    assert fb.get("fees") is None
    assert "unreadable" in str(fb.get("line") or "")
    assert "fees n/a · unreadable" in overview.text
    # Overview Fees strip (not the fee-burn glance sub which also says Fees).
    fees_strip = overview.text.split(">Fees</span>", 1)
    assert len(fees_strip) == 2
    assert "n/a" in fees_strip[1][:80]
    assert "€0.00" not in fees_strip[1][:80]
    breadth = client.get("/desk/breadth")
    assert breadth.status_code == 200
    assert "fees n/a · unreadable" in breadth.text
    # Breadth Cash strip Fee drag (glance sub also says "Fee drag").
    drag_parts = breadth.text.split(">Fee drag</span>", 1)
    assert len(drag_parts) == 2
    assert "n/a" in drag_parts[1][:120]
    assert "€0.00" not in drag_parts[1][:120]


def test_fees_readable_when_honest_zero(tmp_path: Path) -> None:
    """Honest fees=0 still speaks €0 · 0% — unreadable ≠ no fee drag."""
    _write_book(
        tmp_path,
        {
            "cash": 100_000,
            "initial_cash": 100_000,
            "holdings": {},
            "avg_buy_price": {},
            "total_fees_paid": 0,
        },
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["fees"] == 0.0
    assert snap["fees_readable"] is True
    assert snap["fees_of_start_eur"] == 0.0
    assert abs(float(snap["fees_of_start_pct"]) - 0.0) < 1e-6
    assert snap["fees_bit"] == "€0.00 · 0.0%"
    # No sells → honest ±€0 · ±0% of start (not bare €).
    assert snap["realized"] == 0.0
    assert snap["realized_of_start_eur"] == 0.0
    assert abs(float(snap["realized_of_start_pct"]) - 0.0) < 1e-6
    assert snap["realized_bit"] == "€+0.00 · +0.0%"


def test_realized_of_start_euro_beside_pct(tmp_path: Path) -> None:
    """Known sells + start → Realized strip speaks € · % of seed (fees peer)."""
    _write_book(
        tmp_path,
        {
            "cash": 90_000,
            "initial_cash": 100_000,
            "holdings": {},
            "avg_buy_price": {},
            "total_fees_paid": 0,
        },
    )
    (tmp_path / "trades.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "type": "SELL",
                        "symbol": "AAPL",
                        "profit_loss": 250.5,
                        "timestamp": "2026-12-01T12:00:00+00:00",
                    }
                ),
                json.dumps(
                    {
                        "type": "SELL",
                        "symbol": "MSFT",
                        "profit_loss": -50.0,
                        "timestamp": "2026-12-01T13:00:00+00:00",
                    }
                ),
            ]
        )
        + "\n"
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert abs(float(snap["realized"]) - 200.5) < 1e-9
    assert snap["realized_of_start_eur"] == 200.5
    assert abs(float(snap["realized_of_start_pct"]) - 0.2005) < 1e-6
    assert snap["realized_bit"] == "€+200.50 · +0.2%"


def test_realized_of_start_euro_only_when_initial_unreadable(
    tmp_path: Path,
) -> None:
    """Bool start → € only on Realized; never invent calm ±0% of seed."""
    _write_book(
        tmp_path,
        {
            "cash": 90_000,
            "initial_cash": True,
            "holdings": {},
            "avg_buy_price": {},
            "total_fees_paid": 0,
        },
    )
    (tmp_path / "trades.jsonl").write_text(
        json.dumps(
            {
                "type": "SELL",
                "symbol": "AAPL",
                "profit_loss": 50.0,
                "timestamp": "2026-12-01T12:00:00+00:00",
            }
        )
        + "\n"
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["realized"] == 50.0
    assert snap["realized_of_start_eur"] == 50.0
    assert snap["realized_of_start_pct"] is None
    assert snap["realized_bit"] == "€+50.00"


def test_realized_na_when_sell_pnl_unreadable(
    tmp_path: Path, monkeypatch
) -> None:
    """Sells with bool P&L → Realized n/a (never invent calm ±€0 / ±0%)."""
    from openbb_backend import main as backend
    from starlette.testclient import TestClient

    _write_book(
        tmp_path,
        {
            "cash": 90_000,
            "initial_cash": 100_000,
            "holdings": {},
            "avg_buy_price": {},
            "total_fees_paid": 0,
        },
    )
    (tmp_path / "trades.jsonl").write_text(
        json.dumps(
            {
                "type": "SELL",
                "symbol": "AAPL",
                "profit_loss": True,
                "timestamp": "2026-12-01T12:00:00+00:00",
            }
        )
        + "\n"
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["realized"] is None
    assert snap["realized_of_start_eur"] is None
    assert snap["realized_of_start_pct"] is None
    assert snap["realized_bit"] == ""
    assert snap["realized_unreadable"] == 1
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    client = TestClient(backend.app)
    overview = client.get("/desk")
    assert overview.status_code == 200
    realized_strip = overview.text.split(">Realized</span>", 1)
    assert len(realized_strip) == 2
    assert "n/a" in realized_strip[1][:80]
    assert "€+0.00" not in realized_strip[1][:80]
    assert "€0.00" not in realized_strip[1][:80]


def test_realized_thin_when_some_sell_pnl_unreadable(tmp_path: Path) -> None:
    """Mixed readable + bool sell P&L → € sum · thin (not calm complete book)."""
    _write_book(
        tmp_path,
        {
            "cash": 90_000,
            "initial_cash": 100_000,
            "holdings": {},
            "avg_buy_price": {},
            "total_fees_paid": 50,
        },
    )
    (tmp_path / "trades.jsonl").write_text(
        json.dumps(
            {
                "type": "SELL",
                "symbol": "OK",
                "profit_loss": 5.5,
                "timestamp": "2026-12-01T12:00:00+00:00",
            }
        )
        + "\n"
        + json.dumps(
            {
                "type": "SELL",
                "symbol": "BAD",
                "profit_loss": True,
                "timestamp": "2026-12-01T13:00:00+00:00",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["realized"] == 5.5
    assert snap["realized_unreadable"] == 1
    assert snap["realized_bit"] == (
        "€+5.50 · +0.01% · thin · 1 unreadable · hot · 50% · vs 1 readable · 50%"
        " · unreadable vs readable clash · unreadable hot · readable ok"
        " · Δ thin · 0pp · lean vs Δ align · thin"
    )
    # Fee-burn vs bit parity (Charts peer) — partial € ≠ calm full P&L;
    # absolute K alone hid ownership share; unreadable% alone hid usable;
    # share labels alone hid severity agreement (lean); lean alone hid Δ.
    fb = snap.get("fee_burn_glance") or {}
    assert fb.get("ready") is True
    assert fb.get("realized_unreadable") == 1
    assert fb.get("realized_unreadable_share_pct") == 50.0
    assert fb.get("realized_unreadable_share_severity") == "hot"
    assert fb.get("realized_unreadable_share_warn") is True
    assert fb.get("realized_readable_n") == 1
    assert fb.get("realized_readable_share_pct") == 50.0
    assert (
        fb.get("realized_unreadable_vs_readable_lean")
        == "unreadable vs readable clash · unreadable hot · readable ok"
    )
    assert fb.get("realized_unreadable_vs_readable_lean_warn") is True
    assert fb.get("realized_unreadable_vs_readable_delta_pp") == 0
    assert fb.get("realized_unreadable_vs_readable_delta_severity") == "thin"
    assert fb.get("realized_unreadable_vs_readable_lean_vs_delta") == (
        "align · thin"
    )
    assert fb.get("realized_unreadable_vs_readable_delta_lead") == ""
    # 0pp thin → no lead → size silent.
    assert fb.get("realized_unreadable_vs_readable_delta_lead_size") is None
    line = str(fb.get("line") or "")
    assert "vs €+5.50 P&L" in line
    assert "vs €5.50 P&L" not in line
    assert "thin · 1 unreadable" in line
    assert "fees>P&L" in line
    assert "TP/SL live" in line
    assert fb.get("defensive_exits_live") is True
    # Fee-burn line may clip lean/Δ — Overview realized_bit + meta still speak.
    assert line.endswith("…") or ("unreadable vs readable clash" in line)


def test_fees_of_start_euro_beside_pct(tmp_path: Path) -> None:
    """Known fees + start → strip speaks € · % of seed (cash €·% peer)."""
    _write_book(
        tmp_path,
        {
            "cash": 90_000,
            "initial_cash": 100_000,
            "holdings": {},
            "avg_buy_price": {},
            "total_fees_paid": 1_655.61,
        },
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["fees_of_start_eur"] == 1_655.61
    assert abs(float(snap["fees_of_start_pct"]) - 1.65561) < 1e-6
    assert snap["fees_bit"] == "€1,655.61 · 1.7%"


def test_fees_of_start_euro_only_when_initial_unreadable(tmp_path: Path) -> None:
    """Bool start → € only on strip; never invent calm 0% of seed."""
    _write_book(
        tmp_path,
        {
            "cash": 90_000,
            "initial_cash": True,
            "holdings": {},
            "avg_buy_price": {},
            "total_fees_paid": 50.0,
        },
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["fees_readable"] is True
    assert snap["fees_of_start_eur"] == 50.0
    assert snap["fees_of_start_pct"] is None
    assert snap["fees_bit"] == "€50.00"


def test_fee_burn_start_na_when_initial_unreadable(
    tmp_path: Path, monkeypatch
) -> None:
    """Fee-burn must not invent calm empty when start is bool and fees known."""
    from openbb_backend import main as backend
    from starlette.testclient import TestClient

    _write_book(
        tmp_path,
        {
            "cash": 90_000,
            "initial_cash": True,
            "holdings": {},
            "avg_buy_price": {},
            "total_fees_paid": 50.0,
        },
    )
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    client = TestClient(backend.app)
    overview = client.get("/desk")
    assert overview.status_code == 200
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    fb = snap.get("fee_burn_glance") or {}
    assert fb.get("ready") is True
    assert fb.get("tone") == "warn"
    assert fb.get("fees") == 50.0
    assert fb.get("initial") is None
    assert "start n/a · unreadable" in str(fb.get("line") or "")
    assert "start n/a · unreadable" in overview.text
    assert "quiet" not in str(fb.get("line") or "")
    breadth = client.get("/desk/breadth")
    assert breadth.status_code == 200
    assert "start n/a · unreadable" in breadth.text


def test_daily_loss_start_na_when_initial_unreadable(
    tmp_path: Path, monkeypatch
) -> None:
    """Day-loss must not invent calm clear when start is bool and day P&L known."""
    from openbb_backend import main as backend
    from openbb_backend.charts import load_chart_payload
    from starlette.testclient import TestClient

    _write_book(
        tmp_path,
        {
            "cash": 90_000,
            "initial_cash": True,
            "holdings": {},
            "avg_buy_price": {},
            "total_fees_paid": 0,
        },
    )
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    client = TestClient(backend.app)
    overview = client.get("/desk")
    assert overview.status_code == 200
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    dl = snap.get("daily_loss_glance") or {}
    assert dl.get("ready") is True
    assert dl.get("tone") == "warn"
    assert dl.get("pnl") == 0.0
    assert dl.get("initial") is None
    assert "start n/a · unreadable" in str(dl.get("line") or "")
    assert "start n/a · unreadable" in overview.text
    assert "clear" not in str(dl.get("line") or "")
    charts = load_chart_payload(tmp_path)
    cg = charts.get("daily_loss_glance") or {}
    assert cg.get("ready") is True
    assert cg.get("tone") == "warn"
    assert "start n/a · unreadable" in str(cg.get("line") or "")
    breadth = client.get("/desk/breadth")
    assert breadth.status_code == 200
    assert "start n/a · unreadable" in breadth.text


def test_realized_none_when_all_sell_pnl_unreadable(tmp_path: Path) -> None:
    """Sells with only bool/gap P&L → realized n/a (never invent +€0.00)."""
    _write_book(
        tmp_path,
        {
            "cash": 100_000,
            "initial_cash": 100_000,
            "holdings": {},
            "avg_buy_price": {},
            "total_fees_paid": 12.0,
        },
    )
    (tmp_path / "trades.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "timestamp": "2026-11-29 10:00:00",
                        "type": "SELL",
                        "symbol": "BAD",
                        "quantity": 1,
                        "price": 10,
                        "commission": 1,
                        "profit_loss": True,
                    }
                ),
                json.dumps(
                    {
                        "timestamp": "2026-11-29 11:00:00",
                        "type": "SELL",
                        "symbol": "GAP",
                        "quantity": 1,
                        "price": 10,
                        "commission": 1,
                        "profit_loss": None,
                    }
                ),
            ]
        )
        + "\n"
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["sell_count"] == 2
    assert snap["realized"] is None
    # Fee-burn must not invent fees>P&L vs calm €0 closed book.
    fb = snap.get("fee_burn_glance") or {}
    assert fb.get("realized") is None
    assert fb.get("fees_gt_realized") is False


def test_realized_zero_when_no_sells(tmp_path: Path) -> None:
    """No closes → honest €0 realized (unreadable ≠ empty ledger)."""
    _write_book(
        tmp_path,
        {
            "cash": 100_000,
            "initial_cash": 100_000,
            "holdings": {},
            "avg_buy_price": {},
            "total_fees_paid": 0,
        },
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert snap["sell_count"] == 0
    assert snap["realized"] == 0.0


def test_overview_html_realized_na_when_unreadable(
    tmp_path: Path, monkeypatch
) -> None:
    """Overview Realized strip must speak n/a when every sell P&L is bool."""
    from openbb_backend import main as backend
    from starlette.testclient import TestClient

    _write_book(
        tmp_path,
        {
            "cash": 100_000,
            "initial_cash": 100_000,
            "holdings": {},
            "avg_buy_price": {},
            "total_fees_paid": 0,
        },
    )
    (tmp_path / "trades.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-11-29 10:00:00",
                "type": "SELL",
                "symbol": "BAD",
                "quantity": 1,
                "price": 10,
                "commission": 1,
                "profit_loss": True,
            }
        )
        + "\n"
    )
    monkeypatch.setattr(backend, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DESK_LIVE_MARKS", "0")
    client = TestClient(backend.app)
    overview = client.get("/desk")
    assert overview.status_code == 200
    block = overview.text.split("Realized", 1)[-1][:80]
    assert "n/a" in block
    assert "€+0.00" not in block
    assert "€0.00" not in block


def test_weight_pct_split_when_cash_and_holding(tmp_path: Path) -> None:
    _write_book(
        tmp_path,
        {
            "cash": 50_000,
            "initial_cash": 100_000,
            "holdings": {"AAPL": 10},
            "avg_buy_price": {"AAPL": 5000.0},
            "total_fees_paid": 0,
        },
    )
    snap = load_desk_snapshot(tmp_path, live_marks=False)
    assert abs(float(snap["deployed_pct"]) - 50.0) < 1e-6
    assert snap["deployed_eur"] == 50_000.0
    assert snap["deployed_bit"] == "€50,000 · 50%"
    assert snap["cash_of_book_eur"] == 50_000.0
    assert abs(float(snap["cash_of_book_pct"]) - 50.0) < 1e-6
    assert snap["cash_bit"] == "€50,000 · 50%"
    assert snap["sizer_leftover_bit"] == ""
    br = snap["book_risk"]
    assert br["cash_eur"] == 50_000.0
    assert abs(float(br["cash_pct"]) - 50.0) < 1e-6
    assert br["cash_bit"] == "€50,000 · 50%"
    assert "cash €50,000 · 50%" in br["note"]
    assert br["largest_eur"] == 50_000.0
    assert abs(float(br["largest_pct"]) - 50.0) < 1e-6
    assert br["largest_bit"] == "AAPL €50,000 · 50%"
    assert "largest AAPL €50,000 · 50%" in br["note"]
    assert br["equity_eur"] == 50_000.0
    assert br["crypto_eur"] == 0.0
    assert abs(float(br["equity_pct"]) - 100.0) < 1e-6
    assert abs(float(br["crypto_pct"]) - 0.0) < 1e-6
    assert br["mix_bit"] == "eq €50,000 · 100% / cr €0 · 0%"
    assert "mix eq €50,000 · 100% / cr €0 · 0%" in br["note"]
    row = snap["holdings"][0]
    assert abs(float(row["weight_pct"]) - 50.0) < 1e-6
