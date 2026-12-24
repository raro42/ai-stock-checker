# Idle-cash listed-fund replay — 2026-12-24

GitHub [#9](https://github.com/raro42/ai-stock-checker/issues/9) asked what
could lift paper return after listed funds looked stronger than the book.

## Replay rules

The live book first filled **5/5 with listed funds** on **2026-12-10**
after the `4GLD.DE` buy. The replay:

- keeps the recorded ledger fills
- waits **24h** after the book is full
- parks idle cash into **held listed funds** only
- keeps a **15%** cash buffer for the next live fill
- stays under the **30%** name cap
- pays Revolut-like **0.25% · €1 min** on extra buys
- marks both books on Yahoo **daily closes**

Reproduce with `python3 scripts/benchmark_listed_funds.py`.

## Measured sample

One add on `2026-12-11 23:59:59` parked about `€45,736` and paid `€114`
in extra buy fees. No unpark was needed. Last finite closes: Xetra
`2026-12-22`, SPY `2026-12-23`, ETH `2026-12-24`.

| Book | Daily-close equity | vs `€100,000` |
| --- | ---: | ---: |
| Live ledger | `€100,387` | `+0.39%` |
| Idle-cash what-if | `€101,203` | `+1.20%` |
| Difference | `+€817` | `+0.82%` |

Scan-last equity the same morning was about `€100,512`. Daily closes are
not the scan last. This 13-day full-book fund window is not the 151-day
paper start, and it is not a YTD fund print.

## Decision

Live add-to-held stays **off**. A short what-if that finished ahead of
idle cash is not a live buy rule and not an edge claim. Keep 24h hold,
the 10% cash sizer, and Revolut-like fees.

Issue #9 can close: logs were reviewed, LAYA got the ledger lesson, YTD
was separated from the paper window, leftover cash was named, and the
idle-cash add was replayed without changing the live path.
