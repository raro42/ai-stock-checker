# Listed-fund paper-start vs YTD — 2026-12-24

GitHub [#9](https://github.com/raro42/ai-stock-checker/issues/9) asked why
listed funds look like they ran more than 10% while the paper book sits near
+0.5%, and what could lift return.

Yahoo daily closes, last finite bar on 2026-12-22/23. Fee-aware marks use
Revolut Standard 0.25% on the buy and stay open (no sell fee). Reproduce
with `python3 scripts/benchmark_listed_funds.py` inside Docker.

## Name the basis

| Window | VWCE.DE | SXR8.DE | SPY | 4GLD.DE |
| --- | ---: | ---: | ---: | ---: |
| YTD gross from 2026-01-02 | +16.59% | +18.06% | +8.70% | −8.52% |
| Paper-start gross from 2026-07-27 | +3.59% | +5.34% | −0.06% | −6.09% |
| Paper-start fee-aware open mark | +3.33% | +5.08% | −0.31% | −6.32% |

The paper book started on **2026-07-26**. VWCE was already `163.36` that
week versus `145.14` on 2 Jan — most of the YTD run happened **before**
the first paper fill. Comparing a YTD ETF print with this book mixes two
windows.

Live amvara3 book at this tick: marked equity `€100,479.91` · `+0.48%` vs
`€100,000` start · cash `€61,078.71` (~61%) · 5/5 slots. Paper-start
VWCE buy-hold marked at the scan last `€170.36` is about `+4.02%`. The
honest gap versus a fully invested world fund **in this paper window** is
a few points, not the YTD teens.

## What the logs still say

- Five slots at ~10% of cash leave most of the book idle even when full.
- Funds were opened late: VWCE/SXR8 on 30 Nov, SPY on 7 Dec, 4GLD on 10 Dec.
- Tagged crypto stops `−€4,162` and Revolut-like fees `€1,902` ate earlier
  realized gains. BTC over the paper window is about `−26%`.
- A 30% name cap cannot park 61% cash into one held fund.

A one-shot add into already-held listed funds after 19 Dec can look better
on a five-day mark. That is not a 151-day sample and is **not** a live buy
rule. Do not change the buy path until a longer fee-aware replay respects
the 30% cap, 24h hold, and anti-churn.

Issue #9 stays open until that live-path question is decided. Advisory
stays fail-open and is not a buy gate.
