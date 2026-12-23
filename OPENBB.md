# OpenBB Pro workspace

Verified working via Chrome MCP (2026-07-25 CEST).

**Earnings dashboard:** [Earnings Update](https://pro.openbb.co/app/37a492ef-62d8-49ec-b08d-f01d663ad45a)

## Local paper desk (browser)

No OpenBB account needed — open the built-in multi-screen UI:

**http://127.0.0.1:7779/desk**

Screens (inspired by xang1234/stock-screener’s Daily / Scan / Breadth / Ops flow, kept tiny & vanilla):

| Path | Screen |
|------|--------|
| `/desk` | Overview — equity + top holdings + scan pulse (full ranked recs + crypto leaders + stock breakouts + full listed-fund sleeve); coverage speaks live scan size, rotating stock-cycle progress, `this pass N` when the latest batch is not the whole cycle, `N/M priced` when the pass asked more names than it priced, and fund / crypto sleeve counts. The marks line names scan prices and whether live quotes were not consulted, unavailable, or off |
| `/desk/charts` | D3 charts — equity, allocation, since-buy paths, relative prices (holdings plus the full scan breakout, crypto, and listed-fund sleeves); coverage speaks the same live scan / cycle / this-pass / fund·crypto sleeve line as Overview. ATR vol coverage uses the same published-sleeve census as Overview, including a recommendation with no `risk_note` as soft n/a. Book risk / Conc / Next buy / Hold lock, the equity `now` tip, the Unrealized `now` tip, and relative-price lasts use the latest scan sleeve prices (fill cost only when that scan has no print; a missing scan print keeps the daily-close last), matching the allocation pie rather than avg buy or a later daily close. Unrealized `now` and the allocation pie center speak Overview hero cents, not the holdings whole-euro chip |
| `/desk/screener` | Recommendations, crypto leaders, the full stock-breakout sleeve, listed funds; coverage speaks live scan size beside the ever-scanned cache, rotating stock-cycle progress, `this pass N` when the latest batch is not the whole cycle, `N/M priced` when the pass asked more names than it priced, and fund / crypto sleeve counts |
| `/desk/breadth` | Session (America/New_York weekend, same as the scanner), exposure, allocation; Scan log lists the listed-fund sleeve and stamps the day's coverage into the report body (`this pass N` / `N/M priced` / fund·crypto sleeve backfill when an older txt omitted the stamp, or when a live stamp named this-pass size without the priced skip or sleeve counts; unstamped older logs speak `live-scan stamp missing` / `cycle stamp missing` rather than inventing today's cycle); report headings speak `PAPER SCAN` plus the weekend / US / Xetra open-or-closed session from that day's clock (older `PRE-MARKET` titles and bare `Xetra cash` lines rewrite on display); cycle progress stays beside last full-cycle wrap and this-pass batch size; stock A/D speaks `N/M priced` when the pass asked more names than it priced; glance density uses the last 14 UTC days on Overview, Breadth, and Charts; a scan-log day glance uses the 14 days ending on that UTC day (the daily file may keep older rows); scan-log Session, scan freshness, and Hours follow that day's scan clock, not today's live weekend pause, latest scan, or cash hours; scan-log Universe speaks `universe stamp missing` on an older UTC day rather than today's Yahoo cache age; scan-log ATR speaks that day's vol coverage rather than today's live `with vol` / `soft n/a` counts; scan-log day loss speaks that UTC day's sells rather than today's live `€0.00 · clear`; scan-log rebuy speaks names still inside the lock at that day's scan rather than today's live `clear`; scan-log post-SL speaks the last stop as of that day's scan rather than today's live last-SL age; scan-log last closed round speaks the newest FIFO exit as of that day's scan rather than today's live last exit; scan-log Hold lock speaks lots still inside min-hold at that day's scan rather than today's live rotate/trim OK; scan-log Stuck capital speaks past-min-hold underwater from that day's fills and archive sleeve prices rather than today's live trapped names; scan-log Crypto speaks that day's open crypto slot rather than today's live ETH fill or next-buy euros; scan-log Conc / Posture / Next buy speak that day's open book, cash-plus-marks equity, and last-fill cash rather than today's live ETH concentration, open slots, or sizer euros; older scan-log Posture drops the `live` prefix so an as-of `at_cap 5/5` is not read as today's live book; scan-log Book risk speaks that day's slots/posture and last-fill cash rather than today's live open cash strip; scan-log Marks speak that day's open-book coverage from archive sleeve prices rather than today's live `3/3`; scan-log Ledger speaks fills at or before that day's scan clock rather than today's thin/bad strip; scan-log fee allowance speaks that month's remaining free legs as of that day's scan rather than today's live quota or a later calendar month; scan-log fee burn speaks commissions and closed P&L through that day's scan clock rather than today's cumulative `total_fees_paid`; scan-log Pre-trade speaks that day's sells, fees, and post-SL clock rather than today's live `PASS · ok`; scan-log Funds speaks that day's same-theme ETF/ETC doubles rather than today's live SPY/SXR8 strip; scan-log Window A / calm speak that day's fills, sells, and span rather than today's live sample; scan-log Soft-allow speaks that day's fail-open ring as of that scan rather than today's live `cool · expired` strip; scan-log LAYA and Debates speak that day's retained advisory rings rather than today's live `3m ago · fresh` strip, or `laya stamp missing` / `debate stamp missing` when the ring has rolled; scan-log Improve speaks that day's last hourly tick rather than today's live `just now · fresh` strip, or `improve stamp missing` when the log has rolled; scan-log Policy honesty recomputes from those day strips, so a Friday `all cash` Hours warn is not buried as quiet beside today's live chip; Policy honesty names Improve from the tick age band, so a `2m ago · fresh · start only` strip is not listed as `improve aging`. Policy honesty also names LAYA and debate from last-row age, so a `1m ago · fresh` advisory strip is not listed as `LAYA stale` when a cash-clock clash paints the glance tone stale; scan-log debate, LAYA, improve-tick, and soft-allow scan clash follow that day's scan clock, so a Friday `stale · 2d ago` header is not paired with a silent clash against today's fresh scan; the Debate strip keeps `clash · scan stale` when a crowded ring would clip it; cash print ages on that strip follow live now, so a Friday close is not still `fresh` two days later; history gaps count skipped scan days, so a stored Saturday or Sunday pulse is not a missing weekday; glance, Stock batch A/D, Recent days, the scan-log day glance, and Charts speak listed-fund A/D (`funds 3/4 of 7`) beside stock A/D when fund rows have a readable change, else fund / crypto sleeve counts; Recent days, the scan-log day glance, and Charts backfill batch, sleeve, and fund A/D bits from the day's archive when older history omitted them; glance speaks `flat N` when up+down do not fill the priced count; near-high is a share of the priced batch, not 100% of the breakout sleeve |
| `/desk/book` | Full holdings + fills; coverage speaks the same live scan / cycle / this-pass / fund·crypto sleeve line as Overview |
| `/desk/ideas` | Scanner picks + crypto-leaders sleeve + stock-breakout sleeve + listed-fund sleeve + GitHub quiet tips (cached commit subject when a skip blanked `tip_message`) + the full watched-repo list; coverage speaks the same live scan / cycle / this-pass / fund·crypto sleeve line as Overview |
| `/desk/ops` | Knobs + watchdog / runtime; last full-cycle wrap stays distinct from current cycle progress, this-pass batch size, and fund / crypto sleeve counts |

