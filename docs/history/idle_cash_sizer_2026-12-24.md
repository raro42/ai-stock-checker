# Idle cash after the 10% sizer — 2026-12-24

GitHub [#9](https://github.com/raro42/ai-stock-checker/issues/9) asked what
could lift paper return after listed funds looked stronger than the book.

## Measured leftover

Live new-trade buys take **10% of remaining cash**, then pay the fee. Five
fills from `€100,000` leave about **€58,967 (59%)** idle even when the book
is full. Rebalance buys use 10% of marked equity, but a 5/5 book never
opens a sixth slot, so leftover cash stays parked.

A 30% name cap cannot put ~61% cash into one held fund. The four held
listed funds together still have combined room under that cap. Crypto stays
out of this what-if.

Parking that cash **today** at the same marks pays a buy fee and does not
reprint a YTD or paper-start fund run that already happened. Any later
gain is unmeasured until a longer fee-aware replay respects 24h hold and
anti-churn.

Reproduce the leftover and cap room with
`python3 scripts/benchmark_listed_funds.py`. Live add-to-held stays off.

Issue #9 stays open until that live-path question is decided.
