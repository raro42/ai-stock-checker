# LAYA via amvara8 ollaya tunnel (2026-12-21)

GitHub [#7](https://github.com/raro42/ai-stock-checker/issues/7).

## Why LAYA was off

The live paper desk runs on **amvara3** (`stock.zeitfenster.de`). **amvara2**
is a separate house host; the 2026-12-22 follow-up is
[laya_amvara2_tunnel_2026-12-22.md](laya_amvara2_tunnel_2026-12-22.md).

LAYA stayed off because:

- compose / `.env` did not set `LAYA_BASE_URL`
- `LAYA_ADVISORY` defaults off
- this image does not vendor torch / ONNX weights

That is the documented default ([docs/LAYA.md](../LAYA.md), GitHub #3). Ops
spoke `off · no LAYA/JEV URL`.

## What amvara8 already runs

**amvara8** already serves open-source ollaya on `127.0.0.1:11435` with
`POST /v1/systemone` — the same path the paper client uses.

Use general models only:

- `laya:en` — English decision model (house default)
- `laya:latest` — routes en / multilingual by script
- `laya:multilingual`

Do **not** point the desk at `laya:harm-intent-multilingual` or the catalog
`serve_decide.py` ports. Those checkpoints belong to other amvara8 projects.

ollaya requires a `model` field. The client default `systemone` is for
TypeSafe JEV; against ollaya set `LAYA_MODEL=laya:en`.

Public amvara8 `:11435` is loopback-only. Tunnel it; do not open the port.

## Ollama

Yes. amvara3 already uses amvara8 Ollama through
`ai-stock-checker-ollama-amvara8.service` (docker0 `:11434`). See
[ollama_amvara8_tunnel_2026-11-18.md](ollama_amvara8_tunnel_2026-11-18.md).

## Fix

```bash
sudo ./scripts/install_laya_tunnel_amvara8.sh
```

That binds docker0 (e.g. `172.17.0.1:11435`) → amvara8 `127.0.0.1:11435`.
Containers use `host.docker.internal`. Do not bind `0.0.0.0` on amvara3.

House `.env` (never commit):

```bash
LAYA_BASE_URL=http://host.docker.internal:11435
LAYA_MODEL=laya:en
LAYA_ADVISORY=1
LAYA_TIMEOUT_SECONDS=20
```

Then recreate `intelligent-trader` and `openbb-backend`. Advisory records
beside validate. `reject` does **not** block paper buys.

## Checks

```bash
curl -sS -m 5 http://172.17.0.1:11435/
docker compose exec intelligent-trader \
  sh -c 'curl -sS -m 5 "$LAYA_BASE_URL/"'
systemctl status ai-stock-checker-laya-amvara8.service
```

## Safety

Fail-open if the tunnel is down. Keep LAYA off the public NIC.