Includes favicon, skip-link, landmarks, `aria-current` nav, meta description, and CSP (`img-src 'self'`; `connect-src 'self'` for chart JSON). Countdown via local `desk.js`. Charts use **vendored D3 v7** (`static/d3.min.js`, no CDN). JSON: `/desk/api`, charts: `/desk/api/charts`.

**Visual identity:** [DESIGN.md](DESIGN.md) — forest/brass editorial desk; agents use `.cursor/skills/paper-desk-design/`.


## Paper desk backend (our data → OpenBB)

We ship a FastAPI custom backend that exposes paper portfolio widgets:

```bash
docker compose up -d --build openbb-backend
curl -s http://127.0.0.1:7779/health
open http://127.0.0.1:7779/desk
curl -s http://127.0.0.1:7779/widgets.json | head
```

`/health` stays `ok: true` for liveness. `./scripts/healthcheck.sh`, overnight `./scripts/watchdog.sh`, `./scripts/openbb_connection_check.sh`, `./scripts/smoke_desk_http.sh`, `./scripts/morning_briefing.sh`, and 15m `./scripts/ensure_overnight_loops.sh` parse that JSON (via `stock_checker.openbb_health_honesty`) so calm `OK openbb HTTP` / Connections preflight / desk smoke / morning review / keep-alive compose-up cannot hide `ledger_status` missing|damaged (FAIL → watchdog `NEEDS_AGENT`), `trades_status` / `holdings_status` thin (+ skipped share / vs usable + lean / share Δ · lean vs Δ / Δ lead / Δ lead size / named sides), thin-shards mood (+ lean / share Δ · lean vs Δ / Δ lead), thin/n/a realized (+ lean / share Δ · lean vs Δ / Δ lead / Δ lead size), Debate unavailable (+ lean / share Δ · lean vs Δ / Δ lead / Δ lead size), or last-known `llm_unreachable` that `/health` already stamps. A last-name validate timeout after same-pass successes stamps `llm_last_timeout` and speaks `last timeout · N/M ok`, not `unreachable`. It also speaks shared FinRobot last-known LLM class (`ai_mode` / `llm_unreachable` / `ai`) from AI validate memory so Workspace cannot hide a dead Ollama behind a calm ledger — not a live probe; `ai_mode=off` stays quiet; Mode A `?account=` does not fork AI memory. It also speaks shared desk Debate glance (`debate` / `debate_tone` + unavailable ownership cascade meta: share / vs contentful / lean / Δ / lead / size / named sides) so liveness cannot hide dead-LLM unavailable ownership that desk Ideas already named (empty ring quiet; clipped line alone ≠ structured fields). Workspace Debate uses the latest scan clock, same as Overview, so `/health` cannot name `soft stale` while Ideas already name `cash aging`. A missing or bool scan clock does not invent a cash clash. It also speaks shared desk LAYA glance (`laya` / `laya_tone`) so liveness cannot hide house `advisory on` that Overview already named; off still speaks `off · no LAYA/JEV URL`; LAYA uses the same scan clock. `/portfolio_markdown` speaks the same class as `AI:` (health `ai` peer) plus `LAYA:` (health peer) plus `Debate:` (health / opportunities peer; clipped glance also appends lean / Δ / lead / size / named sides via `append_debate_honesty_cascade` — host honesty peer) so the summary widget cannot look like a healthy book while Ops already named `unreachable · connect`, Overview already named LAYA, or Ideas already named unavailable ownership. `/opportunities_markdown` speaks the same shared `AI:` line plus `LAYA:` plus the same cascade-aware `Debate:` (archive stays host-shared — not per-account) so a calm opportunities pin cannot hide a dead Ollama, house LAYA, or unavailable debate mix either. `/portfolio_table` and `/trades_table` prepend the AI glance line when unreachable and the Debate glance when it names `unavailable` (health peers; same cascade append) so calm holdings/fills tables cannot hide a dead Ollama or dead-LLM Ideas ownership either. They also prepend `realized · thin · K unreadable · …` when some sell P&Ls are unreadable (markdown Realized peer — tradermonty short-income unresolved / portfolio AI) so a calm holdings or fills table cannot hide incomplete close evidence. `/portfolio_markdown` `Positions:` and table `skipped holdings ·` sentinels also append skipped vs usable lean / share Δ / Δ lead / size / named sides (`skipped_holdings_vs_usable_cascade_suffix` — `/health` honesty peer; desk Positions strip stays short with lean under the ledger fold) so absolute skipped share alone cannot hide severity/ownership Workspace already stamps on health. `/health` also speaks `realized_status` / `realized` (+ unreadable share cascade incl. Δ lead / Δ lead size / named `unreadable|readable` sides) so `ok: true` cannot hide the same incomplete closes (partial → `thin`; all-unreadable → `n/a`; missing/damaged fills stay on `trades_status`; anonymous louder/quieter ≠ sleeve labels — Debate named-sides peer); host honesty scripts speak the same lead/size cascade so sides alone cannot hide ownership/magnitude. Desk Charts `ai_mode_glance` speaks the same last-known class (shared root memory) so the Charts policy strip cannot stay calm while Ops / health / markdown / tables already warn.

