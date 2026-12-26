# Invest more than 40%? — 2026-12-26

GitHub [#10](https://github.com/raro42/ai-stock-checker/issues/10) asked
whether the paper book should invest more than the current ~40%, or stay
with this cash.

## Live book

Scan last at check time: equity `€100,758.64` · **+0.76% vs start** ·
cash `€61,078.71 · 60.6%` · deployed `€39,679.93 · 39.4%`. Book **5/5**.
Last fill **2026-12-19**. Next buy would be about `€6,108` (~10% cash)
but the book is full, so that cash stays parked.

Five fills at **10% of remaining cash** from `€100,000` leave about
`€58,967` (**59%**) idle even at 5/5. Deployed near 40% is that leftover.
It is not a stay-40% target.

A 30% name cap cannot put `€61,078.71` into one held fund (one-name room
about `€23,326` on cost marks). The four held listed funds together still
have room. A same-price park today would pay about `€152` in buy fees
and would not reprint past fund gains.

## Replay (not a live rule)

Reproduce with `python3 scripts/benchmark_listed_funds.py`.

The 24h-hold replay still parks idle cash into held listed funds after
the book first filled 5/5, keeps a 15% cash buffer, stays under the 30%
cap, and pays Revolut-like fees. One add on `2026-12-11 23:59:59` spent
about `€45,736` and `€114` buy fees.

Daily-close marks through the last finite Yahoo closes (Xetra
`2026-12-23`, SPY `2026-12-24`):

| Book | Daily-close equity | vs `€100,000` |
| --- | ---: | ---: |
| Live ledger | `€100,753` | `+0.75%` |
| Idle-cash what-if | `€101,821` | `+1.82%` |
| Difference | `+€1,068` | `+1.07%` |

Scan-last equity the same evening was `€100,758.64`. Daily closes are
not the scan last. This short full-book fund window is not the 153-day
paper start. Window A net is still `−€156.93`. Leftover after all fees
is `+€298.20`. Tagged stops remain `−€4,162.13`.

## Decision

**Stay with this cash.** Investing more than ~40% would be a live
buy-path change (raise the sizer, or add to held names). A short what-if
that finished ahead of idle cash is not a live buy rule and not an edge
claim. Keep 24h hold, the 10% cash sizer, and Revolut-like fees.

Overview, Book, and Breadth now speak `sizer leftover · 5/5 · ~59% cash
expected` beside cash/deployed when the book is full and cash is still
near that leftover. Learn notes say deployed near 40% is leftover, not
a target. Live add-to-held stays off.
