# Overnight loops restart — 2026-11-29

## What the log line means

```text
=== 2026-09-27T03:23Z outside night window — sleeping 63419s ===
```

- **Healthy by design:** Ollama autoresearch only runs **23:00–05:00 Europe/Berlin**.
- Daytime the loop stays alive and sleeps (~17h) until the window opens.
- That single line is not a crash.

## What was not healthy

- All loop logs froze on **2026-09-27** (~2 months).
- No `run_*_loop` processes were running.
- Stock-checker overnight LaunchAgent was missing / not loaded (only mac-stats harness remained).
- So the process never woke for later nights — keep-alive died.

The experiment metrics in that snippet (val_score ~4.3, walk-forward mixed, `beats_buy_hold_spy_walkforward: false`, `reverted`) are a normal **keep/revert** reject — not the reason the loop stopped.

## Mistake + correction

I briefly restarted loops + Docker **on this MacBook (`tunix`)**. Wrong host.

Live stack moved off the Mac (see [amvara3_move_2026-10-03.md](amvara3_move_2026-10-03.md) · desk `stock.zeitfenster.de`).

**Corrected 2026-11-29:** stopped Mac loops, `docker compose down`, removed
`com.raro42.ai-stock-checker.overnight-loops` LaunchAgent. Do not run overnight
keepalive on the laptop.

Overnight improve / Ollama autoresearch belong on the **server**, not `tunix`.
