# Multi-account paper books — Mode A (GitHub #4)

**Status:** Mode A shipped + missing-ledger honesty + **damaged-ledger honesty** (corrupt/non-object `portfolio.json` ≠ €0 ready) + **damaged vs missing mix** on the race-board share bit (`N damaged` / `N missing · M damaged`, not bare unusable-as-missing) + missing share + vs-ready lean + ownership lead/size (named missing|ready sides) + severity lean + share Δ + Δ lead + Δ lead size with named sides (Overview fold + leaderboard/CLI) + **shared `desk` pin** (`named desk unset` / `named desk damaged` / `desk ready` · desk pages also speak `· open is legacy|<id>` when unset/damaged, or `viewing legacy|<id>` when ready but not on `?account=desk`; open named or legacy missing/damaged adds `· missing` / `· damaged` (legacy reads root `portfolio.json`); when signed desk warns but the open book is usable (**named or legacy**), `· ok` so unset/damaged does not infect the open book; when that open-ledger bit spoke, also `desk vs open clash|align` — align · both warn also names `unset|damaged · missing|damaged` so clash-style sides are not dropped on agree — bare unset ≠ login / broken desk, GitHub #5) verified on local desk (2026-11-15). [Issue #4](https://github.com/raro42/ai-stock-checker/issues/4) **closed**. **No login** — switch books with `?account=`.  
Mode B (one trader / `DATA_DIR` per account) stays optional later. Reject Mode C (round-robin).

Signoff: **Mode A** · starting capital **€100 000** · shared zeitfenster book may use named account **`desk`** · max **8** named accounts per host.

Goal: friends compete with separate paper portfolios and see how books evolve, without mixing cash/trades or burning each other’s fee meters.

## Today

| Piece | Path / behavior |
|-------|-----------------|
| Legacy book (default) | `data/portfolio.json` + `data/trades.jsonl` |
| Named books | `data/accounts/<id>/portfolio.json` + `trades.jsonl` |
| Desk switcher | `?account=<id>` on `/desk` (nav preserves query) |
| Leaderboard | Overview strip + `GET /desk/api/leaderboard` + `scripts/paper_leaderboard.py`. Ready marked books speak Book `live RR thin` / `ok` / `hit` so `/desk/api` cannot print that band beside a silent race row. Missing / damaged / unmarked / cost-only books stay quiet |
| Missing ledger | Named `?account=` without `portfolio.json` speaks `missing ledger` on Overview, switcher, leaderboard, and CLI (not a fake €0 reset / race loser) |
| Damaged ledger | Named book with unreadable / non-object `portfolio.json` speaks `damaged ledger` the same places (xang1234 tolerate-missing + empty-vs-missing; still sorts last / counts as not-ready) |
| Damaged vs missing mix | Race-board share bit speaks `N damaged` when all unusable books are corrupt, or `N missing · M damaged` when both kinds exist — so unusable% alone does not hide empty-shell vs corrupt |
| Shared desk pin | Desk header + CLI + `/desk/api/leaderboard` speak `named desk unset` / `named desk damaged` (warn) or `desk ready` (calm) for signed `accounts/desk/`; desk pages also speak `· open is legacy|<id>` when unset/damaged, or `desk ready · viewing legacy|<id>` when ready but the open book is not `desk`; open named **or legacy** books that are missing/damaged add `· missing` / `· damaged` (warn; legacy reads root `portfolio.json`); when signed desk warns but the open book is usable (named **or** legacy), add `· ok` so the warn pin does not imply the open book is broken; when that open-ledger bit spoke, also `desk vs open clash|align` (align · both warn names desk|open warn kinds) so pin↔open agreement is not hidden — legacy root alone is not the #4 shared named book; unset ≠ login |
| Missing share | When any named shell is missing, Overview + CLI + `/desk/api/leaderboard` also speak ownership `N missing · hot|quiet · P%` of named books (hot ≥50% · quiet ≤25%; legacy excluded) so absolute `N missing` ≠ most of the race |
| Missing vs ready | When missing share already spoke, a lean fold also speaks `vs N ready · strong|thin · P%` (strong ≥75% · thin <50%; primary strip stays absolute+share) so missing% alone does not hide usable race peers; fold may also speak ownership lead/size (named `missing|ready` sides), severity lean, share Δ, `Δ lead · missing|ready`, and `Δ lead size · N×` (+ named `%` sides) when those meters fire |
| Charts API dual-path | `GET /desk/api/charts?account=` uses ledger for equity/allocation/from-buy/unrealized; opportunities + `chart_bars` stay on shared root (SPA already stamped `?account=`) |
| OpenBB widgets dual-path | `/portfolio_table` · `/portfolio_markdown` · `/trades_table` · `/health?account=` use named ledger; markdown speaks `Book: account <id>` + shared FinRobot last-known LLM class as `AI:` (`/health` `ai` peer; not per-account); `/portfolio_table` + `/trades_table` also prepend that shared glance line as a warn sentinel when last-known LLM is unreachable (calm lots/fills ≠ healthy Ollama); `/health` also speaks `ai_mode` / `llm_unreachable` / `ai` from host AI memory plus Debate glance (`debate` / ownership cascade meta; not per-account); Charts `ai_mode_glance` speaks the same shared last-known class (not per-account); `/opportunities_markdown` stays shared archive + speaks the same shared `AI:` last-known class (empty Total → `nothing current · quiet|incomplete` + incomplete missing share / vs present + missing vs present align|clash + share Δ / lean vs Δ + `Δ lead · missing|present` when lean vs Δ spoke with a non-zero wide|thin Δ + `Δ lead size · N×` / named sides when quieter% > 0; unusable JSON → `damaged`; absent JSON + leftover twin → `missing`; empty/damaged/missing beat calm `.txt` twin, not calm `# No recommendations`) |
| OpenBB widgets.json `account` | Workspace discovery advertises optional text `account` on portfolio + trades widgets (empty = legacy); opportunities stays unparametrized (shared archive) — [OPENBB.md](../OPENBB.md) |
| OpenBB apps.json `account` | Default Paper Desk app layout stamps `account: ""` on portfolio + trades (empty = legacy); opportunities stays `{}`; app description names Mode A — so Workspace layout matches widgets.json discovery |
| OpenBB missing/damaged honesty | Absent/corrupt `portfolio.json` on named `?account=` **or** legacy root — `/portfolio_markdown` speaks `missing ledger` / `damaged ledger` (`Book: account <id> · …` / `Book: legacy · …`; not a quiet €n/a book); `/portfolio_table` + `/trades_table` speak the same as a sentinel row (not quiet empty `[]`); `/health` always adds `ledger_status` (`ok`/`missing`/`damaged`) so `portfolio_exists` alone cannot hide a corrupt shell. When the book is ok but `trades.jsonl` is absent/corrupt — `/trades_table` speaks `missing trades` / `damaged trades`; markdown `Trades logged` / realized speak the same / `n/a` (not calm `0` / `€0.00`); partial readable sell P&L speaks `€N · thin · K unreadable · hot|quiet · P%` (desk Overview peer) and `/portfolio_table` + `/trades_table` prepend `realized · thin · K unreadable · …` so calm holdings/fills cannot hide incomplete closes; `/health` adds `trades_status` plus `realized_status` / `realized` (thin share cascade incl. named `unreadable|readable` Δ lead size sides; all-unreadable → `n/a`) so liveness cannot hide incomplete closes either. Partial `thin` shards keep usable fills but speak `N · thin · K bad line(s)` / `trades_status=thin` and prepend `thin trades · K bad line(s)` on `/trades_table` (desk ledger-thin peer; refuse quiet-clean table). Ghost open-lot claims (`qty` null; ledger still ok) speak `Positions: N · K skipped · hot|quiet · P% · vs N usable · [strong|thin] · P%` (absolute K ≠ ownership; skipped% ≠ usable remainder), prepend the same on `/portfolio_table`, and `/health` adds `holdings_status=thin` + skipped/usable share + skipped vs usable lean/Δ/Δ lead/size + `thin_shards` mood + ownership `· hot|quiet · N/2` + `· vs N ok · strong|thin · P%` + `thin vs ok align|clash` + `Δ wide|thin · ±Npp` / `lean vs Δ align|clash` + `Δ lead · thin|ok` when lean vs Δ spoke with a non-zero wide|thin Δ; `/portfolio_markdown` also speaks `Ledger shards:` with that same bit, and `/portfolio_table` + `/trades_table` prepend it as a warn sentinel (before skipped/thin-trades rows) so the opposite table cannot look calm when only one shard is thin (trades thin peer; Mode A Δ size moods / desk vs open / Yahoo missing share / vs present lean; quiet numeric zero lots stay silent; bool/gap lots still wipe as damaged ledger) |
| Scan-log viewing | `/desk/scan-log/{day}?account=` loads named-book glances + nav; Breadth Recent days stamps `?account=` onto day/scan-log links (archive body stays shared root) |
| Root redirect | `/?account=` → `/desk?account=` (bare `/` still → `/desk`) so shared-host bookmarks cannot bounce named books to legacy |
| Shared market state | Scan archives, soft-allow, Yahoo rings, Ops knobs on `DATA_DIR` root |
| Ops ownership | Ops page + `GET /desk/api/config` speak `ops shared` / `ops shared · viewing <id>` (warn when a named book is open) — Save always hits shared `trader_config.json`, not `accounts/<id>/`; Ops JS keeps `?account=` on dry-run/Save so audit `viewing` matches the open surface; Save/dry-run/skipped JSON + toast speak `ops_scope=shared` + ownership bit; last Ops action glance speaks `shared` / `shared · via <id>` from the audit stamp, plus `· now <id\|legacy>` when via≠open or bare `shared` while a named book is open (FinRobot task-ownership adapted; no login) |
| Trader | Still one `intelligent-trader` on the shared host book (Mode A) |

`<id>`: lowercase `[a-z][a-z0-9_-]{0,31}` (e.g. `anna`, `ben`, `desk`).

## Scripts

```bash
# Create / reset a named book (€100k default)
docker run --rm -v "$PWD/data:/app/data" -v "$PWD/docs/history:/app/docs/history" ai-stock-checker python3 scripts/reset_paper_portfolio.py --account anna --capital 100000
docker run --rm -v "$PWD/data:/app/data" -v "$PWD/docs/history:/app/docs/history" ai-stock-checker python3 scripts/reset_paper_portfolio.py --account desk --capital 100000

# Summarize one book (Learn leftover + Book live RR when lots are marked)
docker run --rm -v "$PWD/data:/app/data:ro" ai-stock-checker python3 scripts/summarize_trades.py --account anna

# Offline leaderboard (cost-basis equity · fees shown)
docker run --rm -v "$PWD/data:/app/data:ro" ai-stock-checker python3 scripts/paper_leaderboard.py
```

Desk: [local](http://127.0.0.1:7779/desk) · [shared](https://stock.zeitfenster.de/desk) — label reads `paper · account anna` / `paper · legacy root`. Leaderboard equity is **cost-basis** until that book is open on the desk with marks.

## What stays shared

- Scan / opportunities archive, breadth pulse, Yahoo fail rings, soft-allow log, chart bars
- Compose anti-churn floors, fee preset default, crypto policy, promote-off Window A protocol
- One `intelligent-trader` process on the host ledger friends choose to autopaper (legacy root or a dedicated mount in Mode B)

## Mode B — personality race (shipped 2026-11-29)

Separate ledgers + **one lead scanner**. Challengers follow the shared archive.

| Book | Role | Gates |
|------|------|--------|
| Legacy root (`intelligent-trader`) | **control** — lead scan + live Ops | Shared Ops / unlock |
| `accounts/momentum/` | Challenger — chase | multi-role off · regime off · RS off · breadth off |
| `accounts/defensive/` | Challenger — flat in risk-off | multi-role on · regime on · RS on · breadth on |

```bash
# Seed €100k ledgers + personality trader_config.json
docker run --rm -v "$PWD/data:/app/data" ai-stock-checker python3 scripts/seed_trader_personalities.py --data-dir data

# Lead (already default) + challengers
docker compose up -d --build intelligent-trader openbb-backend
docker compose --profile personalities up -d --build trader-momentum trader-defensive

# Race board
docker run --rm -v "$PWD/data:/app/data:ro" ai-stock-checker python3 scripts/paper_leaderboard.py
# Desk: /desk?account=momentum  ·  /desk?account=defensive
```

Env for challengers: `ASC_ACCOUNT=<id>` · `ASC_SHARED_DATA=/data` · `ASC_FOLLOW_SCAN=1`.
Ledger + personality config live under `data/accounts/<id>/`. Scan archive stays on host `data/archive/` (lead writes; followers load).

## Non-goals (v1)

- Live broker / real money accounts
- Per-account AI models or different fee presets on the shared desk (keeps race fair)
- Auth / passwords (local friends desk; trust the LAN / reverse proxy as today)
- Forced migration of the live zeitfenster root book into `accounts/desk/` — create `desk` with reset when ops wants the named id; legacy root remains the no-query default

## Risks

- Dual traders writing the same archive → pin/heal races. Mitigate: shared archive on host `data/`; account dirs hold **ledger only**.
- Leaderboard equity without marks → cost-basis + `price_coverage: cost` honesty.
- Friends compare gross without fees → leaderboard shows **fees paid**.
