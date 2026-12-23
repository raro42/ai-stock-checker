# Learning over time (GitHub #8) — 2026-12-23

Human asked: the paper book has run for months and earned only about 0.2%.
How can we learn from the past and drive up earnings?

Measured on the live amvara3 ledger at `2026-12-23T15:27:21Z` scan.
Not a backtest claim. Not a new entry gate.

## Book

| Meter | Value |
| --- | --- |
| Start | 2026-07-26 · €100,000 |
| Age | 150d |
| Scan-marked equity | €100,258.80 · +0.3% vs start (€259) |
| Fees | €1,901.83 · 1.9% of start |
| Realized sell P&L | €2,200.03 |
| Leftover after all fees | €298.20 |
| Fills | 108 (56 buys / 52 sells) · 31 wins / 21 losses |

Fee-burn still has €98 / 0.1pp before the 2% start warn.

## What the ledger actually says

- Gross realized looks fine. Fees ate most of it. The vs-start print is the leftover, plus open-lot marks.
- Pre-Window A (before 2026-08-12): 41 fills · fees €723.48 · realized €1,178.61 · net **+€455.13**.
- Window A promote-off: 67 fills · fees €1,178.35 · realized €1,021.42 · net **−€156.93**.
- Fill count already collapsed after August (Jul 34 · Aug 47 · Sep 8 · Oct 2 · Nov 3 · Dec 14). Anti-churn is doing work; return is still fee-thin.
- Tagged exits: SL 6 · −€4,162.13 · TP 2 · +€1,327.79 · rotation 6 · +€2,262.90 · trim 3 · −€436.45.
- 34 older closes have no `exit_reason`, so they cannot teach current `exit_policy`.
- Full-book close P&L: crypto −€389.46 · stock +€2,634.01. Window A closes were crypto +€305.85 · stock +€928.03 before fees.

## What will not drive earnings from this sample

- A new buy gate. Promote A/B is still Window A; compose promote stays off (A3).
- Treating LAYA / Ollama advisory as alpha. Advisory stays fail-open and is not a gate.
- Inventing Sharpe or a “fixed” strategy from 150 days of paper.

## What to keep measuring

1. `python3 scripts/summarize_trades.py --trades data/trades.jsonl` — now prints the Learn notes.
2. Overview / Book Learn strip — same leftover / Window A / stop facts.
3. Tag every exit so later postmortems can separate SL / TP / rotation / trim.
4. Finish Window A honesty, then Window B only when knobs match. Do not start B from this note.

CLI Learn vs-start uses cash plus fill cost when scan marks are absent. The desk Learn strip uses the same scan-marked equity as Overview.
