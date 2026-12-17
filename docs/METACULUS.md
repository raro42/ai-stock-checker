# Metaculus — do we benefit? (GitHub #6)

Short answer: **research curiosity yes · paper-desk wiring no.**

[Metaculus](https://www.metaculus.com/) is a **crowd forecasting** platform (community probabilities + Brier/baseline scoring), not a stock screener and not a tradable prediction market. Its API returns questions and aggregate forecasts — not order books, fills, or equity marks.

## Why it does not land on this desk

| Desk rule | Metaculus clash |
| --- | --- |
| Forecasts banned until walk-forward beats SPY ([README](../README.md), [DESIGN.md](../DESIGN.md)) | Community % on a question is still a forecast line |
| No new entry gates until promote A/B honesty ([AUTOPILOT.md](../AUTOPILOT.md) A3 / C1) | Wiring crowd probs into buys would be a new gate |
| Anti-churn + Revolut-like fees | Macro/econ questions resolve too slowly to justify scan-chase |
| Claim honesty (xang1234 / portfolio AI) | A crowd median ≠ validated edge; do not invent buy confidence from it |

Metaculus **Market Pulse**-style finance questions can sometimes beat analyst revenue consensus on selected names — that is interesting research, not a paper-desk alpha claim we will print. Relative-return / rates questions often hug efficient-market baselines. Treat any tournament notebook as a hypothesis, never as a verified Sharpe.

## What would transfer (if friends ask later)

Weak, **display-only** ideas — not shipped this tick:

1. **Calibration honesty** — Brier / baseline-score language for AI confidence strips (speak “uncalibrated” instead of inventing strong edge). We already refuse fake confidence elsewhere; a Metaculus-shaped meter is optional polish.
2. **Macro context widget** — optional Ops/OpenBB read of a few curated econ questions (auth token in `.env`, fail-open, never a buy veto). Deferred: needs human signoff + rate limits (~1k req/h) + no secret in compose.
3. **Research notebook habit** — humans may browse Metaculus offline; the Docker stack stays scan + `exit_policy` + paper fees.

## Decision (closes #6)

- **Do not** add Metaculus API client, compose service, or desk forecast charts.
- **Do not** use community probabilities as entry filters, size multipliers, or TP/SL.
- Keep this FAQ so the question is answered once; revisit only if friends explicitly want a fail-open macro glance **and** promote A/B is honest.

See [IMPROVEMENT.md](../IMPROVEMENT.md) for the closed checkbox.
