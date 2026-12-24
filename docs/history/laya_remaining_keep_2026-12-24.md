# LAYA still advises remaining scanner-only keeps — 2026-12-24

Live paper desk is **amvara3**. House `.env` already opts in: Ollama
`validate` / `gemma4:latest` and LAYA `LAYA_ADVISORY=1` / `laya:en`
through the amvara8 docker0 tunnels.

Healthcheck at `2026-12-24T01:13Z`: `ollama http://172.17.0.1:11434`,
`laya http://172.17.0.1:11435 (advisory on · not a gate)`, `HEALTH OK`.
Last LAYA row then: `2026-12-24T01:07:29Z` · `SXR8.DE` · `pass`.

The `2026-12-24T01:05:33Z` scan published six recs. Top five got LAYA
(`ETH-USD`, `SHOP`, `DB1.DE` after a validate timeout, `SHL.DE`,
`SXR8.DE`). Rank 6 `VWCE.DE` printed
`Keeping 1 remaining opportunities without AI validation` and never
asked LAYA. Today’s advisory ring had no `VWCE.DE` row.

Remaining names skip Ollama on purpose (`AI_VALIDATE_TOP_N=5`). LAYA
is independent of that top-N. Quote-fetch misses that keep the scanner
name now ask LAYA from the scan sleeve too. Advisory stays fail-open
and is **not** a buy gate.

amvara2 SSH `:60022` is still publickey-denied and `:7779` is closed.
Do not invent an amvara2 opt-in from amvara3. GitHub #7 stays open.
