# Google Finance as a data source? — 2026-11-29

Question: use https://www.google.com/finance/ for better market info?

## Verdict

**No — do not scrape or wire Google Finance into the paper desk.**

## Why

| Fact | Detail |
|------|--------|
| No official API | Old Google Finance API shut down **2012**. |
| Sheets only | `GOOGLEFINANCE()` works inside Google Sheets; not a Docker HTTP feed. |
| Delayed quotes | Up to ~20 minutes; not better than Yahoo/yfinance for our loop. |
| Scrape = fragile | HTML/SerpApi scrapers break, ToS risk, extra deps — against Docker-first / low-churn. |
| We already cover the need | Equities: yfinance / StockFetcher · Crypto: Binance · Optional: Finnhub · Research UI: OpenBB / pro.openbb.co |

## What would make sense instead

1. Keep Yahoo + Binance as primary marks.
2. Use Finnhub when the free key helps (news / extras already optional).
3. Prefer Chrome MCP / OpenBB for human research — not a new scrape pipeline.
4. If Yahoo fails often: harden fail-open + cache (already partly done), not Google scrape.

Bonds still out of scope. Metals/ETFs stay on the listed-fund sleeve.