### Connect in OpenBB Workspace

1. Open [Connections](https://pro.openbb.co/app/connections) → **Connect Backend**
2. Name: `AI Stock Checker`
3. URL: `http://127.0.0.1:7779` (backend must be running locally)
4. Optional header: `X-API-KEY` = value of `OPENBB_BACKEND_API_KEY` in `.env` (if set)
5. Preflight on your machine (proves our API is fine):

```bash
./scripts/openbb_connection_check.sh
```

6. If **Test** spins forever after a green preflight: Chrome/Safari is blocking local-network access from `https://pro.openbb.co` — allow local network for the site, then **Add** (not a backend bug). Ops → **OpenBB Connections** repeats this checklist next to the desk.
7. Open Apps → **AI Stock Checker Paper Desk**

Widgets:

| Widget | Endpoint | Mode A `account` |
|--------|----------|------------------|
| Paper Portfolio Summary | `/portfolio_markdown` | optional text param (empty = legacy root). Approx equity and Holdings mark open lots at the latest scan sleeve prices (fill cost only when that scan has no print; cost stays named beside scan MV). A mixed book speaks marked/total. `% vs start` is `n/a` only while every open lot is cost-only. **Ledger** is the last-fill stamp; **Scan** is the mark clock when any lot is scan-marked (missing clock speaks `stamp missing`) |
| Paper Holdings | `/portfolio_table` | optional text param (empty = legacy root). `last` / `market_value` / `unrealized` follow the latest scan sleeve prices; fill cost fills MV only when that scan has no print, and `last` stays empty so avg cannot look like a live print. When LAYA advisory is on, a sentinel row speaks the desk LAYA glance so house `advisory on` cannot hide behind Debate-only AI |
| Recent Paper Trades | `/trades_table` | optional text param (+ `limit`). When LAYA advisory is on, a sentinel row speaks the same desk LAYA glance as holdings |
| Latest Opportunities | `/opportunities_markdown` | none — shared host scan archive. JSON fallback bullets name the scan last beside score so ranked recs cannot hide a print the sleeves already stamped. Text twins stamp EUR lasts (`€47,220.62`); leftover `$` archives rewrite on display |

Discovery (`/widgets.json`) advertises the `account` text field so Workspace can bind a named book (`desk`, `anna`, …) without hand-editing the query. The default app layout (`/apps.json`) stamps `account: ""` on portfolio/trades widgets (empty = legacy root) and leaves opportunities unparametrized. Bare / empty stays the legacy root ledger. Missing or corrupt `portfolio.json` (named **or** legacy root) speaks `missing ledger` / `damaged ledger` on the summary widget (`Book: account <id> · …` / `Book: legacy · …`), as a sentinel row on holdings/trades tables (not a quiet empty `[]`), and as `ledger_status` on `/health` so Workspace cannot mistake an empty shell for a reset book. When the book is ok but `trades.jsonl` is absent or wholly corrupt, `/trades_table` speaks `missing trades` / `damaged trades`, summary `Trades logged` / realized speak the same / `n/a` (not calm `0` / `€0.00`), and `/health` adds `trades_status` — an empty-but-present fills file stays honest zero; a partial `thin` shard keeps usable fills but speaks `N · thin · K bad line(s)` / `trades_status=thin` and prepends a `thin trades · K bad line(s)` warn row on `/trades_table` (desk ledger-thin peer; refuse quiet-clean table). When some sells lack readable P&L but others sum, summary Realized speaks `€N · thin · K unreadable · hot|quiet · P% · vs N readable · [strong|thin] · P% · unreadable vs readable align|clash · Δ wide|thin · ±Npp · lean vs Δ align|clash · Δ lead · unreadable|readable` (desk Overview peer; tradermonty short-income unresolved — partial close evidence ≠ calm full closed book; unreadable% alone ≠ usable remainder; share labels alone ≠ severity agreement; lean alone ≠ unreadable%−readable% spread; signed ±pp alone ≠ which sleeve owns the spread; lead name alone ≠ louder÷quieter magnitude (`Δ lead size · N×` + named `Δ lead size sides · unreadable|readable …` when quieter% > 0); 0pp / mid-Δ clash stay silent on lead/size); all-unreadable stays `n/a`. Ghost open-lot claims (`qty` null; ledger still ok) speak `Positions: N · K skipped · hot|quiet · P% · vs N usable · [strong|thin] · P%` on the summary (absolute K ≠ ownership; skipped% alone ≠ usable remainder), prepend the same ownership bits on `/portfolio_table` (`skipped holdings · K unreadable · …`), and `/health` adds `holdings_status=thin` + `holdings_skipped` / share + `holdings_usable` / usable share + skipped vs usable lean/Δ/Δ lead/size + `thin_shards` mood + ownership (`align · both thin` / `clash · trades|holdings thin · … ok` + `· hot|quiet · N/2` + `· vs N ok · strong|thin · P%` + `thin vs ok align|clash` + `Δ wide|thin · ±Npp` / `lean vs Δ align|clash` + `Δ lead · thin|ok` when lean vs Δ spoke with a non-zero wide|thin Δ); `/portfolio_markdown` also speaks `Ledger shards:` with that same thin-shards bit, and `/portfolio_table` + `/trades_table` prepend it as a warn sentinel (before skipped/thin-trades rows) so sole `thin` on Trades/Positions alone cannot hide dual vs sole — and the opposite table cannot look calm — on Workspace widgets so `ledger_status=ok` cannot hide ghosts, absolute `trades_status` / `holdings_status` alone cannot hide dual vs sole partial shards, absolute align/clash alone cannot hide whether one of two shard slots or both are thin, thin% alone cannot hide usable ok remainder, share labels alone cannot hide severity agreement, lean alone cannot hide thin%−ok% spread, and signed ±pp alone cannot hide which shard sleeve owns the spread (Mode A Δ size moods / desk vs open / Yahoo missing share; quiet numeric zero lots stay silent; bool/gap lots still wipe as damaged ledger). Shared `/opportunities_markdown` lists Screener Total sleeves (rec · crypto · brk · funds), including a JSON-twin fund block when a contentful text report omitted `listed_funds`; an empty Total speaks `nothing current · 0 · quiet|incomplete` (incomplete also speaks missing share `· hot|quiet · N/4` + `vs N present · strong|thin · P%` + `missing vs present align|clash` when both severity bands spoke + `Δ wide|thin · ±Npp` / `lean vs Δ align|clash` when lean already spoke + `Δ lead · missing|present` when lean vs Δ spoke with a non-zero wide|thin Δ + `Δ lead size · N×` / named `Δ lead size sides · missing|present …` when quieter% > 0; not calm `# No recommendations`). Empty usable JSON, unusable/damaged JSON, and absent JSON with a leftover twin all beat a calm `.txt` twin (`quiet|incomplete` / `damaged` / `missing` — not `Total Recommendations: 0`). See [MULTI_ACCOUNT.md](docs/MULTI_ACCOUNT.md).

## Research layer vs execution

| Layer | Tool |
|-------|------|
| Execution / scoring | `intelligent-trader` (Docker) |
| Earnings / filings / Copilot | OpenBB Earnings Update app |
| Bot state in OpenBB | `openbb-backend` widgets |

Typical friend flow:

1. Signal from paper trader
2. If HIGH conviction equity → OpenBB Earnings Update + Copilot
3. Check Paper Desk widgets for fees / concentration
4. Hold or skip

## Product rules wired in code

- **Earnings blackout:** no new stock entries within 2d before / 1d after earnings on the America/New_York date, not UTC (`earnings_guard.py`); empty Yahoo `earnings_dates` window or a nonempty/junk date (epoch) → allow (suspect fail-open); missing calendar date → allow (fail-open)
- **Sentiment soft factor:** `news_sentiment` / `openbb_sentiment` / near-earnings penalty in recommender (±10 cap)
- **Do not** put OpenBB account tokens in compose

## Workspace MCP (agents)

For Cursor / Claude agents to see the live OpenBB UI state:

1. Enable **Workspace MCP Companion** in OpenBB (hamburger menu) and copy the bearer token.
2. Copy [`.cursor/mcp.json.example`](.cursor/mcp.json.example) → your user MCP config (e.g. `~/.cursor/mcp.json`) and paste the token.
3. See [OpenBB MCP quickstart](https://docs.openbb.co/agents/workspace-mcp-quickstart).

Never commit a real token. The example file is the shippable half of Phase D; the token stays user-local.

## Example Copilot prompt

> Summarize the Q2 2025 NVDA guidance table on this dashboard in 3 bullets for a paper trader: revenue outlook, margins, and biggest risk signal.

## Agent note

When the user points at `pro.openbb.co`, prefer Chrome MCP to verify/use the live workspace rather than guessing from docs.
