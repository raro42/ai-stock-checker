# House LAYA + Ollama live check (2026-12-23)

GitHub [#7](https://github.com/raro42/ai-stock-checker/issues/7) follow-up
(14:20Z): use LAYA and Ollama wherever the checker is running. Do not invent.
Fix the setup on amvara2 or amvara3.

## What is running

The live paper desk is **amvara3** (`stock.zeitfenster.de` → `157.90.66.148`).
This improve host is that machine. `intelligent-trader` and `openbb-backend`
are the only stock-checker containers here.

## What is true on amvara3

- `ai-stock-checker-ollama-amvara8.service` and
  `ai-stock-checker-laya-amvara8.service` are active on docker0
  (`172.17.0.1:11434` / `:11435`). Loopback `:11434`/`:11435` stay closed on
  purpose.
- Containers have `OLLAMA_HOST=http://host.docker.internal:11434`,
  `AI_MODE=validate`, `AI_MODEL=gemma4:latest`,
  `LAYA_BASE_URL=http://host.docker.internal:11435`, `LAYA_MODEL=laya:en`,
  `LAYA_ADVISORY=1`.
- From `intelligent-trader`, Ollama `/api/tags` lists `gemma4:latest` and
  LAYA `/` returns `Ollaya is running`.
- Validate is calling `gemma4:latest`. Recent LAYA rows are contentful
  (`fail_open` false). Last recorded row at check time:
  `2026-12-23T14:22:10Z` · `VWCE.DE` · `reject`.
- `./scripts/healthcheck.sh` reports `ollama http://172.17.0.1:11434` and
  `laya http://172.17.0.1:11435/ (advisory on · not a gate)`.
- Overview / Ops speak `validate · gemma4:latest` and
  `LAYA · advisory on · laya:en`.

Ops `trader_config.json` still wins over env for book knobs. Live file has
`ai_multi_role` off (saved 2026-11-29). That is a separate Ops toggle, not a
missing Ollama tunnel. This check did not flip it.

Advisory stays fail-open and is **not** a buy gate.

## amvara2 from this host

- SSH `:60022` is open and still publickey-denied for the keys on amvara3.
- Paper port `:7779` is closed. Other checker-like ports probed this tick
  (`3000`/`5000`/`8000`/`8080`/`8501`/`9090`) are closed.
- `:80` redirects to `:443`, which serves the Amvara Consulting site.
  `/desk` is that site's SPA fallback, not the paper desk.

No remote install. Do not invent an amvara2 opt-in from amvara3.

## Issue

Leave [#7](https://github.com/raro42/ai-stock-checker/issues/7) open until a
desk that is actually running on amvara2 can be logged into, or the human
confirms amvara3 is the only running checker.

## CLI path (same day, later tick)

The live trader/desk already reached the tunnels. CLI `--analyze` still
constructed `OllamaAnalyzer()` against `localhost:11434`, which the house
tunnel leaves closed, and `stock-checker` host-network could not resolve
`host.docker.internal`. Analyzer and LAYA now honor the env URLs; unresolved
`host.docker.internal` rewrites to docker0. Compose injects host-gateway
on `stock-checker` and `monitor`.

## Host sprint / clean-code (same day, later tick)

Healthcheck already reached docker0 `172.17.0.1:11434`. Host
`./scripts/run_ollama_autoresearch_sprint.sh` still defaulted
`OLLAMA_HOST` to closed `127.0.0.1:11434`, and that preset skipped the
once-script resolve. Clean-code did the same. Sprint, once, clean-code,
and the worker now resolve docker0. House `.env`
`host.docker.internal` rewrites on the host probe list. amvara2 SSH
`:60022` is still publickey-denied, so #7 stays open.

## Analyzer / LAYA client fallback (same day, later tick)

Healthcheck already reached docker0. A closed `OLLAMA_HOST` or
`LAYA_BASE_URL` of `127.0.0.1` still made validate / CLI Ollama and the
LAYA HTTP client call that dead loopback. Those clients now use the first
reachable bind. A remote JEV URL stays on that host. Live house `.env`
still names `host.docker.internal`. amvara2 SSH `:60022` is still
publickey-denied, so #7 stays open.

## Watchdog / keep-alive LAYA probe (same day, later tick)

Healthcheck already reached docker0 `:11435`. Overnight watchdog never
probed LAYA, and keep-alive never started a stopped tunnel unit. Both
now resolve the same first-reachable bind as the advisory client. A
down advisory still WARNs and fail-opens. amvara2 SSH `:60022` is still
publickey-denied, so #7 stays open.
