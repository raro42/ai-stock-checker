# Local Ollama *or* cheap cloud LLMs

AI is **optional**. Rules-only paper trading (`AI_MODE=off`) needs no LLM at all.

Optional **LAYA/JEV** typed System-1 advisory (pass/hold/reject) can sit beside validate — fail-open, not a buy gate. See [docs/LAYA.md](docs/LAYA.md).

## Paths by budget

| Budget | Setup | Notes |
|--------|--------|--------|
| **€0 + no GPU** | `AI_MODE=off` | Scanner + paper desk only — recommended default for friends without Ollama |
| **€0 free tier** | `LLM_BACKEND=openai` + Groq / OpenRouter free key | Fast cloud chat; rate limits apply |
| **Cents / day** | DeepSeek / cheap OpenRouter models | OpenAI-compatible |
| **Local privacy** | Ollama + `gemma4:latest` | House default when you have a machine |

## Cloud (OpenAI-compatible)

Works with **Groq**, **OpenRouter**, **DeepSeek**, Fireworks, Together, etc.

```bash
# .env
AI_MODE=validate
LLM_BACKEND=openai
OPENAI_API_KEY=gsk_...          # or LLM_API_KEY / GROQ_API_KEY
OPENAI_BASE_URL=https://api.groq.com/openai/v1
AI_MODEL=llama-3.1-8b-instant   # pick a free/cheap chat model on that host
```

OpenRouter example:

```bash
LLM_BACKEND=openai
OPENAI_BASE_URL=https://openrouter.ai/api/v1
OPENAI_API_KEY=sk-or-...
AI_MODEL=meta-llama/llama-3.1-8b-instruct:free
```

DeepSeek example:

```bash
LLM_BACKEND=openai
OPENAI_BASE_URL=https://api.deepseek.com
OPENAI_API_KEY=sk-...
AI_MODEL=deepseek-chat
```

Compose picks up `AI_MODE` / `AI_MODEL` from `.env`. Restart:

```bash
docker compose up -d --build intelligent-trader
```

## Local Ollama (house preference)

```bash
LLM_BACKEND=ollama   # or omit
OLLAMA_HOST=http://host.docker.internal:11434
AI_MODEL=gemma4:latest
OLLAMA_AUTOSEARCH_MODEL=gemma4:latest
```

### Remote Ollama on amvara8 (desk on amvara3)

amvara3 has no GPU Ollama. amvara8 does. Public `:11434` is firewalled.
On amvara3, tunnel it over SSH (binds **docker0** `172.17.0.1:11434`, not loopback).
amvara2 uses the same installer if a desk runs there.
Live amvara3 already has that tunnel up (2026-12-23); see
[docs/history/laya_house_live_2026-12-23.md](docs/history/laya_house_live_2026-12-23.md).
Compose keeps `OLLAMA_HOST=http://host.docker.internal:11434`. Host
healthcheck/watchdog/autoresearch/sprint/clean-code resolve via
`python3 -m stock_checker.ollama_endpoint` (loopback → docker0). The
probe fills a missing `OLLAMA_HOST` from repo `.env` so a custom URL is
not skipped. CLI
`--analyze` and monitor honor that same `OLLAMA_HOST` (they used to call
closed `localhost:11434`). Host-network CLI and host `.env` probes rewrite
unresolved `host.docker.internal` to docker0. Validate / CLI / monitor
then call the first reachable bind, so a leftover closed `127.0.0.1`
cannot hide the docker0 tunnel. On fail they speak FinRobot
classes (`unreachable · connect|timeout|…`) — not a bare “not reachable”.

```bash
sudo ./scripts/install_ollama_tunnel_amvara8.sh
# needs root SSH Host "amvara8" that can curl 127.0.0.1:11434 there
curl -sS -m 5 http://172.17.0.1:11434/api/tags | head -c 120
```

See [docs/history/ollama_amvara8_tunnel_2026-11-18.md](docs/history/ollama_amvara8_tunnel_2026-11-18.md).

Optional LAYA advisory uses the same host: amvara8 ollaya on loopback `:11435`,
tunneled to docker0 on amvara3 or amvara2. Healthcheck, watchdog, and
overnight keep-alive resolve that bind via
`python3 -m stock_checker.laya_decision`. See [docs/LAYA.md](docs/LAYA.md).

### Picks (Ollama)

| Job | Default | Notes |
|-----|---------|--------|
| Paper-trader AI (`validate` / `full`) | **`gemma4:latest`** | Instruct / JSON trade gates |
| Autoresearch | **`gemma4:latest`** | Fallback: `qwen2.5-coder:latest` |
| Avoid for trading | coder-only / tiny granite | Wrong skill or too weak |

### Smoke test (strategy code validity)

| Model | Time | Valid? |
|-------|------|--------|
| `qwen2.5-coder:latest` | ~4s | yes |
| `gemma4:latest` | ~9s | yes ← **selected** |
| `qwen3:latest` | ~13s | yes |
| `qwen3.5:9b` | ~18–30s | no (empty response) |

Restart the Ollama autoresearch loop after changing `OLLAMA_AUTOSEARCH_MODEL`.
