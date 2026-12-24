# LAYA still advises after a validate timeout — 2026-12-24

Live paper desk is **amvara3**. House `.env` already opts in: Ollama
`validate` / `gemma4:latest` and LAYA `LAYA_ADVISORY=1` / `laya:en`
through the amvara8 docker0 tunnels.

Healthcheck at `2026-12-24T00:09Z`: `ollama http://172.17.0.1:11434`,
`laya http://172.17.0.1:11435 (advisory on · not a gate)`, `HEALTH OK`.
Last LAYA row then: `2026-12-23T23:55:31Z` · `SXR8.DE` · `pass`.

Six validate misses in the prior 6h printed
`unavailable · unreachable · timeout (backend down — fail-open)` and
kept the scanner name, then skipped LAYA. Sibling names in those same
passes already recorded pass/reject, so the timeout was not a down
advisory path.

Unavailable, full-mode, and exception keeps now stamp LAYA. The console
speaks `timeout — fail-open` on that miss. Advisory stays fail-open and
is **not** a buy gate.

amvara2 SSH `:60022` is still publickey-denied and `:7779` is closed.
Do not invent an amvara2 opt-in from amvara3. GitHub #7 stays open.
