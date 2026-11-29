# Ops unlock — 2026-11-29

Goal: maximize paper P&L after ~2 months with almost no new buys.

## Problem

- Last buy: 2026-09-22 (BTC). Last fill: 2026-10-30 (BTC SL). Book 100% cash.
- Live stack: `ai_multi_role` + `regime_gate` + `breadth_gate` froze entries.
- Trader was healthy; gates refused buys (BTC risk-off SMA50; AI HOLD LOW / multi-role veto).

## Change (Ops `trader_config.json`, audit `71e638c5-…`)

| Knob | Before | After |
|------|--------|--------|
| `ai_multi_role` | on | **off** |
| `regime_gate` | on | **off** |
| `breadth_gate` | on | **off** |
| `rs_gate` | on | on (kept) |
| `ai_mode` | validate | validate (kept) |
| fees / min hold / max slots | Revolut Std · 24h · 5 | unchanged |

## Why these three

1. Multi-role turned almost every idea into HOLD (0 BUY in debate memory).
2. Regime blocked all new entries while SPY/BTC sat below SMAs for weeks.
3. Breadth with only BTC+ETH often reads 0% advance and blocks the weekend book.

Kept RS (name vs bench), AI validate (still drops SELL / HOLD LOW), fees, and min hold.

## Result (same day)

- Trader hot-reloaded. AI (single-role text) said **BUY MEDIUM** on BTC-USD.
- **Fill:** 2026-11-29 11:27:41 UTC · BUY BTC-USD · ~10% of cash.
- Book: 1 position · cash ≈ €91.4k (was €101.5k flat).
- Stocks still paused until Monday (weekend rule).

Not a performance claim — config change + first fill only.
