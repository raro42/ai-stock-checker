# Product choices — 2026-11-29

Context: desk sat in cash ~1 month; Ops unlocked multi-role/regime/breadth; goal = maximize paper P&L.

## 1. Five trader personalities?

**Verdict: good idea, wrong first size. Start with 2–3, not 5.**

Already in repo:

- Mode A named ledgers + leaderboard (`paper_accounts.py`, `?account=`, max 8) — display/race board.
- Mode B (one trader / `DATA_DIR` per personality) still optional — see `docs/MULTI_ACCOUNT.md`.
- Autoresearch + Window A/B promote already compare *strategy* knobs, not full personas.

To learn which personality wins you need **separate live fills** under the same fees/universe, not five prompt skins on one book.

Suggested personas (later Mode B):

| Id | Bias |
|----|------|
| `desk` | current defaults (control) |
| `momentum` | looser AI / faster adds |
| `defensive` | regime+RS on, smaller size |

Do **not** spawn five books until Mode B runs and Window A closes are honest. Five doubles ops cost and fee noise.

## 2. Cut a release?

**Verdict: yes — overdue.**

- Last tag: **v0.2.2** (2026-08-29).
- `CHANGELOG` Unreleased has desk/ETF-metal/overnight work since then.
- `RELEASES.md`: ship every 1–2 weeks after desk/trader milestones.

Cut **v0.3.0** (minor) after CHANGELOG move + green pytest — not a daily tag spam.

## 3. Bonds, metals, other markets?

**Verdict: metals already in; bonds/other later or never for this desk.**

- Metals/ETFs already scanned: `GLD`, `SLV`, `4GLD.DE`, `XAD6.DE`, plus equity ETFs in `listed_funds.py`.
- Bonds need duration/rate logic the book does not have. Dilutes the equity+BTC/ETH edge hunt.
- Prefer: make current universe *trade* (gates tuned for P&L) before new asset classes.

Priority order for money: **personalities Mode B (2–3) > release v0.3.0 > bonds/new markets**.

## Shipped same day

1. Mode B: `momentum` + `defensive` follow-scan (compose profile `personalities`).
2. Release **v0.3.0**.
3. Listed fund/metal scan sleeve (`strategy=fund`); bonds still out.
