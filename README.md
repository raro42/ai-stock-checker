# AI Stock Checker

**We scan stocks, a short ETF and metal list, and crypto on your machine, paper-trade them with realistic fees and anti-churn rules, and show the book in a browser desk — so friends can test strategies honestly before risking real money.**

Friends’ live paper desk (**no login**): **[https://stock.zeitfenster.de/desk](https://stock.zeitfenster.de/desk)** — optional Mode A books use `?account=`; header `named desk unset` ≠ error ([FRIENDS.md](FRIENDS.md)).

Docker-first scanning, fee-aware paper fills, optional Ollama AI, and a quiet editorial UI — not dashboard theater.

[![License: MIT](https://img.shields.io/badge/License-MIT-d4a574?style=flat-square)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-7dcea0?style=flat-square)](https://www.python.org/)
[![Docker](https://img.shields.io/badge/runtime-Docker-15241c?style=flat-square)](docker-compose.yml)
[![Release](https://img.shields.io/github/v/release/raro42/ai-stock-checker?style=flat-square&color=d4a574)](https://github.com/raro42/ai-stock-checker/releases)

<p align="center">
  <img src="docs/screenshots/desk-tour.gif" alt="Animated tour of the paper desk — Overview, Charts, Screener, Breadth, Book, Ideas, Ops" width="920" />
</p>

<p align="center"><em>Seven screens · one chrome · Overview → Charts → Screener → Breadth → Book → Ideas → Ops</em></p>

---

## Why this exists

Most “AI trading” repos ship vibes: purple glow, fake Sharpe, hourly churn that dies to fees.

This one is the opposite:

- **Fees are real** — paper default matches **Revolut Standard–Metal** (0.25%/side · €1 min); Ops can switch Ultra (0.12%) or spot-like 0.1%
- **Forecasts are banned** until walk-forward beats SPY — charts show *what happened*, not fortune-telling
- **Paper desk first** — browse the book in your browser before you ever trust a loop
- **Docker-only runtime** — no “works on my laptop” dependency soup

If that sounds boring: good. Boring compounds.

---

## The desk

Seven screens. One chrome. Local D3 — no CDN roulette.

| Screen | Job |
|--------|-----|
| **Overview** | Equity, unrealized %, top holdings, scan pulse full ranked recs + crypto leaders + stock breakouts + the full listed-fund sleeve. Crypto-leader 24h prints keep rec-note two decimals (`ETH-USD · +1.67% 24h`) so `+1.67% 24h momentum` cannot sit beside rounded `+1.7%`. Crypto-leader scores keep rec / scan-report one decimal (`ETH-USD · score 12.4`) so rec `score 12.4` cannot sit beside rounded `score 12`. A bool score stays `n/a`. Tiny nonzero moves still keep extra digits (`-0.04%`). Crypto ranked-rec why signs the same 24h (`-0.64% 24h momentum`) so a down day cannot print `+-0.64%`. Crypto ranked-rec and scan-log volatility keep two decimals (`3.26% volatility`) so stored `3.259` cannot print `3.3%` beside `+1.84% 24h`. Stock breakouts and listed funds keep scan-report two decimals on from-high (`DIS · -0.27% from high` / `SXR8.DE · -1.67% from high`) so rec notes `-0.27% from 52w high` / `-1.67% from 52w high` cannot sit beside rounded `-0.3%` / `-1.7%`. Tiny nonzero gaps still keep extra digits (`V · -0.01% from high`). Exact zero keeps the rec sign (`TMO · +0.00% from high`) so rec `+0.00% from 52w high` cannot sit beside unsigned `0.0%`. Holdings chips and stuck names keep cents (`VWCE.DE €158.26 · +1.7%` / `4GLD.DE €-222.66 · -3.3%`) so market value `€9,297.19` / `€6,541.03` cannot print whole `€158` / `€-223`. Chip P&L equals displayed market value minus displayed cost (`SPY €190.89` beside `€8,496.60`) so Overview Unrealized cannot disagree with the chip sum. Top holdings last and unmarked cost keep Book thousands separators (`last €1,579.50`) so live ETH cannot print `last €1579.50` beside Book `last €1,579.50`. They also keep extra percent decimals when a nonzero mark would otherwise print `±0.0%` (`ETH-USD €-3.21 · -0.05%`). Last-exit glance names hold duration (`held 2.1d`) and the ledger sell date (`sold 2026-12-19`). When that UTC stamp is still the prior America/New_York session, it also names `NY 2026-12-18` so Window A span cannot look like a different close. Last-exit glance names euro P&L beside percent when dollars are readable (`€+340.25 · +5.0%`), matching Book closed rounds. Last-exit, closed-round, and fill percents keep extra decimals when a nonzero close would otherwise print `±0.0%`. Last-exit unmatched/matched shares keep one decimal (`33.3%` / `lead unmatched · 66.7%`) so a `1/3` closed-round roster cannot print whole `33%` / `67%`. Ledger short-refuse shares keep one decimal (`hot · 66.7%` / `lead short · 66.7%`) so a `2/3` holding map cannot print whole `67%`. Skipped-holdings shares keep one decimal (`hot · 66.7%` / `vs 1 usable · thin · 33.3%`) so a `2/3` ghost map cannot print whole `67%`. Mark-coverage out-mix lead, share, `Δ`, and Δ-size sides keep one decimal (`lead never-priced · 66.7%` / `mix Δ wide · +33.4pp`) so a `2/3` leave-denom mix cannot print whole `67%` / `33%`. Realized strip percents keep extra decimals when a nonzero share of start would otherwise print `±0.0%` (`€-0.37 · -0.0004%`). Fees strip percents keep extra decimals when a nonzero share of start would otherwise print `0.0%` (`€2.00 · 0.002%`). Day-loss glance percents keep extra decimals when a nonzero UTC-day share of start would otherwise print `0.0%` (`€-0.37 · 0.0004% of start`). Halt ceiling and remaining euros keep cents (`€1,999.63`) so that close cannot print remaining `€2,000`. Fee-burn remaining room keeps extra `pp` digits when a nonzero remainder would otherwise print `0` (`€4 · 0.004pp left`). Remaining euros keep cents (`€98.17 · 0.1pp left`) so live fees `€1,901.83` cannot print remaining `€98`. Warn ceiling euros keep cents (`warn €2,000.01`) so a cent start cannot print whole `€2,000` beside stored `2000.01`. Conc name weight and remaining headroom keep one decimal (`VWCE.DE · 9.2% · 20.8pp headroom`) so a live 9.2% cap meter cannot print whole `9%` / `21pp`. Conc name / cap / headroom euros keep cents (`VWCE.DE €9,297.19` / `cap €30,227.64` / `€20,957.83 · 20.8pp`) so holdings `€9,297.19` cannot print whole `€9,297`. Cash and deployed shares keep one decimal (`60.6%` / `39.4%`) so a live 60.6% cash sleeve cannot print whole `61%`. Cash and deployed euros keep cents (`€61,078.71 · 60.6%` / `€39,695.65 · 39.4%`) so stored `61078.71` cannot print whole `€61,079` beside equity cents. Next-buy and book-full would euros keep cents (`would ~€6,107.87`) so cash `€61,078.71` cannot print whole `€6,108`. Stock / crypto exit and rotate glances speak that same would sizer in cents (`TP +8% · ~€488.63` / `exits ±10% · ~€610.79`) so a full book cannot hide the euro depth next-buy already named. Older scan-log days keep the percent bands and drop today's sizer euros. Overview vs-start euros keep cents (`€720.44 · +0.72% vs start`) so equity `€100,720.44` cannot print whole `€720`. Hold lock euros keep cents (`€39,648.36 · strong · 100% free`) so deployed cents cannot print whole `€39,648`. A full book still near the 10% sizer leftover speaks `sizer leftover · 5/5 · ~59% cash expected` so deployed near 40% cannot look like a target allocation ([GitHub #10](https://github.com/raro42/ai-stock-checker/issues/10)). Book Largest and Mix euros keep the same cents (`VWCE.DE €9,297.19 · 9.2%` / `eq €32,743.48 · 82.5% / cr €6,936.62 · 17.5%`). Window A fill and close sleeve shares keep one decimal (`38/29 · 43.3%` / `vs 38 stock · 56.7%`) so live counts cannot print whole `43%` / `57%`. Window A glance fees and fee-adjusted net keep cents (`€1,178.35 fees · −€156.93 net`) so Learn's Window A leftover cannot print whole `€1,178` / `−€157`. Window A close euro meters keep cents (`A med · +€181.60` / `A expectancy thin · +€31.92` / `A net expect −€4.90` / `A fee take thin · €36.82/close`) so stored `181.60` cannot print whole `€182`. Window A exit € lead, offset, and size-sign meters keep cents (`A exits € lead sl · −€4,162.13`) so stored `-4162.13` cannot print compact `€4.2k`. Debate and LAYA sample-lead shares keep one decimal (`lead HOLD · 17 · 70.8%`) so live `17/24` cannot print whole `71%`. Debate unavailable/contentful shares keep one decimal (`quiet · 8.3%` / `sides content 91.7% · unavail 8.3%` / `Δ -83.4pp`) so live `2/24` cannot print whole `8%` / `92%`. Realized unreadable/readable shares keep one decimal (`33.3%` / `vs 2 readable · 66.7%` / `Δ wide · +33.4pp`) so a `1/3` close sample cannot print whole `33%` / `67%`. History-gap share, vs adjacent, `Δ`, and Δ-size sides keep one decimal (`33.3%` / `vs 2 adjacent · 66.7%`) so a `1/3` tape cannot print whole `33%` / `67%`. Scan mid-stamp and end-stamp shares, lead, `Δ`, and Δ-size sides keep one decimal (`33.3%` / `lead missing · 66.7%` / `Δ wide · +33.4pp`) so a `1/3` between or end-clock sleeve cannot print whole `33%` / `67%`. Soft-allow lead, runner, and share Δ keep one decimal (`×2 · 66.7%` / `+33.4pp`) so stored `66.7` / `+33.4` cannot print whole `67%` / `+33pp`. Listed-fund overlap shares keep one decimal (`hot · 66.7%`) so a `2/3` book cannot print whole `67%`. Min-hold lock shares keep one decimal (`66.7% locked` / `41.3% of lock`) so stored `66.7` / `41.3` cannot print whole `67%` / `41%`. Hold lock euros keep cents (`€39,648.36 · strong · 100% free`) so deployed `€39,648.36` cannot print whole `€39,648`. Mode A race-board absent/damaged and missing/ready lead shares keep one decimal (`lead absent · 66.7%` / `lead missing · 66.7%`) so a `2/3` board cannot print whole `67%`. Last-exit tone follows euro P&L: only a close above zero is a win. A rounded `+0.0%` is not a win when dollars are down or flat. Learn strip names leftover after fees, Window A net, tagged stops, cash idle, and win/loss closes from the ledger; vs-start prints keep two decimals (`+0.74% vs start`) so a live `+0.744%` cannot print `+0.7%` beside Workspace markdown, and extra digits when a nonzero book move would otherwise print `±0.00%` ([GitHub #8](https://github.com/raro42/ai-stock-checker/issues/8) / [#9](https://github.com/raro42/ai-stock-checker/issues/9)); a listed-fund YTD print is not this paper window; five 10%-of-remaining-cash slots leave most of a full book idle; a 24h-hold idle-cash replay is not a live buy rule; not a buy gate. Ranked recs and crypto leaders print the same euro last as breakouts and funds (`€47,220.62`, not `€4.722e+04`). Coverage speaks live scan size, rotating stock-cycle progress, `this pass N` when that batch is not the whole cycle, `N/M priced` when the pass asked more names than it priced, and fund / crypto sleeve counts (`funds 7 · crypto 2`, or `N/M priced` when a sleeve quote skipped). The marks line names scan prices and whether live quotes were not consulted, unavailable, or off — a covered book must not say live quotes failed. Session glance weekend pause follows America/New_York, same as the scanner |
| **Charts** | Book path, allocation, since-buy, relative prices (holdings plus the full scan breakout, crypto, and listed-fund sleeves). Coverage speaks the same live scan / cycle / this-pass / priced / fund·crypto sleeve line as Overview. ATR vol coverage uses the same published-sleeve census as Overview, including a recommendation with no `risk_note` as soft n/a. Book risk / Conc / Next buy / Hold lock, the equity `now` tip, the Unrealized `now` tip, and relative-price lasts use the latest scan sleeve prices (fill cost only when that scan has no print; a missing scan print keeps the daily-close last), so a cost-basis `€9,139`, equity `now` tip `€100,298`, Unrealized daily-close `€-293`, or SPY relative last `731` cannot sit beside an allocation pie that already marks the book at the scan last. Unrealized `now` and the allocation pie center speak Overview hero cents (`€-23.29 · -0.06%`). Holdings chips keep the same cents (`€158.26`) so a live mark cannot print whole `€158`. From-buy chip P&L equals displayed market value minus displayed cost (`SPY €190.89`). From-buy legends and vs-buy tips speak the Book lot print (`ETH-USD €220.56 · +3.2%`) so Charts cannot stamp `+€220.56 · +3.25%` beside Book `+3.2%`. Allocation weights keep Book / Conc one decimal (`VWCE.DE 9.2%`) so Charts cannot print `9.22%` beside `9.2% of book`. Hold lock euros keep cents (`€39,648.36 · strong · 100% free`) so deployed `€39,648.36` cannot print whole `€39,648`. Equity hover cash and invested keep cents (`cash €61,078.71 · invested €39,668.82`) so Overview cash `€61,078.71` cannot print whole `€61,079`. Axis ticks keep leftover cents too; exact whole euros stay compact (`€100,000`). Aging/stale lead, share, `as Δ`, and Δ-size sides keep one decimal (`lead aging · 69.2%` / `9 aging · 4 stale`) so live `9/13` cannot print whole `69%`. Spoken/fresh lead and `Δ` keep one decimal (`lead spoken · 66.7%` / `Δ wide · +33.4pp`) so `2/3` cannot print whole `67%`. Bars prune protect/removed shares keep one decimal (`removed hot · 66.7%`) so a `2/3` prune cannot print whole `67%`. Keep-prior market, venue, of-book, `kb Δ`, and Δ-size sides keep one decimal (`stock · 66.7%` / `of book fat · 66.7%`) so a `2/3` preserve cannot print whole `67%`. History-gap share, vs adjacent, `Δ`, and Δ-size sides keep one decimal (`33.3%` / `vs 2 adjacent · 66.7%`) so a `1/3` tape cannot print whole `33%` / `67%`. Scan mid-stamp and end-stamp shares, lead, `Δ`, and Δ-size sides keep one decimal (`33.3%` / `lead missing · 66.7%` / `Δ wide · +33.4pp`) so a `1/3` between or end-clock sleeve cannot print whole `33%` / `67%`. Yahoo keep-prior venue, of-book, `Δ`, and Δ-size sides keep one decimal (`of book fat · 66.7%` / `Δ wide · +33.4pp`) so a `2/3` preserve cannot print whole `67%`. Yahoo claim-drop / live / stale shares keep one decimal (`hot · 66.7%` / `lead stale · 66.7%` / `Δ wide · +33.4pp`) so a `2/3` claim cannot print whole `67%`. Yahoo fail-mix timeout/inflight shares keep one decimal (`33.3%` / `vs inflight · 66.7%`) so a `2/3` mix cannot print whole `67%`. Learn strip names leftover after fees beside charts so Overview's lesson cannot hide on the picture screen |
| **Screener** | Ranked paper candidates from the latest scan (recs, crypto, the full stock-breakout sleeve, listed funds). Junk-list sample-lead shares keep one decimal (`lead rec · 2 · 66.7%`) so a `2/3` list cannot print whole `67%`. Opportunities keep-prior market, venue, of-archive, `Δ`, and Δ-size sides keep one decimal (`stock · 66.7%` / `of archive fat · 66.7%`) so a `2/3` preserve cannot print whole `67%`. Archive pin behind/pin and damaged/ok shares keep one decimal (`66.7%` / `Δ wide · +33.4pp`) so a `2/3` pin or junk mix cannot print whole `67%`. Yahoo claim-drop / live / stale shares keep one decimal (`hot · 66.7%` / `lead stale · 66.7%` / `Δ wide · +33.4pp`) so a `2/3` claim cannot print whole `67%`. Yahoo fail-mix timeout/inflight shares keep one decimal (`33.3%` / `vs inflight · 66.7%` / `held 87.5% · timeout 12.5%`) so a `2/3` mix cannot print whole `67%`. Crypto and listed-fund 24h prints keep rec-note two decimals (`ETH-USD · +1.67% 24h` / `SXR8.DE · +0.70% 24h`) so rec `+1.67% 24h momentum` / `+0.70% 24h` cannot sit beside rounded `+1.7%` / `+0.7%`. Crypto-leader scores keep rec / scan-report one decimal (`ETH-USD · score 12.4`) so rec `score 12.4` cannot sit beside rounded `score 12`. A bool score stays `n/a`. Tiny nonzero moves still keep extra digits (`4GLD.DE · -0.04% 24h`). Crypto ranked-rec why signs the same 24h (`-0.64% 24h momentum`). Stock breakouts and listed funds keep scan-report two decimals on from-high (`DIS · -0.27% from high`) so rec notes cannot sit beside rounded `-0.3%`. Tiny nonzero gaps still keep extra digits (`V · -0.01% from high`). Exact zero keeps the rec sign (`TMO · +0.00% from high`). Screener and Ideas ATR stop euros keep scan-last thousands (`stop atr €1,518.02` / `stop atr €47,277.76`) so live ETH last `€1,594.50` cannot sit beside ungrouped `€1518.02`. Older archives rewrite on display. Learn strip names leftover after fees so Overview's lesson cannot hide before chasing scan names. Coverage speaks live universe size beside the historical ever-scanned cache, plus rotating stock-cycle progress (`N/M stocks`), `this pass N` when that batch is not the whole cycle, `N/M priced` when the pass asked more names than it priced, and fund / crypto sleeve counts. Scan-log crypto and listed-fund 24h tables keep the rec-note sign (`+1.29%` / `+0.70%`) so rec `+1.29% 24h momentum` cannot sit beside unsigned `1.29%`. Older archives rewrite on display. Scan log text reports list the same fund sleeve and stamp that coverage line; older logs backfill `this pass N` / `N/M priced` / fund·crypto counts into the report body from the day's pulse and published sleeves without inventing today's cycle. Unstamped older logs speak `live-scan stamp missing` / `cycle stamp missing` rather than a this-pass-only line that reads as a full scan. Report headings speak `PAPER SCAN` plus the weekend / US / Xetra open-or-closed session from the scan clock, not a permanent `PRE-MARKET` title and not a bare `Xetra cash` that hides whether the venue was open |
| **Breadth** | Session exposure + scan pulse (A/D on leaders). Pulse A/D, near-high, movers, density, keep-prior mix, and spark prints keep one decimal (`adv 83.3%` / `4/30 near-high (13.3%)`) so stored `83.3` / `13.3` cannot print whole `83%` / `13%`. Crypto avg 24h prints keep leader two decimals (`+1.52%`) so a live `1.52` average cannot print `+1.5%` beside chips. Tiny nonzero averages still keep extra digits (`2026-12-13 · -0.04%`). Fee drag strip percents keep extra decimals when a nonzero share of start would otherwise print `0.0%`. Fee-burn remaining room keeps extra `pp` digits when a nonzero remainder would otherwise print `0`. Remaining euros keep cents (`€98.17`) so live fees `€1,901.83` cannot print remaining `€98`. Warn ceiling euros keep cents (`warn €2,000.01`) so a cent start cannot print whole `€2,000` beside stored `2000.01`. Conc remaining headroom keeps extra `pp` digits when a nonzero remainder would otherwise print `0`, and name weight keeps one decimal (`9.2% · 20.8pp headroom`). Conc name / cap / headroom euros keep cents (`€9,297.19` / `€30,227.64` / `€20,957.83`) so holdings cents cannot print whole `€9,297`. Cash and deployed shares keep one decimal (`60.6%` / `39.4%`). Overview vs-start euros keep cents (`€720.44 · +0.72% vs start`) so equity `€100,720.44` cannot print whole `€720`. Hold lock euros keep cents (`€39,648.36 · strong · 100% free`) so deployed `€39,648.36` cannot print whole `€39,648`. Learn strip names leftover after fees beside breadth so Overview's lesson cannot hide on the pulse screen. When a pass prices fewer names than it asked, the pulse speaks `N/M priced`. Glance density uses the last 14 UTC days on Overview, Breadth, and Charts; a scan-log day glance uses the 14 days ending on that UTC day (the daily file may keep older rows). Scan-log Session, scan freshness, and Hours follow that day's scan clock, not today's live weekend pause, latest scan, or cash hours. Scan-log Universe speaks `universe stamp missing` on an older UTC day rather than today's Yahoo cache age. Scan-log ATR speaks that day's vol coverage rather than today's live `with vol` / `soft n/a` counts. Scan-log day loss speaks that UTC day's sells rather than today's live `€0.00 · clear`, and remaining euros keep cents so a `€-778.24` day cannot print remaining `€1,222`. Scan-log rebuy speaks names still inside the lock at that day's scan rather than today's live `clear`. Scan-log post-SL speaks the last stop as of that day's scan rather than today's live last-SL age. Scan-log last closed round speaks the newest FIFO exit as of that day's scan rather than today's live last exit. Scan-log Hold lock speaks lots still inside min-hold at that day's scan rather than today's live rotate/trim OK. Scan-log Stuck capital speaks past-min-hold underwater from that day's fills and archive sleeve prices rather than today's live trapped names. Scan-log Crypto speaks that day's open crypto slot rather than today's live ETH fill or next-buy euros. Scan-log Conc / Posture / Next buy speak that day's open book, cash-plus-marks equity, and last-fill cash rather than today's live ETH concentration, open slots, or sizer euros. Older scan-log Posture drops the `live` prefix so an as-of `at_cap 5/5` is not read as today's live book. Scan-log Book risk speaks that day's slots/posture and last-fill cash rather than today's live open cash strip. Scan-log Marks speak that day's open-book coverage from archive sleeve prices rather than today's live `3/3`. Scan-log Ledger speaks fills at or before that day's scan clock rather than today's thin/bad strip. Scan-log fee allowance speaks that month's remaining free legs as of that day's scan rather than today's live quota or a later calendar month. Scan-log fee burn speaks commissions and closed P&L through that day's scan clock rather than today's cumulative `total_fees_paid`. Scan-log Learn speaks leftover after fees as of that day's fills and last-fill cash rather than hiding the Overview lesson or inheriting today's live leftover. Scan-log Pre-trade speaks that day's sells, fees, and post-SL clock rather than today's live `PASS · ok`. Scan-log Funds speaks that day's same-theme ETF/ETC doubles rather than today's live SPY/SXR8 strip. Scan-log Window A / calm speak that day's fills, sells, and span rather than today's live `67/10 fills` sample. Scan-log Soft-allow speaks that day's fail-open ring as of that scan rather than today's live `cool · expired` strip. Scan-log LAYA and Debates speak that day's retained advisory rings rather than today's live `3m ago · fresh` strip; a rolled ring speaks `laya stamp missing` / `debate stamp missing`. Scan-log Improve speaks that day's last hourly tick rather than today's live `just now · fresh` strip; a rolled log speaks `improve stamp missing`. Scan-log Policy honesty recomputes from those day strips, so a Friday `all cash` Hours warn is not buried as quiet beside today's live chip. Policy honesty names Improve from the tick age band, so a `2m ago · fresh · start only` strip is not listed as `improve aging`. Policy honesty also names LAYA and debate from last-row age, so a `1m ago · fresh` advisory strip is not listed as `LAYA stale` when a cash-clock clash paints the glance tone stale. Scan-log debate, LAYA, improve-tick, and soft-allow scan clash follow that day's scan clock, so a Friday `stale · 2d ago` header is not paired with a silent clash against today's fresh scan. The Debate strip keeps `clash · scan stale` even when a crowded ring would clip it. Cash print ages on that freshness strip still follow live now, so a Friday close is not still `fresh` two days later. History gaps count skipped scan days; a stored Saturday or Sunday pulse is adjacent to Friday and Monday, not a missing weekday. History-gap share, vs adjacent, `Δ`, and Δ-size sides keep one decimal (`33.3%` / `vs 2 adjacent · 66.7%`) so a `1/3` tape cannot print whole `33%` / `67%`. Scan mid-stamp and end-stamp shares, lead, `Δ`, and Δ-size sides keep one decimal (`33.3%` / `lead missing · 66.7%` / `Δ wide · +33.4pp`) so a `1/3` between or end-clock sleeve cannot print whole `33%` / `67%`. Glance, Stock batch A/D, Recent days, the scan-log day glance, and Charts speak listed-fund A/D (`funds 3/4 of 7`) beside stock A/D when that day's fund rows have a readable change; otherwise they keep fund / crypto sleeve counts (`funds 7 · crypto 2`, or `N/M priced` when a sleeve quote skipped). Recent days, the scan-log day glance, and Charts backfill batch, sleeve, and fund A/D bits from the day's archive when older history omitted them. When up+down do not fill the priced count, the glance speaks `flat N`. Near-high is a share of the priced batch (`4/27`), not 100% of the already-filtered breakout sleeve. Cycle progress stays beside last full-cycle wrap, this-pass batch size, `N/M priced` when the pass skipped quotes, and fund / crypto sleeve counts; leftover names finish before that wrap |
| **Book** | Holdings with dated paths since your buy; Scan/List marks include the listed-fund sleeve. Holdings chips keep cents (`€158.26 · +1.7%`) so market value `€9,297.19` cannot print whole `€158`. Sleeve and tenure marks keep extra percent decimals when a nonzero sleeve would otherwise print `±0.0%` (`cr −0.05%×1`). Book Largest keeps one decimal on name weight and cents on the sleeve (`VWCE.DE €9,297.19 · 9.2%`) so Conc cannot print a different live share or round holdings `€9,297.19` to whole `€9,297`. Book Cash keeps one decimal and cents (`€61,078.71 · 60.6%`) so Overview cannot print a different live cash share or round stored `61078.71` to whole `€61,079`. Next-buy would euros keep cents (`would ~€6,107.87`) so cash `€61,078.71` cannot print whole `€6,108`. Exit and rotate glances speak that same would sizer in cents so a full book cannot hide the euro depth next-buy already named. A full book still near the 10% sizer leftover speaks `sizer leftover · 5/5 · ~59% cash expected`. Book Mix keeps one decimal and cents (`eq €32,743.48 · 82.5% / cr €6,936.62 · 17.5%`) so stored sleeve shares cannot print whole `82%` / `18%` and stored `32743.48` / `6936.62` cannot print whole `€32,743` / `€6,937`. Listed-fund overlap shares keep one decimal (`hot · 66.7%`) so a `2/3` book cannot print whole `67%`. Min-hold lock shares keep one decimal (`66.7% locked`) so stored `66.7` cannot print whole `67%`. Hold lock euros keep cents (`€39,648.36 · strong · 100% free`) so deployed `€39,648.36` cannot print whole `€39,648`. Coverage speaks the same live scan / cycle / this-pass / priced / fund·crypto sleeve line as Overview. Closed-round buy/sell clocks and Recent fills keep the ledger UTC stamp and name `NY 2026-12-18` when that UTC stamp is still the prior America/New_York session, matching last-exit and Window A span. Recent fills and closed-round scores keep rec / scan-report one decimal (`score 26.3`) so ledger `26.3` cannot print whole `score 26`. A bool score stays hidden. Closed-round and fill euros color up only when P&L is above zero; a breakeven `€+0.00` stays flat. Closed-round and fill percents keep extra decimals when a nonzero close would otherwise print `±0.0%`. Last-exit unmatched/matched and skip-reason shares keep one decimal (`33.3%` / `lead unmatched · 66.7%` / `Δ wide · +33.4pp`) so a `1/3` closed-round roster cannot print whole `33%` / `67%`. Ledger short-refuse shares, vs long, lead, `Δ`, and Δ-size sides keep one decimal (`hot · 66.7%` / `lead short · 66.7%` / `Δ wide · +33.4pp`) so a `2/3` holding map cannot print whole `67%`. Mark-coverage out-mix lead, share, `Δ`, and Δ-size sides keep one decimal (`lead never-priced · 66.7%` / `mix Δ wide · +33.4pp`) so a `2/3` leave-denom mix cannot print whole `67%`. Skipped-holdings shares, vs usable, `Δ`, and Δ-size sides keep one decimal (`hot · 66.7%` / `vs 1 usable · thin · 33.3%` / `Δ wide · +33.4pp`) so a `2/3` ghost map cannot print whole `67%`. A rolled buy `2026-12-10 02:19:20` names `NY 2026-12-09`. Learn strip names leftover after fees, cash idle, and win/loss closes beside closed rounds. A listed-fund YTD print is not this paper window. Five 10%-of-remaining-cash slots leave most of a full book idle. Deployed near 40% is that leftover, not a target. Stay with this cash. A 24h-hold idle-cash replay is not a live buy rule |
| **Ideas** | Scanner picks + crypto-leaders sleeve + stock-breakout sleeve + listed-fund sleeve + GitHub quiet tips + the full watched-repo list. Crypto ranked-rec why signs stored 24h (`-0.64% 24h momentum`). Crypto and listed-fund 24h prints keep rec-note two decimals (`ETH-USD · +1.67% 24h` / `SXR8.DE · +0.70% 24h`) so rec notes cannot sit beside rounded `+1.7%` / `+0.7%`. Crypto-leader scores keep rec / scan-report one decimal (`ETH-USD · score 12.4`) so rec `score 12.4` cannot sit beside rounded `score 12`. A bool score stays `n/a`. Tiny nonzero moves still keep extra digits. Stock breakouts and listed funds keep scan-report two decimals on from-high (`DIS · -0.27% from high`) so rec notes cannot sit beside rounded `-0.3%`. Tiny nonzero gaps still keep extra digits. Exact zero keeps the rec sign (`TMO · +0.00% from high`). Opportunities keep-prior market, venue, of-archive, `Δ`, and Δ-size sides keep one decimal (`stock · 66.7%`) so a `2/3` preserve cannot print whole `67%`. Archive pin behind/pin and damaged/ok shares keep one decimal (`66.7%` / `Δ wide · +33.4pp`) so a `2/3` pin or junk mix cannot print whole `67%`. Coverage speaks the same live scan / cycle / this-pass / priced / fund·crypto sleeve line as Overview. Learn strip names leftover after fees beside candidates so Overview's lesson cannot hide before research chase |
| **Ops** | Runtime knobs, gates, watchdog honesty, live logs from `data/`. Last full-cycle wrap stays distinct from current cycle progress, this-pass batch size, `N/M priced` when quotes were skipped, and fund / crypto sleeve counts. `Ledger last fill` keeps the UTC stamp and names `NY 2026-12-18` when that stamp is still the prior America/New_York session. Learn strip names leftover after fees before flipping knobs so Overview's lesson cannot hide on the config screen. Soft-allow Lead / Runner inventory keeps one decimal (`66.7%` / `+33.4pp`) so stored `66.7` cannot print whole `67%`. Min-hold lock shares keep one decimal (`66.7% locked`) so stored `66.7` cannot print whole `67%`. Hold lock euros keep cents (`€39,648.36 · strong · 100% free`) so deployed `€39,648.36` cannot print whole `€39,648`. Mark-coverage out-mix lead, share, `Δ`, and Δ-size sides keep one decimal (`lead never-priced · 66.7%` / `mix Δ wide · +33.4pp`) so a `2/3` leave-denom mix cannot print whole `67%`. Ops vs-file clash sides shares keep one decimal (`audit 1.5% · file 98.5%` / `sides share Δ wide · -97pp`) so a `3h` vs `8d` clock pair cannot print whole `2%` / `98%`. Window A glance fees and fee-adjusted net keep cents (`€1,178.35 fees · −€156.93 net`) so Learn's Window A leftover cannot print whole `€1,178` / `−€157`. Window A close euro meters keep cents (`A med · +€181.60`) so stored `181.60` cannot print whole `€182`. Window A exit € lead, offset, and size-sign meters keep cents (`A exits € lead sl · −€4,162.13`) so stored `-4162.13` cannot print compact `€4.2k` |

Shared desk (this host): **[https://stock.zeitfenster.de/desk](https://stock.zeitfenster.de/desk)** · Local after compose: **[http://127.0.0.1:7779/desk](http://127.0.0.1:7779/desk)**

<details>
<summary>Still frames</summary>

<p align="center">
  <img src="docs/screenshots/01-overview.jpg" alt="Overview" width="420" />
  <img src="docs/screenshots/02-charts.jpg" alt="Charts" width="420" />
</p>
<p align="center">
  <img src="docs/screenshots/03-book.jpg" alt="Book" width="420" />
  <img src="docs/screenshots/04-breadth.jpg" alt="Breadth" width="420" />
</p>

</details>

Design brief: [`DESIGN.md`](DESIGN.md) — editorial trading room, not AI-SaaS defaults.

---

## Quick start

**Need:** Docker. Optional: [Finnhub](https://finnhub.io) free key. Optional LLM: [Ollama](https://ollama.com) **or** free/cheap cloud (Groq / OpenRouter) — [MODELS.md](MODELS.md). No LLM required.

```bash
git clone https://github.com/raro42/ai-stock-checker.git
cd ai-stock-checker
cp .env.example .env   # AI_MODE=off by default; add cloud keys only if you want AI gates

docker compose up -d --build intelligent-trader openbb-backend
```

Then open the desk (local self-host):

```text
http://127.0.0.1:7779/desk
```

Friends on this deployment can use the shared desk instead: **[https://stock.zeitfenster.de/desk](https://stock.zeitfenster.de/desk)**.

Paper state lives in `./data/` (gitignored). Friends’ short path: [`FRIENDS.md`](FRIENDS.md).

### Defaults (anti-churn)

| | |
|--|--|
| Capital | €100,000 paper |
| Scan / trade | 15m / 5m |
| Min hold | **24h** (Ops; floor still ≥4h — we are not day-trading for sport) |
| Max positions | **5** (Ops; less book = less fee theater) |
| Book marks | Trader summary, 30% name cap, and rebalance sizer use the latest scan sleeve prices (fill cost only when that scan has no print; cost stays named beside scan equity). The positions table stays on live Yahoo/Binance marks and labels that total; the summary names scan marks and speaks the live total when the two clocks disagree |
| Regime / RS gates | **on** by default — toggle on Ops if you enjoy buying weakness |
| AI mode | `off` by default (rules-only). Set `AI_MODE=validate` + Ollama (`gemma4:latest` house instruct default; or `qwen3.5:9b`) / cloud — see [MODELS.md](MODELS.md). Never default to coder models for trade decisions. Desk AI glance speaks `unreachable` only when that validate pass has no contentful success; a last-name timeout after earlier HOLDs speaks `last timeout · N/M ok`. |

---

## How we (try to) trade

No secret sauce. No “proprietary neural alpha.” Just a few rude filters between a scan list and a paper buy — because fees are real and FOMO is free.

**The vibe:** buy strength in healthy markets, hold long enough that Revolut doesn’t eat the thesis, don’t rotate losers to chase shiny new names. AI is optional seasoning, not the chef.

| Gate | What it actually does |
|------|------------------------|
| **Junk filter** | Stables, leveraged carnival tickets, and known noise stay in the lobby (`symbol_filters.py`) |
| **Universe** | Curated US shares + **German Xetra (`.DE`)** shares + a short **ETF / metal ETC** list (`listed_funds.py`: `VWCE.DE`, `SXR8.DE`, `SPY`, `4GLD.DE`, `XAD6.DE`, `GLD`, `SLV`) with a dedicated **fund scan sleeve** (not breakout-only). Stock breakouts skip those funds; the fund sleeve drops Stock-typed or off-allowlist rows. Off-venue listings such as Euronext `.PA` stay out of scan, sleeves, and paper buys. Scan reports and Scan log list that sleeve. No bonds / no leveraged funds. Yahoo movers stay US-screen oriented |
| **Session hours** | US equities: RTH 09:30–16:00 ET. German `.DE`: Xetra ~09:00–17:30 Europe/Berlin. Crypto 24/7 |
| **Crypto live policy** | Buys **and live scan**: **BTC/ETH only**, max **1** crypto slot, exits **±10%**. Stocks: **TP +8% / SL −5%**, rotate only at **≥+5%**. Full alt scans are not part of the live paper path (`crypto_policy.py` / `exit_policy.py`) |
| **Earnings blackout** | No new stock entries within ~2d before / 1d after Yahoo earnings on the **America/New_York date** (not UTC). Curated ETFs and metal ETCs skip this (no company earnings). **Empty or bad Yahoo → allow (suspect)** / missing calendar → allow (fail-open), not a silent waiver (`earnings_guard.py`) |
| **SMA regime** | Soft block new buys when **SPY** (S&P 500 ETF proxy, not `^GSPC`) is below SMA200 or **BTCUSDT** (Binance pair, not Yahoo `BTC-USD`) is below SMA50 — “buy the dip” can wait until the dip stops dipping |
| **Relative strength** | Soft block names lagging SPY ETF (stocks) or BTC (crypto) over ~63 sessions — leaders over laggards; missing data fails *open*, not frozen |
| **Scan breadth** | Soft block when our scan-list A/D looks weak (crypto advance ratio / stock leaders) — not full-universe magic |
| **Overweight trim** | If the book is above Ops max, sell past-min-hold names (worst mark first) **until at cap** — size discipline, not FOMO rotation |
| **Anti flip-flop** | Min hold + rebuy cooldown + “don’t sell losers just to rotate” — SCHW → SCHW twelve minutes later is not a strategy, it’s a tip jar |
| **Book posture** | Overweight → TP/SL only (no buys, no scan rotation). Slim books heal; fat books diet |

Yes, some of this smells like Minervini / Stage-2 hygiene we borrowed from open screeners ([GitHub watch](GITHUB_WATCH.md)). We’ve been inspired by the **discipline**, not their backtest screenshots. Ours still has to survive Revolut-shaped paper fees and a walk-forward promote gate before anyone gets to brag.

Ops checkboxes for regime + RS if you want to turn “boring” back into “interesting.” Interesting is usually expensive.

---

## What’s inside

- **Intelligent trader** — scan → rank → paper trade with persistence. Desk ranked recs name the scan last beside score, same as the crypto / breakout / fund sleeves. Scan reports, trader console lasts, AI/LAYA prompts, and CLI marks stamp euros, matching the paper book. Yahoo market cap, the `$25M` volume floor, and the `$1` crypto floor stay dollar prints. A validate timeout still keeps the scanner name and still asks LAYA; the console speaks `timeout — fail-open` instead of `backend down`. Remaining scanner-only recs past the Ollama top-N still ask LAYA from the scan last
- **Entry gates** — regime + relative strength + earnings + junk filters (see above)
- **OpenBB widgets** — same `:7779` backend for Pro workspace ([OPENBB.md](OPENBB.md)). `/portfolio_markdown` Approx equity and Holdings, plus `/portfolio_table` last/MV, use the latest scan sleeve prices (fill cost only when that scan has no print; markdown keeps cost named beside scan MV), so Workspace cannot sit a cost-basis book beside Overview scan MTM. Markdown **Ledger** is the last-fill stamp and **Scan** is the mark clock, so a 19 Dec fill cannot look like today's scan-marked book. Workspace Debate uses that scan clock, same as desk Ideas, so `/health` cannot name `soft stale` while Overview already names `cash aging`. Workspace `/health` and markdown also speak the desk LAYA glance, so house `advisory on` cannot hide behind Debate-only AI. Holdings and fills tables prepend that glance when advisory is on. `/portfolio_markdown`, `/opportunities_markdown`, `/portfolio_table`, `/trades_table`, and `/health` also speak the Overview Learn line so leftover after fees cannot hide on Workspace, and the same last-exit line so the newest closed round cannot hide either
- **Autoresearch** — overnight strategy search with walk-forward promote gate
- **Overnight loops** — keep-alive restarts shell loops every 15m + at boot/login (`./scripts/install_overnight_keepalive.sh`; Linux systemd or macOS LaunchAgent — [AUTOPILOT.md](AUTOPILOT.md))
- **GitHub research watch** — adapt one transferable pattern at a time ([GITHUB_WATCH.md](GITHUB_WATCH.md))
- **CLI** — `info`, `history`, `bitcoin`, `movers`, `backtest`. `--analyze` honors `OLLAMA_HOST` (house tunnel is docker0, not loopback) and then the first reachable bind. Host sprint / clean-code / autoresearch resolve that same docker0 bind. LAYA advisory does the same for a local `:11435` URL. Healthcheck, watchdog, and overnight keep-alive probe that LAYA bind too. Those host probes fill missing `OLLAMA_HOST` / `LAYA_*` keys from repo `.env`

```bash
docker build -t ai-stock-checker .
docker run --rm --network host --add-host=host.docker.internal:host-gateway --env-file .env ai-stock-checker python3 -m stock_checker.cli info AAPL --analyze
docker run --rm ai-stock-checker pytest -q
```

---

## Honesty policy

We do **not** claim live edge without evidence.

**What actually trades:** the live paper book is **scanner + `exit_policy`** (anti-churn exits, Revolut-like fees). The overnight champion (`experiment_strategy.py`) is an optional **entry filter** when Ops promote is on — it does **not** own exits. Offline walk-forward `val_score` ≠ live expectancy.

Promote: beat SPY on the **live-shaped** walk-forward blend before enabling the Ops promote filter; then measure fee-adjusted **promote-on vs promote-off** paper windows ([docs/PROMOTE_AB.md](docs/PROMOTE_AB.md)). Calm days unlock a process gate, not proof of edge. Window A meters and overnight `val_score` are **raw paper** — not Deflated Sharpe. Window A day count, last-sell age, close span, and sell-session days use the America/New_York date, not the host clock or UTC. A `B blocked` knob wait still names `A fresh closes · last sell Nd` / `A aging closes · last sell Nd`. Compose default-on waits for both.

Paper fees model Revolut-style **monthly free order legs** (Standard 1 · Plus 3 · Ultra 10), then **0.25%/side · €1 min** (or Ops Ultra / spot-like). Crypto-specific fee schedules are **not** modeled.

If a README ever reads like a hedge-fund pitch deck, open an issue and yell.

---

## Releases

We cut tagged releases when the desk or trader meaningfully changes — screenshots refreshed, notes honest.

- Latest: [Releases](https://github.com/raro42/ai-stock-checker/releases)
- How we cut them: [`RELEASES.md`](RELEASES.md)
- Refresh screenshots: `./scripts/capture_desk_screenshots.sh` (desk must be running)

---

## Docs map

| Doc | |
|-----|--|
| [USAGE.md](USAGE.md) | CLI flags |
| [PAPER_TRADING.md](PAPER_TRADING.md) | Paper loop deep dive |
| [AUTOPILOT.md](AUTOPILOT.md) | Continuous improvement |
| [IMPROVEMENT.md](IMPROVEMENT.md) | Backlog |
| [MODELS.md](MODELS.md) | Ollama **or** cheap cloud LLMs (Groq / OpenRouter / DeepSeek) |
| [docs/LAYA.md](docs/LAYA.md) | LAYA/JEV: code shipped, **compose default off**; house amvara3 live desk already opts in via amvara8 ollaya (amvara2 can use the same tunnel); opt-in advisory only (not a gate) — [GitHub #3](https://github.com/raro42/ai-stock-checker/issues/3) · [#7](https://github.com/raro42/ai-stock-checker/issues/7) |
| [docs/METACULUS.md](docs/METACULUS.md) | Metaculus: research curiosity **yes** · desk wiring **no** (forecast ban + no new gates) — [GitHub #6](https://github.com/raro42/ai-stock-checker/issues/6) |
| [docs/MULTI_ACCOUNT.md](docs/MULTI_ACCOUNT.md) | Multi-account paper books **Mode A** (switcher + leaderboard) + **Mode B** personality race (`momentum` / `defensive` follow-scan) |
| [GIT.md](GIT.md) | Commit / push ASAP |

---

## Star if you believe this

If you want another repo that promises “10× returns with GPT,” keep scrolling.

If you want a **local, fee-aware, paper-honest** desk you can actually run with friends — star it, fork it, open a PR with one small improvement.

<p align="center">
  <a href="https://github.com/raro42/ai-stock-checker/stargazers">⭐ Star on GitHub</a>
  ·
  <a href="https://github.com/raro42/ai-stock-checker/issues">Issues</a>
  ·
  <a href="FRIENDS.md">Run with friends</a>
</p>

---

## License

[MIT](LICENSE) © 2026 Ralf Roeber

Started Oct 2025 · paper through late 2025 · revived & hardened Jul 2026.
