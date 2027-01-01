# LAYA / JEV System-1 (optional advisory)

Typed **System-1** decisions beside Ollama multi-role validate — inspired by
[QuantDinger’s JEV pre-trade filter](https://github.com/OpenByteInc/QuantDinger)
and open-source [Laya](https://github.com/NandhaKishorM/laya) / [jev-trader](https://github.com/jarrodwatts/jev-trader).

## Why was LAYA off on the house desk? (GitHub #7)

The live paper desk is **amvara3** (`stock.zeitfenster.de`). **amvara2**
(`amvara2.amvara.de`) is a separate house host. LAYA was off on the live desk
because `.env` had no `LAYA_BASE_URL` and `LAYA_ADVISORY` defaults off — same
as GitHub #3.

**Yes, we can use remote LAYA on amvara8.** That host already runs ollaya on
`127.0.0.1:11435` with `POST /v1/systemone`. Tunnel it like Ollama
(`sudo ./scripts/install_laya_tunnel_amvara8.sh`), then set house `.env`
(never commit): `LAYA_BASE_URL=http://host.docker.internal:11435`,
`LAYA_MODEL=laya:en`, `LAYA_ADVISORY=1`. Use general `laya:en` / `laya:latest`
only — not harm-intent or catalog fine-tunes. Advisory stays fail-open and is
**not** a buy gate. See
[docs/history/laya_amvara8_tunnel_2026-12-21.md](history/laya_amvara8_tunnel_2026-12-21.md).

**Yes, amvara2 can use the same tunnel.** Any Linux Docker desk that can SSH
to amvara8 runs the same installer. Do not open amvara8 `:11435` on the public
NIC. amvara3 cannot flip LAYA on amvara2 from here: amvara2 SSH is `:60022`,
and this host has no login. Run the installer on amvara2 after that host has a
root `Host amvara8` that can curl `127.0.0.1:11435`. See
[docs/history/laya_amvara2_tunnel_2026-12-22.md](history/laya_amvara2_tunnel_2026-12-22.md).

**Yes, we already use Ollama from amvara8** via the existing docker0 `:11434`
tunnel ([MODELS.md](../MODELS.md)).

**Live check 2026-12-23.** The paper desk that is running is **amvara3**
(`stock.zeitfenster.de`). House `.env` already opts in. Containers reach
Ollama at `host.docker.internal:11434` (`gemma4:latest`, `AI_MODE=validate`)
and LAYA at `host.docker.internal:11435` (`LAYA_ADVISORY=1`, `laya:en`).
Healthcheck reports both tunnels OK. Advisory stays fail-open and is
**not** a buy gate. From this host, amvara2 `:7779` is closed; `:80`/`:443`
serve the Amvara Consulting site, not the paper desk. SSH `:60022` is still
publickey-denied, so this host cannot install the tunnel on amvara2. Do not
invent a remote opt-in. See
[docs/history/laya_house_live_2026-12-23.md](history/laya_house_live_2026-12-23.md).

CLI `--analyze` and the monitor now honor `OLLAMA_HOST` / `LAYA_BASE_URL`.
They used to call `localhost:11434`, which the house tunnel leaves closed.
Host-network CLI also rewrites unresolved `host.docker.internal` to docker0
`172.17.0.1`. Compose `stock-checker` / `monitor` inject
`host.docker.internal:host-gateway`. Host sprint / clean-code / autoresearch
worker resolve docker0 the same way healthcheck already did; they used to
default to closed loopback `:11434`. Validate / CLI / monitor Ollama and
the LAYA HTTP client now use the first reachable bind, so a leftover
`127.0.0.1` URL cannot fail-open while docker0 is live. A remote JEV URL
stays on that host. Healthcheck, overnight watchdog, and keep-alive now
resolve that same bind via `python3 -m stock_checker.laya_decision`.
Watchdog used to stay quiet while a dead docker0 `:11435` tunnel
fail-opened advisory. Those host probes fill missing `OLLAMA_HOST` /
`LAYA_*` keys from repo `.env` so a custom URL is not skipped for
loopback/docker0 defaults. Healthcheck tails recent trader logs with
`docker logs --since` so a hung `docker logs --tail` cannot hide those
Ollama/LAYA OK lines. A validate timeout still keeps the scanner name and
now still asks LAYA. Live amvara3 used to skip advisory on that fail-open
keep even though docker0 `:11435` was up and sibling names in the same pass
already recorded pass/reject. The console also speaks `timeout — fail-open`
instead of `backend down` when the miss is a last-name timeout. Names kept
past the Ollama top-N (`AI_VALIDATE_TOP_N`) and quote-fetch misses still
ask LAYA from the scan sleeve. Live amvara3 published `VWCE.DE` as rank 6
and skipped advisory on that remaining keep. Advisory stays fail-open and
is not a buy gate.

**Ledger lesson (GitHub #9).** Advisory state now includes a compact
paper-ledger lesson: win/loss closes, crypto vs stock close P&L, tagged
stop damage, cash share, and the worst close. The lesson also says a
listed-fund YTD print is not the paper-start window, and that the live
10% remaining-cash sizer leaves most of a full book idle. Deployed near
40% is that leftover, not a target allocation. Stay with this cash
([GitHub #10](https://github.com/raro42/ai-stock-checker/issues/10)). A
24h-hold idle-cash replay stays off the live buy path. That is prompt
context from measured fills, not a model-weight fine-tune and not a buy
gate. Harm-intent / catalog fine-tunes stay unused.

## Are we using LAYA now? (GitHub #3)

**Code yes · compose default no.** The client, Ops/Overview glance, and fail-open path shipped
([GitHub #2](https://github.com/raro42/ai-stock-checker/issues/2)). Friends self-host
without a URL stay off. House amvara3 opts in through the amvara8 ollaya tunnel
(GitHub #7). Ops glance reads `off · no LAYA/JEV URL` when no URL is set.
OpenBB `/health`, `/portfolio_markdown`, and `/opportunities_markdown` speak
the same desk LAYA glance so Workspace cannot hide house advisory-on behind
Debate-only AI. `/portfolio_table` and `/trades_table` prepend that glance
when advisory is on; off stays quiet on the tables.

LAYA is **never** a buy gate today — `reject` does not block paper entries. Rules, soft gates,
and `exit_policy` stay authoritative. When advisory is on, the desk glance also speaks
`TP/SL live` so last reject/hold cannot look like a book freeze.

### How to profit from the advisory (opt-in)

1. Run a Laya/Jev-compatible `POST /v1/systemone` endpoint **outside** this Docker image
   (no torch/ONNX weights vendored here).
2. In `.env`: set `LAYA_BASE_URL` (or `JEV_BASE_URL`) + `LAYA_ADVISORY=1` (see **Enable** below).
3. Restart `intelligent-trader` (+ `openbb-backend` if you want Ops to see env immediately).
4. Prefer `AI_MODE=validate` so the advisory records on the validate path; watch Ops/Overview
   LAYA glance (`pass`/`hold`/`reject`, edge/fee, clash vs debate/scan).
5. Treat the print as **second opinion**, not alpha. Do **not** flip LAYA into a live entry
   veto until promote A/B is honest and a calm paper sample exists
   ([IMPROVEMENT.md](../IMPROVEMENT.md) deferral).

## What shipped (GitHub #2)

| Piece | Status |
| --- | --- |
| Question schema `pass` / `hold` / `reject` + edge score + fee-churn noul | Yes — `stock_checker/laya_decision.py` |
| HTTP `POST {BASE}/v1/systemone` client | Yes — fail-open on timeout/parse/missing URL |
| Validate-path **advisory** record (`data/laya_decisions.json`) | Yes when `LAYA_ADVISORY=1` |
| Ops + Overview glance | Yes — pass/hold/reject counts + last row + scan-cadence age |
| Last-row vs scan-clock clash | Yes — `clash · scan fresh` when bands disagree (same band silent) |
| Last-row vs last-debate clash | Yes — append `debate fresh` when validate memory band disagrees |
| Clash vs staler clock tone | Yes — fresh last-row vs stale/aging scan paints `stale`/`aging`, not calm advisory |
| Last-row vs last-debate name/verb | Yes — same ticker + same polarity (`pass`↔`BUY`) or same literal verb speaks `agree`; same ticker + hold/fail-open vs directional speaks `mixed · vs BUY`; cross-ticker mixed / same-side speak `mixed · vs NVDA BUY` / `align · vs NVDA BUY`; bare `vs` keeps bull↔bear |
| Bull↔bear verb oppose tone | Yes — `reject` vs `BUY` / `pass` vs `SELL` paints `aging` (hold silent; not calm advisory) |
| Last-row edge + fee-churn | Yes — `edge none/thin/ok/strong` + `fee quiet/ok/hot` when typed scores present; thin/none or fee hot paints `aging` (pass alone ≠ strong edge) |
| Edge/fee vs debate conf | Yes — same ticker: edge/conf and fee/conf clash or align on extremes (`hot·hi` / `quiet·lo` clash; mid silent; clash paints `aging`) |
| Edge vs fee (same row) | Yes — `edge/fee clash · strong · hot` / `align · strong · quiet` (fee polarity inverted; mid fee silent; clash paints `aging`) |
| Decision vs edge | Yes — `pass/edge clash · thin` / `reject/edge clash · strong` (and debate `BUY`/`SELL`); extremes only; mid `ok` silent; clash paints `aging` |
| Decision vs conf | Yes — `pass/conf clash · lo` / `BUY/conf align · hi` (conviction model; mid `med` silent; clash paints `aging`) |
| Sample lead (ring tilt) | Yes — decided ≥2 with a strict lead speaks `lead pass · N%` / debate `lead BUY · N%` after counts; 1 decided speaks `n=1`; ≥2 with no lead speaks `tied` (last-row ≠ sample tilt); runner present also speaks `ahead wide\|thin · +K` then `vs hold · N · P%` / `vs HOLD · N · P%` when #2 is clear (ownership % ≠ margin ≠ who is #2; absolute count ≠ runner share; sole-bucket / tied runners omit vs) |
| Desk parity (Screener/Book/Ideas/Breadth/scan-log/Charts) | Yes — display only. Charts `/desk/charts` first paint speaks the same glance so Overview cannot print advisory-on beside a silent Charts load |
| Live **buy gate** / exits blocked by LAYA | **No** — deferred until paper evidence |

Rules, soft gates, and `exit_policy` stay authoritative. Provider outage must never trap a position (QuantDinger fail-open pattern).

## Enable

In `.env` (never commit secrets):

```bash
# Local Laya serve or TypeSafe Jev-compatible endpoint
LAYA_BASE_URL=http://host.docker.internal:8080
# or: JEV_BASE_URL=https://api.typesafe.ai
# LAYA_API_KEY=...   # or JEV_API_KEY
LAYA_ADVISORY=1
# LAYA_TIMEOUT_SECONDS=8
# LAYA_MODEL=systemone
```

House amvara3 or amvara2 → amvara8 ollaya (after the SSH tunnel on that host):

```bash
LAYA_BASE_URL=http://host.docker.internal:11435
LAYA_MODEL=laya:en
LAYA_ADVISORY=1
LAYA_TIMEOUT_SECONDS=20
```

Default is **off** (no URL → glance says `off · no LAYA/JEV URL`). Setting a URL without `LAYA_ADVISORY=1` shows `URL set · advisory off`.
ollaya needs `LAYA_MODEL=laya:en` (or `laya:latest`); the JEV default `systemone` is not an ollaya tag.

This stack does **not** vendor torch/ONNX Laya weights into Docker. Run Laya/Jev elsewhere and point the URL at it.

## Not yet

- Using `reject` to filter paper buys (would be a new entry gate — wait for promote A/B honesty + calm evidence)
- Fine-tuned paper-desk checkpoint

See [IMPROVEMENT.md](../IMPROVEMENT.md) for the deferral checkbox.
