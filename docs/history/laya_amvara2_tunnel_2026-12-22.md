# LAYA on amvara2 via amvara8 tunnel (2026-12-22)

GitHub [#7](https://github.com/raro42/ai-stock-checker/issues/7) follow-up:
can amvara2 use LAYA on amvara8 through a tunnel?

## Short answer

**Yes.** Same pattern as the live amvara3 desk. Do not open amvara8
`:11435`. Run the existing installer **on amvara2**.

## What is true today

- Live paper desk stays **amvara3**. LAYA advisory is already on there:
  docker0 `:11435` → amvara8 ollaya, `LAYA_MODEL=laya:en`, fail-open, not a
  buy gate.
- **amvara2** (`amvara2.amvara.de`, `46.4.116.7`) is a real host. SSH is
  `:60022`, not `:22`. From amvara3, `:7779` is closed.
- amvara8 ollaya still listens on loopback only (`127.0.0.1:11435`).
- This improve host cannot SSH into amvara2 (publickey denied), so it cannot
  write amvara2 `.env` or install the unit remotely.

## How amvara2 opts in

On **amvara2**, as root, with a working `ssh amvara8` that can
`curl 127.0.0.1:11435` there:

```bash
sudo ./scripts/install_laya_tunnel_amvara8.sh
```

That binds docker0 (often `172.17.0.1:11435`) → amvara8 loopback. Then
house `.env` on amvara2 (never commit):

```bash
LAYA_BASE_URL=http://host.docker.internal:11435
LAYA_MODEL=laya:en
LAYA_ADVISORY=1
LAYA_TIMEOUT_SECONDS=20
```

Ollama uses the same idea: `sudo ./scripts/install_ollama_tunnel_amvara8.sh`.

## 2026-12-23 recheck

The live paper desk is still amvara3, where LAYA and Ollama are already on
([laya_house_live_2026-12-23.md](laya_house_live_2026-12-23.md)). From
amvara3, amvara2 `:7779` is closed and `:443` serves the Amvara Consulting
site, not the paper desk. SSH `:60022` is still publickey-denied. No remote
install.

## Safety

Fail-open if the tunnel is down. Keep LAYA off every public NIC. Do not
point the desk at harm-intent or catalog fine-tunes.
