# Changelog

All notable changes to this project are documented here.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning follows [SemVer](https://semver.org/) — see [RELEASES.md](RELEASES.md).

## [Unreleased]

### Added

- Overview and Book speak a Learn strip from the paper ledger: vs-start, leftover after fees, Window A net, and tagged stop damage ([GitHub #8](https://github.com/raro42/ai-stock-checker/issues/8)). `scripts/summarize_trades.py` prints the same notes. Not a new buy gate.
- Learn strip also names cash share and win/loss closes, plus open listed-fund marks when the desk has them. LAYA advisory state includes that compact ledger lesson ([GitHub #9](https://github.com/raro42/ai-stock-checker/issues/9)). Prompt context only — not a model-weight fine-tune and not a buy gate.
- Learn notes name the paper-start window beside listed-fund YTD. Fee-aware buy-hold marks live in `scripts/benchmark_listed_funds.py`. A YTD ETF print is not this book's return, and idle-cash adds stay off the live buy path ([GitHub #9](https://github.com/raro42/ai-stock-checker/issues/9)).
- Learn notes name leftover cash after five 10%-of-remaining-cash fills. Held listed funds together can have 30% room for that cash; one name cannot. A same-price park pays a buy fee and does not reprint past fund gains. Live add-to-held stays off ([GitHub #9](https://github.com/raro42/ai-stock-checker/issues/9)).
- `scripts/benchmark_listed_funds.py` replays a 24h-hold idle-cash park into held listed funds under the 30% cap, with a 15% cash buffer and Revolut-like fees. Daily-close marks are not the scan last. Live add-to-held stays off ([GitHub #9](https://github.com/raro42/ai-stock-checker/issues/9)).
- House amvara3 can tunnel amvara8 ollaya (`scripts/install_laya_tunnel_amvara8.sh`) and opt in to LAYA advisory with `LAYA_MODEL=laya:en`. Compose default stays off. Advisory is fail-open and not a buy gate ([GitHub #7](https://github.com/raro42/ai-stock-checker/issues/7)).
- amvara2 can use the same amvara8 LAYA/Ollama SSH tunnel. Run the installer on that host; do not open `:11435`. Live paper desk stays amvara3 ([GitHub #7](https://github.com/raro42/ai-stock-checker/issues/7)).

### Changed

- Remaining scanner-only keeps and quote-fetch misses still ask LAYA. Live amvara3 published six recs, validated the top five, and skipped advisory on rank-6 `VWCE.DE` (`Keeping 1 remaining opportunities without AI validation`) even though sibling names in the same pass already recorded pass. LAYA now uses the scan sleeve when the quote fetch never built `stock_data`. Advisory stays fail-open and is not a buy gate ([GitHub #7](https://github.com/raro42/ai-stock-checker/issues/7)).
- Validate fail-open keeps still ask LAYA. Live amvara3 skipped advisory when Ollama timed out on a name, even though docker0 `:11435` was up and sibling names in the same pass already recorded pass/reject. The trader console speaks `timeout — fail-open` on that miss instead of `backend down`. Advisory stays fail-open and is not a buy gate ([GitHub #7](https://github.com/raro42/ai-stock-checker/issues/7)).
- Healthcheck tails recent `intelligent-trader` logs with `docker logs --since 30m`. Live amvara3 `docker logs --tail` hung after Ollama and LAYA already probed OK, so friends never saw `HEALTH OK` ([GitHub #7](https://github.com/raro42/ai-stock-checker/issues/7)).
- Host Ollama and LAYA probes fill missing `OLLAMA_HOST` / `LAYA_*` keys from repo `.env`. Live compose already honored a custom URL, while `python3 -m stock_checker.ollama_endpoint` ignored `.env` and only tried loopback then docker0. A set shell value still wins. Advisory stays fail-open and is not a buy gate ([GitHub #7](https://github.com/raro42/ai-stock-checker/issues/7)).
- Healthcheck, overnight watchdog, and keep-alive resolve LAYA through the same first-reachable bind as the advisory client (`python3 -m stock_checker.laya_decision`). Live amvara3 already served docker0 `:11435`, while watchdog never probed LAYA and a leftover loopback URL could miss the tunnel. A dead advisory still fail-opens and is not a buy gate. Enabled house tunnel units that sit inactive are started again ([GitHub #7](https://github.com/raro42/ai-stock-checker/issues/7)).
- Validate / CLI / monitor Ollama and the LAYA advisory client use the first reachable bind. Live healthcheck already reached docker0, while a closed `127.0.0.1` `OLLAMA_HOST` or `LAYA_BASE_URL` still called the dead loopback. A remote JEV URL stays on that host and does not fall back to the house tunnel ([GitHub #7](https://github.com/raro42/ai-stock-checker/issues/7)).
- Host sprint, clean-code, and the Ollama autoresearch worker resolve docker0 when loopback `:11434` is closed. Live healthcheck already reached `172.17.0.1:11434`, while `./scripts/run_ollama_autoresearch_sprint.sh` still defaulted to `127.0.0.1` and skipped resolve. House `.env` `host.docker.internal` now rewrites on the host probe list ([GitHub #7](https://github.com/raro42/ai-stock-checker/issues/7)).
- CLI `--analyze` and the monitor honor `OLLAMA_HOST` / `LAYA_BASE_URL`. Live paper desk already reached the amvara8 tunnels, while `docker compose run stock-checker … --analyze` still called closed `localhost:11434`. Host-network CLI rewrites unresolved `host.docker.internal` to docker0 `172.17.0.1`. Compose `stock-checker` and `monitor` inject `host.docker.internal:host-gateway` ([GitHub #7](https://github.com/raro42/ai-stock-checker/issues/7)).
- Charts Unrealized `now` and the allocation pie center speak Overview hero cents. Live Charts said `€-23 · -0.1%` while Overview Unrealized and the Charts hover already spoke `€-23.29` / `-0.06%`. Holdings chips stay whole euros. A bool open P&L still stays silent.
- `.env.example` names the amvara8 Ollama tunnel bind as docker0, not loopback. Live `curl 127.0.0.1:11434` is closed on purpose while containers reach `host.docker.internal:11434` ([GitHub #7](https://github.com/raro42/ai-stock-checker/issues/7)).
- House docs record the 2026-12-23 live check: amvara3 already runs Ollama validate (`gemma4:latest`) and LAYA advisory (`laya:en`) through the amvara8 tunnels. amvara2 `:7779` is closed from here and `:443` is the consulting site, not the paper desk. SSH stays denied, so #7 stays open ([GitHub #7](https://github.com/raro42/ai-stock-checker/issues/7)).
- Window A promote glance keeps last-sell age beside `B blocked`. Live Overview said `B blocked · regime off≠on` and hid `A fresh closes · last sell 3d` after the 19 Dec BTC rotation. Knob drift still waits Window B; stale closes still outrank the wait. A missing last sell stays silent.
- Trader console scan lasts, AI/LAYA/multi-role prompts, and CLI marks stamp euros, same as the paper book. Live `docker logs` still printed `BTC-USD: $47,263.70` after the scan report already stamped `€47,263.70`. Validate prompts now say `€47,263.70` too. Yahoo market cap, CoinMarketCap mover prints, the `$25M` volume floor, and the `$1` crypto floor stay dollar prints. A bool last still speaks `n/a`.
- Paper scan lasts stamp euros, same as the book. Live Overview/Screener/Ideas printed BTC as `€4.722e+04` and SXR8 as `€741.9`, while breakouts/funds already used `€196.73` / `€741.94`. Scan-log and OpenBB `/opportunities_markdown` still preferred a `$ 47,220.62` text twin. Rec and crypto lasts now use the same euro print as holdings. Older `$` report twins rewrite to `€` on display; `$25M` volume notes stay. A bool last still speaks `n/a`.
- Overview / Screener / Ideas ranked recommendations speak the scan last. Live rec rows omitted price while crypto leaders, breakouts, and listed funds already printed the same scan marks. Older archives backfill from that scan's sibling sleeve. A bool rec price stays `n/a` and does not invent `€1`.
- OpenBB `/portfolio_table` and `/trades_table` prepend the desk LAYA glance when advisory is on. Live Workspace holdings and fills named Debate only when unavailable and hid house `advisory on` while `/health` and markdown already spoke the LAYA strip. Off stays quiet on the tables; markdown still names no URL. LAYA uses the latest scan clock. A bool scan clock does not invent a cash clash.
- OpenBB `/health`, `/portfolio_markdown`, and `/opportunities_markdown` speak the desk LAYA glance. Live Workspace named Debate and hid house `advisory on` while Overview already showed the LAYA strip. Off still speaks `off · no LAYA/JEV URL`. LAYA uses the latest scan clock, same as Debate. A missing or bool scan clock does not invent a cash clash.
- OpenBB `/health`, `/portfolio_markdown`, and `/opportunities_markdown` Debate follow the latest scan clock, same as desk Ideas. Live Workspace said `clash · soft stale` while Overview already said `clash · debate fresh · cash aging` because health built the glance without `scan_time`. A missing or bool scan clock does not invent a cash clash.
- Charts ATR vol coverage counts a published recommendation with no `risk_note` as soft n/a. Live Charts said `9/18 with vol · 9 soft n/a` while Overview already said `9/19 · 10` because the BTC-USD rec omitted the note key. Older scan-log ATR uses the same census. A missing note is not a shorter denominator.
- Policy honesty names LAYA and debate from the last-row age band, not the escalated clash tone. A live `1m ago · fresh` LAYA strip and a `2m ago` debate no longer sit under a chip that says `LAYA stale · debate stale` just because Xetra cash is aging. A really stale last row still speaks `LAYA stale` / `debate stale`.
- AI-mode glance / `/health` name a last-name validate timeout as `last timeout · N/M ok`, not `unreachable`. Live Overview said `unreachable · timeout` after SXR8.DE timed out even though BTC/PANW/DB1/VWCE in the same pass had already returned HOLD. A pass with no contentful success still speaks `unreachable`. Healthcheck warns `openbb AI last timeout` without calling the path down.
- Overview / Book / Breadth mark lines name why live quotes were unused. A book the latest scan already covered said `live quotes skipped/unavailable` even though live marks were on and never fetched. Covered scan now speaks `live quotes not consulted`; a failed gap fill speaks `unavailable`; `DESK_LIVE_MARKS=off` speaks `desk live marks off`. Live-only books no longer claim `+ latest scan`.
- Autoresearch discard undoes only the losing experiment commit. A tick that snapshotted an older keep SHA no longer `reset --soft`s past a product pull that landed during the tick. Last-keep strategy still restores; a later product commit still skips rewind.
- OpenBB `/portfolio_markdown` names **Ledger** as the last-fill stamp and **Scan** as the mark clock when any lot is scan-marked. Workspace had spoken `Updated: 2026-12-19` beside scan-marked equity from `2026-12-23T00:06:48Z`. A missing or bool scan clock speaks `stamp missing` and does not reuse the last fill. Ops System names `Ledger last fill` so the same stamp cannot look like a portfolio refresh. Cost-only books keep the ledger stamp and do not invent a scan clock.
- Live trader Portfolio Summary names scan marks and, when the same cycle's live Yahoo/Binance tape disagrees, also names that live total. The positions table now labels `PORTFOLIO TOTAL (live marks)` so a live `€100,413` cannot sit unlabeled beside a scan-marked summary `€100,454`.
- Live trader Portfolio Summary, 30% name cap, and rebalance sizer follow the latest scan sleeve prices. Fill cost stays named beside scan equity. Cost-basis `get_total_value()` had logged `€100,298` · `+0.30%` while Overview already marked the same book at the scan last (`€100,388`). A missing scan print keeps cost basis. A bool scan price does not invent `€1`.
- OpenBB `/portfolio_markdown` Holdings follows the latest scan sleeve prices. Fill cost stays named beside scan MV. Approx equity already marked the book at scan last (`€100,216`) while Holdings still spoke fill cost (`€39,219`). A mixed book speaks marked/total so a partial sleeve cannot look complete. A missing scan print keeps cost basis. A bool scan price does not invent `€1`.
- OpenBB `/portfolio_table` last, market value, and unrealized follow the latest scan sleeve prices. Fill cost fills MV only when that scan has no print; `last` stays empty so avg cannot look like a live print. Markdown Approx equity already marked the book at scan last while Paper Holdings still ranked VWCE at fill cost (`€9,139`) beside a scan last of `169.22`. A bool scan price does not invent `€1`. Mode A reads scan marks from the shared root.
- OpenBB `/portfolio_markdown` Approx equity follows the latest scan sleeve prices. Fill cost only when that scan has no print. Overview already marked the book at scan last (`€99,965`) while Workspace still spoke cash plus cost (`€100,298` · `n/a`). `% vs start` computes once any lot is scan-marked; every lot cost-only still speaks `n/a`. A bool scan price does not invent `€1`. Holdings stay cost basis.
- Charts relative-price lasts follow the latest scan sleeve prices. Daily closes stay the path, and last-bar aging still clocks the daily close. Since-buy already marked SPY at the scan last (`726.8`) while relative prices still spoke the last daily close (`731.48`). A missing scan print keeps the daily-close last. A bool scan price does not invent `€1`.
- Charts Unrealized `now` tip follows the latest scan sleeve prices. Daily closes stay the path. Overview already marked open P&L at scan last (`€-221`) while Charts Unrealized still spoke the last daily close (`€-293`). A missing scan print keeps the daily-close path. A bool scan price does not invent `€1`.
- Charts equity `now` tip follows the latest scan sleeve prices. Fill points stay cash plus cost basis. Overview already marked the book at scan last (`€100,090`) while Charts still tipped `now` at fill cost (`€100,298`). A missing scan print still falls back to fill cost. A bool scan price does not invent `€1`.
- Charts Hold lock follows the latest scan sleeve prices. Overview already marked the free book at scan last (`€38,929`) while Charts Hold lock still spoke fill cost (`€39,219`). A missing scan print still falls back to fill cost. A bool scan price does not invent `€1`. Overview Hold lock stays on the live desk marks.
- Charts Book risk, Conc, and Next buy follow the latest scan sleeve prices. Allocation already marked VWCE at the scan last (`€9,251`) while Book risk still spoke fill cost (`€9,139`). A missing scan print still falls back to fill cost. A bool scan price does not invent `€1`. Overview Book risk / Conc / Next buy stay on the live desk marks.
- Scan-log Book risk, Conc, and Next buy follow that day's last-fill cash. A 16 Dec archive no longer says `cash n/a` or a book-only `23%` beside a day whose 21:37 BTC buy still left `cash_remaining`. Later fills and today's idle wallet must not rewrite an older day's cash or concentration denom. Today's UTC scan-log keeps the live glances. A missing clock speaks `book-risk|conc|next-buy clock missing`; a last fill with no readable `cash_remaining` still speaks cash n/a / `next-buy cash missing`. Overview Book risk / Conc / Next buy stay live.
- Scan-log Improve follows that day's last hourly tick. A 16 Dec archive no longer says `just now · fresh · start only` beside a scan that sat minutes after that day's finished `23:40` end. Later live ticks must not rewrite an older day's strip. Today's UTC scan-log keeps the live glance. A missing clock speaks `improve clock missing`; a log whose stamps all sit after the scan speaks `improve stamp missing`. Overview Improve stays live.
- Scan-log LAYA and Debates follow that day's retained advisory rings. A 16 Dec archive no longer says `3m ago · fresh` or `24 debates` beside a day whose rings have already rolled. Later live rejects must not rewrite an older day's strip. Today's UTC scan-log keeps the live glance. A missing clock speaks `laya|debate clock missing`; a ring that only holds later rows speaks `laya stamp missing` / `debate stamp missing`. Overview LAYA / Debates stay live.
- Scan-log Book posture drops the `live` prefix on older UTC days. A 16 Dec archive no longer says `live at_cap 5/5` beside a reconstructed book. Slot count already followed that day's fills; the word `live` still claimed today's book. Today's UTC scan-log keeps `live at_cap`. `TP/SL live` stays on capped books. A missing clock still speaks `posture clock missing`. Overview Posture stays live.
- Scan-log Soft-allow follows that day's fail-open ring. A 16 Dec archive no longer says `cool · expired` beside a scan that was only hours after that day's ANT fail-open. Later ring cool-off must not rewrite an older day's hot strip. Today's UTC scan-log keeps the live glance. A missing clock speaks `soft-allow clock missing`; a full ring that starts after the scan speaks `soft-allow ring missing`. Overview Soft-allow stays live.
- Scan-log coverage names missing live-scan / cycle stamps. A 16 Dec archive that only said `this pass 30` no longer reads as a complete scan. Older reports still do not invent today's universe or cycle; they speak `live-scan stamp missing` / `cycle stamp missing` beside that day's this-pass size. Today's stamped logs keep `live scan · cycle`. Overview coverage stays live.
- Scan-log fee allowance follows that month's fills as of that day's scan. A 2 Dec archive no longer inherits later December fills' spent `0/1 free left`, and a January view of a December log no longer shows the new month's unused quota. Today's UTC scan-log keeps the live glance. A missing clock speaks `fee-allowance clock missing`. Overview fee allowance stays live.
- Scan-log Window A / calm follows that day's fills and New York session date. A 16 Dec archive no longer says `67/10 fills · 32/3 sells` or `A span · …→2026-12-18` after later 19 Dec rotation fills. Today's UTC scan-log keeps the live glance. A missing clock speaks `promote-ab|calm clock missing`. Overview Window A stays live.
- Scan-log Funds follows that day's open book. A later SXR8.DE sale must not silence a 16 Dec archive that still held `2 US equity · SPY · SXR8.DE`. Later fills must not rewrite an older day's theme doubles. Today's UTC scan-log keeps the live glance. A missing clock speaks `fund-overlap clock missing`. Overview Funds stays live.
- Scan-log Pre-trade follows that day's sells, fees, and post-SL clock. A 16 Dec archive no longer says `PASS · ok` beside a day that already realized `€-778.24`. Later quiet days and today's live checklist must not rewrite an older day's WARN. Today's UTC scan-log keeps the live glance. A missing clock speaks `pretrade clock missing`. Overview pretrade stays live.
- Scan-log Marks and Ledger follow that day's open book / fills. A 16 Dec archive no longer says `price coverage ok · 3/3` or `ledger thin · N bad lines` beside a day that still held five marked names before later sells and later JSONL damage. Today's UTC scan-log keeps the live strips. A missing clock speaks `marks|ledger clock missing`. Overview Marks / Ledger stay live.
- Scan-log Book risk follows that day's scan book. A 16 Dec archive no longer says `3/5 slots · open · cash 40%` beside a day that was still `5/5 · at_cap` before later sells. Later fills and today's idle cash must not rewrite an older day's slots. Today's UTC scan-log keeps the live glance. A missing clock speaks `book-risk clock missing`. Overview Book risk stays live.
- Scan-log fee burn follows that day's scan clock. A 16 Dec archive no longer inherits later fills' cumulative `€50 fees` when that day's book only had the BTC buy commission. Later sells/buys and today's `total_fees_paid` must not rewrite an older day's drag. Today's UTC scan-log keeps the live glance. A missing clock speaks `fee-burn clock missing`. Overview fee burn stays live.
- Scan-log Conc / Posture / Next buy follow that day's scan book. A 16 Dec archive no longer says `WARN · ETH-USD`, `live open 3/5 · adds OK`, or `Next buy ~€N` beside a day that still held BTC-USD at_cap 5/5 after the same-day buy. Later fills and today's sizer euros must not rewrite an older day's book. Today's UTC scan-log keeps the live glances. A missing clock speaks `conc|posture|next-buy clock missing`; open slots without cash-as-of speak `next-buy cash missing`. Overview Conc / Posture / Next buy stay live.
- Scan-log Crypto slot follows that day's scan book. A 16 Dec archive no longer says `slot full · ETH-USD` beside a day whose 23:46 scan still held BTC-USD after the same-day buy. Later fills and today's next-buy euros must not rewrite an older day's slot. Today's UTC scan-log keeps the live glance. A missing clock speaks `crypto clock missing`. Overview Crypto stays live.
- Scan-log Stuck capital follows that day's scan clock and archive marks. A 16 Dec archive no longer says `ETH-USD` underwater beside a day that had already sold ETH and still held funds bought that week. Later fills and today's last must not rewrite an older day's trap. Today's UTC scan-log keeps the live glance. A missing clock speaks `stuck-capital clock missing`; a past-min-hold lot with no archive price speaks `stuck-capital marks missing`. Overview Stuck stays live.
- Scan-log Hold lock follows that day's scan clock. A 16 Dec archive no longer says `all 5 past min-hold · rotate/trim OK` beside a day whose 23:46 scan still had BTC-USD inside the 24h lock after the 21:37 buy. Later fills must not rewrite an older day's lock. Today's UTC scan-log keeps the live glance. A missing clock speaks `min-hold clock missing` instead of inventing today's unlock. Overview Hold lock stays live.
- Scan-log last closed round follows that day's scan clock. A 16 Dec archive no longer says `Last exit · BTC-USD · rotation · 2.1d` after a later 19 Dec rotation. Today's UTC scan-log keeps the live glance. A missing clock speaks `postmortem clock missing` instead of inventing today's last exit. Overview last-exit stays live.
- Scan-log post-SL cooldown follows that day's scan clock. A 16 Dec archive no longer says `clear · last SL ETH-USD 123h ago` beside a day whose 23:46 scan was only about 9h after that stop. A later stop must not rewrite an older day's last SL. Today's UTC scan-log keeps the live glance. A missing clock speaks `post-SL clock missing` instead of inventing today's clear. Overview post-SL stays live.
- Scan-log rebuy cooldown follows that day's scan clock. A 16 Dec archive no longer says `clear · ≥24h rebuy lock` beside a day that stopped ETH-USD at 15:04 and still had that name inside the 24h lock at the 23:46 scan. Today's UTC scan-log keeps the live glance. A missing clock speaks `rebuy clock missing` instead of inventing today's clear. Overview rebuy stays live.
- Scan-log day loss follows that UTC day's sells. A 16 Dec archive no longer says `UTC day €0.00 · clear` beside a day that realized `€-778.24`. Today's UTC scan-log keeps the live glance. A missing day speaks `day loss day missing` instead of inventing today's P&L. Overview day loss stays live.
- Scan report headings speak US and Xetra open or closed. A live Monday heading no longer says `Xetra cash` beside Hours that already say `Xetra open`. Display rewrites a stored `cash` line from that day's clock and does not invent today's session when the clock is missing.
- Policy honesty names Improve from the tick's age band, not the escalated start-only tone. A live `2m ago · fresh · start only` strip no longer sits under a chip that says `improve aging`. A stale tick still speaks `improve stale` even when a failed rc paints the glance warn.
- Debate glance keeps `clash · scan stale` on the 128-char strip when a crowded ring would clip it. A Friday scan-log whose header is already `stale · 2d ago` no longer hides that clash behind `23 debates · 9 BUY · 14 HOLD`. Thin clips that cannot fit the bit stay clipped; the field still holds the clash.
- Scan-log debate, LAYA, improve-tick, and soft-allow scan clash follow that day's scan clock. A Friday archive whose header is already `stale · 2d ago` no longer keeps those clashes silent because today's live scan is fresh. A missing clock drops the scan clash instead of inventing today's scan. Overview advisory glances stay live.
- Scan-log Policy honesty recomputes after that day's Session, Hours, Universe, and ATR strips. A Friday archive whose Hours strip says `all cash` no longer keeps today's live chip that lists Hours as quiet. Overview Policy honesty stays live.
- Scan-log ATR vol coverage no longer inherits today's live scan notes. A Friday archive viewed two days later speaks that day's `6/15 with vol · 9 soft n/a` instead of today's `6/16 with vol · 10 soft n/a`. Today's UTC scan-log keeps the live glance. A missing clock speaks `ATR clock missing`; an unstamped older twin speaks `ATR stamp missing`. Overview ATR stays live.
- Scan-log Universe discovery no longer inherits today's live Yahoo cache age. A Friday archive viewed two days later speaks `universe stamp missing` instead of `cache 55m ago · fresh`. Today's UTC scan-log keeps the live cache. A missing clock speaks `universe clock missing`. Overview Universe stays live.
- Scan-log cash print ages follow live now. A Friday archive no longer says `US closed · 2h ago · fresh` two days later. Session labels still follow that day's clock, so the log does not inherit today's New York weekend pause. Overview cash ages stay live.
- Scan-log Hours follow that day's scan clock. A Friday archive no longer inherits today's live US/Xetra cash hours. A missing clock speaks `hours clock missing` instead of inventing today's open or closed session. Overview Hours stay live.
- Scan-log freshness follows that day's scan clock. A Friday archive no longer says `fresh · live · 7m ago` with today's latest stamp and New York weekend `stocks paused`. Age is vs now on the archive clock; cash provenance uses that scan. A missing clock speaks `scan clock missing` instead of inventing today's scan.
- Scan-log session glance follows that day's scan clock. A Friday archive viewed on a New York weekend no longer says `weekend · crypto-only · stocks paused` beside a report that already says `Session: US closed · Xetra closed · crypto live`. A missing clock speaks `session clock missing` instead of inventing today's pause.
- Desk session glance, Ops weekend mode, and scan-freshness `stocks paused` follow America/New_York, same as the scanner and scan report. Monday 02:00 CEST is still Sunday evening in New York, so Overview no longer says `weekday · stocks + crypto` beside a scan log that already says `Session: weekend · stocks paused · crypto live`. Friday evening in New York stays a weekday after UTC has rolled to Saturday.
- Breadth history gaps treat stored weekend UTC pulses as scan days. A live 14-day tape with Saturday and Sunday rows no longer speaks `history gaps · 4` for Friday→Saturday and Saturday→Sunday while Recent days already listed those captures. Flip density counts those weekend pairs. Fri→Mon stays adjacent when weekend rows are absent.
- Scan-log day glance density uses the last 14 UTC days ending on that day. Opening yesterday no longer speaks `density 0% (0/13)` beside Overview `0/14` after today's window dropped later rows.
- Charts breadth glance uses the same last-14 UTC-day window as Overview and Breadth Recent days. A live Charts `density 0% (0/18)` no longer disagrees with desk `0/14` while the daily file still keeps older rows.
- Breadth glance, Stock batch A/D, Recent days, the scan-log day glance, and Charts speak listed-fund A/D beside stock A/D when fund rows have a readable day change. A live `stock 82/15 of 98 · adv 84% · funds 7` pulse no longer hides that equity funds rose while metals fell (`funds 3/4 of 7`). Coverage lines still speak priced sleeve counts. Older daily rows backfill fund A/D from that day's archive and do not invent today's cycle.
- Breadth glance, Stock batch A/D, Recent days, the scan-log day glance, and Charts speak listed-fund and BTC/ETH sleeve counts beside stock A/D. A `stock 76/23 of 100` pulse no longer hides that the same pass also priced 7 funds and 2 crypto majors. Older daily rows backfill those counts from that day's archive and do not invent today's cycle.
- Scan coverage speaks listed-fund and BTC/ETH sleeve counts beside the stock `this pass N` batch. A leftover 27-name stock pass no longer hides that the same scan also priced 7 funds and 2 crypto majors. A skipped fund or crypto quote speaks `N/M funds priced` / `N/M crypto priced`. Older archives infer those counts from the day's published sleeves and do not invent today's cycle.
- Live scan coverage speaks `N/M priced` beside `this pass N` when a pass asked more names than it priced. Overview, Screener, Scan log, and the copied report no longer say `this pass 100` while two names had no price.
- Breadth Recent days, the scan-log day glance, and Charts backfill `N/M priced` from that day's archive when daily history omitted the batch size. A 2026-12-19 scan-log header that already said `99/100 priced` no longer sits beside a glance that only said `of 99`.
- Near-high ratio is a share of the priced stock batch, not of the breakout sleeve. A live `4 near-high (100%)` beside 27 priced names was tautological — every published breakout is already within 5% of its high. Glance now speaks `4/27 near-high`. Older archives fall back to breakout near-highs over the priced count.
- Breadth glance, Stock batch A/D, and Recent days speak `flat N` when up+down do not fill the priced count. A live `79/20 of 100` pulse no longer hides the unchanged name. Zero stays silent on the clipped glance. Daily history now persists stock and crypto flats.
- Scan log and OpenBB opportunities markdown stamp `Coverage:` into an older report body that omitted the line. A day header that already said `this pass 100` no longer sits beside a copied list with no denominator. Pulse backfill still does not invent today's cycle onto a historical report.
- Scan reports, Scan log, and OpenBB opportunities markdown no longer title every list `PRE-MARKET`. They stamp `PAPER SCAN` plus the US/Xetra/weekend session from the scan clock. A Sunday noon leftover pass is not pre-market. Older archives rewrite the heading on display and do not invent a session when the clock is missing.
- Scan reports, Scan log, OpenBB opportunities markdown, Charts, and Book speak scan coverage. A 100-name pass no longer looks like a full-universe list on the archive or remaining desk screens. Older logs backfill `this pass N` from that day's pulse and do not invent today's cycle.
- Overview and Ideas speak the same live-scan / cycle / `this pass N` coverage line as Screener. Landing-page recs no longer hide that a 100-name pass is only part of the 227-name stock cycle.
- Screener, Breadth, and Ops speak `this pass N` beside rotating stock-cycle progress when the latest batch is not the whole cycle. A leftover 27-name weekend pass that finished `cycle 227/227` is no longer read as a 227-name scan.
- Breadth stock A/D speaks `N/M priced` when the scan asked more names than it priced. A 100-name pass that skipped one no-price quote is no longer a quiet `of 99`.
- Window A close span and sell-session days use the America/New_York session date. A Saturday 01:08 UTC close is still Friday evening in New York, so `A span` no longer ends on the UTC date and a Friday-evening close is not a second UTC sell day.
- Window A trading-day count and last-sell age use the America/New_York session date, not the host clock. After Berlin midnight the US session can still be the prior date, so a host `date.today()` no longer ticks Window A early.
- Stock breakout rotation finishes leftover names before wrapping the cycle. A short last batch (weekend 27 remaining vs a 100-name pass, or weekday leftovers under 30) no longer stamps a full cycle and skips names such as `QCOM` / `PG`. Ops labels the wrap timestamp `Last full cycle` so it is not read as the current unfinished pass.
- Screener, Breadth, and Ops speak rotating stock-cycle progress (`cycle 200/227 stocks · 27 unscanned`) beside live scan size. Bare “history covers 200 names” no longer hides the cycle denominator, and listed funds stay out of that stock-cycle count.
- Screener, Breadth, and Ops speak live paper-scan size (curated US/Xetra/funds plus BTC/ETH) beside the historical ever-scanned cache. A leftover cache of altcoins or dropped listings such as `OR.PA` no longer reads as “1796 symbols tracked.”
- Paper scan and buys stay on US shares, Xetra `.DE`, and the curated fund list. Euronext names such as `OR.PA` no longer sit on stock breakouts or ranked recs, and a blank-exchange `.PA` row is not treated as a US listing.
- Ideas Quiet notes speak the cached commit subject when a cadence skip left `tip_message` blank, and list every quiet tip. A first-six clip no longer hides later watched repos, and a skip-path digest no longer claims “no tip messages yet” while Watched repos already named last-commit dates.
- Ideas Watched repos lists every GitHub-watch digest row. A first-twelve clip no longer hides later names such as `RyanJHamby/stock-screener` while the Ideas meter already said 15 repos.
- Charts relative prices keep holdings first, then every published scan breakout, crypto leader, and listed fund. An eight-series clip no longer hides later metals such as `GLD` / `SLV` or later breakouts such as `RWE.DE` / `PLTR` that Screener already named.
- Overview Scan pulse lists the full ranked recommendation mix. A first-three clip no longer hides later recs such as `PG` / `SXR8.DE` / `VWCE.DE` that Ideas and Screener already named.
- Ideas Paper candidates and Overview Scan pulse list the stock-breakout sleeve. Ranked recs alone no longer hide later near-high names such as `RWE.DE` / `PLTR` that missed the rec mix. Missing `stock_breakouts` speaks incomplete coverage.
- Screener lists the full published stock-breakout sleeve. A first-six clip no longer hides later names such as `MUV2.DE` / `QIA.DE` while the count strip already said 8.
- Overview Scan pulse lists the full curated listed-fund sleeve. A first-three clip no longer hides held `4GLD.DE` when SXR8/VWCE/SPY fill the first rows.
- Ideas Paper candidates, Overview Scan pulse, and Screener list the crypto-leaders sleeve. Ranked recs alone no longer hide unheld `BTC-USD` when the rec mix only named ETH. Missing `crypto_leaders` speaks incomplete coverage.
- Charts relative prices keep holdings first, then interleave scan breakouts, crypto leaders, and listed funds. Unheld `BTC-USD` / ETF / metal names are no longer hidden by a breakouts-only extra list.
- Screener Total now counts the listed-fund sleeve (four lists). Missing `listed_funds` speaks incomplete `funds` rather than a quiet empty fund day. OpenBB opportunities markdown lists the same sleeve.
- Book Scan / List marks treat the listed-fund sleeve as on-scan. A held ETF or metal that missed recommendations is `fund`, not off-list.
- Ideas Paper candidates and Overview Scan pulse list the listed-fund sleeve. Ranked recs alone no longer hide funds that missed the rec mix. Missing `listed_funds` speaks incomplete coverage.
- Scan reports, Scan log, and OpenBB opportunities markdown list the listed-fund sleeve. A held ETF or metal that missed recommendations is no longer hidden by a recs/breakouts-only text report. Older archives backfill from the JSON twin. Missing `listed_funds` speaks incomplete coverage.

## [v0.3.0] - 2026-11-29

Personality race + fund/metal sleeve + overdue desk ship after the cash freeze unlock.

### Added

- **Mode B trader personalities:** `momentum` and `defensive` follow the lead scan archive (`ASC_ACCOUNT` · `ASC_FOLLOW_SCAN` · `ASC_SHARED_DATA`); seed via `scripts/seed_trader_personalities.py`; compose profile `personalities` (`trader-momentum` / `trader-defensive`). Control stays on host `intelligent-trader`. See [docs/MULTI_ACCOUNT.md](docs/MULTI_ACCOUNT.md).
- Dedicated **listed fund / metal ETC scan sleeve** (`strategy=fund`) so `GLD` / `SLV` / `4GLD.DE` / ETFs can enter without breakout AI-BUY rules. Bonds stay out of scope.
- Lead scanner always pins `archive/opportunities_latest.json` (Mode B followers + desk).
- Linux overnight keep-alive: systemd timer `ai-stock-checker-overnight-loops` every 15m + boot (`./scripts/install_overnight_keepalive.sh`). Ollama loop/watchdog stay optional when `AI_MODE=off`.
- Paper scan includes a short ETF and metal ETC list: `VWCE.DE`, `SXR8.DE`, `SPY`, `4GLD.DE`, `XAD6.DE`, `GLD`, `SLV`. No leveraged funds. These names skip the earnings blackout. Metal notes: [docs/history/metals_invest_2026-09-20.md](docs/history/metals_invest_2026-09-20.md).

### Changed

- Book risk Group Matrix labels show cluster size (`×N` names that feed each since-buy mark %).
- Desk LAYA / AI-debate glances name a clash when last-advisory age and last-validate age sit in different fresh/aging/stale bands (`clash · debate fresh` / `clash · laya stale`). Same band stays silent. Clash vs a staler scan/debate/LAYA clock also escalates glance color (fresh last BUY vs stale scan is not buy-calm). When last tickers or verbs disagree, glances also speak `vs NVDA BUY` / `vs BUY`. Same ticker + same polarity (`pass`↔`BUY` / `reject`↔`SELL`) or same literal verb speaks `agree` (not silent). Bull↔bear polarity (`reject` vs `BUY` / `pass` vs `SELL`) also escalates glance color to aging — hold stays calm. Not a gate.

### Fixed

- Overnight experiments build the local `ai-stock-checker` image when the tag is missing. They do not pull that name from Docker Hub.
- Empty or blocked Yahoo movers screens no longer stamp the universe cache as fresh. A majority-failed screen bundle is the same (leftover quotes discarded). The desk keeps the last good seed age and says `Yahoo fail · N/M · reuse seed · seed fresh|aging|stale · fail fresh|aging|stale · retry due`. Seed age is last success; fail age is last fail stamp. A Yahoo 403 does not raise out of universe refresh. A failed fetch does not inherit the 24h success throttle.

## [v0.2.2] - 2026-08-29

August paper book paid tuition to breakouts. This release stops confusing activity with edge.

### Added

- Soft relative-strength entry gate (`RS_GATE`) — skip new buys lagging SPY / BTC (~63 sessions); Ops toggle; fail-open.
- Soft scan-breadth entry gate (`BREADTH_GATE`) — skip new buys when scan-list crypto A/D or stock leaders look weak.
- Soft daily loss halt (−2% realized UTC) + single-name concentration cap (30% equity) + pre-trade PASS/WARN/FAIL.
- Post stop-loss buy cooldown (**4h** floor) — blocks revenge refill (CACI→HALO / EOG→EXPE→NTRA).
- Paper calm streak tracker + Ops readout + `scripts/check_promote_compose_ready.py` — ≥30 calm UTC days before compose promote default-on.
- Overweight trim-to-cap — prefer weakest **winner** when available; else worst mark.
- Curated universe refresh + Yahoo movers discovery-only (`yahoo_universe_discovery.py`).
- ATR / R:R risk notes on Screener (`atr_risk.py`) — day-range / vol proxy; **display only**, not live stops.
- Autoresearch idea bank, faster overnight loop (net intervals / sprint / param grid), SPY walk-forward keep gate, idea family tags.
- German Xetra equities with per-symbol session hours; live crypto scan/buys BTC/ETH only.
- Book: buy thesis on fills, sell return %, full fill ledger.
- Ops OpenBB Connections checklist; LaunchAgent overnight loops.

### Changed

- **Stock payoff asymmetry:** take-profit **+8%**, stop **−5%**, rotate only at **≥+5%** (was +5% / −5% / +3%).
- Breakouts need AI **BUY** (not HOLD) + not LOW confidence + pullback ≤ **−2%** from 52w high.
- Overweight books: exits-only until at/under cap (no buys, no scan rotation).
- Anti flip-flop: rebuy cooldown; don’t sell losers to chase scan names.
- Book default max positions **5** / min hold **24h**; Revolut-like fees default.
- Ideas Quiet tips sorted newest-first; GitHub watch tips show last commit date.

### Fixed

- Same-minute refill after stop-loss (process reload + durable cooldown).
- Regime gate ignores NaN closes so SPY does not false risk-off.
- Sub-euro Book fills show five decimals.
- Autoresearch stuck on repeated `sma_exit` churn — diversity rule forces filter ideas.

## [v0.2.1] - 2026-07-26

### Added

- Animated README hero with desk tab tour GIF.

## [v0.2.0] - 2026-07-26

### Added

- First tagged release of the paper desk era.
- Multi-screen desk (Overview / Charts / Screener / Breadth / Book / Ideas / Ops).
- Local D3 charts: unrealized P&L, relative-price hover, since-buy holding paths.
- Scan breadth pulse + daily history; screener counts strip; company names beside tickers.
- Paper desk design skill / editorial desk styling against generic AI-SaaS UI.

### Changed

- Desk auto-refresh slowed to 5 minutes; chart legends and brand chrome tightened.
- Ideas filled with scan candidates, watch status, and shipped transfers.

[Unreleased]: https://github.com/raro42/ai-stock-checker/compare/v0.3.0...HEAD
[v0.3.0]: https://github.com/raro42/ai-stock-checker/releases/tag/v0.3.0
[v0.2.2]: https://github.com/raro42/ai-stock-checker/releases/tag/v0.2.2
[v0.2.1]: https://github.com/raro42/ai-stock-checker/releases/tag/v0.2.1
[v0.2.0]: https://github.com/raro42/ai-stock-checker/releases/tag/v0.2.0
