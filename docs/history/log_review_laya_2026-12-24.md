# Paper log review for LAYA — 2026-12-24

GitHub [#9](https://github.com/raro42/ai-stock-checker/issues/9) asked to
review good and bad paper decisions, use them to finetune LAYA, and say
what could lift return versus listed funds.

Live amvara3 book at `2026-12-24T02:14Z`:

- Marked equity `€100,500.10` · `+0.49%` vs `€100,000` start
- Cash `€61,078.71` (~61%) · five slots full
- Last fill `2026-12-19` ETH-USD buy
- Fees `€1,901.83` · leftover after fees `+€298.20`
- Open from buy: VWCE.DE `+1.73%` · SXR8.DE `+2.26%` · SPY `+1.50%` ·
  4GLD.DE `−3.29%` · ETH-USD `−0.65%`
- Closed rounds `31` wins / `20` losses
- Tagged stops `6` · `−€4,162.13` · tagged takes `2` · `+€1,327.79`
- Close P&L crypto `−€389.46` · stock `+€2,634.01`
- Worst closes are tagged BTC/ETH stops; best tagged take is BTC `+€861.84`

The book lagged a fully invested listed-fund sleeve because most capital
stayed in cash after late fund buys, while crypto stops and Revolut-like
fees ate earlier realized gains. LAYA now sees a compact lesson from that
ledger. Advisory stays fail-open and is **not** a buy gate. Catalog /
weight fine-tunes stay unused.

The 24h-hold idle-cash replay is in
[idle_cash_replay_2026-12-24.md](idle_cash_replay_2026-12-24.md).
Live add-to-held stays off.

Paper-start vs YTD listed-fund marks are in
[listed_fund_paper_start_2026-12-24.md](listed_fund_paper_start_2026-12-24.md).
YTD VWCE/SXR8 above 10% is not this book's window.
